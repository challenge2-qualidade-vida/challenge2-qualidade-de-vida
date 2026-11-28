
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from economia.leitura_documentos.aplicacao.casos_de_uso_documentos import (
    EncaminharDocumento,
    FalhaAoEnfileirarDocumento,
    FalhaAoRegistrarDocumento,
)


class RepositorioFake:
    def __init__(self, falhar_atualizacao=False):
        self.estados = {}
        self.atualizacoes = []
        self.falhar_atualizacao = falhar_atualizacao

    def salvar(self, estado, ttl_segundos=None):
        self.estados[estado["documento_id"]] = estado.copy()

    def obter(self, documento_id):
        return self.estados.get(documento_id)

    def atualizar(self, documento_id, atualizacoes, ttl_segundos=None):
        if self.falhar_atualizacao:
            raise RuntimeError("Falha simulada na atualização")

        self.atualizacoes.append((documento_id, atualizacoes))
        self.estados[documento_id].update(atualizacoes)

    def excluir(self, documento_id):
        self.estados.pop(documento_id, None)


class FilaFake:
    def __init__(self, falhar=False, ao_enfileirar=None):
        self.falhar = falhar
        self.arquivos = []
        self.ao_enfileirar = ao_enfileirar

    def enfileirar(self, arquivo):
        if self.falhar:
            raise RuntimeError("Falha simulada na fila")

        self.arquivos.append(arquivo)

        if self.ao_enfileirar:
            self.ao_enfileirar()

        return "tarefa-123"


def criar_arquivo(caminho):
    return {
        "documento_id": "doc-123",
        "pergunta": "Quais são os produtos?",
        "caminho_arquivo": caminho,
        "tipo": "pdf",
    }


def test_encaminha_documento_com_sucesso():
    with TemporaryDirectory() as diretorio:
        caminho = Path(diretorio) / "nota.pdf"
        caminho.write_bytes(b"%PDF-1.4")

        repositorio = RepositorioFake()
        fila = FilaFake()

        caso_de_uso = EncaminharDocumento(
            repositorio=repositorio,
            fila=fila,
        )

        resultado = caso_de_uso.executar(criar_arquivo(caminho))

        assert resultado == "tarefa-123"
        assert repositorio.obter("doc-123")["status"] == "encaminhado"
        assert repositorio.obter("doc-123")["resposta"] is None
        assert repositorio.obter("doc-123")["itens"] is None
        assert len(fila.arquivos) == 1
        assert caminho.exists()


def test_falha_na_fila_remove_estado_e_arquivo_temporario():
    with TemporaryDirectory() as diretorio:
        caminho = Path(diretorio) / "nota.pdf"
        caminho.write_bytes(b"%PDF-1.4")

        repositorio = RepositorioFake()
        fila = FilaFake(falhar=True)

        caso_de_uso = EncaminharDocumento(
            repositorio=repositorio,
            fila=fila,
        )

        with pytest.raises(FalhaAoEnfileirarDocumento):
            caso_de_uso.executar(criar_arquivo(caminho))

        assert repositorio.obter("doc-123") is None
        assert not caminho.exists()


def test_falha_ao_preparar_estado_nao_enfileira_documento():
    with TemporaryDirectory() as diretorio:
        caminho = Path(diretorio) / "nota.pdf"
        caminho.write_bytes(b"%PDF-1.4")

        repositorio = RepositorioFake(falhar_atualizacao=True)
        fila = FilaFake()

        caso_de_uso = EncaminharDocumento(
            repositorio=repositorio,
            fila=fila,
        )

        with pytest.raises(FalhaAoRegistrarDocumento):
            caso_de_uso.executar(criar_arquivo(caminho))

        assert fila.arquivos == []
        assert repositorio.obter("doc-123") is None
        assert not caminho.exists()


def test_nao_sobrescreve_status_atualizado_pelo_worker():
    with TemporaryDirectory() as diretorio:
        caminho = Path(diretorio) / "nota.pdf"
        caminho.write_bytes(b"%PDF-1.4")

        repositorio = RepositorioFake()

        def simular_inicio_worker():
            repositorio.atualizar(
                "doc-123",
                {"status": "processando"},
            )

        fila = FilaFake(ao_enfileirar=simular_inicio_worker)

        caso_de_uso = EncaminharDocumento(
            repositorio=repositorio,
            fila=fila,
        )

        caso_de_uso.executar(criar_arquivo(caminho))

        assert repositorio.obter("doc-123")["status"] == "processando"
        assert caminho.exists()
