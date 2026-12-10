"""Passos dos cenários da demonstração de degradação (specs/172-demo-degradacao)."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from pytest_bdd import given, parsers, scenarios, then, when

from economia.api.app import app, obter_caso_de_uso
from economia.compartilhado.configuracao import Configuracao
from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
    NOME_DA_REGRA,
    REGRA_DEMO,
    REGRA_PONTA_A_PONTA_RECEITAS,
    ApiDoLangfuse,
    criar_avaliacao_demo,
    criar_avaliacao_ponta_a_ponta,
    criar_avaliadores,
)
from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
    criar_cliente,
)
from economia.compartilhado.infraestrutura.prompts_langfuse import resolver
from economia.receitas.aplicacao.avaliacao import RESPONDER, carregar_perguntas
from economia.receitas.aplicacao.demonstracao_de_degradacao import (
    ETAPAS,
    concluir,
    formatar_relatorio,
    metricas_do_lote,
    montar_lote,
)
from economia.receitas.dominio.modelos import (
    Fonte,
    RespostaComFontes,
    TipoDeTrecho,
    Trecho,
    TrechoRecuperado,
)
from tests.compartilhado.test_avaliadores_langfuse import ApiFalsa, carregar
from tests.conftest import PromptsFalsos

scenarios("172-demo-degradacao/cenarios.feature")

RAIZ = Path(__file__).resolve().parents[2]
PERGUNTAS = RAIZ / "data/avaliacao/perguntas_rag_v3.json"
ROTA = "/api/v1/receitas/perguntas"
RESPOSTAS_POR_LOTE = 20


@pytest.fixture
def cenario():
    estado = {"lotes": {}, "configuracao": {}}
    yield estado
    app.dependency_overrides.clear()


def _numero(texto: str) -> float:
    return float(texto.replace(",", "."))


def _lote(cenario, nome):
    return cenario["lotes"].setdefault(
        nome, {"fidelidade": None, "fonte_citada": 0.95, "notas": None}
    )


# --- rótulo do prompt e ambiente ------------------------------------------------------


@given(parsers.parse('a configuração PROMPT_DE_RESPOSTA "{prompt}"'))
def prompt_configurado(cenario, prompt):
    cenario["configuracao"]["prompt_de_resposta"] = prompt


@given(parsers.parse('a configuração LANGFUSE_AMBIENTE "{ambiente}"'))
def ambiente_configurado(cenario, ambiente):
    cenario["configuracao"]["langfuse_ambiente"] = ambiente


@when("a API de demonstração responde uma pergunta")
def api_responde(cenario):
    if "prompt_de_resposta" in cenario["configuracao"]:
        from economia.receitas.cli import criar_responder

        configuracao = Configuracao(
            _env_file=None, segunda_tentativa_de_citacao=True, **cenario["configuracao"]
        )
        prompts = PromptsFalsos()
        criar_responder(
            configuracao,
            llm=object(),
            repositorio=object(),
            gerador=object(),
            prompts=prompts,
        )
        cenario["prompts"] = [resolver(*p.split("/", 1)) for p in prompts.pedidos]
        return
    exportador = InMemorySpanExporter()
    langfuse = criar_cliente(
        Configuracao(
            _env_file=None,
            langfuse_public_key="pk-lf-bdd-demo",
            langfuse_secret_key="sk-lf-bdd-demo",
            langfuse_base_url="http://127.0.0.1:9",
            **cenario["configuracao"],
        ),
        span_exporter=exportador,
    )
    with langfuse.start_as_current_observation(name="miau-ricio.pergunta"):
        pass
    langfuse.flush()
    cenario["spans"] = exportador.get_finished_spans()


@then(parsers.parse('o prompt lido é "{nome}" com o rótulo "{rotulo}"'))
def prompt_lido(cenario, nome, rotulo):
    assert (nome, rotulo) in cenario["prompts"]


@then(
    parsers.parse('os outros prompts do Miau-ricio continuam com o rótulo "{rotulo}"')
)
def outros_prompts(cenario, rotulo):
    outros = [p for p in cenario["prompts"] if p[0] != "miau-ricio/resposta_com_fontes"]
    assert outros
    assert {r for _, r in outros} == {rotulo}


@then(parsers.parse('o registro da pergunta no Langfuse fica no ambiente "{ambiente}"'))
def registro_no_ambiente(cenario, ambiente):
    [span] = [s for s in cenario["spans"] if s.name == "miau-ricio.pergunta"]
    assert span.attributes["langfuse.environment"] == ambiente


# --- regra do juiz ---------------------------------------------------------------------


@given("os evaluators de fidelidade e relevância no Langfuse")
def evaluators_existentes(cenario):
    api = ApiFalsa()
    criar_avaliadores(ApiDoLangfuse(api), "m", 0.2, ["producao", "local"], carregar)
    criar_avaliacao_ponta_a_ponta(ApiDoLangfuse(api), "m", carregar)
    cenario["api"] = api
    cenario["antes"] = {
        r.name: (r.sampling, [(f.column, f.value) for f in r.filter])
        for r in api.evaluation_rules.itens.values()
    }


@given(parsers.parse('a regra "{nome}" já criada'))
def regra_ja_criada(cenario, nome):
    api = ApiFalsa()
    criar_avaliacao_demo(ApiDoLangfuse(api), "m", carregar)
    cenario["api"] = api
    assert nome in {r.name for r in api.evaluation_rules.itens.values()}


@when("o comando criar-avaliadores roda com a opção --demo")
def criar_demo(cenario):
    cenario["ids"] = criar_avaliacao_demo(ApiDoLangfuse(cenario["api"]), "m", carregar)


def _regras(cenario):
    return {r.name: r for r in cenario["api"].evaluation_rules.itens.values()}


@then(parsers.parse('existe a regra "{nome}" com amostra de 100%'))
def regra_com_100(cenario, nome):
    assert _regras(cenario)[nome].sampling == 1.0


@then(
    parsers.parse(
        'a regra filtra o ambiente "{ambiente}" e a observação "{observacao}"'
    )
)
def regra_filtra(cenario, ambiente, observacao):
    regra = _regras(cenario)[REGRA_DEMO]
    filtros = {f.column: f.value for f in regra.filter}
    assert filtros["environment"] == [ambiente]
    assert filtros["name"] == [observacao]
    assert {a.evaluator_id for a in regra.evaluator_assignments} == {
        cenario["ids"]["fidelidade"],
        cenario["ids"]["relevancia"],
    }


@then("as regras do tráfego real e do ponta a ponta não mudam")
def outras_regras_iguais(cenario):
    regras = _regras(cenario)
    for nome in (NOME_DA_REGRA, REGRA_PONTA_A_PONTA_RECEITAS):
        regra = regras[nome]
        assert (
            regra.sampling,
            [(f.column, f.value) for f in regra.filter],
        ) == cenario["antes"][nome]


@then("continua existindo uma única regra com esse nome")
def regra_unica(cenario):
    nomes = [r.name for r in cenario["api"].evaluation_rules.itens.values()]
    assert nomes.count(REGRA_DEMO) == 1


# --- lotes e sessões -------------------------------------------------------------------


@given(parsers.parse('uma demonstração com as etapas "{a}", "{b}" e "{c}"'))
def demonstracao_com_etapas(cenario, a, b, c):
    cenario["etapas"] = [a, b, c]


@when("o script da demonstração roda")
def script_roda(cenario, monkeypatch, tmp_path):
    """Cada etapa do script chama o `avaliar-respostas --api-url` uma vez."""
    from economia.receitas import cli
    from economia.receitas.infraestrutura import responder_pela_api

    cabecalhos = {}
    etapa_atual = {}

    def enviar(url, corpo, cabecalho):
        cabecalhos.setdefault(etapa_atual["nome"], []).append(cabecalho["X-Conversa"])
        return {
            "texto": "Não encontrei.",
            "encontrou": False,
            "trechos_recuperados": [],
        }

    class ResponderFalso(responder_pela_api.ResponderPelaApi):
        def __init__(self, url_base, sessao=None):
            super().__init__(url_base, sessao=sessao, enviar=enviar)

    monkeypatch.setattr(responder_pela_api, "ResponderPelaApi", ResponderFalso)
    monkeypatch.setattr(cli, "criar_gerador", lambda configuracao: None)
    for etapa in cenario["etapas"]:
        etapa_atual["nome"] = etapa
        args = cli.criar_parser().parse_args(
            [
                "avaliar-respostas",
                "--api-url",
                "http://127.0.0.1:8011",
                "--perguntas",
                str(PERGUNTAS),
                "--lote-da-demo",
                "3",
                "--saida",
                str(tmp_path / f"{etapa}.json"),
            ]
        )
        args.funcao(args)
    cenario["cabecalhos"] = cabecalhos


@then("as perguntas de cada etapa levam o mesmo X-Conversa")
def mesma_sessao_na_etapa(cenario):
    for etapa in cenario["etapas"]:
        sessoes = cenario["cabecalhos"][etapa]
        assert len(sessoes) == 3
        assert len(set(sessoes)) == 1


@then("as três etapas têm X-Conversa diferentes")
def sessoes_diferentes(cenario):
    assert len({cenario["cabecalhos"][e][0] for e in cenario["etapas"]}) == 3


@given(parsers.parse("a quantidade de {quantidade:d} perguntas por lote"))
def quantidade_por_lote(cenario, quantidade):
    cenario["quantidade"] = quantidade


@when("o script da demonstração monta os lotes")
def monta_lotes(cenario):
    perguntas = carregar_perguntas(PERGUNTAS)
    cenario["montados"] = [
        montar_lote(perguntas, cenario["quantidade"]) for _ in ETAPAS
    ]


@then(
    parsers.parse(
        'os três lotes têm as mesmas {quantidade:d} perguntas com comportamento esperado "{comportamento}", na mesma ordem'
    )
)
def mesmos_lotes(cenario, quantidade, comportamento):
    ids = [[p.id for p in lote] for lote in cenario["montados"]]
    assert len(ids[0]) == quantidade
    assert ids[0] == ids[1] == ids[2]
    assert all(
        p.comportamento_esperado == comportamento == RESPONDER
        for p in cenario["montados"][0]
    )


# --- relatório -------------------------------------------------------------------------


@given(parsers.parse('a fidelidade média de {valor} no lote "{nome}"'))
def fidelidade_do_lote(cenario, valor, nome):
    _lote(cenario, nome)["fidelidade"] = _numero(valor)


@given(parsers.re(r'a taxa de fonte_citada de (?P<taxa>\d+)% no lote "(?P<nome>\w+)"$'))
def fonte_citada_do_lote(cenario, taxa, nome):
    _lote(cenario, nome)["fonte_citada"] = int(taxa) / 100


@given(parsers.parse("a taxa de fonte_citada de {taxa:d}% nos dois lotes"))
def fonte_citada_nos_dois(cenario, taxa):
    for nome in ("base", "degradado"):
        _lote(cenario, nome)["fonte_citada"] = taxa / 100


@given(
    parsers.parse(
        'a taxa de fonte_citada de {taxa_base:d}% no lote "{base}" e de {taxa_outro:d}% no lote "{outro}"'
    )
)
def fonte_citada_em_dois_lotes(cenario, taxa_base, base, taxa_outro, outro):
    _lote(cenario, base)["fonte_citada"] = taxa_base / 100
    _lote(cenario, outro)["fonte_citada"] = taxa_outro / 100


@given(parsers.parse('nenhuma nota do juiz no lote "{nome}"'))
def sem_notas(cenario, nome):
    _lote(cenario, nome)["fidelidade"] = None
    _lote(cenario, nome)["notas"] = 0


@given(
    parsers.parse(
        "um lote com {respostas:d} respostas e {notas:d} notas de fidelidade com média {media}"
    )
)
def lote_com_notas(cenario, respostas, notas, media):
    lote = _lote(cenario, "base")
    lote.update(fidelidade=_numero(media), notas=notas, fonte_citada=1.0)


def _resultado(lote: dict) -> dict:
    """Arquivo do `avaliar-respostas` de um lote, com o campo `juiz` da coleta das notas."""
    ids = [f"r{n:02d}" for n in range(1, RESPOSTAS_POR_LOTE + 1)]
    respondidas = round(lote["fonte_citada"] * RESPOSTAS_POR_LOTE)
    resultados = [
        {
            "id": id_,
            "obtido": RESPONDER if n < respondidas else "nao_encontrar",
            "segundos": 2.0,
        }
        for n, id_ in enumerate(ids)
    ]
    dados = {"acuracia": respondidas / RESPOSTAS_POR_LOTE, "resultados": resultados}
    notas = RESPOSTAS_POR_LOTE if lote["notas"] is None else lote["notas"]
    if lote["fidelidade"] is not None or notas:
        sem_nota = ids[notas:]
        dados["juiz"] = {
            "medias": {
                "fidelidade": lote["fidelidade"],
                "relevancia": lote["fidelidade"],
            },
            "sem_nota": {"fidelidade": sem_nota, "relevancia": sem_nota},
            "piores": [],
        }
    return dados


@when("o relatório da demonstração é gerado")
def gera_relatorio(cenario):
    lotes = {
        nome: metricas_do_lote(nome, _resultado(lote))
        for nome, lote in sorted(
            cenario["lotes"].items(), key=lambda item: ETAPAS.index(item[0])
        )
    }
    cenario["metricas"] = lotes
    cenario["conclusao"] = concluir(
        lotes["base"], lotes.get("degradado"), lotes.get("recuperado")
    )
    cenario["relatorio"] = formatar_relatorio(
        list(lotes.values()), cenario["conclusao"]
    )


@then(parsers.parse('a diferença de fidelidade do lote "{nome}" é {valor}'))
def diferenca_de_fidelidade(cenario, nome, valor):
    lotes = cenario["metricas"]
    delta = round(lotes[nome].fidelidade - lotes["base"].fidelidade, 2)
    assert delta == _numero(valor)
    assert f"({valor})" in cenario["relatorio"]


@then("o relatório diz que a degradação foi detectada")
def degradacao_detectada(cenario):
    assert cenario["conclusao"].degradacao_detectada is True
    assert "**Degradação:** detectada" in cenario["relatorio"]


@then("o relatório diz que a degradação não foi detectada")
def degradacao_nao_detectada(cenario):
    assert cenario["conclusao"].degradacao_detectada is False
    assert "**Degradação:** não detectada" in cenario["relatorio"]


@then("o relatório diz que a recuperação foi confirmada")
def recuperacao_confirmada(cenario):
    assert cenario["conclusao"].recuperacao_confirmada is True
    assert "**Recuperação:** confirmada" in cenario["relatorio"]


@then(
    parsers.parse('o relatório mostra {quantas:d} respostas sem nota no lote "{nome}"')
)
def sem_nota_no_lote(cenario, quantas, nome):
    assert cenario["metricas"][nome].sem_nota["fidelidade"] == quantas
    linha = next(
        linha
        for linha in cenario["relatorio"].splitlines()
        if linha.startswith(f"| {nome} ")
    )
    assert linha.endswith(f"| {quantas} |")


@then(parsers.parse("a fidelidade média do lote é {valor}"))
def fidelidade_media(cenario, valor):
    assert cenario["metricas"]["base"].fidelidade == _numero(valor)


@then(parsers.parse("o relatório mostra {quantas:d} respostas sem nota"))
def sem_nota_no_relatorio(cenario, quantas):
    sem_nota_no_lote(cenario, quantas, "base")


# --- produção intacta -------------------------------------------------------------------


@when("o script da demonstração roda as três etapas")
def le_o_script(cenario):
    cenario["script"] = (RAIZ / "scripts/demo-degradacao.sh").read_text(
        encoding="utf-8"
    )


@then("nenhum rótulo de prompt é movido no Langfuse")
def nenhum_rotulo_movido(cenario):
    """O script só troca o prompt pela configuração; não há escrita de prompt no Langfuse."""
    script = cenario["script"]
    for escrita in (
        "create_prompt",
        "update_prompt",
        "prompt_version",
        "--label",
        "labels",
    ):
        assert escrita not in script
    trocas = set(re.findall(r"export PROMPT_DE_RESPOSTA=(\S+)", script))
    assert trocas == {'"$prompt"'}
    assert (
        'PROMPT_DEGRADADO="${PROMPT_DEGRADADO:-resposta_com_fontes@degradado}"'
        in script
    )


@then("a configuração da produção não é alterada")
def producao_intacta(cenario):
    script = cenario["script"]
    for producao in ("kubectl", "k8s/", "deploy.sh", "LANGFUSE_AMBIENTE=producao"):
        assert producao not in script
    assert "export LANGFUSE_AMBIENTE=demo" in script
    # porta própria, fora da produção (8000) e do ponta a ponta (8010)
    assert 'PORTA="${3:-8011}"' in script


# --- modo degradado da infraestrutura ---------------------------------------------------


def _receita():
    fonte = Fonte(titulo="Guia", instituicao="Ministério da Saúde", url=None)
    return Trecho(
        id="t1",
        tipo=TipoDeTrecho.CONHECIMENTO,
        documento_id="guia",
        titulo="Guia",
        texto="Guarde as folhas secas.",
        conteudo="Guarde as folhas secas.",
        fonte=fonte,
    )


class MiauRicioComOllama:
    """Caso de uso que falha como o Ollama fora do ar enquanto `ollama_no_ar` é falso."""

    limiar = 0.8

    def __init__(self, estado):
        self._estado = estado

    def responder(self, pergunta):
        if not self._estado["ollama_no_ar"]:
            raise ConnectionError("Ollama fora do ar")
        trecho = _receita()
        return RespostaComFontes(
            texto="Guarde as folhas secas [1].",
            encontrou=True,
            trechos=(TrechoRecuperado(trecho, 0.9),),
            fontes=(trecho.fonte,),
        )


@given("o Ollama fora do ar")
def ollama_fora(cenario):
    cenario["estado"] = {"ollama_no_ar": False}
    caso = MiauRicioComOllama(cenario["estado"])
    app.dependency_overrides[obter_caso_de_uso] = lambda: caso
    cenario["cliente"] = TestClient(app)


@given("o Ollama fora do ar e uma pergunta respondida com 503")
def ollama_fora_com_503(cenario):
    ollama_fora(cenario)
    pessoa_pergunta(cenario)
    assert cenario["http"].status_code == 503


@when("a pessoa faz uma pergunta ao Miau-ricio")
@when("a pessoa faz a mesma pergunta")
def pessoa_pergunta(cenario):
    cenario["http"] = cenario["cliente"].post(
        ROTA, json={"pergunta": "Como conservar folhas?"}
    )


@when("o Ollama volta a responder")
def ollama_volta(cenario):
    cenario["estado"]["ollama_no_ar"] = True


@then("a API responde 503 no formato Problem Details")
def problem_details(cenario):
    resposta = cenario["http"]
    assert resposta.status_code == 503
    assert resposta.headers["content-type"].startswith("application/problem+json")
    problema = resposta.json()
    assert (problema["status"], problema["instance"]) == (503, ROTA)


@then("a mensagem diz que o serviço está indisponível no momento")
def mensagem_indisponivel(cenario):
    assert "indisponível" in cenario["http"].json()["detail"]


@then("a API responde a pergunta normalmente")
def responde_normalmente(cenario):
    resposta = cenario["http"]
    assert resposta.status_code == 200
    assert resposta.json()["encontrou"] is True
