"""Avaliação da pessoa sobre uma resposta (G3, termo aprovado em 10/12/2026).

O que a pessoa achou de uma resposta: útil ou não útil, com um motivo e um comentário
opcionais. Vale a última avaliação da pessoa para cada resposta.
"""

from dataclasses import dataclass
from enum import StrEnum

TAMANHO_MAXIMO_DO_COMENTARIO = 500


class MotivoDaAvaliacao(StrEnum):
    NAO_ENCONTROU_RECEITA = "nao_encontrou_receita"
    RESPOSTA_ERRADA = "resposta_errada"
    NAO_RESPONDEU = "nao_respondeu"
    OUTRO = "outro"


class AgenteAvaliado(StrEnum):
    MIAU_RICIO = "miau-ricio"
    VERIFICACAO = "verificacao"
    MIA = "mia"


@dataclass(frozen=True)
class AvaliacaoDaPessoa:
    id_da_resposta: str
    pessoa: str
    agente: AgenteAvaliado
    pergunta: str
    util: bool
    motivo: MotivoDaAvaliacao | None = None
    comentario: str | None = None

    def __post_init__(self):
        if self.util and self.motivo is not None:
            raise ValueError("Uma resposta útil não tem motivo.")
        if self.comentario and len(self.comentario) > TAMANHO_MAXIMO_DO_COMENTARIO:
            raise ValueError(
                f"O comentário passa de {TAMANHO_MAXIMO_DO_COMENTARIO} caracteres."
            )
