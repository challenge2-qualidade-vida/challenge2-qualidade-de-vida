"""DAG `extracao_de_receitas` (spec 179): o retreino do Miau-ricio, da lacuna ao canário.

A captura no Langfuse (#178), o 👎 de uma receita (spec 180) ou uma pessoa disparam a DAG com
um **pedido de extração** no `conf`. Ela tem dois modos:

- `extrair`: ler_pedido → buscar_na_web → extrair_receitas → abrir_revisao. Termina com um PR
  para a `develop` com as receitas, que uma pessoa confere (licença e receita, RN10).
- `indexar` (disparado pela DAG `base_de_receitas` quando a base muda, depois do merge):
  ler_pedido → reindexar → avaliar_e_promover. A base vai para uma coleção nova; aprovada na
  avaliação, ela vai para o alias do canário; reprovada, abre uma issue.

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
    def abrir_revisao(extracao: dict) -> dict:
        from esteira_no_worker import no_worker

        return no_worker(
            "etapa_abrir_revisao",
            extracao["receitas"],
            extracao["descartes"],
            tempo_limite_s=300,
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
    abrir_revisao(extrair_receitas(busca))
    reindexacao = reindexar()
    modo >> reindexacao
    avaliar_e_promover(reindexacao)


extracao_de_receitas()
