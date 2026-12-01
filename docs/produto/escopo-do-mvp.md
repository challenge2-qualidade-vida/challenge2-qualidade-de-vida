# Escopo do MVP e priorização

> **Status:** revisto em 30/11/2026 para o escopo novo (#122). A priorização anterior, de 03/11/2026, tinha supermercado, preços dos mercados e lista de compras, que saíram do projeto. A justificativa está em [decisoes.md](../decisoes.md).

## O EconoMIA em uma frase

A pessoa conversa com a **Mia**, envia os recibos e boletos para o **Recibaldo**, entende para onde vai o dinheiro com o **Cifrão** e aproveita o que comprou com as receitas do **Miau-ricio**.

## Critérios

- **Dificuldade de implementar:** esforço, dependências e riscos técnicos.
- **Entregável da semana:** qual entrega do roadmap a funcionalidade atende.
- **Impacto na solução:** quanto ela resolve o problema da pessoa e demonstra o EconoMIA.

Escala: baixa, média, alta.

## Tabela de priorização

| Prioridade | Funcionalidade | Agente | Dificuldade | Semana do roadmap | Impacto | Situação |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Receitas e perguntas sobre alimentação (RAG) | Miau-ricio | Média | 2 e 3 | Alto: primeiro componente integrado | ✅ Feito ([spec 15](../../specs/15-rag-receitas/spec.md), [spec 24](../../specs/24-endpoint-rag/spec.md)) |
| 2 | Verificação de alegações sobre alimentação | Mia | Média | 4 (multiagente) | Médio: demonstra o sistema multiagente com evidências | ✅ Feito ([spec 82](../../specs/82-orquestrador-verificacao/spec.md)) |
| 3 | Leitura de recibos por foto, com revisão, categoria e receitas com os alimentos | Recibaldo | Alta | 5 (multimodal) | Alto: alimenta o Cifrão e o Miau-ricio | ✅ Feito para fotos ([spec 93](../../specs/93-ocr-imagens/spec.md)); PDF pendente (#94) |
| 4 | Gasto do mês por categoria, histórico e tendência | Cifrão | Média: somas e comparações determinísticas (RN33, RN39) | 6 (integração) | Alto: é o diagnóstico que a pessoa vê | 🟡 Gasto do mês gravado; falta o contexto `financas`, o histórico e a tela |
| 5 | Chat da Mia que aciona os agentes e confere as respostas | Mia | Média: LangGraph, memória, streaming | 6 (integração) | Alto: é a cara do produto | ⬜ A fazer |
| 6 | Leitura de boletos e contas a pagar | Recibaldo e Cifrão | Média: linha digitável com dígitos verificadores (RN36, RN37) | 6 (integração) | Médio | ⬜ A fazer, com pontos a definir no modelo de domínio |
| 7 | Renda, orçamento e diagnóstico em texto | Cifrão | Média: cálculos determinísticos e texto conferido pela Mia (RN38, RN40) | 6 e 7 | Alto | ⬜ A fazer |
| — | Informação nutricional pela TACO (consulta estruturada, por alimento) | Miau-ricio | Média: busca do alimento e valores da tabela, sem o LLM (RN01, RN12) | 5 e 6 | Médio: corrige os valores errados que o RAG dava | 🟡 Em revisão ([spec 22](../../specs/22-taco-consulta-estruturada/spec.md)); a estimativa por receita continua fora |
| — | Interação por voz | Mia | Alta | — | Baixo | Fora do MVP |
| — | Despensa com validade | Miau-ricio | — | — | — | Cortada (princípio de usabilidade) |

Saíram do projeto em 30/11/2026: preços dos mercados, leitura de encartes, promoções e ofertas, integração com o iFood, histórico de preços de produtos, custo de deslocamento, fontes de salvaguarda e o planejador de compras com lista e ajuste ao orçamento.

As regras de cada funcionalidade estão no [modelo de domínio](../arquitetura/modelo-de-dominio.md).

## A fazer

- [ ] Escrever as specs do Cifrão (gasto do mês, histórico e tendência; renda, orçamento e diagnóstico) e do chat da Mia.
- [ ] Definir os pontos em aberto de boletos e finanças (seção "Finanças e boletos: a definir" do modelo de domínio).
- [ ] Reescrever os **requisitos funcionais** e **não funcionais** a partir deste escopo.
- [ ] Desenhar o **diagrama de fluxo de usuário** de cada agente: Mia, Miau-ricio, Recibaldo e Cifrão.
