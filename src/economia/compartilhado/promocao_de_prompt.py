"""Promoção controlada de um prompt (E2, spec 180).

`promover`: confere o contrato da versão, põe nela o rótulo `candidato`, roda a avaliação com
aprovação lendo o `candidato` no lugar do `production` e só então move o `production`. O
`candidato` sai no fim, aprovada ou não. `voltar`: move o `production` para a versão anterior,
sem avaliação (o caso de emergência do runbook). Cada passo vira um registro com quem promoveu,
a versão anterior e o resultado. As decisões são do código (RN01); o Langfuse e a avaliação
entram por portas.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Protocol

logger = logging.getLogger(__name__)

PRODUCAO = "production"
CANDIDATO = "candidato"
# o Langfuse controla o `latest`: ele não pode ir na lista de rótulos de uma versão
RESERVADOS = ("latest",)

# agente do prompt → conjunto da avaliação com aprovação que o cobre
CONJUNTO_DO_AGENTE = {"miau-ricio": "receitas", "verificacao": "verificacao"}


@dataclass(frozen=True)
class VersaoDoPrompt:
    versao: int
    texto: str
    rotulos: tuple[str, ...]


class RotulosDosPrompts(Protocol):
    def por_versao(self, nome: str, versao: int) -> VersaoDoPrompt: ...

    def por_rotulo(self, nome: str, rotulo: str) -> VersaoDoPrompt: ...

    def definir_rotulos(
        self, nome: str, versao: int, rotulos: Sequence[str]
    ) -> None: ...


class PromocaoRecusada(RuntimeError):
    """A versão não cumpre o contrato, não tem avaliação ou não há para onde voltar."""


@dataclass
class Promocao:
    acao: str
    nome: str
    de: int
    para: int
    resultado: str
    quem: str
    momento: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
    detalhes: dict = field(default_factory=dict)

    def para_dict(self) -> dict:
        return asdict(self)


def com_rotulo(rotulos: Sequence[str], rotulo: str) -> list[str]:
    return [r for r in rotulos if r not in RESERVADOS and r != rotulo] + [rotulo]


def sem_rotulo(rotulos: Sequence[str], rotulo: str) -> list[str]:
    return [r for r in rotulos if r not in RESERVADOS and r != rotulo]


def conjunto_da_avaliacao(nome: str) -> str | None:
    """O conjunto que avalia o prompt (`miau-ricio/...` → `receitas`), ou None."""
    return CONJUNTO_DO_AGENTE.get(nome.split("/", 1)[0])


def versao_para_voltar(registros: Sequence[dict], nome: str, atual: int) -> int:
    """A versão de antes da última promoção aprovada para a atual; sem registro, a anterior."""
    for registro in reversed(registros):
        if (
            registro.get("nome") == nome
            and registro.get("acao") == "promover"
            and registro.get("resultado") == "aprovado"
            and registro.get("para") == atual
        ):
            return int(registro["de"])
    if atual <= 1:
        raise PromocaoRecusada(f"{nome} não tem versão anterior à v{atual}.")
    return atual - 1


class PromoverPrompt:
    def __init__(
        self,
        rotulos: RotulosDosPrompts,
        conferir_contrato: Callable[[str, str], list[str]],
        avaliar: Callable[[str, str, str], bool],
        registrar: Callable[[Promocao], None],
        quem: str,
    ):
        self._rotulos = rotulos
        self._conferir = conferir_contrato
        self._avaliar = avaliar
        self._registrar = registrar
        self._quem = quem

    def _mover(self, nome: str, versao: VersaoDoPrompt, rotulo: str) -> None:
        self._rotulos.definir_rotulos(
            nome, versao.versao, com_rotulo(versao.rotulos, rotulo)
        )

    def _finalizar(self, promocao: Promocao) -> Promocao:
        self._registrar(promocao)
        logger.info(
            "Promoção de prompt: %s %s v%s → v%s (%s)",
            promocao.acao,
            promocao.nome,
            promocao.de,
            promocao.para,
            promocao.resultado,
            extra={
                "evento": f"prompt_{promocao.acao}",
                "prompt": promocao.nome,
                "de": promocao.de,
                "para": promocao.para,
                "resultado": promocao.resultado,
            },
        )
        return promocao

    def promover(self, nome: str, versao: int, sem_avaliacao: bool = False) -> Promocao:
        candidata = self._rotulos.por_versao(nome, versao)
        atual = self._rotulos.por_rotulo(nome, PRODUCAO)
        if atual.versao == versao:
            raise PromocaoRecusada(f"{nome} v{versao} já é a production.")
        faltando = self._conferir(nome, candidata.texto)
        if faltando:
            raise PromocaoRecusada(
                f"{nome} v{versao} quebra o contrato: falta {faltando}."
            )
        conjunto = conjunto_da_avaliacao(nome)
        if conjunto is None and not sem_avaliacao:
            raise PromocaoRecusada(
                f"Nenhuma avaliação com aprovação cobre {nome}. Use --sem-avaliacao para "
                "promover só com o contrato (fica registrado)."
            )
        promocao = Promocao("promover", nome, atual.versao, versao, "", self._quem)
        if sem_avaliacao:
            aprovado = True
            promocao.detalhes["avaliacao"] = "dispensada"
        else:
            self._mover(nome, candidata, CANDIDATO)
            try:
                aprovado = self._avaliar(nome, CANDIDATO, conjunto)
            finally:
                # o candidato sai mesmo quando a avaliação quebra no meio
                lida = self._rotulos.por_versao(nome, versao)
                self._rotulos.definir_rotulos(
                    nome, versao, sem_rotulo(lida.rotulos, CANDIDATO)
                )
            promocao.detalhes["avaliacao"] = conjunto
        if aprovado:
            self._mover(nome, self._rotulos.por_versao(nome, versao), PRODUCAO)
        promocao.resultado = "aprovado" if aprovado else "reprovado"
        return self._finalizar(promocao)

    def voltar(
        self, nome: str, registros: Sequence[dict], para: int | None = None
    ) -> Promocao:
        atual = self._rotulos.por_rotulo(nome, PRODUCAO)
        destino = para or versao_para_voltar(registros, nome, atual.versao)
        if destino == atual.versao:
            raise PromocaoRecusada(f"{nome} v{destino} já é a production.")
        self._mover(nome, self._rotulos.por_versao(nome, destino), PRODUCAO)
        return self._finalizar(
            Promocao("voltar", nome, atual.versao, destino, "revertido", self._quem)
        )
