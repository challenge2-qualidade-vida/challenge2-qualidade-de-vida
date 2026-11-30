# language: pt

Funcionalidade: Informação nutricional pela tabela TACO
  Como pessoa usuária do EconoMIA
  Quero saber as calorias e os nutrientes de um alimento
  Para comer melhor sabendo que o número veio de uma fonte oficial, e não de um palpite do LLM

  Contexto:
    Dado o catálogo nutricional da TACO

  Cenário: Pergunta de calorias responde com o valor da TACO e a fonte
    Quando a pessoa perguntar "Quantas calorias tem o arroz branco cozido?"
    Então a resposta deve usar o alimento "Arroz, tipo 1, cozido"
    E o texto deve conter "Energia: 128 kcal"
    E a resposta deve citar a TACO como fonte
    E o LLM não deve ser chamado

  Cenário: O valor que o RAG errava sai certo
    Quando a pessoa perguntar "Quanta proteína tem um ovo de galinha cozido?"
    Então a resposta deve usar o alimento "Ovo, de galinha, inteiro, cozido/10minutos"
    E o texto deve conter "Proteína: 13,3 g"
    E o texto não deve conter "Energia"

  Cenário: Pedido geral traz os nutrientes principais
    Quando a pessoa perguntar "Qual o valor nutricional do feijão carioca cozido?"
    Então o texto deve conter "Energia: 76 kcal"
    E o texto deve conter "Proteína: 4,8 g"
    E o texto deve conter "Carboidrato: 13,6 g"
    E o texto deve conter "Fibra alimentar: 8,5 g"

  Cenário: Traço e não analisado não viram zero
    Quando a pessoa perguntar "Quanto de gordura e de colesterol tem a cerveja pilsen?"
    Então o texto deve conter "Gorduras totais (lipídeos): traços"
    E o texto deve conter "Colesterol: não analisado na TACO"

  Cenário: Pergunta vaga lista as outras versões do alimento
    Quando a pessoa perguntar "Quantas calorias tem a batata?"
    Então o texto deve conter "outras versões desse alimento"
    E o texto deve conter "batata, inglesa, cozida"

  Cenário: Alimento fora da TACO não vira estimativa do LLM
    Quando a pessoa perguntar "Quantas calorias tem um Big Mac?"
    Então a resposta deve dizer que não encontrou o alimento na TACO
    E a busca na base de conhecimento não deve ser feita
    E o LLM não deve ser chamado

  Cenário: Pergunta que não é nutricional segue para o RAG
    Quando a pessoa perguntar "Como conservar alface na geladeira?"
    Então a busca na base de conhecimento deve ser feita
