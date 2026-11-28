
"""Rotas HTTP para recebimento e consulta de documentos (#92)."""

import logging
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from redis import Redis
from rq import Queue

from economia.api.evidencias import RotaComProblemDetails
from economia.compartilhado.configuracao import obter_configuracao
from economia.leitura_documentos.aplicacao.casos_de_uso_documentos import (
    EncaminharDocumento,
    FalhaAoEnfileirarDocumento,
    FalhaAoRegistrarDocumento,
)
from economia.leitura_documentos.aplicacao.portas_documentos import (
    ArquivoParaProcessamento,
    RepositorioEstadoDocumento,
)
from economia.leitura_documentos.infraestrutura.fila_documentos_rq import (
    FilaDocumentosRQ,
)
from economia.leitura_documentos.infraestrutura.repositorio_estado_documento_redis import (
    RepositorioEstadoDocumentoRedis,
)
from economia.worker.processar_documento import processar_documento

logger = logging.getLogger(__name__)

roteador = APIRouter(route_class=RotaComProblemDetails)

TAMANHO_BLOCO = 64 * 1024

TIPOS_PERMITIDOS = {
    ".jpg": ("image/jpeg", "imagem"),
    ".jpeg": ("image/jpeg", "imagem"),
    ".png": ("image/png", "imagem"),
    ".pdf": ("application/pdf", "pdf"),
}

ASSINATURA_PNG = b"\x89PNG\r\n\x1a\n"
FINAL_PNG = b"\x00\x00\x00\x00IEND\xaeB`\x82"


def obter_repositorio_documentos() -> RepositorioEstadoDocumento:
    """Disponibiliza o repositório Redis de documentos."""

    configuracao = obter_configuracao()

    try:
        cliente = Redis.from_url(configuracao.redis_url)
        return RepositorioEstadoDocumentoRedis(
            cliente=cliente,
            ttl_segundos=configuracao.documentos_ttl_segundos,
        )
    except Exception as erro:
        logger.exception("Não foi possível inicializar o Redis.")
        raise HTTPException(
            status_code=503,
            detail="O serviço de documentos está temporariamente indisponível.",
        ) from erro


def obter_caso_encaminhar_documento(
    repositorio: Annotated[
        RepositorioEstadoDocumento,
        Depends(obter_repositorio_documentos),
    ],
) -> EncaminharDocumento:
    """Monta o caso de uso com os adaptadores Redis e RQ."""

    configuracao = obter_configuracao()

    try:
        cliente = Redis.from_url(configuracao.redis_url)
        fila_rq = Queue(
            configuracao.fila_documentos,
            connection=cliente,
        )

        fila = FilaDocumentosRQ(
            fila=fila_rq,
            funcao_processamento=processar_documento,
            ttl_segundos=configuracao.documentos_ttl_segundos,
        )

        return EncaminharDocumento(
            repositorio=repositorio,
            fila=fila,
        )
    except Exception as erro:
        logger.exception("Não foi possível inicializar a fila de documentos.")
        raise HTTPException(
            status_code=503,
            detail="O serviço de documentos está temporariamente indisponível.",
        ) from erro


def _validar_conteudo(
    conteudo: bytes,
    extensao: str,
    mime_type: str,
) -> None:
    """Confere a assinatura e a integridade básica do arquivo."""

    if extensao in {".jpg", ".jpeg"}:
        valido = (
            mime_type == "image/jpeg"
            and len(conteudo) >= 4
            and conteudo.startswith(b"\xff\xd8\xff")
            and conteudo.endswith(b"\xff\xd9")
        )

    elif extensao == ".png":
        valido = (
            mime_type == "image/png"
            and conteudo.startswith(ASSINATURA_PNG)
            and conteudo.endswith(FINAL_PNG)
        )

    elif extensao == ".pdf":
        valido = (
            mime_type == "application/pdf"
            and conteudo.startswith(b"%PDF-")
            and b"%%EOF" in conteudo[-1024:]
        )

    else:
        valido = False

    if not valido:
        raise HTTPException(
            status_code=422,
            detail=(
                "O conteúdo do arquivo está vazio, corrompido "
                "ou não corresponde ao formato informado."
            ),
        )


async def _ler_upload(
    arquivo: UploadFile,
    limite_bytes: int,
) -> bytes:
    """Lê o arquivo em blocos e respeita o limite real de bytes."""

    partes: list[bytes] = []
    total = 0

    while bloco := await arquivo.read(TAMANHO_BLOCO):
        total += len(bloco)

        if total > limite_bytes:
            raise HTTPException(
                status_code=413,
                detail="O arquivo excede o tamanho máximo permitido.",
            )

        partes.append(bloco)

    if total == 0:
        raise HTTPException(
            status_code=422,
            detail="O arquivo enviado está vazio.",
        )

    return b"".join(partes)


def _salvar_temporario(
    conteudo: bytes,
    diretorio: Path,
    extensao: str,
    documento_id: str,
) -> Path:
    """Salva o conteúdo validado no diretório temporário compartilhado."""

    caminho = diretorio / f"{documento_id}{extensao}"

    try:
        diretorio.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(conteudo)
    except OSError as erro:
        logger.exception("Não foi possível salvar o arquivo temporário.")

        try:
            caminho.unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "Não foi possível remover o arquivo temporário parcial."
            )

        raise HTTPException(
            status_code=500,
            detail="Não foi possível preparar o documento enviado.",
        ) from erro

    return caminho


@roteador.post(
    "/api/v1/documentos",
    status_code=202,
    tags=["documentos"],
    summary="Envia um documento para processamento assíncrono",
)
async def enviar_documento(
    pergunta: Annotated[str | None, Form()] = None,
    arquivo: Annotated[UploadFile | None, File()] = None,
    caso_de_uso: Annotated[
        EncaminharDocumento,
        Depends(obter_caso_encaminhar_documento),
    ] = None,
) -> JSONResponse:
    """Valida, registra e encaminha uma imagem ou PDF para o worker."""

    try:
        if pergunta is None or not pergunta.strip():
            raise HTTPException(
                status_code=400,
                detail="A pergunta não pode ser vazia.",
            )

        if arquivo is None:
            raise HTTPException(
                status_code=400,
                detail="É necessário enviar um arquivo.",
            )

        nome = arquivo.filename or ""
        extensao = Path(nome).suffix.lower()

        if extensao not in TIPOS_PERMITIDOS:
            raise HTTPException(
                status_code=415,
                detail=(
                    "Formato de arquivo não suportado. "
                    "Envie JPG, JPEG, PNG ou PDF."
                ),
            )

        mime_esperado, tipo = TIPOS_PERMITIDOS[extensao]
        mime_informado = (arquivo.content_type or "").lower()

        if mime_informado != mime_esperado:
            raise HTTPException(
                status_code=415,
                detail=(
                    "O tipo MIME informado não é compatível "
                    "com a extensão do arquivo."
                ),
            )

        configuracao = obter_configuracao()

        conteudo = await _ler_upload(
            arquivo,
            configuracao.documentos_tamanho_maximo_bytes,
        )

        _validar_conteudo(
            conteudo,
            extensao,
            mime_informado,
        )

        documento_id = str(uuid.uuid4())

        caminho = _salvar_temporario(
            conteudo=conteudo,
            diretorio=configuracao.documentos_diretorio_temporario,
            extensao=extensao,
            documento_id=documento_id,
        )

        dados: ArquivoParaProcessamento = {
            "documento_id": documento_id,
            "pergunta": pergunta.strip(),
            "caminho_arquivo": caminho,
            "tipo": tipo,
        }

        tarefa_id = caso_de_uso.executar(dados)

        return JSONResponse(
            status_code=202,
            content={
                "documento_id": documento_id,
                "tarefa_id": tarefa_id,
                "tipo": tipo,
                "pergunta": pergunta.strip(),
                "status": "encaminhado",
                "resposta": None,
                "itens": None,
            },
        )

    except (FalhaAoEnfileirarDocumento, FalhaAoRegistrarDocumento) as erro:
        logger.exception("Não foi possível encaminhar o documento.")
        raise HTTPException(
            status_code=503,
            detail="Não foi possível encaminhar o documento para processamento.",
        ) from erro

    finally:
        if arquivo is not None:
            await arquivo.close()


@roteador.get(
    "/api/v1/documentos/{documento_id}",
    tags=["documentos"],
    summary="Consulta o estado de processamento de um documento",
)
def consultar_documento(
    documento_id: str,
    repositorio: Annotated[
        RepositorioEstadoDocumento,
        Depends(obter_repositorio_documentos),
    ],
) -> dict[str, object]:
    """Retorna o estado atual do processamento."""

    estado = repositorio.obter(documento_id)

    if estado is None:
        raise HTTPException(
            status_code=404,
            detail="Documento não encontrado ou expirado.",
        )

    return dict(estado)
