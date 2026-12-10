from types import SimpleNamespace

import pytest

from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
    AVALIADORES,
    NOME_DA_REGRA,
    ApiDoLangfuse,
    SemConexaoDoGemini,
    corpo_da_regra,
    corpo_do_avaliador,
    criar_avaliadores,
    provedor_do_gemini,
)

GEMINI = {"provider": "gemini", "adapter": "google-ai-studio"}


class Colecao:
    """Uma coleção da API do SDK (evaluators ou evaluation_rules) em memória."""

    def __init__(self):
        self.itens: dict[str, SimpleNamespace] = {}
        self.escritas = 0

    def list(self, limit, cursor=None):
        return SimpleNamespace(
            data=list(self.itens.values()), meta=SimpleNamespace(next_cursor=None)
        )

    def _guardar_avaliador(self, id, dados):
        """O SDK devolve o model_config_ como objeto e o status do evaluator."""
        item = self._guardar(id, dados)
        if isinstance(getattr(item, "model_config_", None), dict):
            item.model_config_ = SimpleNamespace(**item.model_config_)
        item.status = getattr(item, "status", "active")
        return item

    def _guardar(self, id, dados):
        self.itens[id] = SimpleNamespace(**{**dados, "id": id})
        return self.itens[id]

    def create(self, request=None, request_options=None, **dados):
        self.escritas += 1
        if request is not None:
            return self._guardar_avaliador(
                f"id-{len(self.itens) + 1}", request.model_dump()
            )
        return self._guardar(f"id-{len(self.itens) + 1}", dados)

    def update(self, id, request=None, request_options=None, **dados):
        self.escritas += 1
        if request is not None:
            return self._guardar_avaliador(
                id, {**vars(self.itens[id]), **request.model_dump(), "status": "active"}
            )
        return self._guardar(id, {**vars(self.itens[id]), **dados})


class ApiFalsa:
    def __init__(self, conexoes=(GEMINI,)):
        self.llm_connections = SimpleNamespace(
            list=lambda limit: SimpleNamespace(
                data=[SimpleNamespace(**c) for c in conexoes]
            )
        )
        self.evaluators = Colecao()
        self.evaluation_rules = Colecao()


def test_provedor_vem_da_conexao_do_gemini():
    conexoes = [{"provider": "openai", "adapter": "openai"}, GEMINI]
    assert provedor_do_gemini(conexoes) == "gemini"


def test_sem_conexao_do_gemini_explica_o_que_fazer():
    with pytest.raises(SemConexaoDoGemini, match="LLM Connection do Gemini"):
        provedor_do_gemini([{"provider": "openai", "adapter": "openai"}])


def test_avaliador_mapeia_as_variaveis_da_observacao_raiz():
    fidelidade = next(a for a in AVALIADORES if a.nome == "fidelidade")
    corpo = corpo_do_avaliador(
        fidelidade, "gemini", "gemini-2.5-flash", "Julgue {{pergunta}}"
    )

    assert corpo["model_config_"] == {"provider": "gemini", "model": "gemini-2.5-flash"}
    assert corpo["prompt"] == "Julgue {{pergunta}}"
    mapeamento = {
        m["variable"]: (m["source"], m["json_path"]) for m in corpo["variable_mapping"]
    }
    assert mapeamento == {
        "pergunta": ("input", "$.pergunta"),
        "resposta": ("output", "$.texto"),
        "trechos": ("output", "$.trechos"),
    }
    assert corpo["output_definition"]["data_type"] == "NUMERIC"


def carregar(agente, nome):
    return f"<prompt {agente}/{nome}>"


def test_regra_avalia_a_amostra_das_perguntas_sem_erro():
    regra = corpo_da_regra(["a", "b"], 0.2, ["producao", "local"])

    assert regra["sampling"] == 0.2
    filtros = {f["column"]: (f["operator"], f["value"]) for f in regra["filter"]}
    assert filtros == {
        "name": ("any of", ["miau-ricio.pergunta"]),
        "environment": ("any of", ["producao", "local"]),
        "level": ("none of", ["ERROR"]),
    }
    assert regra["evaluator_assignments"] == [
        {"evaluator_id": "a"},
        {"evaluator_id": "b"},
    ]


def test_criar_de_novo_atualiza_em_vez_de_duplicar():
    api = ApiFalsa()

    primeira = criar_avaliadores(
        ApiDoLangfuse(api), "gemini-2.5-flash", 0.2, ["local"], carregar
    )
    segunda = criar_avaliadores(
        ApiDoLangfuse(api), "gemini-2.5-pro", 0.2, ["local"], carregar
    )

    assert primeira == segunda
    assert NOME_DA_REGRA in segunda
    assert len(api.evaluators.itens) == 2
    assert len(api.evaluation_rules.itens) == 1
    modelos = {a.model_config_.model for a in api.evaluators.itens.values()}
    assert modelos == {"gemini-2.5-pro"}
    prompts = {a.prompt for a in api.evaluators.itens.values()}
    assert prompts == {"<prompt juiz/fidelidade>", "<prompt juiz/relevancia>"}


def test_sem_gemini_nada_e_criado():
    api = ApiFalsa(conexoes=())
    with pytest.raises(SemConexaoDoGemini):
        criar_avaliadores(ApiDoLangfuse(api), "m", 0.2, ["local"], carregar)
    assert api.evaluators.itens == {}


def test_evaluator_sem_mudanca_nao_e_atualizado():
    """Atualizar faz o Langfuse validar o modelo de novo, o que pode levar 95 s."""
    api = ApiFalsa()
    criar_avaliadores(ApiDoLangfuse(api), "gemini-3.8-flash", 0.2, ["local"], carregar)
    escritas = api.evaluators.escritas

    criar_avaliadores(ApiDoLangfuse(api), "gemini-3.8-flash", 0.2, ["local"], carregar)

    assert api.evaluators.escritas == escritas


def test_evaluator_pausado_e_atualizado_mesmo_sem_mudanca():
    api = ApiFalsa()
    criar_avaliadores(ApiDoLangfuse(api), "gemini-3.8-flash", 0.2, ["local"], carregar)
    relevancia = next(
        a for a in api.evaluators.itens.values() if a.name == "relevancia"
    )
    relevancia.status = "paused"
    escritas = api.evaluators.escritas

    criar_avaliadores(ApiDoLangfuse(api), "gemini-3.8-flash", 0.2, ["local"], carregar)

    assert api.evaluators.escritas == escritas + 1
    assert relevancia.status == "paused"  # o objeto antigo; o novo está ativo
    assert {a.status for a in api.evaluators.itens.values()} == {"active"}


# --- avaliação de ponta a ponta (spec 140) ---------------------------------------------


def test_avaliador_do_veredito_le_a_mensagem_e_as_evidencias_da_verificacao():
    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        AVALIADOR_DO_VEREDITO,
    )

    corpo = corpo_do_avaliador(AVALIADOR_DO_VEREDITO, "gemini", "m", "prompt")

    assert corpo["variable_mapping"] == [
        {"variable": "alegacao", "source": "input", "json_path": "$.alegacao"},
        {"variable": "mensagem", "source": "output", "json_path": "$.mensagem"},
        {
            "variable": "evidencias",
            "source": "output",
            "json_path": "$.evidencias_citadas",
        },
    ]


def test_ponta_a_ponta_cria_tres_avaliadores_e_duas_regras_so_no_ambiente_proprio():
    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        REGRA_PONTA_A_PONTA_RECEITAS,
        REGRA_PONTA_A_PONTA_VERIFICACAO,
        criar_avaliacao_ponta_a_ponta,
    )

    api = ApiFalsa()
    criar_avaliadores(ApiDoLangfuse(api), "m", 0.2, ["producao", "local"], carregar)

    ids = criar_avaliacao_ponta_a_ponta(ApiDoLangfuse(api), "m", carregar)

    regras = {r.name: r for r in api.evaluation_rules.itens.values()}
    assert set(regras) == {
        NOME_DA_REGRA,
        REGRA_PONTA_A_PONTA_RECEITAS,
        REGRA_PONTA_A_PONTA_VERIFICACAO,
    }
    # a regra do tráfego real não muda
    assert regras[NOME_DA_REGRA].sampling == 0.2
    for nome, observacao, avaliadores in (
        (
            REGRA_PONTA_A_PONTA_RECEITAS,
            "miau-ricio.pergunta",
            {"fidelidade", "relevancia"},
        ),
        (REGRA_PONTA_A_PONTA_VERIFICACAO, "verificacao.alegacao", {"veredito"}),
    ):
        regra = regras[nome]
        filtros = {f.column: f.value for f in regra.filter}
        assert regra.sampling == 1.0
        assert filtros["name"] == [observacao]
        assert filtros["environment"] == ["ponta_a_ponta"]
        assert {a.evaluator_id for a in regra.evaluator_assignments} == {
            ids[n] for n in avaliadores
        }
    assert len(api.evaluators.itens) == 3


# --- provedor configurável do juiz ----------------------------------------------------


DEEPSEEK = {"provider": "deepseek", "adapter": "openai"}


def test_provedor_configurado_usa_essa_conexao():
    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        provedor_do_juiz,
    )

    assert provedor_do_juiz([GEMINI, DEEPSEEK], "deepseek") == "deepseek"
    assert provedor_do_juiz([GEMINI, DEEPSEEK]) == "gemini"


def test_provedor_configurado_que_nao_existe_explica_quais_existem():
    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        SemConexaoDoJuiz,
        provedor_do_juiz,
    )

    with pytest.raises(SemConexaoDoJuiz, match="gemini") as erro:
        provedor_do_juiz([GEMINI], "deepseek")
    assert "LANGFUSE_PROVEDOR_JUIZ" in str(erro.value)


def test_criar_com_o_provedor_configurado_nao_volta_para_o_gemini():
    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        criar_avaliacao_ponta_a_ponta,
    )

    api = ApiFalsa(conexoes=(GEMINI, DEEPSEEK))

    criar_avaliacao_ponta_a_ponta(
        ApiDoLangfuse(api), "deepseek-flash", carregar, provedor="deepseek"
    )

    configs = {
        (a.model_config_.provider, a.model_config_.model)
        for a in api.evaluators.itens.values()
    }
    assert configs == {("deepseek", "deepseek-flash")}


# --- demonstração de degradação (spec 172) ---------------------------------------------


def test_demo_cria_uma_regra_de_100_por_cento_so_no_ambiente_demo():
    from economia.compartilhado.infraestrutura.avaliadores_langfuse import (
        REGRA_DEMO,
        criar_avaliacao_demo,
    )

    api = ApiFalsa(conexoes=(GEMINI, DEEPSEEK))
    criar_avaliadores(ApiDoLangfuse(api), "m", 0.2, ["producao", "local"], carregar)

    ids = criar_avaliacao_demo(ApiDoLangfuse(api), "m", carregar, provedor="deepseek")

    regras = {r.name: r for r in api.evaluation_rules.itens.values()}
    assert set(regras) == {NOME_DA_REGRA, REGRA_DEMO}
    assert regras[NOME_DA_REGRA].sampling == 0.2
    filtros = {f.column: f.value for f in regras[REGRA_DEMO].filter}
    assert regras[REGRA_DEMO].sampling == 1.0
    assert filtros["environment"] == ["demo"]
    assert ids[REGRA_DEMO] == regras[REGRA_DEMO].id
    # os mesmos evaluators do tráfego real, agora com o provedor configurado
    assert len(api.evaluators.itens) == 2
