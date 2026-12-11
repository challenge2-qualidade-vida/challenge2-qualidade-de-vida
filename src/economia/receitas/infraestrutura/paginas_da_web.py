"""Busca e download das páginas de receitas da web (spec 179, decisões de 10/12 e 11/12/2026).

A busca usa uma **lista fixa de sites de receitas**, versionada em `dados/sites_de_receitas.json`.
Para cada lacuna, o buscador faz scraping da página de resultados da busca interna de cada site,
com os alimentos da lacuna como consulta, e guarda os links que seguem o padrão das páginas de
receita do site. Não há buscador externo, chave nem cota, e o `robots.txt` não é consultado
(decisão de 11/12/2026: uso acadêmico, sem fins comerciais). Trocar a busca é trocar
`BuscaNosSites` por outro `BuscadorDePaginas`.

O download usa só a biblioteca padrão, com tempo e tamanho limitados, e lê os blocos
`<script type="application/ld+json">` da página.
"""

import json
import logging
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from economia.receitas.dominio.receita_da_web import PaginaCandidata

logger = logging.getLogger(__name__)

ARQUIVO_DOS_SITES = Path(__file__).parent / "dados" / "sites_de_receitas.json"
TEMPO_LIMITE_S = 15
TAMANHO_MAXIMO_BYTES = 3 * 1024 * 1024
# identifica o robô sem dados da equipe (nada de e-mail ou nome de pessoa)
AGENTE = "EconoMIA-retreino/1.0 (projeto academico; leitura de schema.org/Recipe)"
RESULTADOS_POR_CONSULTA = 10
PAUSA_ENTRE_PEDIDOS_S = 1.0


@dataclass(frozen=True)
class SiteDeReceitas:
    nome: str
    busca: str  # endereço da busca interna, com `{consulta}` no lugar dos termos
    receitas: re.Pattern  # padrão do endereço de uma página de receita do site
    classe_do_link: str = (
        ""  # quando existe, só os links com essa classe CSS são resultados
    )

    def endereco_da_busca(self, termos: Sequence[str]) -> str:
        return self.busca.format(consulta=urllib.parse.quote_plus(" ".join(termos)))


def carregar_sites(arquivo: Path = ARQUIVO_DOS_SITES) -> list[SiteDeReceitas]:
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    return [
        SiteDeReceitas(
            s["nome"],
            s["busca"],
            re.compile(s["receitas"]),
            s.get("classe_do_link", ""),
        )
        for s in dados["sites"]
    ]


def _normalizar(texto: str) -> str:
    """Sem acento, em minúsculas e com hífens e pontuação viram espaço."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", sem_acento.lower()).strip()


def alimentos_citados(texto: str, alimentos: Sequence[str]) -> tuple[str, ...]:
    """Os alimentos que aparecem no título ou no endereço da página ("tomate" acha
    "tomates"). Contas do código (RN01)."""
    normalizado = f" {_normalizar(texto)} "
    return tuple(
        a for a in alimentos if f" {_normalizar(a)}" in normalizado and _normalizar(a)
    )


class LeitorDeLinks(HTMLParser):
    """Os links `<a href>` da página, com o título (`aria-label`, `title` ou o texto) e as
    classes CSS."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self.classes: list[set[str]] = []
        self._aberto: list[str] | None = None

    def handle_starttag(self, tag: str, atributos: list) -> None:
        if tag != "a":
            return
        dados = {k.lower(): (v or "") for k, v in atributos}
        if not dados.get("href"):
            return
        titulo = (
            dados.get("aria-label") or dados.get("data-ra-title") or dados.get("title")
        )
        self.links.append((dados["href"], titulo or ""))
        self.classes.append(set(dados.get("class", "").split()))
        self._aberto = None if titulo else [""]

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._aberto is not None and self.links:
            href, _ = self.links[-1]
            self.links[-1] = (href, " ".join(self._aberto[0].split()))
            self._aberto = None

    def handle_data(self, dados: str) -> None:
        if self._aberto is not None:
            self._aberto[0] += dados


def links_de_receitas(
    html: str, site: SiteDeReceitas, endereco_da_busca: str
) -> list[tuple[str, str]]:
    """Os links da página de resultados que são receitas do site, sem a query string e sem
    repetir, na ordem da página."""
    leitor = LeitorDeLinks()
    leitor.feed(html)
    vistos: set[str] = set()
    receitas = []
    for (href, titulo), classes in zip(leitor.links, leitor.classes, strict=True):
        if site.classe_do_link and site.classe_do_link not in classes:
            continue
        partes = urllib.parse.urlsplit(urllib.parse.urljoin(endereco_da_busca, href))
        url = urllib.parse.urlunsplit(
            (partes.scheme, partes.netloc, partes.path, "", "")
        )
        if url in vistos or not site.receitas.match(url):
            continue
        vistos.add(url)
        receitas.append((url, titulo))
    return receitas


class BuscaNosSites:
    """O buscador das decisões de 10/12 e 11/12/2026: a busca interna dos sites da lista.

    Faz uma consulta com todos os alimentos da lacuna e uma com cada alimento, para achar
    receitas que não usam todos. Cada página candidata leva os alimentos da lacuna citados no
    título ou no endereço; uma página que não cita nenhum fica de fora na escolha. Um site que
    falha não para os outros.
    """

    def __init__(
        self,
        sites: Sequence[SiteDeReceitas] | None = None,
        baixar: Callable[[str], str] | None = None,
        pausa_s: float = PAUSA_ENTRE_PEDIDOS_S,
        esperar: Callable[[float], None] = time.sleep,
    ) -> None:
        self._sites = list(sites) if sites is not None else carregar_sites()
        self._baixar = baixar or baixar_html
        self._pausa_s = pausa_s
        self._esperar = esperar
        self._pedidos = 0

    def _consultas(self, alimentos: Sequence[str]) -> list[tuple[str, ...]]:
        consultas = [tuple(alimentos)]
        if len(alimentos) > 1:
            consultas += [(a,) for a in alimentos]
        return consultas

    def _resultados(self, site: SiteDeReceitas, termos: Sequence[str]) -> list:
        endereco = site.endereco_da_busca(termos)
        if self._pedidos:
            self._esperar(self._pausa_s)
        self._pedidos += 1
        try:
            html = self._baixar(endereco)
        except FalhaNoDownload as erro:
            logger.warning(
                "Busca no site de receitas falhou",
                extra={
                    "evento": "retreino_busca_falhou",
                    "site": site.nome,
                    "motivo": str(erro),
                },
            )
            return []
        return links_de_receitas(html, site, endereco)[:RESULTADOS_POR_CONSULTA]

    def buscar(self, alimentos: Sequence[str]) -> list[PaginaCandidata]:
        procurados = [a.lower() for a in alimentos]
        vistas: set[str] = set()
        paginas = []
        for termos in self._consultas(procurados):
            por_site = [self._resultados(site, termos) for site in self._sites]
            # intercala os sites: no empate, a escolha alterna entre eles
            for posicao in range(max((len(r) for r in por_site), default=0)):
                for resultados in por_site:
                    if posicao >= len(resultados):
                        continue
                    url, titulo = resultados[posicao]
                    if url in vistas:
                        continue
                    vistas.add(url)
                    citados = alimentos_citados(f"{titulo} {url}", procurados)
                    paginas.append(PaginaCandidata(url, citados, titulo))
        return paginas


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
    Depois dos blocos vêm as receitas lidas das seções do texto (`receitas_do_texto`), no
    mesmo formato `Recipe`: a extração fica com a primeira completa, então o JSON-LD, quando
    existe, tem a preferência.
    """
    leitor = LeitorDeJsonLd()
    leitor.feed(html)
    blocos: list[object] = []
    for texto in leitor.blocos:
        try:
            blocos.append(json.loads(texto))
        except json.JSONDecodeError:
            continue
    blocos += receitas_do_texto(html)
    return blocos, leitor.licenca


# --- receitas escritas no texto do artigo --------------------------------------------

_TITULOS = {f"h{n}" for n in range(1, 7)}
_PARAGRAFOS = {"p", "li"}
_IGNORADOS = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form"}
_INGREDIENTES = re.compile(r"^ingredientes?\b")
_PREPARO = re.compile(r"^(modo de (preparo|fazer)|preparo|como (fazer|preparar))\b")
_FORA_DO_PASSO = re.compile(
    r"^(leia tamb[eé]m|veja tamb[eé]m|saiba mais|confira)\b", re.IGNORECASE
)


def _secao(texto: str) -> bool:
    minusculo = texto.lower().strip()
    return bool(_INGREDIENTES.match(minusculo) or _PREPARO.match(minusculo))


class LeitorDeSecoes(HTMLParser):
    """O texto da página em sequência: títulos (`h1`-`h6`), itens de lista e parágrafos, sem
    scripts, menus e rodapé."""

    def __init__(self) -> None:
        super().__init__()
        self.partes: list[tuple[str, str]] = []
        self._ignorando = 0
        self._aberta: str | None = None
        self._texto = ""

    def _fechar(self) -> None:
        if self._aberta and " ".join(self._texto.split()):
            self.partes.append((self._aberta, " ".join(self._texto.split())))
        self._aberta, self._texto = None, ""

    def handle_starttag(self, tag: str, atributos: list) -> None:
        if tag in _IGNORADOS:
            self._ignorando += 1
        elif not self._ignorando and (tag in _TITULOS or tag in _PARAGRAFOS):
            self._fechar()
            self._aberta = tag

    def handle_endtag(self, tag: str) -> None:
        if tag in _IGNORADOS:
            self._ignorando = max(0, self._ignorando - 1)
        elif tag == self._aberta:
            self._fechar()

    def handle_data(self, dados: str) -> None:
        if self._aberta and not self._ignorando:
            self._texto += dados


def _sem_prefixo(titulo: str) -> str:
    """Tira o prefixo: "Receita de suco de jiló" vira "Suco de jiló"."""
    limpo = re.sub(
        r"^\s*(\d+[.)-]\s*)?receita (de |do |da |dos |das )?",
        "",
        titulo,
        flags=re.IGNORECASE,
    )
    limpo = limpo.strip(" :-")
    return (limpo[:1].upper() + limpo[1:]) if limpo else titulo


def _bloco(partes: list[tuple[str, str]], inicio: int) -> tuple[list[str], int]:
    """Os itens logo depois de um título, até o próximo título: os itens de lista seguidos
    ou, sem lista, os parágrafos seguidos. Devolve os itens e onde parou."""
    n = inicio
    while (
        n < len(partes)
        and partes[n][0] == "p"
        and partes[n + 1 : n + 2]
        and (partes[n + 1][0] == "li")
    ):
        n += 1  # parágrafo de introdução antes da lista ("Para a massa:")
    if n >= len(partes) or partes[n][0] in _TITULOS:
        return [], n
    tipo = partes[n][0]
    itens = []
    while n < len(partes) and partes[n][0] == tipo:
        if not _FORA_DO_PASSO.match(partes[n][1]):
            itens.append(partes[n][1])
        n += 1
    return itens, n


def receitas_do_texto(html: str) -> list[dict]:
    """As receitas escritas no artigo, em seções com os títulos "Ingredientes" e "Modo de
    preparo", no formato `schema.org/Recipe`. O nome é o título anterior às duas seções.

    Serve aos sites que não publicam `Recipe` em JSON-LD. É uma leitura de títulos, sem o
    LLM; uma seção fora desse formato não vira receita.
    """
    leitor = LeitorDeSecoes()
    leitor.feed(html)
    # "Ingredientes:" e "Modo de preparo:" num parágrafo curto valem como título de seção
    partes = [
        ("h6", texto)
        if tipo == "p" and len(texto) <= 40 and _secao(texto)
        else (tipo, texto)
        for tipo, texto in leitor.partes
    ]
    receitas = []
    n = 0
    while n < len(partes):
        tipo, texto = partes[n]
        if tipo not in _TITULOS or not _INGREDIENTES.match(texto.lower()):
            n += 1
            continue
        titulo = next(
            (
                t
                for tp, t in reversed(partes[:n])
                if tp in _TITULOS
                and not _INGREDIENTES.match(t.lower())
                and not _PREPARO.match(t.lower())
            ),
            "",
        )
        ingredientes, n = _bloco(partes, n + 1)
        while n < len(partes) and partes[n][0] not in _TITULOS:
            n += 1  # observação entre os ingredientes e o modo de preparo
        if (
            n < len(partes)
            and partes[n][0] in _TITULOS
            and _PREPARO.match(partes[n][1].lower())
        ):
            passos, n = _bloco(partes, n + 1)
        else:
            passos = []
        receitas.append(
            {
                "@type": "Recipe",
                "name": _sem_prefixo(titulo),
                "recipeIngredient": ingredientes,
                "recipeInstructions": passos,
            }
        )
    return receitas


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
