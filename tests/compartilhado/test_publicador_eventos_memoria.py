"""Testes do publicador de eventos em memória."""

import pytest

from economia.compartilhado.eventos import ExtracaoRevisada
from economia.compartilhado.infraestrutura.publicador_eventos_memoria import (
    PublicadorDeEventosEmMemoria,
)


@pytest.fixture
def evento() -> ExtracaoRevisada:
    return ExtracaoRevisada(
        documento_id="doc-123",
        identificador="pessoa-anonima",
        categoria="mercado",
        mes="2026-12",
        mes_presumido=False,
        total_centavos=15000,
        revisada_pela_pessoa=True,
        alimentos=("arroz", "feijão"),
    )


def test_publica_evento_para_todos_os_assinantes(
    evento: ExtracaoRevisada,
) -> None:
    publicador = PublicadorDeEventosEmMemoria()
    recebidos: list[ExtracaoRevisada] = []

    publicador.assinar(recebidos.append)
    publicador.assinar(recebidos.append)

    publicador.publicar(evento)

    assert recebidos == [evento, evento]


def test_executa_assinantes_na_ordem_de_registro(
    evento: ExtracaoRevisada,
) -> None:
    publicador = PublicadorDeEventosEmMemoria()
    ordem: list[str] = []

    publicador.assinar(lambda _: ordem.append("primeiro"))
    publicador.assinar(lambda _: ordem.append("segundo"))
    publicador.assinar(lambda _: ordem.append("terceiro"))

    publicador.publicar(evento)

    assert ordem == ["primeiro", "segundo", "terceiro"]


def test_propaga_excecao_e_interrompe_proximos_assinantes(
    evento: ExtracaoRevisada,
) -> None:
    publicador = PublicadorDeEventosEmMemoria()
    executados: list[str] = []

    def assinante_com_erro(_: ExtracaoRevisada) -> None:
        executados.append("segundo")
        raise RuntimeError("Falha no assinante")

    publicador.assinar(lambda _: executados.append("primeiro"))
    publicador.assinar(assinante_com_erro)
    publicador.assinar(lambda _: executados.append("terceiro"))

    with pytest.raises(RuntimeError, match="Falha no assinante"):
        publicador.publicar(evento)

    assert executados == ["primeiro", "segundo"]
