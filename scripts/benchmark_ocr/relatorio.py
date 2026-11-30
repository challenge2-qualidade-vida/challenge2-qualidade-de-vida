"""Junta as métricas dos motores já rodados numa tabela Markdown.

Uso: .venv/bin/python relatorio.py > ../../data/benchmark_ocr/resumo.md
"""

import json
import statistics

from benchmark import RESULTADOS

METRICAS = [
    ("total", "Total"),
    ("cnpj", "CNPJ"),
    ("data", "Data"),
    ("itens_descricao", "Descr. itens"),
    ("itens_valor", "Valor itens"),
]


def media(registros: list[dict], chave: str) -> str:
    valores = [float(r[chave]) for r in registros if chave in r]
    return f"{statistics.mean(valores):.0%}" if valores else "—"


def tabela(resultados: list[dict], filtro=lambda r: True) -> list[str]:
    linhas = [
        "| Motor | "
        + " | ".join(n for _, n in METRICAS)
        + " | Seg./imagem | Confiança | Erros |",
        "|---" * (len(METRICAS) + 4) + "|",
    ]
    for res in resultados:
        regs = [r for r in res["imagens"] if filtro(r)]
        if not regs:
            continue
        ok = [r for r in regs if not r["erro"]]
        tempo = statistics.median(r["segundos"] for r in regs)
        linhas.append(
            f"| {res['motor']} | "
            + " | ".join(media(ok, c) for c, _ in METRICAS)
            + f" | {tempo:.1f} | {media(ok, 'confianca_media')} | {len(regs) - len(ok)} |"
        )
    return linhas


def main() -> None:
    resultados = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(RESULTADOS.glob("*/metricas.json"))
    ]
    print("# Benchmark de OCR: resultados\n")
    print("Porcentagem das imagens anotadas em que o texto do OCR contém o campo.")
    print("Tempo = mediana em CPU, sem contar a carga do modelo.\n")
    print("## Todas as imagens\n")
    print("\n".join(tabela(resultados)))
    categorias = sorted({r["categoria"] for res in resultados for r in res["imagens"]})
    for categoria in categorias:
        print(f"\n## {categoria}\n")
        print("\n".join(tabela(resultados, lambda r, c=categoria: r["categoria"] == c)))


if __name__ == "__main__":
    main()
