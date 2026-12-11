"""Histórico de conversas da pessoa logada, por 3 dias (RN41, fase 2b).

As rotas dos agentes chamam `guardar` com o id da conta do token de acesso. Sem login, nada é
guardado. Uma falha ao guardar não muda a resposta da pessoa: fica só o aviso no log.
"""

import logging
from datetime import datetime
from functools import cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from economia.api.auth import exigir_conta
from economia.api.evidencias import RotaComProblemDetails
from economia.compartilhado.configuracao import obter_configuracao
from economia.conversa.aplicacao.contas import HistoricoDeConversas

logger = logging.getLogger(__name__)

roteador = APIRouter(route_class=RotaComProblemDetails)


@cache
def obter_historico() -> HistoricoDeConversas:
    from economia.conversa.infraestrutura.repositorios_postgres import (
        RepositorioDoHistoricoPostgres,
    )

    return HistoricoDeConversas(
        RepositorioDoHistoricoPostgres.criar_do_banco(obter_configuracao().database_url)
    )


def guardar(
    historico: HistoricoDeConversas,
    conta_id: str | None,
    agente: str,
    pergunta: str,
    resposta: str,
    dados: dict[str, Any],
) -> None:
    if conta_id is None:
        return
    try:
        historico.guardar(conta_id, agente, pergunta, resposta, dados)
    except Exception:
        logger.warning(
            "Não foi possível guardar a conversa no histórico",
            exc_info=True,
            extra={"evento": "historico_nao_guardado", "agente": agente},
        )


class MensagemDoHistoricoResposta(BaseModel):
    id: str | None
    agente: str
    pergunta: str
    resposta: str
    criada_em: datetime
    expira_em: datetime
    dados: dict[str, Any]


@roteador.get(
    "/api/v1/historico",
    tags=["conta"],
    summary="As conversas dos últimos 3 dias, da mais nova para a mais antiga",
)
def listar_historico(
    conta_id: Annotated[str, Depends(exigir_conta)],
    historico: Annotated[HistoricoDeConversas, Depends(obter_historico)],
) -> list[MensagemDoHistoricoResposta]:
    return [
        MensagemDoHistoricoResposta(
            id=m.id,
            agente=m.agente,
            pergunta=m.pergunta,
            resposta=m.resposta,
            criada_em=m.criada_em,
            expira_em=m.expira_em,
            dados=m.dados,
        )
        for m in historico.listar(conta_id)
    ]


@roteador.delete(
    "/api/v1/historico", tags=["conta"], summary="Apaga o histórico", status_code=204
)
def apagar_historico(
    conta_id: Annotated[str, Depends(exigir_conta)],
    historico: Annotated[HistoricoDeConversas, Depends(obter_historico)],
) -> Response:
    historico.apagar(conta_id)
    return Response(status_code=204)
