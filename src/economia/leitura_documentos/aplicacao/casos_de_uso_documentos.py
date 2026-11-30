"""Casos de uso para entrada e encaminhamento de documentos."""

import logging
from pathlib import Path

from economia.leitura_documentos.aplicacao.portas_documentos import (
    ArquivoParaProcessamento,
    EstadoDocumento,
    FilaDocumentos,
    RepositorioEstadoDocumento,
)

logger = logging.getLogger(__name__)


class FalhaAoRegistrarDocumento(Exception):
    """Indica falha ao registrar ou preparar o documento."""


class FalhaAoEnfileirarDocumento(Exception):
    """Indica que não foi possível encaminhar o documento para a fila."""


class EncaminharDocumento:
    """Coordena o registro e o encaminhamento de um documento."""

    def __init__(
        self,
        repositorio: RepositorioEstadoDocumento,
        fila: FilaDocumentos,
    ) -> None:
        self._repositorio = repositorio
        self._fila = fila

    def executar(self, arquivo: ArquivoParaProcessamento) -> str:
        """Registra o documento e encaminha seu processamento."""

        estado: EstadoDocumento = {
            "documento_id": arquivo["documento_id"],
            "tipo": arquivo["tipo"],
            "pergunta": arquivo["pergunta"],
            "status": "validado",
            "resposta": None,
            "itens": None,
            "mensagem_erro": None,
            "identificador": arquivo.get("identificador"),
        }

        try:
            self._repositorio.salvar(estado)
            self._repositorio.atualizar(
                arquivo["documento_id"],
                {"status": "encaminhado"},
            )
        except Exception as erro:
            self._limpar_recursos(
                arquivo["documento_id"],
                arquivo["caminho_arquivo"],
            )
            raise FalhaAoRegistrarDocumento(
                "Não foi possível preparar o documento."
            ) from erro

        try:
            return self._fila.enfileirar(arquivo)
        except Exception as erro:
            self._limpar_recursos(
                arquivo["documento_id"],
                arquivo["caminho_arquivo"],
            )
            raise FalhaAoEnfileirarDocumento(
                "Não foi possível encaminhar o documento."
            ) from erro

    def _limpar_recursos(
        self,
        documento_id: str,
        caminho_arquivo: Path,
    ) -> None:
        """Tenta remover o estado e o arquivo após falha no encaminhamento."""

        try:
            self._repositorio.excluir(documento_id)
        except Exception:
            logger.exception(
                "Não foi possível remover o estado do documento %s.",
                documento_id,
            )

        try:
            caminho_arquivo.unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "Não foi possível remover o arquivo temporário do documento %s.",
                documento_id,
            )
