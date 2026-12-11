import json
import logging

import pytest
from starlette.requests import Request

from economia.api import requisicoes, saude
from economia.compartilhado.configuracao import Configuracao
from economia.compartilhado.infraestrutura.logs import (
    OMITIDO,
    FormatadorJson,
    configurar_logs,
    id_da_requisicao,
    resumo_da_pessoa,
)

CONFIGURACAO = Configuracao(_env_file=None, ollama_modelo="gemma3:12b")


# --- logs ------------------------------------------------------------------------------


def _registro(**extra):
    registro = logging.makeLogRecord(
        {"name": "economia.api", "levelname": "INFO", "msg": "ok", **extra}
    )
    return json.loads(FormatadorJson("producao", "abc123").format(registro))


def test_campos_fixos_e_id_da_requisicao():
    marca = id_da_requisicao.set("req-1")
    try:
        linha = _registro(evento="teste", duracao_ms=12)
    finally:
        id_da_requisicao.reset(marca)

    assert linha["evento"] == "teste"
    assert (linha["ambiente"], linha["versao"]) == ("producao", "abc123")
    assert (linha["id_da_requisicao"], linha["duracao_ms"]) == ("req-1", 12)


def test_texto_da_pessoa_nunca_vai_ao_log():
    linha = _registro(pergunta="meu cpf é 123", comentario="oi")

    assert (linha["pergunta"], linha["comentario"]) == (OMITIDO, OMITIDO)


def test_excecao_vai_no_campo_proprio():
    try:
        raise ValueError("quebrou")
    except ValueError:
        import sys

        linha = _registro(exc_info=sys.exc_info())

    assert "ValueError: quebrou" in linha["excecao"]
    assert linha["evento"] == "log"


def test_resumo_da_pessoa_e_curto_e_estavel():
    assert resumo_da_pessoa("abc") == resumo_da_pessoa("abc")
    assert len(resumo_da_pessoa("abc")) == 12
    assert resumo_da_pessoa(None) is None


def test_configurar_logs_deixa_um_handler_em_json(capsys):
    raiz = logging.getLogger()
    antes = list(raiz.handlers), raiz.level
    try:
        configurar_logs("local", "v1")
        configurar_logs("local", "v1")
        logging.getLogger("economia.teste").info("olá", extra={"evento": "teste"})
        assert len(raiz.handlers) == 1
        assert json.loads(capsys.readouterr().out)["evento"] == "teste"
    finally:
        raiz.handlers[:] = antes[0]
        raiz.setLevel(antes[1])


# --- limite de requisições -------------------------------------------------------------


def _request(cabecalhos=None, cliente=("10.0.0.1", 1234)):
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/receitas/perguntas",
            "headers": [
                (k.lower().encode(), v.encode()) for k, v in (cabecalhos or {}).items()
            ],
            "client": cliente,
        }
    )


def test_ip_real_vem_do_cloudflare():
    assert (
        requisicoes.ip_da_pessoa(_request({"CF-Connecting-IP": "200.1.1.1"}))
        == "200.1.1.1"
    )
    assert requisicoes.ip_da_pessoa(_request()) == "10.0.0.1"
    assert requisicoes.ip_da_pessoa(_request(cliente=None)) == "desconhecido"


def test_espera_ate_a_proxima_janela():
    assert requisicoes.segundos_ate_a_proxima_janela(120) == 60
    assert requisicoes.segundos_ate_a_proxima_janela(150) == 30


# --- saúde das dependências ------------------------------------------------------------


def test_ollama_com_o_modelo_carregado():
    respostas = {
        "/api/tags": {"models": [{"name": "gemma3:12b"}]},
        "/api/ps": {"models": [{"name": "gemma3:12b"}]},
    }

    detalhe = saude.verificar_ollama(
        CONFIGURACAO, lambda url: respostas[url[url.index("/api") :]]
    )

    assert detalhe == "modelo gemma3:12b carregado"


def test_ollama_sem_o_modelo_falha():
    with pytest.raises(RuntimeError, match="não encontrado"):
        saude.verificar_ollama(CONFIGURACAO, lambda url: {"models": []})


def test_qdrant_com_e_sem_pontos():
    cheia = {"result": {"points_count": 6151}}

    assert saude.verificar_qdrant(CONFIGURACAO, lambda url: cheia).startswith("6151")
    with pytest.raises(RuntimeError, match="vazia"):
        saude.verificar_qdrant(CONFIGURACAO, lambda url: {"result": {}})


def test_redis_conta_a_fila():
    class Redis:
        def ping(self):
            return True

        def llen(self, chave):
            return {"rq:queue:documentos": 3, "rq:queue:retreino": 1}[chave]

    assert saude.verificar_redis(CONFIGURACAO, Redis()) == (
        "3 documentos e 1 pedidos de retreino na fila"
    )


def test_login_sem_segredo_fora_do_local_aparece_na_saude():
    from economia.compartilhado.configuracao import Configuracao

    producao = Configuracao(_env_file=None, langfuse_ambiente="producao")
    with pytest.raises(RuntimeError, match="JWT_SEGREDO"):
        saude.verificar_login(producao)
    sem_senha = producao.model_copy(
        update={"jwt_segredo": "x" * 48, "smtp_host": "smtp.exemplo.test"}
    )
    with pytest.raises(RuntimeError, match="SMTP sem senha"):
        saude.verificar_login(sem_senha)
    pronto = sem_senha.model_copy(
        update={"smtp_senha": "senha-ficticia", "google_client_id": "id.apps.test"}
    )
    assert saude.verificar_login(pronto) == "senha, e-mail pelo SMTP, com o Google"
    local = Configuracao(_env_file=None, langfuse_ambiente="local")
    assert saude.verificar_login(local) == "senha, link do e-mail no log, sem o Google"


def test_disco_com_pouco_espaco_aparece_na_saude(tmp_path):
    from types import SimpleNamespace

    from economia.compartilhado.configuracao import Configuracao

    configuracao = Configuracao(
        _env_file=None, documentos_diretorio_temporario=tmp_path / "nao" / "existe"
    )
    medidas = []

    def medir(livre):
        def _medir(pasta):
            medidas.append(pasta)
            return SimpleNamespace(free=livre)

        return _medir

    assert saude.verificar_disco(configuracao, medir(5 * 1024**3)) == "5 GB livres"
    # a pasta ainda não existe: mede a primeira que existe acima dela
    assert medidas[0] == tmp_path
    with pytest.raises(RuntimeError, match="200 MB livres"):
        saude.verificar_disco(configuracao, medir(200 * 1024**2))


def test_login_sem_segredo_gera_o_evento_login_nao_configurado(monkeypatch, caplog):
    from fastapi import HTTPException

    from economia.api import auth
    from economia.compartilhado.configuracao import obter_configuracao

    monkeypatch.setenv("LANGFUSE_AMBIENTE", "producao")
    monkeypatch.setenv("JWT_SEGREDO", "")
    obter_configuracao.cache_clear()
    auth.segredo_do_jwt.cache_clear()
    try:
        with pytest.raises(HTTPException):
            auth.segredo_do_jwt()
    finally:
        obter_configuracao.cache_clear()
        auth.segredo_do_jwt.cache_clear()
    assert "login_nao_configurado" in [getattr(r, "evento", "") for r in caplog.records]


def test_postgres_responde():
    class Conexao:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, comando):
            assert "SELECT 1" in str(comando)

    class Engine:
        def connect(self):
            return Conexao()

    assert saude.verificar_postgres(CONFIGURACAO, Engine()) == "responde"


def test_falha_de_rede_nao_expoe_o_endereco():
    def quebrado(configuracao):
        raise ConnectionError("http://10.42.0.1:6333 recusou")

    [resultado] = saude.verificar({"qdrant": quebrado}, CONFIGURACAO).values()

    assert resultado.ok is False
    assert resultado.detalhe == "falha: ConnectionError"


def test_prompt_indisponivel_sai_em_problem_details():
    from fastapi.testclient import TestClient

    from economia.api.app import INDISPONIVEL, app, obter_caso_de_uso
    from economia.compartilhado.infraestrutura.prompts_langfuse import (
        PromptIndisponivel,
    )

    def sem_prompt():
        raise PromptIndisponivel("sem o Langfuse e sem cópia local")

    app.dependency_overrides[obter_caso_de_uso] = sem_prompt
    try:
        resposta = TestClient(app).post(
            "/api/v1/receitas/perguntas", json={"pergunta": "Como conservar alface?"}
        )
    finally:
        app.dependency_overrides.clear()

    assert resposta.status_code == 503
    assert resposta.headers["content-type"].startswith("application/problem+json")
    assert resposta.json()["detail"] == INDISPONIVEL


def test_avaliacao_da_mia_vai_para_o_agente_que_respondeu():
    from economia.api.conversas import agente_avaliado
    from economia.conversa.dominio.avaliacao_da_pessoa import AgenteAvaliado

    assert agente_avaliado({"agente": "miauricio"}) is AgenteAvaliado.MIAU_RICIO
    assert agente_avaliado({"agente": "recibaldo"}) is AgenteAvaliado.MIA
    assert agente_avaliado(None) is AgenteAvaliado.MIA


def test_retreino_na_fila_rq_guarda_o_job_por_24_horas():
    from economia.api.avaliacoes import RetreinoNaFilaRQ

    class Fila:
        def enqueue(self, funcao, *argumentos, **opcoes):
            self.chamada = (funcao, argumentos, opcoes)

    fila = Fila()
    RetreinoNaFilaRQ(fila).pedir("Tem receita com chuchu?", None)

    funcao, argumentos, opcoes = fila.chamada
    assert funcao == "economia.worker.retreino.pedir_extracao_de_receitas"
    assert argumentos == ("Tem receita com chuchu?", None)
    assert opcoes == {"result_ttl": 86400, "failure_ttl": 86400}
