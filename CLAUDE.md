# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

As regras do projeto (idioma, arquitetura, dinheiro, Git, PRs, decisões) estão em AGENTS.md, importado abaixo e compartilhado com as outras ferramentas de IA. Este arquivo só acrescenta o que é específico do Claude Code e o mapa do repositório.

@AGENTS.md

## Estado atual do repositório

O backend existe em parte. Têm código: `receitas` (Miau-ricio: RAG, avaliação e CLI), `verificacao` (Mia: verificação de alegações, fluxo Research → Analysis → Validation → Communication com LangGraph, avaliação e CLI), `pesquisa_evidencias` (indexação e busca das evidências científicas usadas pela verificação), `leitura_documentos` (Recibaldo: recebe fotos pela API em `POST /api/v1/documentos`, lê os recibos com OCR no worker RQ, verifica a leitura, pede revisão e soma o gasto do mês no PostgreSQL), `compartilhado` (configuração, mascaramento, adaptador do Ollama, embeddings e integração com o Langfuse) e `api` (FastAPI). `financas` (Cifrão) só tem o esqueleto das camadas, e `conversa` (o chatbot da Mia) só tem os identificadores. Boletos ainda não são lidos. Já existem `pyproject.toml` (Poetry), `Dockerfile`, `docker-compose.yml` (api, worker RQ, Redis, postgres, flyway e qdrant; a API usa o Ollama da máquina hospedeira por `host.docker.internal`), `migracoes/`, `frontend/` e os testes em `tests/`. A produção roda no k3s do servidor da equipe, com os manifests em `k8s/`, o deploy em `scripts/servidor/deploy.sh` e a preparação da máquina em `scripts/servidor/preparar.sh` ([guia](docs/processo/servidor-producao.md)). Não há pasta `prompts/`: os prompts ficam só no Langfuse. A estrutura prevista está em [docs/arquitetura/visao-geral.md](docs/arquitetura/visao-geral.md) (seção 5). Confira o que está no repositório antes de citar um arquivo ou comando.

## Comandos

```bash
# Branch ligada a uma issue aberta (tipos: feat fix docs refactor test chore ci perf build style)
scripts/nova-branch.sh feat 24 endpoint-rag

# Hooks: ruff + ruff-format e gitleaks (commit), conventional-pre-commit (mensagem), verificar-branch (push)
pre-commit install
pre-commit run --all-files

# Conferências que o CI roda no PR
scripts/verificar-branch.sh [branch]
scripts/verificar-commits.sh origin/main HEAD
scripts/verificar-issues-pr.sh "<corpo do PR>"

# Site de documentação (Astro + Starlight, Node 22+)
cd site && npm install && npm run dev    # http://localhost:4321/challenge2-qualidade-de-vida/
cd site && npm run build

# Backend (Python 3.11+, Poetry)
poetry install
poetry run pytest                      # unidade e BDD; nunca fala com o Langfuse do .env
poetry run pytest -m langfuse          # contrato dos prompts no Langfuse (precisa das chaves)
poetry run ruff check . && poetry run ruff format --check .
poetry run python -m economia.receitas.cli --help      # indexar, perguntar, comparar, avaliar-respostas...
poetry run python -m economia.verificacao.cli --help   # fluxo de verificação e avaliação
docker compose up --build              # api, postgres e qdrant
```

Os testes são pytest e pytest-bdd (os passos ficam em `tests/bdd/`, os `.feature` em `specs/`). O LLM roda localmente pelo Ollama (`OLLAMA_URL`, `OLLAMA_MODELO`). O workflow `CI` roda lint, contratos do import-linter, testes com cobertura e build da imagem (#26). Ele também confere a cobertura mínima de 89%, o frontend e o Trivy (#105), e o Dependabot e os contratos diários do Langfuse completam o CI. O workflow `Avaliação` (#115) compara o RAG e a verificação com a linha de base de `data/avaliacao/aprovacao/`, no runner self-hosted do servidor ([guia](docs/processo/runner-self-hosted.md)).

## CI e site

- [.github/workflows/convencoes.yml](.github/workflows/convencoes.yml) barra o PR quando: a branch não segue `tipo/N-descricao` ou a issue está fechada; algum commit não está em Conventional Commits; o título não segue o padrão; o corpo não tem `Closes #N`, ou fecha um épico (épico só com `Refs #N`); ou uma branch `feat/*` altera `src/` sem alterar `specs/`. O check **Branch de origem** barra PR para a `main` que não venha da `develop` (só avisa enquanto a `develop` não existir).
- O site em `site/` lê o conteúdo direto de `docs/`, sem cópias. Cada `.md` vira uma página e o título vem do primeiro `# Título`. Uma pasta `docs/semana-N/` entra no menu quando ganha um `.md`. O deploy no GitHub Pages roda a cada push na `main` que altere `docs/` ou `site/`.

## Mapa da arquitetura

Para os detalhes, leia [visao-geral.md](docs/arquitetura/visao-geral.md), [fluxos-e-contratos.md](docs/arquitetura/fluxos-e-contratos.md) e [modelo-de-dominio.md](docs/arquitetura/modelo-de-dominio.md). O que se cruza entre eles:

- **Escopo (revisto em 30/11/2026, #122):** finanças pessoais e alimentação. Mia é o chatbot, Miau-ricio cuida das receitas, Recibaldo lê recibos e boletos e Cifrão faz o diagnóstico financeiro. Supermercado, preços de produtos, promoções, encartes, fontes de salvaguarda e lista de compras saíram do projeto: não reintroduza esses termos.
- **Dois processos, um código:** a API (FastAPI) atende o frontend; o worker (RQ) executa as tarefas demoradas (leitura de recibos e boletos com OCR e, quando houver fonte, a busca de receitas sob demanda). API e worker usam a mesma imagem Docker.
- **Contextos:** `conversa` e `verificacao` (Mia), `pesquisa_evidencias`, `receitas` (Miau-ricio), `leitura_documentos` (Recibaldo) e `financas` (Cifrão), mais o `compartilhado` (`Alimento`, `Dinheiro`, `Quantidade`, eventos, adaptador do LLM, configuração com pydantic-settings). Um contexto nunca importa o domínio de outro: usa os serviços da camada `aplicacao` do outro ou eventos de domínio.
- **Agentes:** a Mia (grafo LangGraph em `conversa/infraestrutura`) interpreta o pedido e aciona um agente. Cada agente expõe os casos de uso como ferramentas, e o domínio não importa o LangGraph. Os agentes trocam modelos Pydantic tipados da camada `aplicacao`, nunca texto livre.
- **A Mia confere os dados estruturados antes de o texto ser redigido (RN14).** Nada que não passou por ela chega à tela.
- **Conversa:** `POST` com resposta em SSE (o frontend lê com `fetch`): primeiro o texto, no fim os blocos estruturados. A memória fica no Redis, com validade de 24 h.
- **API:** REST em `/api/v1`. Os erros seguem Problem Details (RFC 9457). O cliente TypeScript do frontend é gerado a partir do OpenAPI.
- **LLM:** local, pelo Ollama, atrás de um adaptador em `compartilhado/infraestrutura/llm_ollama.py`. Os prompts ficam só no prompt management do Langfuse, como `<agente>/<nome>`, lidos pelo rótulo `production` (`compartilhado/infraestrutura/prompts_langfuse.py`). Toda chamada é registrada no Langfuse Cloud sem dados pessoais nem sensíveis (RN30: mascarar antes de enviar).
- **Banco:** PostgreSQL com migrações Flyway em `migracoes/V<n>__descricao.sql`. O payload do Qdrant é sincronizado com o catálogo de alimentos do PostgreSQL.

As regras de negócio vão de RN01 a RN40, no modelo de domínio; algumas foram removidas em 30/11/2026 e os números não são reaproveitados. Várias estão "Proposta" ou "a definir", como os pontos de boletos e finanças. Confira o status antes de implementar.

## Específico do Claude Code

- Para registrar decisões, use a skill `registrar-decisao`.
- Em qualquer tarefa de LLMOps (CI/CD, avaliação, dados e índice, prompts, pipeline, deploy, monitoramento), use a skill `atualizar-maturidade-llmops` para marcar o que foi feito na tabela de [docs/semana-3/maturidade-llmops.md](docs/semana-3/maturidade-llmops.md), na mesma branch e no mesmo PR da entrega.
- Em qualquer tarefa que mude o que o documento de entrega da última semana descreve ([docs/semana-5/entrega-multimodal.md](docs/semana-5/entrega-multimodal.md): formatos aceitos, rotas, fluxo dos agentes, serviços do compose ou do k8s, filas, workflows do CI/CD, deploy, limitações), use a skill `atualizar-entrega`: avise a pessoa do que ficou desatualizado no documento (inclusive os diagramas de arquitetura, fluxo de dados e CI/CD) e faça a alteração na mesma branch e no mesmo PR.
- Para commits e PRs, vale a regra de coautoria do AGENTS.md: não adicionar `Co-Authored-By` nem "Generated with Claude Code", mesmo que o padrão da ferramenta adicione.
