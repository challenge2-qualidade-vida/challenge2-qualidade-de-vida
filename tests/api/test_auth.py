import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from economia.api import auth
from economia.api.app import app
from economia.compartilhado.configuracao import obter_configuracao
from economia.conversa.infraestrutura.seguranca import (
    EmailIndisponivel,
    EnviadorDeEmailAusente,
    EnviadorDeEmailNoLog,
    EnviadorDeEmailSmtp,
)
from tests.bdd.test_feedback_e_llmops import _contas_em_memoria

PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"
CADASTRO = {"nome": "Ana", "email": "ana@exemplo.test", "senha": "senha-forte-1"}


@pytest.fixture
def estado():
    estado = {}
    _contas_em_memoria(estado)
    estado["cliente"] = TestClient(app)
    yield estado
    app.dependency_overrides.clear()


def _problema(resposta, status):
    assert resposta.status_code == status
    assert resposta.headers["content-type"].startswith("application/problem+json")
    return resposta.json()


def test_cadastro_repetido_e_invalido(estado):
    cliente = estado["cliente"]
    assert cliente.post("/api/v1/auth/cadastro", json=CADASTRO).status_code == 201

    assert (
        "Já existe"
        in _problema(cliente.post("/api/v1/auth/cadastro", json=CADASTRO), 409)[
            "detail"
        ]
    )
    _problema(
        cliente.post("/api/v1/auth/cadastro", json={**CADASTRO, "email": "x"}), 422
    )


def test_sem_email_configurado_o_cadastro_responde_503(estado, monkeypatch):
    def falhar(*args):
        raise EmailIndisponivel("sem SMTP")

    monkeypatch.setattr(estado["emails"], "enviar_verificacao", falhar)

    _problema(estado["cliente"].post("/api/v1/auth/cadastro", json=CADASTRO), 503)


def test_reenvio_responde_igual_com_ou_sem_conta(estado):
    cliente = estado["cliente"]
    cliente.post("/api/v1/auth/cadastro", json=CADASTRO)

    for email in ("ana@exemplo.test", "ninguem@exemplo.test"):
        resposta = cliente.post(
            "/api/v1/auth/reenviar-verificacao", json={"email": email}
        )
        assert resposta.status_code == 202


def test_link_invalido_volta_para_o_site_com_aviso(estado):
    resposta = estado["cliente"].get(
        "/api/v1/auth/verificar-email?token=velho", follow_redirects=False
    )

    assert resposta.status_code == 303
    assert resposta.headers["location"].endswith("/?email=link-invalido")


def test_sair_apaga_o_cookie(estado):
    resposta = estado["cliente"].post("/api/v1/auth/sair")

    assert resposta.status_code == 204
    assert 'economia_renovacao=""' in resposta.headers["set-cookie"]


def test_renovar_sem_cookie_e_401(estado):
    _problema(estado["cliente"].post("/api/v1/auth/renovar"), 401)


def test_token_de_acesso_mal_formado_nao_e_conta():
    assert auth.id_da_conta_logada("Basic abc") is None
    assert auth.id_da_conta_logada("Bearer nao-e-jwt") is None
    assert auth.id_da_conta_logada(None) is None


def test_fora_do_local_sem_segredo_o_login_fica_indisponivel(monkeypatch):
    monkeypatch.setenv("LANGFUSE_AMBIENTE", "producao")
    monkeypatch.delenv("JWT_SEGREDO", raising=False)
    obter_configuracao.cache_clear()
    auth.segredo_do_jwt.cache_clear()
    try:
        with pytest.raises(HTTPException) as erro:
            auth.segredo_do_jwt()
        assert erro.value.status_code == 503
        assert auth.id_da_conta_logada("Bearer a.b.c") is None
    finally:
        auth.segredo_do_jwt.cache_clear()


def test_escolha_do_envio_de_email(monkeypatch):
    def com(**variaveis):
        for nome, valor in variaveis.items():
            monkeypatch.setenv(nome, valor)
        obter_configuracao.cache_clear()
        return auth._enviador_de_email()

    # o .env de quem roda os testes pode ter um SMTP: o teste não depende dele
    assert isinstance(
        com(LANGFUSE_AMBIENTE="local", SMTP_HOST=""), EnviadorDeEmailNoLog
    )
    assert isinstance(com(LANGFUSE_AMBIENTE="producao"), EnviadorDeEmailAusente)
    assert isinstance(com(SMTP_HOST="smtp.exemplo.test"), EnviadorDeEmailSmtp)


def test_sem_as_chaves_do_google_a_rota_responde_503(estado, monkeypatch):
    import urllib.error

    from economia.conversa.infraestrutura.seguranca import VerificadorDoGoogleJwks
    from tests.bdd.test_feedback_e_llmops import CLIENT_ID, _token_do_google

    def sem_rede():
        raise urllib.error.URLError("CERTIFICATE_VERIFY_FAILED")

    caso = app.dependency_overrides[auth.obter_contas]()
    monkeypatch.setattr(caso, "_google", VerificadorDoGoogleJwks(CLIENT_ID, sem_rede))

    resposta = estado["cliente"].post(
        "/api/v1/auth/google",
        json={
            "id_token": _token_do_google(estado["chave_do_google"], "bia@exemplo.test")
        },
    )

    assert "indisponível" in _problema(resposta, 503)["detail"]


def _motivos(caplog, evento):
    return [
        (getattr(r, "metodo", None), r.motivo)
        for r in caplog.records
        if getattr(r, "evento", None) == evento
    ]


def test_motivo_de_cada_recusa_vai_para_o_log(estado, caplog):
    import logging

    from tests.bdd.test_feedback_e_llmops import _token_do_google

    cliente = estado["cliente"]
    entrar = {"email": "ana@exemplo.test", "senha": "senha-forte-1"}
    with caplog.at_level(logging.INFO, logger="economia.api.auth"):
        cliente.post("/api/v1/auth/login", json=entrar)
        cliente.post("/api/v1/auth/cadastro", json=CADASTRO)
        cliente.post("/api/v1/auth/login", json=entrar)
        cliente.post("/api/v1/auth/cadastro", json=CADASTRO)
        cliente.post("/api/v1/auth/cadastro", json={**CADASTRO, "senha": "curta"})
        _, link = estado["emails"].enviados[0]
        cliente.get(link.replace("http://testserver", ""), follow_redirects=False)
        cliente.post("/api/v1/auth/login", json={**entrar, "senha": "outra-senha-9"})
        cliente.post(
            "/api/v1/auth/google",
            json={
                "id_token": _token_do_google(
                    estado["chave_do_google"], "bia@exemplo.test", aud="outro"
                )
            },
        )
        cliente.post(
            "/api/v1/auth/google",
            json={
                "id_token": _token_do_google(
                    estado["chave_do_google"], "bia@exemplo.test"
                )
            },
        )
        cliente.post(
            "/api/v1/auth/login",
            json={"email": "bia@exemplo.test", "senha": "senha-forte-1"},
        )

    assert _motivos(caplog, "login_recusado") == [
        ("senha", "conta_inexistente"),
        ("senha", "email_nao_verificado"),
        ("senha", "senha_errada"),
        ("google", "google_publico"),
        ("senha", "conta_sem_senha"),
    ]
    assert _motivos(caplog, "cadastro_recusado") == [
        (None, "conta_ja_existe"),
        (None, "senha_invalida"),
    ]
    assert ("google",) == tuple(
        r.metodo
        for r in caplog.records
        if getattr(r, "evento", None) == "conta_criada" and r.metodo == "google"
    )
    # o motivo é só para o log: a pessoa vê a mesma mensagem para conta inexistente e senha errada
    assert "ana@exemplo.test" not in "".join(r.getMessage() for r in caplog.records)
