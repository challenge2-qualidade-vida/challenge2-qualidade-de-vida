"""Eventos de log dos incidentes do runbook (H3, spec 180).

Cada incidente do [runbook](../../../../docs/processo/runbook.md) tem um evento estável no
log JSON, para o painel P4 e o alerta A5 do Grafana + Loki ([grafana-loki.md]) e para quem
investiga com `kubectl logs`. Aqui fica a classificação de uma falha numa dependência: qual
dependência caiu, a partir da exceção (e das causas dela), sem endereços nem mensagens.
"""

import errno
import logging
from collections.abc import Iterator
from urllib.parse import urlparse

from economia.compartilhado.configuracao import Configuracao, obter_configuracao

logger = logging.getLogger(__name__)

DEPENDENCIA_DESCONHECIDA = "desconhecida"

# módulo da exceção → dependência
_MODULOS = (
    ("ollama", "ollama"),
    ("qdrant_client", "qdrant"),
    ("redis", "redis"),
    ("rq", "redis"),
    ("sqlalchemy", "postgres"),
    ("psycopg", "postgres"),
    ("langfuse", "langfuse"),
)


def _cadeia(erro: BaseException) -> Iterator[BaseException]:
    """A exceção e as causas dela (`raise ... from` e o contexto), sem repetir."""
    vistos: set[int] = set()
    atual: BaseException | None = erro
    while atual is not None and id(atual) not in vistos:
        vistos.add(id(atual))
        yield atual
        atual = atual.__cause__ or atual.__context__


def _porta_e_host(url: str) -> tuple[str | None, int | None]:
    partes = urlparse(url)
    return partes.hostname, partes.port


def _pela_url(erro: BaseException, configuracao: Configuracao) -> str | None:
    """Erros do httpx (usado pelo cliente do Ollama e do Qdrant) trazem o pedido: o
    endereço diz qual dependência não respondeu."""
    try:
        # no httpx, `request` é uma propriedade que levanta RuntimeError quando não há pedido
        pedido = getattr(erro, "_request", None) or getattr(erro, "request", None)
    except RuntimeError:
        pedido = None
    url = getattr(pedido, "url", None)
    if url is None:
        return None
    alvo = (getattr(url, "host", None), getattr(url, "port", None))
    for nome, configurada in (
        ("ollama", configuracao.ollama_url),
        ("qdrant", configuracao.qdrant_url),
    ):
        if alvo == _porta_e_host(configurada):
            return nome
    return None


def dependencia_do_erro(
    erro: BaseException, configuracao: Configuracao | None = None
) -> str:
    """`ollama`, `qdrant`, `redis`, `postgres`, `langfuse`, `disco` ou `desconhecida`."""
    from economia.compartilhado.infraestrutura.prompts_langfuse import (
        PromptIndisponivel,
    )

    configuracao = configuracao or obter_configuracao()
    for elo in _cadeia(erro):
        if isinstance(elo, PromptIndisponivel):
            return "langfuse"
        if isinstance(elo, OSError) and elo.errno == errno.ENOSPC:
            return "disco"
        pela_url = _pela_url(elo, configuracao)
        if pela_url:
            return pela_url
        modulo = type(elo).__module__ or ""
        for prefixo, dependencia in _MODULOS:
            if modulo == prefixo or modulo.startswith(f"{prefixo}."):
                return dependencia
    return DEPENDENCIA_DESCONHECIDA


def registrar_dependencia_indisponivel(
    erro: BaseException, operacao: str, configuracao: Configuracao | None = None
) -> str:
    """Log ERROR `dependencia_indisponivel` (P4, A5). Devolve a dependência classificada."""
    dependencia = dependencia_do_erro(erro, configuracao)
    logger.error(
        "Dependência indisponível: %s em %s",
        dependencia,
        operacao,
        exc_info=erro,
        extra={
            "evento": "dependencia_indisponivel",
            "dependencia": dependencia,
            "operacao": operacao,
            "tipo_do_erro": type(erro).__name__,
        },
    )
    return dependencia
