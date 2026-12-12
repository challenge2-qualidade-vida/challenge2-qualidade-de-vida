#!/usr/bin/env bash
# Leva para /srv/economia/dados (montada em /app/data no worker-retreino, spec 179) o que a
# esteira do retreino lê do repositório: os arquivos da avaliação com aprovação e os ponteiros
# do DVC. Chamado pelo deploy.sh, a partir do checkout da main.
#
# Os dados em si vêm do DVC, pelo worker (decisão de 11/12/2026): o `data/raw` com `dvc pull`
# do ponteiro da main, e as receitas da web na versão que a esteira gravou. Por isso o ponteiro
# das receitas da web só é copiado da main quando o servidor ainda não tem um: no servidor, a
# versão mais nova é a da esteira, e a main a acompanha pelo PR do ponteiro do promover-colecao.
#
# Uso: scripts/servidor/sincronizar-dados.sh <raiz-do-repositorio> [destino]
set -euo pipefail

RAIZ=${1:?informe a raiz do repositório}
DESTINO=${2:-/srv/economia/dados}

[ -d "$DESTINO" ] || { echo "Falta $DESTINO: rode sudo scripts/servidor/preparar.sh dados."; exit 1; }

for pasta in avaliacao; do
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

# ponteiro da base fixa: sempre o da main
[ -f "$RAIZ/data/raw.dvc" ] && cp "$RAIZ/data/raw.dvc" "$DESTINO/raw.dvc"
# ponteiro das receitas da web: só quando o servidor ainda não tem a versão da esteira
mkdir -p "$DESTINO/base-conhecimento"
if [ -f "$RAIZ/data/base-conhecimento/receitas-web.dvc" ] \
  && [ ! -f "$DESTINO/base-conhecimento/receitas-web.dvc" ]; then
  cp "$RAIZ/data/base-conhecimento/receitas-web.dvc" "$DESTINO/base-conhecimento/receitas-web.dvc"
fi
echo "Dados da esteira em $DESTINO: $(find "$DESTINO/base-conhecimento/receitas-web" -name '*.json' 2>/dev/null | wc -l) receitas da web."
