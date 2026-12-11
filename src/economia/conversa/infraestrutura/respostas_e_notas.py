"""Respostas emitidas no Redis (24 horas) e o score da avaliação da pessoa no Langfuse."""

import hashlib
import json
from typing import Any

from economia.conversa.aplicacao.avaliar_resposta import RespostaEmitida
from economia.conversa.dominio.avaliacao_da_pessoa import (
    AgenteAvaliado,
    AvaliacaoDaPessoa,
)

VALIDADE_S = 24 * 60 * 60
PREFIXO = "economia:resposta:"
NOME_DO_SCORE = "avaliacao_da_pessoa"


class RegistroDeRespostasRedis:
    def __init__(self, cliente: Any, validade_s: int = VALIDADE_S) -> None:
        self._cliente = cliente
        self._validade_s = validade_s

    def emitir(self, id_da_resposta: str, resposta: RespostaEmitida) -> None:
        self._cliente.set(
            f"{PREFIXO}{id_da_resposta}",
            json.dumps(
                {"agente": resposta.agente.value, "pergunta": resposta.pergunta},
                ensure_ascii=False,
            ),
            ex=self._validade_s,
        )

    def ler(self, id_da_resposta: str) -> RespostaEmitida | None:
        bruto = self._cliente.get(f"{PREFIXO}{id_da_resposta}")
        if not bruto:
            return None
        dados = json.loads(bruto)
        return RespostaEmitida(AgenteAvaliado(dados["agente"]), dados["pergunta"])


def eh_trace_do_langfuse(id_da_resposta: str) -> bool:
    """Os ids de trace do Langfuse têm 32 dígitos hexadecimais; os outros são UUIDs."""
    return len(id_da_resposta) == 32 and all(
        c in "0123456789abcdef" for c in id_da_resposta
    )


class NotasDaPessoaLangfuse:
    """Score `avaliacao_da_pessoa` (1 útil, 0 não útil) no trace da resposta.

    O id do score sai da resposta e da pessoa: a nova avaliação substitui a anterior no
    Langfuse, como no banco. O comentário vai mascarado (RN30), como chegou aqui.
    """

    def __init__(self, cliente: Any) -> None:
        self._cliente = cliente

    def registrar(self, avaliacao: AvaliacaoDaPessoa) -> None:
        if not eh_trace_do_langfuse(avaliacao.id_da_resposta):
            return
        id_do_score = hashlib.sha256(
            f"{avaliacao.id_da_resposta}:{avaliacao.pessoa}".encode()
        ).hexdigest()[:32]
        partes = [avaliacao.motivo.value] if avaliacao.motivo else []
        if avaliacao.comentario:
            partes.append(avaliacao.comentario)
        self._cliente.create_score(
            score_id=id_do_score,
            trace_id=avaliacao.id_da_resposta,
            name=NOME_DO_SCORE,
            value=1.0 if avaliacao.util else 0.0,
            data_type="NUMERIC",
            comment=" | ".join(partes) or None,
        )
