#!/usr/bin/env bash
# Segredos e modelo da produção vindos do ambiente `producao` do GitHub Actions (#150).
# Usado pelo deploy.sh. Sem as variáveis de ambiente (deploy à mão), o Secret do cluster e o
# modelo padrão do código continuam valendo.
#
#   conferir   confere os segredos e o modelo antes de montar as imagens
#   segredos   cria ou atualiza o Secret economia-segredos
#   patches    imprime o trecho `patches` do kustomization da aplicação
set -euo pipefail

NS=economia
OLLAMA_URL_MAQUINA=${OLLAMA_URL_MAQUINA:-http://127.0.0.1:11434}
CHAVES=(POSTGRES_PASSWORD LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY LANGFUSE_BASE_URL)

falha() { echo "$*" >&2; exit 1; }

# "sim" com todas as chaves, "nao" sem nenhuma; só uma parte é erro, para não apagar as outras
tem_segredos() {
  local chave faltam=()
  for chave in "${CHAVES[@]}"; do
    [ -n "${!chave:-}" ] || faltam+=("$chave")
  done
  case ${#faltam[@]} in
    0) echo sim ;;
    "${#CHAVES[@]}") echo nao ;;
    *) falha "Faltam secrets no ambiente producao do GitHub: ${faltam[*]}" ;;
  esac
}

conferir() {
  local ha atual
  ha=$(tem_segredos)
  if [ "$ha" = sim ]; then
    # trocar só o Secret não troca a senha do banco já criado
    atual=$(kubectl -n "$NS" get secret economia-segredos --ignore-not-found \
      -o jsonpath='{.data.POSTGRES_PASSWORD}')
    [ -z "$atual" ] || [ "$atual" = "$(printf '%s' "$POSTGRES_PASSWORD" | base64 -w0)" ] \
      || falha "POSTGRES_PASSWORD do GitHub difere da senha em uso. Troque antes a senha no PostgreSQL (docs/processo/servidor-producao.md)."
  fi
  if [ -n "${OLLAMA_MODELO:-}" ]; then
    [[ $OLLAMA_MODELO =~ ^[A-Za-z0-9._:/-]+$ ]] || falha "OLLAMA_MODELO inválido."
    curl -fsS --max-time 30 -o /dev/null -d "{\"model\":\"$OLLAMA_MODELO\"}" "$OLLAMA_URL_MAQUINA/api/show" \
      || falha "O modelo $OLLAMA_MODELO não está no Ollama do servidor. Rode: ollama pull $OLLAMA_MODELO"
  fi
}

segredos() {
  local ha
  ha=$(tem_segredos)
  [ "$ha" = sim ] || { echo "Sem secrets do GitHub: o Secret do cluster fica como está."; return 0; }
  # os valores vão pelo ambiente e pela entrada padrão, nunca nos argumentos (visíveis no `ps`)
  python3 -I -c '
import base64, json, os, sys
dados = {c: base64.b64encode(os.environ[c].encode()).decode() for c in sys.argv[1:]}
print(json.dumps({"apiVersion": "v1", "kind": "Secret", "type": "Opaque",
                  "metadata": {"name": "economia-segredos"}, "data": dados}))
' "${CHAVES[@]}" | kubectl -n "$NS" apply -f - >/dev/null
  echo "Secret economia-segredos atualizado."
}

# O modelo e a versão do Secret vão no template do pod: uma mudança reinicia os pods, e o
# `rollout undo` volta o modelo junto com a imagem. O `env` vence o ConfigMap e o Secret.
patches() {
  local versao deployment
  versao=$(kubectl -n "$NS" get secret economia-segredos -o jsonpath='{.metadata.resourceVersion}')
  echo "patches:"
  for deployment in api worker worker-retreino; do
    cat <<P
  - patch: |-
      apiVersion: apps/v1
      kind: Deployment
      metadata:
        name: $deployment
      spec:
        template:
          metadata:
            annotations:
              economia/segredos-versao: "$versao"
P
    [ -n "${OLLAMA_MODELO:-}" ] || continue
    cat <<P
          spec:
            containers:
              - name: $deployment
                env:
                  - name: OLLAMA_MODELO
                    value: "$OLLAMA_MODELO"
P
  done
}

case "${1:-}" in
  conferir) conferir ;;
  segredos) segredos ;;
  patches) patches ;;
  *) falha "Uso: $0 conferir|segredos|patches" ;;
esac
