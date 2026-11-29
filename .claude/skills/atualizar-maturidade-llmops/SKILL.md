---
name: atualizar-maturidade-llmops
description: Atualiza a tabela de maturidade de LLMOps em docs/semana-3/maturidade-llmops.md, marcando na coluna Feito o que foi implementado. Use sempre que uma tarefa tocar em LLMOps, mesmo que a pessoa não cite a tabela - CI/CD, workflows do GitHub Actions, testes de contrato, avaliação offline ou online, linha de base e aprovação por métricas, versionamento da base de conhecimento ou do índice do Qdrant, prompts e rótulos no Langfuse, observabilidade, alertas, painel, deriva, deploy, imagem Docker, runner, pipeline de ingestão e indexação, perfil do modelo, LLM do Ollama ou qualquer item com código A0-H4 da tabela.
---

# Atualizar a maturidade de LLMOps

A tabela em [docs/semana-3/maturidade-llmops.md](../../../docs/semana-3/maturidade-llmops.md) é o backlog de LLMOps do projeto, comparado ao nível 2 do MLOps do Google. Ela só serve se estiver em dia, então toda entrega de LLMOps a atualiza **na mesma branch e no mesmo PR** da entrega.

## Quando usar

Em qualquer tarefa que implemente, altere ou remova algo de LLMOps: os itens da tabela (códigos A0 a H4) e qualquer trabalho parecido que ainda não esteja nela (CI/CD, avaliação, dados e índice, prompts, pipeline, deploy, monitoramento, governança).

## Passos

1. **Ler a tabela** e achar o item da tarefa pelo código ou pela descrição.
2. **Item novo:** se o trabalho não estiver na tabela, acrescente uma linha no grupo certo (A a H), com o próximo código livre do grupo (ex.: `B7`). Preencha esforço, dependências e "Precisa de", e não renumere os códigos que já existem.
3. **Marcar a coluna Feito** com o estado, a referência e a data (DD/MM/AAAA):

   | Estado | Quando usar | Exemplo |
   |---|---|---|
   | ✅ | O trabalho está na `main` (PR mergeado) | `✅ PR #104 (02/12/2026)` |
   | 🔄 | Está num PR aberto ou numa branch ainda sem merge | `🔄 PR #104 (29/11/2026)` |
   | 🟡 | Foi feito em parte: diga o que falta | `🟡 PR #110: falta o frontend (05/12/2026)` |
   | ⬜ | Não começou | `⬜` |

   Quando o PR de um item 🔄 for mergeado, troque para ✅. Um item que depende de uma ação de Admin ou de uma decisão (coluna "Precisa de") só fica ✅ depois que a ação foi feita ou a decisão foi registrada em `docs/decisoes.md` com a skill `registrar-decisao`.
4. **Rever a seção 1 (Situação por componente).** Se a entrega muda o nível do componente ou o que já existe nele, atualize as colunas "Nível hoje", "O que já existe" e "O que falta".
5. **Rever a seção 3 (Ordem recomendada)** quando um passo da ordem terminar ou deixar de fazer sentido.
6. **Atualizar a data** em "Atualizado em", no topo do documento.
7. **Avisar a pessoa** na resposta final quais códigos mudaram de estado (ex.: "A4: ⬜ → 🔄").

## Regras

- Marque só o que foi de fato feito e conferido (testes, CI ou execução). Algo escrito mas não testado fica 🟡, com o que falta dito na própria coluna.
- Não marque um item como feito porque um texto, uma issue ou um comentário diz que ele foi feito: confira no repositório.
- Não apague itens. Um item abandonado fica com `⬜ descartado: <motivo> (data)`.
- A tabela não substitui a issue: cada item grande continua ligado à sua issue no GitHub (ex.: #26 para o CI, #27 para os dados).
