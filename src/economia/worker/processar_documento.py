
"""Worker RQ responsável pelo ciclo de vida dos documentos enviados."""

import logging

from redis import Redis

from economia.compartilhado.configuracao import obter_configuracao
from economia.leitura_documentos.aplicacao.portas_documentos import (
    ArquivoParaProcessamento,
    RepositorioEstadoDocumento,
)
from economia.leitura_documentos.infraestrutura.repositorio_estado_documento_redis import (
    RepositorioEstadoDocumentoRedis,
)

logger = logging.getLogger(__name__)

MENSAGEM_ERRO_GENERICA = (
    "Não foi possível processar o documento enviado."
)


class ProcessadorDocumentoIndisponivel(Exception):
    """Indica que o processador específico ainda não está integrado."""


def processar_pdf(arquivo: ArquivoParaProcessamento) -> str:
    """Ponto de integração do processamento de PDFs."""

    raise ProcessadorDocumentoIndisponivel(
        "O processador de documentos fiscais PDF ainda não foi integrado."
    )


def processar_imagem(arquivo: ArquivoParaProcessamento) -> str:
    """Ponto de integração do processamento de imagens."""

    raise ProcessadorDocumentoIndisponivel(
        "O processador de imagens ainda não foi integrado."
    )


def _obter_repositorio() -> RepositorioEstadoDocumento:
    """Cria o repositório Redis utilizado pelo worker."""

    configuracao = obter_configuracao()
    cliente = Redis.from_url(configuracao.redis_url)

    return RepositorioEstadoDocumentoRedis(
        cliente=cliente,
        ttl_segundos=configuracao.documentos_ttl_segundos,
    )


def _executar_extracao(
    arquivo: ArquivoParaProcessamento,
) -> str:
    """Direciona o documento ao processador correspondente."""

    if arquivo["tipo"] == "pdf":
        return processar_pdf(arquivo)

    if arquivo["tipo"] == "imagem":
        return processar_imagem(arquivo)

    raise ValueError("Tipo de documento não suportado.")


def executar_tarefa_documento(
    arquivo: ArquivoParaProcessamento,
    repositorio: RepositorioEstadoDocumento,
) -> str:
    """Executa o ciclo de processamento usando um repositório recebido."""

    documento_id = arquivo["documento_id"]

    try:
        repositorio.atualizar(
            documento_id,
            {"status": "processando"},
        )

        resposta = _executar_extracao(arquivo)

        repositorio.atualizar(
            documento_id,
            {
                "status": "extraido",
                "resposta": resposta,
                "itens": [],
                "mensagem_erro": None,
            },
        )

        return documento_id

    except Exception:
        logger.exception(
            "Falha ao processar documento %s.",
            documento_id,
        )

        try:
            repositorio.atualizar(
                documento_id,
                {
                    "status": "falhou",
                    "mensagem_erro": MENSAGEM_ERRO_GENERICA,
                },
            )
        except Exception:
            logger.exception(
                "Não foi possível atualizar o estado do documento %s.",
                documento_id,
            )

        raise


def processar_documento(
    arquivo: ArquivoParaProcessamento,
) -> str:
    """Ponto de entrada chamado pelo RQ."""

    documento_id = arquivo["documento_id"]
    caminho = arquivo["caminho_arquivo"]

    try:
        repositorio = _obter_repositorio()

        return executar_tarefa_documento(
            arquivo=arquivo,
            repositorio=repositorio,
        )

    finally:
        try:
            caminho.unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "Não foi possível remover o arquivo temporário do documento %s.",
                documento_id,
            )
