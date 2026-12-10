import json

import pytest

from economia.receitas.aplicacao.avaliacao import (
    NAO_ENCONTRAR,
    RESPONDER,
    Esperado,
    PerguntaDeAvaliacao,
)
from economia.receitas.aplicacao.demonstracao_de_degradacao import (
    MetricasDoLote,
    concluir,
    formatar_relatorio,
    metricas_do_lote,
    montar_lote,
)


def pergunta(id, comportamento):
    esperados = (Esperado(documento_id="guia"),) if comportamento == RESPONDER else ()
    return PerguntaDeAvaliacao(
        id=id,
        pergunta=f"Pergunta {id}?",
        categoria="conhecimento",
        esperados=esperados,
        comportamento=comportamento,
    )


def lote(etapa, fonte_citada, fidelidade=None, perguntas=20):
    return MetricasDoLote(
        etapa=etapa,
        perguntas=perguntas,
        fonte_citada=fonte_citada,
        acuracia=fonte_citada,
        latencia_p50=2.0,
        medias_do_juiz={"fidelidade": fidelidade, "relevancia": fidelidade},
        sem_nota={"fidelidade": 0, "relevancia": 0},
    )


# --- lote ------------------------------------------------------------------------------


def test_lote_pula_as_perguntas_que_nao_sao_para_responder():
    perguntas = [
        pergunta("p1", RESPONDER),
        pergunta("p2", NAO_ENCONTRAR),
        pergunta("p3", RESPONDER),
        pergunta("p4", RESPONDER),
    ]

    assert [p.id for p in montar_lote(perguntas, 2)] == ["p1", "p3"]


def test_lote_maior_que_o_arquivo_e_recusado():
    with pytest.raises(ValueError, match="só tem 1 perguntas"):
        montar_lote([pergunta("p1", RESPONDER)], 2)


def test_lote_vazio_e_recusado():
    with pytest.raises(ValueError, match="pelo menos uma"):
        montar_lote([pergunta("p1", RESPONDER)], 0)


# --- métricas do lote ------------------------------------------------------------------


def test_metricas_do_lote_leem_o_resultado_e_as_notas_do_juiz():
    resultado = {
        "acuracia": 0.5,
        "resultados": [
            {"id": "p1", "obtido": RESPONDER, "segundos": 1.0},
            {"id": "p2", "obtido": NAO_ENCONTRAR, "segundos": 3.0},
            {"id": "p3", "obtido": RESPONDER, "segundos": 2.0},
            {"id": "p4", "obtido": NAO_ENCONTRAR, "segundos": 9.0},
        ],
        "juiz": {
            "medias": {"fidelidade": 0.8, "relevancia": 0.7},
            "sem_nota": {"fidelidade": ["p4"], "relevancia": []},
        },
    }

    metricas = metricas_do_lote("base", resultado)

    assert metricas.fonte_citada == 0.5
    assert metricas.acuracia == 0.5
    assert metricas.latencia_p50 == 2.5
    assert metricas.fidelidade == 0.8
    assert metricas.sem_nota == {"fidelidade": 1, "relevancia": 0}


def test_sem_o_juiz_todas_as_respostas_ficam_sem_nota():
    resultado = {"resultados": [{"id": "p1", "obtido": RESPONDER, "segundos": 1.0}]}

    metricas = metricas_do_lote("base", resultado)

    assert metricas.fidelidade is None
    assert metricas.sem_nota == {"fidelidade": 1, "relevancia": 1}


def test_lote_sem_respostas_e_recusado():
    with pytest.raises(ValueError, match="não tem respostas"):
        metricas_do_lote("base", {"resultados": []})


# --- conclusão -------------------------------------------------------------------------


def test_queda_exatamente_no_limite_conta_como_degradacao():
    conclusao = concluir(lote("base", 0.95, 0.9), lote("degradado", 0.95, 0.7))

    assert conclusao.degradacao_detectada is True
    assert "fidelidade caiu 0.20" in conclusao.motivos


def test_sem_os_lotes_a_conclusao_fica_em_aberto():
    conclusao = concluir(lote("base", 0.95, 0.9))

    assert conclusao.degradacao_detectada is None
    assert conclusao.recuperacao_confirmada is None


def test_recuperacao_sem_o_juiz_vale_so_pela_fonte_citada():
    conclusao = concluir(lote("base", 0.95, 0.9), recuperado=lote("recuperado", 0.9))

    assert conclusao.recuperacao_confirmada is True
    assert any(
        "recuperação medida só pela fonte citada" in m for m in conclusao.motivos
    )


def test_recuperacao_longe_da_linha_de_base_nao_e_confirmada():
    conclusao = concluir(
        lote("base", 0.95, 0.9), recuperado=lote("recuperado", 0.95, 0.75)
    )

    assert conclusao.recuperacao_confirmada is False


# --- relatório -------------------------------------------------------------------------


def test_relatorio_traz_as_diferencas_e_as_piores_respostas():
    base, degradado = lote("base", 0.95, 0.92), lote("degradado", 0.6, 0.55)
    piores = [
        {
            "id": "r07",
            "avaliador": "fidelidade",
            "nota": 0.1,
            "explicacao": "Inventou o tempo de forno.",
            "trace": "https://langfuse/trace/1",
        }
    ]

    texto = formatar_relatorio([base, degradado], concluir(base, degradado), piores)

    assert "| degradado | 20 | 60% (-35 pts) |" in texto
    assert "0,55 (-0,37)" in texto
    assert "**Recuperação:** não avaliada" in texto
    assert "**r07** (fidelidade: 0,10): Inventou o tempo de forno." in texto
    assert "([trace](https://langfuse/trace/1))" in texto


# --- comando relatorio-demo ------------------------------------------------------------


def _gravar(pasta, etapa, respondidas, fidelidade=None):
    resultados = [
        {
            "id": f"p{n}",
            "obtido": RESPONDER if n < respondidas else NAO_ENCONTRAR,
            "segundos": 1.0,
        }
        for n in range(10)
    ]
    dados = {"acuracia": respondidas / 10, "resultados": resultados}
    if fidelidade is not None:
        dados["juiz"] = {
            "medias": {"fidelidade": fidelidade, "relevancia": fidelidade},
            "sem_nota": {"fidelidade": [], "relevancia": []},
            "piores": [
                {"id": "p9", "avaliador": "fidelidade", "nota": 0.0, "trace": "t"}
            ],
        }
    (pasta / f"{etapa}.json").write_text(json.dumps(dados), encoding="utf-8")


def test_comando_relatorio_demo_grava_o_relatorio_na_pasta(tmp_path, capsys):
    from economia.receitas.cli import criar_parser

    _gravar(tmp_path, "base", 10, 0.9)
    _gravar(tmp_path, "degradado", 5, 0.4)
    _gravar(tmp_path, "recuperado", 10, 0.88)

    args = criar_parser().parse_args(["relatorio-demo", "--pasta", str(tmp_path)])
    args.funcao(args)

    texto = (tmp_path / "relatorio.md").read_text(encoding="utf-8")
    assert "**Degradação:** detectada" in texto
    assert "**Recuperação:** confirmada" in texto
    assert "**p9**" in texto
    assert "Relatório gravado em" in capsys.readouterr().out


def test_comando_relatorio_demo_sem_a_linha_de_base_explica(tmp_path):
    from economia.receitas.cli import criar_parser

    _gravar(tmp_path, "degradado", 5)
    args = criar_parser().parse_args(["relatorio-demo", "--pasta", str(tmp_path)])

    with pytest.raises(SystemExit, match="Falta a linha de base"):
        args.funcao(args)


def test_demo_e_ponta_a_ponta_nao_vao_juntos():
    from economia.receitas.cli import criar_parser

    with pytest.raises(SystemExit):
        criar_parser().parse_args(["criar-avaliadores", "--demo", "--ponta-a-ponta"])
