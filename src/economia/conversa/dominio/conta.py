"""Conta da pessoa e histórico de conversas (spec 180-feedback-e-llmops, fase 2b).

A conta guarda o identificador anônimo da pessoa: os gastos, o consentimento e as avaliações
continuam ligados a ele depois do login (o identificador "dá lugar ao id da conta").
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

TAMANHO_MINIMO_DA_SENHA = 8
TAMANHO_MAXIMO_DA_SENHA = 128
TAMANHO_MAXIMO_DO_NOME = 100
# RN41 (proposta): o histórico de conversas vale por 3 dias
VALIDADE_DO_HISTORICO = timedelta(days=3)

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class DadosDaContaInvalidos(ValueError):
    """Nome, e-mail ou senha fora das regras do cadastro."""


def normalizar_email(email: str) -> str:
    """E-mail sem espaços e em minúsculas, para não haver duas contas com o mesmo e-mail."""
    normalizado = (email or "").strip().lower()
    if not _EMAIL.match(normalizado) or len(normalizado) > 254:
        raise DadosDaContaInvalidos("Informe um e-mail válido.")
    return normalizado


def conferir_nome(nome: str) -> str:
    nome = " ".join((nome or "").split())
    if not nome or len(nome) > TAMANHO_MAXIMO_DO_NOME:
        raise DadosDaContaInvalidos(
            f"Informe um nome com até {TAMANHO_MAXIMO_DO_NOME} caracteres."
        )
    return nome


def conferir_senha(senha: str) -> str:
    if (
        not senha
        or not TAMANHO_MINIMO_DA_SENHA <= len(senha) <= TAMANHO_MAXIMO_DA_SENHA
    ):
        raise DadosDaContaInvalidos(
            f"A senha precisa ter entre {TAMANHO_MINIMO_DA_SENHA} e "
            f"{TAMANHO_MAXIMO_DA_SENHA} caracteres."
        )
    return senha


@dataclass(frozen=True)
class Conta:
    id: str
    nome: str
    email: str
    identificador_anonimo: str
    email_verificado: bool = False
    hash_da_senha: str | None = None
    google_sub: str | None = None


@dataclass(frozen=True)
class MensagemDoHistorico:
    """Uma pergunta da pessoa logada e a resposta, guardadas por 3 dias (RN41)."""

    conta_id: str
    agente: str
    pergunta: str
    resposta: str
    criada_em: datetime
    dados: dict = field(default_factory=dict)
    id: str | None = None

    @property
    def expira_em(self) -> datetime:
        return self.criada_em + VALIDADE_DO_HISTORICO
