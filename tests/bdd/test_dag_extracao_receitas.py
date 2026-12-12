"""Passos dos cenários da esteira do retreino do Miau-ricio (specs/179-dag-extracao-receitas).

As etapas rodam como no worker-retreino, com o Qdrant, o GitHub, o DVC, o buscador e o
Langfuse falsos; as pastas de dados ficam num diretório temporário. A validação do pedido é a mesma função que a DAG usa (dags/esteira_no_worker.py).
"""

import json
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from economia.receitas.aplicacao import esteira_de_receitas as esteira
from economia.receitas.dominio.receita_da_web import PaginaCandidata
from economia.worker import esteira_de_receitas as etapas

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dags"))
from esteira_no_worker import validar_pedido

scenarios("179-dag-extracao-receitas/cenarios.feature")

PAGINA_COM_RECEITA = """<html><head>
<script type="application/ld+json">{"@context": "https://schema.org", "@type": "Recipe",
 "name": "Abobrinha refogada", "recipeIngredient": ["2 abobrinhas", "1 cebola"],
 "recipeInstructions": [{"@type": "HowToStep", "text": "Refogue a cebola."},
                        {"@type": "HowToStep", "text": "Junte a abobrinha."}]}</script>
</head><body></body></html>"""
PAGINA_SEM_RECEITA = "<html><body><h1>Notícias</h1></body></html>"


class QdrantFalso:
    """Coleções e aliases, como a API do Qdrant que o worker usa."""

    def __init__(self):
        self.colecoes: set[str] = set()
        self.aliases: dict[str, str] = {}

    def collection_exists(self, nome):
        return nome in self.colecoes

    def delete_collection(self, nome):
        self.colecoes.discard(nome)

    def get_aliases(self):
        return SimpleNamespace(
            aliases=[
                SimpleNamespace(alias_name=a, collection_name=c)
                for a, c in self.aliases.items()
            ]
        )

    def update_collection_aliases(self, change_aliases_operations):
        for operacao in change_aliases_operations:
            if getattr(operacao, "delete_alias", None):
                self.aliases.pop(operacao.delete_alias.alias_name, None)
            if getattr(operacao, "create_alias", None):
                criar = operacao.create_alias
                self.aliases[criar.alias_name] = criar.collection_name


class GitHubFalso:
    def __init__(self):
        self.issues: list[dict] = []
        self.prs: list[dict] = []

    def abrir_issue(self, titulo, corpo, rotulos):
        self.issues.append({"titulo": titulo, "corpo": corpo})
        return 500 + len(self.issues)

    def abrir_pr(self, ramo, arquivos, mensagem, titulo, corpo, rotulos):
        link = f"https://github.test/pr/{len(self.prs) + 1}"
        self.prs.append(
            {"ramo": ramo, "arquivos": arquivos, "corpo": corpo, "link": link}
        )
        return link


def _ponteiro(md5):
    return (
        f"outs:\n- md5: {md5}.dir\n  size: 10\n  nfiles: 1\n  hash: md5\n"
        "  path: receitas-web\n"
    )


class DvcFalso:
    """As versões da pasta das receitas da web: o md5 sai dos nomes dos arquivos."""

    def __init__(self, pasta: Path):
        self.pasta = pasta
        self.atual: str | None = None
        self.versoes: dict[str, set[str]] = {}
        self.enviadas: list[str] = []
        self.registros = 0

    def ponteiro(self):
        return self.atual

    def registrar(self):
        import hashlib

        nomes = {p.name for p in self.pasta.glob("*.json")}
        md5 = hashlib.md5("|".join(sorted(nomes)).encode()).hexdigest()[:12]
        self.versoes[md5] = nomes
        self.atual = _ponteiro(md5)
        self.registros += 1
        return self.atual

    def voltar_para(self, ponteiro):
        from economia.receitas.aplicacao.esteira_de_receitas import md5_do_ponteiro

        manter = (
            self.versoes.get(md5_do_ponteiro(ponteiro), set()) if ponteiro else set()
        )
        for arquivo in self.pasta.glob("*.json"):
            if arquivo.name not in manter:
                arquivo.unlink()
        self.atual = ponteiro

    def enviar(self):
        from economia.receitas.aplicacao.esteira_de_receitas import md5_do_ponteiro

        self.enviadas.append(md5_do_ponteiro(self.atual))

    def puxar_base(self):
        from economia.receitas.aplicacao.esteira_de_receitas import md5_do_ponteiro

        return {"base_fixa": "raw111", "receitas_web": md5_do_ponteiro(self.atual)}


@pytest.fixture
def cenario(monkeypatch, tmp_path):
    qdrant = QdrantFalso()
    github = GitHubFalso()
    pasta = tmp_path / "receitas-web"
    dvc = DvcFalso(pasta)
    monkeypatch.setattr(etapas, "_cliente_qdrant", lambda: qdrant)
    monkeypatch.setattr(etapas, "_revisao", lambda: github)
    monkeypatch.setattr(etapas, "_versionamento", lambda: dvc)
    monkeypatch.setattr(etapas, "_pasta_das_receitas", lambda: pasta)
    monkeypatch.setattr(etapas, "PASTA_DOS_MANIFESTOS", tmp_path / "manifestos")
    return {"qdrant": qdrant, "github": github, "dvc": dvc, "pasta": pasta}


def _receita(titulo, alimentos=("abobrinha", "grão-de-bico")):
    return {
        "documento_id": f"web:exemplo:{titulo}",
        "titulo": titulo,
        "ingredientes": ["1 abobrinha"],
        "modo_de_preparo": ["Refogue."],
        "fonte": {
            "titulo": titulo,
            "instituicao": "receitas.exemplo.test",
            "url": f"https://receitas.exemplo.test/{titulo}",
            "licenca": "a conferir",
            "autor": None,
        },
        "lacuna": list(alimentos),
        "extraida_em": "2026-12-10",
    }


# --- pedido ---------------------------------------------------------------------------


@given(
    parsers.parse('um pedido de extração no modo "{modo}" com a lacuna "{alimentos}"'),
    target_fixture="conf",
)
def pedido_com_lacuna(modo, alimentos):
    return {"modo": modo, "lacunas": [{"alimentos": alimentos.split(", ")}]}


@given(
    parsers.parse('um pedido de extração no modo "{modo}" sem lacunas'),
    target_fixture="conf",
)
def pedido_sem_lacunas(modo):
    return {"modo": modo}


@given(
    parsers.parse('um pedido de extração com o campo "{campo}"'), target_fixture="conf"
)
def pedido_com_campo(campo):
    return {
        "modo": "extrair",
        "lacunas": [{"alimentos": ["chuchu"]}],
        campo: str(uuid.uuid4()),
    }


@when("a etapa ler_pedido roda", target_fixture="leitura")
def ler_pedido(conf):
    try:
        return {"pedido": validar_pedido(conf)}
    except ValueError as erro:
        return {"erro": str(erro)}


@then(parsers.parse("o pedido é aceito com {quantas:d} lacuna"))
def pedido_aceito(leitura, quantas):
    assert len(leitura["pedido"]["lacunas"]) == quantas


@then("a etapa termina com erro dizendo que o pedido não tem lacunas")
def erro_sem_lacunas(leitura):
    assert "não tem lacunas" in leitura["erro"]


@then("a etapa termina com erro dizendo que o pedido tem campos não permitidos")
def erro_campos(leitura):
    assert "campos não permitidos" in leitura["erro"]


# --- buscar ---------------------------------------------------------------------------


class BuscadorFalso:
    def __init__(self, paginas):
        self._paginas = paginas
        self.recebidos: list[list[str]] = []

    def buscar(self, alimentos):
        self.recebidos.append(list(alimentos))
        return self._paginas


@given(
    parsers.parse(
        'um buscador que devolve {quantas:d} páginas para a lacuna "{alimentos}"'
    ),
    target_fixture="busca",
)
def buscador_com_paginas(quantas, alimentos):
    lista = alimentos.split(", ")
    paginas = [
        PaginaCandidata(f"https://receitas.exemplo.test/{n}", tuple(lista))
        for n in range(quantas)
    ]
    return {
        "buscador": BuscadorFalso(paginas),
        "conf": {"modo": "extrair", "lacunas": [{"alimentos": lista}]},
    }


@given(
    parsers.parse('um pedido com a pergunta de exemplo "{pergunta}"'),
    target_fixture="busca",
)
def pedido_com_exemplo(pergunta):
    return {
        "buscador": BuscadorFalso([]),
        "conf": {
            "modo": "extrair",
            "lacunas": [{"alimentos": ["abobrinha"], "exemplos": [pergunta]}],
        },
    }


@when("a etapa buscar_na_web roda")
def roda_busca(busca):
    busca["candidatas"] = esteira.buscar(busca["conf"], busca["buscador"])


@then(parsers.parse("ficam {quantos:d} candidatos para a lacuna"))
def candidatos(busca, quantos):
    assert len(busca["candidatas"]) == quantos


@then(parsers.parse('o buscador recebe só "{alimento}"'))
def buscador_recebe(busca, alimento):
    assert busca["buscador"].recebidos == [[alimento]]


# --- extrair --------------------------------------------------------------------------


class LeitorFalso:
    def __init__(self, html):
        self._html = html

    def ler(self, url):
        from economia.receitas.infraestrutura.paginas_da_web import dados_estruturados

        return dados_estruturados(self._html)


@given("uma página com uma receita em schema.org/Recipe", target_fixture="pagina")
def pagina_com_receita():
    return PAGINA_COM_RECEITA


@given("uma página sem dados schema.org/Recipe", target_fixture="pagina")
def pagina_sem_receita():
    return PAGINA_SEM_RECEITA


@when("a etapa extrair_receitas roda", target_fixture="extracao")
def roda_extracao(pagina):
    return esteira.extrair(
        [{"url": "https://receitas.exemplo.test/x", "lacuna": ["abobrinha"]}],
        LeitorFalso(pagina),
        "2026-12-10",
    )


@then("a receita extraída tem nome, ingredientes, modo de preparo e URL de origem")
def receita_completa(extracao):
    [receita] = extracao.receitas
    assert receita["titulo"] == "Abobrinha refogada"
    assert receita["ingredientes"] == ["2 abobrinhas", "1 cebola"]
    assert receita["modo_de_preparo"] == ["Refogue a cebola.", "Junte a abobrinha."]
    assert receita["fonte"]["url"] == "https://receitas.exemplo.test/x"


@then("nenhuma receita é extraída")
def nenhuma_receita(extracao):
    assert extracao.receitas == []


@then("o relatório da etapa diz que a página não tem receita estruturada")
def descarte_com_motivo(extracao):
    [descarte] = extracao.descartes
    assert "schema.org/Recipe" in descarte["motivo"]


# --- gravar_na_base ------------------------------------------------------------------


@given(parsers.parse("{quantas:d} receitas extraídas"), target_fixture="receitas")
def receitas_extraidas(cenario, quantas):
    return [_receita(f"Receita {n}") for n in range(quantas)]


@given(
    parsers.parse("que as {quantas:d} receitas extraídas já estão em receitas-web"),
    target_fixture="receitas",
)
def receitas_ja_na_base(cenario, quantas):
    receitas = [_receita(f"Receita {n}") for n in range(quantas)]
    etapas.etapa_gravar_na_base(receitas)
    cenario["dvc"].registros = 0
    return receitas


@when("a etapa gravar_na_base roda", target_fixture="gravacao")
def roda_gravacao(cenario, receitas):
    return etapas.etapa_gravar_na_base(receitas)


@then(
    parsers.parse(
        "as {quantas:d} receitas são gravadas em receitas-web com a fonte e a licença "
        "declarada"
    )
)
def receitas_gravadas(cenario, gravacao, quantas):
    arquivos = sorted(cenario["pasta"].glob("*.json"))
    assert len(gravacao["novas"]) == len(arquivos) == quantas
    for arquivo in arquivos:
        fonte = json.loads(arquivo.read_text())["fonte"]
        assert fonte["url"] and fonte["licenca"] == "não declarada"


@then("a versão candidata é registrada no DVC")
def versao_registrada(cenario, gravacao):
    assert cenario["dvc"].registros == 1
    assert gravacao["md5"]
    assert cenario["dvc"].enviadas == []


@then("nenhum PR de revisão é aberto")
@then("nenhum PR é aberto")
def nenhum_pr(cenario):
    assert cenario["github"].prs == []


@then("nenhuma versão nova é registrada no DVC")
def nenhuma_versao(cenario, gravacao):
    assert gravacao["novas"] == []
    assert cenario["dvc"].registros == 0


@then("a execução termina sem reindexar")
def termina_sem_reindexar(cenario, gravacao):
    # na DAG, o tem_receitas_novas para a execução quando não há receita nova
    assert not gravacao["novas"]
    assert cenario["qdrant"].colecoes == set()


@given(
    parsers.parse('uma receita da web com a licença "{licenca}"'),
    target_fixture="pasta_com_receita",
)
def receita_sem_licenca(cenario, licenca):
    receita = _receita("Chuchu refogado")
    receita["fonte"]["licenca"] = licenca
    cenario["pasta"].mkdir(parents=True, exist_ok=True)
    (cenario["pasta"] / "chuchu.json").write_text(json.dumps(receita))
    return cenario["pasta"]


@when(
    "as receitas da web são carregadas para a indexação",
    target_fixture="carregadas",
)
def carrega_receitas(pasta_com_receita):
    from economia.receitas.infraestrutura.carregadores import carregar_receitas_da_web

    return carregar_receitas_da_web(pasta_com_receita)


@then("a receita é carregada com a fonte")
def receita_carregada(carregadas):
    [receita] = carregadas
    assert receita.fonte.url == "https://receitas.exemplo.test/Chuchu refogado"


# --- reindexar ------------------------------------------------------------------------


@given(parsers.parse('a coleção da produção "{colecao}"'))
def colecao_da_producao(cenario, colecao):
    from economia.compartilhado.configuracao import obter_configuracao

    cenario["qdrant"].colecoes.add(colecao)
    cenario["qdrant"].aliases[obter_configuracao().alias_da_producao] = colecao
    cenario["producao"] = colecao


@given(parsers.parse('que a coleção "{colecao}" já existe'))
def colecao_existe(cenario, colecao):
    cenario["qdrant"].colecoes.add(colecao)


@given(parsers.parse('uma base com o hash "{resumo}"'))
def base_com_hash(cenario, monkeypatch, resumo):
    monkeypatch.setattr(
        etapas,
        "colecao_da_base",
        lambda: {"hash": resumo, "colecao": esteira.nome_da_colecao(resumo)},
    )
    from economia.receitas import cli
    from economia.receitas.aplicacao import indexar_base

    cenario["indexadas"] = []

    def indexar(trechos, gerador, repositorio, **opcoes):
        cenario["qdrant"].colecoes.add(repositorio)
        cenario["indexadas"].append(repositorio)
        return SimpleNamespace(trechos=0)

    monkeypatch.setattr(indexar_base, "indexar", indexar)
    monkeypatch.setattr(cli, "carregar_trechos", lambda *a, **k: ([], 0))
    monkeypatch.setattr(cli, "criar_gerador", lambda configuracao: None)
    monkeypatch.setattr(
        cli, "criar_repositorio", lambda configuracao: configuracao.colecao
    )


@given(parsers.parse('uma base com o md5 do DVC "{md5}" nas receitas da web'))
def base_com_md5(cenario, monkeypatch, md5):
    cenario["dvc"].atual = _ponteiro(md5)
    base_com_hash(cenario, monkeypatch, "ccc333")


@when("a etapa reindexar roda", target_fixture="reindexacao")
def roda_reindexacao(cenario):
    return etapas.etapa_reindexar()


@then(parsers.parse('o manifesto da coleção tem o hash da base e o md5 "{md5}"'))
def manifesto_com_md5(reindexacao, md5):
    manifesto = reindexacao["manifesto"]
    assert manifesto["hash_da_base"] == "ccc333"
    assert manifesto["receitas_web"]["md5"] == md5
    assert manifesto["base_fixa"]["md5"] == "raw111"
    salvo = etapas._manifesto(reindexacao["colecao"])
    assert salvo == manifesto


@then(parsers.parse('a coleção "{colecao}" é criada'))
def colecao_criada(cenario, reindexacao, colecao):
    assert reindexacao["nova"]
    assert cenario["indexadas"] == [colecao]


@then(parsers.parse('o alias da produção continua apontando para "{colecao}"'))
def producao_continua(cenario, colecao):
    from economia.compartilhado.configuracao import obter_configuracao

    assert cenario["qdrant"].aliases[obter_configuracao().alias_da_producao] == colecao


@then("nenhuma coleção nova é criada")
def nada_indexado(cenario, reindexacao):
    assert not reindexacao["nova"]
    assert cenario["indexadas"] == []


# --- avaliar e promover ---------------------------------------------------------------

COLECAO_NOVA = "base_conhecimento_e5_bbb222"
COLECAO_DA_PRODUCAO = "base_conhecimento_e5_aaa111"


def _versao_na_pasta(cenario, colecao, receitas):
    """Grava as receitas, registra a versão e o manifesto da coleção."""
    from economia.receitas.aplicacao.esteira_de_receitas import manifesto_da_colecao

    etapas.etapa_gravar_na_base([_receita(t) for t in receitas])
    ponteiro = cenario["dvc"].ponteiro()
    etapas._gravar_manifesto(
        manifesto_da_colecao(colecao, colecao[-6:], ponteiro, "raw111", "2026-12-11")
    )
    return ponteiro


def _avaliacao(cenario, monkeypatch, aprovado):
    from economia.compartilhado.configuracao import obter_configuracao

    cenario["qdrant"].colecoes |= {COLECAO_NOVA, COLECAO_DA_PRODUCAO}
    cenario["qdrant"].aliases[obter_configuracao().alias_da_producao] = (
        COLECAO_DA_PRODUCAO
    )
    cenario["ponteiro_da_producao"] = _versao_na_pasta(
        cenario, COLECAO_DA_PRODUCAO, ["Antiga"]
    )
    _versao_na_pasta(cenario, COLECAO_NOVA, ["Nova"])
    monkeypatch.setattr(
        etapas, "_avaliar", lambda colecao: (aprovado, "| métrica | valor |")
    )


@given("uma avaliação da coleção nova dentro dos limites da aprovação")
def avaliacao_aprovada(cenario, monkeypatch):
    _avaliacao(cenario, monkeypatch, True)


@given("uma avaliação da coleção nova fora dos limites da aprovação")
def avaliacao_reprovada(cenario, monkeypatch):
    _avaliacao(cenario, monkeypatch, False)


@when("a etapa avaliar_e_promover roda", target_fixture="promocao")
def roda_promocao(cenario):
    return etapas.etapa_avaliar_e_promover(COLECAO_NOVA)


def _alias(cenario, nome):
    from economia.compartilhado.configuracao import obter_configuracao

    configuracao = obter_configuracao()
    alias = configuracao.alias_do_canario if nome == "canario" else nome
    return cenario["qdrant"].aliases.get(alias)


@then(parsers.parse('o alias "{nome}" aponta para a coleção nova'))
def alias_na_nova(cenario, nome):
    assert _alias(cenario, nome) == COLECAO_NOVA


@then("o alias da produção não muda")
def producao_igual(cenario):
    from economia.compartilhado.configuracao import obter_configuracao

    alias = obter_configuracao().alias_da_producao
    assert cenario["qdrant"].aliases[alias] == COLECAO_DA_PRODUCAO


@then("a versão das receitas da web é enviada ao DagsHub")
def versao_enviada(cenario):
    from economia.receitas.aplicacao.esteira_de_receitas import md5_do_ponteiro

    manifesto = etapas._manifesto(COLECAO_NOVA)
    assert cenario["dvc"].enviadas == [manifesto["receitas_web"]["md5"]]
    assert (
        md5_do_ponteiro(cenario["dvc"].ponteiro()) == manifesto["receitas_web"]["md5"]
    )


@then("as receitas da web voltam para a versão anterior do DVC")
@then("a pasta das receitas da web volta para o md5 da coleção da produção")
def pasta_de_volta(cenario):
    assert cenario["dvc"].ponteiro() == cenario["ponteiro_da_producao"]
    nomes = [p.name for p in cenario["pasta"].glob("*.json")]
    assert nomes == ["receitas-exemplo-test--antiga.json"]


@then("nada é enviado ao DagsHub")
def nada_enviado(cenario):
    assert cenario["dvc"].enviadas == []


@given("uma coleção no canário com o manifesto das receitas da web")
def colecao_no_canario(cenario):
    from economia.compartilhado.configuracao import obter_configuracao

    configuracao = obter_configuracao()
    cenario["qdrant"].colecoes |= {COLECAO_NOVA, COLECAO_DA_PRODUCAO}
    cenario["qdrant"].aliases = {
        configuracao.alias_da_producao: COLECAO_DA_PRODUCAO,
        configuracao.alias_do_canario: COLECAO_NOVA,
    }
    cenario["ponteiro_do_canario"] = _versao_na_pasta(cenario, COLECAO_NOVA, ["Nova"])


@when("a pessoa roda promover-colecao com essa coleção", target_fixture="promocao")
def roda_promover(cenario):
    return etapas.promover_colecao(COLECAO_NOVA)


@then("o alias da produção aponta para a coleção")
def producao_na_nova(cenario, promocao):
    from economia.compartilhado.configuracao import obter_configuracao

    alias = obter_configuracao().alias_da_producao
    assert cenario["qdrant"].aliases == {alias: COLECAO_NOVA}


@then("um PR para a develop é aberto só com o ponteiro receitas-web.dvc")
def pr_do_ponteiro(cenario, promocao):
    [pr] = cenario["github"].prs
    assert pr["arquivos"] == {
        "data/base-conhecimento/receitas-web.dvc": cenario["ponteiro_do_canario"]
    }
    assert promocao["pr"] == pr["link"]
    assert pr["ramo"].startswith("chore/") and "Closes #" in pr["corpo"]


@then(parsers.parse('o alias "{nome}" não muda'))
def alias_igual(cenario, nome):
    assert _alias(cenario, nome) is None


@then("uma issue é aberta com o relatório da avaliação")
def issue_com_relatorio(cenario):
    [issue] = cenario["github"].issues
    assert "| métrica | valor |" in issue["corpo"]


# --- canário --------------------------------------------------------------------------


@given("um identificador anônimo", target_fixture="identificadores")
def um_identificador():
    return [str(uuid.uuid4())]


@given(
    parsers.parse("{quantos:d} identificadores anônimos aleatórios"),
    target_fixture="identificadores",
)
def varios_identificadores(quantos):
    return [str(uuid.uuid4()) for _ in range(quantos)]


@when(
    "a API escolhe a variante duas vezes para esse identificador",
    target_fixture="variantes",
)
def escolhe_duas_vezes(identificadores):
    [identificador] = identificadores
    return [esteira.variante_da_pessoa(identificador, 0.1) for _ in range(2)]


@when("a API escolhe a variante de cada um", target_fixture="variantes")
def escolhe_de_cada(identificadores):
    return [esteira.variante_da_pessoa(i, 0.1) for i in identificadores]


@then("as duas escolhas são iguais")
def escolhas_iguais(variantes):
    assert variantes[0] == variantes[1]


@then(parsers.parse("entre {minimo:d}% e {maximo:d}% caem no canário"))
def fracao_no_canario(variantes, minimo, maximo):
    fracao = variantes.count(esteira.CANARIO) / len(variantes)
    assert minimo / 100 <= fracao <= maximo / 100


def _canario(cenario, monkeypatch, producao, canario):
    from economia.compartilhado.configuracao import obter_configuracao

    configuracao = obter_configuracao()
    cenario["qdrant"].colecoes |= {COLECAO_NOVA, COLECAO_DA_PRODUCAO}
    cenario["qdrant"].aliases[configuracao.alias_da_producao] = COLECAO_DA_PRODUCAO
    cenario["qdrant"].aliases[configuracao.alias_do_canario] = COLECAO_NOVA
    monkeypatch.setattr(
        etapas,
        "_sinais_no_langfuse",
        lambda dias: {esteira.PRODUCAO: producao, esteira.CANARIO: canario},
    )


@given(
    parsers.re(
        r"um canário com taxa de encontrou (?P<canario>[\d,]+) e a produção com "
        r"(?P<producao>[\d,]+) em (?P<perguntas>\d+) perguntas de cada"
    )
)
def canario_pior(cenario, monkeypatch, canario, producao, perguntas):
    numero = int(perguntas)
    _canario(
        cenario,
        monkeypatch,
        esteira.SinaisDaVariante(numero, float(producao.replace(",", "."))),
        esteira.SinaisDaVariante(numero, float(canario.replace(",", "."))),
    )


@given("um canário pior que a produção, com receitas da web que a produção não tem")
def canario_pior_com_receitas(cenario, monkeypatch):
    cenario["ponteiro_da_producao"] = _versao_na_pasta(
        cenario, COLECAO_DA_PRODUCAO, ["Antiga"]
    )
    _versao_na_pasta(cenario, COLECAO_NOVA, ["Nova"])
    _canario(
        cenario,
        monkeypatch,
        esteira.SinaisDaVariante(50, 0.8),
        esteira.SinaisDaVariante(50, 0.6),
    )


@given(parsers.parse("um canário com {perguntas:d} perguntas"))
def canario_pequeno(cenario, monkeypatch, perguntas):
    _canario(
        cenario,
        monkeypatch,
        esteira.SinaisDaVariante(200, 0.8),
        esteira.SinaisDaVariante(perguntas, 0.1),
    )


@when("a comparação do canário roda", target_fixture="comparacao")
def roda_comparacao(cenario):
    return etapas.etapa_conferir_canario(7)


@then(parsers.parse('o alias "{nome}" volta para a coleção da produção'))
def canario_volta(cenario, comparacao, nome):
    # sem o alias do canário, todas as pessoas leem a coleção da produção
    assert comparacao["acao"] == "voltar"
    assert _alias(cenario, nome) is None


@then("uma issue é aberta com a comparação")
def issue_com_comparacao(cenario):
    [issue] = cenario["github"].issues
    assert "0.60" in issue["corpo"] and "0.80" in issue["corpo"]


@then("nenhuma ação é tomada")
def nenhuma_acao(cenario, comparacao):
    assert comparacao["acao"] == "aguardar"
    assert _alias(cenario, "canario") == COLECAO_NOVA
    assert cenario["github"].issues == []


@then("o resultado diz que faltam perguntas para comparar")
def faltam_perguntas(comparacao):
    assert "mínimo" in comparacao["motivo"]
