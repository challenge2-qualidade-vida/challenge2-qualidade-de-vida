"""Responde as perguntas da avaliação pela API das receitas (spec 140).

Converte a resposta de `POST /api/v1/receitas/perguntas` no que a avaliação lê
(`RespostaAvaliada`): o texto, se encontrou, os trechos usados (os que têm número de fonte) e
os recuperados, cada um com o documento e a seção. Assim, a avaliação pela API usa as mesmas
funções de métrica da avaliação pela CLI (regra 1).
"""

from collections.abc import Mapping
from dataclasses import dataclass

from economia.compartilhado.infraestrutura.cliente_http import (
    EnviarJson,
    juntar,
    postar_json,
)
from economia.receitas.dominio.modelos import (
    Fonte,
    TipoDeTrecho,
    Trecho,
    TrechoRecuperado,
)

ROTA = "/api/v1/receitas/perguntas"


@dataclass(frozen=True)
class RespostaDaApi:
    texto: str
    encontrou: bool
    trechos: tuple[TrechoRecuperado, ...] = ()
    recuperados: tuple[TrechoRecuperado, ...] = ()


def _trecho(dados: Mapping) -> TrechoRecuperado:
    origem = (dados.get("origem") or "").strip() or "origem não informada"
    documento = dados.get("documento_id") or ""
    resumo = dados.get("resumo") or ""
    return TrechoRecuperado(
        trecho=Trecho(
            id=f"{documento or origem}#{dados['posicao']}",
            tipo=TipoDeTrecho(dados["tipo"]),
            documento_id=documento,
            titulo=dados.get("titulo") or origem,
            texto=resumo,
            conteudo=resumo,
            fonte=Fonte(titulo=origem, instituicao=origem),
            secao=dados.get("secao"),
        ),
        score=float(dados["score"]),
    )


def converter(dados: Mapping) -> RespostaDaApi:
    """Resposta da API → resposta avaliada. Os usados vêm na ordem do número da fonte."""
    recuperados = []
    usados = []
    for item in dados.get("trechos_recuperados", []):
        trecho = _trecho(item)
        recuperados.append(trecho)
        if item.get("fonte") is not None:
            usados.append((item["fonte"], trecho))
    return RespostaDaApi(
        texto=dados.get("texto", ""),
        encontrou=bool(dados.get("encontrou")),
        trechos=tuple(t for _, t in sorted(usados, key=lambda par: par[0])),
        recuperados=tuple(recuperados),
    )


class ResponderPelaApi:
    """`responder(pergunta)` que chama a API. Todas as perguntas vão na mesma sessão."""

    def __init__(
        self,
        url_base: str,
        sessao: str | None = None,
        tempo_limite: float = 600,
        enviar: EnviarJson | None = None,
    ):
        self.url = juntar(url_base, ROTA)
        self.sessao = sessao
        self._tempo_limite = tempo_limite
        self._enviar = enviar or (
            lambda url, corpo, cabecalhos: postar_json(
                url, corpo, cabecalhos, self._tempo_limite
            )
        )

    def responder(self, pergunta: str) -> RespostaDaApi:
        cabecalhos = {"X-Conversa": self.sessao} if self.sessao else {}
        return converter(self._enviar(self.url, {"pergunta": pergunta}, cabecalhos))
