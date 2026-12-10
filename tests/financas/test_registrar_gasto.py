import pytest

from economia.financas.aplicacao.registrar_gasto import RegistrarGasto
from economia.financas.dominio.gastos import Gasto
from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)


class RepositorioEmMemoria:
    def __init__(self):
        self.gastos = {}

    def registrar(self, gasto):
        if gasto.documento_id in self.gastos:
            return False
        self.gastos[gasto.documento_id] = gasto
        return True

    def buscar_por_documento(self, documento_id):
        return self.gastos.get(documento_id)


def criar_gasto(documento_id="documento-1"):
    return Gasto(
        documento_id=documento_id,
        identificador_anonimo="123e4567-e89b-42d3-a456-426614174000",
        mes=MesDeReferencia("2026-12"),
        categoria=CategoriaDeGasto.MERCADO,
        valor=Dinheiro(2500),
    )


def test_registrar_gasto_persiste_documento():
    repositorio = RepositorioEmMemoria()
    caso_de_uso = RegistrarGasto(repositorio)
    gasto = criar_gasto()

    assert caso_de_uso.executar(gasto) is True

    assert repositorio.buscar_por_documento("documento-1") == gasto


def test_registrar_gasto_nao_duplica_documento():
    repositorio = RepositorioEmMemoria()
    caso_de_uso = RegistrarGasto(repositorio)
    gasto = criar_gasto()

    assert caso_de_uso.executar(gasto) is True
    assert caso_de_uso.executar(gasto) is False

    assert len(repositorio.gastos) == 1


def test_registrar_gastos_de_documentos_diferentes():
    repositorio = RepositorioEmMemoria()
    caso_de_uso = RegistrarGasto(repositorio)

    caso_de_uso.executar(criar_gasto("documento-1"))
    caso_de_uso.executar(criar_gasto("documento-2"))

    assert len(repositorio.gastos) == 2


def test_registrar_gasto_rejeita_objeto_invalido():
    repositorio = RepositorioEmMemoria()
    caso_de_uso = RegistrarGasto(repositorio)

    with pytest.raises(TypeError):
        caso_de_uso.executar({"documento_id": "documento-1"})
