"""Primeira página do PDF da nota como imagem, para a mesma leitura da foto (spec 94)."""

from pathlib import Path

import pymupdf

DPI_DA_LEITURA = 200


class PdfIlegivel(Exception):
    """O PDF não abre: corrompido, protegido por senha ou sem páginas."""


def primeira_pagina_como_imagem(
    caminho: Path, destino: Path, dpi: int = DPI_DA_LEITURA
) -> Path:
    """Renderiza a primeira página do PDF em PNG no destino e devolve o destino."""

    try:
        documento = pymupdf.open(caminho)
    except Exception as erro:  # o PyMuPDF levanta tipos diferentes por versão
        raise PdfIlegivel("O PDF não abriu.") from erro

    with documento:
        if documento.needs_pass:
            raise PdfIlegivel("O PDF está protegido por senha.")
        if documento.page_count == 0:
            raise PdfIlegivel("O PDF não tem páginas.")
        imagem = documento.load_page(0).get_pixmap(dpi=dpi, alpha=False)
        imagem.save(destino)

    return destino
