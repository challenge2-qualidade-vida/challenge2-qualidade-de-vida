"""Sessão do trace da verificação pelo cabeçalho X-Conversa (spec 140)."""

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from economia.api.verificacoes import na_sessao
from economia.compartilhado.configuracao import Configuracao
from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
    criar_cliente,
)

CONVERSA = "7c9e6679-7425-40de-944b-e07fc1f90ae7"


@pytest.fixture(scope="module")
def exportador():
    return InMemorySpanExporter()


@pytest.fixture(scope="module")
def langfuse(exportador):
    configuracao = Configuracao(
        _env_file=None,
        langfuse_public_key="pk-lf-teste-sessao-verificacao",
        langfuse_secret_key="sk-lf-teste-sessao-verificacao",
        langfuse_base_url="http://127.0.0.1:9",
    )
    return criar_cliente(configuracao, span_exporter=exportador)


def _sessao_do_trace(langfuse, exportador, conversa):
    exportador.clear()
    with (
        na_sessao(conversa),
        langfuse.start_as_current_observation(name="verificacao.alegacao"),
    ):
        pass
    langfuse.flush()
    [span] = [
        s for s in exportador.get_finished_spans() if s.name == "verificacao.alegacao"
    ]
    return dict(span.attributes).get("session.id")


def test_conversa_valida_vira_a_sessao_do_trace(langfuse, exportador):
    assert _sessao_do_trace(langfuse, exportador, CONVERSA) == CONVERSA


@pytest.mark.parametrize("conversa", [None, "", "nao-e-uuid"])
def test_sem_uuid_valido_nao_ha_sessao(langfuse, exportador, conversa):
    assert _sessao_do_trace(langfuse, exportador, conversa) is None
