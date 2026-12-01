"""Memória da conversa no Redis, com validade de 24 horas (fluxos-e-contratos.md).

A validade é aplicada de novo a cada gravação. A memória guarda as últimas mensagens e o id
do último recibo enviado; a foto do recibo não passa por aqui (RN15).
"""

import json
import uuid
from typing import Any

VALIDADE_S = 24 * 60 * 60
PREFIXO = "economia:conversa:"


class MemoriaDaConversaRedis:
    def __init__(self, cliente, validade_s: int = VALIDADE_S) -> None:
        self._cliente = cliente
        self._validade_s = validade_s

    def _chave(self, conversa_id: str) -> str:
        return f"{PREFIXO}{conversa_id}"

    def criar(self) -> str:
        conversa_id = str(uuid.uuid4())
        self.gravar(conversa_id, {"mensagens": [], "ultimo_documento": None})
        return conversa_id

    def ler(self, conversa_id: str) -> dict[str, Any] | None:
        bruto = self._cliente.get(self._chave(conversa_id))
        return json.loads(bruto) if bruto else None

    def gravar(self, conversa_id: str, memoria: dict[str, Any]) -> None:
        self._cliente.set(
            self._chave(conversa_id),
            json.dumps(memoria, ensure_ascii=False),
            ex=self._validade_s,
        )
