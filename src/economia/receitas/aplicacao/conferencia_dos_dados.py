"""Conferência do conjunto de perguntas da avaliação das receitas (spec 140).

Lê o JSON cru, e não as `PerguntaDeAvaliacao`, para apontar todos os problemas de uma vez:
o carregamento pararia no primeiro.
"""

from collections.abc import Mapping, Sequence

from economia.compartilhado.conferencia import Conferencia, Problema
from economia.receitas.aplicacao.avaliacao import COMPORTAMENTOS, RESPONDER


def conferir_perguntas(perguntas: Sequence[Mapping]) -> Conferencia:
    conferencia = Conferencia()
    vistos: set[str] = set()
    sem_referencia: list[str] = []
    for n, pergunta in enumerate(perguntas, start=1):
        id_ = str(pergunta.get("id") or "").strip()
        item = id_ or f"pergunta {n}"
        if not id_:
            conferencia.problemas.append(Problema("sem_id", item, "pergunta sem id"))
        elif id_ in vistos:
            conferencia.problemas.append(Problema("id_repetido", id_, "id repetido"))
        vistos.add(id_)
        if not str(pergunta.get("pergunta") or "").strip():
            conferencia.problemas.append(
                Problema("pergunta_vazia", item, "texto vazio")
            )
        esperados = pergunta.get("esperados") or []
        comportamento = pergunta.get("comportamento") or (
            RESPONDER if esperados else "nao_encontrar"
        )
        if comportamento not in COMPORTAMENTOS:
            conferencia.problemas.append(
                Problema("comportamento_invalido", item, f"'{comportamento}'")
            )
        if comportamento == RESPONDER:
            if not esperados:
                conferencia.problemas.append(
                    Problema(
                        "sem_gabarito", item, "deve responder, mas não tem esperados"
                    )
                )
            elif any(not str(e.get("documento_id") or "").strip() for e in esperados):
                conferencia.problemas.append(
                    Problema(
                        "gabarito_sem_documento", item, "esperado sem documento_id"
                    )
                )
            referencia = pergunta.get("resposta_referencia")
            if referencia is not None and not str(referencia).strip():
                conferencia.problemas.append(
                    Problema("referencia_vazia", item, "resposta_referencia vazia")
                )
            if referencia is None:
                sem_referencia.append(item)
    if sem_referencia:
        conferencia.avisos.append(
            f"{len(sem_referencia)} perguntas sem resposta de referência ficam fora do "
            f"ROUGE e do cosseno: {', '.join(sem_referencia)}"
        )
    return conferencia
