"""Normaliza as imagens do benchmark de OCR.

Converte HEIC para JPEG, aplica a rotação do EXIF e limita o maior lado,
para que todos os OCRs recebam exatamente a mesma entrada.

Uso:
    .venv/bin/python preparar.py --origem "<pasta com as imagens>" \
        --destino ../../data/benchmark_ocr
"""

import argparse
import hashlib
import json
from pathlib import Path

import pillow_heif
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()

EXTENSOES = {".jpg", ".jpeg", ".png", ".heic"}
MAIOR_LADO = 2400


def identificador(caminho: Path) -> str:
    """Identificador estável: prefixo do SHA-256 do arquivo original."""
    return hashlib.sha256(caminho.read_bytes()).hexdigest()[:12]


def normalizar(caminho: Path, destino: Path) -> dict:
    with Image.open(caminho) as imagem:
        imagem = ImageOps.exif_transpose(imagem).convert("RGB")
        largura, altura = imagem.size
        imagem.thumbnail((MAIOR_LADO, MAIOR_LADO))
        imagem.save(destino, "JPEG", quality=92)
    return {"original": caminho.name, "largura": largura, "altura": altura}


def folhas_de_contato(itens: list[tuple[str, Path]], pasta: Path) -> None:
    """Gera mosaicos numerados (5 x 4) para classificar as imagens à vista."""
    from PIL import ImageDraw

    colunas, linhas, celula = 5, 4, 300
    por_folha = colunas * linhas
    for inicio in range(0, len(itens), por_folha):
        folha = Image.new("RGB", (colunas * celula, linhas * (celula + 24)), "white")
        desenho = ImageDraw.Draw(folha)
        for posicao, (ident, arquivo) in enumerate(itens[inicio : inicio + por_folha]):
            x = (posicao % colunas) * celula
            y = (posicao // colunas) * (celula + 24)
            with Image.open(arquivo) as miniatura:
                miniatura.thumbnail((celula - 6, celula - 6))
                folha.paste(miniatura, (x + 3, y + 27))
            desenho.text((x + 4, y + 4), ident, fill="red")
        folha.save(pasta / f"folha_{inicio // por_folha:02d}.jpg", quality=80)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origem", type=Path, required=True)
    parser.add_argument("--destino", type=Path, required=True)
    args = parser.parse_args()

    normalizadas = args.destino / "normalizadas"
    folhas = args.destino / "folhas"
    normalizadas.mkdir(parents=True, exist_ok=True)
    folhas.mkdir(parents=True, exist_ok=True)

    indice: dict[str, dict] = {}
    for caminho in sorted(args.origem.iterdir()):
        if caminho.suffix.lower() not in EXTENSOES:
            continue
        ident = identificador(caminho)
        if ident in indice:  # arquivo duplicado
            indice[ident].setdefault("duplicatas", []).append(caminho.name)
            continue
        saida = normalizadas / f"{ident}.jpg"
        if saida.exists():
            with Image.open(caminho) as imagem:
                largura, altura = ImageOps.exif_transpose(imagem).size
            indice[ident] = {
                "original": caminho.name,
                "largura": largura,
                "altura": altura,
            }
        else:
            indice[ident] = normalizar(caminho, saida)

    (args.destino / "indice.json").write_text(
        json.dumps(indice, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    folhas_de_contato([(i, normalizadas / f"{i}.jpg") for i in indice], folhas)
    print(f"{len(indice)} imagens únicas em {normalizadas}")


if __name__ == "__main__":
    main()
