"""Busca e download das páginas de receitas da web (spec 179, decisão de 10/12/2026).

A busca usa uma **lista fixa** de páginas de receitas, versionada em
`dados/paginas_de_receitas.json` e conferida por uma pessoa antes de entrar: cada página tem os
alimentos que a receita usa. Não há buscador externo, chave nem cota. Trocar a lista por um
buscador é trocar `ListaFixaDePaginas` por outro `BuscadorDePaginas`.

O download usa só a biblioteca padrão, com tempo e tamanho limitados, e lê os blocos
`<script type="application/ld+json">` da página.
"""

import json
import urllib.request
from collections.abc import Sequence
from html.parser import HTMLParser
from pathlib import Path

from economia.receitas.dominio.receita_da_web import PaginaCandidata

ARQUIVO_DA_LISTA = Path(__file__).parent / "dados" / "paginas_de_receitas.json"
TEMPO_LIMITE_S = 15
TAMANHO_MAXIMO_BYTES = 3 * 1024 * 1024
# identifica o robô sem dados da equipe (nada de e-mail ou nome de pessoa)
AGENTE = "EconoMIA-retreino/1.0 (projeto academico; leitura de schema.org/Recipe)"


class ListaFixaDePaginas:
    """O buscador da decisão de 10/12/2026: as páginas da lista que usam algum dos alimentos."""

    def __init__(self, arquivo: Path = ARQUIVO_DA_LISTA) -> None:
        self._arquivo = arquivo

    def buscar(self, alimentos: Sequence[str]) -> list[PaginaCandidata]:
        procurados = {a.lower() for a in alimentos}
        return [p for p in self.paginas() if procurados & set(p.alimentos)]

    def paginas(self) -> list[PaginaCandidata]:
        dados = json.loads(self._arquivo.read_text(encoding="utf-8"))
        return [
            PaginaCandidata(
                url=p["url"],
                alimentos=tuple(a.lower() for a in p["alimentos"]),
                titulo=p.get("titulo", ""),
            )
            for p in dados["paginas"]
        ]


class LeitorDeJsonLd(HTMLParser):
    """Junta o texto de cada `<script type="application/ld+json">` e o `<link rel=license>`."""

    def __init__(self) -> None:
        super().__init__()
        self.blocos: list[str] = []
        self.licenca: str | None = None
        self._dentro = False

    def handle_starttag(self, tag: str, atributos: list) -> None:
        dados = {k.lower(): (v or "") for k, v in atributos}
        if tag == "script" and dados.get("type", "").lower() == "application/ld+json":
            self._dentro = True
            self.blocos.append("")
        elif tag == "link" and "license" in dados.get("rel", "").lower().split():
            self.licenca = dados.get("href") or None

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._dentro = False

    def handle_data(self, dados: str) -> None:
        if self._dentro:
            self.blocos[-1] += dados


def dados_estruturados(html: str) -> tuple[list[object], str | None]:
    """Os blocos JSON-LD válidos da página e a licença do `<link rel=license>`.

    Um bloco com JSON quebrado é ignorado: muitas páginas têm mais de um, e só um é a receita.
    """
    leitor = LeitorDeJsonLd()
    leitor.feed(html)
    blocos = []
    for texto in leitor.blocos:
        try:
            blocos.append(json.loads(texto))
        except json.JSONDecodeError:
            continue
    return blocos, leitor.licenca


class FalhaNoDownload(RuntimeError):
    """A página não respondeu, não é HTML ou passou do tamanho máximo."""


def baixar_html(url: str, abrir=urllib.request.urlopen) -> str:
    if not url.startswith(("https://", "http://")):
        raise FalhaNoDownload("endereço que não é http(s)")
    pedido = urllib.request.Request(
        url, headers={"User-Agent": AGENTE, "Accept": "text/html"}
    )
    try:
        with abrir(pedido, timeout=TEMPO_LIMITE_S) as resposta:
            tipo = resposta.headers.get("Content-Type", "")
            if "html" not in tipo:
                raise FalhaNoDownload(f"conteúdo {tipo or 'sem tipo'}, não HTML")
            corpo = resposta.read(TAMANHO_MAXIMO_BYTES + 1)
    except FalhaNoDownload:
        raise
    except Exception as erro:  # rede, HTTP 4xx/5xx, tempo esgotado
        raise FalhaNoDownload(f"{type(erro).__name__}") from erro
    if len(corpo) > TAMANHO_MAXIMO_BYTES:
        raise FalhaNoDownload("página maior que o limite")
    return corpo.decode("utf-8", errors="replace")
