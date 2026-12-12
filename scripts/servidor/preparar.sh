#!/usr/bin/env bash
# Preparação do servidor da equipe para a produção (#130). Roda com sudo, uma etapa por vez:
#
#   sudo CA_CLOUDFLARE='...' PRINCIPAIS_CLOUDFLARE='...' scripts/servidor/preparar.sh ssh   # OpenSSH só no 127.0.0.1, sem senha
#   sudo CONTA_ACESSO=... scripts/servidor/preparar.sh conta-acesso   # e-mail do Access com outro nome
#   sudo TOKEN_TUNEL=... scripts/servidor/preparar.sh cloudflared
#   sudo scripts/servidor/preparar.sh k3s          # k3s de nó único (containerd do próprio k3s)
#   sudo scripts/servidor/preparar.sh ollama       # Ollama alcançável pelos pods, e só por eles
#   sudo scripts/servidor/preparar.sh segredos     # Secret do cluster a partir de /etc/economia/producao.env
#   sudo TOKEN_RUNNER=... scripts/servidor/preparar.sh runner
#   sudo scripts/servidor/preparar.sh dados        # pasta da base que o worker-retreino lê (spec 179)
#
# O passo a passo, com o que fazer no painel da Cloudflare e no GitHub, está em
# docs/processo/servidor-producao.md. Nenhum segredo é escrito no repositório nem no log.
set -euo pipefail

REPOSITORIO="challenge2-qualidade-vida/challenge2-qualidade-de-vida"
USUARIO_DEPLOY=github-deploy
ETC=/etc/economia
RAIZ=$(cd "$(dirname "$0")/../.." && pwd)
PESSOA=${SUDO_USER:-}

[ "$(id -u)" -eq 0 ] || { echo "Rode com sudo."; exit 1; }

etapa_ssh() {
  [ -n "$PESSOA" ] || { echo "Rode com sudo a partir da sua conta (SUDO_USER vazio)."; exit 1; }
  local chaves="/home/$PESSOA/.ssh/authorized_keys"
  # Chave pública da CA de certificados curtos do Cloudflare Access (painel: Access controls >
  # Service credentials > SSH). Com ela, o terminal SSH no navegador entra sem chave no
  # computador da pessoa; o nome no certificado é o começo do e-mail (antes do @).
  local ca=/etc/ssh/cloudflare-ca.pub
  if [ -n "${CA_CLOUDFLARE:-}" ]; then
    printf '%s\n' "$CA_CLOUDFLARE" > "$ca"
    chmod 644 "$ca"
  fi
  if [ ! -s "$chaves" ] && [ ! -s "$ca" ]; then
    echo "Sem senha no SSH, é preciso uma forma de entrar:"
    echo "  - a CA da Cloudflare: sudo CA_CLOUDFLARE='<chave da CA>' $0 ssh; ou"
    echo "  - chaves públicas em $chaves."
    exit 1
  fi
  apt-get update -qq
  apt-get install -y -qq openssh-server tmux
  local confiar_ca=""
  if [ -s "$ca" ]; then
    # Quem pode entrar com certificado em cada conta: um nome por linha, o começo do e-mail
    # (antes do @) de quem o Access liberou. PRINCIPAIS_CLOUDFLARE acrescenta nomes diferentes
    # da conta (ex.: e-mail contatofulano@... entrando na conta fulano).
    install -d -m 755 /etc/ssh/principais
    { echo "$PESSOA"; for nome in ${PRINCIPAIS_CLOUDFLARE:-}; do echo "$nome"; done; } \
      | sort -u > "/etc/ssh/principais/$PESSOA"
    chmod 644 "/etc/ssh/principais/$PESSOA"
    confiar_ca="TrustedUserCAKeys $ca
AuthorizedPrincipalsFile /etc/ssh/principais/%u"
  fi
  # o túnel entrega o SSH no localhost: nada escuta na rede
  cat > /etc/ssh/sshd_config.d/10-economia.conf <<CONF
# Servidor da EconoMIA (#130): SSH só pelo Cloudflare Tunnel, com chave ou certificado da Cloudflare
ListenAddress 127.0.0.1
ListenAddress ::1
PubkeyAuthentication yes
$confiar_ca
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
AllowUsers $PESSOA
CONF
  sshd -t
  systemctl daemon-reload
  systemctl enable --now ssh
  systemctl restart ssh.socket 2>/dev/null || true
  systemctl restart ssh
  ss -tlnp | grep -E ':22\b' || true
  echo "SSH pronto: escuta só em 127.0.0.1:22 e aceita só a conta $PESSOA, com chave."
}

etapa_conta_acesso() {
  # O terminal SSH no navegador da Cloudflare sempre entra na conta com o nome do começo do
  # e-mail (antes do @). Quando esse nome não é a conta da pessoa, esta etapa cria uma conta
  # com esse nome, sem senha, que ao entrar vira a conta da pessoa (sudo -iu, sem senha).
  [ -n "$PESSOA" ] || { echo "Rode com sudo a partir da sua conta (SUDO_USER vazio)."; exit 1; }
  : "${CONTA_ACESSO:?defina CONTA_ACESSO com o começo do e-mail liberado no Access}"
  local conf=/etc/ssh/sshd_config.d/10-economia.conf
  [ -f "$conf" ] || { echo "Rode a etapa ssh antes."; exit 1; }

  id "$CONTA_ACESSO" >/dev/null 2>&1 || useradd --create-home --shell /bin/bash "$CONTA_ACESSO"
  passwd -l "$CONTA_ACESSO" >/dev/null
  echo "$CONTA_ACESSO" > "/etc/ssh/principais/$CONTA_ACESSO"
  chmod 644 "/etc/ssh/principais/$CONTA_ACESSO"
  grep -qE "^AllowUsers .*\b$CONTA_ACESSO\b" "$conf" || sed -i "s/^AllowUsers .*/& $CONTA_ACESSO/" "$conf"

  printf '%s ALL=(%s) NOPASSWD: ALL\n' "$CONTA_ACESSO" "$PESSOA" > /etc/sudoers.d/economia-conta-acesso
  chmod 440 /etc/sudoers.d/economia-conta-acesso
  visudo -cf /etc/sudoers.d/economia-conta-acesso

  local casa="/home/$CONTA_ACESSO"
  cat > "$casa/.bash_profile" <<PERFIL
# Conta de acesso pelo terminal da Cloudflare: entra direto na conta $PESSOA
exec sudo -iu $PESSOA
PERFIL
  chown "$CONTA_ACESSO:$CONTA_ACESSO" "$casa/.bash_profile"

  sshd -t
  systemctl restart ssh
  echo "Conta $CONTA_ACESSO pronta: pelo terminal no navegador, ela entra direto como $PESSOA."
}

etapa_cloudflared() {
  : "${TOKEN_TUNEL:?defina TOKEN_TUNEL com o token do túnel (painel da Cloudflare)}"
  mkdir -p --mode=0755 /usr/share/keyrings
  curl -fsSL https://pkg.cloudflare.com/cloudflare-public-v2.gpg -o /usr/share/keyrings/cloudflare-public-v2.gpg
  echo "deb [signed-by=/usr/share/keyrings/cloudflare-public-v2.gpg] https://pkg.cloudflare.com/cloudflared any main" \
    > /etc/apt/sources.list.d/cloudflared.list
  apt-get update -qq
  apt-get install -y -qq cloudflared
  # o serviço guarda o token na unidade do systemd, fora do repositório
  cloudflared service uninstall >/dev/null 2>&1 || true
  cloudflared service install "$TOKEN_TUNEL" >/dev/null
  systemctl enable --now cloudflared
  systemctl --no-pager --lines=0 status cloudflared
  echo "cloudflared pronto. As rotas (economia e ssh) ficam no painel da Cloudflare."
}

etapa_k3s() {
  # O k3s usa o próprio containerd, e não o Docker da máquina: o Docker do snap roda confinado,
  # e o CNI do k3s não acha a rede dos pods criados por ele. O deploy monta as imagens no Docker
  # e importa no containerd do k3s (scripts/servidor/deploy.sh).
  # NodePorts só no 127.0.0.1: o frontend (30080) só é alcançado pelo túnel.
  curl -sfL https://get.k3s.io | INSTALL_K3S_CHANNEL=stable sh -s - server \
    --disable traefik \
    --disable servicelb \
    --write-kubeconfig-mode 600 \
    --kube-proxy-arg nodeport-addresses=127.0.0.1/32
  # o nó demora alguns segundos para se registrar depois que a API do k3s responde
  echo "Esperando o nó do k3s se registrar..."
  until kubectl get nodes -o name 2>/dev/null | grep -q '^node/'; do sleep 2; done
  kubectl wait --for=condition=Ready node --all --timeout=5m
  kubectl -n kube-system rollout status deployment/coredns --timeout=5m
  kubectl create namespace economia --dry-run=client -o yaml | kubectl apply -f -
  ip -4 addr show cni0 2>/dev/null | grep inet || echo "Aviso: a ponte cni0 aparece quando o primeiro pod sobe."
  echo "k3s pronto, com o namespace economia."
}

etapa_ollama() {
  # Os pods chegam na máquina por 10.42.0.1 (cni0). O Ollama passa a escutar em todas as
  # interfaces, e uma regra do nftables recusa a porta 11434 vinda de fora (rede local ou internet).
  apt-get install -y -qq nftables
  mkdir -p /etc/systemd/system/ollama.service.d "$ETC"
  cat > /etc/systemd/system/ollama.service.d/10-economia.conf <<CONF
[Service]
Environment="OLLAMA_HOST=0.0.0.0:11434"
CONF
  cat > "$ETC/ollama-firewall.nft" <<'NFT'
# Ollama da EconoMIA (#130): só a própria máquina, os pods do k3s e os containers do Docker
table inet economia_ollama
delete table inet economia_ollama
table inet economia_ollama {
  chain entrada {
    type filter hook input priority -10; policy accept;
    tcp dport 11434 iifname "lo" accept
    tcp dport 11434 ip saddr { 10.42.0.0/16, 172.16.0.0/12 } accept
    tcp dport 11434 drop
  }
}
NFT
  cat > /etc/systemd/system/economia-ollama-firewall.service <<UNIT
[Unit]
Description=Regra do nftables que fecha o Ollama para a rede (EconoMIA)
Before=ollama.service
After=network-pre.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f $ETC/ollama-firewall.nft
ExecStop=/usr/sbin/nft delete table inet economia_ollama

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  systemctl enable --now economia-ollama-firewall
  systemctl restart ollama
  sleep 2
  ss -tlnp | grep 11434 || true
  echo "Ollama pronto: escuta em 0.0.0.0:11434, com a porta fechada para fora."
}

etapa_segredos() {
  local arquivo="$ETC/producao.env"
  if [ ! -s "$arquivo" ]; then
    echo "Crie $arquivo (root, modo 600) com POSTGRES_PASSWORD e as chaves do Langfuse,"
    echo "uma por linha, no formato NOME=valor, sem aspas. Veja docs/processo/servidor-producao.md."
    exit 1
  fi
  chown root:root "$arquivo"
  chmod 600 "$arquivo"
  grep -q '^POSTGRES_PASSWORD=' "$arquivo" || { echo "Falta POSTGRES_PASSWORD em $arquivo."; exit 1; }
  # o kubectl guarda as aspas como parte do valor (NOME="valor"), ao contrário do Docker Compose:
  # tira as aspas de fora, simples ou duplas, numa cópia temporária
  local limpo
  limpo=$(mktemp)
  chmod 600 "$limpo"
  sed -E "s/^([A-Za-z_][A-Za-z0-9_]*)=\"(.*)\"[[:space:]]*\$/\1=\2/; s/^([A-Za-z_][A-Za-z0-9_]*)='(.*)'[[:space:]]*\$/\1=\2/" \
    "$arquivo" > "$limpo"
  kubectl -n economia create secret generic economia-segredos --from-env-file="$limpo" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  rm -f "$limpo"
  echo "Secret economia-segredos atualizado com as chaves: $(cut -d= -f1 "$arquivo" | grep -v '^#' | tr '\n' ' ')"
  echo "Para a API ler os valores novos: kubectl -n economia rollout restart deployment/api deployment/worker"
}

etapa_runner() {
  : "${TOKEN_RUNNER:?defina TOKEN_RUNNER (gh api -X POST repos/$REPOSITORIO/actions/runners/registration-token --jq .token)}"
  command -v kubectl >/dev/null || { echo "Rode a etapa k3s antes."; exit 1; }

  id "$USUARIO_DEPLOY" >/dev/null 2>&1 || useradd --create-home --shell /bin/bash "$USUARIO_DEPLOY"
  # o deploy monta as imagens no Docker da máquina; por isso a trava abaixo é obrigatória
  usermod -aG docker "$USUARIO_DEPLOY"
  # e importa/apaga as imagens no containerd do k3s, que só o root acessa (o grupo docker já dá
  # o mesmo poder que o root, então esta regra não amplia o acesso)
  cat > /etc/sudoers.d/economia-deploy <<SUDO
$USUARIO_DEPLOY ALL=(root) NOPASSWD: /usr/local/bin/k3s ctr -n k8s.io images import -
$USUARIO_DEPLOY ALL=(root) NOPASSWD: /usr/local/bin/k3s ctr -n k8s.io images ls -q
$USUARIO_DEPLOY ALL=(root) NOPASSWD: /usr/local/bin/k3s ctr -n k8s.io images rm *
SUDO
  chmod 440 /etc/sudoers.d/economia-deploy
  visudo -cf /etc/sudoers.d/economia-deploy
  local casa="/home/$USUARIO_DEPLOY"

  # trava: cópia fora do repositório, que só o root altera
  install -d -m 755 "$ETC"
  install -m 755 -o root -g root "$RAIZ/scripts/servidor/trava-runner-deploy.sh" "$ETC/trava-runner-deploy.sh"

  # acesso ao cluster só no namespace economia
  kubectl apply -f "$RAIZ/k8s/acesso-deploy.yaml" >/dev/null
  local token=""
  until [ -n "$token" ]; do
    token=$(kubectl -n economia get secret deploy-token -o jsonpath='{.data.token}' 2>/dev/null | base64 -d || true)
    [ -n "$token" ] || sleep 1
  done
  install -d -m 700 -o "$USUARIO_DEPLOY" -g "$USUARIO_DEPLOY" "$casa/.kube"
  kubectl config view --raw -o jsonpath='{.clusters[0].cluster.certificate-authority-data}' | base64 -d > "$casa/.kube/ca.crt"
  KUBECONFIG="$casa/.kube/config" kubectl config set-cluster k3s --server=https://127.0.0.1:6443 \
    --certificate-authority="$casa/.kube/ca.crt" --embed-certs=true >/dev/null
  KUBECONFIG="$casa/.kube/config" kubectl config set-credentials deploy --token="$token" >/dev/null
  KUBECONFIG="$casa/.kube/config" kubectl config set-context economia --cluster=k3s --user=deploy --namespace=economia >/dev/null
  KUBECONFIG="$casa/.kube/config" kubectl config use-context economia >/dev/null
  rm -f "$casa/.kube/ca.crt"
  chown -R "$USUARIO_DEPLOY:$USUARIO_DEPLOY" "$casa/.kube"
  chmod 600 "$casa/.kube/config"

  # runner do GitHub Actions, só com o rótulo "deploy" (sem os rótulos padrão)
  local pasta="$casa/actions-runner"
  if [ ! -f "$pasta/.runner" ]; then
    local versao
    versao=$(curl -fsSL https://api.github.com/repos/actions/runner/releases/latest | sed -n 's/.*"tag_name": *"v\([^"]*\)".*/\1/p')
    sudo -u "$USUARIO_DEPLOY" mkdir -p "$pasta"
    curl -fsSL "https://github.com/actions/runner/releases/download/v$versao/actions-runner-linux-x64-$versao.tar.gz" \
      | sudo -u "$USUARIO_DEPLOY" tar xz -C "$pasta"
    (cd "$pasta" && sudo -u "$USUARIO_DEPLOY" ./config.sh --unattended \
      --url "https://github.com/$REPOSITORIO" --token "$TOKEN_RUNNER" \
      --name servidor-deploy --labels deploy --no-default-labels --replace)
  fi
  grep -q '^ACTIONS_RUNNER_HOOK_JOB_STARTED=' "$pasta/.env" 2>/dev/null \
    || echo "ACTIONS_RUNNER_HOOK_JOB_STARTED=$ETC/trava-runner-deploy.sh" >> "$pasta/.env"
  # o kubectl do k3s ignora ~/.kube/config se KUBECONFIG estiver vazia
  grep -q '^KUBECONFIG=' "$pasta/.env" 2>/dev/null \
    || echo "KUBECONFIG=$casa/.kube/config" >> "$pasta/.env"
  chown "$USUARIO_DEPLOY:$USUARIO_DEPLOY" "$pasta/.env"
  # o svc.sh cria o arquivo .service quando instala o serviço
  (
    cd "$pasta"
    if [ -f .service ]; then ./svc.sh stop; else ./svc.sh install "$USUARIO_DEPLOY"; fi
    ./svc.sh start
  )
  echo "Runner de deploy pronto (rótulo deploy, usuário $USUARIO_DEPLOY, trava em $ETC)."
}

etapa_dados() {
  # /srv/economia/dados vira /app/data no worker-retreino. O deploy escreve nela a avaliação e
  # os ponteiros do DVC; o worker traz a base (raw/) com dvc pull e grava as receitas da web,
  # o cache do DVC e os manifestos das coleções (decisão de 11/12/2026).
  install -d -m 755 -o "$USUARIO_DEPLOY" -g "$USUARIO_DEPLOY" /srv/economia/dados
  install -d -m 755 -o "$USUARIO_DEPLOY" -g "$USUARIO_DEPLOY" /srv/economia/dados/raw
  echo "Pasta /srv/economia/dados pronta. A base vem do DVC no primeiro reindexar do worker"
  echo "(Secret retreino-segredos com DVC_REMOTO_URL, DVC_USUARIO e DVC_TOKEN)."
}

case "${1:-}" in
  dados) etapa_dados ;;
  ssh) etapa_ssh ;;
  conta-acesso) etapa_conta_acesso ;;
  cloudflared) etapa_cloudflared ;;
  k3s) etapa_k3s ;;
  ollama) etapa_ollama ;;
  segredos) etapa_segredos ;;
  runner) etapa_runner ;;
  *)
    echo "Uso: sudo $0 ssh|conta-acesso|cloudflared|k3s|ollama|segredos|runner|dados"
    exit 1
    ;;
esac
