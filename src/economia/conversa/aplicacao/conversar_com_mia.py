"""Chat da Mia com texto e imagem (spec sem-issue-chat-da-mia).

A Mia identifica a intenção, aciona o agente pela porta dele, confere o resultado (RN14) e
devolve a resposta como eventos (os mesmos do SSE de fluxos-e-contratos.md). O caminho entre
os agentes roda num orquestrador (o grafo do LangGraph, na infraestrutura); quem decide o
caminho é a intenção, calculada pelo código.

Os agentes respondem em dicionários no formato da API (a resposta do Miau-ricio, o veredito
da verificação e o estado do documento), porque a tela mostra esses mesmos dados.
"""

import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Protocol

from economia.conversa.dominio.intencao import (
    AGENTE_DA_INTENCAO,
    Intencao,
    alegacao_do_pedido,
    identificar_intencao,
    usa_o_ultimo_recibo,
)

PERGUNTA_PADRAO_DO_RECIBO = "O que tem nesta nota?"
MENSAGENS_NA_MEMORIA = 20
STATUS_FINAIS_DO_DOCUMENTO = {
    "concluido",
    "revisao_pendente",
    "foto_ilegivel",
    "falhou",
}

TEXTO_DO_CIFRAO = (
    "Ainda não consigo mostrar os seus gastos: o Cifrão, que cuida do diagnóstico "
    "financeiro, ainda não chegou. Por enquanto, envie os recibos: eles já ficam somados "
    "no gasto do mês."
)
TEXTO_SEM_FONTE = (
    "Não encontrei uma resposta com fonte na base de conhecimento do EconoMIA para essa "
    "pergunta. Tente perguntar de outro jeito."
)
AVISO_SEM_FONTE = (
    "O Miau-ricio respondeu sem citar fonte, então a resposta não foi mostrada."
)
AVISO_SEM_APROVACAO = (
    "A verificação não aprovou a análise: não foi possível concluir com segurança."
)
AVISO_DE_REVISAO = "Confira os itens marcados antes de usar estes valores."
TEXTO_SEM_RECIBO = (
    "Ainda não recebi nenhuma nota nesta conversa. Mande a foto do recibo pelo 📎 que eu "
    "leio os itens."
)
TEXTO_RECIBO_SEM_ITENS = "Não consegui ler os itens da última nota que você mandou."
TEXTO_DA_LEITURA_DEMORADA = (
    "A leitura do recibo está demorando. Ela continua: acompanhe na tela Recibo."
)


def texto_dos_itens(documento: Mapping[str, Any]) -> str:
    """Os itens lidos do recibo, montados pelo código, sem LLM (spec 186).

    Os alimentos vêm marcados com 🍽️; quantidade e valor ficam na tabela da nota, que vai
    junto na resposta.
    """
    itens = (documento.get("nota") or {}).get("itens") or []
    if not itens:
        return TEXTO_RECIBO_SEM_ITENS
    linhas = [
        f"- {'🍽️ ' if item.get('alimento') else ''}{item.get('descricao', '')}"
        for item in itens
    ]
    alimentos = sum(1 for item in itens if item.get("alimento"))
    plural = "itens" if len(itens) > 1 else "item"
    resumo = (
        f"Na última nota que você mandou, li {len(itens)} {plural}"
        + (f", {alimentos} deles alimento (🍽️)" if alimentos else "")
        + ":"
    )
    return resumo + "\n" + "\n".join(linhas)


class ConversaInexistente(Exception):
    """A conversa não existe ou expirou (24 horas)."""


@dataclass(frozen=True)
class Evento:
    nome: str
    dados: Any


class MiauRicio(Protocol):
    def responder(self, pergunta: str) -> dict[str, Any]: ...


class Verificador(Protocol):
    def verificar(self, alegacao: str) -> dict[str, Any]: ...


class Recibaldo(Protocol):
    def encaminhar(
        self, anexo: Any, pergunta: str, identificador: str | None
    ) -> str: ...

    def consultar(self, documento_id: str) -> dict[str, Any] | None: ...

    def perguntas_de_receita(self, documento_id: str, texto: str) -> list[str]: ...


class MemoriaDaConversa(Protocol):
    def criar(self) -> str: ...

    def ler(self, conversa_id: str) -> dict[str, Any] | None: ...

    def gravar(self, conversa_id: str, memoria: dict[str, Any]) -> None: ...


@dataclass(frozen=True)
class EstadoDaMia:
    """O que passa de um nó a outro: o pedido e o que o agente devolveu."""

    texto: str
    intencao: Intencao
    ultimo_documento: str | None = None
    documento_id: str | None = None
    resposta: str = ""
    aviso: str | None = None
    receitas: dict[str, Any] | None = None
    veredito: dict[str, Any] | None = None
    documento: dict[str, Any] | None = None
    extras: dict[str, Any] = field(default_factory=dict)


NoDaMia = Callable[[EstadoDaMia], EstadoDaMia]


class Orquestrador(Protocol):
    def rodar(
        self,
        estado: EstadoDaMia,
        nos: Mapping[Intencao, NoDaMia],
        conferir: NoDaMia,
    ) -> EstadoDaMia: ...


class OrquestradorSimples:
    """Mesmo caminho do grafo, sem o LangGraph: o nó da intenção e a conferência."""

    def rodar(self, estado, nos, conferir):
        return conferir(nos[estado.intencao](estado))


def conferir(estado: EstadoDaMia) -> EstadoDaMia:
    """Conferência da Mia antes da tela (RN14)."""
    receitas, veredito, documento = estado.receitas, estado.veredito, estado.documento
    sem_fonte = bool(
        receitas and receitas.get("encontrou") and not receitas.get("fontes")
    )
    if estado.intencao is Intencao.RECEITAS_E_ALIMENTACAO and sem_fonte:
        return replace(estado, resposta=TEXTO_SEM_FONTE, aviso=AVISO_SEM_FONTE)
    aprovado = bool(
        veredito and veredito.get("veredito", {}).get("aprovado_pela_validacao")
    )
    if estado.intencao is Intencao.VERIFICAR_ALEGACAO and veredito and not aprovado:
        return replace(estado, aviso=AVISO_SEM_APROVACAO)
    pendente = bool(documento and documento.get("status") == "revisao_pendente")
    if estado.intencao is Intencao.LER_RECIBO and pendente:
        return replace(estado, aviso=AVISO_DE_REVISAO)
    return estado


class ConversarComMia:
    def __init__(
        self,
        memoria: MemoriaDaConversa,
        miauricio: MiauRicio,
        verificador: Verificador,
        recibaldo: Recibaldo,
        orquestrador: Orquestrador | None = None,
        espera_maxima_s: float = 150.0,
        intervalo_s: float = 1.5,
        esperar: Callable[[float], None] = time.sleep,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._memoria = memoria
        self._miauricio = miauricio
        self._verificador = verificador
        self._recibaldo = recibaldo
        self._orquestrador = orquestrador or OrquestradorSimples()
        self._espera_maxima_s = espera_maxima_s
        self._intervalo_s = intervalo_s
        self._esperar = esperar
        self._relogio = relogio

    # --- conversa ---------------------------------------------------------------------

    def criar_conversa(self) -> str:
        return self._memoria.criar()

    def memoria(self, conversa_id: str) -> dict[str, Any]:
        memoria = self._memoria.ler(conversa_id)
        if memoria is None:
            raise ConversaInexistente(conversa_id)
        return memoria

    def responder(
        self,
        conversa_id: str,
        texto: str,
        anexo: Any = None,
        identificador: str | None = None,
    ) -> Iterator[Evento]:
        """Eventos da resposta. A conversa precisa existir (`memoria` antes de abrir o SSE)."""
        memoria = self.memoria(conversa_id)
        texto = texto.strip()
        intencao = identificar_intencao(texto, anexo is not None)
        agente = AGENTE_DA_INTENCAO[intencao]
        yield Evento("agente", {"agente": str(agente), "intencao": str(intencao)})

        estado = EstadoDaMia(
            texto=texto,
            intencao=intencao,
            ultimo_documento=memoria.get("ultimo_documento"),
        )
        if intencao is Intencao.LER_RECIBO:
            pergunta = texto or PERGUNTA_PADRAO_DO_RECIBO
            documento_id = self._recibaldo.encaminhar(anexo, pergunta, identificador)
            estado = replace(estado, documento_id=documento_id)
            memoria["ultimo_documento"] = documento_id
            yield Evento("tarefa", {"id": documento_id})

        estado = self._orquestrador.rodar(estado, self._nos(), conferir)

        for paragrafo in [p for p in estado.resposta.split("\n\n") if p.strip()]:
            yield Evento("texto", paragrafo)
        yield Evento(
            "blocos",
            {
                "agente": str(agente),
                "intencao": str(intencao),
                "aviso": estado.aviso,
                "receitas": estado.receitas,
                "veredito": estado.veredito,
                "documento": estado.documento,
            },
        )
        mensagens = memoria.get("mensagens", [])
        mensagens += [
            {"quem": "pessoa", "texto": texto, "anexo": anexo is not None},
            {"quem": str(agente), "texto": estado.resposta},
        ]
        memoria["mensagens"] = mensagens[-MENSAGENS_NA_MEMORIA:]
        self._memoria.gravar(conversa_id, memoria)
        yield Evento("fim", {})

    # --- nós de cada agente -----------------------------------------------------------

    def _nos(self) -> dict[Intencao, NoDaMia]:
        return {
            Intencao.RECEITAS_E_ALIMENTACAO: self._no_miauricio,
            Intencao.VERIFICAR_ALEGACAO: self._no_verificacao,
            Intencao.VER_GASTOS: self._no_cifrao,
            Intencao.LER_RECIBO: self._no_recibaldo,
            Intencao.VER_RECIBO: self._no_itens_do_recibo,
        }

    def _no_miauricio(self, estado: EstadoDaMia) -> EstadoDaMia:
        """Com o último recibo, tenta as combinações de alimentos até achar receita."""
        perguntas = [estado.texto]
        if estado.ultimo_documento and usa_o_ultimo_recibo(estado.texto):
            perguntas = (
                self._recibaldo.perguntas_de_receita(
                    estado.ultimo_documento, estado.texto
                )
                or perguntas
            )
        for pergunta in perguntas:
            receitas = self._miauricio.responder(pergunta)
            if receitas.get("encontrou"):
                break
        return replace(
            estado,
            receitas=receitas,
            resposta=receitas.get("texto", ""),
            extras={"pergunta_ao_miauricio": pergunta},
        )

    def _no_verificacao(self, estado: EstadoDaMia) -> EstadoDaMia:
        alegacao = alegacao_do_pedido(estado.texto)
        veredito = self._verificador.verificar(alegacao)
        mensagem = veredito.get("veredito", {}).get("mensagem", "")
        return replace(
            estado,
            veredito=veredito,
            resposta=mensagem,
            extras={"alegacao": alegacao},
        )

    def _no_cifrao(self, estado: EstadoDaMia) -> EstadoDaMia:
        return replace(estado, resposta=TEXTO_DO_CIFRAO)

    def _no_itens_do_recibo(self, estado: EstadoDaMia) -> EstadoDaMia:
        """O que tinha no último recibo da conversa, com a tabela da nota."""
        documento = (
            self._recibaldo.consultar(estado.ultimo_documento)
            if estado.ultimo_documento
            else None
        )
        if documento is None:
            return replace(estado, resposta=TEXTO_SEM_RECIBO)
        return replace(estado, documento=documento, resposta=texto_dos_itens(documento))

    def _no_recibaldo(self, estado: EstadoDaMia) -> EstadoDaMia:
        """Espera a leitura do worker terminar, até o tempo máximo."""
        assert estado.documento_id
        limite = self._relogio() + self._espera_maxima_s
        documento = self._recibaldo.consultar(estado.documento_id)
        while (
            documento is None
            or documento.get("status") not in STATUS_FINAIS_DO_DOCUMENTO
        ) and self._relogio() < limite:
            self._esperar(self._intervalo_s)
            documento = self._recibaldo.consultar(estado.documento_id)
        if (
            documento is None
            or documento.get("status") not in STATUS_FINAIS_DO_DOCUMENTO
        ):
            return replace(
                estado, documento=documento, resposta=TEXTO_DA_LEITURA_DEMORADA
            )
        resposta = documento.get("resposta") or documento.get("mensagem_erro") or ""
        return replace(estado, documento=documento, resposta=resposta)
