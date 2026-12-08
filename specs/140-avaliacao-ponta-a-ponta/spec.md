# Spec: Avaliação de ponta a ponta pela API

| Campo | Valor |
| --- | --- |
| Issue | #140 |
| Status | Aprovada |
| Contexto delimitado | Receitas e nutrição / Verificação / Pesquisa de evidências |
| Agente | Miau-ricio e Mia |

## Problema

Hoje a avaliação das receitas e a da verificação chamam os casos de uso direto, pela CLI. Elas não passam pela API, que é o caminho do frontend e da produção, e rodam na máquina de quem as dispara, com o LLM que estiver lá. A equipe quer trocar o LLM da produção (`qwen2.5:7b`) pelo `gemma3:12b`, que roda no PC Linux, e precisa medir antes de trocar:

- a acurácia e a qualidade das respostas pelo caminho real;
- no mesmo hardware da produção;
- sem afetar quem usa a produção.

Além disso, nada confere a qualidade dos dados que as respostas usam: um PDF sem entrada no manifesto, uma pergunta de avaliação sem gabarito ou uma coleção do Qdrant incompleta passam despercebidos.

## Comportamento esperado

1. **Avaliação pela API.** Com `--api-url`, a avaliação das receitas (`avaliar-respostas`) e a da verificação (`avaliar`) mandam cada pergunta ou alegação para a rota da API e calculam **as mesmas métricas** da avaliação pela CLI:
   - **receitas:** comportamento, acurácia, recusa correta, aviso de preço, fonte esperada, Hit@5, ROUGE-1, ROUGE-L, cosseno e latência;
   - **verificação:** classificação, aprovação direta e final, retornos e latência.

   O resultado grava o caminho (`api`), a URL, a sessão e o LLM da API.
2. **Qualidade dos dados.** O comando `conferir-dados` lista os problemas encontrados e sai com código diferente de zero quando há algum:
   - **base de evidências:** o `fontes.json` contra os PDFs e as licenças;
   - **conjuntos de avaliação:** ids, campos obrigatórios e gabaritos;
   - **índices:** a contagem das coleções do Qdrant contra os manifestos de indexação.
3. **Juiz.** As respostas da avaliação de ponta a ponta são julgadas pelo LLM juiz no Langfuse (provedor configurável, regra 5):
   - **receitas:** fidelidade e relevância, os evaluators que já existem;
   - **verificação:** veredito, um juiz novo que confere se a mensagem final é fiel às evidências citadas.

   Um comando lê as notas da sessão e grava a média e as piores notas no resultado.
4. **Workflow manual no servidor.** Um workflow com `workflow_dispatch`, no runner self-hosted do PC Linux:
   - sobe uma API de teste com o LLM escolhido (padrão `gemma3:12b`), numa porta própria, ao lado da produção;
   - roda as conferências, as duas avaliações e a coleta das notas;
   - publica o relatório no resumo da execução e como artefato.

## Termos do domínio

**Termos existentes:**
- **Receitas:** pergunta de avaliação, comportamento esperado, trecho, fonte e limiar.
- **Verificação:** alegação, classificação da alegação, análise, resultado da validação e veredito.
- **Pesquisa de evidências:** documento de evidência e trecho de evidência.

**Fora do domínio:** "avaliação de ponta a ponta", "conferência de dados" e "nota do juiz" são termos de LLMOps, como a avaliação da #69. Não entram no modelo de domínio.

## Regras de negócio

- **RN01:** todas as métricas e conferências são calculadas pelo código. O juiz dá uma nota de qualidade, que fica separada das métricas determinísticas e não as substitui.
- **RN10 e RN11:** a fonte esperada e a recusa correta continuam sendo medidas como na avaliação pela CLI.
- **RN30:** o que vai ao Langfuse passa pelo mascaramento, inclusive os trechos citados que o juiz da verificação lê.

Regras desta funcionalidade:

1. **Mesmas métricas:** a avaliação pela API usa as mesmas funções de métrica da avaliação pela CLI (`avaliar_pergunta` e `resumir_respostas` nas receitas; `ResultadoDoCaso` e `resumir` na verificação). Na mesma pergunta, com o mesmo LLM e os mesmos prompts, a API e a CLI dão o mesmo comportamento e a mesma fonte.
2. **Campos novos na API:** cada trecho de `trechos_recuperados` passa a trazer `documento_id` e `secao`. Os campos são opcionais: a mudança é aditiva e o frontend continua funcionando.
3. **Sessão:** a avaliação manda o mesmo `X-Conversa` em todas as perguntas da execução, e a rota da verificação passa a aceitar esse cabeçalho. É assim que o Langfuse agrupa a execução e que as notas do juiz são lidas depois.
4. **Ambiente próprio:** a API de teste registra no ambiente `ponta_a_ponta` do Langfuse, separado de `producao`, `local` e `avaliacao` (CI). As regras do juiz desse ambiente têm amostra de 100%; a regra da produção (20%) não muda.
5. **Provedor do juiz configurável:** o juiz usa a LLM Connection do Langfuse indicada em `LANGFUSE_PROVEDOR_JUIZ` (ex.: `deepseek`), com o modelo de `LANGFUSE_MODELO_JUIZ`. Sem ela, vale a primeira conexão do Gemini. Uma conexão que não existe interrompe o `criar-avaliadores` com a lista das conexões do projeto, sem mexer nos evaluators.
6. **Juiz assíncrono:** o juiz roda no Langfuse depois de cada resposta.
   - A coleta espera até um tempo limite (padrão 15 min).
   - Uma resposta sem nota no fim desse tempo conta como "sem nota", não como zero, e o relatório mostra quantas ficaram sem nota.
7. **Conferência da base sem os PDFs:** como os PDFs estão no DVC (#138), a conferência avisa e confere só o manifesto quando eles não estão na máquina. Sem `dvc pull`, isso não é tratado como problema.
8. **Produção intacta:** o workflow não usa o k3s, a porta nem os dados da produção. Ele só lê o Qdrant e usa o Ollama do servidor, como o workflow Avaliação (#115).
9. **Comparabilidade:** o resultado grava o LLM, o digest do modelo, as versões dos prompts, a coleção e o limiar. A comparação entre modelos só vale para execuções com os mesmos conjuntos, prompts e coleções.

## Entradas e saídas

**Receitas:**

```bash
poetry run python -m economia.receitas.cli avaliar-respostas \
  --api-url http://127.0.0.1:8010 --perguntas data/avaliacao/perguntas_rag_v3.json \
  --saida resultado/receitas.json
```

**Verificação:**

```bash
poetry run python -m economia.verificacao.cli avaliar \
  --api-url http://127.0.0.1:8010 --casos data/avaliacao/verificacao/casos_v1.json \
  --saida resultado/verificacao.json
```

**Conferências:**

```bash
poetry run python -m economia.receitas.cli conferir-dados
poetry run python -m economia.verificacao.cli conferir-dados
```

**Notas do juiz:**

```bash
poetry run python -m economia.receitas.cli coletar-notas-do-juiz \
  --resultado resultado/receitas.json --tempo-limite 900
poetry run python -m economia.verificacao.cli coletar-notas-do-juiz \
  --resultado resultado/verificacao.json --tempo-limite 900
```

O comando lê a sessão gravada no resultado e acrescenta a ele:
- `juiz.medias`, por avaliador;
- `juiz.sem_nota`;
- `juiz.piores`, com o id, a nota, a explicação e o trace.

**Trecho na API das receitas (campos novos):**

```json
{"posicao": 1, "titulo": "Guia Alimentar", "tipo": "conhecimento", "origem": "Guia Alimentar para a População Brasileira",
 "documento_id": "guia-alimentar-2014", "secao": "Capítulo 2", "score": 0.87, "acima_do_limiar": true, "fonte": 1, "resumo": "..."}
```

**Workflow:** `.github/workflows/ponta-a-ponta.yml`, com os inputs `llm` (padrão `gemma3:12b`) e `juiz` (padrão `true`).

**Relatório:** `docs/semana-5/avaliacao-ponta-a-ponta.md`, com o `gemma3:12b` e o `qwen2.5:7b` lado a lado.

## Fora do escopo

- **Trocar o LLM da produção:** é um passo separado, decidido com os números deste teste e com uma linha de base nova para o CI.
- **A leitura de notas (OCR) e a conversa da Mia:** não entram nesta rodada.
- **Dar `dvc pull` no runner:** depende de credenciais do DagsHub no CI, que é decisão à parte.
- **Rodar o teste contra a URL pública da produção.**

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature).

## Dependências

- **#115:** runner self-hosted, Qdrant e Ollama no servidor e os secrets do Langfuse.
- **#69 e #29:** métricas das receitas, evaluators do juiz e LLM Connection do Gemini.
- **#79 e #82:** avaliação da verificação e orquestrador.
- **#138:** PDFs da base no DVC.
- **No servidor, ação do Pedro Lucas:** `ollama pull gemma3:12b` e espaço em disco.

## Riscos e limitações

- **O juiz custa chamadas ao Gemini:** 67 perguntas e 15 alegações por execução, com duas notas nas receitas.
- **O juiz também erra.** A nota é um indício de qualidade, não um gabarito.
- **Concorrência com a produção:** a API de teste e a produção dividem a GPU, então as latências do teste incluem essa disputa e a produção pode ficar mais lenta durante o teste. O ideal é rodar fora do horário de uso.
- **A API usa a temperatura da produção (0,2, sem semente),** e não a da avaliação pela CLI (0 e semente 42). No piloto de 01/12/2026, com 3 perguntas, o comportamento, a fonte esperada e o Hit@5 foram iguais pela API e pela CLI, mas o texto de 2 respostas mudou. Duas execuções seguidas pela API podem variar um pouco no texto e no ROUGE.
- **15 casos de verificação são pouco** para separar dois modelos com segurança: uma diferença de 1 caso vale 7 pontos.
- **Os gabaritos foram revisados pela equipe,** mas continuam sendo uma escolha humana.
