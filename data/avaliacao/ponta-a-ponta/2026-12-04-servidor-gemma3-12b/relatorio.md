# Avaliação de ponta a ponta pela API

- **gemma3:12b:** 2026-12-04T17:33:14, Linux x86_64, 16 CPUs lógicas, API http://127.0.0.1:8010/api/v1/receitas/perguntas, sessão das receitas `ddf2a294-16f7-483c-9700-e0a983705d0e`, da verificação `2ee62d96-e044-4b16-a64e-843f8a4053e5`

## Receitas (Miau-ricio)

| Métrica | gemma3:12b |
| --- | --- |
| Acurácia do comportamento | 94% |
| Taxa de resposta | 93% |
| Recusa correta (RN11) | 100% |
| Aviso de preço (RN04) | 100% |
| Fonte esperada citada | 82% |
| Hit@5 | 80% |
| ROUGE-L F1 | 0.266 |
| Cosseno com a referência | 0.861 |
| Latência média (s) | 5.9 |
| Latência máxima (s) | 22.0 |

## Verificação (Mia)

| Métrica | gemma3:12b |
| --- | --- |
| Acurácia da classificação | 87% |
| Aprovação direta | 60% |
| Aprovação ao fim dos retornos | 67% |
| Média de retornos | 0.733 |
| Latência média (s) | 14.5 |

## Juiz (Gemini no Langfuse)

**Receitas, gemma3:12b:**

| Avaliador | Média | Julgadas | Sem nota |
| --- | --- | --- | --- |
| fidelidade | 0.00 | 3 | 64 |
| relevancia | 0.90 | 5 | 62 |

Piores notas:

- r03 (fidelidade: 0.00): A resposta inventa diversos detalhes do modo de preparo (como cozinhar por 15 minutos, empanar em farinha de trigo e rosca, e fritar em óleo quente) que não estão presentes nos trechos recuperados, pois o texto de instrução foi cortado. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/4c4fbe6c708a329aab64a3146717a3af
- r02 (fidelidade: 0.00): A resposta inventou o modo de preparo completo da receita, incluindo ingredientes (polvilho doce), tempos de preparo e temperatura do forno que não constam nos trechos recuperados. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/df1c14f6511e9265129ba27eb6ccce56
- r01 (fidelidade: 0.00): A resposta inventou todo o modo de preparo, tempos de cozimento e ingredientes adicionais da calda que não estavam presentes nos trechos fornecidos. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/41e6e8a3ac4b992011dd8d347ca46b1e
- r07 (relevancia: 0.50): A resposta fornece uma receita adequada de omelete de forno usando 10 ovos, mas se alonga ao incluir informações confusas e irrelevantes sobre 9 dúzias de ovos e lista de ingredientes que faltam. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/6778afd4256425c8609e928f6522eca2
- e01 (relevancia: 1.00): A resposta atende diretamente à pergunta do usuário fornecendo receitas completas de pão de banana com ingredientes e modo de preparo. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/b69d481e23d118f5d24e1292fee420d4

**Verificação, gemma3:12b:**

| Avaliador | Média | Julgadas | Sem nota |
| --- | --- | --- | --- |
| veredito | — | 0 | 14 |

Sem trace no Langfuse: v15

## Qualidade dos dados

**gemma3:12b:**
- Receitas: nenhum problema.
- Verificação: nenhum problema.
  - aviso: Os PDFs da base não estão nesta máquina: rode `dvc pull` para conferir os arquivos (docs/processo/dados-dvc.md). Conferi só o manifesto e as licenças.

## Onde errou

**gemma3:12b, receitas:**

- r06 (receita_pt): esperado `responder`, obtido `nao_encontrar`
- e03 (receita_entre_idiomas): esperado `responder`, obtido `nao_encontrar`
- c04 (conservacao): esperado `responder`, obtido `nao_encontrar`
- b03 (robustez): esperado `responder`, obtido `nao_encontrar`

**gemma3:12b, verificação:**

- v05: esperada `reciclada`, obtida `reciclada`, reprovada (2 retorno(s))
- v06: esperada `parcial`, obtida `parcial`, reprovada (2 retorno(s))
- v08: esperada `parcial`, obtida `parcial`, reprovada (2 retorno(s))
- v09: esperada `parcial`, obtida `parcial`, reprovada (2 retorno(s))
- v14: esperada `nova`, obtida `parcial` (1 retorno(s))
- v15: esperada `nova`, obtida `parcial`, reprovada (2 retorno(s))
