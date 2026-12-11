# Servidor da produção: k3s, Cloudflare Tunnel, SSH e deploy

O servidor da equipe (um computador local) roda a produção da EconoMIA (#130). Este guia mostra como preparar a máquina do zero, como entrar nela de longe e como o deploy da `main` funciona. As decisões estão em [decisoes.md](../decisoes.md) (30/11/2026), e a arquitetura em [visão geral, seção 6](../arquitetura/visao-geral.md#6-infraestrutura-e-operação).

| Peça | Onde roda | Para quê |
| --- | --- | --- |
| `cloudflared` | systemd, na máquina | Túnel de saída até a Cloudflare: `economia.pedrolucasdourado.stream` (app) e `ssh.pedrolucasdourado.stream` (SSH) |
| `sshd` | systemd, só em `127.0.0.1:22` | Acesso remoto, só pelo túnel e só com chave |
| k3s | systemd, com o containerd do próprio k3s | API, worker, frontend, PostgreSQL, Redis e Qdrant no namespace `economia` (manifests em `k8s/`) |
| Ollama | systemd, na máquina (GPU) | LLM. Os pods chegam nele pelo Service `ollama` (10.42.0.1) |
| Runner `deploy` | systemd, usuário `github-deploy` | Deploy a cada push na `main` (workflow `Deploy da produção`) |
| Runner `servidor-economia` | systemd, usuário `github-runner` | Avaliação dos PRs ([runner-self-hosted.md](runner-self-hosted.md)), sem Docker |

O `cloudflared` fica fora do cluster de propósito: se o k3s ou um deploy quebrar, o SSH continua de pé para consertar.

## 1. Antes de começar

- **Disco:** o servidor tinha 12 GB livres em 30/11/2026. As imagens da API (PyTorch, docTR) passam de alguns GB cada. Libere espaço antes do primeiro deploy (item F8 da [maturidade](../semana-3/maturidade-llmops.md)): `docker system df`, `docker image prune -a` e modelos do Ollama que não são usados (`ollama list`, `ollama rm`).
- **Forks:** um repositório público não pode proibir forks. A proteção fica em duas camadas:
  1. **No GitHub (Admin):** em **Settings > Actions > General > Approval for running fork pull request workflows from contributors**, marque **Require approval for all external contributors**.
  2. **No servidor:** a trava do runner de deploy ([trava-runner-deploy.sh](../../scripts/servidor/trava-runner-deploy.sh)), instalada em `/etc/economia`, fora do repositório. Ela roda antes de cada job e recusa tudo que não for o workflow `deploy-producao.yml` em `push` ou `workflow_dispatch` na `main` deste repositório. Um PR de fork chega como `pull_request` (ou `pull_request_target`) e é recusado antes do primeiro passo.
- **Proteção da `main`:** como cada push na `main` vira deploy, a `main` precisa estar protegida (só PR, com revisão), como em [configuracao-github.md](configuracao-github.md).

## 2. Cloudflare (painel)

1. **Túnel:** em **Zero Trust > Networks > Tunnels > Create a tunnel**, escolha **Cloudflared**, dê o nome `economia-servidor` e copie o **token** do comando de instalação (o texto depois de `service install`). Não salve o token no repositório.
2. **Rotas (Public hostnames)** do túnel:

   | Hostname | Serviço |
   | --- | --- |
   | `economia.pedrolucasdourado.stream` | `HTTP` → `localhost:30080` |
   | `ssh.pedrolucasdourado.stream` | `SSH` → `localhost:22` |

3. **Cloudflare Access para o SSH:** em **Zero Trust > Access > Applications > Add an application > Self-hosted**, domínio `ssh.pedrolucasdourado.stream`, com uma política **Allow** só para os e-mails de quem pode entrar. Sem isso, qualquer pessoa chega até a tela de login do SSH (ainda barrada pela chave, mas exposta).

A Cloudflare encerra a requisição que passa de 100 segundos sem resposta (erro 524). As respostas longas do LLM precisam começar a mandar o texto antes disso.

## 3. Preparar a máquina

Rode da raiz do repositório, na conta da pessoa administradora (com `sudo`). Cada etapa pode ser repetida.

**SSH.** A senha fica desligada. A forma principal de entrar é o **certificado curto do Cloudflare Access**: no painel, em **Zero Trust > Access controls > Service credentials > SSH > Add a certificate**, escolha o app `ssh.pedrolucasdourado.stream`, clique em **Generate certificate** e copie a **CA public key**. Depois, no Servidor:

```bash
sudo CA_CLOUDFLARE='<CA public key copiada>' scripts/servidor/preparar.sh ssh
```

O certificado leva o nome do começo do e-mail (antes do `@`), que precisa ser igual à conta no Servidor (`lucasdray`). Também dá para entrar com chave: coloque a chave pública em `~/.ssh/authorized_keys` no Servidor.

**Túnel**, com o token do passo 2 (o espaço no começo da linha evita que o token vá para o histórico do bash):

```bash
 sudo TOKEN_TUNEL='<token do túnel>' scripts/servidor/preparar.sh cloudflared
```

**k3s** (instalado pelo script oficial `get.k3s.io`, canal `stable`). Ele usa o próprio containerd, e não o Docker: esta máquina tem o Docker do snap, que roda confinado, e com ele (`--docker`) o CNI do k3s não acha a rede dos pods. O deploy monta as imagens no Docker e importa no containerd do k3s:

```bash
sudo scripts/servidor/preparar.sh k3s
```

**Ollama** escutando para os pods, com a porta 11434 fechada para a rede por uma regra do nftables:

```bash
sudo scripts/servidor/preparar.sh ollama
```

**Segredos.** Crie `/etc/economia/producao.env` (só o root lê), no formato `NOME=valor`, sem aspas, com pelo menos `POSTGRES_PASSWORD` e as chaves do Langfuse (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL`). Depois:

```bash
sudo scripts/servidor/preparar.sh segredos
```

**Runner de deploy.** O token de registro vale por uma hora e sai do GitHub (papel Admin):

```bash
 sudo TOKEN_RUNNER="$(gh api -X POST repos/challenge2-qualidade-vida/challenge2-qualidade-de-vida/actions/runners/registration-token --jq .token)" scripts/servidor/preparar.sh runner
```

Na página **Settings > Actions > Runners**, ele aparece como `servidor-deploy`, só com o rótulo `deploy`.

**kubectl para a pessoa administradora** (opcional, para não precisar de `sudo` a cada comando; o `kubectl` do k3s exige `KUBECONFIG` definida para não cair em `/etc/rancher/k3s/k3s.yaml`):

```bash
mkdir -p ~/.kube && sudo cat /etc/rancher/k3s/k3s.yaml > ~/.kube/config && chmod 600 ~/.kube/config
grep -q 'KUBECONFIG=' ~/.bashrc || echo 'export KUBECONFIG="$HOME/.kube/config"' >> ~/.bashrc
export KUBECONFIG="$HOME/.kube/config"
```

### Segredos e modelo no GitHub Actions

O workflow `Deploy da produção` lê o ambiente `producao` (**Settings > Environments**), que só aceita a branch `main`:

| Tipo | Nome | Para quê |
| --- | --- | --- |
| Secret | `POSTGRES_PASSWORD` | Senha do PostgreSQL |
| Secret | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Langfuse da produção |
| Variável | `OLLAMA_MODELO` | Modelo do LLM. Sem ela, vale o padrão do código |

A cada deploy, os quatro secrets substituem o `economia-segredos` inteiro. Uma chave posta só no `producao.env` se perde, então uma chave nova entra também no workflow e no [configuracao-deploy.sh](../../scripts/servidor/configuracao-deploy.sh). O `producao.env` fica para preparar uma máquina do zero. O GitHub não mostra o valor de um secret salvo: guarde uma cópia em um gerenciador de senhas.

- **Trocar o modelo:** rode `ollama pull <modelo>` no servidor, mude a variável (`gh variable set OLLAMA_MODELO --env producao`) e rode o workflow **Deploy da produção**. O deploy para antes do build se o modelo não estiver baixado.
- **Trocar a senha do banco:** mude antes no PostgreSQL (`ALTER USER`) e depois o secret. O deploy recusa uma senha diferente da que está em uso.
- **Rollback:** o `rollout undo` volta a imagem e o modelo, mas não o conteúdo do Secret.

## 4. Primeiro deploy

1. Rode o workflow **Deploy da produção** pela aba **Actions** (botão **Run workflow** na `main`), ou faça o merge de um PR na `main`.
2. O deploy ([deploy.sh](../../scripts/servidor/deploy.sh)) monta as imagens `economia-api`, `economia-frontend` e `economia-migracoes` com a tag do commit e importa no containerd do k3s (o usuário `github-deploy` tem uma regra do `sudo` só para importar, listar e apagar imagens), aplica `k8s/dados`, roda o Job das migrações, aplica `k8s/app`, espera o rollout e confere `http://127.0.0.1:30080/saude`. Se o rollout ou o `/saude` falhar, ele faz `kubectl rollout undo` e o job fica vermelho. As migrações não são desfeitas: elas precisam ser compatíveis com a versão anterior.
3. **Qdrant vazio:** o Qdrant da produção começa sem as coleções `base_conhecimento_e5` e `evidencias_verificacao_e5`. Até elas serem indexadas, o Miau-ricio responde que não encontrou. A indexação na produção ainda está a fazer.

## 5. Acesso remoto (SSH) e o Claude Code

Neste guia, **Servidor** é o computador Linux da equipe, onde a produção roda, e **Mac** (ou outro computador) é de onde você acessa.

### Pelo navegador (sem instalar nada no Mac)

1. No painel da Cloudflare, no app `ssh.pedrolucasdourado.stream` (**Access controls > Applications > Edit**), ligue **Allow access through browser-based RDP, SSH, or VNC sessions** e escolha **SSH**. A política do app precisa ser **Allow** (o terminal no navegador não aceita **Bypass**).
2. No Mac, abra **https://ssh.pedrolucasdourado.stream**, faça o login com o e-mail liberado e use a conta `lucasdray`. A Cloudflare entrega um certificado curto, que o Servidor aceita pela CA configurada na etapa SSH.

### Pelo Terminal do Mac

Instale o `cloudflared` no Mac (`brew install cloudflared`) e gere a configuração do SSH com o certificado curto:

```bash
cloudflared access ssh-config --hostname ssh.pedrolucasdourado.stream --short-lived-cert >> ~/.ssh/config
```

Depois, `ssh lucasdray@ssh.pedrolucasdourado.stream`. Na primeira vez, o navegador abre o login da Cloudflare.

### Claude Code no Servidor

Já dentro do Servidor (pelo navegador ou pelo Terminal), use o `tmux`, para a sessão não cair se a conexão cair:

```bash
tmux new -As claude
```

```bash
cd ~/"Área de Trabalho"/challenge2-qualidade-de-vida && claude
```

Para voltar a uma sessão aberta depois de reconectar, rode o mesmo `tmux new -As claude`.

O certificado curto vem do recurso **Short-lived certificates (legacy)** da Cloudflare, que ela não recomenda para instalações novas (a alternativa é o Access for Infrastructure, com o cliente WARP). Ele continua funcionando e é o que permite o terminal no navegador ([certificados curtos](https://developers.cloudflare.com/cloudflare-one/applications/non-http/short-lived-certificates-legacy), [terminal no navegador](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/non-http/browser-rendering/)).

## 6. Operação

| Para | Comando |
| --- | --- |
| Ver tudo | `kubectl -n economia get pods,svc,hpa,pvc` |
| Logs da API | `kubectl -n economia logs deploy/api -f` |
| Logs do worker | `kubectl -n economia logs deploy/worker -f` |
| Voltar a versão | `kubectl -n economia rollout undo deployment/api deployment/worker deployment/frontend` |
| Reiniciar depois de mudar segredos | `kubectl -n economia rollout restart deployment/api deployment/worker` |
| Escalar o worker à mão | `kubectl -n economia scale deployment/worker --replicas=2` (o HPA volta a decidir depois) |
| Deploy à mão no servidor | `sudo -iu github-deploy`, entrar numa cópia da `main` e rodar `scripts/servidor/deploy.sh` |
| Túnel | `systemctl status cloudflared` e `journalctl -u cloudflared -f` |
| Runner de deploy | `systemctl status 'actions.runner.*servidor-deploy*'` |
| Espaço em disco | `df -h /` e `docker system df` |
| Subir ou atualizar o Airflow | `scripts/servidor/airflow.sh` ([guia](airflow.md)) |
| Logs do Airflow | `kubectl -n economia logs deploy/airflow -c scheduler -f` (ou `-c api-server`, `-c dag-processor`) |

**AppArmor:** neste Ubuntu (26.04, kernel 7.0), o perfil AppArmor que o containerd do k3s aplica aos contêineres fica empilhado (`cri-containerd.apparmor.d//&unconfined`) e bloqueia sinais entre os processos do próprio contêiner: o PostgreSQL não conseguia nem pedir o checkpoint, e o `gosu` da imagem ficava preso a 100% de CPU. Por isso os pods da aplicação rodam com `appArmorProfile: Unconfined` e o PostgreSQL roda direto como o usuário `postgres` (uid 70). O isolamento por namespaces e cgroups continua. As negações aparecem em `journalctl -k | grep apparmor`.

**Segredos com aspas:** o `kubectl --from-env-file` guarda as aspas como parte do valor (ao contrário do Docker Compose). A etapa `segredos` tira as aspas de fora antes de criar o Secret.

O PostgreSQL, o Redis e o Qdrant guardam os dados em volumes `local-path` do k3s (pastas em `/var/lib/rancher/k3s/storage`). Apagar o namespace `economia` apaga os dados.
