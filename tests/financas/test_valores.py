import pytest

from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)


def test_dinheiro_guarda_centavos_inteiros():
    assert Dinheiro(1234).centavos == 1234


def test_dinheiro_permite_zero():
    assert Dinheiro(0).centavos == 0


def test_dinheiro_soma_sem_ponto_flutuante():
    resultado = Dinheiro(1050).somar(Dinheiro(250))
    assert resultado == Dinheiro(1300)


@pytest.mark.parametrize("valor", [1.5, "100", True])
def test_dinheiro_rejeita_tipos_invalidos(valor):
    with pytest.raises(TypeError):
        Dinheiro(valor)


def test_dinheiro_rejeita_valor_negativo():
    with pytest.raises(ValueError):
        Dinheiro(-1)


def test_dinheiro_e_imutavel():
    dinheiro = Dinheiro(100)
    with pytest.raises(AttributeError):
        dinheiro.centavos = 200


def test_mes_de_referencia_valido():
    mes = MesDeReferencia("2026-12")
    assert mes.ano == 2026
    assert mes.mes == 12


def test_mes_de_referencia_rejeita_tipo_invalido():
    with pytest.raises(TypeError):
        MesDeReferencia(202612)


@pytest.mark.parametrize(
    "valor",
    ["2026-00", "2026-13", "26-12", "2026/12", "2026-1", ""],
)
def test_mes_de_referencia_rejeita_formato_invalido(valor):
    with pytest.raises(ValueError):
        MesDeReferencia(valor)


@pytest.mark.parametrize(
    ("categoria", "valor"),
    [
        (CategoriaDeGasto.MERCADO, "mercado"),
        (CategoriaDeGasto.FARMACIA, "farmacia"),
        (CategoriaDeGasto.OUTRO, "outro"),
    ],
)
def test_categorias_de_gasto(categoria, valor):
    assert categoria.value == valor
