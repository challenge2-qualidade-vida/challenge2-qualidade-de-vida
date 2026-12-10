"""Caso de uso para registro de gastos."""

from economia.financas.aplicacao.portas import RepositorioDeGastos
from economia.financas.dominio.gastos import Gasto


class RegistrarGasto:
    """Registra no Cifrão o gasto de um documento revisado."""

    def __init__(self, repositorio: RepositorioDeGastos) -> None:
        self._repositorio = repositorio

    def executar(self, gasto: Gasto) -> bool:
        """Registra o gasto por meio do repositório.

        Retorna True quando o gasto foi registrado agora ou atualizado porque
        algum campo mudou (segunda revisão do mesmo documento), e False só
        quando o documento já estava registrado com os mesmos valores.
        """

        if not isinstance(gasto, Gasto):
            raise TypeError("O registro precisa receber um objeto Gasto")

        return self._repositorio.registrar(gasto)
