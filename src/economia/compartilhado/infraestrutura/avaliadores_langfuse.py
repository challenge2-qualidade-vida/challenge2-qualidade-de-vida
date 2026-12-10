"""Evaluators gerenciados do Langfuse Cloud (LLM como juiz), criados pela API pública (spec 29).

As chamadas usam o cliente da API que vem no SDK do Langfuse (`Langfuse().api`). Os corpos
seguem os nomes dos modelos do SDK (snake_case); o SDK converte para o formato da API.

Dois evaluators, fidelidade e relevância, com os prompts `juiz/fidelidade` e `juiz/relevancia`
do prompt management do Langfuse (rótulo `production`), e
uma regra de avaliação que os aplica à observação raiz de cada pergunta (`miau-ricio.pergunta`),
numa amostra do tráfego real (20%, por conta do custo).

O modelo juiz é o Gemini, pela LLM Connection do projeto. A chave do Gemini é cadastrada por
uma pessoa da equipe na interface do Langfuse e nunca passa pelo repositório.

O comando é idempotente: rodar de novo atualiza o que já existe, pelo nome.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

# adaptadores do Langfuse que servem o Gemini
ADAPTADORES_DO_GEMINI = ("google-ai-studio", "google-vertex-ai")
NOME_DA_REGRA = "miau-ricio: juiz no tráfego real"
OBSERVACAO_AVALIADA = "miau-ricio.pergunta"

OBSERVACAO_DA_VERIFICACAO = "verificacao.alegacao"
# avaliação de ponta a ponta pela API (spec 140): ambiente próprio, todas as respostas julgadas
AMBIENTE_PONTA_A_PONTA = "ponta_a_ponta"
REGRA_PONTA_A_PONTA_RECEITAS = "miau-ricio: juiz na avaliação ponta a ponta"
REGRA_PONTA_A_PONTA_VERIFICACAO = "verificação: juiz na avaliação ponta a ponta"
# demonstração de degradação e recuperação (spec 172): ambiente próprio, todas as respostas
AMBIENTE_DEMO = "demo"
REGRA_DEMO = "miau-ricio: juiz na demonstração"

# observação → variáveis do prompt → onde estão na observação raiz
# (ver economia.api.observabilidade e verificacao.aplicacao.verificar_alegacao)
_ORIGENS = {
    OBSERVACAO_AVALIADA: {
        "pergunta": ("input", "$.pergunta"),
        "resposta": ("output", "$.texto"),
        "trechos": ("output", "$.trechos"),
    },
    OBSERVACAO_DA_VERIFICACAO: {
        "alegacao": ("input", "$.alegacao"),
        "mensagem": ("output", "$.mensagem"),
        "evidencias": ("output", "$.evidencias_citadas"),
    },
}


@dataclass(frozen=True)
class Avaliador:
    nome: str
    descricao: str
    prompt: str  # prompt `juiz/<prompt>` no Langfuse
    variaveis: tuple[str, ...]
    observacao: str = OBSERVACAO_AVALIADA


AVALIADORES = (
    Avaliador(
        nome="fidelidade",
        descricao="A resposta só afirma o que está nos trechos recuperados (RN10, RN11)",
        prompt="fidelidade",
        variaveis=("pergunta", "resposta", "trechos"),
    ),
    Avaliador(
        nome="relevancia",
        descricao="A resposta atende ao que a pessoa perguntou",
        prompt="relevancia",
        variaveis=("pergunta", "resposta"),
    ),
)

AVALIADOR_DO_VEREDITO = Avaliador(
    nome="veredito",
    descricao="A mensagem final da verificação é fiel às evidências citadas (spec 140)",
    prompt="veredito",
    variaveis=("alegacao", "mensagem", "evidencias"),
    observacao=OBSERVACAO_DA_VERIFICACAO,
)
TODOS_OS_AVALIADORES = (*AVALIADORES, AVALIADOR_DO_VEREDITO)


class SemConexaoDoJuiz(RuntimeError):
    """O projeto do Langfuse não tem a LLM Connection do juiz."""


# nome antigo, de quando o juiz era sempre o Gemini
SemConexaoDoGemini = SemConexaoDoJuiz


def provedor_do_juiz(conexoes: Sequence[dict], provedor: str | None = None) -> str:
    """Nome da LLM Connection do juiz, para o `modelConfig`.

    Com `provedor` (`LANGFUSE_PROVEDOR_JUIZ`, ex.: `deepseek`), usa essa conexão. Sem ele,
    a primeira conexão do Gemini, como no juiz original.
    """
    if provedor:
        nomes = [c.get("provider") for c in conexoes]
        if provedor in nomes:
            return provedor
        raise SemConexaoDoJuiz(
            f"A LLM Connection '{provedor}' (LANGFUSE_PROVEDOR_JUIZ) não existe no Langfuse. "
            f"Conexões do projeto: {', '.join(map(str, nomes)) or 'nenhuma'}. "
            "Cadastre em Settings > LLM Connections ou corrija o nome."
        )
    return provedor_do_gemini(conexoes)


def provedor_do_gemini(conexoes: Sequence[dict]) -> str:
    """Nome do provedor da LLM Connection do Gemini, para o `modelConfig`."""
    for conexao in conexoes:
        if conexao.get("adapter") in ADAPTADORES_DO_GEMINI:
            return conexao["provider"]
    raise SemConexaoDoJuiz(
        "Cadastre a LLM Connection do Gemini no Langfuse (Settings > LLM Connections, "
        "adaptador Google AI Studio) antes de criar os evaluators. "
        "Passo a passo em docs/semana-3/observabilidade.md."
    )


def corpo_do_avaliador(
    avaliador: Avaliador, provedor: str, modelo: str, prompt: str
) -> dict:
    return {
        "name": avaliador.nome,
        "description": avaliador.descricao,
        "type": "llm_as_judge",
        "prompt": prompt,
        "model_config_": {"provider": provedor, "model": modelo},
        "variable_mapping": [
            {
                "variable": variavel,
                "source": _ORIGENS[avaliador.observacao][variavel][0],
                "json_path": _ORIGENS[avaliador.observacao][variavel][1],
            }
            for variavel in avaliador.variaveis
        ],
        "output_definition": {
            "data_type": "NUMERIC",
            "min_value": 0,
            "max_value": 1,
            "score_value_instructions": "Nota de 0 a 1, seguindo os critérios do prompt.",
            "score_reasoning_instructions": "Explique a nota em uma ou duas frases.",
        },
    }


def corpo_da_regra(
    ids_dos_avaliadores: Sequence[str],
    amostra: float,
    ambientes: Sequence[str],
    nome: str = NOME_DA_REGRA,
    observacao: str = OBSERVACAO_AVALIADA,
) -> dict:
    """Regra sobre a observação raiz de cada pergunta respondida, sem as que deram erro."""
    return {
        "name": nome,
        "enabled": True,
        "sampling": amostra,
        "filter": [
            {
                "type": "stringOptions",
                "column": "name",
                "operator": "any of",
                "value": [observacao],
            },
            {
                "type": "stringOptions",
                "column": "environment",
                "operator": "any of",
                "value": list(ambientes),
            },
            {
                "type": "stringOptions",
                "column": "level",
                "operator": "none of",
                "value": ["ERROR"],
            },
        ],
        "evaluator_assignments": [{"evaluator_id": id} for id in ids_dos_avaliadores],
    }


def _todos(listar) -> list:
    itens, cursor = [], None
    while True:
        pagina = listar(limit=100, cursor=cursor)
        itens.extend(pagina.data)
        cursor = getattr(pagina.meta, "next_cursor", None)
        if not cursor:
            return itens


# ao salvar um evaluator, o Langfuse testa o modelo no provedor: passa do timeout padrão do SDK
_ESCRITA = {"timeout_in_seconds": 120}


def _resumo(avaliador: Any) -> dict:
    prompt = avaliador.prompt
    if not isinstance(
        prompt, str
    ):  # lista de mensagens: o prompt do juiz é a do usuário
        prompt = "\n".join(m.content for m in prompt)
    modelo = avaliador.model_config_
    return {
        "id": avaliador.id,
        "provedor": modelo.provider if modelo else None,
        "modelo": modelo.model if modelo else None,
        "prompt": prompt,
        "status": getattr(avaliador.status, "value", avaliador.status),
    }


def precisa_atualizar(existente: dict, corpo: dict) -> bool:
    """Atualizar faz o Langfuse validar o modelo de novo (até 95 s): só quando muda algo
    ou quando o evaluator está pausado."""
    return existente["status"] != "active" or (
        existente["provedor"],
        existente["modelo"],
        existente["prompt"],
    ) != (
        corpo["model_config_"]["provider"],
        corpo["model_config_"]["model"],
        corpo["prompt"],
    )


class ApiDoLangfuse:
    """Evaluators, regras e LLM Connections pela API do SDK (`Langfuse().api`)."""

    def __init__(self, api: Any):
        self._api = api

    def conexoes(self) -> list[dict]:
        return [
            {"provider": c.provider, "adapter": getattr(c.adapter, "value", c.adapter)}
            for c in self._api.llm_connections.list(limit=100).data
        ]

    def avaliadores(self) -> dict[str, dict]:
        """Nome → id, modelo, prompt e status de cada evaluator do projeto."""
        return {a.name: _resumo(a) for a in _todos(self._api.evaluators.list)}

    def regras(self) -> dict[str, str]:
        return {r.name: r.id for r in _todos(self._api.evaluation_rules.list)}

    def criar_avaliador(self, corpo: dict) -> str:
        from langfuse.api.evaluators.types.create_evaluator_request import (
            CreateEvaluatorRequest_LlmAsJudge,
        )

        pedido = CreateEvaluatorRequest_LlmAsJudge.model_validate(corpo)
        return self._api.evaluators.create(request=pedido, request_options=_ESCRITA).id

    def atualizar_avaliador(self, id: str, corpo: dict) -> str:
        from langfuse.api.evaluators.types.update_llm_as_judge_evaluator_request import (
            UpdateLlmAsJudgeEvaluatorRequest,
        )

        pedido = UpdateLlmAsJudgeEvaluatorRequest.model_validate(corpo)
        return self._api.evaluators.update(
            id, request=pedido, request_options=_ESCRITA
        ).id

    @staticmethod
    def _regra(corpo: dict) -> dict:
        """Filtros e atribuições como modelos do SDK, validados antes do envio."""
        from langfuse.api.evaluation_commons.types.evaluation_rule_filter import (
            EvaluationRuleFilter,
        )
        from langfuse.api.evaluation_rules.types.evaluation_rule_evaluator_assignment_input import (
            EvaluationRuleEvaluatorAssignmentInput,
        )
        from pydantic import TypeAdapter

        filtro = TypeAdapter(EvaluationRuleFilter)
        return {
            **corpo,
            "filter": [filtro.validate_python(f) for f in corpo["filter"]],
            "evaluator_assignments": [
                EvaluationRuleEvaluatorAssignmentInput.model_validate(a)
                for a in corpo["evaluator_assignments"]
            ],
        }

    def criar_regra(self, corpo: dict) -> str:
        return self._api.evaluation_rules.create(
            **self._regra(corpo), request_options=_ESCRITA
        ).id

    def atualizar_regra(self, id: str, corpo: dict) -> str:
        return self._api.evaluation_rules.update(
            id, **self._regra(corpo), request_options=_ESCRITA
        ).id


def _garantir_avaliadores(
    api: ApiDoLangfuse,
    avaliadores: Sequence[Avaliador],
    modelo: str,
    carregar_prompt: Callable[[str, str], str],
    provedor: str | None = None,
) -> dict[str, str]:
    """Cria ou atualiza cada evaluator; só atualiza quando algo mudou. Nome → id."""
    provedor = provedor_do_juiz(api.conexoes(), provedor)
    existentes = api.avaliadores()
    ids = {}
    for avaliador in avaliadores:
        corpo = corpo_do_avaliador(
            avaliador, provedor, modelo, carregar_prompt("juiz", avaliador.prompt)
        )
        existente = existentes.get(avaliador.nome)
        if existente and not precisa_atualizar(existente, corpo):
            ids[avaliador.nome] = existente["id"]
        elif existente:
            ids[avaliador.nome] = api.atualizar_avaliador(existente["id"], corpo)
        else:
            ids[avaliador.nome] = api.criar_avaliador(corpo)
    return ids


def _garantir_regra(api: ApiDoLangfuse, corpo: dict, regras: dict[str, str]) -> str:
    nome = corpo["name"]
    if nome in regras:
        return api.atualizar_regra(regras[nome], corpo)
    return api.criar_regra(corpo)


def criar_avaliadores(
    api: ApiDoLangfuse,
    modelo: str,
    amostra: float,
    ambientes: Sequence[str],
    carregar_prompt: Callable[[str, str], str],
    provedor: str | None = None,
) -> dict[str, str]:
    """Cria ou atualiza os evaluators e a regra. Devolve nome → id, com a regra no fim.

    `carregar_prompt(agente, nome)` lê o prompt do juiz (`PromptsDoLangfuse.carregar`).
    """
    ids = _garantir_avaliadores(api, AVALIADORES, modelo, carregar_prompt, provedor)
    regra = corpo_da_regra(list(ids.values()), amostra, ambientes)
    ids[NOME_DA_REGRA] = _garantir_regra(api, regra, api.regras())
    return ids


def criar_avaliacao_ponta_a_ponta(
    api: ApiDoLangfuse,
    modelo: str,
    carregar_prompt: Callable[[str, str], str],
    provedor: str | None = None,
) -> dict[str, str]:
    """Juiz da avaliação de ponta a ponta (spec 140): os três evaluators e duas regras.

    As regras valem só no ambiente `ponta_a_ponta`, com 100% das respostas: a regra do
    tráfego real (20%) não muda. Devolve nome → id dos evaluators e das regras.
    """
    ids = _garantir_avaliadores(
        api, TODOS_OS_AVALIADORES, modelo, carregar_prompt, provedor
    )
    regras = api.regras()
    receitas = corpo_da_regra(
        [ids[a.nome] for a in AVALIADORES],
        1.0,
        [AMBIENTE_PONTA_A_PONTA],
        nome=REGRA_PONTA_A_PONTA_RECEITAS,
    )
    verificacao = corpo_da_regra(
        [ids[AVALIADOR_DO_VEREDITO.nome]],
        1.0,
        [AMBIENTE_PONTA_A_PONTA],
        nome=REGRA_PONTA_A_PONTA_VERIFICACAO,
        observacao=OBSERVACAO_DA_VERIFICACAO,
    )
    for corpo in (receitas, verificacao):
        ids[corpo["name"]] = _garantir_regra(api, corpo, regras)
    return ids


def criar_avaliacao_demo(
    api: ApiDoLangfuse,
    modelo: str,
    carregar_prompt: Callable[[str, str], str],
    provedor: str | None = None,
) -> dict[str, str]:
    """Juiz da demonstração de degradação (spec 172): fidelidade e relevância em 100% das
    respostas do ambiente `demo`. As outras regras não mudam. Devolve nome → id."""
    ids = _garantir_avaliadores(api, AVALIADORES, modelo, carregar_prompt, provedor)
    regra = corpo_da_regra(list(ids.values()), 1.0, [AMBIENTE_DEMO], nome=REGRA_DEMO)
    ids[REGRA_DEMO] = _garantir_regra(api, regra, api.regras())
    return ids
