"""Rotas HTTP do contexto financeiro (Cifrão)."""

from functools import cache
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from economia.api.evidencias import RotaComProblemDetails
from economia.compartilhado.configuracao import obter_configuracao
from economia.conversa.dominio.identificadores import IdentificadorAnonimo
from economia.financas.aplicacao.consultar_gasto_do_mes import (
    ConsultarGastoDoMes,
    ResultadoConsultaDeGastos,
)
from economia.financas.aplicacao.portas import RepositorioDeGastos
from economia.financas.dominio.gastos import GastoDoMes
from economia.financas.dominio.valores import MesDeReferencia
from economia.financas.infraestrutura.repositorio_gastos_postgres import (
    RepositorioDeGastosPostgres,
)

roteador = APIRouter(route_class=RotaComProblemDetails)


@cache
def obter_repositorio_de_gastos() -> RepositorioDeGastos:
    """Reutiliza o repositório financeiro (e o engine) entre as requisições.

    Antes, cada request criava um engine novo. O cache segue o padrão já usado
    em `_publicador_de_eventos` (documentos e worker); em testes, limpe com
    `obter_repositorio_de_gastos.cache_clear()` ao trocar a configuração.
    """
    configuracao = obter_configuracao()
    return RepositorioDeGastosPostgres.criar(configuracao.database_url)


def obter_caso_consultar_gastos() -> ConsultarGastoDoMes:
    """Monta o caso de uso de consulta financeira."""
    return ConsultarGastoDoMes(obter_repositorio_de_gastos())


def _serializar_mes(resultado: GastoDoMes) -> dict[str, object]:
    """Converte um agregado mensal para o contrato HTTP."""
    return {
        "mes": resultado.mes.valor,
        "total_centavos": resultado.total.centavos,
        "por_categoria": {
            categoria.value: valor.centavos
            for categoria, valor in resultado.por_categoria.items()
        },
        "quantidade_documentos": resultado.quantidade_documentos,
        "quantidade_meses_presumidos": (resultado.quantidade_meses_presumidos),
    }


def _serializar_resultado(
    resultado: ResultadoConsultaDeGastos,
) -> dict[str, object]:
    """Converte a consulta mensal e o histórico para o contrato HTTP."""
    return {
        **_serializar_mes(resultado.mes_atual),
        "historico": [_serializar_mes(mes) for mes in resultado.historico],
    }


@roteador.get(
    "/api/v1/gastos",
    tags=["finanças"],
    summary="Consulta os gastos mensais e o histórico da pessoa",
)
def consultar_gastos(
    mes: Annotated[
        str,
        Query(
            description="Mês de referência no formato AAAA-MM",
            examples=["2026-12"],
        ),
    ],
    identificador_anonimo: Annotated[
        str,
        Header(
            alias="X-Identificador-Anonimo",
            description="UUID v4 que identifica anonimamente a pessoa",
        ),
    ],
    caso_de_uso: Annotated[
        ConsultarGastoDoMes,
        Depends(obter_caso_consultar_gastos),
    ],
) -> dict[str, object]:
    """Consulta os gastos do mês informado e os meses anteriores disponíveis."""

    identificador = IdentificadorAnonimo.ler(identificador_anonimo)
    if identificador is None:
        raise HTTPException(
            status_code=422,
            detail="O cabeçalho X-Identificador-Anonimo precisa conter um UUID v4.",
        )

    try:
        mes_referencia = MesDeReferencia(mes)
    except (TypeError, ValueError) as erro:
        raise HTTPException(
            status_code=422,
            detail="O mês precisa estar no formato AAAA-MM.",
        ) from erro

    resultado = caso_de_uso.executar(
        identificador_anonimo=identificador.valor,
        mes=mes_referencia,
    )

    return _serializar_resultado(resultado)
