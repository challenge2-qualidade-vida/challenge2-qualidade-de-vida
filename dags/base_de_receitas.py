"""DAGs agendadas do retreino do Miau-ricio (spec 179).

- `base_de_receitas` (de hora em hora): confere se a base de receitas mudou (o merge de um PR
  de revisão chega ao servidor com o deploy) e, se mudou, dispara a `extracao_de_receitas` no
  modo `indexar`. A mesma base nunca é reindexada duas vezes: a coleção leva o hash dela.
- `canario_de_receitas` (todo dia): compara o canário com a produção no Langfuse; se o
  canário ficou pior além do limite, o alias dele sai e uma issue é aberta. Promover o canário
  à produção é sempre um passo manual (`receitas.cli promover-colecao`).
"""

from datetime import datetime

from airflow.providers.standard.operators.trigger_dagrun import TriggerDagRunOperator
from airflow.sdk import dag, task

INICIO = datetime(2026, 12, 1)


@dag(
    dag_id="base_de_receitas",
    schedule="@hourly",
    start_date=INICIO,
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=False,
    tags=["miau-ricio", "retreino"],
    doc_md=__doc__,
)
def base_de_receitas():
    @task.short_circuit
    def base_mudou() -> bool:
        from esteira_no_worker import no_worker

        verificacao = no_worker("etapa_verificar_base", tempo_limite_s=600)
        print(f"Base {verificacao['hash'][:12]}: coleção {verificacao['colecao']}")
        return bool(verificacao["indexar"])

    disparar = TriggerDagRunOperator(
        task_id="disparar_indexacao",
        trigger_dag_id="extracao_de_receitas",
        conf={"modo": "indexar"},
    )
    base_mudou() >> disparar


@dag(
    dag_id="canario_de_receitas",
    schedule="@daily",
    start_date=INICIO,
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=False,
    tags=["miau-ricio", "retreino"],
    doc_md=__doc__,
)
def canario_de_receitas():
    @task
    def conferir_canario() -> dict:
        from esteira_no_worker import no_worker

        decisao = no_worker("etapa_conferir_canario", 7, tempo_limite_s=900)
        print(f"Canário: {decisao['acao']} ({decisao['motivo']})")
        return decisao

    conferir_canario()


base_de_receitas()
canario_de_receitas()
