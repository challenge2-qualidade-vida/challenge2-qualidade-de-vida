"""Buscas de receitas da pessoa depois do 👎 (RN26, spec 186).

O app consulta `GET /api/v1/buscas-de-receitas` a cada 30 segundos, em qualquer tela, e
avisa quando uma busca termina. A pessoa é o identificador anônimo do navegador.
"""

import logging
from datetime import datetime
from functools import cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field

from economia.api.consentimento import SEM_IDENTIFICADOR, exigir_consentimento
from economia.api.evidencias import RotaComProblemDetails
from economia.compartilhado.configuracao import obter_configuracao
from economia.conversa.dominio.identificadores import IdentificadorAnonimo

logger = logging.getLogger(__name__)

roteador = APIRouter(route_class=RotaComProblemDetails)

BUSCA_DESCONHECIDA = "Esta busca de receitas não existe ou não é sua."
AVISO_DA_WEB = (
    "Receita encontrada na web pelo Miau-ricio e ainda não revisada pela equipe do "
    "EconoMIA. Confira na página de origem."
)


class FilaDeBuscasRQ:
    FUNCAO = "economia.worker.busca_de_receitas.buscar_receitas_para_a_pessoa"
    VALIDADE_S = 24 * 60 * 60

    def __init__(self, fila: Any) -> None:
        self._fila = fila

    def enfileirar(self, busca_id: str) -> None:
        self._fila.enqueue(
            self.FUNCAO,
            busca_id,
            result_ttl=self.VALIDADE_S,
            failure_ttl=self.VALIDADE_S,
        )


@cache
def obter_buscar_receitas():
    from redis import Redis
    from rq import Queue

    from economia.receitas.aplicacao.busca_de_receitas import BuscarReceitas
    from economia.receitas.infraestrutura.buscas_postgres import (
        RepositorioDeBuscasPostgres,
    )
    from economia.receitas.infraestrutura.catalogo_taco import CatalogoTaco

    configuracao = obter_configuracao()
    return BuscarReceitas(
        RepositorioDeBuscasPostgres.criar_do_banco(configuracao.database_url),
        CatalogoTaco(),
        FilaDeBuscasRQ(
            Queue(
                configuracao.fila_retreino,
                connection=Redis.from_url(configuracao.redis_url),
            )
        ),
    )


class ReceitaDaBusca(BaseModel):
    """Mesmo formato da `SugestaoDeReceita`: a tela abre na mesma janela."""

    titulo: str
    usa: list[str] = Field(default_factory=list)
    faltam: list[str] = Field(default_factory=list)
    fonte: str
    url: str | None
    licenca: str | None
    receita: str
    lista_completa: bool = True
    comparada: bool = False
    numero: int | None = None


class BuscaAberta(BaseModel):
    id: str
    alimentos: list[str]
    situacao: str


class BuscaDeReceitasResposta(BuscaAberta):
    criada_em: datetime
    concluida_em: datetime | None
    vista: bool
    receitas: list[ReceitaDaBusca]
    aviso: str = AVISO_DA_WEB


def receita_da_busca(receita: dict) -> ReceitaDaBusca:
    from economia.receitas.aplicacao.busca_de_receitas import receita_em_texto

    fonte = receita.get("fonte") or {}
    url = fonte.get("url")
    citacao = f"{receita['titulo']}. {fonte.get('instituicao', 'web')}"
    return ReceitaDaBusca(
        titulo=receita["titulo"],
        fonte=f"{citacao}. {url}" if url else citacao,
        url=url,
        licenca=fonte.get("licenca"),
        receita=receita_em_texto(receita),
    )


def busca_para_a_api(busca, agora: datetime) -> BuscaDeReceitasResposta:
    return BuscaDeReceitasResposta(
        id=busca.id,
        alimentos=list(busca.alimentos),
        situacao=busca.situacao_em(agora).value,
        criada_em=busca.criada_em,
        concluida_em=busca.concluida_em,
        vista=busca.vista,
        receitas=[receita_da_busca(r) for r in busca.receitas],
    )


def _pessoa(identificador: str | None) -> str:
    pessoa = IdentificadorAnonimo.ler(identificador)
    if pessoa is None:
        raise HTTPException(status_code=422, detail=SEM_IDENTIFICADOR)
    return pessoa.valor


@roteador.get(
    "/api/v1/buscas-de-receitas",
    tags=["receitas"],
    summary="As buscas de receitas da pessoa nos últimos 3 dias",
    dependencies=[Depends(exigir_consentimento)],
)
def listar_buscas(
    caso: Annotated[Any, Depends(obter_buscar_receitas)],
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> list[BuscaDeReceitasResposta]:
    from economia.receitas.aplicacao.busca_de_receitas import _agora

    agora = _agora()
    return [
        busca_para_a_api(b, agora) for b in caso.listar(_pessoa(identificador_anonimo))
    ]


@roteador.post(
    "/api/v1/buscas-de-receitas/{busca_id}/vista",
    tags=["receitas"],
    summary="A pessoa viu o resultado da busca",
    status_code=204,
    dependencies=[Depends(exigir_consentimento)],
)
def marcar_vista(
    busca_id: str,
    caso: Annotated[Any, Depends(obter_buscar_receitas)],
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> Response:
    pessoa = _pessoa(identificador_anonimo)
    try:
        vista = caso.marcar_vista(busca_id, pessoa)
    except ValueError:  # id que não é UUID
        vista = False
    if not vista:
        raise HTTPException(status_code=404, detail=BUSCA_DESCONHECIDA)
    return Response(status_code=204)


def abrir_busca(caso: Any, pessoa: str, pergunta: str, comentario: str | None):
    """Abre a busca depois do 👎; uma falha não muda a avaliação, já gravada."""
    if caso is None:
        return None
    try:
        busca = caso.abrir(pessoa, pergunta, comentario)
    except Exception:
        logger.warning(
            "Não foi possível abrir a busca de receitas",
            exc_info=True,
            extra={"evento": "busca_de_receitas_nao_aberta"},
        )
        return None
    if busca is None:
        return None
    logger.info(
        "Busca de receitas aberta",
        extra={"evento": "busca_de_receitas_aberta", "alimentos": len(busca.alimentos)},
    )
    return BuscaAberta(
        id=busca.id, alimentos=list(busca.alimentos), situacao=busca.situacao.value
    )
