"""Saúde das dependências da API (G5): Ollama, Qdrant, Redis, PostgreSQL, login e disco.

O `/saude` continua rápido e sem dependências: é o que o deploy usa para o rollback, e
reiniciar a API não conserta o Ollama. O `/saude/dependencias` é para a equipe e para o
monitoramento. A resposta não expõe endereços nem versões internas.
"""

import json
import logging
import shutil
import time
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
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
    retreino = cliente.llen(f"{PREFIXO_DA_FILA_RQ}{configuracao.fila_retreino}")
    return f"{fila} documentos e {retreino} pedidos de retreino na fila"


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


def verificar_login(configuracao: Configuracao) -> str:
    """O login da conta tem o segredo do JWT e, com o SMTP ligado, a senha dele (spec 180).

    Sem o `JWT_SEGREDO` fora do ambiente local, o login responde 503; sem a senha do SMTP,
    o cadastro responde 503. Os dois aparecem aqui antes de a primeira pessoa tentar entrar.
    """
    if not configuracao.jwt_segredo and configuracao.langfuse_ambiente != "local":
        raise RuntimeError("falta o JWT_SEGREDO: o login responde 503")
    if configuracao.smtp_host and not configuracao.smtp_senha:
        raise RuntimeError("SMTP sem senha: o cadastro responde 503")
    email = "e-mail pelo SMTP" if configuracao.smtp_host else "link do e-mail no log"
    google = "com o Google" if configuracao.google_client_id else "sem o Google"
    return f"senha, {email}, {google}"


ESPACO_MINIMO_BYTES = 1024**3


def verificar_disco(configuracao: Configuracao, medir=shutil.disk_usage) -> str:
    """Espaço livre onde os documentos enviados esperam pelo worker (runbook: disco cheio)."""
    pasta = Path(configuracao.documentos_diretorio_temporario)
    while not pasta.exists() and pasta != pasta.parent:
        pasta = pasta.parent
    livre = medir(pasta).free
    if livre < ESPACO_MINIMO_BYTES:
        raise RuntimeError(f"só {livre // 1024**2} MB livres para os documentos")
    return f"{livre // 1024**3} GB livres"


Verificador = Callable[[Configuracao], str]


def obter_verificadores() -> Mapping[str, Verificador]:
    return {
        "ollama": verificar_ollama,
        "qdrant": verificar_qdrant,
        "redis": verificar_redis,
        "postgres": verificar_postgres,
        "login": verificar_login,
        "disco": verificar_disco,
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
    summary="Saúde do Ollama, do Qdrant, do Redis, do PostgreSQL, do login e do disco",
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
