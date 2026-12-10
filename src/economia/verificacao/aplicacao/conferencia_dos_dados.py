"""Conferência do conjunto de casos da avaliação da verificação (spec 140)."""

from collections.abc import Mapping, Sequence

from economia.compartilhado.conferencia import Conferencia, Problema
from economia.verificacao.dominio.analise import ClassificacaoDaAlegacao

CLASSIFICACOES = {c.value for c in ClassificacaoDaAlegacao}


def conferir_casos(casos: Sequence[Mapping]) -> Conferencia:
    conferencia = Conferencia()
    vistos: set[str] = set()
    for n, caso in enumerate(casos, start=1):
        id_ = str(caso.get("id") or "").strip()
        item = id_ or f"caso {n}"
        if not id_:
            conferencia.problemas.append(Problema("sem_id", item, "caso sem id"))
        elif id_ in vistos:
            conferencia.problemas.append(Problema("id_repetido", id_, "id repetido"))
        vistos.add(id_)
        if not str(caso.get("alegacao") or "").strip():
            conferencia.problemas.append(
                Problema("alegacao_vazia", item, "texto vazio")
            )
        esperada = caso.get("classificacao_esperada")
        if esperada not in CLASSIFICACOES:
            conferencia.problemas.append(
                Problema("classificacao_invalida", item, f"'{esperada}'")
            )
    contagem = {c: 0 for c in sorted(CLASSIFICACOES)}
    for caso in casos:
        if caso.get("classificacao_esperada") in contagem:
            contagem[caso["classificacao_esperada"]] += 1
    vazias = [c for c, n in contagem.items() if n == 0]
    if vazias:
        conferencia.avisos.append(
            f"O conjunto não tem casos de: {', '.join(vazias)}. A acurácia não mede essas "
            "classificações."
        )
    return conferencia
