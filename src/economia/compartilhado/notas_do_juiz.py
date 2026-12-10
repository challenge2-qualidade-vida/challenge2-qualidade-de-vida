"""Consolidação das notas do LLM juiz numa execução da avaliação (spec 140, regra 5).

Funções determinísticas: as notas vêm do Langfuse pela infraestrutura. Uma resposta sem nota
no fim do tempo limite conta como "sem nota", e não como zero.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ItemJulgado:
    """Pergunta ou alegação da execução e o trace dela no Langfuse."""

    id: str
    trace_id: str
    url: str | None = None


@dataclass(frozen=True)
class Nota:
    trace_id: str
    avaliador: str
    valor: float
    explicacao: str | None = None


@dataclass
class NotasDoJuiz:
    medias: dict[str, float | None] = field(default_factory=dict)
    julgados: dict[str, int] = field(default_factory=dict)
    sem_nota: dict[str, list[str]] = field(default_factory=dict)
    piores: list[dict] = field(default_factory=list)
    sem_trace: list[str] = field(default_factory=list)


def faltando(
    itens: Sequence[ItemJulgado], notas: Sequence[Nota], avaliadores: Sequence[str]
) -> int:
    """Quantas notas ainda faltam (item × avaliador)."""
    tem = {(n.trace_id, n.avaliador) for n in notas}
    return sum(1 for i in itens for a in avaliadores if (i.trace_id, a) not in tem)


def consolidar(
    itens: Sequence[ItemJulgado],
    notas: Sequence[Nota],
    avaliadores: Sequence[str],
    ids_esperados: Sequence[str] = (),
    quantos_piores: int = 5,
) -> NotasDoJuiz:
    """Média por avaliador, quem ficou sem nota e as piores notas, com a explicação do juiz.

    Com mais de uma nota para o mesmo trace e avaliador, vale a última recebida.
    `ids_esperados` aponta os itens da execução que nem chegaram a ter trace.
    """
    por_trace: Mapping[str, ItemJulgado] = {i.trace_id: i for i in itens}
    ultima: dict[tuple[str, str], Nota] = {}
    for nota in notas:
        if nota.trace_id in por_trace and nota.avaliador in avaliadores:
            ultima[(nota.trace_id, nota.avaliador)] = nota
    resultado = NotasDoJuiz()
    for avaliador in avaliadores:
        valores = [n.valor for (t, a), n in ultima.items() if a == avaliador]
        resultado.medias[avaliador] = (
            round(sum(valores) / len(valores), 3) if valores else None
        )
        resultado.julgados[avaliador] = len(valores)
        resultado.sem_nota[avaliador] = sorted(
            i.id for i in itens if (i.trace_id, avaliador) not in ultima
        )
    resultado.piores = [
        {
            "id": por_trace[n.trace_id].id,
            "avaliador": n.avaliador,
            "nota": n.valor,
            "explicacao": n.explicacao,
            "trace": por_trace[n.trace_id].url or n.trace_id,
        }
        for n in sorted(ultima.values(), key=lambda n: (n.valor, n.avaliador))[
            :quantos_piores
        ]
    ]
    com_trace = {i.id for i in itens}
    resultado.sem_trace = sorted(set(ids_esperados) - com_trace)
    return resultado


def ligar_aos_ids(
    entradas: Mapping[str, str], id_por_texto: Mapping[str, str]
) -> list[tuple[str, str]]:
    """(trace_id, id) para cada trace cuja entrada é o texto de uma pergunta ou alegação."""
    normalizado = {texto.strip(): id_ for texto, id_ in id_por_texto.items()}
    return [
        (trace_id, normalizado[texto.strip()])
        for trace_id, texto in entradas.items()
        if texto and texto.strip() in normalizado
    ]
