import pytest

from economia.compartilhado.eventos import ExtracaoRevisada
from economia.financas.dominio.gastos import Gasto
from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)
from economia.financas.infraestrutura.assinante_extracao_revisada import (
    criar_assinante_de_gastos,
)

IDENTIFICADOR = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"


class GastosFake:
    def __init__(self):
        self.registros = []

    def registrar(self, gasto):
        for indice, existente in enumerate(self.registros):
            if existente.documento_id == gasto.documento_id:
                if existente == gasto:
                    return False
                self.registros[indice] = gasto
                return True
        self.registros.append(gasto)
        return True

    def buscar_por_documento(self, documento_id):
        return next(
            (gasto for gasto in self.registros if gasto.documento_id == documento_id),
            None,
        )

    def listar_por_pessoa_e_periodo(self, *args):
        return []


def criar_evento(**alteracoes):
    dados = {
        "documento_id": "doc-123",
        "identificador": IDENTIFICADOR,
        "categoria": "mercado",
        "mes": "2026-11",
        "mes_presumido": False,
        "total_centavos": 3606,
        "revisada_pela_pessoa": True,
        "alimentos": ("tomate", "arroz"),
    }
    dados.update(alteracoes)
    return ExtracaoRevisada(**dados)


def test_assinante_registra_gasto_individual():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    resultado = assinante(criar_evento())

    assert resultado is None
    assert len(repositorio.registros) == 1

    gasto = repositorio.registros[0]
    assert isinstance(gasto, Gasto)
    assert gasto.documento_id == "doc-123"
    assert gasto.identificador_anonimo == IDENTIFICADOR
    assert gasto.mes == MesDeReferencia("2026-11")
    assert gasto.categoria is CategoriaDeGasto.MERCADO
    assert gasto.valor == Dinheiro(3606)
    assert gasto.mes_presumido is False


def test_assinante_ignora_evento_sem_identificador():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    resultado = assinante(criar_evento(identificador=None))

    assert resultado is None
    assert repositorio.registros == []


def test_assinante_rejeita_uuid_invalido():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    with pytest.raises(ValueError):
        assinante(criar_evento(identificador="identificador-invalido"))

    assert repositorio.registros == []


def test_assinante_rejeita_mes_invalido():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    with pytest.raises(ValueError, match="AAAA-MM"):
        assinante(criar_evento(mes="2026-13"))

    assert repositorio.registros == []


def test_assinante_rejeita_categoria_invalida():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    with pytest.raises(ValueError):
        assinante(criar_evento(categoria="categoria-invalida"))

    assert repositorio.registros == []


def test_assinante_rejeita_valor_negativo():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    with pytest.raises(ValueError, match="não pode ser negativo"):
        assinante(criar_evento(total_centavos=-1))

    assert repositorio.registros == []


def test_assinante_permite_valor_zero():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    assinante(criar_evento(total_centavos=0))

    assert len(repositorio.registros) == 1
    assert repositorio.registros[0].valor == Dinheiro(0)


def test_assinante_propaga_falha_do_repositorio():
    class RepositorioComFalha:
        def registrar(self, gasto):
            raise RuntimeError("Banco indisponível")

    assinante = criar_assinante_de_gastos(RepositorioComFalha())

    with pytest.raises(RuntimeError, match="Banco indisponível"):
        assinante(criar_evento())
