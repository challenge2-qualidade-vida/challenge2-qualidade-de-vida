"""Senha, tokens, Google e e-mail das contas (spec 180-feedback-e-llmops, fase 2b).

- Senha: `scrypt` da biblioteca padrão, com sal aleatório; comparação em tempo constante.
- Token de acesso: JWT HS256 de 15 minutos, assinado com `JWT_SEGREDO`.
- Tokens de uso único (renovação e verificação do e-mail): aleatórios, guardados no Redis só
  como hash SHA-256, com validade. Consumir apaga.
- Google: o ID token é conferido pelas chaves públicas do Google (RS256, `cryptography`),
  pelo emissor, pelo público (o client ID) e pela validade.
- E-mail: SMTP. No ambiente local sem SMTP, o link sai no log, para testar sem servidor.
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import smtplib
import ssl
import time
import urllib.request
from collections.abc import Callable
from email.message import EmailMessage
from typing import Any

from economia.conversa.aplicacao.contas import DadosDoGoogle, TokenDoGoogleInvalido

logger = logging.getLogger(__name__)

# parâmetros do scrypt: 16 MiB de memória por hash (n * r * 128 bytes)
_N, _R, _P, _TAMANHO = 2**14, 8, 1, 64


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


class CifradorScrypt:
    def gerar(self, senha: str) -> str:
        sal = os.urandom(16)
        derivado = hashlib.scrypt(
            senha.encode(), salt=sal, n=_N, r=_R, p=_P, dklen=_TAMANHO
        )
        return f"scrypt${_N}${_R}${_P}${_b64(sal)}${_b64(derivado)}"

    def conferir(self, senha: str, guardado: str) -> bool:
        try:
            nome, n, r, p, sal, esperado = guardado.split("$")
            if nome != "scrypt":
                return False
            derivado = hashlib.scrypt(
                senha.encode(),
                salt=_de_b64(sal),
                n=int(n),
                r=int(r),
                p=int(p),
                dklen=len(_de_b64(esperado)),
            )
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(derivado, _de_b64(esperado))


class TokensJwtHs256:
    """JWT HS256 mínimo: só o que o token de acesso usa (`sub`, `iat`, `exp`)."""

    def __init__(self, segredo: str, relogio: Callable[[], float] = time.time):
        if len(segredo) < 32:
            raise ValueError("JWT_SEGREDO precisa ter pelo menos 32 caracteres.")
        self._segredo = segredo.encode()
        self._relogio = relogio

    def _assinar(self, conteudo: str) -> str:
        return _b64(hmac.new(self._segredo, conteudo.encode(), hashlib.sha256).digest())

    def emitir(self, conta_id: str, validade_s: int) -> str:
        agora = int(self._relogio())
        cabecalho = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
        corpo = _b64(
            json.dumps(
                {"sub": conta_id, "iat": agora, "exp": agora + validade_s}
            ).encode()
        )
        return f"{cabecalho}.{corpo}.{self._assinar(f'{cabecalho}.{corpo}')}"

    def ler(self, token: str) -> str | None:
        try:
            cabecalho, corpo, assinatura = token.split(".")
            if json.loads(_de_b64(cabecalho)).get("alg") != "HS256":
                return None
            if not hmac.compare_digest(
                assinatura, self._assinar(f"{cabecalho}.{corpo}")
            ):
                return None
            dados = json.loads(_de_b64(corpo))
        except (ValueError, TypeError, AttributeError):
            return None
        if not isinstance(dados.get("exp"), int) or dados["exp"] <= self._relogio():
            return None
        return dados.get("sub")


class TokensDeUsoRedis:
    PREFIXO = "economia:token:"

    def __init__(self, cliente: Any):
        self._cliente = cliente

    def _chave(self, tipo: str, token: str) -> str:
        return f"{self.PREFIXO}{tipo}:{hashlib.sha256(token.encode()).hexdigest()}"

    def criar(self, tipo: str, conta_id: str, validade_s: int) -> str:
        token = secrets.token_urlsafe(32)
        self._cliente.set(self._chave(tipo, token), conta_id, ex=validade_s)
        return token

    def consumir(self, tipo: str, token: str) -> str | None:
        if not token:
            return None
        valor = self._cliente.getdel(self._chave(tipo, token))
        if valor is None:
            return None
        return valor.decode() if isinstance(valor, bytes) else valor

    def apagar(self, tipo: str, token: str) -> None:
        self._cliente.delete(self._chave(tipo, token))


# --- Google ----------------------------------------------------------------------------

URL_DAS_CHAVES_DO_GOOGLE = "https://www.googleapis.com/oauth2/v3/certs"
EMISSORES_DO_GOOGLE = {"accounts.google.com", "https://accounts.google.com"}
_VALIDADE_DAS_CHAVES_S = 60 * 60


def _buscar_chaves() -> dict:
    with urllib.request.urlopen(URL_DAS_CHAVES_DO_GOOGLE, timeout=5) as resposta:
        return json.loads(resposta.read())


class ChavesDoGoogleIndisponiveis(RuntimeError):
    """As chaves públicas do Google não puderam ser buscadas (rede ou certificado)."""


class VerificadorDoGoogleJwks:
    def __init__(
        self,
        client_id: str,
        buscar_chaves: Callable[[], dict] = _buscar_chaves,
        relogio: Callable[[], float] = time.time,
    ):
        self._client_id = client_id
        self._buscar = buscar_chaves
        self._relogio = relogio
        self._chaves: dict[str, Any] = {}
        self._buscadas_em = 0.0

    def _chave(self, kid: str) -> Any:
        from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers

        vencidas = self._relogio() - self._buscadas_em > _VALIDADE_DAS_CHAVES_S
        if vencidas or kid not in self._chaves:
            inicio = time.perf_counter()
            try:
                publicadas = self._buscar().get("keys", [])
            except (OSError, ValueError) as erro:
                # rede, certificado ou resposta inválida: o login pelo Google fica
                # indisponível (503), e não "token inválido"
                logger.exception(
                    "Não foi possível buscar as chaves do Google",
                    extra={
                        "evento": "chaves_do_google_indisponiveis",
                        "tipo_do_erro": type(erro).__name__,
                        "duracao_ms": round((time.perf_counter() - inicio) * 1000),
                    },
                )
                raise ChavesDoGoogleIndisponiveis(
                    "O login pelo Google está indisponível agora."
                ) from erro
            self._chaves = {
                chave["kid"]: RSAPublicNumbers(
                    int.from_bytes(_de_b64(chave["e"]), "big"),
                    int.from_bytes(_de_b64(chave["n"]), "big"),
                ).public_key()
                for chave in publicadas
                if chave.get("kty") == "RSA"
            }
            self._buscadas_em = self._relogio()
            logger.info(
                "Chaves do Google atualizadas",
                extra={
                    "evento": "chaves_do_google_atualizadas",
                    "quantidade": len(self._chaves),
                    "duracao_ms": round((time.perf_counter() - inicio) * 1000),
                },
            )
        if kid not in self._chaves:
            raise TokenDoGoogleInvalido(
                "Chave do Google desconhecida.", "google_chave_desconhecida"
            )
        return self._chaves[kid]

    def verificar(self, id_token: str) -> DadosDoGoogle:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding

        try:
            cabecalho_b64, corpo_b64, assinatura_b64 = id_token.split(".")
            cabecalho = json.loads(_de_b64(cabecalho_b64))
            dados = json.loads(_de_b64(corpo_b64))
            assinatura = _de_b64(assinatura_b64)
        except (ValueError, TypeError, AttributeError) as erro:
            raise TokenDoGoogleInvalido(
                "Token do Google mal formado.", "google_mal_formado"
            ) from erro
        if cabecalho.get("alg") != "RS256":
            raise TokenDoGoogleInvalido(
                "Algoritmo do token do Google não aceito.", "google_algoritmo"
            )
        try:
            self._chave(cabecalho.get("kid", "")).verify(
                assinatura,
                f"{cabecalho_b64}.{corpo_b64}".encode(),
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        except InvalidSignature as erro:
            raise TokenDoGoogleInvalido(
                "Assinatura do Google inválida.", "google_assinatura"
            ) from erro
        if dados.get("iss") not in EMISSORES_DO_GOOGLE:
            raise TokenDoGoogleInvalido(
                "Emissor do token não é o Google.", "google_emissor"
            )
        if dados.get("aud") != self._client_id:
            raise TokenDoGoogleInvalido(
                "O token do Google é de outro aplicativo.", "google_publico"
            )
        if not isinstance(dados.get("exp"), int) or dados["exp"] <= self._relogio():
            raise TokenDoGoogleInvalido("O token do Google venceu.", "google_vencido")
        verificado = dados.get("email_verified") in (True, "true")
        return DadosDoGoogle(
            sub=str(dados.get("sub", "")),
            email=str(dados.get("email", "")),
            nome=str(dados.get("name") or ""),
            email_verificado=verificado,
        )


# --- e-mail ----------------------------------------------------------------------------


def _mensagem_de_verificacao(remetente: str, email: str, nome: str, link: str):
    mensagem = EmailMessage()
    mensagem["Subject"] = "Confirme o seu e-mail no EconoMIA"
    mensagem["From"] = remetente
    mensagem["To"] = email
    mensagem.set_content(
        f"Olá, {nome}!\n\n"
        "Para ativar a sua conta no EconoMIA, abra o link abaixo. Ele vale por 24 horas.\n\n"
        f"{link}\n\n"
        "Se você não criou esta conta, ignore este e-mail.\n"
    )
    return mensagem


class EnviadorDeEmailSmtp:
    def __init__(self, host: str, porta: int, usuario: str, senha: str, remetente: str):
        self._host, self._porta = host, porta
        self._usuario, self._senha = usuario, senha
        self._remetente = remetente

    def enviar_verificacao(self, email: str, nome: str, link: str) -> None:
        """Manda o e-mail com o TLS conferido (certificado e nome do servidor). Uma falha do
        SMTP vira `EmailIndisponivel`, com o tipo do erro e o código SMTP no log, nunca o
        e-mail da pessoa nem o link."""
        mensagem = _mensagem_de_verificacao(self._remetente, email, nome, link)
        contexto = ssl.create_default_context()
        inicio = time.perf_counter()
        try:
            if self._porta == 465:
                servidor = smtplib.SMTP_SSL(
                    self._host, self._porta, timeout=10, context=contexto
                )
            else:
                servidor = smtplib.SMTP(self._host, self._porta, timeout=10)
            with servidor:
                if self._porta == 587:
                    servidor.starttls(context=contexto)
                if self._usuario:
                    servidor.login(self._usuario, self._senha)
                servidor.send_message(mensagem)
        except (smtplib.SMTPException, OSError) as erro:
            logger.exception(
                "Falha ao mandar o e-mail de verificação",
                extra={
                    "evento": "email_de_verificacao_falhou",
                    "tipo_do_erro": type(erro).__name__,
                    "codigo_smtp": getattr(erro, "smtp_code", None),
                    "duracao_ms": round((time.perf_counter() - inicio) * 1000),
                },
            )
            raise EmailIndisponivel("Não foi possível mandar o e-mail agora.") from erro
        logger.info(
            "E-mail de verificação enviado",
            extra={
                "evento": "email_de_verificacao_enviado",
                "duracao_ms": round((time.perf_counter() - inicio) * 1000),
            },
        )


class EnviadorDeEmailNoLog:
    """Só no ambiente local, sem SMTP: o link aparece no log da API para o teste manual."""

    def enviar_verificacao(self, email: str, nome: str, link: str) -> None:
        logger.warning(
            "E-mail de verificação (ambiente local, sem SMTP): %s",
            link,
            extra={"evento": "email_de_verificacao_local"},
        )


class EmailIndisponivel(RuntimeError):
    """Fora do ambiente local, o cadastro precisa de um SMTP configurado."""


class EnviadorDeEmailAusente:
    def enviar_verificacao(self, email: str, nome: str, link: str) -> None:
        raise EmailIndisponivel("O envio de e-mail não está configurado.")
