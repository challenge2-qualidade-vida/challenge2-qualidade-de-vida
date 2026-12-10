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

  Cenário: As receitas extraídas vão para um PR de revisão, nunca direto para o índice
    Dado 2 receitas extraídas
    Quando a etapa abrir_revisao roda
    Então um PR para a develop é aberto com as 2 receitas e as entradas no fontes.json
    E as entradas têm a licença "a conferir"
    E nenhuma coleção do Qdrant é criada

  Cenário: Um pedido repetido não abre um segundo PR
    Dado um PR de revisão aberto para a lacuna "abobrinha, grão-de-bico"
    Quando a etapa abrir_revisao roda de novo com a mesma lacuna
    Então nenhum PR novo é aberto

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

  Cenário: A coleção aprovada vai para o canário
    Dado uma avaliação da coleção nova dentro dos limites da aprovação
    Quando a etapa promover_ou_barrar roda
    Então o alias "canario" aponta para a coleção nova
    E o alias da produção não muda

  Cenário: A coleção reprovada é barrada e abre uma issue
    Dado uma avaliação da coleção nova fora dos limites da aprovação
    Quando a etapa promover_ou_barrar roda
    Então o alias "canario" não muda
    E uma issue é aberta com o relatório da avaliação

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

  Cenário: Com poucas perguntas, o canário não é julgado
    Dado um canário com 5 perguntas
    Quando a comparação do canário roda
    Então nenhuma ação é tomada
    E o resultado diz que faltam perguntas para comparar
