"""Rotas do chat da Mia (spec sem-issue-chat-da-mia): conversa, mensagens e SSE."""

import json

import pytest
from fastapi.testclient import TestClient

from economia.api import conversas
from economia.api.app import app
from economia.conversa.aplicacao.conversar_com_mia import ConversarComMia
from tests.conversa.dubles import MemoriaEmDicionario, MiauRicio, Recibaldo, Verificador

PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"


def ler_eventos(texto: str) -> list[tuple[str, object]]:
    eventos = []
    for bloco in texto.strip().split("\n\n"):
        nome = dados = None
        for linha in bloco.split("\n"):
            if linha.startswith("event: "):
                nome = linha[7:]
            elif linha.startswith("data: "):
                dados = json.loads(linha[6:])
        eventos.append((nome, dados))
    return eventos


@pytest.fixture
def api(monkeypatch):
    agentes = {
        "memoria": MemoriaEmDicionario(),
        "miauricio": MiauRicio(),
        "verificador": Verificador(),
        "recibaldo": Recibaldo(),
    }
    mia = ConversarComMia(**agentes, esperar=lambda s: None)
    preparados = []

    async def preparar(arquivo, pergunta, identificador):
        preparados.append((arquivo.filename, pergunta, identificador))
        return {"documento_id": "doc-1", "pergunta": pergunta, "tipo": "imagem"}

    monkeypatch.setattr(conversas, "preparar_documento", preparar)
    app.dependency_overrides[conversas.obter_conversa] = lambda: mia
    with TestClient(app) as cliente:
        yield cliente, agentes, preparados
    app.dependency_overrides.clear()


def _nova(cliente) -> str:
    resposta = cliente.post("/api/v1/conversas")
    assert resposta.status_code == 201
    return resposta.json()["id"]


def test_mensagem_de_texto_responde_em_sse(api):
    cliente, agentes, _ = api
    conversa = _nova(cliente)
    resposta = cliente.post(
        f"/api/v1/conversas/{conversa}/mensagens",
        data={"texto": "O que fazer com banana madura?"},
    )
    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("text/event-stream")
    eventos = ler_eventos(resposta.text)
    assert [n for n, _ in eventos] == ["agente", "texto", "texto", "blocos", "fim"]
    assert eventos[0][1]["agente"] == "miauricio"
    assert agentes["miauricio"].perguntas == ["O que fazer com banana madura?"]


def test_foto_anexada_vai_ao_recibaldo(api):
    cliente, agentes, preparados = api
    conversa = _nova(cliente)
    resposta = cliente.post(
        f"/api/v1/conversas/{conversa}/mensagens",
        data={"texto": ""},
        files={"arquivo": ("nota.jpg", b"\xff\xd8\xff\xd9", "image/jpeg")},
        headers={"X-Identificador-Anonimo": PESSOA},
    )
    eventos = ler_eventos(resposta.text)
    assert eventos[0][1] == {"agente": "recibaldo", "intencao": "ler_recibo"}
    assert eventos[1] == ("tarefa", {"id": "doc-1"})
    assert preparados == [("nota.jpg", "O que tem nesta nota?", PESSOA)]
    assert agentes["recibaldo"].encaminhados[0][2] == PESSOA


def test_mensagem_vazia_conversa_inexistente_e_texto_longo(api):
    cliente, _, _ = api
    conversa = _nova(cliente)
    assert (
        cliente.post(f"/api/v1/conversas/{conversa}/mensagens", data={}).status_code
        == 400
    )
    assert (
        cliente.post(
            "/api/v1/conversas/nao-existe/mensagens", data={"texto": "oi"}
        ).json()["status"]
        == 404
    )
    assert (
        cliente.post(
            f"/api/v1/conversas/{conversa}/mensagens", data={"texto": "a" * 1001}
        ).status_code
        == 422
    )


def test_falha_de_um_agente_vira_evento_de_erro(api):
    cliente, agentes, _ = api

    def quebrar(pergunta):
        raise ConnectionError("Ollama fora do ar")

    agentes["miauricio"].responder = quebrar
    conversa = _nova(cliente)
    eventos = ler_eventos(
        cliente.post(
            f"/api/v1/conversas/{conversa}/mensagens",
            data={"texto": "Como guardar alface?"},
        ).text
    )
    assert [n for n, _ in eventos] == ["agente", "erro", "fim"]
    assert eventos[1][1]["status"] == 503


def test_adaptadores_dos_agentes(monkeypatch):
    from types import SimpleNamespace

    import economia.api.app as modulo_app
    from economia.api import dependencias, verificacoes

    monkeypatch.setattr(
        modulo_app,
        "obter_caso_de_uso",
        lambda: SimpleNamespace(responder=lambda p: f"resposta de {p}", limiar=0.8),
    )
    monkeypatch.setattr(
        modulo_app,
        "para_a_api",
        lambda r, s, limiar: SimpleNamespace(
            model_dump=lambda mode: {"texto": r, "limiar": limiar}
        ),
    )
    assert conversas.MiauRicioDaApi().responder("arroz") == {
        "texto": "resposta de arroz",
        "limiar": 0.8,
    }
    chamadas = []
    monkeypatch.setattr(
        dependencias,
        "obter_verificar_alegacao",
        lambda: SimpleNamespace(executar=lambda a, p: chamadas.append((a, p)) or "r"),
    )
    monkeypatch.setattr(
        verificacoes,
        "para_a_resposta",
        lambda r: SimpleNamespace(model_dump=lambda mode: {"veredito": r}),
    )
    assert conversas.VerificadorDaApi().verificar("x" * 600) == {"veredito": "r"}
    assert chamadas == [("x" * 500, "consumidor_geral")]

    estados = {"doc-1": {"status": "concluido", "alimentos": ["TOMATE ITALIA XG"]}}
    repositorio = SimpleNamespace(obter=lambda i: estados.get(i))
    encaminhados = []
    monkeypatch.setattr(conversas, "obter_repositorio_documentos", lambda: repositorio)
    monkeypatch.setattr(
        conversas,
        "obter_caso_encaminhar_documento",
        lambda r: SimpleNamespace(executar=encaminhados.append),
    )
    recibaldo = conversas.RecibaldoDaApi()
    assert (
        recibaldo.encaminhar({"documento_id": "doc-1"}, "Quanto deu?", None) == "doc-1"
    )
    assert encaminhados == [{"documento_id": "doc-1", "pergunta": "Quanto deu?"}]
    assert recibaldo.consultar("doc-1")["status"] == "concluido"
    assert recibaldo.consultar("outro") is None
    perguntas = recibaldo.perguntas_de_receita("doc-1", "com isso")
    assert perguntas[0] == "Que receita posso fazer com tomate?"
    assert recibaldo.perguntas_de_receita("outro", "com isso") == []


def test_conversa_real_monta_o_grafo(monkeypatch):
    monkeypatch.setattr(conversas, "_memoria", lambda: MemoriaEmDicionario())
    mia = conversas.obter_conversa()
    assert type(mia._orquestrador).__name__ == "GrafoDaMia"


def test_redis_fora_do_ar_ao_abrir_a_conversa(monkeypatch):
    class Quebrada:
        def criar(self):
            raise ConnectionError("Redis fora do ar")

    mia = ConversarComMia(Quebrada(), MiauRicio(), Verificador(), Recibaldo())
    app.dependency_overrides[conversas.obter_conversa] = lambda: mia
    try:
        with TestClient(app) as cliente:
            assert cliente.post("/api/v1/conversas").status_code == 503
    finally:
        app.dependency_overrides.clear()
