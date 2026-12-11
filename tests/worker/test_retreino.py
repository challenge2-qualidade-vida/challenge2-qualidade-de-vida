"""Job do worker que leva o 👎 ao retreino do Miau-ricio (spec 180, fase 2c)."""

import pytest

from economia.compartilhado.configuracao import obter_configuracao
from economia.receitas.aplicacao.pedir_extracao import ResultadoDoPedido
from economia.worker import retreino


@pytest.fixture
def airflow_ligado(monkeypatch):
    monkeypatch.setenv("AIRFLOW_URL", "http://airflow:8080")
    obter_configuracao.cache_clear()
    yield
    obter_configuracao.cache_clear()


def test_sem_airflow_url_o_retreino_fica_desligado(monkeypatch, caplog):
    # vazio vence um AIRFLOW_URL que esteja no .env de quem roda os testes
    monkeypatch.setenv("AIRFLOW_URL", "")
    obter_configuracao.cache_clear()
    monkeypatch.setattr(retreino, "_caso_pedir_extracao", pytest.fail)

    with caplog.at_level("INFO"):
        resultado = retreino.pedir_extracao_de_receitas("Tem receita com chuchu?")

    assert resultado == {"disparado": False, "motivo": "airflow_nao_configurado"}
    assert "retreino_desligado" in [getattr(r, "evento", "") for r in caplog.records]
    obter_configuracao.cache_clear()


def test_com_airflow_devolve_o_resumo_do_pedido(airflow_ligado, monkeypatch):
    class Caso:
        def executar(self, pergunta, comentario):
            assert (pergunta, comentario) == ("Tem receita com chuchu?", "torta")
            return ResultadoDoPedido(True, "disparado", "avaliacao-negativa-x")

    monkeypatch.setattr(retreino, "_caso_pedir_extracao", Caso)

    resultado = retreino.pedir_extracao_de_receitas("Tem receita com chuchu?", "torta")

    assert resultado == {
        "disparado": True,
        "motivo": "disparado",
        "id_da_execucao": "avaliacao-negativa-x",
        "conf": None,
    }


def test_falha_no_airflow_fica_no_log_e_o_job_falha(
    airflow_ligado, monkeypatch, caplog
):
    class Caso:
        def executar(self, pergunta, comentario):
            raise ConnectionError("Airflow fora do ar")

    monkeypatch.setattr(retreino, "_caso_pedir_extracao", Caso)

    with pytest.raises(ConnectionError):
        retreino.pedir_extracao_de_receitas("Tem receita com chuchu?")
    assert "retreino_falhou" in [getattr(r, "evento", "") for r in caplog.records]
