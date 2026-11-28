
"""Adaptador RQ para encaminhamento assíncrono de documentos."""

from collections.abc import Callable
from typing import Any

from rq import Queue

from economia.leitura_documentos.aplicacao.portas_documentos import (
    ArquivoParaProcessamento,
)


class FilaDocumentosRQ:
    """Encaminha documentos para processamento utilizando RQ."""

    def __init__(
        self,
        fila: Queue,
        funcao_processamento: Callable[
            [ArquivoParaProcessamento],
            Any,
        ],
        ttl_segundos: int = 86400,
    ) -> None:
        if ttl_segundos <= 0:
            raise ValueError("O TTL deve ser maior que zero.")

        self._fila = fila
        self._funcao_processamento = funcao_processamento
        self._ttl_segundos = ttl_segundos

    def enfileirar(self, arquivo: ArquivoParaProcessamento) -> str:
        """Enfileira o documento e retorna o identificador da tarefa."""

        tarefa = self._fila.enqueue(
            self._funcao_processamento,
            arquivo,
            result_ttl=self._ttl_segundos,
            failure_ttl=self._ttl_segundos,
        )

        return str(tarefa.id)
