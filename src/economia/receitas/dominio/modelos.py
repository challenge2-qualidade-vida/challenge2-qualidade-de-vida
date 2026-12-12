"""Entidades e objetos de valor do RAG de receitas.

A camada de domínio não importa frameworks, banco nem bibliotecas de LLM.
"""

from dataclasses import dataclass, field
from enum import StrEnum


class TipoDeTrecho(StrEnum):
    """Se o trecho é uma receita ou parte de um texto de orientação."""

    RECEITA = "receita"
    CONHECIMENTO = "conhecimento"


@dataclass(frozen=True)
class Fonte:
    """Documento de onde veio uma informação (RN10)."""

    titulo: str
    instituicao: str
    ano: int | None = None
    url: str | None = None
    licenca: str | None = None

    def __post_init__(self) -> None:
        if not self.titulo.strip():
            raise ValueError("A fonte precisa de título.")
        if not self.instituicao.strip():
            raise ValueError("A fonte precisa da instituição ou do site de origem.")


@dataclass(frozen=True)
class Ingrediente:
    """Ingrediente de uma receita.

    `texto` é a linha original, com a quantidade (ex.: "2 xícaras de farinha").
    `nome` é o alimento sem a quantidade, quando o dataset informa (campo NER do RecipeNLG).
    A ligação com o `Alimento` do catálogo fica para depois da versão 1.
    """

    texto: str
    nome: str | None = None

    def __post_init__(self) -> None:
        if not self.texto.strip():
            raise ValueError("O ingrediente precisa de texto.")


@dataclass(frozen=True)
class Receita:
    """Preparo com ingredientes e modo de fazer, sempre com fonte."""

    documento_id: str
    titulo: str
    ingredientes: tuple[Ingrediente, ...]
    modo_de_preparo: tuple[str, ...]
    fonte: Fonte
    idioma: str = "pt"

    @property
    def esta_completa(self) -> bool:
        """Receita com ingredientes e modo de preparo. As incompletas saem na curadoria."""
        return bool(self.ingredientes) and any(p.strip() for p in self.modo_de_preparo)


@dataclass(frozen=True)
class Secao:
    """Seção de um documento de orientação, com os parágrafos na ordem do texto."""

    titulo: str
    paragrafos: tuple[str, ...]
    capitulo: str | None = None
    pagina: int | None = None


@dataclass(frozen=True)
class Documento:
    """Texto de orientação da base de conhecimento (ex.: Guia Alimentar), dividido em seções."""

    documento_id: str
    titulo: str
    secoes: tuple[Secao, ...]
    fonte: Fonte
    idioma: str = "pt"


@dataclass(frozen=True)
class Trecho:
    """Parte de um documento da base de conhecimento usada pelo RAG.

    `texto` é o que vira embedding. `conteudo` é o texto completo mostrado na resposta.
    """

    id: str
    tipo: TipoDeTrecho
    documento_id: str
    titulo: str
    texto: str
    conteudo: str
    fonte: Fonte
    idioma: str = "pt"
    capitulo: str | None = None
    secao: str | None = None
    pagina: int | None = None
    ingredientes: tuple[str, ...] = ()


@dataclass(frozen=True)
class TrechoRecuperado:
    """Trecho devolvido pela busca, com o score de similaridade (cosseno, de -1 a 1)."""

    trecho: Trecho
    score: float


@dataclass(frozen=True)
class SugestaoDeReceita:
    """Receita próxima do pedido, sugerida quando nenhuma usa todos os ingredientes.

    `usa` são os ingredientes da pessoa que a receita usa; `faltam`, os dela que a pessoa
    não disse ter. Os dois são contados pelo código (RN01). `lista_completa` é falso quando
    a lista de ingredientes da base não permite contar o que falta (item único ou colado).
    """

    receita: TrechoRecuperado
    usa: tuple[str, ...]
    faltam: tuple[str, ...] = ()
    lista_completa: bool = True
    # falso quando a pessoa não disse quais ingredientes tem: não há o que comparar
    comparada: bool = True


@dataclass(frozen=True)
class RespostaComFontes:
    """Resposta do Miau-ricio com os trechos usados e as fontes montadas pelo código (RN10).

    `encontrou` é falso quando a base não tem a informação (RN11) ou quando a pergunta
    é sobre preço atual (RN04). Nesses casos, não há trechos nem fontes.

    `ingredientes_disponiveis` são os que a pessoa disse ter. `faltando` liga o id de cada
    receita usada aos ingredientes dela que não estão disponíveis, contados pelo código (RN01).

    `sugestoes` só aparece quando não encontrou: as receitas recuperadas mais próximas do
    pedido, cada uma com a própria fonte.

    `receitas_citadas` são as receitas entre os trechos usados, com o que a pessoa tem e o
    que falta, para a tela abrir a receita completa (spec 186).

    `recuperados` é a evidência da busca: os trechos enviados ao LLM, com o score de cada um,
    ou, quando nenhum passou do limiar, os mais próximos que a busca achou. Não são fontes:
    só os trechos citados (`trechos`) sustentam a resposta.
    """

    texto: str
    encontrou: bool
    trechos: tuple[TrechoRecuperado, ...] = ()
    fontes: tuple[Fonte, ...] = field(default=())
    ingredientes_disponiveis: tuple[str, ...] = ()
    faltando: tuple[tuple[str, tuple[str, ...]], ...] = ()
    recuperados: tuple[TrechoRecuperado, ...] = ()
    sugestoes: tuple[SugestaoDeReceita, ...] = ()
    receitas_citadas: tuple[SugestaoDeReceita, ...] = ()

    def faltando_na_receita(self, trecho_id: str) -> tuple[str, ...]:
        return dict(self.faltando).get(trecho_id, ())

    def __post_init__(self) -> None:
        if self.encontrou and not self.fontes:
            raise ValueError(
                "Resposta baseada na base de conhecimento precisa citar a fonte (RN10)."
            )
        if not self.encontrou and (self.trechos or self.fontes):
            raise ValueError(
                "Resposta sem informação na base não pode ter trechos nem fontes."
            )
        if self.encontrou and self.sugestoes:
            raise ValueError(
                "Sugestões de receitas próximas só valem quando não encontrou (RN11)."
            )
