"""DAG `extracao_de_receitas` (spec 179): o retreino do Miau-ricio, da lacuna ao canário.

A captura no Langfuse (#178), o 👎 de uma receita (spec 180) ou uma pessoa disparam a DAG com
um **pedido de extração** no `conf`. Ela tem dois modos:

- `extrair`: ler_pedido → buscar_na_web → extrair_receitas → gravar_na_base →
  tem_receitas_novas → reindexar_receitas_novas → avaliar_receitas_novas. Sem revisão humana
  (decisão de 11/12/2026): as receitas entram na pasta da base, a versão fica no DVC, e a
  avaliação e o canário decidem se ela fica. Sem receita nova, para no tem_receitas_novas.
- `indexar` (disparado pela DAG `base_de_receitas` quando a base do servidor muda):
  ler_pedido → reindexar → avaliar_e_promover.

Nos dois modos, a base vai para uma coleção nova; aprovada na avaliação, ela vai para o alias
do canário e a versão dos dados para o DagsHub; reprovada, a pasta volta à versão em uso e
abre uma issue. A promoção para a produção é manual (`promover-colecao`).

Cada etapa roda no `worker-retreino` (fila `retreino`), por `esteira_no_worker.no_worker`.

Para disparar à mão, na interface do Airflow: Trigger, com um JSON como
{"modo": "extrair", "lacunas": [{"alimentos": ["chuchu"], "perguntas": 3}]}.
"""

from datetime import datetime

from airflow.sdk import dag, get_current_context, task


@dag(
    dag_id="extracao_de_receitas",
    # sem agenda: a DAG só roda quando a captura, o 👎, a base_de_receitas ou uma pessoa disparam
    schedule=None,
    start_date=datetime(2026, 12, 1),
    catchup=False,
    # uma execução de cada vez: duas reindexações ao mesmo tempo disputariam o Ollama
    max_active_runs=1,
    # nasce ativa: execuções de uma DAG pausada ficam na fila ("queued") e nunca rodam
    is_paused_upon_creation=False,
    tags=["miau-ricio", "retreino"],
    doc_md=__doc__,
)
def extracao_de_receitas():
    @task
    def ler_pedido() -> dict:
        """Lê e valida o pedido do `conf` da execução, sem ir ao worker."""
        from esteira_no_worker import validar_pedido

        return validar_pedido(get_current_context()["dag_run"].conf)

    @task.branch
    def escolher_modo(pedido: dict) -> str:
        return "buscar_na_web" if pedido["modo"] == "extrair" else "reindexar"

    @task
    def buscar_na_web(pedido: dict) -> dict:
        from esteira_no_worker import no_worker

        return no_worker("etapa_buscar", pedido, tempo_limite_s=300)

    @task
    def extrair_receitas(busca: dict) -> dict:
        from esteira_no_worker import no_worker

        return no_worker("etapa_extrair", busca["candidatas"], tempo_limite_s=900)

    @task
    def gravar_na_base(extracao: dict) -> dict:
        from esteira_no_worker import no_worker

        return no_worker(
            "etapa_gravar_na_base", extracao["receitas"], tempo_limite_s=600
        )

    @task.short_circuit
    def tem_receitas_novas(gravacao: dict) -> bool:
        print(f"Receitas novas na base: {len(gravacao['novas'])}")
        return bool(gravacao["novas"])

    @task(task_id="reindexar_receitas_novas")
    def reindexar_receitas_novas() -> dict:
        from esteira_no_worker import no_worker

        return no_worker("etapa_reindexar", tempo_limite_s=4 * 3600)

    @task(task_id="avaliar_receitas_novas")
    def avaliar_receitas_novas(reindexacao: dict) -> dict:
        from esteira_no_worker import no_worker

        return no_worker(
            "etapa_avaliar_e_promover", reindexacao["colecao"], tempo_limite_s=2 * 3600
        )

    @task
    def reindexar() -> dict:
        from esteira_no_worker import no_worker

        return no_worker("etapa_reindexar", tempo_limite_s=4 * 3600)

    @task
    def avaliar_e_promover(reindexacao: dict) -> dict:
        from esteira_no_worker import no_worker

        return no_worker(
            "etapa_avaliar_e_promover", reindexacao["colecao"], tempo_limite_s=2 * 3600
        )

    pedido = ler_pedido()
    modo = escolher_modo(pedido)
    busca = buscar_na_web(pedido)
    modo >> busca
    novas = tem_receitas_novas(gravar_na_base(extrair_receitas(busca)))
    reindexacao_das_novas = reindexar_receitas_novas()
    novas >> reindexacao_das_novas
    avaliar_receitas_novas(reindexacao_das_novas)
    reindexacao = reindexar()
    modo >> reindexacao
    avaliar_e_promover(reindexacao)


extracao_de_receitas()
