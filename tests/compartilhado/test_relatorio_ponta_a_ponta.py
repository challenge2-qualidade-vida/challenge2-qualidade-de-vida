"""Relatório da avaliação de ponta a ponta (scripts/relatorio_ponta_a_ponta.py, spec 140)."""

import importlib.util
import json
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parents[2] / "scripts" / "relatorio_ponta_a_ponta.py"
_spec = importlib.util.spec_from_file_location("relatorio_ponta_a_ponta", ARQUIVO)
modulo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(modulo)


def _execucao(pasta: Path, llm: str, acuracia: float, com_juiz: bool) -> Path:
    pasta.mkdir()
    receitas = {
        "modelo_llm": llm,
        "data": "2026-12-01",
        "maquina": "Linux",
        "sessao": "s1",
        "acuracia": acuracia,
        "latencia_media": 4.2,
        "resultados": [
            {
                "id": "r02",
                "categoria": "receita_pt",
                "esperado": "responder",
                "obtido": "nao_encontrar",
            }
        ],
    }
    if com_juiz:
        receitas["juiz"] = {
            "medias": {"fidelidade": 0.8},
            "julgados": {"fidelidade": 2},
            "sem_nota": {"fidelidade": ["r03"]},
            "piores": [],
            "sem_trace": [],
        }
    verificacao = {
        "modelo_llm": llm,
        "acuracia": 0.9,
        "resultados": [
            {
                "id": "v14",
                "esperada": "nova",
                "obtida": "parcial",
                "acertou": False,
                "aprovado": True,
                "retornos": 1,
            }
        ],
    }
    dados = {
        "ok": False,
        "problemas": [{"tipo": "sem_licenca", "item": "a.pdf", "detalhe": "x"}],
        "avisos": [],
    }
    for nome, conteudo in (
        ("receitas.json", receitas),
        ("verificacao.json", verificacao),
        ("dados-receitas.json", dados),
    ):
        (pasta / nome).write_text(json.dumps(conteudo), encoding="utf-8")
    return pasta


def test_duas_execucoes_lado_a_lado_com_juiz_dados_e_erros(tmp_path):
    gemma = _execucao(tmp_path / "gemma", "gemma3:12b", 0.6, com_juiz=True)
    qwen = _execucao(tmp_path / "qwen", "qwen2.5:7b", 0.52, com_juiz=False)

    texto = modulo.relatorio([gemma, qwen])

    assert "| Métrica | gemma3:12b | qwen2.5:7b |" in texto
    assert "| Acurácia do comportamento | 60% | 52% |" in texto
    assert "| fidelidade | 0.80 | 2 | 1 |" in texto
    assert "**Receitas, qwen2.5:7b:** sem notas do juiz" in texto
    assert "`sem_licenca` a.pdf" in texto
    assert "- Verificação: não conferido." in texto
    assert "- r02 (receita_pt): esperado `responder`, obtido `nao_encontrar`" in texto
    assert "- v14: esperada `nova`, obtida `parcial` (1 retorno(s))" in texto
