"""Extração de receitas da web por schema.org/Recipe e a busca nos sites de receitas (spec 179)."""

import io
import json
import re

import pytest

from economia.receitas.dominio.receita_da_web import (
    LICENCA_NAO_DECLARADA,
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
    BuscaNosSites,
    FalhaNoDownload,
    SiteDeReceitas,
    alimentos_citados,
    baixar_html,
    carregar_sites,
    dados_estruturados,
    links_de_receitas,
    receitas_do_texto,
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
    assert receita.licenca_declarada and receita.autor == "Autora"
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


def test_receita_vai_e_volta_do_arquivo_sem_licenca_declarada():
    receita = receita_dos_dados_estruturados([_receita()], URL, lacuna=["chuchu"])
    dados = receita.para_dict()

    assert ReceitaDaWeb.de_dict(dados) == receita
    assert dados["fonte"]["licenca"] == LICENCA_NAO_DECLARADA
    assert not receita.licenca_declarada
    # arquivo gravado antes de 11/12/2026, com a licença "a conferir"
    dados["fonte"]["licenca"] = "a conferir"
    assert ReceitaDaWeb.de_dict(dados).licenca == LICENCA_NAO_DECLARADA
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


SITE = SiteDeReceitas(
    "Exemplo",
    "https://receitas.exemplo.test/busca?q={consulta}",
    re.compile(r"^https://receitas\.exemplo\.test/receita/[a-z0-9-]+$"),
)


def _resultados(*links):
    return "".join(
        f'<a href="{href}" aria-label="{titulo}">ver</a>'
        if titulo
        else f'<a href="{href}">ver</a>'
        for href, titulo in links
    )


def test_sites_versionados_tem_busca_e_padrao_de_receita():
    sites = carregar_sites()
    assert {s.nome for s in sites} >= {"TudoGostoso", "Receiteria", "Vitat"}
    assert "CyberCook" not in {s.nome for s in sites}
    vitat = next(s for s in sites if s.nome == "Vitat")
    assert vitat.classe_do_link == "posts__link"
    assert (
        vitat.endereco_da_busca(["jiló"]) == "https://vitat.com.br/?s=receita+jil%C3%B3"
    )
    for site in sites:
        assert site.busca.startswith("https://") and "{consulta}" in site.busca
    tudo_gostoso = next(s for s in sites if s.nome == "TudoGostoso")
    assert tudo_gostoso.receitas.match(
        "https://www.tudogostoso.com.br/receita/968-jilo-no-forno.html"
    )
    assert not tudo_gostoso.receitas.match(
        "https://www.tudogostoso.com.br/busca?q=jilo"
    )
    assert (
        tudo_gostoso.endereco_da_busca(["grão-de-bico", "tomate"])
        == "https://www.tudogostoso.com.br/busca?q=gr%C3%A3o-de-bico+tomate"
    )


def test_links_de_receitas_tira_a_query_repetidos_e_o_que_nao_e_receita():
    html = (
        '<a href="/receita/jilo-frito?_rt=abc&amp;n=1">Jiló <b>frito</b></a>'
        '<a href="https://receitas.exemplo.test/receita/jilo-frito">de novo</a>'
        '<a href="/categoria/legumes">Legumes</a>'
        '<a href="https://outro.test/receita/jilo">outro site</a>'
        '<a data-ra-title="Farofa de jiló" href="/receita/farofa-de-jilo">x</a>'
        "<a>sem href</a>"
    )
    links = links_de_receitas(html, SITE, "https://receitas.exemplo.test/busca?q=jilo")
    assert links == [
        ("https://receitas.exemplo.test/receita/jilo-frito", "Jiló frito"),
        ("https://receitas.exemplo.test/receita/farofa-de-jilo", "Farofa de jiló"),
    ]


def test_links_de_receitas_com_classe_so_traz_os_resultados_da_busca():
    site = SiteDeReceitas(
        "Blog",
        "https://blog.test/?s=receita+{consulta}",
        re.compile(r"^https://blog\.test/[a-z0-9-]+/$"),
        "posts__link",
    )
    html = (
        '<nav><a href="/programas/">Programas</a></nav>'
        '<a class="posts__link x" href="/suco-de-jilo/">Suco de jiló</a>'
        '<a href="/dieta-do-ovo/">rodapé</a>'
    )
    assert links_de_receitas(html, site, "https://blog.test/?s=jilo") == [
        ("https://blog.test/suco-de-jilo/", "Suco de jiló")
    ]


ARTIGO = """
<html><head><script>var receita = "Ingredientes";</script></head><body>
<nav><ul><li>Receitas</li></ul><h2>Ingredientes do menu</h2></nav>
<h1>Suco de jiló emagrece?</h1>
<p>Texto sobre o jiló.</p>
<h2>Receita de suco de jiló com limão</h2>
<h3>Ingredientes</h3>
<ul><li>1 jiló</li><li>1 limão</li></ul>
<p>Use jiló fresco.</p>
<h3>Modo de preparo</h3>
<p>Corte o jiló.</p><p>Leia também: outro post</p><p>Bata tudo.</p>
<ul><li>tag: suco</li></ul>
<h3>Suco de chuchu</h3>
<p>Ingredientes:</p>
<ul><li>1 chuchu</li></ul>
<p>Modo de preparo:</p>
<ol><li>Bata o chuchu.</li></ol>
<h3>Lista sem preparo</h3>
<h4>Ingredientes</h4>
<ul><li>1 ovo</li></ul>
<h4>Gostou?</h4>
</body></html>
"""


def test_receitas_do_texto_le_as_secoes_do_artigo():
    receitas = receitas_do_texto(ARTIGO)
    assert receitas == [
        {
            "@type": "Recipe",
            "name": "Suco de jiló com limão",
            "recipeIngredient": ["1 jiló", "1 limão"],
            "recipeInstructions": ["Corte o jiló.", "Bata tudo."],
        },
        {
            "@type": "Recipe",
            "name": "Suco de chuchu",
            "recipeIngredient": ["1 chuchu"],
            "recipeInstructions": ["Bata o chuchu."],
        },
        {
            "@type": "Recipe",
            "name": "Lista sem preparo",
            "recipeIngredient": ["1 ovo"],
            "recipeInstructions": [],
        },
    ]


def test_extracao_prefere_o_json_ld_e_usa_o_texto_sem_ele():
    url = "https://blog.test/suco-de-jilo/"
    blocos, _ = dados_estruturados(ARTIGO)
    receita = receita_dos_dados_estruturados(blocos, url)
    assert receita.titulo == "Suco de jiló com limão"
    assert receita.licenca == LICENCA_NAO_DECLARADA

    com_json_ld = (
        '<script type="application/ld+json">'
        + json.dumps(_receita())
        + "</script>"
        + ARTIGO
    )
    blocos, _ = dados_estruturados(com_json_ld)
    assert receita_dos_dados_estruturados(blocos, url).titulo == "Chuchu refogado"

    blocos, _ = dados_estruturados("<h1>Dieta</h1><p>Sem receita.</p>")
    with pytest.raises(PaginaSemReceita, match="sem receita"):
        receita_dos_dados_estruturados(blocos, url)


def test_alimentos_citados_sem_acento_hifen_nem_plural():
    texto = "Salada de grao de bico com tomates https://x.test/receita/salada-de-grao-de-bico"
    assert alimentos_citados(texto, ["grão-de-bico", "tomate", "ovo", "bico"]) == (
        "grão-de-bico",
        "tomate",
        "bico",
    )
    assert alimentos_citados("Pão caseiro", ["ão"]) == ()


def test_busca_consulta_a_lacuna_e_cada_alimento_e_intercala_os_sites():
    outro = SiteDeReceitas(
        "Outro",
        "https://outro.test/?s={consulta}",
        re.compile(r"^https://outro\.test/r/[a-z-]+$"),
    )
    paginas_por_endereco = {
        SITE.endereco_da_busca(["chuchu", "abobrinha"]): _resultados(
            ("/receita/chuchu-com-abobrinha", "Chuchu com abobrinha"),
            ("/receita/sopa-de-legumes", "Sopa de legumes"),
        ),
        outro.endereco_da_busca(["chuchu", "abobrinha"]): _resultados(
            ("/r/abobrinha-recheada", "Abobrinha recheada"),
        ),
        SITE.endereco_da_busca(["chuchu"]): _resultados(
            ("/receita/chuchu-com-abobrinha", "repetida"),
            ("/receita/chuchu-refogado", "Chuchu refogado"),
        ),
    }
    pedidos, pausas = [], []

    def baixar(endereco):
        pedidos.append(endereco)
        if endereco not in paginas_por_endereco:
            raise FalhaNoDownload("HTTPError")
        return paginas_por_endereco[endereco]

    busca = BuscaNosSites([SITE, outro], baixar, pausa_s=0.5, esperar=pausas.append)
    paginas = busca.buscar(["Chuchu", "abobrinha"])

    assert len(pedidos) == 6  # 3 consultas x 2 sites, mesmo com falhas
    assert pausas == [0.5] * 5
    assert [(p.url, p.alimentos) for p in paginas] == [
        (
            "https://receitas.exemplo.test/receita/chuchu-com-abobrinha",
            ("chuchu", "abobrinha"),
        ),
        ("https://outro.test/r/abobrinha-recheada", ("abobrinha",)),
        ("https://receitas.exemplo.test/receita/sopa-de-legumes", ()),
        ("https://receitas.exemplo.test/receita/chuchu-refogado", ("chuchu",)),
    ]
    escolhidas = escolher_candidatas(paginas, ["chuchu", "abobrinha"], maximo=3)
    assert [p.url.rsplit("/", 1)[1] for p in escolhidas] == [
        "chuchu-com-abobrinha",
        "abobrinha-recheada",
        "chuchu-refogado",
    ]


def test_carregador_traz_todas_as_receitas_com_a_fonte(tmp_path):
    declarada = receita_dos_dados_estruturados([_receita()], URL, "CC BY 4.0")
    sem_licenca = receita_dos_dados_estruturados(
        [_receita(name="Outra")], URL + "/2", None
    )
    for receita in (declarada, sem_licenca):
        (tmp_path / receita.arquivo).write_text(json.dumps(receita.para_dict()))

    receitas = carregar_receitas_da_web(tmp_path)

    assert {r.titulo: r.fonte.licenca for r in receitas} == {
        "Chuchu refogado": "CC BY 4.0",
        "Outra": LICENCA_NAO_DECLARADA,
    }
    assert all(r.esta_completa and r.fonte.url for r in receitas)
    assert carregar_receitas_da_web(tmp_path / "nao-existe") == []


def test_hash_da_base_muda_com_o_conteudo_e_nao_com_a_ordem(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text("1")
    b.write_text("2")
    primeiro = hash_da_base([a, b])
    assert hash_da_base([b, a]) == primeiro
    b.write_text("3")
    assert hash_da_base([a, b]) != primeiro
