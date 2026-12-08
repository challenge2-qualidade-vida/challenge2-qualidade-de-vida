# Runner self-hosted no servidor da equipe

A avaliação com aprovação (workflow `Avaliação`, #115) precisa do Ollama com a GPU e do Qdrant com as coleções indexadas. Nada disso existe nos runners do GitHub, então ela roda num **runner self-hosted** instalado no servidor da equipe, o mesmo computador da produção ([visão geral, seção 6](../arquitetura/visao-geral.md#6-infraestrutura-e-operação)).

## 1. Antes de instalar: segurança

O repositório é **público**. Um PR aberto a partir de um fork pode editar os workflows e mandar um job para o runner, e esse código rodaria no servidor. O workflow só manda para o runner os PRs de branches deste repositório, mas essa trava fica no próprio arquivo do workflow, que o fork pode mudar. A proteção de verdade é uma configuração do repositório (papel Admin):

- **Settings > Actions > General > Approval for running fork pull request workflows from contributors:** marque **Require approval for all external contributors**. Assim, nenhum workflow de fork roda sem uma pessoa da equipe aprovar. Antes de aprovar, confira se o PR mexe em `.github/workflows/`.

Além disso:

- O runner roda com um **usuário próprio** (`github-runner`), sem `sudo` e **fora do grupo `docker`**. A avaliação fala com o Qdrant (`localhost:6333`) e com o Ollama (`localhost:11434`) por HTTP e não precisa do Docker.
- Nada de segredo fica no runner: as chaves do Langfuse vêm dos GitHub Secrets a cada execução.

## 2. Instalar

No servidor, com uma conta que tenha `sudo`:

```bash
sudo useradd --create-home --shell /bin/bash github-runner
sudo -iu github-runner
```

Como `github-runner`:

```bash
# Poetry na mesma versão do CI
python3 -m pip install --user pipx && python3 -m pipx ensurepath
~/.local/bin/pipx install "poetry==2.5.1"
```

No GitHub, em **Settings > Actions > Runners > New self-hosted runner**, escolha **Linux** e **x64** e rode os comandos de **Download** e de **Configure** que a página mostra (eles trazem a versão atual e um token que vale por uma hora). No `./config.sh`, acrescente:

```bash
./config.sh --url https://github.com/challenge2-qualidade-vida/challenge2-qualidade-de-vida \
  --token <token da página> --name servidor-economia --labels ollama --unattended
```

Volte para a conta com `sudo` e instale o runner como serviço, para ele subir junto com a máquina:

```bash
cd /home/github-runner/actions-runner
sudo ./svc.sh install github-runner
sudo ./svc.sh start
```

Na página **Runners**, ele aparece como **Idle**, com os rótulos `self-hosted`, `Linux`, `X64` e `ollama`.

## 3. Ligar a avaliação

1. **Pré-requisitos no servidor:** o Qdrant de pé com as coleções `base_conhecimento_e5` e `evidencias_verificacao_e5`, e o Ollama com o `gemma3:12b` (o modelo padrão da configuração desde 08/12/2026).
2. **Variável do repositório:** em **Settings > Secrets and variables > Actions > Variables**, crie `AVALIACAO_NO_SERVIDOR` com o valor `true`. Sem ela, o check **Avaliação com aprovação** só avisa e passa, para não deixar os PRs esperando um runner que não existe.
3. **Check obrigatório:** depois que ele rodar uma vez num PR, marque **Avaliação com aprovação** na proteção da `main` (e da `develop`, quando ela existir), como em [configuracao-github.md](configuracao-github.md).

A primeira execução baixa o modelo e5 (cerca de 1 GB) para `/home/github-runner/.cache/huggingface` e cria o ambiente do Poetry. As próximas reaproveitam os dois. Confira o espaço em disco antes: o servidor tem pouco espaço livre.

## 4. Como a aprovação funciona

| Passo | O que acontece |
| --- | --- |
| Origem | Um job no GitHub confere se o PR vem deste repositório e se mexe em `src/`, `data/avaliacao/`, `data/base-conhecimento/`, `pyproject.toml`, `poetry.lock` ou no próprio workflow |
| Avaliação | No runner, `scripts/avaliar-para-aprovacao.sh` roda o RAG de receitas (67 perguntas do v3) e a verificação (15 casos), com a **configuração padrão do código** (a de produção), nunca a do `.env`. Cada execução vira um run no Langfuse, no ambiente `avaliacao`, com o sufixo `ci-pr<N>-<commit>` |
| Aprovação | `python -m economia.compartilhado.aprovacao_da_avaliacao` compara cada resultado com a linha de base de `data/avaliacao/aprovacao/linha-de-base/` e aplica os limites de `data/avaliacao/aprovacao/limites.json`. A tabela vai para o resumo da execução |
| Resultado | O check **Avaliação com aprovação** passa, falha ou explica por que a avaliação foi dispensada |

Os limites (decisão de 29/11/2026):

| Conjunto | Métrica | Limite |
| --- | --- | --- |
| Receitas | Acurácia do comportamento | cai no máximo 3 pontos em relação à linha de base |
| Receitas | Recusa correta (RN11) e aviso de preço (RN04) | sempre 100% |
| Receitas | Hit@5 e fonte esperada citada | caem no máximo 5 pontos |
| Receitas e verificação | Latência média | no máximo o dobro da linha de base |
| Verificação | Acurácia | cai no máximo 1 caso (6,7 pontos) |

A execução também precisa ser **comparável** com a linha de base: o mesmo LLM, a mesma coleção, o mesmo conjunto de perguntas e os mesmos prompts e parâmetros. Se um PR troca o modelo, a coleção ou o prompt de propósito, ele precisa trazer uma linha de base nova.

## 5. Gerar uma linha de base nova

Quando uma mudança de modelo, base ou prompt for aceita, rode no servidor e mande os dois arquivos no mesmo PR:

```bash
scripts/avaliar-para-aprovacao.sh data/avaliacao/aprovacao/linha-de-base linha-de-base-$(date +%Y%m%d)
```

Uma linha de base ou um limite novo muda o que o CI aceita: no PR, a pessoa revisora confere a diferença das métricas (`poetry run python -m economia.receitas.cli comparar-execucoes <antes> <depois>`).

## 6. Avaliação de ponta a ponta pela API (manual)

O workflow **Ponta a ponta** ([spec 140](../../specs/140-avaliacao-ponta-a-ponta/spec.md)) usa o mesmo runner para testar a aplicação pelo caminho do frontend, com um LLM escolhido, sem mexer na produção:

1. confere os dados (`conferir-dados` das receitas e da verificação);
2. sobe uma API de teste em `127.0.0.1:8010`, com o LLM do input e o ambiente `ponta_a_ponta` do Langfuse (a produção continua no k3s, na porta dela);
3. manda as 67 perguntas v3 para `POST /api/v1/receitas/perguntas` e os 15 casos para `POST /api/v1/verificacoes`;
4. espera as notas do juiz (até 15 min) e publica o relatório no resumo da execução e como artefato.

**Antes de disparar:**

- Baixe o modelo no Ollama do servidor: `ollama pull gemma3:12b` (cerca de 8 GB; confira o espaço em disco).
- Crie uma vez as regras do juiz do ambiente `ponta_a_ponta`: `poetry run python -m economia.receitas.cli criar-avaliadores --ponta-a-ponta`. Sem elas, o relatório sai sem as notas.
- Rode fora do horário de uso: a API de teste divide a GPU com a produção.

**Disparar:** em **Actions > Ponta a ponta > Run workflow**, escolha o LLM (`gemma3:12b` por padrão), se o juiz entra e, para um piloto, um limite de perguntas. O GitHub só mostra o botão quando o workflow está na branch padrão (`main`).

**Comparar dois modelos:** baixe o artefato de cada execução e rode `poetry run python scripts/relatorio_ponta_a_ponta.py <pasta-gemma> <pasta-qwen>`. O relatório põe as duas execuções lado a lado.

O mesmo script roda fora do workflow, numa máquina com o Ollama e o Qdrant: `LIMITE=3 JUIZ=false scripts/avaliar-ponta-a-ponta.sh /tmp/pap qwen2.5:7b 8010`.
