"""Tarja os dados pessoais das fotos da amostra antes de elas irem para o remoto do DVC.

Para cada foto normalizada da amostra:

1. o docTR lê a foto nas 4 rotações (0°, 90°, 180°, 270°) e fica com a de maior
   confiança, porque foto deitada faz as caixas das palavras caírem no lugar errado; as
   caixas voltam para a posição na foto original;
2. o texto da página passa pelo `anonimizar` (as mesmas regras do texto do OCR) e cada
   palavra que some do texto anonimizado é tarjada;
3. as linhas logo depois do CPF ou de "CONSUMIDOR" (o bloco com nome e endereço do
   consumidor) são tarjadas inteiras;
4. os QR codes são tarjados, porque abrem a nota completa na SEFAZ, com o CPF;
5. as tarjas manuais desenhadas na página de revisão são somadas, e as tarjas automáticas
   que a pessoa liberou (área marcada como "não é dado pessoal") são retiradas.

Grava a foto tarjada em data/benchmark_ocr/anonimizadas/<id>.jpg e as tarjas automáticas
em data/benchmark_ocr/tarjas/<id>.json. **Nada disso dispensa a conferência humana**: o
OCR pode não ler um nome, e então ele não é tarjado.

Uso:
    .venv/bin/python anonimizar_imagens.py              # toda a amostra
    .venv/bin/python anonimizar_imagens.py --ids ab12   # só algumas fotos
    .venv/bin/python anonimizar_imagens.py --so-desenhar  # reaplica as tarjas, sem OCR

Fotos retas já conferidas são mantidas como estão (use --refazer-conferidas para
recalcular). Qualquer foto recalculada volta para "a conferir".
"""

import argparse
import json
import re

import cv2
import numpy as np
from anonimizacao import (
    _ROTULO_SOZINHO,
    ROTULO_BOLETO,
    ROTULO_CONTA_SOZINHO,
    anonimizar,
)
from benchmark import DADOS, carregar_amostra, normalizar
from PIL import Image, ImageDraw

SAIDA = DADOS / "anonimizadas"
TARJAS = DADOS / "tarjas"
MARGEM = 0.15  # fração da altura da palavra acrescentada em volta da tarja

# Bloco do consumidor: começa numa linha com CPF ou CONSUMIDOR e vai até uma destas
# "CONSUMIDOR" sozinho no início da linha ou junto do CPF; o cabeçalho "Nota Fiscal de
# Consumidor Eletrônica" e "Consumidor não identificado" não abrem o bloco
_INICIO_CONSUMIDOR = re.compile(
    r"CPF|^\s*CONSUMIDOR\b(?!.*ELETR)(?!\s*N[AÃ]O\s*IDENTIFICADO)", re.IGNORECASE
)
_FIM_CONSUMIDOR = re.compile(
    r"NFC|N[UÚ]MERO|PROTOCOLO|S[EÉ]RIE|VIA\s+CONSUMIDOR|EMISS[AÃ]O|DATA", re.IGNORECASE
)
LINHAS_BLOCO_CONSUMIDOR = 5


def ponto_na_original(x: float, y: float, k: int, largura: int, altura: int):
    """Leva um ponto da foto girada por np.rot90(k) de volta para a foto original."""
    if k == 0:
        return x, y
    if k == 1:
        return largura - 1 - y, x
    if k == 2:
        return largura - 1 - x, altura - 1 - y
    return y, altura - 1 - x  # k == 3


def ler_palavras(motor, caminho) -> tuple[list[list[dict]], int]:
    """Linhas da página (palavras com retângulo em pixels da foto original) e a rotação.

    Lê a foto nas 4 rotações e escolhe a de maior soma de confiança: na rotação certa o
    OCR lê mais palavras e com mais certeza.
    """
    with Image.open(caminho) as imagem:
        original = np.array(imagem.convert("RGB"))
    altura, largura = original.shape[:2]

    melhor = None
    for k in range(4):
        girada = np.ascontiguousarray(np.rot90(original, k))
        pagina = motor([girada]).pages[0]
        pontuacao = sum(
            p.confidence
            for b in pagina.blocks
            for linha in b.lines
            for p in linha.words
            if len(p.value) >= 3
        )
        if melhor is None or pontuacao > melhor[0]:
            melhor = (pontuacao, k, pagina, girada.shape[:2])

    _, k, pagina, (altura_g, largura_g) = melhor
    linhas = []
    for bloco in pagina.blocks:
        for linha in bloco.lines:
            palavras = []
            for palavra in linha.words:
                (x0, y0), (x1, y1) = palavra.geometry
                cantos = [
                    ponto_na_original(x * largura_g, y * altura_g, k, largura, altura)
                    for x, y in ((x0, y0), (x1, y1))
                ]
                xs, ys = zip(*cantos, strict=True)
                retangulo = [min(xs), min(ys), max(xs), max(ys)]
                palavras.append({"texto": palavra.value, "poligono": retangulo})
            if palavras:
                linhas.append(palavras)
    return linhas, k


def palavras_pessoais(linhas: list[list[dict]]) -> list[list[float]]:
    """Polígonos das palavras que o anonimizador tiraria do texto."""
    textos = [" ".join(p["texto"] for p in linha) for linha in linhas]
    poligonos = []

    # linha a linha: o mascaramento por padrões pode juntar duas linhas num número só
    for i, (linha, texto_linha) in enumerate(zip(linhas, textos, strict=True)):
        sobra = normalizar(anonimizar(texto_linha))
        for palavra in linha:
            texto = normalizar(palavra["texto"])
            if len(texto) >= 2 and texto not in sobra:
                poligonos.append(palavra["poligono"])
        # rótulo sozinho na linha ("Favorecido", "Pagador"): o nome vem na de baixo
        sozinho = _ROTULO_SOZINHO.match(texto_linha) or ROTULO_CONTA_SOZINHO.match(
            texto_linha
        )
        # código de boleto: os números na mesma linha e nas até 3 linhas seguintes
        if ROTULO_BOLETO.search(texto_linha):
            for j in range(i, min(i + 4, len(linhas))):
                for palavra in linhas[j]:
                    # o OCR embaralha o código ("C29C0080000OVO05..."): basta ter dígitos
                    if sum(c.isdigit() for c in palavra["texto"]) >= 3:
                        poligonos.append(palavra["poligono"])
        if sozinho and i + 1 < len(linhas):
            poligonos.extend(p["poligono"] for p in linhas[i + 1])

    # bloco do consumidor: nome e endereço costumam vir sem rótulo depois do CPF
    i = 0
    while i < len(textos):
        if _INICIO_CONSUMIDOR.search(textos[i]):
            for j in range(i + 1, min(i + 1 + LINHAS_BLOCO_CONSUMIDOR, len(textos))):
                if _FIM_CONSUMIDOR.search(textos[j]):
                    break
                poligonos.extend(p["poligono"] for p in linhas[j])
            # a própria linha do CPF: tudo depois de "CPF"
            for palavra in linhas[i]:
                if re.search(r"\d{3}|[A-ZÀ-Ú]{3,}", palavra["texto"]) and not re.search(
                    r"CPF|CONSUMIDOR", palavra["texto"], re.IGNORECASE
                ):
                    poligonos.append(palavra["poligono"])
        i += 1
    return poligonos


def qr_codes(caminho) -> list[list[list[float]]]:
    """Polígonos dos QR codes encontrados (em mais de uma escala)."""
    imagem = cv2.imread(str(caminho), cv2.IMREAD_GRAYSCALE)
    encontrados = []
    # o detector Aruco acha bem mais QR em foto de celular; o padrão fica de reforço
    for detector in (cv2.QRCodeDetectorAruco(), cv2.QRCodeDetector()):
        for escala in (1.0, 0.6, 0.4, 0.25):
            reduzida = cv2.resize(imagem, None, fx=escala, fy=escala)
            ok, pontos = detector.detectMulti(reduzida)
            if ok and pontos is not None:
                encontrados.extend((p / escala).tolist() for p in pontos)
    return encontrados


def tarjas_efetivas(tarjas: dict) -> list[list[float]]:
    """Tarjas automáticas menos as que a pessoa liberou (centro dentro da área liberada)."""
    efetivas = []
    for tarja in tarjas["automaticas"]:
        # formato antigo (fotos conferidas antes de 29/11/2026): polígono de 4 pontos
        if isinstance(tarja[0], list):
            xs, ys = zip(*tarja, strict=True)
            tarja = [min(xs), min(ys), max(xs), max(ys)]
        x0, y0, x1, y1 = tarja
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        liberada = any(
            lx0 <= cx <= lx1 and ly0 <= cy <= ly1
            for lx0, ly0, lx1, ly1 in tarjas.get("liberadas", [])
        )
        if not liberada:
            efetivas.append([x0, y0, x1, y1])
    return efetivas


def desenhar(ident: str) -> None:
    """Aplica as tarjas automáticas e manuais e grava a foto anonimizada."""
    tarjas = json.loads((TARJAS / f"{ident}.json").read_text(encoding="utf-8"))
    with Image.open(DADOS / "normalizadas" / f"{ident}.jpg") as original:
        imagem = original.convert("RGB")
    pincel = ImageDraw.Draw(imagem)

    for poligono in tarjas.get("qr", []):
        # o QR é quadrado e grande: 5% de folga basta e não cobre a data ao lado
        pontos = np.array(poligono)
        centro = pontos.mean(axis=0)
        pincel.polygon(
            [tuple(p) for p in centro + (pontos - centro) * 1.05], fill="black"
        )

    for x0, y0, x1, y1 in tarjas_efetivas(tarjas):
        # folga em volta para cobrir a borda das letras: 15% do lado menor da palavra
        margem = max(2.0, MARGEM * min(x1 - x0, y1 - y0))
        pincel.rectangle(
            [x0 - margem, y0 - margem, x1 + margem, y1 + margem], fill="black"
        )

    for x0, y0, x1, y1 in tarjas.get("manuais", []):
        pincel.rectangle([x0, y0, x1, y1], fill="black")

    SAIDA.mkdir(parents=True, exist_ok=True)
    imagem.save(SAIDA / f"{ident}.jpg", "JPEG", quality=90)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ids", nargs="*")
    parser.add_argument("--so-desenhar", action="store_true")
    parser.add_argument(
        "--refazer-conferidas",
        action="store_true",
        help="recalcula também as fotos retas já conferidas (desfaz a conferência)",
    )
    args = parser.parse_args()

    ids = args.ids or [a["id"] for a in carregar_amostra()]
    TARJAS.mkdir(parents=True, exist_ok=True)

    motor = None
    if not args.so_desenhar:
        from doctr.models import ocr_predictor

        motor = ocr_predictor(pretrained=True)

    for ident in ids:
        arquivo = TARJAS / f"{ident}.json"
        anterior = (
            json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
        )
        if motor is not None:
            caminho = DADOS / "normalizadas" / f"{ident}.jpg"
            linhas, rotacao = ler_palavras(motor, caminho)
            conferida = anterior.get("conferido_por_pessoa", False)
            if conferida and rotacao == 0 and not args.refazer_conferidas:
                # foto reta já conferida: o resultado não muda o bastante para refazer
                print(f"{ident}: conferida e reta, mantida")
                desenhar(ident)
                continue
            tarjas = {
                "rotacao": rotacao,
                "automaticas": palavras_pessoais(linhas),
                "qr": qr_codes(caminho),
                # tarjas manuais e áreas liberadas pela pessoa nunca são apagadas
                "manuais": anterior.get("manuais", []),
                "liberadas": anterior.get("liberadas", []),
                # tarjas novas mudam a foto: a conferência precisa ser feita de novo
                "conferido_por_pessoa": False,
            }
            arquivo.write_text(json.dumps(tarjas), encoding="utf-8")
            aviso = " (conferência desfeita: a foto mudou)" if conferida else ""
            print(
                f"{ident}: rotação {rotacao * 90}°, {len(tarjas['automaticas'])} "
                f"palavras, {len(tarjas['qr'])} QR{aviso}"
            )
        desenhar(ident)


if __name__ == "__main__":
    main()
