"""Passos dos cenários do endpoint do RAG (specs/24-endpoint-rag/cenarios.feature)."""

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenario, then, when

from economia.api.app import INDISPONIVEL, app, obter_caso_de_uso
from economia.receitas.aplicacao.indexar_base import indexar, montar_trechos
from economia.receitas.aplicacao.responder_pergunta import (
    AVISO_DE_PRECO,
    NAO_ENCONTREI,
    ResponderPergunta,
)
from economia.receitas.dominio.modelos import Documento, Fonte, Secao

FEATURE = "24-endpoint-rag/cenarios.feature"


@scenario(FEATURE, "Pergunta respondida com as fontes")
def test_pergunta_respondida():
    pass


@scenario(FEATURE, "Pergunta sem informação na base")
def test_pergunta_sem_informacao():
    pass


@scenario(FEATURE, "Pergunta de preço recebe o aviso")
def test_pergunta_de_preco():
    pass


@scenario(FEATURE, "Pergunta vazia é recusada")
def test_pergunta_vazia():
    pass


@scenario(FEATURE, "Serviço do RAG fora do ar")
def test_servico_fora_do_ar():
    pass


@scenario(FEATURE, "A resposta mostra os trechos recuperados com o score")
def test_trechos_recuperados():
    pass


@scenario(
    FEATURE, "Sem receita com todos os ingredientes, a resposta sugere as mais próximas"
)
def test_sugere_receitas_proximas():
    pass


@pytest.fixture
def cliente(contexto):
    def caso_de_uso():
        if "caso" in contexto:
            return contexto["caso"]
        if contexto.get("fora_do_ar"):
            return _CasoQueFalha()
        return ResponderPergunta(
            contexto["gerador"],
            contexto["repositorio"],
            contexto["llm"],
            prompt_do_sistema="sistema",
            limiar=contexto["limiar"],
        )

    app.dependency_overrides[obter_caso_de_uso] = caso_de_uso
    yield TestClient(app)
    app.dependency_overrides.clear()


class _CasoQueFalha:
    def responder(self, pergunta):
        raise ConnectionError("Qdrant fora do ar")


@given(parsers.parse('que a base contém a orientação "{titulo}" da "{instituicao}"'))
def base_com_orientacao(contexto, titulo, instituicao):
    documento = Documento(
        documento_id="orientacao-teste",
        titulo=titulo,
        secoes=(
            Secao(
                titulo=titulo,
                paragrafos=(
                    "Para conservar folhas, guarde na geladeira em saco fechado.",
                ),
            ),
        ),
        fonte=Fonte(
            titulo=titulo, instituicao=instituicao, ano=2020, url="https://exemplo.org"
        ),
    )
    trechos, _ = montar_trechos([], [documento])
    indexar(trechos, contexto["gerador"], contexto["repositorio"])


@given("que o banco vetorial está fora do ar")
def banco_fora_do_ar(contexto):
    contexto["fora_do_ar"] = True


@when(parsers.parse('eu envio a pergunta "{pergunta}" para a API'))
def enviar(contexto, cliente, pergunta):
    contexto["http"] = cliente.post(
        "/api/v1/receitas/perguntas", json={"pergunta": pergunta}
    )


@then("a API responde com sucesso")
def sucesso(contexto):
    assert contexto["http"].status_code == 200, contexto["http"].text


@then("a resposta foi encontrada na base")
def encontrada(contexto):
    assert contexto["http"].json()["encontrou"] is True


@then(parsers.parse('a fonte {numero:d} da resposta é "{titulo}"'))
def fonte(contexto, numero, titulo):
    fontes = contexto["http"].json()["fontes"]
    assert fontes[numero - 1]["numero"] == numero
    assert fontes[numero - 1]["titulo"] == titulo
    assert fontes[numero - 1]["url"] == "https://exemplo.org"


@then("a resposta diz que não encontrou a informação")
def nao_encontrou(contexto):
    corpo = contexto["http"].json()
    assert corpo["encontrou"] is False
    assert corpo["texto"] == NAO_ENCONTREI


@then("a resposta não tem fontes")
def sem_fontes(contexto):
    assert contexto["http"].json()["fontes"] == []


@then("a resposta traz o aviso de preço")
def aviso(contexto):
    assert contexto["http"].json()["texto"] == AVISO_DE_PRECO


@then("a API recusa a pergunta como inválida")
def invalida(contexto):
    assert contexto["http"].status_code == 422


@then("a API responde que o Miau-ricio está indisponível")
def indisponivel(contexto):
    assert contexto["http"].status_code == 503
    assert contexto["http"].json()["detail"] == INDISPONIVEL


@then(
    parsers.parse(
        'a resposta lista o trecho "{titulo}" com o score e marcado como fonte {numero:d}'
    )
)
def trecho_recuperado(contexto, titulo, numero):
    [trecho] = contexto["http"].json()["trechos_recuperados"]
    assert trecho["titulo"] == titulo
    assert 0 < trecho["score"] <= 1
    assert trecho["acima_do_limiar"] is True
    assert trecho["fonte"] == numero


@then("a resposta informa o limiar usado")
def limiar_informado(contexto):
    assert contexto["http"].json()["limiar"] == contexto["limiar"]


class _LLMQueNaoAcha:
    """Não acha receita com todos os ingredientes; só interpreta a pergunta."""

    def gerar(self, sistema, mensagem):
        return "NAO_ENCONTRADO"

    def gerar_json(self, sistema, mensagem, esquema):
        return {"ingredientes_pt": ["arroz", "bife", "ovo"], "ingredientes_en": []}


class _BuscaFixa:
    def __init__(self, recuperados):
        self.recuperados = recuperados

    def buscar(self, vetor, limite, tipo=None):
        return self.recuperados[:limite]


@given(
    parsers.parse(
        'que a base contém as receitas "{a}" com "{ingrediente_a}" '
        'e "{b}" com "{ingrediente_b}"'
    )
)
def base_com_receitas(contexto, a, ingrediente_a, b, ingrediente_b):
    from economia.receitas.dominio.modelos import TipoDeTrecho, Trecho, TrechoRecuperado

    def receita(titulo, ingrediente, score):
        return TrechoRecuperado(
            Trecho(
                id=titulo,
                tipo=TipoDeTrecho.RECEITA,
                documento_id=titulo,
                titulo=titulo,
                texto=titulo,
                conteudo=f"# {titulo}\n\nIngredientes:\n- 1 {ingrediente}\n\n"
                "Modo de preparo:\nMisture e sirva.",
                fonte=Fonte(
                    titulo="Receitas de teste", instituicao="Exemplo", ano=2020
                ),
                ingredientes=(f"1 {ingrediente}",),
            ),
            score,
        )

    contexto["recuperados"] = [
        receita(a, ingrediente_a, 0.9),
        receita(b, ingrediente_b, 0.8),
    ]


@given("que o LLM não acha na base uma receita com todos os ingredientes")
def llm_nao_acha(contexto):
    contexto["caso"] = ResponderPergunta(
        contexto["gerador"],
        _BuscaFixa(contexto["recuperados"]),
        _LLMQueNaoAcha(),
        prompt_do_sistema="sistema",
        limiar=0.5,
        prompt_de_extracao="extrair",
    )


@then("a resposta diz que não encontrou uma receita com todos os ingredientes")
def nao_encontrou_completa(contexto):
    corpo = contexto["http"].json()
    assert corpo["encontrou"] is False
    assert corpo["fontes"] == []
    assert corpo["texto"].startswith(
        "Não encontrei na base de conhecimento uma receita com arroz, bife e ovo juntos."
    )


@then(parsers.parse('a resposta sugere "{a}" e "{b}", com a fonte de cada uma'))
def sugere(contexto, a, b):
    sugestoes = contexto["http"].json()["sugestoes"]
    assert [s["titulo"] for s in sugestoes] == [a, b]
    assert all("Receitas de teste" in s["fonte"] for s in sugestoes)
    assert sugestoes[0]["usa"] == ["ovo"]


@then("cada sugestão traz o modo de preparo da receita")
def modo_de_preparo(contexto):
    for sugestao in contexto["http"].json()["sugestoes"]:
        assert sugestao["receita"].startswith("Ingredientes:")
        assert "Modo de preparo:\nMisture e sirva." in sugestao["receita"]
