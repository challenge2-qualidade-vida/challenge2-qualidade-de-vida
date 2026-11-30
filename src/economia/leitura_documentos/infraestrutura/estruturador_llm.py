"""Estruturação dos itens pelo LLM, quando as regras não fecham a soma com o total.

O LLM só organiza o texto lido pelo OCR em JSON: descrição, quantidade, preço unitário,
valor e desconto de cada item, e o total impresso. Ele não calcula nada (RN01): a soma e a
coerência dos valores são conferidas depois pelo código (`verificacao_de_leitura`). O
prompt fica no Langfuse, como `recibaldo/estruturar_itens` (regra do AGENTS.md).
"""

import logging
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field, ValidationError

from economia.leitura_documentos.dominio.nota_fiscal import (
    ItemDaNota,
    MecanismoDeLeitura,
    NotaLida,
)

logger = logging.getLogger(__name__)

AGENTE = "recibaldo"


class ItemEstruturado(BaseModel):
    descricao: str
    quantidade: str | None = Field(
        default=None, description="como impressa, ex.: 0,606"
    )
    unidade: str | None = None
    preco_unitario: str | None = Field(
        default=None, description="como impresso, ex.: 34,99"
    )
    valor_total: str | None = Field(
        default=None, description="como impresso, ex.: 21,20"
    )
    desconto: str | None = Field(default=None, description="como impresso, sem sinal")


class NotaEstruturada(BaseModel):
    itens: list[ItemEstruturado]
    valor_a_pagar: str | None = None


def _centavos(texto: str | None) -> int | None:
    """Valor impresso com duas casas ("1.008,55") em centavos; o LLM não converte nada."""
    if not texto:
        return None
    digitos = "".join(c for c in texto if c.isdigit())
    return int(digitos) if digitos and ("," in texto or "." in texto) else None


def _quantidade(texto: str | None) -> Decimal | None:
    if not texto:
        return None
    try:
        return (
            Decimal(texto.replace(".", "").replace(",", "."))
            if "," in texto
            else Decimal(texto)
        )
    except InvalidOperation:
        return None


class EstruturadorOllama:
    """`EstruturadorDeItens` com o LLM do Ollama e o prompt do Langfuse."""

    def __init__(self, llm, prompts, referencia: str = "estruturar_itens") -> None:
        self._llm = llm
        self._prompts = prompts
        self._referencia = referencia

    def estruturar(self, texto: str) -> NotaLida | None:
        try:
            sistema = self._prompts.ler(AGENTE, self._referencia).texto
            bruto = self._llm.gerar_json(
                sistema, texto, NotaEstruturada.model_json_schema()
            )
            nota = NotaEstruturada.model_validate(bruto)
        except (ValidationError, ValueError, KeyError) as erro:
            logger.warning("O LLM não devolveu os itens no formato esperado: %s", erro)
            return None
        itens = [
            ItemDaNota(
                descricao=item.descricao.strip(),
                quantidade=_quantidade(item.quantidade),
                unidade=(item.unidade or None),
                preco_unitario_centavos=_centavos(item.preco_unitario),
                valor_total_centavos=_centavos(item.valor_total),
                desconto_centavos=_centavos(item.desconto) or 0,
            )
            for item in nota.itens
            if item.descricao.strip()
        ]
        return NotaLida(
            itens=itens,
            total_centavos=_centavos(nota.valor_a_pagar),
            mecanismo=MecanismoDeLeitura.LLM,
        )
