#!/usr/bin/env bash
# Confere a branch de origem de um pull request: a main só recebe PR vindo da develop, porque
# a main serve para o deploy (cada merge nela vai para a produção; decisão de 29/11/2026).
# Os PRs das pessoas vão para a develop.
#
# Enquanto a develop não existir no GitHub, um PR para a main de outra branch só gera um aviso.
#
# Uso: scripts/verificar-base-pr.sh <branch-de-destino> <branch-de-origem>
#   DEVELOP_EXISTE=sim|nao  pula a consulta ao GitHub (usado nos testes)
set -euo pipefail

destino=${1:?informe a branch de destino do PR}
origem=${2:?informe a branch de origem do PR}

if [ "$destino" != "main" ]; then
  echo "PR para a $destino: sem restrição de origem."
  exit 0
fi

if [ "$origem" = "develop" ]; then
  echo "PR da develop para a main: ok."
  exit 0
fi

existe=${DEVELOP_EXISTE:-}
if [ -z "$existe" ]; then
  if git ls-remote --exit-code --heads origin develop >/dev/null 2>&1; then
    existe=sim
  else
    existe=nao
  fi
fi

mensagem="A main só recebe PR vindo da develop, porque ela serve para o deploy: cada merge na main vai para a produção. Abra o PR da $origem para a develop."
if [ "$existe" = "sim" ]; then
  echo "::error::$mensagem"
  exit 1
fi
echo "::warning::$mensagem A develop ainda não existe, então este PR para a main é aceito como exceção temporária."
