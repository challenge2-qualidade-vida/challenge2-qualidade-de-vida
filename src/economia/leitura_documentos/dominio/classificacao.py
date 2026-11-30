"""Categoria do estabelecimento (RN32) e se um item da nota é alimento.

Regras determinísticas por termos, sem LLM. Limitação conhecida: a lista de termos é
pequena e cobre os produtos vistos no benchmark; um alimento fora dela não vai para o
Miau-ricio, e a pessoa pode acrescentá-lo na pergunta. Quando a categoria não é clara, fica
"outro", e a pessoa pode corrigir na revisão.
"""

import difflib
import re
import unicodedata

from economia.leitura_documentos.dominio.nota_fiscal import (
    CategoriaDoEstabelecimento,
    NotaLida,
)

_FARMACIA = re.compile(
    r"DROGA|FARMAC|PHARMA|DROGASIL|RAIA|PAGUE\s*MENOS|ROSARIO|PACHECO|SAO\s+PAULO\s+S",
    re.IGNORECASE,
)
_MERCADO = re.compile(
    r"SUPERMERC|MERCAD|ATACAD|ATACAREJO|HORTIFRUTI|ALIMENTOS|PADARIA|PANIFIC|ACOUGUE|EMPORIO",
    re.IGNORECASE,
)

# termos que indicam alimento na descrição do item (sem acento, em maiúsculas)
_TERMOS_DE_ALIMENTO = [
    "ARROZ",
    "FEIJAO",
    "MACARRAO",
    "MASSA",
    "FARINHA",
    "ACUCAR",
    "SAL",
    "OLEO",
    "AZEITE",
    "LEITE",
    "QUEIJO",
    "IOGURTE",
    "MANTEIGA",
    "MARGARINA",
    "OVO",
    "OVOS",
    "PAO",
    "BISCOITO",
    "BOLACHA",
    "CAFE",
    "CHA",
    "CHOC",
    "CHOCOLATE",
    "CACAU",
    "CARNE",
    "BOVINO",
    "BOV",
    "FRANGO",
    "PEIXE",
    "TILAPIA",
    "SARDINHA",
    "ATUM",
    "PORCO",
    "SUINO",
    "SUINA",
    "LINGUICA",
    "LING",
    "SALSICHA",
    "PRESUNTO",
    "MORTADELA",
    "SALAME",
    "BACON",
    "FRALDINHA",
    "PICANHA",
    "ALCATRA",
    "PATINHO",
    "COXA",
    "PEITO",
    "TOMATE",
    "CEBOLA",
    "ALHO",
    "BATATA",
    "CENOURA",
    "REPOLHO",
    "ALFACE",
    "BROCOLIS",
    "ABOBORA",
    "ABOBRINHA",
    "PEPINO",
    "PIMENTAO",
    "CHUCHU",
    "BETERRABA",
    "MANDIOCA",
    "AIPIM",
    "INHAME",
    "MILHO",
    "ERVILHA",
    "LENTILHA",
    "GRAO",
    "BANANA",
    "MACA",
    "LARANJA",
    "LIMAO",
    "MAMAO",
    "MANGA",
    "ABACAXI",
    "UVA",
    "MELANCIA",
    "MORANGO",
    "ABACATE",
    "FRUTA",
    "LEGUME",
    "VERDURA",
    "SUCO",
    "POLPA",
    "MEL",
    "GELEIA",
    "RONDELLI",
    "NHOQUE",
    "LASANHA",
    "PIZZA",
    "WAFFLE",
    "CEREAL",
    "AVEIA",
    "GRANOLA",
    "AMENDOIM",
    "CASTANHA",
    "NOZ",
    "SNICKERS",
    "PRESTIGIO",
    "BOMBOM",
]

# termos que indicam que não é alimento, mesmo com um termo de alimento junto
# (ex.: "LENCO", "SHAMPOO"; "MG" e "CPR" indicam medicamento)
_TERMOS_DE_NAO_ALIMENTO = re.compile(
    # "COMP" só como palavra inteira: "COMPROVANTE", "COMPENSACAO" e "COMPOTA" não são remédio
    r"\b(\d+\s*MG|MG\b|CPR|COMP\b|COMPR\b|COMPRIMID|CAPS|DRG|XAROPE|SUSP|GTS|POMADA|CREME|GEL|SPRAY|"
    r"LENCO|LENC|FRALDA|SHAMPOO|SH\b|COND|SABONETE|DESOD|DEO\b|TALCO|ESCOVA|FIO\s+DENTAL|"
    r"SACOLA|PAPEL|DETERG|AMACIANTE|ALVEJANTE|TINT|ABSORV|PROTETOR|LOCION|SERUM|MULTIGRIP|"
    r"ARMACAO|MULTIFOCAL|CANECA)",
    re.IGNORECASE,
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.upper()


def e_alimento(descricao: str) -> bool:
    texto = _normalizar(descricao)
    if _TERMOS_DE_NAO_ALIMENTO.search(texto):
        return False
    palavras = set(re.findall(r"[A-Z]+", texto))
    if any(termo in palavras for termo in _TERMOS_DE_ALIMENTO):
        return True
    # erro de OCR em uma letra ("CENDURA" → "CENOURA"): só em palavras de 5 letras ou mais
    return any(
        difflib.get_close_matches(palavra, _TERMOS_DE_ALIMENTO, n=1, cutoff=0.85)
        for palavra in palavras
        if len(palavra) >= 5
    )


def categoria(nota: NotaLida) -> CategoriaDoEstabelecimento:
    """Mercado ou farmácia pelo nome da loja; sem nome claro, pelos itens; senão "outro"."""
    nome = _normalizar(nota.razao_social or "")
    if _FARMACIA.search(nome):
        return CategoriaDoEstabelecimento.FARMACIA
    if _MERCADO.search(nome):
        return CategoriaDoEstabelecimento.MERCADO
    if nota.itens:
        alimentos = sum(e_alimento(i.descricao) for i in nota.itens)
        if alimentos / len(nota.itens) >= 0.5:
            return CategoriaDoEstabelecimento.MERCADO
        if any(
            _TERMOS_DE_NAO_ALIMENTO.search(_normalizar(i.descricao)) for i in nota.itens
        ):
            medicamentos = sum(
                bool(
                    re.search(
                        r"\d+\s*MG|\bCPR|\bCOMP\b|\bCOMPR\b|\bCOMPRIMID|\bCAPS|XAROPE|\bGTS",
                        _normalizar(i.descricao),
                    )
                )
                for i in nota.itens
            )
            if medicamentos:
                return CategoriaDoEstabelecimento.FARMACIA
    return CategoriaDoEstabelecimento.OUTRO


def classificar(nota: NotaLida) -> NotaLida:
    """Marca os itens que são alimento e a categoria da nota (muda a nota)."""
    for item in nota.itens:
        item.alimento = e_alimento(item.descricao)
    nota.categoria = categoria(nota)
    return nota


# nome do produto no cupom → nome genérico do alimento (termo "Alimento" do domínio). A busca
# do Miau-ricio encontra "carne bovina", não "PEITO BOVINO KG". Primeiro termo que casar vale.
_NOME_GENERICO = (
    ("BOVINO BOV FRALDINHA PICANHA ALCATRA PATINHO ACEM MAMINHA CARNE", "carne bovina"),
    ("FRANGO COXA SOBRECOXA ASA", "frango"),
    ("LINGUICA LING", "linguiça"),
    ("SUINO SUINA PORCO LOMBO", "carne de porco"),
    ("PEIXE TILAPIA SARDINHA ATUM", "peixe"),
    ("CHOC CHOCOLATE PRESTIGIO BOMBOM SNICKERS", "chocolate"),
    ("RONDELLI NHOQUE LASANHA MACARRAO MASSA", "massa"),
    ("PAO", "pão"),
)


def nome_generico(descricao: str) -> str:
    """Nome genérico do alimento de um item ("PEITO BOVINO KG" → "carne bovina")."""
    texto = _normalizar(descricao)
    palavras = re.findall(r"[A-Z]+", texto)
    for termos, generico in _NOME_GENERICO:
        if set(termos.split()) & set(palavras):
            return generico
    for palavra in palavras:
        if palavra in _TERMOS_DE_ALIMENTO:
            return palavra.lower()
        parecido = difflib.get_close_matches(
            palavra, _TERMOS_DE_ALIMENTO, n=1, cutoff=0.85
        )
        if parecido and len(palavra) >= 5:
            return parecido[0].lower()
    return descricao.lower()


def alimentos_citados(texto: str) -> list[str]:
    """Alimentos que a pessoa citou na pergunta ("e arroz?" → ["arroz"])."""
    citados = []
    for palavra in re.findall(r"[A-Z]+", _normalizar(texto)):
        if palavra in _TERMOS_DE_ALIMENTO and palavra.lower() not in citados:
            citados.append(palavra.lower())
    return citados
