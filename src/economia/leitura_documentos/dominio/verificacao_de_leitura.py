"""Verificações de leitura da spec 93: o que vai para a confirmação da pessoa (RN09).

Todas determinísticas e em centavos inteiros (RN01). A confiança do OCR sozinha não pega
erro em valor (no benchmark, o único valor lido errado saiu com confiança 0,9999), por isso
há também a coerência entre quantidade, preço e valor e a soma com o total da nota.
"""

from decimal import ROUND_HALF_UP, Decimal

from economia.leitura_documentos.dominio.nota_fiscal import (
    ItemDaNota,
    MotivoDeRevisao,
    NotaLida,
    SituacaoDoItem,
)

TOLERANCIA_POR_ITEM_CENTAVOS = 1  # arredondamento de itens vendidos por peso


def valor_coerente(item: ItemDaNota) -> bool | None:
    """Quantidade × preço unitário bate com o valor do item? None quando falta dado."""
    if None in (
        item.quantidade,
        item.preco_unitario_centavos,
        item.valor_total_centavos,
    ):
        return None
    calculado = (item.quantidade * item.preco_unitario_centavos).quantize(
        Decimal(1), rounding=ROUND_HALF_UP
    )
    return (
        abs(int(calculado) - item.valor_total_centavos) <= TOLERANCIA_POR_ITEM_CENTAVOS
    )


def soma_fecha(nota: NotaLida) -> bool:
    """Os itens explicam o total? Aceita o desconto já nos itens ou só no documento."""
    soma = nota.soma_dos_itens_centavos
    if soma is None or nota.total_centavos is None:
        return False
    tolerancia = TOLERANCIA_POR_ITEM_CENTAVOS * len(nota.itens)
    candidatos = (soma, soma - nota.desconto_documento_centavos)
    return any(abs(c - nota.total_centavos) <= tolerancia for c in candidatos)


def verificar(nota: NotaLida, limiar_confianca: float) -> NotaLida:
    """Marca cada item como confirmado ou a confirmar, com os motivos (muda a nota)."""
    nota.motivos = []
    for item in nota.itens:
        motivos: list[MotivoDeRevisao] = [
            m for m in item.motivos if m is MotivoDeRevisao.LEITURAS_DIVERGENTES
        ]
        if item.confianca is not None and item.confianca < limiar_confianca:
            motivos.append(MotivoDeRevisao.CONFIANCA_BAIXA)
        if item.valor_total_centavos is None:
            motivos.append(MotivoDeRevisao.CAMPO_NAO_LIDO)
        elif valor_coerente(item) is False:
            motivos.append(MotivoDeRevisao.VALOR_INCOERENTE)
        item.motivos = motivos
        item.situacao = (
            SituacaoDoItem.A_CONFIRMAR if motivos else SituacaoDoItem.CONFIRMADO
        )

    if nota.total_centavos is None or not nota.itens:
        nota.motivos.append(MotivoDeRevisao.CAMPO_NAO_LIDO)
    elif not soma_fecha(nota):
        nota.motivos.append(MotivoDeRevisao.SOMA_NAO_FECHA)
    return nota


def problemas_de_estrutura(nota: NotaLida) -> bool:
    """Falhas que outra leitura ou o LLM podem resolver (não só confiança baixa)."""
    estruturais = {
        MotivoDeRevisao.CAMPO_NAO_LIDO,
        MotivoDeRevisao.SOMA_NAO_FECHA,
        MotivoDeRevisao.VALOR_INCOERENTE,
    }
    return (
        bool(set(nota.motivos) & estruturais)
        or nota.cnpj_emitente is None
        or any(set(i.motivos) & estruturais for i in nota.itens)
    )
