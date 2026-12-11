#!/usr/bin/env bash
# Avaliação de ponta a ponta pela API (spec 140): confere os dados, sobe uma API de teste com o
# LLM escolhido numa porta própria, manda as perguntas das receitas e as alegações da
# verificação pela API, coleta as notas do juiz e monta o relatório.
#
# Uso: scripts/avaliar-ponta-a-ponta.sh <pasta-de-saida> [llm] [porta]
#
#   No servidor (workflow Ponta a ponta): scripts/avaliar-ponta-a-ponta.sh "$RUNNER_TEMP/ponta-a-ponta" gemma3:12b
#   Piloto local:  LIMITE=3 JUIZ=false scripts/avaliar-ponta-a-ponta.sh /tmp/pap qwen2.5:7b 8010
#
# Variáveis: LIMITE (só as N primeiras perguntas e alegações), JUIZ (true/false, padrão true),
# TEMPO_DO_JUIZ (segundos de espera pelas notas, padrão 900), ESPERA_DO_REGISTRO (segundos para o
# Langfuse receber os últimos traces antes de a API de teste parar, padrão 15).
#
# A API de teste usa a configuração padrão do código (a de produção), como a avaliação do CI;
# só o LLM, as URLs do Qdrant e do Ollama e as chaves do Langfuse vêm do ambiente. Ela não usa
# o k3s nem a porta da produção, e registra no ambiente ponta_a_ponta do Langfuse.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RAIZ"

PASTA="${1:?informe a pasta de saída}"
LLM="${2:-gemma3:12b}"
PORTA="${3:-8010}"
JUIZ="${JUIZ:-true}"
LIMITE="${LIMITE:-}"
TEMPO_DO_JUIZ="${TEMPO_DO_JUIZ:-900}"
POETRY="${POETRY:-poetry}"
URL="http://127.0.0.1:$PORTA"
mkdir -p "$PASTA"

padroes="$("$POETRY" run python - <<'PY'
import json, shlex
from economia.compartilhado.configuracao import Configuracao
DA_MAQUINA = {"qdrant_url", "ollama_url", "langfuse_public_key", "langfuse_secret_key",
              "langfuse_base_url", "limiar_unico_antigo"}
for nome, campo in Configuracao.model_fields.items():
    if nome in DA_MAQUINA:
        continue
    valor = campo.default
    texto = json.dumps(valor) if isinstance(valor, (list, dict, bool)) else str(valor)
    print(f"export {nome.upper()}={shlex.quote(texto)}")
PY
)"
eval "$padroes"
export OLLAMA_MODELO="$LLM"
export LANGFUSE_AMBIENTE=ponta_a_ponta
# a API de teste não é usada por pessoas: sem o termo de consentimento e sem o limite de
# requisições, que barrariam as perguntas da avaliação
export CONSENTIMENTO_OBRIGATORIO=false
export LIMITE_DE_REQUISICOES_ATIVO=false

echo "== Avaliação de ponta a ponta | LLM $LLM | API de teste em $URL | saída $PASTA"

if ! curl -sf "${OLLAMA_URL:-http://localhost:11434}/api/tags" | grep -q "\"$LLM\""; then
  echo "O Ollama não tem o modelo $LLM. Baixe no servidor com: ollama pull $LLM" >&2
  exit 1
fi

problemas_nos_dados=0
echo "== Conferência dos dados"
"$POETRY" run python -m economia.receitas.cli conferir-dados --saida "$PASTA/dados-receitas.json" || problemas_nos_dados=1
"$POETRY" run python -m economia.verificacao.cli conferir-dados --saida "$PASTA/dados-verificacao.json" || problemas_nos_dados=1

echo "== Subindo a API de teste"
"$POETRY" run uvicorn economia.api.app:app --host 127.0.0.1 --port "$PORTA" >"$PASTA/api.log" 2>&1 &
API=$!
trap 'kill "$API" 2>/dev/null || true' EXIT
for _ in $(seq 1 60); do
  curl -sf "$URL/saude" >/dev/null && break
  if ! kill -0 "$API" 2>/dev/null; then
    echo "A API de teste não subiu. Log em $PASTA/api.log:" >&2
    tail -20 "$PASTA/api.log" >&2
    exit 1
  fi
  sleep 2
done
curl -sf "$URL/saude" >/dev/null || { echo "A API de teste não respondeu em 120 s" >&2; exit 1; }

limite_receitas=()
limite_verificacao=()
if [ -n "$LIMITE" ]; then
  limite_receitas=(--limite "$LIMITE")
  limite_verificacao=(--limite-de-casos "$LIMITE")
fi

echo "== Receitas pela API"
"$POETRY" run python -m economia.receitas.cli avaliar-respostas \
  --api-url "$URL" --llm "$LLM" \
  --perguntas data/avaliacao/perguntas_rag_v3.json \
  --saida "$PASTA/receitas.json" ${limite_receitas[@]+"${limite_receitas[@]}"}

echo "== Verificação pela API"
"$POETRY" run python -m economia.verificacao.cli avaliar \
  --api-url "$URL" --llm "$LLM" \
  --casos data/avaliacao/verificacao/casos_v1.json \
  --saida "$PASTA/verificacao.json" ${limite_verificacao[@]+"${limite_verificacao[@]}"}

# o SDK do Langfuse envia os spans em lotes: sem a espera, o trace da última alegação se perdia
sleep "${ESPERA_DO_REGISTRO:-15}"
kill -INT "$API" 2>/dev/null || true
wait "$API" 2>/dev/null || true
trap - EXIT

if [ "$JUIZ" = "true" ]; then
  echo "== Notas do juiz (espera até $TEMPO_DO_JUIZ s)"
  "$POETRY" run python -m economia.receitas.cli coletar-notas-do-juiz \
    --resultado "$PASTA/receitas.json" --tempo-limite "$TEMPO_DO_JUIZ"
  "$POETRY" run python -m economia.verificacao.cli coletar-notas-do-juiz \
    --resultado "$PASTA/verificacao.json" --tempo-limite "$TEMPO_DO_JUIZ"
fi

"$POETRY" run python scripts/relatorio_ponta_a_ponta.py "$PASTA" >"$PASTA/relatorio.md"
echo "== Relatório em $PASTA/relatorio.md"
cat "$PASTA/relatorio.md"

if [ "$problemas_nos_dados" -ne 0 ]; then
  echo "A conferência apontou problemas nos dados (ver o relatório)." >&2
  exit 2
fi
