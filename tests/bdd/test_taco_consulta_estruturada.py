"""Passos dos cenários da spec 22 (specs/22-taco-consulta-estruturada/cenarios.feature).

O catálogo é o CSV real da TACO. A busca na base de conhecimento e o LLM são dublês que
registram as chamadas: os cenários conferem que a pergunta nutricional não passa por eles.
"""

from pytest_bdd import given, parsers, scenario, then, when

from economia.receitas.aplicacao.consultar_nutricao import (
    NAO_ENCONTREI_NA_TACO,
    ConsultarInformacaoNutricional,
)
from economia.receitas.aplicacao.responder_pergunta import ResponderPergunta
from economia.receitas.dominio.nutricao import FONTE_TACO
from economia.receitas.infraestrutura.catalogo_taco import CatalogoTaco

FEATURE = "22-taco-consulta-estruturada/cenarios.feature"


@scenario(FEATURE, "Pergunta de calorias responde com o valor da TACO e a fonte")
def test_calorias_com_fonte():
    pass


@scenario(FEATURE, "O valor que o RAG errava sai certo")
def test_valor_que_o_rag_errava():
    pass


@scenario(FEATURE, "Pedido geral traz os nutrientes principais")
def test_pedido_geral():
    pass


@scenario(FEATURE, "Traço e não analisado não viram zero")
def test_traco_e_nao_analisado():
    pass


@scenario(FEATURE, "Pergunta vaga lista as outras versões do alimento")
def test_pergunta_vaga():
    pass


@scenario(FEATURE, "Alimento fora da TACO não vira estimativa do LLM")
def test_fora_da_taco():
    pass


@scenario(FEATURE, "Pergunta que não é nutricional segue para o RAG")
def test_nao_nutricional():
    pass


class GeradorQueRegistra:
    nome, dimensao = "falso", 2

    def __init__(self):
        self.perguntas = []

    def gerar_para_pergunta(self, pergunta):
        self.perguntas.append(pergunta)
        return [1.0, 0.0]


class RepositorioVazio:
    def buscar(self, vetor, limite, tipo=None):
        return []


class LLMQueRegistra:
    def __init__(self):
        self.chamadas = 0

    def gerar(self, sistema, mensagem):
        self.chamadas += 1
        return "texto do LLM [1]"

    def gerar_json(self, sistema, mensagem, esquema):
        self.chamadas += 1
        return {}


@given("o catálogo nutricional da TACO", target_fixture="contexto")
def catalogo():
    gerador, llm = GeradorQueRegistra(), LLMQueRegistra()
    caso = ResponderPergunta(
        gerador,
        RepositorioVazio(),
        llm,
        "sistema",
        limiar=0.8,
        consulta_nutricional=ConsultarInformacaoNutricional(CatalogoTaco()),
    )
    return {"caso": caso, "gerador": gerador, "llm": llm}


@when(parsers.parse('a pessoa perguntar "{pergunta}"'))
def perguntar(contexto, pergunta):
    contexto["resposta"] = contexto["caso"].responder(pergunta)


@then(parsers.parse('a resposta deve usar o alimento "{descricao}"'))
def usa_o_alimento(contexto, descricao):
    (usado,) = contexto["resposta"].trechos
    assert usado.trecho.texto == descricao


@then(parsers.parse('o texto deve conter "{trecho}"'))
def texto_contem(contexto, trecho):
    assert trecho in contexto["resposta"].texto


@then(parsers.parse('o texto não deve conter "{trecho}"'))
def texto_nao_contem(contexto, trecho):
    assert trecho not in contexto["resposta"].texto


@then("a resposta deve citar a TACO como fonte")
def cita_a_taco(contexto):
    assert contexto["resposta"].fontes == (FONTE_TACO,)
    assert "[1]" in contexto["resposta"].texto


@then("o LLM não deve ser chamado")
def llm_nao_chamado(contexto):
    assert contexto["llm"].chamadas == 0


@then("a resposta deve dizer que não encontrou o alimento na TACO")
def nao_encontrou(contexto):
    assert not contexto["resposta"].encontrou
    assert contexto["resposta"].texto == NAO_ENCONTREI_NA_TACO


@then("a busca na base de conhecimento não deve ser feita")
def sem_busca(contexto):
    assert contexto["gerador"].perguntas == []


@then("a busca na base de conhecimento deve ser feita")
def com_busca(contexto):
    assert contexto["gerador"].perguntas
