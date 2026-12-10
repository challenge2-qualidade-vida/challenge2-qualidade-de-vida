#!/usr/bin/env bash
# Demonstração de degradação e recuperação da qualidade das respostas (spec 172): responde o
# mesmo lote de perguntas do Miau-ricio com o prompt bom (base), com o prompt degradado e de novo
# com o prompt bom (recuperado), coleta as notas do juiz de cada lote e monta o relatório.
#
# Uso: scripts/demo-degradacao.sh <pasta-de-saida> [llm] [porta]
#
#   No servidor: scripts/demo-degradacao.sh /tmp/demo gemma3:12b
#   Piloto sem o juiz: QUANTIDADE=3 JUIZ=false scripts/demo-degradacao.sh /tmp/demo qwen2.5:7b 8011
#
# Variáveis:
#   QUANTIDADE        perguntas por lote (padrão 20)
#   ETAPAS            etapas a rodar, separadas por vírgula (padrão base,degradado,recuperado)
#   PROMPT_BOM        prompt da resposta na base e na recuperação (padrão resposta_com_fontes)
#   PROMPT_DEGRADADO  prompt da etapa degradada (padrão resposta_com_fontes@degradado)
#   SEGUNDA_TENTATIVA_NO_DEGRADADO  true/false (padrão true); com false, a etapa degradada não
#                     pede a citação de novo, o que pode esconder a degradação (ver a spec)
#   JUIZ              true/false (padrão true): coleta as notas do juiz de cada lote
#   TEMPO_DO_JUIZ     segundos de espera pelas notas de cada lote (padrão 900)
#   ESPERA_DO_REGISTRO segundos para o Langfuse receber os últimos traces (padrão 15)
#
# A API de demonstração roda numa porta própria, com a configuração padrão do código (a de
# produção), e registra no ambiente demo do Langfuse. Ela só troca o rótulo do prompt pela
# configuração PROMPT_DE_RESPOSTA: nenhum rótulo é movido no Langfuse e a produção (k3s, porta e
# dados) não é tocada. O juiz do ambiente demo é criado uma vez com:
#   poetry run python -m economia.receitas.cli criar-avaliadores --demo
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RAIZ"

PASTA="${1:?informe a pasta de saída}"
LLM="${2:-gemma3:12b}"
PORTA="${3:-8011}"
QUANTIDADE="${QUANTIDADE:-20}"
ETAPAS="${ETAPAS:-base,degradado,recuperado}"
PROMPT_BOM="${PROMPT_BOM:-resposta_com_fontes}"
PROMPT_DEGRADADO="${PROMPT_DEGRADADO:-resposta_com_fontes@degradado}"
SEGUNDA_TENTATIVA_NO_DEGRADADO="${SEGUNDA_TENTATIVA_NO_DEGRADADO:-true}"
JUIZ="${JUIZ:-true}"
TEMPO_DO_JUIZ="${TEMPO_DO_JUIZ:-900}"
POETRY="${POETRY:-poetry}"
URL="http://127.0.0.1:$PORTA"
PERGUNTAS=data/avaliacao/perguntas_rag_v3.json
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
export LANGFUSE_AMBIENTE=demo
SEGUNDA_TENTATIVA_PADRAO="$SEGUNDA_TENTATIVA_DE_CITACAO"

echo "== Demonstração de degradação | LLM $LLM | API em $URL | $QUANTIDADE perguntas por lote | saída $PASTA"

if ! curl -sf "${OLLAMA_URL:-http://localhost:11434}/api/tags" | grep -q "\"$LLM\""; then
  echo "O Ollama não tem o modelo $LLM. Baixe com: ollama pull $LLM" >&2
  exit 1
fi

API=""
parar_api() {
  if [ -n "$API" ]; then
    kill -INT "$API" 2>/dev/null || true
    wait "$API" 2>/dev/null || true
    API=""
  fi
}
trap parar_api EXIT

rodar_etapa() {
  local etapa=$1 prompt=$2 segunda=$3
  echo "== Etapa $etapa | prompt $prompt | segunda tentativa de citação $segunda"
  export PROMPT_DE_RESPOSTA="$prompt"
  export SEGUNDA_TENTATIVA_DE_CITACAO="$segunda"
  "$POETRY" run uvicorn economia.api.app:app --host 127.0.0.1 --port "$PORTA" \
    >"$PASTA/api-$etapa.log" 2>&1 &
  API=$!
  for _ in $(seq 1 60); do
    curl -sf "$URL/saude" >/dev/null && break
    if ! kill -0 "$API" 2>/dev/null; then
      echo "A API de demonstração não subiu. Log em $PASTA/api-$etapa.log:" >&2
      tail -20 "$PASTA/api-$etapa.log" >&2
      exit 1
    fi
    sleep 2
  done
  curl -sf "$URL/saude" >/dev/null || { echo "A API não respondeu em 120 s" >&2; exit 1; }

  # cada etapa ganha uma sessão nova (X-Conversa), para o juiz ser lido lote a lote
  "$POETRY" run python -m economia.receitas.cli avaliar-respostas \
    --api-url "$URL" --llm "$LLM" --perguntas "$PERGUNTAS" \
    --lote-da-demo "$QUANTIDADE" --sufixo-run "demo-$etapa" \
    --saida "$PASTA/$etapa.json"

  # o SDK do Langfuse envia os spans em lotes: sem a espera, o último trace se perdia
  sleep "${ESPERA_DO_REGISTRO:-15}"
  parar_api
}

IFS=',' read -r -a lista_de_etapas <<<"$ETAPAS"
for etapa in "${lista_de_etapas[@]}"; do
  case "$etapa" in
    base | recuperado) rodar_etapa "$etapa" "$PROMPT_BOM" "$SEGUNDA_TENTATIVA_PADRAO" ;;
    degradado) rodar_etapa "$etapa" "$PROMPT_DEGRADADO" "$SEGUNDA_TENTATIVA_NO_DEGRADADO" ;;
    *) echo "Etapa desconhecida: $etapa (use base, degradado e recuperado)" >&2; exit 1 ;;
  esac
done
trap - EXIT

if [ "$JUIZ" = "true" ]; then
  for etapa in "${lista_de_etapas[@]}"; do
    echo "== Notas do juiz do lote $etapa (espera até $TEMPO_DO_JUIZ s)"
    "$POETRY" run python -m economia.receitas.cli coletar-notas-do-juiz \
      --resultado "$PASTA/$etapa.json" --tempo-limite "$TEMPO_DO_JUIZ"
  done
fi

"$POETRY" run python -m economia.receitas.cli relatorio-demo --pasta "$PASTA"
