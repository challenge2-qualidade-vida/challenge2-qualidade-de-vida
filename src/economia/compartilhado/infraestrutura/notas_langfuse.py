"""Leitura das notas do LLM juiz no Langfuse, pela sessão da execução (spec 140).

O juiz roda no Langfuse depois de cada resposta, sem prazo garantido. A coleta repete a
leitura até ter todas as notas ou até o tempo limite (regra 5).
"""

import json
import logging
import time
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from typing import Any

from economia.compartilhado.notas_do_juiz import (
    ItemJulgado,
    Nota,
    NotasDoJuiz,
    consolidar,
    faltando,
    ligar_aos_ids,
)

logger = logging.getLogger(__name__)


def _paginas(listar: Callable[..., Any], **filtros) -> Iterator[Any]:
    cursor = None
    while True:
        pagina = listar(limit=100, cursor=cursor, **filtros)
        yield from pagina.data
        cursor = getattr(pagina.meta, "cursor", None) or getattr(
            pagina.meta, "next_cursor", None
        )
        if not cursor or not pagina.data:
            return


def _trace_da_nota(nota: Any) -> str | None:
    """Trace de uma nota: em `subject` (API v3) ou em `trace_id` (formato antigo)."""
    sujeito = getattr(nota, "subject", None)
    if isinstance(sujeito, Mapping):
        return sujeito.get("trace_id")
    if sujeito is not None and getattr(sujeito, "trace_id", None):
        return sujeito.trace_id
    return getattr(nota, "trace_id", None)


def _texto_da_entrada(entrada: Any, chave: str) -> str | None:
    if isinstance(entrada, str):
        try:
            entrada = json.loads(entrada)
        except json.JSONDecodeError:
            return entrada
    if isinstance(entrada, Mapping):
        valor = entrada.get(chave)
        return str(valor) if valor is not None else None
    return None


class LeitorDeNotas:
    """Observações e scores de uma sessão, pela API pública do Langfuse."""

    def __init__(self, cliente: Any):
        self._cliente = cliente
        # início da sessão: as notas do juiz são lidas a partir dele
        self.inicio: Any = None

    def entradas(self, sessao: str, observacao: str, chave: str) -> dict[str, str]:
        """trace_id → texto da pergunta ou da alegação, nas observações raiz da sessão."""
        entradas = {}
        for o in _paginas(
            self._cliente.api.observations.get_many,
            session_id=sessao,
            name=observacao,
            fields="core,io",
        ):
            texto = _texto_da_entrada(o.input, chave)
            if texto:
                entradas[o.trace_id] = texto
            inicio = getattr(o, "start_time", None)
            if inicio is not None and (self.inicio is None or inicio < self.inicio):
                self.inicio = inicio
        return entradas

    def notas(
        self, trace_ids: Collection[str], avaliadores: Sequence[str]
    ) -> list[Nota]:
        """Notas do juiz dos traces da sessão.

        As notas dos evaluators ficam na observação avaliada e não guardam a sessão: a leitura
        é por avaliador, a partir do início da sessão, e fica só com os traces dela. O trace
        vem em `subject` (API v3 de scores, com `fields=subject`).
        """
        traces = set(trace_ids)
        filtros = {"fields": "core,details,subject"}
        if self.inicio is not None:
            filtros["from_timestamp"] = self.inicio
        notas = []
        for avaliador in avaliadores:
            for s in _paginas(
                self._cliente.api.scores.get_many, name=avaliador, **filtros
            ):
                trace_id = _trace_da_nota(s)
                if trace_id in traces and s.value is not None:
                    notas.append(
                        Nota(
                            trace_id,
                            s.name,
                            float(s.value),
                            getattr(s, "comment", None),
                        )
                    )
        return notas

    def url(self, trace_id: str) -> str | None:
        try:
            return self._cliente.get_trace_url(trace_id=trace_id)
        except Exception:  # sem o id do projeto, fica só o id do trace
            logger.warning("Sem o link do trace %s", trace_id, exc_info=True)
            return None


def coletar(
    leitor: LeitorDeNotas,
    sessao: str,
    observacao: str,
    chave: str,
    id_por_texto: Mapping[str, str],
    avaliadores: Sequence[str],
    tempo_limite: float = 900,
    intervalo: float = 30,
    dormir: Callable[[float], None] = time.sleep,
    relogio: Callable[[], float] = time.monotonic,
) -> NotasDoJuiz:
    """Espera as notas da sessão (até o tempo limite) e consolida."""
    fim = relogio() + tempo_limite
    while True:
        pares = ligar_aos_ids(leitor.entradas(sessao, observacao, chave), id_por_texto)
        itens = [ItemJulgado(id_, trace_id) for trace_id, id_ in pares]
        notas = leitor.notas([i.trace_id for i in itens], avaliadores)
        restam = faltando(itens, notas, avaliadores)
        completo = itens and len(itens) >= len(id_por_texto) and restam == 0
        if completo or relogio() >= fim:
            break
        logger.info("Faltam %s notas do juiz; nova leitura em %s s", restam, intervalo)
        print(
            f"Faltam {restam} notas do juiz; nova leitura em {intervalo:.0f} s",
            flush=True,
        )
        dormir(intervalo)
    itens = [ItemJulgado(i.id, i.trace_id, leitor.url(i.trace_id)) for i in itens]
    return consolidar(
        itens, notas, avaliadores, ids_esperados=list(id_por_texto.values())
    )


def formatar_notas(notas: NotasDoJuiz) -> str:
    """Resumo em Markdown das notas do juiz, para o terminal e o relatório."""
    linhas = [
        "| Avaliador | Média | Julgadas | Sem nota |",
        "| --- | --- | --- | --- |",
    ]
    for avaliador, media in notas.medias.items():
        valor = "—" if media is None else f"{media:.2f}"
        linhas.append(
            f"| {avaliador} | {valor} | {notas.julgados[avaliador]} "
            f"| {len(notas.sem_nota[avaliador])} |"
        )
    if notas.piores:
        linhas += ["", "Piores notas:", ""]
        linhas += [
            f"- {p['id']} ({p['avaliador']}: {p['nota']:.2f}): {p['explicacao'] or 'sem explicação'}"
            f" — {p['trace']}"
            for p in notas.piores
        ]
    if notas.sem_trace:
        linhas.append(f"\nSem trace no Langfuse: {', '.join(notas.sem_trace)}")
    return "\n".join(linhas)


def acrescentar_notas_ao_resultado(
    arquivo,
    cliente: Any,
    observacao: str,
    chave: str,
    id_por_texto: Mapping[str, str],
    avaliadores: Sequence[str],
    tempo_limite: float,
    intervalo: float,
) -> NotasDoJuiz:
    """Coleta as notas da sessão gravada no resultado e as acrescenta em `juiz`."""
    from dataclasses import asdict
    from pathlib import Path

    caminho = Path(arquivo)
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    sessao = dados.get("sessao")
    if not sessao:
        raise SystemExit(
            f"{caminho} não tem sessão: as notas só são coletadas de uma avaliação pela API "
            "(--api-url)."
        )
    notas = coletar(
        LeitorDeNotas(cliente),
        sessao,
        observacao,
        chave,
        id_por_texto,
        avaliadores,
        tempo_limite=tempo_limite,
        intervalo=intervalo,
    )
    dados["juiz"] = asdict(notas)
    caminho.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return notas


def respostas_com_nota_baixa(
    cliente: Any,
    avaliador: str,
    desde: Any,
    limiar: float,
    observacao: str,
    chave: str,
    ambiente: str | None = "producao",
) -> list[dict]:
    """Respostas que o juiz avaliou abaixo do limiar desde a data (curadoria, G4).

    Lê as notas do avaliador pela API pública, fica com as do ambiente e abaixo do limiar,
    e busca a pergunta na observação raiz do trace (`observacao`, campo `chave` da entrada).
    Com mais de uma nota no mesmo trace, vale a menor. Devolve `trace_id`, `nota` e
    `pergunta`; um trace sem a pergunta fica de fora.
    """
    menores: dict[str, float] = {}
    for s in _paginas(
        cliente.api.scores.get_many,
        name=avaliador,
        from_timestamp=desde,
        fields="core,details,subject",
    ):
        if s.value is None or float(s.value) >= limiar:
            continue
        if ambiente and getattr(s, "environment", ambiente) != ambiente:
            continue
        trace_id = _trace_da_nota(s)
        if trace_id:
            menores[trace_id] = min(float(s.value), menores.get(trace_id, 1.0))
    respostas = []
    for trace_id, nota in menores.items():
        pergunta = None
        for o in _paginas(
            cliente.api.observations.get_many,
            trace_id=trace_id,
            name=observacao,
            fields="core,io",
        ):
            pergunta = _texto_da_entrada(o.input, chave)
            if pergunta:
                break
        if pergunta:
            respostas.append({"trace_id": trace_id, "nota": nota, "pergunta": pergunta})
    return respostas
