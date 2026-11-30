# language: pt

Funcionalidade: OCR de imagens de comprovantes com confirmação das leituras duvidosas
  Como pessoa usuária do EconoMIA
  Quero que o sistema leia a foto da minha nota fiscal e só me pergunte o que ficou em dúvida
  Para registrar minhas compras sem digitar tudo e sem dados errados nos cálculos

  Contexto:
    Dado que o limite de confiança para revisão é 0,90
    E que o limite de confiança da página para foto ilegível é 0,75

  Cenário: Nota lida sem dúvidas fica pronta
    Dado uma foto de nota fiscal em que todas as palavras foram lidas com confiança acima de 0,90
    E em que a soma dos itens fecha com o total
    Quando o worker processar a imagem
    Então o documento deve ficar com a situação "concluido"
    E todos os itens devem ficar com a situação "confirmado"
    E o sistema não deve pedir revisão

  Cenário: Item com palavra de baixa confiança vai para confirmação
    Dado uma foto de nota fiscal em que a descrição de um item foi lida com confiança 0,62
    Quando o worker processar a imagem
    Então esse item deve ficar com a situação "a_confirmar"
    E o motivo de revisão deve ser "confianca_baixa"
    E os outros itens devem continuar "confirmado"

  Cenário: Valor incoerente com quantidade e preço vai para confirmação mesmo com confiança alta
    Dado uma foto de nota fiscal com o item "PEITO BOVINO KG" de 0,606 kg a R$ 34,99
    E o valor do item foi lido como R$ 27,20 com confiança 0,99
    Quando o worker processar a imagem
    Então o item deve ficar com a situação "a_confirmar"
    E o motivo de revisão deve ser "valor_incoerente"

  Cenário: Arredondamento de item por peso não é tratado como erro
    Dado uma foto de nota fiscal com o item "TOMATE ITALIA KG" de 0,405 kg a R$ 13,49
    E o valor do item foi lido como R$ 5,46
    Quando o worker processar a imagem
    Então o item deve ficar com a situação "confirmado"

  Cenário: Soma dos itens que não fecha com o total marca o documento
    Dado uma foto de nota fiscal com total de R$ 36,06
    E a soma dos itens lidos, menos os descontos, dá R$ 35,06
    Quando o worker processar a imagem
    Então o documento deve ficar com a situação "revisao_pendente"
    E o motivo de revisão do documento deve ser "soma_nao_fecha"

  Cenário: Fallback recupera um campo que o OCR principal não leu
    Dado uma foto de nota fiscal em que o docTR não leu o CNPJ do emitente
    E o RapidOCR lê o CNPJ na mesma página
    Quando o worker processar a imagem
    Então o CNPJ do emitente deve vir da leitura do RapidOCR
    E o campo deve ficar com a situação "confirmado"

  Cenário: Leituras divergentes entre os dois OCRs vão para confirmação
    Dado uma foto de nota fiscal em que um item falhou numa verificação de leitura
    E o docTR leu o valor do item como R$ 3,49
    E o RapidOCR leu o valor do mesmo item como R$ 3,40
    Quando o worker processar a imagem
    Então o item deve ficar com a situação "a_confirmar"
    E o motivo de revisão deve ser "leituras_divergentes"
    E a resposta deve trazer as duas leituras

  Cenário: Foto ilegível pede outra foto
    Dado uma foto tremida com confiança média da página de 0,62
    Quando o worker processar a imagem
    Então o documento deve ficar com a situação "foto_ilegivel"
    E a resposta não deve trazer itens
    E o sistema deve pedir que a pessoa envie outra foto

  Cenário: Pessoa confirma um item a confirmar
    Dado um documento com o item 5 na situação "a_confirmar"
    Quando a pessoa confirmar o item 5
    Então o item 5 deve ficar com a situação "confirmado"
    E o valor do item deve continuar o mesmo

  Cenário: Pessoa corrige o valor de um item
    Dado um documento com o item 2 na situação "a_confirmar" e valor de R$ 0,86
    Quando a pessoa corrigir o valor do item 2 para R$ 0,66
    Então o item 2 deve ficar com a situação "confirmado" e valor de R$ 0,66

  # Pendente: depende do Cifrão (análise de preços), ainda não implementado
  @pendente
  Cenário: Item a confirmar não entra nos cálculos
    Dado um documento com um item na situação "a_confirmar"
    Quando o Cifrão pedir os itens do documento para análise de preços
    Então o item a confirmar não deve ser entregue
    E os itens confirmados devem ser entregues

  # Pendente: o evento ExtracaoRevisada ainda não é publicado (só o estado muda)
  @pendente
  Cenário: Revisão concluída gera o evento de extração revisada
    Dado um documento com a situação "revisao_pendente"
    Quando a pessoa confirmar ou corrigir todos os itens a confirmar
    Então o documento deve ficar com a situação "concluido"
    E o evento "ExtracaoRevisada" deve ser publicado

  Cenário: CPF e nome do consumidor não ficam registrados
    Dado uma foto de nota fiscal com o CPF e o nome do consumidor impressos
    Quando o worker processar a imagem
    Então o texto guardado e registrado não deve conter o CPF nem o nome
    E o CPF não deve aparecer no resultado da leitura

  Cenário: Nota de mercado com pergunta de receita vai para o Miau-ricio
    Dado uma nota de mercado lida com os alimentos "TOMATE ITALIA KG" e "PEITO BOVINO KG"
    Quando a pessoa perguntar "O que posso cozinhar com isso e arroz?"
    Então o Miau-ricio deve receber "Que receita posso fazer com tomate, carne bovina e arroz?"
    E a resposta deve ser a receita do Miau-ricio

  Cenário: Nota de farmácia com alimento pede confirmação
    Dado uma nota de farmácia lida com o alimento "CHOC PRESTIGIO 33G"
    Quando a pessoa perguntar "Quero uma receita"
    Então a resposta deve dizer que é uma nota fiscal de farmácia
    E deve citar o item "CHOC PRESTIGIO 33G" e pedir confirmação

  Cenário: Nota de farmácia sem alimento não gera receita
    Dado uma nota de farmácia lida sem nenhum alimento
    Quando a pessoa perguntar "Quero uma receita"
    Então a resposta deve dizer que não encontrou itens que possam ser usados numa receita

  Cenário: Nota concluída soma no gasto do mês
    Dado uma nota de mercado de R$ 36,06 emitida em 26/11/2026 e sem pendências
    Quando a leitura terminar para a pessoa com identificador anônimo
    Então o gasto de mercado de 2026-11 dessa pessoa deve aumentar R$ 36,06

