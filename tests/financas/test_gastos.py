import pytest

from economia.financas.dominio.gastos import Gasto, GastoDoMes
from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)

IDENTIFICADOR = "123e4567-e89b-42d3-a456-426614174000"
MES = MesDeReferencia("2026-12")


def criar_gasto(
    documento_id="documento-1",
    identificador=IDENTIFICADOR,
    mes=MES,
    categoria=CategoriaDeGasto.MERCADO,
    valor=None,
    mes_presumido=False,
):
    if valor is None:
        valor = Dinheiro(1500)

    return Gasto(
        documento_id=documento_id,
        identificador_anonimo=identificador,
        mes=mes,
        categoria=categoria,
        valor=valor,
        mes_presumido=mes_presumido,
    )


def test_gasto_registra_dados_do_documento():
    gasto = criar_gasto()

    assert gasto.documento_id == "documento-1"
    assert gasto.identificador_anonimo == IDENTIFICADOR
    assert gasto.mes == MES
    assert gasto.categoria == CategoriaDeGasto.MERCADO
    assert gasto.valor == Dinheiro(1500)
    assert gasto.mes_presumido is False


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("documento_id", ""),
        ("identificador_anonimo", ""),
    ],
)
def test_gasto_rejeita_identificadores_vazios(campo, valor):
    dados = {
        "documento_id": "documento-1",
        "identificador_anonimo": IDENTIFICADOR,
        "mes": MES,
        "categoria": CategoriaDeGasto.MERCADO,
        "valor": Dinheiro(1500),
        "mes_presumido": False,
    }
    dados[campo] = valor

    with pytest.raises(ValueError):
        Gasto(**dados)


def test_gasto_rejeita_tipo_de_mes_invalido():
    with pytest.raises(TypeError):
        criar_gasto(mes="2026-12")


def test_gasto_rejeita_tipo_de_categoria_invalido():
    with pytest.raises(TypeError):
        criar_gasto(categoria="alimentacao")


def test_gasto_rejeita_tipo_de_valor_invalido():
    with pytest.raises(TypeError):
        criar_gasto(valor=1500)


def test_gasto_rejeita_mes_presumido_nao_booleano():
    with pytest.raises(TypeError):
        criar_gasto(mes_presumido=1)


def test_gasto_do_mes_calcula_total_em_centavos():
    gastos = (
        criar_gasto("documento-1", valor=Dinheiro(1050)),
        criar_gasto("documento-2", valor=Dinheiro(250)),
    )

    agregado = GastoDoMes(IDENTIFICADOR, MES, gastos)

    assert agregado.total == Dinheiro(1300)


def test_gasto_do_mes_calcula_totais_por_categoria():
    gastos = (
        criar_gasto(
            "documento-1",
            categoria=CategoriaDeGasto.MERCADO,
            valor=Dinheiro(1000),
        ),
        criar_gasto(
            "documento-2",
            categoria=CategoriaDeGasto.MERCADO,
            valor=Dinheiro(500),
        ),
        criar_gasto(
            "documento-3",
            categoria=CategoriaDeGasto.FARMACIA,
            valor=Dinheiro(300),
        ),
    )

    agregado = GastoDoMes(IDENTIFICADOR, MES, gastos)

    assert agregado.por_categoria == {
        CategoriaDeGasto.MERCADO: Dinheiro(1500),
        CategoriaDeGasto.FARMACIA: Dinheiro(300),
    }


def test_gasto_do_mes_conta_documentos():
    gastos = (
        criar_gasto("documento-1"),
        criar_gasto("documento-2"),
    )

    agregado = GastoDoMes(IDENTIFICADOR, MES, gastos)

    assert agregado.quantidade_documentos == 2


def test_gasto_do_mes_conta_meses_presumidos():
    gastos = (
        criar_gasto("documento-1", mes_presumido=True),
        criar_gasto("documento-2", mes_presumido=False),
        criar_gasto("documento-3", mes_presumido=True),
    )

    agregado = GastoDoMes(IDENTIFICADOR, MES, gastos)

    assert agregado.quantidade_meses_presumidos == 2


def test_gasto_do_mes_vazio_tem_total_zero():
    agregado = GastoDoMes(IDENTIFICADOR, MES, ())

    assert agregado.total == Dinheiro(0)
    assert agregado.por_categoria == {}
    assert agregado.quantidade_documentos == 0


def test_gasto_do_mes_nao_permite_misturar_pessoas():
    gastos = (
        criar_gasto("documento-1"),
        criar_gasto("documento-2", identificador="outro-identificador"),
    )

    with pytest.raises(ValueError):
        GastoDoMes(IDENTIFICADOR, MES, gastos)


def test_gasto_do_mes_nao_permite_misturar_meses():
    gastos = (
        criar_gasto("documento-1"),
        criar_gasto("documento-2", mes=MesDeReferencia("2026-11")),
    )

    with pytest.raises(ValueError):
        GastoDoMes(IDENTIFICADOR, MES, gastos)


def test_gasto_do_mes_rejeita_lista_mutavel():
    with pytest.raises(TypeError):
        GastoDoMes(IDENTIFICADOR, MES, [])
