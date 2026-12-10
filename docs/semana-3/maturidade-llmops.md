# Maturidade de LLMOps: comparação com o nível 2 do MLOps do Google

Compara o que o repositório tem com o nível 2 do modelo de maturidade de MLOps do Google (CI/CD de pipeline automatizado), adaptado para LLMOps, e lista o que falta como um backlog. A coluna **Feito** é atualizada a cada entrega de LLMOps (skill [atualizar-maturidade-llmops](../../.claude/skills/atualizar-maturidade-llmops/SKILL.md)).

**Atualizado em:** 10/12/2026

## Como o nível 2 foi adaptado

- O **"modelo"** é o pacote **prompt + LLM (Ollama) + embeddings + índice + limiares**.
- O **pipeline** é **ingestão → fragmentação → indexação → avaliação → aprovação → promoção → implantação → monitoramento**.

## 1. Situação por componente

| # | Componente do nível 2 | Nível hoje | O que já existe | O que falta para o nível 2 |
|---|---|---|---|---|
| A | **CI do código** | 2 | Na `main`: workflow `CI` com ruff, import-linter, pytest com cobertura mínima de 89%, frontend, docker build e Trivy (PRs #104 e #106), contratos do Langfuse, Dependabot e o `Convenções`, com os checks obrigatórios na proteção da `main` | O notebook no runner self-hosted (A6) |
| B | **Avaliação automática com aprovação** | 1 → 2 quando a avaliação for ligada no runner | Na `main` (PR #116): workflow `Avaliação`, módulo de aprovação, limites, linha de base e runner self-hosted online no servidor | Ligar a variável `AVALIACAO_NO_SERVIDOR`, a primeira execução no runner e o check **Avaliação com aprovação** obrigatório |
| C | **Dados e índice versionados** (o equivalente ao feature store) | 0–1 | `fontes.json` e licenças no git; PDFs da base e `data/raw/` no DVC (C5, em branch); manifesto da pesquisa de evidências, `indexacao_*.json`; DVC com remoto no DagsHub para o conjunto anonimizado do benchmark de OCR, com manifesto de hashes ligado a cada resultado (C6 e C7, em branch) | Hash dos documentos, manifesto do índice, coleção versionada com alias, ligação entre índice, base e avaliação |
| D | **Pipeline orquestrado** | 0–1 | Comandos da CLI (`receitas.cli`, `verificacao.cli`) e o script de fila em bash da #69 | Um comando de pipeline reproduzível, um workflow que o dispara, tarefas no worker |
| E | **Registro e promoção do "modelo"** | 1 | Prompts com rótulos no Langfuse, cópia local, versão do prompt em cada geração e resultado | O pacote de configuração versionado e uma promoção do prompt com aprovação |
| F | **CD** | 0 | Dockerfile, compose (api, worker RQ, Redis, postgres e qdrant; Ollama da máquina hospedeira) e `/saude`. Arquitetura decidida e documentada em 29/11/2026: produção no servidor da equipe, Cloudflare Tunnel, só local e produção, `main` e `develop` ([visão geral, seção 6](../arquitetura/visao-geral.md#6-infraestrutura-e-operação)). Na branch da #130: k3s com manifests em `k8s/`, imagem do frontend, workflow `Deploy da produção` no runner `deploy` com trava, rollback e script de preparação do servidor ([guia](../processo/servidor-producao.md)) | Preparar o servidor e rodar o primeiro deploy, criar o túnel no painel, as regras da `develop`, indexar o Qdrant da produção, espaço em disco |
| G | **Monitoramento que dispara ação** | 1–2 | Rastreamento, mascaramento (RN30), scores, juiz (DeepSeek desde 08/12/2026) em 20%, 2 alertas que abrem issue; em branch: avaliação da pessoa, saúde das dependências, regras do juiz por ambiente e logs em JSON | Deriva, alerta que dispara a reavaliação, curadoria pelos traces do juiz, Grafana + Loki |
| H | **Governança e segurança** | 1 | gitleaks, mascaramento, decisões registradas; em branch: limite de requisições e termo de consentimento | Exclusão de dados (LGPD, art. 18), runbook |

## 2. Backlog

**Feito:** ✅ na `main` · 🔄 em PR aberto · 🟡 parcial · ⬜ não começado. Na coluna, vêm junto o PR ou o commit e a data.

**Esforço:** P é até meio dia, M é de 1 a 2 dias e G é mais de 2 dias. Os itens com algo em **Precisa de** dependem de uma decisão (registrada com a skill `registrar-decisao`) ou de uma ação de Admin.

### A. CI do código

| Código | Item | Esforço | Depende de | Precisa de | Feito |
|---|---|---|---|---|---|
| A0 | Workflow `CI`: ruff, contratos do import-linter, pytest com cobertura e docker build | M | – | – | ✅ PR #104 (29/11/2026) |
| A1 | Enviar a `ci/26` e abrir o PR (`Closes #26`) | P | A0 | – | ✅ PR #104 mergeado (29/11/2026) |
| A2 | Marcar os checks do `CI` como obrigatórios na proteção da `main` (passo a passo em `docs/processo/configuracao-github.md`) | P | A1 | Pessoa Admin | ✅ checks do `CI` e do `Convenções` obrigatórios na proteção da `main` (29/11/2026) |
| A3 | Cobertura mínima de 89% (`fail_under`), com os testes que levaram de 88,58% a 89,11% | P | A0 | – (decisão registrada em 29/11/2026) | ✅ PR #106 (29/11/2026) |
| A4 | Frontend no CI: `npm ci`, `vitest run`, `tsc` e `vite build` | P | A0 | – | ✅ PR #106 (29/11/2026) |
| A5 | Contratos dos prompts (`pytest -m langfuse`) num workflow diário, manual e nos PRs da leitura dos prompts; a falha agendada abre issue | P | A0 | – (secrets cadastrados em 29/11/2026) | ✅ PR #106 (29/11/2026) |
| A6 | Executar o notebook no CI (`nbclient` já é dependência de dev) | P | B3 | – | ⬜ bloqueado: o notebook precisa dos dados de `data/receitas/` (fora do git), do e5, do Qdrant indexado e do Ollama, então só roda no runner self-hosted (29/11/2026) |
| A7 | Dependabot (pip, npm, actions, Docker) e varredura da imagem com o Trivy (barra as críticas com correção) | P | A0 | Confirmar a política do Trivy (decisão Pendente) | ✅ PR #106 (29/11/2026) |

### B. Avaliação contínua com aprovação

| Código | Item | Esforço | Depende de | Precisa de | Feito |
|---|---|---|---|---|---|
| B1 | Conjunto da aprovação: as 67 perguntas do v3 (receitas) e os 15 casos da verificação. Na GPU, a execução inteira leva poucos minutos, então não foi preciso um subconjunto | P | – | – | ✅ PR #116 (29/11/2026) |
| B2 | Linha de base versionada (`data/avaliacao/aprovacao/linha-de-base/`), limites em `limites.json` e `python -m economia.compartilhado.aprovacao_da_avaliacao`, que falha fora dos limites ou quando a execução não é comparável | M | B1 | – (limites registrados em 29/11/2026, sem justificativa) | ✅ PR #116 (29/11/2026) |
| B3 | Runner self-hosted `servidor-economia` no servidor da equipe (usuário `github-runner`, sem `sudo` e fora do grupo `docker`), com o rótulo `ollama`; workflows de fork só com aprovação ([guia](../processo/runner-self-hosted.md)) | M | – | Ligar a variável `AVALIACAO_NO_SERVIDOR` (Admin) | 🟡 runner online e política de fork em `all_external_contributors`; falta criar a variável `AVALIACAO_NO_SERVIDOR` e a primeira execução (29/11/2026) |
| B4 | Workflow `Avaliação` nos PRs para a `main` e a `develop` que mexem em código, dados ou dependências: roda no runner e publica a tabela no resumo. O check **Avaliação com aprovação** sempre termina (dispensa, aprova ou reprova) | M | B2, B3 | – | ✅ PR #116 (29/11/2026) |
| B5 | A mesma aprovação para a verificação (`verificacao.cli avaliar`) | P | B4 | – | ✅ PR #116 (29/11/2026) |
| B6 | Cada execução do CI vira um run no Langfuse (ambiente `avaliacao`, sufixo `ci-pr<N>-<commit>`) | P | B4 | – | ✅ PR #116 (29/11/2026) |
| B7 | Avaliação de ponta a ponta pela API (spec 140): `avaliar-respostas --api-url` e `avaliar --api-url` com as mesmas métricas da CLI, `scripts/avaliar-ponta-a-ponta.sh` (API de teste numa porta própria, ambiente `ponta_a_ponta`) e o workflow manual `Ponta a ponta` no runner, com o relatório lado a lado por LLM | M | B3 | Modelo baixado no Ollama do servidor | 🔄 branch `fix/140-juiz-ponta-a-ponta`: rodou no servidor com o `gemma3:12b` (execução 47419706887) e no Mac com o `gemma3:12b` e o `qwen2.5:7b`; resultados em `data/avaliacao/ponta-a-ponta/` e relatório em `docs/semana-5/avaliacao-ponta-a-ponta.md` (08/12/2026) |
| B8 | Juiz na avaliação de ponta a ponta: regras de 100% no ambiente `ponta_a_ponta` para fidelidade e relevância (receitas) e para o juiz novo `veredito` (verificação, prompt `juiz/veredito`), e `coletar-notas-do-juiz` grava as notas no resultado | P | B7 | LLM Connection do Gemini respondendo | 🟡 branch `fix/140-juiz-ponta-a-ponta`: evaluators e regras criados em 04/12 com a chave nova; coleta pelo trace e trecho completo no trace corrigidos; o juiz parou depois de 19 notas (provável cota do Gemini gratuito) (08/12/2026) |

### C. Dados e índice versionados (#27)

| Código | Item | Esforço | Depende de | Precisa de | Feito |
|---|---|---|---|---|---|
| C1 | Manifesto da base: hash SHA-256 de cada documento em `fontes.json`, com um teste que falha se o hash não bater | P | – | – | ⬜ |
| C2 | Manifesto do índice gravado a cada `indexar`: hash da base, modelo, dimensões, parâmetros de fragmentação, commit e data, num JSON e nos metadados da coleção | M | C1 | – | ⬜ |
| C3 | Coleção versionada (`base_conhecimento_e5_<hash>`) e um alias do Qdrant (`base_conhecimento_e5`) que a API lê. Promover e voltar atrás vira trocar o alias | M | C2 | Convenção de nomes (decisão) | ⬜ |
| C4 | Ligar cada execução da avaliação ao manifesto do índice e à versão do dataset de perguntas | P | C2 | – | ⬜ |
| C5 | DVC para os PDFs da base de conhecimento e para os dados brutos (`data/raw/`), no mesmo remoto do DagsHub do C6. O `fontes.json`, as licenças e `data/avaliacao/` ficam no Git ([guia](../processo/dados-dvc.md)) | M | C1 | DVC + DagsHub (decisão de 01/12/2026) | 🔄 branch `build/138-dvc-dados`: 41 arquivos com `dvc add` e `dvc push` (01/12/2026) |
| C6 | Conjunto do benchmark de OCR (#93) versionado com DVC e remoto no DagsHub: fotos anonimizadas e conferidas por uma pessoa, anotações e manifesto com o SHA-256 de cada arquivo. As fotos originais não vão para nenhum remoto (RN30) | M | – | DVC + DagsHub (decisão de 29/11/2026) | 🔄 branch `feat/93-ocr-imagens`: 31 fotos no DagsHub com `dvc push` (29/11/2026) |
| C7 | Ligar cada execução do benchmark de OCR à versão do conjunto (`versao_do_conjunto` no `metricas.json`, SHA-256 do manifesto) | P | C6 | – | 🔄 branch `feat/93-ocr-imagens` (29/11/2026) |
| C8 | Conferência dos dados (`conferir-dados`): `fontes.json` contra os PDFs e as licenças, perguntas e casos de avaliação (ids, gabaritos, referências), contagem das coleções do Qdrant contra os manifestos de indexação; roda no B7 | P | – | – | 🔄 branch `feat/140-avaliacao-ponta-a-ponta`: sem problemas nos dados atuais (01/12/2026) |

### D. Pipeline orquestrado

| Código | Item | Esforço | Depende de | Precisa de | Feito |
|---|---|---|---|---|---|
| D1 | Comando `pipeline` idempotente: ingestão → indexação (pula se o hash for o mesmo) → avaliação → relatório Markdown. Substitui o `rodar-matriz-llm.sh` | M | C2, B2 | – | ⬜ |
| D2 | Workflow `Pipeline` manual e agendado no runner self-hosted. Abre um PR com os resultados, em vez de dar push direto | M | D1, B3 | – | ⬜ |
| D3 | Gatilho de dados: um PR que mexe em `data/base-conhecimento/` dispara o D1 com reindexação na coleção nova (sem promover) | P | D2, C3 | – | ⬜ |
| D4 | Reindexação e avaliação como tarefas no worker RQ (com o Redis no compose) | G | F2 | – | 🟡 Redis e worker RQ no compose, com a fila `documentos` (PRs #103 e #101); faltam as tarefas de reindexação e avaliação (29/11/2026) |

### E. Registro e promoção do "modelo"

| Código | Item | Esforço | Depende de | Precisa de | Feito |
|---|---|---|---|---|---|
| E1 | Perfil versionado do pacote (`config/perfis/producao.toml`): LLM, contexto, saída máxima, embeddings, limiar, rótulo do prompt, flags de resposta. A API e a avaliação leem dele | M | – | Formato (decisão) | ⬜ |
| E2 | Comando `promover-prompt <nome> <versão>`: roda o contrato e o B2 com aquela versão e só então move o `production` no Langfuse | M | B2 | – | ⬜ |
| E3 | Gatilho por versão nova de prompt: se o Langfuse tiver automação para isso (a conferir), ela dispara o E2 sem mover o rótulo. Se não tiver, um workflow agendado procura versões novas | P–M | E2 | Pesquisa nos docs do Langfuse | ⬜ |
| E4 | Escolher o modelo de produção pela matriz da #69 e registrar no perfil | P | E1 | Decisão da equipe | 🟡 branch `chore/162-llm-gemma3-12b`: `gemma3:12b` escolhido pela avaliação de ponta a ponta (#140) e decisão registrada; vira o padrão do código, sem o perfil versionado (E1) (08/12/2026) |
| E5 | Prompt `recibaldo/estruturar_itens` (estruturação dos itens da nota pelo LLM, spec 93) no Langfuse com o rótulo `production` e no teste de contrato | P | – | – | 🔄 branch `feat/93-ocr-imagens` (30/11/2026) |
| E6 | Prompt `verificacao/analise` v2 promovido a `production` no Langfuse depois da avaliação das variantes (spec 79): contratos passando nas versões `latest` e `production`, e a comparação registrada em `docs/semana-4/arquitetura-agentes.md`. Promoção manual, sem o E2 | P | – | Decisão de 01/12/2026 | 🔄 branch `build/138-dvc-dados`; rótulo movido no Langfuse em 01/12/2026 |

### F. CD

| Código | Item | Esforço | Depende de | Precisa de | Feito |
|---|---|---|---|---|---|
| F1 | Publicar a imagem no GHCR depois do merge (tags `sha-<commit>` e `main`) | P | A1 | – | ⬜ descartado: as imagens são montadas no próprio servidor e importadas no containerd do k3s, sem registro (30/11/2026) |
| F2 | `docker-compose.prod.yml`: `cloudflared`, frontend, Redis, worker, Flyway e limites de memória, com o Ollama da máquina (sem Caddy) | M | F7 | Como servir o frontend (decisão) | 🟡 #130: manifests do k3s em `k8s/` no lugar do `docker-compose.prod.yml` (decisão de 30/11/2026), frontend em imagem nginx, `cloudflared` no systemd; validados com kubeconform e build do frontend; falta rodar no servidor (30/11/2026) |
| F3 | Deploy a cada merge na `main`, no próprio servidor (sem SSH): build, migrações e `docker compose up` | M | F2, F6 | Mecanismo: runner self-hosted só em `push` na `main` ou script que busca a `main` (decisão) | 🟡 #130: workflow `Deploy da produção` no runner self-hosted `deploy` com trava no servidor (decisão de 30/11/2026), `scripts/servidor/deploy.sh` (build, Job do Flyway, `kubectl apply` e rollout); falta instalar o runner e o primeiro deploy (30/11/2026) |
| F4 | Verificação depois do deploy (`/saude` e uma pergunta de teste com tempo limite) e rollback automático para o commit anterior | P | F3 | – | 🟡 #130: confere o `/saude` pelo NodePort do túnel e faz `kubectl rollout undo` se o rollout ou o `/saude` falhar; falta a pergunta de teste e rodar no servidor (30/11/2026) |
| F5 | Ambiente `producao` no GitHub, com aprovação manual antes do deploy | P | F3 | Configuração do repositório (Admin) | ⬜ |
| F6 | Branch `develop`: criar e proteger; a `main` só aceita PR vindo da `develop` (check **Branch de origem** no `Convenções`); o `nova-branch.sh` sai da `develop`; o Dependabot passa a abrir PRs para a `develop` (`target-branch`) | M | – | Pessoa Admin (proteção da `develop`) | 🟡 check **Branch de origem**, `nova-branch.sh` e regra no AGENTS.md na `main` (PR #116); `develop` criada; `target-branch` do Dependabot no PR #165, ainda sem merge; falta a proteção da `develop` (08/12/2026) |
| F7 | Cloudflare Tunnel: túnel nomeado, rotas `/api` e `/` no domínio (DNS já na Cloudflare) e credencial só no `.env` do servidor | P | – | Criar o túnel no painel da Cloudflare (você) | 🟡 #130: `preparar.sh cloudflared` instala o túnel com o token, rotas `economia` (app) e `ssh` (SSH com Cloudflare Access) documentadas; falta criar o túnel no painel e instalar (30/11/2026) |
| F8 | Espaço em disco do servidor: liberar até uns 40 GB livres e apagar imagens antigas a cada deploy | P | – | Liberar espaço na máquina (você) | 🟡 #130: o deploy apaga as imagens antigas (mantém a atual e a anterior); falta liberar espaço (12 GB livres em 30/11/2026) |
| F9 | Segredos e modelo do LLM da produção no ambiente `producao` do GitHub Actions, aplicados pelo deploy | P | F3 | – | 🔄 PR #151: secrets e variável cadastrados e deploy lendo os valores, testado com `kubectl` falso; falta o deploy no servidor (04/12/2026) |

### G. Monitoramento que dispara ação

| Código | Item | Esforço | Depende de | Precisa de | Feito |
|---|---|---|---|---|---|
| G1 | Monitor de deriva agendado: consulta a API do Langfuse (taxa de `encontrou`, fidelidade, erro, p95 por dia) contra a semana anterior e abre uma issue quando passa dos limites | M | – | Os limites (decisão) | ⬜ |
| G2 | O alerta do Langfuse dispara, além da issue, o B4 (reavaliação) no runner | P | B4 | – | ⬜ |
| G3 | Retorno da pessoa (👍/👎) no frontend → score `feedback` no Langfuse | M | – | Spec (é funcionalidade) | 🔄 branch `feat/180-feedback-e-llmops`: avaliação da pessoa com motivo e comentário, score `avaliacao_da_pessoa` no Langfuse e tabela no PostgreSQL (V3), nas telas do Miau-ricio, da verificação e da Mia; spec `180-feedback-e-llmops` (10/12/2026) |
| G4 | Curadoria: comando que transforma traces com fidelidade baixa ou 👎 em itens candidatos do dataset de regressão, para revisão humana | M | G3 | – | 🟡 branch `feat/180-feedback-e-llmops`: `receitas.cli curadoria` separa os pedidos de receita dos candidatos à regressão a partir das avaliações da pessoa; falta incluir os traces com fidelidade baixa (10/12/2026) |
| G5 | Saúde do Ollama: modelo carregado, latência e fila, no `/saude` e no painel | P | – | – | 🟡 branch `feat/180-feedback-e-llmops`: `GET /saude/dependencias` (Ollama com o modelo carregado, Qdrant, Redis com a fila e PostgreSQL); o `/saude` do deploy não mudou; falta o painel (G10) (10/12/2026) |
| G6 | Script que confere no Langfuse se os 2 alertas e o painel documentados existem | P | – | – | ⬜ |
| G7 | Rever o teto de gasto: com o Ollama, ele vale só para o juiz Gemini? | P | – | Decisão | ⬜ |
| G9 | Juiz do desenvolvimento separado da produção: uma regra do Langfuse por ambiente (`producao` com 20%, `local` com `LANGFUSE_AMOSTRA_JUIZ_LOCAL`), e o filtro `environment = producao` no alerta de fidelidade e nos painéis | P | – | Rodar `criar-avaliadores` e mudar o alerta no Langfuse (pessoa da equipe) | 🟡 branch `feat/180-feedback-e-llmops`: as duas regras no código, com testes; falta aplicar no Langfuse e filtrar o alerta (10/12/2026) |
| G10 | Logs da produção: JSON com o id da requisição e o `trace_id`, e Grafana + Loki no k3s com painéis e alertas ([grafana-loki.md](../../specs/180-feedback-e-llmops/grafana-loki.md)) | G | – | Aumento do armazenamento do servidor (decisão de 10/12/2026) | 🟡 branch `feat/180-feedback-e-llmops`: logs em JSON na API e no worker (`LOGS_EM_JSON`, ligado no k8s) e `X-Id-Da-Requisicao`; Grafana + Loki depois do aumento do disco (10/12/2026) |

### H. Governança e segurança

| Código | Item | Esforço | Depende de | Precisa de | Feito |
|---|---|---|---|---|---|
| H1 | Processo de exclusão de dados no Langfuse (LGPD, art. 18), com script e documentação | M | – | Spec | ⬜ |
| H2 | RN30 para nomes próprios e restrições de saúde antes do perfil (RN27) | M | – | Spec e revisão do modelo de domínio | ⬜ |
| H3 | Runbook de incidentes: Ollama fora, Qdrant fora, Langfuse fora, prompt ruim | P | – | – | ⬜ |
| H4 | Incluir o contexto `pesquisa_evidencias` no modelo de domínio | P | – | Proposta à equipe | ⬜ |
| H5 | Limite de requisições por pessoa e por IP (10 por minuto nas rotas com LLM, 60 nas demais), com contadores no Redis e 429 em Problem Details | P | – | – | 🔄 branch `feat/180-feedback-e-llmops`: middleware da API, com testes (10/12/2026) |
| H6 | Termo de consentimento com versão e revogação antes do primeiro uso, e a página "Como usamos seus dados" (LGPD, revisão proposta da RN25) | M | – | Revisão do texto por alguém com conhecimento de LGPD | 🟡 branch `feat/180-feedback-e-llmops`: API, migração V4, 403 sem o aceite e telas; falta a revisão do texto (10/12/2026) |

## 3. Ordem recomendada

1. **CI em vigor (A2 feito em 29/11/2026).** O A6 vem junto com o B3.
2. **C1 → C2 → C3**: fecham a #27 e dão versão e rollback ao índice.
3. **A variável `AVALIACAO_NO_SERVIDOR` e o check obrigatório** (a #115 entrou pelo PR #116): a aprovação por avaliação em vigor. A partir daqui o projeto está de fato no nível 2.
   - **Atenção:** com a configuração padrão (a de produção), a acurácia das receitas é de 52%, com 32 falsas recusas. Na matriz da #69, com o prompt `resposta_com_fontes@v2`, a resposta estruturada e a segunda tentativa, ela foi de 92,5%. Trocar o padrão é o E1/E4, e pede uma linha de base nova.
4. **E1, E2 e D1/D2**: a promoção controlada e o pipeline reproduzível.
5. **F8, F7, F6 → F2 → F3 → F4**: o CD no servidor da equipe. Mecanismo decidido em 30/11/2026 (runner `deploy` com trava, k3s); o código está na #130, falta preparar o servidor ([guia](../processo/servidor-producao.md)).
6. **G1, G2 e G5**, depois **G3, G4 e H**.

## 4. Inconsistências encontradas na análise (29/11/2026)

- **Corrigida:** a seção "Estado atual" do `CLAUDE.md` dizia que o backend não existia e citava a pasta `prompts/`. Agora descreve o que existe e o que falta, e traz os comandos do Poetry.
- **Corrigida:** a decisão de 03/11 sobre o LLM (API de um provedor) não batia com o código, que roda tudo pelo Ollama. A equipe decidiu em 29/11/2026 manter o LLM local pelo Ollama, também em produção ([decisoes.md](../decisoes.md)). O `AGENTS.md` e a [visão geral](../arquitetura/visao-geral.md) foram alinhados. Para o CI e o CD, isso quer dizer que a avaliação com LLM precisa de uma máquina com Ollama (runner self-hosted) e que o compose de produção precisa garantir o Ollama no servidor.
- **Sem correção necessária:** as decisões antigas de prompts em `prompts/<agente>/` já estavam marcadas como revistas em 15/11/2026.
- **Em aberto:** o contexto `pesquisa_evidencias` existe no código e nas specs 75 e 83, mas não está no [modelo de domínio](../arquitetura/modelo-de-dominio.md) nem na lista de contextos do `CLAUDE.md` (item H4).
- **Em aberto:** a #27, ligada ao épico #25, está aberta, com prazo de 06/11. A #26 foi fechada pelo PR #104 e a #105 pelo PR #106. A avaliação com aprovação está na #115. O teto de gasto com o LLM (G7) e a latência do Ollama na máquina de produção ficaram em "A definir" na visão geral.
