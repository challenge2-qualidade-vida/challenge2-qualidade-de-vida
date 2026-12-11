"""Segredos e modelo da produção aplicados pelo deploy (#150), com kubectl e curl falsos."""

import base64
import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "servidor" / "configuracao-deploy.sh"
SEGREDOS = {
    "POSTGRES_PASSWORD": "senha-ficticia",
    "LANGFUSE_PUBLIC_KEY": "publica-ficticia",
    "LANGFUSE_SECRET_KEY": "secreta-ficticia",
    "LANGFUSE_BASE_URL": "https://langfuse.exemplo",
}


@pytest.fixture
def rodar(tmp_path):
    falsos = {
        # no apply guarda o manifesto; no get devolve a senha em uso ou a versão do Secret
        "kubectl": 'case "$*" in\n'
        '*apply*) cat > "$PASTA/manifesto.json" ;;\n'
        "*resourceVersion*) printf 42 ;;\n"
        '*JWT_SEGREDO*) printf %s "${JWT_EM_USO:-}" ;;\n'
        '*"-o json") printf %s "${SECRET_EM_USO:-}" ;;\n'
        '*) printf %s "${SENHA_EM_USO:-}" ;;\n'
        "esac",
        "curl": 'exit "${CURL_SAIDA:-0}"',
    }
    for nome, corpo in falsos.items():
        arquivo = tmp_path / nome
        arquivo.write_text(f"#!/usr/bin/env bash\n{corpo}\n")
        arquivo.chmod(0o755)

    def _rodar(comando, **variaveis):
        ambiente = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "PASTA": str(tmp_path)}
        return subprocess.run(
            ["bash", str(SCRIPT), comando],
            check=False,
            env=ambiente | variaveis,
            capture_output=True,
            text=True,
        )

    _rodar.manifesto = tmp_path / "manifesto.json"
    return _rodar


def test_cria_o_secret_com_os_valores_do_ambiente(rodar):
    resultado = rodar("segredos", **SEGREDOS)

    assert resultado.returncode == 0, resultado.stderr
    dados = json.loads(rodar.manifesto.read_text())["data"]
    assert {c: base64.b64decode(v).decode() for c, v in dados.items()} == SEGREDOS
    assert "ficticia" not in resultado.stdout + resultado.stderr


def test_sem_secrets_mantem_o_secret_do_cluster(rodar):
    assert rodar("segredos").returncode == 0
    assert not rodar.manifesto.exists()


def test_recusa_secrets_incompletos(rodar):
    resultado = rodar("segredos", POSTGRES_PASSWORD="senha-ficticia")

    assert resultado.returncode != 0
    assert "LANGFUSE_SECRET_KEY" in resultado.stderr
    assert not rodar.manifesto.exists()


def test_recusa_senha_do_banco_diferente_da_em_uso(rodar):
    outra = base64.b64encode(b"outra-senha").decode()

    assert rodar("conferir", SENHA_EM_USO=outra, **SEGREDOS).returncode != 0


def test_aceita_a_senha_do_banco_em_uso(rodar):
    mesma = base64.b64encode(b"senha-ficticia").decode()

    assert rodar("conferir", SENHA_EM_USO=mesma, **SEGREDOS).returncode == 0


@pytest.mark.parametrize(
    ("modelo", "saida_do_curl"),
    [("modelo-ausente:1b", "22"), ('x"; rm -rf /', "0")],
)
def test_recusa_modelo_ausente_ou_invalido(rodar, modelo, saida_do_curl):
    assert (
        rodar("conferir", OLLAMA_MODELO=modelo, CURL_SAIDA=saida_do_curl).returncode
        != 0
    )


def test_patches_levam_o_modelo_para_api_e_os_workers(rodar):
    saida = rodar("patches", OLLAMA_MODELO="qwen2.5:7b").stdout

    # a API, o worker dos recibos e o worker-retreino (que avalia a base nova, spec 179)
    assert saida.count('value: "qwen2.5:7b"') == 3
    assert saida.count('economia/segredos-versao: "42"') == 3
    assert "name: worker-retreino" in saida


def test_patches_sem_modelo_deixam_o_padrao_do_codigo(rodar):
    assert "OLLAMA_MODELO" not in rodar("patches").stdout


def _decodificar(manifesto):
    dados = json.loads(manifesto.read_text())["data"]
    return {c: base64.b64decode(v).decode() for c, v in dados.items()}


def test_segredos_da_conta_entram_quando_existem_no_github(rodar):
    conta = {"JWT_SEGREDO": "jwt-ficticio", "SMTP_SENHA": "smtp-ficticio"}

    assert rodar("segredos", **SEGREDOS, **conta).returncode == 0

    assert _decodificar(rodar.manifesto) == SEGREDOS | conta


def test_segredo_da_conta_ausente_no_github_fica_o_do_cluster(rodar):
    em_uso = {
        "data": {
            "JWT_SEGREDO": base64.b64encode(b"jwt-do-cluster").decode(),
            "SMTP_SENHA": base64.b64encode(b"smtp-antigo").decode(),
        }
    }

    resultado = rodar(
        "segredos",
        SECRET_EM_USO=json.dumps(em_uso),
        SMTP_SENHA="smtp-novo",
        **SEGREDOS,
    )

    assert resultado.returncode == 0, resultado.stderr
    dados = _decodificar(rodar.manifesto)
    assert dados["JWT_SEGREDO"] == "jwt-do-cluster"
    assert dados["SMTP_SENHA"] == "smtp-novo"


def test_conferir_avisa_quando_falta_o_jwt_segredo(rodar):
    sem_jwt = rodar("conferir", **SEGREDOS)
    com_jwt_no_cluster = rodar("conferir", JWT_EM_USO="eA==", **SEGREDOS)

    assert sem_jwt.returncode == 0
    assert "JWT_SEGREDO" in sem_jwt.stderr
    assert "JWT_SEGREDO" not in com_jwt_no_cluster.stderr
