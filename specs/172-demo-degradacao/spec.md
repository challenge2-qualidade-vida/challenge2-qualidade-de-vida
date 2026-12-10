# Spec: Demonstração de degradação e recuperação da qualidade das respostas

| Campo | Valor |
| --- | --- |
| Issue | #172 |
| Status | Aprovada |
| Contexto delimitado | Receitas e nutrição |
| Agente | Miau-ricio |

## Problema

O monitoramento do EconoMIA existe, mas nunca foi visto funcionando:
- o Langfuse registra cada pergunta com scores calculados pelo código (`encontrou`, `fonte_citada`, `erro`, `latencia_s`);
- o LLM juiz dá notas de fidelidade e relevância;
- os alertas abrem issue pelo workflow `Alerta do Langfuse`.

A rubrica pede que a equipe mostre o sistema **percebendo** uma queda de qualidade e **voltando** ao normal. Hoje isso não dá para mostrar ao vivo, por três motivos:

1. **Não há como degradar sem afetar a produção.** Para piorar as respostas, seria preciso mover o rótulo `production` de um prompt, e isso mudaria a resposta de quem usa o EconoMIA.
2. **O juiz avalia pouco.** A regra do tráfego real julga 20% das perguntas, só em `producao` e `local`. Numa demonstração com 20 perguntas, umas 4 receberiam nota.
3. **O alerta é lento e mistura ambientes.** O alerta de fidelidade usa a média de 1 dia e não filtra o ambiente, então junta as notas do `ponta_a_ponta`.

## Comportamento esperado

A demonstração é um ciclo em cinco passos, que roda numa API de demonstração separada da produção, no ambiente `demo` do Langfuse:

1. **Linha de base.** A API de demonstração responde um lote fixo de perguntas com o prompt bom (`resposta_com_fontes`, rótulo `production`). O Langfuse registra os scores do código e as notas do juiz.
2. **Degradação.** A mesma API passa a usar uma versão ruim do prompt, com o rótulo `degradado`. O mesmo lote de perguntas é respondido de novo.
3. **Detecção.** Os scores do código (`fonte_citada`, `encontrou`) e as notas do juiz (`fidelidade`, `relevancia`) caem em relação à linha de base. Um relatório mostra os dois lotes lado a lado, com a diferença de cada métrica.
4. **Alerta.** O alerta da demonstração no Langfuse (fidelidade média no ambiente `demo`, janela curta) dispara e o workflow `Alerta do Langfuse` abre uma issue com a label `llmops`.
5. **Recuperação.** A API volta ao prompt bom, sem deploy, só pela configuração do rótulo. Um terceiro lote mostra os scores de volta ao nível da linha de base.

Além do ciclo de qualidade, o roteiro mostra o **modo degradado da infraestrutura**: com o Ollama, o Qdrant ou o Redis fora do ar, a API responde 503 com Problem Details e o frontend mostra uma mensagem clara, sem travar. Quando o serviço volta, as perguntas voltam a ser respondidas sem reiniciar a API.

## Termos do domínio

**Termos existentes:** pergunta, resposta, trecho, fonte e limiar (Receitas e nutrição).

**Fora do domínio:** "demonstração de degradação", "prompt degradado", "lote", "linha de base" e "alerta" são termos de LLMOps, como na avaliação de ponta a ponta (#140). Não entram no modelo de domínio.

## Regras de negócio

- **RN01:** a comparação entre os lotes é feita pelo código (médias e diferenças). O juiz dá uma nota de qualidade separada das métricas determinísticas.
- **RN10 e RN11:** `fonte_citada` e `encontrou` são os sinais determinísticos da degradação: uma resposta que deixa de citar a fonte ou que inventa conteúdo fora dos trechos tem que aparecer nas métricas.
- **RN30:** o que vai ao Langfuse continua passando pelo mascaramento. As perguntas da demonstração vêm do conjunto de avaliação, sem dados pessoais.

Regras desta funcionalidade:

1. **Produção intacta.** A demonstração nunca move o rótulo `production` de nenhum prompt e nunca muda a configuração do k3s. A API de demonstração roda numa porta própria, como a API de teste do ponta a ponta.
2. **Troca de prompt por configuração.** A API de demonstração escolhe o prompt pela configuração que já existe, `PROMPT_DE_RESPOSTA`:
   - `resposta_com_fontes` lê o rótulo `production`;
   - `resposta_com_fontes@degradado` lê a versão degradada.

   Nenhum outro prompt (`extrair_ingredientes`, `pedido_de_citacao`, `resposta_sem_base`) muda.
3. **O prompt degradado fica só no Langfuse.** Ele é uma versão nova de `miau-ricio/resposta_com_fontes` com o rótulo `degradado`, como qualquer prompt (fora do repositório). A degradação é **plausível**: o prompt deixa de exigir a citação dos trechos e permite completar a resposta com conhecimento próprio. Não é uma resposta absurda, porque a demonstração precisa mostrar o monitoramento pegando uma falha que passaria despercebida numa leitura rápida.
4. **Ambiente próprio.** A API de demonstração registra no ambiente `demo` do Langfuse (novo valor de `LANGFUSE_AMBIENTE`), separado de `producao`, `local`, `avaliacao` e `ponta_a_ponta`.
5. **Juiz com 100% no ambiente `demo`.** O `criar-avaliadores` ganha a opção `--demo`, que cria a regra `miau-ricio: juiz na demonstração` com fidelidade e relevância, amostra de 100% e filtro pelo ambiente `demo`. As regras existentes (20% no tráfego real e 100% no ponta a ponta) não mudam.
6. **Lote fixo e pequeno.** Cada lote usa as mesmas N perguntas do `perguntas_rag_v3.json` com comportamento esperado `responder` (padrão 20), na mesma ordem. Com 3 lotes de 20 perguntas e 2 notas cada, são 120 chamadas ao juiz por demonstração.
7. **Uma sessão por lote.** Cada lote manda o seu próprio `X-Conversa`, para o relatório ler as notas do juiz de cada lote separadamente, pela leitura por sessão da #140.
8. **Comparação com tolerância.** O relatório marca a degradação como detectada quando a média de `fidelidade` do lote degradado fica pelo menos 0,2 abaixo da linha de base, ou quando a taxa de `fonte_citada` cai pelo menos 20 pontos. A recuperação é confirmada quando o terceiro lote volta a ficar a até 0,1 (fidelidade) e 10 pontos (`fonte_citada`) da linha de base. Esses limites são uma proposta e precisam ser confirmados pela equipe (ver Dependências).
9. **Sem nota não é zero.** Como na #140, uma resposta sem nota do juiz no fim do tempo limite conta como "sem nota", e o relatório mostra quantas ficaram assim.
10. **Erro do Miau-ricio em Problem Details.** A rota `POST /api/v1/receitas/perguntas` está hoje direto no `app` e responde o 503 como `{"detail": ...}`, enquanto as rotas da conversa, da verificação e dos documentos usam `RotaComProblemDetails`. A rota das receitas passa a responder os erros em Problem Details (RFC 9457), como manda a arquitetura. A mudança é compatível com o frontend: o campo `detail` continua presente.

## Entradas e saídas

**Regra do juiz da demonstração:**

```bash
poetry run python -m economia.receitas.cli criar-avaliadores --demo
```

**Script da demonstração:**

```bash
scripts/demo-degradacao.sh <pasta-de-saida> [llm] [porta]
```

Variáveis: `QUANTIDADE` (perguntas por lote, padrão 20), `TEMPO_DO_JUIZ` (segundos de espera pelas notas, padrão 900) e `ETAPAS` (padrão `base,degradado,recuperado`, para rodar só uma parte).

Para cada etapa, o script:
1. sobe a API de demonstração com `LANGFUSE_AMBIENTE=demo` e o `PROMPT_DE_RESPOSTA` da etapa;
2. manda o lote pelo `avaliar-respostas --api-url`;
3. espera o registro chegar ao Langfuse e para a API.

No fim, coleta as notas do juiz de cada lote (`coletar-notas-do-juiz`) e gera o relatório.

**Saídas, em `<pasta-de-saida>`:**
- `base.json`, `degradado.json`, `recuperado.json`: o resultado de cada lote, no formato da avaliação pela API, com o campo `juiz`;
- `relatorio.md`: tabela com `encontrou`, `fonte_citada`, acurácia, latência p50, `fidelidade`, `relevancia` e "sem nota" de cada lote, a diferença para a linha de base, a conclusão (degradação detectada ou não; recuperação confirmada ou não) e as três piores respostas do lote degradado, com a explicação do juiz e o link do trace.

**Alerta da demonstração (configurado na interface do Langfuse):**

| Alerta | Fonte | Métrica | Filtro | Alerta | Janela |
| --- | --- | --- | --- | --- | --- |
| Fidelidade na demonstração | Scores (numeric) | avg value | name = `fidelidade`, environment = `demo` | < 0,7 | 1 hora |

**Documentação:** `docs/semana-6/demonstracao-degradacao.md`, com o roteiro da apresentação, os passos no Langfuse (criar o prompt `degradado`, o alerta), o relatório de uma execução real e os prints do painel e da issue aberta pelo alerta.

## Fora do escopo

- **Degradar a verificação ou a conversa da Mia:** esta rodada cobre só o Miau-ricio.
- **Detecção de deriva agendada (G1 da tabela de maturidade):** é outra tarefa. Esta demonstração usa os mesmos scores e pode servir de base para ela.
- **Rollback automático:** a volta ao prompt bom é manual. Automatizar a promoção e o rollback de prompts é o E2 da tabela de maturidade.
- **Mudar o alerta de fidelidade da produção.**
- **Rodar contra a URL pública da produção.**

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature).

## Dependências

- **#140:** avaliação pela API (`avaliar-respostas --api-url`), leitura das notas por sessão e o padrão da API de teste numa porta própria.
- **#29:** evaluators do juiz, alertas e o workflow `Alerta do Langfuse`.
- **Langfuse (ação de uma pessoa da equipe):**
  - criar a versão `degradado` de `miau-ricio/resposta_com_fontes`;
  - criar o alerta da demonstração. O plano Hobby tem 2 alertas e os dois já estão em uso (latência e fidelidade da produção). A equipe precisa decidir se troca um deles durante a demonstração ou se usa outro caminho (ver Riscos).
- **Decisão da equipe:** os limites da regra 8 (queda de 0,2 na fidelidade e de 20 pontos em `fonte_citada`; volta a 0,1 e 10 pontos).

## Riscos e limitações

- **O juiz é assíncrono.** No ponta a ponta, as notas levaram minutos para chegar. Ao vivo, a demonstração pode não ter as notas a tempo: a apresentação deve usar uma execução gravada, com os scores do código (que chegam na hora) como sinal principal ao vivo.
- **A segunda tentativa de citação pode mascarar a degradação.** Com `SEGUNDA_TENTATIVA_DE_CITACAO` ligada, a API pede de novo a citação quando a resposta vem sem fonte, e `fonte_citada` pode não cair. O prompt degradado tem que ser testado antes; se for preciso, a API de demonstração desliga a segunda tentativa no lote degradado, e o relatório registra isso.
- **Limite de alertas do plano Hobby.** Se a equipe não quiser trocar um alerta da produção, o passo 4 vira a execução manual do workflow `Alerta do Langfuse` com o conteúdo do relatório, o que mostra o caminho da issue, mas não o disparo pelo Langfuse.
- **Cache do prompt.** O SDK guarda o prompt por 5 minutos. Como cada etapa sobe uma API nova, a troca vale na hora; numa API que já está no ar, levaria até 5 minutos.
- **Custo do juiz:** cerca de 120 chamadas ao DeepSeek por demonstração completa (3 lotes de 20 perguntas, 2 notas cada).
- **20 perguntas são pouco** para medir pequenas diferenças. A demonstração mostra uma queda grande e provocada, não serve para comparar dois prompts parecidos.
- **A API de demonstração divide a GPU com a produção,** como a do ponta a ponta. Rodar fora do horário de uso.
