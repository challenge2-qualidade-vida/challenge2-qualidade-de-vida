"""DAGs do Airflow (spec 179): carregam sem erro, com as tarefas na ordem da esteira.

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


def test_extracao_de_receitas_tem_os_dois_caminhos(dagbag):
    dag = dagbag.get_dag("extracao_de_receitas")
    assert dag is not None
    assert dag.schedule is None or str(dag.timetable.summary) == "None"
    assert dag.max_active_runs == 1
    # o buscar_na_web recebe o pedido como dado e também depende do desvio do modo
    assert dag.get_task("ler_pedido").downstream_task_ids == {
        "escolher_modo",
        "buscar_na_web",
    }
    assert dag.get_task("escolher_modo").downstream_task_ids == {
        "buscar_na_web",
        "reindexar",
    }
    assert dag.get_task("buscar_na_web").downstream_task_ids == {"extrair_receitas"}
    assert dag.get_task("extrair_receitas").downstream_task_ids == {"gravar_na_base"}
    assert dag.get_task("gravar_na_base").downstream_task_ids == {"tem_receitas_novas"}
    assert dag.get_task("tem_receitas_novas").downstream_task_ids == {
        "reindexar_receitas_novas"
    }
    assert dag.get_task("reindexar_receitas_novas").downstream_task_ids == {
        "avaliar_receitas_novas"
    }
    assert dag.get_task("reindexar").downstream_task_ids == {"avaliar_e_promover"}


def test_dags_agendadas(dagbag):
    base = dagbag.get_dag("base_de_receitas")
    assert base.get_task("base_mudou").downstream_task_ids == {"disparar_indexacao"}
    assert dagbag.get_dag("canario_de_receitas").get_task("conferir_canario")


def _executar(dag, conf):
    return dag.test(run_conf=conf)


def test_pedido_sem_lacunas_no_modo_extrair_falha_antes_do_worker(dagbag):
    dag = dagbag.get_dag("extracao_de_receitas")
    execucao = _executar(dag, {"modo": "extrair"})
    assert execucao.state == "failed"


@pytest.fixture
def worker_falso(monkeypatch):
    """As etapas não vão ao worker: devolvem o resultado de cada uma, e a lista guarda a ordem."""
    import esteira_no_worker

    chamadas = []
    resultados = {
        "etapa_buscar": {"candidatas": [{"url": "https://r.test/1", "lacuna": ["a"]}]},
        "etapa_extrair": {"receitas": [], "descartes": []},
        "etapa_gravar_na_base": {"novas": ["a.json"], "md5": "abc"},
        "etapa_reindexar": {"colecao": "base_conhecimento_e5_abc", "nova": True},
        "etapa_avaliar_e_promover": {"acao": "canario", "motivo": "ok", "issue": None},
    }

    def no_worker(etapa, *argumentos, **opcoes):
        chamadas.append(etapa)
        return resultados[etapa]

    monkeypatch.setattr(esteira_no_worker, "no_worker", no_worker)
    return chamadas


def _estados(execucao):
    return {ti.task_id: ti.state for ti in execucao.get_task_instances()}


def test_modo_extrair_grava_reindexa_e_avalia_sem_revisao(dagbag, worker_falso):
    dag = dagbag.get_dag("extracao_de_receitas")
    execucao = _executar(dag, {"modo": "extrair", "lacunas": [{"alimentos": ["a"]}]})
    assert execucao.state == "success"
    assert worker_falso == [
        "etapa_buscar",
        "etapa_extrair",
        "etapa_gravar_na_base",
        "etapa_reindexar",
        "etapa_avaliar_e_promover",
    ]
    estados = _estados(execucao)
    assert estados["reindexar"] == estados["avaliar_e_promover"] == "skipped"


def test_modo_extrair_sem_receita_nova_para_antes_de_reindexar(dagbag, worker_falso):
    import esteira_no_worker

    original = esteira_no_worker.no_worker

    def sem_novas(etapa, *argumentos, **opcoes):
        if etapa == "etapa_gravar_na_base":
            worker_falso.append(etapa)
            return {"novas": [], "md5": "abc"}
        return original(etapa, *argumentos, **opcoes)

    esteira_no_worker.no_worker = sem_novas
    try:
        dag = dagbag.get_dag("extracao_de_receitas")
        execucao = _executar(
            dag, {"modo": "extrair", "lacunas": [{"alimentos": ["a"]}]}
        )
    finally:
        esteira_no_worker.no_worker = original
    assert worker_falso == ["etapa_buscar", "etapa_extrair", "etapa_gravar_na_base"]
    assert _estados(execucao)["reindexar_receitas_novas"] == "skipped"


def test_modo_indexar_reindexa_avalia_e_pula_a_busca(dagbag, worker_falso):
    dag = dagbag.get_dag("extracao_de_receitas")
    execucao = _executar(dag, {"modo": "indexar"})
    assert execucao.state == "success"
    assert worker_falso == ["etapa_reindexar", "etapa_avaliar_e_promover"]
    assert _estados(execucao)["buscar_na_web"] == "skipped"
