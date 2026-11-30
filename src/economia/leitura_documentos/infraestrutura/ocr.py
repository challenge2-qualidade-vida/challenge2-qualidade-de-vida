"""Adaptadores de OCR: docTR (principal) e RapidOCR (fallback), na CPU.

Escolhidos no benchmark de OCR de 29/11/2026 (docs/semana-5/benchmark-ocr.md). Os modelos
são carregados uma vez por processo do worker. As palavras viram linhas pela altura, para a
descrição e os valores de um item ficarem na mesma linha, como no cupom.
"""

import logging
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps

from economia.leitura_documentos.aplicacao.portas_leitura import LeituraDaImagem
from economia.leitura_documentos.dominio.nota_fiscal import (
    Leitura,
    LinhaLida,
    MecanismoDeLeitura,
)

logger = logging.getLogger(__name__)

# na rotação certa, o OCR lê muitas palavras com confiança alta: dá para parar cedo
CONFIANCA_PARA_ACEITAR_SEM_GIRAR = 0.85
PALAVRAS_PARA_ACEITAR_SEM_GIRAR = 15


def montar_linhas(palavras: list[tuple[float, float, float, str, float]]) -> Leitura:
    """Agrupa palavras (y do centro, altura, x, texto, confiança) em linhas da página."""
    palavras = sorted(palavras, key=lambda p: p[0])
    linhas: list[list[tuple[float, float, float, str, float]]] = []
    for palavra in palavras:
        if linhas:
            ultima = linhas[-1]
            y_medio = sum(p[0] for p in ultima) / len(ultima)
            altura = sum(p[1] for p in ultima) / len(ultima)
            if abs(palavra[0] - y_medio) < 0.5 * altura:
                ultima.append(palavra)
                continue
        linhas.append([palavra])

    lidas = []
    for linha in linhas:
        ordenada = sorted(linha, key=lambda p: p[2])
        lidas.append(
            LinhaLida(
                texto=" ".join(p[3] for p in ordenada),
                confianca=min(p[4] for p in ordenada),
                palavras=tuple((p[3], p[4]) for p in ordenada),
            )
        )
    confiancas = [p[4] for p in palavras]
    media = sum(confiancas) / len(confiancas) if confiancas else None
    return Leitura(linhas=tuple(lidas), confianca_media=media)


def abrir_imagem(caminho: Path) -> np.ndarray:
    """Abre a foto aplicando a rotação gravada pela câmera (EXIF)."""
    with Image.open(caminho) as imagem:
        return np.array(ImageOps.exif_transpose(imagem).convert("RGB"))


@cache
def _modelo_doctr():
    from doctr.models import ocr_predictor

    return ocr_predictor(pretrained=True)


@cache
def _modelo_rapidocr():
    from rapidocr import RapidOCR

    return RapidOCR()


class LeitorDocTR:
    """OCR principal. Tenta as rotações de 90° até achar a de leitura (foto deitada)."""

    def ler(self, caminho: Path) -> LeituraDaImagem:
        original = abrir_imagem(caminho)
        melhor: tuple[float, Leitura, np.ndarray] | None = None
        for k in range(4):
            pagina = np.ascontiguousarray(np.rot90(original, k))
            leitura = self._ler_pagina(pagina)
            # palavras de 3 letras ou mais: na rotação certa, muitas e com confiança alta
            confiaveis = [
                confianca
                for linha in leitura.linhas
                for palavra, confianca in linha.palavras
                if len(palavra) >= 3
            ]
            pontuacao = sum(confiaveis)
            if melhor is None or pontuacao > melhor[0]:
                melhor = (pontuacao, leitura, pagina)
            if (
                k == 0
                and (leitura.confianca_media or 0) >= CONFIANCA_PARA_ACEITAR_SEM_GIRAR
                and len(confiaveis) >= PALAVRAS_PARA_ACEITAR_SEM_GIRAR
            ):
                break
        _, leitura, pagina = melhor
        return LeituraDaImagem(leitura=leitura, pagina=pagina)

    def _ler_pagina(self, pagina: np.ndarray) -> Leitura:
        altura, largura = pagina.shape[:2]
        documento = _modelo_doctr()([pagina]).pages[0]
        palavras = []
        for bloco in documento.blocks:
            for linha in bloco.lines:
                for palavra in linha.words:
                    (x0, y0), (_x1, y1) = palavra.geometry
                    palavras.append(
                        (
                            (y0 + y1) / 2 * altura,
                            max((y1 - y0) * altura, 1.0),
                            x0 * largura,
                            palavra.value,
                            float(palavra.confidence),
                        )
                    )
        return montar_linhas(palavras)


class LeitorRapidOCR:
    """OCR de fallback, sobre a página já desvirada pelo docTR."""

    def ler_pagina(self, pagina: Any) -> Leitura:
        resultado = _modelo_rapidocr()(pagina)
        palavras = []
        if resultado.boxes is not None:
            for caixa, texto, confianca in zip(
                resultado.boxes, resultado.txts, resultado.scores, strict=True
            ):
                ys = [p[1] for p in caixa]
                xs = [p[0] for p in caixa]
                palavras.append(
                    (
                        (min(ys) + max(ys)) / 2,
                        max(max(ys) - min(ys), 1.0),
                        min(xs),
                        texto,
                        float(confianca),
                    )
                )
        leitura = montar_linhas(palavras)
        return Leitura(
            linhas=leitura.linhas,
            confianca_media=leitura.confianca_media,
            mecanismo=MecanismoDeLeitura.OCR_FALLBACK,
        )
