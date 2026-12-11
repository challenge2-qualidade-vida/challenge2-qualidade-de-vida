"""Classificação das falhas de dependência nos eventos do runbook (H3, spec 180)."""

import errno
import logging

import pytest

from economia.compartilhado.configuracao import Configuracao
from economia.compartilhado.infraestrutura.incidentes import (
    dependencia_do_erro,
    registrar_dependencia_indisponivel,
)
from economia.compartilhado.infraestrutura.prompts_langfuse import PromptIndisponivel

CONFIGURACAO = Configuracao(
    _env_file=None,
    ollama_url="http://ollama:11434",
    qdrant_url="http://qdrant:6333",
)


def _httpx(url):
    import httpx

    return httpx.ConnectError("recusada", request=httpx.Request("POST", url))


@pytest.mark.parametrize(
    ("erro", "dependencia"),
    [
        (_httpx("http://ollama:11434/api/chat"), "ollama"),
        (_httpx("http://qdrant:6333/collections/x/points/query"), "qdrant"),
        (PromptIndisponivel("sem cópia"), "langfuse"),
        (OSError(errno.ENOSPC, "No space left on device"), "disco"),
        (ValueError("outra coisa"), "desconhecida"),
    ],
    ids=["ollama", "qdrant", "langfuse", "disco", "desconhecida"],
)
def test_classifica_a_dependencia_pela_excecao(erro, dependencia):
    assert dependencia_do_erro(erro, CONFIGURACAO) == dependencia


def test_classifica_pelo_modulo_e_pela_causa():
    import redis

    def falhar():
        try:
            raise redis.ConnectionError("fora do ar")
        except redis.ConnectionError as erro:
            raise RuntimeError("falha no agente") from erro

    with pytest.raises(RuntimeError) as capturado:
        falhar()
    assert dependencia_do_erro(capturado.value, CONFIGURACAO) == "redis"


def test_httpx_sem_pedido_nao_quebra_a_classificacao():
    import httpx

    assert dependencia_do_erro(httpx.ConnectError("sem pedido"), CONFIGURACAO) == (
        "desconhecida"
    )


def test_registra_o_evento_sem_o_endereco(caplog):
    with caplog.at_level(logging.ERROR):
        dependencia = registrar_dependencia_indisponivel(
            _httpx("http://ollama:11434/api/chat"), "miau-ricio.pergunta", CONFIGURACAO
        )

    [registro] = [
        r
        for r in caplog.records
        if getattr(r, "evento", "") == "dependencia_indisponivel"
    ]
    assert dependencia == "ollama"
    assert (registro.dependencia, registro.operacao, registro.tipo_do_erro) == (
        "ollama",
        "miau-ricio.pergunta",
        "ConnectError",
    )
    assert "11434" not in registro.getMessage()
