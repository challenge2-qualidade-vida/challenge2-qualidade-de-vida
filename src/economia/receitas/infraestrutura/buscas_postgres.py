"""Buscas de receitas da pessoa no PostgreSQL (spec 186, migração V7)."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    MetaData,
    String,
    Table,
    create_engine,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID, insert
from sqlalchemy.engine import Engine

from economia.receitas.dominio.busca_de_receitas import BuscaDeReceitas, SituacaoDaBusca

metadados = MetaData()

busca_de_receitas = Table(
    "busca_de_receitas",
    metadados,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("identificador_anonimo", UUID(as_uuid=True), nullable=False),
    Column("alimentos", JSONB, nullable=False),
    Column("situacao", String(20), nullable=False),
    Column("receitas", JSONB, nullable=False),
    Column("vista", Boolean, nullable=False),
    Column("criada_em", DateTime(timezone=True), nullable=False),
    Column("concluida_em", DateTime(timezone=True)),
)


def _busca(linha) -> BuscaDeReceitas:
    return BuscaDeReceitas(
        id=str(linha["id"]),
        pessoa=str(linha["identificador_anonimo"]),
        alimentos=tuple(linha["alimentos"]),
        criada_em=linha["criada_em"],
        situacao=SituacaoDaBusca(linha["situacao"]),
        receitas=tuple(linha["receitas"] or ()),
        concluida_em=linha["concluida_em"],
        vista=linha["vista"],
    )


class RepositorioDeBuscasPostgres:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def criar_do_banco(cls, url: str) -> "RepositorioDeBuscasPostgres":
        return cls(create_engine(url, pool_pre_ping=True))

    def criar(self, busca: BuscaDeReceitas) -> None:
        with self._engine.begin() as conexao:
            conexao.execute(
                insert(busca_de_receitas).values(
                    id=uuid.UUID(busca.id),
                    identificador_anonimo=uuid.UUID(busca.pessoa),
                    alimentos=list(busca.alimentos),
                    situacao=busca.situacao.value,
                    receitas=list(busca.receitas),
                    vista=busca.vista,
                    criada_em=busca.criada_em,
                )
            )

    def obter(self, busca_id: str) -> BuscaDeReceitas | None:
        consulta = select(busca_de_receitas).where(
            busca_de_receitas.c.id == uuid.UUID(busca_id)
        )
        with self._engine.connect() as conexao:
            linha = conexao.execute(consulta).mappings().first()
        return _busca(linha) if linha else None

    def gravar_resultado(self, busca: BuscaDeReceitas) -> None:
        with self._engine.begin() as conexao:
            conexao.execute(
                update(busca_de_receitas)
                .where(busca_de_receitas.c.id == uuid.UUID(busca.id))
                .values(
                    situacao=busca.situacao.value,
                    receitas=list(busca.receitas),
                    concluida_em=busca.concluida_em,
                )
            )

    def listar(self, pessoa: str, desde: datetime) -> Sequence[BuscaDeReceitas]:
        consulta = (
            select(busca_de_receitas)
            .where(
                busca_de_receitas.c.identificador_anonimo == uuid.UUID(pessoa),
                busca_de_receitas.c.criada_em >= desde,
            )
            .order_by(busca_de_receitas.c.criada_em.desc())
        )
        with self._engine.connect() as conexao:
            return [_busca(linha) for linha in conexao.execute(consulta).mappings()]

    def marcar_vista(self, busca_id: str, pessoa: str) -> bool:
        with self._engine.begin() as conexao:
            return (
                conexao.execute(
                    update(busca_de_receitas)
                    .where(
                        busca_de_receitas.c.id == uuid.UUID(busca_id),
                        busca_de_receitas.c.identificador_anonimo == uuid.UUID(pessoa),
                    )
                    .values(vista=True)
                ).rowcount
                > 0
            )
