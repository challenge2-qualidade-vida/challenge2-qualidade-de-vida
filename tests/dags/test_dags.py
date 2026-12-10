"""DAGs do Airflow (spec 179): carregam sem erro e a DAG mínima trata o pedido.

O Airflow não é dependência do projeto: estes testes são pulados onde ele não está instalado
e rodam no ambiente do Airflow (ver docs/processo/airflow.md).
"""

from pathlib import Path

import pytest

pytest.importorskip("airflow")

from airflow.dag_processing.dagbag import DagBag

PASTA_DAGS = Path(__file__).resolve().parents[2] / "dags"


@pytest.fixture(scope="module")
def dagbag():
    return DagBag(dag_folder=PASTA_DAGS)


def test_as_dags_carregam_sem_erro(dagbag):
    assert dagbag.import_errors == {}


def test_extracao_de_receitas_tem_as_duas_tarefas_em_ordem(dagbag):
    dag = dagbag.get_dag("extracao_de_receitas")
    assert dag is not None
    assert dag.schedule is None or str(dag.timetable.summary) == "None"
    assert dag.max_active_runs == 1
    assert dag.get_task("ler_pedido").downstream_task_ids == {"resumir_pedido"}


def _executar(dag, conf):
    return dag.test(run_conf=conf)


def test_pedido_com_lacunas_termina_com_sucesso(dagbag):
    dag = dagbag.get_dag("extracao_de_receitas")
    execucao = _executar(
        dag, {"modo": "extrair", "lacunas": [{"alimentos": ["abobrinha"]}]}
    )
    assert execucao.state == "success"


def test_pedido_sem_lacunas_no_modo_extrair_falha(dagbag):
    dag = dagbag.get_dag("extracao_de_receitas")
    execucao = _executar(dag, {"modo": "extrair"})
    assert execucao.state == "failed"
