"""Implementação em memória do publicador de eventos."""

from economia.compartilhado.eventos import ExtracaoRevisada
from economia.compartilhado.portas_eventos import (
    AssinanteDeExtracaoRevisada,
)


class PublicadorDeEventosEmMemoria:
    """Publica eventos sincronamente para os assinantes registrados."""

    def __init__(self) -> None:
        self._assinantes: list[AssinanteDeExtracaoRevisada] = []

    def assinar(
        self,
        assinante: AssinanteDeExtracaoRevisada,
    ) -> None:
        """Registra um assinante, preservando a ordem de registro."""

        self._assinantes.append(assinante)

    def publicar(
        self,
        evento: ExtracaoRevisada,
    ) -> tuple[object | None, ...]:
        """Executa todos os assinantes sincronamente e preserva seus resultados."""

        return tuple(assinante(evento) for assinante in self._assinantes)
