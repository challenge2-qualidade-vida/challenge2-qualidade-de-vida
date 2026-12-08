"""Relatório em Markdown da avaliação de ponta a ponta (spec 140).

Uso: poetry run python scripts/relatorio_ponta_a_ponta.py <pasta> [<pasta> ...]

Cada pasta é uma execução de scripts/avaliar-ponta-a-ponta.sh (receitas.json,
verificacao.json, dados-receitas.json e dados-verificacao.json). Com mais de uma pasta, as
execuções ficam lado a lado, uma coluna por pasta (ex.: gemma3:12b e qwen2.5:7b).
"""

import json
import sys
from pathlib import Path

from economia.compartilhado.infraestrutura.notas_langfuse import formatar_notas
from economia.compartilhado.notas_do_juiz import NotasDoJuiz

METRICAS_DAS_RECEITAS = (
    ("Acurácia do comportamento", "acuracia", "taxa"),
    ("Taxa de resposta", "taxa_de_resposta", "taxa"),
    ("Recusa correta (RN11)", "recusa_correta", "taxa"),
    ("Aviso de preço (RN04)", "aviso_de_preco", "taxa"),
    ("Fonte esperada citada", "fonte_esperada", "taxa"),
    ("Hit@5", "hit", "taxa"),
    ("ROUGE-L F1", "rouge_l", "numero"),
    ("Cosseno com a referência", "cosseno", "numero"),
    ("Latência média (s)", "latencia_media", "segundos"),
    ("Latência máxima (s)", "latencia_maxima", "segundos"),
)
METRICAS_DA_VERIFICACAO = (
    ("Acurácia da classificação", "acuracia", "taxa"),
    ("Aprovação direta", "aprovacao_direta", "taxa"),
    ("Aprovação ao fim dos retornos", "aprovacao_final", "taxa"),
    ("Média de retornos", "media_de_retornos", "numero"),
    ("Latência média (s)", "latencia_media", "segundos"),
)


def _ler(pasta: Path, nome: str) -> dict | None:
    arquivo = pasta / nome
    return (
        json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.is_file() else None
    )


def _valor(valor, tipo: str) -> str:
    if valor is None:
        return "—"
    if tipo == "taxa":
        return f"{valor:.0%}"
    if tipo == "segundos":
        return f"{valor:.1f}"
    return f"{valor:.3f}"


def _tabela(execucoes: list[dict | None], rotulos: list[str], metricas) -> list[str]:
    linhas = [
        "| Métrica | " + " | ".join(rotulos) + " |",
        "| --- |" + " --- |" * len(rotulos),
    ]
    for nome, chave, tipo in metricas:
        valores = [_valor((e or {}).get(chave), tipo) for e in execucoes]
        linhas.append(f"| {nome} | " + " | ".join(valores) + " |")
    return linhas


def _juiz(execucao: dict | None, rotulo: str) -> list[str]:
    if not execucao or "juiz" not in execucao:
        return [f"**{rotulo}:** sem notas do juiz nesta execução.", ""]
    return [f"**{rotulo}:**", "", formatar_notas(NotasDoJuiz(**execucao["juiz"])), ""]


def _dados(conferencia: dict | None, titulo: str) -> list[str]:
    if conferencia is None:
        return [f"- {titulo}: não conferido."]
    if conferencia["ok"]:
        linhas = [f"- {titulo}: nenhum problema."]
    else:
        linhas = [f"- {titulo}: {len(conferencia['problemas'])} problema(s)"]
        linhas += [
            f"  - `{p['tipo']}` {p['item']}: {p['detalhe']}"
            for p in conferencia["problemas"]
        ]
    linhas += [f"  - aviso: {a}" for a in conferencia.get("avisos", [])]
    return linhas


def _erros_das_receitas(execucao: dict | None) -> list[str]:
    if not execucao:
        return []
    erradas = [
        r for r in execucao.get("resultados", []) if r["esperado"] != r["obtido"]
    ]
    return [
        f"- {r['id']} ({r['categoria']}): esperado `{r['esperado']}`, obtido `{r['obtido']}`"
        for r in erradas
    ]


def _erros_da_verificacao(execucao: dict | None) -> list[str]:
    if not execucao:
        return []
    return [
        f"- {r['id']}: esperada `{r['esperada']}`, obtida `{r['obtida'] or 'sem análise'}`"
        f"{'' if r['aprovado'] else ', reprovada'} ({r['retornos']} retorno(s))"
        for r in execucao.get("resultados", [])
        if not r["acertou"] or not r["aprovado"]
    ]


def relatorio(pastas: list[Path]) -> str:
    receitas = [_ler(p, "receitas.json") for p in pastas]
    verificacao = [_ler(p, "verificacao.json") for p in pastas]
    rotulos = [
        (r or v or {}).get("modelo_llm") or p.name
        for p, r, v in zip(pastas, receitas, verificacao, strict=True)
    ]
    linhas = ["# Avaliação de ponta a ponta pela API", ""]
    for rotulo, r, v in zip(rotulos, receitas, verificacao, strict=True):
        base = r or v or {}
        linhas.append(
            f"- **{rotulo}:** {base.get('data', '—')}, {base.get('maquina', '—')}, "
            f"API {base.get('api_url', '—')}, sessão das receitas "
            f"`{(r or {}).get('sessao', '—')}`, da verificação `{(v or {}).get('sessao', '—')}`"
        )
    linhas += ["", "## Receitas (Miau-ricio)", ""]
    linhas += _tabela(receitas, rotulos, METRICAS_DAS_RECEITAS)
    linhas += ["", "## Verificação (Mia)", ""]
    linhas += _tabela(verificacao, rotulos, METRICAS_DA_VERIFICACAO)
    linhas += ["", "## Juiz (Gemini no Langfuse)", ""]
    for rotulo, r, v in zip(rotulos, receitas, verificacao, strict=True):
        linhas += _juiz(r, f"Receitas, {rotulo}") + _juiz(v, f"Verificação, {rotulo}")
    linhas += ["## Qualidade dos dados", ""]
    for pasta, rotulo in zip(pastas, rotulos, strict=True):
        linhas.append(f"**{rotulo}:**")
        linhas += _dados(_ler(pasta, "dados-receitas.json"), "Receitas")
        linhas += _dados(_ler(pasta, "dados-verificacao.json"), "Verificação")
        linhas.append("")
    linhas += ["## Onde errou", ""]
    for rotulo, r, v in zip(rotulos, receitas, verificacao, strict=True):
        linhas += [f"**{rotulo}, receitas:**", ""] + (
            _erros_das_receitas(r) or ["- nenhum"]
        )
        linhas += ["", f"**{rotulo}, verificação:**", ""] + (
            _erros_da_verificacao(v) or ["- nenhum"]
        )
        linhas.append("")
    return "\n".join(linhas).rstrip() + "\n"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    print(relatorio([Path(p) for p in sys.argv[1:]]), end="")
