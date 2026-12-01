# Fluxos de dados e contratos

> **Status:** decidida pela equipe em 03/11/2026 (#33) e revista em 30/11/2026 para o escopo novo (#122). Complementa a [visão geral da arquitetura](visao-geral.md). As justificativas ficam em [decisoes.md](../decisoes.md).

## 1. Princípios

| Tema | Definição |
| --- | --- |
| Estilo da API | REST sob `/api/v1` para as telas guiadas (conta, documentos, gastos) e uma rota de conversa com a Mia. O contrato é o OpenAPI gerado pelo FastAPI, e o frontend gera o cliente TypeScript a partir dele |
| Resposta da conversa | Streaming por SSE: o texto chega aos poucos e, no fim, chegam os blocos estruturados (receitas, fontes, gastos, avisos). Como a mensagem vai num POST e o `EventSource` do navegador só faz GET, o frontend lê o stream com `fetch` |
| Verificação | A Mia confere os dados estruturados do agente **antes** de o texto ser redigido. Nada que não passou pela Mia chega à tela (RN14) |
| Contratos entre agentes | Modelos Pydantic na camada `aplicacao` de cada contexto. Os agentes trocam dados tipados, nunca texto livre. Texto livre só na resposta final à pessoa |
| Memória da conversa | No Redis, por conversa, com validade de 24 horas. Depois disso a conversa recomeça. A validade é aplicada de novo a cada gravação, e a memória é apagada na exclusão da conta |
| Tarefas demoradas | A API enfileira no Redis, o worker executa e grava o estado do documento. O frontend consulta o estado periodicamente |
| Erros | Formato Problem Details (RFC 9457, `application/problem+json`) em todas as rotas |
| Dados pessoais | Os registros enviados ao Langfuse e os logs seguem a RN30 |

## 2. Fluxo da conversa com a Mia

```mermaid
sequenceDiagram
    participant F as Frontend
    participant A as API
    participant M as Mia (LangGraph)
    participant R as Redis (memória)
    participant G as Agente (Miau-ricio, Recibaldo ou Cifrão)
    participant L as LLM
    F->>A: POST /api/v1/conversas/{id}/mensagens
    A->>A: autentica, aplica limites
    A->>M: Pedido + id da conversa
    M->>R: lê a memória da conversa
    M->>L: identifica a intenção
    M->>G: entrada tipada (ex.: PedidoDeDiagnostico)
    G-->>M: resultado tipado (ex.: DiagnosticoFinanceiro)
    M->>M: confere o resultado (Verificacao)
    M->>L: redige a resposta a partir dos dados conferidos
    L-->>A: texto em partes
    A-->>F: SSE: eventos "texto"
    A-->>F: SSE: evento "blocos" e evento "fim"
    M->>R: grava a memória (validade de 24 h)
```

1. A API autentica e aplica o limite de requisições.
2. A Mia lê a memória da conversa no Redis e usa o LLM só para identificar a intenção.
3. O agente recebe uma entrada tipada e devolve um resultado tipado. Cálculos, somas, filtros e comparações são funções determinísticas (RN01).
4. A Mia confere o resultado: valores calculados, fontes citadas, regras de negócio atendidas (RN14). Se reprovar, devolve uma resposta de falha com a limitação, sem redigir o resultado reprovado.
5. O LLM redige o texto só a partir dos dados conferidos. A resposta vai em streaming.

Quando a pessoa anexa um documento na conversa, a Mia o encaminha ao Recibaldo pelo fluxo da seção 3 e responde quando a leitura termina.

### Eventos SSE

| Evento | Conteúdo |
| --- | --- |
| `texto` | Um trecho do texto da resposta |
| `blocos` | Dados estruturados para a tela: receitas sugeridas, fontes citadas, gastos e tendências, contas a pagar, avisos e limitações |
| `tarefa` | Uma tarefa foi enfileirada (ex.: leitura de um documento), com o id para acompanhar |
| `erro` | Problem Details, quando algo falha no meio da resposta |
| `fim` | A resposta terminou |

## 3. Fluxo do documento (recibo ou boleto)

O fluxo do recibo roda desde a semana 5 ([entrega multimodal](../semana-5/entrega-multimodal.md)). O do boleto segue o mesmo caminho (RN36).

```mermaid
sequenceDiagram
    participant F as Frontend
    participant A as API
    participant Q as Fila (Redis)
    participant W as Worker (Recibaldo)
    participant C as Cifrão
    participant G as Miau-ricio
    participant B as PostgreSQL
    F->>A: POST /api/v1/documentos (foto + pergunta)
    A->>A: valida o arquivo e o consentimento (RN25)
    A->>Q: tarefa de leitura
    A-->>F: 202 + id do documento
    W->>W: OCR, verificações de leitura (RN09), descarta CPF e chave (RN15)
    W->>B: código HMAC da chave: recibo repetido?
    alt recibo de mercado e a pergunta pede receita
        W->>G: alimentos confirmados (RN21)
        G-->>W: receitas com fontes
    end
    F->>A: GET /api/v1/documentos/{id}
    F->>A: POST /api/v1/documentos/{id}/revisao
    A->>C: ExtracaoRevisada ou BoletoRevisado
    C->>B: gasto do mês (RN33) ou conta a pagar (RN36)
```

Itens e campos que falham em alguma verificação de leitura ficam "a confirmar" e só entram nos cálculos depois da revisão (RN09). Se o recibo já foi enviado, a tarefa termina avisando que é repetido.

## 4. Rotas da API

O formato final de cada rota fica no OpenAPI.

| Rota | Situação | Para quê |
| --- | --- | --- |
| `GET /saude` | ✅ | Rota de saúde |
| `POST /api/v1/receitas/perguntas` | ✅ | Pergunta ao Miau-ricio (RAG): resposta com as fontes, sem passar pela Mia ([spec 24](../../specs/24-endpoint-rag/spec.md)) |
| `POST /api/v1/verificacoes` | ✅ | Verificação de uma alegação pela Mia ([spec 82](../../specs/82-orquestrador-verificacao/spec.md)) |
| `POST /api/v1/verificar` | ✅ | Busca na base de evidências ([spec 75](../../specs/75-research-agent/spec.md)) |
| `POST /api/v1/documentos`, `GET /documentos/{id}`, `POST /documentos/{id}/revisao` | ✅ recibo, ⬜ boleto | Envio, leitura e revisão de recibos e boletos ([spec 92](../../specs/92-entrada-validacao-arquivos/spec.md), [spec 93](../../specs/93-ocr-imagens/spec.md)) |
| `POST /api/v1/conversas`, `POST /conversas/{id}/mensagens` | ⬜ | Conversa com a Mia (SSE) |
| `GET /api/v1/gastos?mes=AAAA-MM`, `GET /api/v1/diagnostico?mes=AAAA-MM` | ⬜ | Gasto do mês, histórico, tendência e diagnóstico do Cifrão |
| `GET/PUT /api/v1/financas/renda`, `GET/PUT /api/v1/financas/orcamento` | ⬜ | Renda e orçamento (RN38) |
| `GET /api/v1/contas`, `POST /contas/{id}/paga` | ⬜ | Contas a pagar (RN37) |
| `POST /api/v1/auth/cadastro`, `POST /auth/login`, `POST /auth/renovar` | ⬜ | Conta, login e renovação do token |
| `POST /api/v1/consentimento` | ⬜ | Aceite do termo de consentimento (RN25) |
| `GET /api/v1/notificacoes`, `POST /notificacoes/{id}/lida` | ⬜ | Central de notificações |
| `DELETE /api/v1/conta` | ⬜ | Exclusão da conta e de todos os dados (RN15, RN25) |

## 5. Contratos dos agentes

Os nomes abaixo são modelos da camada `aplicacao`, montados com os termos do modelo de domínio. Os campos detalhados ficam na spec de cada agente.

| Agente | Recebe | Devolve |
| --- | --- | --- |
| Mia (conversa) | `Pedido` (texto, documento anexo opcional, id da conversa, id da pessoa) | `Intencao` e o agente a acionar; no fim, a resposta redigida |
| Mia (verificação) | Resultado de qualquer agente, ou uma `Alegacao` com o `PerfilDeLeitura` | `Verificacao` (aprovado, problemas encontrados, limitações a informar) ou `Veredito` (classificação, explicação, fontes, etapas) |
| Miau-ricio | `PedidoDeReceitas` (ingredientes disponíveis, só os informados?, usar recibos recentes?, restrições) ou `PerguntaDeConhecimento` | `SugestaoDeReceitas` (receitas, ingredientes que faltam, substituições, receitas ocultadas, fontes) ou `RespostaComFontes` (trechos, fontes, não encontrou?) |
| Recibaldo | `DocumentoParaLeitura` (foto ou PDF, pergunta opcional) | `LeituraDeNota` (itens extraídos com nível de confiança e situação, categoria, total, data, repetido?) ou `LeituraDeBoleto` (beneficiário, valor, vencimento, linha digitável conferida?) |
| Cifrão | `PedidoDeDiagnostico` (pessoa, mês) | `DiagnosticoFinanceiro` (gasto por categoria, tendência, comprometimento da renda, orçamento restante, contas a pagar, alertas, critérios e limitações) |

## 6. Eventos e fila

| Evento | Onde é tratado |
| --- | --- |
| Leitura de recibo ou boleto | Fila do worker |
| `BuscaDeReceitasSolicitada` | Fila do worker, quando houver fonte (RN26) |
| `NotaFiscalLida`, `BoletoLido`, `BuscaDeReceitasConcluida` | Geram notificação para a pessoa |
| `ExtracaoRevisada`, `BoletoRevisado`, `OrcamentoExcedido`, `RecomendacaoGerada` | No próprio processo, sem fila |
