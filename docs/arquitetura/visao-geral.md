# Visão geral da arquitetura do EconoMIA

> **Status:** proposta inicial, decidida pela equipe em 03/11/2026 (épico #30), com o que já roda na semana 2 descrito na seção 2.1. As justificativas de cada escolha ficam em [decisoes.md](../decisoes.md).
> Os contextos, termos e regras de negócio estão no [modelo de domínio](modelo-de-dominio.md).

## 1. Estilo: monolito modular

Um repositório e um backend em Python. Cada contexto delimitado é um módulo com as camadas `dominio`, `aplicacao` e `infraestrutura`. Os agentes são módulos do mesmo backend e se chamam dentro do mesmo processo, sem rede entre eles.

Do mesmo código saem dois processos:

| Processo | O que faz |
| --- | --- |
| **API** (FastAPI) | Atende o frontend: conversa, cadastro, lista de compras, notas fiscais |
| **Worker** (RQ) | Roda tarefas demoradas ou agendadas: busca de receitas sob demanda (RN26, a definir), extração bimestral dos preços de salvaguarda (RN19), leitura de notas fiscais e encartes |

Um contexto pode virar um serviço separado no futuro sem mudar o domínio, porque os contextos só se falam pelas interfaces descritas na seção 4.

## 2. Componentes

```mermaid
flowchart LR
    Pessoa((Pessoa)) --> Frontend[Frontend<br/>React + Vite]
    Frontend -->|HTTP| API[API<br/>FastAPI]
    API --> Orq[Orquestrador<br/>LangGraph]
    Orq --> Agentes[Agentes<br/>módulos dos contextos]
    API -->|enfileira| Redis[(Redis<br/>fila)]
    Redis --> Worker[Worker<br/>RQ]
    Agentes --> PG[(PostgreSQL)]
    Worker --> PG
    Agentes --> Qdrant[(Qdrant<br/>embeddings)]
    Worker --> Qdrant
    Agentes --> LLM[Ollama<br/>LLM local]
    Worker --> LLM
    Agentes -.->|registro das chamadas| Langfuse[Langfuse]
    Worker -.-> Langfuse
    Worker --> Fontes[Fontes externas<br/>Ceasa-DF, Sefaz-DF]
```

| Componente | Escolha | Papel |
| --- | --- | --- |
| Frontend | React + Vite, na pasta `frontend/` do mesmo repositório | Web responsiva que consome a API |
| API | FastAPI | Rotas HTTP, autenticação, enfileiramento de tarefas |
| Orquestração dos agentes | LangGraph | Grafo do orquestrador: interpreta o pedido, aciona os agentes e passa a resposta pela Mia |
| Fila e worker | Redis + RQ | Tarefas assíncronas e agendamento da extração bimestral |
| Banco relacional | PostgreSQL, acessado com SQLAlchemy Core (sem ORM) e migrações em SQL com Flyway | Contas, perfil, listas, notas, preços, catálogo de alimentos, receitas estruturadas |
| Banco vetorial | Qdrant | Embeddings das receitas e da base de conhecimento do RAG, com payload para filtrar na busca por tipo, alimentos, ingredientes restritos e tema. O payload é sincronizado com o catálogo de alimentos do PostgreSQL |
| LLM | Ollama, rodando no servidor da equipe, atrás de um adaptador (decisão de 29/11/2026) | Interpretação, redação das respostas e leitura de imagens. Na versão 1 do RAG, o adaptador usa o `qwen2.5:7b`. O modelo de produção sai da comparação da #69 |
| LLMOps | Langfuse Cloud (plano gratuito, região US), fora do servidor | Registro de prompts, respostas, custo, latência e avaliações. Acesso das 2 pessoas de DevOps. Os registros não levam dados pessoais nem sensíveis (RN30) |
| Login | E-mail e senha no próprio backend | Senha com hash e token JWT |
| Implantação | Servidor da equipe (um computador local) com Docker Compose, publicado pelo Cloudflare Tunnel (decisão de 29/11/2026) | Sobe API, worker, Redis, PostgreSQL, Qdrant, o frontend e o `cloudflared`. O Ollama roda direto na máquina, com a GPU. O Langfuse fica fora do servidor |

### 2.1 O que já roda: RAG do Miau-ricio (semana 2)

Da arquitetura acima, a semana 2 entregou o caminho da pergunta ao Miau-ricio: a tela de perguntas, a rota da API, o caso de uso `ResponderPergunta`, o Qdrant e o LLM local. Ainda não há orquestrador, fila, PostgreSQL nem Langfuse; a API chama o caso de uso do contexto `receitas` diretamente.

```mermaid
flowchart LR
    Pessoa((Pessoa)) --> Tela["Tela de perguntas<br/>React + Vite<br/>frontend/"]
    Tela -->|"POST /api/v1/receitas/perguntas"| API["API<br/>FastAPI<br/>economia.api.app"]
    CLI["Linha de comando<br/>e notebook"] --> Caso
    API --> Caso["ResponderPergunta<br/>receitas/aplicacao<br/>(1. RN04: pergunta de preço?)"]
    Caso -->|"2. vetor da pergunta"| E5["multilingual-e5-base<br/>sentence-transformers"]
    Caso -->|"3. top-5 + busca por ingrediente"| Qdrant[("Qdrant<br/>base_conhecimento_e5<br/>6.151 trechos")]
    Caso -->|"4. ingredientes da pergunta (JSON)<br/>5. resposta com trechos_usados (JSON)"| Ollama["Ollama<br/>qwen2.5:7b"]
    Caso -->|"6. fontes, ingredientes que faltam<br/>(código, RN01 e RN10)"| API
    Indexacao["Pipeline de ingestão<br/>cli indexar"] --> Qdrant
    Fontes[["20 documentos-fonte<br/>data/raw/"]] --> Indexacao
    Prompts[["prompt management<br/>do Langfuse"]] --> Caso
```

| Peça | Onde está | Papel |
| --- | --- | --- |
| Tela de perguntas | `frontend/` (React, Vite, TypeScript) | Envia a pergunta e mostra a resposta, as fontes citadas, os ingredientes que faltam e os trechos recuperados com o score |
| API | `src/economia/api/app.py` (FastAPI) | `POST /api/v1/receitas/perguntas` e `GET /saude`; documentação em `/docs` |
| Caso de uso | `src/economia/receitas/aplicacao/responder_pergunta.py` | RN04, busca, limiar (RN11), busca por ingrediente, desempate (RN13), LLM e montagem das fontes (RN10) |
| Embeddings | `receitas/infraestrutura/embeddings_e5.py` | `intfloat/multilingual-e5-base`, 768 dimensões, na CPU ou na GPU |
| Banco vetorial | Qdrant 1.20 (`docker-compose.yml`) | Uma coleção por modelo de embeddings, distância cosseno, payload com a fonte |
| LLM | Ollama com `qwen2.5:7b` (`compartilhado/infraestrutura/llm_ollama.py`) | Extrai os ingredientes da pergunta e redige a resposta, nos dois casos com saída JSON |
| Ingestão | `cli indexar` | Carrega, faz a curadoria, divide em trechos, gera os embeddings e grava. Ver [pipeline de ingestão](../semana-2/pipeline-ingestao.md) |
| Avaliação | `cli comparar`, `avaliar-respostas`, `comparar-execucoes` | Mede a busca e as respostas com 67 perguntas. Ver [avaliação do RAG](../semana-2/avaliacao-rag.md) |

O LLM nunca é fonte: as fontes e os ingredientes que faltam são montados pelo código a partir dos trechos citados.

## 3. Onde o LLM entra

O LLM só interpreta texto e imagens e redige respostas. Cálculos, comparações, filtros e a decisão de qual receita serve são funções determinísticas (RN01).

- O LLM roda localmente pelo **Ollama**, atrás de um **adaptador** na camada de infraestrutura. Trocar de modelo (ou, no futuro, de Ollama para um provedor) não muda o domínio.
- Os **prompts** ficam no prompt management do Langfuse, fora do código Python e do repositório, lidos pelo rótulo `production` (decisão de 15/11/2026).
- Toda chamada ao LLM é registrada no Langfuse Cloud, com o modelo, a versão do prompt, os tokens, o custo e a latência. Como o Langfuse Cloud guarda os dados fora do Brasil, os registros não levam dados pessoais nem sensíveis: nome, e-mail, restrições de saúde e dados das notas são retirados ou mascarados antes do envio (RN30).
- O LangGraph fica em `conversa/infraestrutura`. Cada agente expõe seus casos de uso como ferramentas para o grafo, e o domínio dos agentes não importa o LangGraph.

## 4. Como os contextos se falam

- Cada contexto expõe **serviços na camada de aplicação**. Outro contexto chama esses serviços para consultas e comandos (ex.: o Miau-ricio adiciona os ingredientes que faltam à lista, RN29).
- Reações entre contextos usam **eventos de domínio** do modelo (ex.: `ExtracaoRevisada`, `BuscaDeReceitasConcluida`). Eventos que precisam de tarefa demorada vão para a fila do worker.
- Um contexto **nunca importa o domínio** de outro. O que é comum a vários contextos (`Alimento`, `Dinheiro`, `Quantidade`, os eventos) fica no módulo `compartilhado`.

## 5. Organização do código

```
src/economia/
  compartilhado/        Alimento, Dinheiro, Quantidade, eventos, adaptador do LLM, configuração (pydantic-settings)
  planejamento/
    AGENTS.md           instruções do contexto para pessoas e agentes de IA
    dominio/            entidades, objetos de valor, regras (sem dependência externa)
    aplicacao/          casos de uso e serviços expostos aos outros contextos
    infraestrutura/     banco, LLM, APIs externas
  precos/
  receitas/
  leitura_documentos/
  verificacao/
  conversa/             orquestrador (grafo do LangGraph em infraestrutura/)
  api/                  rotas FastAPI
  worker/               tarefas do RQ e agendamentos
migracoes/              migrações SQL do Flyway (V1__descricao.sql)
frontend/               React + Vite com TypeScript
tests/
  <contexto>/           testes de unidade
  bdd/                  passos dos cenários (pytest-bdd)
specs/                  specs e cenários (.feature)
docker-compose.yml
```

A camada `dominio` não importa nada de `infraestrutura`, de frameworks nem de LLM.

Convenções para a equipe e para os agentes de IA:

- **`AGENTS.md` em cada contexto:** termos, regras de negócio e limites de importação daquele contexto, lidos por quem for mexer nele.
- **import-linter no CI:** barra o PR quando o `dominio` importa infraestrutura, framework ou LLM, ou quando um contexto importa o domínio de outro.
- **Configuração** lida das variáveis de ambiente num único lugar, com pydantic-settings.
- **Prompts** no prompt management do Langfuse, um prompt por nome (`<agente>/<nome>`), com o histórico de versões e o rótulo `production` no que está em uso. Cada geração fica ligada à versão que a produziu. Revisto em 15/11/2026: antes, os prompts ficavam em `prompts/<agente>/`.
- **Cliente da API** no frontend gerado a partir do OpenAPI, em TypeScript.

## 6. Infraestrutura e operação

Decisões de 29/11/2026: a produção roda num computador da equipe, e não mais numa VM do Azure, e é publicada no domínio da equipe pelo Cloudflare Tunnel, sem Caddy. As justificativas estão em [decisoes.md](../decisoes.md).

### Ambientes

| Ambiente | Onde roda | Para quê |
| --- | --- | --- |
| Local | Máquina de cada pessoa, com `docker compose` | Desenvolvimento e testes |
| Produção | Servidor da equipe (um computador local), com `docker compose` | Uso real e demo, pelo celular ou pelo computador |

Não há ambiente de homologação nem um ambiente de desenvolvimento no servidor, por causa do espaço em disco. O que entra na `main` vai para a produção.

| Recurso do servidor | Capacidade (29/11/2026) | Observação |
| --- | --- | --- |
| CPU | 16 threads | API, worker, PostgreSQL, Qdrant e os embeddings e5 (na CPU) |
| Memória | 60 GB | Folga para a produção e o Ollama |
| GPU | Radeon RX 9060 XT, 16 GB de VRAM | Um modelo do Ollama carregado por vez |
| Disco | 106 GB, com 22 GB livres | **Gargalo.** Os modelos do Ollama ocupam 19 GB. Imagens antigas precisam ser apagadas a cada deploy |

### Arquitetura da produção

```mermaid
flowchart LR
    Pessoa((Pessoa<br/>celular ou computador)) -->|HTTPS| CF[Cloudflare<br/>DNS do domínio + HTTPS]
    CF <-->|túnel de saída,<br/>sem porta aberta| Tunel

    subgraph Servidor["Servidor da equipe (computador local)"]
        subgraph Compose["docker compose (produção)"]
            Tunel[cloudflared]
            Front[Frontend<br/>build do Vite]
            API[API<br/>FastAPI]
            Worker[Worker<br/>RQ]
            Redis[(Redis)]
            PG[(PostgreSQL)]
            Qdrant[(Qdrant)]
        end
        Ollama[Ollama<br/>GPU RX 9060 XT]
    end

    Tunel -->|/| Front
    Tunel -->|/api| API
    API --> Redis --> Worker
    API --> PG
    API --> Qdrant
    Worker --> PG
    Worker --> Qdrant
    API -->|host.docker.internal| Ollama
    Worker --> Ollama
    API -.->|registros mascarados, RN30| Langfuse[(Langfuse Cloud)]
    Worker -.-> Langfuse
```

### Rede e HTTPS

- O DNS do domínio da equipe está na **Cloudflare**. O **Cloudflare Tunnel** (`cloudflared`, num contêiner do compose) abre uma conexão de saída do servidor até a Cloudflare, que entrega o HTTPS e repassa as requisições pelo túnel. Não é preciso Caddy, IP fixo nem porta aberta no roteador.
- O `cloudflared` manda `/api` para a API e o resto para o frontend. PostgreSQL, Qdrant e Redis só são acessíveis pela rede interna do Docker.
- A credencial do túnel fica só no `.env` do servidor, fora do repositório.
- A Cloudflare encerra a requisição que fica mais de 100 segundos sem resposta (erro 524). As rotas que chamam o LLM precisam responder antes disso, ou começar a mandar o texto pelo SSE. A conferência de tempo da spec 82 (I7) passa a valer para esse limite, e não mais para o proxy da VM.
- O servidor precisa ficar ligado, sem suspender e na rede durante o uso e a demo. Ele é um ponto único de falha (ver [Backup](#backup)).

### Branches e entrega contínua

As pessoas abrem os PRs para a `develop`. A `main` só recebe PR vindo da `develop`, e cada merge na `main` vai para a produção (decisão de 29/11/2026, ainda a implementar: até a `develop` existir, os PRs vão para a `main`).

```mermaid
flowchart LR
    Branch["tipo/N-descricao"] -->|PR| Develop[develop]
    Develop -->|"PR (só da develop)"| Main[main]
    Main -->|merge| Deploy["Deploy no servidor<br/>(mecanismo a definir)"]
    Deploy --> Build[Build da imagem<br/>no próprio servidor]
    Build --> Mig[Migrações do Flyway]
    Mig --> Up[docker compose up]
    Up --> Saude[Confere /saude e<br/>uma pergunta de teste]
    Saude -->|falhou| Volta[Volta para o<br/>commit anterior]

    CI["CI em todo PR: convenções, lint, contratos de importação,<br/>testes com cobertura, frontend, imagem e Trivy"] -.-> Develop
    CI -.-> Main
```

- O CI (workflows `Convenções` e `CI`) roda nos runners do GitHub em todo PR, para a `develop` e para a `main`.
- O deploy só começa com um merge na `main`. Como o repositório é **público**, nada que roda no servidor pode ser disparado por um PR: um PR de fork executaria código de terceiros na máquina.
- API e worker usam a mesma imagem, com comandos diferentes. O frontend é gerado no build.
- As migrações usam o **Flyway**: arquivos SQL numerados em `migracoes/` (`V1__descricao.sql`), aplicados pelo contêiner oficial do Flyway antes de a API subir, tanto no deploy quanto no `docker compose` local.

### Segredos

- Chave secreta do HMAC (RN15), senha do banco, segredo do JWT, chaves do Langfuse e a credencial do túnel ficam no `.env` do servidor, com permissão só para o usuário do serviço. As chaves que o CI usa (Langfuse) ficam nos **GitHub Secrets**.
- O `.env` nunca entra no repositório. Localmente, cada pessoa usa o `.env.example` com valores fictícios.

### Proteções da API

| Proteção | Como funciona |
| --- | --- |
| Limite de requisições | 10 mensagens por minuto por pessoa nas rotas que chamam o LLM e 60 requisições por minuto nas demais, também por IP |
| Limite de gasto com LLM | A rever: com o LLM no Ollama (decisão de 29/11/2026), não há cobrança por chamada. A decisão original era um teto diário de US$ 1 com o provedor, ajustável por variável de ambiente, e um limite de gasto no painel do provedor (OWASP API4:2023). Hoje o único gasto por chamada é o juiz Gemini do Langfuse, limitado à amostra de 20% |
| CORS restrito | A API só aceita chamadas do domínio do frontend |
| JWT curto com renovação | Token de acesso de 15 minutos e token de renovação de 7 dias. Senhas com hash Argon2id |

### Monitoramento

- **Logs** em JSON, com um identificador por requisição, lidos pelo Docker. Os logs seguem a RN30: sem dados pessoais nem sensíveis.
- **Rotas de saúde** (`/saude`) na API e no worker, usadas pelo `docker compose` e pelo deploy.
- **Uptime Kuma** roda **fora do servidor** (serviço externo ou outra máquina), consulta as rotas de saúde pelo domínio e avisa a equipe quando algo cai, inclusive o próprio servidor ou o túnel.
- As chamadas ao LLM são acompanhadas no Langfuse Cloud (seção 3).

### Backup

- Todo dia, um `pg_dump` do PostgreSQL e um snapshot do Qdrant saem do servidor, com retenção de 7 dias. O destino era o **Azure Blob Storage**; sem a VM, ele está a rever (seção 7).
- A restauração é testada pelo menos uma vez antes da demo.

## 7. A definir

- **Modelo do LLM para a produção**, escolhido pela comparação da #69, e se o servidor que roda o Ollama aguenta a latência esperada (o alerta de p95 está em 60 s). Inclui um modelo de visão no Ollama para a leitura de notas e encartes (semana 5).
- **Teto de gasto com o LLM:** com o Ollama, decidir se o teto de US$ 1 por dia passa a valer só para o juiz Gemini ou sai.
- Para os embeddings, a versão 1 do RAG usa o `intfloat/multilingual-e5-base` (ver [decisoes.md](../decisoes.md)).
- **Mecanismo do deploy** no merge da `main`: um runner self-hosted do GitHub Actions no servidor, só em `push` na `main` (nunca em `pull_request`, porque o repositório é público), ou um script no servidor que busca a `main` sozinho.
- **Como servir o frontend:** um contêiner com o build estático do Vite, ou a própria API servindo os arquivos.
- **Espaço em disco do servidor:** liberar espaço (o mínimo seria uns 40 GB livres) e definir quantas imagens antigas guardar.
- **Destino do backup** sem a VM do Azure.
- **Onde roda o Uptime Kuma** fora do servidor: qual serviço ou máquina.
- **Organização do código** a confirmar na #36 e **formato detalhado das rotas** na #31.

Os fluxos de dados, as rotas iniciais e os contratos dos agentes estão em [fluxos e contratos](fluxos-e-contratos.md).
