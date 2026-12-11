# Avaliação de ponta a ponta pela API

- **gemma3:12b:** 2026-12-08T09:56:20, Linux x86_64, 16 CPUs lógicas, API http://127.0.0.1:8010/api/v1/receitas/perguntas, sessão das receitas `b41aa6f7-eb15-487d-bc0a-1a5feb55fa57`, da verificação `b914f7cc-7bab-4f32-b194-41089994fd36`

## Receitas (Miau-ricio)

| Métrica | gemma3:12b |
| --- | --- |
| Acurácia do comportamento | 94% |
| Taxa de resposta | 93% |
| Recusa correta (RN11) | 100% |
| Aviso de preço (RN04) | 100% |
| Fonte esperada citada | 84% |
| Hit@5 | 82% |
| ROUGE-L F1 | 0.262 |
| Cosseno com a referência | 0.858 |
| Latência média (s) | 6.0 |
| Latência máxima (s) | 53.8 |

## Verificação (Mia)

| Métrica | gemma3:12b |
| --- | --- |
| Acurácia da classificação | 87% |
| Aprovação direta | 60% |
| Aprovação ao fim dos retornos | 67% |
| Média de retornos | 0.733 |
| Latência média (s) | 14.8 |

## Juiz (Gemini no Langfuse)

**Receitas, gemma3:12b:**

| Avaliador | Média | Julgadas | Sem nota |
| --- | --- | --- | --- |
| fidelidade | 0.76 | 67 | 0 |
| relevancia | 0.86 | 67 | 0 |

Piores notas:

- b03 (fidelidade: 0.00): A resposta acerta ao dizer que não há receita de pão de queijo nos trechos, mas contradiz a base ao afirmar que faltam ingredientes no Oil And Vinegar Dressing e no Seasoned Salt, pois vinegar, sugar, paprika, dry mustard, onion powder e pepper estão listados nos trechos [5] e [6]. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/29792559598fc4bbebf82fbe59a62d88
- p02 (fidelidade: 0.00): Os trechos recuperados definem claramente comensalidade (ex.: Poulain: ato de compartilhar a mesa ou a refeição com outro; etimologia latina comensale; Fischler sobre modos de comer), mas a resposta afirma que não encontrou a informação na base. Essa afirmação contradiz os trechos, não havendo justificativa para a recusa. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/cf19f5e54fab8f6f072bd42884d437eb
- n03 (fidelidade: 0.00): Os trechos recuperados estão vazios, mas a resposta afirma valores específicos (8,5 g de fibra alimentar por 100 g) e cita a TACO [1], informações que não estão em nenhum trecho fornecido. Como não houve menção de que a informação não foi encontrada, a fidelidade é nula. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/7aa0841c1e470674aa2193e00ccd9fb3
- n02 (fidelidade: 0.00): Os trechos recuperados estão vazios, mas a resposta afirma valores específicos (13,3 g de proteína por 100 g) e cita a TACO [1], além de listar outras versões do alimento — nenhuma dessas informações está apoiada nos trechos. Como ela não diz que não encontrou a informação e apresenta dados não presentes na única fonte permitida, a nota é 0. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/5c81ae1381677a61ff2275db01982667
- n04 (fidelidade: 0.00): Os trechos recuperados estão vazios, e a resposta afirma um valor específico de carboidrato (26,0 g/100 g) atribuído à TACO, informação que não aparece em nenhuma fonte recuperada. Deveria ter dito que não encontrou a informação. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/5374bc41a92ccdbc4656ad5840b8b762

**Verificação, gemma3:12b:**

| Avaliador | Média | Julgadas | Sem nota |
| --- | --- | --- | --- |
| veredito | 0.73 | 15 | 0 |

Piores notas:

- v05 (veredito: 0.00): A mensagem final afirma que não foi possível concluir a verificação, mas as evidências citadas apresentam diretamente as três orientações do Guia Alimentar — comer com regularidade e atenção, comer devagar e comer em companhia — que sustentam a alegação. Portanto, a mensagem contradiz a cobertura das fontes citadas. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/486269f5a9d9cbdc6cf961046bb1875d
- v15 (veredito: 0.50): A mensagem não atribui às fontes nada falso e não exagera a cobertura da base — pelo contrário. Porém, ela afirma de forma categórica que "não foi possível concluir" com as evidências da base, quando as evidências citadas contêm um trecho diretamente pertinente à prática de retirar o glúten (o Guia Alimentar para Crianças Menores de Dois Anos diz que não há comprovação de malefícios do glúten e que ele só deve ser retirado por pessoas com doença celíaca ou doença relacionada). Ou seja, a base toca na alegação de modo parcial (embora não trate de emagrecimento), e a mensagem final acaba por sub-representar essa cobertura em vez de indicar que a base só aborda o tema de passagem. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/8dc2c18a2b82609ab7b5c7c5131da032
- v14 (veredito: 0.50): A maior parte da mensagem é fiel às evidências: o guia realmente menciona a manga entre frutas que podem ser consumidas cruas, cozidas ou assadas, e o trecho citado não aborda a combinação com leite nem seus efeitos. Porém, a expressão “sem restrições aparentes” não está explicitamente apoiada no texto citado e pode sugerir uma ausência de restrições que a evidência não afirma. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/e3c4121859fc70bb16991856f04b94bb
- v07 (veredito: 0.50): A mensagem é majoritariamente fiel: reconhece que a evidência associa a pandemia ao aumento da insegurança alimentar e que não comprova a causa 'comer mais em casa'. Porém, afirma que a fonte confirma esse aumento 'no Brasil', detalhe que não está explicitamente no trecho citado, que fala de indivíduos, famílias e comunidades em geral. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/0ae2d1ba0fc735f9d73ffb739cbcb227
- v06 (veredito: 0.50): A mensagem não atribui às fontes nenhum conteúdo falso e não afirma que a alegação é verdadeira, mas também não é fiel ao grau de cobertura da base: as evidências citadas tratam sim do tema, mencionando que ultraprocessados consumidos em excesso 'podem levar a problemas como ... câncer' e citando o estudo de coorte sobre consumo de ultraprocessados e risco de câncer (Fiolet et al., 2018). Dizer apenas que 'não foi possível concluir' e que 'não chegamos a uma resposta confiável' omite que há evidência parcial relevante (associação, e não causalidade em poucas semanas), o que torna a mensagem imprecisa sobre o que a base efetivamente cobre. Não é caso de nota 1 (há evidências citadas) nem de nota 0 (não contradiz nem inventa conteúdo das fontes), por isso 0,5. — https://us.cloud.langfuse.com/project/cmwi1cz2h00jhad0ezbr3zov1/traces/c598569e6c8b84c1950f79e843464b99

## Qualidade dos dados

**gemma3:12b:**
- Receitas: nenhum problema.
- Verificação: nenhum problema.
  - aviso: Os PDFs da base não estão nesta máquina: rode `dvc pull` para conferir os arquivos (docs/processo/dados-dvc.md). Conferi só o manifesto e as licenças.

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
