"""Domínio da leitura de notas (spec 93): interpretação, verificações, classificação e resposta."""

from datetime import date
from decimal import Decimal

import pytest

from economia.leitura_documentos.dominio import resposta
from economia.leitura_documentos.dominio.classificacao import (
    alimentos_citados,
    categoria,
    classificar,
    e_alimento,
    nome_generico,
)
from economia.leitura_documentos.dominio.interpretacao import centavos, interpretar
from economia.leitura_documentos.dominio.nota_fiscal import (
    CategoriaDoEstabelecimento,
    ItemDaNota,
    Leitura,
    LinhaLida,
    MotivoDeRevisao,
    NotaLida,
    SituacaoDoItem,
)
from economia.leitura_documentos.dominio.verificacao_de_leitura import (
    problemas_de_estrutura,
    soma_fecha,
    valor_coerente,
    verificar,
)
from tests.leitura_documentos.textos_de_notas import (
    COLUNA_COM_DESCONTO,
    FARMACIA_COM_CHOCOLATE,
    FARMACIA_SEM_ALIMENTO,
    FARMACIA_SUBTOTAL,
    MERCADO,
    leitura,
)

# --- interpretação ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [("1.008,55", 100855), ("28,84", 2884), ("34.99", 3499), ("0,25", 25)],
)
def test_centavos_de_valores_impressos(texto, esperado):
    assert centavos(texto) == esperado


def test_mercado_com_descricao_e_valores_em_linhas_separadas():
    nota = interpretar(leitura(MERCADO))
    assert [i.descricao for i in nota.itens] == [
        "TOMATE ITALIA XG",
        "CENDURA KG",
        "SACOLA REUTILIZAVEL UNIDADE",
        "CEBOLA KG",
        "PEITO BOVINO KG",
        "REPOLHO PEDACO",
    ]
    peito = nota.itens[4]
    assert peito.quantidade == Decimal("0.606")
    assert peito.preco_unitario_centavos == 3499
    assert peito.valor_total_centavos == 2120
    assert nota.total_centavos == 3606
    assert nota.cnpj_emitente == "02660007000165"
    assert nota.data_emissao == date(2026, 11, 26)


def test_farmacia_com_desconto_em_linha_propria():
    nota = interpretar(leitura(FARMACIA_COM_CHOCOLATE))
    assert len(nota.itens) == 5
    assert nota.itens[0].preco_unitario_centavos == 19679
    assert nota.itens[0].desconto_centavos == 3584
    assert nota.itens[4].descricao == "CHOC PRESTIGIO 33G"
    assert nota.total_centavos == 82102
    assert nota.desconto_documento_centavos == 18753
    assert nota.data_emissao == date(2020, 10, 17)


def test_item_na_mesma_linha_e_desconto_sobre_item():
    nota = interpretar(leitura(FARMACIA_SEM_ALIMENTO))
    assert [(i.valor_total_centavos, i.desconto_centavos) for i in nota.itens] == [
        (2884, 404),
        (1363, 266),
        (847, 167),
    ]
    assert nota.itens[1].descricao == "TINT BIOC BA CAST CLARO LUXUOSO"
    assert nota.total_centavos == 4257


def test_desconto_com_subtotal_e_quantidade_inteira():
    nota = interpretar(leitura(FARMACIA_SUBTOTAL))
    glifage = nota.itens[1]
    assert glifage.quantidade == Decimal(4)
    assert glifage.preco_unitario_centavos == 1205
    assert glifage.valor_total_centavos == 4820
    assert glifage.desconto_centavos == 1084
    # "VALOR TOTAL" é o bruto: o total da nota é o "a pagar"
    assert nota.total_centavos == 31863


def test_coluna_ja_com_desconto_vira_bruto_mais_desconto():
    nota = interpretar(leitura(COLUNA_COM_DESCONTO))
    bupium = nota.itens[0]
    assert bupium.valor_total_centavos == 13060
    assert bupium.desconto_centavos == 1959
    assert bupium.valor_liquido_centavos == 11101
    assert nota.data_emissao == date(2017, 11, 27)


def test_sem_itens_nem_total():
    nota = interpretar(leitura("texto qualquer\nsem nota"))
    assert nota.itens == []
    assert nota.total_centavos is None
    assert nota.soma_dos_itens_centavos is None


# --- verificações de leitura --------------------------------------------------------


def test_valor_por_peso_com_arredondamento_e_coerente():
    item = ItemDaNota("TOMATE", Decimal("0.405"), "KG", 1349, 546)
    assert valor_coerente(item) is True


def test_valor_incoerente_mesmo_com_confianca_alta():
    item = ItemDaNota("PEITO", Decimal("0.606"), "KG", 3499, 2720, confianca=0.99)
    nota = NotaLida(itens=[item], total_centavos=2720)
    verificar(nota, 0.90)
    assert item.situacao is SituacaoDoItem.A_CONFIRMAR
    assert item.motivos == [MotivoDeRevisao.VALOR_INCOERENTE]


def test_valor_sem_quantidade_nao_da_para_conferir():
    assert valor_coerente(ItemDaNota("X", valor_total_centavos=100)) is None


def test_confianca_baixa_vai_para_confirmacao():
    item = ItemDaNota("TOMATE", valor_total_centavos=546, confianca=0.62)
    nota = NotaLida(itens=[item], total_centavos=546)
    verificar(nota, 0.90)
    assert item.motivos == [MotivoDeRevisao.CONFIANCA_BAIXA]
    assert nota.precisa_de_revisao


def test_soma_que_nao_fecha_marca_o_documento():
    nota = NotaLida(
        itens=[ItemDaNota("A", valor_total_centavos=3506)], total_centavos=3606
    )
    verificar(nota, 0.90)
    assert nota.motivos == [MotivoDeRevisao.SOMA_NAO_FECHA]


def test_soma_aceita_desconto_so_no_documento():
    nota = NotaLida(
        itens=[ItemDaNota("A", valor_total_centavos=10150)],
        total_centavos=9000,
        desconto_documento_centavos=1150,
    )
    assert soma_fecha(nota)


def test_item_sem_valor_e_nota_sem_total_sao_campo_nao_lido():
    item = ItemDaNota("A")
    nota = verificar(NotaLida(itens=[item]), 0.90)
    assert MotivoDeRevisao.CAMPO_NAO_LIDO in item.motivos
    assert MotivoDeRevisao.CAMPO_NAO_LIDO in nota.motivos


def test_leituras_divergentes_continuam_depois_de_verificar():
    item = ItemDaNota(
        "A",
        valor_total_centavos=349,
        motivos=[MotivoDeRevisao.LEITURAS_DIVERGENTES],
    )
    verificar(NotaLida(itens=[item], total_centavos=349), 0.90)
    assert item.motivos == [MotivoDeRevisao.LEITURAS_DIVERGENTES]


def test_problemas_de_estrutura_pedem_outra_leitura():
    nota = verificar(interpretar(leitura(MERCADO)), 0.90)
    assert not problemas_de_estrutura(nota)
    nota.cnpj_emitente = None
    assert problemas_de_estrutura(nota)


def test_confianca_do_item_vem_das_palavras_da_descricao():
    linhas = (
        LinhaLida("Descricao", 0.99, (("Descricao", 0.99),)),
        LinhaLida(
            "0001 0001406 TOMATE ITALIA XG",
            0.30,
            (
                ("0001", 0.30),
                ("0001406", 0.95),
                ("TOMATE", 0.97),
                ("ITALIA", 0.93),
                ("XG", 0.4),
            ),
        ),
        LinhaLida("0,405 KG 13,49 5,46", 0.5, (("0,405", 0.5),)),
    )
    nota = interpretar(Leitura(linhas, 0.9))
    assert nota.itens[0].confianca == pytest.approx(0.93)


# --- classificação -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("descricao", "alimento"),
    [
        ("PEITO BOVINO KG", True),
        ("CHOC PRESTIGIO 33G", True),
        ("CENDURA KG", True),  # erro de OCR em uma letra
        ("SACOLA REUTILIZAVEL", False),
        ("GLIFAGE XR 500MG CPD/30", False),
        ("LENCO U HUGGIES", False),
    ],
)
def test_e_alimento(descricao, alimento):
    assert e_alimento(descricao) is alimento


def test_categoria_pelo_nome_da_loja_e_pelos_itens():
    assert (
        classificar(interpretar(leitura(MERCADO))).categoria
        is CategoriaDoEstabelecimento.MERCADO
    )
    assert (
        classificar(interpretar(leitura(FARMACIA_COM_CHOCOLATE))).categoria
        is CategoriaDoEstabelecimento.FARMACIA
    )
    so_remedios = NotaLida(itens=[ItemDaNota("DIPIRONA 500MG 10CPR")])
    assert categoria(so_remedios) is CategoriaDoEstabelecimento.FARMACIA
    so_comida = NotaLida(itens=[ItemDaNota("ARROZ 5KG"), ItemDaNota("FEIJAO 1KG")])
    assert categoria(so_comida) is CategoriaDoEstabelecimento.MERCADO
    assert (
        categoria(NotaLida(itens=[ItemDaNota("armacao")]))
        is CategoriaDoEstabelecimento.OUTRO
    )


def test_comprovante_de_pagamento_nao_vira_farmacia():
    """A sigla COMP, de comprimido, não casa com Comprovante nem com Compensacao."""
    comprovante = NotaLida(
        itens=[
            ItemDaNota("Numero do Terminal: 3008 Codigo da Transacao: 508000"),
            ItemDaNota(
                "Comprovante de Pagamento de Ficha de Compensacao "
                "Tipo: Fatura de Cartao de Credito"
            ),
        ]
    )
    assert categoria(comprovante) is CategoriaDoEstabelecimento.OUTRO
    for remedio in ("DORFLEX 10 COMP", "PARACETAMOL 750 COMPR", "DIPIRONA COMPRIMIDOS"):
        assert categoria(NotaLida(itens=[ItemDaNota(remedio)])) is (
            CategoriaDoEstabelecimento.FARMACIA
        ), remedio


@pytest.mark.parametrize(
    ("descricao", "generico"),
    [
        ("PEITO BOVINO KG", "carne bovina"),
        ("TOMATE ITALIA XG", "tomate"),
        ("CENDURA KG", "cenoura"),
        ("CHOC PRESTIGIO 33G", "chocolate"),
        ("XPTO", "xpto"),
    ],
)
def test_nome_generico(descricao, generico):
    assert nome_generico(descricao) == generico


def test_alimentos_citados_na_pergunta():
    assert alimentos_citados("O que posso cozinhar com isso e arroz e FEIJÃO?") == [
        "arroz",
        "feijao",
    ]


# --- resposta ---------------------------------------------------------------------


def _nota(categoria_, *itens):
    return NotaLida(itens=list(itens), categoria=categoria_, total_centavos=1000)


def test_pergunta_sem_receita_recebe_resumo():
    nota = _nota(CategoriaDoEstabelecimento.MERCADO, ItemDaNota("ARROZ", alimento=True))
    decisao = resposta.decidir(nota, "Quanto gastei?")
    assert decisao.tipo is resposta.TipoDeResposta.RESUMO
    assert "R$ 10,00" in decisao.mensagem


def test_mercado_com_alimento_vai_para_receita():
    nota = _nota(CategoriaDoEstabelecimento.MERCADO, ItemDaNota("ARROZ", alimento=True))
    decisao = resposta.decidir(nota, "Quero uma receita")
    assert decisao.tipo is resposta.TipoDeResposta.RECEITA
    assert decisao.alimentos == ["ARROZ"]


def test_farmacia_com_alimento_pede_confirmacao_e_depois_libera():
    nota = _nota(
        CategoriaDoEstabelecimento.FARMACIA,
        ItemDaNota("CHOC PRESTIGIO 33G", alimento=True),
    )
    decisao = resposta.decidir(nota, "Quero uma receita")
    assert decisao.tipo is resposta.TipoDeResposta.CONFIRMAR_ALIMENTOS
    assert "nota fiscal de farmácia" in decisao.mensagem
    assert "CHOC PRESTIGIO 33G" in decisao.mensagem
    liberada = resposta.decidir(nota, "Quero uma receita", alimentos_aprovados=True)
    assert liberada.tipo is resposta.TipoDeResposta.RECEITA


def test_alimento_a_confirmar_pede_confirmacao_antes_da_receita():
    item = ItemDaNota("CENDURA KG", alimento=True, situacao=SituacaoDoItem.A_CONFIRMAR)
    decisao = resposta.decidir(
        _nota(CategoriaDoEstabelecimento.MERCADO, item), "receita"
    )
    assert decisao.tipo is resposta.TipoDeResposta.CONFIRMAR_ALIMENTOS


def test_sem_alimento_nao_gera_receita():
    decisao = resposta.decidir(
        _nota(CategoriaDoEstabelecimento.FARMACIA, ItemDaNota("DIPIRONA")),
        "uma receita",
    )
    assert decisao.tipo is resposta.TipoDeResposta.SEM_ALIMENTOS
    assert "não encontrei nela itens" in decisao.mensagem


def test_pergunta_para_o_miau_ricio_usa_nomes_genericos():
    assert (
        resposta.pergunta_para_o_miau_ricio(
            "O que posso cozinhar com isso e arroz?",
            ["TOMATE ITALIA XG", "PEITO BOVINO KG"],
        )
        == "Que receita posso fazer com tomate, carne bovina e arroz?"
    )
    assert (
        resposta.pergunta_para_o_miau_ricio("receita", ["CHOC PRESTIGIO 33G"])
        == "Que receita posso fazer com chocolate?"
    )


def test_foto_ilegivel_e_reais():
    assert resposta.foto_ilegivel().tipo is resposta.TipoDeResposta.FOTO_ILEGIVEL
    assert resposta.reais(100855) == "R$ 1.008,55"
