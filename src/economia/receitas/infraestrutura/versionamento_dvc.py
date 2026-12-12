"""Versões das receitas da web e da base fixa no DVC, no worker-retreino (spec 179).

O worker roda numa imagem sem o Git: o DVC trabalha sem SCM (`dvc init --no-scm`) na raiz da
aplicação (`/app`), com o cache em `data/.dvc-cache`, que fica na pasta de dados do servidor e
sobrevive à troca do pod. O remoto é o mesmo do repositório (DagsHub, decisão de 01/12/2026),
com o endereço e o token vindos do ambiente (Secret `retreino-segredos`), gravados só na
configuração local do pod (`.dvc/config.local`), nunca no repositório.

Os ponteiros ficam nos mesmos caminhos do repositório (`data/raw.dvc` e
`data/base-conhecimento/receitas-web.dvc`), para o PR do ponteiro levar o arquivo como está.
"""

import logging
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from economia.receitas.aplicacao.esteira_de_receitas import md5_do_ponteiro

logger = logging.getLogger(__name__)

PASTA_DAS_RECEITAS_DA_WEB = Path("data/base-conhecimento/receitas-web")
PONTEIRO_DA_BASE_FIXA = Path("data/raw.dvc")
PASTA_DO_CACHE = Path("data/.dvc-cache")
REMOTO = "origin"
TEMPO_LIMITE_S = 3600


class FalhaNoDvc(RuntimeError):
    """Um comando do DVC falhou; a mensagem traz o comando e a saída, nunca o token."""


def _ponteiro_de(pasta: Path) -> Path:
    return pasta.with_name(f"{pasta.name}.dvc")


class VersionamentoNoDvc:
    def __init__(
        self,
        raiz: Path = Path("."),
        pasta: Path = PASTA_DAS_RECEITAS_DA_WEB,
        remoto_url: str | None = None,
        usuario: str | None = None,
        token: str | None = None,
        executar: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    ) -> None:
        self._raiz = Path(raiz)
        self._pasta = Path(pasta)
        self._remoto_url = remoto_url
        self._usuario = usuario
        self._token = token
        self._executar = executar
        self._pronto = False

    @property
    def _arquivo_do_ponteiro(self) -> Path:
        return self._raiz / _ponteiro_de(self._pasta)

    def _dvc(self, *argumentos: str) -> str:
        comando = ["dvc", *argumentos]
        resultado = self._executar(
            comando,
            cwd=self._raiz,
            capture_output=True,
            text=True,
            timeout=TEMPO_LIMITE_S,
            check=False,
        )
        if resultado.returncode != 0:
            visivel = " ".join(a for a in comando if a != self._token)
            saida = (resultado.stderr or resultado.stdout or "").replace(
                self._token or "\0", "***"
            )
            raise FalhaNoDvc(f"{visivel}: {saida.strip()[-500:]}")
        return resultado.stdout

    def _preparar(self) -> None:
        """Cria o repositório do DVC sem Git e liga o remoto, uma vez por processo."""
        if self._pronto:
            return
        if not (self._raiz / ".dvc").is_dir():
            self._dvc("init", "--no-scm", "--force")
        self._dvc("config", "core.analytics", "false")
        self._dvc("cache", "dir", str(PASTA_DO_CACHE))
        if self._remoto_url:
            self._dvc("remote", "add", "--default", "--force", REMOTO, self._remoto_url)
            if self._usuario and self._token:
                self._dvc("remote", "modify", "--local", REMOTO, "auth", "basic")
                self._dvc("remote", "modify", "--local", REMOTO, "user", self._usuario)
                self._dvc(
                    "remote", "modify", "--local", REMOTO, "password", self._token
                )
        self._pronto = True

    def ponteiro(self) -> str | None:
        if not self._arquivo_do_ponteiro.is_file():
            return None
        return self._arquivo_do_ponteiro.read_text(encoding="utf-8")

    def registrar(self) -> str:
        self._preparar()
        self._dvc("add", str(self._pasta))
        ponteiro = self.ponteiro()
        if ponteiro is None:
            raise FalhaNoDvc(f"dvc add {self._pasta}: o ponteiro não foi gravado")
        logger.info(
            "Versão das receitas da web registrada",
            extra={"evento": "retreino_dvc_add", "md5": md5_do_ponteiro(ponteiro)},
        )
        return ponteiro

    def voltar_para(self, ponteiro: str | None) -> None:
        pasta = self._raiz / self._pasta
        if ponteiro is None:
            # a versão sem receitas da web: a pasta fica vazia e o ponteiro sai
            if pasta.is_dir():
                shutil.rmtree(pasta)
            pasta.mkdir(parents=True, exist_ok=True)
            self._arquivo_do_ponteiro.unlink(missing_ok=True)
        else:
            self._preparar()
            self._arquivo_do_ponteiro.write_text(ponteiro, encoding="utf-8")
            self._dvc("checkout", "--force", str(_ponteiro_de(self._pasta)))
        logger.info(
            "Receitas da web de volta a uma versão anterior",
            extra={"evento": "retreino_dvc_volta", "md5": md5_do_ponteiro(ponteiro)},
        )

    def enviar(self) -> None:
        if not self._remoto_url:
            raise FalhaNoDvc(
                "Sem o remoto do DVC (DVC_REMOTO_URL): a versão não foi enviada."
            )
        self._preparar()
        self._dvc("push", str(_ponteiro_de(self._pasta)))

    def puxar_base(self) -> dict[str, str | None]:
        """Traz a base fixa e, se a pasta das receitas da web não está aqui, a versão do
        ponteiro. Sem remoto, usa o que já está na pasta de dados."""
        base_fixa = self._raiz / PONTEIRO_DA_BASE_FIXA
        md5_fixa = (
            md5_do_ponteiro(base_fixa.read_text(encoding="utf-8"))
            if base_fixa.is_file()
            else None
        )
        if self._remoto_url:
            self._preparar()
            if base_fixa.is_file():
                self._dvc("pull", str(PONTEIRO_DA_BASE_FIXA))
            pasta = self._raiz / self._pasta
            sem_receitas = not pasta.is_dir() or not any(pasta.glob("*.json"))
            if self.ponteiro() and sem_receitas:
                self._dvc("pull", str(_ponteiro_de(self._pasta)))
        return {
            "base_fixa": md5_fixa,
            "receitas_web": md5_do_ponteiro(self.ponteiro()),
        }
