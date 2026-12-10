"""Saúde das dependências da API (G5): Ollama, Qdrant, Redis e PostgreSQL.

O `/saude` continua rápido e sem dependências: é o que o deploy usa para o rollback, e
reiniciar a API não conserta o Ollama. O `/saude/dependencias` é para a equipe e para o
monitoramento. A resposta não expõe endereços nem versões internas.
"""

import json
import logging
import time
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from economia.compartilhado.configuracao import Configuracao, obter_configuracao

logger = logging.getLogger(__name__)

TEMPO_LIMITE_S = 2.0
PREFIXO_DA_FILA_RQ = "rq:queue:"

roteador = APIRouter()


@dataclass(frozen=True)
class SaudeDaDependencia:
    ok: bool
    detalhe: str
    latencia_ms: int = 0


def _ler_json(url: str) -> Any:
    with urllib.request.urlopen(url, timeout=TEMPO_LIMITE_S) as resposta:
        return json.loads(resposta.read())


def verificar_ollama(configuracao: Configuracao, ler_json=_ler_json) -> str:
    """O modelo da produção existe no Ollama; diz se ele já está carregado na memória."""
    base = configuracao.ollama_url.rstrip("/")
    modelos = {m.get("name") for m in ler_json(f"{base}/api/tags").get("models", [])}
    if configuracao.ollama_modelo not in modelos:
        raise RuntimeError(f"modelo {configuracao.ollama_modelo} não encontrado")
    carregados = {m.get("name") for m in ler_json(f"{base}/api/ps").get("models", [])}
    estado = (
        "carregado" if configuracao.ollama_modelo in carregados else "não carregado"
    )
    return f"modelo {configuracao.ollama_modelo} {estado}"


def verificar_qdrant(configuracao: Configuracao, ler_json=_ler_json) -> str:
    """A coleção da busca existe e tem pontos."""
    base = configuracao.qdrant_url.rstrip("/")
    dados = ler_json(f"{base}/collections/{configuracao.colecao}")
    pontos = (dados.get("result") or {}).get("points_count") or 0
    if pontos <= 0:
        raise RuntimeError("coleção da busca vazia")
    return f"{pontos} pontos na coleção da busca"


@cache
def _redis(url: str) -> Any:
    import redis

    return redis.Redis.from_url(
        url, socket_connect_timeout=TEMPO_LIMITE_S, socket_timeout=TEMPO_LIMITE_S
    )


def verificar_redis(configuracao: Configuracao, cliente: Any = None) -> str:
    """O Redis responde; e quantos documentos esperam na fila do worker."""
    cliente = cliente or _redis(configuracao.redis_url)
    cliente.ping()
    fila = cliente.llen(f"{PREFIXO_DA_FILA_RQ}{configuracao.fila_documentos}")
    return f"{fila} documentos na fila"


@cache
def _engine(url: str) -> Any:
    from sqlalchemy import create_engine

    return create_engine(
        url, pool_pre_ping=True, connect_args={"connect_timeout": int(TEMPO_LIMITE_S)}
    )


def verificar_postgres(configuracao: Configuracao, engine: Any = None) -> str:
    from sqlalchemy import text

    with (engine or _engine(configuracao.database_url)).connect() as conexao:
        conexao.execute(text("SELECT 1"))
    return "responde"


Verificador = Callable[[Configuracao], str]


def obter_verificadores() -> Mapping[str, Verificador]:
    return {
        "ollama": verificar_ollama,
        "qdrant": verificar_qdrant,
        "redis": verificar_redis,
        "postgres": verificar_postgres,
    }


def verificar(
    verificadores: Mapping[str, Verificador],
    configuracao: Configuracao,
    relogio: Callable[[], float] = time.perf_counter,
) -> dict[str, SaudeDaDependencia]:
    """Roda cada verificação; uma falha vira `ok: false` com o tipo do erro, sem endereços."""
    resultado = {}
    for nome, verificador in verificadores.items():
        inicio = relogio()
        try:
            detalhe, ok = verificador(configuracao), True
        except Exception as erro:
            detalhe, ok = _detalhe_da_falha(erro), False
            logger.exception(
                "Dependência indisponível: %s",
                nome,
                extra={
                    "evento": "dependencia_indisponivel",
                    "dependencia": nome,
                    "tipo_do_erro": type(erro).__name__,
                },
            )
        resultado[nome] = SaudeDaDependencia(
            ok, detalhe, round((relogio() - inicio) * 1000)
        )
    return resultado


def _detalhe_da_falha(erro: Exception) -> str:
    """Só as mensagens montadas aqui (RuntimeError) vão para a resposta; o resto vira o
    tipo do erro, porque a mensagem de rede traz o endereço interno."""
    if type(erro) is RuntimeError:
        return str(erro)
    return f"falha: {type(erro).__name__}"


@roteador.get(
    "/saude/dependencias",
    tags=["saúde"],
    summary="Saúde do Ollama, do Qdrant, do Redis e do PostgreSQL",
    responses={503: {"description": "Alguma dependência está fora do ar"}},
)
def saude_das_dependencias(
    verificadores: Annotated[Mapping[str, Verificador], Depends(obter_verificadores)],
) -> JSONResponse:
    dependencias = verificar(verificadores, obter_configuracao())
    tudo_ok = all(d.ok for d in dependencias.values())
    return JSONResponse(
        status_code=200 if tudo_ok else 503,
        content={
            "status": "ok" if tudo_ok else "falha",
            "dependencias": {
                nome: {"ok": d.ok, "latencia_ms": d.latencia_ms, "detalhe": d.detalhe}
                for nome, d in dependencias.items()
            },
        },
    )
