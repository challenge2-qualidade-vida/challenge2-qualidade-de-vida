#!/usr/bin/env bash
# Roda a avaliação usada na aprovação do CI (#115): o RAG de receitas (perguntas v3) e a
# verificação (casos v1), e grava os dois resultados na pasta indicada.
#
# Uso: scripts/avaliar-para-aprovacao.sh <pasta-de-saida> [sufixo-do-run]
#
#   No CI:   scripts/avaliar-para-aprovacao.sh "$RUNNER_TEMP/avaliacao" "ci-<commit>"
#   Linha de base nova (depois de uma mudança aceita de modelo, base ou prompt):
#            scripts/avaliar-para-aprovacao.sh data/avaliacao/aprovacao/linha-de-base linha-de-base-$(date +%Y%m%d)
#
# A avaliação usa a configuração padrão do código (a de produção), e não a do .env: só as URLs
# do Qdrant e do Ollama e as chaves do Langfuse vêm do ambiente. Assim, a execução do CI e a
# linha de base são sempre comparáveis. Precisa do Qdrant com as coleções base_conhecimento_e5
# e evidencias_verificacao_e5 e do Ollama com o modelo padrão.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RAIZ"

PASTA="${1:?informe a pasta de saída}"
SUFIXO="${2:-local-$(date +%Y%m%d-%H%M)}"
POETRY="${POETRY:-poetry}"
mkdir -p "$PASTA"

# valores padrão da Configuracao, menos o que é da máquina (URLs) e os segredos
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
export LANGFUSE_AMBIENTE=avaliacao
# o promover-prompt (E2) avalia uma versão candidata: o rótulo dela entra no lugar do production
if [ -n "${AVALIACAO_PROMPTS_SOBREPOSTOS:-}" ]; then
  export PROMPTS_SOBREPOSTOS="$AVALIACAO_PROMPTS_SOBREPOSTOS"
  echo "== Prompts sobrepostos: $PROMPTS_SOBREPOSTOS"
fi

echo "== Avaliação para a aprovação | LLM $OLLAMA_MODELO | embeddings $MODELO_EMBEDDINGS | run $SUFIXO"

"$POETRY" run python -m economia.receitas.cli avaliar-respostas \
  --modo rag \
  --perguntas data/avaliacao/perguntas_rag_v3.json \
  --sufixo-run "$SUFIXO" \
  --saida "$PASTA/receitas.json"

"$POETRY" run python -m economia.verificacao.cli avaliar \
  --casos data/avaliacao/verificacao/casos_v1.json \
  --saida "$PASTA/verificacao.json"

echo "== Resultados em $PASTA"
