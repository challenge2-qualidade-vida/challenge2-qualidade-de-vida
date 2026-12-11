"""Esteira do retreino do Miau-ricio (spec 179): da lacuna à base nova no canário.

Etapas, cada uma chamada pela DAG `extracao_de_receitas` por meio do worker:

1. `buscar`: páginas candidatas para cada lacuna (até 3), da busca nos sites de receitas.
2. `extrair`: a receita estruturada de cada página, ou o motivo do descarte.
3. `abrir_revisao`: um PR para a `develop` com as receitas, para uma pessoa conferir a
   licença e a receita (RN10). A receita só entra na base depois do merge.
4. `reindexar`: a base inteira numa coleção nova, com o hash dos arquivos no nome. A coleção
   da produção não muda.
5. `avaliar_e_promover`: a avaliação com aprovação contra a coleção nova; aprovada, ela vai
   para o alias do canário; reprovada, uma issue é aberta com o relatório.

O canário (`variante_da_pessoa` e `decidir_canario`) manda uma fração fixa das pessoas para a
coleção do canário e compara as duas variantes. A promoção para a produção é sempre manual.
Tudo aqui é determinístico (RN01); a rede, o GitHub, o Qdrant e o LLM entram por portas.
"""

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from economia.receitas.dominio.receita_da_web import (
    PaginaCandidata,
    PaginaSemReceita,
    ReceitaDaWeb,
    escolher_candidatas,
    receita_dos_dados_estruturados,
)

MAXIMO_DE_CANDIDATAS = 3
PASTA_DAS_RECEITAS = "data/base-conhecimento/receitas-web"
PREFIXO_DA_COLECAO = "base_conhecimento_e5_"

# --- 1. buscar ------------------------------------------------------------------------


class BuscadorDePaginas(Protocol):
    def buscar(self, alimentos: Sequence[str]) -> Sequence[PaginaCandidata]:
        """Páginas de receitas com esses alimentos. Só os nomes dos alimentos saem daqui
        (RN30): nada da pergunta, da pessoa ou da conversa."""
        ...


class PedidoInvalido(ValueError):
    """O `conf` da execução não é um pedido de extração válido."""


def lacunas_do_pedido(conf: dict) -> list[list[str]]:
    """Os alimentos de cada lacuna do pedido, em minúsculas e sem repetir."""
    if conf.get("modo", "extrair") != "extrair":
        raise PedidoInvalido("Só o modo 'extrair' busca receitas.")
    lacunas = []
    for lacuna in conf.get("lacunas") or []:
        alimentos = sorted(
            {str(a).strip().lower() for a in lacuna.get("alimentos", [])}
        )
        if alimentos:
            lacunas.append(alimentos)
    if not lacunas:
        raise PedidoInvalido(
            "O pedido no modo 'extrair' não tem lacunas com alimentos."
        )
    return lacunas


def buscar(conf: dict, buscador: BuscadorDePaginas) -> list[dict]:
    """Até 3 candidatas por lacuna, as que cobrem mais alimentos, sem repetir páginas."""
    vistas: set[str] = set()
    candidatas = []
    for alimentos in lacunas_do_pedido(conf):
        encontradas = buscador.buscar(alimentos)
        for pagina in escolher_candidatas(encontradas, alimentos, MAXIMO_DE_CANDIDATAS):
            if pagina.url in vistas:
                continue
            vistas.add(pagina.url)
            candidatas.append({"url": pagina.url, "lacuna": alimentos})
    return candidatas


# --- 2. extrair -----------------------------------------------------------------------


class LeitorDePaginas(Protocol):
    def ler(self, url: str) -> tuple[list[object], str | None]:
        """Os blocos JSON-LD da página e a licença do `<link rel=license>`."""
        ...


@dataclass
class ResultadoDaExtracao:
    receitas: list[dict] = field(default_factory=list)
    descartes: list[dict] = field(default_factory=list)


def extrair(
    candidatas: Iterable[dict], leitor: LeitorDePaginas, hoje: str
) -> ResultadoDaExtracao:
    """A receita de cada candidata. Uma página que falha não para as outras."""
    resultado = ResultadoDaExtracao()
    titulos: set[str] = set()
    for candidata in candidatas:
        url = candidata["url"]
        try:
            blocos, licenca = leitor.ler(url)
            receita = receita_dos_dados_estruturados(
                blocos, url, licenca, candidata.get("lacuna", ()), hoje
            )
        except PaginaSemReceita as erro:
            resultado.descartes.append({"url": url, "motivo": str(erro)})
            continue
        except Exception as erro:  # noqa: BLE001 - rede ou HTML quebrado: descarta a página
            resultado.descartes.append(
                {"url": url, "motivo": f"falha: {type(erro).__name__}"}
            )
            continue
        if receita.arquivo in titulos:
            resultado.descartes.append({"url": url, "motivo": "receita repetida"})
            continue
        titulos.add(receita.arquivo)
        resultado.receitas.append(receita.para_dict())
    return resultado


# --- 3. abrir_revisao -----------------------------------------------------------------


class RepositorioDeRevisao(Protocol):
    def pr_aberto(self, final_do_ramo: str) -> str | None:
        """O link de um PR aberto cujo ramo termina assim, se existe."""
        ...

    def abrir_issue(self, titulo: str, corpo: str, rotulos: Sequence[str]) -> int: ...

    def abrir_pr(
        self,
        ramo: str,
        arquivos: dict[str, str],
        mensagem: str,
        titulo: str,
        corpo: str,
        rotulos: Sequence[str],
    ) -> str: ...


@dataclass(frozen=True)
class Revisao:
    aberta: bool
    motivo: str
    link: str | None = None


def resumo_das_lacunas(receitas: Sequence[dict]) -> str:
    """O hash curto dos grupos de alimentos: o mesmo pedido dá o mesmo ramo (idempotência)."""
    grupos = sorted({",".join(sorted(r.get("lacuna", []))) for r in receitas})
    return hashlib.sha256("|".join(grupos).encode()).hexdigest()[:10]


def ramo_da_revisao(issue: int, receitas: Sequence[dict]) -> str:
    """No padrão das branches do projeto (`tipo/N-descricao`), ligado à issue da revisão."""
    return f"feat/{issue}-receitas-web-{resumo_das_lacunas(receitas)}"


def arquivos_da_revisao(receitas: Sequence[dict]) -> dict[str, str]:
    """Um JSON por receita em `receitas-web/`, com a licença como veio ("a conferir")."""
    return {
        f"{PASTA_DAS_RECEITAS}/{ReceitaDaWeb.de_dict(r).arquivo}": json.dumps(
            r, ensure_ascii=False, indent=2
        )
        + "\n"
        for r in receitas
    }


def _linhas_das_receitas(receitas: Sequence[dict]) -> str:
    return "\n".join(
        f"- [ ] [{r['titulo']}]({r['fonte']['url']}) ({r['fonte']['instituicao']}), "
        f"lacuna: {', '.join(r.get('lacuna', []))}; licença: {r['fonte']['licenca']}"
        for r in receitas
    )


def abrir_revisao(
    receitas: Sequence[dict],
    descartes: Sequence[dict],
    repositorio: RepositorioDeRevisao,
    issue_de_origem: int = 179,
) -> Revisao:
    """Abre a issue e o PR de revisão; um pedido repetido não abre um segundo PR."""
    if not receitas:
        return Revisao(False, "sem receitas extraídas")
    # o ramo termina no hash das lacunas: procura um PR aberto antes de abrir a issue
    aberto = repositorio.pr_aberto(f"-receitas-web-{resumo_das_lacunas(receitas)}")
    if aberto:
        return Revisao(False, "já existe um PR aberto para essas lacunas", aberto)
    lista = _linhas_das_receitas(receitas)
    descartadas = (
        "\n".join(f"- {d['url']}: {d['motivo']}" for d in descartes) or "nenhuma"
    )
    issue = repositorio.abrir_issue(
        f"Revisar receitas da web para as lacunas {resumo_das_lacunas(receitas)}",
        "A DAG `extracao_de_receitas` (spec 179) extraiu receitas para lacunas da base. "
        f"Confira a licença e a receita no PR ligado a esta issue.\n\nRefs #{issue_de_origem}"
        f"\n\n{lista}",
        ["llmops", "dados"],
    )
    ramo = ramo_da_revisao(issue, receitas)
    corpo = (
        f"Closes #{issue}\nRefs #{issue_de_origem}\n\n"
        "## O que muda\n\nReceitas extraídas da web pela DAG `extracao_de_receitas` "
        "(schema.org/Recipe), uma por arquivo em "
        f"`{PASTA_DAS_RECEITAS}/`.\n\n{lista}\n\nDescartadas:\n{descartadas}\n\n"
        "## Como revisar (RN10)\n\nPara cada receita: abra o link, confira a receita e a "
        'licença do site. Se pode entrar, troque `"licenca": "a conferir"` pela licença '
        'conferida. Se não pode, apague o arquivo. Receita com a licença "a conferir" '
        "não é indexada. Depois do merge, a DAG reindexa a base numa coleção nova, avalia e "
        "leva ao canário.\n\n## Spec\n\nspecs/179-dag-extracao-receitas/"
    )
    link = repositorio.abrir_pr(
        ramo,
        arquivos_da_revisao(receitas),
        f"feat(receitas): receitas da web para as lacunas {resumo_das_lacunas(receitas)}",
        f"feat(receitas): receitas da web para as lacunas {resumo_das_lacunas(receitas)}",
        corpo,
        ["llmops", "dados"],
    )
    return Revisao(True, "pr aberto", link)


# --- 4. reindexar ---------------------------------------------------------------------


def nome_da_colecao(hash_da_base: str) -> str:
    """`base_conhecimento_e5_<hash curto>`: a mesma base dá a mesma coleção."""
    return f"{PREFIXO_DA_COLECAO}{hash_da_base[:12]}"


def receitas_que_entram(receitas: Iterable[ReceitaDaWeb]) -> list[ReceitaDaWeb]:
    """Só as receitas com a licença conferida por uma pessoa entram na base (RN10)."""
    return [r for r in receitas if r.licenca_conferida]


# --- 5. avaliar e promover ------------------------------------------------------------


class Aliases(Protocol):
    def apontar(self, alias: str, colecao: str) -> None: ...

    def remover(self, alias: str) -> None: ...

    def colecao_do_alias(self, alias: str) -> str | None: ...


@dataclass(frozen=True)
class DecisaoDaPromocao:
    acao: str  # "canario", "barrar" ou "nada"
    motivo: str


def decidir_promocao(
    colecao: str, aprovado: bool, canario_atual: str | None, producao_atual: str | None
) -> DecisaoDaPromocao:
    """Aprovada vai ao canário; reprovada é barrada; a mesma coleção não muda nada."""
    if colecao in (canario_atual, producao_atual):
        return DecisaoDaPromocao("nada", "a coleção já está em uso")
    if aprovado:
        return DecisaoDaPromocao("canario", "aprovada na avaliação")
    return DecisaoDaPromocao("barrar", "reprovada na avaliação")


# --- canário --------------------------------------------------------------------------

PRODUCAO = "producao"
CANARIO = "canario"


def variante_da_pessoa(identificador: str | None, fracao: float) -> str:
    """A mesma pessoa cai sempre na mesma variante; sem identificador, na produção."""
    if not identificador or fracao <= 0:
        return PRODUCAO
    numero = int(
        hashlib.sha256(f"canario:{identificador}".encode()).hexdigest()[:8], 16
    )
    return CANARIO if numero % 1000 < round(fracao * 1000) else PRODUCAO


@dataclass(frozen=True)
class SinaisDaVariante:
    perguntas: int
    encontrou: float | None
    fidelidade: float | None = None


@dataclass(frozen=True)
class LimitesDoCanario:
    minimo_de_perguntas: int = 30
    queda_maxima_do_encontrou: float = 0.05
    queda_maxima_da_fidelidade: float = 0.1


@dataclass(frozen=True)
class DecisaoDoCanario:
    acao: str  # "aguardar", "voltar" ou "manter"
    motivo: str


def _caiu(canario: float | None, producao: float | None, limite: float) -> bool:
    return canario is not None and producao is not None and canario < producao - limite


def decidir_canario(
    producao: SinaisDaVariante,
    canario: SinaisDaVariante,
    limites: LimitesDoCanario = LimitesDoCanario(),
) -> DecisaoDoCanario:
    """Volta o canário quando ele fica pior que a produção além do limite. Com poucas
    perguntas, espera. Igual ou melhor, mantém: promover à produção é manual."""
    if canario.perguntas < limites.minimo_de_perguntas:
        return DecisaoDoCanario(
            "aguardar",
            f"só {canario.perguntas} perguntas no canário "
            f"(mínimo {limites.minimo_de_perguntas})",
        )
    if _caiu(canario.encontrou, producao.encontrou, limites.queda_maxima_do_encontrou):
        return DecisaoDoCanario(
            "voltar",
            f"taxa de encontrou {canario.encontrou:.2f} contra {producao.encontrou:.2f} "
            "na produção",
        )
    if _caiu(
        canario.fidelidade, producao.fidelidade, limites.queda_maxima_da_fidelidade
    ):
        return DecisaoDoCanario(
            "voltar",
            f"fidelidade {canario.fidelidade:.2f} contra {producao.fidelidade:.2f} "
            "na produção",
        )
    return DecisaoDoCanario("manter", "canário igual ou melhor que a produção")


def sinais_por_variante(
    traces: Iterable[tuple[str, str]],
    notas: dict[str, dict[str, float]],
) -> dict[str, SinaisDaVariante]:
    """Junta os traces (trace_id, variante) às notas (`encontrou`, `fidelidade`) de cada um."""
    por_variante: dict[str, list[str]] = {PRODUCAO: [], CANARIO: []}
    for trace_id, variante in traces:
        por_variante.setdefault(variante, []).append(trace_id)

    def media(ids: list[str], nome: str) -> float | None:
        valores = [notas[t][nome] for t in ids if nome in notas.get(t, {})]
        return sum(valores) / len(valores) if valores else None

    return {
        variante: SinaisDaVariante(
            len(ids), media(ids, "encontrou"), media(ids, "fidelidade")
        )
        for variante, ids in por_variante.items()
    }
