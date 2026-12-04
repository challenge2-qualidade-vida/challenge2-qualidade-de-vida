"""Portas para publicação de eventos compartilhados."""

from collections.abc import Callable
from typing import Protocol

from economia.compartilhado.eventos import ExtracaoRevisada

AssinanteDeExtracaoRevisada = Callable[
    [ExtracaoRevisada],
    object | None,
]


class PublicadorDeEventos(Protocol):
    """Contrato para publicação de eventos de domínio."""

    def assinar(
        self,
        assinante: AssinanteDeExtracaoRevisada,
    ) -> None:
        """Registra um assinante para receber eventos de extração revisada."""

    def publicar(
        self,
        evento: ExtracaoRevisada,
    ) -> tuple[object | None, ...]:
        """Publica o evento e devolve os resultados dos assinantes."""
