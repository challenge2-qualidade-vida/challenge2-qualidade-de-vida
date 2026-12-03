"""Contratos da aplicação para entrada e processamento de documentos."""

from pathlib import Path
from typing import Literal, NotRequired, Protocol, TypedDict

TipoDocumento = Literal["imagem", "pdf"]

StatusDocumento = Literal[
    "recebido",
    "validado",
    "encaminhado",
    "processando",
    "extraido",
    "falhou",
    # leitura de imagens (spec 93)
    "concluido",
    "revisao_pendente",
    "foto_ilegivel",
]


class ArquivoParaProcessamento(TypedDict):
    """Dados necessários para encaminhar um arquivo ao worker."""

    documento_id: str
    pergunta: str
    caminho_arquivo: Path
    tipo: TipoDocumento
    # identificador anônimo da pessoa (header X-Identificador-Anonimo), para o gasto do mês
    identificador: NotRequired[str | None]


class ItemExtraido(TypedDict):
    """Representação de um item identificado no documento."""

    descricao: str
    quantidade: float | None
    unidade: str | None
    valor_total: int | None
    confianca: float
    revisar: bool


class EstadoDocumento(TypedDict):
    """Estado persistido durante o processamento do documento."""

    documento_id: str
    tipo: TipoDocumento
    pergunta: str
    status: StatusDocumento
    resposta: str | None
    itens: list[ItemExtraido] | None
    mensagem_erro: str | None
    # leitura de imagens (spec 93): nota verificada, caminho da resposta e gasto do mês
    identificador: NotRequired[str | None]
    nota: NotRequired[dict | None]
    tipo_de_resposta: NotRequired[str | None]
    alimentos: NotRequired[list[str]]
    gasto_do_mes: NotRequired[dict | None]
    evento_publicado: NotRequired[bool]
    evento_pendente: NotRequired[dict[str, object] | None]


class RepositorioEstadoDocumento(Protocol):
    """Porta para persistência e consulta do estado de processamento."""

    def salvar(
        self,
        estado: EstadoDocumento,
        ttl_segundos: int | None = None,
    ) -> None:
        """Salva o estado do documento."""

    def obter(self, documento_id: str) -> EstadoDocumento | None:
        """Recupera o estado atual de um documento."""

    def atualizar(
        self,
        documento_id: str,
        atualizacoes: dict[str, object],
        ttl_segundos: int | None = None,
    ) -> None:
        """Atualiza campos do estado de um documento."""

    def excluir(self, documento_id: str) -> None:
        """Exclui o estado de um documento."""


class FilaDocumentos(Protocol):
    """Porta para encaminhamento assíncrono ao worker."""

    def enfileirar(self, arquivo: ArquivoParaProcessamento) -> str:
        """Enfileira o processamento e retorna o identificador da tarefa."""
