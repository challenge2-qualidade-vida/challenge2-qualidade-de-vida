"""Exclusão dos dados de uma pessoa a pedido dela (LGPD, art. 18; item H1, spec 180).

A pessoa é encontrada pelo identificador anônimo, que liga tudo o que o EconoMIA guarda dela:
a conta e o histórico, o consentimento, as avaliações, os gastos e os registros no Langfuse.
Cada lugar é uma porta (`LugarDeDados`); a aplicação só orquestra, conta e registra o evento,
sem o identificador no log (RN30). Sem `confirmar`, nada é apagado: o resultado diz o que
seria apagado, para a pessoa da equipe conferir antes.
"""

import hashlib
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from economia.conversa.dominio.identificadores import IdentificadorAnonimo

logger = logging.getLogger(__name__)


class LugarDeDados(Protocol):
    nome: str

    def contar(self, identificador: str) -> int:
        """Quantos registros da pessoa existem aqui."""
        ...

    def apagar(self, identificador: str) -> int:
        """Apaga os registros da pessoa e devolve quantos foram apagados."""
        ...


class IdentificadorInvalido(ValueError):
    """O identificador anônimo não é um UUID v4."""


@dataclass(frozen=True)
class ResultadoDaExclusao:
    apagado: bool
    registros: dict[str, int]

    @property
    def total(self) -> int:
        return sum(self.registros.values())


class ExcluirDadosDaPessoa:
    def __init__(self, lugares: Sequence[LugarDeDados]):
        self._lugares = lugares

    def executar(
        self, identificador: str, confirmar: bool = False
    ) -> ResultadoDaExclusao:
        pessoa = IdentificadorAnonimo.ler(identificador)
        if pessoa is None:
            raise IdentificadorInvalido(
                "O identificador anônimo precisa ser um UUID v4."
            )
        operacao = "apagar" if confirmar else "contar"
        registros = {
            lugar.nome: getattr(lugar, operacao)(pessoa.valor)
            for lugar in self._lugares
        }
        resultado = ResultadoDaExclusao(apagado=confirmar, registros=registros)
        if confirmar:
            logger.info(
                "Dados da pessoa excluídos",
                extra={
                    "evento": "dados_da_pessoa_excluidos",
                    # o hash curto deixa contar pedidos sem guardar o identificador
                    "pessoa_hash": hashlib.sha256(pessoa.valor.encode()).hexdigest()[
                        :12
                    ],
                    "registros": registros,
                },
            )
        return resultado
