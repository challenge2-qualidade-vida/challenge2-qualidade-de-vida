"""Avaliação das receitas pela API (spec 140): a API de verdade, com um caso de uso falso."""

import pytest
from fastapi.testclient import TestClient

from economia.api.app import app, obter_caso_de_uso
from economia.compartilhado.infraestrutura.cliente_http import (
    ApiIndisponivel,
    postar_json,
)
from economia.receitas.aplicacao.avaliacao import Esperado, PerguntaDeAvaliacao
from economia.receitas.aplicacao.avaliacao_respostas import avaliar_pergunta
from economia.receitas.aplicacao.responder_pergunta import NAO_ENCONTREI
from economia.receitas.dominio.modelos import (
    Fonte,
    RespostaComFontes,
    TipoDeTrecho,
    Trecho,
    TrechoRecuperado,
)
from economia.receitas.infraestrutura.responder_pela_api import (
    ResponderPelaApi,
    converter,
)

SESSAO = "7c9e6679-7425-40de-944b-e07fc1f90ae7"


def _trecho(documento, secao=None, titulo="Bolo de cenoura"):
    return Trecho(
        id=f"{documento}-1",
        tipo=TipoDeTrecho.RECEITA,
        documento_id=documento,
        titulo=titulo,
        texto="t",
        conteudo="Bata os ovos e a cenoura.",
        fonte=Fonte(titulo="afrodite.json", instituicao="GitHub"),
        secao=secao,
    )


ESPERADO = _trecho("afrodite:bolo", secao="Modo de preparo")
OUTRO = _trecho("afrodite:omelete", titulo="Omelete")


@pytest.fixture
def api():
    """Cliente da API com o caso de uso trocado; guarda os cabeçalhos recebidos."""
    estado = {"resposta": None, "cabecalhos": []}

    class Caso:
        limiar = 0.8

        def responder(self, pergunta):
            return estado["resposta"]

    app.dependency_overrides[obter_caso_de_uso] = Caso
    cliente = TestClient(app)

    def enviar(url, corpo, cabecalhos):
        estado["cabecalhos"].append(dict(cabecalhos))
        resposta = cliente.post(
            "/api/v1/receitas/perguntas", json=corpo, headers=cabecalhos
        )
        resposta.raise_for_status()
        return resposta.json()

    estado["enviar"] = enviar
    yield estado
    app.dependency_overrides.clear()


def _pergunta(comportamento="responder"):
    return PerguntaDeAvaliacao(
        id="r01",
        pergunta="Como faço bolo de cenoura?",
        categoria="receita_pt",
        esperados=(Esperado(documento_id="afrodite:bolo", secao="Modo de preparo"),)
        if comportamento == "responder"
        else (),
        comportamento=comportamento,
    )


def test_resposta_com_a_fonte_esperada_da_as_mesmas_metricas_da_cli(api):
    resposta = RespostaComFontes(
        texto="Bata os ovos [1].",
        encontrou=True,
        trechos=(TrechoRecuperado(ESPERADO, 0.9),),
        fontes=(ESPERADO.fonte,),
        recuperados=(TrechoRecuperado(OUTRO, 0.92), TrechoRecuperado(ESPERADO, 0.9)),
    )
    api["resposta"] = resposta
    pela_api = ResponderPelaApi("http://teste", sessao=SESSAO, enviar=api["enviar"])
    relogio = iter([0.0, 1.0, 0.0, 1.0])

    r_api = avaliar_pergunta(_pergunta(), pela_api.responder, lambda: next(relogio))
    r_cli = avaliar_pergunta(_pergunta(), lambda p: resposta, lambda: next(relogio))

    assert (r_api.obtido, r_api.fonte_esperada, r_api.hit) == ("responder", True, 1)
    assert (
        r_api.obtido,
        r_api.fonte_esperada,
        r_api.hit,
        r_api.documentos_citados,
    ) == (
        r_cli.obtido,
        r_cli.fonte_esperada,
        r_cli.hit,
        r_cli.documentos_citados,
    )


def test_recusa_pela_api_conta_como_recusa_correta(api):
    api["resposta"] = RespostaComFontes(texto=NAO_ENCONTREI, encontrou=False)
    pela_api = ResponderPelaApi("http://teste", enviar=api["enviar"])

    r = avaliar_pergunta(_pergunta("nao_encontrar"), pela_api.responder)

    assert (r.esperado, r.obtido, r.acertou) == ("nao_encontrar", "nao_encontrar", True)


def test_todas_as_perguntas_vao_na_mesma_sessao(api):
    api["resposta"] = RespostaComFontes(texto=NAO_ENCONTREI, encontrou=False)
    pela_api = ResponderPelaApi("http://teste/", sessao=SESSAO, enviar=api["enviar"])

    for _ in range(3):
        pela_api.responder("pergunta")

    assert [c["X-Conversa"] for c in api["cabecalhos"]] == [SESSAO] * 3
    assert pela_api.url == "http://teste/api/v1/receitas/perguntas"


def test_trechos_usados_vem_na_ordem_da_fonte():
    dados = {
        "texto": "x",
        "encontrou": True,
        "trechos_recuperados": [
            {"posicao": 1, "titulo": "A", "tipo": "conhecimento", "origem": "Guia",
             "documento_id": "guia", "secao": "1", "score": 0.9, "fonte": 2},
            {"posicao": 2, "titulo": "B", "tipo": "receita", "origem": "afrodite.json",
             "documento_id": "afrodite:b", "secao": None, "score": 0.8, "fonte": 1},
            {"posicao": 3, "titulo": "C", "tipo": "receita", "origem": "afrodite.json",
             "score": 0.7, "fonte": None},
        ],
    }  # fmt: skip

    resposta = converter(dados)

    assert [t.trecho.documento_id for t in resposta.trechos] == ["afrodite:b", "guia"]
    assert [t.score for t in resposta.recuperados] == [0.9, 0.8, 0.7]
    assert resposta.recuperados[2].trecho.documento_id == ""


def test_api_fora_do_ar_da_erro_claro():
    with pytest.raises(ApiIndisponivel, match="não respondeu"):
        postar_json("http://127.0.0.1:9/api/v1/receitas/perguntas", {}, tempo_limite=2)
