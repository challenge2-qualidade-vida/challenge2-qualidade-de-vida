# language: pt
Funcionalidade: DAG do Airflow para extração de receitas, retreino e canário
  Como equipe do EconoMIA
  Quero que as lacunas da base virem receitas revisadas, indexadas e avaliadas
  Para que o Miau-ricio responda mais perguntas sem piorar as respostas que já dá

  Cenário: Um pedido de extração válido é aceito
    Dado um pedido de extração no modo "extrair" com a lacuna "abobrinha, grão-de-bico"
    Quando a etapa ler_pedido roda
    Então o pedido é aceito com 1 lacuna

  Cenário: Um pedido sem lacunas no modo extrair é recusado
    Dado um pedido de extração no modo "extrair" sem lacunas
    Quando a etapa ler_pedido roda
    Então a etapa termina com erro dizendo que o pedido não tem lacunas

  Cenário: O pedido não leva identificador da pessoa nem da conversa
    Dado um pedido de extração com o campo "user_id"
    Quando a etapa ler_pedido roda
    Então a etapa termina com erro dizendo que o pedido tem campos não permitidos

  Cenário: A busca guarda no máximo 3 candidatos por lacuna
    Dado um buscador que devolve 5 páginas para a lacuna "abobrinha, grão-de-bico"
    Quando a etapa buscar_na_web roda
    Então ficam 3 candidatos para a lacuna

  Cenário: A busca envia só os nomes dos alimentos
    Dado um pedido com a pergunta de exemplo "Eu, Maria, quero algo com abobrinha"
    Quando a etapa buscar_na_web roda
    Então o buscador recebe só "abobrinha"

  Cenário: Uma página com receita estruturada vira uma receita extraída
    Dado uma página com uma receita em schema.org/Recipe
    Quando a etapa extrair_receitas roda
    Então a receita extraída tem nome, ingredientes, modo de preparo e URL de origem

  Cenário: Uma página sem receita reconhecível é descartada com o motivo
    Dado uma página sem dados schema.org/Recipe
    Quando a etapa extrair_receitas roda
    Então nenhuma receita é extraída
    E o relatório da etapa diz que a página não tem receita estruturada

  Cenário: As receitas extraídas vão para a base sem revisão humana
    Dado 2 receitas extraídas
    Quando a etapa gravar_na_base roda
    Então as 2 receitas são gravadas em receitas-web com a fonte e a licença declarada
    E a versão candidata é registrada no DVC
    E nenhum PR de revisão é aberto

  Cenário: Receitas que já estão na base não geram uma versão nova
    Dado que as 2 receitas extraídas já estão em receitas-web
    Quando a etapa gravar_na_base roda
    Então nenhuma versão nova é registrada no DVC
    E a execução termina sem reindexar

  Cenário: Uma receita sem licença declarada entra no índice
    Dado uma receita da web com a licença "não declarada"
    Quando as receitas da web são carregadas para a indexação
    Então a receita é carregada com a fonte

  Cenário: A reindexação cria uma coleção nova sem mexer na produção
    Dado a coleção da produção "base_conhecimento_e5_aaa111"
    E uma base com o hash "bbb222"
    Quando a etapa reindexar roda
    Então a coleção "base_conhecimento_e5_bbb222" é criada
    E o alias da produção continua apontando para "base_conhecimento_e5_aaa111"

  Cenário: A mesma base não é reindexada duas vezes
    Dado que a coleção "base_conhecimento_e5_bbb222" já existe
    E uma base com o hash "bbb222"
    Quando a etapa reindexar roda
    Então nenhuma coleção nova é criada

  Cenário: A coleção aprovada vai para o canário e a versão dos dados para o Git
    Dado uma avaliação da coleção nova dentro dos limites da aprovação
    Quando a etapa avaliar_e_promover roda
    Então o alias "canario" aponta para a coleção nova
    E o alias da produção não muda
    E a versão das receitas da web é enviada ao DagsHub
    E nenhum PR é aberto

  Cenário: A promoção manual abre o PR do ponteiro
    Dado uma coleção no canário com o manifesto das receitas da web
    Quando a pessoa roda promover-colecao com essa coleção
    Então o alias da produção aponta para a coleção
    E um PR para a develop é aberto só com o ponteiro receitas-web.dvc

  Cenário: A coleção reprovada é barrada e a pasta volta à versão anterior
    Dado uma avaliação da coleção nova fora dos limites da aprovação
    Quando a etapa avaliar_e_promover roda
    Então o alias "canario" não muda
    E as receitas da web voltam para a versão anterior do DVC
    E nada é enviado ao DagsHub
    E uma issue é aberta com o relatório da avaliação

  Cenário: A coleção nova guarda as versões dos dados
    Dado uma base com o md5 do DVC "abc123" nas receitas da web
    Quando a etapa reindexar roda
    Então o manifesto da coleção tem o hash da base e o md5 "abc123"

  Cenário: A mesma pessoa cai sempre na mesma variante
    Dado um identificador anônimo
    Quando a API escolhe a variante duas vezes para esse identificador
    Então as duas escolhas são iguais

  Cenário: Cerca de 10% das pessoas caem no canário
    Dado 10000 identificadores anônimos aleatórios
    Quando a API escolhe a variante de cada um
    Então entre 9% e 11% caem no canário

  Cenário: Um canário pior volta para a produção
    Dado um canário com taxa de encontrou 0,60 e a produção com 0,80 em 50 perguntas de cada
    Quando a comparação do canário roda
    Então o alias "canario" volta para a coleção da produção
    E uma issue é aberta com a comparação

  Cenário: O canário que volta leva as receitas da web de volta à versão da produção
    Dado um canário pior que a produção, com receitas da web que a produção não tem
    Quando a comparação do canário roda
    Então a pasta das receitas da web volta para o md5 da coleção da produção

  Cenário: Com poucas perguntas, o canário não é julgado
    Dado um canário com 5 perguntas
    Quando a comparação do canário roda
    Então nenhuma ação é tomada
    E o resultado diz que faltam perguntas para comparar
