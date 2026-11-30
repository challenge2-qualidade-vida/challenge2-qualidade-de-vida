"""Catálogo nutricional lido do CSV da TACO (#22).

O CSV sai do PDF pelo script `scripts/taco/extrair_tabela_taco.py` e é versionado dentro do
pacote (a imagem Docker só leva `src/`). São 597 linhas: o arquivo é lido uma vez e fica em
memória.
"""

import csv
from collections.abc import Sequence
from pathlib import Path

from economia.receitas.dominio.nutricao import (
    InformacaoNutricional,
    Nutriente,
    ValorNutricional,
)

CAMINHO_PADRAO = Path(__file__).parent / "dados" / "taco_tabela1_centesimal.csv"


def ler_csv(caminho: Path) -> tuple[InformacaoNutricional, ...]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return tuple(
            InformacaoNutricional(
                numero=int(linha["numero"]),
                descricao=linha["descricao"],
                grupo=linha["grupo"],
                valores={
                    n: ValorNutricional.da_tabela(linha[n.coluna]) for n in Nutriente
                },
                pagina=int(linha["pagina"]) if linha.get("pagina") else None,
            )
            for linha in csv.DictReader(arquivo)
        )


class CatalogoTaco:
    def __init__(self, caminho: Path = CAMINHO_PADRAO):
        self._caminho = caminho
        self._alimentos: tuple[InformacaoNutricional, ...] | None = None

    def alimentos(self) -> Sequence[InformacaoNutricional]:
        if self._alimentos is None:
            self._alimentos = ler_csv(self._caminho)
        return self._alimentos
