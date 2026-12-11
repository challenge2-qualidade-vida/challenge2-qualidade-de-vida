"""Worker RQ responsável pelo ciclo de vida dos documentos enviados."""

import logging
import time
from dataclasses import asdict
from functools import cache

from redis import Redis

from economia.compartilhado.configuracao import obter_configuracao
from economia.compartilhado.eventos import ExtracaoRevisada
from economia.compartilhado.infraestrutura.publicador_eventos_memoria import (
    PublicadorDeEventosEmMemoria,
)
from economia.financas.infraestrutura.assinante_extracao_revisada import (
    criar_assinante_de_gastos,
)
from economia.leitura_documentos.aplicacao.portas_documentos import (
    ArquivoParaProcessamento,
    RepositorioEstadoDocumento,
)
from economia.leitura_documentos.infraestrutura.repositorio_estado_documento_redis import (
    RepositorioEstadoDocumentoRedis,
)

logger = logging.getLogger(__name__)

MENSAGEM_ERRO_GENERICA = "Não foi possível processar o documento enviado."


def _publicar_extracao_revisada(
    evento_dict: dict[str, object],
    publicador: PublicadorDeEventosEmMemoria,
) -> tuple[object | None, ...]:
    """Reconstrói e publica o evento de extração revisada."""

    dados = dict(evento_dict)
    dados["alimentos"] = tuple(dados["alimentos"])

    evento = ExtracaoRevisada(**dados)
    return publicador.publicar(evento)


@cache
def _publicador_de_eventos() -> PublicadorDeEventosEmMemoria:
    """Monta o publicador com o assinante financeiro uma vez por processo."""

    configuracao = obter_configuracao()

    from economia.financas.infraestrutura.repositorio_gastos_postgres import (
        RepositorioDeGastosPostgres,
    )

    repositorio = RepositorioDeGastosPostgres.criar(configuracao.database_url)

    publicador = PublicadorDeEventosEmMemoria()
    publicador.assinar(criar_assinante_de_gastos(repositorio))

    return publicador


class ProcessadorDocumentoIndisponivel(Exception):
    """Indica que o processador específico ainda não está integrado."""


MENSAGEM_PDF_ILEGIVEL = (
    "Não consegui abrir o PDF. Ele pode estar corrompido ou protegido por senha. "
    "Envie outro PDF ou uma foto da nota."
)


def processar_pdf(arquivo: ArquivoParaProcessamento) -> dict[str, object]:
    """Lê a primeira página do PDF pelo mesmo caminho da foto (spec 94)."""

    from economia.leitura_documentos.infraestrutura.pdf import (
        PdfIlegivel,
        primeira_pagina_como_imagem,
    )

    caminho = arquivo["caminho_arquivo"]
    imagem = caminho.with_name(f"{caminho.stem}-pagina-1.png")
    try:
        primeira_pagina_como_imagem(caminho, imagem)
    except PdfIlegivel:
        logger.warning(
            "PDF ilegível",
            extra={
                "evento": "pdf_ilegivel",
                "id_do_documento": arquivo["documento_id"],
            },
        )
        return {
            "status": "falhou",
            "resposta": None,
            "itens": [],
            "mensagem_erro": MENSAGEM_PDF_ILEGIVEL,
        }

    try:
        return processar_imagem({**arquivo, "caminho_arquivo": imagem})
    finally:
        imagem.unlink(missing_ok=True)


def processar_imagem(arquivo: ArquivoParaProcessamento) -> dict[str, object]:
    """Lê a foto da nota, cruza com a pergunta e devolve o estado final (spec 93)."""

    from economia.leitura_documentos.aplicacao.ler_nota_fiscal import nota_para_dict

    resultado = _caso_ler_nota().executar(
        arquivo["caminho_arquivo"],
        arquivo["pergunta"],
        arquivo.get("identificador"),
        documento_id=arquivo["documento_id"],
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
        "evento": asdict(resultado.evento) if resultado.evento else None,
    }


class ResponderMiauRicio:
    """O Miau-ricio (RAG de receitas) para o worker: texto da resposta com as fontes."""

    def __init__(self, fabricar) -> None:
        self._fabricar = fabricar

    def responder(self, pergunta: str) -> str | None:
        from economia.receitas.aplicacao.responder_pergunta import formatar_fonte

        resposta = self._fabricar().responder(pergunta)
        if not resposta.encontrou:
            return None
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
        limiar_confianca=configuracao.limiar_confianca_leitura,
        limiar_pagina=configuracao.limiar_confianca_pagina,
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
    """Executa o processamento e publica evento persistido após salvar o estado."""

    documento_id = arquivo["documento_id"]
    estado_anterior = repositorio.obter(documento_id)

    if estado_anterior and estado_anterior.get("evento_publicado", False):
        return documento_id

    evento_pendente = (
        estado_anterior.get("evento_pendente") if estado_anterior is not None else None
    )

    if (
        estado_anterior
        and estado_anterior.get("status") == "concluido"
        and isinstance(evento_pendente, dict)
    ):
        _publicar_extracao_revisada(
            evento_pendente,
            _publicador_de_eventos(),
        )
        atualizacao_final: dict[str, object] = {
            "evento_publicado": True,
            "evento_pendente": None,
        }
        repositorio.atualizar(documento_id, atualizacao_final)
        return documento_id

    try:
        repositorio.atualizar(
            documento_id,
            {"status": "processando"},
        )

        resposta = _executar_extracao(arquivo)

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

        evento_dict = atualizacoes.pop("evento", None)
        if evento_dict is not None:
            atualizacoes["evento_pendente"] = evento_dict

        repositorio.atualizar(documento_id, atualizacoes)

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

    if atualizacoes.get("status") == "concluido" and isinstance(evento_dict, dict):
        _publicar_extracao_revisada(
            evento_dict,
            _publicador_de_eventos(),
        )

        atualizacao_final = {
            "evento_publicado": True,
            "evento_pendente": None,
        }

        repositorio.atualizar(documento_id, atualizacao_final)

    return documento_id


@cache
def _configurar_logs_do_worker() -> None:
    """Logs em JSON no processo do job (G10), quando ligados. Uma vez por processo."""
    configuracao = obter_configuracao()
    if configuracao.logs_em_json:
        from economia.compartilhado.infraestrutura.logs import configurar_logs

        configurar_logs(
            configuracao.langfuse_ambiente,
            configuracao.versao,
            configuracao.nivel_de_log,
        )


def processar_documento(
    arquivo: ArquivoParaProcessamento,
) -> str:
    """Ponto de entrada chamado pelo RQ."""

    documento_id = arquivo["documento_id"]
    caminho = arquivo["caminho_arquivo"]
    _configurar_logs_do_worker()
    inicio = time.perf_counter()
    logger.info(
        "Documento em processamento",
        extra={"evento": "job_iniciado", "id_do_documento": documento_id},
    )

    try:
        repositorio = _obter_repositorio()

        resultado = executar_tarefa_documento(
            arquivo=arquivo,
            repositorio=repositorio,
        )
        logger.info(
            "Documento processado",
            extra={
                "evento": "job_concluido",
                "id_do_documento": documento_id,
                "duracao_ms": round((time.perf_counter() - inicio) * 1000),
            },
        )
        return resultado

    except Exception as erro:
        logger.error(
            "Falha no job do documento",
            extra={
                "evento": "job_falhou",
                "id_do_documento": documento_id,
                "tipo_do_erro": type(erro).__name__,
                "duracao_ms": round((time.perf_counter() - inicio) * 1000),
            },
        )
        raise

    finally:
        try:
            caminho.unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "Não foi possível remover o arquivo temporário do documento %s.",
                documento_id,
            )
