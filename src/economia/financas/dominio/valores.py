"""Objetos de valor do contexto financeiro (RN01, RN02, RN32, RN33)."""

import re
from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True)
class Dinheiro:
    """Valor monetário representado em centavos inteiros."""

    centavos: int

    def __post_init__(self) -> None:
        if isinstance(self.centavos, bool) or not isinstance(self.centavos, int):
            raise TypeError("O dinheiro precisa ser representado em centavos inteiros")
        if self.centavos < 0:
            raise ValueError("O dinheiro não pode ser negativo")

    def somar(self, outro: "Dinheiro") -> "Dinheiro":
        if not isinstance(outro, Dinheiro):
            raise TypeError("A soma precisa receber outro objeto Dinheiro")
        return Dinheiro(self.centavos + outro.centavos)


@dataclass(frozen=True)
class MesDeReferencia:
    """Mês de referência no formato AAAA-MM."""

    valor: str

    def __post_init__(self) -> None:
        if not isinstance(self.valor, str):
            raise TypeError("O mês de referência precisa ser uma string")

        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", self.valor):
            raise ValueError("O mês de referência precisa estar no formato AAAA-MM")

    @property
    def ano(self) -> int:
        return int(self.valor[:4])

    @property
    def mes(self) -> int:
        return int(self.valor[5:7])


class CategoriaDeGasto(StrEnum):
    """Categorias de gasto já utilizadas pelo Recibaldo (RN32)."""

    MERCADO = "mercado"
    FARMACIA = "farmacia"
    OUTRO = "outro"
