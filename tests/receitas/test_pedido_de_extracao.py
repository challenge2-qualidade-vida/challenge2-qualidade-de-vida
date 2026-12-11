"""Pedido de extração a partir de um 👎 e o disparo da DAG do retreino (spec 180, fase 2c)."""

import io
import json
import urllib.error
from datetime import date

import pytest

from economia.receitas.aplicacao.pedir_extracao import PedirExtracaoPorAvaliacao
from economia.receitas.dominio.pedido_de_extracao import (
    MAXIMO_DE_ALIMENTOS_NA_LACUNA,
    Lacuna,
    PedidoDeExtracao,
    alimentos_do_texto,
    pedido_por_avaliacao_negativa,
)
from economia.receitas.infraestrutura.catalogo_taco import CatalogoTaco
from economia.receitas.infraestrutura.disparador_airflow import (
    DisparadorAirflow,
    FalhaNoAirflow,
)

CATALOGO = CatalogoTaco()
DIA = date(2026, 12, 10)


def test_alimentos_do_texto_ficam_com_o_nome_principal_sem_repetir():
    assert alimentos_do_texto(
        "Tem receita com chuchu e abobrinha?", CATALOGO.alimentos()
    ) == ("abobrinha", "chuchu")


def test_texto_sem_alimento_nao_tem_lacuna():
    assert alimentos_do_texto("Me dá uma receita", CATALOGO.alimentos()) == ()
    assert (
        pedido_por_avaliacao_negativa("Me dá uma receita", None, CATALOGO.alimentos())
        is None
    )


def test_lacuna_tem_no_maximo_cinco_alimentos():
    texto = "arroz feijão chuchu abobrinha cenoura batata alface tomate"
    assert len(alimentos_do_texto(texto, CATALOGO.alimentos())) == (
        MAXIMO_DE_ALIMENTOS_NA_LACUNA
    )


def test_comentario_entra_na_busca_dos_alimentos():
    pedido = pedido_por_avaliacao_negativa(
        "Não achei o que queria", "torta de chuchu", CATALOGO.alimentos()
    )
    assert pedido.conf() == {
        "modo": "extrair",
        "motivo": ["avaliacao_negativa"],
        "lacunas": [
            {
                "alimentos": ["chuchu"],
                "perguntas": 1,
                "exemplos": ["Não achei o que queria"],
            }
        ],
    }


def test_id_da_execucao_depende_dos_alimentos_e_do_dia_nao_da_ordem():
    um = PedidoDeExtracao(
        (Lacuna(("chuchu", "abobrinha"), 1),), ("avaliacao_negativa",)
    )
    outro = PedidoDeExtracao(
        (Lacuna(("abobrinha", "chuchu"), 3),), ("avaliacao_negativa",)
    )
    assert um.id_da_execucao(DIA) == outro.id_da_execucao(DIA)
    assert um.id_da_execucao(DIA).startswith("avaliacao-negativa-20261210-")
    assert um.id_da_execucao(DIA) != um.id_da_execucao(date(2026, 12, 11))


class DisparadorFalso:
    def __init__(self):
        self.execucoes: dict[str, dict] = {}

    def disparar(self, id_da_execucao, conf):
        if id_da_execucao in self.execucoes:
            return False
        self.execucoes[id_da_execucao] = conf
        return True


def test_pedir_extracao_dispara_uma_vez_por_dia_e_grupo_de_alimentos():
    disparador = DisparadorFalso()
    caso = PedirExtracaoPorAvaliacao(CATALOGO, disparador, hoje=lambda: DIA)

    primeiro = caso.executar("Tem receita com chuchu?")
    segundo = caso.executar("Quero uma receita de chuchu", "qualquer uma")

    assert (primeiro.disparado, primeiro.motivo) == (True, "disparado")
    assert (segundo.disparado, segundo.motivo) == (False, "ja_disparado")
    assert len(disparador.execucoes) == 1


def test_pedir_extracao_sem_alimento_nao_chama_o_airflow():
    disparador = DisparadorFalso()
    resultado = PedirExtracaoPorAvaliacao(CATALOGO, disparador).executar("Oi")
    assert (resultado.disparado, resultado.motivo) == (False, "sem_alimentos")
    assert disparador.execucoes == {}


class _Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False


def _airflow(respostas):
    """`urlopen` falso: cada chamada consome a próxima resposta (dict ou exceção)."""
    pedidos = []

    def abrir(pedido, timeout=None):
        pedidos.append(pedido)
        resposta = respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return _Resposta(json.dumps(resposta).encode())

    return abrir, pedidos


def _http(codigo):
    return urllib.error.HTTPError("http://airflow:8080", codigo, "erro", {}, None)


def test_disparador_pede_o_token_e_cria_a_execucao_com_o_conf():
    abrir, pedidos = _airflow([{"access_token": "abc"}, {"state": "queued"}])
    disparador = DisparadorAirflow("http://airflow:8080/", "admin", "s", abrir=abrir)

    assert disparador.disparar("avaliacao-negativa-x", {"modo": "extrair"}) is True

    token, execucao = pedidos
    assert token.full_url == "http://airflow:8080/auth/token"
    assert json.loads(token.data) == {"username": "admin", "password": "s"}
    assert execucao.full_url == (
        "http://airflow:8080/api/v2/dags/extracao_de_receitas/dagRuns"
    )
    assert execucao.get_header("Authorization") == "Bearer abc"
    assert json.loads(execucao.data) == {
        "dag_run_id": "avaliacao-negativa-x",
        "logical_date": None,
        "conf": {"modo": "extrair"},
    }


def test_disparador_trata_o_409_como_execucao_que_ja_existe():
    abrir, _ = _airflow([{"access_token": "abc"}, _http(409)])
    disparador = DisparadorAirflow("http://airflow:8080", "admin", "s", abrir=abrir)
    assert disparador.disparar("id", {}) is False


@pytest.mark.parametrize(
    "respostas",
    [
        [urllib.error.URLError("recusada")],
        [{}],
        [{"access_token": "abc"}, _http(403)],
        [{"access_token": "abc"}, TimeoutError()],
    ],
    ids=["fora-do-ar", "sem-token", "recusado", "tempo-esgotado"],
)
def test_disparador_explica_a_falha_do_airflow(respostas):
    abrir, _ = _airflow(respostas)
    disparador = DisparadorAirflow("http://airflow:8080", "admin", "s", abrir=abrir)
    with pytest.raises(FalhaNoAirflow):
        disparador.disparar("id", {})
