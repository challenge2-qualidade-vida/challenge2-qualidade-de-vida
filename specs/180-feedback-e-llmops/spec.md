# Spec: avaliação da pessoa sobre as respostas e melhorias de maturidade de LLMOps

| Campo | Valor |
| --- | --- |
| Issue | #180 |
| Status | Em implementação: fases 1, 2 e 2c, E2, G2, H1 e H3 feitos na branch; E1 e as decisões pendentes a fazer |
| Contexto delimitado | Receitas e nutrição / Verificação / Conversa (avaliação da pessoa); compartilhado e infraestrutura (LLMOps) |
| Agente | Miau-ricio e Mia |

## Problema

Duas lacunas aparecem juntas:

1. **A pessoa não tem como dizer se a resposta serviu.** O EconoMIA só sabe da qualidade pelo juiz (20% do tráfego) e pelos scores do código. Uma resposta "não encontrei receita com chuchu" é correta pela RN11, mas mostra uma receita que falta na base, e hoje essa informação se perde. A equipe quer usar esses pedidos, no futuro, para um script que extrai receitas novas com base no que as pessoas pediram (RN26, busca de receitas sob demanda).
2. **O LLMOps detecta, mas quase não age.** Pela [tabela de maturidade](../../docs/semana-3/maturidade-llmops.md), faltam: a avaliação com aprovação em vigor, o monitor de deriva, a promoção controlada de prompts, o índice versionado, o pipeline reproduzível, o alerta que dispara a reavaliação, a saúde do Ollama, a governança, os logs da produção e a separação entre o juiz do desenvolvimento e o da produção.

## Andamento (10/12/2026)

| Item | Situação | Onde |
| --- | --- | --- |
| 10. Juiz do desenvolvimento separado | ✅ código: `criar-avaliadores` cria as regras `producao` (20%) e `local` (`LANGFUSE_AMOSTRA_JUIZ_LOCAL`, padrão 100%). Falta rodar o comando no Langfuse e pôr o filtro `environment = producao` no alerta e nos painéis | `avaliadores_langfuse.py` |
| G10. Logs em JSON | ✅ `compartilhado/infraestrutura/logs.py`, `X-Id-Da-Requisicao`, `requisicao_concluida`, eventos do worker (`job_*`), ligados por `LOGS_EM_JSON` (já ligado no k8s). Grafana + Loki ficam para depois do aumento do disco ([grafana-loki.md](grafana-loki.md)); o resto do catálogo de eventos entra com eles | `api/requisicoes.py` |
| H5. Limite de requisições | ✅ middleware com contadores no Redis; 429 em Problem Details com `Retry-After` | `api/requisicoes.py` |
| G5. Saúde das dependências | ✅ `GET /saude/dependencias` | `api/saude.py` |
| H6. Termo de consentimento | ✅ API (`/termo-de-consentimento`, `/consentimentos`), migração V4, 403 nas rotas dos agentes, tela de aceite, "Como usamos seus dados" no rodapé e revogação nas Configurações. Falta a revisão do texto por alguém com conhecimento de LGPD | `api/consentimento.py`, `frontend/` |
| G3. Avaliação da pessoa | ✅ `id_da_resposta` nas respostas do Miau-ricio, da verificação e da Mia; `POST /api/v1/respostas/{id}/avaliacao`; migração V3; score no Langfuse; 👍/👎 nas três telas | `api/avaliacoes.py`, `frontend/` |
| G4. Curadoria | ✅ `receitas.cli curadoria` com as avaliações da pessoa e as respostas com fidelidade abaixo de 0,7 no Langfuse (`--sem-langfuse` pula a leitura) | `conversa/aplicacao/avaliar_resposta.py`, `compartilhado/infraestrutura/notas_langfuse.py` |
| 2c. 👎 dispara o retreino (#179) | ✅ o 👎 numa resposta do Miau-ricio (direto ou pela Mia) põe um job na fila `retreino` do worker, que monta o pedido de extração com os alimentos da TACO e dispara a DAG `extracao_de_receitas`. Falta configurar `AIRFLOW_URL` e `AIRFLOW_SENHA` no k3s quando o Airflow da #179 estiver no ar | `receitas/aplicacao/pedir_extracao.py`, `worker/retreino.py` |
| 2c. Editar itens confirmados da nota | ✅ todo item lido ganha "✏️ Editar" na tela, mesmo com confiança alta; a API já aceitava `corrigir` em qualquer item | `frontend/src/telas/Documento.tsx` |
| 2c. Anexar arrastando | ✅ a foto do recibo pode ser arrastada e solta na conversa da Mia, além do clipe | `frontend/src/telas/Mia.tsx` |
| 2b. Conta, e-mail e Google | ✅ cadastro, verificação por link, login por senha e pelo Google, renovação com troca do cookie e saída (`api/auth.py`, migração V5); login falso só com `VITE_LOGIN_FALSO=1`. Falta o client ID do Google, o SMTP e os segredos da produção | `conversa/aplicacao/contas.py` |
| 2b. Histórico de 3 dias e baixar receita | ✅ `GET/DELETE /api/v1/historico` (migração V6), guardado nas rotas do Miau-ricio, da verificação e da Mia com login; card nas Configurações e "Baixar receita" nas respostas e no histórico | `api/historico.py`, `frontend/` |
| 1. Avaliação com aprovação | ⬜ precisa do servidor (nova linha de base com o `gemma3:12b`) e de Admin (variável e check obrigatório) | – |
| Login na produção | ✅ o deploy passa ao k3s o `JWT_SEGREDO`, o SMTP, o Google e a `AIRFLOW_SENHA` do ambiente `producao` (sem um deles, fica o valor do cluster) e avisa quando falta o `JWT_SEGREDO`; `URL_DO_FRONTEND` no ConfigMap; log `login_nao_configurado`; `login` e `disco` em `/saude/dependencias`. Falta criar o secret `JWT_SEGREDO` no GitHub | `scripts/servidor/configuracao-deploy.sh`, `api/saude.py` |
| H3. Runbook e eventos dos incidentes | ✅ [runbook](../../docs/processo/runbook.md) com 12 incidentes, cada um com o evento do log; `dependencia_indisponivel` no ponto da falha (dependência classificada pela exceção), `prompt_da_copia_local`, `registro_langfuse_falhou`, `disco_cheio` e `login_nao_configurado` | `compartilhado/infraestrutura/incidentes.py` |
| H1. Exclusão dos dados (LGPD) | ✅ `conversa.cli excluir-dados` (por identificador ou e-mail; sem `--confirmar`, só conta): conta e histórico, consentimento, avaliações, gastos e traces no Langfuse; [passo a passo](../../docs/processo/exclusao-de-dados.md). Os traces da verificação e da Mia não levam o identificador e ficam de fora | `conversa/aplicacao/excluir_dados.py` |
| E2. Promoção do prompt | ✅ `receitas.cli promover-prompt <nome> <versão>`: contrato, rótulo `candidato`, avaliação com aprovação lendo o candidato (`PROMPTS_SOBREPOSTOS`) e só então o `production`; `--voltar` sem avaliação; registro em `data/avaliacao/promocoes-de-prompt.jsonl`. Ainda não rodou contra o Langfuse de verdade | `compartilhado/promocao_de_prompt.py` |
| G2. Alerta dispara a reavaliação | ✅ o workflow `Alerta do Langfuse` dispara o `Avaliação` na `main` (no máximo uma vez por hora) e comenta o link na issue. Só reavalia de fato com a variável `AVALIACAO_NO_SERVIDOR` (B3) | `.github/workflows/alerta-langfuse.yml` |
| Fases 3 e 4, governança | 🟡 C1–C3 (índice com alias), D1–D2 (pipeline) e o canário passaram para a #179 (Airflow); G1 (deriva) e a captura das lacunas, para a #178. Ficam aqui o E1 (perfil versionado, decisão do formato) e as decisões pendentes do item 14 | – |

Notas da implementação:

- Os erros HTTP das rotas que não usam a `RotaComProblemDetails` (a pergunta ao Miau-ricio) passaram a sair em Problem Details por um handler global, com o mesmo campo `detail`.
- A API de teste da avaliação de ponta a ponta roda com `CONSENTIMENTO_OBRIGATORIO=false` e `LIMITE_DE_REQUISICOES_ATIVO=false`. O script da demonstração de degradação (#172, em outra branch) precisa das mesmas variáveis quando as duas branches se juntarem.
- Os pedidos de receita são agrupados pelo comentário normalizado (ou pela pergunta). Agrupar pelos ingredientes fica para o script de extração de receitas.
- O 👎 numa resposta da Mia é gravado com o agente que respondeu de fato: `miau-ricio` quando a Mia chamou o Miau-ricio, `mia` nos outros casos. O histórico continua guardando `mia`.
- O frontend usa só classes que já existem no CSS. O visual dos elementos novos (termo, 👍/👎, revogação) precisa da revisão do Guilherme (regra do `frontend/AGENTS.md`).

## Decisões da equipe (10/12/2026)

Tomadas na revisão do rascunho. Cada uma precisa ser registrada em `docs/decisoes.md` com a skill `registrar-decisao`, com a justificativa dada pela pessoa que decidiu.

| Decisão | Escolha | Alternativa descartada |
| --- | --- | --- |
| Juiz do desenvolvimento | Duas regras no mesmo projeto do Langfuse: uma para `producao`, outra para `local` | Um projeto do Langfuse só para o desenvolvimento |
| Logs da produção | Grafana + Loki no k3s (opção B), depois do aumento do armazenamento do servidor. **Registrada** em `docs/decisoes.md` | Só `kubectl logs`; Grafana Cloud |
| Linha de base do CI | Nova linha de base com o `gemma3:12b`, o modelo da produção | Manter a do `qwen2.5:7b` |
| Termo do domínio | "Avaliação da pessoa" (`AvaliacaoDaPessoa`) | "Feedback"; "retorno" |
| Armazenamento da avaliação da pessoa | Score no Langfuse e tabela no PostgreSQL | Só o score no Langfuse |
| Limite de requisições | Implementar, como medida de segurança | Sem limite |
| Termo de consentimento | Ampliar o termo da RN25 para todo uso do EconoMIA, com uma página de transparência sobre os dados | Termo só no envio do primeiro documento |

## Visão geral

| # | Item | Código na tabela | Fase |
| --- | --- | --- | --- |
| 1 | Avaliação com aprovação em vigor e nova linha de base | B3, B4 | 1 |
| 10 | Juiz do desenvolvimento separado do da produção | novo (G9) | 1 |
| – | Logs estruturados e Grafana + Loki na produção | novo (G10) | 1 |
| 13 | Saúde do Ollama e das dependências | G5 | 1 |
| – | Limite de requisições | novo (H5) | 1 |
| – | Termo de consentimento e transparência (LGPD) | novo (H6) | 2 |
| 8 | Avaliação da pessoa (👍/👎) e curadoria | G3, G4 | 2 |
| 5 | Índice versionado com alias | C1, C2, C3 | 3 |
| 4 | Perfil versionado e promoção do prompt | E1, E2 | 3 |
| 6 | Pipeline reproduzível | D1, D2 | 4 |
| 7 | Alerta que dispara a reavaliação | G2 | 4 |
| 2 | Monitor de deriva agendado | G1 | 4 |
| 14 | Governança: runbook, LGPD e decisões pendentes | H1, H3 | contínua |

As fases seguem as dependências: a fase 1 dá a base (sinais separados, logs, limite de requisições e aprovação ligada); a fase 2 traz o que a pessoa vê (o termo de consentimento e a avaliação da pessoa, que guarda o que ela escreve); a fase 3 dá versão e rollback ao "modelo" (prompt e índice); a fase 4 automatiza o ciclo em cima disso. Antes da apresentação de 15/12, o realista é a fase 1 e a fase 2.

---

## Fase 1

### Item 1: avaliação com aprovação em vigor (B3, B4)

O workflow `Avaliação` existe na `main`, mas não barra nada: falta a variável e o check obrigatório.

1. **Nova linha de base com o `gemma3:12b` (decidido).** O CI já avalia com o `gemma3:12b`, porque o `avaliar-para-aprovacao.sh` usa o padrão de `OLLAMA_MODELO` do código, trocado em 08/12. Mas a linha de base de `data/avaliacao/aprovacao/linha-de-base/` é de 29/11, com o `qwen2.5:7b`. Como a aprovação confere se as execuções são comparáveis, o check reprovaria todo PR com "a execução não é comparável: gere a linha de base de novo". Gerar com `scripts/avaliar-para-aprovacao.sh data/avaliacao/aprovacao/linha-de-base linha-de-base-<data>` no servidor e versionar. Rever o `limites.json` com os números novos (por exemplo, a latência média de referência muda).
2. **Ação de Admin:** criar a variável `AVALIACAO_NO_SERVIDOR=true` no repositório e marcar o check **Avaliação com aprovação** como obrigatório nos rulesets da `develop` e da `main`.
3. Conferir na primeira execução que o check passa num PR sem mudança de comportamento e reprova um PR com o limiar alterado de propósito.

### Item 10: juiz do desenvolvimento separado do da produção

**Resposta à pergunta da equipe: sim, dá para separar no Langfuse, e a separação já existe pela metade.** Cada registro já leva o ambiente (`local`, `producao`, `avaliacao`, `ponta_a_ponta`). O que mistura os dados hoje:

- **uma regra só** julga `producao` e `local` juntos, com a mesma amostra de 20% (conferido no Langfuse em 08/12);
- o **alerta de fidelidade** não filtra o ambiente: uma tarde de testes ruins no `local` dispararia o alerta da produção;
- os **painéis** não filtram o ambiente.

**Decidido: uma regra por ambiente, no mesmo projeto do Langfuse.**

| Regra | Ambiente | Amostra | Configuração |
| --- | --- | --- | --- |
| `miau-ricio: juiz no tráfego real` | `producao` | 20% | `LANGFUSE_AMOSTRA_JUIZ` (já existe) |
| `miau-ricio: juiz no desenvolvimento` | `local` | configurável, padrão 100% | `LANGFUSE_AMOSTRA_JUIZ_LOCAL` (nova) |

- O `criar-avaliadores` passa a criar as duas regras; `LANGFUSE_AMBIENTES_JUIZ` deixa de existir.
- O alerta de fidelidade e os painéis de [observabilidade](../../docs/semana-3/observabilidade.md) ganham o filtro `environment = producao`.
- Os mesmos evaluators servem às duas regras: as notas ficam separadas porque cada score herda o ambiente do trace.
- O custo do juiz no `local` fica visível e controlável pela amostra.

**Alternativa descartada: um projeto do Langfuse só para o desenvolvimento**, com chaves próprias. Isola tudo (cotas, permissões, custo), mas os prompts ficam por projeto: seria preciso copiar cada versão de prompt entre os projetos e rodar os testes de contrato nos dois. Fica como opção se o volume do desenvolvimento crescer.

### Logs estruturados e Grafana + Loki na produção (novo item G10)

**O que temos hoje:** o Langfuse cobre o que passa pelo LLM. Fora dele, só os logs de texto do uvicorn e do RQ, lidos com `kubectl logs`, que somem quando o pod reinicia. Não há registro de erros fora do LLM, de 5xx, de jobs do worker, nem de CPU, memória, disco e GPU. Não há configuração de logging no código.

**É preciso um Grafana?** Não para começar. O passo que vale em qualquer opção é o log estruturado; o Grafana entra depois, se a equipe quiser busca, painel e alerta sobre os logs.

**Passo 1 (obrigatório, no código):**

- Logging em JSON numa linha por evento, configurado num só lugar (`compartilhado/infraestrutura/logs.py`), usado pela API e pelo worker.
- Campos: `momento`, `nivel`, `mensagem`, `modulo`, `ambiente`, `id_da_requisicao`, `trace_id` do Langfuse (quando houver), rota, status e duração.
- Um middleware da API gera o `id_da_requisicao`, devolve no cabeçalho `X-Id-Da-Requisicao` e registra cada requisição.
- O worker registra início, fim, duração e falha de cada job, com o id do documento.
- O mascaramento da RN30 vale para os logs: nada de pergunta, comentário ou dados de recibo em texto aberto.
- Rotação dos logs dos contêineres no k3s (`container-log-max-size` e `container-log-max-files`), porque o servidor tem pouco disco (F8).

**Passo 2: Grafana + Loki no k3s (decidido e registrado em 10/12/2026; implementação na produção depois do aumento do armazenamento do servidor).** Os logs não saem da máquina. A implementação completa (coleta, formato dos logs, eventos a registrar, painéis e alertas) está em [grafana-loki.md](grafana-loki.md); o resumo fica abaixo.

```mermaid
flowchart LR
    API[Pods da API] -->|stdout JSON| Alloy[Grafana Alloy<br/>DaemonSet]
    Worker[Pods do worker] -->|stdout JSON| Alloy
    Alloy --> Loki[(Loki<br/>retenção de 7 dias)]
    Loki --> Grafana[Grafana<br/>painéis e alertas]
    Grafana -->|alerta| Issue[GitHub Actions<br/>abre issue]
    Grafana -.->|link pelo trace_id| LF[Langfuse]
```

- **Manifests** em `k8s/observabilidade/` (namespace `observabilidade`), aplicados pelo deploy como o resto do `k8s/`. Versões das imagens fixadas.
- **Loki** em modo monolítico (um pod), com armazenamento em sistema de arquivos num volume pequeno (proposta: 5 GB) e **retenção de 7 dias**. O tamanho do volume e a retenção dependem do espaço livre no servidor (F8): conferir antes de aplicar.
- **Grafana Alloy** como DaemonSet: lê os logs dos pods dos namespaces `economia` e `observabilidade` e manda ao Loki, com os rótulos `namespace`, `app` e `nivel`. O Alloy substitui o Promtail, que foi descontinuado.
- **Grafana** com o Loki como fonte de dados e painéis versionados no repositório (provisionamento), sem configuração feita à mão:
  - erros por minuto da API e do worker, por rota;
  - requisições por status (2xx, 4xx, 5xx) e latência p50 e p95 por rota;
  - jobs do worker: concluídos, falhos e duração;
  - respostas 429 do limite de requisições.
- **Alertas do Grafana:** taxa de 5xx acima de um limite e worker sem concluir job por muito tempo com fila cheia. O destino é o mesmo webhook do GitHub Actions que já abre issue para os alertas do Langfuse.
- **Acesso ao Grafana:** pelo Cloudflare Tunnel com o Cloudflare Access (como o SSH), nunca aberto na internet sem autenticação. A senha do admin vem dos secrets do ambiente `producao`.
- **Recursos:** limites de memória nos três componentes, para não disputar com a API e o Ollama.
- **Métricas de máquina (CPU, memória, disco, GPU)** ficam para um segundo momento, com Prometheus e node-exporter, se a equipe quiser.
- **Limitação aceita:** o Grafana cai junto com o servidor. A queda do servidor continua sendo percebida pelo Langfuse (sem traces) e pelo deploy.
- **Nova biblioteca ou serviço:** a decisão precisa ser registrada em `docs/decisoes.md` (AGENTS.md).

### Limite de requisições (novo item H5)

**Decidido:** implementar, como medida de segurança. Hoje nenhuma rota tem limite, apesar da decisão de 03/11/2026.

- **Onde:** um middleware da API, com contadores no Redis, que já está na produção. Nenhuma biblioteca nova.
- **Por quem:** pelo identificador anônimo (`X-Identificador-Anonimo`) e pelo IP. Atrás do Cloudflare Tunnel, o IP real vem do cabeçalho `CF-Connecting-IP`, aceito só quando a requisição chega pelo túnel.
- **Limites:** os da decisão de 03/11/2026: 10 por minuto nas rotas que chamam o LLM (perguntas, verificações, conversa, documentos) e 60 por minuto nas demais. Configuráveis.
- **Resposta:** `429` em Problem Details, com o cabeçalho `Retry-After`, e um log com o motivo (sem a pergunta).
- **Fora do limite:** `/saude` e `/saude/dependencias`.
- **Sem o Redis:** a API deixa a requisição passar e registra um aviso no log, para o limite não derrubar o EconoMIA.
- **Teto de gasto com o LLM:** a decisão de 03/11 previa também um teto diário de gasto. Com o LLM local, ele só vale para o juiz (G7) e fica fora desta spec.

### Item 13: saúde do Ollama e das dependências (G5)

- O `/saude` continua como está, rápido e sem dependências: é o que o deploy usa para o rollback, e reiniciar a API não conserta o Ollama.
- Rota nova `GET /saude/dependencias`, para a equipe e para o monitor:
  - **Ollama:** responde, o modelo de `OLLAMA_MODELO` existe e está carregado (`/api/tags` e `/api/ps`);
  - **Qdrant:** responde e as coleções têm pontos;
  - **Redis:** responde, e o tamanho da fila `documentos`;
  - **PostgreSQL:** responde.
- Cada dependência com `ok`, `latencia_ms` e `detalhe`; o status HTTP é 200 com tudo ok e 503 com alguma falha.
- A rota não expõe endereços nem versões internas.

---

## Fase 2: termo de consentimento e transparência (novo item H6)

### Problema

O EconoMIA trata dados pessoais e manda parte deles para fora do servidor, mas a pessoa só é informada (RN25, ainda não implementada na tela) quando envia o primeiro documento. Hoje:

- as perguntas, já mascaradas (RN30), vão para o **Langfuse Cloud**, fora do Brasil;
- uma amostra das perguntas, respostas e trechos vai para o **LLM juiz (DeepSeek)**, um provedor externo, fora do Brasil;
- os recibos viram gastos no PostgreSQL;
- com esta spec, a avaliação da pessoa e os logs também passam a ser guardados.

Pela LGPD, o consentimento precisa ser livre, informado e para finalidades determinadas (art. 8º), a transferência internacional precisa ser informada (art. 33), e a pessoa tem direito de acesso, correção, eliminação e revogação (art. 18).

### Comportamento esperado

1. **Antes do primeiro uso** (a primeira pergunta, verificação, conversa ou envio de documento), a tela mostra o termo de consentimento. Sem o aceite, a pessoa pode ler a página de transparência, mas não usar os agentes.
2. O termo tem **versão**. Quando a versão muda, a pessoa vê o termo de novo no próximo uso.
3. A pessoa pode **revogar** o consentimento nas Configurações. Com a revogação, o EconoMIA para de registrar os dados dela e oferece a exclusão (item 14, H1).
4. O aceite da **RN35** (ajudar a melhorar a leitura com os recortes) continua separado e opcional: não é condição para usar o EconoMIA.
5. Uma **página de transparência** ("Como usamos seus dados"), pública, sem login, lista o que é coletado, onde fica, por quanto tempo e com quem é compartilhado.

### Conteúdo do termo e da página

O texto final precisa da revisão da equipe e, se possível, de uma pessoa com conhecimento jurídico. O conteúdo mínimo:

| Dado | Finalidade | Onde fica | Por quanto tempo | Compartilhado com |
| --- | --- | --- | --- | --- |
| Perguntas e respostas, mascaradas (RN30) | Responder, medir a qualidade e melhorar o EconoMIA | Langfuse Cloud | Retenção do plano do Langfuse (conferir) | Langfuse (EUA) e, numa amostra, o LLM juiz (DeepSeek) |
| Foto do recibo | Ler os itens | Só durante a leitura | Descartada depois da leitura (RN15) | Ninguém |
| Itens, totais e gastos | Gasto do mês e diagnóstico | PostgreSQL no servidor da equipe | Até a pessoa excluir os dados | Ninguém |
| Código derivado da chave da NFC-e | Detectar recibo repetido | PostgreSQL | Até a pessoa excluir os dados | Ninguém |
| Avaliação da pessoa (👍/👎, motivo, comentário mascarado) | Melhorar as respostas e buscar receitas que faltam | PostgreSQL e Langfuse | Até a pessoa excluir os dados | Langfuse |
| Logs técnicos, sem o conteúdo das perguntas | Investigar erros e segurança | Loki, no servidor da equipe | 7 dias | Ninguém |
| Identificador anônimo do navegador | Ligar as conversas da mesma pessoa sem saber quem ela é | Navegador, PostgreSQL e Langfuse | Até a pessoa limpar o navegador ou excluir os dados | Langfuse |

Também no termo: quem é responsável pelo tratamento (a equipe do projeto acadêmico, com um contato), a base legal (consentimento, art. 7º, I), a transferência internacional (art. 33), os direitos do art. 18 e como exercê-los, e que o EconoMIA não substitui orientação nutricional, médica ou financeira profissional.

Os textos ficam em `docs/produto/termo-de-consentimento.md` e na tela, com a mesma versão.

### Regras de negócio

**Proposta de revisão da RN25** no modelo de domínio: "Antes do primeiro uso do EconoMIA, a pessoa aceita o termo de consentimento. O termo tem versão e informa os dados guardados, a finalidade, onde ficam, por quanto tempo e com quem são compartilhados, inclusive fora do Brasil. O aceite fica registrado com a versão e a data e pode ser revogado. Uma versão nova do termo pede um aceite novo."

### Entradas e saídas

- `GET /api/v1/termo-de-consentimento`: a versão atual e o texto.
- `POST /api/v1/consentimentos` com `X-Identificador-Anonimo` e `{"versao": "2026-12-10"}`: registra o aceite. `DELETE` revoga.
- **Migração `V4__consentimento.sql`:** `identificador`, `versao_do_termo`, `aceito_em`, `revogado_em`.
- As rotas dos agentes passam a responder `403` em Problem Details, com o link do termo, quando o identificador não tem aceite válido da versão atual. O frontend mostra o termo nesse caso.

---

## Fase 2: avaliação da pessoa (item 8, G3 e G4)

### Termo novo no domínio (aprovado em 10/12/2026)

Aprovado pela equipe. Entra no [modelo de domínio](../../docs/arquitetura/modelo-de-dominio.md):

| Termo | Definição | Nome no código |
| --- | --- | --- |
| Avaliação da pessoa | O que a pessoa achou de uma resposta: útil ou não útil, com um motivo e um comentário opcionais | `AvaliacaoDaPessoa` |
| Motivo da avaliação | `nao_encontrou_receita`, `resposta_errada`, `nao_respondeu`, `outro` | `MotivoDaAvaliacao` |

"Feedback" e "retorno" foram evitados: "retorno" já é o retorno da verificação ao Research ou ao Analysis.

### Comportamento esperado

1. Toda resposta do Miau-ricio, da verificação e do chat da Mia mostra 👍 e 👎.
2. No 👎, a tela oferece o motivo e um comentário curto (até 500 caracteres), os dois opcionais. Com o motivo `nao_encontrou_receita`, a tela pergunta "Qual receita você procurava?".
3. A pessoa pode mudar de ideia: vale a última avaliação dela para aquela resposta.
4. A avaliação vira:
   - um **score `avaliacao_da_pessoa`** (1 ou 0) no trace da resposta, no Langfuse, para os painéis e o monitor de deriva;
   - uma **linha no PostgreSQL**, para a curadoria e para o futuro script de extração de receitas, que roda sem depender do Langfuse.

### Entradas e saídas

**A resposta passa a ter um identificador.** As rotas `POST /api/v1/receitas/perguntas` e `POST /api/v1/verificacoes`, e o evento `fim` do SSE da conversa, ganham o campo `id_da_resposta`: o `trace_id` do Langfuse quando ele está ligado, ou um UUID v4 quando não está. A mudança é aditiva.

**Rota nova:**

```http
POST /api/v1/respostas/{id_da_resposta}/avaliacao
X-Identificador-Anonimo: <UUID v4 do navegador>

{"util": false, "motivo": "nao_encontrou_receita", "comentario": "receita de torta de chuchu"}
```

Resposta `204`. Erros em Problem Details: `422` para motivo desconhecido ou comentário longo demais; `404` quando o `id_da_resposta` não foi emitido pela API.

**Migração `V3__avaliacao_da_pessoa.sql`:**

| Coluna | Tipo | Observação |
| --- | --- | --- |
| `id` | UUID | |
| `id_da_resposta` | texto | Único junto com `pessoa` |
| `pessoa` | texto | Identificador anônimo do navegador, nunca nome ou e-mail |
| `agente` | texto | `miau-ricio`, `verificacao` ou `mia` |
| `pergunta` | texto | Mascarada (RN30) antes de gravar |
| `util` | booleano | |
| `motivo` | texto | Nulo quando `util` |
| `comentario` | texto | Mascarado (RN30) |
| `criada_em`, `atualizada_em` | timestamp | |

A API guarda por 24 horas no Redis a pergunta e o agente de cada `id_da_resposta` emitido. É de lá que a avaliação lê a pergunta, e é assim que um `id_da_resposta` desconhecido vira 404. Depois de 24 horas, a resposta não pode mais ser avaliada.

### Curadoria (G4)

Comando `poetry run python -m economia.receitas.cli curadoria --desde <data> --saida <pasta>`, que gera dois arquivos para revisão humana:

- `candidatos-regressao.json`: respostas com 👎 ou com fidelidade abaixo de 0,7, no formato das perguntas de avaliação, sem gabarito. A fidelidade vem das notas do juiz no Langfuse (ambiente `producao`, desde a mesma data); cada candidato diz de onde veio (`motivos` com `fidelidade_baixa` e a `nota`). Com `--sem-langfuse`, ou sem as chaves, a curadoria usa só as avaliações da pessoa. Uma pessoa revisa e escreve o gabarito antes de entrar no conjunto de avaliação.
- `pedidos-de-receita.json`: as perguntas e comentários com motivo `nao_encontrou_receita`, agrupados pelos ingredientes. É a entrada do futuro script de extração de receitas (RN26), que fica fora desta spec.

### Regras de negócio

- **RN30:** pergunta e comentário mascarados antes do Langfuse e do PostgreSQL; nenhum dado pessoal no score.
- **RN11:** um 👎 com `nao_encontrou_receita` numa resposta "não encontrei" não é erro do sistema: é um pedido de receita. A curadoria separa os dois casos.
- **RN01:** as taxas de 👍 e 👎 são calculadas pelo código.
- Uma avaliação por pessoa e resposta; a nova substitui a anterior.
- A rota nova segue o limite de requisições da fase 1 (60 por minuto, por pessoa e por IP).
- Só avalia quem tem o consentimento válido (H6).

## Fase 2c: integrações pedidas em 10/12/2026

### 👎 do Miau-ricio dispara o retreino (#179)

**Problema.** A avaliação da pessoa ia só para a curadoria, revisada à mão. A #179 criou a DAG `extracao_de_receitas` no Airflow, que recebe um **pedido de extração** com as lacunas da base. Falta ligar os dois: um 👎 numa receita é o sinal mais direto de uma lacuna.

**Comportamento esperado.**

1. Quando a pessoa marca 👎 numa resposta do Miau-ricio (pela tela de receitas ou pela Mia, quando ela chamou o Miau-ricio), a API grava a avaliação como antes e põe um job na fila `retreino` do worker RQ. A resposta da API não espera o job.
2. O job procura na pergunta e no comentário os alimentos da TACO (a função determinística `encontrar_alimentos`, a mesma da consulta nutricional) e monta o pedido de extração no formato da #179:

   ```json
   {"modo": "extrair", "motivo": ["avaliacao_negativa"],
    "lacunas": [{"alimentos": ["abobrinha", "chuchu"], "perguntas": 1,
                 "exemplos": ["Tem receita com chuchu e abobrinha?"]}]}
   ```

3. O job dispara a DAG pela API do Airflow 3 (`POST /auth/token` e `POST /api/v2/dags/extracao_de_receitas/dagRuns`) com o `dag_run_id` `avaliacao-<AAAAMMDD>-<hash dos alimentos>`. O mesmo grupo de alimentos no mesmo dia dá o mesmo id, e o Airflow responde 409: a DAG não roda duas vezes.
4. Sem alimento reconhecido, sem `AIRFLOW_URL` ou com o 👍, nada é disparado. O 👎 na verificação também não dispara.

**Regras.**

- **RN30:** a pergunta e o comentário já chegam mascarados (como estão gravados). O pedido não leva a pessoa, a conversa nem o `id_da_resposta`.
- **RN01:** a escolha dos alimentos e o id da execução são do código, nunca do LLM.
- **RN10:** o pedido só abre a busca. A receita só entra na base depois do PR de revisão da #179.
- O Airflow fora do ar não afeta a avaliação: o job falha no worker, com o log `retreino_falhou`, e a avaliação já está gravada.

**Configuração:** `AIRFLOW_URL` (ex.: `http://airflow:8080` no k3s), `AIRFLOW_USUARIO` (padrão `admin`), `AIRFLOW_SENHA` e `FILA_RETREINO` (padrão `retreino`). O worker passa a ouvir as filas `documentos` e `retreino`.

### Editar itens confirmados da nota

**Problema.** Na leitura do recibo, só os itens marcados ⚠️ (situação `a_confirmar`) mostravam as ações de revisão. Um item lido com confiança alta, mas com a descrição ou o valor errados, não tinha como ser corrigido.

**Comportamento esperado.** Todo item lido mostra o botão "✏️ Editar". Ele abre os mesmos campos da correção (descrição e valor). A revisão vai pela rota que já existe, `POST /api/v1/documentos/{id}/revisao`, com a ação `corrigir`. Os itens ⚠️ continuam com "Está certo", "Corrigir" e "Remover".

**Regras.** RN03: o valor corrigido passa a ter a origem `informado_pela_pessoa`. RN01: o total da nota é recalculado pelo código a partir dos itens. Uma nota já concluída pode ser revisada de novo: o gasto do mês é atualizado pelo `documento_id`, sem duplicar.

### Anexar a foto arrastando para a conversa

Na conversa da Mia, a pessoa pode arrastar a foto do recibo e soltar em qualquer ponto do chat, além de usar o clipe. Durante o arraste, o chat mostra "Solte a foto do recibo para anexar". A foto solta passa pelas mesmas conferências do clipe (formato e até 10 MB) e só é enviada quando a pessoa manda a mensagem. Com mais de um arquivo, vale o primeiro.

---

## Fase 3

### Item 5: índice versionado com alias (C1, C2, C3)

1. **C1:** SHA-256 de cada documento em `fontes.json`, com um teste que falha quando o hash não bate.
2. **C2:** o `indexar` grava o manifesto do índice (hash da base, modelo de embeddings, dimensões, parâmetros de fragmentação, commit, data) num JSON e nos metadados da coleção.
3. **C3:** a coleção passa a ter a versão no nome (`base_conhecimento_e5_<hash curto>`) e a API lê o alias `base_conhecimento_e5`. Promover é apontar o alias para a coleção nova; voltar atrás é apontar de volta. Comando `promover-indice <coleção>`.
4. Cada resultado da avaliação grava a coleção real por trás do alias (C4).

### Item 4: perfil versionado e promoção do prompt (E1, E2)

1. **E1:** `config/perfis/producao.toml` com o LLM, o contexto, a saída máxima, o modelo de embeddings, o limiar, o rótulo de cada prompt e as opções da resposta. A `Configuracao` lê o perfil, e as variáveis de ambiente continuam sobrepondo. A avaliação grava o perfil usado.
2. **E2:** comando `promover-prompt <agente>/<nome> <versão>`:
   1. roda o teste de contrato do prompt naquela versão;
   2. roda a avaliação com aprovação usando `<nome>@<versão>` contra a linha de base;
   3. só se passar, move o rótulo `production` no Langfuse (API `prompt_version`) e registra quem promoveu, a versão anterior e o resultado.
   - `--voltar` move o `production` de volta para a versão anterior, sem avaliação, para o caso de emergência do runbook.

---

## Fase 4

### Item 6: pipeline reproduzível (D1, D2)

- **D1:** comando `pipeline`, idempotente: conferir os dados → indexar numa coleção nova (pula se o hash da base for o mesmo) → avaliar com aprovação contra a linha de base → relatório em Markdown. Não promove nada.
- **D2:** workflow `Pipeline` no runner self-hosted, manual e semanal. No fim, abre um PR com o relatório e o manifesto, em vez de dar push direto. A promoção do índice é um passo humano, com `promover-indice`.

### Item 7: alerta que dispara a reavaliação (G2)

O workflow `Alerta do Langfuse`, além de abrir a issue, dispara o workflow `Avaliação` (`workflow_dispatch`) na `main` e comenta na issue o link da execução. Assim a issue já chega com a resposta à pergunta "a produção piorou ou foi só o tráfego?". O disparo é limitado a uma vez por hora, para um alerta repetido não encher a fila do runner.

### Item 2: monitor de deriva agendado (G1)

Workflow semanal (segunda de manhã) que roda `python -m economia.compartilhado.monitor_de_deriva` e abre uma issue com a label `llmops` quando algum sinal passa do limite.

| Sinal | Fonte | Compara |
| --- | --- | --- |
| Taxa de "não encontrei" | score `encontrou` | semana atual × semana anterior e × linha de base |
| Fonte citada | score `fonte_citada` | idem |
| Maior score de similaridade da pergunta (deriva das perguntas) | score novo `maior_score`, registrado em toda resposta | distribuição da semana × semana anterior |
| Fidelidade média | juiz, ambiente `producao` | idem |
| Taxa de 👎 | score `avaliacao_da_pessoa` | idem |
| Erros e latência p95 | score `erro`, observações | idem |

- Com menos de 30 respostas na semana, o monitor registra "amostra pequena" e não alerta.
- As contas são do código (RN01). Os limites são uma decisão da equipe, a registrar.
- O monitor lê só o ambiente `producao`.

---

## Item 14: governança (contínua)

- **H3, runbook** em `docs/processo/runbook.md`: Ollama fora, Qdrant fora, Redis fora, Langfuse fora, prompt ruim (`promover-prompt --voltar`), índice ruim (alias de volta), disco cheio e deploy falhou. Cada caso com o sintoma, como confirmar (logs e `/saude/dependencias`) e o que fazer.
- **H1, exclusão de dados (LGPD, art. 18):** comando que apaga, pelo identificador anônimo, os traces no Langfuse (`trace.delete_multiple`) e as avaliações da pessoa no PostgreSQL, com o passo a passo documentado.
- **Decisões pendentes:** revisar com a equipe as decisões de LLMOps em `docs/decisoes.md` marcadas "Sem justificativa" ou "Pendente". Registrar com a skill `registrar-decisao` as decisões de 10/12/2026 desta spec (tabela no topo) e as que ainda faltam: o formato do perfil (E1) e os limites do monitor de deriva (G1).
- **Modelo de domínio:** incluir `AvaliacaoDaPessoa` e `MotivoDaAvaliacao` e a revisão proposta da RN25.

## Atualização do documento de entrega

Quando **todas** as mudanças desta spec estiverem finalizadas, atualizar o documento de apoio da apresentação, [docs/semana-7/apresentacao-final.md](../../docs/semana-7/apresentacao-final.md), **na branch dele**, `docs/176-apresentacao-final` (issue #176). Esse documento **não** deve ser criado nem copiado nesta branch.

O que mudar lá:

- **Seção 4 (produção):** os logs com Grafana + Loki no k3s, o limite de requisições e a rota `/saude/dependencias`.
- **Seção 5 (monitoramento):** as duas regras do juiz (`producao` e `local`), o painel e os alertas do Grafana, o monitor de deriva, o alerta que dispara a reavaliação e a avaliação da pessoa como sinal.
- **Seção 5 (retreino):** a promoção do prompt com avaliação (`promover-prompt`), o índice com alias e o pipeline.
- **Seções 1 e 6:** a taxa de 👍 e 👎 como medida de sucesso vinda das pessoas, e a nova linha de base do CI com o `gemma3:12b`.
- **Seção 7 (perguntas da banca):** LGPD e consentimento, e "como detectam drift", que deixa de ser trabalho futuro.
- **Tabela de maturidade** (`docs/semana-3/maturidade-llmops.md`): marcar os itens desta spec, com a skill `atualizar-maturidade-llmops`.

## Fase 2b: conta da pessoa, e-mail, Google e histórico de conversas (pedido de 10/12/2026)

### Problema

O login do frontend é falso (`frontend/src/api/login-falso`): qualquer e-mail e senha entram, e nada fica guardado. Sem conta, a pessoa perde as conversas ao fechar a aba e não consegue guardar uma receita que gostou. A avaliação da pessoa e o futuro script de extração de receitas também ganham com respostas ligadas a uma conta.

### Comportamento esperado

1. **Cadastro com e-mail e senha.** A pessoa informa nome, e-mail e senha (mínimo de 8 caracteres). O EconoMIA cria a conta **não verificada** e manda um e-mail com um link de verificação, válido por 24 horas. Sem a verificação, o login é recusado com a mensagem "Confirme o seu e-mail" e a opção de reenviar o link.
2. **Verificação por e-mail.** O link chama a API, que marca a conta como verificada e leva a pessoa de volta ao site, com a mensagem de e-mail confirmado. Um link vencido ou já usado não verifica nada.
3. **Login com e-mail e senha.** Abre a sessão: token de acesso (JWT) de 15 minutos, na memória do navegador, e token de renovação de 7 dias, num cookie httpOnly, que troca a cada renovação. Sair apaga o token de renovação.
4. **Cadastro e login pelo Google.** O botão "Entrar com Google" (Google Identity Services) devolve um ID token, que a API confere: assinatura pelas chaves públicas do Google, emissor, público (o client ID do EconoMIA), validade e e-mail verificado. Na primeira vez, a conta é criada já verificada; se já existir conta com o mesmo e-mail, o Google é vinculado a ela.
5. **Mesma pessoa em todo lugar.** A conta guarda um identificador anônimo. No cadastro, a conta adota o identificador do navegador (os gastos e o consentimento de antes continuam com a pessoa). No login em outro aparelho, o navegador passa a usar o identificador da conta.
6. **Histórico de conversas por 3 dias.** Com a pessoa logada, cada pergunta ao Miau-ricio, verificação e mensagem à Mia é guardada com a resposta. A tela mostra as conversas dos últimos 3 dias; depois disso, elas são apagadas. A pessoa pode apagar o histórico antes.
7. **Baixar receita.** Toda resposta do Miau-ricio que encontrou uma receita, na conversa ou no histórico, tem o botão "Baixar receita", que gera um arquivo de texto com a pergunta, a resposta, os ingredientes que faltam e as fontes (RN10). O arquivo é montado no navegador, a partir do que a API já mandou.

### Termos do domínio (proposta)

| Termo | Definição | Nome no código |
| --- | --- | --- |
| Conta | Cadastro da pessoa: nome, e-mail, se o e-mail foi verificado, como ela entra (senha ou Google) e o identificador anônimo dela | `Conta` |
| Sessão | Acesso aberto de uma conta: token de acesso de 15 minutos e token de renovação de 7 dias | `Sessao` |
| Histórico de conversas | As perguntas e respostas da pessoa logada nos últimos 3 dias | `HistoricoDeConversas` |

### Regras

- **RN41 (proposta):** o histórico de conversas vale por 3 dias. Depois disso, as mensagens são apagadas. A pessoa pode apagar antes.
- **RN25:** o termo de consentimento passa a citar a conta (nome, e-mail, Google) e o histórico de 3 dias. Como a versão de 10/12 ainda não foi publicada, o texto muda sem mudar a versão.
- **Senha:** guardada só como hash `scrypt` com sal aleatório (biblioteca padrão do Python); nunca em log, Langfuse ou resposta.
- **Tokens:** o de acesso é um JWT HS256 assinado com `JWT_SEGREDO`; o de renovação e o de verificação são aleatórios e guardados só como hash no Redis, com validade.
- **Força bruta:** as rotas `/api/v1/auth` entram no limite menor de requisições (10 por minuto, H5).
- **Sem enumeração de contas:** o reenvio do link responde igual com ou sem conta.
- **Histórico só com login:** sem token de acesso válido, nada é guardado no histórico.

### Entradas e saídas

| Rota | O que faz |
| --- | --- |
| `POST /api/v1/auth/cadastro` | `{nome, email, senha}` → `201 {verificacao_pendente: true}` e o e-mail com o link |
| `GET /api/v1/auth/verificar-email?token=` | Verifica e redireciona para o frontend (`?email=verificado` ou `?email=link-invalido`) |
| `POST /api/v1/auth/reenviar-verificacao` | `{email}` → `202`, sempre |
| `POST /api/v1/auth/login` | `{email, senha}` → `Sessao` e o cookie de renovação; `403` sem e-mail verificado |
| `POST /api/v1/auth/google` | `{id_token}` → `Sessao` e o cookie de renovação |
| `POST /api/v1/auth/renovar` | Cookie de renovação → nova `Sessao` e novo cookie |
| `POST /api/v1/auth/sair` | Apaga o token de renovação e o cookie |
| `GET /api/v1/historico` | As conversas dos últimos 3 dias, da mais nova para a mais antiga (exige login) |
| `DELETE /api/v1/historico` | Apaga o histórico (exige login) |

A `Sessao` passa a trazer `pessoa.identificador`, que o frontend adota como identificador anônimo.

**Migrações:** `V5__conta.sql` e `V6__historico_de_conversas.sql`.

**Configuração:** `JWT_SEGREDO` (obrigatório fora do ambiente `local`), `URL_DO_FRONTEND`, `GOOGLE_CLIENT_ID`, `SMTP_HOST`, `SMTP_PORTA`, `SMTP_USUARIO`, `SMTP_SENHA` e `EMAIL_REMETENTE`. Sem SMTP no ambiente `local`, o link de verificação sai no log da API, para testar sem servidor de e-mail; fora do `local`, sem SMTP, o cadastro responde 503.

### Fora do escopo desta parte

- Recuperação de senha esquecida e troca de senha.
- Exclusão da conta pela tela (fica com o H1, exclusão de dados).
- Guardar a foto do recibo no histórico (RN15: a foto é descartada).

### Dependências

- **Google Cloud (pessoa da equipe):** criar o client ID OAuth do tipo "Web", com as origens do site local e da produção.
- **E-mail (pessoa da equipe):** um SMTP para a produção (por exemplo, uma conta de e-mail da equipe com senha de app).
- **Segredos da produção:** `JWT_SEGREDO`, `GOOGLE_CLIENT_ID` e os do SMTP no ambiente `producao` do GitHub, lidos pelo deploy.
- **Decisões a registrar:** login com Google (revê a decisão de 03/11/2026, que deixou o Google de fora) e o `cryptography` como dependência direta (conferência do token do Google).

## Fora do escopo

- O script de extração de receitas a partir dos pedidos (RN26): fica na DAG da #179. Esta spec entrega os pedidos organizados e o disparo pelo 👎 (fase 2c).
- Teste em produção (shadow ou canário), custo do juiz no Langfuse, calibração do juiz contra avaliação humana e o CD com pergunta de teste: os outros pontos de melhoria, para depois.
- Promoção automática de prompt ou índice sem uma pessoa.

## Critérios de aceitação

Cenários em `cenarios.feature`, a escrever na revisão desta spec, começando pela fase 1 e pela avaliação da pessoa.

## Dependências

- **Admin do repositório:** variável `AVALIACAO_NO_SERVIDOR` e check obrigatório (item 1).
- **Servidor:** nova linha de base com o `gemma3:12b`; rotação de logs do k3s; **aumento do armazenamento**, que a pessoa responsável pelo servidor vai fazer, antes de aplicar o Grafana + Loki na produção (F8).
- **Langfuse (pessoa da equipe):** filtros de ambiente no alerta e nos painéis (item 10).
- **Cloudflare (pessoa da equipe):** rota do Grafana no túnel, protegida pelo Cloudflare Access.
- **Revisão do termo de consentimento:** equipe e, se possível, alguém com conhecimento de LGPD.
- **Decisões a registrar:** listadas no item 14.
- **Spec 172** (demonstração de degradação): usa os mesmos scores e o filtro por ambiente.

## Riscos e limitações

- **Pouco tráfego real:** com poucas pessoas usando, o monitor de deriva e a taxa de 👎 têm amostras pequenas. Por isso o mínimo de 30 respostas.
- **Avaliação da pessoa é ruidosa:** um 👎 pode ser sobre o assunto, não sobre a resposta. A curadoria é sempre revisada por uma pessoa.
- **Comentário livre pode trazer dados pessoais** que o mascaramento não pega (nomes, por exemplo, H2). O limite de 500 caracteres e o aviso na tela reduzem, mas não eliminam.
- **Juiz no `local` com 100%** custa chamadas ao DeepSeek a cada teste manual; a amostra configurável controla isso.
- **Disco do servidor:** o Loki guarda os logs no próprio servidor, que tem pouco espaço livre (F8). A retenção de 7 dias e o volume pequeno precisam ser conferidos antes de aplicar.
- **O termo de consentimento não é parecer jurídico:** o texto é da equipe e deve ser revisado por alguém com conhecimento de LGPD antes de valer para pessoas de fora da equipe.
- **Bloquear sem consentimento muda o uso do EconoMIA:** a demonstração e os testes de ponta a ponta precisam aceitar o termo antes (o script da avaliação manda o aceite).
