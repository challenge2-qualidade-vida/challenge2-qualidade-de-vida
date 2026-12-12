"""Busca de receitas na web depois do 👎 (RN26, spec 186)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from economia.api.app import app
from economia.api.buscas_de_receitas import (
    AVISO_DA_WEB,
    abrir_busca,
    obter_buscar_receitas,
    receita_da_busca,
)
from economia.api.consentimento import obter_gerir_consentimento
from economia.receitas.aplicacao.busca_de_receitas import (
    BuscarReceitas,
    receita_em_texto,
)
from economia.receitas.dominio.busca_de_receitas import (
    BuscaDeReceitas,
    SituacaoDaBusca,
)
from economia.receitas.dominio.nutricao import InformacaoNutricional
from economia.receitas.dominio.receita_da_web import PaginaCandidata

AGORA = datetime(2026, 12, 11, 19, 0, tzinfo=UTC)
PESSOA_A = "6f1c2d3e-4b5a-4c6d-8e7f-9a0b1c2d3e4f"
PESSOA_B = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
RECEITA = {
    "documento_id": "web:vitat:salada-de-melao",
    "titulo": "Salada de melão",
    "ingredientes": ["1 melão", "hortelã"],
    "modo_de_preparo": ["Corte o melão.", "Junte a hortelã."],
    "fonte": {
        "titulo": "Salada de melão",
        "instituicao": "Vitat",
        "url": "https://vitat.com.br/salada-de-melao/",
        "licenca": "a conferir",
        "autor": None,
    },
}
PAGINA = """<html><head><script type="application/ld+json">{"@type": "Recipe",
 "name": "Salada de melão", "recipeIngredient": ["1 melão", "hortelã"],
 "recipeInstructions": ["Corte o melão.", "Junte a hortelã."]}</script></head></html>"""


def _taco(*descricoes):
    return [
        InformacaoNutricional(numero=n, descricao=d, grupo="Frutas", valores={})
        for n, d in enumerate(descricoes, start=1)
    ]


class Catalogo:
    def alimentos(self):
        return _taco("Melão, cru", "Banana, prata, crua", "Manga, Tommy Atkins, crua")


class Repositorio:
    def __init__(self):
        self.buscas: dict[str, BuscaDeReceitas] = {}

    def criar(self, busca):
        self.buscas[busca.id] = busca

    def obter(self, busca_id):
        return self.buscas.get(busca_id)

    def gravar_resultado(self, busca):
        self.buscas[busca.id] = busca

    def listar(self, pessoa, desde):
        return sorted(
            (
                b
                for b in self.buscas.values()
                if b.pessoa == pessoa and b.criada_em >= desde
            ),
            key=lambda b: b.criada_em,
            reverse=True,
        )

    def marcar_vista(self, busca_id, pessoa):
        busca = self.buscas.get(busca_id)
        if busca is None or busca.pessoa != pessoa:
            return False
        from dataclasses import replace

        self.buscas[busca_id] = replace(busca, vista=True)
        return True


class Fila:
    def __init__(self):
        self.ids = []

    def enfileirar(self, busca_id):
        self.ids.append(busca_id)


class Buscador:
    def __init__(self, paginas=()):
        self.paginas = list(paginas)
        self.pedidos = []

    def buscar(self, alimentos):
        self.pedidos.append(list(alimentos))
        return self.paginas


class Leitor:
    def ler(self, url):
        from economia.receitas.infraestrutura.paginas_da_web import dados_estruturados

        return dados_estruturados(PAGINA)


def _caso(fila=None, agora=AGORA):
    return BuscarReceitas(Repositorio(), Catalogo(), fila, relogio=lambda: agora)


# --- domínio ---------------------------------------------------------------------------


def test_busca_sem_alimento_nao_existe():
    with pytest.raises(ValueError):
        BuscaDeReceitas(id="b", pessoa=PESSOA_A, alimentos=(), criada_em=AGORA)


def test_concluir_guarda_ate_3_receitas_e_sem_receitas_fica_sem_resultado():
    busca = BuscaDeReceitas(
        id="b", pessoa=PESSOA_A, alimentos=("melão",), criada_em=AGORA
    )
    assert busca.concluir((RECEITA,) * 5, AGORA).receitas == (RECEITA,) * 3
    assert busca.concluir((), AGORA).situacao is SituacaoDaBusca.SEM_RESULTADO


def test_busca_parada_ha_mais_de_30_minutos_aparece_sem_resultado():
    busca = BuscaDeReceitas(
        id="b", pessoa=PESSOA_A, alimentos=("melão",), criada_em=AGORA
    )
    assert busca.situacao_em(AGORA + timedelta(minutes=10)) is SituacaoDaBusca.BUSCANDO
    assert (
        busca.situacao_em(AGORA + timedelta(minutes=31))
        is SituacaoDaBusca.SEM_RESULTADO
    )
    assert not busca.vale_em(AGORA + timedelta(days=4))


# --- caso de uso -----------------------------------------------------------------------


def test_abrir_com_os_alimentos_da_pergunta_e_por_na_fila():
    fila = Fila()
    caso = _caso(fila)
    busca = caso.abrir(PESSOA_A, "receita com banana melao e manga")
    assert busca.alimentos == ("banana", "manga", "melão")
    assert busca.situacao is SituacaoDaBusca.BUSCANDO
    assert fila.ids == [busca.id]


def test_sem_alimentos_nao_abre_busca():
    fila = Fila()
    assert _caso(fila).abrir(PESSOA_A, "como guardar folhas na geladeira") is None
    assert fila.ids == []


def test_executar_busca_so_com_os_alimentos_e_conclui_com_a_receita():
    caso = _caso()
    busca = caso.abrir(PESSOA_A, "receita com melão", "queria uma salada")
    buscador = Buscador(
        [
            PaginaCandidata(
                url="https://vitat.com.br/x/",
                alimentos=("melão",),
                titulo="Salada de melão",
            )
        ]
    )
    concluida = caso.executar(busca.id, buscador, Leitor())
    assert buscador.pedidos == [["melão"]]  # RN30: só os nomes dos alimentos
    assert concluida.situacao is SituacaoDaBusca.CONCLUIDA
    assert concluida.receitas[0]["titulo"] == "Salada de melão"


def test_executar_sem_paginas_fica_sem_resultado():
    caso = _caso()
    busca = caso.abrir(PESSOA_A, "receita com melão")
    concluida = caso.executar(busca.id, Buscador(), Leitor())
    assert concluida.situacao is SituacaoDaBusca.SEM_RESULTADO


def test_falha_na_busca_termina_sem_resultado():
    class Quebrado:
        def buscar(self, alimentos):
            raise ConnectionError("fora do ar")

    caso = _caso()
    busca = caso.abrir(PESSOA_A, "receita com melão")
    assert caso.executar(busca.id, Quebrado(), Leitor()).situacao is (
        SituacaoDaBusca.SEM_RESULTADO
    )


def test_executar_busca_inexistente():
    assert _caso().executar("nao-existe", Buscador(), Leitor()) is None


def test_listar_so_as_buscas_da_pessoa():
    caso = _caso()
    minha = caso.abrir(PESSOA_A, "receita com melão")
    caso.abrir(PESSOA_B, "receita com banana")
    assert [b.id for b in caso.listar(PESSOA_A)] == [minha.id]
    assert caso.marcar_vista(minha.id, PESSOA_B) is False
    assert caso.marcar_vista(minha.id, PESSOA_A) is True


def test_receita_da_web_vira_texto_com_secoes_e_fonte():
    assert receita_em_texto(RECEITA) == (
        "Ingredientes:\n- 1 melão\n- hortelã\n\n"
        "Modo de preparo:\n1. Corte o melão.\n2. Junte a hortelã."
    )
    saida = receita_da_busca(RECEITA)
    assert (
        saida.fonte == "Salada de melão. Vitat. https://vitat.com.br/salada-de-melao/"
    )
    assert saida.licenca == "a conferir"
    assert saida.comparada is False


def test_abrir_busca_tolera_falha_e_ausencia():
    class Quebrado:
        def abrir(self, *args):
            raise RuntimeError("banco fora do ar")

    assert abrir_busca(Quebrado(), PESSOA_A, "melão", None) is None
    assert abrir_busca(None, PESSOA_A, "melão", None) is None


# --- rotas -----------------------------------------------------------------------------


@pytest.fixture
def cliente():
    from economia.conversa.aplicacao.consentimento import GerirConsentimento
    from tests.bdd.test_feedback_e_llmops import ConsentimentosEmMemoria

    caso = BuscarReceitas(
        Repositorio(), Catalogo(), Fila(), relogio=lambda: datetime.now(UTC)
    )
    app.dependency_overrides[obter_buscar_receitas] = lambda: caso
    app.dependency_overrides[obter_gerir_consentimento] = lambda: GerirConsentimento(
        ConsentimentosEmMemoria()
    )
    yield TestClient(app), caso
    app.dependency_overrides.clear()


def test_rotas_listam_e_marcam_as_buscas_da_pessoa(cliente):
    http, caso = cliente
    busca = caso.abrir(PESSOA_A, "receita com melão")
    caso.executar(
        busca.id,
        Buscador(
            [
                PaginaCandidata(
                    url="https://vitat.com.br/x/",
                    alimentos=("melão",),
                    titulo="Salada de melão",
                )
            ]
        ),
        Leitor(),
    )
    caso.abrir(PESSOA_B, "receita com banana")

    resposta = http.get(
        "/api/v1/buscas-de-receitas", headers={"X-Identificador-Anonimo": PESSOA_A}
    )
    assert resposta.status_code == 200
    [dados] = resposta.json()
    assert dados["situacao"] == "concluida"
    assert dados["alimentos"] == ["melão"]
    assert dados["receitas"][0]["titulo"] == "Salada de melão"
    assert dados["aviso"] == AVISO_DA_WEB

    vista = http.post(
        f"/api/v1/buscas-de-receitas/{busca.id}/vista",
        headers={"X-Identificador-Anonimo": PESSOA_B},
    )
    assert vista.status_code == 404
    vista = http.post(
        f"/api/v1/buscas-de-receitas/{busca.id}/vista",
        headers={"X-Identificador-Anonimo": PESSOA_A},
    )
    assert vista.status_code == 204


def test_rotas_pedem_o_identificador(cliente):
    http, _ = cliente
    assert http.get("/api/v1/buscas-de-receitas").status_code == 422


# --- job do worker ---------------------------------------------------------------------


def test_job_do_worker_roda_a_busca_e_devolve_o_resumo(monkeypatch):
    from economia.worker import busca_de_receitas as job

    caso = _caso()
    busca = caso.abrir(PESSOA_A, "receita com melão")
    monkeypatch.setattr(job, "_caso", lambda: caso)
    monkeypatch.setattr(
        "economia.receitas.infraestrutura.paginas_da_web.BuscaNosSites",
        lambda: Buscador(),
    )
    assert job.buscar_receitas_para_a_pessoa(busca.id) == {
        "busca": busca.id,
        "situacao": "sem_resultado",
        "receitas": 0,
    }
    assert job.buscar_receitas_para_a_pessoa("nao-existe") == {
        "busca": "nao-existe",
        "situacao": "inexistente",
    }
