import json
import time
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.dialects import postgresql

from economia.conversa.aplicacao.contas import (
    ContaJaExiste,
    ContasDaPessoa,
    CredenciaisInvalidas,
    HistoricoDeConversas,
    SessaoInvalida,
    TokenDoGoogleInvalido,
)
from economia.conversa.dominio.conta import (
    Conta,
    DadosDaContaInvalidos,
    MensagemDoHistorico,
    normalizar_email,
)
from economia.conversa.infraestrutura.repositorios_postgres import (
    RepositorioDeContasPostgres,
    RepositorioDoHistoricoPostgres,
)
from economia.conversa.infraestrutura.seguranca import (
    CifradorScrypt,
    EmailIndisponivel,
    EnviadorDeEmailAusente,
    EnviadorDeEmailNoLog,
    EnviadorDeEmailSmtp,
    TokensDeUsoRedis,
    TokensJwtHs256,
    VerificadorDoGoogleJwks,
    _b64,
)
from tests.bdd.test_feedback_e_llmops import (
    CLIENT_ID,
    ContasEmMemoria,
    Emails,
    HistoricoEmMemoria,
    RedisDosTokens,
    _chave_do_google,
    _token_do_google,
)
from tests.conversa.test_avaliacao_e_consentimento import EngineFalso

SEGREDO = "s" * 40
PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"


# --- domínio ---------------------------------------------------------------------------


def test_email_e_normalizado_e_validado():
    assert normalizar_email("  Ana@Exemplo.TEST ") == "ana@exemplo.test"
    with pytest.raises(DadosDaContaInvalidos):
        normalizar_email("sem-arroba")


# --- senha e tokens --------------------------------------------------------------------


def test_scrypt_confere_a_senha_certa_e_recusa_a_errada():
    cifrador = CifradorScrypt()
    guardado = cifrador.gerar("senha-forte-1")

    assert cifrador.conferir("senha-forte-1", guardado)
    assert not cifrador.conferir("senha-forte-2", guardado)
    assert not cifrador.conferir("x", "bcrypt$qualquer")
    assert not cifrador.conferir("x", "lixo")
    assert cifrador.gerar("senha-forte-1") != guardado  # sal aleatório


def test_jwt_valido_vencido_e_adulterado():
    agora = [1_800_000_000.0]
    jwt = TokensJwtHs256(SEGREDO, relogio=lambda: agora[0])
    token = jwt.emitir("conta-1", 60)

    assert jwt.ler(token) == "conta-1"
    cabecalho, corpo, assinatura = token.split(".")
    outro_corpo = _b64(json.dumps({"sub": "conta-2", "exp": 1_900_000_000}).encode())
    assert jwt.ler(f"{cabecalho}.{outro_corpo}.{assinatura}") is None
    sem_algoritmo = _b64(json.dumps({"alg": "none"}).encode())
    assert jwt.ler(f"{sem_algoritmo}.{corpo}.") is None
    assert jwt.ler("nao-e-jwt") is None
    assert TokensJwtHs256("o" * 40, relogio=lambda: agora[0]).ler(token) is None
    agora[0] += 61
    assert jwt.ler(token) is None


def test_segredo_curto_e_recusado():
    with pytest.raises(ValueError, match="32"):
        TokensJwtHs256("curto")


def test_token_de_uso_vale_uma_vez_e_fica_so_o_hash():
    redis = RedisDosTokens()
    tokens = TokensDeUsoRedis(redis)
    token = tokens.criar("verificacao", "conta-1", 60)

    assert all(token not in chave for chave in redis.dados)
    assert tokens.consumir("verificacao", token) == "conta-1"
    assert tokens.consumir("verificacao", token) is None
    assert tokens.consumir("verificacao", "") is None


# --- Google ----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def chave():
    return _chave_do_google()


def _verificador(jwks, relogio=time.time):
    return VerificadorDoGoogleJwks(
        CLIENT_ID, buscar_chaves=lambda: jwks, relogio=relogio
    )


def test_token_do_google_valido(chave):
    privada, jwks = chave

    dados = _verificador(jwks).verificar(_token_do_google(privada, "bia@exemplo.test"))

    assert (dados.sub, dados.email, dados.email_verificado) == (
        "google-123",
        "bia@exemplo.test",
        True,
    )


def test_token_do_google_vencido_de_outra_chave_ou_mal_formado(chave):
    privada, jwks = chave
    token = _token_do_google(privada, "bia@exemplo.test")
    outra, _ = _chave_do_google()

    with pytest.raises(TokenDoGoogleInvalido, match="venceu"):
        _verificador(jwks, relogio=lambda: time.time() + 3600).verificar(token)
    with pytest.raises(TokenDoGoogleInvalido, match="Assinatura"):
        _verificador(jwks).verificar(_token_do_google(outra, "bia@exemplo.test"))
    with pytest.raises(TokenDoGoogleInvalido, match="mal formado"):
        _verificador(jwks).verificar("a.b")
    with pytest.raises(TokenDoGoogleInvalido, match="desconhecida"):
        _verificador({"keys": []}).verificar(token)
    _, corpo, assinatura = token.split(".")
    hs = _b64(json.dumps({"alg": "HS256", "kid": "k1"}).encode())
    with pytest.raises(TokenDoGoogleInvalido, match="Algoritmo"):
        _verificador(jwks).verificar(f"{hs}.{corpo}.{assinatura}")


# --- casos de uso ----------------------------------------------------------------------


def _contas(google=None):
    contas, emails = ContasEmMemoria(), Emails()
    caso = ContasDaPessoa(
        contas,
        CifradorScrypt(),
        TokensDeUsoRedis(RedisDosTokens()),
        TokensJwtHs256(SEGREDO),
        emails,
        google,
        lambda token: f"http://site/verificar?token={token}",
    )
    return caso, contas, emails


def test_email_repetido_e_dados_invalidos():
    caso, _, _ = _contas()
    caso.cadastrar("Ana", "ana@exemplo.test", "senha-forte-1", PESSOA)

    with pytest.raises(ContaJaExiste):
        caso.cadastrar("Ana", "ANA@exemplo.test", "senha-forte-1", None)
    with pytest.raises(DadosDaContaInvalidos, match="senha"):
        caso.cadastrar("Bia", "bia@exemplo.test", "curta", None)
    with pytest.raises(DadosDaContaInvalidos, match="nome"):
        caso.cadastrar("   ", "bia@exemplo.test", "senha-forte-1", None)


def test_login_sem_conta_tem_a_mesma_mensagem():
    caso, _, _ = _contas()

    with pytest.raises(CredenciaisInvalidas, match="E-mail ou senha incorretos"):
        caso.entrar("ninguem@exemplo.test", "senha-forte-1")
    with pytest.raises(CredenciaisInvalidas):
        caso.entrar("nao-e-email", "senha-forte-1")


def test_reenvio_so_manda_para_conta_nao_verificada():
    caso, _, emails = _contas()
    caso.cadastrar("Ana", "ana@exemplo.test", "senha-forte-1", PESSOA)

    caso.reenviar_verificacao("ninguem@exemplo.test")
    caso.reenviar_verificacao("nao-e-email")
    caso.reenviar_verificacao("ana@exemplo.test")
    assert len(emails.enviados) == 2

    token = emails.enviados[-1][1].split("token=")[1]
    assert caso.verificar_email(token)
    assert not caso.verificar_email(token)
    caso.reenviar_verificacao("ana@exemplo.test")
    assert len(emails.enviados) == 2


def test_google_vincula_a_conta_que_ja_tinha_o_email(chave):
    privada, jwks = chave
    caso, contas, _ = _contas(_verificador(jwks))
    caso.cadastrar("Ana", "bia@exemplo.test", "senha-forte-1", PESSOA)

    sessao = caso.entrar_com_google(_token_do_google(privada, "bia@exemplo.test"), None)

    [conta] = contas.contas.values()
    assert conta.google_sub == "google-123" and conta.email_verificado
    assert sessao.conta.identificador_anonimo == PESSOA
    # a segunda vez acha pela conta do Google
    assert (
        caso.entrar_com_google(_token_do_google(privada, "x@y.test"), None).conta.id
        == conta.id
    )


def test_sem_google_configurado_o_login_pelo_google_falha():
    caso, _, _ = _contas()

    with pytest.raises(TokenDoGoogleInvalido, match="configurado"):
        caso.entrar_com_google("qualquer", None)


def test_renovar_sair_e_ler_o_acesso():
    caso, _, emails = _contas()
    caso.cadastrar("Ana", "ana@exemplo.test", "senha-forte-1", PESSOA)
    caso.verificar_email(emails.enviados[0][1].split("token=")[1])
    sessao = caso.entrar("ana@exemplo.test", "senha-forte-1")

    assert caso.conta_do_acesso(sessao.token_acesso).email == "ana@exemplo.test"
    assert caso.conta_do_acesso(None) is None
    caso.sair(sessao.token_renovacao)
    caso.sair(None)
    with pytest.raises(SessaoInvalida):
        caso.renovar(sessao.token_renovacao)


def test_historico_apaga_as_vencidas_e_a_pedido():
    agora = datetime(2026, 12, 10, 12, tzinfo=UTC)
    repositorio = HistoricoEmMemoria()
    historico = HistoricoDeConversas(repositorio, relogio=lambda: agora)
    repositorio.guardar(
        MensagemDoHistorico(
            "c1", "mia", "velha", "r", agora - timedelta(days=3, minutes=1)
        )
    )

    historico.guardar("c1", "mia", "nova", "r", {})
    assert [m.pergunta for m in historico.listar("c1")] == ["nova"]
    historico.apagar("c1")
    assert historico.listar("c1") == []


# --- e-mail ----------------------------------------------------------------------------


def test_smtp_usa_starttls_e_login(monkeypatch):
    chamadas = []

    class Servidor:
        def __init__(self, host, porta, timeout):
            chamadas.append(("conectar", host, porta))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self, context=None):
            chamadas.append(("starttls", context.verify_mode.name))

        def login(self, usuario, senha):
            chamadas.append(("login", usuario))

        def send_message(self, mensagem):
            chamadas.append(
                ("enviar", mensagem["To"], "token=abc" in mensagem.get_content())
            )

    from economia.conversa.infraestrutura import seguranca

    monkeypatch.setattr(seguranca.smtplib, "SMTP", Servidor)
    EnviadorDeEmailSmtp(
        "smtp.exemplo.test", 587, "equipe", "s", "EconoMIA <x@y.test>"
    ).enviar_verificacao("ana@exemplo.test", "Ana", "http://site/verificar?token=abc")

    assert chamadas == [
        ("conectar", "smtp.exemplo.test", 587),
        ("starttls", "CERT_REQUIRED"),
        ("login", "equipe"),
        ("enviar", "ana@exemplo.test", True),
    ]


def test_sem_smtp_o_link_vai_ao_log_so_no_local(caplog):
    EnviadorDeEmailNoLog().enviar_verificacao("a@b.test", "A", "http://link")
    assert "http://link" in caplog.text
    with pytest.raises(EmailIndisponivel):
        EnviadorDeEmailAusente().enviar_verificacao("a@b.test", "A", "http://link")


# --- repositórios ----------------------------------------------------------------------


def _sql(comando) -> str:
    return str(comando.compile(dialect=postgresql.dialect()))


def test_repositorio_de_contas():
    linha = {
        "id": PESSOA,
        "nome": "Ana",
        "email": "ana@exemplo.test",
        "email_verificado": True,
        "hash_da_senha": "scrypt$x",
        "google_sub": None,
        "identificador_anonimo": PESSOA,
    }
    engine = EngineFalso([linha])
    repositorio = RepositorioDeContasPostgres(engine)

    assert repositorio.por_email("ana@exemplo.test").nome == "Ana"
    assert repositorio.por_google("g").email == "ana@exemplo.test"
    assert repositorio.por_id("nao-e-uuid") is None
    repositorio.criar(
        Conta(PESSOA, "Ana", "ana@exemplo.test", PESSOA, hash_da_senha="h")
    )
    repositorio.marcar_email_verificado(PESSOA)
    repositorio.vincular_google(PESSOA, "g")

    sqls = [_sql(c) for c in engine.comandos]
    assert any("INSERT INTO conta" in s for s in sqls)
    assert any("UPDATE conta SET email_verificado" in s for s in sqls)
    assert any("UPDATE conta SET google_sub" in s for s in sqls)
    assert RepositorioDeContasPostgres(EngineFalso()).por_email("x@y.test") is None


def test_repositorio_do_historico():
    agora = datetime(2026, 12, 10, tzinfo=UTC)
    linha = {
        "id": PESSOA,
        "conta_id": PESSOA,
        "agente": "mia",
        "pergunta": "p",
        "resposta": "r",
        "criada_em": agora,
        "dados": None,
    }
    engine = EngineFalso([linha])
    repositorio = RepositorioDoHistoricoPostgres(engine)

    repositorio.guardar(MensagemDoHistorico(PESSOA, "mia", "p", "r", agora, {"a": 1}))
    [lida] = repositorio.listar(PESSOA, agora)
    repositorio.apagar_vencidas(agora)
    repositorio.apagar_da_conta(PESSOA)

    assert lida.dados == {} and lida.id == PESSOA
    sqls = [_sql(c) for c in engine.comandos]
    assert any("INSERT INTO historico_de_conversas" in s for s in sqls)
    assert sum("DELETE FROM historico_de_conversas" in s for s in sqls) == 2


def test_falha_do_smtp_vira_email_indisponivel_com_o_codigo(monkeypatch, caplog):
    import smtplib

    from economia.conversa.infraestrutura import seguranca

    class Recusa:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self, context=None):
            pass

        def login(self, usuario, senha):
            raise smtplib.SMTPAuthenticationError(535, b"senha de app recusada")

    monkeypatch.setattr(seguranca.smtplib, "SMTP", Recusa)

    with pytest.raises(EmailIndisponivel):
        EnviadorDeEmailSmtp(
            "smtp.exemplo.test", 587, "equipe", "x", "r"
        ).enviar_verificacao(
            "ana@exemplo.test", "Ana", "http://site/verificar?token=segredo"
        )

    [registro] = [
        r
        for r in caplog.records
        if getattr(r, "evento", "") == "email_de_verificacao_falhou"
    ]
    assert (registro.tipo_do_erro, registro.codigo_smtp) == (
        "SMTPAuthenticationError",
        535,
    )
    assert "ana@exemplo.test" not in caplog.text and "segredo" not in caplog.text


def test_sem_as_chaves_do_google_o_login_fica_indisponivel(chave):
    import urllib.error

    from economia.conversa.infraestrutura.seguranca import ChavesDoGoogleIndisponiveis

    privada, _ = chave

    def sem_rede():
        raise urllib.error.URLError("CERTIFICATE_VERIFY_FAILED")

    verificador = VerificadorDoGoogleJwks(CLIENT_ID, buscar_chaves=sem_rede)
    with pytest.raises(ChavesDoGoogleIndisponiveis):
        verificador.verificar(_token_do_google(privada, "bia@exemplo.test"))
