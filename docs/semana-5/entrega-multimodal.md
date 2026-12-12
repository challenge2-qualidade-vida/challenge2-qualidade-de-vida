# Entrega da semana 5: assistente multimodal

> Entrega da #80 (implementação na #93), em 30/11/2026, **atualizada em 11/12/2026** com o que mudou depois: o chat da Mia com texto e foto, a produção no k3s, o Cifrão somando os gastos, a lista de alimentos da TACO, a avaliação da pessoa, a esteira do retreino sem revisão humana e o versionamento dos dados com DVC (#125, #130, #140, #179, #180, #186). O EconoMIA cruza duas modalidades: **texto** (a pergunta da pessoa) e **imagem** (a foto da nota fiscal), para responder com receitas a partir do que foi comprado e para registrar o gasto do mês.

## 1. Modalidades e formatos aceitos

| Modalidade | Formato | Onde entra | Situação |
|---|---|---|---|
| Texto | Pergunta em português | Mensagem do chat da Mia (`POST /api/v1/conversas/{id}/mensagens`) ou campo `pergunta` do `POST /api/v1/documentos` | ✅ |
| Imagem | JPG, JPEG e PNG, até 10 MiB; o conteúdo é conferido, não só a extensão (#92) | Anexo (📎 ou arrastando a foto) no chat da Mia, ou campo `arquivo` do `POST /api/v1/documentos` na tela Recibo | ✅ |
| PDF | Aceito na entrada (#92) | O worker ainda não lê o conteúdo: `processar_pdf` devolve "processador indisponível" (#94) | ⬜ |
| Boleto | — | Ainda não é lido | ⬜ |
| HEIC (iPhone) | Não aceito pela API | No navegador, o iPhone costuma converter para JPEG | ⬜ |

## 2. Arquitetura

O EconoMIA é um monolito modular: a API (FastAPI) e os workers (RQ) saem da mesma imagem Docker. Na produção, tudo roda no k3s de nó único do servidor da equipe, publicado pelo Cloudflare Tunnel ([guia do servidor](../processo/servidor-producao.md)). O LLM é local, pelo Ollama (`gemma3:12b` desde 08/12/2026, pela [avaliação de ponta a ponta](avaliacao-ponta-a-ponta.md)), e toda chamada é registrada no Langfuse Cloud com os dados pessoais mascarados (RN30).

```mermaid
flowchart LR
    pessoa([Pessoa no navegador])
    cf[Cloudflare Tunnel]

    subgraph k3s["k3s no servidor da equipe (namespace economia)"]
        front[frontend<br/>React + Vite]
        api[api<br/>FastAPI /api/v1]
        worker[worker<br/>RQ: fila padrão<br/>OCR dos recibos]
        wret[worker-retreino<br/>RQ: fila retreino<br/>busca e extração de receitas]
        airflow[Airflow 3<br/>DAGs da esteira do retreino]
        redis[(Redis<br/>filas e memória da conversa 24 h)]
        pg[(PostgreSQL<br/>documentos, gastos, conta,<br/>consentimento, avaliações, buscas)]
        qd[(Qdrant<br/>receitas e evidências)]
        ollama[Ollama<br/>gemma3:12b]
        flyway[[Job do Flyway<br/>migracoes/V*.sql]]
    end

    langfuse[(Langfuse Cloud<br/>prompts, traces, scores)]
    sites[Sites de receitas<br/>lista fixa]

    pessoa --> cf --> front
    cf --> api
    front -- REST + SSE --> api
    api -- enfileira --> redis
    redis --> worker
    redis --> wret
    airflow -- etapas --> redis
    api --> pg
    worker --> pg
    wret --> pg
    api --> qd
    worker --> qd
    wret --> qd
    api --> ollama
    worker --> ollama
    flyway --> pg
    api -. traces mascarados .-> langfuse
    worker -. traces mascarados .-> langfuse
    wret --> sites
```

Dentro do código, cada contexto tem as camadas `dominio`, `aplicacao` e `infraestrutura`, e um contexto só fala com outro pela camada `aplicacao` ou por eventos (contratos do import-linter no CI):

| Contexto | Agente | O que faz nesta entrega |
|---|---|---|
| `conversa` | Mia | Identifica a intenção, aciona o agente pelo grafo do LangGraph, confere a resposta (RN14), guarda a memória no Redis; também conta, login (e-mail e senha, Google), consentimento, avaliação da pessoa e histórico |
| `leitura_documentos` | Recibaldo | Valida a foto, lê com OCR, verifica a leitura, classifica a nota e os alimentos, recebe a revisão e publica `ExtracaoRevisada` |
| `receitas` | Miau-ricio | RAG de receitas no Qdrant, sugestões com o que falta, informação nutricional pela TACO, busca de receitas na web depois de um 👎 |
| `verificacao` + `pesquisa_evidencias` | Mia | Verificação de alegações sobre alimentação com evidências científicas |
| `financas` | Cifrão | Registra o gasto de cada documento revisado (`ExtracaoRevisada`) e consulta o gasto do mês (`GET /api/v1/gastos`) |
| `compartilhado` | — | `Dinheiro`, mascaramento, adaptador do Ollama, embeddings, prompts e avaliadores do Langfuse |

## 3. Fluxo de dados

### 3.1 Do texto e da foto à resposta

```mermaid
sequenceDiagram
    autonumber
    actor P as Pessoa
    participant F as Frontend
    participant A as API
    participant M as Mia (conversa)
    participant R as Redis (fila + memória)
    participant W as Worker (Recibaldo)
    participant MR as Miau-ricio
    participant PG as PostgreSQL
    participant L as Langfuse

    P->>F: pergunta + foto (📎 ou arrastar)
    F->>A: POST /conversas/{id}/mensagens
    A->>M: intenção calculada pelo código
    M->>A: ler_recibo → POST /documentos
    A->>A: valida tipo e tamanho (conteúdo, não extensão)
    A->>PG: documento "recebido"
    A->>R: enfileira a leitura
    R->>W: tarefa
    W->>W: OCR docTR (4 rotações) → regras NFC-e → RapidOCR / LLM se a conta não fecha
    W->>W: verificações (confiança, qtd × preço, soma = total) e alimentos (lista + TACO)
    W->>MR: alimentos confirmados + pergunta
    MR->>L: prompt "production" e trace (mascarado)
    MR-->>W: resposta com fontes e receitas
    W->>PG: estado final (itens, motivos, resposta)
    M->>PG: consulta o documento até terminar
    M->>M: confere (RN14): sem fonte ou com pendência → aviso
    A-->>F: SSE: texto, depois os blocos (nota, receitas, fontes)
    P->>F: revisão (confirmar, corrigir, remover, 🍽️ alimento)
    F->>A: POST /documentos/{id}/revisao
    A->>PG: nota revisada + evento ExtracaoRevisada
    A->>PG: Cifrão registra o gasto do mês
```

### 3.2 O que acontece com a foto dentro do worker

```
worker (Recibaldo):
  1. OCR docTR na rotação certa (testa 0°, 90°, 180°, 270°)
     confiança média < 0,75 → "foto ilegível, envie outra"
  2. regras NFC-e → itens (descrição, quantidade, preço, valor, desconto)
     CNPJ, total ou soma com problema → RapidOCR na página desvirada
     soma ainda não fecha → LLM organiza o texto em JSON (o código confere a conta)
  3. verificações de leitura (spec 93): confiança < 0,90, quantidade × preço ≠ valor,
     soma ≠ total, leituras divergentes, campo não lido → item "a confirmar"
  4. categoria da nota (mercado, farmácia, outro; comprovante de pagamento não vira farmácia)
     alimento = termo da lista do Recibaldo ou primeiro nome de um alimento da TACO (#186)
  5. resposta, cruzando a pergunta com a nota:
       mercado + pede receita     → Miau-ricio com os alimentos (nome da TACO, sem "KG"/"UN")
       farmácia com alimento      → "é nota de farmácia, identifiquei X… confirma?"
       sem alimento               → "não encontrei itens para receita"
       não pede receita           → resumo da nota
  6. revisão da pessoa → evento ExtracaoRevisada → Cifrão registra o gasto (sem duplicar)
```

Na conversa, a Mia trata o último recibo como contexto: "quais itens estavam na nota?" vira a intenção `ver_recibo`, respondida pelo código com os itens lidos, sem LLM; "receita com o que comprei, sem banana" busca receitas com os alimentos da nota menos os excluídos (#186).

As escolhas vêm do [benchmark de OCR](benchmark-ocr.md): o docTR leu melhor entre sete motores, e o RapidOCR é o fallback por ser rápido. O modelo de visão (LLM) ficou fora da leitura porque inventou texto numa foto ilegível.

### 3.3 Avaliação da pessoa e retreino

```mermaid
flowchart LR
    neg[👎 numa resposta<br/>do Miau-ricio] --> av[POST /respostas/id/avaliacao]
    av --> sc[(score no Langfuse)]
    av --> tem{alimentos da TACO<br/>na pergunta?}
    tem -- sim --> busca[BuscaDeReceitas<br/>fila retreino]
    busca --> sites[sites da lista fixa<br/>schema.org/Recipe]
    sites --> aviso[aviso no app<br/>GET /buscas-de-receitas]
    tem -- não --> obrigado[agradece]
    av --> dag[DAG do Airflow:<br/>busca e extração]
    dag --> reidx[reindexação no Qdrant<br/>+ avaliação + canário]
```

A busca recebe só os nomes dos alimentos (RN30); as receitas da web aparecem com a fonte e o aviso de que não foram revisadas pela equipe. Na base, elas entram pela esteira do retreino, **sem revisão humana** desde 11/12/2026: a avaliação com aprovação e o canário decidem se a versão fica (#179).

### 3.4 Versionamento dos dados

Os dados grandes ficam no DVC, com remoto no DagsHub; no Git ficam só os ponteiros `.dvc` ([guia do DVC](../processo/dados-dvc.md)). A esteira do retreino usa o DVC em cada passo (decisão de 11/12/2026):

```mermaid
flowchart LR
    ext[receitas extraídas] --> grav[gravar_na_base<br/>dvc add, só no servidor]
    raw[(data/raw no DagsHub)] -- dvc pull --> reidx
    grav --> reidx[reindexar<br/>coleção nova + manifesto<br/>com os md5 do DVC]
    reidx --> aval{avaliação com<br/>aprovação}
    aval -- reprovada --> volta[dvc checkout:<br/>volta à versão em uso + issue]
    aval -- aprovada --> can[canário 10%<br/>+ dvc push ao DagsHub]
    can -- pior em 7 dias --> volta2[sai do canário:<br/>volta à versão da produção]
    can -- promover-colecao<br/>manual --> prod[produção<br/>+ PR do ponteiro .dvc<br/>para a develop]
```

| Dados | Onde ficam | Como a versão é registrada |
|---|---|---|
| Base fixa do Miau-ricio (`data/raw`: receitas e PDFs de orientação) | DVC | `data/raw.dvc` no Git; o servidor faz `dvc pull` antes de reindexar |
| PDFs da base de conhecimento | DVC | `data/base-conhecimento/<pasta>.dvc` no Git |
| Receitas da web da esteira | DVC, gravadas pelo worker | Ponteiro no servidor a cada versão; no Git pelo PR do `promover-colecao`, só as que chegaram à produção |
| Coleções do Qdrant | Qdrant | Hash da base no nome e manifesto com os md5 do DVC (`data/manifestos/`) |
| Fotos do benchmark de OCR (anonimizadas) | DVC | `data/benchmark_ocr_anonimizado.dvc` |
| `fontes.json`, licenças e `data/avaliacao/` | Git | Commits |

## 4. CI/CD

```mermaid
flowchart TB
    dev([branch tipo/N-descricao]) -- PR --> develop
    subgraph pr["Checks do PR"]
        conv[Convenções<br/>branch, commits, título,<br/>Closes #N, spec em feat]
        ci[CI<br/>Ruff, import-linter,<br/>pytest + cobertura ≥ 89%,<br/>Vitest + build, imagem + Trivy]
        aval[Avaliação<br/>RAG e verificação vs. linha de base<br/>runner self-hosted com Ollama]
        contr[Contratos do Langfuse<br/>quando mexe em prompts]
    end
    dev -.-> pr
    develop -- PR de promoção --> main
    main -- push --> deploy[Deploy da produção<br/>runner deploy no servidor]
    main -- docs/ ou site/ --> pages[GitHub Pages<br/>site Astro]
    deploy --> passos[build das imagens → containerd do k3s<br/>→ dados → Flyway → rollout<br/>→ /saude pelo túnel → rollback se falhar]

    cron[cron diário 06h] --> contr
    alerta[alerta do Langfuse<br/>repository_dispatch] --> issue[issue automática<br/>+ reavaliação na main]
    manual[workflow_dispatch] --> p2p[Ponta a ponta pela API<br/>LLM e juiz configuráveis]
    dependabot[Dependabot] -- PRs --> develop
```

| Workflow | Gatilho | O que faz |
|---|---|---|
| `convencoes.yml` | PR | Branch ligada a issue aberta, Conventional Commits, título, `Closes #N`, spec em `feat/*`, origem da `main` só pela `develop` |
| `ci.yml` | PR e push na `main` | Lint, contratos de importação, testes com cobertura, frontend, build da imagem e Trivy |
| `avaliacao.yml` | PR para `develop` e `main` | Avaliação do RAG e da verificação no servidor, aprovada contra `data/avaliacao/aprovacao/` |
| `contratos-langfuse.yml` | Diário, PR de prompts | Confere os prompts `latest` e `production` no Langfuse |
| `ponta-a-ponta.yml` | Manual | Avaliação de ponta a ponta pela API, com o juiz no DeepSeek |
| `alerta-langfuse.yml` | Alerta do Langfuse | Abre issue e dispara a reavaliação |
| `deploy-producao.yml` | Push na `main` (sem docs) | `scripts/servidor/deploy.sh` no k3s, com rollback |
| `deploy.yml` | Push na `main` em `docs/` ou `site/` | Publica o site de documentação |

## 5. Como os dados da imagem viram a resposta

Exemplo real, com a foto anonimizada de um cupom de supermercado e a pergunta "O que posso cozinhar com isso e arroz?" ([evidências](evidencias/)):

| Etapa | O que a imagem forneceu | Como foi usado |
|---|---|---|
| OCR | `0005 0001538 PEITO BOVINO KG` / `0,606 N6r 34.99 21,20` | Item com quantidade 0,606 kg, preço R$ 34,99 e valor R$ 21,20 |
| Fallback | O docTR leu o CNPJ errado ("02.60.007/000-5"); o RapidOCR leu "02.660.007/0001-65" | CNPJ completado sem pedir nada à pessoa |
| Verificação | 0,606 × 34,99 = 21,20; a soma dos 6 itens = R$ 36,06 = o total | Itens confirmados; só "CENDURA" (cenoura lida errado) ficou "a confirmar" por confiança baixa |
| Categoria | "LR COMERCIAL DE **ALIMENTOS** LTDA" | Mercado |
| Cruzamento com o texto | Alimentos confirmados: tomate, cebola, carne bovina, repolho; da pergunta: arroz | O Miau-ricio recebe "Que receita posso fazer com tomate, cebola, carne bovina, repolho e arroz?" e responde com receitas e **fontes** (RN10); cada receita citada abre numa janela com o que a pessoa tem e o que falta, e pode ser baixada como imagem (#186) |
| Revisão | A pessoa corrige "CENDURA" para "CENOURA" | Nota concluída; o Cifrão registra R$ 36,06 no gasto de mercado de novembro/2026 |

Na nota de farmácia com um chocolate, a resposta é "Esta é uma nota fiscal de farmácia, mas identifiquei o item CHOC PRESTIGIO 33G, que pode ser usado numa receita. Confirma que quer usar?". Depois da confirmação pelo `POST /revisao`, vem a receita.

## 6. Limitações conhecidas

- **Amostra pequena:** os limites (0,90 por palavra e 0,75 por página) foram calibrados em 31 fotos, quase todas de farmácia, com só um cupom completo de supermercado.
- **Alimento por lista de termos e pela TACO:** um alimento fora da lista do Recibaldo e da TACO não vai para o Miau-ricio, e um nome da TACO pode marcar um produto que não é comida ("SALSA" num tempero). Nos dois casos, a pessoa corrige com o 🍽️ na revisão. Um erro de OCR de uma letra só é tolerado nos termos da lista ("CENDURA" → cenoura).
- **Busca do Miau-ricio sensível à lista:** com muitos ingredientes, ou com um que destoa, a busca fica abaixo do limiar. O Recibaldo tenta outras combinações e, sem resultado, o Miau-ricio sugere as receitas mais próximas, com o que falta.
- **Busca na web:** depende de os sites da lista estarem no ar e do HTML deles; o aviso só aparece com o app aberto.
- **Layouts de cupom:** o parser cobre os layouts do benchmark. Layouts novos podem cair no LLM ou na revisão.
- **PDF, boleto e HEIC:** ainda não são lidos (seção 1).
- **CPU:** cada foto leva de 3 a 12 s de OCR (até 4 rotações), mais o tempo do Miau-ricio; a tela avisa que a leitura pode levar até um minuto.
- **Gasto do mês sem data:** quando a data da nota não é lida, vale o mês do envio, marcado com `mes_presumido`.
- **Cifrão parcial:** registra e consulta o gasto do mês; o diagnóstico financeiro (renda, orçamento) ainda não existe, e a Mia avisa quando a pessoa pede.

## 7. Casos de falha e mitigação

| Falha | Exemplo visto | Mitigação |
|---|---|---|
| Foto ilegível | Foto tremida: confiança média 0,62 | Abaixo de 0,75, a resposta pede outra foto e não mostra itens |
| Valor lido errado com confiança alta | No benchmark, o único valor errado teve confiança 0,9999 | Verificações determinísticas: quantidade × preço, soma com o total, as duas leituras de OCR comparadas |
| Modelo de visão inventando texto | O qwen3.5 devolveu um cupom inteiro para a foto tremida | O LLM não lê a imagem; só organiza o texto do OCR, e a conta dele é conferida pelo código |
| Foto deitada ou de cabeça para baixo | 5 das 31 fotos | O docTR testa as 4 rotações e fica com a de maior confiança |
| CNPJ ou total ilegível | CNPJ do Veneza lido como "02.60.007/000-5" | O RapidOCR lê a mesma página; os campos que faltam são completados |
| Soma dos itens ≠ total | Total lido R$ 208,36 em vez de R$ 208,86 | Documento marcado `soma_nao_fecha`; tentativa com RapidOCR e LLM; senão, revisão da pessoa, que recalcula o total |
| Comprovante de pagamento | Comprovante de cartão classificado como farmácia | "COMP" só conta como remédio na palavra inteira; o comprovante não vira nota de farmácia |
| Alimento não reconhecido | "MELAO VALENCIANO KG" (teste da produção de 11/12) | Nomes da TACO e o 🍽️ na revisão (#186) |
| Pergunta que não acha receita | "peito bovino kg" não passa do limiar | Nome genérico do alimento, outras combinações, sugestões mais próximas e busca na web depois do 👎; sem resultado, diz que não encontrou (RN11) |
| Revisão enviada duas vezes | Mesmo documento revisado de novo | O Cifrão atualiza o gasto já registrado em vez de duplicar |
| Dados pessoais no texto | CPF, nome e endereço do consumidor no cupom | `mascarar_documento` antes de qualquer registro (RN30); o CPF não entra no resultado (RN15); a foto é apagada depois da leitura |

## 8. Como rodar a demo

```bash
docker compose up --build   # api, worker, redis, postgres, flyway (migrações) e qdrant
```

```bash
cd frontend && npm install && npm run dev   # tela da Mia: texto + 📎 foto
```

Ou direto pela API:

```bash
curl -s -X POST localhost:8000/api/v1/documentos \
  -H "X-Identificador-Anonimo: 3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c" \
  -F "pergunta=O que posso cozinhar com isso e arroz?" \
  -F "arquivo=@nota.jpg;type=image/jpeg"
```

```bash
curl -s localhost:8000/api/v1/documentos/<documento_id>
```

```bash
curl -s -X POST localhost:8000/api/v1/documentos/<documento_id>/revisao \
  -H "Content-Type: application/json" \
  -d '{"itens":[{"indice":1,"acao":"corrigir","descricao":"CENOURA KG"}]}'
```

```bash
curl -s "localhost:8000/api/v1/gastos?mes=2026-11" -H "X-Identificador-Anonimo: 3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c"
```

As fotos de teste (anonimizadas) estão no DagsHub, versionadas pelo DVC: rode `dvc pull` e use `data/benchmark_ocr_anonimizado/imagens/`. O ambiente usado na gravação das evidências está em [andamento-entrega.md](andamento-entrega.md).

## 9. Evidências

Em [evidencias/](evidencias/), gravadas em 30/11/2026, com os itens que não são alimento trocados por "[item não alimentício]" e sem o identificador da pessoa:

| Caso | Arquivos | Resultado |
|---|---|---|
| 1. Mercado + "o que posso cozinhar com isso e arroz?" | `1_mercado_*.json` | Receita com fontes; "CENDURA" a confirmar; depois da revisão, nota concluída e gasto somado |
| 2. Farmácia com chocolate + "quero uma receita" | `2_farmacia_chocolate_*.json` | Pedido de confirmação; depois da revisão, receita com chocolate |
| 3. Farmácia sem alimento | `3_farmacia_sem_alimento_resultado.json` | "Não encontrei itens que possam ser usados numa receita" |
| 4. Foto tremida | `4_foto_ilegivel_resultado.json` | "Envie outra foto" |
| Gasto do mês | `gasto_do_mes.txt` | Mercado de 11/2026 com 2 notas (R$ 72,12); farmácia por mês da emissão |

**Testes em 30/11:** 795 passando (unidade e BDD, incluindo 15 cenários da [spec 93](../../specs/93-ocr-imagens/cenarios.feature)), com 90% de cobertura e os 10 contratos de arquitetura do import-linter mantidos. Depois disso, entraram os cenários das specs [125](../../specs/125-gasto-do-mes-cifrao/), [140](../../specs/140-avaliacao-ponta-a-ponta/), [179](../../specs/179-dag-extracao-receitas/), [180](../../specs/180-feedback-e-llmops/) e [186](../../specs/186-receitas-e-recibos/). **Testes em 11/12:** 1388 passando no backend (unidade e BDD) e 118 no frontend (Vitest), com os 9 contratos do import-linter mantidos; o CI segue exigindo cobertura mínima de 89%.
