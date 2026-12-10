"""Testes HTTP das rotas do contexto financeiro (Cifrão)."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from economia.api import financas
from economia.api.app import app
from economia.financas.dominio.gastos import Gasto, GastoDoMes
from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)

IDENTIFICADOR = "123e4567-e89b-42d3-a456-426614174000"
MES = "2026-12"


@pytest.fixture
def cliente():
    return TestClient(app)


@pytest.fixture
def repositorio(monkeypatch):
    repositorio_falso = MagicMock()

    # o repositório é cacheado entre requests: limpa o cache para cada teste
    # usar o dublê configurado aqui, e não o de um teste anterior
    financas.obter_repositorio_de_gastos.cache_clear()

    monkeypatch.setattr(
        financas.RepositorioDeGastosPostgres,
        "criar",
        lambda database_url: repositorio_falso,
    )

    monkeypatch.setattr(
        financas,
        "obter_configuracao",
        lambda: SimpleNamespace(database_url="postgresql://teste"),
    )

    return repositorio_falso


def criar_mes(
    mes="2026-12",
    total_centavos=15000,
    por_categoria=None,
    quantidade_documentos=2,
    quantidade_meses_presumidos=1,
):
    """Cria um agregado mensal usando as entidades reais do domínio."""

    referencia = MesDeReferencia(mes)

    if por_categoria is None:
        por_categoria = {"mercado": total_centavos}

    gastos = []
    indice_documento = 0

    for nome_categoria, valor_categoria in por_categoria.items():
        categoria = CategoriaDeGasto(nome_categoria)

        quantidade_categoria = (
            quantidade_documentos - indice_documento
            if nome_categoria == list(por_categoria)[-1]
            else 1
        )

        if quantidade_categoria <= 0:
            continue

        valor_por_documento, resto = divmod(
            valor_categoria,
            quantidade_categoria,
        )

        for indice in range(quantidade_categoria):
            valor = valor_por_documento + (1 if indice < resto else 0)

            gastos.append(
                Gasto(
                    documento_id=f"documento-{mes}-{indice_documento}",
                    identificador_anonimo=IDENTIFICADOR,
                    mes=referencia,
                    categoria=categoria,
                    valor=Dinheiro(valor),
                    mes_presumido=(len(gastos) < quantidade_meses_presumidos),
                )
            )

            indice_documento += 1

    return GastoDoMes(
        identificador_anonimo=IDENTIFICADOR,
        mes=referencia,
        gastos=tuple(gastos),
    )


def preparar_consulta(monkeypatch, mes_atual=None, historico=None):
    resultado = SimpleNamespace(
        mes_atual=mes_atual or criar_mes(),
        historico=historico or [],
    )

    caso_de_uso = MagicMock()
    caso_de_uso.executar.return_value = resultado

    monkeypatch.setattr(
        financas,
        "ConsultarGastoDoMes",
        lambda repositorio: caso_de_uso,
    )

    return caso_de_uso


def test_consulta_gastos_retorna_total_e_historico(
    cliente,
    repositorio,
    monkeypatch,
):
    historico = [
        criar_mes(
            mes="2026-11",
            total_centavos=12000,
            quantidade_documentos=1,
            quantidade_meses_presumidos=0,
        )
    ]

    caso_de_uso = preparar_consulta(
        monkeypatch,
        mes_atual=criar_mes(),
        historico=historico,
    )

    resposta = cliente.get(
        f"/api/v1/gastos?mes={MES}",
        headers={"X-Identificador-Anonimo": IDENTIFICADOR},
    )

    assert resposta.status_code == 200

    dados = resposta.json()

    assert dados["mes"] == MES
    assert dados["total_centavos"] == 15000
    assert dados["por_categoria"] == {"mercado": 15000}
    assert dados["quantidade_documentos"] == 2
    assert dados["quantidade_meses_presumidos"] == 1
    assert len(dados["historico"]) == 1

    caso_de_uso.executar.assert_called_once()


def test_consulta_gastos_sem_historico_retorna_lista_vazia(
    cliente,
    repositorio,
    monkeypatch,
):
    preparar_consulta(
        monkeypatch,
        mes_atual=criar_mes(
            total_centavos=0,
            por_categoria={},
            quantidade_documentos=0,
            quantidade_meses_presumidos=0,
        ),
        historico=[],
    )

    resposta = cliente.get(
        f"/api/v1/gastos?mes={MES}",
        headers={"X-Identificador-Anonimo": IDENTIFICADOR},
    )

    assert resposta.status_code == 200

    dados = resposta.json()

    assert dados["total_centavos"] == 0
    assert dados["quantidade_documentos"] == 0
    assert dados["historico"] == []


def test_consulta_gastos_rejeita_identificador_invalido(
    cliente,
    repositorio,
):
    resposta = cliente.get(
        f"/api/v1/gastos?mes={MES}",
        headers={"X-Identificador-Anonimo": "identificador-invalido"},
    )

    assert resposta.status_code == 422


def test_consulta_gastos_rejeita_mes_invalido(
    cliente,
    repositorio,
):
    resposta = cliente.get(
        "/api/v1/gastos?mes=2026-13",
        headers={"X-Identificador-Anonimo": IDENTIFICADOR},
    )

    assert resposta.status_code == 422


def test_consulta_gastos_exige_identificador(
    cliente,
    repositorio,
):
    resposta = cliente.get(f"/api/v1/gastos?mes={MES}")

    assert resposta.status_code == 422


def test_consulta_gastos_isola_dados_por_identificador(
    cliente,
    repositorio,
    monkeypatch,
):
    caso_de_uso = preparar_consulta(monkeypatch)

    resposta = cliente.get(
        f"/api/v1/gastos?mes={MES}",
        headers={"X-Identificador-Anonimo": IDENTIFICADOR},
    )

    assert resposta.status_code == 200

    argumentos = caso_de_uso.executar.call_args

    assert argumentos is not None
    assert argumentos.kwargs["identificador_anonimo"] == IDENTIFICADOR
    assert isinstance(argumentos.kwargs["mes"], MesDeReferencia)
