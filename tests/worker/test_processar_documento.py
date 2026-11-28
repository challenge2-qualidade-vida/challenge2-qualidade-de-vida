
"""Testes do worker responsável pelo processamento de documentos."""

from pathlib import Path

import pytest

from economia.leitura_documentos.aplicacao.portas_documentos import (
    ArquivoParaProcessamento,
    EstadoDocumento,
)
from economia.worker import processar_documento as worker


class RepositorioFake:
    """Repositório em memória para testar o ciclo do worker."""

    def __init__(self) -> None:
        self.atualizacoes: list[tuple[str, dict[str, object]]] = []

    def salvar(
        self,
        estado: EstadoDocumento,
        ttl_segundos: int | None = None,
    ) -> None:
        pass

    def obter(self, documento_id: str) -> EstadoDocumento | None:
        return None

    def atualizar(
        self,
        documento_id: str,
        atualizacoes: dict[str, object],
        ttl_segundos: int | None = None,
    ) -> None:
        self.atualizacoes.append((documento_id, atualizacoes))

    def excluir(self, documento_id: str) -> None:
        pass


@pytest.fixture
def arquivo_temporario(tmp_path: Path) -> ArquivoParaProcessamento:
    """Cria um arquivo temporário para os testes."""

    caminho = tmp_path / "documento.pdf"
    caminho.write_bytes(b"conteudo de teste")

    return {
        "documento_id": "doc-123",
        "pergunta": "Quais são os produtos?",
        "caminho_arquivo": caminho,
        "tipo": "pdf",
    }


def test_encaminha_pdf_para_processador(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve direcionar PDFs ao processador correspondente."""

    esperado = "Documento processado"

    def processador_fake(
        arquivo: ArquivoParaProcessamento,
    ) -> str:
        return esperado

    monkeypatch.setattr(worker, "processar_pdf", processador_fake)

    resultado = worker._executar_extracao(arquivo_temporario)

    assert resultado == esperado


def test_encaminha_imagem_para_processador(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve direcionar imagens ao processador correspondente."""

    arquivo_temporario["tipo"] = "imagem"
    esperado = "Imagem processada"

    def processador_fake(
        arquivo: ArquivoParaProcessamento,
    ) -> str:
        return esperado

    monkeypatch.setattr(worker, "processar_imagem", processador_fake)

    resultado = worker._executar_extracao(arquivo_temporario)

    assert resultado == esperado


def test_rejeita_tipo_de_documento_nao_suportado(
    arquivo_temporario: ArquivoParaProcessamento,
) -> None:
    """Deve rejeitar tipos que não possuem processador."""

    arquivo_temporario["tipo"] = "docx"  # type: ignore[typeddict-item]

    with pytest.raises(
        ValueError,
        match="Tipo de documento não suportado",
    ):
        worker._executar_extracao(arquivo_temporario)


def test_atualiza_status_durante_processamento(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve registrar os estados de processamento e extração."""

    repositorio = RepositorioFake()

    monkeypatch.setattr(
        worker,
        "processar_pdf",
        lambda arquivo: "Produtos identificados",
    )

    resultado = worker.executar_tarefa_documento(
        arquivo_temporario,
        repositorio,
    )

    assert resultado == "doc-123"
    assert repositorio.atualizacoes == [
        ("doc-123", {"status": "processando"}),
        (
            "doc-123",
            {
                "status": "extraido",
                "resposta": "Produtos identificados",
                "itens": [],
                "mensagem_erro": None,
            },
        ),
    ]


def test_registra_falha_com_mensagem_generica(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve registrar falha sem expor detalhes internos."""

    repositorio = RepositorioFake()

    def processador_com_falha(
        arquivo: ArquivoParaProcessamento,
    ) -> str:
        raise RuntimeError("Detalhe interno da falha")

    monkeypatch.setattr(
        worker,
        "processar_pdf",
        processador_com_falha,
    )

    with pytest.raises(RuntimeError, match="Detalhe interno"):
        worker.executar_tarefa_documento(
            arquivo_temporario,
            repositorio,
        )

    assert repositorio.atualizacoes[-1] == (
        "doc-123",
        {
            "status": "falhou",
            "mensagem_erro": worker.MENSAGEM_ERRO_GENERICA,
        },
    )


def test_remove_arquivo_apos_processamento(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve remover o arquivo temporário após o processamento."""

    repositorio = RepositorioFake()

    monkeypatch.setattr(
        worker,
        "_obter_repositorio",
        lambda: repositorio,
    )
    monkeypatch.setattr(
        worker,
        "processar_pdf",
        lambda arquivo: "Documento processado",
    )

    caminho = arquivo_temporario["caminho_arquivo"]

    worker.processar_documento(arquivo_temporario)

    assert not caminho.exists()


def test_remove_arquivo_quando_processamento_falha(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve remover o arquivo mesmo quando a extração falha."""

    repositorio = RepositorioFake()

    monkeypatch.setattr(
        worker,
        "_obter_repositorio",
        lambda: repositorio,
    )

    def processador_com_falha(
        arquivo: ArquivoParaProcessamento,
    ) -> str:
        raise RuntimeError("Falha simulada")

    monkeypatch.setattr(
        worker,
        "processar_pdf",
        processador_com_falha,
    )

    caminho = arquivo_temporario["caminho_arquivo"]

    with pytest.raises(RuntimeError, match="Falha simulada"):
        worker.processar_documento(arquivo_temporario)

    assert not caminho.exists()


def test_remove_arquivo_se_redis_indisponivel(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve remover o arquivo se não conseguir criar o repositório."""

    def repositorio_indisponivel() -> None:
        raise ConnectionError("Redis indisponível")

    monkeypatch.setattr(
        worker,
        "_obter_repositorio",
        repositorio_indisponivel,
    )

    caminho = arquivo_temporario["caminho_arquivo"]

    with pytest.raises(ConnectionError, match="Redis indisponível"):
        worker.processar_documento(arquivo_temporario)

    assert not caminho.exists()
