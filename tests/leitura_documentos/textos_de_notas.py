"""Textos de OCR de notas reais do benchmark (spec 93), só com o cabeçalho da loja, os
itens e os totais: sem CPF, nome, endereço nem chave de acesso da pessoa compradora.
Os erros de leitura do OCR foram mantidos de propósito ("CENDURA", "N6r", "34.99")."""

from economia.leitura_documentos.dominio.nota_fiscal import Leitura, LinhaLida

# supermercado, itens vendidos por quilo, descrição numa linha e valores na seguinte
MERCADO = """LR COMERCIAL DE ALIMENTOS LTDA
CNPJ.02.660.007/0001-65 IE.0738800700190
Docunento Auxiliar da Nota Fiscal de Consunidor Final
Iten Cod. Descricao Otd. Und. Vir.Unit. Vir.Total
0001 0001406 TOMATE ITALIA XG
0,405 KG 13,49 14 5,46
0002 0000655 CENDURA KG
0,175 KG 3,79 0,66
0003 0775070 SACOLA REUTILIZAVEL UNIDADE
1,000 UN 0.25 0,25
0004 0000612 CEBOLA KG
0,500 KG 9,99 5.00
0005 0001538 PEITO BOVINO KG
0,606 N6r 34.99 21,20
0006 0068004 REPOLHO PEDACO
0,636 KG 5,49 3,49
Qtde. total de itens 6
Valor a Pagar RS 36,06
Emissao: 26/11/2026 17:34:08"""

# farmácia, desconto em linha própria, um alimento (chocolate)
FARMACIA_COM_CHOCOLATE = """NFC-e
DROGARIA SAO PAULO S.A CNPJ-61.412.110/0678-10
ITEM CODIGO DESCRICAO
QTD UN X VL.ITEM(RS) TRIB TOT.ITEM(RS)
001 571253 XIGDUO XR 5 1000 60CS
1,000 UN X 196,79 21,65 196,79
Desconto(-) -R$ 35,84
002 679917 OZEMPIC 025MG 1SIT 6AP
1,000 UN X 766,39 83,26 766,39
Desconto(-) -R$ 147,39
003 321753 LENCO U HUGGIES L96P80
1,000 UN X 21,49 7,00 21,49
Desconto (-) -R$ 2,15
004 321753 LENCO U HUGGIES L96P80
1,000 UN X 21,49 7,00 21,49
Desconto(-) -R$ 2,15
005 367893 CHOC PRESTIGIO 33G
1,000 UN X 2,39 0,87 2,39
Qtde. Total AS Itens 1.008,55 5
Valor Total
Descontos R$ -187,53
Valor Pagar R$ 821,02
Numero 000.003.741 Serie 033 Emissao 17/10/2020 12:15:03"""

# farmácia, item e valores na mesma linha, desconto "sobre item"
FARMACIA_SEM_ALIMENTO = """CNPJ: 06.626.253/0962-48
EMPREENDIMENTOS PAGUE MENOS S.A.
DANFE NFC-e - Documento Auxiliar da Nota
Codigo Descricao otde UN VI Item VI Total
16233 RIFOCINA SPRAY 20ML + 1 FR 28,84 28,84
De: 28,84 Por: 24,80
Desconto sobre item -4,04
286303 TINT BIOC BA CAST CLARO LUXUOSO
5.0 1 UN 13,63 13,63
Desconto sobre item -2,66
274542 GLIFAGE XR 500MG CPD/30 1 UN 8,47 8,47
De: 8,47 Por: 6,80
Desconto sobre item -1,67
Qtde. total de itens 3
Valor a Pagar R$ 42,57
07/02/2019 15:33:34"""

# farmácia, "Desconto: x Subtotal: y" e quantidade inteira
FARMACIA_SUBTOTAL = """RSO 312 DF STR SUDOESTE
DROGARIA ROSARID SA DF FL 312 00.447.821/0013-04
Codigo Descriçao Qtd VI Un Total VI
27006 VENZER 8MG 90CPR 1 192,59 192,59
8 Desconto: 31,01 Subtotal: 161,58
1649363 GLIFAGE XR 500MG : 4 12,05 48,20
a of Desconto: 10,84 Subtotal: 37,36
9858506 PLENANCE 10MG 90.. 1 142,20 142,20
15 Desconto: 22,51 Subtotal: 119,69
QTD TOTAL DE ITENS 3
VALOR TOTAL R$ 382,99
Desconto R$ 64,36
Valor a Pagar R$ 318,63"""

# coluna "VlTotal" já com desconto (o bruto é quantidade × preço)
COLUNA_COM_DESCONTO = """DROGARIA ROSARIO S/A - DF - FL 003 - R003
CNPJ: 00.447.821/0004-13 IE: 0732084200670
27/11/2017 18:28:44 NR: 000017241
Codigo Descricao Qtde UN VlUnit VlTotal
043149 BUPIUM 150MG 60 1,00 UN 130,60 111,01
067942 KIT ELSV SH 400 1,00 UN 23,90 23,90
Qtde. total de itens 2,00
Valor total R$ 154,50
DescontoR$ 19,59
Valor a Pagar 134,91"""


def leitura(texto: str, confianca: float | None = None) -> Leitura:
    """Leitura sem confiança por palavra (ou com a mesma confiança em todas)."""
    linhas = tuple(
        LinhaLida(
            linha,
            confianca,
            tuple((p, confianca) for p in linha.split())
            if confianca is not None
            else (),
        )
        for linha in texto.split("\n")
    )
    return Leitura(linhas, confianca if confianca is not None else 0.95)
