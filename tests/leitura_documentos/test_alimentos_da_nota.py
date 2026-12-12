"""Alimentos da nota (spec 186): nomes da TACO, marcação da pessoa e "sem banana"."""

import csv

import pytest

from economia.leitura_documentos.aplicacao.ler_nota_fiscal import (
    AcaoDeRevisaoInvalida,
    aplicar_revisao,
    perguntas_de_receita_do_recibo,
)
from economia.leitura_documentos.dominio.alimentos_da_taco import ALIMENTOS_DA_TACO
from economia.leitura_documentos.dominio.classificacao import (
    alimentos_citados,
    alimentos_excluidos,
    e_alimento,
    nome_generico,
)
from economia.leitura_documentos.dominio.nomes_da_taco import nomes_da_taco
from economia.leitura_documentos.dominio.nota_fiscal import ItemDaNota, NotaLida
from economia.leitura_documentos.dominio.resposta import nomes_genericos
from economia.receitas.infraestrutura.catalogo_taco import CAMINHO_PADRAO


def test_alimentos_da_taco_iguais_ao_csv():
    """A lista gravada é a que sai do CSV; se falhar, gere de novo (ver nomes_da_taco.py)."""
    with CAMINHO_PADRAO.open(encoding="utf-8", newline="") as arquivo:
        esperado = nomes_da_taco(
            linha["descricao"] for linha in csv.DictReader(arquivo)
        )
    assert ALIMENTOS_DA_TACO == esperado


def test_nomes_da_taco_primeiro_nome_com_acento_e_sem_bebidas():
    nomes = nomes_da_taco(
        [
            "Melão, cru",
            "Abobora, moranga",
            "Abóbora, cabotian, crua",
            "Couve-flor, crua",
            "Pé-de-moleque, de amendoim",
            "Cerveja, pilsen",
            "Pêra, Williams, crua",
        ]
    )
    assert nomes == {
        "ABOBORA": "abóbora",
        "COUVE": "couve",
        "MELAO": "melão",
        "PERA": "pera",
    }


@pytest.mark.parametrize(
    "descricao",
    ["MELAO VALENCIANO KG", "KIWI IMPORTADO", "PERA WILLIAMS KG", "JILO KG", "QUIABO"],
)
def test_alimento_da_taco(descricao):
    assert e_alimento(descricao)


@pytest.mark.parametrize(
    "descricao",
    [
        "CERVEJA LATA 350ML",
        "REFRIGERANTE COLA 2L",
        "AGUA SANTA CATARINA",
        "CREME DENTAL",
        "SABONETE COCO",
    ],
)
def test_nao_alimento(descricao):
    assert not e_alimento(descricao)


def test_nome_generico_usa_o_nome_com_acento_da_taco():
    assert nome_generico("MELAO VALENCIANO KG") == "melão"
    assert nome_generico("PEITO BOVINO KG") == "carne bovina"


def test_nome_generico_sem_termo_tira_as_unidades():
    assert nome_generico("PITAYA KG 1,2") == "pitaya"


def test_alimentos_citados_e_excluidos():
    assert alimentos_citados("receita com melão e arroz") == ["melão", "arroz"]
    assert alimentos_excluidos("dos itens da nota sem banana e sem manga") == [
        "banana",
        "manga",
    ]
    assert alimentos_excluidos("sem pressa, com banana") == []


def test_nomes_genericos_tira_os_excluidos():
    alimentos = ["BANANA CATURRA KG", "MANGA TOMMY KG", "MELAO VALENCIANO KG"]
    assert nomes_genericos("sem banana e sem manga", alimentos) == ["melão"]


def test_perguntas_do_recibo_sem_os_excluidos():
    alimentos = ["BANANA CATURRA KG", "MANGA TOMMY KG", "MELAO VALENCIANO KG"]
    perguntas = perguntas_de_receita_do_recibo("sem banana e sem manga", alimentos)
    assert perguntas[0] == "Que receita posso fazer com melão?"
    assert all("banana" not in p and "manga" not in p for p in perguntas)


def test_perguntas_do_recibo_tudo_excluido():
    assert perguntas_de_receita_do_recibo("sem banana", ["BANANA KG"]) == []


def _nota(descricao, alimento):
    return NotaLida(
        itens=[
            ItemDaNota(descricao, valor_total_centavos=500, alimento=alimento),
            ItemDaNota("ARROZ 5KG", valor_total_centavos=2500, alimento=True),
        ],
        total_centavos=3000,
    )


def test_pessoa_marca_alimento():
    nota, aprovados = aplicar_revisao(
        _nota("PITAYA KG", False),
        [{"indice": 0, "acao": "confirmar", "alimento": True}],
    )
    assert nota.itens[0].alimento is True
    assert aprovados is True


def test_pessoa_desmarca_alimento_e_a_receita_usa_os_que_ficaram():
    nota, aprovados = aplicar_revisao(
        _nota("MASSA FOLHADA ROMENA", True),
        [{"indice": 0, "acao": "confirmar", "alimento": False}],
    )
    assert nota.itens[0].alimento is False
    # o arroz continua alimento: a receita é refeita com ele
    assert aprovados is True


def test_desmarcar_o_unico_alimento_nao_aprova_receita():
    nota = NotaLida(
        itens=[ItemDaNota("BANANA KG", valor_total_centavos=500, alimento=True)],
        total_centavos=500,
    )
    _, aprovados = aplicar_revisao(
        nota, [{"indice": 0, "acao": "confirmar", "alimento": False}]
    )
    assert aprovados is False


def test_marcacao_junto_com_a_correcao():
    nota, _ = aplicar_revisao(
        _nota("PITAIA", False),
        [{"indice": 0, "acao": "corrigir", "descricao": "PITAYA", "alimento": True}],
    )
    assert nota.itens[0].descricao == "PITAYA"
    assert nota.itens[0].alimento is True


def test_marcacao_invalida():
    with pytest.raises(AcaoDeRevisaoInvalida):
        aplicar_revisao(
            _nota("PITAYA", False),
            [{"indice": 0, "acao": "confirmar", "alimento": "sim"}],
        )
