"""Lacuna e pedido de extração: o que leva o retreino do Miau-ricio a buscar receitas (#179).

Termos propostos na spec 179: a **lacuna** é um grupo de alimentos que aparece em perguntas
que o Miau-ricio não conseguiu responder; o **pedido de extração** leva as lacunas e o motivo
para a DAG `extracao_de_receitas` do Airflow. Tudo aqui é determinístico (RN01).
"""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from economia.receitas.dominio.nutricao import (
    InformacaoNutricional,
    encontrar_alimentos,
)

MAXIMO_DE_ALIMENTOS_NA_LACUNA = 5
MOTIVO_AVALIACAO_NEGATIVA = "avaliacao_negativa"


@dataclass(frozen=True)
class Lacuna:
    alimentos: tuple[str, ...]
    perguntas: int
    exemplos: tuple[str, ...] = ()

    def para_dict(self) -> dict:
        return {
            "alimentos": list(self.alimentos),
            "perguntas": self.perguntas,
            "exemplos": list(self.exemplos),
        }


@dataclass(frozen=True)
class PedidoDeExtracao:
    """O `conf` da execução da DAG, no formato da spec 179."""

    lacunas: tuple[Lacuna, ...]
    motivo: tuple[str, ...]
    modo: str = "extrair"

    def conf(self) -> dict:
        return {
            "modo": self.modo,
            "motivo": list(self.motivo),
            "lacunas": [lacuna.para_dict() for lacuna in self.lacunas],
        }

    def id_da_execucao(self, dia: date) -> str:
        """`<motivo>-<AAAAMMDD>-<hash>`: o mesmo grupo de alimentos no mesmo dia dá o mesmo
        id, e o Airflow recusa (409) uma segunda execução com ele."""
        alimentos = sorted({a for lacuna in self.lacunas for a in lacuna.alimentos})
        resumo = hashlib.sha256("|".join(alimentos).encode()).hexdigest()[:12]
        prefixo = (self.motivo[0] if self.motivo else "pedido").replace("_", "-")
        return f"{prefixo}-{dia:%Y%m%d}-{resumo}"


def alimentos_do_texto(
    texto: str, catalogo: Iterable[InformacaoNutricional]
) -> tuple[str, ...]:
    """Nomes principais dos alimentos da TACO citados no texto ("Chuchu, cozido" → "chuchu"),
    sem repetir e em ordem alfabética, no máximo `MAXIMO_DE_ALIMENTOS_NA_LACUNA`."""
    nomes = {
        informacao.descricao.split(",")[0].strip().lower()
        for informacao in encontrar_alimentos(texto, catalogo)
    }
    return tuple(sorted(nomes)[:MAXIMO_DE_ALIMENTOS_NA_LACUNA])


def pedido_por_avaliacao_negativa(
    pergunta: str,
    comentario: str | None,
    catalogo: Iterable[InformacaoNutricional],
) -> PedidoDeExtracao | None:
    """Pedido com uma lacuna, a partir de um 👎: os alimentos da pergunta e do comentário.

    Sem alimento reconhecido, não há lacuna a buscar e o pedido é `None`.
    """
    texto = f"{pergunta} {comentario or ''}".strip()
    alimentos = alimentos_do_texto(texto, catalogo)
    if not alimentos:
        return None
    return PedidoDeExtracao(
        lacunas=(Lacuna(alimentos=alimentos, perguntas=1, exemplos=(pergunta,)),),
        motivo=(MOTIVO_AVALIACAO_NEGATIVA,),
    )
