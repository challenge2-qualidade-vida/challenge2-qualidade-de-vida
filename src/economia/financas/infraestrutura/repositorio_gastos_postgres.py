"""Persistência de gastos individuais no PostgreSQL (RN01, RN02, RN30, RN33)."""

import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    MetaData,
    String,
    Table,
    create_engine,
    delete,
    func,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import UUID, insert
from sqlalchemy.engine import Engine

from economia.financas.dominio.gastos import Gasto
from economia.financas.dominio.valores import (
    CategoriaDeGasto,
    Dinheiro,
    MesDeReferencia,
)

metadados = MetaData()

gasto = Table(
    "gasto",
    metadados,
    Column("documento_id", String(255), primary_key=True),
    Column("identificador_anonimo", UUID(as_uuid=True), nullable=False),
    Column("ano_mes", String(7), nullable=False),
    Column("categoria", String(20), nullable=False),
    Column("valor_centavos", BigInteger, nullable=False),
    Column("mes_presumido", Boolean, nullable=False),
    Column("registrado_em", DateTime(timezone=True), nullable=False),
)


class RepositorioDeGastosPostgres:
    """Armazena e consulta gastos individuais com idempotência no banco."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def criar(cls, url: str) -> "RepositorioDeGastosPostgres":
        """Cria o repositório a partir da URL de conexão."""

        return cls(create_engine(url, pool_pre_ping=True))

    def registrar(self, registro: Gasto) -> bool:
        """Insere o gasto ou atualiza o gasto já registrado do documento.

        Uma segunda revisão de um documento já concluído e publicado gera um
        evento novo com o total corrigido; sem o upsert, o gasto antigo
        ficaria com o valor velho, porque o conflito por `documento_id` era
        ignorado. Retorna True quando o gasto foi inserido agora ou quando
        algum campo mudou e foi atualizado, e False só quando o documento já
        estava registrado com os mesmos valores. A decisão é atômica, numa
        única instrução: o `WHERE ... IS DISTINCT FROM` do `ON CONFLICT DO
        UPDATE` só devolve linha no `RETURNING` quando houve inserção ou
        mudança real. `registrado_em` não é alterado na atualização.
        """

        pessoa = uuid.UUID(registro.identificador_anonimo)

        comando = insert(gasto).values(
            documento_id=registro.documento_id,
            identificador_anonimo=pessoa,
            ano_mes=registro.mes.valor,
            categoria=registro.categoria.value,
            valor_centavos=registro.valor.centavos,
            mes_presumido=registro.mes_presumido,
        )
        excluido = comando.excluded
        comando = comando.on_conflict_do_update(
            index_elements=["documento_id"],
            set_={
                gasto.c.identificador_anonimo: excluido.identificador_anonimo,
                gasto.c.ano_mes: excluido.ano_mes,
                gasto.c.categoria: excluido.categoria,
                gasto.c.valor_centavos: excluido.valor_centavos,
                gasto.c.mes_presumido: excluido.mes_presumido,
            },
            where=or_(
                gasto.c.identificador_anonimo.is_distinct_from(
                    excluido.identificador_anonimo
                ),
                gasto.c.ano_mes.is_distinct_from(excluido.ano_mes),
                gasto.c.categoria.is_distinct_from(excluido.categoria),
                gasto.c.valor_centavos.is_distinct_from(excluido.valor_centavos),
                gasto.c.mes_presumido.is_distinct_from(excluido.mes_presumido),
            ),
        ).returning(gasto.c.documento_id)

        with self._engine.begin() as conexao:
            return conexao.execute(comando).scalar_one_or_none() is not None

    def buscar_por_documento(self, documento_id: str) -> Gasto | None:
        """Recupera o gasto associado a um documento."""

        comando = select(gasto).where(gasto.c.documento_id == documento_id)

        with self._engine.begin() as conexao:
            linha = conexao.execute(comando).mappings().first()

        if linha is None:
            return None

        return self._mapear_gasto(linha)

    def listar_por_pessoa_e_periodo(
        self,
        identificador_anonimo: str,
        mes_inicial: MesDeReferencia,
        mes_final: MesDeReferencia,
    ) -> tuple[Gasto, ...]:
        """Lista gastos de uma pessoa dentro de um intervalo inclusivo de meses."""

        pessoa = uuid.UUID(identificador_anonimo)

        if mes_inicial.valor > mes_final.valor:
            raise ValueError("O mês inicial não pode ser posterior ao mês final")

        comando = (
            select(gasto)
            .where(
                gasto.c.identificador_anonimo == pessoa,
                gasto.c.ano_mes >= mes_inicial.valor,
                gasto.c.ano_mes <= mes_final.valor,
            )
            .order_by(gasto.c.ano_mes, gasto.c.registrado_em)
        )

        with self._engine.begin() as conexao:
            linhas = conexao.execute(comando).mappings().all()

        return tuple(self._mapear_gasto(linha) for linha in linhas)

    @staticmethod
    def _mapear_gasto(linha: object) -> Gasto:
        """Converte um registro do banco em entidade de domínio."""

        return Gasto(
            documento_id=linha["documento_id"],
            identificador_anonimo=str(linha["identificador_anonimo"]),
            mes=MesDeReferencia(linha["ano_mes"]),
            categoria=CategoriaDeGasto(linha["categoria"]),
            valor=Dinheiro(linha["valor_centavos"]),
            mes_presumido=linha["mes_presumido"],
        )


# o acumulado da V1 continua no banco (V2 não o migrou) e também é da pessoa
gasto_do_mes = Table(
    "gasto_do_mes",
    metadados,
    Column("identificador_anonimo", UUID(as_uuid=True), nullable=False),
    Column("ano_mes", String(7), nullable=False),
    Column("categoria", String(20), nullable=False),
)


class GastosDaPessoaPostgres:
    """Os gastos da pessoa (V2) e o acumulado antigo (V1), para a exclusão (H1, spec 180)."""

    nome = "gastos"

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def criar(cls, url: str) -> "GastosDaPessoaPostgres":
        return cls(create_engine(url, pool_pre_ping=True))

    def contar(self, identificador: str) -> int:
        pessoa = uuid.UUID(identificador)
        with self._engine.connect() as conexao:
            return sum(
                conexao.execute(
                    select(func.count())
                    .select_from(tabela)
                    .where(tabela.c.identificador_anonimo == pessoa)
                ).scalar_one()
                for tabela in (gasto, gasto_do_mes)
            )

    def apagar(self, identificador: str) -> int:
        pessoa = uuid.UUID(identificador)
        with self._engine.begin() as conexao:
            return sum(
                conexao.execute(
                    delete(tabela).where(tabela.c.identificador_anonimo == pessoa)
                ).rowcount
                for tabela in (gasto, gasto_do_mes)
            )
