---
name: atualizar-entrega
description: Mantém em dia o documento de entrega da última semana (hoje docs/semana-5/entrega-multimodal.md), com os diagramas de arquitetura, de fluxo de dados e de CI/CD. Use sempre que uma tarefa mexer em algo que esse documento descreve, mesmo que a pessoa não cite o documento - formatos aceitos (imagem, PDF, boleto), rotas da API, fluxo da Mia, do Recibaldo, do Miau-ricio ou do Cifrão, OCR, classificação de alimentos, revisão, gasto do mês, componentes do docker-compose ou do k8s, workers e filas, Airflow, Langfuse, LLM do Ollama, workflows do GitHub Actions, deploy, limitações e casos de falha.
---

# Atualizar o documento de entrega

O documento de entrega da última semana é o que a banca lê. Ele só serve se descrever o sistema como ele está. Documento atual: [docs/semana-5/entrega-multimodal.md](../../../docs/semana-5/entrega-multimodal.md). Quando uma entrega nova virar o documento da última semana (ex.: `docs/semana-6/...`), troque o caminho nesta skill e no CLAUDE.md.

## Quando usar

Em qualquer tarefa que mude algo que o documento descreve:

| Seção do documento | O que a dispara |
|---|---|
| 1. Modalidades e formatos | Tipos de arquivo aceitos ou lidos (PDF, boleto, HEIC), limites de tamanho, onde a entrada chega |
| 2. Arquitetura (diagrama e tabela de contextos) | Serviço novo ou removido no `docker-compose.yml` ou em `k8s/`, worker ou fila nova, banco, Airflow, Ollama, Langfuse, Cloudflare, contexto ou agente que ganha ou perde responsabilidade |
| 3. Fluxo de dados (diagramas de sequência e do worker) | Rotas em `src/economia/api/`, intenções da Mia (`conversa/dominio/intencao.py`), etapas do OCR, verificações, classificação de alimentos, revisão, eventos (`ExtracaoRevisada`), Cifrão, avaliação da pessoa, busca de receitas, retreino |
| 4. CI/CD (diagrama e tabela) | Qualquer arquivo em `.github/workflows/`, `.github/dependabot.yml`, `scripts/servidor/deploy.sh`, runners, regras de branch |
| 5. Exemplo | Mudança no formato da resposta ou da revisão que deixe o exemplo errado |
| 6 e 7. Limitações e falhas | Limitação resolvida, limitação nova, falha nova vista em teste ou na produção |
| 8. Como rodar | Comandos, serviços, rotas ou cabeçalhos da demo |
| 9. Evidências e testes | Evidências regravadas, contagem de testes ou cobertura |

## Passos

1. **Comparar** o que a tarefa mudou (`git diff` da branch contra a `develop`, mais o que não foi commitado) com cada seção da tabela acima.
2. **Avisar a pessoa antes de editar**, na resposta, com a lista do que falta no documento: "A mudança em X deixa desatualizado: seção 3 (diagrama de sequência não tem a rota Y), seção 6 (a limitação Z foi resolvida)". Se nada mudou para o documento, não diga nada.
3. **Editar o documento** na mesma branch e no mesmo PR da tarefa:
   - Diagramas em Mermaid (`flowchart` e `sequenceDiagram`), que o GitHub e o site já mostram. Nomes dos nós iguais aos do código e do modelo de domínio.
   - Conferir no código cada coisa citada (rota, fila, workflow, serviço) antes de escrever. Não descrever o que ainda não existe; o que está a caminho fica marcado (⬜, "ainda não", com a issue).
   - Atualizar a data de "atualizada em" no topo e citar a issue da mudança.
4. **Dizer na resposta final** quais seções foram alteradas.

## Regras

- Português, sem termos fora do modelo de domínio e sem o escopo antigo (supermercado, preços de produtos, promoções, encartes, lista de compras).
- Não apagar o histórico da entrega (evidências e números de 30/11): acrescentar ao lado, com a data.
- Se a mudança vier de outra tarefa e o documento já estiver certo, não mexer.
