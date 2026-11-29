import json

import pytest

from economia.compartilhado.aprovacao_da_avaliacao import (
    ARQUIVO_DE_LIMITES,
    Conjunto,
    Regra,
    aprovado,
    aprovar,
    carregar_conjuntos,
    main,
    tabela_markdown,
)

LINHA_DE_BASE = {
    "modelo_llm": "qwen2.5:7b",
    "colecao": "base_conhecimento_e5",
    "acuracia": 0.90,
    "recusa_correta": 1.0,
    "hit": 0.80,
    "latencia_media": 3.0,
}

CONJUNTO = Conjunto(
    nome="receitas",
    linha_de_base=ARQUIVO_DE_LIMITES.parent / "inexistente.json",
    comparaveis=("modelo_llm", "colecao"),
    regras=(
        Regra("acuracia", "queda_maxima", 0.03),
        Regra("recusa_correta", "minimo", 1.0),
        Regra("hit", "queda_maxima", 0.05),
        Regra("latencia_media", "aumento_relativo_maximo", 1.0),
    ),
)


def _com(**mudancas):
    return LINHA_DE_BASE | mudancas


def test_aprova_execucao_igual_a_linha_de_base():
    conferencias = aprovar(LINHA_DE_BASE, LINHA_DE_BASE, CONJUNTO)

    assert aprovado(conferencias)
    assert len(conferencias) == 4


def test_aprova_queda_exatamente_no_limite():
    # 0.90 - 0.87 dá 0.030000000000000027 em ponto flutuante
    assert aprovado(aprovar(LINHA_DE_BASE, _com(acuracia=0.87), CONJUNTO))


def test_reprova_queda_acima_do_limite():
    conferencias = aprovar(LINHA_DE_BASE, _com(acuracia=0.86), CONJUNTO)

    reprovadas = [c.metrica for c in conferencias if not c.aprovada]
    assert reprovadas == ["acuracia"]


def test_aprova_melhora():
    assert aprovado(aprovar(LINHA_DE_BASE, _com(acuracia=0.99, hit=0.95), CONJUNTO))


def test_reprova_minimo_nao_atingido():
    conferencias = aprovar(LINHA_DE_BASE, _com(recusa_correta=0.9), CONJUNTO)

    assert not aprovado(conferencias)


@pytest.mark.parametrize(("latencia", "esperado"), [(6.0, True), (6.1, False)])
def test_latencia_pode_chegar_ao_dobro(latencia, esperado):
    conferencias = aprovar(LINHA_DE_BASE, _com(latencia_media=latencia), CONJUNTO)

    assert aprovado(conferencias) is esperado


def test_reprova_execucao_com_outro_llm():
    conferencias = aprovar(LINHA_DE_BASE, _com(modelo_llm="gemma3:12b"), CONJUNTO)

    falha = next(c for c in conferencias if c.metrica == "modelo_llm")
    assert not falha.aprovada
    assert "linha de base de novo" in falha.motivo


def test_reprova_metrica_ausente_na_execucao():
    atual = {k: v for k, v in LINHA_DE_BASE.items() if k != "hit"}

    falha = next(
        c for c in aprovar(LINHA_DE_BASE, atual, CONJUNTO) if c.metrica == "hit"
    )
    assert not falha.aprovada
    assert "ausente na execução" in falha.motivo


def test_reprova_metrica_ausente_na_linha_de_base():
    base = {k: v for k, v in LINHA_DE_BASE.items() if k != "hit"}

    falha = next(
        c for c in aprovar(base, LINHA_DE_BASE, CONJUNTO) if c.metrica == "hit"
    )
    assert not falha.aprovada
    assert "ausente na linha de base" in falha.motivo


def test_aprova_metrica_sem_dado_nas_duas():
    base = _com(hit=None)

    conferencia = next(c for c in aprovar(base, base, CONJUNTO) if c.metrica == "hit")
    assert conferencia.aprovada


@pytest.mark.parametrize(
    ("argumentos", "mensagem"),
    [
        (("", "minimo", 1.0), "métrica"),
        (("acuracia", "maximo", 1.0), "desconhecido"),
        (("acuracia", "minimo", -1.0), "negativo"),
    ],
)
def test_regra_recusa_dados_invalidos(argumentos, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        Regra(*argumentos)


def test_tabela_mostra_situacao_e_motivo():
    conferencias = aprovar(LINHA_DE_BASE, _com(modelo_llm="outro", hit=0.5), CONJUNTO)

    tabela = tabela_markdown("receitas", conferencias)

    assert "reprovada ❌" in tabela
    assert "| hit | queda ≤ 0.05 | 0.800 | 0.500 | ❌ |" in tabela
    assert "gere a linha de base de novo" in tabela


def test_carrega_o_arquivo_de_limites_do_repositorio():
    dados = json.loads(ARQUIVO_DE_LIMITES.read_text(encoding="utf-8"))

    conjuntos = carregar_conjuntos(dados)

    assert set(conjuntos) == {"receitas", "verificacao"}
    assert conjuntos["receitas"].linha_de_base.name == "receitas.json"
    assert {r.metrica for r in conjuntos["receitas"].regras} >= {
        "acuracia",
        "recusa_correta",
        "aviso_de_preco",
    }


@pytest.mark.parametrize(
    ("dados", "mensagem"),
    [
        ({"conjuntos": {}}, "não tem conjuntos"),
        (
            {"conjuntos": {"x": {"linha_de_base": "x.json", "regras": []}}},
            "não tem regras",
        ),
    ],
)
def test_limites_recusa_arquivo_incompleto(dados, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        carregar_conjuntos(dados)


def _gravar(pasta, nome, dados):
    caminho = pasta / nome
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    return caminho


@pytest.fixture
def limites(tmp_path):
    _gravar(tmp_path, "base.json", LINHA_DE_BASE)
    return _gravar(
        tmp_path,
        "limites.json",
        {
            "conjuntos": {
                "receitas": {
                    "linha_de_base": "base.json",
                    "comparaveis": ["modelo_llm"],
                    "regras": [
                        {"metrica": "acuracia", "tipo": "queda_maxima", "valor": 0.03}
                    ],
                }
            }
        },
    )


def test_linha_de_comando_aprova(tmp_path, limites, capsys):
    execucao = _gravar(tmp_path, "execucao.json", LINHA_DE_BASE)

    assert main(["receitas", str(execucao), "--limites", str(limites)]) == 0
    assert "aprovada ✅" in capsys.readouterr().out


def test_linha_de_comando_reprova(tmp_path, limites, capsys):
    execucao = _gravar(tmp_path, "execucao.json", _com(acuracia=0.5))

    assert main(["receitas", str(execucao), "--limites", str(limites)]) == 1
    assert "reprovada ❌" in capsys.readouterr().out


def test_linha_de_comando_recusa_conjunto_inexistente(tmp_path, limites):
    execucao = _gravar(tmp_path, "execucao.json", LINHA_DE_BASE)

    with pytest.raises(SystemExit):
        main(["outro", str(execucao), "--limites", str(limites)])
