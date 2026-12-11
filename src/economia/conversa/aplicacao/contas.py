"""Cadastro, verificação do e-mail, login (senha ou Google), sessão e histórico de conversas
(spec 180-feedback-e-llmops, fase 2b).

A sessão tem dois tokens: o de acesso (JWT de 15 minutos, na memória do navegador) e o de
renovação (aleatório, 7 dias, num cookie httpOnly), que troca a cada renovação. Os tokens
aleatórios (renovação e verificação do e-mail) ficam guardados só como hash, com validade.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Protocol

from economia.conversa.dominio.conta import (
    VALIDADE_DO_HISTORICO,
    Conta,
    MensagemDoHistorico,
    conferir_nome,
    conferir_senha,
    normalizar_email,
)
from economia.conversa.dominio.identificadores import uuid_v4

VALIDADE_DO_ACESSO_S = 15 * 60
VALIDADE_DA_RENOVACAO_S = 7 * 24 * 60 * 60
VALIDADE_DA_VERIFICACAO_S = 24 * 60 * 60
RENOVACAO = "renovacao"
VERIFICACAO = "verificacao"


# --- portas ------------------------------------------------------------------------------


class RepositorioDeContas(Protocol):
    def por_email(self, email: str) -> Conta | None: ...

    def por_id(self, conta_id: str) -> Conta | None: ...

    def por_google(self, google_sub: str) -> Conta | None: ...

    def criar(self, conta: Conta) -> None: ...

    def marcar_email_verificado(self, conta_id: str) -> None: ...

    def vincular_google(self, conta_id: str, google_sub: str) -> None: ...


class CifradorDeSenha(Protocol):
    def gerar(self, senha: str) -> str: ...

    def conferir(self, senha: str, guardado: str) -> bool: ...


class TokensDeUso(Protocol):
    """Tokens aleatórios de uso único, guardados só como hash, com validade."""

    def criar(self, tipo: str, conta_id: str, validade_s: int) -> str: ...

    def consumir(self, tipo: str, token: str) -> str | None:
        """O id da conta do token, que deixa de valer; `None` se ele não existe ou venceu."""
        ...

    def apagar(self, tipo: str, token: str) -> None: ...


class TokensDeAcesso(Protocol):
    def emitir(self, conta_id: str, validade_s: int) -> str: ...

    def ler(self, token: str) -> str | None:
        """O id da conta, se o token é válido e não venceu."""
        ...


class EnviadorDeEmail(Protocol):
    def enviar_verificacao(self, email: str, nome: str, link: str) -> None: ...


@dataclass(frozen=True)
class DadosDoGoogle:
    sub: str
    email: str
    nome: str
    email_verificado: bool


class VerificadorDoGoogle(Protocol):
    def verificar(self, id_token: str) -> DadosDoGoogle:
        """Confere assinatura, emissor, público e validade. Falha com `TokenDoGoogleInvalido`."""
        ...


class RepositorioDoHistorico(Protocol):
    def guardar(self, mensagem: MensagemDoHistorico) -> None: ...

    def listar(
        self, conta_id: str, desde: datetime
    ) -> Sequence[MensagemDoHistorico]: ...

    def apagar_vencidas(self, antes_de: datetime) -> None: ...

    def apagar_da_conta(self, conta_id: str) -> None: ...


# --- erros -------------------------------------------------------------------------------


class RecusaDaConta(Exception):
    """Recusa com `motivo`, um código estável para o log e o painel (grafana-loki.md).

    A mensagem é a que a pessoa vê; o motivo pode ser mais preciso que ela (por exemplo,
    `conta_inexistente` e `senha_errada` têm a mesma mensagem, para não revelar quais e-mails
    existem, mas motivos diferentes no log).
    """

    motivo_padrao = "recusado"

    def __init__(self, mensagem: str, motivo: str | None = None):
        super().__init__(mensagem)
        self.motivo = motivo or self.motivo_padrao


class ContaJaExiste(RecusaDaConta, ValueError):
    """Já existe uma conta com o e-mail."""

    motivo_padrao = "conta_ja_existe"


class CredenciaisInvalidas(RecusaDaConta, PermissionError):
    """E-mail ou senha errados (a mensagem não diz qual)."""

    motivo_padrao = "senha_errada"


class EmailNaoVerificado(RecusaDaConta, PermissionError):
    """A conta existe, mas o e-mail ainda não foi confirmado."""

    motivo_padrao = "email_nao_verificado"


class TokenDoGoogleInvalido(RecusaDaConta, PermissionError):
    """O ID token do Google não passou na conferência."""

    motivo_padrao = "google_token_invalido"


class SessaoInvalida(RecusaDaConta, PermissionError):
    """O token de renovação não existe, venceu ou já foi usado."""

    motivo_padrao = "sessao_invalida"


@dataclass(frozen=True)
class Sessao:
    conta: Conta
    token_acesso: str
    expira_em_s: int
    token_renovacao: str
    # a conta foi criada agora (primeiro login pelo Google)
    conta_nova: bool = False


# --- casos de uso ------------------------------------------------------------------------


class ContasDaPessoa:
    def __init__(
        self,
        contas: RepositorioDeContas,
        cifrador: CifradorDeSenha,
        tokens: TokensDeUso,
        acesso: TokensDeAcesso,
        email: EnviadorDeEmail,
        google: VerificadorDoGoogle | None,
        link_de_verificacao: Callable[[str], str],
    ):
        self._contas = contas
        self._cifrador = cifrador
        self._tokens = tokens
        self._acesso = acesso
        self._email = email
        self._google = google
        self._link = link_de_verificacao
        # hash de uma senha que ninguém usa: o login sem conta leva o mesmo tempo
        self._hash_de_engano = cifrador.gerar(uuid.uuid4().hex)

    def cadastrar(
        self, nome: str, email: str, senha: str, identificador: str | None
    ) -> Conta:
        nome, email = conferir_nome(nome), normalizar_email(email)
        conferir_senha(senha)
        if self._contas.por_email(email) is not None:
            raise ContaJaExiste("Já existe uma conta com este e-mail.")
        conta = Conta(
            id=str(uuid.uuid4()),
            nome=nome,
            email=email,
            # a conta adota o identificador do navegador: os gastos e o consentimento seguem
            identificador_anonimo=uuid_v4(identificador) or str(uuid.uuid4()),
            hash_da_senha=self._cifrador.gerar(senha),
        )
        self._contas.criar(conta)
        self._enviar_verificacao(conta)
        return conta

    def _enviar_verificacao(self, conta: Conta) -> None:
        token = self._tokens.criar(VERIFICACAO, conta.id, VALIDADE_DA_VERIFICACAO_S)
        self._email.enviar_verificacao(conta.email, conta.nome, self._link(token))

    def reenviar_verificacao(self, email: str) -> None:
        """Responde igual com ou sem conta, para não revelar quais e-mails existem."""
        try:
            conta = self._contas.por_email(normalizar_email(email))
        except ValueError:
            return
        if conta is not None and not conta.email_verificado:
            self._enviar_verificacao(conta)

    def verificar_email(self, token: str) -> bool:
        conta_id = self._tokens.consumir(VERIFICACAO, token)
        if conta_id is None:
            return False
        self._contas.marcar_email_verificado(conta_id)
        return True

    def entrar(self, email: str, senha: str) -> Sessao:
        try:
            conta = self._contas.por_email(normalizar_email(email))
        except ValueError:
            conta = None
        guardado = conta.hash_da_senha if conta else None
        # sem conta, confere contra um hash qualquer: o tempo de resposta não revela o e-mail
        confere = self._cifrador.conferir(senha or "", guardado or self._hash_de_engano)
        if conta is None or guardado is None or not confere:
            motivo = (
                "conta_inexistente"
                if conta is None
                else "conta_sem_senha"  # criada pelo Google, sem senha
                if guardado is None
                else "senha_errada"
            )
            raise CredenciaisInvalidas("E-mail ou senha incorretos.", motivo)
        if not conta.email_verificado:
            raise EmailNaoVerificado(
                "Confirme o seu e-mail pelo link que enviamos antes de entrar."
            )
        return self._abrir(conta)

    def entrar_com_google(self, id_token: str, identificador: str | None) -> Sessao:
        if self._google is None:
            raise TokenDoGoogleInvalido(
                "O login pelo Google não está configurado.", "google_nao_configurado"
            )
        dados = self._google.verificar(id_token)
        if not dados.email_verificado:
            raise TokenDoGoogleInvalido(
                "O e-mail da conta Google não foi verificado.",
                "google_email_nao_verificado",
            )
        conta = self._contas.por_google(dados.sub)
        nova = False
        if conta is None:
            email = normalizar_email(dados.email)
            conta = self._contas.por_email(email)
            if conta is None:
                conta = Conta(
                    id=str(uuid.uuid4()),
                    nome=conferir_nome(dados.nome or email.split("@")[0]),
                    email=email,
                    identificador_anonimo=uuid_v4(identificador) or str(uuid.uuid4()),
                    email_verificado=True,
                    google_sub=dados.sub,
                )
                self._contas.criar(conta)
                nova = True
            else:
                # o Google confirmou o e-mail: vincula e marca a conta como verificada
                self._contas.vincular_google(conta.id, dados.sub)
                if not conta.email_verificado:
                    self._contas.marcar_email_verificado(conta.id)
                conta = self._contas.por_id(conta.id) or conta
        return replace(self._abrir(conta), conta_nova=nova)

    def renovar(self, token_renovacao: str) -> Sessao:
        conta_id = self._tokens.consumir(RENOVACAO, token_renovacao or "")
        conta = self._contas.por_id(conta_id) if conta_id else None
        if conta is None:
            raise SessaoInvalida("A sessão terminou. Entre de novo.")
        return self._abrir(conta)

    def sair(self, token_renovacao: str | None) -> None:
        if token_renovacao:
            self._tokens.apagar(RENOVACAO, token_renovacao)

    def conta_do_acesso(self, token_acesso: str | None) -> Conta | None:
        conta_id = self._acesso.ler(token_acesso) if token_acesso else None
        return self._contas.por_id(conta_id) if conta_id else None

    def _abrir(self, conta: Conta) -> Sessao:
        return Sessao(
            conta=conta,
            token_acesso=self._acesso.emitir(conta.id, VALIDADE_DO_ACESSO_S),
            expira_em_s=VALIDADE_DO_ACESSO_S,
            token_renovacao=self._tokens.criar(
                RENOVACAO, conta.id, VALIDADE_DA_RENOVACAO_S
            ),
        )


class HistoricoDeConversas:
    """Guarda e lista as conversas da pessoa logada por 3 dias (RN41)."""

    def __init__(
        self,
        repositorio: RepositorioDoHistorico,
        relogio: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._repositorio = repositorio
        self._relogio = relogio

    def guardar(
        self, conta_id: str, agente: str, pergunta: str, resposta: str, dados: dict
    ) -> None:
        agora = self._relogio()
        self._repositorio.apagar_vencidas(agora)
        self._repositorio.guardar(
            MensagemDoHistorico(conta_id, agente, pergunta, resposta, agora, dados)
        )

    def listar(self, conta_id: str) -> Sequence[MensagemDoHistorico]:
        agora = self._relogio()
        self._repositorio.apagar_vencidas(agora)
        return [
            m
            for m in self._repositorio.listar(conta_id, agora - VALIDADE_DO_HISTORICO)
            if m.expira_em > agora
        ]

    def apagar(self, conta_id: str) -> None:
        self._repositorio.apagar_da_conta(conta_id)
