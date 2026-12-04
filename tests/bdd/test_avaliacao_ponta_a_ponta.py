"""Passos dos cenários da avaliação de ponta a ponta (specs/140-avaliacao-ponta-a-ponta)."""

import argparse
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from economia.api.app import app, obter_caso_de_uso
from economia.api.dependencias import obter_verificar_alegacao
from economia.compartilhado.conferencia import conferir_contagem
from economia.compartilhado.infraestrutura.cliente_http import ApiIndisponivel
from economia.compartilhado.infraestrutura.notas_langfuse import (
    LeitorDeNotas,
    coletar,
)
from economia.pesquisa_evidencias.aplicacao.conferencia_da_base import (
    conferir_manifesto,
)
from economia.receitas.aplicacao.avaliacao import Esperado, PerguntaDeAvaliacao
from economia.receitas.aplicacao.avaliacao_respostas import (
    avaliar_pergunta,
    resumir_respostas,
)
from economia.receitas.aplicacao.conferencia_dos_dados import conferir_perguntas
from economia.receitas.aplicacao.responder_pergunta import NAO_ENCONTREI
from economia.receitas.dominio.modelos import (
    Fonte,
    RespostaComFontes,
    TipoDeTrecho,
    Trecho,
    TrechoRecuperado,
)
from economia.receitas.infraestrutura.responder_pela_api import ResponderPelaApi
from economia.verificacao.aplicacao.avaliacao import CasoDeVerificacao
from economia.verificacao.aplicacao.orquestracao import EtapaDaVerificacao, No
from economia.verificacao.aplicacao.verificar_alegacao import ResultadoDaVerificacao
from economia.verificacao.dominio.analise import ClassificacaoDaAlegacao
from economia.verificacao.dominio.veredito import Veredito
from economia.verificacao.infraestrutura.verificar_pela_api import VerificarPelaApi

scenarios("140-avaliacao-ponta-a-ponta/cenarios.feature")

SESSAO = "7c9e6679-7425-40de-944b-e07fc1f90ae7"
LICENCAS = {"licencas.md": "Licenças: guia.pdf, artigo.pdf."}
FONTE = {
    "arquivo": "orientacao-alimentar/guia.pdf",
    "titulo": "Guia",
    "instituicao": "Ministério da Saúde",
    "url": "https://exemplo.gov.br",
}


@pytest.fixture
def cenario():
    estado = {
        "cabecalhos": [],
        "perguntas": [
            PerguntaDeAvaliacao(id="r01", pergunta="Bolo?", categoria="receita_pt")
        ],
    }
    yield estado
    app.dependency_overrides.clear()


def _enviar_pelo_cliente(cenario, rota):
    cliente = TestClient(app)

    def enviar(url, corpo, cabecalhos):
        cenario["cabecalhos"].append(dict(cabecalhos))
        resposta = cliente.post(rota, json=corpo, headers=cabecalhos)
        resposta.raise_for_status()
        return resposta.json()

    return enviar


def _api_das_receitas(cenario, resposta):
    class Caso:
        limiar = 0.845

        def responder(self, pergunta):
            return resposta

    app.dependency_overrides[obter_caso_de_uso] = Caso
    cenario["enviar"] = _enviar_pelo_cliente(cenario, "/api/v1/receitas/perguntas")


def _trecho(documento):
    return Trecho(
        id=f"{documento}-1",
        tipo=TipoDeTrecho.RECEITA,
        documento_id=documento,
        titulo="Bolo de cenoura",
        texto="t",
        conteudo="Bata a cenoura com os ovos.",
        fonte=Fonte(titulo="afrodite.json", instituicao="GitHub"),
    )


# --- dado -------------------------------------------------------------------------------


@given(
    parsers.parse(
        'uma API que responde a pergunta "{pergunta}" citando o trecho do documento esperado'
    )
)
def api_que_cita_o_esperado(cenario, pergunta):
    esperado = TrechoRecuperado(_trecho("afrodite:bolo"), 0.9)
    _api_das_receitas(
        cenario,
        RespostaComFontes(
            texto="Bata a cenoura [1].",
            encontrou=True,
            trechos=(esperado,),
            fontes=(esperado.trecho.fonte,),
            recuperados=(esperado,),
        ),
    )
    cenario["perguntas"] = [
        PerguntaDeAvaliacao(
            id="r01",
            pergunta=pergunta,
            categoria="receita_pt",
            esperados=(Esperado(documento_id="afrodite:bolo"),),
        )
    ]


@given("uma API que responde que não encontrou a informação")
def api_que_recusa(cenario):
    _api_das_receitas(cenario, RespostaComFontes(texto=NAO_ENCONTREI, encontrou=False))


@given(parsers.parse('uma pergunta com o comportamento esperado "{comportamento}"'))
def pergunta_com_comportamento(cenario, comportamento):
    cenario["perguntas"] = [
        PerguntaDeAvaliacao(
            id="r50",
            pergunta="Quantas calorias tem um disco voador?",
            categoria="fora_da_base",
            comportamento=comportamento,
        )
    ]


@given(
    parsers.parse(
        'uma API que classifica a alegação como "{classificacao}" com {retornos:d} retorno para o "{destino}"'
    )
)
def api_da_verificacao(cenario, classificacao, retornos, destino):
    def etapa(agente, saida):
        return EtapaDaVerificacao(agente=agente, entrada={}, saida=saida, segundos=1.0)

    historico = (
        etapa(No.ANALYSIS, {"classificacao": classificacao, "citacoes": []}),
        etapa(
            No.VALIDATION,
            {"aprovado": False, "motivos": ["refazer"], "retornar_para": destino},
        ),
        etapa(No.ANALYSIS, {"classificacao": classificacao, "citacoes": ["t1"]}),
        etapa(No.VALIDATION, {"aprovado": True, "motivos": [], "retornar_para": None}),
    )

    class Orquestrador:
        def executar(self, alegacao, perfil):
            return ResultadoDaVerificacao(
                veredito=Veredito(
                    classificacao=ClassificacaoDaAlegacao(classificacao),
                    mensagem="Em parte.",
                    aprovado_pela_validacao=True,
                ),
                historico=historico,
                retornos=retornos,
                estado=None,
            )

    app.dependency_overrides[obter_verificar_alegacao] = Orquestrador
    cenario["enviar"] = _enviar_pelo_cliente(cenario, "/api/v1/verificacoes")


@given(parsers.parse('um caso com a classificação esperada "{esperada}"'))
def caso_esperado(cenario, esperada):
    cenario["caso"] = CasoDeVerificacao(
        "v07", "A pandemia aumentou a fome", ClassificacaoDaAlegacao(esperada)
    )


@given(parsers.parse("uma execução da avaliação pela API com {quantas:d} perguntas"))
def execucao_com_perguntas(cenario, quantas):
    api_que_recusa(cenario)
    cenario["perguntas"] = [
        PerguntaDeAvaliacao(id=f"r{n}", pergunta=f"Pergunta {n}?", categoria="c")
        for n in range(quantas)
    ]


@given("uma URL de API que não responde")
def api_fora_do_ar(cenario):
    cenario["url"] = "http://127.0.0.1:9"


@given(
    parsers.parse('um PDF "{nome}" na base de evidências sem entrada no fontes.json')
)
def pdf_sem_entrada(cenario, nome, tmp_path, monkeypatch):
    base = tmp_path / "base"
    (base / "orientacao-alimentar").mkdir(parents=True)
    (base / "artigos-cientificos").mkdir()
    (base / "evidencias-licencas").mkdir()
    (base / "orientacao-alimentar" / "guia.pdf").write_bytes(b"%PDF")
    (base / "artigos-cientificos" / nome).write_bytes(b"%PDF")
    (base / "evidencias-licencas" / "licencas.md").write_text(LICENCAS["licencas.md"])
    (base / "fontes.json").write_text(json.dumps({"fontes": [FONTE]}))
    casos = tmp_path / "casos.json"
    casos.write_text(
        json.dumps(
            {
                "casos": [
                    {"id": "v1", "alegacao": "A", "classificacao_esperada": c}
                    for c in ("reciclada", "parcial", "nova")
                ]
            }
        )
    )
    from qdrant_client import QdrantClient

    monkeypatch.setattr(
        "qdrant_client.QdrantClient", lambda **_: QdrantClient(":memory:")
    )
    cenario["comando"] = argparse.Namespace(casos=casos, base=base, saida=None)
    cenario["arquivo"] = f"artigos-cientificos/{nome}"


@given("o fontes.json completo e nenhum PDF na máquina")
def manifesto_sem_pdfs(cenario):
    cenario["conferir"] = lambda: conferir_manifesto([FONTE], LICENCAS, set())


@given(
    parsers.parse('uma pergunta com o comportamento "{comportamento}" e sem esperados')
)
def pergunta_sem_gabarito(cenario, comportamento):
    cenario["conferir"] = lambda: conferir_perguntas(
        [{"id": "r09", "pergunta": "Bolo?", "comportamento": comportamento}]
    )


@given(parsers.parse("um manifesto de indexação com {trechos:d} trechos"))
def manifesto_de_indexacao(cenario, trechos):
    cenario["trechos"] = trechos


@given(parsers.parse("a coleção do Qdrant com {pontos:d} pontos"))
def colecao_com_pontos(cenario, pontos):
    cenario["conferir"] = lambda: conferir_contagem(
        "base_conhecimento_e5", pontos, cenario["trechos"]
    )


@given(parsers.parse("um resultado com {quantas:d} perguntas na sessão da execução"))
def resultado_com_perguntas(cenario, quantas):
    cenario["id_por_texto"] = {f"Pergunta {n}?": f"r{n}" for n in range(1, quantas + 1)}


@given(parsers.parse("o juiz deu notas de fidelidade a {quantas:d} delas"))
def juiz_deu_notas(cenario, quantas):
    observacoes = [
        SimpleNamespace(trace_id=f"t{n}", input=json.dumps({"pergunta": texto}))
        for n, texto in enumerate(cenario["id_por_texto"], start=1)
    ]
    notas = [
        SimpleNamespace(trace_id=f"t{n}", name="fidelidade", value=v, comment=None)
        for n, v in zip(range(1, quantas + 1), (1.0, 0.5, 0.0), strict=False)
    ]
    pagina = lambda dados: SimpleNamespace(
        data=dados, meta=SimpleNamespace(cursor=None)
    )
    cenario["cliente"] = SimpleNamespace(
        api=SimpleNamespace(
            observations=SimpleNamespace(get_many=lambda **f: pagina(observacoes)),
            scores=SimpleNamespace(get_many=lambda **f: pagina(notas)),
        ),
        get_trace_url=lambda trace_id: None,
    )


# --- quando -----------------------------------------------------------------------------


@when("a avaliação das receitas roda pela API")
def avaliacao_das_receitas(cenario):
    responder = ResponderPelaApi(
        cenario.get("url", "http://teste"),
        sessao=SESSAO,
        enviar=cenario.get("enviar"),
        tempo_limite=2,
    )
    try:
        cenario["resultados"] = [
            avaliar_pergunta(p, responder.responder) for p in cenario["perguntas"]
        ]
    except ApiIndisponivel as erro:
        cenario["erro"] = str(erro)
        return
    cenario["execucao"] = {"caminho": "api", "sessao": responder.sessao}


@when("a avaliação da verificação roda pela API")
def avaliacao_da_verificacao(cenario):
    pela_api = VerificarPelaApi("http://teste", sessao=SESSAO, enviar=cenario["enviar"])
    cenario["caso_avaliado"] = pela_api.avaliar_caso(cenario["caso"])


@when("a avaliação roda")
def avaliacao_roda(cenario):
    avaliacao_das_receitas(cenario)


@when("a conferência de dados roda")
def conferencia_roda(cenario, capsys):
    if "comando" in cenario:
        from economia.verificacao.cli import comando_conferir_dados

        with pytest.raises(SystemExit) as saida:
            comando_conferir_dados(cenario["comando"])
        cenario["codigo"] = saida.value.code
        cenario["texto"] = capsys.readouterr().out
        return
    cenario["conferencia"] = cenario["conferir"]()


@when("a coleta das notas termina no tempo limite")
def coleta_das_notas(cenario):
    tempos = iter([0.0, 1000.0])
    cenario["notas"] = coletar(
        LeitorDeNotas(cenario["cliente"]),
        SESSAO,
        "miau-ricio.pergunta",
        "pergunta",
        cenario["id_por_texto"],
        ["fidelidade"],
        tempo_limite=900,
        dormir=lambda s: None,
        relogio=lambda: next(tempos),
    )


# --- então ------------------------------------------------------------------------------


@then(parsers.parse('o comportamento obtido é "{comportamento}"'))
def comportamento_obtido(cenario, comportamento):
    assert cenario["resultados"][0].obtido == comportamento


@then("a fonte esperada foi citada")
def fonte_citada(cenario):
    assert cenario["resultados"][0].fonte_esperada is True


@then(parsers.parse("o Hit@5 é {hit:d}"))
def hit(cenario, hit):
    assert cenario["resultados"][0].hit == hit


@then('o resultado grava o caminho "api" e a sessão da execução')
def grava_caminho_e_sessao(cenario):
    assert cenario["execucao"] == {"caminho": "api", "sessao": SESSAO}


@then("a pergunta conta como recusa correta")
def recusa_correta(cenario):
    assert resumir_respostas(cenario["resultados"]).recusa_correta == 1.0


@then("o caso acerta a classificação")
def caso_acerta(cenario):
    assert cenario["caso_avaliado"].acertou


@then(parsers.parse('o caso registra {retornos:d} retorno para o "{destino}"'))
def caso_registra_retorno(cenario, retornos, destino):
    caso = cenario["caso_avaliado"]
    assert (caso.retornos, caso.destinos) == (retornos, (destino,) * retornos)


@then(parsers.parse("as {quantas:d} requisições levam o mesmo cabeçalho X-Conversa"))
def mesma_sessao(cenario, quantas):
    assert [c["X-Conversa"] for c in cenario["cabecalhos"]] == [SESSAO] * quantas


@then("a avaliação termina com erro dizendo que a API não respondeu")
def erro_claro(cenario):
    assert "não respondeu" in cenario["erro"]


@then(parsers.parse('a conferência aponta o arquivo "{nome}" sem entrada no manifesto'))
def aponta_sem_entrada(cenario, nome):
    assert f"| sem_entrada | {cenario['arquivo']} |" in cenario["texto"]
    assert nome in cenario["arquivo"]


@then("o comando sai com código diferente de zero")
def codigo_diferente_de_zero(cenario):
    assert cenario["codigo"] not in (0, None)


@then(parsers.parse('a conferência avisa para rodar "{comando}"'))
def avisa_dvc_pull(cenario, comando):
    assert any(comando in aviso for aviso in cenario["conferencia"].avisos)


@then("não aponta problema")
def sem_problema(cenario):
    assert cenario["conferencia"].ok


@then("a conferência aponta a pergunta sem gabarito")
def aponta_sem_gabarito(cenario):
    assert [(p.tipo, p.item) for p in cenario["conferencia"].problemas] == [
        ("sem_gabarito", "r09")
    ]


@then(parsers.parse("a conferência aponta a diferença de {diferenca:d} trechos"))
def aponta_diferenca(cenario, diferenca):
    [problema] = cenario["conferencia"].problemas
    assert f"{diferenca} trechos a menos" in problema.detalhe


@then(parsers.parse("o resultado grava a média de fidelidade das {quantas:d} notas"))
def media_das_notas(cenario, quantas):
    assert cenario["notas"].julgados["fidelidade"] == quantas
    assert cenario["notas"].medias["fidelidade"] == 0.75


@then(parsers.parse("registra {quantas:d} pergunta sem nota"))
def sem_nota(cenario, quantas):
    assert len(cenario["notas"].sem_nota["fidelidade"]) == quantas
