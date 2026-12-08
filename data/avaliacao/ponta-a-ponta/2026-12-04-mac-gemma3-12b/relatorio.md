# Avaliação de ponta a ponta pela API

- **gemma3:12b:** 2026-12-04T15:28:02, Darwin arm64, 10 CPUs lógicas, API http://127.0.0.1:8010/api/v1/receitas/perguntas, sessão das receitas `56bc82db-3325-4c49-995e-89ea12fc46ba`, da verificação `98f992a0-b277-4016-86cc-97e7375942ef`

## Receitas (Miau-ricio)

| Métrica | gemma3:12b |
| --- | --- |
| Acurácia do comportamento | 94% |
| Taxa de resposta | 93% |
| Recusa correta (RN11) | 100% |
| Aviso de preço (RN04) | 100% |
| Fonte esperada citada | 84% |
| Hit@5 | 82% |
| ROUGE-L F1 | 0.259 |
| Cosseno com a referência | 0.859 |
| Latência média (s) | 34.9 |
| Latência máxima (s) | 84.9 |

## Verificação (Mia)

| Métrica | gemma3:12b |
| --- | --- |
| Acurácia da classificação | 87% |
| Aprovação direta | 60% |
| Aprovação ao fim dos retornos | 67% |
| Média de retornos | 0.733 |
| Latência média (s) | 110.3 |

## Juiz (Gemini no Langfuse)

**Receitas, gemma3:12b:**

| Avaliador | Média | Julgadas | Sem nota |
| --- | --- | --- | --- |
| fidelidade | — | 0 | 67 |
| relevancia | — | 0 | 67 |

**Verificação, gemma3:12b:**

| Avaliador | Média | Julgadas | Sem nota |
| --- | --- | --- | --- |
| veredito | — | 0 | 14 |

Sem trace no Langfuse: v15

## Qualidade dos dados

**gemma3:12b:**
- Receitas: nenhum problema.
- Verificação: nenhum problema.

## Onde errou

**gemma3:12b, receitas:**

- r06 (receita_pt): esperado `responder`, obtido `nao_encontrar`
- e03 (receita_entre_idiomas): esperado `responder`, obtido `nao_encontrar`
- p02 (comportamento_alimentar): esperado `responder`, obtido `nao_encontrar`
- b03 (robustez): esperado `responder`, obtido `nao_encontrar`

**gemma3:12b, verificação:**

- v05: esperada `reciclada`, obtida `reciclada`, reprovada (2 retorno(s))
- v06: esperada `parcial`, obtida `parcial`, reprovada (2 retorno(s))
- v08: esperada `parcial`, obtida `parcial`, reprovada (2 retorno(s))
- v09: esperada `parcial`, obtida `parcial`, reprovada (2 retorno(s))
- v14: esperada `nova`, obtida `parcial` (1 retorno(s))
- v15: esperada `nova`, obtida `parcial`, reprovada (2 retorno(s))
