
"""Testes do adaptador de fila RQ para documentos."""

from unittest.mock import Mock

import pytest

from economia.leitura_documentos.aplicacao.portas_documentos import (
    ArquivoParaProcessamento,
)
from economia.leitura_documentos.infraestrutura.fila_documentos_rq import (
    FilaDocumentosRQ,
)


@pytest.fixture
def arquivo() -> ArquivoParaProcessamento:
    """Fornece um documento pronto para processamento."""

    return {
        "documento_id": "documento-123",
        "pergunta": "Quais produtos aparecem nesta nota?",
        "caminho_arquivo": __import__("pathlib").Path(
            "/tmp/documento-123.pdf"
        ),
        "tipo": "pdf",
    }


@pytest.fixture
def fila_rq() -> Mock:
    """Cria uma fila RQ simulada."""

    fila = Mock()
    tarefa = Mock()
    tarefa.id = "tarefa-456"
    fila.enqueue.return_value = tarefa
    return fila


@pytest.fixture
def funcao_processamento() -> Mock:
    """Cria uma função de processamento simulada."""

    return Mock()


def test_enfileira_documento_e_retorna_id(
    fila_rq: Mock,
    funcao_processamento: Mock,
    arquivo: ArquivoParaProcessamento,
) -> None:
    """Enfileira o documento e retorna o ID da tarefa."""

    adaptador = FilaDocumentosRQ(
        fila=fila_rq,
        funcao_processamento=funcao_processamento,
    )

    resultado = adaptador.enfileirar(arquivo)

    assert resultado == "tarefa-456"
    fila_rq.enqueue.assert_called_once_with(
        funcao_processamento,
        arquivo,
        result_ttl=86400,
        failure_ttl=86400,
    )


def test_utiliza_ttl_personalizado(
    fila_rq: Mock,
    funcao_processamento: Mock,
    arquivo: ArquivoParaProcessamento,
) -> None:
    """Encaminha o TTL personalizado para a fila RQ."""

    adaptador = FilaDocumentosRQ(
        fila=fila_rq,
        funcao_processamento=funcao_processamento,
        ttl_segundos=3600,
    )

    adaptador.enfileirar(arquivo)

    chamada = fila_rq.enqueue.call_args

    assert chamada.kwargs["result_ttl"] == 3600
    assert chamada.kwargs["failure_ttl"] == 3600


def test_propaga_falha_ao_enfileirar(
    fila_rq: Mock,
    funcao_processamento: Mock,
    arquivo: ArquivoParaProcessamento,
) -> None:
    """Propaga a falha da fila para o caso de uso tratar."""

    fila_rq.enqueue.side_effect = ConnectionError("Redis indisponível")

    adaptador = FilaDocumentosRQ(
        fila=fila_rq,
        funcao_processamento=funcao_processamento,
    )

    with pytest.raises(ConnectionError, match="Redis indisponível"):
        adaptador.enfileirar(arquivo)


@pytest.mark.parametrize("ttl", [0, -1])
def test_rejeita_ttl_nao_positivo(
    fila_rq: Mock,
    funcao_processamento: Mock,
    ttl: int,
) -> None:
    """Rejeita valores de TTL não positivos."""

    with pytest.raises(ValueError, match="TTL deve ser maior que zero"):
        FilaDocumentosRQ(
            fila=fila_rq,
            funcao_processamento=funcao_processamento,
            ttl_segundos=ttl,
        )


def test_nao_enfileira_quando_ttl_e_invalido(
    fila_rq: Mock,
    funcao_processamento: Mock,
) -> None:
    """Não utiliza a fila quando a configuração é inválida."""

    with pytest.raises(ValueError):
        FilaDocumentosRQ(
            fila=fila_rq,
            funcao_processamento=funcao_processamento,
            ttl_segundos=0,
        )

    fila_rq.enqueue.assert_not_called()
