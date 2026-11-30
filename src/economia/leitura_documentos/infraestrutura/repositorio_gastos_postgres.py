"""Gasto do mês no PostgreSQL, com SQLAlchemy Core (RN33).

A tabela vem da migração `migracoes/V1__gasto_do_mes.sql` (Flyway). A soma é feita pelo
banco num upsert atômico, em centavos inteiros: duas notas lidas ao mesmo tempo não perdem
valor.
"""

import uuid

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    func,
)
from sqlalchemy.dialects.postgresql import UUID, insert
from sqlalchemy.engine import Engine

metadados = MetaData()

gasto_do_mes = Table(
    "gasto_do_mes",
    metadados,
    Column("identificador_anonimo", UUID(as_uuid=True), primary_key=True),
    Column("ano_mes", String(7), primary_key=True),
    Column("categoria", String(20), primary_key=True),
    Column("valor_centavos", BigInteger, nullable=False),
    Column("quantidade_notas", Integer, nullable=False),
    Column("atualizado_em", DateTime(timezone=True)),
)


class RepositorioDeGastosPostgres:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def criar(cls, url: str) -> "RepositorioDeGastosPostgres":
        return cls(create_engine(url, pool_pre_ping=True))

    def somar(
        self, identificador: str, ano_mes: str, categoria: str, valor_centavos: int
    ) -> int:
        pessoa = uuid.UUID(identificador)  # identificador fora do padrão: ValueError
        comando = insert(gasto_do_mes).values(
            identificador_anonimo=pessoa,
            ano_mes=ano_mes,
            categoria=categoria,
            valor_centavos=valor_centavos,
            quantidade_notas=1,
        )
        comando = comando.on_conflict_do_update(
            index_elements=["identificador_anonimo", "ano_mes", "categoria"],
            set_={
                "valor_centavos": gasto_do_mes.c.valor_centavos + valor_centavos,
                "quantidade_notas": gasto_do_mes.c.quantidade_notas + 1,
                "atualizado_em": func.now(),
            },
        ).returning(gasto_do_mes.c.valor_centavos)
        with self._engine.begin() as conexao:
            return int(conexao.execute(comando).scalar_one())
