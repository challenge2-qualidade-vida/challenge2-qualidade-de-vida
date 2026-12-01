from decimal import Decimal

import pytest

from economia.receitas.dominio.nutricao import (
    NUTRIENTES_PRINCIPAIS,
    InformacaoNutricional,
    Nutriente,
    SituacaoDoValor,
    ValorNutricional,
    alternativas,
    e_pergunta_nutricional,
    encontrar_alimento,
    encontrar_alimentos,
    montar_texto,
    nutrientes_citados,
    nutrientes_da_resposta,
)


def alimento(numero: int, descricao: str, **valores: str) -> InformacaoNutricional:
    return InformacaoNutricional(
        numero=numero,
        descricao=descricao,
        grupo="Grupo de teste",
        valores={
            n: ValorNutricional.da_tabela(valores.get(n.name.lower(), "NA"))
            for n in Nutriente
        },
        pagina=10,
    )


CATALOGO = (
    alimento(1, "Arroz, integral, cozido", energia="124"),
    alimento(3, "Arroz, tipo 1, cozido", energia="128", proteina="2,5"),
    alimento(4, "Arroz, tipo 1, cru", energia="358"),
    alimento(86, "Batata, baroa, cozida"),
    alimento(91, "Batata, inglesa, cozida"),
    alimento(395, "Frango, coração, grelhado"),
    alimento(410, "Frango, peito, sem pele, grelhado"),
    alimento(486, "Ovo, de galinha, clara, cozida/10minutos"),
    alimento(488, "Ovo, de galinha, inteiro, cozido/10minutos", proteina="13,3"),
    alimento(500, "Carne, bovina, fígado, grelhado"),
)


# --- ValorNutricional ---


@pytest.mark.parametrize(
    "celula, situacao, quantidade",
    [
        ("2,5", SituacaoDoValor.MEDIDO, Decimal("2.5")),
        ("128", SituacaoDoValor.MEDIDO, Decimal(128)),
        ("0,0", SituacaoDoValor.MEDIDO, Decimal("0.0")),
        ("Tr", SituacaoDoValor.TRACO, None),
        ("NA", SituacaoDoValor.NAO_ANALISADO, None),
        ("", SituacaoDoValor.SEM_DADO, None),
        ("*", SituacaoDoValor.SEM_DADO, None),
        (" 13,3 ", SituacaoDoValor.MEDIDO, Decimal("13.3")),
    ],
)
def test_valor_da_tabela(celula, situacao, quantidade):
    valor = ValorNutricional.da_tabela(celula)
    assert valor.situacao is situacao
    assert valor.quantidade == quantidade


def test_valor_da_tabela_rejeita_texto_desconhecido():
    with pytest.raises(ValueError):
        ValorNutricional.da_tabela("2.5g")


def test_so_o_valor_medido_tem_quantidade():
    with pytest.raises(ValueError):
        ValorNutricional(SituacaoDoValor.TRACO, Decimal(1))
    with pytest.raises(ValueError):
        ValorNutricional(SituacaoDoValor.MEDIDO)


def test_quantidade_nao_pode_ser_negativa():
    with pytest.raises(ValueError):
        ValorNutricional(SituacaoDoValor.MEDIDO, Decimal(-1))


@pytest.mark.parametrize(
    "celula, esperado",
    [
        ("13,3", "13,3 g"),
        ("Tr", "traços (quantidade muito pequena para medir)"),
        ("NA", "não analisado na TACO"),
        ("", "sem dado na TACO"),
    ],
)
def test_formatar_valor(celula, esperado):
    assert ValorNutricional.da_tabela(celula).formatar("g") == esperado


# --- InformacaoNutricional ---


def test_informacao_exige_numero_positivo_e_descricao():
    with pytest.raises(ValueError):
        InformacaoNutricional(numero=0, descricao="Arroz", grupo="", valores={})
    with pytest.raises(ValueError):
        InformacaoNutricional(numero=1, descricao=" ", grupo="", valores={})


def test_nutriente_ausente_fica_sem_dado():
    informacao = InformacaoNutricional(
        numero=1, descricao="Arroz", grupo="", valores={}
    )
    assert informacao.valor(Nutriente.FIBRA).situacao is SituacaoDoValor.SEM_DADO


# --- pergunta nutricional ---


@pytest.mark.parametrize(
    "pergunta",
    [
        "Quantas calorias tem o arroz branco cozido?",
        "quanta proteína tem o ovo?",
        "A banana prata tem muito carboidrato?",
        "quanto de gordura tem o azeite",
        "Qual o valor nutricional da maçã?",
        "quais os nutrientes do feijão?",
        "tem cálcio no leite?",
        "Quantas kcal tem a tapioca?",
    ],
)
def test_reconhece_pergunta_nutricional(pergunta):
    assert e_pergunta_nutricional(pergunta)


@pytest.mark.parametrize(
    "pergunta",
    [
        "Como conservar alface na geladeira?",
        "o que posso fazer com arroz, ovo e cenoura?",
        "ultraprocessados fazem mal?",
        "quanto custa o feijão?",
    ],
)
def test_nao_confunde_outras_perguntas(pergunta):
    assert not e_pergunta_nutricional(pergunta)


def test_nutrientes_citados_na_ordem_da_tabela():
    assert nutrientes_citados("fibra e calorias do feijão") == (
        Nutriente.ENERGIA,
        Nutriente.FIBRA,
    )


def test_sem_nutriente_citado_usa_os_principais():
    assert (
        nutrientes_da_resposta("valor nutricional do feijão") == NUTRIENTES_PRINCIPAIS
    )


# --- busca do alimento ---


@pytest.mark.parametrize(
    "pergunta, numero",
    [
        ("Quantas calorias tem o arroz branco cozido?", 3),
        ("calorias do arroz integral cozido", 1),
        ("calorias do arroz cru", 4),
        ("Quanta proteína tem um ovo de galinha cozido?", 488),
        ("proteína da clara de ovo cozida", 486),
        ("calorias do frango grelhado", 410),
        ("calorias do coração de frango grelhado", 395),
        ("calorias do fígado de boi", 500),
        ("calorias da batata inglesa cozida", 91),
    ],
)
def test_encontra_o_alimento(pergunta, numero):
    assert encontrar_alimento(pergunta, CATALOGO).numero == numero


@pytest.mark.parametrize(
    "pergunta",
    ["Quantas calorias tem um Big Mac?", "calorias", "quanta proteína tem?"],
)
def test_sem_alimento_na_tabela(pergunta):
    assert encontrar_alimento(pergunta, CATALOGO) is None


def test_alimentos_vem_do_melhor_para_o_pior():
    numeros = [a.numero for a in encontrar_alimentos("arroz tipo 1 cozido", CATALOGO)]
    assert numeros[0] == 3
    assert set(numeros) == {1, 3, 4}


def test_pergunta_vaga_tem_alternativas():
    pergunta = "calorias da batata"
    encontrados = encontrar_alimentos(pergunta, CATALOGO)
    assert [a.numero for a in alternativas(pergunta, encontrados)] == [91]


def test_pergunta_precisa_nao_tem_alternativas():
    pergunta = "calorias do arroz branco cozido"
    assert alternativas(pergunta, encontrar_alimentos(pergunta, CATALOGO)) == []


def test_alternativas_tem_limite():
    catalogo = [alimento(n, f"Batata, tipo{n}") for n in range(1, 10)]
    pergunta = "calorias da batata"
    assert len(alternativas(pergunta, encontrar_alimentos(pergunta, catalogo), 3)) == 3


# --- texto da resposta ---


def test_texto_traz_valores_fonte_e_aviso_de_porcao():
    texto = montar_texto(CATALOGO[1], (Nutriente.ENERGIA, Nutriente.PROTEINA))
    assert "TACO) [1]" in texto
    assert "100 g de arroz, tipo 1, cozido" in texto
    assert "- Energia: 128 kcal" in texto
    assert "- Proteína: 2,5 g" in texto
    assert "por 100 g da parte comestível" in texto
    assert "outras versões" not in texto


def test_texto_lista_as_outras_versoes():
    texto = montar_texto(CATALOGO[3], (Nutriente.ENERGIA,), [CATALOGO[4]])
    assert "outras versões desse alimento (batata, inglesa, cozida)" in texto
