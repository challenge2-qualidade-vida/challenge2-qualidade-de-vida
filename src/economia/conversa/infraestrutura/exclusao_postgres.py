"""Os dados da pessoa no PostgreSQL da conversa, para a exclusão (H1, spec 180)."""

import uuid

from sqlalchemy import Table, delete, func, select
from sqlalchemy.engine import Engine

from economia.conversa.infraestrutura.repositorios_postgres import (
    avaliacao_da_pessoa,
    consentimento,
    conta,
    historico_de_conversas,
)
from economia.receitas.infraestrutura.buscas_postgres import busca_de_receitas


class TabelaDaPessoa:
    """Uma tabela com a coluna `identificador_anonimo`."""

    def __init__(self, nome: str, engine: Engine, tabela: Table) -> None:
        self.nome = nome
        self._engine = engine
        self._tabela = tabela

    def _onde(self, identificador: str):
        return self._tabela.c.identificador_anonimo == uuid.UUID(identificador)

    def contar(self, identificador: str) -> int:
        with self._engine.connect() as conexao:
            return conexao.execute(
                select(func.count())
                .select_from(self._tabela)
                .where(self._onde(identificador))
            ).scalar_one()

    def apagar(self, identificador: str) -> int:
        with self._engine.begin() as conexao:
            return conexao.execute(
                delete(self._tabela).where(self._onde(identificador))
            ).rowcount


class ContaEHistorico:
    """A conta (nome, e-mail, senha) e as conversas guardadas dela, que são da conta."""

    nome = "conta e histórico"

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def _contas(self, identificador: str):
        return select(conta.c.id).where(
            conta.c.identificador_anonimo == uuid.UUID(identificador)
        )

    def contar(self, identificador: str) -> int:
        contas = self._contas(identificador).subquery()
        with self._engine.connect() as conexao:
            return (
                conexao.execute(select(func.count()).select_from(contas)).scalar_one()
                + conexao.execute(
                    select(func.count())
                    .select_from(historico_de_conversas)
                    .where(historico_de_conversas.c.conta_id.in_(select(contas.c.id)))
                ).scalar_one()
            )

    def apagar(self, identificador: str) -> int:
        with self._engine.begin() as conexao:
            historico = conexao.execute(
                delete(historico_de_conversas).where(
                    historico_de_conversas.c.conta_id.in_(self._contas(identificador))
                )
            ).rowcount
            contas = conexao.execute(
                delete(conta).where(
                    conta.c.identificador_anonimo == uuid.UUID(identificador)
                )
            ).rowcount
        return historico + contas


def lugares_da_conversa(engine: Engine) -> list:
    return [
        ContaEHistorico(engine),
        TabelaDaPessoa("consentimento", engine, consentimento),
        TabelaDaPessoa("avaliações da pessoa", engine, avaliacao_da_pessoa),
        TabelaDaPessoa("buscas de receitas", engine, busca_de_receitas),
    ]
