"""Avalia as alegações pela API da verificação (spec 140).

Cada caso vai para `POST /api/v1/verificacoes`. O veredito e o histórico das etapas viram o
mesmo `ResultadoDoCaso` da avaliação pela CLI, para o `resumir` e a tabela serem os mesmos
(regra 1). Todas as alegações vão na mesma sessão, para a coleta das notas do juiz.
"""

import time
from collections.abc import Callable, Mapping, Sequence

from economia.compartilhado.infraestrutura.cliente_http import (
    EnviarJson,
    juntar,
    postar_json,
)
from economia.verificacao.aplicacao.avaliacao import (
    CasoDeVerificacao,
    ResultadoDoCaso,
)

ROTA = "/api/v1/verificacoes"
PERFIL_PADRAO = "consumidor_geral"


def _saidas(historico: Sequence[Mapping], agente: str) -> list[Mapping]:
    return [e.get("saida") or {} for e in historico if e.get("agente") == agente]


def resultado_do_caso(
    caso: CasoDeVerificacao, resposta: Mapping, segundos: float
) -> ResultadoDoCaso:
    """Resposta da API → resultado do caso, com os retornos e os destinos do histórico."""
    veredito = resposta.get("veredito") or {}
    historico = resposta.get("historico") or []
    retornos = int(resposta.get("retornos") or 0)
    reprovadas = [v for v in _saidas(historico, "validation") if not v.get("aprovado")]
    analises = _saidas(historico, "analysis")
    pesquisas = _saidas(historico, "research")
    ultima = analises[-1] if analises else {}
    scores = [
        e.get("score")
        for e in (pesquisas[-1].get("evidencias", []) if pesquisas else [])
        if e.get("score") is not None
    ]
    obtida = veredito.get("classificacao")
    aprovado = bool(veredito.get("aprovado_pela_validacao"))
    return ResultadoDoCaso(
        id=caso.id,
        alegacao=caso.alegacao,
        esperada=str(caso.classificacao_esperada),
        obtida=obtida,
        acertou=obtida == str(caso.classificacao_esperada),
        aprovado=aprovado,
        aprovado_direto=aprovado and retornos == 0,
        retornos=retornos,
        destinos=tuple(str(v.get("retornar_para")) for v in reprovadas[:retornos]),
        motivos=tuple(tuple(v.get("motivos") or ()) for v in reprovadas),
        justificativa=ultima.get("justificativa"),
        citacoes=tuple(ultima.get("citacoes") or ()),
        confianca=ultima.get("confianca"),
        maior_score=max(scores, default=None),
        segundos=round(segundos, 3),
        mensagem=veredito.get("mensagem"),
    )


class VerificarPelaApi:
    def __init__(
        self,
        url_base: str,
        sessao: str | None = None,
        perfil: str = PERFIL_PADRAO,
        tempo_limite: float = 900,
        enviar: EnviarJson | None = None,
        relogio: Callable[[], float] = time.perf_counter,
    ):
        self.url = juntar(url_base, ROTA)
        self.sessao = sessao
        self._perfil = perfil
        self._relogio = relogio
        self._enviar = enviar or (
            lambda url, corpo, cabecalhos: postar_json(
                url, corpo, cabecalhos, tempo_limite
            )
        )

    def avaliar_caso(self, caso: CasoDeVerificacao) -> ResultadoDoCaso:
        cabecalhos = {"X-Conversa": self.sessao} if self.sessao else {}
        inicio = self._relogio()
        resposta = self._enviar(
            self.url, {"alegacao": caso.alegacao, "perfil": self._perfil}, cabecalhos
        )
        return resultado_do_caso(caso, resposta, self._relogio() - inicio)
