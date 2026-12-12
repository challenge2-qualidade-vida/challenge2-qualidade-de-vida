"""Nomes de alimentos da tabela TACO para o Recibaldo reconhecer alimentos na nota (spec 186).

A lista sai do CSV da TACO do Miau-ricio pela função `nomes_da_taco` e fica gravada em
`alimentos_da_taco.py`, porque o domínio não lê arquivos nem importa o domínio de outro
contexto. O teste `test_alimentos_da_taco_iguais_ao_csv` confere que a lista gravada continua
igual ao CSV; para gerar de novo:

    poetry run python -m economia.leitura_documentos.dominio.nomes_da_taco
"""

import unicodedata
from collections.abc import Iterable

# Nomes da TACO que marcariam como alimento o que não é comida no recibo: bebidas que não vão
# para receita e palavras comuns demais ("CREME" de pele, "MARIA" de nome, "CHARUTO").
FORA_DA_LISTA = frozenset(
    {
        "AGUA",
        "BEBIDA",
        "CANA",
        "CARA",
        "CERVEJA",
        "CHARUTO",
        "CREME",
        "CUXA",
        "DOURADA",
        "MARIA",
        "PORQUINHO",
        "REFRIGERANTE",
        "SELETA",
        "VACA",
        "VIRADO",
    }
)

# grafia antiga da TACO → a de hoje, para o nome que vai à busca de receitas
GRAFIA_ATUAL = {
    "atemóia": "atemoia",
    "geléia": "geleia",
    "lingüiça": "linguiça",
    "pêra": "pera",
}


def normalizar(texto: str) -> str:
    """Sem acento e em maiúsculas, como as descrições dos recibos."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.upper()


def nomes_da_taco(descricoes: Iterable[str]) -> dict[str, str]:
    """Primeiro nome de cada alimento ("Melão, cru" → MELAO: "melão").

    Nomes compostos com hífen ficam com a primeira parte ("Couve-flor" → COUVE), que é a
    palavra que aparece no recibo. Partes com menos de 3 letras ("Pé-de-moleque") saem.
    Com e sem acento na TACO ("Abobora", "Abóbora"), fica a grafia com acento.
    """
    nomes: dict[str, str] = {}
    for descricao in descricoes:
        primeiro = descricao.split(",")[0].strip().split()
        if not primeiro:
            continue
        nome = GRAFIA_ATUAL.get(primeiro[0].lower(), primeiro[0].lower())
        nome = nome.split("-")[0]
        chave = normalizar(nome)
        if len(chave) < 3 or not chave.isalpha() or chave in FORA_DA_LISTA:
            continue
        if chave not in nomes or nomes[chave] == chave.lower():
            nomes[chave] = nome
    return dict(sorted(nomes.items()))


if __name__ == "__main__":  # pragma: no cover - gera o arquivo alimentos_da_taco.py
    import csv
    import sys
    from pathlib import Path

    csv_da_taco = (
        Path(__file__).parents[2]
        / "receitas"
        / "infraestrutura"
        / "dados"
        / "taco_tabela1_centesimal.csv"
    )
    with csv_da_taco.open(encoding="utf-8", newline="") as arquivo:
        nomes = nomes_da_taco(linha["descricao"] for linha in csv.DictReader(arquivo))
    linhas = [
        '"""Nomes de alimentos da TACO (gerado por nomes_da_taco.py; não edite à mão)."""',
        "",
        "ALIMENTOS_DA_TACO: dict[str, str] = {",
        *(f"    {chave!r}: {nome!r}," for chave, nome in nomes.items()),
        "}",
        "",
    ]
    destino = Path(__file__).with_name("alimentos_da_taco.py")
    destino.write_text("\n".join(linhas).replace("'", '"'), encoding="utf-8")
    sys.stdout.write(f"{len(nomes)} nomes em {destino}\n")
