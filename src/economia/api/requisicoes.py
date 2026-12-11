"""O que vale para toda requisição da API: o identificador, o log e o limite de requisições.

- **Identificador da requisição:** cada requisição ganha um UUID, devolvido no cabeçalho
  `X-Id-Da-Requisicao` e gravado em todos os logs dela (`id_da_requisicao`).
- **Log `requisicao_concluida`:** método, rota (o molde, sem ids), status, duração e o hash
  curto da pessoa. Nunca o corpo da requisição (RN30).
- **Limite de requisições (H5):** janelas de 1 minuto no Redis, por identificador anônimo e
  por IP. As rotas que chamam o LLM têm um limite menor. Sem o Redis, a requisição passa e o
  aviso fica no log, para o limite não derrubar o EconoMIA.
"""

import logging
import time
import uuid
from collections.abc import Callable
from functools import cache
from typing import Any

from fastapi import Request, Response

from economia.api.evidencias import criar_problema
from economia.compartilhado.configuracao import obter_configuracao
from economia.compartilhado.infraestrutura.logs import (
    id_da_requisicao,
    resumo_da_pessoa,
)
from economia.conversa.dominio.identificadores import uuid_v4

logger = logging.getLogger("economia.api")

CABECALHO_DO_ID = "X-Id-Da-Requisicao"
PREFIXO_DO_LIMITE = "economia:limite:"
JANELA_S = 60
# rotas que chamam o LLM ou o OCR: o limite menor vale para o POST delas
ROTAS_COM_LLM = (
    "/api/v1/receitas/perguntas",
    "/api/v1/verificacoes",
    "/api/v1/conversas",
    "/api/v1/documentos",
)
# login e cadastro: o limite menor também dificulta tentar senhas em sequência
ROTAS_SENSIVEIS = ("/api/v1/auth",)
LIMITE_ATINGIDO = "Muitas requisições em pouco tempo. Tente de novo em instantes."


@cache
def obter_redis_do_limite() -> Any:
    """Cliente do Redis do limite, com tempos curtos: o limite não pode deixar a API lenta."""
    import redis

    return redis.Redis.from_url(
        obter_configuracao().redis_url,
        socket_connect_timeout=0.2,
        socket_timeout=0.2,
    )


def _rota(request: Request) -> str:
    """O molde da rota (`/api/v1/documentos/{documento_id}`), para o log não ter ids."""
    rota = request.scope.get("route")
    return getattr(rota, "path", None) or "rota_desconhecida"


def ip_da_pessoa(request: Request) -> str:
    """O IP real atrás do Cloudflare Tunnel vem do `CF-Connecting-IP`."""
    return request.headers.get("CF-Connecting-IP") or (
        request.client.host if request.client else "desconhecido"
    )


def _limite_da_rota(request: Request) -> tuple[str, int] | None:
    """O grupo do limite e quantas requisições por minuto a rota aceita; `None` fora dele."""
    caminho = request.url.path
    if not caminho.startswith("/api/v1/"):
        return None
    configuracao = obter_configuracao()
    if request.method == "POST" and caminho.startswith(ROTAS_COM_LLM + ROTAS_SENSIVEIS):
        return "llm", configuracao.limite_por_minuto_com_llm
    return "geral", configuracao.limite_por_minuto


def segundos_ate_a_proxima_janela(agora: float) -> int:
    return JANELA_S - int(agora) % JANELA_S


def passou_do_limite(redis: Any, chaves: list[str], limite: int, agora: float) -> bool:
    """Conta a requisição em cada chave (janela fixa de 1 minuto) e diz se alguma passou."""
    janela = int(agora) // JANELA_S
    tubo = redis.pipeline()
    for chave in chaves:
        completa = f"{PREFIXO_DO_LIMITE}{chave}:{janela}"
        tubo.incr(completa)
        tubo.expire(completa, JANELA_S + 5)
    resultados = tubo.execute()
    contagens = resultados[::2]
    return any(contagem > limite for contagem in contagens)


async def registrar_e_limitar(
    request: Request,
    seguir: Callable,
    obter_redis: Callable[[], Any] | None = None,
    relogio: Callable[[], float] = time.time,
) -> Response:
    # buscado na hora, para os testes poderem trocar o Redis
    obter_redis = obter_redis or obter_redis_do_limite
    inicio = time.perf_counter()
    marca = id_da_requisicao.set(str(uuid.uuid4()))
    pessoa = uuid_v4(request.headers.get("X-Identificador-Anonimo"))
    try:
        resposta = await _limitar(request, seguir, obter_redis, relogio, pessoa)
        resposta.headers[CABECALHO_DO_ID] = id_da_requisicao.get() or ""
        status = resposta.status_code
        nivel = (
            logging.ERROR
            if status >= 500
            else logging.WARNING
            if status >= 400
            else logging.INFO
        )
        logger.log(
            nivel,
            "%s %s %s",
            request.method,
            _rota(request),
            status,
            extra={
                "evento": "requisicao_concluida",
                "metodo": request.method,
                "rota": _rota(request),
                "status": status,
                "duracao_ms": round((time.perf_counter() - inicio) * 1000),
                "pessoa_hash": resumo_da_pessoa(pessoa),
            },
        )
        return resposta
    finally:
        id_da_requisicao.reset(marca)


async def _limitar(
    request: Request,
    seguir: Callable,
    obter_redis: Callable[[], Any],
    relogio: Callable[[], float],
    pessoa: str | None,
) -> Response:
    da_rota = _limite_da_rota(request)
    if not obter_configuracao().limite_de_requisicoes_ativo or da_rota is None:
        return await seguir(request)
    grupo, limite = da_rota
    chaves = [f"{grupo}:ip:{ip_da_pessoa(request)}"]
    if pessoa:
        chaves.append(f"{grupo}:pessoa:{pessoa}")
    agora = relogio()
    try:
        passou = passou_do_limite(obter_redis(), chaves, limite, agora)
    except Exception:
        logger.warning(
            "Limite de requisições sem o Redis; a requisição passa",
            exc_info=True,
            extra={"evento": "limite_sem_redis", "rota": request.url.path},
        )
        return await seguir(request)
    if not passou:
        return await seguir(request)
    espera = segundos_ate_a_proxima_janela(agora)
    logger.warning(
        "Limite de requisições atingido",
        extra={
            "evento": "limite_de_requisicoes_atingido",
            "rota": request.url.path,
            "limite": limite,
        },
    )
    return criar_problema(
        request,
        status=429,
        titulo="Too Many Requests",
        detalhe=LIMITE_ATINGIDO,
        headers={"Retry-After": str(espera)},
    )
