#!/usr/bin/env bash
# Deploy da produção no k3s do servidor da equipe (#130). Roda no runner "deploy", a cada push
# na main (.github/workflows/deploy-producao.yml), ou à mão no servidor, como o usuário do deploy.
#
# 1. monta as imagens do commit no Docker da máquina e importa no containerd do k3s (sem registro);
# 2. aplica os serviços de dados e roda as migrações do Flyway;
# 3. atualiza a API, os workers e o frontend e espera o rollout;
# 4. confere o /saude pelo mesmo caminho do túnel; se falhar, volta para a versão anterior;
# 5. apaga as imagens antigas (o disco do servidor é pequeno).
set -euo pipefail

NS=economia
URL_SAUDE=${URL_SAUDE:-http://127.0.0.1:30080/saude}
RAIZ=$(cd "$(dirname "$0")/../.." && pwd)
cd "$RAIZ"

# O kubectl do k3s ignora ~/.kube/config quando KUBECONFIG não está definida e tenta ler
# /etc/rancher/k3s/k3s.yaml (só root). Em execução como github-deploy, aponta para a cópia dele.
if [ -z "${KUBECONFIG:-}" ] && [ -n "${HOME:-}" ] && [ -f "$HOME/.kube/config" ]; then
  export KUBECONFIG="$HOME/.kube/config"
fi

# com sudo (primeiro deploy à mão), o git recusa um repositório de outro usuário sem o safe.directory
COMMIT=${GITHUB_SHA:-$(git -c safe.directory="$RAIZ" rev-parse HEAD)}
TAG=${COMMIT:0:12}
k() { kubectl -n "$NS" "$@"; }
etapa() { echo; echo "::group::$*" 2>/dev/null || true; echo "== $*"; }
fim_etapa() { echo "::endgroup::"; }

if ! k get secrets >/dev/null; then
  echo "Não foi possível acessar o namespace $NS no k3s (confira KUBECONFIG=${KUBECONFIG:-<vazia>})."
  exit 1
fi
CONFIGURACAO=scripts/servidor/configuracao-deploy.sh
"$CONFIGURACAO" conferir
"$CONFIGURACAO" segredos
if ! k get secret economia-segredos >/dev/null 2>&1; then
  echo "Falta o Secret economia-segredos no namespace $NS (veja docs/processo/servidor-producao.md)."
  exit 1
fi

etapa "Imagens do commit $TAG"
docker build --pull -t "economia-api:$TAG" .
# o botão do Google entra no build do front: o Client ID vem do GitHub ou do Secret do cluster
CLIENTE_GOOGLE=${GOOGLE_CLIENT_ID:-$(k get secret economia-segredos --ignore-not-found   -o jsonpath='{.data.GOOGLE_CLIENT_ID}' | base64 -d)}
docker build --pull --build-arg VITE_GOOGLE_CLIENT_ID="$CLIENTE_GOOGLE"   -t "economia-frontend:$TAG" frontend
docker build --pull -t "economia-migracoes:$TAG" -f k8s/imagens/migracoes.Dockerfile migracoes
# o k3s roda no próprio containerd: a imagem passa para ele e sai do Docker (disco curto).
# O cache de build do Docker fica, para o próximo build ser rápido.
for imagem in economia-api economia-frontend economia-migracoes; do
  docker save "$imagem:$TAG" | sudo -n /usr/local/bin/k3s ctr -n k8s.io images import -
  docker image rm "$imagem:$TAG" >/dev/null
done
fim_etapa

# a tag em uso agora, para o rollback e para não apagar a imagem anterior
anterior=$(k get deployment api -o jsonpath='{.spec.template.spec.containers[0].image}' 2>/dev/null || true)
anterior=${anterior##*:}

etapa "Serviços de dados"
kubectl apply -k k8s/dados
k rollout status statefulset/postgres --timeout=5m
k rollout status statefulset/redis --timeout=5m
k rollout status statefulset/qdrant --timeout=5m
fim_etapa

etapa "Migrações"
k delete job migracoes --ignore-not-found --wait=true
sed "s|IMAGEM_MIGRACOES|economia-migracoes:$TAG|" k8s/migracao/job.yaml | kubectl apply -f -
if ! k wait --for=condition=complete job/migracoes --timeout=5m; then
  k logs job/migracoes --tail=100 || true
  echo "As migrações falharam; a aplicação não foi atualizada."
  exit 1
fi
fim_etapa

etapa "Aplicação"
mkdir -p k8s/.deploy
cat > k8s/.deploy/kustomization.yaml <<KUST
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../app
images:
  - name: economia-api
    newTag: "$TAG"
  - name: economia-frontend
    newTag: "$TAG"
KUST
"$CONFIGURACAO" patches >> k8s/.deploy/kustomization.yaml
kubectl apply -k k8s/.deploy

voltar() {
  echo "Deploy com problema: voltando para a versão anterior ($anterior)."
  for d in api worker worker-retreino frontend; do k rollout undo "deployment/$d" || true; done
  for d in api worker worker-retreino frontend; do k rollout status "deployment/$d" --timeout=10m || true; done
  exit 1
}

for d in api worker worker-retreino frontend; do
  k rollout status "deployment/$d" --timeout=15m || voltar
done
fim_etapa

etapa "Saúde"
ok=
for _ in $(seq 1 12); do
  if curl -fsS --max-time 10 "$URL_SAUDE"; then ok=1; break; fi
  sleep 5
done
echo
[ -n "$ok" ] || voltar
fim_etapa

etapa "Dados da esteira do retreino"
# as receitas aprovadas e a avaliação da main vão para a pasta que o worker-retreino lê;
# a base (data/raw) é copiada uma vez, à mão (docs/processo/airflow.md)
scripts/servidor/sincronizar-dados.sh "$RAIZ" || echo "Aviso: os dados da esteira não foram sincronizados."
fim_etapa

etapa "Limpeza das imagens antigas"
# no containerd do k3s, mantém só a versão atual e a anterior (para o rollback)
sudo -n /usr/local/bin/k3s ctr -n k8s.io images ls -q \
  | grep -E '^docker\.io/library/economia-(api|frontend|migracoes):' \
  | grep -v -E ":($TAG|${anterior:-nenhuma})$" \
  | while read -r imagem; do sudo -n /usr/local/bin/k3s ctr -n k8s.io images rm "$imagem" >/dev/null; done || true
docker image prune -f >/dev/null
docker builder prune -f --filter until=168h >/dev/null || true
df -h / | tail -1
fim_etapa

echo "Deploy do commit $TAG concluído."
