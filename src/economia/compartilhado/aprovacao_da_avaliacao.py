"""Aprovação de uma execução da avaliação contra a linha de base (#115).

Compara o resultado gravado por `receitas.cli avaliar-respostas` ou por `verificacao.cli avaliar`
com a linha de base versionada em `data/avaliacao/aprovacao/` e aplica as regras do arquivo de
limites. Contas determinísticas, sem LLM (RN01).

Uso no CI (ver `.github/workflows/avaliacao.yml`):

    python -m economia.compartilhado.aprovacao_da_avaliacao receitas execucao.json

A saída é uma tabela em Markdown. O código de saída é 1 quando alguma regra reprova.
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

ARQUIVO_DE_LIMITES = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "avaliacao"
    / "aprovacao"
    / "limites.json"
)

TIPOS_DE_REGRA = ("minimo", "queda_maxima", "aumento_relativo_maximo")


@dataclass(frozen=True)
class Regra:
    """Uma condição sobre uma métrica do resumo da avaliação.

    - `minimo`: o valor atual precisa ser pelo menos `valor`.
    - `queda_maxima`: o valor atual pode ficar no máximo `valor` abaixo da linha de base
      (em pontos da própria métrica: 0.03 são 3 pontos percentuais numa taxa).
    - `aumento_relativo_maximo`: o valor atual pode ser no máximo `1 + valor` vezes o da
      linha de base (1.0 permite o dobro). Serve para a latência.
    """

    metrica: str
    tipo: str
    valor: float

    def __post_init__(self) -> None:
        if not self.metrica.strip():
            raise ValueError("A regra precisa da métrica.")
        if self.tipo not in TIPOS_DE_REGRA:
            raise ValueError(
                f"Tipo de regra desconhecido: {self.tipo} (use {', '.join(TIPOS_DE_REGRA)})"
            )
        if self.valor < 0:
            raise ValueError("O valor da regra não pode ser negativo.")

    def descrever(self) -> str:
        if self.tipo == "minimo":
            return f"≥ {self.valor:g}"
        if self.tipo == "queda_maxima":
            return f"queda ≤ {self.valor:g}"
        return f"até {1 + self.valor:g}× a linha de base"


@dataclass(frozen=True)
class Conferencia:
    """O resultado de uma regra (ou de uma conferência de comparabilidade)."""

    metrica: str
    regra: str
    linha_de_base: float | str | None
    atual: float | str | None
    aprovada: bool
    motivo: str = ""


@dataclass(frozen=True)
class Conjunto:
    """Um conjunto avaliado (receitas ou verificação), com a linha de base e as regras."""

    nome: str
    linha_de_base: Path
    comparaveis: tuple[str, ...]
    regras: tuple[Regra, ...]


def carregar_conjuntos(
    dados: Mapping, pasta: Path | None = None
) -> dict[str, Conjunto]:
    """Lê o arquivo de limites. Os caminhos das linhas de base são relativos à `pasta`."""
    pasta = pasta or ARQUIVO_DE_LIMITES.parent
    conjuntos = {}
    for nome, conjunto in dados.get("conjuntos", {}).items():
        regras = tuple(
            Regra(metrica=r["metrica"], tipo=r["tipo"], valor=float(r["valor"]))
            for r in conjunto.get("regras", [])
        )
        if not regras:
            raise ValueError(f"O conjunto {nome} não tem regras.")
        conjuntos[nome] = Conjunto(
            nome=nome,
            linha_de_base=pasta / conjunto["linha_de_base"],
            comparaveis=tuple(conjunto.get("comparaveis", [])),
            regras=regras,
        )
    if not conjuntos:
        raise ValueError("O arquivo de limites não tem conjuntos.")
    return conjuntos


def _conferir_comparabilidade(
    linha_de_base: Mapping, atual: Mapping, campos: Sequence[str]
) -> list[Conferencia]:
    """Os campos que precisam ser iguais para a comparação fazer sentido (LLM, coleção...)."""
    conferencias = []
    for campo in campos:
        antes, depois = linha_de_base.get(campo), atual.get(campo)
        if antes != depois:
            conferencias.append(
                Conferencia(
                    metrica=campo,
                    regra="igual à linha de base",
                    linha_de_base=antes,
                    atual=depois,
                    aprovada=False,
                    motivo="a execução não é comparável: gere a linha de base de novo",
                )
            )
    return conferencias


def _aplicar(regra: Regra, antes: float | None, depois: float | None) -> Conferencia:
    def conferencia(aprovada: bool, motivo: str = "") -> Conferencia:
        return Conferencia(
            metrica=regra.metrica,
            regra=regra.descrever(),
            linha_de_base=antes,
            atual=depois,
            aprovada=aprovada,
            motivo=motivo,
        )

    if depois is None:
        if antes is None:
            return conferencia(True, "sem dado nas duas execuções")
        return conferencia(False, "métrica ausente na execução")
    if regra.tipo == "minimo":
        return conferencia(depois >= regra.valor)
    if antes is None:
        return conferencia(False, "métrica ausente na linha de base")
    if regra.tipo == "queda_maxima":
        # arredonda para não reprovar por resto de ponto flutuante (0.9 - 0.87 = 0.0300...04)
        return conferencia(round(antes - depois, 9) <= regra.valor)
    return conferencia(round(depois - antes * (1 + regra.valor), 9) <= 0)


def aprovar(
    linha_de_base: Mapping, atual: Mapping, conjunto: Conjunto
) -> list[Conferencia]:
    """Confere a comparabilidade e aplica cada regra do conjunto."""
    conferencias = _conferir_comparabilidade(linha_de_base, atual, conjunto.comparaveis)
    for regra in conjunto.regras:
        conferencias.append(
            _aplicar(regra, linha_de_base.get(regra.metrica), atual.get(regra.metrica))
        )
    return conferencias


def aprovado(conferencias: Sequence[Conferencia]) -> bool:
    return all(c.aprovada for c in conferencias)


def _formatar(valor: float | str | None) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, float):
        return f"{valor:.3f}"
    return str(valor)


def tabela_markdown(nome: str, conferencias: Sequence[Conferencia]) -> str:
    situacao = "aprovada ✅" if aprovado(conferencias) else "reprovada ❌"
    linhas = [
        f"### Avaliação de {nome}: {situacao}",
        "",
        "| Métrica | Regra | Linha de base | Atual | Resultado |",
        "| --- | --- | --- | --- | --- |",
    ]
    for c in conferencias:
        resultado = "✅" if c.aprovada else "❌"
        if c.motivo:
            resultado += f" {c.motivo}"
        linhas.append(
            f"| {c.metrica} | {c.regra} | {_formatar(c.linha_de_base)} "
            f"| {_formatar(c.atual)} | {resultado} |"
        )
    return "\n".join(linhas)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="economia.compartilhado.aprovacao_da_avaliacao",
        description="Aprova uma execução da avaliação contra a linha de base.",
    )
    parser.add_argument("conjunto", help="nome do conjunto no arquivo de limites")
    parser.add_argument("execucao", type=Path, help="JSON gravado pela avaliação")
    parser.add_argument("--limites", type=Path, default=ARQUIVO_DE_LIMITES)
    args = parser.parse_args(argv)

    conjuntos = carregar_conjuntos(
        json.loads(args.limites.read_text(encoding="utf-8")), args.limites.parent
    )
    if args.conjunto not in conjuntos:
        parser.error(
            f"conjunto {args.conjunto} não existe (há: {', '.join(conjuntos)})"
        )
    conjunto = conjuntos[args.conjunto]
    linha_de_base = json.loads(conjunto.linha_de_base.read_text(encoding="utf-8"))
    atual = json.loads(args.execucao.read_text(encoding="utf-8"))
    conferencias = aprovar(linha_de_base, atual, conjunto)
    print(tabela_markdown(conjunto.nome, conferencias))
    return 0 if aprovado(conferencias) else 1


if __name__ == "__main__":
    sys.exit(main())
