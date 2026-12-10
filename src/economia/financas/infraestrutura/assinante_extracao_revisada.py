"""Assinante financeiro do evento ExtracaoRevisada."""

from uuid import UUID

from economia.compartilhado.eventos import ExtracaoRevisada
from economia.financas.aplicacao.portas import RepositorioDeGastos
from economia.financas.aplicacao.registrar_gasto import RegistrarGasto
from economia.financas.dominio.gastos import Gasto
from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)


def criar_assinante_de_gastos(
    repositorio: RepositorioDeGastos,
):
    """Cria um assinante que registra um gasto individual por documento."""

    caso_de_uso = RegistrarGasto(repositorio)

    def assinar(evento: ExtracaoRevisada) -> None:
        if evento.identificador is None:
            return

        # Valida o UUID antes de encaminhar o gasto ao repositório.
        UUID(evento.identificador)

        gasto = Gasto(
            documento_id=evento.documento_id,
            identificador_anonimo=evento.identificador,
            mes=MesDeReferencia(evento.mes),
            categoria=CategoriaDeGasto(evento.categoria),
            valor=Dinheiro(evento.total_centavos),
            mes_presumido=evento.mes_presumido,
        )

        caso_de_uso.executar(gasto)
        return

    return assinar
