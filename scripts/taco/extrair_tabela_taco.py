"""Extrai a parte centesimal da Tabela 1 da TACO (4ª edição) para CSV (#22).

Uso:
    poetry run python scripts/taco/extrair_tabela_taco.py \
        data/base-conhecimento/composicao-nutricional/taco_4_edicao_2011.pdf \
        src/economia/receitas/infraestrutura/dados/taco_tabela1_centesimal.csv

Roda uma vez, quando o PDF muda. O CSV gerado é versionado dentro do pacote (a imagem Docker só leva `src/`)
e é o que a aplicação lê;
o `pdfplumber` fica só no grupo de desenvolvimento.

Como funciona:
- As páginas da Tabela 1 com a coluna "Descrição dos alimentos" têm a parte centesimal
  (umidade, energia, proteína, lipídeos, colesterol, carboidrato, fibra, cinzas, cálcio e
  magnésio). As páginas seguintes da mesma tabela (minerais e vitaminas) ficam de fora.
- A maioria das linhas tem as 11 colunas preenchidas e sai por expressão regular.
- Nas linhas com célula vazia (óleos, sal, aguardente...), cada valor vai para a coluna
  mais próxima da posição horizontal dele na página.
- Os valores ficam como estão no PDF: número com vírgula, "NA" (não analisado),
  "Tr" (traço) ou vazio (sem dado). Quem interpreta é o domínio.
"""

import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

import pdfplumber

COLUNAS = (
    "umidade_pct",
    "energia_kcal",
    "energia_kj",
    "proteina_g",
    "lipideos_g",
    "colesterol_mg",
    "carboidrato_g",
    "fibra_g",
    "cinzas_g",
    "calcio_mg",
    "magnesio_mg",
)
CABECALHO = ("numero", "descricao", "grupo", "pagina", *COLUNAS)
TOTAL_ESPERADO = 597

_VALOR = r"(?:\d+(?:,\d+)?|NA|Tr|\*)"
_LINHA_COMPLETA = re.compile(
    rf"^(\d+) (.+?) ((?:{_VALOR} ){{{len(COLUNAS) - 1}}}{_VALOR})$"
)
_E_VALOR = re.compile(rf"^{_VALOR}$")
# nota de rodapé colada no fim da descrição ("Cana, aguardente 1", "Cerveja, pilsen 2")
_NOTA_DE_RODAPE = re.compile(r"\s+\d$")
_PALAVRAS_DE_CABECALHO = ("Tabela", "Número", "Alimento", "Carbo", "continua", "Fibra")


def _e_pagina_centesimal(texto: str) -> bool:
    return "Tabela 1." in texto and "Descrição dos alimentos" in texto


def _linhas_de_palavras(pagina) -> list[list[dict]]:
    """Palavras da página agrupadas em linhas (topo parecido), da esquerda para a direita."""
    por_topo = defaultdict(list)
    for palavra in pagina.extract_words():
        por_topo[round(palavra["top"])].append(palavra)
    linhas, atual, ultimo = [], [], None
    for topo in sorted(por_topo):
        if ultimo is not None and topo - ultimo > 2:
            linhas.append(sorted(atual, key=lambda p: p["x0"]))
            atual = []
        atual += por_topo[topo]
        ultimo = topo
    if atual:
        linhas.append(sorted(atual, key=lambda p: p["x0"]))
    return linhas


def _centro(palavra: dict) -> float:
    return (palavra["x0"] + palavra["x1"]) / 2


def _valores_do_fim(linha: list[dict]) -> list[dict]:
    valores = []
    for palavra in reversed(linha[1:]):
        if not _E_VALOR.match(palavra["text"]):
            break
        valores.append(palavra)
    return list(reversed(valores))


def _por_posicao(pagina) -> dict[int, dict[str, str]]:
    """Valores de cada linha da página pela posição das colunas (resolve células vazias)."""
    linhas = [
        linha for linha in _linhas_de_palavras(pagina) if linha[0]["text"].isdigit()
    ]
    completas = [v for v in map(_valores_do_fim, linhas) if len(v) == len(COLUNAS)]
    if not completas:
        return {}
    centros = [
        sum(_centro(valores[k]) for valores in completas) / len(completas)
        for k in range(len(COLUNAS))
    ]
    resultado = {}
    for linha in linhas:
        registro = dict.fromkeys(COLUNAS, "")
        for palavra in _valores_do_fim(linha):
            if _centro(palavra) < centros[0] - 25:
                continue  # número que faz parte da descrição
            k = min(
                range(len(COLUNAS)), key=lambda j: abs(centros[j] - _centro(palavra))
            )
            registro[COLUNAS[k]] = palavra["text"]
        resultado[int(linha[0]["text"])] = registro
    return resultado


def extrair(caminho_do_pdf: Path) -> list[dict[str, str]]:
    alimentos: dict[int, dict[str, str]] = {}
    grupo = ""
    with pdfplumber.open(caminho_do_pdf) as pdf:
        for indice, pagina in enumerate(pdf.pages, start=1):
            texto = pagina.extract_text() or ""
            if not _e_pagina_centesimal(texto):
                continue
            posicoes = None
            for linha in (linha.strip() for linha in texto.splitlines()):
                completa = _LINHA_COMPLETA.match(linha)
                numerada = re.match(r"^(\d+) (.+)$", linha)
                if completa:
                    numero, descricao = int(completa.group(1)), completa.group(2)
                    valores = dict(zip(COLUNAS, completa.group(3).split(), strict=True))
                elif numerada:
                    numero = int(numerada.group(1))
                    posicoes = (
                        posicoes if posicoes is not None else _por_posicao(pagina)
                    )
                    valores = posicoes[numero]
                    descricao = re.sub(rf"(\s+{_VALOR})+$", "", numerada.group(2))
                else:
                    if (
                        linha
                        and not re.search(r"\d", linha)
                        and not any(p in linha for p in _PALAVRAS_DE_CABECALHO)
                    ):
                        grupo = linha
                    continue
                alimentos[numero] = {
                    "numero": str(numero),
                    "descricao": _NOTA_DE_RODAPE.sub("", descricao).strip(),
                    "grupo": grupo,
                    "pagina": str(indice),
                    **valores,
                }
    return [alimentos[n] for n in sorted(alimentos)]


def gravar(alimentos: list[dict[str, str]], destino: Path) -> None:
    with destino.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=CABECALHO)
        escritor.writeheader()
        escritor.writerows(alimentos)


def main(argumentos: list[str]) -> int:
    if len(argumentos) != 2:
        print(__doc__)
        return 1
    alimentos = extrair(Path(argumentos[0]))
    numeros = {int(a["numero"]) for a in alimentos}
    faltando = sorted(set(range(1, TOTAL_ESPERADO + 1)) - numeros)
    if faltando:
        print(f"Alimentos que não saíram do PDF: {faltando}")
        return 1
    gravar(alimentos, Path(argumentos[1]))
    print(f"{len(alimentos)} alimentos gravados em {argumentos[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
