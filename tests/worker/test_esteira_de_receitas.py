"""Etapas do worker-retreino que os cenários não cobrem (spec 179)."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from economia.worker import esteira_de_receitas as etapas
from tests.bdd.test_dag_extracao_receitas import (
    PAGINA_COM_RECEITA,
    DvcFalso,
    GitHubFalso,
    QdrantFalso,
)


@pytest.fixture
def falsos(monkeypatch, tmp_path):
    qdrant, github = QdrantFalso(), GitHubFalso()
    dvc = DvcFalso(tmp_path / "receitas-web")
    monkeypatch.setattr(etapas, "_cliente_qdrant", lambda: qdrant)
    monkeypatch.setattr(etapas, "_revisao", lambda: github)
    monkeypatch.setattr(etapas, "_versionamento", lambda: dvc)
    return SimpleNamespace(qdrant=qdrant, github=github, dvc=dvc)


def test_buscar_e_extrair_com_a_lista_fixa(monkeypatch, falsos):
    from economia.receitas.infraestrutura import paginas_da_web

    busca = etapas.etapa_buscar({"lacunas": [{"alimentos": ["quiabo"]}]})
    assert 0 < len(busca["candidatas"]) <= 3

    monkeypatch.setattr(paginas_da_web, "baixar_html", lambda url: PAGINA_COM_RECEITA)
    extracao = etapas.etapa_extrair(busca["candidatas"][:1])
    assert [r["titulo"] for r in extracao["receitas"]] == ["Abobrinha refogada"]


def test_verificar_base_pede_indexar_so_com_base_nova(monkeypatch, falsos):
    monkeypatch.setattr(
        etapas, "colecao_da_base", lambda: {"hash": "h", "colecao": "base_e5_h"}
    )
    assert etapas.etapa_verificar_base()["indexar"] is True
    falsos.qdrant.colecoes.add("base_e5_h")
    assert etapas.etapa_verificar_base()["indexar"] is False


def test_colecao_da_base_sem_arquivos_explica(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError, match="/app/data"):
        etapas.colecao_da_base()
    receitas = tmp_path / "data/base-conhecimento/receitas-web"
    receitas.mkdir(parents=True)
    (receitas / "a.json").write_text("{}")
    assert etapas.colecao_da_base()["colecao"].startswith("base_conhecimento_e5_")


def test_reindexacao_que_quebra_apaga_a_colecao_pela_metade(monkeypatch, falsos):
    from economia.receitas import cli
    from economia.receitas.aplicacao import indexar_base

    monkeypatch.setattr(
        etapas, "colecao_da_base", lambda: {"hash": "h", "colecao": "base_e5_h"}
    )
    monkeypatch.setattr(cli, "carregar_trechos", lambda *a, **k: ([], 0))
    monkeypatch.setattr(cli, "criar_gerador", lambda c: None)
    monkeypatch.setattr(cli, "criar_repositorio", lambda c: None)

    def quebrar(*args, **kwargs):
        falsos.qdrant.colecoes.add("base_e5_h")
        raise MemoryError

    monkeypatch.setattr(indexar_base, "indexar", quebrar)
    with pytest.raises(MemoryError):
        etapas.etapa_reindexar()
    assert falsos.qdrant.colecoes == set()


def test_avaliar_roda_a_avaliacao_e_a_aprovacao_com_a_colecao_nova(monkeypatch):
    chamadas = []

    def rodar(comando, **opcoes):
        chamadas.append((comando, opcoes.get("env", {}).get("COLECAO_DE_RECEITAS")))
        return SimpleNamespace(returncode=0, stdout="| aprovado |")

    monkeypatch.setattr(etapas.subprocess, "run", rodar)
    aprovado, relatorio = etapas._avaliar("base_e5_h")

    assert (aprovado, relatorio) == (True, "| aprovado |")
    avaliar, aprovar = chamadas
    assert avaliar[0][:4] == [
        sys.executable,
        "-m",
        "economia.receitas.cli",
        "avaliar-respostas",
    ]
    assert avaliar[1] == "base_e5_h"
    assert "economia.compartilhado.aprovacao_da_avaliacao" in aprovar[0]


def test_conferir_canario_sem_canario_nao_faz_nada(falsos):
    assert etapas.etapa_conferir_canario()["acao"] == "nada"


def test_sinais_do_langfuse_separam_as_variantes_pela_tag(monkeypatch):
    from economia.compartilhado.infraestrutura import observabilidade_langfuse

    def pagina(itens):
        return SimpleNamespace(data=itens, meta=SimpleNamespace(cursor=None))

    class Cliente:
        class api:
            class observations:
                @staticmethod
                def get_many(**filtros):
                    assert filtros["environment"] == "producao"
                    return pagina(
                        [
                            SimpleNamespace(trace_id="t1", tags=["variante:canario"]),
                            SimpleNamespace(trace_id="t2", tags=["miau-ricio"]),
                        ]
                    )

            class scores:
                @staticmethod
                def get_many(name, **filtros):
                    valor = 1.0 if name == "encontrou" else 0.9
                    return pagina(
                        [SimpleNamespace(subject={"trace_id": "t1"}, value=valor)]
                    )

    monkeypatch.setattr(observabilidade_langfuse, "criar_cliente", lambda c: Cliente())
    sinais = etapas._sinais_no_langfuse(7)
    assert (sinais["canario"].perguntas, sinais["canario"].encontrou) == (1, 1.0)
    assert (sinais["producao"].perguntas, sinais["producao"].encontrou) == (1, None)


def test_promover_colecao_troca_a_producao_e_tira_o_canario(falsos, capsys):
    from economia.compartilhado.configuracao import obter_configuracao
    from economia.receitas.cli import criar_parser

    configuracao = obter_configuracao()
    falsos.qdrant.colecoes |= {"nova", "velha"}
    falsos.qdrant.aliases = {
        configuracao.alias_da_producao: "velha",
        configuracao.alias_do_canario: "nova",
    }
    args = criar_parser().parse_args(["promover-colecao", "nova"])
    args.funcao(args)

    assert falsos.qdrant.aliases == {configuracao.alias_da_producao: "nova"}
    assert "velha → nova" in capsys.readouterr().out
    # sem manifesto (coleção de antes da esteira), não há ponteiro para levar ao Git
    assert falsos.github.prs == []
    with pytest.raises(RuntimeError, match="não existe"):
        etapas.promover_colecao("inexistente")


def test_esteira_no_worker_espera_o_job_e_repassa_a_falha():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dags"))
    import esteira_no_worker

    class Job:
        def __init__(self, estados, resultado=None, erro=""):
            self.id = "job-1"
            self._estados = estados
            self._resultado = resultado
            self._erro = erro

        def get_status(self, refresh=True):
            return self._estados.pop(0)

        def return_value(self):
            return self._resultado

        def latest_result(self):
            return SimpleNamespace(exc_string=self._erro)

    class Fila:
        def __init__(self, job):
            self.job = job
            self.pedidos = []

        def enqueue(self, funcao, *argumentos, **opcoes):
            self.pedidos.append((funcao, argumentos))
            return self.job

    fila = Fila(Job(["queued", "started", "finished"], {"ok": True}))
    assert esteira_no_worker.no_worker(
        "etapa_buscar", {"a": 1}, intervalo_s=0, fila=fila
    ) == {"ok": True}
    assert fila.pedidos == [
        ("economia.worker.esteira_de_receitas.etapa_buscar", ({"a": 1},))
    ]
    with pytest.raises(RuntimeError, match="Traceback do worker"):
        esteira_no_worker.no_worker(
            "etapa_x",
            intervalo_s=0,
            fila=Fila(Job(["failed"], erro="Traceback do worker")),
        )
    with pytest.raises(ValueError, match="RN30"):
        esteira_no_worker.validar_pedido(
            {"lacunas": [{"alimentos": ["a"], "session_id": "x"}]}
        )
    with pytest.raises(ValueError, match="Modo desconhecido"):
        esteira_no_worker.validar_pedido({"modo": "apagar"})
