# Apresentação final: respostas aos critérios da banca

Documento de apoio da apresentação final (issue #176). Para cada critério da rubrica, traz a resposta, os diagramas e os números que a sustentam, com o link para o documento de origem. Os slides saem daqui: [EconoMIA-apresentacao-final.pptx](EconoMIA-apresentacao-final.pptx).

| Item | Valor |
| --- | --- |
| Data | 15/12/2026 (Turma 2) |
| Tempo | 15 minutos de apresentação e 10 de perguntas |
| Envio dos slides aos mentores | até sexta-feira, 11/12/2026 |
| Computador | da organização: levar os slides finais e a demonstração gravada, sem depender das nossas máquinas |

## Roteiro de 15 minutos (proposta)

| Bloco | Tempo | Critério | Quem fala (a definir pela equipe) |
| --- | --- | --- | --- |
| Problema, público e proposta | 2 min | 1 | |
| Arquitetura e papel do ML e do LLM | 3 min | 2 | |
| Demonstração (vídeo ou prints, com os casos de erro) | 3 min | 3 | |
| Produção, CI/CD e custos | 2 min | 4 | |
| Monitoramento, drift e atualização | 2 min | 5 | |
| Resultados e limitações | 2,5 min | 6 | |
| Fechamento | 0,5 min | 8 | |

Cada integrante apresenta um bloco e responde às perguntas do tema dele (seção 7). Ensaiar com cronômetro: o bloco de resultados é o que mais costuma estourar.

---

## 1. Problema e proposta

### Problema

Comida pesa no orçamento e pesa mais para quem ganha menos. As famílias já tentam economizar, mas de forma manual e fragmentada: anotam gastos, guardam notas e procuram receitas em lugares diferentes. Parte do que se compra acaba desperdiçado.

| Evidência | Fonte |
| --- | --- |
| Famílias com até 2 salários mínimos gastam 22% do orçamento com alimentação; as com mais de 25 SM, 7,6% | IBGE, POF 2017-2018 |
| Cesta básica de Brasília em jul/2026: R$ 747,10, ou 49,83% do salário mínimo líquido | DIEESE |
| ~82% das famílias endividadas em mai/2026, recorde da série | CNC/PEIC |
| Cada família brasileira desperdiça em média 128 kg de alimentos por ano, mais de R$ 1.000 (valores de 2018) | Embrapa/FGV |

Fonte completa: [análise de viabilidade](../semana-1/analise-viabilidade-e-justificativa-v2.md), seção 1.

### Proposta

O **EconoMIA** é um assistente de finanças pessoais e alimentação, com quatro agentes:

| Agente | Papel |
| --- | --- |
| **Mia** | O chatbot: conversa, aciona os outros agentes, confere as respostas e verifica alegações sobre alimentação |
| **Miau-ricio** | Receitas e perguntas sobre alimentação, com RAG sobre fontes oficiais |
| **Recibaldo** | Lê a foto do recibo (nota fiscal), registra o gasto e sugere receitas com o que foi comprado |
| **Cifrão** | Diagnóstico financeiro: gasto do mês por categoria (em andamento) |

Em 30/11/2026 o escopo foi revisto (#122): saíram os preços de supermercado, promoções e lista de compras, porque dependiam de dados de preço que não conseguimos obter de forma confiável. Vale contar isso à banca como decisão consciente, não como corte silencioso.

### Público-alvo

Pessoas responsáveis pelas compras e pelo orçamento da casa, de renda média e baixa, no DF. Na pesquisa da semana 1, com 18 participantes do DF ([personas](../semana-1/personas.md)):

- 83% preferem aplicativo no celular (por isso a web é responsiva);
- 72% relataram falta de tempo;
- 56% têm interesse em receitas com os ingredientes que já têm.

As três personas (Lucas, o economizador sem tempo; Mariana, a responsável pelo abastecimento; Alex, o consumidor criterioso) estão no mesmo documento.

### Critérios de sucesso

Os critérios da semana 1 foram escritos para o escopo antigo. A tabela mostra como cada um foi medido no escopo atual:

| Critério da semana 1 | Como medimos hoje | Meta | Resultado |
| --- | --- | --- | --- |
| Acurácia do OCR das notas > 90% | Benchmark com 31 fotos anotadas: total, data, descrição e valor dos itens | > 90% | docTR: total 100%, data 96%, descrição 95%, valor 99% ✅ |
| Fidelidade do RAG > 85% | LLM juiz (fidelidade, 0 a 1) e fonte esperada citada | > 0,85 | Fonte esperada: 82% com o `gemma3:12b` 🟡; o juiz ainda não tem uma rodada completa |
| RAG mais preciso que o LLM puro | LLM puro × RAG em 5 modelos, 67 perguntas | RAG melhor | RAG recusou 90–100% das perguntas sem resposta na base; o puro respondeu 40% delas ✅ |
| Fluxos multiagente sem falha > 95% | Verificação de alegações: casos concluídos | > 95% | 15/15 concluídos; classificação correta em 87% ✅ (conclusão) e 🟡 (acerto) |
| Comportamento correto do assistente | Acurácia do comportamento (responder, recusar, avisar preço) | sem meta na semana 1 | 94% com o `gemma3:12b` ✅ |
| Redução de 20% no desperdício | Precisa de uso real | 20% | Não medido: não há usuários reais (limitação) |

### Por que ML e LLM, e não regras fixas

| Tarefa | Por que não regra fixa ou busca simples | O que usamos |
| --- | --- | --- |
| Ler a foto do recibo | Fotos tortas, amassadas, de layouts diferentes | **ML:** OCR (docTR, RapidOCR) |
| Achar o trecho certo para a pergunta | A pessoa pergunta com outras palavras e em outro idioma ("bolo de cenoura" × receita em inglês) | **ML:** embeddings `multilingual-e5-base` e busca por similaridade |
| Redigir a resposta em linguagem natural, citando as fontes | Combinar trechos diferentes numa resposta legível | **LLM:** `gemma3:12b` |
| Entender o pedido e extrair os ingredientes | Linguagem livre ("tenho arroz, ovo e um resto de frango") | **LLM**, com saída JSON conferida pelo código |
| Somas, totais, gasto do mês, fontes citadas | **Aqui é regra fixa de propósito** (RN01): o LLM nunca calcula | Código determinístico, com testes |

Uma busca por palavra-chave não resolve a pergunta entre idiomas nem a paráfrase: na avaliação, as receitas em outro idioma saíram de 0/5 para 4/5 só com a troca do LLM, com a mesma busca semântica.

### Impacto esperado

- **Tempo:** a nota vira gasto registrado e sugestão de receita com uma foto, sem digitar item por item.
- **Desperdício:** receitas com o que já foi comprado atacam os 128 kg/ano por família. A meta de reduzir 20% é uma hipótese, que precisa de piloto com usuários reais.
- **Confiança:** toda resposta cita a fonte (Guia Alimentar, Embrapa, TACO) e diz quando não sabe (RN10 e RN11).

---

## 2. Arquitetura da solução

### Diagrama de componentes

```mermaid
flowchart LR
    Pessoa((Pessoa)) --> Front[Frontend<br/>React + Vite]
    Front -->|HTTPS| CF[Cloudflare Tunnel]
    CF --> API[API FastAPI]
    API --> Mia[Mia<br/>LangGraph]
    Mia --> Miau[Miau-ricio<br/>RAG]
    Mia --> Verif[Verificação<br/>Research → Analysis →<br/>Validation → Communication]
    API -->|enfileira| Redis[(Redis)]
    Redis --> Worker[Worker RQ<br/>Recibaldo]
    Worker --> OCR[docTR + RapidOCR]
    Miau --> Qdrant[(Qdrant)]
    Verif --> Qdrant
    Miau --> Ollama[Ollama<br/>gemma3:12b, GPU]
    Verif --> Ollama
    Worker --> Ollama
    Worker --> PG[(PostgreSQL<br/>gasto do mês)]
    API -.->|traces mascarados| LF[Langfuse Cloud<br/>prompts, traces, juiz, alertas]
    Worker -.-> LF
```

Um monolito modular: um backend em Python, com um módulo por contexto (`receitas`, `verificacao`, `pesquisa_evidencias`, `leitura_documentos`, `financas`, `conversa`), de onde saem dois processos, a API e o worker. Detalhes em [visão geral da arquitetura](../arquitetura/visao-geral.md).

### Onde é ML e onde é LLM

```mermaid
flowchart TB
    subgraph ML["ML (modelos pré-treinados, sem geração)"]
        E5[Embeddings e5<br/>pergunta e trechos]
        SIM[Similaridade cosseno<br/>e limiar 0,845]
        DOCTR[OCR docTR / RapidOCR<br/>com confiança por palavra]
    end
    subgraph LLM["LLM (gemma3:12b no Ollama)"]
        RED[Redação da resposta<br/>com os trechos citados]
        EXT[Extração dos ingredientes<br/>da pergunta, em JSON]
        ANA[Análise e redação<br/>do veredito da verificação]
        ORG[Organização do texto do OCR<br/>quando as regras não fecham a conta]
    end
    subgraph JUIZ["LLM juiz (DeepSeek, no Langfuse)"]
        J[Fidelidade, relevância<br/>e veredito]
    end
    subgraph COD["Código determinístico (RN01)"]
        C1[Fontes citadas, somas, totais,<br/>gasto do mês, roteamento do grafo]
    end
    E5 --> SIM --> RED
    DOCTR --> ORG --> C1
    RED --> C1
    RED -.-> J
```

### Fluxo de dados: pergunta ao Miau-ricio

```mermaid
sequenceDiagram
    actor P as Pessoa
    participant F as Frontend
    participant A as API
    participant R as ResponderPergunta
    participant Q as Qdrant
    participant O as Ollama
    participant L as Langfuse
    P->>F: "O que faço com arroz e ovo?"
    F->>A: POST /api/v1/receitas/perguntas
    A->>R: pergunta
    R->>R: pergunta de preço? (RN04)
    R->>O: extrai os ingredientes (JSON)
    R->>Q: top-5 + busca por ingrediente (e5)
    alt nenhum trecho acima do limiar
        R-->>A: "não encontrei" (RN11)
    else trechos acima do limiar
        R->>O: redige com os trechos numerados (JSON)
        R->>R: fontes e ingredientes que faltam montados pelo código (RN10)
    end
    A-->>F: resposta, fontes e trechos
    A-)L: trace mascarado (RN30) e scores
```

### Fluxo de dados: foto do recibo

```mermaid
flowchart LR
    Foto[Foto + pergunta] --> API[POST /api/v1/documentos]
    API -->|valida e enfileira| Fila[(Redis)]
    Fila --> W[Worker]
    W --> OCR[docTR<br/>testa 0°, 90°, 180°, 270°]
    OCR -->|confiança < 0,75| Ilegivel[foto ilegível:<br/>envie outra]
    OCR --> Regras[Regras NFC-e:<br/>itens, CNPJ, total]
    Regras -->|soma não fecha| Fallback[RapidOCR, depois LLM<br/>o código confere a conta]
    Regras --> Conf[Verificações:<br/>confiança < 0,90,<br/>qtd × preço ≠ valor]
    Fallback --> Conf
    Conf -->|pendências| Revisao[Pessoa revisa os itens]
    Conf -->|sem pendências| Gasto[(Gasto do mês<br/>PostgreSQL)]
    Revisao --> Gasto
    Conf --> Receita[Itens de alimento → Miau-ricio]
```

Detalhes em [entrega multimodal](../semana-5/entrega-multimodal.md).

### Decisões arquiteturais e alternativas

Todas registradas em [decisoes.md](../decisoes.md), com alternativas, justificativa e validação.

| Decisão | Alternativas consideradas | Por quê |
| --- | --- | --- |
| Monolito modular | Um serviço por agente | 5 pessoas e 7 semanas: um deploy, um CI, chamadas sem rede. Os módulos permitem separar depois (Fowler, *MonolithFirst*) |
| LLM local pelo Ollama, também em produção | API de um provedor; híbrido | Servidor próprio com GPU, sem custo por token, dados das notas não saem da máquina |
| `gemma3:12b` em produção | `qwen2.5:7b`; modelos de 27B | 94% × 64% de acurácia no mesmo caminho; os de 27B não cabem na GPU e são 4 a 8 vezes mais lentos |
| RAG com resposta estruturada e fontes montadas pelo código | LLM puro; texto livre | O LLM puro respondeu 40% das perguntas sem base; a resposta estruturada subiu a acurácia de 40% para 91–93% |
| Embeddings `multilingual-e5-base` | `qwen3-embedding:4b` | Português e inglês na mesma base; roda na CPU |
| Qdrant | pgvector; Chroma | Filtros por metadados na busca; uma coleção por modelo |
| docTR + RapidOCR, na CPU | Tesseract, PaddleOCR, EasyOCR, modelos de visão | Melhor leitura no benchmark; o modelo de visão inventou um cupom inteiro numa foto ilegível |
| LangGraph | CrewAI; chamadas diretas | Fluxo explícito com retornos; o código decide o caminho, não o LLM |
| Langfuse Cloud | LangSmith; MLflow; self-hosted | Prompts, traces, datasets, juiz e alertas num só lugar, no plano gratuito |
| k3s de nó único + Cloudflare Tunnel | Docker Compose em VM do Azure; Caddy | A VM de estudante não tem GPU; o túnel publica sem abrir portas |
| Prompts só no Langfuse, por rótulo | Arquivos no repositório | Trocar o prompt sem deploy; rollback é mover o rótulo |

---

## 3. Demonstração

**Fluxo principal a mostrar:** foto da nota de mercado → itens lidos e revisados → gasto do mês → receitas com os alimentos da nota → pergunta ao Miau-ricio com as fontes → verificação de uma alegação pela Mia.

| Caso | O que mostra | Evidência |
| --- | --- | --- |
| Nota de mercado | Leitura, revisão, gasto do mês e receitas | [`1_mercado_*`](../semana-5/evidencias/) |
| Nota de farmácia com chocolate | Categoria da nota e confirmação do alimento | `2_farmacia_chocolate_*` |
| Farmácia sem alimento | "Não encontrei itens para receita" | `3_farmacia_sem_alimento_resultado.json` |
| Foto ilegível | Recusa com pedido de nova foto, sem inventar | `4_foto_ilegivel_resultado.json` |
| Pergunta sem resposta na base | "Não encontrei" (RN11) | tela de perguntas |
| Pergunta de preço | Aviso de que o EconoMIA não dá preço atual (RN04) | tela de perguntas |
| Ollama fora do ar | 503 com mensagem clara; volta sem reiniciar a API | spec 172 (#172) |

**Formato:** como a apresentação roda no computador da organização, a demonstração vai **gravada em vídeo**, com prints de reserva dentro dos slides. Ao vivo, só se houver internet e a produção estiver no ar (`https://economia.pedrolucasdourado.stream`).

---

## 4. Produção, automação e custos

### Deploy e containers

```mermaid
flowchart LR
    Dev[PR na develop] --> CI[CI no GitHub:<br/>ruff, import-linter,<br/>pytest com cobertura ≥ 89%,<br/>frontend, docker build, Trivy]
    Dev --> Aval[Avaliação com aprovação<br/>runner self-hosted:<br/>67 perguntas + 15 alegações<br/>× linha de base]
    CI --> Merge[merge develop → main]
    Aval --> Merge
    Merge --> Runner[Runner de deploy<br/>no servidor, com trava]
    Runner --> Build[build das imagens<br/>no servidor]
    Build --> K3s[k3s: migrações Flyway,<br/>API, worker, frontend]
    K3s --> Saude{/saude ok?}
    Saude -->|não| Rollback[kubectl rollout undo]
    Saude -->|sim| Prod[Produção no ar<br/>via Cloudflare Tunnel]
```

- **Containers:** uma imagem do backend serve a API e o worker; o frontend é uma imagem nginx. No k3s rodam também PostgreSQL, Redis e Qdrant (`k8s/dados/`), com HPA na API e no worker. O Ollama roda direto na máquina, para usar a GPU.
- **CI:** workflow `CI` em todo PR (lint, contratos de arquitetura, testes com cobertura mínima de 89%, build e varredura da imagem), contratos dos prompts do Langfuse todo dia e Dependabot.
- **CD:** a `main` é a branch do deploy. Os PRs vão para a `develop`, e só a `develop` entra na `main`. O deploy roda num runner self-hosted só de deploy, com uma trava que recusa qualquer outro job, e volta à versão anterior se o `/saude` falhar.
- **Avaliação contínua:** o workflow `Avaliação` roda o RAG e a verificação no servidor (que tem GPU, Ollama e Qdrant) e barra o PR que piora as métricas além dos limites.

### Arquitetura operacional

| Escolha | Por quê |
| --- | --- |
| Servidor próprio (16 threads, 60 GB de RAM, GPU Radeon RX 9060 XT 16 GB) | A VM de estudante do Azure não tem GPU (cota zero na série N) |
| k3s de nó único | Rollout, rollback e HPA sem a complexidade de um cluster |
| Cloudflare Tunnel | HTTPS e domínio sem abrir portas no roteador |
| Dois ambientes: local e produção | Pouco disco no servidor para um ambiente a mais |
| Langfuse Cloud fora do servidor | Observabilidade continua de pé mesmo com o servidor fora |

### Custos

**Medido no Langfuse** (avaliação de 04/12/2026, `gemma3:12b`): cada requisição usa em média **3,4 mil tokens de entrada e 210 de saída**, somando as chamadas ao LLM de uma pergunta ou alegação.

| Item | Custo hoje | Observação |
| --- | --- | --- |
| LLM de produção (`gemma3:12b` no Ollama) | R$ 0 por token | Custo é a energia e o hardware do servidor |
| Servidor (energia) | **a preencher:** consumo médio em W × 24 h × 30 × tarifa | Medir com o servidor em uso |
| Langfuse Cloud | R$ 0 (plano Hobby) | Limite de 2 alertas e de eventos por mês |
| LLM juiz (DeepSeek) | **a preencher** com a fatura | ~149 chamadas e ~276 mil tokens por avaliação de ponta a ponta completa; 20% do tráfego real |
| Domínio e Cloudflare | **a preencher** (domínio); túnel gratuito | |
| GitHub Actions | R$ 0 | Os jobs pesados rodam no runner self-hosted |

**Comparação com uma API paga:** custo por mês = perguntas por mês × (3.400 × preço por token de entrada + 210 × preço por token de saída). Preencher com a tabela do provedor na data da apresentação. O ponto para a banca: com poucas perguntas, a API paga sai mais barata que o servidor; o servidor próprio compensa pela privacidade das notas fiscais (que não saem da máquina) e por já existir na equipe.

### Construir × comprar

| Peça | Decisão | Por quê |
| --- | --- | --- |
| LLM | **Comprar pronto** (modelo aberto) e rodar local | Treinar está fora do alcance; a API paga mandaria as notas para fora |
| OCR | **Comprar pronto** (docTR, RapidOCR, Apache 2.0) | Sete motores comparados; nenhum treino próprio |
| Regras da NFC-e, verificações de leitura, cálculos | **Construir** | É o que garante RN01: o LLM não calcula |
| Observabilidade | **Comprar** (Langfuse Cloud gratuito) | Montar traces, juiz e alertas do zero não cabia no prazo |
| Orquestração de pipelines | **Comprar** (Airflow 3 no k3s, decisão de 10/12/2026) | O retreino da base (busca, extração, reindexação, avaliação e canário) roda por dias, com novas tentativas e agenda; o CI segue no GitHub Actions |
| Versionamento de dados | **Comprar** (DVC com remoto no DagsHub) | Cada coleção do Qdrant fica ligada a uma versão dos dados, que dá para recriar com `dvc pull` |
| Login | **Construir** (e-mail e senha com JWT) | Os dados pessoais ficam só no nosso banco |

### Batch × online

- **Online:** a pergunta ao Miau-ricio e a verificação de alegações. A pessoa espera a resposta: 5,9 s em média nas receitas e 14,5 s na verificação, no servidor.
- **Batch (assíncrono no worker):** a leitura do recibo. O OCR com fallback leva de segundos a mais de um minuto, então a API enfileira e o frontend consulta o status.
- **Batch (agendado ou manual):** indexação da base, avaliação com aprovação, avaliação de ponta a ponta, contratos dos prompts e a esteira do retreino no Airflow (de hora em hora a base, todo dia o canário).

---

## 5. Monitoramento, drift e retreino

### Logs, métricas e alertas

| Sinal | Onde | Como |
| --- | --- | --- |
| Trace de cada pergunta e geração | Langfuse | Pergunta, trechos, resposta, versão do prompt, tokens e latência, com dados pessoais mascarados antes do envio (RN30) |
| Scores do código em toda resposta | Langfuse | `encontrou`, `fonte_citada`, `aviso_de_preco`, `erro`, `latencia_s` |
| LLM juiz | Langfuse (evaluators gerenciados, DeepSeek) | Fidelidade e relevância em 20% do tráfego real; 100% na avaliação de ponta a ponta |
| Alertas | Langfuse → GitHub Actions → issue | Latência p95 > 60 s; fidelidade média < 0,7 |
| Saúde | `/saude` | Usado pelo deploy para o rollback |

### Drift

**O que temos hoje:** os sinais (taxa de "não encontrei", fonte citada, fidelidade e latência por dia) já são registrados em toda resposta, e o alerta de fidelidade pega uma queda de qualidade.

**O que ainda não temos:** um monitor agendado que compare a distribuição desses sinais com a semana anterior ou com a linha de base (item G1 da [tabela de maturidade](../semana-3/maturidade-llmops.md)). Dizer isso com franqueza.

**Demonstração:** a spec 172 (#172) provoca uma queda de qualidade com um prompt degradado, fora da produção, e mostra a detecção pelos scores e pelo juiz, o alerta e a recuperação.

### Atualização e "retreino"

Não treinamos modelos: o "modelo" é o pacote **prompt + LLM + embeddings + índice + limiar**. Atualizar é trocar uma dessas peças, sempre passando pela avaliação:

```mermaid
flowchart LR
    Sinal[Alerta ou falha<br/>vista no Langfuse] --> Caso[Caso ruim entra<br/>no conjunto de avaliação]
    Caso --> Ajuste[Reindexar a base,<br/>nova versão do prompt<br/>ou troca do LLM]
    Ajuste --> Aval[Avaliação com aprovação<br/>× linha de base]
    Aval -->|passou| Deploy[Deploy ou mover<br/>o rótulo production]
    Aval -->|não passou| Ajuste
    Deploy --> Sinal
```

**Retreino da base de receitas (Airflow, #179):** um 👎 ou uma lacuna vista no Langfuse dispara a busca nos sites da lista fixa e a extração das receitas. Desde 11/12/2026 **não há revisão humana** da receita nem da licença: as receitas entram numa base candidata versionada no DVC, e quem decide se elas ficam é a qualidade medida.

```mermaid
flowchart LR
    Sinal[👎 ou lacuna<br/>no Langfuse] --> Busca[Busca e extração<br/>nos sites da lista]
    Busca --> Grava[Base candidata<br/>dvc add]
    Grava --> Reindexa[Coleção nova<br/>no Qdrant + manifesto]
    Reindexa --> Aval{Avaliação com<br/>aprovação}
    Aval -->|reprovou| Volta[Volta à versão em uso<br/>e abre issue]
    Aval -->|passou| Canario[Canário 10%<br/>dvc push ao DagsHub]
    Canario -->|piorou em 7 dias| Volta
    Canario -->|promoção manual| Prod[Produção + PR do<br/>ponteiro .dvc]
```

O risco assumido: a avaliação mede a qualidade, não o direito de usar o texto da receita; num projeto acadêmico e sem fins comerciais, a equipe aceitou o risco, e cada receita guarda a fonte e a licença declarada pela página.

**Exemplo real do ciclo:** a troca do `qwen2.5:7b` pelo `gemma3:12b` (#140, #162). A avaliação de ponta a ponta mostrou 24 recusas indevidas do `qwen2.5:7b`; o `gemma3:12b` foi medido no mesmo caminho e no servidor de produção (94% × 64%), a decisão foi registrada e o deploy trocou o modelo.

---

## 6. Avaliação e resultados

### Métricas

| Componente | Métricas | Por que essas |
| --- | --- | --- |
| RAG (Miau-ricio) | Acurácia do comportamento, recusa correta (RN11), aviso de preço (RN04), fonte esperada citada, Hit@5, ROUGE-L, cosseno, latência | O erro mais caro é responder o que a base não sustenta; por isso a recusa correta e a fonte citada pesam mais que o ROUGE |
| Verificação (Mia) | Acurácia da classificação, aprovação pelo Validation, retornos, latência | Mede o fluxo multiagente e a conferência das respostas |
| OCR (Recibaldo) | Total, CNPJ, data, descrição e valor dos itens, tempo por imagem, confiança | Um total errado vira gasto errado |
| Qualidade do texto | LLM juiz: fidelidade, relevância e veredito | Complementa as métricas do código, sem substituí-las |

### Comparação com baselines

| Comparação | Baseline | Resultado |
| --- | --- | --- |
| RAG × LLM puro (5 modelos, 67 perguntas) | LLM puro | RAG recusou 90–100% das perguntas sem resposta na base; o puro respondeu até 40% delas. ROUGE-L +0,06 a +0,11 com o RAG |
| Resposta estruturada × texto livre (`qwen2.5:7b`) | Prompt v1 | Acurácia de 40% para 91–93% |
| `gemma3:12b` × `qwen2.5:7b` pela API | `qwen2.5:7b` | 94% × 64% de acurácia; 4 × 24 recusas indevidas; 5,9 s por pergunta no servidor |
| docTR × 6 motores de OCR | Tesseract (62% no total) | docTR 100% no total, 1,7 s por imagem |
| Busca após os ajustes da semana 2 | Busca original | Recall@5 de 0,50 para 0,83; MRR@5 de 0,44 para 0,76 |

Fontes: [LLM puro × RAG](../semana-3/llm-puro-vs-rag.md), [ponta a ponta](../semana-5/avaliacao-ponta-a-ponta.md), [benchmark de OCR](../semana-5/benchmark-ocr.md).

### Análise de erros

- **RAG:** os 4 erros do `gemma3:12b` são todos recusas de perguntas que a base responde (r06, e03, b03, c04). Nenhum erro foi responder o que não devia.
- **Busca:** Hit@5 de 80%: em 1 de cada 5 perguntas o trecho certo não chega ao LLM. Isso limita o teto da acurácia, qualquer que seja o LLM.
- **Números:** nenhuma métrica confere valores numéricos. O RAG do `qwen2.5:7b` disse que o feijão tem 62,92 g de fibra por 100 g (a TACO diz 8,5 g). Por isso calorias e nutrientes passaram a vir direto da TACO, sem o LLM (RN12).
- **OCR:** o docTR não leu nenhum CNPJ nos cupons difíceis, e o modelo de visão inventou um cupom inteiro numa foto ilegível, o que motivou a regra de "foto ilegível" por confiança.
- **Verificação:** as reprovações de análises certas vêm do limiar de confiança (0,845), e não do modelo.

### Limitações

- Conjuntos pequenos: 67 perguntas, 15 alegações e 31 fotos. Na verificação, 1 caso vale 7 pontos.
- A amostra de OCR tem quase só cupons de farmácia; só 2 de supermercado.
- O juiz ainda não tem uma rodada completa comparável entre modelos (o Gemini gratuito parou depois de 19 notas; o DeepSeek entrou em 08/12).
- Sem usuários reais: o impacto no desperdício e no orçamento não foi medido.
- Cifrão (diagnóstico além do gasto do mês), boletos e leitura de PDF ainda não estão prontos.
- Sem detecção de drift agendada nem teste em produção (shadow ou canário).

### Relação com os critérios de sucesso

Ver a tabela da seção 1: OCR, RAG × LLM puro e o fluxo multiagente atingiram a meta; a fidelidade do RAG está perto (fonte citada 82%, meta 85%) e ainda sem a medida do juiz; o impacto no desperdício não foi medido.

---

## 7. Perguntas prováveis da banca

| Pergunta | Resposta curta | Quem responde |
| --- | --- | --- |
| Por que não usar a API da OpenAI ou do Gemini? | Privacidade das notas, custo zero por token e GPU já disponível; a avaliação mostrou qualidade suficiente com o `gemma3:12b` | |
| Como vocês sabem que o RAG não alucina? | Recusa correta de 100%, fontes montadas pelo código a partir dos trechos citados, juiz de fidelidade e a regra de não calcular com o LLM | |
| O que acontece se o Ollama cair? | A API responde 503 com uma mensagem clara e volta sozinha quando ele volta; o deploy faz rollback se o `/saude` falhar | |
| Como detectam drift? | Os sinais estão no Langfuse e há alerta de fidelidade; o monitor agendado de drift ainda é trabalho futuro (G1) | |
| Como atualizam o modelo? | Pelo ciclo de avaliação com aprovação; exemplo real: `qwen2.5:7b` → `gemma3:12b` | |
| Por que k3s e não Docker Compose? | Rollout, rollback e HPA num servidor só, com os mesmos manifests | |
| Quanto custa? | Seção 4: o LLM é local; o custo variável é o juiz, por avaliação | |
| Por que mudaram o escopo? | Os dados de preço de supermercado não eram obtíveis de forma confiável; o foco passou a ser o que dá para fazer bem | |
| O que fariam com mais tempo? | Drift agendado, teste em shadow, piloto com usuários reais, Cifrão completo e boletos | |
| Como garantem dados pessoais fora do Langfuse? | Mascaramento antes do envio (RN30), fotos descartadas, HMAC da chave da NFC-e | |

---

## 8. Comunicação e gestão do tempo

- [ ] Slides prontos a partir deste documento e enviados aos mentores até 11/12.
- [ ] Demonstração gravada em vídeo, com prints de reserva nos slides.
- [ ] Uma fala por bloco do roteiro, com todos os integrantes falando.
- [ ] Ensaio cronometrado em até 15 minutos, pelo menos duas vezes.
- [ ] Cada integrante revisa as perguntas da seção 7 do seu tema.
- [ ] Preencher os valores "a preencher" da seção 4 (energia, juiz e domínio).
