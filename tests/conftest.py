"""Configuração comum dos testes."""

import pytest


@pytest.fixture(autouse=True)
def sem_langfuse_real(request, monkeypatch, tmp_path):
    """Nenhum teste envia registros ao Langfuse do `.env` nem lê a cópia local dos prompts.

    As chaves ficam vazias e a cópia local vai para uma pasta temporária. Os testes de
    observabilidade usam clientes falsos, passados explicitamente. Os testes de contrato
    (`-m langfuse`) usam o Langfuse de verdade.
    """
    from economia.api.app import _fabrica_do_caso_de_uso, obter_langfuse
    from economia.compartilhado.configuracao import obter_configuracao
    from economia.compartilhado.infraestrutura import prompts_langfuse

    monkeypatch.setattr(prompts_langfuse, "PASTA_DO_CACHE", tmp_path / "cache")
    # o limite de requisições e o consentimento têm testes próprios, que os ligam
    monkeypatch.setenv("LIMITE_DE_REQUISICOES_ATIVO", "false")
    monkeypatch.setenv("CONSENTIMENTO_OBRIGATORIO", "false")
    # o .env de quem roda os testes não muda o resultado: ambiente local (o login sorteia o
    # segredo do JWT) e o retreino desligado, sem chamar um Airflow de verdade
    monkeypatch.setenv("LANGFUSE_AMBIENTE", "local")
    monkeypatch.setenv("JWT_SEGREDO", "")
    monkeypatch.setenv("AIRFLOW_URL", "")
    if request.node.get_closest_marker("langfuse") is None:
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
        monkeypatch.setenv("LANGFUSE_SECRET_KEY", "")
    from economia.api import auth, avaliacoes

    # as respostas emitidas para a avaliação da pessoa ficam num Redis em memória
    redis_em_memoria = RedisEmMemoria()
    monkeypatch.setattr(avaliacoes, "_cliente_redis", lambda: redis_em_memoria)
    caches = (
        obter_configuracao,
        obter_langfuse,
        _fabrica_do_caso_de_uso,
        avaliacoes.obter_avaliar_resposta,
        auth.segredo_do_jwt,
    )
    for cache in caches:
        cache.cache_clear()
    yield
    for cache in caches:
        cache.cache_clear()


class RedisEmMemoria:
    """Dublê do Redis com o que a API usa: get, set (com validade ignorada) e ping."""

    def __init__(self):
        self.dados: dict[str, str] = {}

    def get(self, chave):
        return self.dados.get(chave)

    def set(self, chave, valor, ex=None):
        self.dados[chave] = valor

    def ping(self):
        return True


class PromptsFalsos:
    """Dublê de `PromptsDoLangfuse`: o texto de cada prompt é a própria referência."""

    def __init__(self):
        self.pedidos: list[str] = []
        self.prompts_lidos: dict = {}
        self.versoes: dict = {}

    def carregar(self, agente: str, referencia: str) -> str:
        self.pedidos.append(f"{agente}/{referencia}")
        return f"<prompt {agente}/{referencia}>"


@pytest.fixture
def prompts_falsos():
    return PromptsFalsos()


@pytest.fixture(autouse=True)
def sem_dvc_real(monkeypatch, tmp_path):
    """Nenhum teste roda o DVC de verdade nem grava receitas e manifestos no repositório.

    A esteira do retreino usa o DVC na pasta de dados (spec 179); aqui ela fica num diretório
    temporário, e o versionamento só funciona onde o teste passa um falso.
    """
    from economia.worker import esteira_de_receitas as etapas

    def sem_versionamento():
        raise AssertionError("Este teste não passou um versionamento falso do DVC.")

    monkeypatch.setattr(etapas, "_versionamento", sem_versionamento)
    monkeypatch.setattr(
        etapas, "_pasta_das_receitas", lambda: tmp_path / "receitas-web"
    )
    monkeypatch.setattr(etapas, "PASTA_DOS_MANIFESTOS", tmp_path / "manifestos")
