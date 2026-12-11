"""Termo de consentimento (H6, RN25 revista): o texto público, o aceite e a revogação, e a
dependência que exige o aceite nas rotas dos agentes.

Sem o aceite da versão atual, as rotas dos agentes respondem 403 em Problem Details, com o
link do termo. `CONSENTIMENTO_OBRIGATORIO=false` desliga a exigência (testes e a API de teste
da avaliação de ponta a ponta).
"""

import logging
from functools import cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel

from economia.api.evidencias import RotaComProblemDetails
from economia.compartilhado.configuracao import obter_configuracao
from economia.conversa.aplicacao.consentimento import (
    GerirConsentimento,
    VersaoDoTermoDesatualizada,
)
from economia.conversa.dominio.consentimento import VERSAO_DO_TERMO
from economia.conversa.dominio.identificadores import IdentificadorAnonimo
from economia.conversa.infraestrutura.repositorios_postgres import (
    RepositorioDeConsentimentosPostgres,
)

logger = logging.getLogger(__name__)

ROTA_DO_TERMO = "/api/v1/termo-de-consentimento"
ARQUIVO_DO_TERMO = (
    Path(__file__).resolve().parents[1]
    / "conversa"
    / "infraestrutura"
    / "termo_de_consentimento.md"
)
SEM_CONSENTIMENTO = (
    f"Para usar o EconoMIA, leia e aceite o termo de consentimento ({ROTA_DO_TERMO})."
)
INDISPONIVEL = (
    "Não foi possível conferir o consentimento agora. Tente de novo em instantes."
)
SEM_IDENTIFICADOR = "O cabeçalho X-Identificador-Anonimo precisa conter um UUID v4."

roteador = APIRouter(route_class=RotaComProblemDetails)


@cache
def obter_gerir_consentimento() -> GerirConsentimento:
    return GerirConsentimento(
        RepositorioDeConsentimentosPostgres.criar(obter_configuracao().database_url)
    )


def _identificador(valor: str | None) -> str:
    identificador = IdentificadorAnonimo.ler(valor)
    if identificador is None:
        raise HTTPException(status_code=422, detail=SEM_IDENTIFICADOR)
    return identificador.valor


def exigir_consentimento(
    gerir: Annotated[GerirConsentimento, Depends(obter_gerir_consentimento)],
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> None:
    """Dependência das rotas dos agentes: sem o aceite da versão atual, 403."""
    if not obter_configuracao().consentimento_obrigatorio:
        return
    identificador = IdentificadorAnonimo.ler(identificador_anonimo)
    if identificador is None:
        raise HTTPException(status_code=403, detail=SEM_CONSENTIMENTO)
    try:
        aceito = gerir.tem_consentimento(identificador.valor)
    except Exception as erro:
        logger.exception("Falha ao conferir o consentimento")
        raise HTTPException(status_code=503, detail=INDISPONIVEL) from erro
    if not aceito:
        logger.info(
            "Agente chamado sem consentimento",
            extra={"evento": "consentimento_ausente"},
        )
        raise HTTPException(status_code=403, detail=SEM_CONSENTIMENTO)


class TermoDeConsentimento(BaseModel):
    versao: str
    texto: str


class SituacaoDoConsentimento(BaseModel):
    aceito: bool
    versao_atual: str
    versao_aceita: str | None = None


class Aceite(BaseModel):
    versao: str


@cache
def _texto_do_termo() -> str:
    return ARQUIVO_DO_TERMO.read_text(encoding="utf-8")


@roteador.get(
    ROTA_DO_TERMO,
    tags=["consentimento"],
    summary="Texto e versão do termo de consentimento (público)",
)
def ler_termo() -> TermoDeConsentimento:
    return TermoDeConsentimento(versao=VERSAO_DO_TERMO, texto=_texto_do_termo())


@roteador.get(
    "/api/v1/consentimentos",
    tags=["consentimento"],
    summary="Se a pessoa aceitou a versão atual do termo",
)
def consultar_consentimento(
    gerir: Annotated[GerirConsentimento, Depends(obter_gerir_consentimento)],
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> SituacaoDoConsentimento:
    situacao = gerir.consultar(_identificador(identificador_anonimo))
    return SituacaoDoConsentimento(
        aceito=situacao.aceito,
        versao_atual=situacao.versao_atual,
        versao_aceita=situacao.versao_aceita,
    )


@roteador.post(
    "/api/v1/consentimentos",
    tags=["consentimento"],
    summary="Registra o aceite da versão atual do termo",
    status_code=204,
)
def aceitar_consentimento(
    aceite: Aceite,
    gerir: Annotated[GerirConsentimento, Depends(obter_gerir_consentimento)],
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> Response:
    identificador = _identificador(identificador_anonimo)
    try:
        gerir.aceitar(identificador, aceite.versao)
    except VersaoDoTermoDesatualizada as erro:
        raise HTTPException(status_code=409, detail=str(erro)) from erro
    logger.info(
        "Consentimento aceito",
        extra={"evento": "consentimento_aceito", "versao_do_termo": aceite.versao},
    )
    return Response(status_code=204)


@roteador.delete(
    "/api/v1/consentimentos",
    tags=["consentimento"],
    summary="Revoga o consentimento",
    status_code=204,
)
def revogar_consentimento(
    gerir: Annotated[GerirConsentimento, Depends(obter_gerir_consentimento)],
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> Response:
    gerir.revogar(_identificador(identificador_anonimo))
    logger.info("Consentimento revogado", extra={"evento": "consentimento_revogado"})
    return Response(status_code=204)
