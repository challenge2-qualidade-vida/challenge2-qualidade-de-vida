"""Resultado das conferências de qualidade dos dados (spec 140), comum aos contextos."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Problema:
    """Algo errado nos dados: o tipo, o item afetado e o detalhe."""

    tipo: str
    item: str
    detalhe: str


@dataclass
class Conferencia:
    """Problemas (que reprovam a conferência) e avisos (que só informam)."""

    problemas: list[Problema] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problemas

    def juntar(self, outra: "Conferencia") -> "Conferencia":
        return Conferencia(self.problemas + outra.problemas, self.avisos + outra.avisos)


def conferir_contagem(colecao: str, pontos: int | None, esperado: int) -> Conferencia:
    """Pontos da coleção do Qdrant contra os trechos do manifesto de indexação."""
    if pontos is None:
        return Conferencia(
            [Problema("colecao_ausente", colecao, "a coleção não existe")]
        )
    if pontos != esperado:
        diferenca = esperado - pontos
        detalhe = (
            f"{pontos} pontos, {diferenca} trechos a menos que o manifesto ({esperado})"
            if diferenca > 0
            else f"{pontos} pontos, {-diferenca} trechos a mais que o manifesto ({esperado})"
        )
        return Conferencia([Problema("contagem_diferente", colecao, detalhe)])
    return Conferencia()


def formatar(conferencia: Conferencia, titulo: str) -> str:
    """Texto em Markdown da conferência, para o terminal e o resumo do workflow."""
    linhas = [f"### {titulo}", ""]
    if conferencia.ok:
        linhas.append("Nenhum problema encontrado.")
    else:
        linhas += ["| Tipo | Item | Detalhe |", "| --- | --- | --- |"]
        linhas += [
            f"| {p.tipo} | {p.item} | {p.detalhe} |" for p in conferencia.problemas
        ]
    linhas += [f"\n> Aviso: {a}" for a in conferencia.avisos]
    return "\n".join(linhas)


def gravar(conferencia: Conferencia, saida: Path | None) -> None:
    """Grava a conferência em JSON (para o relatório do workflow), se houver arquivo."""
    if saida is None:
        return
    saida.parent.mkdir(parents=True, exist_ok=True)
    dados = {
        "ok": conferencia.ok,
        "problemas": [asdict(p) for p in conferencia.problemas],
        "avisos": conferencia.avisos,
    }
    saida.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
