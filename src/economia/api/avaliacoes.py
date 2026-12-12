"""Avaliação da pessoa sobre uma resposta (G3): 👍 ou 👎, com motivo e comentário.

As rotas dos agentes devolvem o `id_da_resposta` e chamam `emitir` para guardar a resposta
por 24 horas no Redis. A avaliação só vale para uma resposta emitida pela API.
"""

import logging
import uuid
from functools import cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from economia.api.buscas_de_receitas import (
    BuscaAberta,
    abrir_busca,
    obter_buscar_receitas,
)
from economia.api.consentimento import SEM_IDENTIFICADOR, exigir_consentimento
from economia.api.evidencias import RotaComProblemDetails
from economia.compartilhado.configuracao import obter_configuracao
from economia.conversa.aplicacao.avaliar_resposta import (
    AvaliarResposta,
    RegistroDeRespostas,
    RespostaDesconhecida,
    emitir_resposta,
    pede_retreino,
)
from economia.conversa.dominio.avaliacao_da_pessoa import (
    TAMANHO_MAXIMO_DO_COMENTARIO,
    AgenteAvaliado,
    MotivoDaAvaliacao,
)
from economia.conversa.dominio.identificadores import IdentificadorAnonimo
from economia.conversa.infraestrutura.repositorios_postgres import (
    RepositorioDeAvaliacoesPostgres,
)
from economia.conversa.infraestrutura.respostas_e_notas import (
    NotasDaPessoaLangfuse,
    RegistroDeRespostasRedis,
)

logger = logging.getLogger(__name__)

RESPOSTA_DESCONHECIDA = (
    "Esta resposta não pode mais ser avaliada: ela não existe ou passou de 24 horas."
)

roteador = APIRouter(route_class=RotaComProblemDetails)


@cache
def _cliente_redis() -> Any:
    import redis

    return redis.Redis.from_url(
        obter_configuracao().redis_url,
        socket_connect_timeout=0.5,
        socket_timeout=0.5,
    )


def obter_registro_de_respostas() -> RegistroDeRespostas:
    return RegistroDeRespostasRedis(_cliente_redis())


def emitir(
    registro: RegistroDeRespostas,
    agente: AgenteAvaliado,
    pergunta: str,
    trace_id: str | None = None,
) -> str:
    """O `id_da_resposta` (o trace do Langfuse, ou um UUID sem ele), guardado para a
    avaliação. Sem o Redis, a resposta segue sem poder ser avaliada."""
    id_da_resposta = trace_id or str(uuid.uuid4())
    try:
        emitir_resposta(registro, id_da_resposta, agente, pergunta)
    except Exception:
        logger.warning(
            "Não foi possível guardar a resposta para a avaliação",
            exc_info=True,
            extra={"evento": "resposta_nao_guardada", "agente": agente.value},
        )
    return id_da_resposta


class RetreinoNaFilaRQ:
    """Põe o pedido de retreino na fila do worker (spec 180, fase 2c). O job chama a DAG
    `extracao_de_receitas` do Airflow; a resposta à pessoa não espera por ele."""

    FUNCAO = "economia.worker.retreino.pedir_extracao_de_receitas"
    VALIDADE_S = 24 * 60 * 60

    def __init__(self, fila: Any) -> None:
        self._fila = fila

    def pedir(self, pergunta: str, comentario: str | None) -> None:
        self._fila.enqueue(
            self.FUNCAO,
            pergunta,
            comentario,
            result_ttl=self.VALIDADE_S,
            failure_ttl=self.VALIDADE_S,
        )


def obter_retreino() -> RetreinoNaFilaRQ:
    from redis import Redis
    from rq import Queue

    configuracao = obter_configuracao()
    return RetreinoNaFilaRQ(
        Queue(
            configuracao.fila_retreino,
            connection=Redis.from_url(configuracao.redis_url),
        )
    )


@cache
def obter_avaliar_resposta() -> AvaliarResposta:
    from economia.api.app import obter_langfuse

    langfuse = obter_langfuse()
    return AvaliarResposta(
        RegistroDeRespostasRedis(_cliente_redis()),
        RepositorioDeAvaliacoesPostgres.criar(obter_configuracao().database_url),
        NotasDaPessoaLangfuse(langfuse) if langfuse else None,
        obter_retreino(),
    )


class AvaliacaoEnviada(BaseModel):
    util: bool
    motivo: MotivoDaAvaliacao | None = None
    comentario: str | None = Field(
        default=None, max_length=TAMANHO_MAXIMO_DO_COMENTARIO
    )


class ResultadoDaAvaliacao(BaseModel):
    busca_de_receitas: BuscaAberta | None = Field(
        default=None,
        description="A busca de receitas aberta pelo 👎 (RN26, spec 186), se houver",
    )


@roteador.post(
    "/api/v1/respostas/{id_da_resposta}/avaliacao",
    tags=["avaliação da pessoa"],
    summary="A pessoa diz se a resposta foi útil",
    dependencies=[Depends(exigir_consentimento)],
)
def avaliar(
    id_da_resposta: str,
    avaliacao: AvaliacaoEnviada,
    caso: Annotated[Any, Depends(obter_avaliar_resposta)],
    buscas: Annotated[Any, Depends(obter_buscar_receitas)],
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> ResultadoDaAvaliacao:
    pessoa = IdentificadorAnonimo.ler(identificador_anonimo)
    if pessoa is None:
        raise HTTPException(status_code=422, detail=SEM_IDENTIFICADOR)
    try:
        gravada = caso.executar(
            id_da_resposta,
            pessoa.valor,
            avaliacao.util,
            avaliacao.motivo.value if avaliacao.motivo else None,
            avaliacao.comentario,
        )
    except RespostaDesconhecida as erro:
        raise HTTPException(status_code=404, detail=RESPOSTA_DESCONHECIDA) from erro
    except ValueError as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    logger.info(
        "Avaliação da pessoa registrada",
        extra={
            "evento": "avaliacao_registrada",
            "agente": gravada.agente.value,
            "util": gravada.util,
            "motivo": gravada.motivo.value if gravada.motivo else None,
        },
    )
    busca = None
    if pede_retreino(gravada):
        # o 👎 numa resposta do Miau-ricio também abre a busca na web para a pessoa
        busca = abrir_busca(buscas, pessoa.valor, gravada.pergunta, gravada.comentario)
    return ResultadoDaAvaliacao(busca_de_receitas=busca)
