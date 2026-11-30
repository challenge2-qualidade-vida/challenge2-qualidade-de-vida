"""Portas da leitura de notas fiscais por imagem (spec 93)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from economia.leitura_documentos.dominio.nota_fiscal import Leitura, NotaLida


@dataclass(frozen=True)
class LeituraDaImagem:
    """Texto lido de uma foto e a página já desvirada, que o OCR de fallback reaproveita."""

    leitura: Leitura
    pagina: Any  # matriz da imagem na orientação de leitura (numpy)


class LeitorPrincipal(Protocol):
    """OCR principal (docTR): lê a foto e acha a orientação."""

    def ler(self, caminho: Path) -> LeituraDaImagem: ...


class LeitorDeFallback(Protocol):
    """OCR de fallback (RapidOCR): lê a página já desvirada pelo principal."""

    def ler_pagina(self, pagina: Any) -> Leitura: ...


class EstruturadorDeItens(Protocol):
    """Monta os itens a partir do texto quando as regras não fecham a soma (LLM)."""

    def estruturar(self, texto: str) -> NotaLida | None: ...


class ResponderDeReceitas(Protocol):
    """O Miau-ricio: responde uma pergunta com receitas e as fontes.

    Devolve None quando a base de conhecimento não tem a informação (RN11).
    """

    def responder(self, pergunta: str) -> str | None: ...
