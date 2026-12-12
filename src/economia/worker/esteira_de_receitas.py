"""Etapas da esteira do retreino do Miau-ricio, executadas pelo `worker-retreino` (spec 179).

O Airflow só orquestra: cada tarefa das DAGs põe uma destas funções na fila `retreino` do RQ
e espera o resultado (decisão de 10/12/2026: as etapas rodam num worker próprio no k3s, com o
Qdrant da produção, o Ollama, o e5 e a pasta de dados do servidor em `/app/data`). Cada função
devolve um dicionário pequeno, que vira o XCom da tarefa.

Desde 11/12/2026 não há revisão humana: as receitas extraídas vão para a pasta da base, a
versão fica no DVC, e a avaliação e o canário decidem se ela fica. Cada coleção ganha um
manifesto em `data/manifestos/` com as versões do DVC que a formaram.
"""

import json
import logging
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path

from economia.compartilhado.configuracao import obter_configuracao

logger = logging.getLogger(__name__)

PERGUNTAS_DA_APROVACAO = Path("data/avaliacao/perguntas_rag_v3.json")
PASTA_DOS_MANIFESTOS = Path("data/manifestos")
OBSERVACAO_DA_PERGUNTA = "miau-ricio.pergunta"
PREFIXO_DA_VARIANTE = "variante:"


def _hoje() -> str:
    return datetime.now(UTC).date().isoformat()


@cache
def _cliente_qdrant():
    from qdrant_client import QdrantClient

    return QdrantClient(url=obter_configuracao().qdrant_url, timeout=60)


def _aliases():
    from economia.receitas.infraestrutura.aliases_qdrant import AliasesDoQdrant

    return AliasesDoQdrant(_cliente_qdrant())


def _revisao():
    from economia.receitas.infraestrutura.revisao_github import RevisaoNoGitHub

    configuracao = obter_configuracao()
    return RevisaoNoGitHub(
        configuracao.github_token_retreino or "", configuracao.github_repositorio
    )


@cache
def _versionamento():
    from economia.receitas.infraestrutura.versionamento_dvc import VersionamentoNoDvc

    configuracao = obter_configuracao()
    return VersionamentoNoDvc(
        remoto_url=configuracao.dvc_remoto_url,
        usuario=configuracao.dvc_usuario,
        token=configuracao.dvc_token,
    )


def _pasta_das_receitas() -> Path:
    from economia.receitas.infraestrutura.carregadores import PASTA_DAS_RECEITAS_DA_WEB

    return PASTA_DAS_RECEITAS_DA_WEB


def _manifesto(colecao: str | None) -> dict | None:
    if not colecao:
        return None
    arquivo = PASTA_DOS_MANIFESTOS / f"{colecao}.json"
    if not arquivo.is_file():
        return None
    return json.loads(arquivo.read_text(encoding="utf-8"))


def _gravar_manifesto(manifesto: dict) -> None:
    PASTA_DOS_MANIFESTOS.mkdir(parents=True, exist_ok=True)
    arquivo = PASTA_DOS_MANIFESTOS / f"{manifesto['colecao']}.json"
    arquivo.write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _ponteiro_da_colecao(colecao: str | None) -> str | None:
    """O ponteiro das receitas da web da coleção; sem manifesto, a coleção não tinha
    receitas da web (as coleções de antes da esteira)."""
    manifesto = _manifesto(colecao)
    return manifesto["receitas_web"]["ponteiro"] if manifesto else None


def _evento(mensagem: str, evento: str, **campos) -> None:
    logger.info(mensagem, extra={"evento": evento, **campos})


# --- modo extrair -------------------------------------------------------------------


def etapa_buscar(conf: dict) -> dict:
    from economia.receitas.aplicacao.esteira_de_receitas import buscar
    from economia.receitas.infraestrutura.paginas_da_web import BuscaNosSites

    candidatas = buscar(conf, BuscaNosSites())
    _evento("Páginas candidatas", "retreino_busca", candidatas=len(candidatas))
    return {"candidatas": candidatas}


class _LeitorDaWeb:
    def ler(self, url: str):
        from economia.receitas.infraestrutura.paginas_da_web import (
            baixar_html,
            dados_estruturados,
        )

        return dados_estruturados(baixar_html(url))


def etapa_extrair(candidatas: list[dict]) -> dict:
    from economia.receitas.aplicacao.esteira_de_receitas import extrair

    resultado = extrair(candidatas, _LeitorDaWeb(), _hoje())
    _evento(
        "Receitas extraídas",
        "retreino_extracao",
        receitas=len(resultado.receitas),
        descartes=len(resultado.descartes),
    )
    return {"receitas": resultado.receitas, "descartes": resultado.descartes}


def etapa_gravar_na_base(receitas: list[dict]) -> dict:
    """As receitas extraídas entram na pasta da base, sem revisão humana, e a versão
    candidata fica no cache do DVC do servidor (decisão de 11/12/2026)."""
    from economia.receitas.aplicacao.esteira_de_receitas import (
        gravar_na_base,
        md5_do_ponteiro,
    )

    gravacao = gravar_na_base(receitas, _pasta_das_receitas(), _versionamento())
    md5 = md5_do_ponteiro(gravacao.ponteiro)
    _evento(
        "Receitas gravadas na base",
        "retreino_gravacao",
        novas=len(gravacao.novas),
        md5=md5,
    )
    return {"novas": list(gravacao.novas), "md5": md5}


# --- modo indexar -------------------------------------------------------------------


def arquivos_da_base() -> list[Path]:
    """Os arquivos que formam a base de receitas e orientação indexada."""
    from economia.receitas.cli import (
        ARQUIVO_AFRODITE,
        ARQUIVO_RECIPENLG,
        PASTA_DE_ORIENTACAO,
    )
    from economia.receitas.infraestrutura.carregadores import PASTA_DAS_RECEITAS_DA_WEB

    arquivos = [a for a in (ARQUIVO_AFRODITE, ARQUIVO_RECIPENLG) if a.is_file()]
    arquivos += sorted(PASTA_DE_ORIENTACAO.glob("*.pdf"))
    arquivos += sorted(PASTA_DAS_RECEITAS_DA_WEB.glob("*.json"))
    return arquivos


def colecao_da_base() -> dict:
    from economia.receitas.aplicacao.esteira_de_receitas import nome_da_colecao
    from economia.receitas.infraestrutura.carregadores import hash_da_base

    arquivos = arquivos_da_base()
    if not arquivos:
        raise RuntimeError("Sem os arquivos da base em /app/data (ver runbook).")
    resumo = hash_da_base(arquivos)
    return {"hash": resumo, "colecao": nome_da_colecao(resumo)}


def etapa_verificar_base() -> dict:
    """Se a base mudou desde a última coleção (nova, do canário ou da produção), pede a
    reindexação. Chamada de hora em hora pela DAG `base_de_receitas`."""
    configuracao = obter_configuracao()
    base = colecao_da_base()
    aliases = _aliases()
    em_uso = {
        aliases.colecao_do_alias(configuracao.alias_do_canario),
        aliases.colecao_do_alias(configuracao.alias_da_producao),
    }
    ja_existe = _cliente_qdrant().collection_exists(base["colecao"])
    return {**base, "indexar": base["colecao"] not in em_uso and not ja_existe}


def _manifesto_da_base(base: dict, versoes: dict) -> dict:
    from economia.receitas.aplicacao.esteira_de_receitas import manifesto_da_colecao

    manifesto = _manifesto(base["colecao"]) or manifesto_da_colecao(
        base["colecao"],
        base["hash"],
        _versionamento().ponteiro(),
        versoes.get("base_fixa"),
        _hoje(),
        [p.name for p in _pasta_das_receitas().glob("*.json")],
    )
    _gravar_manifesto(manifesto)
    return manifesto


def etapa_reindexar(quantidade_recipenlg: int = 3000) -> dict:
    """Indexa a base inteira numa coleção nova; a coleção da produção não muda. Antes, traz a
    base fixa do DVC; depois, grava o manifesto com as versões que formaram a coleção."""
    from economia.receitas.aplicacao.indexar_base import indexar
    from economia.receitas.cli import carregar_trechos, criar_gerador, criar_repositorio

    versoes = _versionamento().puxar_base()
    base = colecao_da_base()
    configuracao = obter_configuracao().model_copy(
        update={"colecao_de_receitas": base["colecao"]}
    )
    if _cliente_qdrant().collection_exists(base["colecao"]):
        _evento("Coleção já indexada", "retreino_reindexacao", colecao=base["colecao"])
        manifesto = _manifesto_da_base(base, versoes)
        return {**base, "nova": False, "manifesto": manifesto}
    trechos, descartadas = carregar_trechos(quantidade_recipenlg, None)
    try:
        resultado = indexar(
            trechos,
            criar_gerador(configuracao),
            criar_repositorio(configuracao),
            receitas_descartadas=descartadas,
        )
    except BaseException:
        # uma coleção pela metade não pode ficar: com ela, a mesma base nunca mais seria
        # reindexada (a coleção leva o hash da base)
        _cliente_qdrant().delete_collection(base["colecao"])
        raise
    manifesto = _manifesto_da_base(base, versoes)
    _evento(
        "Base reindexada",
        "retreino_reindexacao",
        colecao=base["colecao"],
        trechos=resultado.trechos,
        md5_receitas_web=manifesto["receitas_web"]["md5"],
    )
    return {**base, "nova": True, "trechos": resultado.trechos, "manifesto": manifesto}


def _avaliar(colecao: str) -> tuple[bool, str]:
    """A avaliação com aprovação das receitas contra a coleção, como no CI (#115)."""
    pasta = Path(tempfile.mkdtemp(prefix="avaliacao-retreino-"))
    ambiente = os.environ | {
        "COLECAO_DE_RECEITAS": colecao,
        "LANGFUSE_AMBIENTE": "avaliacao",
    }
    subprocess.run(
        [
            sys.executable,
            "-m",
            "economia.receitas.cli",
            "avaliar-respostas",
            "--modo",
            "rag",
            "--perguntas",
            str(PERGUNTAS_DA_APROVACAO),
            "--sufixo-run",
            f"retreino-{colecao}",
            "--saida",
            str(pasta / "receitas.json"),
        ],
        check=True,
        env=ambiente,
    )
    aprovacao = subprocess.run(
        [
            sys.executable,
            "-m",
            "economia.compartilhado.aprovacao_da_avaliacao",
            "receitas",
            str(pasta / "receitas.json"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return aprovacao.returncode == 0, aprovacao.stdout


def etapa_avaliar_e_promover(colecao: str) -> dict:
    """Aprovada, a coleção vai ao alias do canário e a versão das receitas da web ao DagsHub;
    reprovada, a pasta volta à versão em uso (canário ou produção) e uma issue é aberta."""
    from economia.receitas.aplicacao.esteira_de_receitas import decidir_promocao

    configuracao = obter_configuracao()
    aliases = _aliases()
    aprovado, relatorio = _avaliar(colecao)
    decisao = decidir_promocao(
        colecao,
        aprovado,
        aliases.colecao_do_alias(configuracao.alias_do_canario),
        aliases.colecao_do_alias(configuracao.alias_da_producao),
    )
    link = None
    canario_atual = aliases.colecao_do_alias(configuracao.alias_do_canario)
    producao_atual = aliases.colecao_do_alias(configuracao.alias_da_producao)
    if decisao.acao == "canario":
        aliases.apontar(configuracao.alias_do_canario, colecao)
        if _ponteiro_da_colecao(colecao):
            _versionamento().enviar()
    elif decisao.acao == "barrar":
        # as receitas que reprovaram saem da pasta: ela volta à versão que está em uso
        _versionamento().voltar_para(
            _ponteiro_da_colecao(canario_atual or producao_atual)
        )
        numero = _revisao().abrir_issue(
            f"Retreino: a coleção {colecao} reprovou na avaliação",
            "A DAG `extracao_de_receitas` reindexou a base numa coleção nova, que reprovou "
            "na avaliação com aprovação e não foi promovida ao canário (spec 179).\n\n"
            f"{relatorio}\n\nRefs #179",
            ["llmops"],
        )
        link = f"#{numero}"
    _evento(
        "Promoção da coleção",
        "retreino_promocao",
        colecao=colecao,
        acao=decisao.acao,
        aprovado=aprovado,
    )
    return {"acao": decisao.acao, "motivo": decisao.motivo, "issue": link}


# --- canário ------------------------------------------------------------------------


def _sinais_no_langfuse(dias: int):
    from economia.compartilhado.infraestrutura.notas_langfuse import (
        _paginas,
        _trace_da_nota,
    )
    from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
        criar_cliente,
    )
    from economia.receitas.aplicacao.esteira_de_receitas import (
        PRODUCAO,
        sinais_por_variante,
    )

    langfuse = criar_cliente(obter_configuracao())
    if langfuse is None:
        raise RuntimeError("Sem as chaves do Langfuse no worker-retreino.")
    desde = datetime.now(UTC) - timedelta(days=dias)
    traces = []
    for observacao in _paginas(
        langfuse.api.observations.get_many,
        name=OBSERVACAO_DA_PERGUNTA,
        environment="producao",
        from_start_time=desde,
        fields="core,trace_context",
    ):
        tags = getattr(observacao, "tags", None) or []
        variante = next(
            (
                t[len(PREFIXO_DA_VARIANTE) :]
                for t in tags
                if t.startswith(PREFIXO_DA_VARIANTE)
            ),
            PRODUCAO,
        )
        traces.append((observacao.trace_id, variante))
    notas: dict[str, dict[str, float]] = {}
    for nome in ("encontrou", "fidelidade"):
        for nota in _paginas(
            langfuse.api.scores.get_many,
            name=nome,
            from_timestamp=desde,
            fields="core,subject",
        ):
            trace_id = _trace_da_nota(nota)
            if trace_id and nota.value is not None:
                notas.setdefault(trace_id, {})[nome] = float(nota.value)
    return sinais_por_variante(traces, notas)


def etapa_conferir_canario(dias: int = 7) -> dict:
    """Compara o canário com a produção; pior além do limite, o alias do canário sai."""
    from economia.receitas.aplicacao.esteira_de_receitas import (
        CANARIO,
        PRODUCAO,
        decidir_canario,
    )

    configuracao = obter_configuracao()
    aliases = _aliases()
    colecao = aliases.colecao_do_alias(configuracao.alias_do_canario)
    if colecao is None:
        return {"acao": "nada", "motivo": "sem coleção no canário"}
    sinais = _sinais_no_langfuse(dias)
    decisao = decidir_canario(sinais[PRODUCAO], sinais[CANARIO])
    if decisao.acao == "voltar":
        aliases.remover(configuracao.alias_do_canario)
        # as receitas do canário pioraram as respostas: a pasta volta à versão da produção,
        # para elas não entrarem de novo na próxima reindexação
        _versionamento().voltar_para(
            _ponteiro_da_colecao(
                aliases.colecao_do_alias(configuracao.alias_da_producao)
            )
        )
        _revisao().abrir_issue(
            f"Retreino: o canário {colecao} voltou para a produção",
            f"O canário ficou pior que a produção: {decisao.motivo}. O alias do canário "
            "foi removido e todas as pessoas voltaram para a coleção da produção "
            f"(spec 179).\n\nRefs #179",
            ["llmops"],
        )
    _evento(
        "Canário conferido",
        "retreino_canario",
        colecao=colecao,
        acao=decisao.acao,
        motivo=decisao.motivo,
    )
    return {
        "acao": decisao.acao,
        "motivo": decisao.motivo,
        "colecao": colecao,
        "sinais": {v: s.__dict__ for v, s in sinais.items()},
    }


def promover_colecao(colecao: str) -> dict:
    """Passo manual: aponta o alias da produção para a coleção (normalmente a do canário),
    tira o canário e abre o PR do ponteiro do DVC das receitas da web dessa coleção. A DAG
    nunca chama esta função."""
    from economia.receitas.aplicacao.esteira_de_receitas import abrir_pr_do_ponteiro

    configuracao = obter_configuracao()
    aliases = _aliases()
    if not _cliente_qdrant().collection_exists(colecao):
        raise RuntimeError(f"A coleção {colecao} não existe.")
    anterior = aliases.colecao_do_alias(configuracao.alias_da_producao)
    aliases.apontar(configuracao.alias_da_producao, colecao)
    if aliases.colecao_do_alias(configuracao.alias_do_canario) == colecao:
        aliases.remover(configuracao.alias_do_canario)
    manifesto = _manifesto(colecao)
    pr = None
    if manifesto:
        pr = abrir_pr_do_ponteiro(manifesto, _revisao())
    _evento(
        "Coleção promovida à produção",
        "retreino_producao",
        colecao=colecao,
        anterior=anterior,
        pr=pr,
    )
    return {"colecao": colecao, "anterior": anterior, "pr": pr}


if __name__ == "__main__":  # pragma: no cover - uso à mão no pod
    print(json.dumps(colecao_da_base(), indent=2))
