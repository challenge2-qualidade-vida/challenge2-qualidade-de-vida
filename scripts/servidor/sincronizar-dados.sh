#!/usr/bin/env bash
# Leva para /srv/economia/dados (montada em /app/data no worker-retreino, spec 179) o que a
# esteira do retreino lê do repositório: as receitas da web aprovadas e os arquivos da
# avaliação com aprovação. Chamado pelo deploy.sh, a partir do checkout da main.
#
# A base em si (data/raw: Afrodite, RecipeNLG e os PDFs de orientação) fica fora do git e é
# copiada uma vez, à mão, para /srv/economia/dados/raw (docs/processo/airflow.md).
#
# Uso: scripts/servidor/sincronizar-dados.sh <raiz-do-repositorio> [destino]
set -euo pipefail

RAIZ=${1:?informe a raiz do repositório}
DESTINO=${2:-/srv/economia/dados}

[ -d "$DESTINO" ] || { echo "Falta $DESTINO: rode sudo scripts/servidor/preparar.sh dados."; exit 1; }

for pasta in base-conhecimento/receitas-web avaliacao; do
  [ -d "$RAIZ/data/$pasta" ] || continue
  mkdir -p "$DESTINO/data-tmp/$pasta" "$DESTINO/$pasta"
  # cópia completa e troca no fim: o worker nunca lê uma pasta pela metade
  rm -rf "$DESTINO/data-tmp/$pasta"
  mkdir -p "$(dirname "$DESTINO/data-tmp/$pasta")"
  cp -a "$RAIZ/data/$pasta" "$DESTINO/data-tmp/$pasta"
  rm -rf "$DESTINO/$pasta.antiga"
  mv "$DESTINO/$pasta" "$DESTINO/$pasta.antiga"
  mv "$DESTINO/data-tmp/$pasta" "$DESTINO/$pasta"
  rm -rf "$DESTINO/$pasta.antiga"
done
rm -rf "$DESTINO/data-tmp"
echo "Dados da esteira em $DESTINO: $(find "$DESTINO/base-conhecimento/receitas-web" -name '*.json' 2>/dev/null | wc -l) receitas da web."
