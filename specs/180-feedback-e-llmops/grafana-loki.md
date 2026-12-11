# Logs da produção com Grafana + Loki no k3s

Detalhe do item G10 da [spec de avaliação da pessoa e maturidade de LLMOps](spec.md), decidido pela equipe em 10/12/2026: os logs da produção ficam no próprio servidor, com o **Grafana Alloy** coletando, o **Loki** guardando e o **Grafana** mostrando os painéis e disparando os alertas.

> **Status:** decidido e registrado em [decisoes.md](../../docs/decisoes.md) em 10/12/2026. **A implementação na produção fica para depois do aumento do armazenamento do servidor.** Até lá, dá para adiantar o que não ocupa disco no servidor: os logs em JSON na aplicação (seções 4 e 5) e o perfil local do docker compose (seção 8).

O Langfuse continua sendo a observabilidade do LLM (traces, prompts, juiz). O Grafana cobre **o que o Langfuse não vê**: erros fora do LLM, status HTTP, jobs do worker, dependências fora do ar, limite de requisições e consentimento. Os dois se ligam pelo `trace_id`.

## 1. Como fica

```mermaid
flowchart LR
    subgraph economia["namespace economia (k3s)"]
        API[API<br/>log JSON no stdout]
        Worker[Worker RQ<br/>log JSON no stdout]
        Front[Frontend nginx<br/>log de acesso]
        Alloy[Grafana Alloy<br/>lê os logs pela API do Kubernetes]
        Loki[(Loki<br/>monolítico, sistema de arquivos,<br/>retenção de 7 dias)]
        Grafana[Grafana<br/>painéis e alertas provisionados]
    end
    API --> Alloy
    Worker --> Alloy
    Front --> Alloy
    Alloy -->|push| Loki
    Grafana -->|LogQL| Loki
    Grafana -->|alerta: webhook| GH[GitHub Actions<br/>abre issue com a label llmops]
    Grafana -.->|link do trace_id| LF[Langfuse Cloud]
    Equipe((Equipe)) -->|Cloudflare Tunnel<br/>+ Cloudflare Access| Grafana
```

## 2. Decisões de implementação

| Ponto | Escolha | Por quê |
| --- | --- | --- |
| Onde roda | No namespace `economia`, em `k8s/observabilidade/`, aplicado pelo `deploy.sh` | O usuário do deploy só tem permissão no namespace `economia` (`k8s/acesso-deploy.yaml`). Num namespace próprio, cada mudança precisaria de uma pessoa com acesso de admin ao cluster |
| Coleta | `loki.source.kubernetes` do Alloy, que lê os logs pela API do Kubernetes | Precisa só de um `Role` no namespace (`pods`, `pods/log`), sem `ClusterRole` nem `hostPath` em `/var/log/pods`. Para um nó e poucos pods, a carga na API é pequena |
| Coletor | Grafana Alloy | O Promtail foi descontinuado pela Grafana; o Alloy é o substituto |
| Modo do Loki | Monolítico (`-target=all`), um pod, índice TSDB e chunks no sistema de arquivos | Um servidor só; o modo distribuído não faz sentido aqui |
| Volume | `PersistentVolumeClaim` no `local-path` do k3s: 5 Gi para o Loki e 1 Gi para o Grafana | O servidor tem pouco disco livre (F8). **Conferir o espaço livre antes de aplicar** |
| Retenção | 7 dias, pelo compactor do Loki | Suficiente para investigar um incidente e cabe no disco |
| Instalação | Manifests próprios com kustomize, como o resto do `k8s/` | O repositório não usa Helm; os charts do Loki são grandes para um servidor só |
| Configuração do Grafana | Provisionamento por arquivos (fonte de dados, painéis e alertas em ConfigMaps gerados pelo kustomize) | Tudo versionado no repositório; nada feito à mão na interface |
| Acesso | Rota do Grafana no Cloudflare Tunnel, protegida pelo Cloudflare Access; login anônimo desligado | Mesmo padrão do SSH |
| Segredos | Senha do admin do Grafana nos secrets do ambiente `producao`, aplicada pelo deploy no Secret `economia-segredos` | Mesmo padrão dos outros segredos (#150) |
| Versões | Imagens fixadas numa versão estável, escolhida na implementação (Loki 3.x, Alloy 1.x, Grafana 11 ou 12) | Nada de `latest` |
| Recursos | Limites de memória: Loki 768 Mi, Grafana 256 Mi, Alloy 192 Mi (proposta, ajustar na primeira semana) | Não disputar memória com a API, o worker e o Ollama |

Estas escolhas e a decisão do Grafana + Loki precisam ser registradas em `docs/decisoes.md`, com a justificativa da equipe.

## 3. Arquivos

```
k8s/observabilidade/
  kustomization.yaml       namespace economia; gera os ConfigMaps a partir dos arquivos abaixo
  loki.yaml                StatefulSet + Service (porta 3100) + PVC
  loki-config.yaml         configuração do Loki (abaixo)
  alloy.yaml               Deployment + ServiceAccount + Role + RoleBinding
  alloy-config.alloy       configuração do Alloy (abaixo)
  grafana.yaml             Deployment + Service + PVC
  grafana/
    fontes.yaml            fonte de dados Loki, com o link do trace_id para o Langfuse
    paineis.yaml           provedor de painéis
    paineis/*.json         um JSON por painel (seção 6)
    alertas/*.yaml         regras de alerta e ponto de contato (seção 7)
```

O `deploy.sh` passa a aplicar `kubectl apply -k k8s/observabilidade` depois de `k8s/dados`. O frontend continua sendo o único NodePort; o Grafana ganha uma rota própria no túnel.

### Configuração do Loki (essencial)

```yaml
auth_enabled: false
server:
  http_listen_port: 3100
common:
  path_prefix: /loki
  replication_factor: 1
  ring:
    kvstore:
      store: inmemory
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
schema_config:
  configs:
    - from: "2026-12-01"
      store: tsdb
      object_store: filesystem
      schema: v13
      index:
        prefix: index_
        period: 24h
compactor:
  working_directory: /loki/compactor
  retention_enabled: true
  delete_request_store: filesystem
limits_config:
  retention_period: 168h
  ingestion_rate_mb: 4
  max_label_names_per_series: 10
```

### Configuração do Alloy (essencial)

```alloy
discovery.kubernetes "pods" {
  role = "pod"
  namespaces {
    names = ["economia"]
  }
}

discovery.relabel "pods" {
  targets = discovery.kubernetes.pods.targets
  rule {
    source_labels = ["__meta_kubernetes_pod_label_app"]
    target_label  = "app"
  }
  rule {
    source_labels = ["__meta_kubernetes_pod_container_name"]
    target_label  = "container"
  }
  rule {
    source_labels = ["__meta_kubernetes_namespace"]
    target_label  = "namespace"
  }
}

loki.source.kubernetes "pods" {
  targets    = discovery.relabel.pods.output
  forward_to = [loki.process.economia.receiver]
}

loki.process "economia" {
  // só o nível vira rótulo; rota, status e evento ficam no JSON e são lidos na consulta
  stage.json {
    expressions = { nivel = "nivel" }
  }
  stage.labels {
    values = { nivel = "" }
  }
  forward_to = [loki.write.local.receiver]
}

loki.write "local" {
  endpoint {
    url = "http://loki:3100/loki/api/v1/push"
  }
}
```

**Rótulos: poucos e de baixa cardinalidade.** Só `namespace`, `app`, `container` e `nivel`. Rota, status, evento, `trace_id` e ids **nunca** viram rótulo: ficam no JSON e são filtrados na consulta (`| json | rota="/api/v1/receitas/perguntas"`). Um rótulo por `trace_id` criaria um fluxo por requisição e derrubaria o Loki.

### Link do log para o Langfuse

Na fonte de dados do Loki, um campo derivado transforma o `trace_id` do log num link:

```yaml
jsonData:
  derivedFields:
    - name: trace_id
      matcherRegex: '"trace_id":"([0-9a-f]+)"'
      url: "https://us.cloud.langfuse.com/project/<id-do-projeto>/traces/${__value.raw}"
```

## 4. Formato dos logs da aplicação

Pré-requisito de tudo: hoje o código não tem configuração de logging, e os logs saem em texto do uvicorn e do RQ.

- **Um lugar:** `compartilhado/infraestrutura/logs.py`, chamado na subida da API e do worker. O log de acesso do uvicorn é desligado e substituído pelo middleware da API.
- **Uma linha JSON por evento**, no stdout.
- **Campos fixos:** `momento` (ISO 8601, UTC), `nivel`, `evento` (nome estável em `snake_case`, ex.: `requisicao_concluida`), `mensagem`, `modulo`, `ambiente`, `versao` (commit do deploy).
- **Campos de correlação, quando houver:** `id_da_requisicao`, `trace_id` (Langfuse), `id_do_documento`, `id_do_job`, `id_da_resposta`.
- **Campos numéricos sem unidade no nome do valor:** `duracao_ms`, `status`, `tamanho_da_fila`, para o `unwrap` do LogQL.
- **Níveis:** `INFO` para o fluxo normal, `WARNING` para algo degradado que se recuperou (fallback, Redis fora no limite de requisições), `ERROR` para falha que a pessoa percebe, `CRITICAL` para a aplicação sem conseguir funcionar.
- **RN30 nos logs:** nunca o texto da pergunta, do comentário, dos itens do recibo, nome, e-mail ou IP completo. O identificador anônimo entra só como hash curto (`pessoa_hash`), para contar pessoas distintas sem guardar o identificador. Os testes conferem que um log de exemplo não traz esses campos.
- **Exceções:** `ERROR` com o tipo e a mensagem da exceção e o stack trace num campo `excecao`, sem o conteúdo das variáveis.
- **Batimento:** a API e o worker registram `batimento` a cada 5 minutos, com o tamanho da fila (no worker). Sem tráfego, é o batimento que mostra que o processo está vivo.

Exemplo:

```json
{"momento":"2026-12-10T14:03:22.418Z","nivel":"INFO","evento":"requisicao_concluida","modulo":"economia.api","ambiente":"producao","versao":"a1b2c3d","id_da_requisicao":"5f0c…","trace_id":"9e1d…","metodo":"POST","rota":"/api/v1/receitas/perguntas","status":200,"duracao_ms":5873,"pessoa_hash":"3fa9c1"}
```

## 5. O que vale a pena logar

Esta é a lista dos eventos que a aplicação deve registrar para os painéis e os alertas funcionarem. A coluna "Para" diz onde cada um é usado (P = painel da seção 6, A = alerta da seção 7).

### API (todas as rotas)

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| `requisicao_concluida` | INFO; WARNING se 4xx; ERROR se 5xx | método, rota (o molde, não a URL com ids), status, `duracao_ms`, `pessoa_hash` | P1, A1, A2 |
| `erro_nao_tratado` | ERROR | rota, tipo da exceção, `excecao` | P1, A1 |
| `problema_devolvido` | WARNING | rota, status, título do Problem Details | P1 |
| `limite_de_requisicoes_atingido` | WARNING | rota, por quem (`pessoa` ou `ip`), limite | P5, A6 |
| `limite_sem_redis` | WARNING | rota | P4 |
| `consentimento_ausente` (403) | INFO | rota | P5 |
| `consentimento_aceito` / `consentimento_revogado` | INFO | versão do termo | P5 |
| `aplicacao_iniciada` | INFO | versão, ambiente, `OLLAMA_MODELO`, coleção, rótulos dos prompts (sem segredos) | P1 |
| `batimento` | INFO | – | A3 |

### Miau-ricio (perguntas)

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| `pergunta_respondida` | INFO | `trace_id`, `id_da_resposta`, `encontrou`, quantidade de trechos, `maior_score`, `segunda_tentativa`, `duracao_ms` total e por etapa (`embedding_ms`, `busca_ms`, `llm_ms`) | P2 |
| `pergunta_recusada` (RN11) | INFO | `maior_score`, limiar | P2 |
| `aviso_de_preco` (RN04) | INFO | – | P2 |
| `resposta_sem_citacao` | WARNING | se houve segunda tentativa | P2 |
| `saida_do_llm_invalida` | WARNING | etapa (ingredientes ou resposta), tipo do erro de JSON | P2, A7 |
| `consulta_taco` | INFO | encontrou o alimento | P2 |

### Verificação (Mia)

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| `verificacao_concluida` | INFO | classificação, aprovado, número de retornos, `duracao_ms` | P2 |
| `limite_de_retornos_atingido` | WARNING | último motivo da validação | P2 |
| `etapa_da_verificacao` | INFO | nó (research, analysis, validation, communication), `duracao_ms` | P2 |

### Conversa (chat da Mia)

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| `conversa_concluida` | INFO | agente acionado, número de eventos, `duracao_ms` | P2 |
| `conversa_interrompida` | WARNING | motivo (cliente desconectou, agente falhou) | P2, A1 |
| `memoria_indisponivel` | ERROR | – | P4 |

### Recibaldo (worker)

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| `job_iniciado` / `job_concluido` | INFO | `id_do_job`, `id_do_documento`, `duracao_ms`, tempo na fila | P3 |
| `job_falhou` | ERROR | `id_do_job`, etapa, tipo da exceção | P3, A4 |
| `ocr_concluido` | INFO | motor (docTR ou RapidOCR), rotação escolhida, confiança média, `duracao_ms` | P3 |
| `foto_ilegivel` | INFO | confiança média | P3 |
| `fallback_rapidocr` | INFO | motivo (CNPJ, total ou soma) | P3 |
| `fallback_llm` | WARNING | motivo; se a conta fechou depois | P3 |
| `itens_a_confirmar` | INFO | quantidade, motivos de revisão | P3 |
| `recibo_duplicado` | INFO | – | P3 |
| `categoria_do_recibo` | INFO | mercado, farmácia ou outro | P3 |

### Cifrão

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| `gasto_registrado` / `gasto_atualizado` / `gasto_duplicado` | INFO | categoria (sem o valor) | P3 |

### Avaliação da pessoa

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| `avaliacao_registrada` | INFO | agente, útil, motivo (sem o comentário) | P5 |

### Conta e serviços do Google (e-mail e login)

A conta depende de dois serviços do Google fora do servidor: o **SMTP do Gmail** (`smtp.gmail.com:587`, senha de app da conta da equipe), que manda o link de verificação, e as **chaves públicas do Google** (`https://www.googleapis.com/oauth2/v3/certs`), que conferem o ID token do login pelo Google. Se um dos dois parar, ninguém consegue criar conta nem entrar pelo Google, e a API continua de pé: só os logs mostram o problema.

A coluna "Hoje" diz o que já sai no log da branch `feat/180-feedback-e-llmops` e o que falta implementar.

| Evento | Nível | Campos | Para | Hoje |
| --- | --- | --- | --- | --- |
| `conta_criada` | INFO | `metodo` (`senha` ou `google`) | P6 | ✅ |
| `email_de_verificacao_enviado` | INFO | `duracao_ms` (tempo da conversa com o SMTP) | P6, A9 | ✅ |
| `email_de_verificacao_falhou` | ERROR | `tipo_do_erro` (ex.: `SMTPAuthenticationError`, `SMTPServerDisconnected`, `TimeoutError`), `codigo_smtp` (ex.: 535 para senha de app recusada), `duracao_ms` | P6, A9, A10 | ✅ (a falha vira 503 no cadastro) |
| `email_verificado` / `link_de_verificacao_invalido` | INFO | – | P6 | ✅ |
| `login` | INFO | `metodo` (`senha` ou `google`) | P6 | ✅ |
| `login_recusado` | INFO | `metodo` (`senha` ou `google`), `motivo`: `conta_inexistente`, `senha_errada`, `conta_sem_senha` (conta criada pelo Google tentando senha), `email_nao_verificado`, `google_mal_formado`, `google_algoritmo`, `google_chave_desconhecida`, `google_assinatura`, `google_emissor`, `google_publico`, `google_vencido`, `google_email_nao_verificado`, `google_nao_configurado`, `google_indisponivel`. A pessoa vê a mesma mensagem para `conta_inexistente` e `senha_errada`; só o log separa | P6, A11, A12 | ✅ |
| `cadastro_recusado` | INFO | `motivo`: `email_invalido`, `nome_invalido`, `senha_invalida`, `conta_ja_existe`, `email_indisponivel` | P6 | ✅ |
| `chaves_do_google_atualizadas` | INFO | quantidade de chaves, `duracao_ms` | P6 | ✅ |
| `chaves_do_google_indisponiveis` | ERROR | `tipo_do_erro`, `duracao_ms` | P6, A10 | ✅ (o login pelo Google responde 503) |
| `sessao_renovada` / `sessao_encerrada` | INFO | – | P6 | ✅ |

**O que nunca vai para esses logs:** o e-mail da pessoa, o nome, a senha, o ID token do Google, o `sub` do Google, o token de verificação e o link com ele. O evento `email_de_verificacao_local` (que escreve o link no log) só existe no ambiente `local` sem SMTP; na produção, sem SMTP, o cadastro responde 503. Para contar pessoas distintas, vale o `pessoa_hash` da seção 4.

### Dependências

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| `dependencia_indisponivel` | ERROR | dependência (`ollama`, `qdrant`, `redis`, `postgres`), operação, tipo do erro, `duracao_ms` | P4, A5 |
| `dependencia_lenta` | WARNING | dependência, operação, `duracao_ms` acima do limite | P4 |
| `prompt_da_copia_local` | WARNING | nome do prompt (o Langfuse não respondeu) | P4, A8 |
| `prompt_indisponivel` | ERROR | nome do prompt | P4, A8 |
| `registro_langfuse_falhou` | WARNING | – | P4 |
| `disco_cheio` | ERROR | operação (`documento.salvar`) | P4, A5 |
| `login_nao_configurado` | ERROR | – (falta o `JWT_SEGREDO` fora do ambiente local) | P6, A10 |

Já saem no log da branch `feat/180-feedback-e-llmops`: `dependencia_indisponivel` (no ponto da falha das rotas do Miau-ricio, da verificação e da Mia, com a `dependencia` classificada pela exceção, e em `/saude/dependencias`), `prompt_da_copia_local`, `prompt_indisponivel`, `registro_langfuse_falhou`, `disco_cheio` e `login_nao_configurado`. Cada um tem o caso dele no [runbook](../../docs/processo/runbook.md).

### Retreino do Miau-ricio (worker)

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| `retreino_pedido` | INFO | `disparado`, `motivo` (`disparado`, `ja_disparado`, `sem_alimentos`), `id_da_execucao` | P2 |
| `retreino_desligado` | INFO | – (sem `AIRFLOW_URL`) | P4 |
| `retreino_falhou` | ERROR | tipo da exceção (Airflow fora ou recusou) | P4, A5 |
| `retreino_nao_enfileirado` | WARNING | – (a API não pôs o job na fila) | P4 |

### Frontend (nginx)

| Evento | Nível | Campos | Para |
| --- | --- | --- | --- |
| Log de acesso do nginx em JSON | – | status, caminho, `duracao_ms` | P1 |

## 6. Painéis

Cada painel é um JSON em `k8s/observabilidade/grafana/paineis/`, com o filtro de período padrão de 24 horas.

| Painel | Gráficos principais | Consulta de exemplo |
| --- | --- | --- |
| **P1. Visão geral** | Requisições por minuto; taxa de 5xx; latência p50 e p95 por rota; erros por módulo; versão em produção; últimos erros com link para o Langfuse | `sum by (status) (count_over_time({app="api"} \| json \| evento="requisicao_concluida" [5m]))` |
| **P2. Agentes** | Perguntas por minuto; taxa de recusa; latência por etapa (embedding, busca, LLM); segunda tentativa; saída inválida do LLM; verificações e retornos; conversas interrompidas | `quantile_over_time(0.95, {app="api"} \| json \| evento="pergunta_respondida" \| unwrap llm_ms [10m])` |
| **P3. Recibos (worker)** | Jobs concluídos e falhos; duração e tempo na fila; uso do fallback (RapidOCR e LLM); fotos ilegíveis; itens a confirmar; recibos duplicados; gastos registrados | `sum(count_over_time({app="worker"} \| json \| evento="fallback_llm" [1h]))` |
| **P4. Dependências** | Erros e lentidão por dependência; prompt da cópia local; falhas de registro no Langfuse; memória da conversa indisponível | `sum by (dependencia) (count_over_time({namespace="economia"} \| json \| evento="dependencia_indisponivel" [5m]))` |
| **P6. Conta e Google** | Cadastros por método; e-mails de verificação enviados e falhos (com o `codigo_smtp`); taxa de confirmação (`email_verificado` sobre `conta_criada`); logins por método; recusas por `motivo`; atualização e falha das chaves do Google; renovações de sessão | `sum by (motivo) (count_over_time({app="api"} \| json \| evento="login_recusado" [1h]))` |
| **P5. Segurança e dados** | Respostas 429 por rota; 403 por falta de consentimento; aceites e revogações; avaliações da pessoa (👍 e 👎 por agente) | `sum by (rota) (count_over_time({app="api"} \| json \| evento="limite_de_requisicoes_atingido" [1h]))` |

## 7. Alertas

As regras ficam em `k8s/observabilidade/grafana/alertas/`, provisionadas. Todo alerta exige um volume mínimo, para uma única requisição com erro não virar alerta de madrugada.

| Alerta | Condição (proposta) | Severidade |
| --- | --- | --- |
| **A1. Erros 5xx na API** | Mais de 5% das requisições com 5xx em 10 min, com pelo menos 20 requisições | crítico |
| **A2. API lenta** | p95 de `duracao_ms` nas rotas dos agentes acima de 60 s em 15 min (o mesmo limite do alerta do Langfuse) | aviso |
| **A3. Processo parado** | Nenhum `batimento` da API ou do worker em 15 min | crítico |
| **A4. Worker falhando** | 3 ou mais `job_falhou` em 15 min | crítico |
| **A5. Dependência fora do ar** | 5 ou mais `dependencia_indisponivel` da mesma dependência em 5 min | crítico |
| **A6. Possível abuso** | Mais de 50 `limite_de_requisicoes_atingido` em 10 min | aviso |
| **A7. LLM devolvendo saída inválida** | Mais de 20% de `saida_do_llm_invalida` sobre as perguntas em 30 min, com pelo menos 10 perguntas | aviso |
| **A8. Langfuse fora** | `prompt_da_copia_local` ou `prompt_indisponivel` em 10 min | aviso |
| **A9. E-mail de verificação falhando** | 3 ou mais `email_de_verificacao_falhou` em 15 min, ou mais de 20% de falhas sobre os envios em 1 hora com pelo menos 5 envios | crítico |
| **A10. Credencial do Google recusada** | Qualquer `email_de_verificacao_falhou` com `codigo_smtp` 535 (senha de app revogada ou trocada), ou 2 ou mais `chaves_do_google_indisponiveis` em 15 min | crítico |
| **A11. Login pelo Google quebrado** | Mais de 50% de `login_recusado` com `metodo` `google` sobre as tentativas pelo Google em 1 hora, com pelo menos 5 tentativas (client ID trocado, origem não autorizada no Google Cloud ou app em modo Teste) | aviso |
| **A12. Tentativas de senha em sequência** | Mais de 20 `login_recusado` com `motivo` `senha_errada` ou `conta_inexistente` em 10 min (o limite de requisições já barra cada IP; o alerta mostra o ataque espalhado) | aviso |

Exemplo da A10 (senha de app recusada pelo Gmail) em LogQL:

```logql
sum(count_over_time({app="api"} | json | evento="email_de_verificacao_falhou" | codigo_smtp="535" [15m])) > 0
```

Exemplo da A1 em LogQL:

```logql
sum(count_over_time({app="api"} | json | evento="requisicao_concluida" | status >= 500 [10m]))
/
sum(count_over_time({app="api"} | json | evento="requisicao_concluida" [10m]))
```

**Para onde vão:** um ponto de contato webhook para a API de `repository_dispatch` do GitHub, com o tipo de evento `grafana-alerta`, tratado pelo mesmo workflow que abre a issue dos alertas do Langfuse (`alerta-langfuse.yml` passa a aceitar os dois tipos). O corpo do `repository_dispatch` tem formato próprio (`event_type` e `client_payload`); **conferir se a versão escolhida do Grafana permite montar esse corpo no webhook**. Se não permitir, o caminho é um relay mínimo no cluster que recebe o webhook do Grafana e chama o GitHub. O token do GitHub fica nos secrets do ambiente `producao`.

**Sem duplicar o Langfuse:** a latência e a qualidade do LLM continuam nos alertas do Langfuse. A A2 olha a requisição inteira, que inclui a busca e a fila.

## 8. Ambiente local

Para testar os painéis e os alertas antes da produção, o `docker-compose.yml` ganha um perfil `observabilidade` (`docker compose --profile observabilidade up`) com Loki, Alloy e Grafana. No local, o Alloy lê os logs dos contêineres pelo `loki.source.docker`. Os mesmos arquivos de painel e alerta servem aos dois ambientes.

## 9. Ordem de implementação

1. **Logs JSON na aplicação** (seção 4) e os eventos da seção 5, começando pela API, pelas dependências e pelo worker. Testes de unidade do formato e do mascaramento.
2. **Loki e Alloy** no perfil local; conferir a coleta e a retenção.
3. **Grafana** com a fonte de dados e o P1; depois P4, P3, P2 e P5.
4. **Alertas** A3, A1, A4 e A5 primeiro (os que mostram que algo caiu); depois os outros. Testar o caminho até a issue com um alerta forçado.
5. **Produção:** conferir o disco, aplicar `k8s/observabilidade`, criar a rota do Grafana no túnel com o Cloudflare Access, cadastrar a senha do admin e o token do GitHub nos secrets do ambiente `producao`.
6. **Documentar** em `docs/semana-3/observabilidade.md` (seção nova) e no runbook (H3): onde olhar primeiro em cada tipo de incidente.
7. **Ajustar** os limites dos alertas e os recursos depois de uma semana de dados reais.

## 10. Critérios de pronto

- [ ] Todo log da API e do worker sai em JSON, com os campos fixos e sem dado pessoal (teste automatizado).
- [ ] Os eventos da seção 5 marcados com P ou A estão implementados.
- [ ] Loki recebe os logs da produção e apaga os de mais de 7 dias.
- [ ] Os 6 painéis estão provisionados pelo repositório.
- [ ] Os eventos da conta e dos serviços do Google (seção 5) estão implementados, sem e-mail, token ou link nos logs, e o A10 abriu uma issue num teste com a senha de app errada.
- [ ] Os alertas A1, A3, A4 e A5 abriram uma issue num teste forçado.
- [ ] O Grafana só abre com o Cloudflare Access.
- [ ] O uso de disco e de memória da stack está medido e documentado.

## 11. Riscos

- **Disco:** o servidor tinha 12 GB livres em 30/11. Com 7 dias de retenção e pouco tráfego, os logs devem ocupar pouco, mas o Loki precisa de um limite de volume e de alerta de disco (as métricas de máquina ficam para depois, com Prometheus e node-exporter).
- **Cai junto com o servidor:** o Grafana não avisa se o próprio servidor cair. Esse caso continua coberto pelo deploy e pela ausência de traces no Langfuse.
- **Cardinalidade:** um rótulo errado (por exemplo `trace_id` como rótulo) cria milhares de fluxos e trava o Loki. A configuração do Alloy só promove `nivel`.
- **Logs com dado pessoal por engano:** um `logger.info(f"... {pergunta}")` esquecido vaza a pergunta. O teste de formato e a revisão do PR precisam pegar isso.
- **Serviços do Google fora do nosso controle:** a senha de app do Gmail deixa de valer se alguém trocar a senha da conta da equipe ou desligar a verificação em duas etapas, e o Gmail limita os envios por dia. O A10 avisa da senha recusada; se o volume de cadastros crescer, o envio passa para um serviço de e-mail transacional.
- **Mais três serviços para manter:** versões fixadas e atualizadas com cuidado. Conferir se o Dependabot do repositório cobre as imagens dos manifests do `k8s/`; se não cobrir, a atualização é manual, revisada no PR.
