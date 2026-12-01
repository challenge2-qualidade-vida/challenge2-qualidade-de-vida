# language: pt
Funcionalidade: Chat da Mia com texto e imagem
  Como pessoa que quer entender os gastos e aproveitar o que comprou
  Quero conversar com a Mia mandando texto ou a foto do recibo
  Para que ela chame o gato certo sem eu escolher a tela

  Contexto:
    Dado uma conversa aberta com a Mia

  Cenário: Pergunta sobre alimentação vai ao Miau-ricio
    Quando eu escrevo "O que fazer com banana muito madura?"
    Então a Mia aciona o "miauricio" com a intenção "receitas_e_alimentacao"
    E a resposta traz o texto do Miau-ricio com as fontes

  Cenário: Alegação vai à verificação
    Quando eu escrevo "É verdade que ovo aumenta o colesterol?"
    Então a Mia aciona a "mia" com a intenção "verificar_alegacao"
    E a verificação recebe só "Ovo aumenta o colesterol"
    E a resposta traz o veredito

  Cenário: Pergunta sobre gastos avisa que o Cifrão ainda não chegou
    Quando eu escrevo "Quanto gastei este mês?"
    Então a Mia aciona o "cifrao" com a intenção "ver_gastos"
    E a resposta diz que ainda não consigo mostrar os gastos

  Cenário: Foto do recibo vai ao Recibaldo
    Quando eu envio a foto de um recibo com o texto "O que posso cozinhar com isso?"
    Então a Mia aciona o "recibaldo" com a intenção "ler_recibo"
    E a Mia avisa que a leitura começou
    E a resposta só chega quando a leitura termina, com a nota lida

  Cenário: Receita com o que comprei usa o último recibo da conversa
    Dado que a conversa já tem um recibo lido com "tomate" e "cebola"
    Quando eu escrevo "Que receita posso fazer com o que comprei?"
    Então o Miau-ricio recebe a pergunta com "tomate" e "cebola"

  Cenário: Sem receita para a lista inteira, a Mia tenta menos alimentos
    Dado que a conversa já tem um recibo lido com "tomate" e "cebola"
    E que o Miau-ricio só encontra receita na segunda tentativa
    Quando eu escrevo "Que receita posso fazer com o que comprei?"
    Então o Miau-ricio recebe primeiro "tomate" e "cebola" e depois só "tomate"
    E a resposta traz o texto do Miau-ricio com as fontes

  Cenário: Resposta sem fonte não chega à tela
    Dado que o Miau-ricio diz que encontrou a resposta, mas sem nenhuma fonte
    Quando eu escrevo "Como guardar alface?"
    Então a Mia diz que não encontrou uma resposta com fonte
    E o texto do Miau-ricio não é mostrado

  Cenário: Veredito sem aprovação vai com aviso
    Dado que a verificação não aprovou a análise
    Quando eu escrevo "É verdade que feijão cura diabetes?"
    Então a resposta traz o aviso de que não foi possível concluir

  Cenário: Recibo com itens a conferir vai com aviso
    Dado que a leitura do recibo terminou com itens a conferir
    Quando eu envio a foto de um recibo com o texto "Quanto gastei?"
    Então a resposta traz o aviso de revisão

  Cenário: Leitura demorada
    Dado que a leitura do recibo não termina no tempo de espera
    Quando eu envio a foto de um recibo com o texto "O que comprei?"
    Então a Mia avisa que a leitura continua e manda acompanhar na tela Recibo

  Cenário: A memória guarda a conversa
    Quando eu escrevo "O que fazer com banana muito madura?"
    Então a memória da conversa tem a minha mensagem e a resposta do "miauricio"

  Cenário: Mensagem vazia é recusada
    Quando eu envio uma mensagem sem texto e sem arquivo
    Então a API responde 400

  Cenário: Conversa inexistente
    Quando eu escrevo numa conversa que não existe
    Então a API responde 404
