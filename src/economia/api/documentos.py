"""Rotas HTTP para recebimento e consulta de documentos (#92)."""

import errno
import logging
import uuid
from dataclasses import asdict
from functools import cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from redis import Redis
from rq import Queue

from economia.api.consentimento import exigir_consentimento
from economia.api.evidencias import RotaComProblemDetails
from economia.compartilhado.configuracao import obter_configuracao
from economia.compartilhado.eventos import ExtracaoRevisada
from economia.compartilhado.infraestrutura.publicador_eventos_memoria import (
    PublicadorDeEventosEmMemoria,
)
from economia.financas.infraestrutura.assinante_extracao_revisada import (
    criar_assinante_de_gastos,
)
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


@cache
def _publicador_de_eventos() -> PublicadorDeEventosEmMemoria:
    """Cria o publicador da API com o assinante financeiro."""

    configuracao = obter_configuracao()

    from economia.financas.infraestrutura.repositorio_gastos_postgres import (
        RepositorioDeGastosPostgres,
    )

    try:
        repositorio = RepositorioDeGastosPostgres.criar(configuracao.database_url)
    except Exception as erro:
        logger.exception("Falha ao criar o repositório financeiro da API")
        raise RuntimeError(
            "Não foi possível inicializar o assinante financeiro."
        ) from erro

    publicador = PublicadorDeEventosEmMemoria()
    publicador.assinar(criar_assinante_de_gastos(repositorio))

    return publicador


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
        if erro.errno == errno.ENOSPC:
            logger.exception(
                "Disco cheio ao salvar o documento",
                extra={"evento": "disco_cheio", "operacao": "documento.salvar"},
            )
        else:
            logger.exception("Não foi possível salvar o arquivo temporário.")

        try:
            caminho.unlink(missing_ok=True)
        except OSError:
            logger.exception("Não foi possível remover o arquivo temporário parcial.")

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
    dependencies=[Depends(exigir_consentimento)],
)
async def enviar_documento(
    pergunta: Annotated[str | None, Form()] = None,
    arquivo: Annotated[UploadFile | None, File()] = None,
    caso_de_uso: Annotated[
        EncaminharDocumento,
        Depends(obter_caso_encaminhar_documento),
    ] = None,
    identificador_anonimo: Annotated[
        str | None,
        Header(
            alias="X-Identificador-Anonimo",
            description="UUID v4 gerado no navegador; soma a nota no gasto do mês (RN33)",
        ),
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

        dados = await preparar_documento(arquivo, pergunta, identificador_anonimo)
        tarefa_id = caso_de_uso.executar(dados)

        return JSONResponse(
            status_code=202,
            content={
                "documento_id": dados["documento_id"],
                "tarefa_id": tarefa_id,
                "tipo": dados["tipo"],
                "pergunta": dados["pergunta"],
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


async def preparar_documento(
    arquivo: UploadFile,
    pergunta: str,
    identificador_anonimo: str | None,
) -> ArquivoParaProcessamento:
    """Valida formato, MIME, tamanho e conteúdo (#92) e salva o arquivo temporário.

    Usada pela rota de documentos e pelo chat da Mia, que recebe a foto na conversa.
    """
    nome = arquivo.filename or ""
    extensao = Path(nome).suffix.lower()

    if extensao not in TIPOS_PERMITIDOS:
        raise HTTPException(
            status_code=415,
            detail=("Formato de arquivo não suportado. Envie JPG, JPEG, PNG ou PDF."),
        )

    mime_esperado, tipo = TIPOS_PERMITIDOS[extensao]
    mime_informado = (arquivo.content_type or "").lower()

    if mime_informado != mime_esperado:
        raise HTTPException(
            status_code=415,
            detail=(
                "O tipo MIME informado não é compatível com a extensão do arquivo."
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

    return {
        "documento_id": documento_id,
        "pergunta": pergunta.strip(),
        "caminho_arquivo": caminho,
        "tipo": tipo,
        "identificador": _identificador(identificador_anonimo),
    }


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


def _identificador(valor: str | None) -> str | None:
    """Só um UUID v4 vale como identificador anônimo; outros valores são ignorados."""
    from economia.conversa.dominio.identificadores import IdentificadorAnonimo

    identificador = IdentificadorAnonimo.ler(valor)
    return identificador.valor if identificador else None


# --- revisão da leitura (spec 93) ----------------------------------------------------


class AcaoNaRevisao(BaseModel):
    indice: int = Field(ge=0, description="Posição do item em `nota.itens`")
    acao: Literal["confirmar", "corrigir", "remover"]
    valor_total_centavos: int | None = Field(default=None, ge=0)
    descricao: str | None = None
    alimento: bool | None = Field(
        default=None,
        description="Marca (true) ou desmarca (false) o item como alimento (spec 186)",
    )


class RevisaoDaNota(BaseModel):
    itens: list[AcaoNaRevisao] = Field(min_length=1)


class ReceitasDaApi:
    """O Miau-ricio da API como `ResponderDeReceitas` (texto da resposta e fontes)."""

    def __init__(self, caso) -> None:
        self._caso = caso

    def responder(self, pergunta: str) -> str | None:
        from economia.receitas.aplicacao.responder_pergunta import formatar_fonte

        resposta = self._caso.responder(pergunta)
        if not resposta.encontrou:
            return None  # RN11: a base não tem a informação
        if not resposta.trechos:
            return resposta.texto
        fontes = "\n".join(f"- {formatar_fonte(t)}" for t in resposta.trechos)
        return f"{resposta.texto}\n\nFontes:\n{fontes}"


def obter_receitas():
    # importado aqui: a app importa este roteador
    from economia.api.app import obter_caso_de_uso

    return ReceitasDaApi(obter_caso_de_uso())


def _evento_de_dict(dados: dict[str, object]) -> ExtracaoRevisada:
    """Reconstrói o evento persistido no estado do documento."""

    campos = dict(dados)
    campos["alimentos"] = tuple(campos["alimentos"])
    return ExtracaoRevisada(**campos)


@roteador.post(
    "/api/v1/documentos/{documento_id}/revisao",
    tags=["documentos"],
    summary="Confirma, corrige ou remove itens lidos e refaz a resposta",
    dependencies=[Depends(exigir_consentimento)],
)
def revisar_documento(
    documento_id: str,
    revisao: RevisaoDaNota,
    repositorio: Annotated[
        RepositorioEstadoDocumento,
        Depends(obter_repositorio_documentos),
    ],
    receitas: Annotated[object, Depends(obter_receitas)],
) -> dict[str, object]:
    """Aplica a revisão ou tenta novamente a publicação do evento pendente.

    Um documento concluído com evento pendente só repete a publicação (a revisão
    já foi aplicada). Um documento concluído sem evento pendente — por exemplo,
    concluído antes da publicação de eventos existir, ou sem total para gerar
    evento — aceita a revisão normalmente: antes, esse caso devolvia 409 antes
    mesmo de aplicar a revisão, e uma segunda correção legítima era impossível.
    """

    from economia.leitura_documentos.aplicacao.ler_nota_fiscal import (
        AcaoDeRevisaoInvalida,
        LerNotaFiscal,
        aplicar_revisao,
        nota_de_dict,
        nota_para_dict,
    )

    estado = repositorio.obter(documento_id)
    if estado is None:
        raise HTTPException(
            status_code=404, detail="Documento não encontrado ou expirado."
        )
    if not estado.get("nota") or estado["status"] not in (
        "revisao_pendente",
        "concluido",
    ):
        raise HTTPException(
            status_code=409, detail="Este documento não tem uma nota lida para revisar."
        )

    # Só repete a publicação quando há de fato um evento pendente persistido.
    retry_publicacao = (
        estado["status"] == "concluido"
        and not estado.get("evento_publicado", False)
        and isinstance(estado.get("evento_pendente"), dict)
    )

    if retry_publicacao:
        evento = _evento_de_dict(estado["evento_pendente"])
        _publicador_de_eventos().publicar(evento)
        atualizacao_final: dict[str, object] = {
            "evento_publicado": True,
            "evento_pendente": None,
        }
        repositorio.atualizar(documento_id, atualizacao_final)
        return {**dict(estado), **atualizacao_final}

    try:
        nota, alimentos_aprovados = aplicar_revisao(
            nota_de_dict(estado["nota"]),
            [acao.model_dump(exclude_none=True) for acao in revisao.itens],
        )
    except AcaoDeRevisaoInvalida as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro

    configuracao = obter_configuracao()
    caso = LerNotaFiscal(
        leitor=None,  # type: ignore[arg-type]
        fallback=None,
        estruturador=None,
        receitas=receitas,  # type: ignore[arg-type]
        limiar_confianca=configuracao.limiar_confianca_leitura,
        limiar_pagina=configuracao.limiar_confianca_pagina,
    )

    resultado = caso.responder(
        nota,
        estado["pergunta"],
        estado.get("identificador"),
        alimentos_aprovados,
        documento_id=documento_id,
        revisada_pela_pessoa=True,
    )

    atualizacoes: dict[str, object] = {
        "status": resultado.status,
        "resposta": resultado.resposta,
        "tipo_de_resposta": resultado.tipo_de_resposta,
        "nota": nota_para_dict(nota),
        "alimentos": resultado.alimentos,
    }
    if resultado.evento is not None:
        atualizacoes["evento_pendente"] = asdict(resultado.evento)

    # A revisão e o evento ficam persistidos antes de chamar qualquer assinante.
    repositorio.atualizar(documento_id, atualizacoes)

    if resultado.status == "concluido" and resultado.evento is not None:
        _publicador_de_eventos().publicar(resultado.evento)
        atualizacao_final = {
            "evento_publicado": True,
            "evento_pendente": None,
        }
        repositorio.atualizar(documento_id, atualizacao_final)
        atualizacoes.update(atualizacao_final)

    return {**dict(estado), **atualizacoes}
