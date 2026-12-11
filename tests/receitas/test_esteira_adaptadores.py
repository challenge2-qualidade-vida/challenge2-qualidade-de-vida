"""Adaptadores da esteira do retreino: GitHub, aliases do Qdrant e decisões (spec 179)."""

import io
import json
import urllib.error

import pytest

from economia.receitas.aplicacao import esteira_de_receitas as esteira
from economia.receitas.infraestrutura.revisao_github import (
    FalhaNoGitHub,
    RevisaoNoGitHub,
)
from tests.bdd.test_dag_extracao_receitas import QdrantFalso


class _Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False


def _github(respostas):
    pedidos = []

    def abrir(pedido, timeout=None):
        pedidos.append(pedido)
        resposta = respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return _Resposta(json.dumps(resposta).encode())

    return RevisaoNoGitHub("token-ficticio", "equipe/repo", abrir=abrir), pedidos


def test_pr_sai_num_commit_so_a_partir_da_develop():
    github, pedidos = _github(
        [
            {"object": {"sha": "topo"}},
            {"tree": {"sha": "arvore-base"}},
            {"sha": "arvore"},
            {"sha": "commit"},
            {"ref": "refs/heads/feat/9-x"},
            {"number": 12, "html_url": "https://github.test/pr/12"},
            [],
        ]
    )

    link = github.abrir_pr(
        "feat/9-x",
        {"b.json": "{}", "a.json": "{}"},
        "msg",
        "título",
        "corpo",
        ["dados"],
    )

    assert link == "https://github.test/pr/12"
    caminhos = [p.full_url.split("/repos/equipe/repo")[1] for p in pedidos]
    assert caminhos == [
        "/git/ref/heads/develop",
        "/git/commits/topo",
        "/git/trees",
        "/git/commits",
        "/git/refs",
        "/pulls",
        "/issues/12/labels",
    ]
    arvore = json.loads(pedidos[2].data)
    assert [i["path"] for i in arvore["tree"]] == ["a.json", "b.json"]
    assert json.loads(pedidos[3].data)["parents"] == ["topo"]
    assert pedidos[0].get_header("Authorization") == "Bearer token-ficticio"


def test_pr_aberto_procura_pelo_final_do_ramo_e_issue_devolve_o_numero():
    github, _ = _github(
        [
            [{"head": {"ref": "feat/7-receitas-web-abc"}, "html_url": "https://pr/7"}],
            [],
            {"number": 33},
        ]
    )
    assert github.pr_aberto("-receitas-web-abc") == "https://pr/7"
    assert github.pr_aberto("-receitas-web-xyz") is None
    assert github.abrir_issue("t", "c", ["llmops"]) == 33


def test_github_sem_token_ou_recusando_explica_sem_mostrar_o_token():
    with pytest.raises(FalhaNoGitHub, match="GITHUB_TOKEN_RETREINO"):
        RevisaoNoGitHub("", "equipe/repo")
    github, _ = _github([urllib.error.HTTPError("u", 403, "x", {}, None)])
    with pytest.raises(FalhaNoGitHub, match="403") as erro:
        github.abrir_issue("t", "c", [])
    assert "token-ficticio" not in str(erro.value)


def test_aliases_trocam_de_colecao_e_somem():
    from economia.receitas.infraestrutura.aliases_qdrant import AliasesDoQdrant

    qdrant = QdrantFalso()
    aliases = AliasesDoQdrant(qdrant)
    aliases.apontar("canario", "c1")
    aliases.apontar("canario", "c2")
    assert aliases.colecao_do_alias("canario") == "c2"
    aliases.remover("canario")
    aliases.remover("canario")
    assert aliases.colecao_do_alias("canario") is None


def test_decisoes_da_promocao_e_do_canario():
    assert esteira.decidir_promocao("c", True, None, "p").acao == "canario"
    assert esteira.decidir_promocao("c", False, None, "p").acao == "barrar"
    assert esteira.decidir_promocao("c", True, "c", "p").acao == "nada"
    producao = esteira.SinaisDaVariante(100, 0.8, 0.9)
    assert (
        esteira.decidir_canario(producao, esteira.SinaisDaVariante(50, 0.8, 0.7)).acao
        == "voltar"
    )
    assert (
        esteira.decidir_canario(producao, esteira.SinaisDaVariante(50, 0.78, 0.85)).acao
        == "manter"
    )
    assert esteira.variante_da_pessoa(None, 0.5) == esteira.PRODUCAO
    assert esteira.variante_da_pessoa("x", 0) == esteira.PRODUCAO


def test_sinais_por_variante_junta_traces_e_notas():
    sinais = esteira.sinais_por_variante(
        [("t1", "producao"), ("t2", "producao"), ("t3", "canario")],
        {"t1": {"encontrou": 1.0}, "t2": {"encontrou": 0.0, "fidelidade": 0.5}},
    )
    assert sinais["producao"] == esteira.SinaisDaVariante(2, 0.5, 0.5)
    assert sinais["canario"] == esteira.SinaisDaVariante(1, None, None)


def test_pedido_invalido_para_a_busca():
    with pytest.raises(esteira.PedidoInvalido):
        esteira.lacunas_do_pedido({"modo": "indexar"})
    with pytest.raises(esteira.PedidoInvalido):
        esteira.lacunas_do_pedido({"lacunas": [{"alimentos": []}]})


def test_extracao_descarta_falha_de_rede_e_receita_repetida():
    from tests.bdd.test_dag_extracao_receitas import PAGINA_COM_RECEITA, LeitorFalso

    class LeitorComFalha(LeitorFalso):
        def ler(self, url):
            if url.endswith("quebrada"):
                raise TimeoutError
            return super().ler(url)

    resultado = esteira.extrair(
        [
            {"url": "https://a.test/1"},
            {"url": "https://a.test/1"},
            {"url": "https://a.test/quebrada"},
        ],
        LeitorComFalha(PAGINA_COM_RECEITA),
        "2026-12-10",
    )
    assert len(resultado.receitas) == 1
    assert [d["motivo"] for d in resultado.descartes] == [
        "receita repetida",
        "falha: TimeoutError",
    ]


def test_revisao_sem_receitas_nao_abre_nada():
    assert esteira.abrir_revisao([], [], None).motivo == "sem receitas extraídas"
