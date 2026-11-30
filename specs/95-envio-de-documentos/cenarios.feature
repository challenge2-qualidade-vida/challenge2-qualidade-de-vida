# language: pt
Funcionalidade: Envio de imagens e PDFs no frontend
  Como pessoa que fez compras no mercado
  Quero enviar a foto ou o PDF da nota fiscal com uma pergunta
  Para entender o que comprei sem digitar os itens

  Cenário: Enviar uma imagem com pergunta
    Dado uma imagem "nota.jpg" de 2 MB
    E a pergunta "Quanto gastei com hortifrúti?"
    Quando eu envio o documento
    Então a API recebe a pergunta e o arquivo no mesmo envio
    E a API responde que o documento foi encaminhado
    E a tela consulta o resultado até a leitura terminar
    E vejo a resposta do assistente
    E vejo os itens extraídos com os valores em reais

  Cenário: Enviar um PDF com pergunta
    Dado um PDF "nota.pdf" de 1 MB
    E a pergunta "Qual foi o item mais caro?"
    Quando eu envio o documento
    Então vejo a resposta do assistente

  Cenário: Item com confiança baixa aparece para conferir
    Dado uma resposta com um item marcado para revisão
    Quando a tela mostra os itens extraídos
    Então o item aparece destacado com "conferir"
    E o motivo aparece em linguagem simples

  Cenário: Estado do processamento
    Dado uma resposta com o status "encaminhado"
    Quando a tela mostra o resultado
    Então vejo que o documento foi encaminhado para leitura
    E a tela não diz que a extração foi concluída

  Cenário: Leitura que falhou
    Dado que a consulta devolve o status "falhou" com a mensagem "Não foi possível processar o documento enviado."
    Quando a tela mostra o resultado
    Então aparece a mensagem "Não foi possível processar o documento enviado."
    E a tela para de consultar
    E a tela não diz que a extração foi concluída

  Cenário: Leitura que demora
    Dado que a consulta devolve o status "processando" nas 80 tentativas
    Quando acabam as tentativas
    Então a tela para de consultar
    E aparece o aviso de que a leitura está demorando

  Cenário: Item sem quantidade ou valor
    Dado um item extraído sem quantidade, unidade nem valor
    Quando a tela mostra os itens extraídos
    Então a quantidade e o valor aparecem como "—"

  Esquema do Cenário: Erros conferidos antes do envio
    Dado <situacao>
    Quando eu envio o documento
    Então aparece o aviso "<aviso>"
    E a API não é chamada

    Exemplos:
      | situacao                             | aviso                                   |
      | a pergunta vazia                     | Escreva uma pergunta sobre o documento. |
      | nenhum arquivo escolhido             | Escolha uma imagem ou um PDF.           |
      | um arquivo "planilha.xlsx"           | Envie uma imagem (JPEG ou PNG) ou um PDF. |
      | um arquivo "nota.webp"               | Envie uma imagem (JPEG ou PNG) ou um PDF. |
      | um arquivo vazio                     | O arquivo está vazio.                   |
      | uma imagem de 11 MB                  | O arquivo pode ter até 10 MB.           |

  Cenário: Erro da API
    Dado que a API responde 415 com a mensagem "Formato de arquivo não suportado"
    Quando eu envio o documento
    Então aparece a mensagem "Formato de arquivo não suportado"

  Cenário: Tela desligada por padrão
    Dado o site sem a flag "documentos"
    Quando eu abro o site
    Então a aba Documento não aparece

  Cenário: Revisar um item lido errado
    Dado uma resposta com o item "CENDURA KG" para conferir
    Quando eu corrijo a descrição para "CENOURA KG" e envio a revisão
    Então a API recebe a ação "corrigir" para esse item
    E vejo a nova resposta e a nota sem pendências

  Cenário: Nota de farmácia com alimento
    Dado uma nota de farmácia com o alimento "CHOC PRESTIGIO 33G"
    E a resposta pergunta se o alimento pode ser usado na receita
    Quando eu respondo "Sim, usar na receita"
    Então a API recebe a ação "confirmar" para o chocolate
    E vejo a receita

  Cenário: Foto ilegível
    Dado que a consulta devolve o status "foto_ilegivel"
    Quando a tela mostra o resultado
    Então aparece o pedido de outra foto
    E a tela não mostra itens

  Cenário: Gasto do mês
    Dado uma nota de mercado sem pendências com gasto de R$ 36,06 e acumulado de R$ 72,12 em novembro de 2026
    Quando a tela mostra o resultado
    Então vejo "Gasto com mercado em novembro de 2026: R$ 72,12"

  Cenário: Identificador anônimo no envio
    Quando eu envio o documento
    Então o envio leva o identificador anônimo no cabeçalho "X-Identificador-Anonimo"
