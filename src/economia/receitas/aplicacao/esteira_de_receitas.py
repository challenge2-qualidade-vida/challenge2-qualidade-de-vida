"""Esteira do retreino do Miau-ricio (spec 179): da lacuna à base nova no canário.

Etapas, cada uma chamada pela DAG `extracao_de_receitas` por meio do worker:

1. `buscar`: páginas candidatas para cada lacuna (até 3), da busca nos sites de receitas.
2. `extrair`: a receita estruturada de cada página, ou o motivo do descarte.
3. `gravar_na_base`: as receitas novas na pasta da base e a versão candidata no DVC, sem
   revisão humana (decisão de 11/12/2026). Quem decide se elas ficam é a avaliação e o canário.
4. `reindexar`: a base inteira numa coleção nova, com o hash dos arquivos no nome e um
   manifesto com as versões do DVC. A coleção da produção não muda.
5. `avaliar_e_promover`: a avaliação com aprovação contra a coleção nova; aprovada, ela vai
   para o alias do canário e a versão dos dados vai ao DagsHub; reprovada, a pasta volta à
   versão anterior e uma issue é aberta com o relatório.

O canário (`variante_da_pessoa` e `decidir_canario`) manda uma fração fixa das pessoas para a
coleção do canário e compara as duas variantes. A promoção para a produção é sempre manual,
e é ela que abre o PR do ponteiro do DVC (`abrir_pr_do_ponteiro`).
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


# --- 3. gravar_na_base ---------------------------------------------------------------


class VersionamentoDasReceitas(Protocol):
    """As versões da pasta das receitas da web no DVC (decisão de 11/12/2026)."""

    def ponteiro(self) -> str | None:
        """O texto do ponteiro `.dvc` da versão atual da pasta, se existe."""
        ...

    def registrar(self) -> str:
        """Registra a pasta como uma versão nova (`dvc add`, só no cache local) e devolve o
        texto do ponteiro."""
        ...

    def voltar_para(self, ponteiro: str | None) -> None:
        """Deixa a pasta como na versão desse ponteiro; sem ponteiro, sem receitas da web."""
        ...

    def enviar(self) -> None:
        """Envia a versão atual ao remoto (`dvc push`)."""
        ...

    def puxar_base(self) -> dict[str, str | None]:
        """Traz do remoto a base fixa (`data/raw`) e, se a pasta não está no servidor, as
        receitas da web do ponteiro; devolve o md5 de cada uma."""
        ...


@dataclass(frozen=True)
class Gravacao:
    novas: tuple[str, ...]
    ponteiro: str | None


def gravar_na_base(
    receitas: Sequence[dict], pasta, versionamento: VersionamentoDasReceitas
) -> Gravacao:
    """Grava cada receita nova em um JSON na pasta da base e registra a versão no DVC.

    Sem revisão humana (decisão de 11/12/2026): a receita entra na base candidata, e a
    avaliação e o canário decidem se ela fica. Uma receita que já está na pasta (mesmo arquivo)
    não é gravada de novo; sem receita nova, a versão não muda e nada é registrado.
    """
    from pathlib import Path

    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    novas = []
    for dados in receitas:
        receita = ReceitaDaWeb.de_dict(dados)
        arquivo = pasta / receita.arquivo
        if arquivo.exists():
            continue
        arquivo.write_text(
            json.dumps(receita.para_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        novas.append(receita.arquivo)
    if not novas:
        return Gravacao((), versionamento.ponteiro())
    return Gravacao(tuple(novas), versionamento.registrar())


def md5_do_ponteiro(ponteiro: str | None) -> str | None:
    """O md5 da versão num ponteiro `.dvc` (a linha `- md5: <hash>.dir`)."""
    if not ponteiro:
        return None
    for linha in ponteiro.splitlines():
        chave, _, valor = linha.strip().lstrip("- ").partition(":")
        if chave.strip() == "md5" and valor.strip():
            return valor.strip().removesuffix(".dir")
    return None


def manifesto_da_colecao(
    colecao: str,
    hash_da_base: str,
    ponteiro_das_receitas: str | None,
    md5_da_base_fixa: str | None,
    criada_em: str,
    arquivos_das_receitas: Sequence[str] = (),
) -> dict:
    """O que formou a coleção: o hash da base, as versões do DVC e o ponteiro das receitas
    da web, para voltar a pasta a essa versão e para o PR do ponteiro (C2 e C4)."""
    return {
        "colecao": colecao,
        "hash_da_base": hash_da_base,
        "receitas_web": {
            "md5": md5_do_ponteiro(ponteiro_das_receitas),
            "ponteiro": ponteiro_das_receitas,
            "arquivos": sorted(arquivos_das_receitas),
        },
        "base_fixa": {"md5": md5_da_base_fixa},
        "criada_em": criada_em,
    }


# --- PR do ponteiro (no promover-colecao) ---------------------------------------------


class RepositorioDoGit(Protocol):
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


ARQUIVO_DO_PONTEIRO = f"{PASTA_DAS_RECEITAS}.dvc"


def abrir_pr_do_ponteiro(
    manifesto: dict,
    repositorio: RepositorioDoGit,
    issue_de_origem: int = 179,
) -> str | None:
    """Abre o PR para a `develop` só com o ponteiro das receitas da web da coleção promovida.

    Ninguém confere as receitas nesse PR: ele registra no Git a versão dos dados que foi para a
    produção, para recriar a base com `dvc pull`. Sem receitas da web, não há o que registrar.
    """
    ponteiro = manifesto["receitas_web"]["ponteiro"]
    md5 = manifesto["receitas_web"]["md5"]
    if not ponteiro or not md5:
        return None
    colecao = manifesto["colecao"]
    arquivos = manifesto["receitas_web"].get("arquivos") or []
    lista = "\n".join(f"- `{nome}`" for nome in arquivos) or "- (nenhuma)"
    issue = repositorio.abrir_issue(
        f"Registrar a versão {md5[:10]} das receitas da web, promovida à produção",
        f"A coleção `{colecao}` foi promovida à produção pelo `promover-colecao` (spec 179). "
        "O PR ligado a esta issue leva ao Git o ponteiro do DVC das receitas da web dessa "
        f"coleção.\n\nRefs #{issue_de_origem}",
        ["llmops", "dados"],
    )
    descricao = f"versão {md5[:10]} das receitas da web promovida à produção"
    corpo = (
        f"Closes #{issue}\nRefs #{issue_de_origem}\n\n"
        "## O que muda\n\n"
        f"Atualiza `{ARQUIVO_DO_PONTEIRO}` para a versão `{md5}` (DVC, remoto no DagsHub), "
        f"a das receitas da web da coleção `{colecao}`, promovida à produção.\n\n"
        "As receitas não são conferidas aqui (decisão de 11/12/2026): elas passaram na "
        "avaliação com aprovação e no canário. Este PR só registra a versão dos dados.\n\n"
        f"Receitas da web nesta versão:\n{lista}\n\n"
        f"Hash da base: `{manifesto['hash_da_base']}`.\n\n"
        "## Spec\n\nspecs/179-dag-extracao-receitas/"
    )
    return repositorio.abrir_pr(
        f"chore/{issue}-dados-receitas-web-{md5[:10]}",
        {ARQUIVO_DO_PONTEIRO: ponteiro},
        f"chore(dados): {descricao}",
        f"chore(dados): {descricao}",
        corpo,
        ["llmops", "dados"],
    )


# --- 4. reindexar ---------------------------------------------------------------------


def nome_da_colecao(hash_da_base: str) -> str:
    """`base_conhecimento_e5_<hash curto>`: a mesma base dá a mesma coleção."""
    return f"{PREFIXO_DA_COLECAO}{hash_da_base[:12]}"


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
