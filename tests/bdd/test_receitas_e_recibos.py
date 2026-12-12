"""Passos dos cenários de specs/186-receitas-e-recibos.

O Recibaldo, a Mia e a busca rodam com o código de verdade; o Miau-ricio, o banco, a fila e
os sites de receitas são falsos.
"""

from dataclasses import replace
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from economia.api.app import app, para_a_api
from economia.api.avaliacoes import obter_avaliar_resposta
from economia.api.buscas_de_receitas import obter_buscar_receitas
from economia.api.consentimento import obter_gerir_consentimento
from economia.conversa.aplicacao.consentimento import GerirConsentimento
from economia.conversa.aplicacao.conversar_com_mia import (
    TEXTO_SEM_RECIBO,
    ConversarComMia,
)
from economia.conversa.dominio.avaliacao_da_pessoa import (
    AgenteAvaliado,
    AvaliacaoDaPessoa,
)
from economia.conversa.dominio.intencao import usa_o_ultimo_recibo
from economia.leitura_documentos.aplicacao.ler_nota_fiscal import (
    aplicar_revisao,
    perguntas_de_receita_do_recibo,
)
from economia.leitura_documentos.dominio.classificacao import (
    classificar,
    nome_generico,
)
from economia.leitura_documentos.dominio.nota_fiscal import ItemDaNota, NotaLida
from economia.receitas.aplicacao.busca_de_receitas import BuscarReceitas
from economia.receitas.dominio.modelos import (
    Fonte,
    RespostaComFontes,
    SugestaoDeReceita,
    TipoDeTrecho,
    Trecho,
    TrechoRecuperado,
)
from economia.receitas.dominio.receita_da_web import PaginaCandidata
from tests.bdd.test_feedback_e_llmops import ConsentimentosEmMemoria
from tests.conversa.dubles import MemoriaEmDicionario, MiauRicio, Recibaldo, Verificador
from tests.receitas.test_busca_de_receitas import (
    Buscador,
    Catalogo,
    Fila,
    Leitor,
    Repositorio,
)

scenarios("186-receitas-e-recibos/cenarios.feature")

PESSOA = "6f1c2d3e-4b5a-4c6d-8e7f-9a0b1c2d3e4f"
OUTRA_PESSOA = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"


@pytest.fixture
def cenario():
    yield {}
    app.dependency_overrides.clear()


# --- Recibaldo -------------------------------------------------------------------------


@given(parsers.parse('uma nota com o item "{descricao}"'))
def nota_com_item(cenario, descricao):
    cenario["nota"] = NotaLida(
        itens=[ItemDaNota(descricao, valor_total_centavos=500)], total_centavos=500
    )


@when("o Recibaldo classifica a nota")
def classifica(cenario):
    classificar(cenario["nota"])


def _item(cenario, descricao):
    return next(i for i in cenario["nota"].itens if i.descricao == descricao)


@then(parsers.parse('o item "{descricao}" é alimento'))
def e_alimento(cenario, descricao):
    assert _item(cenario, descricao).alimento is True


@then(parsers.parse('o item "{descricao}" não é alimento'))
def nao_e_alimento(cenario, descricao):
    assert _item(cenario, descricao).alimento is False


@then(parsers.parse('o nome do alimento para a receita é "{nome}"'))
def nome_para_a_receita(cenario, nome):
    assert nome_generico(cenario["nota"].itens[0].descricao) == nome


@given(parsers.parse('uma nota lida com o item "{descricao}" que não é alimento'))
def nota_sem_alimento(cenario, descricao):
    cenario["nota"] = NotaLida(
        itens=[ItemDaNota(descricao, valor_total_centavos=500, alimento=False)],
        total_centavos=500,
    )


@given(parsers.parse('uma nota lida com o item "{descricao}" que é alimento'))
def nota_com_alimento(cenario, descricao):
    cenario["nota"] = NotaLida(
        itens=[ItemDaNota(descricao, valor_total_centavos=500, alimento=True)],
        total_centavos=500,
    )


def _marcar(cenario, indice, alimento):
    cenario["nota"], cenario["aprovados"] = aplicar_revisao(
        cenario["nota"], [{"indice": indice, "acao": "confirmar", "alimento": alimento}]
    )


@when(parsers.parse("a pessoa marca o item {indice:d} como alimento na revisão"))
def marca(cenario, indice):
    _marcar(cenario, indice, True)


@when(parsers.parse("a pessoa desmarca o item {indice:d} como alimento na revisão"))
def desmarca(cenario, indice):
    _marcar(cenario, indice, False)


@then("a revisão aprova alimentos para a receita")
def aprova(cenario):
    assert cenario["aprovados"] is True


# --- Mia -------------------------------------------------------------------------------


@when(parsers.parse('a pessoa escreve "{texto}"'))
def escreve(cenario, texto):
    cenario["texto"] = texto


@then("a Mia usa o último recibo")
def usa_recibo(cenario):
    assert usa_o_ultimo_recibo(cenario["texto"])


def _mia(recibaldo):
    mia = ConversarComMia(
        MemoriaEmDicionario(),
        MiauRicio(),
        Verificador(),
        recibaldo,
        esperar=lambda s: None,
    )
    return mia, mia.criar_conversa()


@given(parsers.parse('uma conversa com uma nota lida com "{a}" e "{b}"'))
def conversa_com_nota(cenario, a, b):
    itens = [{"descricao": a, "alimento": True}, {"descricao": b, "alimento": False}]
    mia, conversa = _mia(Recibaldo(itens=itens))
    list(mia.responder(conversa, "", {}, None))
    cenario.update(mia=mia, conversa=conversa)


@given("uma conversa sem nota")
def conversa_sem_nota(cenario):
    mia, conversa = _mia(Recibaldo())
    cenario.update(mia=mia, conversa=conversa)


@when(parsers.parse('a pessoa pergunta "{texto}"'))
def pergunta(cenario, texto):
    cenario["eventos"] = list(
        cenario["mia"].responder(cenario["conversa"], texto, None, None)
    )


def _texto(cenario):
    return "\n".join(e.dados for e in cenario["eventos"] if e.nome == "texto")


@then(parsers.parse('a intenção é "{intencao}"'))
def intencao(cenario, intencao):
    assert cenario["eventos"][0].dados["intencao"] == intencao


@then(parsers.parse('a resposta lista "{a}" e "{b}"'))
def lista(cenario, a, b):
    assert a in _texto(cenario) and b in _texto(cenario)


@then("a resposta pede a foto do recibo")
def pede_foto(cenario):
    assert _texto(cenario) == TEXTO_SEM_RECIBO


@given(parsers.parse('os alimentos da nota "{alimentos}"'))
def alimentos_da_nota(cenario, alimentos):
    cenario["alimentos"] = [a.strip() for a in alimentos.split(",")]


@when(parsers.parse('a pessoa pede "{texto}"'))
def pede(cenario, texto):
    cenario["perguntas"] = perguntas_de_receita_do_recibo(texto, cenario["alimentos"])


@then(parsers.parse('a busca de receitas usa só "{alimento}"'))
def usa_so(cenario, alimento):
    assert cenario["perguntas"][0] == f"Que receita posso fazer com {alimento}?"


# --- Miau-ricio ------------------------------------------------------------------------


@given(
    parsers.parse(
        'uma resposta do Miau-ricio que cita a receita "{titulo}" como fonte {numero:d}'
    )
)
def resposta_que_cita(cenario, titulo, numero):
    trecho = Trecho(
        id="loucura",
        tipo=TipoDeTrecho.RECEITA,
        documento_id="loucura",
        titulo=titulo,
        texto="t",
        conteudo=f"# {titulo}\nIngredientes:\n- manga\n- gelo\n\nModo de preparo:\nBata.",
        fonte=Fonte(titulo="afrodite.json", instituicao="GitHub"),
        ingredientes=("manga", "gelo"),
    )
    recuperado = TrechoRecuperado(trecho, 0.9)
    cenario["resposta"] = RespostaComFontes(
        texto=f"Faça a {titulo} [{numero}].",
        encontrou=True,
        trechos=(recuperado,),
        fontes=(trecho.fonte,),
        receitas_citadas=(SugestaoDeReceita(recuperado, ("manga",), ("gelo",)),),
    )


@when("a resposta vai para a API")
def vai_para_a_api(cenario):
    cenario["saida"] = para_a_api(cenario["resposta"], 1.0)


@then(
    parsers.parse(
        'a receita "{titulo}" vem com o número {numero:d}, o texto completo e o que falta'
    )
)
def receita_completa(cenario, titulo, numero):
    [receita] = cenario["saida"].receitas
    assert (receita.titulo, receita.numero) == (titulo, numero)
    assert "Modo de preparo:" in receita.receita and "# " not in receita.receita
    assert receita.faltam == ["gelo"]


# --- 👎 e busca de receitas -----------------------------------------------------------


class AvaliacaoFalsa:
    def __init__(self, pergunta):
        self.pergunta = pergunta

    def executar(self, id_da_resposta, pessoa, util, motivo=None, comentario=None):
        return AvaliacaoDaPessoa(
            id_da_resposta=id_da_resposta,
            pessoa=pessoa,
            agente=AgenteAvaliado.MIAU_RICIO,
            pergunta=self.pergunta,
            util=util,
            motivo=None,
            comentario=comentario,
        )


@given(parsers.parse('uma resposta do Miau-ricio para "{pergunta}"'))
def resposta_para(cenario, pergunta):
    fila = Fila()
    caso = BuscarReceitas(Repositorio(), Catalogo(), fila)
    app.dependency_overrides[obter_avaliar_resposta] = lambda: AvaliacaoFalsa(pergunta)
    app.dependency_overrides[obter_buscar_receitas] = lambda: caso
    app.dependency_overrides[obter_gerir_consentimento] = lambda: GerirConsentimento(
        ConsentimentosEmMemoria()
    )
    cenario.update(fila=fila, caso=caso)


@when("a pessoa avalia a resposta com 👎")
def avalia_mal(cenario):
    resposta = TestClient(app).post(
        "/api/v1/respostas/r-1/avaliacao",
        json={"util": False},
        headers={"X-Identificador-Anonimo": PESSOA},
    )
    assert resposta.status_code == 200
    cenario["busca"] = resposta.json()["busca_de_receitas"]


@then(parsers.parse('uma busca de receitas é aberta com os alimentos "{alimentos}"'))
def busca_aberta(cenario, alimentos):
    assert cenario["busca"]["alimentos"] == [a.strip() for a in alimentos.split(",")]
    assert cenario["busca"]["situacao"] == "buscando"


@then(parsers.parse('a busca vai para a fila "{fila}"'))
def vai_para_a_fila(cenario, fila):
    # a fila RQ de verdade é a `fila_retreino` da configuração (FilaDeBuscasRQ)
    from economia.compartilhado.configuracao import obter_configuracao

    assert obter_configuracao().fila_retreino == fila
    assert cenario["fila"].ids == [cenario["busca"]["id"]]


@then("nenhuma busca de receitas é aberta")
def nenhuma_busca(cenario):
    assert cenario["busca"] is None
    assert cenario["fila"].ids == []


@given(parsers.parse('uma busca de receitas aberta com o alimento "{alimento}"'))
def busca_com_alimento(cenario, alimento):
    caso = BuscarReceitas(Repositorio(), Catalogo())
    cenario.update(caso=caso, busca=caso.abrir(PESSOA, f"receita com {alimento}"))


@given(parsers.parse('um site que devolve uma receita de "{titulo}"'))
def site_com_receita(cenario, titulo):
    cenario["buscador"] = Buscador(
        [
            PaginaCandidata(
                url="https://vitat.com.br/x/", alimentos=("melão",), titulo=titulo
            )
        ]
    )


@given("nenhum site devolve receitas")
def sem_sites(cenario):
    cenario["buscador"] = Buscador()


@when("o worker roda a busca")
def roda_busca(cenario):
    cenario["concluida"] = cenario["caso"].executar(
        cenario["busca"].id, cenario["buscador"], Leitor()
    )


@then(parsers.parse('a busca fica "{situacao}" com a receita "{titulo}"'))
def concluida_com(cenario, situacao, titulo):
    assert cenario["concluida"].situacao.value == situacao
    assert [r["titulo"] for r in cenario["concluida"].receitas] == [titulo]


@then(parsers.parse('a busca fica "{situacao}"'))
def fica(cenario, situacao):
    assert cenario["concluida"].situacao.value == situacao


@given("uma busca concluída da pessoa A e uma da pessoa B")
def duas_buscas(cenario):
    repositorio = Repositorio()
    caso = BuscarReceitas(repositorio, Catalogo())
    agora = datetime.now(UTC)
    a = caso.abrir(PESSOA, "receita com melão")
    caso.abrir(OUTRA_PESSOA, "receita com banana")
    repositorio.gravar_resultado(replace(a, criada_em=agora))
    cenario.update(caso=caso, minha=a)


@when("a pessoa A lista as buscas")
def lista_buscas(cenario):
    cenario["lista"] = cenario["caso"].listar(PESSOA)


@then("ela vê só a própria busca")
def ve_so_a_propria(cenario):
    assert [b.id for b in cenario["lista"]] == [cenario["minha"].id]
