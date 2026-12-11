"""Issue e PR de revisão das receitas da web pela API REST do GitHub (spec 179).

O commit sai de uma vez, pela API de dados do Git (árvore, commit e ramo), a partir da
`develop`. Usa só a biblioteca padrão. O token fica no Secret `retreino-segredos` do k3s e
precisa das permissões de conteúdo, issues e pull requests no repositório.
"""

import json
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any

API = "https://api.github.com"
TEMPO_LIMITE_S = 30


class FalhaNoGitHub(RuntimeError):
    """O GitHub recusou o pedido; a mensagem traz o status, nunca o token."""


class RevisaoNoGitHub:
    def __init__(
        self,
        token: str,
        repositorio: str,
        base: str = "develop",
        abrir=urllib.request.urlopen,
    ) -> None:
        if not token:
            raise FalhaNoGitHub("Sem o token do GitHub (GITHUB_TOKEN_RETREINO).")
        self._token = token
        self._repositorio = repositorio
        self._base = base
        self._abrir = abrir

    def _pedir(self, metodo: str, caminho: str, corpo: Any = None) -> Any:
        pedido = urllib.request.Request(
            f"{API}/repos/{self._repositorio}{caminho}",
            data=json.dumps(corpo).encode() if corpo is not None else None,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
            },
            method=metodo,
        )
        try:
            with self._abrir(pedido, timeout=TEMPO_LIMITE_S) as resposta:
                return json.loads(resposta.read() or b"null")
        except urllib.error.HTTPError as erro:
            raise FalhaNoGitHub(f"{metodo} {caminho}: {erro.code}") from erro

    def pr_aberto(self, final_do_ramo: str) -> str | None:
        prs = self._pedir("GET", f"/pulls?state=open&base={self._base}&per_page=100")
        for pr in prs or []:
            if pr["head"]["ref"].endswith(final_do_ramo):
                return pr["html_url"]
        return None

    def abrir_issue(self, titulo: str, corpo: str, rotulos: Sequence[str]) -> int:
        issue = self._pedir(
            "POST", "/issues", {"title": titulo, "body": corpo, "labels": list(rotulos)}
        )
        return int(issue["number"])

    def abrir_pr(
        self,
        ramo: str,
        arquivos: dict[str, str],
        mensagem: str,
        titulo: str,
        corpo: str,
        rotulos: Sequence[str],
    ) -> str:
        topo = self._pedir("GET", f"/git/ref/heads/{self._base}")["object"]["sha"]
        arvore_base = self._pedir("GET", f"/git/commits/{topo}")["tree"]["sha"]
        arvore = self._pedir(
            "POST",
            "/git/trees",
            {
                "base_tree": arvore_base,
                "tree": [
                    {
                        "path": caminho,
                        "mode": "100644",
                        "type": "blob",
                        "content": texto,
                    }
                    for caminho, texto in sorted(arquivos.items())
                ],
            },
        )["sha"]
        commit = self._pedir(
            "POST",
            "/git/commits",
            {"message": mensagem, "tree": arvore, "parents": [topo]},
        )["sha"]
        self._pedir("POST", "/git/refs", {"ref": f"refs/heads/{ramo}", "sha": commit})
        pr = self._pedir(
            "POST",
            "/pulls",
            {"title": titulo, "head": ramo, "base": self._base, "body": corpo},
        )
        self._pedir("POST", f"/issues/{pr['number']}/labels", {"labels": list(rotulos)})
        return pr["html_url"]
