"""Cliente HTTP mínimo para a avaliação de ponta a ponta pela API (spec 140).

Usa só a biblioteca padrão (`urllib`): a avaliação manda JSON e lê JSON, sem streaming.
"""

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

EnviarJson = Callable[[str, dict, Mapping[str, str]], dict]


class ApiIndisponivel(RuntimeError):
    """A API não respondeu, ou respondeu com erro, e a avaliação não pode seguir."""


def juntar(url_base: str, rota: str) -> str:
    return url_base.rstrip("/") + "/" + rota.lstrip("/")


def postar_json(
    url: str,
    corpo: dict,
    cabecalhos: Mapping[str, str] | None = None,
    tempo_limite: float = 600,
) -> dict[str, Any]:
    """POST com corpo JSON; devolve o JSON da resposta ou levanta `ApiIndisponivel`."""
    requisicao = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Content-Type": "application/json", **(cabecalhos or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=tempo_limite) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        detalhe = erro.read().decode("utf-8", "replace")[:300]
        raise ApiIndisponivel(
            f"A API em {url} respondeu {erro.code}: {detalhe}"
        ) from erro
    except (urllib.error.URLError, TimeoutError, ConnectionError) as erro:
        raise ApiIndisponivel(f"A API em {url} não respondeu: {erro}") from erro


def ler_json(url: str, tempo_limite: float = 30) -> dict[str, Any]:
    """GET de um JSON (ex.: `/saude`), ou `ApiIndisponivel`."""
    try:
        with urllib.request.urlopen(url, timeout=tempo_limite) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ConnectionError) as erro:
        raise ApiIndisponivel(f"A API em {url} não respondeu: {erro}") from erro
