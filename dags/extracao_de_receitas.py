"""DAG `extracao_de_receitas` (spec 179), versão mínima.

Esta primeira versão só mostra o caminho do pedido de extração dentro do Airflow: a captura no
Langfuse (#178) dispara a DAG com o pedido no `conf` da execução, a primeira tarefa lê o pedido
e o passa por XCom para a segunda, que resume as lacunas no log. As etapas da spec (busca na
web, extração, revisão, reindexação, avaliação e promoção) entram depois, cada uma chamando a
CLI do projeto.

Para disparar à mão, na interface do Airflow: Trigger, com um JSON como
{"modo": "extrair", "lacunas": [{"alimentos": ["abobrinha"], "perguntas": 3}]}.
"""

from datetime import datetime

from airflow.sdk import dag, get_current_context, task

MODOS = ("extrair", "indexar")


@dag(
    dag_id="extracao_de_receitas",
    # sem agenda: a DAG só roda quando a captura (ou uma pessoa) dispara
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
        """Lê o pedido do `conf` da execução. O valor devolvido vira um XCom."""
        pedido = dict(get_current_context()["dag_run"].conf or {})
        modo = pedido.get("modo", "extrair")
        if modo not in MODOS:
            raise ValueError(f"Modo desconhecido: {modo!r}. Use um de {MODOS}.")
        lacunas = pedido.get("lacunas") or []
        if modo == "extrair" and not lacunas:
            raise ValueError("O pedido no modo 'extrair' não tem lacunas.")
        return {"modo": modo, "lacunas": lacunas}

    @task
    def resumir_pedido(pedido: dict) -> int:
        """Recebe o XCom da tarefa anterior e escreve as lacunas no log da tarefa."""
        print(f"Modo: {pedido['modo']}")
        for lacuna in pedido["lacunas"]:
            alimentos = ", ".join(lacuna.get("alimentos", []))
            print(f"Lacuna: {alimentos} ({lacuna.get('perguntas', '?')} perguntas)")
        return len(pedido["lacunas"])

    # passar o retorno de uma tarefa para outra cria a dependência ler_pedido >> resumir_pedido
    resumir_pedido(ler_pedido())


extracao_de_receitas()
