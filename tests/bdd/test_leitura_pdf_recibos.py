"""Passos dos cenários da spec 94 (specs/94-leitura-pdf-recibos/cenarios.feature).

A leitura da foto (OCR, Miau-ricio e gasto do mês) é um dublê: os cenários exercitam a
passagem do PDF para a imagem e o fim do PDF que não abre.
"""

from pathlib import Path

import pytest
from PIL import Image
from pytest_bdd import given, parsers, scenario, then, when

from economia.worker import processar_documento as worker
from tests.leitura_documentos.test_pdf import criar_pdf

FEATURE = "94-leitura-pdf-recibos/cenarios.feature"


@scenario(FEATURE, "PDF da nota é lido como a foto")
def test_pdf_lido_como_foto() -> None:
    pass


@scenario(FEATURE, "Só a primeira página entra na leitura")
def test_so_a_primeira_pagina() -> None:
    pass


@scenario(FEATURE, "PDF que não abre termina com uma mensagem clara")
def test_pdf_que_nao_abre() -> None:
    pass


@pytest.fixture
def contexto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    dados: dict = {"pasta": tmp_path, "imagens": []}

    def leitura_da_foto(arquivo):
        caminho = arquivo["caminho_arquivo"]
        with Image.open(caminho) as imagem:
            dados["imagens"].append((caminho, imagem.size))
        return {"status": "concluido", "resposta": "lida"}

    monkeypatch.setattr(worker, "processar_imagem", leitura_da_foto)
    return dados


@given(parsers.parse("um PDF de nota fiscal com uma página"))
def pdf_de_uma_pagina(contexto: dict) -> None:
    contexto["pdf"] = criar_pdf(contexto["pasta"] / "nota.pdf")


@given(parsers.parse("um PDF de nota fiscal com três páginas"))
def pdf_de_tres_paginas(contexto: dict) -> None:
    contexto["pdf"] = criar_pdf(contexto["pasta"] / "nota.pdf", paginas=3)


@given(parsers.parse('um arquivo "{nome}" corrompido'))
def pdf_corrompido(contexto: dict, nome: str) -> None:
    caminho = contexto["pasta"] / nome
    caminho.write_bytes(b"%PDF-1.7\ncorrompido")
    contexto["pdf"] = caminho


@when("o worker processar o PDF")
def processar(contexto: dict) -> None:
    contexto["resultado"] = worker.processar_pdf(
        {
            "documento_id": "doc-94",
            "pergunta": "Quanto gastei?",
            "caminho_arquivo": contexto["pdf"],
            "tipo": "pdf",
        }
    )


@then("a primeira página deve ser lida pelo mesmo caminho da foto")
def lida_como_foto(contexto: dict) -> None:
    assert contexto["resultado"]["status"] == "concluido"
    assert len(contexto["imagens"]) == 1


@then("a imagem intermediária deve ser apagada no fim")
def imagem_apagada(contexto: dict) -> None:
    caminho, _ = contexto["imagens"][0]
    assert not caminho.exists()


@then("só a primeira página deve virar imagem")
def so_uma_pagina(contexto: dict) -> None:
    assert len(contexto["imagens"]) == 1
    # a página tem 226 x 600 pontos: uma página só, não as três empilhadas
    _, (largura, altura) = contexto["imagens"][0]
    assert altura < largura * 3


@then(parsers.parse('o documento deve ficar com a situação "{situacao}"'))
def situacao(contexto: dict, situacao: str) -> None:
    assert contexto["resultado"]["status"] == situacao


@then("a mensagem deve pedir outro PDF ou a foto da nota")
def mensagem(contexto: dict) -> None:
    assert "outro PDF ou uma foto" in contexto["resultado"]["mensagem_erro"]
    assert contexto["imagens"] == []
