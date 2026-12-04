"""Nota fiscal lida de uma foto: o texto do OCR, os itens e o que precisa de confirmação.

Termos do modelo de domínio: nota fiscal, item extraído, nível de confiança, verificação de
leitura, motivo de revisão, situação do item extraído e categoria do estabelecimento
(spec 93, RN09, RN32). Dinheiro em centavos inteiros e quantidade em `Decimal` (RN01).
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum


class MecanismoDeLeitura(StrEnum):
    """Quem produziu o texto ou os itens (POC, seção 8.2)."""

    OCR = "ocr"
    OCR_FALLBACK = "ocr_fallback"
    LLM = "llm"


class MotivoDeRevisao(StrEnum):
    """Por que um item ou a nota vai para a confirmação da pessoa (spec 93)."""

    CONFIANCA_BAIXA = "confianca_baixa"
    VALOR_INCOERENTE = "valor_incoerente"
    SOMA_NAO_FECHA = "soma_nao_fecha"
    LEITURAS_DIVERGENTES = "leituras_divergentes"
    CAMPO_NAO_LIDO = "campo_nao_lido"


class SituacaoDoItem(StrEnum):
    CONFIRMADO = "confirmado"
    A_CONFIRMAR = "a_confirmar"


class OrigemDoValor(StrEnum):
    """Origem do valor registrado para o item da nota (RN03)."""

    LIDO = "lido"
    INFORMADO_PELA_PESSOA = "informado_pela_pessoa"


class CategoriaDoEstabelecimento(StrEnum):
    """Categoria da nota (RN32)."""

    MERCADO = "mercado"
    FARMACIA = "farmacia"
    OUTRO = "outro"


@dataclass(frozen=True)
class LinhaLida:
    """Uma linha do texto do OCR, com a menor confiança entre as palavras dela."""

    texto: str
    confianca: float | None = None
    # confiança de cada palavra, para medir só as da descrição (como no benchmark)
    palavras: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class Leitura:
    """Texto de uma foto, linha por linha, e a confiança média da página."""

    linhas: tuple[LinhaLida, ...]
    confianca_media: float | None
    mecanismo: MecanismoDeLeitura = MecanismoDeLeitura.OCR

    @property
    def texto(self) -> str:
        return "\n".join(linha.texto for linha in self.linhas)


@dataclass
class ItemDaNota:
    """Item extraído: o valor é o bruto da linha (quantidade × preço) e o desconto, à parte."""

    descricao: str
    quantidade: Decimal | None = None
    unidade: str | None = None
    preco_unitario_centavos: int | None = None
    valor_total_centavos: int | None = None
    desconto_centavos: int = 0
    confianca: float | None = None
    situacao: SituacaoDoItem = SituacaoDoItem.CONFIRMADO
    motivos: list[MotivoDeRevisao] = field(default_factory=list)
    alimento: bool = False
    origem: OrigemDoValor = OrigemDoValor.LIDO

    @property
    def valor_liquido_centavos(self) -> int | None:
        if self.valor_total_centavos is None:
            return None
        return self.valor_total_centavos - self.desconto_centavos


@dataclass
class NotaLida:
    """Resultado da interpretação do texto de uma nota fiscal."""

    itens: list[ItemDaNota]
    cnpj_emitente: str | None = None
    razao_social: str | None = None
    data_emissao: date | None = None
    total_centavos: int | None = None
    desconto_documento_centavos: int = 0
    categoria: CategoriaDoEstabelecimento = CategoriaDoEstabelecimento.OUTRO
    motivos: list[MotivoDeRevisao] = field(default_factory=list)
    mecanismo: MecanismoDeLeitura = MecanismoDeLeitura.OCR

    @property
    def soma_dos_itens_centavos(self) -> int | None:
        """Soma dos valores líquidos dos itens, ou None se algum item não tem valor."""
        if not self.itens or any(i.valor_total_centavos is None for i in self.itens):
            return None
        return sum(i.valor_liquido_centavos for i in self.itens)  # type: ignore[misc]

    @property
    def precisa_de_revisao(self) -> bool:
        return bool(self.motivos) or any(
            i.situacao is SituacaoDoItem.A_CONFIRMAR for i in self.itens
        )
