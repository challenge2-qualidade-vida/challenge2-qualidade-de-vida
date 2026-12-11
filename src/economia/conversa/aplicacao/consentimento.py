"""Aceite, revogação e consulta do termo de consentimento (H6, RN25 revista)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from economia.conversa.dominio.consentimento import VERSAO_DO_TERMO, Consentimento


class RepositorioDeConsentimentos(Protocol):
    def aceitar(self, identificador: str, versao: str, momento: datetime) -> None:
        """Registra o aceite da versão. Aceitar de novo a mesma versão desfaz a revogação."""
        ...

    def revogar(self, identificador: str, momento: datetime) -> None:
        """Marca como revogados os aceites ainda válidos da pessoa."""
        ...

    def ultimo(self, identificador: str) -> Consentimento | None:
        """O aceite mais recente da pessoa, revogado ou não."""
        ...


class VersaoDoTermoDesatualizada(ValueError):
    """A pessoa aceitou uma versão do termo que não é a atual."""


@dataclass(frozen=True)
class SituacaoDoConsentimento:
    aceito: bool
    versao_atual: str
    versao_aceita: str | None = None


class GerirConsentimento:
    def __init__(
        self,
        repositorio: RepositorioDeConsentimentos,
        relogio: Callable[[], datetime] = lambda: datetime.now(UTC),
        versao_atual: str = VERSAO_DO_TERMO,
    ):
        self._repositorio = repositorio
        self._relogio = relogio
        self._versao_atual = versao_atual

    def aceitar(self, identificador: str, versao: str) -> None:
        if versao != self._versao_atual:
            raise VersaoDoTermoDesatualizada(
                f"A versão atual do termo é {self._versao_atual}."
            )
        self._repositorio.aceitar(identificador, versao, self._relogio())

    def revogar(self, identificador: str) -> None:
        self._repositorio.revogar(identificador, self._relogio())

    def consultar(self, identificador: str) -> SituacaoDoConsentimento:
        ultimo = self._repositorio.ultimo(identificador)
        return SituacaoDoConsentimento(
            aceito=bool(ultimo and ultimo.vale_para(self._versao_atual)),
            versao_atual=self._versao_atual,
            versao_aceita=ultimo.versao if ultimo and not ultimo.revogado_em else None,
        )

    def tem_consentimento(self, identificador: str) -> bool:
        return self.consultar(identificador).aceito
