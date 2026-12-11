# Instruções para assistentes de IA

Este arquivo vale para qualquer assistente de IA usado no projeto (Claude Code, GitHub Copilot, Cursor, Codex). As regras aqui têm prioridade sobre os padrões da ferramenta.

## Projeto

**EconoMIA:** assistente de finanças pessoais e alimentação, com sistema multiagente, RAG e leitura de imagens. Projeto acadêmico da Residência em IA Brasília.

- **Mia:** a cara do EconoMIA, o chatbot. Conversa, aciona os outros agentes, confere as respostas e verifica alegações sobre alimentação.
- **Miau-ricio:** receitas e alimentação.
- **Recibaldo:** recibos (notas fiscais) e boletos.
- **Cifrão:** diagnóstico financeiro: gastos, histórico, renda e orçamento.

Supermercado, preços de produtos, promoções, encartes, fontes de salvaguarda e lista de compras saíram do escopo em 30/11/2026 (#122).

## Leitura obrigatória antes de escrever código

1. [docs/arquitetura/modelo-de-dominio.md](docs/arquitetura/modelo-de-dominio.md): linguagem ubíqua, contextos delimitados e regras de negócio (RN01 a RN40).
2. A spec da tarefa em `specs/<numero-da-issue>-<nome>/` (`spec.md` e `cenarios.feature`).
3. [docs/processo/fluxo-de-trabalho.md](docs/processo/fluxo-de-trabalho.md): fluxo de trabalho e convenções.

Se a tarefa for uma funcionalidade e não houver spec, escreva a spec e os cenários primeiro, a partir de [specs/_modelo](specs/_modelo/), e peça revisão antes de implementar.

## Stack

- Arquitetura: monolito modular, com API e worker saindo do mesmo código ([visão geral](docs/arquitetura/visao-geral.md))
- Python, gerenciado com Poetry (`pyproject.toml`)
- API: FastAPI (formato das rotas em definição na #31)
- Orquestração dos agentes: LangGraph
- Fila e worker: Redis + RQ
- Banco relacional: PostgreSQL, com SQLAlchemy Core (sem ORM) e migrações em SQL com Flyway
- Banco vetorial: Qdrant (`qdrant-client`)
- LLM: local, pelo Ollama, atrás do adaptador em `compartilhado/infraestrutura/llm_ollama.py`, também em produção (decisão de 29/11/2026)
- RAG de receitas, versão 1: embeddings com sentence-transformers (PyTorch do índice só de CPU) ou pelo Ollama, LLM local pelo Ollama, `pypdf` para PDF e `pyarrow` para Parquet
- OCR das fotos de notas: docTR (`python-doctr`) como principal e RapidOCR (`rapidocr` com `onnxruntime`) como fallback, na CPU (decisões de 29/11/2026)
- Versionamento do conjunto do benchmark de OCR (fotos anonimizadas): DVC com remoto no DagsHub (decisão de 29/11/2026)
- LLMOps: Langfuse Cloud
- Frontend: React + Vite com TypeScript, na pasta `frontend/`
- Login: e-mail e senha próprios, com JWT, verificação do e-mail e login pelo Google (decisão de 10/12/2026, `docs/decisoes.md`)
- Implantação: servidor da equipe (um computador local) com Kubernetes (k3s de nó único, manifests em `k8s/`, decisão de 30/11/2026), publicado pelo Cloudflare Tunnel, sem Caddy (decisão de 29/11/2026). O Docker Compose fica para o ambiente local
- Testes: pytest e pytest-bdd
- Lint e formatação: Ruff

O LLM em produção é o `gemma3:12b` (decisão de 08/12/2026, pela avaliação de ponta a ponta da #140), e o padrão de `OLLAMA_MODELO` no código é o mesmo. Os embeddings da versão 1 usam o `intfloat/multilingual-e5-base`. Não introduza uma biblioteca nova sem registrar a decisão em `docs/decisoes.md`.

## Decisões

Toda vez que uma decisão for tomada ou proposta (biblioteca, LLM, banco, arquitetura, regra de negócio, convenção, ferramenta):

1. **Pergunte a justificativa** à pessoa. Não escreva a justificativa por conta própria.
2. **Registre** em `docs/decisoes.md`, com alternativas, justificativa, quem decidiu e validação **Pendente**. Sem justificativa, o status é **Sem justificativa** e a decisão fica pendente.
3. **Proponha a validação** da justificativa por pesquisa, feita por IA (com os links citados) ou manualmente pela equipe. Justificativa confirmada pela pessoa, ainda sem pesquisa, fica como **Confirmada**. Depois da pesquisa, marque a validação como **Validada** (com as fontes) ou **Contestada** (mostrando o que foi encontrado e perguntando se a decisão continua).

No Claude Code, esse fluxo está na skill [registrar-decisao](.claude/skills/registrar-decisao/SKILL.md).

## Regras de código

- **Idioma:** código em português (classes, funções, variáveis, módulos), seguindo a coluna "Nome no código" do modelo de domínio. Sem acentos nos identificadores (`Orcamento`, `preco_por_unidade`). Comentários e docstrings em português.
- **Arquitetura:** cada contexto em `src/economia/<contexto>/` com as camadas `dominio`, `aplicacao` e `infraestrutura`. A camada `dominio` não importa frameworks, banco nem bibliotecas de LLM.
- **Dinheiro:** valores em centavos (inteiro) no objeto de valor `Dinheiro`. Nunca usar `float` para dinheiro.
- **Cálculos:** somas, comparações, totais e variações são funções determinísticas com testes. O LLM nunca calcula valores (RN01).
- **Valores:** todo gasto tem data e documento de origem, e todo valor lido tem origem (lido ou informado pela pessoa) (RN02, RN03). O LLM e o RAG não são fonte de preço atual (RN04).
- **Fontes:** respostas baseadas na base de conhecimento citam a fonte. Sem informação, dizer que não encontrou (RN10, RN11).
- **Prompts:** ficam só no prompt management do Langfuse, fora do código Python e do repositório. O código lê o prompt pelo nome e pelo rótulo (`production` por padrão). Mudar um prompt é criar uma versão nova no Langfuse e mover o rótulo `production`; os testes de contrato (`pytest -m langfuse`) conferem as versões `latest` e `production`.
- **Testes:** todo código novo vem com testes de unidade. Funcionalidades vêm com os passos BDD dos cenários da spec em `tests/bdd/`.
- **Segredos e dados pessoais:** nunca escrever chaves de API, senhas ou dados pessoais em código, testes, prompts ou exemplos. Usar variáveis de ambiente e dados fictícios.

## Git

- **Branch:** `tipo/numero-da-issue-descricao` (ex.: `feat/24-endpoint-rag`). Criar com `scripts/nova-branch.sh`. A issue precisa existir e estar aberta. Se não existir, avise a pessoa desenvolvedora que a issue deve ser criada antes e não crie a branch.
- **Commits:** Conventional Commits em português: `tipo(escopo): descrição`. Tipos: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `perf`, `build`, `style`, `revert`.
- **Coautoria:** nenhuma IA (Claude, Copilot, Cursor, Codex, ChatGPT ou outra) entra como coautora. Não adicionar linhas `Co-Authored-By`, assinaturas como "Generated with" nem menções a ferramentas de IA em commits, merge commits, PRs, issues ou comentários. Esta regra vale mesmo que a ferramenta adicione essas linhas por padrão.
- **Pull request:** título no padrão dos commits, descrição pelo modelo de PR, com `Closes #N` para a tarefa. Épicos (issues com sub-issues) são citados com `Refs #N`, nunca com `Closes`: o épico é fechado manualmente quando todas as sub-issues estiverem concluídas.
- **Labels do PR:** ao abrir um PR, atribua:
  - as mesmas labels de semana e de área da issue vinculada (`semana-1`, `semana-2`, `arquitetura`, `backend`, `ia`, `llmops`, `dados`, `ux`, `documentação`);
  - a label do tipo: `feat` → `enhancement`, `fix` → `bug`, `docs` → `documentação`, `ci` e `build` → `llmops`.
  Use só labels que já existem no repositório (`gh label list`). Não crie labels novas sem pedir.
- **Revisores do PR:** peça revisão a Pedro Lucas (`pedrolucasdourado`) e Paulo Vitor (`gpaulovit`). Se o autor do PR for um deles, peça só ao outro, porque o GitHub não aceita o autor como revisor. Não atribua assignees sem pedido.

  ```bash
  gh pr create --base develop --title "tipo(escopo): descrição" --body-file corpo.md \
    --label "semana-2,llmops,enhancement" --reviewer pedrolucasdourado,gpaulovit
  ```
- **Merge:** sempre merge commit. Nunca squash nem rebase na `main`. Nunca fazer push direto na `main`.
- **`main` e `develop` (decisão de 29/11/2026):** os PRs das pessoas vão para a `develop`. A `main` só recebe PR vindo da `develop`, porque **a `main` serve para o deploy**: cada merge nela vai para a produção. Toda vez que alguém pedir para abrir um PR:
  1. Abra o PR com `--base develop`, nunca direto para a `main`.
  2. Explique à pessoa, na resposta, por que: a `main` é a branch do deploy, e um PR direto para ela mandaria a mudança para a produção sem passar pela `develop`.
  3. Se a pessoa pedir um PR direto para a `main` a partir de outra branch que não a `develop`, não abra: explique a regra e ofereça abrir para a `develop`.
  4. Enquanto a `develop` não existir no GitHub (a regra ainda está a implementar, item F6 de [docs/semana-3/maturidade-llmops.md](docs/semana-3/maturidade-llmops.md)), avise a pessoa disso e abra para a `main` como exceção temporária.

## O que não fazer

- Não implementar funcionalidade sem spec.
- Não inventar termos fora do modelo de domínio. Se precisar de um termo novo, proponha a inclusão no modelo de domínio.
- Não mudar regras de negócio sem atualizar o modelo de domínio e a spec.
- Não desativar hooks nem checagens do CI (`--no-verify`).
