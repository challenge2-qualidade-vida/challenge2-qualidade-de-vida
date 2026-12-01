#!/usr/bin/env bash
# Trava do runner de deploy (#130). O runner roda este script antes de cada job
# (ACTIONS_RUNNER_HOOK_JOB_STARTED); se ele sair com erro, o job é recusado antes do primeiro passo.
#
# O repositório é público e o runner tem acesso ao Docker (o mesmo que root na máquina). Um PR de
# fork pode editar um workflow e pedir este runner; a trava fica fora do repositório, numa cópia
# em /etc/economia que só o root altera, e só aceita o workflow de deploy rodando na main.
set -euo pipefail

REPOSITORIO="challenge2-qualidade-vida/challenge2-qualidade-de-vida"
WORKFLOW="$REPOSITORIO/.github/workflows/deploy-producao.yml@refs/heads/main"

recusa() {
  echo "::error::Runner de deploy: $1. Este runner só roda o deploy da main."
  exit 1
}

[ "${GITHUB_REPOSITORY:-}" = "$REPOSITORIO" ] || recusa "repositório '${GITHUB_REPOSITORY:-}'"
case "${GITHUB_EVENT_NAME:-}" in
  push | workflow_dispatch) ;;
  *) recusa "evento '${GITHUB_EVENT_NAME:-}'" ;;
esac
[ "${GITHUB_REF:-}" = "refs/heads/main" ] || recusa "ref '${GITHUB_REF:-}'"
[ "${GITHUB_WORKFLOW_REF:-}" = "$WORKFLOW" ] || recusa "workflow '${GITHUB_WORKFLOW_REF:-}'"

echo "Trava do runner de deploy: job da main aceito."
