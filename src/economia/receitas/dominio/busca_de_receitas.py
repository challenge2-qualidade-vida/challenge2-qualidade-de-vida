"""Busca de receitas na web aberta para uma pessoa depois de um 👎 (RN26, spec 186).

A busca guarda só o identificador anônimo da pessoa e os nomes dos alimentos (RN30): a
pergunta não vai para a busca nem fica aqui. As receitas encontradas ficam com a fonte (RN10)
e a licença declarada pela página (ou "não declarada"): a pessoa vê as receitas, e elas entram
na base pela esteira do retreino (#179), se passarem na avaliação e no canário.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum

VALIDADE_DA_BUSCA = timedelta(days=3)
# uma busca que ficou "buscando" mais que isso não vai terminar (worker fora do ar)
TEMPO_MAXIMO_DA_BUSCA = timedelta(minutes=30)
MAXIMO_DE_RECEITAS_DA_BUSCA = 3


class SituacaoDaBusca(StrEnum):
    BUSCANDO = "buscando"
    CONCLUIDA = "concluida"
    SEM_RESULTADO = "sem_resultado"


@dataclass(frozen=True)
class BuscaDeReceitas:
    id: str
    pessoa: str
    alimentos: tuple[str, ...]
    criada_em: datetime
    situacao: SituacaoDaBusca = SituacaoDaBusca.BUSCANDO
    receitas: tuple[dict, ...] = field(default=())
    concluida_em: datetime | None = None
    vista: bool = False

    def __post_init__(self) -> None:
        if not self.alimentos:
            raise ValueError("A busca de receitas precisa de pelo menos um alimento.")
        if self.situacao is SituacaoDaBusca.CONCLUIDA and not self.receitas:
            raise ValueError(
                "Uma busca concluída tem receitas; sem elas, é sem_resultado."
            )

    def concluir(
        self, receitas: tuple[dict, ...], agora: datetime
    ) -> "BuscaDeReceitas":
        """Termina a busca com até 3 receitas; sem nenhuma, fica sem resultado (RN11)."""
        receitas = tuple(receitas[:MAXIMO_DE_RECEITAS_DA_BUSCA])
        situacao = (
            SituacaoDaBusca.CONCLUIDA if receitas else SituacaoDaBusca.SEM_RESULTADO
        )
        return replace(self, situacao=situacao, receitas=receitas, concluida_em=agora)

    def situacao_em(self, agora: datetime) -> SituacaoDaBusca:
        """A situação para a tela: uma busca parada há mais de 30 minutos não terminou."""
        if (
            self.situacao is SituacaoDaBusca.BUSCANDO
            and agora - self.criada_em > TEMPO_MAXIMO_DA_BUSCA
        ):
            return SituacaoDaBusca.SEM_RESULTADO
        return self.situacao

    def vale_em(self, agora: datetime) -> bool:
        return agora - self.criada_em <= VALIDADE_DA_BUSCA
