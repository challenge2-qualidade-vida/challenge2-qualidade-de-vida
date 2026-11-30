"""Testes HTTP para recebimento e consulta de documentos (#92)."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.datastructures import UploadFile

from economia.api.app import app
from economia.api.documentos import (
    _salvar_temporario,
    obter_caso_encaminhar_documento,
    obter_repositorio_documentos,
)


class CasoDeUsoFake:
    """Simula o encaminhamento de documentos para a fila."""

    def __init__(self) -> None:
        self.arquivos: list[dict[str, object]] = []

    def executar(self, arquivo: dict[str, object]) -> str:
        self.arquivos.append(arquivo)
        return "tarefa-123"


class RepositorioFake:
    """Simula a consulta do estado de documentos."""

    def __init__(self) -> None:
        self.estado: dict[str, object] | None = None

    def obter(self, documento_id: str) -> dict[str, object] | None:
        return self.estado

    def salvar(
        self, estado: dict[str, object], ttl_segundos: int | None = None
    ) -> None:
        self.estado = estado

    def atualizar(
        self,
        documento_id: str,
        atualizacoes: dict[str, object],
        ttl_segundos: int | None = None,
    ) -> None:
        if self.estado is not None:
            self.estado.update(atualizacoes)

    def excluir(self, documento_id: str) -> None:
        self.estado = None


@pytest.fixture
def ambiente_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Prepara a API com dependências falsas e diretório temporário isolado."""

    caso = CasoDeUsoFake()
    repositorio = RepositorioFake()

    configuracao = SimpleNamespace(
        documentos_tamanho_maximo_bytes=10 * 1024 * 1024,
        documentos_diretorio_temporario=tmp_path,
    )

    monkeypatch.setattr(
        "economia.api.documentos.obter_configuracao",
        lambda: configuracao,
    )

    app.dependency_overrides[obter_caso_encaminhar_documento] = lambda: caso
    app.dependency_overrides[obter_repositorio_documentos] = lambda: repositorio

    with TestClient(app) as cliente:
        yield cliente, caso, repositorio, tmp_path

    app.dependency_overrides.clear()


def pdf_valido() -> bytes:
    """Retorna um PDF mínimo compatível com a validação da API."""

    return b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"


def test_envia_pdf_valido_e_encaminha_para_fila(ambiente_api) -> None:
    cliente, caso, _, diretorio = ambiente_api

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "Quais produtos aparecem na nota?"},
        files={
            "arquivo": (
                "nota.pdf",
                pdf_valido(),
                "application/pdf",
            )
        },
    )

    assert resposta.status_code == 202

    dados = resposta.json()
    assert dados["documento_id"]
    assert dados["tarefa_id"] == "tarefa-123"
    assert dados["tipo"] == "pdf"
    assert dados["status"] == "encaminhado"
    assert dados["resposta"] is None
    assert dados["itens"] is None

    assert len(caso.arquivos) == 1
    arquivo_encaminhado = caso.arquivos[0]
    caminho = arquivo_encaminhado["caminho_arquivo"]

    assert arquivo_encaminhado["pergunta"] == ("Quais produtos aparecem na nota?")
    assert arquivo_encaminhado["tipo"] == "pdf"
    assert isinstance(caminho, Path)
    assert caminho.is_file()
    assert caminho.parent == diretorio


def test_envia_jpeg_valido(ambiente_api) -> None:
    cliente, caso, _, _ = ambiente_api

    conteudo = b"\xff\xd8\xff\xe0" + b"conteudo de imagem" + b"\xff\xd9"

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "O que aparece na imagem?"},
        files={
            "arquivo": (
                "nota.jpg",
                conteudo,
                "image/jpeg",
            )
        },
    )

    assert resposta.status_code == 202
    assert resposta.json()["tipo"] == "imagem"
    assert caso.arquivos[0]["tipo"] == "imagem"


def test_rejeita_pergunta_vazia(ambiente_api) -> None:
    cliente, _, _, _ = ambiente_api

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "   "},
        files={
            "arquivo": (
                "nota.pdf",
                pdf_valido(),
                "application/pdf",
            )
        },
    )

    assert resposta.status_code == 400


def test_rejeita_envio_sem_arquivo(ambiente_api) -> None:
    cliente, _, _, _ = ambiente_api

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "Leia este documento"},
    )

    assert resposta.status_code == 400


def test_rejeita_extensao_nao_suportada(ambiente_api) -> None:
    cliente, _, _, _ = ambiente_api

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "Leia este documento"},
        files={
            "arquivo": (
                "documento.docx",
                b"conteudo",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )

    assert resposta.status_code == 415


def test_rejeita_mime_incompativel_com_extensao(ambiente_api) -> None:
    cliente, _, _, _ = ambiente_api

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "Leia este documento"},
        files={
            "arquivo": (
                "nota.pdf",
                pdf_valido(),
                "image/jpeg",
            )
        },
    )

    assert resposta.status_code == 415


def test_rejeita_conteudo_corrompido(ambiente_api) -> None:
    cliente, _, _, _ = ambiente_api

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "Leia este documento"},
        files={
            "arquivo": (
                "nota.pdf",
                b"isto nao e um PDF",
                "application/pdf",
            )
        },
    )

    assert resposta.status_code == 422


def test_rejeita_arquivo_vazio(ambiente_api) -> None:
    cliente, _, _, _ = ambiente_api

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "Leia este documento"},
        files={
            "arquivo": (
                "nota.pdf",
                b"",
                "application/pdf",
            )
        },
    )

    assert resposta.status_code == 422


def test_rejeita_arquivo_acima_do_limite(ambiente_api) -> None:
    cliente, _, _, _ = ambiente_api

    conteudo = b"%PDF-1.4\n" + (b"x" * (10 * 1024 * 1024))

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "Leia este documento"},
        files={
            "arquivo": (
                "nota.pdf",
                conteudo,
                "application/pdf",
            )
        },
    )

    assert resposta.status_code == 413


def test_consulta_documento_existente(ambiente_api) -> None:
    cliente, _, repositorio, _ = ambiente_api

    repositorio.estado = {
        "documento_id": "doc-123",
        "tipo": "pdf",
        "pergunta": "Quais produtos aparecem?",
        "status": "encaminhado",
        "resposta": None,
        "itens": None,
        "mensagem_erro": None,
    }

    resposta = cliente.get("/api/v1/documentos/doc-123")

    assert resposta.status_code == 200
    assert resposta.json()["documento_id"] == "doc-123"
    assert resposta.json()["status"] == "encaminhado"


def test_consulta_documento_inexistente(ambiente_api) -> None:
    cliente, _, _, _ = ambiente_api

    resposta = cliente.get("/api/v1/documentos/doc-inexistente")

    assert resposta.status_code == 404


def test_fecha_upload_quando_extensao_e_invalida(
    ambiente_api,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garante que o upload seja fechado mesmo quando a validação falha."""

    cliente, _, _, _ = ambiente_api
    uploads_fechados: list[str | None] = []
    fechar_original = UploadFile.close

    async def registrar_fechamento(upload: UploadFile) -> None:
        uploads_fechados.append(upload.filename)
        await fechar_original(upload)

    monkeypatch.setattr(UploadFile, "close", registrar_fechamento)

    resposta = cliente.post(
        "/api/v1/documentos",
        data={"pergunta": "Leia este documento"},
        files={
            "arquivo": (
                "documento.docx",
                b"conteudo",
                "application/octet-stream",
            )
        },
    )

    assert resposta.status_code == 415
    assert "documento.docx" in uploads_fechados


def test_remove_arquivo_parcial_quando_gravacao_falha(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garante a limpeza de arquivo parcial após erro de gravação."""

    escrever_original = Path.write_bytes

    def escrever_parcial_e_falhar(
        caminho: Path,
        conteudo: bytes,
    ) -> int:
        escrever_original(caminho, b"conteudo parcial")
        raise OSError("falha simulada na gravação")

    monkeypatch.setattr(
        Path,
        "write_bytes",
        escrever_parcial_e_falhar,
    )

    documento_id = "documento-teste"
    caminho_esperado = tmp_path / f"{documento_id}.pdf"

    with pytest.raises(HTTPException) as erro:
        _salvar_temporario(
            conteudo=pdf_valido(),
            diretorio=tmp_path,
            extensao=".pdf",
            documento_id=documento_id,
        )

    assert erro.value.status_code == 500
    assert not caminho_esperado.exists()


def test_utiliza_nome_da_fila_definido_na_configuracao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Garante que a fila RQ respeite a configuração da aplicação."""

    nome_fila = "fila-documentos-teste"
    fila_criada: dict[str, object] = {}
    cliente_redis = object()

    configuracao = SimpleNamespace(
        redis_url="redis://redis-teste:6379/0",
        fila_documentos=nome_fila,
        documentos_ttl_segundos=86400,
    )

    class FilaFake:
        def __init__(self, nome: str, connection: object) -> None:
            fila_criada["nome"] = nome
            fila_criada["connection"] = connection

    monkeypatch.setattr(
        "economia.api.documentos.obter_configuracao",
        lambda: configuracao,
    )
    monkeypatch.setattr(
        "economia.api.documentos.Redis.from_url",
        lambda url: cliente_redis,
    )
    monkeypatch.setattr(
        "economia.api.documentos.Queue",
        FilaFake,
    )

    obter_caso_encaminhar_documento(
        repositorio=RepositorioFake(),
    )

    assert fila_criada["nome"] == nome_fila
    assert fila_criada["connection"] is cliente_redis


def test_salvar_temporario_aceita_o_diretorio_da_configuracao_padrao(
    tmp_path, monkeypatch
):
    """O diretório vem da configuração como Path e o arquivo é salvo nele."""
    from economia.api.documentos import _salvar_temporario
    from economia.compartilhado.configuracao import Configuracao

    monkeypatch.setenv("DOCUMENTOS_DIRETORIO_TEMPORARIO", str(tmp_path / "docs"))
    configuracao = Configuracao(_env_file=None)

    caminho = _salvar_temporario(
        conteudo=b"conteudo",
        diretorio=configuracao.documentos_diretorio_temporario,
        extensao=".png",
        documento_id="abc",
    )

    assert caminho == tmp_path / "docs" / "abc.png"
    assert caminho.read_bytes() == b"conteudo"
