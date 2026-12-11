"""Ajudante das DAGs do retreino (spec 179): roda uma etapa no `worker-retreino` e espera.

A DAG só orquestra (decisão de 10/12/2026): cada tarefa põe a função da etapa
(`economia.worker.esteira_de_receitas.<etapa>`) na fila `retreino` do RQ, no Redis do
namespace `economia`, e espera o resultado, que vira o XCom da tarefa. A lógica fica no código
do projeto, testada pelo pytest; aqui só a fila e a espera.
"""

import os
import time

MODULO_DAS_ETAPAS = "economia.worker.esteira_de_receitas"
MODOS = ("extrair", "indexar")
# o pedido leva só os alimentos, as taxas e o motivo, nunca quem perguntou (RN30)
CAMPOS_PROIBIDOS = (
    "user_id",
    "session_id",
    "pessoa",
    "identificador",
    "conversa",
    "id_da_resposta",
)


def validar_pedido(conf):
    """O pedido de extração do `conf`; inválido levanta ValueError e a execução para."""
    pedido = dict(conf or {})
    proibidos = [c for c in CAMPOS_PROIBIDOS if c in pedido] + [
        f"lacunas.{c}"
        for lacuna in pedido.get("lacunas") or []
        for c in CAMPOS_PROIBIDOS
        if c in lacuna
    ]
    if proibidos:
        raise ValueError(f"O pedido tem campos não permitidos (RN30): {proibidos}")
    modo = pedido.get("modo", "extrair")
    if modo not in MODOS:
        raise ValueError(f"Modo desconhecido: {modo!r}. Use um de {MODOS}.")
    lacunas = pedido.get("lacunas") or []
    if modo == "extrair" and not lacunas:
        raise ValueError("O pedido no modo 'extrair' não tem lacunas.")
    return {**pedido, "modo": modo, "lacunas": lacunas}


FIM_COM_SUCESSO = "finished"
FIM_COM_FALHA = {"failed", "stopped", "canceled"}


def no_worker(etapa, *argumentos, tempo_limite_s=3600, intervalo_s=5, fila=None):
    """Põe a etapa na fila e devolve o resultado; a falha do job vira a falha da tarefa."""
    from redis import Redis
    from rq import Queue

    conexao = Redis.from_url(os.environ.get("REDIS_URL", "redis://redis:6379/0"))
    fila = fila or Queue(
        os.environ.get("FILA_RETREINO", "retreino"), connection=conexao
    )
    job = fila.enqueue(
        f"{MODULO_DAS_ETAPAS}.{etapa}",
        *argumentos,
        job_timeout=tempo_limite_s,
        result_ttl=24 * 3600,
        failure_ttl=24 * 3600,
    )
    print(f"Etapa {etapa} na fila do worker: job {job.id}")
    prazo = time.monotonic() + tempo_limite_s + 600
    while time.monotonic() < prazo:
        estado = job.get_status(refresh=True)
        if estado == FIM_COM_SUCESSO:
            return job.return_value()
        if estado in FIM_COM_FALHA:
            resultado = job.latest_result()
            detalhe = getattr(resultado, "exc_string", "") or ""
            raise RuntimeError(
                f"A etapa {etapa} falhou no worker ({estado}):\n{detalhe[-3000:]}"
            )
        time.sleep(intervalo_s)
    raise TimeoutError(f"A etapa {etapa} passou de {tempo_limite_s} s no worker.")
