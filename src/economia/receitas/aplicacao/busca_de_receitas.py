"""Busca de receitas na web depois de um 👎 (RN26, spec 186).

`abrir` guarda a busca com os alimentos da TACO citados na pergunta e no comentário e põe o
job na fila `retreino`; a resposta à pessoa não espera. `executar` roda no worker-retreino:
é a mesma busca nos sites e a mesma extração da esteira do retreino (#179), com uma lacuna só.
O app consulta as buscas da pessoa e avisa quando uma termina.
"""

import logging
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Protocol

from economia.receitas.aplicacao.esteira_de_receitas import (
    BuscadorDePaginas,
    LeitorDePaginas,
    buscar,
    extrair,
)
from economia.receitas.dominio.busca_de_receitas import (
    VALIDADE_DA_BUSCA,
    BuscaDeReceitas,
)
from economia.receitas.dominio.nutricao import InformacaoNutricional
from economia.receitas.dominio.pedido_de_extracao import alimentos_do_texto

logger = logging.getLogger(__name__)


class RepositorioDeBuscas(Protocol):
    def criar(self, busca: BuscaDeReceitas) -> None: ...

    def obter(self, busca_id: str) -> BuscaDeReceitas | None: ...

    def gravar_resultado(self, busca: BuscaDeReceitas) -> None:
        """Grava a situação, as receitas e quando terminou."""
        ...

    def listar(self, pessoa: str, desde: datetime) -> Sequence[BuscaDeReceitas]:
        """As buscas da pessoa criadas desde a data, da mais nova para a mais antiga."""
        ...

    def marcar_vista(self, busca_id: str, pessoa: str) -> bool:
        """Marca a busca da pessoa como vista; falso se a busca não é dela ou não existe."""
        ...


class FilaDeBuscas(Protocol):
    def enfileirar(self, busca_id: str) -> None: ...


class Catalogo(Protocol):
    def alimentos(self) -> Sequence[InformacaoNutricional]: ...


def _agora() -> datetime:
    return datetime.now(UTC)


class BuscarReceitas:
    def __init__(
        self,
        repositorio: RepositorioDeBuscas,
        catalogo: Catalogo,
        fila: FilaDeBuscas | None = None,
        relogio: Callable[[], datetime] = _agora,
    ) -> None:
        self._repositorio = repositorio
        self._catalogo = catalogo
        self._fila = fila
        self._relogio = relogio

    def abrir(
        self, pessoa: str, pergunta: str, comentario: str | None = None
    ) -> BuscaDeReceitas | None:
        """Abre a busca com os alimentos citados; sem alimento, não há o que buscar."""
        texto = f"{pergunta} {comentario or ''}".strip()
        alimentos = alimentos_do_texto(texto, self._catalogo.alimentos())
        if not alimentos:
            return None
        busca = BuscaDeReceitas(
            id=str(uuid.uuid4()),
            pessoa=pessoa,
            alimentos=alimentos,
            criada_em=self._relogio(),
        )
        self._repositorio.criar(busca)
        if self._fila is not None:
            self._fila.enfileirar(busca.id)
        return busca

    def executar(
        self,
        busca_id: str,
        buscador: BuscadorDePaginas,
        leitor: LeitorDePaginas,
    ) -> BuscaDeReceitas | None:
        """Busca nos sites e extrai as receitas. Uma falha termina a busca sem resultado."""
        busca = self._repositorio.obter(busca_id)
        if busca is None:
            return None
        conf = {"modo": "extrair", "lacunas": [{"alimentos": list(busca.alimentos)}]}
        hoje = self._relogio().date().isoformat()
        try:
            receitas = extrair(buscar(conf, buscador), leitor, hoje).receitas
        except Exception:
            logger.warning(
                "A busca de receitas falhou",
                exc_info=True,
                extra={"evento": "busca_de_receitas_falhou"},
            )
            receitas = []
        concluida = busca.concluir(tuple(receitas), self._relogio())
        self._repositorio.gravar_resultado(concluida)
        logger.info(
            "Busca de receitas concluída",
            extra={
                "evento": "busca_de_receitas_concluida",
                "situacao": concluida.situacao.value,
                "receitas": len(concluida.receitas),
            },
        )
        return concluida

    def listar(self, pessoa: str) -> list[BuscaDeReceitas]:
        agora = self._relogio()
        return [
            b
            for b in self._repositorio.listar(pessoa, agora - VALIDADE_DA_BUSCA)
            if b.vale_em(agora)
        ]

    def marcar_vista(self, busca_id: str, pessoa: str) -> bool:
        return self._repositorio.marcar_vista(busca_id, pessoa)


def receita_em_texto(receita: dict) -> str:
    """A receita da web no texto que a janela da receita separa em seções."""
    ingredientes = "\n".join(f"- {i}" for i in receita.get("ingredientes", []))
    passos = "\n".join(
        f"{n}. {p}" for n, p in enumerate(receita.get("modo_de_preparo", []), start=1)
    )
    return f"Ingredientes:\n{ingredientes}\n\nModo de preparo:\n{passos}"
