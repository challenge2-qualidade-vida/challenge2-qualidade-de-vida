"""Calibra o limite de confiança do docTR: confiança das palavras lidas certo x errado.

Para cada imagem anotada, compara as palavras do docTR com os valores (total e itens) e
as palavras das descrições anotadas:

- leitura certa: a palavra do OCR é igual à anotada;
- leitura errada: a palavra do OCR é parecida (similaridade >= 70) mas diferente.

Grava só números agregados (nenhum texto) em data/benchmark_ocr/confianca_doctr.json e
imprime a taxa de erro e a cobertura por faixa de confiança.

Uso: .venv/bin/python analisar_confianca.py
"""

import json
import statistics

from benchmark import DADOS, carregar_amostra, normalizar
from rapidfuzz import fuzz, process


def valor_texto(centavos: int) -> str:
    return f"{centavos // 100},{centavos % 100:02d}"


def comparar(
    alvos: list[str], palavras: list[tuple[str, float]], tipo: str
) -> list[dict]:
    """Para cada alvo, acha a palavra mais parecida do OCR e marca se acertou."""
    if not palavras:
        return []
    textos = [p for p, _ in palavras]
    amostras = []
    for alvo in alvos:
        melhor = process.extractOne(alvo, textos, scorer=fuzz.ratio)
        if not melhor or melhor[1] < 70:
            continue  # o OCR nem chegou perto: não dá para atribuir confiança
        texto, _nota, indice = melhor
        amostras.append(
            {"tipo": tipo, "certo": texto == alvo, "confianca": palavras[indice][1]}
        )
    return amostras


def main() -> None:
    from doctr.io import DocumentFile
    from doctr.models import ocr_predictor

    motor = ocr_predictor(
        pretrained=True, detect_orientation=True, straighten_pages=True
    )
    amostras: list[dict] = []

    for anotacao in carregar_amostra():
        if anotacao["legibilidade"] == "ruim":
            continue
        imagem = DADOS / "normalizadas" / f"{anotacao['id']}.jpg"
        pagina = motor(DocumentFile.from_images(str(imagem))).pages[0]
        palavras = [
            (normalizar(p.value).replace(".", ","), float(p.confidence))
            for b in pagina.blocks
            for linha in b.lines
            for p in linha.words
        ]

        valores = [
            valor_texto(v)
            for v in [anotacao["campos"]["valor_total_centavos"]]
            + [i["valor_total_centavos"] for i in anotacao["itens"]]
            if v is not None
        ]
        termos = {
            t.replace(".", ",")
            for i in anotacao["itens"]
            for t in normalizar(i["descricao"]).split()
            if len(t) >= 4
        }
        amostras += comparar(valores, palavras, "valor")
        amostras += comparar(sorted(termos), palavras, "descricao")

    linhas = []
    for limiar in (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95):
        for tipo in ("valor", "descricao"):
            grupo = [a for a in amostras if a["tipo"] == tipo]
            abaixo = [a for a in grupo if a["confianca"] < limiar]
            acima = [a for a in grupo if a["confianca"] >= limiar]
            erros = [a for a in grupo if not a["certo"]]
            linhas.append(
                {
                    "limiar": limiar,
                    "tipo": tipo,
                    # quanto dos erros cai abaixo do limiar (seriam perguntados ao usuário)
                    "erros_pegos": sum(not a["certo"] for a in abaixo)
                    / max(len(erros), 1),
                    # quanto das leituras certas seria perguntado à toa
                    "certos_perguntados": sum(a["certo"] for a in abaixo)
                    / max(sum(a["certo"] for a in grupo), 1),
                    # erro que passa sem pergunta
                    "erro_acima": sum(not a["certo"] for a in acima)
                    / max(len(acima), 1),
                }
            )

    resumo = {
        "amostras": {
            t: {
                "total": sum(a["tipo"] == t for a in amostras),
                "erros": sum(a["tipo"] == t and not a["certo"] for a in amostras),
                "confianca_mediana_certos": statistics.median(
                    a["confianca"] for a in amostras if a["tipo"] == t and a["certo"]
                ),
                "confianca_mediana_erros": statistics.median(
                    [
                        a["confianca"]
                        for a in amostras
                        if a["tipo"] == t and not a["certo"]
                    ]
                    or [float("nan")]
                ),
            }
            for t in ("valor", "descricao")
        },
        "limiares": linhas,
    }
    (DADOS / "confianca_doctr.json").write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(resumo["amostras"], ensure_ascii=False, indent=2))
    print(
        f"{'limiar':>6} {'tipo':>10} {'erros pegos':>12} {'certos perguntados':>19} {'erro sem pergunta':>18}"
    )
    for linha in linhas:
        print(
            f"{linha['limiar']:>6} {linha['tipo']:>10} {linha['erros_pegos']:>12.0%} "
            f"{linha['certos_perguntados']:>19.0%} {linha['erro_acima']:>18.1%}"
        )


if __name__ == "__main__":
    main()
