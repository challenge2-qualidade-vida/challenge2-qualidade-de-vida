
"""Testes do repositório Redis de estado dos documentos."""

import json
from unittest.mock import Mock

import pytest

from economia.leitura_documentos.aplicacao.portas_documentos import (
    EstadoDocumento,
)
from economia.leitura_documentos.infraestrutura.repositorio_estado_documento_redis import (
    RepositorioEstadoDocumentoRedis,
)


@pytest.fixture
def cliente_redis() -> Mock:
    """Cria um cliente Redis simulado."""

    return Mock()


@pytest.fixture
def repositorio(
    cliente_redis: Mock,
) -> RepositorioEstadoDocumentoRedis:
    """Cria o repositório com cliente Redis simulado."""

    return RepositorioEstadoDocumentoRedis(
        cliente=cliente_redis,
        ttl_segundos=86400,
    )


@pytest.fixture
def estado_documento() -> EstadoDocumento:
    """Fornece um estado inicial de documento."""

    return {
        "documento_id": "documento-123",
        "tipo": "imagem",
        "pergunta": "Quais produtos aparecem nesta nota?",
        "status": "validado",
        "resposta": None,
        "itens": None,
        "mensagem_erro": None,
    }


def test_salva_estado_sem_ttl(
    cliente_redis: Mock,
    repositorio: RepositorioEstadoDocumentoRedis,
    estado_documento: EstadoDocumento,
) -> None:
    """Salva o estado inicial sem definir expiração."""

    repositorio.salvar(estado_documento)

    cliente_redis.set.assert_called_once_with(
        "economia:documento:documento-123",
        json.dumps(estado_documento, ensure_ascii=False),
    )


def test_obtem_estado_em_bytes(
    cliente_redis: Mock,
    repositorio: RepositorioEstadoDocumentoRedis,
    estado_documento: EstadoDocumento,
) -> None:
    """Recupera e decodifica o estado armazenado em bytes."""

    cliente_redis.get.return_value = json.dumps(
        estado_documento,
        ensure_ascii=False,
    ).encode("utf-8")

    resultado = repositorio.obter("documento-123")

    assert resultado == estado_documento
    cliente_redis.get.assert_called_once_with(
        "economia:documento:documento-123"
    )


def test_retorna_none_quando_documento_nao_existe(
    cliente_redis: Mock,
    repositorio: RepositorioEstadoDocumentoRedis,
) -> None:
    """Retorna None quando não há estado armazenado."""

    cliente_redis.get.return_value = None

    resultado = repositorio.obter("inexistente")

    assert resultado is None


def test_atualiza_estado_sem_ttl_quando_nao_terminal(
    cliente_redis: Mock,
    repositorio: RepositorioEstadoDocumentoRedis,
    estado_documento: EstadoDocumento,
) -> None:
    """Atualiza o estado sem expiração enquanto estiver ativo."""

    cliente_redis.get.return_value = json.dumps(estado_documento)

    repositorio.atualizar(
        "documento-123",
        {"status": "processando"},
    )

    estado_esperado = {
        **estado_documento,
        "status": "processando",
    }

    cliente_redis.set.assert_called_once_with(
        "economia:documento:documento-123",
        json.dumps(estado_esperado, ensure_ascii=False),
    )


@pytest.mark.parametrize("status", ["extraido", "falhou"])
def test_aplica_ttl_quando_estado_e_terminal(
    cliente_redis: Mock,
    repositorio: RepositorioEstadoDocumentoRedis,
    estado_documento: EstadoDocumento,
    status: str,
) -> None:
    """Aplica TTL padrão após conclusão ou falha."""

    cliente_redis.get.return_value = json.dumps(estado_documento)

    repositorio.atualizar(
        "documento-123",
        {"status": status},
    )

    estado_esperado = {
        **estado_documento,
        "status": status,
    }

    cliente_redis.set.assert_called_once_with(
        "economia:documento:documento-123",
        json.dumps(estado_esperado, ensure_ascii=False),
        ex=86400,
    )


def test_aplica_ttl_personalizado(
    cliente_redis: Mock,
    repositorio: RepositorioEstadoDocumentoRedis,
    estado_documento: EstadoDocumento,
) -> None:
    """Permite informar um TTL específico para estado terminal."""

    cliente_redis.get.return_value = json.dumps(estado_documento)

    repositorio.atualizar(
        "documento-123",
        {"status": "extraido"},
        ttl_segundos=3600,
    )

    chamada = cliente_redis.set.call_args

    assert chamada.kwargs["ex"] == 3600


def test_rejeita_ttl_zero(
    cliente_redis: Mock,
    repositorio: RepositorioEstadoDocumentoRedis,
    estado_documento: EstadoDocumento,
) -> None:
    """Rejeita TTL zero para estados terminais."""

    cliente_redis.get.return_value = json.dumps(estado_documento)

    with pytest.raises(ValueError, match="TTL deve ser maior que zero"):
        repositorio.atualizar(
            "documento-123",
            {"status": "extraido"},
            ttl_segundos=0,
        )

    cliente_redis.set.assert_not_called()


def test_lanca_erro_quando_atualiza_documento_inexistente(
    cliente_redis: Mock,
    repositorio: RepositorioEstadoDocumentoRedis,
) -> None:
    """Lança KeyError ao atualizar documento inexistente."""

    cliente_redis.get.return_value = None

    with pytest.raises(KeyError, match="Documento não encontrado"):
        repositorio.atualizar(
            "inexistente",
            {"status": "processando"},
        )


def test_exclui_estado(
    cliente_redis: Mock,
    repositorio: RepositorioEstadoDocumentoRedis,
) -> None:
    """Exclui o estado do documento no Redis."""

    repositorio.excluir("documento-123")

    cliente_redis.delete.assert_called_once_with(
        "economia:documento:documento-123"
    )


def test_rejeita_ttl_padrao_invalido(
    cliente_redis: Mock,
) -> None:
    """Rejeita configuração de TTL não positiva."""

    with pytest.raises(ValueError, match="TTL deve ser maior que zero"):
        RepositorioEstadoDocumentoRedis(
            cliente=cliente_redis,
            ttl_segundos=0,
        )
