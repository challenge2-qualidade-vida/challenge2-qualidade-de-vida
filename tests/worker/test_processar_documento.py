"""Testes do worker responsável pelo processamento de documentos."""

from pathlib import Path
from typing import cast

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
        self.estados: dict[str, dict[str, object]] = {}

    def salvar(
        self,
        estado: EstadoDocumento,
        ttl_segundos: int | None = None,
    ) -> None:
        self.estados[estado["documento_id"]] = dict(estado)

    def obter(self, documento_id: str) -> EstadoDocumento | None:
        estado = self.estados.get(documento_id)
        return cast(EstadoDocumento | None, estado)

    def atualizar(
        self,
        documento_id: str,
        atualizacoes: dict[str, object],
        ttl_segundos: int | None = None,
    ) -> None:
        self.atualizacoes.append((documento_id, atualizacoes))
        estado = self.estados.setdefault(documento_id, {})
        estado.update(atualizacoes)

    def excluir(self, documento_id: str) -> None:
        self.estados.pop(documento_id, None)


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


def test_publica_evento_ao_concluir_documento(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve publicar o evento e marcar o estado após a conclusão."""

    repositorio = RepositorioFake()

    class PublicadorFake:
        def __init__(self) -> None:
            self.eventos = []

        def publicar(self, evento):
            self.eventos.append(evento)
            return ()

    publicador = PublicadorFake()

    monkeypatch.setattr(
        worker,
        "_executar_extracao",
        lambda arquivo: {
            "status": "concluido",
            "resposta": "Documento revisado",
            "itens": [],
            "mensagem_erro": None,
            "evento": {
                "documento_id": "doc-123",
                "identificador": "123456",
                "categoria": "mercado",
                "mes": "2026-12",
                "mes_presumido": False,
                "total_centavos": 15000,
                "revisada_pela_pessoa": False,
                "alimentos": ["arroz", "feijão"],
            },
        },
    )
    monkeypatch.setattr(
        worker,
        "_publicador_de_eventos",
        lambda: publicador,
    )

    worker.executar_tarefa_documento(
        arquivo_temporario,
        repositorio,
    )

    assert len(publicador.eventos) == 1
    assert publicador.eventos[0].documento_id == "doc-123"
    assert repositorio.estados["doc-123"]["evento_publicado"] is True


def test_nao_publica_evento_ja_publicado(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Não deve publicar novamente um evento já registrado."""

    repositorio = RepositorioFake()
    repositorio.estados["doc-123"] = {
        "documento_id": "doc-123",
        "evento_publicado": True,
    }

    class PublicadorFake:
        def __init__(self) -> None:
            self.eventos = []

        def publicar(self, evento):
            self.eventos.append(evento)
            return ()

    publicador = PublicadorFake()

    monkeypatch.setattr(
        worker,
        "_executar_extracao",
        lambda arquivo: {
            "status": "concluido",
            "resposta": "Documento revisado",
            "itens": [],
            "mensagem_erro": None,
            "evento": {
                "documento_id": "doc-123",
                "identificador": "123456",
                "categoria": "mercado",
                "mes": "2026-12",
                "mes_presumido": False,
                "total_centavos": 15000,
                "revisada_pela_pessoa": False,
                "alimentos": ["arroz"],
            },
        },
    )
    monkeypatch.setattr(
        worker,
        "_publicador_de_eventos",
        lambda: publicador,
    )

    worker.executar_tarefa_documento(
        arquivo_temporario,
        repositorio,
    )

    assert publicador.eventos == []
    assert repositorio.estados["doc-123"]["evento_publicado"] is True


def test_falha_na_publicacao_nao_marca_evento_como_publicado(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve propagar a falha e manter a flag sem confirmação."""

    repositorio = RepositorioFake()

    class PublicadorFake:
        def publicar(self, evento):
            raise RuntimeError("Falha no assinante")

    monkeypatch.setattr(
        worker,
        "_executar_extracao",
        lambda arquivo: {
            "status": "concluido",
            "resposta": "Documento revisado",
            "itens": [],
            "mensagem_erro": None,
            "evento": {
                "documento_id": "doc-123",
                "identificador": "123456",
                "categoria": "mercado",
                "mes": "2026-12",
                "mes_presumido": False,
                "total_centavos": 15000,
                "revisada_pela_pessoa": False,
                "alimentos": ["arroz"],
            },
        },
    )
    monkeypatch.setattr(
        worker,
        "_publicador_de_eventos",
        lambda: PublicadorFake(),
    )

    with pytest.raises(RuntimeError, match="Falha no assinante"):
        worker.executar_tarefa_documento(
            arquivo_temporario,
            repositorio,
        )

    assert repositorio.estados["doc-123"]["status"] == "concluido"
    assert repositorio.estados["doc-123"].get("evento_publicado", False) is False


def test_retry_publica_evento_apos_falha_anterior(
    arquivo_temporario: ArquivoParaProcessamento,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deve permitir nova publicação após uma tentativa que falhou."""

    repositorio = RepositorioFake()
    tentativas = {"extracao": 0}

    class PublicadorFake:
        def __init__(self) -> None:
            self.tentativas = 0
            self.eventos = []

        def publicar(self, evento):
            self.tentativas += 1

            if self.tentativas == 1:
                raise RuntimeError("Falha temporária no assinante")

            self.eventos.append(evento)
            return ()

    publicador = PublicadorFake()

    def extracao_fake(arquivo):
        tentativas["extracao"] += 1
        return {
            "status": "concluido",
            "resposta": "Documento revisado",
            "itens": [],
            "mensagem_erro": None,
            "evento": {
                "documento_id": "doc-123",
                "identificador": "123456",
                "categoria": "mercado",
                "mes": "2026-12",
                "mes_presumido": False,
                "total_centavos": 15000,
                "revisada_pela_pessoa": True,
                "alimentos": ["arroz"],
            },
        }

    monkeypatch.setattr(
        worker,
        "_executar_extracao",
        extracao_fake,
    )
    monkeypatch.setattr(
        worker,
        "_publicador_de_eventos",
        lambda: publicador,
    )

    with pytest.raises(RuntimeError, match="Falha temporária"):
        worker.executar_tarefa_documento(
            arquivo_temporario,
            repositorio,
        )

    assert repositorio.estados["doc-123"].get("evento_publicado", False) is False

    worker.executar_tarefa_documento(
        arquivo_temporario,
        repositorio,
    )

    assert tentativas["extracao"] == 1
    assert publicador.tentativas == 2
    assert len(publicador.eventos) == 1
    assert repositorio.estados["doc-123"]["evento_publicado"] is True


def test_pdf_passa_pela_leitura_da_foto_e_apaga_a_imagem(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A primeira página vira PNG, segue para a leitura da foto e some no fim (spec 94)."""

    from tests.leitura_documentos.test_pdf import criar_pdf

    pdf = criar_pdf(tmp_path / "documento.pdf")
    vistos: list[Path] = []

    def leitura_fake(arquivo: ArquivoParaProcessamento) -> dict[str, object]:
        vistos.append(arquivo["caminho_arquivo"])
        assert arquivo["caminho_arquivo"].exists()
        return {"status": "concluido", "resposta": "ok"}

    monkeypatch.setattr(worker, "processar_imagem", leitura_fake)

    resultado = worker.processar_pdf(
        {
            "documento_id": "doc-pdf",
            "pergunta": "Quanto gastei?",
            "caminho_arquivo": pdf,
            "tipo": "pdf",
        }
    )

    assert resultado == {"status": "concluido", "resposta": "ok"}
    assert vistos[0].suffix == ".png"
    assert not vistos[0].exists()


def test_pdf_ilegivel_termina_em_falhou_com_mensagem(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PDF que não abre não chega ao OCR e explica o que fazer (spec 94)."""

    pdf = tmp_path / "documento.pdf"
    pdf.write_bytes(b"%PDF-1.7\ncorrompido")
    monkeypatch.setattr(
        worker, "processar_imagem", lambda arquivo: pytest.fail("não deve ler")
    )

    resultado = worker.processar_pdf(
        {
            "documento_id": "doc-pdf",
            "pergunta": "Quanto gastei?",
            "caminho_arquivo": pdf,
            "tipo": "pdf",
        }
    )

    assert resultado["status"] == "falhou"
    assert resultado["mensagem_erro"] == worker.MENSAGEM_PDF_ILEGIVEL
