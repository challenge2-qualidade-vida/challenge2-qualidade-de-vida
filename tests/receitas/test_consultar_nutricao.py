from decimal import Decimal

import pytest

from economia.receitas.aplicacao.consultar_nutricao import (
    NAO_ENCONTREI_NA_TACO,
    ConsultarInformacaoNutricional,
)
from economia.receitas.aplicacao.responder_pergunta import (
    ResponderPergunta,
    formatar_fonte,
)
from economia.receitas.dominio.modelos import TipoDeTrecho
from economia.receitas.dominio.nutricao import FONTE_TACO, Nutriente, SituacaoDoValor
from economia.receitas.infraestrutura.catalogo_taco import CatalogoTaco, ler_csv


class CatalogoFalso:
    def __init__(self, alimentos):
        self._alimentos = alimentos

    def alimentos(self):
        return self._alimentos


@pytest.fixture(scope="module")
def taco():
    return CatalogoTaco()


# --- CSV versionado (o que vai para a produção) ---


def test_csv_tem_os_597_alimentos_em_ordem(taco):
    numeros = [a.numero for a in taco.alimentos()]
    assert numeros == list(range(1, 598))


def test_csv_tem_grupo_e_pagina_em_todas_as_linhas(taco):
    assert all(a.grupo and a.pagina for a in taco.alimentos())


@pytest.mark.parametrize(
    "numero, descricao, nutriente, quantidade",
    [
        (3, "Arroz, tipo 1, cozido", Nutriente.ENERGIA, "128"),
        (488, "Ovo, de galinha, inteiro, cozido/10minutos", Nutriente.PROTEINA, "13.3"),
        (561, "Feijão, carioca, cozido", Nutriente.FIBRA, "8.5"),
        (182, "Banana, prata, crua", Nutriente.CARBOIDRATO, "26.0"),
        (597, "Noz, crua", Nutriente.LIPIDEOS, "59.4"),
    ],
)
def test_csv_bate_com_a_tabela(taco, numero, descricao, nutriente, quantidade):
    informacao = taco.alimentos()[numero - 1]
    assert informacao.descricao == descricao
    assert informacao.valor(nutriente).quantidade == Decimal(quantidade)


def test_csv_guarda_celulas_vazias_traco_e_nao_analisado(taco):
    aguardente = taco.alimentos()[471]  # linha com células vazias no PDF
    assert aguardente.descricao == "Cana, aguardente"  # sem a nota de rodapé
    assert aguardente.valor(Nutriente.ENERGIA).quantidade == Decimal(216)
    assert aguardente.valor(Nutriente.PROTEINA).situacao is SituacaoDoValor.SEM_DADO
    assert aguardente.valor(Nutriente.CALCIO).situacao is SituacaoDoValor.TRACO
    assert (
        aguardente.valor(Nutriente.COLESTEROL).situacao is SituacaoDoValor.NAO_ANALISADO
    )


def test_catalogo_le_o_arquivo_uma_vez(tmp_path):
    caminho = tmp_path / "taco.csv"
    caminho.write_text(
        "numero,descricao,grupo,pagina,energia_kcal,proteina_g,carboidrato_g,lipideos_g,"
        "fibra_g,colesterol_mg,calcio_mg,magnesio_mg\n"
        '1,"Arroz, integral, cozido",Cereais,29,124,"2,6","25,8","1,0","2,7",NA,5,59\n',
        encoding="utf-8",
    )
    catalogo = CatalogoTaco(caminho)
    assert catalogo.alimentos()[0].valor(Nutriente.PROTEINA).quantidade == Decimal(
        "2.6"
    )
    caminho.unlink()
    assert len(catalogo.alimentos()) == 1  # já estava em memória


def test_ler_csv_sem_pagina(tmp_path):
    caminho = tmp_path / "taco.csv"
    caminho.write_text(
        "numero,descricao,grupo,energia_kcal,proteina_g,carboidrato_g,lipideos_g,"
        "fibra_g,colesterol_mg,calcio_mg,magnesio_mg\n1,Arroz,Cereais,124,,,,,,,\n",
        encoding="utf-8",
    )
    (arroz,) = ler_csv(caminho)
    assert arroz.pagina is None
    assert arroz.valor(Nutriente.PROTEINA).situacao is SituacaoDoValor.SEM_DADO


# --- caso de uso ---


def test_responde_com_o_valor_da_tabela_e_a_fonte(taco):
    resposta = ConsultarInformacaoNutricional(taco).responder(
        "Quantas calorias tem o arroz branco cozido?"
    )
    assert resposta.encontrou
    assert "Energia: 128 kcal" in resposta.texto
    assert resposta.fontes == (FONTE_TACO,)
    (usado,) = resposta.trechos
    assert usado.trecho.id == "taco-2011-3"
    assert usado.trecho.documento_id == "taco-2011"
    assert usado.trecho.tipo is TipoDeTrecho.CONHECIMENTO
    assert usado.trecho.pagina == 29
    assert "p. 29" in formatar_fonte(usado)
    assert "Energia: 128 kcal" in usado.trecho.conteudo


def test_sem_alimento_diz_que_nao_encontrou():
    resposta = ConsultarInformacaoNutricional(CatalogoFalso(())).responder(
        "calorias do arroz"
    )
    assert not resposta.encontrou
    assert resposta.texto == NAO_ENCONTREI_NA_TACO
    assert resposta.trechos == () and resposta.fontes == ()


# --- integração com o ResponderPergunta ---


class Proibido:
    """Gerador, repositório e LLM que falham se forem chamados."""

    nome, dimensao = "proibido", 2

    def __getattr__(self, nome):
        raise AssertionError(f"{nome} não devia ser chamado")


def test_pergunta_nutricional_nao_passa_pelo_rag_nem_pelo_llm(taco):
    caso = ResponderPergunta(
        Proibido(),
        Proibido(),
        Proibido(),
        "sistema",
        limiar=0.8,
        consulta_nutricional=ConsultarInformacaoNutricional(taco),
    )
    resposta = caso.responder("Quanta proteína tem um ovo de galinha cozido?")
    assert "Proteína: 13,3 g" in resposta.texto


def test_pergunta_de_preco_continua_antes_da_nutricional(taco):
    caso = ResponderPergunta(
        Proibido(),
        Proibido(),
        Proibido(),
        "sistema",
        limiar=0.8,
        consulta_nutricional=ConsultarInformacaoNutricional(taco),
    )
    assert not caso.responder("quanto custa o arroz?").encontrou
