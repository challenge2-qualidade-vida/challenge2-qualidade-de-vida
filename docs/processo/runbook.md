# Runbook de incidentes da produção

O que fazer quando algo da produção para. Cada caso tem o **sintoma** (o que a pessoa ou a equipe vê), o **evento** que aparece no log JSON da API ou do worker, **como confirmar** e **o que fazer**. Item H3 da [maturidade de LLMOps](../semana-3/maturidade-llmops.md) e [spec 180](../../specs/180-feedback-e-llmops/spec.md).

Os eventos são os mesmos do catálogo do [plano do Grafana + Loki](../../specs/180-feedback-e-llmops/grafana-loki.md) (seção 5). Enquanto o Grafana não está no ar (ele espera o aumento do disco, F8), eles são lidos com o `kubectl logs`. Depois, viram os painéis e os alertas de lá, sem mudar a aplicação.

## Ferramentas de todo caso

No servidor, com o `KUBECONFIG` da pessoa administradora ([guia do servidor](servidor-producao.md), seção 6):

```bash
# saúde de tudo de uma vez: Ollama, Qdrant, Redis, PostgreSQL, login e disco
curl -s http://127.0.0.1:30080/saude/dependencias | jq

# os eventos de um tipo na última meia hora (troque o evento e o deployment)
kubectl -n economia logs deploy/api --since=30m | jq -cR 'fromjson? | select(.evento == "dependencia_indisponivel")'

# quantos de cada evento de erro na última hora
kubectl -n economia logs deploy/api --since=1h | jq -rR 'fromjson? | select(.nivel == "ERROR") | .evento' | sort | uniq -c
```

`/saude/dependencias` responde 503 quando alguma dependência falha e diz qual no campo `dependencias.<nome>.detalhe`, sem endereços internos. Cada requisição tem o cabeçalho `X-Id-Da-Requisicao`, que aparece em todos os logs dela (`id_da_requisicao`): com ele, a reclamação de uma pessoa vira a linha exata do log.

## Resumo

| Incidente | Evento no log | Onde |
| --- | --- | --- |
| [Ollama fora](#ollama-fora) | `dependencia_indisponivel` com `dependencia: ollama` | API |
| [Qdrant fora ou coleção vazia](#qdrant-fora-ou-coleção-vazia) | `dependencia_indisponivel` com `dependencia: qdrant` | API |
| [Redis fora](#redis-fora) | `limite_sem_redis`, `resposta_nao_guardada`, `dependencia_indisponivel` com `dependencia: redis` | API |
| [PostgreSQL fora](#postgresql-fora) | `dependencia_indisponivel` com `dependencia: postgres` | API e worker |
| [Langfuse fora](#langfuse-fora) | `prompt_da_copia_local`, `prompt_indisponivel`, `registro_langfuse_falhou` | API e worker |
| [Prompt ruim em produção](#prompt-ruim-em-produção) | Alerta do juiz no Langfuse, 👎 (`avaliacao_registrada` com `util: false`) | Langfuse e API |
| [Índice ruim](#índice-ruim) | Queda da taxa de `encontrou` no Langfuse | Langfuse |
| [Disco cheio](#disco-cheio) | `disco_cheio`; `disco` falhando em `/saude/dependencias` | API |
| [Worker parado ou falhando](#worker-parado-ou-falhando) | `job_falhou`; documentos presos na fila | worker |
| [Login fora do ar](#login-fora-do-ar) | `login_nao_configurado`, `email_de_verificacao_falhou`, `chaves_do_google_indisponiveis` | API |
| [Retreino não dispara](#retreino-não-dispara) | `retreino_falhou`, `retreino_desligado` | worker |
| [Deploy falhou](#deploy-falhou) | Job vermelho no workflow **Deploy da produção** | GitHub Actions |

## Ollama fora

- **Sintoma:** o Miau-ricio, a verificação e a Mia respondem "indisponível agora" (503). Os recibos ficam parados na leitura quando o LLM entra (estruturação dos itens).
- **Evento:** `dependencia_indisponivel` com `dependencia: ollama` e a `operacao` (`miau-ricio.pergunta`, `verificacao.alegacao` ou `mia.conversa`).
- **Confirmar:** `/saude/dependencias` mostra `ollama` com `ok: false`. No servidor, `systemctl status ollama` e `ollama ps`. O detalhe `modelo ... não encontrado` quer dizer que o Ollama está de pé, mas sem o modelo da produção.
- **Fazer:**
  1. `sudo systemctl restart ollama` e conferir `curl -s localhost:11434/api/tags`.
  2. Sem o modelo: `ollama pull <OLLAMA_MODELO>` (o valor está em `gh variable list --env producao`).
  3. Sem memória de GPU (o log do Ollama mostra `out of memory`): `ollama ps` e `ollama stop <outro modelo>`. O Airflow e o Ollama dividem a máquina.

## Qdrant fora ou coleção vazia

- **Sintoma:** o Miau-ricio e a verificação respondem 503, ou o Miau-ricio passa a dizer "não encontrei" para tudo.
- **Evento:** `dependencia_indisponivel` com `dependencia: qdrant`. Com a coleção vazia não há erro: só a taxa de `encontrou` cai no Langfuse.
- **Confirmar:** `/saude/dependencias` mostra `qdrant` com `ok: false` ou `coleção da busca vazia`. `kubectl -n economia get pods -l app=qdrant` e `kubectl -n economia logs statefulset/qdrant --since=30m`.
- **Fazer:** pod parado: `kubectl -n economia rollout restart statefulset/qdrant`. Coleção vazia ou apagada: reindexar no servidor com `poetry run python -m economia.receitas.cli indexar` (e `verificacao.cli` para as evidências), com o `QDRANT_URL` da produção. Quando o índice com alias da #179 chegar, a volta é trocar o alias.

## Redis fora

- **Sintoma:** os recibos não são lidos (ficam em "encaminhado"), as conversas da Mia perdem a memória e as respostas não podem ser avaliadas. As perguntas continuam funcionando: o limite de requisições deixa passar sem o Redis.
- **Evento:** `limite_sem_redis` (a cada requisição), `resposta_nao_guardada`, `retreino_nao_enfileirado` e `dependencia_indisponivel` com `dependencia: redis`.
- **Confirmar:** `/saude/dependencias` mostra `redis` com `ok: false`. `kubectl -n economia get pods -l app=redis`.
- **Fazer:** `kubectl -n economia rollout restart statefulset/redis` e, depois, `kubectl -n economia rollout restart deployment/worker` para o worker reconectar. O Redis não guarda nada que não possa ser refeito: documentos em andamento precisam ser enviados de novo.

## PostgreSQL fora

- **Sintoma:** login, cadastro, consentimento, histórico, avaliações e o gasto do mês falham com 503 ou 500.
- **Evento:** `dependencia_indisponivel` com `dependencia: postgres`, e `requisicao_concluida` com status 5xx nessas rotas.
- **Confirmar:** `/saude/dependencias` mostra `postgres` com `ok: false`. `kubectl -n economia get pods -l app=postgres` e `kubectl -n economia logs statefulset/postgres --since=30m`.
- **Fazer:** `kubectl -n economia rollout restart statefulset/postgres`. Se o log mostrar disco cheio, ver [Disco cheio](#disco-cheio). Senha recusada depois de trocar o secret: a senha do banco não muda com o Secret ([guia do servidor](servidor-producao.md)).

## Langfuse fora

- **Sintoma:** em geral, nenhum para a pessoa: os prompts vêm da cópia local e as respostas seguem. Sem a cópia, o agente responde 503.
- **Evento:** `prompt_da_copia_local` (WARNING, com o nome do prompt), `prompt_indisponivel` (ERROR, sem cópia) e `registro_langfuse_falhou` (os traces e scores não chegaram).
- **Confirmar:** [status do Langfuse Cloud](https://status.langfuse.com) e as chaves no Secret (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`).
- **Fazer:** esperar o Langfuse voltar. Enquanto ele está fora, o juiz, a avaliação da pessoa no Langfuse e os alertas param. A avaliação da pessoa continua gravada no PostgreSQL. Chave trocada: atualizar o secret no ambiente `producao` do GitHub e rodar o **Deploy da produção**.

## Prompt ruim em produção

- **Sintoma:** respostas piores depois de mover o rótulo `production` de um prompt: o alerta de fidelidade do Langfuse abre uma issue, os 👎 aumentam.
- **Evento:** no Langfuse, a queda das notas do juiz (`fidelidade`, `relevancia`) e do score `avaliacao_da_pessoa`. No log, `avaliacao_registrada` com `util: false`.
- **Confirmar:** no Langfuse, compare as notas por versão do prompt (a versão vai em cada geração).
- **Fazer:** voltar o rótulo para a versão anterior, sem avaliação, de qualquer máquina com as chaves do Langfuse:

  ```bash
  poetry run python -m economia.receitas.cli promover-prompt miau-ricio/resposta_com_fontes --voltar
  ```

  A API lê o prompt de novo em até 5 minutos (cache do SDK). Depois, a correção entra por uma versão nova promovida com o `promover-prompt <nome> <versão>`, que avalia antes de mover o rótulo.

## Índice ruim

- **Sintoma:** depois de uma reindexação, o Miau-ricio recusa mais (RN11) ou cita trechos errados.
- **Evento:** queda da taxa de `encontrou` e de `fonte_citada` no Langfuse.
- **Confirmar:** rode a avaliação contra a coleção (`receitas.cli avaliar-respostas`) e compare com a linha de base de `data/avaliacao/aprovacao/`.
- **Fazer:** hoje, reindexar a versão anterior da base (o `git` e o DVC guardam as duas). Com o alias da #179, trocar o alias de volta para a coleção anterior com o `promover-colecao`.

## Disco cheio

- **Sintoma:** o envio de recibos responde 500; o deploy falha ao importar a imagem; o PostgreSQL ou o Qdrant param de gravar.
- **Evento:** `disco_cheio` (o documento não pôde ser salvo) e `disco` com `ok: false` em `/saude/dependencias` (menos de 1 GB livre).
- **Confirmar:** `df -h /` e `sudo k3s crictl images` no servidor.
- **Fazer:** `sudo k3s crictl rmi --prune`, `docker system prune` (se houver Docker), modelos do Ollama sem uso (`ollama list`, `ollama rm`). O deploy já apaga as imagens antigas da aplicação. Item F8 da maturidade.

## Worker parado ou falhando

- **Sintoma:** os recibos ficam em "encaminhado" ou "processando" e a tela avisa que a leitura está demorando.
- **Evento:** `job_falhou` (com a etapa e o tipo da exceção). Worker parado não gera evento: a fila cresce.
- **Confirmar:** `/saude/dependencias` mostra quantos documentos e pedidos de retreino esperam na fila (`redis.detalhe`). `kubectl -n economia get pods -l app=worker` e `kubectl -n economia logs deploy/worker --since=30m`.
- **Fazer:** `kubectl -n economia rollout restart deployment/worker`. `OOMKilled` no `kubectl describe pod`: o docTR passou do limite de memória; ver `k8s/app/worker.yaml`.

## Login fora do ar

- **Sintoma:** "O login não está configurado no servidor" (503), pessoas logadas aparecem como deslogadas, o cadastro não manda o e-mail ou o login pelo Google falha.
- **Evento:** `login_nao_configurado` (falta o `JWT_SEGREDO`), `email_de_verificacao_falhou` (com o `codigo_smtp`; 535 é senha de app recusada) e `chaves_do_google_indisponiveis`.
- **Confirmar:** `/saude/dependencias` mostra `login` com `ok: false` e diz o que falta.
- **Fazer:**
  1. Sem o `JWT_SEGREDO`: criar o secret no ambiente `producao` (`openssl rand -base64 48 | gh secret set JWT_SEGREDO --env producao`) e rodar o **Deploy da produção**. Trocar o segredo derruba as sessões abertas.
  2. SMTP com 535: gerar uma senha de app nova na conta do Gmail da equipe e atualizar `SMTP_SENHA` no ambiente `producao`.
  3. Google: conferir o `GOOGLE_CLIENT_ID` e as origens autorizadas no Google Cloud.

## Retreino não dispara

- **Sintoma:** 👎 em receitas não gera execuções da DAG `extracao_de_receitas` no Airflow.
- **Evento:** `retreino_falhou` (o Airflow recusou ou está fora), `retreino_desligado` (sem `AIRFLOW_URL`) e `retreino_pedido` com `disparado: false` (sem alimento reconhecido ou já disparado no dia).
- **Confirmar:** `kubectl -n economia logs deploy/worker --since=1h | jq -cR 'fromjson? | select(.evento | startswith("retreino"))'` e `kubectl -n economia get pods -l app=airflow`.
- **Fazer:** Airflow fora: ver [airflow.md](airflow.md) (na branch da #179). Senha trocada: atualizar `AIRFLOW_SENHA` no ambiente `producao` e rodar o deploy. Os jobs que falharam ficam no registro de falhas do RQ por 24 horas.

## Deploy falhou

- **Sintoma:** o workflow **Deploy da produção** fica vermelho depois do merge na `main`.
- **Evento:** o log do job no GitHub Actions. O `deploy.sh` já faz o `kubectl rollout undo` quando o rollout ou o `/saude` falham: a versão anterior continua no ar.
- **Confirmar:** `gh run view --log-failed` no job. As causas comuns são o modelo que não está no Ollama (o deploy para antes do build), a senha do banco diferente da em uso, o disco cheio na importação da imagem e uma migração quebrada.
- **Fazer:** corrigir a causa e rodar de novo pelo **workflow_dispatch**. Uma migração não é desfeita pelo rollback: ela precisa ser compatível com a versão anterior, e a correção vai por uma migração nova.
