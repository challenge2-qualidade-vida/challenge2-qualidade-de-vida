"""Revisão da leitura da nota pela API (spec 93): POST /api/v1/documentos/{id}/revisao."""

from dataclasses import asdict
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from economia.api import documentos
from economia.api.app import app
from economia.api.documentos import obter_receitas, obter_repositorio_documentos
from economia.compartilhado.eventos import ExtracaoRevisada
from economia.compartilhado.infraestrutura.publicador_eventos_memoria import (
    PublicadorDeEventosEmMemoria,
)
from economia.financas.infraestrutura.assinante_extracao_revisada import (
    criar_assinante_de_gastos,
)
from economia.leitura_documentos.aplicacao.ler_nota_fiscal import nota_para_dict
from economia.leitura_documentos.dominio.nota_fiscal import (
    CategoriaDoEstabelecimento,
    ItemDaNota,
    MotivoDeRevisao,
    NotaLida,
    SituacaoDoItem,
)
from tests.api.test_documentos import RepositorioFake

PESSOA = "3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"


class Receitas:
    def __init__(self) -> None:
        self.perguntas = []

    def responder(self, pergunta):
        self.perguntas.append(pergunta)
        return "Brigadeiro de chocolate [1]"


class Gastos:
    def __init__(self) -> None:
        self.registros = []

    def registrar(self, gasto):
        for indice, existente in enumerate(self.registros):
            if existente.documento_id == gasto.documento_id:
                if existente == gasto:
                    return False
                self.registros[indice] = gasto
                return True
        self.registros.append(gasto)
        return True


def _estado(status="revisao_pendente", com_nota=True):
    nota = NotaLida(
        itens=[
            ItemDaNota("OZEMPIC 025MG", valor_total_centavos=76639),
            ItemDaNota("CHOC PRESTIGIO 33G", valor_total_centavos=239, alimento=True),
        ],
        total_centavos=76878,
        categoria=CategoriaDoEstabelecimento.FARMACIA,
        motivos=[MotivoDeRevisao.SOMA_NAO_FECHA],
    )
    nota.itens[1].situacao = SituacaoDoItem.A_CONFIRMAR
    return {
        "documento_id": "d1",
        "tipo": "imagem",
        "pergunta": "Quero uma receita",
        "status": status,
        "resposta": "nota de farmácia... confirma?",
        "itens": [],
        "mensagem_erro": None,
        "identificador": PESSOA,
        "nota": nota_para_dict(nota) if com_nota else None,
    }


@pytest.fixture
def api(monkeypatch):
    repositorio, receitas, gastos = RepositorioFake(), Receitas(), Gastos()

    publicador = PublicadorDeEventosEmMemoria()
    publicador.assinar(criar_assinante_de_gastos(gastos))

    monkeypatch.setattr(
        documentos,
        "_publicador_de_eventos",
        lambda: publicador,
    )

    monkeypatch.setattr(
        documentos,
        "obter_configuracao",
        lambda: SimpleNamespace(
            limiar_confianca_leitura=0.9,
            limiar_confianca_pagina=0.75,
        ),
    )

    app.dependency_overrides[obter_repositorio_documentos] = lambda: repositorio
    app.dependency_overrides[obter_receitas] = lambda: receitas

    with TestClient(app) as cliente:
        yield cliente, repositorio, receitas, gastos

    app.dependency_overrides.clear()


def test_confirmar_alimento_de_farmacia_libera_receita_e_registra_gasto(api):
    cliente, repositorio, receitas, gastos = api
    repositorio.estado = _estado()

    resposta = cliente.post(
        "/api/v1/documentos/d1/revisao",
        json={"itens": [{"indice": 1, "acao": "confirmar"}]},
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["status"] == "concluido"
    assert corpo["tipo_de_resposta"] == "receita"
    assert receitas.perguntas == ["Que receita posso fazer com chocolate?"]
    assert corpo["resposta"] == "Brigadeiro de chocolate [1]"
    assert len(gastos.registros) == 1

    gasto = gastos.registros[0]
    assert gasto.documento_id == "d1"
    assert gasto.categoria.value == "farmacia"
    assert gasto.valor.centavos == 76878
    assert repositorio.estado["status"] == "concluido"


def test_revisao_de_documento_ja_concluido_sem_evento_pendente_aplica_revisao(api):
    cliente, repositorio, _, gastos = api
    repositorio.estado = _estado(status="concluido")

    resposta = cliente.post(
        "/api/v1/documentos/d1/revisao",
        json={"itens": [{"indice": 1, "acao": "confirmar"}]},
    )

    # documento concluído sem evento pendente aceita a revisão: antes, esse caso
    # devolvia 409 antes mesmo de aplicar a revisão
    assert resposta.status_code == 200
    assert resposta.json()["status"] == "concluido"
    assert len(gastos.registros) == 1
    assert gastos.registros[0].valor.centavos == 76878
    assert repositorio.estado["evento_publicado"] is True


def test_segunda_revisao_atualiza_gasto_sem_duplicar(api):
    cliente, repositorio, _, gastos = api
    repositorio.estado = _estado()

    primeira = cliente.post(
        "/api/v1/documentos/d1/revisao",
        json={"itens": [{"indice": 1, "acao": "confirmar"}]},
    )
    assert primeira.status_code == 200
    assert len(gastos.registros) == 1
    assert gastos.registros[0].valor.centavos == 76878
    assert repositorio.estado["evento_publicado"] is True

    # Segunda revisão: corrige o valor do primeiro item (76639 -> 70000).
    # O total recalculado é 70000 + 239 = 70239. O item alimento precisa ser
    # confirmado de novo, senão o fluxo volta a pedir a confirmação dos
    # alimentos e não gera o evento com o total corrigido.
    segunda = cliente.post(
        "/api/v1/documentos/d1/revisao",
        json={
            "itens": [
                {
                    "indice": 0,
                    "acao": "corrigir",
                    "valor_total_centavos": 70000,
                },
                {"indice": 1, "acao": "confirmar"},
            ]
        },
    )
    assert segunda.status_code == 200
    assert segunda.json()["status"] == "concluido"
    assert len(gastos.registros) == 1
    assert gastos.registros[0].valor.centavos == 70239
    assert repositorio.estado["evento_publicado"] is True


def test_revisao_de_documento_ja_concluido_com_evento_pendente_repete_publicacao(api):
    cliente, repositorio, _, gastos = api
    repositorio.estado = _estado(status="concluido")
    repositorio.estado["evento_pendente"] = asdict(
        ExtracaoRevisada(
            documento_id="d1",
            identificador=PESSOA,
            categoria="farmacia",
            mes="2026-12",
            mes_presumido=False,
            total_centavos=76878,
            revisada_pela_pessoa=True,
            alimentos=("chocolate",),
        )
    )
    repositorio.estado["evento_publicado"] = False

    resposta = cliente.post(
        "/api/v1/documentos/d1/revisao",
        json={"itens": [{"indice": 1, "acao": "confirmar"}]},
    )

    # com evento pendente, a rota repete só a publicação (não reaplica a revisão)
    assert resposta.status_code == 200
    assert len(gastos.registros) == 1
    assert gastos.registros[0].valor.centavos == 76878
    assert repositorio.estado["evento_publicado"] is True
    assert repositorio.estado["evento_pendente"] is None


def test_revisao_de_documento_inexistente_ou_sem_nota(api):
    cliente, repositorio, _, _ = api
    acao = {"itens": [{"indice": 0, "acao": "confirmar"}]}

    assert (
        cliente.post(
            "/api/v1/documentos/d1/revisao",
            json=acao,
        ).status_code
        == 404
    )

    repositorio.estado = _estado(status="processando")
    assert (
        cliente.post(
            "/api/v1/documentos/d1/revisao",
            json=acao,
        ).status_code
        == 409
    )

    repositorio.estado = _estado(com_nota=False)
    assert (
        cliente.post(
            "/api/v1/documentos/d1/revisao",
            json=acao,
        ).status_code
        == 409
    )


def test_revisao_com_item_inexistente(api):
    cliente, repositorio, _, _ = api
    repositorio.estado = _estado()

    resposta = cliente.post(
        "/api/v1/documentos/d1/revisao",
        json={"itens": [{"indice": 9, "acao": "confirmar"}]},
    )

    assert resposta.status_code == 400


def test_identificador_anonimo_so_aceita_uuid_v4():
    assert documentos._identificador(PESSOA) == PESSOA
    assert documentos._identificador("qualquer coisa") is None
    assert documentos._identificador(None) is None


def test_receitas_da_api_sinaliza_quando_nao_encontra(monkeypatch):
    sem = SimpleNamespace(
        responder=lambda p: SimpleNamespace(encontrou=False, trechos=())
    )
    assert documentos.ReceitasDaApi(sem).responder("x") is None

    com = SimpleNamespace(
        responder=lambda p: SimpleNamespace(encontrou=True, texto="Receita", trechos=())
    )
    assert documentos.ReceitasDaApi(com).responder("x") == "Receita"

    monkeypatch.setattr(
        "economia.receitas.aplicacao.responder_pergunta.formatar_fonte",
        lambda t: "Fonte",
    )

    fontes = SimpleNamespace(
        responder=lambda p: SimpleNamespace(
            encontrou=True,
            texto="Receita",
            trechos=("t",),
        )
    )

    assert (
        documentos.ReceitasDaApi(fontes).responder("x") == "Receita\n\nFontes:\n- Fonte"
    )
