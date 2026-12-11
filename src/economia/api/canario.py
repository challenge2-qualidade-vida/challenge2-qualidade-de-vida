"""Canário da base de receitas na API (spec 179).

Uma fração fixa das pessoas (`FRACAO_CANARIO`, 10% por padrão) lê a coleção do alias do
canário, quando ele existe; as outras leem o alias da produção, ou a coleção de sempre antes
da primeira promoção. A mesma pessoa cai sempre na mesma variante (pelo hash do
identificador anônimo), e o registro no Langfuse leva a tag `variante:<nome>`. Os aliases são
consultados no Qdrant no máximo uma vez por minuto; sem o Qdrant, vale a produção.
"""

import logging
import time
from dataclasses import dataclass

from economia.compartilhado.configuracao import obter_configuracao
from economia.receitas.aplicacao.esteira_de_receitas import (
    CANARIO,
    PRODUCAO,
    variante_da_pessoa,
)

logger = logging.getLogger(__name__)

VALIDADE_S = 60.0


@dataclass
class _Aliases:
    lidos_em: float = float("-inf")
    existentes: frozenset[str] = frozenset()


_cache = _Aliases()


def _ler_aliases() -> frozenset[str]:
    from qdrant_client import QdrantClient

    cliente = QdrantClient(url=obter_configuracao().qdrant_url, timeout=2)
    return frozenset(a.alias_name for a in cliente.get_aliases().aliases)


def aliases_existentes(relogio=time.monotonic, ler=_ler_aliases) -> frozenset[str]:
    agora = relogio()
    if agora - _cache.lidos_em >= VALIDADE_S:
        try:
            _cache.existentes = ler()
        except Exception:  # noqa: BLE001 - sem o Qdrant, todas as pessoas na produção
            logger.warning("Sem os aliases do Qdrant; o canário fica desligado")
            _cache.existentes = frozenset()
        _cache.lidos_em = agora
    return _cache.existentes


def colecao_e_variante(
    identificador: str | None, aliases: frozenset[str] | None = None
) -> tuple[str | None, str]:
    """A coleção a ler (None = a de sempre) e a variante da pessoa."""
    configuracao = obter_configuracao()
    aliases = aliases_existentes() if aliases is None else aliases
    if (
        configuracao.alias_do_canario in aliases
        and variante_da_pessoa(identificador, configuracao.fracao_canario) == CANARIO
    ):
        return configuracao.alias_do_canario, CANARIO
    if configuracao.alias_da_producao in aliases:
        return configuracao.alias_da_producao, PRODUCAO
    return None, PRODUCAO
