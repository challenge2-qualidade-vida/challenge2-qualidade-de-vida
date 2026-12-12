# language: pt
Funcionalidade: Receitas e recibos depois do teste da produção
  Como pessoa que usa o EconoMIA
  Quero que os alimentos da nota, as receitas e o meu retorno funcionem juntos
  Para conseguir uma receita com o que comprei e saber o que acontece com o meu pedido

  Cenário: Um alimento da tabela TACO é marcado na nota
    Dado uma nota com o item "MELAO VALENCIANO KG"
    Quando o Recibaldo classifica a nota
    Então o item "MELAO VALENCIANO KG" é alimento
    E o nome do alimento para a receita é "melão"

  Cenário: Bebidas da TACO não viram alimento
    Dado uma nota com o item "CERVEJA LATA 350ML"
    Quando o Recibaldo classifica a nota
    Então o item "CERVEJA LATA 350ML" não é alimento

  Cenário: A pessoa marca um item como alimento na revisão
    Dado uma nota lida com o item "PITAYA KG" que não é alimento
    Quando a pessoa marca o item 0 como alimento na revisão
    Então o item "PITAYA KG" é alimento
    E a revisão aprova alimentos para a receita

  Cenário: A pessoa desmarca um item como alimento na revisão
    Dado uma nota lida com o item "MASSA FOLHADA ROMENA" que é alimento
    Quando a pessoa desmarca o item 0 como alimento na revisão
    Então o item "MASSA FOLHADA ROMENA" não é alimento

  Cenário: A Mia entende que a pessoa fala da nota anexada
    Quando a pessoa escreve "o que consigo fazer com os itens da nota fiscal anexada"
    Então a Mia usa o último recibo

  Cenário: A Mia lista os itens da última nota sem o LLM
    Dado uma conversa com uma nota lida com "BANANA CATURRA KG" e "AGUA SANTA CATARINA"
    Quando a pessoa pergunta "quais sao os ingredientes que estavam na nota fiscal anexada?"
    Então a intenção é "ver_recibo"
    E a resposta lista "BANANA CATURRA KG" e "AGUA SANTA CATARINA"

  Cenário: Sem nota na conversa, a Mia pede a foto
    Dado uma conversa sem nota
    Quando a pessoa pergunta "quais itens estavam na nota?"
    Então a resposta pede a foto do recibo

  Cenário: "Sem banana" tira o alimento da receita
    Dado os alimentos da nota "banana, manga, melão"
    Quando a pessoa pede "receitas dos itens da nota sem banana e sem manga"
    Então a busca de receitas usa só "melão"

  Cenário: A resposta do Miau-ricio traz cada receita citada
    Dado uma resposta do Miau-ricio que cita a receita "Loucura de Manga" como fonte 1
    Quando a resposta vai para a API
    Então a receita "Loucura de Manga" vem com o número 1, o texto completo e o que falta

  Cenário: O 👎 com alimentos abre uma busca de receitas
    Dado uma resposta do Miau-ricio para "receita com banana melao e manga"
    Quando a pessoa avalia a resposta com 👎
    Então uma busca de receitas é aberta com os alimentos "banana, manga, melão"
    E a busca vai para a fila "retreino"

  Cenário: O 👎 sem alimentos não abre busca
    Dado uma resposta do Miau-ricio para "como guardar folhas na geladeira"
    Quando a pessoa avalia a resposta com 👎
    Então nenhuma busca de receitas é aberta

  Cenário: A busca termina com receitas
    Dado uma busca de receitas aberta com o alimento "melão"
    E um site que devolve uma receita de "Salada de melão"
    Quando o worker roda a busca
    Então a busca fica "concluida" com a receita "Salada de melão"

  Cenário: A busca termina sem receitas
    Dado uma busca de receitas aberta com o alimento "melão"
    E nenhum site devolve receitas
    Quando o worker roda a busca
    Então a busca fica "sem_resultado"

  Cenário: A pessoa vê só as próprias buscas
    Dado uma busca concluída da pessoa A e uma da pessoa B
    Quando a pessoa A lista as buscas
    Então ela vê só a própria busca
