import pytest

from economia.financas.aplicacao.consultar_gasto_do_mes import (
    ConsultarGastoDoMes,
)
from economia.financas.dominio.gastos import Gasto
from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)

IDENTIFICADOR = "123e4567-e89b-42d3-a456-426614174000"


def criar_gasto(
    documento_id: str,
    mes: str,
    categoria: CategoriaDeGasto = CategoriaDeGasto.MERCADO,
    valor: int = 10000,
    mes_presumido: bool = False,
) -> Gasto:
    return Gasto(
        documento_id=documento_id,
        identificador_anonimo=IDENTIFICADOR,
        mes=MesDeReferencia(mes),
        categoria=categoria,
        valor=Dinheiro(valor),
        mes_presumido=mes_presumido,
    )


class RepositorioFalso:
    def __init__(self, gastos: tuple[Gasto, ...]) -> None:
        self.gastos = gastos
        self.consultas = []

    def listar_por_pessoa_e_periodo(
        self,
        identificador_anonimo: str,
        mes_inicial: MesDeReferencia,
        mes_final: MesDeReferencia,
    ) -> tuple[Gasto, ...]:
        self.consultas.append((identificador_anonimo, mes_inicial, mes_final))
        return tuple(
            gasto
            for gasto in self.gastos
            if gasto.identificador_anonimo == identificador_anonimo
            and mes_inicial.valor <= gasto.mes.valor <= mes_final.valor
        )

    def registrar(self, gasto: Gasto) -> None:
        raise NotImplementedError

    def buscar_por_documento(self, documento_id: str) -> Gasto | None:
        raise NotImplementedError


def test_consultar_mes_com_gastos():
    repositorio = RepositorioFalso(
        (
            criar_gasto("doc-1", "2026-12", valor=7250),
            criar_gasto("doc-2", "2026-12", valor=3500),
        )
    )
    caso_de_uso = ConsultarGastoDoMes(repositorio)

    resultado = caso_de_uso.executar(
        IDENTIFICADOR,
        MesDeReferencia("2026-12"),
        quantidade_meses_historico=0,
    )

    assert resultado.mes_atual.total == Dinheiro(10750)
    assert resultado.mes_atual.quantidade_documentos == 2
    assert resultado.historico == ()


def test_consultar_mes_sem_gastos():
    caso_de_uso = ConsultarGastoDoMes(RepositorioFalso(()))

    resultado = caso_de_uso.executar(
        IDENTIFICADOR,
        MesDeReferencia("2026-12"),
        quantidade_meses_historico=0,
    )

    assert resultado.mes_atual.total == Dinheiro(0)
    assert resultado.mes_atual.quantidade_documentos == 0
    assert resultado.historico == ()


def test_consultar_gastos_agrupados_por_categoria():
    repositorio = RepositorioFalso(
        (
            criar_gasto("doc-1", "2026-12", valor=7250),
            criar_gasto(
                "doc-2",
                "2026-12",
                categoria=CategoriaDeGasto.FARMACIA,
                valor=3500,
            ),
        )
    )
    caso_de_uso = ConsultarGastoDoMes(repositorio)

    resultado = caso_de_uso.executar(
        IDENTIFICADOR,
        MesDeReferencia("2026-12"),
        quantidade_meses_historico=0,
    )

    assert resultado.mes_atual.por_categoria == {
        CategoriaDeGasto.MERCADO: Dinheiro(7250),
        CategoriaDeGasto.FARMACIA: Dinheiro(3500),
    }


def test_consultar_quantidade_de_meses_presumidos():
    repositorio = RepositorioFalso(
        (
            criar_gasto("doc-1", "2026-12", mes_presumido=True),
            criar_gasto("doc-2", "2026-12", mes_presumido=False),
            criar_gasto("doc-3", "2026-12", mes_presumido=True),
        )
    )
    caso_de_uso = ConsultarGastoDoMes(repositorio)

    resultado = caso_de_uso.executar(
        IDENTIFICADOR,
        MesDeReferencia("2026-12"),
        quantidade_meses_historico=0,
    )

    assert resultado.mes_atual.quantidade_meses_presumidos == 2


def test_consultar_historico_anterior():
    repositorio = RepositorioFalso(
        (
            criar_gasto("doc-1", "2026-10", valor=5000),
            criar_gasto("doc-2", "2026-11", valor=7000),
            criar_gasto("doc-3", "2026-12", valor=9000),
        )
    )
    caso_de_uso = ConsultarGastoDoMes(repositorio)

    resultado = caso_de_uso.executar(
        IDENTIFICADOR,
        MesDeReferencia("2026-12"),
        quantidade_meses_historico=2,
    )

    assert len(resultado.historico) == 2
    assert resultado.historico[0].mes == MesDeReferencia("2026-10")
    assert resultado.historico[0].total == Dinheiro(5000)
    assert resultado.historico[1].mes == MesDeReferencia("2026-11")
    assert resultado.historico[1].total == Dinheiro(7000)


def test_historico_ignora_meses_sem_documentos():
    repositorio = RepositorioFalso(
        (
            criar_gasto("doc-1", "2026-10"),
            criar_gasto("doc-2", "2026-12"),
        )
    )
    caso_de_uso = ConsultarGastoDoMes(repositorio)

    resultado = caso_de_uso.executar(
        IDENTIFICADOR,
        MesDeReferencia("2026-12"),
        quantidade_meses_historico=2,
    )

    assert len(resultado.historico) == 1
    assert resultado.historico[0].mes == MesDeReferencia("2026-10")


def test_historico_funciona_na_virada_do_ano():
    repositorio = RepositorioFalso(
        (
            criar_gasto("doc-1", "2026-12"),
            criar_gasto("doc-2", "2027-01"),
        )
    )
    caso_de_uso = ConsultarGastoDoMes(repositorio)

    resultado = caso_de_uso.executar(
        IDENTIFICADOR,
        MesDeReferencia("2027-01"),
        quantidade_meses_historico=1,
    )

    assert resultado.mes_atual.mes == MesDeReferencia("2027-01")
    assert len(resultado.historico) == 1
    assert resultado.historico[0].mes == MesDeReferencia("2026-12")


def test_consulta_utiliza_intervalo_historico_configurado():
    repositorio = RepositorioFalso(())
    caso_de_uso = ConsultarGastoDoMes(repositorio)

    caso_de_uso.executar(
        IDENTIFICADOR,
        MesDeReferencia("2026-12"),
        quantidade_meses_historico=3,
    )

    identificador, mes_inicial, mes_final = repositorio.consultas[0]

    assert identificador == IDENTIFICADOR
    assert mes_inicial == MesDeReferencia("2026-09")
    assert mes_final == MesDeReferencia("2026-12")


def test_rejeita_identificador_vazio():
    caso_de_uso = ConsultarGastoDoMes(RepositorioFalso(()))

    with pytest.raises(ValueError):
        caso_de_uso.executar(
            "",
            MesDeReferencia("2026-12"),
        )


def test_rejeita_mes_invalido():
    caso_de_uso = ConsultarGastoDoMes(RepositorioFalso(()))

    with pytest.raises(TypeError):
        caso_de_uso.executar(IDENTIFICADOR, "2026-12")


def test_rejeita_quantidade_de_meses_negativa():
    caso_de_uso = ConsultarGastoDoMes(RepositorioFalso(()))

    with pytest.raises(ValueError):
        caso_de_uso.executar(
            IDENTIFICADOR,
            MesDeReferencia("2026-12"),
            quantidade_meses_historico=-1,
        )


def test_rejeita_quantidade_de_meses_nao_inteira():
    caso_de_uso = ConsultarGastoDoMes(RepositorioFalso(()))

    with pytest.raises(TypeError):
        caso_de_uso.executar(
            IDENTIFICADOR,
            MesDeReferencia("2026-12"),
            quantidade_meses_historico=1.5,
        )
