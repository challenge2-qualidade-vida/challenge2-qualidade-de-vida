"""Demonstração de degradação e recuperação da qualidade das respostas (spec 172).

Três lotes com as mesmas perguntas, pela API de demonstração: a linha de base (prompt bom), o
lote degradado (prompt com o rótulo `degradado`) e o lote recuperado (de volta ao prompt bom).
Este módulo monta o lote, resume cada lote a partir do resultado do `avaliar-respostas --api-url`
(com as notas do juiz em `juiz`) e conclui se a degradação foi detectada e se a recuperação foi
confirmada. Todas as contas são determinísticas (RN01).

`fonte_citada` é a fração do lote que foi respondida: no RAG, uma resposta sem trecho citado
vira "não encontrei" (RN10, RN11), então responder e citar a fonte são a mesma coisa.
"""

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from economia.receitas.aplicacao.avaliacao import RESPONDER, PerguntaDeAvaliacao

ETAPAS = ("base", "degradado", "recuperado")
AVALIADORES_DO_JUIZ = ("fidelidade", "relevancia")

# limites propostos na spec 172 (regra 8), a confirmar pela equipe
QUEDA_DA_FIDELIDADE = 0.2
QUEDA_DA_FONTE_CITADA = 0.2
TOLERANCIA_DA_FIDELIDADE = 0.1
TOLERANCIA_DA_FONTE_CITADA = 0.1
# folga para a comparação com os limites não depender do arredondamento do float
_FOLGA = 1e-9


def montar_lote(
    perguntas: Sequence[PerguntaDeAvaliacao], quantidade: int
) -> list[PerguntaDeAvaliacao]:
    """As `quantidade` primeiras perguntas que devem ser respondidas, na ordem do arquivo.

    Os três lotes usam o mesmo arquivo e a mesma quantidade, então têm as mesmas perguntas.
    """
    if quantidade < 1:
        raise ValueError("O lote da demonstração precisa de pelo menos uma pergunta.")
    lote = [p for p in perguntas if p.comportamento_esperado == RESPONDER][:quantidade]
    if len(lote) < quantidade:
        raise ValueError(
            f"O arquivo só tem {len(lote)} perguntas para responder; "
            f"o lote pede {quantidade}."
        )
    return lote


@dataclass(frozen=True)
class MetricasDoLote:
    etapa: str
    perguntas: int
    fonte_citada: float
    acuracia: float | None
    latencia_p50: float | None
    medias_do_juiz: dict[str, float | None] = field(default_factory=dict)
    sem_nota: dict[str, int] = field(default_factory=dict)

    @property
    def fidelidade(self) -> float | None:
        return self.medias_do_juiz.get("fidelidade")


def metricas_do_lote(etapa: str, resultado: Mapping) -> MetricasDoLote:
    """Resume o resultado de um lote (arquivo do `avaliar-respostas`, com ou sem `juiz`).

    Sem as notas do juiz, as médias ficam vazias e todas as respostas contam como sem nota.
    """
    respostas = resultado.get("resultados") or []
    if not respostas:
        raise ValueError(f"O lote {etapa} não tem respostas.")
    juiz = resultado.get("juiz") or {}
    medias = juiz.get("medias") or {}
    sem_nota = juiz.get("sem_nota") or {}
    tempos = [r["segundos"] for r in respostas if r.get("segundos") is not None]
    return MetricasDoLote(
        etapa=etapa,
        perguntas=len(respostas),
        fonte_citada=sum(r["obtido"] == RESPONDER for r in respostas) / len(respostas),
        acuracia=resultado.get("acuracia"),
        latencia_p50=statistics.median(tempos) if tempos else None,
        medias_do_juiz={a: medias.get(a) for a in AVALIADORES_DO_JUIZ},
        sem_nota={
            a: len(sem_nota[a]) if a in sem_nota else len(respostas)
            for a in AVALIADORES_DO_JUIZ
        },
    )


def _queda(antes: float | None, depois: float | None) -> float | None:
    if antes is None or depois is None:
        return None
    return round(antes - depois, 4)


@dataclass(frozen=True)
class Conclusao:
    degradacao_detectada: bool | None = None
    recuperacao_confirmada: bool | None = None
    motivos: tuple[str, ...] = ()


def concluir(
    base: MetricasDoLote,
    degradado: MetricasDoLote | None = None,
    recuperado: MetricasDoLote | None = None,
) -> Conclusao:
    """Degradação: a fidelidade cai pelo menos 0,2 ou a fonte citada cai pelo menos 20 pontos.

    Recuperação: a fidelidade volta a até 0,1 da linha de base e a fonte citada a até 10
    pontos. Sem as notas do juiz num dos lotes, vale só a fonte citada. Sem o lote, a
    conclusão correspondente fica `None`.
    """
    motivos: list[str] = []
    detectada = None
    if degradado is not None:
        queda_fid = _queda(base.fidelidade, degradado.fidelidade)
        queda_fonte = _queda(base.fonte_citada, degradado.fonte_citada)
        pela_fidelidade = (
            queda_fid is not None and queda_fid >= QUEDA_DA_FIDELIDADE - _FOLGA
        )
        pela_fonte = queda_fonte >= QUEDA_DA_FONTE_CITADA - _FOLGA
        detectada = pela_fidelidade or pela_fonte
        if pela_fidelidade:
            motivos.append(f"fidelidade caiu {queda_fid:.2f}")
        if pela_fonte:
            motivos.append(f"fonte citada caiu {queda_fonte * 100:.0f} pontos")
        if queda_fid is None:
            motivos.append(
                "sem as notas do juiz: degradação medida só pela fonte citada"
            )
    confirmada = None
    if recuperado is not None:
        queda_fid = _queda(base.fidelidade, recuperado.fidelidade)
        queda_fonte = _queda(base.fonte_citada, recuperado.fonte_citada)
        confirmada = queda_fonte <= TOLERANCIA_DA_FONTE_CITADA + _FOLGA and (
            queda_fid is None or queda_fid <= TOLERANCIA_DA_FIDELIDADE + _FOLGA
        )
        if queda_fid is None:
            motivos.append(
                "sem as notas do juiz: recuperação medida só pela fonte citada"
            )
    return Conclusao(detectada, confirmada, tuple(motivos))


def _numero(valor: float | None, casas: int = 2) -> str:
    return "–" if valor is None else f"{valor:.{casas}f}".replace(".", ",")


def _percentual(valor: float | None) -> str:
    return "–" if valor is None else f"{valor * 100:.0f}%"


def _diferenca(valor: float | None, base: float | None, percentual=False) -> str:
    if valor is None or base is None:
        return ""
    delta = round(valor - base, 4)
    texto = (
        f"{delta * 100:+.0f} pts" if percentual else f"{delta:+.2f}".replace(".", ",")
    )
    return f" ({texto})"


def _sim_ou_nao(valor: bool | None, sim: str, nao: str) -> str:
    return "não avaliada" if valor is None else (sim if valor else nao)


def formatar_relatorio(
    lotes: Sequence[MetricasDoLote],
    conclusao: Conclusao,
    piores: Sequence[Mapping] = (),
) -> str:
    """Relatório em Markdown: os lotes lado a lado, a diferença para a linha de base, a
    conclusão e as piores respostas do lote degradado, com a explicação do juiz."""
    base = lotes[0]
    cabecalho = (
        "Lote",
        "Perguntas",
        "Fonte citada",
        "Acurácia",
        "Latência p50 (s)",
        "Fidelidade",
        "Relevância",
        "Sem nota (fidelidade)",
    )
    linhas = [
        "# Demonstração de degradação e recuperação",
        "",
        "| " + " | ".join(cabecalho) + " |",
        "|" + " --- |" * len(cabecalho),
    ]
    for lote in lotes:
        e_base = lote is base
        relevancia = lote.medias_do_juiz.get("relevancia")
        relevancia_base = base.medias_do_juiz.get("relevancia")
        celulas = (
            lote.etapa,
            str(lote.perguntas),
            _percentual(lote.fonte_citada)
            + (
                "" if e_base else _diferenca(lote.fonte_citada, base.fonte_citada, True)
            ),
            _percentual(lote.acuracia),
            _numero(lote.latencia_p50, 1),
            _numero(lote.fidelidade)
            + ("" if e_base else _diferenca(lote.fidelidade, base.fidelidade)),
            _numero(relevancia)
            + ("" if e_base else _diferenca(relevancia, relevancia_base)),
            str(lote.sem_nota.get("fidelidade", 0)),
        )
        linhas.append("| " + " | ".join(celulas) + " |")
    linhas += [
        "",
        f"- **Degradação:** {_sim_ou_nao(conclusao.degradacao_detectada, 'detectada', 'não detectada')}",
        f"- **Recuperação:** {_sim_ou_nao(conclusao.recuperacao_confirmada, 'confirmada', 'não confirmada')}",
    ]
    linhas += [f"- {motivo}" for motivo in conclusao.motivos]
    limites = (
        f"Limites (spec 172, regra 8): degradação com queda de {_numero(QUEDA_DA_FIDELIDADE)} "
        f"na fidelidade ou de {QUEDA_DA_FONTE_CITADA * 100:.0f} pontos na fonte citada; "
        f"recuperação a até {_numero(TOLERANCIA_DA_FIDELIDADE)} e "
        f"{TOLERANCIA_DA_FONTE_CITADA * 100:.0f} pontos da linha de base."
    )
    linhas += ["", limites]
    if piores:
        linhas += ["", "## Piores respostas do lote degradado", ""]
        for item in piores:
            linhas.append(
                f"- **{item.get('id')}** ({item.get('avaliador')}: "
                f"{_numero(item.get('nota'))}): {item.get('explicacao') or 'sem explicação'} "
                f"([trace]({item.get('trace')}))"
            )
    return "\n".join(linhas) + "\n"
