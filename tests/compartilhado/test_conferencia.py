"""Conferências de qualidade dos dados (spec 140)."""

import json

from economia.compartilhado.conferencia import (
    Conferencia,
    Problema,
    conferir_contagem,
    formatar,
    gravar,
)
from economia.pesquisa_evidencias.aplicacao.conferencia_da_base import (
    AVISO_SEM_PDFS,
    DocumentoIndexado,
    conferir_indice,
    conferir_manifesto,
)
from economia.receitas.aplicacao.conferencia_dos_dados import conferir_perguntas
from economia.verificacao.aplicacao.conferencia_dos_dados import conferir_casos

FONTE = {
    "arquivo": "orientacao-alimentar/guia.pdf",
    "titulo": "Guia Alimentar",
    "instituicao": "Ministério da Saúde",
    "url": "https://exemplo.gov.br/guia",
}
LICENCAS = {"guia-alimentar.md": "Arquivo: guia.pdf, domínio público."}


def _tipos(conferencia):
    return [(p.tipo, p.item) for p in conferencia.problemas]


# --- base de evidências -------------------------------------------------------------


def test_manifesto_completo_com_pdf_e_licenca_passa():
    conferencia = conferir_manifesto([FONTE], LICENCAS, {FONTE["arquivo"]})

    assert conferencia.ok
    assert conferencia.avisos == []


def test_pdf_sem_entrada_no_manifesto_e_apontado():
    conferencia = conferir_manifesto(
        [FONTE], LICENCAS, {FONTE["arquivo"], "artigos-cientificos/artigo.pdf"}
    )

    assert _tipos(conferencia) == [("sem_entrada", "artigos-cientificos/artigo.pdf")]


def test_entrada_sem_pdf_e_apontada():
    conferencia = conferir_manifesto([FONTE], LICENCAS, {"outra/coisa.pdf"})

    assert ("arquivo_ausente", FONTE["arquivo"]) in _tipos(conferencia)


def test_sem_pdfs_locais_so_avisa_para_rodar_o_dvc_pull():
    conferencia = conferir_manifesto([FONTE], LICENCAS, set())

    assert conferencia.ok
    assert conferencia.avisos == [AVISO_SEM_PDFS]
    assert "dvc pull" in AVISO_SEM_PDFS


def test_licenca_com_o_mesmo_nome_do_pdf_vale():
    assert conferir_manifesto([FONTE], {"guia.md": "sem citação"}, None).ok


def test_fonte_sem_licenca_campo_vazio_e_duplicada():
    sem_url = {**FONTE, "url": " "}

    conferencia = conferir_manifesto([sem_url, sem_url], {"outro.md": "nada"}, None)

    assert _tipos(conferencia) == [
        ("campo_vazio", FONTE["arquivo"]),
        ("sem_licenca", FONTE["arquivo"]),
        ("campo_vazio", FONTE["arquivo"]),
        ("duplicado", FONTE["arquivo"]),
        ("sem_licenca", FONTE["arquivo"]),
    ]


def test_indice_contra_o_manifesto():
    indexados = {
        "fora/do-manifesto.pdf": DocumentoIndexado(4, frozenset({"h1"})),
        FONTE["arquivo"]: DocumentoIndexado(10, frozenset({"h1", "h2"})),
    }
    outra = {**FONTE, "arquivo": "seguranca/nao-indexado.pdf"}

    conferencia = conferir_indice([FONTE, outra], indexados)

    assert _tipos(conferencia) == [
        ("nao_indexado", "seguranca/nao-indexado.pdf"),
        ("fora_do_manifesto", "fora/do-manifesto.pdf"),
        ("versoes_misturadas", FONTE["arquivo"]),
    ]


# --- índice das receitas --------------------------------------------------------------


def test_colecao_menor_que_o_manifesto_aponta_a_diferenca():
    [problema] = conferir_contagem("base_conhecimento_e5", 6000, 6151).problemas

    assert problema.tipo == "contagem_diferente"
    assert "151 trechos a menos" in problema.detalhe


def test_colecao_igual_ao_manifesto_passa_e_ausente_reprova():
    assert conferir_contagem("c", 10, 10).ok
    assert _tipos(conferir_contagem("c", None, 10)) == [("colecao_ausente", "c")]


# --- conjuntos de avaliação ------------------------------------------------------------


def test_pergunta_que_deve_responder_sem_gabarito_e_apontada():
    perguntas = [
        {"id": "r01", "pergunta": "Bolo?", "comportamento": "responder"},
        {"id": "r01", "pergunta": " ", "esperados": [{"documento_id": "a"}]},
        {"id": "r03", "pergunta": "Preço?", "comportamento": "promocao"},
        {
            "id": "r04",
            "pergunta": "Arroz?",
            "esperados": [{"documento_id": ""}],
            "resposta_referencia": "",
        },
    ]

    conferencia = conferir_perguntas(perguntas)

    assert _tipos(conferencia) == [
        ("sem_gabarito", "r01"),
        ("id_repetido", "r01"),
        ("pergunta_vazia", "r01"),
        ("comportamento_invalido", "r03"),
        ("gabarito_sem_documento", "r04"),
        ("referencia_vazia", "r04"),
    ]
    assert "r01" in conferencia.avisos[0]


def test_casos_da_verificacao():
    casos = [
        {"id": "v01", "alegacao": "A", "classificacao_esperada": "reciclada"},
        {"id": "v01", "alegacao": "", "classificacao_esperada": "verdadeira"},
    ]

    conferencia = conferir_casos(casos)

    assert _tipos(conferencia) == [
        ("id_repetido", "v01"),
        ("alegacao_vazia", "v01"),
        ("classificacao_invalida", "v01"),
    ]
    assert "nova, parcial" in conferencia.avisos[0]


# --- saída -----------------------------------------------------------------------------


def test_formatar_e_gravar(tmp_path):
    conferencia = Conferencia(
        [Problema("sem_licenca", "a.pdf", "sem licença")], ["aviso"]
    )

    texto = formatar(conferencia, "Base")
    gravar(conferencia, tmp_path / "c.json")

    assert "| sem_licenca | a.pdf | sem licença |" in texto
    assert "> Aviso: aviso" in texto
    assert json.loads((tmp_path / "c.json").read_text()) == {
        "ok": False,
        "problemas": [
            {"tipo": "sem_licenca", "item": "a.pdf", "detalhe": "sem licença"}
        ],
        "avisos": ["aviso"],
    }
    assert "Nenhum problema" in formatar(Conferencia(), "Base")
