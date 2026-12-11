"""Versões e rótulos dos prompts no Langfuse, para o `promover-prompt` (E2, spec 180)."""

from collections.abc import Sequence
from typing import Any
from urllib.parse import quote

from economia.compartilhado.promocao_de_prompt import VersaoDoPrompt


class RotulosDoLangfuse:
    def __init__(self, cliente: Any) -> None:
        self._cliente = cliente

    @staticmethod
    def _versao(prompt: Any) -> VersaoDoPrompt:
        return VersaoDoPrompt(
            versao=prompt.version,
            texto=prompt.prompt,
            rotulos=tuple(getattr(prompt, "labels", None) or ()),
        )

    def por_versao(self, nome: str, versao: int) -> VersaoDoPrompt:
        # sem cache: o rótulo acabou de mudar e a leitura precisa ver a mudança
        return self._versao(
            self._cliente.get_prompt(nome, version=versao, cache_ttl_seconds=0)
        )

    def por_rotulo(self, nome: str, rotulo: str) -> VersaoDoPrompt:
        return self._versao(
            self._cliente.get_prompt(nome, label=rotulo, cache_ttl_seconds=0)
        )

    def definir_rotulos(self, nome: str, versao: int, rotulos: Sequence[str]) -> None:
        # os rótulos são únicos entre as versões: dar o production a uma move-o da outra.
        # O nome tem a pasta do agente ("miau-ricio/..."): a API pede a barra codificada, e o
        # SDK põe o nome no caminho como veio
        self._cliente.api.prompt_version.update(
            name=quote(nome, safe=""), version=versao, new_labels=list(rotulos)
        )
