"""Testes da primeira página do PDF como imagem (spec 94)."""

from pathlib import Path

import pymupdf
import pytest
from PIL import Image

from economia.leitura_documentos.infraestrutura.pdf import (
    PdfIlegivel,
    primeira_pagina_como_imagem,
)


def criar_pdf(caminho: Path, paginas: int = 1, senha: str | None = None) -> Path:
    """Cria um PDF fictício com o número da página escrito em cada uma."""

    with pymupdf.open() as documento:
        for numero in range(1, paginas + 1):
            pagina = documento.new_page(width=226, height=600)
            pagina.insert_text((20, 40), f"NOTA FICTICIA PAGINA {numero}")
        opcoes = {}
        if senha:
            opcoes = {
                "encryption": pymupdf.PDF_ENCRYPT_AES_256,
                "user_pw": senha,
                "owner_pw": senha,
            }
        documento.save(caminho, **opcoes)
    return caminho


def test_renderiza_a_primeira_pagina_em_png(tmp_path: Path) -> None:
    pdf = criar_pdf(tmp_path / "nota.pdf")
    destino = primeira_pagina_como_imagem(pdf, tmp_path / "nota.png")

    with Image.open(destino) as imagem:
        assert imagem.format == "PNG"
        # 226 x 600 pontos a 200 dpi
        assert imagem.size == (628, 1667)


def test_le_so_a_primeira_pagina(tmp_path: Path) -> None:
    pdf = criar_pdf(tmp_path / "nota.pdf", paginas=3)
    destino = primeira_pagina_como_imagem(pdf, tmp_path / "nota.png", dpi=72)

    with Image.open(destino) as imagem:
        assert imagem.size == (226, 600)


def test_pdf_corrompido(tmp_path: Path) -> None:
    pdf = tmp_path / "nota.pdf"
    pdf.write_bytes(b"%PDF-1.7\nisto nao e um pdf")

    with pytest.raises(PdfIlegivel):
        primeira_pagina_como_imagem(pdf, tmp_path / "nota.png")


def test_pdf_com_senha(tmp_path: Path) -> None:
    pdf = criar_pdf(tmp_path / "nota.pdf", senha="senha-ficticia")

    with pytest.raises(PdfIlegivel, match="senha"):
        primeira_pagina_como_imagem(pdf, tmp_path / "nota.png")
    assert not (tmp_path / "nota.png").exists()
