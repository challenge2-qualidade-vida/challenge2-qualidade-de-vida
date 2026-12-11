"""Extração de receitas da web por schema.org/Recipe e a lista fixa de páginas (spec 179)."""

import io
import json

import pytest

from economia.receitas.dominio.receita_da_web import (
    LICENCA_A_CONFERIR,
    PaginaCandidata,
    PaginaSemReceita,
    ReceitaDaWeb,
    escolher_candidatas,
    receita_dos_dados_estruturados,
    slug,
)
from economia.receitas.infraestrutura.carregadores import (
    carregar_receitas_da_web,
    hash_da_base,
)
from economia.receitas.infraestrutura.paginas_da_web import (
    ARQUIVO_DA_LISTA,
    FalhaNoDownload,
    ListaFixaDePaginas,
    baixar_html,
    dados_estruturados,
)

URL = "https://receitas.exemplo.test/chuchu"


def _receita(**campos):
    return {
        "@type": "Recipe",
        "name": "Chuchu refogado",
        "recipeIngredient": ["2 chuchus", "1 cebola"],
        "recipeInstructions": "Refogue a cebola.\nJunte o chuchu.",
        **campos,
    }


def test_receita_dentro_do_graph_com_secoes_de_passos_e_licenca():
    bloco = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebPage", "name": "Página"},
            _receita(
                recipeInstructions=[
                    {
                        "@type": "HowToSection",
                        "itemListElement": [
                            {"@type": "HowToStep", "text": "Refogue <b>a cebola</b>."}
                        ],
                    },
                    "Junte o chuchu.",
                ],
                license={"url": "https://creativecommons.org/licenses/by/4.0/"},
                author=[{"@type": "Person", "name": "Autora"}],
            ),
        ],
    }

    receita = receita_dos_dados_estruturados([bloco], URL, lacuna=["chuchu"])

    assert receita.modo_de_preparo == ("Refogue a cebola.", "Junte o chuchu.")
    assert receita.licenca == "https://creativecommons.org/licenses/by/4.0/"
    assert receita.licenca_conferida and receita.autor == "Autora"
    assert (receita.site, receita.lacuna) == ("receitas.exemplo.test", ("chuchu",))


def test_texto_de_passos_vira_uma_linha_por_passo_e_tipo_em_lista():
    receita = receita_dos_dados_estruturados(
        [[{"@type": ["Recipe", "NewsArticle"], **_receita()}]], URL, "https://lic.test"
    )
    assert receita.modo_de_preparo == ("Refogue a cebola.", "Junte o chuchu.")
    assert receita.licenca == "https://lic.test"


@pytest.mark.parametrize(
    ("bloco", "motivo"),
    [
        ({"@type": "WebPage"}, "schema.org/Recipe"),
        (_receita(name=""), "sem nome"),
        (_receita(recipeIngredient=[]), "sem ingredientes"),
        (_receita(recipeInstructions=[]), "sem modo de preparo"),
    ],
    ids=["sem-recipe", "sem-nome", "sem-ingredientes", "sem-preparo"],
)
def test_receita_incompleta_e_descartada_com_o_motivo(bloco, motivo):
    with pytest.raises(PaginaSemReceita, match=motivo):
        receita_dos_dados_estruturados([bloco], URL)


def test_receita_vai_e_volta_do_arquivo_sem_licenca_conferida():
    receita = receita_dos_dados_estruturados([_receita()], URL, lacuna=["chuchu"])
    dados = receita.para_dict()

    assert ReceitaDaWeb.de_dict(dados) == receita
    assert dados["fonte"]["licenca"] == LICENCA_A_CONFERIR
    assert not receita.licenca_conferida
    assert receita.arquivo == "receitas-exemplo-test--chuchu-refogado.json"
    assert slug("Pão de Queijo!!") == "pao-de-queijo"


def test_escolhe_as_paginas_que_cobrem_mais_alimentos():
    paginas = [
        PaginaCandidata("u1", ("chuchu",)),
        PaginaCandidata("u2", ("chuchu", "cenoura")),
        PaginaCandidata("u3", ("abobrinha",)),
        PaginaCandidata("u4", ("cenoura",)),
    ]
    escolhidas = escolher_candidatas(paginas, ["Chuchu", "cenoura"], maximo=2)
    assert [p.url for p in escolhidas] == ["u2", "u1"]


def test_leitor_junta_os_blocos_validos_e_a_licenca_da_pagina():
    html = (
        '<link rel="license" href="https://lic.test">'
        '<script type="application/ld+json">{quebrado</script>'
        '<script type="application/ld+json">{"@type": "Recipe"}</script>'
        "<script>var x = 1;</script>"
    )
    blocos, licenca = dados_estruturados(html)
    assert blocos == [{"@type": "Recipe"}]
    assert licenca == "https://lic.test"


class _Resposta(io.BytesIO):
    def __init__(self, corpo, tipo="text/html; charset=utf-8"):
        super().__init__(corpo)
        self.headers = {"Content-Type": tipo}

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False


def test_baixar_html_confere_tipo_tamanho_e_endereco():
    assert baixar_html(URL, lambda p, timeout: _Resposta(b"<html>")) == "<html>"
    with pytest.raises(FalhaNoDownload, match="não HTML"):
        baixar_html(URL, lambda p, timeout: _Resposta(b"{}", "application/json"))
    with pytest.raises(FalhaNoDownload, match="limite"):
        baixar_html(URL, lambda p, timeout: _Resposta(b"x" * (3 * 1024 * 1024 + 1)))
    with pytest.raises(FalhaNoDownload, match="http"):
        baixar_html("file:///etc/passwd", lambda p, timeout: _Resposta(b""))

    def falhar(pedido, timeout):
        raise TimeoutError

    with pytest.raises(FalhaNoDownload, match="TimeoutError"):
        baixar_html(URL, falhar)


def test_lista_fixa_versionada_so_tem_paginas_conferidas():
    lista = ListaFixaDePaginas(ARQUIVO_DA_LISTA)
    paginas = lista.paginas()
    assert paginas and all(p.url.startswith("https://") for p in paginas)
    assert all("sal" not in p.alimentos for p in paginas)
    assert {p.url for p in lista.buscar(["chuchu"])} >= {
        "https://www.receiteria.com.br/receita/chuchu/"
    }


def test_carregador_so_traz_as_receitas_com_licenca_conferida(tmp_path):
    conferida = receita_dos_dados_estruturados([_receita()], URL, "CC BY 4.0")
    a_conferir = receita_dos_dados_estruturados(
        [_receita(name="Outra")], URL + "/2", None
    )
    for receita in (conferida, a_conferir):
        (tmp_path / receita.arquivo).write_text(json.dumps(receita.para_dict()))

    [receita] = carregar_receitas_da_web(tmp_path)

    assert receita.titulo == "Chuchu refogado"
    assert receita.fonte.licenca == "CC BY 4.0"
    assert receita.esta_completa
    assert carregar_receitas_da_web(tmp_path / "nao-existe") == []


def test_hash_da_base_muda_com_o_conteudo_e_nao_com_a_ordem(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text("1")
    b.write_text("2")
    primeiro = hash_da_base([a, b])
    assert hash_da_base([b, a]) == primeiro
    b.write_text("3")
    assert hash_da_base([a, b]) != primeiro
