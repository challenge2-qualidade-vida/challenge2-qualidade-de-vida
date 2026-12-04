"""Caso de uso para consulta mensal e histórica de gastos."""

from dataclasses import dataclass

from economia.financas.aplicacao.portas import RepositorioDeGastos
from economia.financas.dominio.gastos import GastoDoMes
from economia.financas.dominio.valores import MesDeReferencia


@dataclass(frozen=True)
class ResultadoConsultaDeGastos:
    """Resultado da consulta mensal e do histórico de gastos."""

    mes_atual: GastoDoMes
    historico: tuple[GastoDoMes, ...]


class ConsultarGastoDoMes:
    """Consulta os gastos de uma pessoa em um mês e nos meses anteriores."""

    def __init__(self, repositorio: RepositorioDeGastos) -> None:
        self._repositorio = repositorio

    def executar(
        self,
        identificador_anonimo: str,
        mes: MesDeReferencia,
        quantidade_meses_historico: int = 5,
    ) -> ResultadoConsultaDeGastos:
        """Retorna o mês solicitado e os meses anteriores disponíveis."""

        if not isinstance(identificador_anonimo, str):
            raise TypeError("O identificador anônimo precisa ser uma string")

        if not identificador_anonimo.strip():
            raise ValueError("O identificador anônimo não pode ser vazio")

        if not isinstance(mes, MesDeReferencia):
            raise TypeError("O mês precisa ser um MesDeReferencia")

        if isinstance(quantidade_meses_historico, bool) or not isinstance(
            quantidade_meses_historico, int
        ):
            raise TypeError("A quantidade de meses precisa ser um inteiro")

        if quantidade_meses_historico < 0:
            raise ValueError("A quantidade de meses não pode ser negativa")

        mes_inicial = self._subtrair_meses(
            mes,
            quantidade_meses_historico,
        )

        gastos = self._repositorio.listar_por_pessoa_e_periodo(
            identificador_anonimo,
            mes_inicial,
            mes,
        )

        meses = [mes_inicial.valor]
        meses.extend(
            self._meses_entre(
                mes_inicial,
                mes,
            )
        )

        agregados = tuple(
            GastoDoMes(
                identificador_anonimo=identificador_anonimo,
                mes=MesDeReferencia(mes_referencia),
                gastos=tuple(
                    gasto for gasto in gastos if gasto.mes.valor == mes_referencia
                ),
            )
            for mes_referencia in meses
        )

        mes_atual = agregados[-1]
        historico = tuple(
            agregado
            for agregado in agregados[:-1]
            if agregado.quantidade_documentos > 0
        )

        return ResultadoConsultaDeGastos(
            mes_atual=mes_atual,
            historico=historico,
        )

    @staticmethod
    def _subtrair_meses(
        mes: MesDeReferencia,
        quantidade: int,
    ) -> MesDeReferencia:
        """Calcula o mês inicial do intervalo histórico."""

        indice = mes.ano * 12 + mes.mes - 1 - quantidade
        ano, mes_numero = divmod(indice, 12)

        return MesDeReferencia(f"{ano:04d}-{mes_numero + 1:02d}")

    @staticmethod
    def _meses_entre(
        mes_inicial: MesDeReferencia,
        mes_final: MesDeReferencia,
    ) -> tuple[str, ...]:
        """Gera os meses entre o início e o fim, sem incluir o início."""

        meses = []
        indice_inicial = mes_inicial.ano * 12 + mes_inicial.mes - 1
        indice_final = mes_final.ano * 12 + mes_final.mes - 1

        for indice in range(indice_inicial + 1, indice_final + 1):
            ano, mes_numero = divmod(indice, 12)
            meses.append(f"{ano:04d}-{mes_numero + 1:02d}")

        return tuple(meses)
