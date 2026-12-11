"""Job do worker RQ que leva o 👎 de uma receita ao retreino do Miau-ricio (spec 180, fase 2c).

A API põe o job na fila `retreino` depois de gravar a avaliação; a resposta à pessoa não
espera o Airflow. Sem `AIRFLOW_URL`, o job só registra que o retreino está desligado.
"""

import logging
from functools import cache

from economia.compartilhado.configuracao import obter_configuracao

logger = logging.getLogger(__name__)


@cache
def _caso_pedir_extracao():
    from economia.receitas.aplicacao.pedir_extracao import PedirExtracaoPorAvaliacao
    from economia.receitas.infraestrutura.catalogo_taco import CatalogoTaco
    from economia.receitas.infraestrutura.disparador_airflow import DisparadorAirflow

    configuracao = obter_configuracao()
    return PedirExtracaoPorAvaliacao(
        CatalogoTaco(),
        DisparadorAirflow(
            configuracao.airflow_url or "",
            configuracao.airflow_usuario,
            configuracao.airflow_senha or "",
            configuracao.airflow_dag_extracao,
        ),
    )


def pedir_extracao_de_receitas(pergunta: str, comentario: str | None = None) -> dict:
    """Monta o pedido de extração e dispara a DAG. Devolve o resumo, guardado pelo RQ."""
    if not obter_configuracao().airflow_url:
        logger.info(
            "Retreino desligado: sem AIRFLOW_URL",
            extra={"evento": "retreino_desligado"},
        )
        return {"disparado": False, "motivo": "airflow_nao_configurado"}
    try:
        resultado = _caso_pedir_extracao().executar(pergunta, comentario)
    except Exception:
        logger.exception(
            "Não foi possível pedir o retreino", extra={"evento": "retreino_falhou"}
        )
        raise
    logger.info(
        "Pedido de retreino",
        extra={
            "evento": "retreino_pedido",
            "disparado": resultado.disparado,
            "motivo": resultado.motivo,
            "id_da_execucao": resultado.id_da_execucao,
        },
    )
    return {
        "disparado": resultado.disparado,
        "motivo": resultado.motivo,
        "id_da_execucao": resultado.id_da_execucao,
        "conf": resultado.pedido.conf() if resultado.pedido else None,
    }
