# language: pt
Funcionalidade: Avaliação de ponta a ponta pela API
  Como equipe do EconoMIA
  Quero medir as respostas pela API, com o LLM do servidor, e conferir os dados que elas usam
  Para decidir a troca do LLM da produção com números do caminho real

  Cenário: A avaliação das receitas pela API dá as mesmas métricas da CLI
    Dado uma API que responde a pergunta "Como faço bolo de cenoura?" citando o trecho do documento esperado
    Quando a avaliação das receitas roda pela API
    Então o comportamento obtido é "responder"
    E a fonte esperada foi citada
    E o Hit@5 é 1
    E o resultado grava o caminho "api" e a sessão da execução

  Cenário: Uma recusa pela API conta como recusa correta
    Dado uma API que responde que não encontrou a informação
    E uma pergunta com o comportamento esperado "nao_encontrar"
    Quando a avaliação das receitas roda pela API
    Então a pergunta conta como recusa correta

  Cenário: A avaliação da verificação pela API registra a classificação e os retornos
    Dado uma API que classifica a alegação como "parcial" com 1 retorno para o "analysis"
    E um caso com a classificação esperada "parcial"
    Quando a avaliação da verificação roda pela API
    Então o caso acerta a classificação
    E o caso registra 1 retorno para o "analysis"

  Cenário: Todas as perguntas da execução vão na mesma sessão
    Dado uma execução da avaliação pela API com 3 perguntas
    Quando a avaliação roda
    Então as 3 requisições levam o mesmo cabeçalho X-Conversa

  Cenário: A API fora do ar interrompe a avaliação com uma mensagem clara
    Dado uma URL de API que não responde
    Quando a avaliação das receitas roda pela API
    Então a avaliação termina com erro dizendo que a API não respondeu

  Cenário: PDF sem entrada no manifesto é apontado
    Dado um PDF "artigo.pdf" na base de evidências sem entrada no fontes.json
    Quando a conferência de dados roda
    Então a conferência aponta o arquivo "artigo.pdf" sem entrada no manifesto
    E o comando sai com código diferente de zero

  Cenário: Sem os PDFs locais, a conferência só olha o manifesto
    Dado o fontes.json completo e nenhum PDF na máquina
    Quando a conferência de dados roda
    Então a conferência avisa para rodar "dvc pull"
    E não aponta problema

  Cenário: Pergunta de avaliação sem gabarito é apontada
    Dado uma pergunta com o comportamento "responder" e sem esperados
    Quando a conferência de dados roda
    Então a conferência aponta a pergunta sem gabarito

  Cenário: Coleção do Qdrant menor que o manifesto é apontada
    Dado um manifesto de indexação com 6151 trechos
    E a coleção do Qdrant com 6000 pontos
    Quando a conferência de dados roda
    Então a conferência aponta a diferença de 151 trechos

  Cenário: Notas do juiz entram no resultado e as que faltam ficam sem nota
    Dado um resultado com 3 perguntas na sessão da execução
    E o juiz deu notas de fidelidade a 2 delas
    Quando a coleta das notas termina no tempo limite
    Então o resultado grava a média de fidelidade das 2 notas
    E registra 1 pergunta sem nota
