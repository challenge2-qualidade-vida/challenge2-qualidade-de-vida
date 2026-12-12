"""Receita extraída de uma página da web para cobrir uma lacuna da base (spec 179).

A extração lê os dados no formato `schema.org/Recipe`: o JSON-LD que a página publica ou, nos
sites sem ele, as seções "Ingredientes" e "Modo de preparo" do texto, lidas pela infraestrutura.
O LLM nunca escreve a receita. Uma página sem esses dados, ou com a receita incompleta, é
descartada com o motivo. A licença declarada pela página é guardada como veio; sem ela, fica
"não declarada". Desde 11/12/2026 nenhuma pessoa confere a licença: a receita entra na base
candidata, e quem decide se ela fica é a avaliação e o canário (spec 179). A fonte vai sempre
junto (RN10).
"""

import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from urllib.parse import urlparse

LICENCA_NAO_DECLARADA = "não declarada"
# arquivos gravados antes de 11/12/2026, quando a licença era conferida por uma pessoa
LICENCA_ANTIGA_SEM_CONFERENCIA = "a conferir"
MAXIMO_DE_PASSOS = 40
MAXIMO_DE_INGREDIENTES = 60


class PaginaSemReceita(ValueError):
    """A página não tem uma receita estruturada completa; a mensagem é o motivo."""


@dataclass(frozen=True)
class ReceitaDaWeb:
    titulo: str
    ingredientes: tuple[str, ...]
    modo_de_preparo: tuple[str, ...]
    url: str
    site: str
    licenca: str = LICENCA_NAO_DECLARADA
    lacuna: tuple[str, ...] = ()
    extraida_em: str = ""
    autor: str | None = field(default=None, compare=False)

    @property
    def documento_id(self) -> str:
        return f"web:{slug(self.site)}:{slug(self.titulo)}"

    @property
    def arquivo(self) -> str:
        return f"{slug(self.site)}--{slug(self.titulo)}.json"

    @property
    def licenca_declarada(self) -> bool:
        """Se a página declarou uma licença. Só informa: não decide se a receita entra."""
        return bool(self.licenca.strip()) and self.licenca not in (
            LICENCA_NAO_DECLARADA,
            LICENCA_ANTIGA_SEM_CONFERENCIA,
        )

    def para_dict(self) -> dict:
        return {
            "documento_id": self.documento_id,
            "titulo": self.titulo,
            "ingredientes": list(self.ingredientes),
            "modo_de_preparo": list(self.modo_de_preparo),
            "fonte": {
                "titulo": self.titulo,
                "instituicao": self.site,
                "url": self.url,
                "licenca": self.licenca,
                "autor": self.autor,
            },
            "lacuna": list(self.lacuna),
            "extraida_em": self.extraida_em,
        }

    @classmethod
    def de_dict(cls, dados: dict) -> "ReceitaDaWeb":
        fonte = dados["fonte"]
        return cls(
            titulo=dados["titulo"],
            ingredientes=tuple(dados["ingredientes"]),
            modo_de_preparo=tuple(dados["modo_de_preparo"]),
            url=fonte["url"],
            site=fonte["instituicao"],
            licenca=(
                LICENCA_NAO_DECLARADA
                if fonte.get("licenca") in (None, "", LICENCA_ANTIGA_SEM_CONFERENCIA)
                else fonte["licenca"]
            ),
            lacuna=tuple(dados.get("lacuna", ())),
            extraida_em=dados.get("extraida_em", ""),
            autor=fonte.get("autor"),
        )


def slug(texto: str) -> str:
    """Minúsculas, sem acento, com hífens: o nome estável do arquivo da receita."""
    sem_acento = (
        unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    )
    return re.sub(r"[^a-z0-9]+", "-", sem_acento).strip("-")[:80] or "receita"


def _limpar(texto: object) -> str:
    """Texto sem tags HTML que algumas páginas deixam no JSON-LD e sem espaços repetidos."""
    sem_tags = re.sub(r"<[^>]+>", " ", str(texto or ""))
    # a tag vira espaço para não colar palavras; o espaço que sobra antes da pontuação sai
    return re.sub(r"\s+([.,;:!?])", r"\1", " ".join(sem_tags.split()))


def _tipos(objeto: dict) -> set[str]:
    tipo = objeto.get("@type")
    tipos = tipo if isinstance(tipo, list) else [tipo]
    return {str(t).split("/")[-1] for t in tipos if t}


def _objetos(bloco: object) -> Iterator[dict]:
    """Todos os objetos de um bloco JSON-LD: listas, `@graph` e objetos aninhados."""
    if isinstance(bloco, list):
        for item in bloco:
            yield from _objetos(item)
    elif isinstance(bloco, dict):
        yield bloco
        for chave in ("@graph", "mainEntity", "mainEntityOfPage"):
            if chave in bloco:
                yield from _objetos(bloco[chave])


def _passos(instrucoes: object) -> list[str]:
    """`recipeInstructions` pode ser texto, lista de textos, de HowToStep ou de HowToSection."""
    if isinstance(instrucoes, str):
        linhas = re.split(r"\n+|(?<=[.!?])\s+(?=\d+[.)]\s)", instrucoes)
        return [_limpar(linha) for linha in linhas if _limpar(linha)]
    passos: list[str] = []
    for item in instrucoes if isinstance(instrucoes, list) else [instrucoes]:
        if isinstance(item, str):
            passos.append(_limpar(item))
        elif isinstance(item, dict):
            if "itemListElement" in item:
                passos += _passos(item["itemListElement"])
            else:
                passos.append(_limpar(item.get("text") or item.get("name")))
    return [p for p in passos if p]


def _licenca(objeto: dict, licenca_da_pagina: str | None) -> str:
    licenca = objeto.get("license") or licenca_da_pagina
    if isinstance(licenca, dict):
        licenca = licenca.get("url") or licenca.get("name")
    return _limpar(licenca) or LICENCA_NAO_DECLARADA


def _autor(objeto: dict) -> str | None:
    autor = objeto.get("author")
    if isinstance(autor, list):
        autor = autor[0] if autor else None
    if isinstance(autor, dict):
        autor = autor.get("name")
    return _limpar(autor) or None


def receita_dos_dados_estruturados(
    blocos: Iterable[object],
    url: str,
    licenca_da_pagina: str | None = None,
    lacuna: Iterable[str] = (),
    extraida_em: str = "",
) -> ReceitaDaWeb:
    """A primeira `Recipe` completa dos blocos JSON-LD da página.

    Levanta `PaginaSemReceita` com o motivo quando não há `Recipe`, ou quando ela não tem
    nome, ingredientes ou modo de preparo.
    """
    receitas = [
        objeto
        for bloco in blocos
        for objeto in _objetos(bloco)
        if "Recipe" in _tipos(objeto)
    ]
    if not receitas:
        raise PaginaSemReceita("sem receita (schema.org/Recipe ou seções do texto)")
    motivo = "receita sem nome"
    for objeto in receitas:
        titulo = _limpar(objeto.get("name"))
        ingredientes = [
            _limpar(i) for i in objeto.get("recipeIngredient") or [] if _limpar(i)
        ][:MAXIMO_DE_INGREDIENTES]
        passos = _passos(objeto.get("recipeInstructions") or [])[:MAXIMO_DE_PASSOS]
        if not titulo:
            motivo = "receita sem nome"
        elif not ingredientes:
            motivo = "receita sem ingredientes"
        elif not passos:
            motivo = "receita sem modo de preparo"
        else:
            return ReceitaDaWeb(
                titulo=titulo,
                ingredientes=tuple(ingredientes),
                modo_de_preparo=tuple(passos),
                url=url,
                site=urlparse(url).hostname or url,
                licenca=_licenca(objeto, licenca_da_pagina),
                lacuna=tuple(lacuna),
                extraida_em=extraida_em,
                autor=_autor(objeto),
            )
    raise PaginaSemReceita(motivo)


@dataclass(frozen=True)
class PaginaCandidata:
    url: str
    alimentos: tuple[str, ...]
    titulo: str = ""


def escolher_candidatas(
    paginas: Sequence[PaginaCandidata], alimentos: Sequence[str], maximo: int = 3
) -> list[PaginaCandidata]:
    """As páginas que cobrem mais alimentos da lacuna, até `maximo` (empate: a ordem da lista).

    Uma página entra se usa pelo menos um alimento da lacuna. Contas do código (RN01).
    """
    procurados = {a.lower() for a in alimentos}
    pontuadas = [
        (len(procurados & set(p.alimentos)), n, p)
        for n, p in enumerate(paginas)
        if procurados & set(p.alimentos)
    ]
    pontuadas.sort(key=lambda t: (-t[0], t[1]))
    return [p for _, _, p in pontuadas[:maximo]]
