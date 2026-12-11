# Avaliação de ponta a ponta pela API: gemma3:12b e qwen2.5:7b

Rodadas de 04/12/2026 e 08/12/2026 da avaliação de ponta a ponta ([spec 140](../../specs/140-avaliacao-ponta-a-ponta/spec.md), issue #140). O objetivo é decidir a troca do LLM da produção, hoje o `qwen2.5:7b`, pelo `gemma3:12b`. As perguntas e as alegações passam pelo mesmo caminho do frontend: a API HTTP, com a configuração de produção.

## Resumo

- **Receitas (Miau-ricio):** o `gemma3:12b` acertou o comportamento em **94%** das 67 perguntas. O `qwen2.5:7b` acertou 64%, no mesmo caminho e na mesma máquina. O ganho vem quase todo das recusas indevidas: o `qwen2.5:7b` disse "não encontrei" em 24 perguntas que a base responde, e o `gemma3:12b` fez isso em 4. A busca é a mesma (Hit@5 de 80 a 82%): a diferença está em o LLM aproveitar os trechos que recebe.
- **Receitas em outro idioma** (perguntas em português sobre receitas que estão em inglês na base): 4 de 5 com o `gemma3:12b`, nenhuma com o `qwen2.5:7b`.
- **Verificação (Mia):** os dois classificaram 87% das 15 alegações corretamente. O `qwen2.5:7b` foi aprovado mais vezes pelo Validation (80% contra 67%). Nos dois, as reprovações de análises certas vêm do limiar de confiança (0,845), e não do modelo.
- **No servidor de produção (PC Linux), o `gemma3:12b` levou:**
  - **5,9 s** por pergunta das receitas, com máximo de 22 s;
  - **14,5 s** por alegação da verificação.

  O alerta de p95 da produção está em 60 s.
- **Juiz:** na rodada de 04/12, com o Gemini, ele avaliou só 19 respostas e parou, e a fidelidade era medida contra um resumo cortado do trecho. As duas falhas foram corrigidas. Na rodada de 08/12, com o juiz no DeepSeek, ele avaliou **todas as respostas** do `gemma3:12b` no servidor (seção 5.1):
  - **receitas:** fidelidade de 0,82 sem as perguntas de nutrição (0,76 com elas) e relevância de 0,86;
  - **verificação:** veredito de 0,73;
  - **pior categoria:** as receitas em outro idioma, com fidelidade de 0,2 e relevância de 0,4. São os erros de tradução que motivaram o juiz.
- **Dados:** a conferência não achou problema no manifesto, nas licenças, nos conjuntos de avaliação nem nos índices.

Com esses números, a equipe decidiu em 08/12/2026 trocar o LLM da produção para o `gemma3:12b` (#162, [decisões](../decisoes.md)).

## 1. O que foi rodado

| Execução | Onde | LLM | Caminho | Resultado | Sessões no Langfuse (receitas / verificação) |
| --- | --- | --- | --- | --- | --- |
| Servidor | PC Linux, GPU, runner self-hosted ([execução 47419706887](https://github.com/challenge2-qualidade-vida/challenge2-qualidade-de-vida/actions/runs/47419706887)) | `gemma3:12b` | API de teste | [2026-12-04-servidor-gemma3-12b](../../data/avaliacao/ponta-a-ponta/2026-12-04-servidor-gemma3-12b/) | `ddf2a294-16f7-483c-9700-e0a983705d0e` / `2ee62d96-e044-4b16-a64e-843f8a4053e5` |
| Mac | Mac M4 | `gemma3:12b` | API de teste | [2026-12-04-mac-gemma3-12b](../../data/avaliacao/ponta-a-ponta/2026-12-04-mac-gemma3-12b/) | `56bc82db-3325-4c49-995e-89ea12fc46ba` / `98f992a0-b277-4016-86cc-97e7375942ef` |
| Servidor, 08/12, juiz no DeepSeek | PC Linux, GPU ([execução 48064743964](https://github.com/challenge2-qualidade-vida/challenge2-qualidade-de-vida/actions/runs/48064743964)) | `gemma3:12b` | API de teste, código da `develop` com as correções do juiz | [2026-12-08-servidor-gemma3-12b-juiz-deepseek](../../data/avaliacao/ponta-a-ponta/2026-12-08-servidor-gemma3-12b-juiz-deepseek/) | ids no `receitas.json` e no `verificacao.json` (campo `sessao`) |
| Mac | Mac M4 | `qwen2.5:7b` | API de teste | [2026-12-04-mac-qwen2.5-7b](../../data/avaliacao/ponta-a-ponta/2026-12-04-mac-qwen2.5-7b/) | `d0942e9d-4b05-43f3-8bb5-ffc547df2e9c` / `314c5468-0dff-4cfe-9ea3-0e4ace0757bb` |

**O que vale nas três execuções:**
- **Conjuntos:** as perguntas v3 das receitas (67) e os casos v1 da verificação (15, revisados pela equipe).
- **Configuração:** a padrão do código, que é a de produção: prompts `production`, limiar 0,845, teto de 10 trechos e temperatura 0,2.
- **Langfuse:** os registros ficam no ambiente `ponta_a_ponta`.
- **Execuções no Mac:** rodaram sem o juiz, porque as regras dele ainda não existiam.
- **Latência:** a que vale para a produção é a do servidor. A do Mac serve só para comparar os dois modelos entre si.

Não houve uma execução do `qwen2.5:7b` no servidor nesta rodada. As referências dele no servidor são de execuções anteriores, pela linha de comando e com temperatura 0:
- **receitas:** a linha de base do CI, de 29/11: [linha-de-base/receitas.json](../../data/avaliacao/aprovacao/linha-de-base/receitas.json);
- **verificação:** a execução com o orquestrador e o prompt v2, de 25/11: [resultados_v2_orquestrador_teto10_prompt-v2.json](../../data/avaliacao/verificacao/resultados_v2_orquestrador_teto10_prompt-v2.json).

## 2. Receitas (Miau-ricio)

| Métrica | gemma3:12b, servidor | gemma3:12b, Mac | qwen2.5:7b, Mac | qwen2.5:7b, servidor (CLI, 29/11) |
| --- | --- | --- | --- | --- |
| Acurácia do comportamento | **94%** | 94% | 64% | 52% |
| Taxa de resposta | 93% | 93% | 56% | 41% |
| Recusa correta (RN11) | 100% | 100% | 100% | 100% |
| Aviso de preço (RN04) | 100% | 100% | 100% | 100% |
| Fonte esperada citada | 82% | 84% | 92% | 91% |
| Hit@5 | 80% | 82% | 82% | 80% |
| ROUGE-L F1 | 0,27 | 0,26 | 0,17 | 0,13 |
| Cosseno com a referência | 0,86 | 0,86 | 0,51 | 0,38 |
| Latência média | **5,9 s** | 34,9 s | 19,1 s | 3,2 s |
| Latência máxima | 22,0 s | 84,9 s | 73,8 s | — |

**Acertos por categoria:**

| Categoria | gemma3:12b, servidor | gemma3:12b, Mac | qwen2.5:7b, Mac |
| --- | --- | --- | --- |
| receita_pt | 7/8 | 7/8 | 4/8 |
| receita_entre_idiomas | 4/5 | 4/5 | 0/5 |
| guia_alimentar | 6/6 | 6/6 | 4/6 |
| conservacao | 5/6 | 6/6 | 3/6 |
| alimentacao_infantil | 5/5 | 5/5 | 3/5 |
| seguranca_alimentar | 5/5 | 5/5 | 2/5 |
| desperdicio | 4/4 | 4/4 | 3/4 |
| robustez | 4/5 | 4/5 | 1/5 |
| comportamento_alimentar | 3/3 | 2/3 | 3/3 |
| nutricao, orientacao_nutricional, preco, sem_resposta | 20/20 | 20/20 | 20/20 |

- **Os erros do `gemma3:12b` são os mesmos no servidor e no Mac:** r06, e03 e b03, mais um que muda entre as duas execuções (c04 no servidor, p02 no Mac). Isso vem da temperatura 0,2 da produção. Todos são recusas de perguntas que a base responde.
- **Os 24 erros do `qwen2.5:7b` também são recusas.** Eles se concentram em receitas, receitas em outro idioma, segurança alimentar e perguntas de robustez (com erros de digitação ou formuladas de outro jeito).
- **A fonte esperada citada é um pouco menor no `gemma3:12b`,** mas ela só conta nas perguntas respondidas. O `qwen2.5:7b` responde 56% das perguntas, e o `gemma3:12b` responde 93%.

## 3. Verificação (Mia)

| Métrica | gemma3:12b, servidor | gemma3:12b, Mac | qwen2.5:7b, Mac | qwen2.5:7b, servidor (CLI, 25/11) |
| --- | --- | --- | --- | --- |
| Acurácia da classificação | 87% | 87% | 87% | 93% |
| Aprovação direta | 60% | 60% | 73% | 67% |
| Aprovação ao fim dos retornos | 67% | 67% | 80% | 73% |
| Média de retornos | 0,73 | 0,73 | 0,47 | 0,60 |
| Latência média | **14,5 s** | 110,3 s | 56,9 s | 4,8 s |

| Caso | Esperada | gemma3:12b (servidor e Mac) | qwen2.5:7b, Mac |
| --- | --- | --- | --- |
| v05 | reciclada | reciclada, reprovada (2 retornos) | reciclada, reprovada (2 retornos) |
| v06 | parcial | parcial, reprovada (2 retornos) | parcial, reprovada (2 retornos) |
| v08 | parcial | parcial, reprovada (2 retornos) | parcial, reprovada (2 retornos) |
| v09 | parcial | parcial, reprovada (2 retornos) | nova, aprovada |
| v14 | nova | parcial, aprovada (1 retorno) | parcial, aprovada (1 retorno) |
| v15 | nova | parcial, reprovada (2 retornos) | nova, aprovada |

- **Os outros 9 casos acertaram e foram aprovados nas três execuções.**
- **Análises certas reprovadas pelo limiar:** v05, v06 e v08, nos dois modelos. O maior score do e5 fica entre 0,837 e 0,842, abaixo de 0,845, como na avaliação da semana 4. O ajuste é calibrar o limiar com um conjunto novo de casos, e não trocar o modelo.
- **No `gemma3:12b`, o servidor e o Mac deram o mesmo resultado** nos 15 casos.

## 4. Qualidade dos dados

A conferência (`conferir-dados`) rodou antes dos testes, nas três execuções. Ela confere:
- os campos obrigatórios e as licenças das 21 fontes do `fontes.json`;
- os PDFs contra o manifesto;
- as 67 perguntas e os 15 casos (ids, gabaritos e referências);
- a contagem das coleções `base_conhecimento_e5` (6151 trechos) e `evidencias_verificacao_e5` contra os manifestos.

Ela não achou problema. No servidor, avisou que os PDFs não estão baixados: eles ficam no DVC, e o runner não tem a credencial do DagsHub. Por isso, lá a conferência olhou só o manifesto e as licenças.

## 5. Juiz (Gemini no Langfuse)

As regras do juiz no ambiente `ponta_a_ponta` foram criadas em 04/12, às 17h30, antes da execução no servidor:
- receitas: fidelidade e relevância;
- verificação: veredito, o juiz novo.

O resultado:

| Execução | Fidelidade | Relevância | Veredito |
| --- | --- | --- | --- |
| gemma3:12b, servidor | 0,00 (3 notas) | 0,90 (5 notas) | sem notas |
| qwen2.5:7b, Mac | 0,83 (6 notas) | 1,00 (4 notas) | 1,00 (1 nota) |
| gemma3:12b, Mac | rodou antes das regras | — | — |

**As notas ainda não servem para comparar os modelos.** Há três motivos:

1. **O juiz parou depois da primeira hora.** Ele deu 19 notas entre 17h e 18h de 04/12 e nenhuma depois, nem no tráfego real da produção, onde a regra tem 20%. Os evaluators e as regras continuam ativos e sem motivo de pausa. A causa provável é a cota da chave gratuita do Gemini (conexão `gemini-student-free`). O erro de cada chamada aparece em **Langfuse > Evaluators > (evaluator) > Executions**.
2. **A fidelidade era medida contra um resumo cortado.** O trace mandava ao juiz só os primeiros 280 caracteres de cada trecho. Ele não via o modo de preparo das receitas e dava 0 a respostas fiéis. As três notas de fidelidade do servidor (r01, r02 e r03) são 0 por "inventar o modo de preparo". **Corrigido nesta branch:** o trace manda o texto que o LLM recebeu, até 4000 caracteres por trecho. A correção vale também para o juiz da produção, a partir do próximo deploy.
3. **A coleta não achava as notas.** As notas dos evaluators não guardam a sessão, e a coleta filtrava por ela. **Corrigido nesta branch:** a coleta lê as notas pelo trace. As notas acima foram coletadas com a correção.

**Exemplo útil da relevância:** a r07 (omelete de forno) tirou 0,5 no servidor, porque a resposta fala em "9 dúzias de ovos". É o tipo de erro de quantidade e tradução que motivou o juiz (decisão de 04/12/2026).

**Trace perdido no fim de cada execução:** o trace da última alegação (v15) não chegou ao Langfuse em nenhuma execução. O script desligava a API de teste logo depois dela, antes de o SDK enviar o último lote de spans. **Corrigido nesta branch:** o script espera 15 s antes de desligar a API (`ESPERA_DO_REGISTRO`).

### 5.1 Rodada de 08/12/2026, com o juiz no DeepSeek

Os três evaluators passaram para o DeepSeek (`deepseek-flash`), pelo custo por token menor, conforme a decisão de 08/12/2026 e a #166. O teste rodou de novo no servidor com o `gemma3:12b` e com o código da `develop`, que já tem as correções do juiz.

As métricas determinísticas repetiram as de 04/12:

| Métrica | 04/12 | 08/12 |
| --- | --- | --- |
| Receitas: acurácia | 94% | 94% |
| Receitas: Hit@5 | 80% | 82% |
| Receitas: latência média | 5,9 s | 6,0 s |
| Verificação: acurácia | 87% | 87% |
| Verificação: aprovação final | 67% | 67% |
| Verificação: latência média | 14,5 s | 14,8 s |

Desta vez, o juiz deu nota a tudo: 67 de 67 nas receitas e 15 de 15 na verificação. O trace da última alegação (v15) também chegou.

| Juiz | Média | Respostas |
| --- | --- | --- |
| Fidelidade (receitas) | 0,76; **0,82 sem nutrição** | 67 |
| Relevância (receitas) | 0,86 | 67 |
| Veredito (verificação) | 0,73 | 15 |

**Por categoria:**

| Categoria | Fidelidade | Relevância |
| --- | --- | --- |
| receita_entre_idiomas | **0,20** | **0,40** |
| receita_pt | 0,56 | 0,69 |
| comportamento_alimentar | 0,50 | 1,00 |
| conservacao | 0,83 | 0,83 |
| robustez | 0,80 | 0,90 |
| nutricao | 0,00 (falso negativo, ver abaixo) | 0,90 |
| guia_alimentar, alimentacao_infantil, desperdicio, seguranca_alimentar, orientacao_nutricional, preco, sem_resposta | 1,00 | de 0,80 a 1,00 |

**O que o juiz encontrou:**

1. **Receitas em outro idioma** (a base tem a receita em inglês e a resposta sai em português): é o problema de tradução que motivou o juiz.
   - **e01:** o LLM converteu "350°" em "175 °C" por conta própria. Isso também fere a RN01, porque o LLM não deve calcular valores.
   - **e02:** a resposta acrescentou um tempo de forno (1h20) que não está na receita.
   - **e04:** a resposta disse que não faltam ingredientes para sopas que pedem muitos itens.
   - **e05:** a resposta trocou os números das citações e contradisse um trecho.
2. **Citações trocadas nas receitas em português:** em r02, r04, r05 e r07, o modo de preparo está certo, mas o número da citação aponta para outra receita. Na r07 aparece de novo o "selecione 9 dúzias de ovos".
3. **Nutrição: fidelidade 0 nas cinco perguntas, mas é um falso negativo.** As respostas de nutrição não passam pelo LLM: o código lê a linha da TACO e monta o texto (`receitas/aplicacao/consultar_nutricao.py`). O trace não leva essa linha como trecho, então o juiz vê "trechos vazios" e conclui que os números foram inventados. O comportamento dessas perguntas está certo (5 de 5).
4. **Veredito:**
   - **v05 (nota 0):** a mensagem diz "não foi possível concluir", mas as evidências cobrem a alegação. É o limiar de confiança, que reprovou uma análise certa, aparecendo na mensagem final.
   - **Notas 0,5 (v02, v03, v06, v07, v14, v15):** apontam mensagens mais categóricas que as evidências, ou que atribuem uma afirmação também a um trecho que não a traz.
5. **Relevância:**
   - **Notas 0 (r06 e e03):** são as duas recusas indevidas que sobraram.
   - **Notas 0,5:** em geral, a resposta trata do tema, mas não entrega o pedido completo. Por exemplo, faltam as quantidades na g02, e a temperatura da geladeira na h01.

## 6. Limites

- **Temperatura:** a API usa a da produção (0,2). O texto e algumas decisões variam entre execuções, como o c04 e o p02 no `gemma3:12b`. As referências do `qwen2.5:7b` no servidor são da linha de comando, com temperatura 0.
- **Poucos casos:** 15 casos de verificação são pouco. Um caso vale 7 pontos de acurácia.
- **GPU compartilhada:** no servidor, a API de teste divide a GPU com a produção, e as latências incluem essa disputa.
- **Gabaritos:** as perguntas e os gabaritos foram revisados pela equipe, mas continuam sendo uma escolha humana.

## 7. Próximos passos

1. Troca do LLM da produção para o `gemma3:12b`: decidida em 08/12/2026 e com o padrão já trocado no código (#162, PR #163, na `develop`). Falta:
   - levar a `develop` para a `main`, o que faz o deploy da produção;
   - gerar linhas de base novas em `data/avaliacao/aprovacao/`, porque o CI compara o `modelo_llm`.
2. Levar a linha da TACO para o trace das respostas de nutrição, ou tirá-las da regra do juiz, para a fidelidade não dar falso 0.
3. Atacar os erros de tradução das receitas em outro idioma: o LLM não deve converter unidades (RN01) e deve citar a receita certa. Caminhos possíveis são uma instrução no prompt `resposta_com_fontes` e uma conversão de unidades feita pelo código.
4. Calibrar o limiar de confiança da verificação com um conjunto novo de casos.
5. Investigar as recusas que sobraram no `gemma3:12b` (r06, e03, b03).

## 8. Como conferir à mão

### Rodar de novo

- **No servidor:** em **Actions > Ponta a ponta > Run workflow**, escolha o LLM, o juiz e, para um piloto, um limite de perguntas. O relatório aparece no **Summary** da execução, e os arquivos ficam no artefato **ponta-a-ponta-N**.
- **Numa máquina com o Ollama e o Qdrant:**

  ```bash
  LIMITE=3 JUIZ=false scripts/avaliar-ponta-a-ponta.sh /tmp/pap gemma3:12b 8010
  ```

- **Pelo terminal, com o `gh`:**

  ```bash
  gh workflow run "Ponta a ponta" --ref main -f llm=gemma3:12b -f juiz=true -f limite=
  gh run list --workflow "Ponta a ponta" --limit 1
  gh run view <id> --log | grep -i "sessão"      # ids das sessões
  gh run download <id> -D ~/pap-servidor
  ```

### Ler os resultados

Cada pasta em [`data/avaliacao/ponta-a-ponta/`](../../data/avaliacao/ponta-a-ponta/) tem:

- `relatorio.md`: as métricas, as notas do juiz, a conferência dos dados e onde o modelo errou;
- `receitas.json`: a configuração da execução (LLM, sessão, prompts, limiar) e, em `resultados`, cada pergunta com o comportamento esperado e o obtido, a fonte, o Hit@5, os documentos citados, o texto da resposta e a latência;
- `verificacao.json`: cada alegação com a classificação esperada e a obtida, a aprovação, os retornos com os motivos, a justificativa, a confiança e a mensagem final;
- `dados-receitas.json` e `dados-verificacao.json`: a conferência dos dados.

Para comparar execuções lado a lado:

```bash
poetry run python scripts/relatorio_ponta_a_ponta.py \
  data/avaliacao/ponta-a-ponta/2026-12-04-servidor-gemma3-12b \
  data/avaliacao/ponta-a-ponta/2026-12-04-mac-qwen2.5-7b
```

### Conferir no Langfuse

- **Sessão:** abra `https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/sessions/<id da sessão>`, com os ids da tabela da seção 1. Outro caminho é **Tracing > Traces**, com os filtros **Environment = ponta_a_ponta** e **Session ID**.
- **Receitas:** cada trace `miau-ricio.pergunta` mostra a busca (os trechos e os scores), a chamada ao LLM (modelo, versão do prompt, tokens e tempo) e a resposta.
- **Verificação:** cada trace `verificacao.alegacao` mostra um passo por agente (research, analysis, validation e communication), com os motivos de cada retorno.
- **Notas do juiz:** aparecem na aba **Scores** do trace, com a explicação. Na fidelidade e na relevância, a nota vai de 0 a 1.

### Refazer uma pergunta e coletar notas atrasadas

- **Uma pergunta só,** com a API no ar (a de teste ou a local):

  ```bash
  curl -s -X POST localhost:8010/api/v1/receitas/perguntas -H 'Content-Type: application/json' \
    -d '{"pergunta":"Como faço bolo de cenoura no micro-ondas?"}'
  ```

  Compare com o `texto` e os `documentos_citados` da mesma pergunta no `receitas.json`.
- **Notas que chegaram depois:** a coleta pode ser repetida a qualquer momento. Ela só lê o Langfuse e não precisa de Ollama nem de Qdrant: basta o `.env` com as chaves do Langfuse. Ela reescreve o campo `juiz` do arquivo:

  ```bash
  P=data/avaliacao/ponta-a-ponta/2026-12-04-servidor-gemma3-12b
  poetry run python -m economia.receitas.cli coletar-notas-do-juiz --resultado $P/receitas.json --tempo-limite 60
  poetry run python -m economia.verificacao.cli coletar-notas-do-juiz --resultado $P/verificacao.json --tempo-limite 60
  poetry run python scripts/relatorio_ponta_a_ponta.py $P > $P/relatorio.md
  ```

O guia do runner e do workflow está em [runner-self-hosted.md](../processo/runner-self-hosted.md), seção 6.
