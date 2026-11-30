"""Roda um OCR sobre a amostra anotada e mede o que ele leu.

Um motor por execução (cada um carrega modelos pesados). As métricas são calculadas em
memória sobre o texto cru; em disco só vai o texto anonimizado (RN30).

Uso:
    .venv/bin/python benchmark.py --motor rapidocr
    .venv/bin/python relatorio.py          # junta os motores já rodados
"""

import argparse
import hashlib
import json
import os
import re
import statistics
import time
import unicodedata
from pathlib import Path

from anonimizacao import anonimizar
from motores import MOTORES
from rapidfuzz import fuzz

RAIZ = Path(__file__).resolve().parents[2]
# Conjunto usado: o local (fotos originais normalizadas) ou o anonimizado do DVC, com
# BENCHMARK_OCR_DADOS=data/benchmark_ocr_anonimizado depois do `dvc pull`
DADOS = RAIZ / os.environ.get("BENCHMARK_OCR_DADOS", "data/benchmark_ocr")
# Resultados ficam fora da pasta versionada pelo DVC
RESULTADOS = RAIZ / os.environ.get(
    "BENCHMARK_OCR_RESULTADOS", "data/benchmark_ocr/resultados"
)


def pasta_imagens() -> Path:
    """`normalizadas/` no conjunto local; `imagens/` no conjunto anonimizado."""
    local = DADOS / "normalizadas"
    return local if local.exists() else DADOS / "imagens"


def versao_do_conjunto() -> str | None:
    """SHA-256 do manifesto: liga cada resultado à versão exata do conjunto (C4)."""
    manifesto = DADOS / "manifesto.json"
    if not manifesto.exists():
        return None
    return hashlib.sha256(manifesto.read_bytes()).hexdigest()


LIMIAR_DESCRICAO = 85  # partial_ratio mínimo para considerar a descrição do item lida


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", texto.upper()).strip()


def achou_cnpj(cnpj: str, texto: str) -> bool:
    padrao = r"[\s.\-/]*".join(cnpj)
    return re.search(rf"(?<!\d){padrao}(?!\d)", texto) is not None


def achou_data(iso: str, texto: str) -> bool:
    ano, mes, dia = iso.split("-")
    sep = r"\s*[/\-.]\s*"
    # o ano de 4 dígitos pode vir colado na hora ("31/05/201913:24"); o de 2, não
    padrao = rf"(?<!\d)0?{int(dia)}{sep}0?{int(mes)}{sep}(?:{ano}|{ano[2:]}(?!\d))"
    return re.search(padrao, texto) is not None


def achou_valor(centavos: int, texto: str) -> bool:
    reais, cent = divmod(centavos, 100)
    inteiro = str(reais)
    com_milhar = f"{reais:,}".replace(",", r"[.,\s]?")
    padrao = rf"(?<![\d.,])(?:{com_milhar}|{inteiro})\s?[,.]\s?{cent:02d}(?!\d)"
    return re.search(padrao, texto) is not None


def avaliar(anotacao: dict, texto: str) -> dict:
    """Mede, campo a campo, se o texto do OCR contém o que a pessoa anotou."""
    campos = anotacao["campos"]
    # sem espaços: OCR de cupom junta ou separa palavras com frequência ("GYN0PAC356/4'S")
    norm = normalizar(texto).replace(" ", "")
    resultado: dict = {"caracteres": len(texto)}

    if campos["cnpj_emitente"]:
        resultado["cnpj"] = achou_cnpj(campos["cnpj_emitente"], texto)
    if campos["data_emissao"]:
        resultado["data"] = achou_data(campos["data_emissao"], texto)
    if campos["valor_total_centavos"] is not None:
        resultado["total"] = achou_valor(campos["valor_total_centavos"], texto)

    if anotacao["itens"]:
        notas_descricao, valores = [], []
        for item in anotacao["itens"]:
            descricao = normalizar(item["descricao"]).replace(" ", "")
            notas_descricao.append(fuzz.partial_ratio(descricao, norm))
            if item["valor_total_centavos"] is not None:
                valores.append(achou_valor(item["valor_total_centavos"], texto))
        resultado["itens_descricao"] = sum(
            n >= LIMIAR_DESCRICAO for n in notas_descricao
        ) / len(notas_descricao)
        resultado["itens_similaridade"] = statistics.mean(notas_descricao) / 100
        if valores:
            resultado["itens_valor"] = sum(valores) / len(valores)
    return resultado


def carregar_amostra() -> list[dict]:
    amostra = json.loads((DADOS / "amostra.json").read_text(encoding="utf-8"))
    ids = [i for lista in amostra.values() for i in lista]
    return [
        json.loads((DADOS / "anotacoes" / f"{i}.json").read_text(encoding="utf-8"))
        for i in ids
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--motor", required=True, choices=sorted(MOTORES))
    parser.add_argument("--limite", type=int, help="só as N primeiras imagens (teste)")
    args = parser.parse_args()

    anotacoes = carregar_amostra()[: args.limite]
    saida = RESULTADOS / args.motor
    saida.mkdir(parents=True, exist_ok=True)

    inicio = time.perf_counter()
    ler = MOTORES[args.motor]()
    carga = time.perf_counter() - inicio
    print(f"{args.motor}: modelo carregado em {carga:.1f}s")

    registros = []
    for n, anotacao in enumerate(anotacoes, start=1):
        imagem = pasta_imagens() / f"{anotacao['id']}.jpg"
        inicio = time.perf_counter()
        try:
            leitura = ler(imagem)
            erro = None
        except Exception as exc:  # noqa: BLE001 (um erro numa imagem não derruba o benchmark)
            leitura, erro = None, f"{type(exc).__name__}: {exc}"
        segundos = time.perf_counter() - inicio

        registro = {
            "id": anotacao["id"],
            "categoria": anotacao["categoria"],
            "legibilidade": anotacao["legibilidade"],
            "segundos": round(segundos, 2),
            "erro": erro,
        }
        if leitura:
            registro |= avaliar(anotacao, leitura.texto)
            if leitura.confiancas:
                registro["confianca_media"] = round(
                    statistics.mean(leitura.confiancas), 3
                )
            # só o texto anonimizado vai para o disco
            (saida / f"{anotacao['id']}.txt").write_text(
                anonimizar(leitura.texto), encoding="utf-8"
            )
        registros.append(registro)
        resumo = " ".join(
            f"{k}={v}"
            for k, v in registro.items()
            if k in {"total", "cnpj", "data", "itens_descricao"}
        )
        print(
            f"[{n}/{len(anotacoes)}] {anotacao['id']} {segundos:.1f}s {erro or resumo}"
        )

    (saida / "metricas.json").write_text(
        json.dumps(
            {
                "motor": args.motor,
                "conjunto": str(DADOS.relative_to(RAIZ)),
                "versao_do_conjunto": versao_do_conjunto(),
                "carga_segundos": round(carga, 1),
                "imagens": registros,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Métricas em {saida / 'metricas.json'}")


if __name__ == "__main__":
    main()
