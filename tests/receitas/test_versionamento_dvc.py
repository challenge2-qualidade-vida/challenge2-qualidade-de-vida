"""Versões das receitas da web no DVC (spec 179, decisão de 11/12/2026), com o `dvc` falso."""

import subprocess
from pathlib import Path

import pytest

from economia.receitas.aplicacao.esteira_de_receitas import (
    abrir_pr_do_ponteiro,
    gravar_na_base,
    manifesto_da_colecao,
    md5_do_ponteiro,
)
from economia.receitas.infraestrutura.versionamento_dvc import (
    FalhaNoDvc,
    VersionamentoNoDvc,
)

PONTEIRO = """outs:
- md5: 3f2b8c1e7a4d.dir
  size: 120
  nfiles: 2
  hash: md5
  path: receitas-web
"""


class DvcFalso:
    """Guarda os comandos e simula o `dvc add` gravando o ponteiro."""

    def __init__(self, raiz: Path, falhar: str | None = None):
        self.raiz = raiz
        self.comandos: list[list[str]] = []
        self.falhar = falhar

    def __call__(self, comando, cwd, **opcoes):
        self.comandos.append(comando[1:])
        if self.falhar and self.falhar in comando:
            return subprocess.CompletedProcess(
                comando, 1, "", "erro com token-ficticio"
            )
        if comando[1] == "init":
            (Path(cwd) / ".dvc").mkdir()
        if comando[1] == "add":
            pasta = Path(cwd) / comando[2]
            pasta.parent.mkdir(parents=True, exist_ok=True)
            pasta.with_name(f"{pasta.name}.dvc").write_text(PONTEIRO)
        return subprocess.CompletedProcess(comando, 0, "", "")


def _versionamento(tmp_path, **opcoes):
    dvc = DvcFalso(tmp_path, opcoes.pop("falhar", None))
    pasta = Path("data/base-conhecimento/receitas-web")
    return (
        VersionamentoNoDvc(raiz=tmp_path, pasta=pasta, executar=dvc, **opcoes),
        dvc,
        tmp_path / pasta,
    )


def _receita(titulo):
    return {
        "titulo": titulo,
        "ingredientes": ["1 chuchu"],
        "modo_de_preparo": ["Refogue."],
        "fonte": {
            "titulo": titulo,
            "instituicao": "receitas.exemplo.test",
            "url": f"https://receitas.exemplo.test/{titulo}",
            "licenca": None,
        },
        "lacuna": ["chuchu"],
    }


def test_md5_do_ponteiro():
    assert md5_do_ponteiro(PONTEIRO) == "3f2b8c1e7a4d"
    assert md5_do_ponteiro(None) is None
    assert md5_do_ponteiro("outs: []") is None


def test_gravar_na_base_grava_so_as_novas_e_registra_a_versao(tmp_path):
    versionamento, dvc, pasta = _versionamento(tmp_path)

    gravacao = gravar_na_base(
        [_receita("Chuchu"), _receita("Sopa")], pasta, versionamento
    )

    assert len(gravacao.novas) == 2 and gravacao.ponteiro == PONTEIRO
    assert ["add", "data/base-conhecimento/receitas-web"] in dvc.comandos
    assert ["init", "--no-scm", "--force"] in dvc.comandos

    dvc.comandos.clear()
    repetida = gravar_na_base([_receita("Chuchu")], pasta, versionamento)
    assert repetida.novas == () and repetida.ponteiro == PONTEIRO
    assert dvc.comandos == []


def test_remoto_e_token_so_na_configuracao_local(tmp_path):
    versionamento, dvc, _ = _versionamento(
        tmp_path, remoto_url="https://dagshub.test/x.dvc", usuario="u", token="t"
    )
    versionamento.registrar()
    versionamento.enviar()

    assert [
        "remote",
        "add",
        "--default",
        "--force",
        "origin",
        "https://dagshub.test/x.dvc",
    ] in dvc.comandos
    assert ["remote", "modify", "--local", "origin", "password", "t"] in dvc.comandos
    assert dvc.comandos[-1] == ["push", "data/base-conhecimento/receitas-web.dvc"]


def test_enviar_sem_remoto_explica(tmp_path):
    versionamento, _, _ = _versionamento(tmp_path)
    with pytest.raises(FalhaNoDvc, match="DVC_REMOTO_URL"):
        versionamento.enviar()


def test_falha_do_dvc_nao_mostra_o_token(tmp_path):
    versionamento, _, _ = _versionamento(
        tmp_path,
        remoto_url="https://r.test",
        usuario="u",
        token="token-ficticio",
        falhar="add",
    )
    with pytest.raises(FalhaNoDvc) as erro:
        versionamento.registrar()
    assert "token-ficticio" not in str(erro.value) and "***" in str(erro.value)


def test_voltar_para_um_ponteiro_ou_para_sem_receitas(tmp_path):
    versionamento, dvc, pasta = _versionamento(tmp_path)
    pasta.mkdir(parents=True)
    (pasta / "a.json").write_text("{}")

    versionamento.voltar_para(PONTEIRO)
    assert dvc.comandos[-1] == [
        "checkout",
        "--force",
        "data/base-conhecimento/receitas-web.dvc",
    ]
    assert versionamento.ponteiro() == PONTEIRO

    versionamento.voltar_para(None)
    assert pasta.is_dir() and not any(pasta.iterdir())
    assert versionamento.ponteiro() is None


def test_puxar_base_traz_o_raw_e_as_receitas_que_faltam(tmp_path):
    versionamento, dvc, pasta = _versionamento(tmp_path, remoto_url="https://r.test")
    (tmp_path / "data").mkdir()
    (tmp_path / "data/raw.dvc").write_text(PONTEIRO.replace("3f2b8c1e7a4d", "raw111"))
    pasta.parent.mkdir(parents=True)
    pasta.with_name("receitas-web.dvc").write_text(PONTEIRO)

    versoes = versionamento.puxar_base()

    assert versoes == {"base_fixa": "raw111", "receitas_web": "3f2b8c1e7a4d"}
    assert ["pull", "data/raw.dvc"] in dvc.comandos
    assert ["pull", "data/base-conhecimento/receitas-web.dvc"] in dvc.comandos


def test_puxar_base_sem_remoto_usa_o_que_ja_esta_aqui(tmp_path):
    versionamento, dvc, _ = _versionamento(tmp_path)
    assert versionamento.puxar_base() == {"base_fixa": None, "receitas_web": None}
    assert dvc.comandos == []


class GitFalso:
    def __init__(self):
        self.issues, self.prs = [], []

    def abrir_issue(self, titulo, corpo, rotulos):
        self.issues.append(titulo)
        return 900

    def abrir_pr(self, ramo, arquivos, mensagem, titulo, corpo, rotulos):
        self.prs.append(
            {"ramo": ramo, "arquivos": arquivos, "titulo": titulo, "corpo": corpo}
        )
        return "https://github.test/pr/1"


def test_pr_do_ponteiro_leva_so_o_ponteiro_da_colecao():
    manifesto = manifesto_da_colecao(
        "base_conhecimento_e5_abc",
        "abc",
        PONTEIRO,
        "raw111",
        "2026-12-11",
        ["b.json", "a.json"],
    )
    git = GitFalso()

    link = abrir_pr_do_ponteiro(manifesto, git)

    assert link == "https://github.test/pr/1"
    [pr] = git.prs
    assert pr["arquivos"] == {"data/base-conhecimento/receitas-web.dvc": PONTEIRO}
    assert pr["ramo"] == "chore/900-dados-receitas-web-3f2b8c1e7a"
    assert pr["titulo"].startswith("chore(dados): ")
    assert "Closes #900" in pr["corpo"] and "Refs #179" in pr["corpo"]
    assert pr["corpo"].index("a.json") < pr["corpo"].index("b.json")


def test_sem_receitas_da_web_nao_ha_pr_do_ponteiro():
    manifesto = manifesto_da_colecao("c", "h", None, None, "2026-12-11")
    git = GitFalso()
    assert abrir_pr_do_ponteiro(manifesto, git) is None
    assert git.prs == git.issues == []
