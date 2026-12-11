"""Avaliação da pessoa sobre uma resposta (G3) e a curadoria das avaliações (G4).

A API guarda por 24 horas cada resposta que emite (`RegistroDeRespostas`), com o agente e a
pergunta já mascarada. A avaliação lê a pergunta de lá: uma resposta que a API não emitiu, ou
que passou das 24 horas, não pode ser avaliada. A avaliação vai para o banco (curadoria e o
futuro script de extração de receitas) e vira um score no trace da resposta, no Langfuse.
"""

import logging
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from economia.compartilhado.mascaramento import mascarar_texto
from economia.conversa.dominio.avaliacao_da_pessoa import (
    AgenteAvaliado,
    AvaliacaoDaPessoa,
    MotivoDaAvaliacao,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RespostaEmitida:
    agente: AgenteAvaliado
    pergunta: str


class RegistroDeRespostas(Protocol):
    def emitir(self, id_da_resposta: str, resposta: RespostaEmitida) -> None: ...

    def ler(self, id_da_resposta: str) -> RespostaEmitida | None: ...


class RepositorioDeAvaliacoes(Protocol):
    def gravar(self, avaliacao: AvaliacaoDaPessoa) -> None:
        """Grava a avaliação; uma nova avaliação da mesma pessoa substitui a anterior."""
        ...

    def listar(self, desde: str) -> Sequence[AvaliacaoDaPessoa]:
        """As avaliações gravadas ou atualizadas desde a data (AAAA-MM-DD)."""
        ...


class NotasDaPessoa(Protocol):
    def registrar(self, avaliacao: AvaliacaoDaPessoa) -> None:
        """Score `avaliacao_da_pessoa` (1 ou 0) no trace da resposta."""
        ...


class RetreinoDoMiauRicio(Protocol):
    def pedir(self, pergunta: str, comentario: str | None) -> None:
        """Leva o 👎 de uma receita ao retreino (#179), sem esperar por ele."""
        ...


class RespostaDesconhecida(LookupError):
    """A API não emitiu essa resposta, ou ela passou das 24 horas."""


def emitir_resposta(
    registro: RegistroDeRespostas,
    id_da_resposta: str,
    agente: AgenteAvaliado,
    pergunta: str,
) -> None:
    """Guarda a resposta emitida, com a pergunta mascarada (RN30)."""
    registro.emitir(id_da_resposta, RespostaEmitida(agente, mascarar_texto(pergunta)))


class AvaliarResposta:
    def __init__(
        self,
        respostas: RegistroDeRespostas,
        repositorio: RepositorioDeAvaliacoes,
        notas: NotasDaPessoa | None = None,
        retreino: RetreinoDoMiauRicio | None = None,
    ):
        self._respostas = respostas
        self._repositorio = repositorio
        self._notas = notas
        self._retreino = retreino

    def executar(
        self,
        id_da_resposta: str,
        pessoa: str,
        util: bool,
        motivo: str | None = None,
        comentario: str | None = None,
    ) -> AvaliacaoDaPessoa:
        emitida = self._respostas.ler(id_da_resposta)
        if emitida is None:
            raise RespostaDesconhecida(id_da_resposta)
        comentario = (comentario or "").strip()
        avaliacao = AvaliacaoDaPessoa(
            id_da_resposta=id_da_resposta,
            pessoa=pessoa,
            agente=emitida.agente,
            pergunta=emitida.pergunta,
            util=util,
            motivo=MotivoDaAvaliacao(motivo) if motivo else None,
            comentario=mascarar_texto(comentario) if comentario else None,
        )
        self._repositorio.gravar(avaliacao)
        if self._notas is not None:
            # o score no Langfuse é complemento: se falhar, a avaliação já está no banco
            try:
                self._notas.registrar(avaliacao)
            except Exception:
                logger.warning(
                    "Não foi possível registrar a avaliação no Langfuse",
                    exc_info=True,
                    extra={"evento": "registro_langfuse_falhou"},
                )
        if self._retreino is not None and pede_retreino(avaliacao):
            # o retreino também é complemento: a avaliação já está gravada
            try:
                self._retreino.pedir(avaliacao.pergunta, avaliacao.comentario)
            except Exception:
                logger.warning(
                    "Não foi possível pedir o retreino",
                    exc_info=True,
                    extra={"evento": "retreino_nao_enfileirado"},
                )
        return avaliacao


def pede_retreino(avaliacao: AvaliacaoDaPessoa) -> bool:
    """Só o 👎 numa resposta do Miau-ricio aponta uma lacuna na base de receitas."""
    return not avaliacao.util and avaliacao.agente is AgenteAvaliado.MIAU_RICIO


# --- curadoria (G4) ---------------------------------------------------------------------


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento e com um espaço só entre as palavras, para agrupar pedidos."""
    sem_acento = (
        unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    )
    return " ".join(sem_acento.split())


LIMIAR_DE_FIDELIDADE = 0.7
MOTIVO_FIDELIDADE_BAIXA = "fidelidade_baixa"


@dataclass(frozen=True)
class RespostaComNotaBaixa:
    """Resposta que o juiz do Langfuse avaliou com fidelidade baixa (G4)."""

    id_da_resposta: str
    pergunta: str
    nota: float
    agente: AgenteAvaliado = AgenteAvaliado.MIAU_RICIO


@dataclass
class ResultadoDaCuradoria:
    pedidos_de_receita: list[dict] = field(default_factory=list)
    candidatos_regressao: list[dict] = field(default_factory=list)


def curar(
    avaliacoes: Iterable[AvaliacaoDaPessoa],
    notas_baixas: Iterable[RespostaComNotaBaixa] = (),
    limiar: float = LIMIAR_DE_FIDELIDADE,
) -> ResultadoDaCuradoria:
    """Separa os pedidos de receita (motivo `nao_encontrou_receita`) dos candidatos ao
    conjunto de regressão (as outras respostas não úteis e as respostas com fidelidade
    abaixo do limiar no juiz). Contas do código (RN01).

    Os pedidos são agrupados pelo comentário normalizado (ou pela pergunta, sem comentário).
    Uma resposta "não encontrei" com esse motivo é um pedido de receita, não um erro (RN11).
    Tudo passa por revisão humana antes de virar gabarito ou receita.
    """
    pedidos: Counter[str] = Counter()
    perguntas_do_pedido: dict[str, set[str]] = {}
    candidatos: dict[str, dict] = {}
    for avaliacao in avaliacoes:
        if avaliacao.util:
            continue
        if avaliacao.motivo == MotivoDaAvaliacao.NAO_ENCONTROU_RECEITA:
            chave = normalizar(avaliacao.comentario or avaliacao.pergunta)
            pedidos[chave] += 1
            perguntas_do_pedido.setdefault(chave, set()).add(avaliacao.pergunta)
            continue
        candidato = candidatos.setdefault(
            avaliacao.pergunta,
            {
                "pergunta": avaliacao.pergunta,
                "agente": avaliacao.agente.value,
                "motivos": [],
                "comentarios": [],
                "id_das_respostas": [],
            },
        )
        if avaliacao.motivo:
            candidato["motivos"].append(avaliacao.motivo.value)
        if avaliacao.comentario:
            candidato["comentarios"].append(avaliacao.comentario)
        candidato["id_das_respostas"].append(avaliacao.id_da_resposta)
    for resposta in notas_baixas:
        if resposta.nota >= limiar:
            continue
        # a pergunta vem do Langfuse, já mascarada; mascara de novo por garantia (RN30)
        pergunta = mascarar_texto(resposta.pergunta)
        candidato = candidatos.setdefault(
            pergunta,
            {
                "pergunta": pergunta,
                "agente": resposta.agente.value,
                "motivos": [],
                "comentarios": [],
                "id_das_respostas": [],
            },
        )
        if MOTIVO_FIDELIDADE_BAIXA not in candidato["motivos"]:
            candidato["motivos"].append(MOTIVO_FIDELIDADE_BAIXA)
        candidato["nota"] = min(resposta.nota, candidato.get("nota", resposta.nota))
        if resposta.id_da_resposta not in candidato["id_das_respostas"]:
            candidato["id_das_respostas"].append(resposta.id_da_resposta)
    return ResultadoDaCuradoria(
        pedidos_de_receita=[
            {
                "pedido": chave,
                "quantidade": quantidade,
                "perguntas": sorted(perguntas_do_pedido[chave]),
            }
            for chave, quantidade in pedidos.most_common()
        ],
        candidatos_regressao=list(candidatos.values()),
    )
