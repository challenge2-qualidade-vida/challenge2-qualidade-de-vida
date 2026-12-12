# Airflow: retreino do Miau-ricio

O Airflow orquestra o retreino do Miau-ricio ([spec 179](../../specs/179-dag-extracao-receitas/spec.md), decisão de 10/12/2026 em [decisoes.md](../decisoes.md)). A captura no Langfuse (#178) encontra as lacunas da base e dispara a DAG `extracao_de_receitas`, que vai buscar, revisar, indexar, avaliar e promover receitas novas.

## A esteira

São três DAGs, em [dags/](../../dags/):

| DAG | Quando roda | O que faz |
| --- | --- | --- |
| `extracao_de_receitas` | Disparada (captura #178, 👎 da spec 180, a `base_de_receitas` ou à mão) | Modo `extrair`: `ler_pedido` → `escolher_modo` → `buscar_na_web` → `extrair_receitas` → `gravar_na_base` → `tem_receitas_novas` → `reindexar_receitas_novas` → `avaliar_receitas_novas`. Modo `indexar`: `ler_pedido` → `escolher_modo` → `reindexar` → `avaliar_e_promover` |
| `base_de_receitas` | De hora em hora | Se o hash da base do servidor mudou sem coleção para ela (por exemplo, uma receita apagada à mão), dispara a `extracao_de_receitas` com `{"modo": "indexar"}` |
| `canario_de_receitas` | Todo dia | Compara o canário com a produção no Langfuse (7 dias); pior além do limite, tira o alias do canário, volta as receitas da web à versão da produção e abre uma issue |

**As DAGs só orquestram.** Cada tarefa põe a etapa (`economia.worker.esteira_de_receitas.<etapa>`) na fila `retreino` do RQ e espera ([esteira_no_worker.py](../../dags/esteira_no_worker.py)). Quem executa é o Deployment `worker-retreino` ([k8s/app/worker-retreino.yaml](../../k8s/app/worker-retreino.yaml)), com a imagem da aplicação, o Qdrant da produção, o Ollama, o e5 e a pasta `/srv/economia/dados` do servidor em `/app/data`, com escrita (receitas da web, cache do DVC e manifestos). Ele é separado do worker dos recibos (decisão de 10/12/2026: isolamento). A lógica fica em `src/`, testada pelo pytest.

**Sem revisão humana, com DVC** (decisões de 11/12/2026): a etapa `gravar_na_base` grava um JSON por receita nova em `data/base-conhecimento/receitas-web/` (com a fonte e a licença declarada pela página, ou "não declarada") e registra a versão com `dvc add`, só no cache do servidor (`data/.dvc-cache`). Quem decide se as receitas ficam é a avaliação e o canário:

| Momento | O que acontece com os dados |
| --- | --- |
| `reindexar` | `dvc pull` do `data/raw` (ponteiro da `main`) e manifesto da coleção em `data/manifestos/<coleção>.json`: hash da base, md5 do DVC das receitas da web e do `data/raw`, ponteiro e lista das receitas |
| Avaliação aprovada | Coleção no canário e `dvc push` da versão para o DagsHub |
| Avaliação reprovada | A pasta volta à versão em uso (canário ou produção) com `dvc checkout`; nada vai ao DagsHub; issue com o relatório |
| Canário pior | Alias do canário removido e a pasta volta à versão da produção |
| `promover-colecao` (manual) | Alias da produção trocado e um PR para a `develop` só com o ponteiro `data/base-conhecimento/receitas-web.dvc` da coleção promovida |

O Git só guarda os ponteiros das versões que chegaram à produção. No servidor, a versão mais nova é a da esteira: o deploy só copia o ponteiro das receitas da web da `main` quando o servidor ainda não tem um.

**Canário e produção** são aliases do Qdrant: `base_conhecimento_e5_canario` e `base_conhecimento_e5_producao`. A API manda 10% das pessoas (`FRACAO_CANARIO`) para o canário, quando ele existe, e marca o trace com `variante:canario`. Promover à produção é sempre manual, depois de o canário ter perguntas suficientes; o comando também abre o PR do ponteiro do DVC:

```bash
kubectl -n economia exec deploy/worker-retreino -- python -m economia.receitas.cli promover-colecao base_conhecimento_e5_<hash>
```

Antes da primeira promoção não há alias da produção, e a API lê a coleção de sempre (`base_conhecimento_e5`).

## Antes da primeira execução

1. **Pasta de dados:** `sudo scripts/servidor/preparar.sh dados` cria `/srv/economia/dados`. Não há cópia à mão: o deploy da `main` leva a `avaliacao/` e os ponteiros do DVC ([sincronizar-dados.sh](../../scripts/servidor/sincronizar-dados.sh)), e o worker traz o `data/raw` com `dvc pull` no primeiro `reindexar`.
2. **Segredos do worker:** um token fino do GitHub (conteúdo, issues e pull requests de leitura e escrita neste repositório) para as issues e o PR do ponteiro, e o remoto do DVC no DagsHub (o endereço do `.dvc/config`, o usuário e um token do DagsHub). Passe uma vez a `GITHUB_TOKEN_RETREINO=... DVC_REMOTO_URL=... DVC_USUARIO=... DVC_TOKEN=... scripts/servidor/airflow.sh`, que cria o Secret `retreino-segredos`.
3. **Deploy da aplicação** com o `worker-retreino` (vem no `k8s/app`).

## Conceitos, aplicados a este projeto

| Conceito | O que é | Aqui |
|---|---|---|
| **DAG** | Grafo de tarefas sem ciclos, escrito em Python | [dags/extracao_de_receitas.py](../../dags/extracao_de_receitas.py) |
| **Tarefa** (*task*) | Uma etapa do grafo. Pode ser repetida quando falha (`retries`) | `ler_pedido`, `buscar_na_web`, `reindexar` |
| **Execução** (*DAG run*) | Uma rodada da DAG, que pode receber parâmetros no `conf` | O pedido de extração enviado pela #178 |
| **XCom** | Um valor pequeno que uma tarefa devolve e outra recebe | O pedido validado; o número de lacunas |
| **scheduler** | Decide o que roda e quando. Com o LocalExecutor, também roda as tarefas, como processos filhos | Contêiner `scheduler` |
| **dag-processor** | Lê os arquivos `.py` da pasta de DAGs e guarda os grafos no banco | Contêiner `dag-processor` |
| **api-server** | A interface web, a API REST e a Execution API, por onde as tarefas leem e gravam o próprio estado | Contêiner `api-server`, porta 8080 |
| **Banco de metadados** | O estado de cada DAG, execução, tarefa e XCom | Banco `airflow` no PostgreSQL que já existe |

Detalhes da DAG que valem para as próximas etapas:

- `schedule=None`: a DAG não tem agenda e só roda quando alguém a dispara.
- `is_paused_upon_creation=False`: a DAG nasce ativa. Uma DAG pausada aceita o disparo, mas a execução fica em `queued` para sempre.
- `max_active_runs=1`: uma execução por vez, porque duas reindexações disputariam o Ollama.
- Com o TaskFlow (`@task`), passar o retorno de uma tarefa para outra cria a dependência e o XCom ao mesmo tempo: `extrair_receitas(buscar_na_web(pedido))`.
- A lógica das etapas fica no `src/`, testada pelo pytest. A DAG só chama a CLI do projeto.

## Como roda no k3s

Tudo fica em [k8s/airflow/](../../k8s/airflow/), no namespace `economia`:

- **Job `airflow-banco`:** cria o usuário e o banco `airflow` no PostgreSQL. O usuário `airflow` não enxerga o banco `economia`.
- **Deployment `airflow`:** um pod com o init container `migrar-banco` (`airflow db migrate`) e os três componentes. Eles dividem o pod para que as tarefas achem a Execution API em `localhost:8080` e a interface leia os logs das tarefas numa pasta compartilhada. A estratégia é `Recreate`, porque dois schedulers com o LocalExecutor no mesmo banco disputariam as tarefas.
- **Service `airflow`:** porta 8080, só dentro do cluster. Não passa pelo Cloudflare Tunnel.
- **Imagem `economia-airflow`:** a oficial `apache/airflow:3.4.0-python3.12` com a pasta `dags/` ([Dockerfile](../../k8s/imagens/airflow.Dockerfile)). Ela é montada no servidor e importada no containerd do k3s, como as outras imagens.
- **Secrets**, criados pelo script uma vez só, com valores aleatórios: `airflow-segredos` (senha do banco e chaves do JWT e da API) e `airflow-senhas` (senha do usuário `admin` da interface).

Os logs das tarefas ficam num `emptyDir` e somem quando o pod é recriado. O histórico das execuções fica no banco. O triggerer não roda, porque nenhuma tarefa usa operadores *deferrable*.

## Subir ou atualizar

No servidor, depois do deploy da aplicação, que deixa o PostgreSQL no ar:

```bash
scripts/servidor/airflow.sh
```

O [script](../../scripts/servidor/airflow.sh) cria os Secrets (se não existem), monta e importa a imagem (a oficial, com as DAGs e o `rq` do projeto), roda o Job do banco, aplica o Airflow, espera o rollout e apaga as imagens antigas do Airflow. Ele ainda não faz parte do deploy automático da `main`.

## Abrir a interface

```bash
# no servidor
kubectl -n economia port-forward svc/airflow 8080:8080
# pelo túnel de SSH
ssh -L 8080:localhost:8080 <usuario>@ssh.pedrolucasdourado.stream
```

Abra http://localhost:8080 e entre com o usuário `admin`. Para ver a senha:

```bash
kubectl -n economia get secret airflow-senhas -o jsonpath='{.data.senhas\.json}' | base64 -d
```

## Disparar a DAG

**Pela interface:** em `extracao_de_receitas`, use **Trigger** com um JSON:

```json
{"modo": "extrair", "lacunas": [{"alimentos": ["abobrinha", "grão-de-bico"], "perguntas": 4}]}
```

**Pela API**, como a captura da #178 vai fazer. É preciso pedir um token e depois disparar:

```bash
TOKEN=$(curl -s -X POST http://airflow:8080/auth/token -H 'Content-Type: application/json' \
  -d '{"username": "admin", "password": "<senha>"}' | jq -r .access_token)
curl -s -X POST http://airflow:8080/api/v2/dags/extracao_de_receitas/dagRuns \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"dag_run_id": "lacunas-<hash>", "logical_date": null, "conf": {"modo": "extrair", "lacunas": [...]}}'
```

O `logical_date` é obrigatório no corpo, nem que seja `null`. Um `dag_run_id` repetido responde **409**, e é assim que a captura evita disparar duas vezes o mesmo pedido.

## Testar no seu computador

O Airflow não é dependência do projeto. Para testar a DAG, use um ambiente virtual separado, com as constraints da versão:

```bash
python3 -m venv /tmp/airflow-venv
/tmp/airflow-venv/bin/pip install "apache-airflow==3.4.0" pytest \
  --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt
export AIRFLOW_HOME=/tmp/airflow-home AIRFLOW__CORE__LOAD_EXAMPLES=False AIRFLOW__CORE__DAGS_FOLDER=$PWD/dags
/tmp/airflow-venv/bin/airflow db migrate

# uma execução completa, sem scheduler, com o log no terminal
/tmp/airflow-venv/bin/airflow dags test extracao_de_receitas -c '{"modo": "extrair"}'   # falha no ler_pedido, sem worker

# os testes da pasta tests/dags (no ambiente do projeto, eles são pulados)
/tmp/airflow-venv/bin/python -m pytest tests/dags --noconftest -o addopts=""

# o Airflow inteiro, com a interface em http://localhost:8080 (a senha do admin aparece no terminal)
PATH=/tmp/airflow-venv/bin:$PATH airflow standalone
```

Troque `constraints-3.12` pela versão do seu Python.
