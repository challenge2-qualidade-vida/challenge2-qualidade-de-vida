"""Contrato dos prompts do prompt management do Langfuse (spec 29).

Os prompts ficam só no Langfuse. Estes testes buscam as versões `latest` e `production` de cada
prompt e conferem o que o código espera encontrar nelas: as variáveis que ele preenche e os
campos que ele lê da resposta do LLM. Assim, uma versão nova que quebra o código é pega antes
de receber o rótulo `production`.

Rodam com as chaves do `.env` (`pytest -m langfuse`) e são pulados sem elas.
"""

import pytest

from economia.compartilhado.configuracao import Configuracao
from economia.compartilhado.infraestrutura.contratos_dos_prompts import (
    CONTRATOS,
    trechos_que_faltam,
)
from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
    criar_cliente,
)

pytestmark = pytest.mark.langfuse

ROTULOS = ("latest", "production")


@pytest.fixture(scope="module")
def langfuse():
    cliente = criar_cliente(Configuracao())
    if cliente is None:
        pytest.skip("sem LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY no .env")
    return cliente


def _prompt(langfuse, nome, rotulo):
    try:
        return langfuse.get_prompt(nome, label=rotulo, cache_ttl_seconds=0)
    except Exception as erro:
        raise AssertionError(f"{nome}@{rotulo} não está no Langfuse: {erro}") from erro


@pytest.mark.parametrize("rotulo", ROTULOS)
@pytest.mark.parametrize("nome", sorted(CONTRATOS))
def test_prompt_cumpre_o_contrato(langfuse, nome, rotulo):
    prompt = _prompt(langfuse, nome, rotulo)

    faltando = trechos_que_faltam(nome, prompt.prompt)
    assert not faltando, f"{nome}@{rotulo} (v{prompt.version}) sem {faltando}"


def test_prompt_estruturado_pede_os_trechos_usados(langfuse):
    """Com a resposta estruturada ligada, o prompt configurado precisa pedir `trechos_usados`."""
    from economia.compartilhado.infraestrutura.prompts_langfuse import resolver

    configuracao = Configuracao()
    if not configuracao.resposta_estruturada:
        pytest.skip("a resposta estruturada está desligada na configuração")
    nome, rotulo = resolver("miau-ricio", configuracao.prompt_de_resposta)
    assert "trechos_usados" in _prompt(langfuse, nome, rotulo).prompt


def test_versao_estruturada_v2_pede_os_trechos_usados(langfuse):
    prompt = _prompt(langfuse, "miau-ricio/resposta_com_fontes", "v2")
    assert "trechos_usados" in prompt.prompt
