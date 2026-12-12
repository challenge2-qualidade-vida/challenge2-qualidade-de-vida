#!/usr/bin/env bash
# Sobe ou atualiza o Airflow no k3s do servidor (#179). Roda no servidor, como o usuário do
# deploy ou a pessoa administradora, depois do deploy da aplicação (o PostgreSQL precisa estar no ar).
#
# 1. cria os Secrets do Airflow, se ainda não existem (senhas aleatórias, fora do repositório);
# 2. monta a imagem com as DAGs e importa no containerd do k3s (sem registro);
# 3. cria o usuário e o banco "airflow" no PostgreSQL (Job airflow-banco);
# 4. aplica o Airflow e espera o rollout;
# 5. apaga as imagens antigas do Airflow (mantém a atual e a anterior).
#
# Uso: scripts/servidor/airflow.sh
set -euo pipefail

NS=economia
RAIZ=$(cd "$(dirname "$0")/../.." && pwd)
cd "$RAIZ"

# mesmo cuidado do deploy.sh: o kubectl do k3s precisa de KUBECONFIG definida
if [ -z "${KUBECONFIG:-}" ] && [ -n "${HOME:-}" ] && [ -f "$HOME/.kube/config" ]; then
  export KUBECONFIG="$HOME/.kube/config"
fi

COMMIT=$(git -c safe.directory="$RAIZ" rev-parse HEAD)
TAG=${COMMIT:0:12}
k() { kubectl -n "$NS" "$@"; }
etapa() { echo; echo "== $*"; }
aleatorio() { openssl rand -hex 32; }

if ! k get secret economia-segredos >/dev/null 2>&1; then
  echo "Falta o Secret economia-segredos no namespace $NS: rode o deploy da aplicação antes."
  exit 1
fi

etapa "Segredos do Airflow"
# criados uma vez só: trocar a senha do banco ou do JWT a cada execução derrubaria o que está rodando
if k get secret airflow-segredos >/dev/null 2>&1; then
  echo "airflow-segredos já existe; mantido."
else
  k create secret generic airflow-segredos \
    --from-literal=AIRFLOW_DB_SENHA="$(aleatorio)" \
    --from-literal=AIRFLOW__API_AUTH__JWT_SECRET="$(aleatorio)" \
    --from-literal=AIRFLOW__API__SECRET_KEY="$(aleatorio)"
fi
# token do GitHub do worker-retreino (issues e PR do ponteiro do DVC, spec 179): permissões
# de conteúdo, issues e pull requests no repositório. O remoto do DVC (DagsHub) entra junto:
# DVC_REMOTO_URL (o mesmo do .dvc/config), DVC_USUARIO e DVC_TOKEN (um token do DagsHub).
# Só é trocado quando vem no ambiente.
if [ -n "${GITHUB_TOKEN_RETREINO:-}" ]; then
  [ -n "${DVC_TOKEN:-}" ] || echo "Aviso: sem DVC_TOKEN, a esteira não envia as versões ao DagsHub."
  k create secret generic retreino-segredos \
    --from-literal=GITHUB_TOKEN_RETREINO="$GITHUB_TOKEN_RETREINO" \
    --from-literal=DVC_REMOTO_URL="${DVC_REMOTO_URL:-}" \
    --from-literal=DVC_USUARIO="${DVC_USUARIO:-}" \
    --from-literal=DVC_TOKEN="${DVC_TOKEN:-}" \
    --dry-run=client -o yaml | k apply -f - >/dev/null
  k rollout restart deployment/worker-retreino >/dev/null 2>&1 || true
  echo "retreino-segredos atualizado."
elif ! k get secret retreino-segredos >/dev/null 2>&1; then
  echo "Aviso: sem GITHUB_TOKEN_RETREINO, a esteira não abre as issues nem o PR do ponteiro."
fi
if k get secret airflow-senhas >/dev/null 2>&1; then
  echo "airflow-senhas já existe; mantido."
else
  k create secret generic airflow-senhas \
    --from-literal=senhas.json="{\"admin\": \"$(aleatorio | cut -c1-24)\"}"
fi

etapa "Imagem economia-airflow:$TAG"
anterior=$(k get deployment airflow -o jsonpath='{.spec.template.spec.containers[0].image}' 2>/dev/null || true)
anterior=${anterior##*:}
docker build --pull -t "economia-airflow:$TAG" -f k8s/imagens/airflow.Dockerfile .
docker save "economia-airflow:$TAG" | sudo -n /usr/local/bin/k3s ctr -n k8s.io images import -
docker image rm "economia-airflow:$TAG" >/dev/null

mkdir -p k8s/.airflow
cat > k8s/.airflow/kustomization.yaml <<KUST
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../airflow
images:
  - name: economia-airflow
    newTag: "$TAG"
KUST

etapa "Banco airflow no PostgreSQL"
# o Job é imutável: recria a cada execução (ele não faz nada se o banco já existe)
k delete job airflow-banco --ignore-not-found --wait=true
kubectl apply -k k8s/.airflow -l app.kubernetes.io/component=banco
if ! k wait --for=condition=complete job/airflow-banco --timeout=3m; then
  k logs job/airflow-banco --tail=50 || true
  echo "O banco do Airflow não ficou pronto; o Airflow não foi atualizado."
  exit 1
fi

etapa "Airflow"
kubectl apply -k k8s/.airflow
if ! k rollout status deployment/airflow --timeout=10m; then
  k logs deployment/airflow -c migrar-banco --tail=50 || true
  echo "O Airflow não subiu. Para voltar: kubectl -n $NS rollout undo deployment/airflow"
  exit 1
fi

etapa "Limpeza das imagens antigas do Airflow"
sudo -n /usr/local/bin/k3s ctr -n k8s.io images ls -q \
  | grep -E '^docker\.io/library/economia-airflow:' \
  | grep -v -E ":($TAG|${anterior:-nenhuma})$" \
  | while read -r imagem; do sudo -n /usr/local/bin/k3s ctr -n k8s.io images rm "$imagem" >/dev/null; done || true
df -h / | tail -1

cat <<FIM

Airflow $TAG no ar. Para abrir a interface no seu computador:
  kubectl -n $NS port-forward svc/airflow 8080:8080    (no servidor)
  ssh -L 8080:localhost:8080 <usuario>@<servidor>      (no seu computador, se estiver fora dele)
  http://localhost:8080, usuário admin. A senha:
  kubectl -n $NS get secret airflow-senhas -o jsonpath='{.data.senhas\.json}' | base64 -d
FIM
