"""Passos dos cenários do chat da Mia (specs/sem-issue-chat-da-mia/cenarios.feature).

Os agentes e a memória são dublês; a rota é exercitada pelo TestClient, com o SSE lido
evento por evento.
"""

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from economia.api import conversas
from economia.api.app import app
from economia.conversa.aplicacao.conversar_com_mia import (
    AVISO_DE_REVISAO,
    AVISO_SEM_APROVACAO,
    TEXTO_DA_LEITURA_DEMORADA,
    TEXTO_SEM_FONTE,
    ConversarComMia,
)
from tests.api.test_conversas import ler_eventos
from tests.conversa.dubles import MemoriaEmDicionario, MiauRicio, Recibaldo, Verificador

scenarios("sem-issue-chat-da-mia/cenarios.feature")


@pytest.fixture
def contexto(monkeypatch):
    estado = {
        "memoria": MemoriaEmDicionario(),
        "miauricio": MiauRicio(),
        "verificador": Verificador(),
        "recibaldo": Recibaldo(),
        "espera": 150.0,
    }

    def montar():
        return ConversarComMia(
            estado["memoria"],
            estado["miauricio"],
            estado["verificador"],
            estado["recibaldo"],
            espera_maxima_s=estado["espera"],
            esperar=lambda s: None,
        )

    async def preparar(arquivo, pergunta, identificador):
        return {"documento_id": "doc-1", "pergunta": pergunta, "tipo": "imagem"}

    monkeypatch.setattr(conversas, "preparar_documento", preparar)
    app.dependency_overrides[conversas.obter_conversa] = montar
    with TestClient(app) as cliente:
        estado["cliente"] = cliente
        yield estado
    app.dependency_overrides.clear()


def _enviar(contexto, texto, foto=False, conversa=None):
    arquivos = (
        {"arquivo": ("nota.jpg", b"\xff\xd8\xff\xd9", "image/jpeg")} if foto else None
    )
    resposta = contexto["cliente"].post(
        f"/api/v1/conversas/{conversa or contexto['conversa']}/mensagens",
        data={"texto": texto},
        files=arquivos,
    )
    contexto["resposta"] = resposta
    contexto["eventos"] = (
        ler_eventos(resposta.text) if resposta.status_code == 200 else []
    )


def _eventos(contexto, nome):
    return [dados for n, dados in contexto["eventos"] if n == nome]


def _texto(contexto):
    return "\n\n".join(_eventos(contexto, "texto"))


@given("uma conversa aberta com a Mia")
def conversa_aberta(contexto):
    contexto["conversa"] = contexto["cliente"].post("/api/v1/conversas").json()["id"]


@given(parsers.parse('que a conversa já tem um recibo lido com "{a}" e "{b}"'))
def recibo_lido(contexto, a, b):
    contexto["recibaldo"].alimentos = [a, b]
    _enviar(contexto, "Quanto deu?", foto=True)


@given("que o Miau-ricio só encontra receita na segunda tentativa")
def segunda_tentativa(contexto):
    contexto["miauricio"].encontra_na = len(contexto["miauricio"].perguntas) + 2


@given("que o Miau-ricio diz que encontrou a resposta, mas sem nenhuma fonte")
def sem_fonte(contexto):
    contexto["miauricio"].fontes = False


@given("que a verificação não aprovou a análise")
def nao_aprovou(contexto):
    contexto["verificador"].aprovado = False


@given("que a leitura do recibo terminou com itens a conferir")
def itens_a_conferir(contexto):
    contexto["recibaldo"].status_final = "revisao_pendente"


@given("que a leitura do recibo não termina no tempo de espera")
def leitura_demorada(contexto):
    contexto["recibaldo"].consultas_ate_ler = 10**6
    contexto["espera"] = 0.0


@when(parsers.parse('eu escrevo "{texto}"'))
def escrevo(contexto, texto):
    _enviar(contexto, texto)


@when(parsers.parse('eu envio a foto de um recibo com o texto "{texto}"'))
def envio_foto(contexto, texto):
    _enviar(contexto, texto, foto=True)


@when("eu envio uma mensagem sem texto e sem arquivo")
def mensagem_vazia(contexto):
    _enviar(contexto, "")


@when("eu escrevo numa conversa que não existe")
def conversa_que_nao_existe(contexto):
    _enviar(contexto, "oi", conversa="nao-existe")


@then(parsers.parse('a Mia aciona o "{agente}" com a intenção "{intencao}"'))
@then(parsers.parse('a Mia aciona a "{agente}" com a intenção "{intencao}"'))
def aciona(contexto, agente, intencao):
    assert _eventos(contexto, "agente") == [{"agente": agente, "intencao": intencao}]


@then("a resposta traz o texto do Miau-ricio com as fontes")
def texto_do_miauricio(contexto):
    assert "bolo de banana" in _texto(contexto)
    assert _eventos(contexto, "blocos")[0]["receitas"]["fontes"]


@then(parsers.parse('a verificação recebe só "{alegacao}"'))
def verificacao_recebe(contexto, alegacao):
    assert contexto["verificador"].alegacoes == [alegacao]


@then("a resposta traz o veredito")
def traz_veredito(contexto):
    assert _eventos(contexto, "blocos")[0]["veredito"]["veredito"]["classificacao"]


@then("a resposta diz que ainda não consigo mostrar os gastos")
def sem_gastos(contexto):
    assert "Ainda não consigo mostrar os seus gastos" in _texto(contexto)


@then("a Mia avisa que a leitura começou")
def leitura_comecou(contexto):
    assert _eventos(contexto, "tarefa") == [{"id": "doc-1"}]


@then("a resposta só chega quando a leitura termina, com a nota lida")
def resposta_depois_da_leitura(contexto):
    nomes = [n for n, _ in contexto["eventos"]]
    assert nomes.index("tarefa") < nomes.index("texto")
    assert _eventos(contexto, "blocos")[0]["documento"]["status"] == "concluido"
    assert contexto["recibaldo"].consultas >= 2


@then(parsers.parse('o Miau-ricio recebe a pergunta com "{a}" e "{b}"'))
def pergunta_com_alimentos(contexto, a, b):
    assert contexto["miauricio"].perguntas[-1] == (
        f"Que receita posso fazer com {a} e {b}?"
    )


@then(parsers.parse('o Miau-ricio recebe primeiro "{a}" e "{b}" e depois só "{c}"'))
def tentativas(contexto, a, b, c):
    assert contexto["miauricio"].perguntas[-2:] == [
        f"Que receita posso fazer com {a} e {b}?",
        f"Que receita posso fazer com {c}?",
    ]


@then("a Mia diz que não encontrou uma resposta com fonte")
def diz_que_nao_encontrou(contexto):
    assert _texto(contexto) == TEXTO_SEM_FONTE


@then("o texto do Miau-ricio não é mostrado")
def texto_nao_mostrado(contexto):
    assert "bolo de banana" not in _texto(contexto)


@then("a resposta traz o aviso de que não foi possível concluir")
def aviso_sem_aprovacao(contexto):
    assert _eventos(contexto, "blocos")[0]["aviso"] == AVISO_SEM_APROVACAO


@then("a resposta traz o aviso de revisão")
def aviso_de_revisao(contexto):
    assert _eventos(contexto, "blocos")[0]["aviso"] == AVISO_DE_REVISAO


@then("a Mia avisa que a leitura continua e manda acompanhar na tela Recibo")
def leitura_continua(contexto):
    assert _texto(contexto) == TEXTO_DA_LEITURA_DEMORADA


@then(
    parsers.parse(
        'a memória da conversa tem a minha mensagem e a resposta do "{agente}"'
    )
)
def memoria_da_conversa(contexto, agente):
    mensagens = contexto["memoria"].dados[contexto["conversa"]]["mensagens"]
    assert [m["quem"] for m in mensagens] == ["pessoa", agente]


@then(parsers.parse("a API responde {status:d}"))
def api_responde(contexto, status):
    assert contexto["resposta"].status_code == status
