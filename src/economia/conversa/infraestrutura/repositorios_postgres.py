"""Consentimentos e avaliações da pessoa no PostgreSQL (migrações V3 e V4)."""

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
    Text,
    create_engine,
    delete,
    func,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID, insert
from sqlalchemy.engine import Engine

from economia.conversa.dominio.avaliacao_da_pessoa import (
    AgenteAvaliado,
    AvaliacaoDaPessoa,
    MotivoDaAvaliacao,
)
from economia.conversa.dominio.consentimento import Consentimento
from economia.conversa.dominio.conta import (
    VALIDADE_DO_HISTORICO,
    Conta,
    MensagemDoHistorico,
)

metadados = MetaData()

consentimento = Table(
    "consentimento",
    metadados,
    Column("identificador_anonimo", UUID(as_uuid=True), primary_key=True),
    Column("versao_do_termo", String(20), primary_key=True),
    Column("aceito_em", DateTime(timezone=True), nullable=False),
    Column("revogado_em", DateTime(timezone=True)),
)

avaliacao_da_pessoa = Table(
    "avaliacao_da_pessoa",
    metadados,
    Column("id_da_resposta", String(64), primary_key=True),
    Column("identificador_anonimo", UUID(as_uuid=True), primary_key=True),
    Column("agente", String(20), nullable=False),
    Column("pergunta", Text, nullable=False),
    Column("util", Boolean, nullable=False),
    Column("motivo", String(30)),
    Column("comentario", String(500)),
    Column("criada_em", DateTime(timezone=True)),
    Column("atualizada_em", DateTime(timezone=True)),
)


class RepositorioDeConsentimentosPostgres:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def criar(cls, url: str) -> "RepositorioDeConsentimentosPostgres":
        return cls(create_engine(url, pool_pre_ping=True))

    def aceitar(self, identificador: str, versao: str, momento: datetime) -> None:
        comando = insert(consentimento).values(
            identificador_anonimo=uuid.UUID(identificador),
            versao_do_termo=versao,
            aceito_em=momento,
            revogado_em=None,
        )
        comando = comando.on_conflict_do_update(
            index_elements=["identificador_anonimo", "versao_do_termo"],
            set_={"aceito_em": momento, "revogado_em": None},
        )
        with self._engine.begin() as conexao:
            conexao.execute(comando)

    def revogar(self, identificador: str, momento: datetime) -> None:
        comando = (
            update(consentimento)
            .where(consentimento.c.identificador_anonimo == uuid.UUID(identificador))
            .where(consentimento.c.revogado_em.is_(None))
            .values(revogado_em=momento)
        )
        with self._engine.begin() as conexao:
            conexao.execute(comando)

    def ultimo(self, identificador: str) -> Consentimento | None:
        consulta = (
            select(consentimento)
            .where(consentimento.c.identificador_anonimo == uuid.UUID(identificador))
            .order_by(consentimento.c.aceito_em.desc())
            .limit(1)
        )
        with self._engine.connect() as conexao:
            linha = conexao.execute(consulta).mappings().first()
        if linha is None:
            return None
        return Consentimento(
            identificador=identificador,
            versao=linha["versao_do_termo"],
            aceito_em=linha["aceito_em"],
            revogado_em=linha["revogado_em"],
        )


class RepositorioDeAvaliacoesPostgres:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def criar(cls, url: str) -> "RepositorioDeAvaliacoesPostgres":
        return cls(create_engine(url, pool_pre_ping=True))

    def gravar(self, avaliacao: AvaliacaoDaPessoa) -> None:
        valores = {
            "agente": avaliacao.agente.value,
            "pergunta": avaliacao.pergunta,
            "util": avaliacao.util,
            "motivo": avaliacao.motivo.value if avaliacao.motivo else None,
            "comentario": avaliacao.comentario,
        }
        comando = insert(avaliacao_da_pessoa).values(
            id_da_resposta=avaliacao.id_da_resposta,
            identificador_anonimo=uuid.UUID(avaliacao.pessoa),
            **valores,
        )
        comando = comando.on_conflict_do_update(
            index_elements=["id_da_resposta", "identificador_anonimo"],
            set_={**valores, "atualizada_em": func.now()},
        )
        with self._engine.begin() as conexao:
            conexao.execute(comando)

    def listar(self, desde: str) -> Sequence[AvaliacaoDaPessoa]:
        consulta = (
            select(avaliacao_da_pessoa)
            .where(avaliacao_da_pessoa.c.atualizada_em >= desde)
            .order_by(avaliacao_da_pessoa.c.atualizada_em)
        )
        with self._engine.connect() as conexao:
            linhas = conexao.execute(consulta).mappings().all()
        return [
            AvaliacaoDaPessoa(
                id_da_resposta=linha["id_da_resposta"],
                pessoa=str(linha["identificador_anonimo"]),
                agente=AgenteAvaliado(linha["agente"]),
                pergunta=linha["pergunta"],
                util=linha["util"],
                motivo=MotivoDaAvaliacao(linha["motivo"]) if linha["motivo"] else None,
                comentario=linha["comentario"],
            )
            for linha in linhas
        ]


# --- contas e histórico (fase 2b) --------------------------------------------------------

conta = Table(
    "conta",
    metadados,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("nome", String(100), nullable=False),
    Column("email", String(254), nullable=False),
    Column("email_verificado", Boolean, nullable=False),
    Column("hash_da_senha", String(255)),
    Column("google_sub", String(255)),
    Column("identificador_anonimo", UUID(as_uuid=True), nullable=False),
)

historico_de_conversas = Table(
    "historico_de_conversas",
    metadados,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("conta_id", UUID(as_uuid=True), nullable=False),
    Column("agente", String(20), nullable=False),
    Column("pergunta", Text, nullable=False),
    Column("resposta", Text, nullable=False),
    Column("dados", JSONB, nullable=False),
    Column("criada_em", DateTime(timezone=True), nullable=False),
)


def _conta(linha) -> Conta | None:
    if linha is None:
        return None
    return Conta(
        id=str(linha["id"]),
        nome=linha["nome"],
        email=linha["email"],
        identificador_anonimo=str(linha["identificador_anonimo"]),
        email_verificado=linha["email_verificado"],
        hash_da_senha=linha["hash_da_senha"],
        google_sub=linha["google_sub"],
    )


class RepositorioDeContasPostgres:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def criar_do_banco(cls, url: str) -> "RepositorioDeContasPostgres":
        return cls(create_engine(url, pool_pre_ping=True))

    def _uma(self, condicao) -> Conta | None:
        with self._engine.connect() as conexao:
            return _conta(
                conexao.execute(select(conta).where(condicao)).mappings().first()
            )

    def por_email(self, email: str) -> Conta | None:
        return self._uma(conta.c.email == email)

    def por_id(self, conta_id: str) -> Conta | None:
        try:
            return self._uma(conta.c.id == uuid.UUID(conta_id))
        except ValueError:
            return None

    def por_google(self, google_sub: str) -> Conta | None:
        return self._uma(conta.c.google_sub == google_sub)

    def criar(self, nova: Conta) -> None:
        with self._engine.begin() as conexao:
            conexao.execute(
                insert(conta).values(
                    id=uuid.UUID(nova.id),
                    nome=nova.nome,
                    email=nova.email,
                    email_verificado=nova.email_verificado,
                    hash_da_senha=nova.hash_da_senha,
                    google_sub=nova.google_sub,
                    identificador_anonimo=uuid.UUID(nova.identificador_anonimo),
                )
            )

    def _atualizar(self, conta_id: str, **valores) -> None:
        with self._engine.begin() as conexao:
            conexao.execute(
                update(conta).where(conta.c.id == uuid.UUID(conta_id)).values(**valores)
            )

    def marcar_email_verificado(self, conta_id: str) -> None:
        self._atualizar(conta_id, email_verificado=True)

    def vincular_google(self, conta_id: str, google_sub: str) -> None:
        self._atualizar(conta_id, google_sub=google_sub)


class RepositorioDoHistoricoPostgres:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def criar_do_banco(cls, url: str) -> "RepositorioDoHistoricoPostgres":
        return cls(create_engine(url, pool_pre_ping=True))

    def guardar(self, mensagem: MensagemDoHistorico) -> None:
        with self._engine.begin() as conexao:
            conexao.execute(
                insert(historico_de_conversas).values(
                    id=uuid.uuid4(),
                    conta_id=uuid.UUID(mensagem.conta_id),
                    agente=mensagem.agente,
                    pergunta=mensagem.pergunta,
                    resposta=mensagem.resposta,
                    dados=mensagem.dados,
                    criada_em=mensagem.criada_em,
                )
            )

    def listar(self, conta_id: str, desde: datetime) -> Sequence[MensagemDoHistorico]:
        consulta = (
            select(historico_de_conversas)
            .where(historico_de_conversas.c.conta_id == uuid.UUID(conta_id))
            .where(historico_de_conversas.c.criada_em >= desde)
            .order_by(historico_de_conversas.c.criada_em.desc())
        )
        with self._engine.connect() as conexao:
            linhas = conexao.execute(consulta).mappings().all()
        return [
            MensagemDoHistorico(
                conta_id=str(linha["conta_id"]),
                agente=linha["agente"],
                pergunta=linha["pergunta"],
                resposta=linha["resposta"],
                criada_em=linha["criada_em"],
                dados=linha["dados"] or {},
                id=str(linha["id"]),
            )
            for linha in linhas
        ]

    def apagar_vencidas(self, antes_de: datetime) -> None:
        limite = antes_de - VALIDADE_DO_HISTORICO
        with self._engine.begin() as conexao:
            conexao.execute(
                delete(historico_de_conversas).where(
                    historico_de_conversas.c.criada_em < limite
                )
            )

    def apagar_da_conta(self, conta_id: str) -> None:
        with self._engine.begin() as conexao:
            conexao.execute(
                delete(historico_de_conversas).where(
                    historico_de_conversas.c.conta_id == uuid.UUID(conta_id)
                )
            )
