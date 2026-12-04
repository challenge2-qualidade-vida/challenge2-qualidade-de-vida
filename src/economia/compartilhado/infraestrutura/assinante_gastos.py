"""Assinante provisório de gastos para o evento ExtracaoRevisada."""

from typing import Protocol

from economia.compartilhado.eventos import ExtracaoRevisada


class RepositorioDeGastos(Protocol):
    """Contrato mínimo para registrar gastos."""

    def somar(
        self,
        identificador: str,
        ano_mes: str,
        categoria: str,
        valor_centavos: int,
    ) -> int:
        """Soma o valor e devolve o acumulado do mês."""


def criar_assinante_de_gastos(
    repositorio: RepositorioDeGastos,
):
    """Cria um assinante que registra o gasto e devolve o acumulado."""

    def assinar(evento: ExtracaoRevisada) -> dict[str, object] | None:
        if evento.identificador is None or evento.total_centavos < 0:
            return None

        acumulado = repositorio.somar(
            evento.identificador,
            evento.mes,
            evento.categoria,
            evento.total_centavos,
        )

        return {
            "mes": evento.mes,
            "categoria": evento.categoria,
            "valor_da_nota_centavos": evento.total_centavos,
            "acumulado_centavos": acumulado,
            "mes_presumido": evento.mes_presumido,
        }

    return assinar
