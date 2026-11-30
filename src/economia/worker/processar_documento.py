"""Worker RQ responsável pelo ciclo de vida dos documentos enviados."""

import logging
from functools import cache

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

MENSAGEM_ERRO_GENERICA = "Não foi possível processar o documento enviado."


class ProcessadorDocumentoIndisponivel(Exception):
    """Indica que o processador específico ainda não está integrado."""


def processar_pdf(arquivo: ArquivoParaProcessamento) -> str:
    """Ponto de integração do processamento de PDFs."""

    raise ProcessadorDocumentoIndisponivel(
        "O processador de documentos fiscais PDF ainda não foi integrado."
    )


def processar_imagem(arquivo: ArquivoParaProcessamento) -> dict[str, object]:
    """Lê a foto da nota, cruza com a pergunta e devolve o estado final (spec 93)."""

    from economia.leitura_documentos.aplicacao.ler_nota_fiscal import nota_para_dict

    resultado = _caso_ler_nota().executar(
        arquivo["caminho_arquivo"],
        arquivo["pergunta"],
        arquivo.get("identificador"),
    )
    return {
        "status": resultado.status,
        "resposta": resultado.resposta,
        "tipo_de_resposta": resultado.tipo_de_resposta,
        "nota": nota_para_dict(resultado.nota) if resultado.nota else None,
        "alimentos": resultado.alimentos,
        "gasto_do_mes": resultado.gasto_do_mes,
        "itens": [],
        "mensagem_erro": None,
    }


class ResponderMiauRicio:
    """O Miau-ricio (RAG de receitas) para o worker: texto da resposta com as fontes."""

    def __init__(self, fabricar) -> None:
        self._fabricar = fabricar

    def responder(self, pergunta: str) -> str | None:
        from economia.receitas.aplicacao.responder_pergunta import formatar_fonte

        resposta = self._fabricar().responder(pergunta)
        if not resposta.encontrou:
            return None  # RN11: a base não tem a informação
        if not resposta.trechos:
            return resposta.texto
        fontes = "\n".join(f"- {formatar_fonte(t)}" for t in resposta.trechos)
        return f"{resposta.texto}\n\nFontes:\n{fontes}"


@cache
def _caso_ler_nota():
    """Monta o caso de uso uma vez por processo: os modelos do OCR são pesados."""

    from economia.leitura_documentos.aplicacao.ler_nota_fiscal import LerNotaFiscal
    from economia.leitura_documentos.infraestrutura.estruturador_llm import (
        EstruturadorOllama,
    )
    from economia.leitura_documentos.infraestrutura.ocr import (
        LeitorDocTR,
        LeitorRapidOCR,
    )
    from economia.receitas.cli import criar_fabrica_da_api, criar_llm, criar_prompts

    configuracao = obter_configuracao()
    estruturador = EstruturadorOllama(
        criar_llm(configuracao, deterministico=True),
        criar_prompts(configuracao),
        configuracao.prompt_estruturacao_itens,
    )
    return LerNotaFiscal(
        leitor=LeitorDocTR(),
        fallback=LeitorRapidOCR(),
        estruturador=estruturador,
        receitas=ResponderMiauRicio(criar_fabrica_da_api(configuracao)),
        gastos=_repositorio_de_gastos(configuracao),
        limiar_confianca=configuracao.limiar_confianca_leitura,
        limiar_pagina=configuracao.limiar_confianca_pagina,
    )


def _repositorio_de_gastos(configuracao):
    """Gasto do mês no PostgreSQL; sem banco, a nota é lida e o gasto fica de fora."""
    try:
        from economia.leitura_documentos.infraestrutura.repositorio_gastos_postgres import (
            RepositorioDeGastosPostgres,
        )

        return RepositorioDeGastosPostgres.criar(configuracao.database_url)
    except Exception:
        logger.exception("PostgreSQL indisponível: o gasto do mês não será registrado")
        return None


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
) -> str | dict[str, object]:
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

        # imagem: o processador já devolve o estado final (nota, resposta, gasto)
        atualizacoes = (
            resposta
            if isinstance(resposta, dict)
            else {
                "status": "extraido",
                "resposta": resposta,
                "itens": [],
                "mensagem_erro": None,
            }
        )
        repositorio.atualizar(documento_id, atualizacoes)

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
