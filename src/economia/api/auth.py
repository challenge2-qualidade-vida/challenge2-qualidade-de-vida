"""Cadastro, verificação do e-mail, login (senha ou Google), renovação e saída (fase 2b).

O token de acesso vai no corpo da resposta e fica só na memória do navegador. O token de
renovação vai num cookie httpOnly, restrito às rotas `/api/v1/auth`, que troca a cada
renovação.
"""

import logging
import secrets
from functools import cache
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from economia.api.evidencias import RotaComProblemDetails
from economia.compartilhado.configuracao import obter_configuracao
from economia.conversa.aplicacao.contas import (
    VALIDADE_DA_RENOVACAO_S,
    ContaJaExiste,
    ContasDaPessoa,
    CredenciaisInvalidas,
    EmailNaoVerificado,
    Sessao,
    SessaoInvalida,
    TokenDoGoogleInvalido,
)
from economia.conversa.dominio.conta import DadosDaContaInvalidos
from economia.conversa.infraestrutura.seguranca import (
    ChavesDoGoogleIndisponiveis,
    CifradorScrypt,
    EmailIndisponivel,
    EnviadorDeEmailAusente,
    EnviadorDeEmailNoLog,
    EnviadorDeEmailSmtp,
    TokensDeUsoRedis,
    TokensJwtHs256,
    VerificadorDoGoogleJwks,
)

logger = logging.getLogger(__name__)

COOKIE_DE_RENOVACAO = "economia_renovacao"
CAMINHO_DO_COOKIE = "/api/v1/auth"
LOGIN_NAO_CONFIGURADO = "O login não está configurado no servidor."

roteador = APIRouter(route_class=RotaComProblemDetails)


@cache
def segredo_do_jwt() -> str:
    """O `JWT_SEGREDO`; no ambiente local sem ele, um sorteado por processo."""
    configuracao = obter_configuracao()
    if configuracao.jwt_segredo:
        return configuracao.jwt_segredo
    if configuracao.langfuse_ambiente == "local":
        logger.warning("Sem JWT_SEGREDO: sessões valem só até a API reiniciar")
        return secrets.token_urlsafe(48)
    logger.error(
        "Sem JWT_SEGREDO fora do ambiente local: o login da conta está fora do ar",
        extra={"evento": "login_nao_configurado"},
    )
    raise HTTPException(status_code=503, detail=LOGIN_NAO_CONFIGURADO)


@cache
def _redis():
    import redis

    return redis.Redis.from_url(
        obter_configuracao().redis_url, socket_connect_timeout=1, socket_timeout=1
    )


def _enviador_de_email():
    configuracao = obter_configuracao()
    if configuracao.smtp_host:
        return EnviadorDeEmailSmtp(
            configuracao.smtp_host,
            configuracao.smtp_porta,
            configuracao.smtp_usuario,
            configuracao.smtp_senha,
            configuracao.email_remetente,
        )
    if configuracao.langfuse_ambiente == "local":
        return EnviadorDeEmailNoLog()
    return EnviadorDeEmailAusente()


@cache
def obter_contas() -> ContasDaPessoa:
    from economia.conversa.infraestrutura.repositorios_postgres import (
        RepositorioDeContasPostgres,
    )

    configuracao = obter_configuracao()
    base = configuracao.url_do_frontend.rstrip("/")
    return ContasDaPessoa(
        RepositorioDeContasPostgres.criar_do_banco(configuracao.database_url),
        CifradorScrypt(),
        TokensDeUsoRedis(_redis()),
        TokensJwtHs256(segredo_do_jwt()),
        _enviador_de_email(),
        VerificadorDoGoogleJwks(configuracao.google_client_id)
        if configuracao.google_client_id
        else None,
        lambda token: f"{base}/api/v1/auth/verificar-email?token={token}",
    )


def id_da_conta_logada(
    authorization: Annotated[str | None, Header()] = None,
) -> str | None:
    """O id da conta do token de acesso (`Authorization: Bearer`), sem ir ao banco."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    try:
        return TokensJwtHs256(segredo_do_jwt()).ler(authorization[7:].strip())
    except HTTPException:
        return None


def exigir_conta(
    conta_id: Annotated[str | None, Depends(id_da_conta_logada)],
) -> str:
    if conta_id is None:
        raise HTTPException(
            status_code=401, detail="Entre na sua conta para continuar."
        )
    return conta_id


def _login_recusado(metodo: str, motivo: str) -> None:
    """O motivo vai só para o log; a pessoa vê a mensagem da recusa (sem revelar e-mails)."""
    logger.info(
        "Login recusado: %s",
        motivo,
        extra={"evento": "login_recusado", "metodo": metodo, "motivo": motivo},
    )


def _cadastro_recusado(motivo: str) -> None:
    logger.info(
        "Cadastro recusado: %s",
        motivo,
        extra={"evento": "cadastro_recusado", "motivo": motivo},
    )


# --- modelos -----------------------------------------------------------------------------


class PedidoDeCadastro(BaseModel):
    nome: str
    email: str
    senha: str


class PedidoDeLogin(BaseModel):
    email: str
    senha: str


class PedidoComGoogle(BaseModel):
    id_token: str


class PedidoDeReenvio(BaseModel):
    email: str


class PessoaDaSessao(BaseModel):
    nome: str
    email: str
    identificador: str


class SessaoAberta(BaseModel):
    token_acesso: str
    expira_em_s: int
    pessoa: PessoaDaSessao


class CadastroFeito(BaseModel):
    verificacao_pendente: bool
    email: str


def _cookie_seguro() -> bool:
    return obter_configuracao().url_do_frontend.startswith("https://")


def _responder_sessao(sessao: Sessao, resposta: Response) -> SessaoAberta:
    resposta.set_cookie(
        COOKIE_DE_RENOVACAO,
        sessao.token_renovacao,
        max_age=VALIDADE_DA_RENOVACAO_S,
        path=CAMINHO_DO_COOKIE,
        httponly=True,
        secure=_cookie_seguro(),
        samesite="strict",
    )
    conta = sessao.conta
    return SessaoAberta(
        token_acesso=sessao.token_acesso,
        expira_em_s=sessao.expira_em_s,
        pessoa=PessoaDaSessao(
            nome=conta.nome,
            email=conta.email,
            identificador=conta.identificador_anonimo,
        ),
    )


Contas = Annotated[ContasDaPessoa, Depends(obter_contas)]


# --- rotas -------------------------------------------------------------------------------


@roteador.post(
    "/api/v1/auth/cadastro",
    tags=["conta"],
    summary="Cria a conta e manda o link de verificação por e-mail",
    status_code=201,
)
def cadastrar(
    pedido: PedidoDeCadastro,
    contas: Contas,
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> CadastroFeito:
    try:
        conta = contas.cadastrar(
            pedido.nome, pedido.email, pedido.senha, identificador_anonimo
        )
    except DadosDaContaInvalidos as erro:
        _cadastro_recusado(erro.motivo)
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    except ContaJaExiste as erro:
        _cadastro_recusado(erro.motivo)
        raise HTTPException(status_code=409, detail=str(erro)) from erro
    except EmailIndisponivel as erro:
        _cadastro_recusado("email_indisponivel")
        raise HTTPException(
            status_code=503,
            detail="Não foi possível mandar o e-mail de verificação agora.",
        ) from erro
    logger.info("Conta criada", extra={"evento": "conta_criada", "metodo": "senha"})
    return CadastroFeito(verificacao_pendente=True, email=conta.email)


@roteador.get(
    "/api/v1/auth/verificar-email",
    tags=["conta"],
    summary="Link do e-mail: verifica a conta e volta para o site",
)
def verificar_email(token: str, contas: Contas) -> RedirectResponse:
    verificado = contas.verificar_email(token)
    situacao = "verificado" if verificado else "link-invalido"
    logger.info(
        "Verificação de e-mail",
        extra={
            "evento": "email_verificado"
            if verificado
            else "link_de_verificacao_invalido"
        },
    )
    base = obter_configuracao().url_do_frontend.rstrip("/")
    return RedirectResponse(f"{base}/?email={situacao}", status_code=303)


@roteador.post(
    "/api/v1/auth/reenviar-verificacao",
    tags=["conta"],
    summary="Manda o link de verificação de novo (responde igual com ou sem conta)",
    status_code=202,
)
def reenviar_verificacao(pedido: PedidoDeReenvio, contas: Contas) -> Response:
    try:
        contas.reenviar_verificacao(pedido.email)
    except EmailIndisponivel:
        logger.exception("Falha ao reenviar o e-mail de verificação")
    return Response(status_code=202)


@roteador.post("/api/v1/auth/login", tags=["conta"], summary="Entra com e-mail e senha")
def entrar(pedido: PedidoDeLogin, contas: Contas, resposta: Response) -> SessaoAberta:
    try:
        sessao = contas.entrar(pedido.email, pedido.senha)
    except CredenciaisInvalidas as erro:
        _login_recusado("senha", erro.motivo)
        raise HTTPException(status_code=401, detail=str(erro)) from erro
    except EmailNaoVerificado as erro:
        _login_recusado("senha", erro.motivo)
        raise HTTPException(status_code=403, detail=str(erro)) from erro
    logger.info("Login", extra={"evento": "login", "metodo": "senha"})
    return _responder_sessao(sessao, resposta)


@roteador.post(
    "/api/v1/auth/google", tags=["conta"], summary="Entra ou cria a conta pelo Google"
)
def entrar_com_google(
    pedido: PedidoComGoogle,
    contas: Contas,
    resposta: Response,
    identificador_anonimo: Annotated[
        str | None, Header(alias="X-Identificador-Anonimo")
    ] = None,
) -> SessaoAberta:
    try:
        sessao = contas.entrar_com_google(pedido.id_token, identificador_anonimo)
    except (TokenDoGoogleInvalido, DadosDaContaInvalidos) as erro:
        _login_recusado("google", erro.motivo)
        raise HTTPException(status_code=401, detail=str(erro)) from erro
    except ChavesDoGoogleIndisponiveis as erro:
        _login_recusado("google", "google_indisponivel")
        raise HTTPException(status_code=503, detail=str(erro)) from erro
    if sessao.conta_nova:
        logger.info(
            "Conta criada", extra={"evento": "conta_criada", "metodo": "google"}
        )
    logger.info("Login", extra={"evento": "login", "metodo": "google"})
    return _responder_sessao(sessao, resposta)


@roteador.post(
    "/api/v1/auth/renovar",
    tags=["conta"],
    summary="Troca o cookie de renovação por uma nova sessão",
)
def renovar(
    contas: Contas,
    resposta: Response,
    cookie: Annotated[str | None, Cookie(alias=COOKIE_DE_RENOVACAO)] = None,
) -> SessaoAberta:
    try:
        sessao = contas.renovar(cookie or "")
    except SessaoInvalida as erro:
        raise HTTPException(status_code=401, detail=str(erro)) from erro
    logger.info("Sessão renovada", extra={"evento": "sessao_renovada"})
    return _responder_sessao(sessao, resposta)


@roteador.post(
    "/api/v1/auth/sair", tags=["conta"], summary="Encerra a sessão", status_code=204
)
def sair(
    contas: Contas,
    cookie: Annotated[str | None, Cookie(alias=COOKIE_DE_RENOVACAO)] = None,
) -> Response:
    contas.sair(cookie)
    logger.info("Sessão encerrada", extra={"evento": "sessao_encerrada"})
    resposta = Response(status_code=204)
    resposta.delete_cookie(COOKIE_DE_RENOVACAO, path=CAMINHO_DO_COOKIE)
    return resposta
