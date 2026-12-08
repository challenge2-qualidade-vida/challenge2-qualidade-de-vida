from types import SimpleNamespace

from economia.api.observabilidade import (
    TAMANHO_DO_TRECHO_PARA_O_JUIZ,
    ObservadorDePerguntas,
    RegistroDaPergunta,
    scores_da_resposta,
)
from economia.receitas.aplicacao.responder_pergunta import AVISO_DE_PRECO


def resposta(texto="Guarde secas [1].", encontrou=True, fontes=("Embrapa",)):
    return SimpleNamespace(texto=texto, encontrou=encontrou, fontes=list(fontes))


def test_scores_de_uma_resposta_com_fonte():
    assert scores_da_resposta(resposta(), "como conservo alface?", 1.23456) == {
        "encontrou": 1.0,
        "fonte_citada": 1.0,
        "latencia_s": 1.235,
        "erro": 0.0,
    }


def test_pergunta_de_preco_tem_o_score_do_aviso():
    aviso = resposta(texto=AVISO_DE_PRECO, encontrou=False, fontes=())
    scores = scores_da_resposta(aviso, "quanto custa o arroz hoje?", 0.1)
    assert scores["aviso_de_preco"] == 1.0
    assert scores["fonte_citada"] == 0.0


def test_pergunta_que_nao_e_de_preco_nao_tem_o_score_do_aviso():
    assert "aviso_de_preco" not in scores_da_resposta(resposta(), "como conservo?", 0.1)


def test_sem_cliente_o_registro_nao_faz_nada():
    with ObservadorDePerguntas(None).registrar("pergunta") as registro:
        registro.concluir("pergunta", resposta(), 1.0)
        registro.falhar(RuntimeError("x"), 1.0)


def test_falha_ao_pontuar_nao_propaga():
    class ObservacaoQueFalha:
        def update(self, **_):
            raise ConnectionError("Langfuse fora do ar")

    RegistroDaPergunta(ObservacaoQueFalha()).falhar(RuntimeError("x"), 1.0)


class ObservacaoQueGuarda:
    def __init__(self):
        self.atualizacoes = []

    def update(self, **dados):
        self.atualizacoes.append(dados)

    def score(self, **_):
        pass


def _resposta_com_trechos():
    trechos = [
        SimpleNamespace(
            posicao=1, titulo="Bolo", acima_do_limiar=True, resumo="Bata os"
        ),
        SimpleNamespace(
            posicao=2, titulo="Pudim", acima_do_limiar=False, resumo="Leve"
        ),
        SimpleNamespace(
            posicao=3, titulo="Torta", acima_do_limiar=True, resumo="Misture"
        ),
    ]
    return SimpleNamespace(
        texto="Bata os ovos [1].",
        encontrou=True,
        fontes=[SimpleNamespace(descricao="Bolo. afrodite.json")],
        trechos_recuperados=trechos,
        limiar=0.845,
        segundos=1.0,
    )


def test_juiz_recebe_o_trecho_completo_e_nao_o_resumo():
    """O resumo cortava o modo de preparo, e o juiz dava fidelidade 0 a respostas fiéis (#140)."""
    observacao = ObservacaoQueGuarda()
    completo = "Bata os ovos com o açúcar. Modo de preparo: asse por 40 min a 180 °C."

    RegistroDaPergunta(observacao).concluir(
        "Bolo?", _resposta_com_trechos(), 1.0, [completo, "Leve ao forno.", "x" * 5000]
    )

    trechos = observacao.atualizacoes[0]["output"]["trechos"]
    assert trechos[0] == f"[1] Bolo: {completo}"
    assert len(trechos) == 2  # o trecho abaixo do limiar não vai
    assert trechos[1] == "[3] Torta: " + "x" * TAMANHO_DO_TRECHO_PARA_O_JUIZ


def test_sem_os_conteudos_vai_o_resumo():
    observacao = ObservacaoQueGuarda()

    RegistroDaPergunta(observacao).concluir("Bolo?", _resposta_com_trechos(), 1.0)

    assert observacao.atualizacoes[0]["output"]["trechos"] == [
        "[1] Bolo: Bata os",
        "[3] Torta: Misture",
    ]
