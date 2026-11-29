import pytest

from economia.verificacao.dominio.evidencias import (
    DocumentoEvidencia,
    EvidenciaRecuperada,
    FonteEvidencia,
    TrechoEvidencia,
)

FONTE = FonteEvidencia(titulo="Guia alimentar", instituicao="Ministério da Saúde")
DOCUMENTO = DocumentoEvidencia(id="guia", fonte=FONTE)
TRECHO = TrechoEvidencia(
    id="guia_t01", documento_id="guia", texto="Prefira alimentos in natura."
)


def test_cria_evidencia_valida():
    evidencia = EvidenciaRecuperada(trecho=TRECHO, documento=DOCUMENTO, score=0.87)

    assert evidencia.documento.fonte.titulo == "Guia alimentar"
    assert evidencia.score == 0.87


@pytest.mark.parametrize(
    ("campos", "mensagem"),
    [({"titulo": " "}, "título"), ({"instituicao": ""}, "instituição")],
)
def test_fonte_recusa_campos_vazios(campos, mensagem):
    dados = {"titulo": "Guia", "instituicao": "Ministério"} | campos

    with pytest.raises(ValueError, match=mensagem):
        FonteEvidencia(**dados)


def test_documento_recusa_identificador_vazio():
    with pytest.raises(ValueError, match="identificador"):
        DocumentoEvidencia(id=" ", fonte=FONTE)


@pytest.mark.parametrize(
    ("campos", "mensagem"),
    [({"id": ""}, "identificador"), ({"texto": "  "}, "conter texto")],
)
def test_trecho_recusa_campos_vazios(campos, mensagem):
    dados = {"id": "t01", "documento_id": "guia", "texto": "Texto."} | campos

    with pytest.raises(ValueError, match=mensagem):
        TrechoEvidencia(**dados)


def test_evidencia_recusa_trecho_de_outro_documento():
    trecho = TrechoEvidencia(id="t01", documento_id="outro", texto="Texto.")

    with pytest.raises(ValueError, match="mesmo identificador"):
        EvidenciaRecuperada(trecho=trecho, documento=DOCUMENTO, score=0.5)


@pytest.mark.parametrize("score", [-1.01, 1.01])
def test_evidencia_recusa_score_fora_do_intervalo(score):
    with pytest.raises(ValueError, match="entre -1 e 1"):
        EvidenciaRecuperada(trecho=TRECHO, documento=DOCUMENTO, score=score)
