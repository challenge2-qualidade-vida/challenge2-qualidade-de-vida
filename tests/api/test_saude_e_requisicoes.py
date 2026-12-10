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
            assert chave == "rq:queue:documentos"
            return 3

    assert saude.verificar_redis(CONFIGURACAO, Redis()) == "3 documentos na fila"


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
