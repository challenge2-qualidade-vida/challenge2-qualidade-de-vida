"""Rota da verificação de alegações (#82), com erros em Problem Details (RFC 9457).

Roda o orquestrador na requisição: Research → Analysis → Validation → Communication, com os
retornos do Validation. A resposta traz o veredito e o histórico das etapas.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException

from economia.api.auth import id_da_conta_logada
from economia.api.avaliacoes import emitir, obter_registro_de_respostas
from economia.api.consentimento import exigir_consentimento
from economia.api.dependencias import obter_verificar_alegacao
from economia.api.evidencias import RotaComProblemDetails
from economia.api.historico import guardar as guardar_no_historico
from economia.api.historico import obter_historico
from economia.api.modelos import (
    EtapaResposta,
    FonteDoVeredito,
    RequisicaoDaAlegacao,
    RespostaDaAlegacao,
    VereditoResposta,
)
from economia.compartilhado.infraestrutura.incidentes import (
    registrar_dependencia_indisponivel,
)
from economia.compartilhado.infraestrutura.prompts_langfuse import PromptIndisponivel
from economia.conversa.aplicacao.avaliar_resposta import RegistroDeRespostas
from economia.conversa.aplicacao.contas import HistoricoDeConversas
from economia.conversa.dominio.avaliacao_da_pessoa import AgenteAvaliado
from economia.conversa.dominio.identificadores import IdentificadorDaConversa
from economia.verificacao.aplicacao.verificar_alegacao import (
    ResultadoDaVerificacao,
    VerificarAlegacao,
)

logger = logging.getLogger(__name__)

INDISPONIVEL = "A verificação está indisponível agora. Tente de novo em instantes."


def _erros_de_indisponibilidade() -> tuple[type[BaseException], ...]:
    """Falhas do LLM, do Qdrant ou do Langfuse de prompts: o serviço está fora (regra 8)."""
    erros: list[type[BaseException]] = [
        ConnectionError,
        TimeoutError,
        PromptIndisponivel,
    ]
    try:
        import httpx

        erros.append(httpx.HTTPError)
    except ImportError:  # pragma: no cover - o httpx vem com o ollama e o qdrant-client
        pass
    try:
        from ollama import ResponseError

        erros.append(ResponseError)
    except ImportError:  # pragma: no cover
        pass
    try:
        from qdrant_client.http.exceptions import (
            ResponseHandlingException,
            UnexpectedResponse,
        )

        erros += [ResponseHandlingException, UnexpectedResponse]
    except ImportError:  # pragma: no cover
        pass
    return tuple(erros)


ERROS_DE_INDISPONIBILIDADE = _erros_de_indisponibilidade()

roteador = APIRouter(route_class=RotaComProblemDetails)


@contextmanager
def na_sessao(conversa: str | None) -> Iterator[None]:
    """Põe o trace da verificação na sessão da conversa, como na rota das receitas.

    A avaliação de ponta a ponta (spec 140) manda o mesmo `X-Conversa` em todas as alegações
    da execução e lê as notas do juiz pela sessão. Sem UUID válido, não há sessão.
    """
    identificador = IdentificadorDaConversa.ler(conversa)
    if identificador is None:
        yield
        return
    from langfuse import propagate_attributes

    with propagate_attributes(session_id=identificador.valor):
        yield


def para_a_resposta(resultado: ResultadoDaVerificacao) -> RespostaDaAlegacao:
    veredito = resultado.veredito
    return RespostaDaAlegacao(
        veredito=VereditoResposta(
            classificacao=(
                veredito.classificacao.value if veredito.classificacao else None
            ),
            mensagem=veredito.mensagem,
            fontes=[
                FonteDoVeredito(
                    titulo=f.titulo, instituicao=f.instituicao, ano=f.ano, url=f.url
                )
                for f in veredito.fontes
            ],
            aprovado_pela_validacao=veredito.aprovado_pela_validacao,
        ),
        retornos=resultado.retornos,
        historico=[
            EtapaResposta(
                agente=e.agente.value,
                entrada=e.entrada,
                saida=e.saida,
                segundos=e.segundos,
            )
            for e in resultado.historico
        ],
    )


@roteador.post(
    "/api/v1/verificacoes",
    response_model=RespostaDaAlegacao,
    tags=["verificação de alegações"],
    summary="Verifica uma alegação sobre alimentação",
    responses={503: {"description": INDISPONIVEL}},
    dependencies=[Depends(exigir_consentimento)],
)
def verificar_alegacao(
    requisicao: RequisicaoDaAlegacao,
    caso_de_uso: Annotated[VerificarAlegacao, Depends(obter_verificar_alegacao)],
    respostas: Annotated[RegistroDeRespostas, Depends(obter_registro_de_respostas)],
    historico: Annotated[HistoricoDeConversas, Depends(obter_historico)],
    conta_id: Annotated[str | None, Depends(id_da_conta_logada)],
    conversa: Annotated[
        str | None,
        Header(alias="X-Conversa", description="UUID v4 da conversa"),
    ] = None,
) -> RespostaDaAlegacao:
    """Veredito da alegação no perfil de leitura pedido, com as etapas de cada agente.

    A classificação diz o quanto a base de evidências cobre a alegação, não se ela é
    verdadeira. Sem análise aprovada, o veredito diz que não foi possível concluir (RN11).
    """
    try:
        with na_sessao(conversa):
            resultado = caso_de_uso.executar(requisicao.alegacao, requisicao.perfil)
    except ERROS_DE_INDISPONIBILIDADE as erro:
        registrar_dependencia_indisponivel(erro, "verificacao.alegacao")
        raise HTTPException(status_code=503, detail=INDISPONIVEL) from erro
    saida = para_a_resposta(resultado)
    saida.id_da_resposta = emitir(
        respostas, AgenteAvaliado.VERIFICACAO, requisicao.alegacao
    )
    guardar_no_historico(
        historico,
        conta_id,
        AgenteAvaliado.VERIFICACAO.value,
        requisicao.alegacao,
        saida.veredito.mensagem,
        {"veredito": saida.model_dump(mode="json")},
    )
    return saida
