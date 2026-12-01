"""Avaliação da verificação pela API (spec 140): a rota de verdade, com o orquestrador falso."""

import pytest
from fastapi.testclient import TestClient

from economia.api.app import app
from economia.api.dependencias import obter_verificar_alegacao
from economia.verificacao.aplicacao.avaliacao import CasoDeVerificacao, resumir
from economia.verificacao.aplicacao.orquestracao import EtapaDaVerificacao, No
from economia.verificacao.aplicacao.verificar_alegacao import ResultadoDaVerificacao
from economia.verificacao.dominio.analise import ClassificacaoDaAlegacao
from economia.verificacao.dominio.evidencias import FonteEvidencia
from economia.verificacao.dominio.veredito import Veredito
from economia.verificacao.infraestrutura.verificar_pela_api import (
    VerificarPelaApi,
    resultado_do_caso,
)

SESSAO = "7c9e6679-7425-40de-944b-e07fc1f90ae7"
CASO = CasoDeVerificacao(
    "v07",
    "A pandemia aumentou a insegurança alimentar",
    ClassificacaoDaAlegacao.PARCIAL,
)


def _etapa(agente, saida):
    return EtapaDaVerificacao(agente=agente, entrada={}, saida=saida, segundos=1.0)


def _analise(classificacao, citacoes, confianca):
    return {
        "classificacao": classificacao,
        "justificativa": "Justificativa [1].",
        "citacoes": citacoes,
        "citacoes_invalidas": [],
        "confianca": confianca,
    }


HISTORICO_COM_RETORNO = (
    _etapa(No.RESEARCH, {"evidencias": [{"trecho": "t1", "score": 0.86}]}),
    _etapa(No.ANALYSIS, _analise("parcial", ["t9"], 0.0)),
    _etapa(
        No.VALIDATION,
        {"aprovado": False, "motivos": ["A citação 7 não existe."], "retornar_para": "analysis"},
    ),
    _etapa(No.ANALYSIS, _analise("parcial", ["t1"], 0.86)),
    _etapa(No.VALIDATION, {"aprovado": True, "motivos": [], "retornar_para": None}),
    _etapa(No.COMMUNICATION, {"mensagem": "Em parte."}),
)  # fmt: skip


@pytest.fixture
def api():
    estado = {"cabecalhos": []}

    class Orquestrador:
        def executar(self, alegacao, perfil):
            return ResultadoDaVerificacao(
                veredito=Veredito(
                    classificacao=ClassificacaoDaAlegacao.PARCIAL,
                    mensagem="Em parte: a base cobre o aumento, não a causa.",
                    fontes=(FonteEvidencia(titulo="Artigo", instituicao="USP"),),
                    aprovado_pela_validacao=True,
                ),
                historico=HISTORICO_COM_RETORNO,
                retornos=1,
                estado=None,
            )

    app.dependency_overrides[obter_verificar_alegacao] = Orquestrador
    cliente = TestClient(app)

    def enviar(url, corpo, cabecalhos):
        estado["cabecalhos"].append(dict(cabecalhos))
        resposta = cliente.post("/api/v1/verificacoes", json=corpo, headers=cabecalhos)
        resposta.raise_for_status()
        return resposta.json()

    estado["enviar"] = enviar
    yield estado
    app.dependency_overrides.clear()


def test_classificacao_e_retornos_vem_do_veredito_e_do_historico(api):
    relogio = iter([0.0, 2.5])
    pela_api = VerificarPelaApi(
        "http://teste",
        sessao=SESSAO,
        enviar=api["enviar"],
        relogio=lambda: next(relogio),
    )

    r = pela_api.avaliar_caso(CASO)

    assert (r.obtida, r.acertou, r.aprovado, r.aprovado_direto) == (
        "parcial",
        True,
        True,
        False,
    )
    assert (r.retornos, r.destinos) == (1, ("analysis",))
    assert r.motivos == (("A citação 7 não existe.",),)
    assert (r.citacoes, r.confianca, r.maior_score, r.segundos) == (
        ("t1",),
        0.86,
        0.86,
        2.5,
    )
    assert r.mensagem.startswith("Em parte")
    assert api["cabecalhos"] == [{"X-Conversa": SESSAO}]


def test_resumo_pela_api_e_o_mesmo_da_cli(api):
    pela_api = VerificarPelaApi("http://teste", enviar=api["enviar"])

    resumo = resumir([pela_api.avaliar_caso(CASO)])

    assert (
        resumo.casos,
        resumo.acuracia,
        resumo.aprovacao_direta,
        resumo.aprovacao_final,
    ) == (
        1,
        1.0,
        0.0,
        1.0,
    )


def test_sem_analise_o_caso_nao_acerta():
    resposta = {
        "veredito": {
            "classificacao": None,
            "mensagem": "Não foi possível concluir.",
            "fontes": [],
            "aprovado_pela_validacao": False,
        },
        "retornos": 2,
        "historico": [
            {"agente": "validation", "saida": {"aprovado": False, "motivos": ["a"], "retornar_para": "analysis"}},
            {"agente": "validation", "saida": {"aprovado": False, "motivos": ["b"], "retornar_para": "research"}},
            {"agente": "validation", "saida": {"aprovado": False, "motivos": ["c"], "retornar_para": "analysis"}},
        ],
    }  # fmt: skip

    r = resultado_do_caso(CASO, resposta, 3.0)

    assert (r.obtida, r.acertou, r.aprovado) == (None, False, False)
    assert r.destinos == ("analysis", "research")
    assert len(r.motivos) == 3
    assert (r.justificativa, r.citacoes, r.maior_score) == (None, (), None)
