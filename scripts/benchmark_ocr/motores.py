"""Adaptadores dos OCRs comparados no benchmark.

Cada motor recebe o caminho de uma imagem normalizada e devolve `Leitura`: o texto em
linhas (na ordem de leitura) e as confianças por trecho, quando o motor fornece. Os
imports ficam dentro de cada motor para que um motor quebrado não impeça os outros.
"""

import base64
import io
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Leitura:
    texto: str
    confiancas: list[float] = field(default_factory=list)


# ---------------------------------------------------------------- montagem de linhas
def montar_linhas(caixas: list[tuple[list, str, float]]) -> Leitura:
    """Agrupa caixas (polígono, texto, confiança) em linhas pela altura do centro.

    Os motores de detecção devolvem trechos soltos; num cupom a descrição e o valor do
    item ficam na mesma linha, então agrupar por linha é o que torna o texto utilizável.
    """
    itens = []
    for poligono, texto, confianca in caixas:
        ys = [p[1] for p in poligono]
        xs = [p[0] for p in poligono]
        itens.append(
            {
                "y": (min(ys) + max(ys)) / 2,
                "h": max(max(ys) - min(ys), 1),
                "x": min(xs),
                "texto": texto,
                "confianca": float(confianca),
            }
        )
    itens.sort(key=lambda i: i["y"])

    linhas: list[list[dict]] = []
    for item in itens:
        if linhas:
            ultima = linhas[-1]
            y_medio = sum(i["y"] for i in ultima) / len(ultima)
            h_medio = sum(i["h"] for i in ultima) / len(ultima)
            if abs(item["y"] - y_medio) < 0.5 * h_medio:
                ultima.append(item)
                continue
        linhas.append([item])

    texto = "\n".join(
        " ".join(i["texto"] for i in sorted(linha, key=lambda i: i["x"]))
        for linha in linhas
    )
    return Leitura(texto, [i["confianca"] for i in itens])


# ---------------------------------------------------------------- motores
def _rapidocr() -> Callable[[Path], Leitura]:
    from rapidocr_onnxruntime import RapidOCR

    motor = RapidOCR()

    def ler(caminho: Path) -> Leitura:
        resultado, _ = motor(str(caminho))
        return montar_linhas([(c, t, s) for c, t, s in (resultado or [])])

    return ler


def _paddleocr() -> Callable[[Path], Leitura]:
    from paddleocr import PaddleOCR

    motor = PaddleOCR(use_angle_cls=True, lang="pt", show_log=False)

    def ler(caminho: Path) -> Leitura:
        resultado = motor.ocr(str(caminho), cls=True)
        caixas = [(c, t, s) for c, (t, s) in (resultado[0] or [])] if resultado else []
        return montar_linhas(caixas)

    return ler


def _easyocr() -> Callable[[Path], Leitura]:
    import easyocr

    motor = easyocr.Reader(["pt"], gpu=False, verbose=False)

    def ler(caminho: Path) -> Leitura:
        return montar_linhas(motor.readtext(str(caminho)))

    return ler


def _doctr() -> Callable[[Path], Leitura]:
    from doctr.io import DocumentFile
    from doctr.models import ocr_predictor

    motor = ocr_predictor(
        pretrained=True, detect_orientation=True, straighten_pages=True
    )

    def ler(caminho: Path) -> Leitura:
        pagina = motor(DocumentFile.from_images(str(caminho))).pages[0]
        linhas, confiancas = [], []
        for bloco in pagina.blocks:
            for linha in bloco.lines:
                linhas.append(" ".join(p.value for p in linha.words))
                confiancas.extend(p.confidence for p in linha.words)
        return Leitura("\n".join(linhas), confiancas)

    return ler


def _tesseract() -> Callable[[Path], Leitura]:
    import pytesseract
    from PIL import Image

    pytesseract.get_tesseract_version()  # falha cedo se o binário não estiver instalado

    def ler(caminho: Path) -> Leitura:
        with Image.open(caminho) as imagem:
            # psm 6: bloco único de texto, o que mais se aproxima de um cupom
            texto = pytesseract.image_to_string(imagem, lang="por", config="--psm 6")
            dados = pytesseract.image_to_data(
                imagem,
                lang="por",
                config="--psm 6",
                output_type=pytesseract.Output.DICT,
            )
        confiancas = [float(c) / 100 for c in dados["conf"] if float(c) >= 0]
        return Leitura(texto, confiancas)

    return ler


# Prompt experimental do benchmark. No produto, o prompt fica no Langfuse
# (regra do AGENTS.md), por exemplo como `recibaldo/transcrever-comprovante`.
PROMPT_TRANSCRICAO = (
    "Transcreva todo o texto desta imagem, linha por linha, exatamente como está impresso, "
    "mantendo números, vírgulas e abreviações. Não corrija, não resuma e não comente. "
    "Se a imagem estiver girada, transcreva na orientação de leitura correta. "
    "Se não houver texto legível, responda apenas: ILEGIVEL"
)


def _ollama(modelo: str) -> Callable[[], Callable[[Path], Leitura]]:
    def criar() -> Callable[[Path], Leitura]:
        import requests
        from PIL import Image

        url = os.environ.get("OLLAMA_URL", "http://localhost:11434")

        def ler(caminho: Path) -> Leitura:
            with Image.open(caminho) as imagem:
                imagem.thumbnail((1600, 1600))
                buffer = io.BytesIO()
                imagem.save(buffer, "JPEG", quality=90)
            resposta = requests.post(
                f"{url}/api/chat",
                json={
                    "model": modelo,
                    "stream": False,
                    "think": False,
                    "options": {"temperature": 0, "num_ctx": 8192},
                    "messages": [
                        {
                            "role": "user",
                            "content": PROMPT_TRANSCRICAO,
                            "images": [base64.b64encode(buffer.getvalue()).decode()],
                        }
                    ],
                },
                timeout=900,
            )
            resposta.raise_for_status()
            return Leitura(resposta.json()["message"]["content"])

        return ler

    return criar


MOTORES: dict[str, Callable[[], Callable[[Path], Leitura]]] = {
    "tesseract": _tesseract,
    "rapidocr": _rapidocr,
    "paddleocr": _paddleocr,
    "easyocr": _easyocr,
    "doctr": _doctr,
    "ollama-gemma3-12b": _ollama("gemma3:12b"),
    "ollama-qwen3.5-9b": _ollama("qwen3.5:9b"),
}
