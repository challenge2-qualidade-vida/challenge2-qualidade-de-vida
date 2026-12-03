import pytest

from economia.compartilhado.eventos import ExtracaoRevisada
from economia.compartilhado.infraestrutura.assinante_gastos import (
    criar_assinante_de_gastos,
)


class GastosFake:
    def __init__(self):
        self.somas = []

    def somar(self, identificador, ano_mes, categoria, valor_centavos):
        self.somas.append((identificador, ano_mes, categoria, valor_centavos))
        return 5000


def criar_evento(**alteracoes):
    dados = {
        "documento_id": "doc-123",
        "identificador": "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c",
        "categoria": "mercado",
        "mes": "2026-11",
        "mes_presumido": False,
        "total_centavos": 3606,
        "revisada_pela_pessoa": True,
        "alimentos": ("tomate", "arroz"),
    }
    dados.update(alteracoes)
    return ExtracaoRevisada(**dados)


def test_assinante_registra_gasto_e_devolve_acumulado():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    resultado = assinante(criar_evento())

    assert repositorio.somas == [
        ("3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c", "2026-11", "mercado", 3606)
    ]
    assert resultado == {
        "mes": "2026-11",
        "categoria": "mercado",
        "valor_da_nota_centavos": 3606,
        "acumulado_centavos": 5000,
        "mes_presumido": False,
    }


def test_assinante_ignora_evento_sem_identificador():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    resultado = assinante(criar_evento(identificador=None))

    assert resultado is None
    assert repositorio.somas == []


def test_assinante_ignora_valor_negativo():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    resultado = assinante(criar_evento(total_centavos=-1))

    assert resultado is None
    assert repositorio.somas == []


def test_assinante_permite_valor_zero():
    repositorio = GastosFake()
    assinante = criar_assinante_de_gastos(repositorio)

    resultado = assinante(criar_evento(total_centavos=0))

    assert repositorio.somas[0][3] == 0
    assert resultado["valor_da_nota_centavos"] == 0


def test_assinante_propaga_falha_do_repositorio():
    class RepositorioComFalha:
        def somar(self, *args):
            raise RuntimeError("Banco indisponível")

    assinante = criar_assinante_de_gastos(RepositorioComFalha())

    with pytest.raises(RuntimeError, match="Banco indisponível"):
        assinante(criar_evento())
