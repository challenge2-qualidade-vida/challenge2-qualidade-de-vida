import pytest

from economia.receitas.dominio.correspondencia import (
    ingredientes_que_faltam,
    normalizar,
)


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("2 Cenouras raladas", ("2", "cenoura", "ralada")),
        ("Limões", ("limao",)),
        ("pães", ("pao",)),
        ("3 colheres de açúcar", ("3", "colher", "de", "acucar")),
        ("nozes", ("noz",)),
        ("feijões", ("feijao",)),
        ("arroz", ("arroz",)),
        ("ovos", ("ovo",)),
    ],
)
def test_normalizar_em_portugues(texto, esperado):
    # números saem: só letras viram palavras
    assert normalizar(texto) == tuple(p for p in esperado if not p.isdigit())


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("tomatoes", ("tomato",)),
        ("berries", ("berry",)),
        ("2 eggs", ("egg",)),
        ("molasses", ("molass",)),
        ("glass", ("glass",)),
    ],
)
def test_normalizar_em_ingles(texto, esperado):
    assert normalizar(texto, idioma="en") == esperado


def test_ingrediente_disponivel_quando_o_nome_aparece_na_linha():
    faltam = ingredientes_que_faltam(
        ["2 xícaras de farinha de trigo", "3 ovos", "1 copo de leite"],
        disponiveis=["farinha", "ovo"],
    )
    assert faltam == ["1 copo de leite"]


def test_nome_com_varias_palavras_precisa_aparecer_em_sequencia():
    assert ingredientes_que_faltam(["leite condensado"], ["leite condensado"]) == []
    assert ingredientes_que_faltam(["leite de coco"], ["leite condensado"]) == [
        "leite de coco"
    ]


def test_basicos_contam_como_disponiveis():
    faltam = ingredientes_que_faltam(
        ["sal a gosto", "água", "óleo para fritar", "ovo"],
        disponiveis=[],
        basicos=["sal", "agua", "oleo"],
    )
    assert faltam == ["ovo"]


def test_sem_ingredientes_disponiveis_falta_tudo():
    assert ingredientes_que_faltam(["ovo", "leite"], disponiveis=[]) == ["ovo", "leite"]


def test_palavra_parecida_nao_conta():
    # "ovo" não está em "ovomaltine"
    assert ingredientes_que_faltam(["ovomaltine"], ["ovo"]) == ["ovomaltine"]


def test_ingredientes_usados_pela_receita():
    from economia.receitas.dominio.correspondencia import ingredientes_usados

    receita = ("2 ovos caipiras", "1 xícara de arroz cozido", "sal")
    assert ingredientes_usados(receita, ["arroz", "bife", "ovo"]) == ["arroz", "ovo"]
    assert ingredientes_usados(receita, ["bife"]) == []
    assert ingredientes_usados(receita, [""]) == []


def test_lista_inteira_num_item_so_e_separada_pelo_ponto_e_virgula():
    """Risotto de bacalhau da base: a lista vem num item só, separada por ";"."""
    from economia.receitas.dominio.correspondencia import (
        ingredientes_usados,
        separar_ingredientes,
    )

    lista = (
        "1 Kg de bacalhau do porto limpo, sem pele e espinhos; 2 xícaras de arroz; "
        "1 cebola grande picada; 4 dentes de alho amassado; sal a gosto."
    )
    receita = (lista,)
    assert separar_ingredientes(receita) == [
        "1 Kg de bacalhau do porto limpo, sem pele e espinhos",
        "2 xícaras de arroz",
        "1 cebola grande picada",
        "4 dentes de alho amassado",
        "sal a gosto",
    ]
    assert ingredientes_que_faltam(receita, ["arroz", "cebola", "alho"], ["sal"]) == [
        "1 Kg de bacalhau do porto limpo, sem pele e espinhos"
    ]
    assert ingredientes_usados(receita, ["arroz", "alho", "ovo"]) == ["arroz", "alho"]
    assert separar_ingredientes(
        ["• 2 xícaras de arroz cru• 4 ovos• 1 xícara de leite"]
    ) == [
        "2 xícaras de arroz cru",
        "4 ovos",
        "1 xícara de leite",
    ]


def test_lista_confiavel():
    from economia.receitas.dominio.correspondencia import lista_confiavel

    assert lista_confiavel(["2 xícaras de arroz", "4 ovos"])
    assert lista_confiavel(["1 kg de bacalhau; 2 xícaras de arroz"])
    assert not lista_confiavel(["Purê de Batata"])
    caldo = (
        "Caldo: 02 litros de água 02 cenouras picadas 01 cebola pequena picada "
        "01 talo de salsão picado sal e pimenta a gosto"
    )
    assert not lista_confiavel([caldo, "Risotto: 300g de arroz"])
