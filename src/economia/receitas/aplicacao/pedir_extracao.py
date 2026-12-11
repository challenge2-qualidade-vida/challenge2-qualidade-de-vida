"""Pede ao retreino do Miau-ricio (DAG `extracao_de_receitas`, #179) as receitas de uma lacuna.

Chamado pelo worker quando a pessoa marca 👎 numa resposta do Miau-ricio (spec 180, fase 2c).
A pergunta e o comentário já chegam mascarados (RN30); o pedido não leva a pessoa nem a
conversa. A receita só entra na base depois do PR de revisão da DAG (RN10).
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from economia.receitas.dominio.nutricao import InformacaoNutricional
from economia.receitas.dominio.pedido_de_extracao import (
    PedidoDeExtracao,
    pedido_por_avaliacao_negativa,
)


class DisparadorDeExtracao(Protocol):
    def disparar(self, id_da_execucao: str, conf: dict) -> bool:
        """Dispara a DAG. Devolve False quando a execução com esse id já existia."""
        ...


class CatalogoDeAlimentos(Protocol):
    def alimentos(self) -> Iterable[InformacaoNutricional]: ...


@dataclass(frozen=True)
class ResultadoDoPedido:
    disparado: bool
    motivo: str
    id_da_execucao: str | None = None
    pedido: PedidoDeExtracao | None = None


class PedirExtracaoPorAvaliacao:
    def __init__(
        self,
        catalogo: CatalogoDeAlimentos,
        disparador: DisparadorDeExtracao,
        hoje: Callable[[], date] = date.today,
    ):
        self._catalogo = catalogo
        self._disparador = disparador
        self._hoje = hoje

    def executar(
        self, pergunta: str, comentario: str | None = None
    ) -> ResultadoDoPedido:
        pedido = pedido_por_avaliacao_negativa(
            pergunta, comentario, self._catalogo.alimentos()
        )
        if pedido is None:
            return ResultadoDoPedido(disparado=False, motivo="sem_alimentos")
        id_da_execucao = pedido.id_da_execucao(self._hoje())
        disparou = self._disparador.disparar(id_da_execucao, pedido.conf())
        return ResultadoDoPedido(
            disparado=disparou,
            motivo="disparado" if disparou else "ja_disparado",
            id_da_execucao=id_da_execucao,
            pedido=pedido,
        )
