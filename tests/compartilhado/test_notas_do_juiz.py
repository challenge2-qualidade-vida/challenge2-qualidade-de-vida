"""Notas do LLM juiz na avaliação de ponta a ponta (spec 140, regra 5)."""

import json
from types import SimpleNamespace

import pytest

from economia.compartilhado.infraestrutura.notas_langfuse import (
    LeitorDeNotas,
    acrescentar_notas_ao_resultado,
    coletar,
    formatar_notas,
)
from economia.compartilhado.notas_do_juiz import (
    ItemJulgado,
    Nota,
    consolidar,
    ligar_aos_ids,
)

ITENS = [ItemJulgado("r01", "t1"), ItemJulgado("r02", "t2"), ItemJulgado("r03", "t3")]


def test_media_das_notas_recebidas_e_quem_ficou_sem_nota():
    notas = [
        Nota("t1", "fidelidade", 1.0),
        Nota("t2", "fidelidade", 0.5, "Inventou o tempo de forno."),
        Nota("t2", "relevancia", 1.0),
    ]

    resultado = consolidar(ITENS, notas, ["fidelidade", "relevancia"])

    assert resultado.medias == {"fidelidade": 0.75, "relevancia": 1.0}
    assert resultado.julgados == {"fidelidade": 2, "relevancia": 1}
    assert resultado.sem_nota == {"fidelidade": ["r03"], "relevancia": ["r01", "r03"]}
    assert resultado.piores[0] == {
        "id": "r02",
        "avaliador": "fidelidade",
        "nota": 0.5,
        "explicacao": "Inventou o tempo de forno.",
        "trace": "t2",
    }


def test_sem_nota_nao_conta_como_zero_e_vale_a_ultima_nota():
    notas = [Nota("t1", "veredito", 0.0), Nota("t1", "veredito", 1.0)]

    resultado = consolidar(ITENS, notas, ["veredito"])

    assert resultado.medias == {"veredito": 1.0}
    assert resultado.sem_nota["veredito"] == ["r02", "r03"]


def test_notas_de_outros_traces_e_avaliadores_sao_ignoradas_e_sem_trace_aparece():
    notas = [Nota("outro", "veredito", 0.0), Nota("t1", "fonte_citada", 0.0)]

    resultado = consolidar(ITENS[:1], notas, ["veredito"], ids_esperados=["r01", "r09"])

    assert resultado.medias == {"veredito": None}
    assert resultado.sem_trace == ["r09"]


def test_ligar_os_traces_aos_ids_pelo_texto():
    pares = ligar_aos_ids(
        {"t1": " Como faço bolo? ", "t2": "pergunta de outra execução", "t3": ""},
        {"Como faço bolo?": "r01"},
    )

    assert pares == [("t1", "r01")]


class ClienteFalso:
    """API do Langfuse com as observações da sessão e notas que chegam aos poucos."""

    def __init__(self, notas_por_leitura):
        self._notas = list(notas_por_leitura)
        self.leituras = 0
        observacoes = [
            SimpleNamespace(trace_id="t1", input=json.dumps({"pergunta": "Bolo?"})),
            SimpleNamespace(trace_id="t2", input=json.dumps({"pergunta": "Arroz?"})),
        ]
        self.api = SimpleNamespace(
            observations=SimpleNamespace(
                get_many=lambda **f: SimpleNamespace(
                    data=observacoes if f.get("cursor") is None else [],
                    meta=SimpleNamespace(cursor=None),
                )
            ),
            scores=SimpleNamespace(get_many=self._scores),
        )

    def _scores(self, **filtros):
        if filtros.get("cursor") is None:
            self.leituras += 1
        dados = self._notas[min(self.leituras, len(self._notas)) - 1]
        return SimpleNamespace(data=dados, meta=SimpleNamespace(cursor=None))

    def get_trace_url(self, trace_id):
        return f"https://langfuse/traces/{trace_id}"


def _score(trace, nome, valor):
    return SimpleNamespace(trace_id=trace, name=nome, value=valor, comment=None)


def test_coleta_espera_ate_chegarem_todas_as_notas():
    cliente = ClienteFalso(
        [
            [_score("t1", "fidelidade", 1.0)],
            [_score("t1", "fidelidade", 1.0), _score("t2", "fidelidade", 0.0)],
        ]
    )
    pausas = []

    notas = coletar(
        LeitorDeNotas(cliente),
        "sessao",
        "miau-ricio.pergunta",
        "pergunta",
        {"Bolo?": "r01", "Arroz?": "r02"},
        ["fidelidade"],
        intervalo=30,
        dormir=pausas.append,
        relogio=lambda: 0.0,
    )

    assert pausas == [30]
    assert notas.medias == {"fidelidade": 0.5}
    assert notas.piores[0]["trace"] == "https://langfuse/traces/t2"


def test_coleta_para_no_tempo_limite_com_notas_faltando():
    cliente = ClienteFalso([[_score("t1", "fidelidade", 1.0)]])
    tempos = iter([0.0, 10.0, 20.0, 30.0])

    notas = coletar(
        LeitorDeNotas(cliente),
        "sessao",
        "miau-ricio.pergunta",
        "pergunta",
        {"Bolo?": "r01", "Arroz?": "r02"},
        ["fidelidade"],
        tempo_limite=15,
        dormir=lambda s: None,
        relogio=lambda: next(tempos),
    )

    assert notas.sem_nota == {"fidelidade": ["r02"]}
    assert "| fidelidade | 1.00 | 1 | 1 |" in formatar_notas(notas)


def test_resultado_sem_sessao_explica_que_precisa_da_avaliacao_pela_api(tmp_path):
    arquivo = tmp_path / "r.json"
    arquivo.write_text(json.dumps({"resultados": []}))

    with pytest.raises(SystemExit, match="--api-url"):
        acrescentar_notas_ao_resultado(arquivo, None, "o", "c", {}, ["x"], 1, 1)


def test_notas_sao_gravadas_no_resultado(tmp_path):
    arquivo = tmp_path / "r.json"
    arquivo.write_text(json.dumps({"sessao": "s", "acuracia": 0.8}))
    cliente = ClienteFalso(
        [[_score("t1", "fidelidade", 1.0), _score("t2", "fidelidade", 1.0)]]
    )

    acrescentar_notas_ao_resultado(
        arquivo, cliente, "miau-ricio.pergunta", "pergunta",
        {"Bolo?": "r01", "Arroz?": "r02"}, ["fidelidade"], 60, 1,
    )  # fmt: skip

    dados = json.loads(arquivo.read_text())
    assert dados["acuracia"] == 0.8
    assert dados["juiz"]["medias"] == {"fidelidade": 1.0}


def test_notas_da_api_v3_vem_pelo_subject_e_nao_pela_sessao():
    """As notas dos evaluators não guardam a sessão: o trace vem em `subject`."""
    pedidos = []

    def scores(**filtros):
        pedidos.append(filtros)
        dados = [
            SimpleNamespace(name="fidelidade", value=0.5, comment="Inventou o forno.",
                            subject={"kind": "observation", "trace_id": "t1"}),
            SimpleNamespace(name="fidelidade", value=0.0, comment=None,
                            subject={"kind": "observation", "trace_id": "de-outra-sessao"}),
        ] if filtros.get("cursor") is None else []  # fmt: skip
        return SimpleNamespace(data=dados, meta=SimpleNamespace(cursor=None))

    cliente = SimpleNamespace(
        api=SimpleNamespace(scores=SimpleNamespace(get_many=scores))
    )
    leitor = LeitorDeNotas(cliente)
    leitor.inicio = "2026-12-04T20:30:00Z"

    notas = leitor.notas(["t1", "t2"], ["fidelidade"])

    assert notas == [Nota("t1", "fidelidade", 0.5, "Inventou o forno.")]
    assert "session_id" not in pedidos[0]
    assert pedidos[0]["name"] == "fidelidade"
    assert pedidos[0]["from_timestamp"] == "2026-12-04T20:30:00Z"
    assert "subject" in pedidos[0]["fields"]
