"""Chat da Mia com texto e imagem (spec sem-issue-chat-da-mia), com resposta em SSE.

A API é o ponto de montagem: liga a conversa aos agentes pelas rotas que eles já têm (o
Miau-ricio da spec 24, a verificação da spec 82 e a leitura de recibos da #92 e da spec 93).
A foto anexada é validada como na rota de documentos, antes de o stream abrir.
"""

import json
import logging
import time
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from redis import Redis

from economia.api.auth import id_da_conta_logada
from economia.api.avaliacoes import emitir, obter_registro_de_respostas
from economia.api.consentimento import exigir_consentimento
from economia.api.documentos import (
    obter_caso_encaminhar_documento,
    obter_repositorio_documentos,
    preparar_documento,
)
from economia.api.evidencias import RotaComProblemDetails
from economia.api.historico import guardar as guardar_no_historico
from economia.api.historico import obter_historico
from economia.compartilhado.configuracao import obter_configuracao
from economia.compartilhado.infraestrutura.incidentes import (
    registrar_dependencia_indisponivel,
)
from economia.conversa.aplicacao.avaliar_resposta import RegistroDeRespostas
from economia.conversa.aplicacao.contas import HistoricoDeConversas
from economia.conversa.aplicacao.conversar_com_mia import (
    PERGUNTA_PADRAO_DO_RECIBO,
    ConversaInexistente,
    ConversarComMia,
)
from economia.conversa.dominio.avaliacao_da_pessoa import AgenteAvaliado
from economia.conversa.dominio.intencao import Agente
from economia.conversa.infraestrutura.grafo_da_mia import GrafoDaMia
from economia.conversa.infraestrutura.memoria_redis import MemoriaDaConversaRedis

logger = logging.getLogger(__name__)

TAMANHO_MAXIMO_DO_TEXTO = 1000
INDISPONIVEL = "Não foi possível responder agora. Tente de novo em instantes."

roteador = APIRouter(route_class=RotaComProblemDetails)


class MiauRicioDaApi:
    """O Miau-ricio da rota /receitas/perguntas, no mesmo formato de resposta."""

    def responder(self, pergunta: str) -> dict[str, Any]:
        from economia.api.app import obter_caso_de_uso, para_a_api

        caso = obter_caso_de_uso()
        inicio = time.perf_counter()
        resposta = caso.responder(pergunta)
        saida = para_a_api(
            resposta, time.perf_counter() - inicio, getattr(caso, "limiar", None)
        )
        return saida.model_dump(mode="json")


class VerificadorDaApi:
    """A verificação de alegações da rota /verificacoes, no perfil completo."""

    def verificar(self, alegacao: str) -> dict[str, Any]:
        from economia.api.dependencias import obter_verificar_alegacao
        from economia.api.verificacoes import para_a_resposta

        resultado = obter_verificar_alegacao().executar(
            alegacao[:500], "consumidor_geral"
        )
        return para_a_resposta(resultado).model_dump(mode="json")


class RecibaldoDaApi:
    """A leitura de recibos: a fila do worker e o estado no Redis."""

    def encaminhar(self, anexo: dict, pergunta: str, identificador: str | None) -> str:
        repositorio = obter_repositorio_documentos()
        caso = obter_caso_encaminhar_documento(repositorio)
        caso.executar({**anexo, "pergunta": pergunta})
        return anexo["documento_id"]

    def consultar(self, documento_id: str) -> dict[str, Any] | None:
        estado = obter_repositorio_documentos().obter(documento_id)
        return dict(estado) if estado else None

    def perguntas_de_receita(self, documento_id: str, texto: str) -> list[str]:
        from economia.leitura_documentos.aplicacao.ler_nota_fiscal import (
            perguntas_de_receita_do_recibo,
        )

        estado = self.consultar(documento_id)
        alimentos = (estado or {}).get("alimentos") or []
        return perguntas_de_receita_do_recibo(texto, alimentos) if alimentos else []


@lru_cache(maxsize=1)
def _memoria() -> MemoriaDaConversaRedis:
    return MemoriaDaConversaRedis(Redis.from_url(obter_configuracao().redis_url))


def obter_conversa() -> ConversarComMia:
    return ConversarComMia(
        memoria=_memoria(),
        miauricio=MiauRicioDaApi(),
        verificador=VerificadorDaApi(),
        recibaldo=RecibaldoDaApi(),
        orquestrador=GrafoDaMia(),
    )


def agente_avaliado(dados: Any) -> AgenteAvaliado:
    """Quem a pessoa avalia numa resposta da Mia: o Miau-ricio quando a Mia o chamou (o 👎
    dele vai para o retreino, spec 180 fase 2c); a própria Mia nos outros casos."""
    agente = dados.get("agente") if isinstance(dados, dict) else None
    return (
        AgenteAvaliado.MIAU_RICIO if agente == Agente.MIAURICIO else AgenteAvaliado.MIA
    )


def _evento(nome: str, dados: Any) -> str:
    return f"event: {nome}\ndata: {json.dumps(dados, ensure_ascii=False)}\n\n"


@roteador.post(
    "/api/v1/conversas",
    status_code=201,
    tags=["conversa"],
    summary="Abre uma conversa com a Mia (memória de 24 horas)",
    dependencies=[Depends(exigir_consentimento)],
)
def criar_conversa(
    conversa: Annotated[ConversarComMia, Depends(obter_conversa)],
) -> dict[str, str]:
    try:
        return {"id": conversa.criar_conversa()}
    except Exception as erro:  # Redis fora do ar
        logger.exception("Não foi possível abrir a conversa")
        raise HTTPException(status_code=503, detail=INDISPONIVEL) from erro


@roteador.post(
    "/api/v1/conversas/{conversa_id}/mensagens",
    tags=["conversa"],
    summary="Manda texto e, se quiser, a foto de um recibo; a Mia responde em SSE",
    response_class=StreamingResponse,
    dependencies=[Depends(exigir_consentimento)],
)
async def enviar_mensagem(
    conversa_id: str,
    conversa: Annotated[ConversarComMia, Depends(obter_conversa)],
    respostas: Annotated[RegistroDeRespostas, Depends(obter_registro_de_respostas)],
    historico: Annotated[HistoricoDeConversas, Depends(obter_historico)],
    conta_id: Annotated[str | None, Depends(id_da_conta_logada)],
    texto: Annotated[str | None, Form()] = None,
    arquivo: Annotated[UploadFile | None, File()] = None,
    identificador_anonimo: Annotated[
        str | None,
        Header(
            alias="X-Identificador-Anonimo",
            description="UUID v4 gerado no navegador; soma o recibo no gasto do mês",
        ),
    ] = None,
) -> StreamingResponse:
    """Eventos: agente, tarefa (recibo encaminhado), texto, blocos, erro e fim."""
    texto = (texto or "").strip()
    try:
        if not texto and arquivo is None:
            raise HTTPException(
                status_code=400, detail="Escreva uma mensagem ou anexe um recibo."
            )
        if len(texto) > TAMANHO_MAXIMO_DO_TEXTO:
            raise HTTPException(
                status_code=422,
                detail=f"A mensagem pode ter até {TAMANHO_MAXIMO_DO_TEXTO} caracteres.",
            )
        try:
            conversa.memoria(conversa_id)
        except ConversaInexistente as erro:
            raise HTTPException(
                status_code=404, detail="Conversa não encontrada ou expirada."
            ) from erro
        anexo = None
        if arquivo is not None:
            anexo = await preparar_documento(
                arquivo, texto or PERGUNTA_PADRAO_DO_RECIBO, identificador_anonimo
            )
    finally:
        if arquivo is not None:
            await arquivo.close()

    from economia.api.documentos import _identificador

    def eventos() -> Iterator[str]:
        textos: list[str] = []
        blocos: Any = None
        avaliado = AgenteAvaliado.MIA
        try:
            for evento in conversa.responder(
                conversa_id, texto, anexo, _identificador(identificador_anonimo)
            ):
                dados = evento.dados
                if evento.nome == "texto":
                    textos.append(str(dados))
                elif evento.nome == "blocos":
                    blocos = dados
                elif evento.nome == "agente":
                    avaliado = agente_avaliado(dados)
                elif evento.nome == "fim" and texto:
                    # a resposta da Mia pode ser avaliada pela pessoa (G3) e fica no
                    # histórico de 3 dias da pessoa logada (RN41)
                    dados = {
                        **(dados or {}),
                        "id_da_resposta": emitir(respostas, avaliado, texto),
                    }
                    guardar_no_historico(
                        historico,
                        conta_id,
                        AgenteAvaliado.MIA.value,
                        texto,
                        "\n".join(textos),
                        {"blocos": blocos},
                    )
                yield _evento(evento.nome, dados)
        except Exception as erro:  # noqa: BLE001 - agente fora do ar no meio da resposta
            registrar_dependencia_indisponivel(erro, "mia.conversa")
            yield _evento(
                "erro",
                {
                    "type": "about:blank",
                    "title": "Serviço indisponível",
                    "status": 503,
                    "detail": INDISPONIVEL,
                },
            )
            yield _evento("fim", {})

    return StreamingResponse(
        eventos(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
