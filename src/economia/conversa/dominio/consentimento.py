"""Termo de consentimento (RN25, revisão proposta em 10/12/2026, H6).

Antes do primeiro uso do EconoMIA, a pessoa aceita o termo. O termo tem versão: uma versão
nova pede um aceite novo. O aceite pode ser revogado.
"""

from dataclasses import dataclass
from datetime import datetime

# muda quando o texto do termo muda; o frontend mostra o termo de novo
VERSAO_DO_TERMO = "2026-12-10"


@dataclass(frozen=True)
class Consentimento:
    identificador: str
    versao: str
    aceito_em: datetime
    revogado_em: datetime | None = None

    def vale_para(self, versao_atual: str = VERSAO_DO_TERMO) -> bool:
        """O aceite vale se é da versão atual e não foi revogado."""
        return self.versao == versao_atual and self.revogado_em is None
