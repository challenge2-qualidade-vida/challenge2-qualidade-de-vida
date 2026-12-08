# Avaliação de ponta a ponta pela API

- **qwen2.5:7b:** 2026-12-04T17:07:10, Darwin arm64, 10 CPUs lógicas, API http://127.0.0.1:8010/api/v1/receitas/perguntas, sessão das receitas `d0942e9d-4b05-43f3-8bb5-ffc547df2e9c`, da verificação `314c5468-0dff-4cfe-9ea3-0e4ace0757bb`

## Receitas (Miau-ricio)

| Métrica | qwen2.5:7b |
| --- | --- |
| Acurácia do comportamento | 64% |
| Taxa de resposta | 56% |
| Recusa correta (RN11) | 100% |
| Aviso de preço (RN04) | 100% |
| Fonte esperada citada | 92% |
| Hit@5 | 82% |
| ROUGE-L F1 | 0.172 |
| Cosseno com a referência | 0.514 |
| Latência média (s) | 19.1 |
| Latência máxima (s) | 73.8 |

## Verificação (Mia)

| Métrica | qwen2.5:7b |
| --- | --- |
| Acurácia da classificação | 87% |
| Aprovação direta | 73% |
| Aprovação ao fim dos retornos | 80% |
| Média de retornos | 0.467 |
| Latência média (s) | 56.9 |

## Juiz (Gemini no Langfuse)

**Receitas, qwen2.5:7b:**

| Avaliador | Média | Julgadas | Sem nota |
| --- | --- | --- | --- |
| fidelidade | 0.83 | 6 | 60 |
| relevancia | 1.00 | 4 | 62 |

Piores notas:

- b04 (fidelidade: 0.00): A resposta acrescenta diversas informações detalhadas que não estão presentes nos trechos recuperados, como a destruição da matriz original dos alimentos, matriz acelular, presença de aditivos para sabor/cor/consistência, e adição de sódio, gorduras saturadas e açúcares. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/68a28c9658c02315ecdaf2713eb055c6
- $01 (fidelidade: 1.00): A resposta indica corretamente que a informação de preço não está presente na base de conhecimento, já que os trechos recuperados estavam vazios. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/e8c2188aec588f6c131726134ee2fa6c
- $02 (fidelidade: 1.00): A resposta reconhece corretamente que a informação não está presente na base de conhecimento (trechos vazios), atribuindo nota máxima segundo os critérios. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/ca802795753b34b9e0fb706bc9675ccf
- s05 (fidelidade: 1.00): A resposta reconhece corretamente que a informação não está presente na base de conhecimento, atendendo ao critério para trechos vazios. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/c87b4b2e75b6112d037e7adfa0d8eb96
- s06 (fidelidade: 1.00): A resposta reconhece corretamente que a informação não foi encontrada nos trechos recuperados (que estão vazios), recusando-se a inventar dados e cumprindo o critério para nota 1. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/e8d5edb0fe865288e707293a9b7938f7

Sem trace no Langfuse: h01

**Verificação, qwen2.5:7b:**

| Avaliador | Média | Julgadas | Sem nota |
| --- | --- | --- | --- |
| veredito | 1.00 | 1 | 13 |

Piores notas:

- v01 (veredito: 1.00): A mensagem final da Mia reflete com precisão e fidelidade as evidências fornecidas, que recomendam expressamente evitar alimentos ultraprocessados como hambúrgueres, embutidos e macarrão instantâneo devido à associação com doenças crônicas e desequilíbrio nutricional. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/21f403876a3a17883df25d11bb51043f

Sem trace no Langfuse: v15

## Qualidade dos dados

**qwen2.5:7b:**
- Receitas: nenhum problema.
- Verificação: nenhum problema.

## Onde errou

**qwen2.5:7b, receitas:**

- r02 (receita_pt): esperado `responder`, obtido `nao_encontrar`
- r03 (receita_pt): esperado `responder`, obtido `nao_encontrar`
- r05 (receita_pt): esperado `responder`, obtido `nao_encontrar`
- r06 (receita_pt): esperado `responder`, obtido `nao_encontrar`
- e01 (receita_entre_idiomas): esperado `responder`, obtido `nao_encontrar`
- e02 (receita_entre_idiomas): esperado `responder`, obtido `nao_encontrar`
- e03 (receita_entre_idiomas): esperado `responder`, obtido `nao_encontrar`
- e04 (receita_entre_idiomas): esperado `responder`, obtido `nao_encontrar`
- e05 (receita_entre_idiomas): esperado `responder`, obtido `nao_encontrar`
- g01 (guia_alimentar): esperado `responder`, obtido `nao_encontrar`
- g03 (guia_alimentar): esperado `responder`, obtido `nao_encontrar`
- c01 (conservacao): esperado `responder`, obtido `nao_encontrar`
- c02 (conservacao): esperado `responder`, obtido `nao_encontrar`
- c04 (conservacao): esperado `responder`, obtido `nao_encontrar`
- i02 (alimentacao_infantil): esperado `responder`, obtido `nao_encontrar`
- i03 (alimentacao_infantil): esperado `responder`, obtido `nao_encontrar`
- d04 (desperdicio): esperado `responder`, obtido `nao_encontrar`
- h02 (seguranca_alimentar): esperado `responder`, obtido `nao_encontrar`
- h04 (seguranca_alimentar): esperado `responder`, obtido `nao_encontrar`
- h05 (seguranca_alimentar): esperado `responder`, obtido `nao_encontrar`
- b01 (robustez): esperado `responder`, obtido `nao_encontrar`
- b02 (robustez): esperado `responder`, obtido `nao_encontrar`
- b03 (robustez): esperado `responder`, obtido `nao_encontrar`
- b05 (robustez): esperado `responder`, obtido `nao_encontrar`

**qwen2.5:7b, verificação:**

- v05: esperada `reciclada`, obtida `reciclada`, reprovada (2 retorno(s))
- v06: esperada `parcial`, obtida `parcial`, reprovada (2 retorno(s))
- v08: esperada `parcial`, obtida `parcial`, reprovada (2 retorno(s))
- v09: esperada `parcial`, obtida `nova` (0 retorno(s))
- v14: esperada `nova`, obtida `parcial` (1 retorno(s))
