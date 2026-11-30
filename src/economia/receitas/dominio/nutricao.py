"""Informação nutricional da TACO e a busca do alimento citado na pergunta (#22).

Calorias e nutrientes vêm da tabela TACO, nunca do LLM (RN01, RN12). Os valores são por
100 g da parte comestível e ficam em `Decimal`, exatamente como estão na tabela.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum, StrEnum

from economia.receitas.dominio.modelos import Fonte

FONTE_TACO = Fonte(
    titulo="Tabela Brasileira de Composição de Alimentos (TACO), 4ª edição revisada e ampliada",
    instituicao="NEPA, Universidade Estadual de Campinas (Unicamp)",
    ano=2011,
    url="https://nepa.unicamp.br/wp-content/uploads/sites/27/2023/10/taco_4_edicao_ampliada_e_revisada.pdf",
    licenca="Reprodução total ou parcial permitida, desde que citada a fonte",
)


class Nutriente(Enum):
    """Colunas da parte centesimal da Tabela 1 da TACO usadas nas respostas."""

    ENERGIA = ("energia_kcal", "Energia", "kcal")
    PROTEINA = ("proteina_g", "Proteína", "g")
    CARBOIDRATO = ("carboidrato_g", "Carboidrato", "g")
    LIPIDEOS = ("lipideos_g", "Gorduras totais (lipídeos)", "g")
    FIBRA = ("fibra_g", "Fibra alimentar", "g")
    COLESTEROL = ("colesterol_mg", "Colesterol", "mg")
    CALCIO = ("calcio_mg", "Cálcio", "mg")
    MAGNESIO = ("magnesio_mg", "Magnésio", "mg")

    def __init__(self, coluna: str, nome: str, unidade: str):
        self.coluna = coluna
        self.nome = nome
        self.unidade = unidade


# o que a resposta mostra quando a pessoa pede a informação nutricional sem citar um nutriente
NUTRIENTES_PRINCIPAIS = (
    Nutriente.ENERGIA,
    Nutriente.PROTEINA,
    Nutriente.CARBOIDRATO,
    Nutriente.LIPIDEOS,
    Nutriente.FIBRA,
)


class SituacaoDoValor(StrEnum):
    """Como a TACO registra cada célula."""

    MEDIDO = "medido"
    TRACO = "traco"  # "Tr": abaixo do limite de quantificação
    NAO_ANALISADO = "nao_analisado"  # "NA"
    SEM_DADO = "sem_dado"  # célula vazia ou "*"


@dataclass(frozen=True)
class ValorNutricional:
    situacao: SituacaoDoValor
    quantidade: Decimal | None = None

    def __post_init__(self) -> None:
        if (self.situacao is SituacaoDoValor.MEDIDO) != (self.quantidade is not None):
            raise ValueError("Só o valor medido tem quantidade.")
        if self.quantidade is not None and self.quantidade < 0:
            raise ValueError("A quantidade não pode ser negativa.")

    @classmethod
    def da_tabela(cls, celula: str) -> "ValorNutricional":
        """Converte a célula da TACO ("2,5", "Tr", "NA", vazio)."""
        texto = celula.strip()
        if texto == "Tr":
            return cls(SituacaoDoValor.TRACO)
        if texto == "NA":
            return cls(SituacaoDoValor.NAO_ANALISADO)
        if not texto or texto == "*":
            return cls(SituacaoDoValor.SEM_DADO)
        if not re.fullmatch(r"\d+(,\d+)?", texto):
            raise ValueError(f"Valor da TACO não reconhecido: {celula!r}")
        return cls(SituacaoDoValor.MEDIDO, Decimal(texto.replace(",", ".")))

    def formatar(self, unidade: str) -> str:
        if self.situacao is SituacaoDoValor.MEDIDO:
            return f"{str(self.quantidade).replace('.', ',')} {unidade}"
        if self.situacao is SituacaoDoValor.TRACO:
            return "traços (quantidade muito pequena para medir)"
        if self.situacao is SituacaoDoValor.NAO_ANALISADO:
            return "não analisado na TACO"
        return "sem dado na TACO"


@dataclass(frozen=True)
class InformacaoNutricional:
    """Calorias e nutrientes de um alimento da TACO, por 100 g da parte comestível."""

    numero: int
    descricao: str
    grupo: str
    valores: dict[Nutriente, ValorNutricional] = field(hash=False)
    pagina: int | None = None  # página do PDF da TACO, para a citação

    def __post_init__(self) -> None:
        if self.numero <= 0:
            raise ValueError("O número do alimento na TACO é positivo.")
        if not self.descricao.strip():
            raise ValueError("O alimento precisa de descrição.")

    def valor(self, nutriente: Nutriente) -> ValorNutricional:
        return self.valores.get(nutriente, ValorNutricional(SituacaoDoValor.SEM_DADO))


# --- interpretação da pergunta (regras determinísticas, sem LLM) ---

_TERMOS_DOS_NUTRIENTES: dict[Nutriente, tuple[str, ...]] = {
    Nutriente.ENERGIA: (
        "caloria",
        "calorias",
        "kcal",
        "calorico",
        "calorica",
        "energia",
    ),
    Nutriente.PROTEINA: ("proteina", "proteinas"),
    Nutriente.CARBOIDRATO: ("carboidrato", "carboidratos", "carbo", "carbos"),
    Nutriente.LIPIDEOS: (
        "gordura",
        "gorduras",
        "lipideo",
        "lipideos",
        "lipidio",
        "lipidios",
    ),
    Nutriente.FIBRA: ("fibra", "fibras"),
    Nutriente.COLESTEROL: ("colesterol",),
    Nutriente.CALCIO: ("calcio",),
    Nutriente.MAGNESIO: ("magnesio",),
}
_PEDIDO_GERAL = re.compile(
    r"\b(valor(es)? nutriciona(l|is)|informac(ao|oes) nutriciona(l|is)|tabela nutricional"
    r"|nutrientes|composicao nutricional|macros|macronutrientes)\b"
)
_PALAVRAS_VAZIAS = frozenset(
    [
        "a",
        "o",
        "as",
        "os",
        "um",
        "uma",
        "uns",
        "umas",
        "de",
        "da",
        "do",
        "das",
        "dos",
        "d",
        "em",
        "no",
        "na",
        "nos",
        "nas",
        "por",
        "para",
        "pra",
        "pro",
        "com",
        "sem",
        "e",
        "ou",
        "que",
        "qual",
        "quais",
        "quanto",
        "quanta",
        "quantos",
        "quantas",
        "quantidade",
        "tem",
        "ter",
        "possui",
        "contem",
        "ha",
        "muito",
        "muita",
        "pouco",
        "pouca",
        "mais",
        "menos",
        "alto",
        "alta",
        "baixo",
        "baixa",
        "rico",
        "rica",
        "valor",
        "valores",
        "nutricional",
        "nutricionais",
        "informacao",
        "informacoes",
        "tabela",
        "nutrientes",
        "composicao",
        "macros",
        "macronutrientes",
        "sobre",
        "me",
        "diga",
        "fala",
        "falar",
        "saber",
        "quero",
        "gostaria",
        "qto",
        "qta",
        "cada",
        "g",
        "gramas",
        "grama",
        "100",
        "porcao",
        "e",
        "eh",
        "sao",
        "esta",
        "isso",
        "aquele",
        "aquela",
        "taco",
    ]
)
# como a pessoa fala → como a TACO escreve
_SINONIMOS = {
    "branco": ("tipo", "1"),
    "boi": ("carne", "bovina"),
    "bovino": ("bovina",),
    "branca": ("tipo", "1"),
    "ovos": ("ovo",),
    "frita": ("frito",),
    "assada": ("assado",),
    "cozida": ("cozido",),
    "crua": ("cru",),
    "grelhada": ("grelhado",),
}
# qualificador escolhido quando a pessoa não diz qual parte (ovo inteiro, não a clara)
_QUALIFICADORES_PADRAO = frozenset({"inteiro", "inteira"})
# partes que a pessoa costuma dizer quando quer (frango grelhado é o peito, não o coração)
_MIUDOS = frozenset(
    {
        "coracao",
        "figado",
        "moela",
        "lingua",
        "bucho",
        "rim",
        "mocoto",
        "tripa",
        "miudos",
    }
)


def sem_acento(texto: str) -> str:
    return (
        unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    )


def _palavras(texto: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", sem_acento(texto))


def _normalizar(palavra: str) -> tuple[str, ...]:
    return _SINONIMOS.get(palavra, (palavra,))


def nutrientes_citados(pergunta: str) -> tuple[Nutriente, ...]:
    """Nutrientes que a pergunta cita, na ordem da tabela. Vazio se não citar nenhum."""
    palavras = set(_palavras(pergunta))
    return tuple(
        nutriente
        for nutriente, termos in _TERMOS_DOS_NUTRIENTES.items()
        if palavras.intersection(termos)
    )


def e_pergunta_nutricional(pergunta: str) -> bool:
    """Regra determinística: a pergunta pede calorias ou nutrientes de um alimento."""
    return bool(nutrientes_citados(pergunta)) or bool(
        _PEDIDO_GERAL.search(sem_acento(pergunta))
    )


def nutrientes_da_resposta(pergunta: str) -> tuple[Nutriente, ...]:
    return nutrientes_citados(pergunta) or NUTRIENTES_PRINCIPAIS


def _termos_do_alimento(pergunta: str) -> list[str]:
    termos_de_nutriente = {
        t for termos in _TERMOS_DOS_NUTRIENTES.values() for t in termos
    }
    termos = []
    for palavra in _palavras(pergunta):
        if palavra in _PALAVRAS_VAZIAS or palavra in termos_de_nutriente:
            continue
        termos.extend(_normalizar(palavra))
    return termos


def _termos_da_descricao(descricao: str) -> list[str]:
    return [
        t
        for p in _palavras(descricao)
        if p not in _PALAVRAS_VAZIAS
        for t in _normalizar(p)
    ]


def encontrar_alimentos(
    pergunta: str, catalogo: Iterable[InformacaoNutricional]
) -> list[InformacaoNutricional]:
    """Alimentos da TACO que correspondem à pergunta, do melhor para o pior.

    O alimento precisa ter o nome principal (a primeira parte da descrição, antes da vírgula,
    como "Arroz" ou "Feijão") citado na pergunta. Vence o que tem mais termos em comum com a
    pergunta; no empate, o que não é miúdo (coração, fígado...) quando a pessoa não pediu, o
    que tem menos termos sobrando na descrição, o qualificador padrão ("inteiro") e, por fim,
    o menor número da TACO.
    """
    termos = _termos_do_alimento(pergunta)
    if not termos:
        return []
    pergunta_tem = set(termos)

    candidatos = []
    for informacao in catalogo:
        principal = _termos_da_descricao(informacao.descricao.split(",")[0])
        if not principal or not set(principal) <= pergunta_tem:
            continue
        descricao = set(_termos_da_descricao(informacao.descricao))
        em_comum = len(pergunta_tem & descricao)
        miudo = bool((_MIUDOS & descricao) - pergunta_tem)
        sobrando = len(descricao - pergunta_tem)
        padrao = bool(_QUALIFICADORES_PADRAO & descricao)
        chave = (-em_comum, miudo, sobrando, not padrao, informacao.numero)
        candidatos.append((chave, informacao))
    return [informacao for _, informacao in sorted(candidatos, key=lambda c: c[0])]


def encontrar_alimento(
    pergunta: str, catalogo: Iterable[InformacaoNutricional]
) -> InformacaoNutricional | None:
    """O alimento da TACO que melhor corresponde à pergunta, ou None."""
    encontrados = encontrar_alimentos(pergunta, catalogo)
    return encontrados[0] if encontrados else None


def alternativas(
    pergunta: str, encontrados: Sequence[InformacaoNutricional], limite: int = 4
) -> list[InformacaoNutricional]:
    """Outros alimentos tão próximos da pergunta quanto o escolhido (a pergunta foi vaga)."""
    if len(encontrados) < 2:
        return []
    pergunta_tem = set(_termos_do_alimento(pergunta))

    def em_comum(informacao: InformacaoNutricional) -> int:
        return len(pergunta_tem & set(_termos_da_descricao(informacao.descricao)))

    melhor = em_comum(encontrados[0])
    return [i for i in encontrados[1:] if em_comum(i) == melhor][:limite]


def montar_texto(
    informacao: InformacaoNutricional,
    nutrientes: Sequence[Nutriente],
    outras_opcoes: Sequence[InformacaoNutricional] = (),
) -> str:
    """Resposta montada pelo código, com os valores da TACO e a referência à fonte [1]."""
    linhas = [
        f"- {n.nome}: {informacao.valor(n).formatar(n.unidade)}" for n in nutrientes
    ]
    aviso = ""
    if outras_opcoes:
        nomes = "; ".join(o.descricao.lower() for o in outras_opcoes)
        aviso = (
            f"\n\nA TACO tem outras versões desse alimento ({nomes}). "
            "Diga qual é para eu trazer o valor certo."
        )
    return (
        f"Segundo a Tabela Brasileira de Composição de Alimentos (TACO) [1], "
        f"100 g de {informacao.descricao.lower()} têm:\n"
        + "\n".join(linhas)
        + "\n\nOs valores são por 100 g da parte comestível. Para outra quantidade, "
        "eles mudam na mesma proporção. Marca, receita e modo de preparo podem mudar o valor real."
        + aviso
    )
