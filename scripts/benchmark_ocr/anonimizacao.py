"""Anonimização do texto lido por OCR antes de gravar qualquer arquivo (RN30).

As regras ficam em `economia.compartilhado.mascaramento` (`mascarar_documento`), as mesmas
usadas pelo worker que lê as notas. Este módulo só as expõe para os scripts do benchmark.
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from economia.compartilhado.mascaramento import (  # noqa: E402
    _ROTULO_SOZINHO,
    ROTULO_BOLETO,
    ROTULO_CONTA_SOZINHO,
)
from economia.compartilhado.mascaramento import (  # noqa: E402
    mascarar_documento as anonimizar,
)

__all__ = ["ROTULO_BOLETO", "ROTULO_CONTA_SOZINHO", "_ROTULO_SOZINHO", "anonimizar"]
