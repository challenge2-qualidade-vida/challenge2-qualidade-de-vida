"""Contratos de eventos compartilhados entre os agentes."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ExtracaoRevisada:
    """Representa uma extração de documento concluída e pronta para consumo."""

    documento_id: str
    identificador: str | None
    categoria: str
    mes: str
    mes_presumido: bool
    total_centavos: int
    revisada_pela_pessoa: bool
    alimentos: tuple[str, ...]
