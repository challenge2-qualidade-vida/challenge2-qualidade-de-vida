"""Canário da base de receitas na API (spec 179)."""

from economia.api import canario
from economia.compartilhado.configuracao import obter_configuracao

PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"


def _pessoa_no_canario():
    import uuid

    from economia.receitas.aplicacao.esteira_de_receitas import variante_da_pessoa

    while True:
        identificador = str(uuid.uuid4())
        if variante_da_pessoa(identificador, 0.1) == "canario":
            return identificador


def test_sem_aliases_todos_leem_a_colecao_de_sempre():
    assert canario.colecao_e_variante(PESSOA, frozenset()) == (None, "producao")


def test_com_os_aliases_cada_pessoa_le_a_sua_variante():
    configuracao = obter_configuracao()
    aliases = frozenset({configuracao.alias_da_producao, configuracao.alias_do_canario})
    pessoa = _pessoa_no_canario()

    assert canario.colecao_e_variante(pessoa, aliases) == (
        configuracao.alias_do_canario,
        "canario",
    )
    assert canario.colecao_e_variante(None, aliases) == (
        configuracao.alias_da_producao,
        "producao",
    )


def test_aliases_sao_lidos_no_maximo_uma_vez_por_minuto_e_sem_qdrant_viram_vazio(
    monkeypatch,
):
    monkeypatch.setattr(canario, "_cache", canario._Aliases())
    leituras = []

    def ler():
        leituras.append(1)
        if len(leituras) > 1:
            raise ConnectionError("Qdrant fora")
        return frozenset({"a"})

    assert canario.aliases_existentes(lambda: 0.0, ler) == {"a"}
    assert canario.aliases_existentes(lambda: 30.0, ler) == {"a"}
    assert canario.aliases_existentes(lambda: 61.0, ler) == frozenset()
    assert len(leituras) == 2


def test_rota_marca_a_variante_no_registro_do_langfuse(monkeypatch):
    from contextlib import contextmanager

    from fastapi.testclient import TestClient

    from economia.api import app as modulo
    from economia.receitas.dominio.modelos import RespostaComFontes

    tags = []

    class Observador:
        @contextmanager
        def registrar(self, pergunta, pessoa=None, conversa=None, variante=None):
            tags.append(variante)

            class Registro:
                trace_id = None

                def falhar(self, *a):
                    pass

                def concluir(self, *a):
                    pass

            yield Registro()

    class Caso:
        limiar = 0.8
        variante = "canario"

        def responder(self, pergunta):
            return RespostaComFontes(texto="Não encontrei.", encontrou=False)

    modulo.app.dependency_overrides[modulo.obter_caso_de_uso] = lambda: Caso()
    modulo.app.dependency_overrides[modulo.obter_observador] = lambda: Observador()
    try:
        resposta = TestClient(modulo.app).post(
            "/api/v1/receitas/perguntas", json={"pergunta": "Tem receita com chuchu?"}
        )
    finally:
        modulo.app.dependency_overrides.clear()
    assert resposta.status_code == 200
    assert tags == ["canario"]


def test_caso_de_uso_le_a_colecao_da_variante(monkeypatch):
    from economia.api import app as modulo

    pedidas = []

    class Caso:
        pass

    monkeypatch.setattr(
        modulo,
        "_fabrica_do_caso_de_uso",
        lambda: lambda colecao=None: pedidas.append(colecao) or Caso(),
    )
    monkeypatch.setattr(
        canario,
        "colecao_e_variante",
        lambda identificador: ("alias_canario", "canario"),
    )
    caso = modulo.obter_caso_de_uso(PESSOA)
    assert (pedidas, caso.variante) == (["alias_canario"], "canario")
