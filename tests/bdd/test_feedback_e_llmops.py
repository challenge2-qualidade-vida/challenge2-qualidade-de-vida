"""Passos dos cenários da avaliação da pessoa, do consentimento e das melhorias de LLMOps
(specs/180-feedback-e-llmops, fases 1 e 2)."""

import json
import logging
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from pytest_bdd import given, parsers, scenarios, then, when

from economia.api import requisicoes
from economia.api.app import app, obter_caso_de_uso, obter_observador
from economia.api.auth import COOKIE_DE_RENOVACAO, obter_contas, segredo_do_jwt
from economia.api.avaliacoes import obter_avaliar_resposta
from economia.api.consentimento import obter_gerir_consentimento
from economia.api.historico import obter_historico
from economia.api.observabilidade import ObservadorDePerguntas
from economia.api.saude import obter_verificadores
from economia.compartilhado.configuracao import Configuracao, obter_configuracao
from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
    ApiDoLangfuse,
    criar_avaliadores,
)
from economia.compartilhado.infraestrutura.logs import FormatadorJson
from economia.compartilhado.infraestrutura.observabilidade_langfuse import (
    criar_cliente,
)
from economia.conversa.aplicacao.avaliar_resposta import AvaliarResposta, curar
from economia.conversa.aplicacao.consentimento import GerirConsentimento
from economia.conversa.aplicacao.contas import ContasDaPessoa, HistoricoDeConversas
from economia.conversa.dominio.avaliacao_da_pessoa import (
    AgenteAvaliado,
    AvaliacaoDaPessoa,
    MotivoDaAvaliacao,
)
from economia.conversa.dominio.consentimento import VERSAO_DO_TERMO, Consentimento
from economia.conversa.dominio.conta import Conta, MensagemDoHistorico
from economia.conversa.infraestrutura.respostas_e_notas import (
    NotasDaPessoaLangfuse,
    RegistroDeRespostasRedis,
)
from economia.conversa.infraestrutura.seguranca import (
    CifradorScrypt,
    TokensDeUsoRedis,
    TokensJwtHs256,
    VerificadorDoGoogleJwks,
    _b64,
)
from economia.receitas.dominio.modelos import RespostaComFontes
from tests.compartilhado.test_avaliadores_langfuse import ApiFalsa, carregar

scenarios("180-feedback-e-llmops/cenarios.feature")

ROTA = "/api/v1/receitas/perguntas"
PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"
PERGUNTA_PADRAO = "Como conservar alface?"


class ConsentimentosEmMemoria:
    def __init__(self):
        self.aceites: dict[tuple[str, str], Consentimento] = {}

    def aceitar(self, identificador, versao, momento):
        self.aceites[(identificador, versao)] = Consentimento(
            identificador, versao, momento
        )

    def revogar(self, identificador, momento):
        for chave, aceite in list(self.aceites.items()):
            if chave[0] == identificador and aceite.revogado_em is None:
                self.aceites[chave] = Consentimento(
                    identificador, aceite.versao, aceite.aceito_em, momento
                )

    def ultimo(self, identificador):
        da_pessoa = [a for (i, _), a in self.aceites.items() if i == identificador]
        return max(da_pessoa, key=lambda a: a.aceito_em) if da_pessoa else None


class AvaliacoesEmMemoria:
    def __init__(self):
        self.avaliacoes: dict[tuple[str, str], AvaliacaoDaPessoa] = {}

    def gravar(self, avaliacao):
        self.avaliacoes[(avaliacao.id_da_resposta, avaliacao.pessoa)] = avaliacao

    def listar(self, desde):
        return list(self.avaliacoes.values())


class MiauRicio:
    limiar = 0.8

    def responder(self, pergunta):
        return RespostaComFontes(
            texto="Não encontrei essa informação.", encontrou=False
        )


class RedisDoLimite:
    """Contadores com `pipeline`, como o middleware do limite usa."""

    def __init__(self, fora_do_ar=False):
        self.contagens: dict[str, int] = {}
        self._fora_do_ar = fora_do_ar
        self._pendentes: list[str] = []

    def pipeline(self):
        if self._fora_do_ar:
            raise ConnectionError("Redis fora do ar")
        self._pendentes = []
        return self

    def incr(self, chave):
        self._pendentes.append(chave)

    def expire(self, chave, segundos):
        pass

    def execute(self):
        resultados = []
        for chave in self._pendentes:
            self.contagens[chave] = self.contagens.get(chave, 0) + 1
            resultados += [self.contagens[chave], True]
        return resultados


@pytest.fixture
def cenario(monkeypatch):
    from economia.api import avaliacoes

    consentimentos = ConsentimentosEmMemoria()
    avaliacoes_gravadas = AvaliacoesEmMemoria()
    estado = {
        "consentimentos": consentimentos,
        "avaliacoes": avaliacoes_gravadas,
        "scores": [],
        "respostas": [],
    }
    app.dependency_overrides[obter_caso_de_uso] = MiauRicio
    app.dependency_overrides[obter_gerir_consentimento] = lambda: GerirConsentimento(
        consentimentos
    )

    def avaliar():
        cliente = estado.get("langfuse")
        notas = NotasDaPessoaLangfuse(cliente) if cliente else None
        return AvaliarResposta(
            RegistroDeRespostasRedis(avaliacoes._cliente_redis()),
            avaliacoes_gravadas,
            notas,
        )

    app.dependency_overrides[obter_avaliar_resposta] = avaliar
    _contas_em_memoria(estado)
    estado["cliente"] = TestClient(app)
    yield estado
    app.dependency_overrides.clear()


def _ligar(monkeypatch, **variaveis):
    for nome, valor in variaveis.items():
        monkeypatch.setenv(nome, str(valor))
    obter_configuracao.cache_clear()


def _cabecalhos():
    return {"X-Identificador-Anonimo": PESSOA}


def _perguntar(cenario, pergunta=PERGUNTA_PADRAO):
    resposta = cenario["cliente"].post(
        ROTA, json={"pergunta": pergunta}, headers=_cabecalhos()
    )
    cenario["respostas"].append(resposta)
    cenario["http"] = resposta
    return resposta


def _problema(resposta, status):
    assert resposta.status_code == status
    assert resposta.headers["content-type"].startswith("application/problem+json")
    return resposta.json()


# --- regras do juiz --------------------------------------------------------------------


@given("os evaluators de fidelidade e relevância no Langfuse")
def evaluators(cenario):
    cenario["api"] = ApiFalsa()


@when(
    parsers.parse(
        "o comando criar-avaliadores roda com amostra de {producao:d}% na produção e de {local:d}% no local"
    )
)
def criar(cenario, producao, local):
    criar_avaliadores(
        ApiDoLangfuse(cenario["api"]), "m", producao / 100, local / 100, carregar
    )


@then(
    parsers.parse(
        'a regra "{nome}" filtra só o ambiente "{ambiente}" com amostra de {amostra:d}%'
    )
)
def regra_do_ambiente(cenario, nome, ambiente, amostra):
    regra = next(
        r for r in cenario["api"].evaluation_rules.itens.values() if r.name == nome
    )
    filtros = {f.column: f.value for f in regra.filter}
    assert filtros["environment"] == [ambiente]
    assert regra.sampling == amostra / 100


# --- logs e limite ---------------------------------------------------------------------


@when("a pessoa faz uma pergunta ao Miau-ricio")
def pessoa_pergunta(cenario, caplog):
    with caplog.at_level(logging.INFO, logger="economia.api"):
        _perguntar(cenario)
    cenario["registros"] = list(caplog.records)


@then("a resposta traz o cabeçalho X-Id-Da-Requisicao")
def cabecalho_do_id(cenario):
    assert cenario["http"].headers["X-Id-Da-Requisicao"]


@then(parsers.parse('o log "{evento}" sai em JSON com a rota, o status e a duração'))
def log_em_json(cenario, evento):
    [registro] = [
        r for r in cenario["registros"] if getattr(r, "evento", None) == evento
    ]
    linha = json.loads(FormatadorJson("producao", "abc123").format(registro))
    assert linha["evento"] == evento
    assert (linha["rota"], linha["status"]) == (ROTA, 200)
    assert isinstance(linha["duracao_ms"], int)
    cenario["linha"] = linha


@then("o log não traz o texto da pergunta")
def log_sem_pergunta(cenario):
    assert PERGUNTA_PADRAO not in json.dumps(cenario["linha"], ensure_ascii=False)


@given(parsers.parse("o limite de {limite:d} requisições por minuto nas rotas com LLM"))
def limite_baixo(cenario, monkeypatch, limite):
    _ligar(
        monkeypatch,
        LIMITE_DE_REQUISICOES_ATIVO="true",
        LIMITE_POR_MINUTO_COM_LLM=limite,
    )
    redis = RedisDoLimite()
    monkeypatch.setattr(requisicoes, "obter_redis_do_limite", lambda: redis)


@when(parsers.parse("a mesma pessoa faz {quantas:d} perguntas no mesmo minuto"))
def varias_perguntas(cenario, monkeypatch, quantas):
    # o relógio fica parado no começo de um minuto, para as perguntas caírem na mesma janela
    monkeypatch.setattr(requisicoes.time, "time", lambda: 1_800_000_000.0)
    for _ in range(quantas):
        _perguntar(cenario)


@then("a terceira resposta é 429 em Problem Details com o cabeçalho Retry-After")
def terceira_429(cenario):
    primeira, segunda, terceira = cenario["respostas"]
    assert (primeira.status_code, segunda.status_code) == (200, 200)
    _problema(terceira, 429)
    assert int(terceira.headers["Retry-After"]) > 0


@given("o Redis do limite fora do ar")
def redis_fora(cenario, monkeypatch):
    _ligar(monkeypatch, LIMITE_DE_REQUISICOES_ATIVO="true")
    redis = RedisDoLimite(fora_do_ar=True)
    monkeypatch.setattr(requisicoes, "obter_redis_do_limite", lambda: redis)


@then("a pergunta é respondida")
def respondida(cenario):
    assert cenario["http"].status_code == 200


# --- saúde das dependências ------------------------------------------------------------


@given("o Ollama fora do ar e as outras dependências no ar")
def ollama_fora(cenario):
    def ollama(configuracao):
        raise ConnectionError("conexão recusada em http://10.42.0.1:11434")

    app.dependency_overrides[obter_verificadores] = lambda: {
        "ollama": ollama,
        "qdrant": lambda c: "6151 pontos na coleção da busca",
        "redis": lambda c: "0 documentos na fila",
        "postgres": lambda c: "responde",
    }


@when("a equipe consulta a saúde das dependências")
def consulta_saude(cenario):
    cenario["http"] = cenario["cliente"].get("/saude/dependencias")


@then(parsers.parse("a resposta é {status:d}"))
def resposta_com_status(cenario, status):
    assert cenario["http"].status_code == status


@then(parsers.parse('a dependência "{nome}" aparece com falha'))
def dependencia_com_falha(cenario, nome):
    dependencias = cenario["http"].json()["dependencias"]
    assert dependencias[nome]["ok"] is False
    assert all(d["ok"] for n, d in dependencias.items() if n != nome)


@then("a resposta não expõe endereços internos")
def sem_enderecos(cenario):
    assert "10.42.0.1" not in cenario["http"].text


# --- consentimento ---------------------------------------------------------------------


@given("uma pessoa que não aceitou o termo de consentimento")
def sem_aceite(cenario, monkeypatch):
    _ligar(monkeypatch, CONSENTIMENTO_OBRIGATORIO="true")


@given("uma pessoa que aceitou a versão atual do termo")
def com_aceite(cenario, monkeypatch):
    _ligar(monkeypatch, CONSENTIMENTO_OBRIGATORIO="true")
    resposta = cenario["cliente"].post(
        "/api/v1/consentimentos",
        json={"versao": VERSAO_DO_TERMO},
        headers=_cabecalhos(),
    )
    assert resposta.status_code == 204


@given("uma pessoa que aceitou uma versão antiga do termo")
def aceite_antigo(cenario, monkeypatch):
    from datetime import UTC, datetime

    _ligar(monkeypatch, CONSENTIMENTO_OBRIGATORIO="true")
    cenario["consentimentos"].aceitar(PESSOA, "2026-11-01", datetime.now(UTC))


@when("a pessoa consulta o consentimento")
def consulta_consentimento(cenario):
    cenario["http"] = cenario["cliente"].get(
        "/api/v1/consentimentos", headers=_cabecalhos()
    )


@then("o consentimento aparece como não aceito para a versão atual")
def nao_aceito(cenario):
    assert cenario["http"].json() == {
        "aceito": False,
        "versao_atual": VERSAO_DO_TERMO,
        "versao_aceita": "2026-11-01",
    }


@when("a pessoa revoga o consentimento")
def revoga(cenario):
    resposta = cenario["cliente"].delete(
        "/api/v1/consentimentos", headers=_cabecalhos()
    )
    assert resposta.status_code == 204


@when("a pessoa faz uma pergunta ao Miau-ricio")
def pessoa_pergunta_de_novo(cenario, caplog):
    pessoa_pergunta(cenario, caplog)


@then("a resposta é 403 em Problem Details com o link do termo")
def proibido(cenario):
    problema = _problema(cenario["http"], 403)
    assert "/api/v1/termo-de-consentimento" in problema["detail"]


@when("alguém lê o termo de consentimento sem identificador")
def le_termo(cenario):
    cenario["http"] = cenario["cliente"].get("/api/v1/termo-de-consentimento")


@then(
    "a resposta traz a versão atual e o texto, com o Langfuse e o LLM juiz entre os destinos dos dados"
)
def termo_publico(cenario):
    corpo = cenario["http"].json()
    assert cenario["http"].status_code == 200
    assert corpo["versao"] == VERSAO_DO_TERMO
    assert "Langfuse" in corpo["texto"] and "DeepSeek" in corpo["texto"]
    assert "art. 33" in corpo["texto"]


# --- avaliação da pessoa ---------------------------------------------------------------


@then("a resposta traz o id_da_resposta")
def traz_id(cenario):
    assert cenario["http"].json()["id_da_resposta"]


@given(parsers.parse('uma resposta do Miau-ricio à pergunta "{pergunta}"'))
def resposta_do_miau_ricio(cenario, pergunta):
    # o Langfuse em memória dá o trace da resposta, que recebe o score da avaliação
    cliente = criar_cliente(
        Configuracao(
            _env_file=None,
            langfuse_public_key="pk-lf-bdd-feedback",
            langfuse_secret_key="sk-lf-bdd-feedback",
            langfuse_base_url="http://127.0.0.1:9",
        ),
        span_exporter=InMemorySpanExporter(),
    )
    cliente.create_score = lambda **dados: cenario["scores"].append(dados)
    cenario["langfuse"] = cliente
    app.dependency_overrides[obter_observador] = lambda: ObservadorDePerguntas(cliente)
    _perguntar(cenario, pergunta)
    cenario["id"] = cenario["http"].json()["id_da_resposta"]
    cenario["pergunta"] = pergunta


def _avaliar(cenario, id_da_resposta, corpo):
    cenario["http"] = cenario["cliente"].post(
        f"/api/v1/respostas/{id_da_resposta}/avaliacao",
        json=corpo,
        headers=_cabecalhos(),
    )


@when(
    parsers.re(
        r'a pessoa avalia a resposta como não útil, com o motivo "(?P<motivo>\w+)" e o comentário "(?P<comentario>[^"]*)"'
    )
)
def avalia_nao_util(cenario, motivo, comentario):
    _avaliar(
        cenario,
        cenario["id"],
        {"util": False, "motivo": motivo, "comentario": comentario or None},
    )


@when("a pessoa avalia a resposta como útil")
def avalia_util(cenario):
    _avaliar(cenario, cenario["id"], {"util": True})
    assert cenario["http"].status_code == 204


@when(parsers.parse('a pessoa avalia como útil a resposta "{id_da_resposta}"'))
def avalia_desconhecida(cenario, id_da_resposta):
    _avaliar(cenario, id_da_resposta, {"util": True})


def _gravada(cenario) -> AvaliacaoDaPessoa:
    [avaliacao] = cenario["avaliacoes"].avaliacoes.values()
    return avaliacao


@then("a avaliação é gravada com a pergunta, o motivo e o comentário")
def gravada(cenario):
    assert cenario["http"].status_code == 204
    avaliacao = _gravada(cenario)
    assert (avaliacao.pergunta, avaliacao.motivo, avaliacao.comentario) == (
        cenario["pergunta"],
        MotivoDaAvaliacao.NAO_ENCONTROU_RECEITA,
        "torta de chuchu",
    )
    assert avaliacao.agente == AgenteAvaliado.MIAU_RICIO


@then(
    parsers.parse(
        'o Langfuse recebe o score "{nome}" com valor {valor:d} no trace da resposta'
    )
)
def score_no_langfuse(cenario, nome, valor):
    [score] = [s for s in cenario["scores"] if s["name"] == nome]
    assert (score["name"], score["value"], score["trace_id"]) == (
        nome,
        float(valor),
        cenario["id"],
    )


@then("existe uma só avaliação dessa pessoa para a resposta, marcada como útil")
def uma_so(cenario):
    avaliacao = _gravada(cenario)
    assert avaliacao.util and avaliacao.motivo is None
    # no Langfuse, a segunda avaliação usa o mesmo id de score e substitui a primeira
    da_pessoa = [s for s in cenario["scores"] if s["name"] == "avaliacao_da_pessoa"]
    assert len(da_pessoa) == 2
    assert len({s["score_id"] for s in da_pessoa}) == 1


@then("o comentário gravado não traz o telefone")
def sem_telefone(cenario):
    assert cenario["http"].status_code == 204
    assert "99999-0000" not in (_gravada(cenario).comentario or "")


@then(parsers.parse("a resposta é {status:d} em Problem Details"))
def problema_com_status(cenario, status):
    _problema(cenario["http"], status)


# --- curadoria -------------------------------------------------------------------------


@given("as avaliações gravadas:", target_fixture="gravadas")
def avaliacoes_gravadas(datatable):
    cabecalho, *linhas = datatable
    avaliacoes = []
    for n, linha in enumerate(linhas):
        dados = dict(zip(cabecalho, linha, strict=True))
        util = dados["util"] == "sim"
        avaliacoes.append(
            AvaliacaoDaPessoa(
                id_da_resposta=f"r{n}",
                pessoa=PESSOA,
                agente=AgenteAvaliado.MIAU_RICIO,
                pergunta=dados["pergunta"],
                util=util,
                motivo=MotivoDaAvaliacao(dados["motivo"]) if dados["motivo"] else None,
                comentario=dados["comentario"] or None,
            )
        )
    return avaliacoes


@when("a curadoria roda", target_fixture="curadoria")
def roda_curadoria(gravadas):
    return curar(gravadas)


@then(parsers.parse('os pedidos de receita trazem "{pedido}" com {quantos:d} pedidos'))
def pedidos(curadoria, pedido, quantos):
    assert [(p["pedido"], p["quantidade"]) for p in curadoria.pedidos_de_receita] == [
        (pedido, quantos)
    ]


@then(parsers.parse('os candidatos à regressão trazem só "{pergunta}"'))
def candidatos(curadoria, pergunta):
    assert [c["pergunta"] for c in curadoria.candidatos_regressao] == [pergunta]


# --- fase 2b: conta, e-mail, Google e histórico ------------------------------------------

CLIENT_ID = "cliente-economia.apps.googleusercontent.com"


class ContasEmMemoria:
    def __init__(self):
        self.contas: dict[str, Conta] = {}

    def por_email(self, email):
        return next((c for c in self.contas.values() if c.email == email), None)

    def por_id(self, conta_id):
        return self.contas.get(conta_id)

    def por_google(self, sub):
        return next((c for c in self.contas.values() if c.google_sub == sub), None)

    def criar(self, conta):
        self.contas[conta.id] = conta

    def marcar_email_verificado(self, conta_id):
        self.contas[conta_id] = replace(self.contas[conta_id], email_verificado=True)

    def vincular_google(self, conta_id, sub):
        self.contas[conta_id] = replace(self.contas[conta_id], google_sub=sub)


class RedisDosTokens:
    def __init__(self):
        self.dados = {}

    def set(self, chave, valor, ex=None):
        self.dados[chave] = valor

    def getdel(self, chave):
        return self.dados.pop(chave, None)

    def delete(self, chave):
        self.dados.pop(chave, None)


class HistoricoEmMemoria:
    def __init__(self):
        self.mensagens: list[MensagemDoHistorico] = []

    def guardar(self, mensagem):
        self.mensagens.append(mensagem)

    def listar(self, conta_id, desde):
        return [
            m for m in self.mensagens if m.conta_id == conta_id and m.criada_em >= desde
        ]

    def apagar_vencidas(self, antes_de):
        self.mensagens = [m for m in self.mensagens if m.expira_em > antes_de]

    def apagar_da_conta(self, conta_id):
        self.mensagens = [m for m in self.mensagens if m.conta_id != conta_id]


class Emails:
    def __init__(self):
        self.enviados: list[tuple[str, str]] = []

    def enviar_verificacao(self, email, nome, link):
        self.enviados.append((email, link))


def _chave_do_google():
    from cryptography.hazmat.primitives.asymmetric import rsa

    privada = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numeros = privada.public_key().public_numbers()

    def b64(n: int) -> str:
        return _b64(n.to_bytes((n.bit_length() + 7) // 8, "big"))

    jwks = {
        "keys": [{"kty": "RSA", "kid": "k1", "n": b64(numeros.n), "e": b64(numeros.e)}]
    }
    return privada, jwks


def _token_do_google(privada, email, aud=CLIENT_ID):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    cabecalho = _b64(json.dumps({"alg": "RS256", "kid": "k1"}).encode())
    corpo = _b64(
        json.dumps(
            {
                "iss": "https://accounts.google.com",
                "aud": aud,
                "sub": "google-123",
                "email": email,
                "email_verified": True,
                "name": "Bia",
                "exp": int(time.time()) + 600,
            }
        ).encode()
    )
    assinatura = privada.sign(
        f"{cabecalho}.{corpo}".encode(), padding.PKCS1v15(), hashes.SHA256()
    )
    return f"{cabecalho}.{corpo}.{_b64(assinatura)}"


def _contas_em_memoria(estado):
    privada, jwks = _chave_do_google()
    contas, emails, historico = ContasEmMemoria(), Emails(), HistoricoEmMemoria()
    caso = ContasDaPessoa(
        contas,
        CifradorScrypt(),
        TokensDeUsoRedis(RedisDosTokens()),
        TokensJwtHs256(segredo_do_jwt()),
        emails,
        VerificadorDoGoogleJwks(CLIENT_ID, buscar_chaves=lambda: jwks),
        lambda token: f"http://testserver/api/v1/auth/verificar-email?token={token}",
    )
    estado.update(
        contas=contas, emails=emails, historico=historico, chave_do_google=privada
    )
    app.dependency_overrides[obter_contas] = lambda: caso
    app.dependency_overrides[obter_historico] = lambda: HistoricoDeConversas(historico)


def _cadastrar(cenario, email, senha):
    cenario["http"] = cenario["cliente"].post(
        "/api/v1/auth/cadastro",
        json={"nome": "Ana", "email": email, "senha": senha},
        headers=_cabecalhos(),
    )


def _entrar(cenario, email, senha):
    cenario["http"] = cenario["cliente"].post(
        "/api/v1/auth/login", json={"email": email, "senha": senha}
    )
    if cenario["http"].status_code == 200:
        cenario["token"] = cenario["http"].json()["token_acesso"]


def _abrir_link(cenario):
    _, link = cenario["emails"].enviados[-1]
    cenario["http_link"] = cenario["cliente"].get(
        link.replace("http://testserver", ""), follow_redirects=False
    )


@when(parsers.parse('a pessoa se cadastra com o e-mail "{email}" e a senha "{senha}"'))
def se_cadastra(cenario, email, senha):
    _cadastrar(cenario, email, senha)
    cenario["senha"] = senha


@then("a resposta é 201 com a verificação pendente")
def cadastro_201(cenario):
    assert cenario["http"].status_code == 201
    assert cenario["http"].json()["verificacao_pendente"] is True


@then(parsers.parse('um e-mail com o link de verificação é enviado para "{email}"'))
def email_enviado(cenario, email):
    [(destino, link)] = cenario["emails"].enviados
    assert destino == email
    assert "/api/v1/auth/verificar-email?token=" in link


@then("a senha não fica guardada em texto")
def senha_com_hash(cenario):
    [conta] = cenario["contas"].contas.values()
    assert conta.hash_da_senha.startswith("scrypt$")
    assert cenario["senha"] not in conta.hash_da_senha


@given(parsers.parse('uma conta cadastrada com o e-mail "{email}" e a senha "{senha}"'))
def conta_cadastrada(cenario, email, senha):
    _cadastrar(cenario, email, senha)
    assert cenario["http"].status_code == 201


@given(parsers.parse('uma conta verificada com o e-mail "{email}" e a senha "{senha}"'))
def conta_verificada(cenario, email, senha):
    conta_cadastrada(cenario, email, senha)
    _abrir_link(cenario)


@when(parsers.parse('a pessoa entra com o e-mail "{email}" e a senha "{senha}"'))
def entra(cenario, email, senha):
    _entrar(cenario, email, senha)


@when("a pessoa abre o link de verificação do e-mail")
def abre_link(cenario):
    _abrir_link(cenario)
    assert cenario["http_link"].status_code == 303
    assert cenario["http_link"].headers["location"].endswith("/?email=verificado")


@then("a sessão é aberta com o token de acesso e o cookie de renovação")
def sessao_aberta(cenario):
    assert cenario["http"].status_code == 200
    assert cenario["http"].json()["token_acesso"]
    assert COOKIE_DE_RENOVACAO in cenario["http"].cookies


@then("a sessão traz o identificador anônimo da conta")
def sessao_com_identificador(cenario):
    assert cenario["http"].json()["pessoa"]["identificador"] == PESSOA


def _logar(cenario):
    conta_verificada(cenario, "ana@exemplo.test", "senha-forte-1")
    _entrar(cenario, "ana@exemplo.test", "senha-forte-1")
    cenario["cookie"] = cenario["http"].cookies[COOKIE_DE_RENOVACAO]


@given("uma pessoa logada")
def pessoa_logada(cenario):
    _logar(cenario)


@when("a sessão é renovada")
def renova(cenario):
    cenario["http"] = TestClient(
        app, cookies={COOKIE_DE_RENOVACAO: cenario["cookie"]}
    ).post("/api/v1/auth/renovar")


@then("o cookie antigo não renova mais")
def cookie_antigo(cenario):
    de_novo = TestClient(app, cookies={COOKIE_DE_RENOVACAO: cenario["cookie"]}).post(
        "/api/v1/auth/renovar"
    )
    _problema(de_novo, 401)


@given(parsers.parse('um ID token válido do Google para "{email}"'))
def token_google(cenario, email):
    cenario["id_token"] = _token_do_google(cenario["chave_do_google"], email)


@given("um ID token do Google emitido para outro aplicativo")
def token_de_outro(cenario):
    cenario["id_token"] = _token_do_google(
        cenario["chave_do_google"], "bia@exemplo.test", aud="outro-aplicativo"
    )


@when("a pessoa entra com o Google")
def entra_google(cenario):
    cenario["http"] = cenario["cliente"].post(
        "/api/v1/auth/google",
        json={"id_token": cenario["id_token"]},
        headers=_cabecalhos(),
    )


@then(parsers.parse('a conta de "{email}" está verificada'))
def conta_verificada_google(cenario, email):
    conta = cenario["contas"].por_email(email)
    assert conta.email_verificado and conta.google_sub == "google-123"


@given("uma pessoa logada que aceitou o termo")
def logada_com_termo(cenario, monkeypatch):
    _logar(cenario)
    com_aceite(cenario, monkeypatch)


@when(parsers.parse('a pessoa faz a pergunta "{pergunta}" logada'))
def pergunta_logada(cenario, pergunta):
    cenario["http"] = cenario["cliente"].post(
        ROTA,
        json={"pergunta": pergunta},
        headers={**_cabecalhos(), "Authorization": f"Bearer {cenario['token']}"},
    )
    assert cenario["http"].status_code == 200


@when("a pessoa consulta o histórico")
def consulta_historico(cenario):
    cenario["http"] = cenario["cliente"].get(
        "/api/v1/historico", headers={"Authorization": f"Bearer {cenario['token']}"}
    )


@then(parsers.parse('o histórico traz a pergunta "{pergunta}" com a resposta'))
def historico_com_pergunta(cenario, pergunta):
    [mensagem] = cenario["http"].json()
    assert (mensagem["pergunta"], mensagem["agente"]) == (pergunta, "miau-ricio")
    assert mensagem["resposta"] == "Não encontrei essa informação."
    assert mensagem["dados"]["receitas"]["encontrou"] is False


@given("uma pessoa logada com uma conversa de 4 dias atrás no histórico")
def conversa_antiga(cenario):
    _logar(cenario)
    [conta] = cenario["contas"].contas.values()
    cenario["historico"].guardar(
        MensagemDoHistorico(
            conta.id,
            "miau-ricio",
            "Pergunta velha",
            "Resposta velha",
            datetime.now(UTC) - timedelta(days=4),
        )
    )


@then("o histórico está vazio")
def historico_vazio(cenario):
    assert cenario["http"].status_code == 200
    assert cenario["http"].json() == []


@when("alguém consulta o histórico sem estar logado")
def historico_sem_login(cenario):
    cenario["http"] = cenario["cliente"].get("/api/v1/historico")
