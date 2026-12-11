"""Disparo da DAG `extracao_de_receitas` pela API REST do Airflow 3 (#179).

Pede um token em `POST /auth/token` (SimpleAuthManager) e cria a execução em
`POST /api/v2/dags/<dag>/dagRuns`. Um `dag_run_id` repetido responde 409: é assim que o
mesmo pedido não roda duas vezes. Usa só a biblioteca padrão, sem dependência nova.
"""

import json
import urllib.error
import urllib.request
from typing import Any

TEMPO_LIMITE_S = 10


class FalhaNoAirflow(RuntimeError):
    """O Airflow recusou o pedido ou está fora do ar."""


class DisparadorAirflow:
    def __init__(
        self,
        url: str,
        usuario: str,
        senha: str,
        dag_id: str = "extracao_de_receitas",
        abrir=urllib.request.urlopen,
    ):
        self._url = url.rstrip("/")
        self._usuario = usuario
        self._senha = senha
        self._dag_id = dag_id
        self._abrir = abrir

    def _post(self, caminho: str, corpo: dict, token: str | None = None) -> Any:
        cabecalhos = {"Content-Type": "application/json"}
        if token:
            cabecalhos["Authorization"] = f"Bearer {token}"
        pedido = urllib.request.Request(
            f"{self._url}{caminho}",
            data=json.dumps(corpo).encode(),
            headers=cabecalhos,
            method="POST",
        )
        with self._abrir(pedido, timeout=TEMPO_LIMITE_S) as resposta:
            return json.loads(resposta.read() or b"{}")

    def _token(self) -> str:
        try:
            dados = self._post(
                "/auth/token", {"username": self._usuario, "password": self._senha}
            )
        except (urllib.error.URLError, TimeoutError) as erro:
            raise FalhaNoAirflow(f"Sem o token do Airflow: {erro}") from erro
        token = dados.get("access_token")
        if not token:
            raise FalhaNoAirflow("O Airflow não devolveu o token de acesso.")
        return token

    def disparar(self, id_da_execucao: str, conf: dict) -> bool:
        token = self._token()
        try:
            self._post(
                f"/api/v2/dags/{self._dag_id}/dagRuns",
                # o logical_date é obrigatório no corpo, nem que seja nulo
                {"dag_run_id": id_da_execucao, "logical_date": None, "conf": conf},
                token,
            )
        except urllib.error.HTTPError as erro:
            if erro.code == 409:
                return False
            raise FalhaNoAirflow(
                f"O Airflow recusou o disparo ({erro.code})."
            ) from erro
        except (urllib.error.URLError, TimeoutError) as erro:
            raise FalhaNoAirflow(f"Airflow fora do ar: {erro}") from erro
        return True
