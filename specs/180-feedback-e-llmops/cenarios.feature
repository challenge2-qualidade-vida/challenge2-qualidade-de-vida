# language: pt
Funcionalidade: Avaliação da pessoa, consentimento e melhorias de LLMOps (fases 1 e 2)
  Como equipe do EconoMIA
  Quero que a pessoa diga se a resposta serviu, aceite o uso dos dados e que a produção seja observável e protegida
  Para melhorar as respostas com segurança e transparência

  # --- fase 1 -------------------------------------------------------------------------

  Cenário: O juiz tem uma regra para a produção e outra para o desenvolvimento
    Dado os evaluators de fidelidade e relevância no Langfuse
    Quando o comando criar-avaliadores roda com amostra de 20% na produção e de 100% no local
    Então a regra "miau-ricio: juiz no tráfego real" filtra só o ambiente "producao" com amostra de 20%
    E a regra "miau-ricio: juiz no desenvolvimento" filtra só o ambiente "local" com amostra de 100%

  Cenário: Cada requisição ganha um identificador e um log em JSON
    Quando a pessoa faz uma pergunta ao Miau-ricio
    Então a resposta traz o cabeçalho X-Id-Da-Requisicao
    E o log "requisicao_concluida" sai em JSON com a rota, o status e a duração
    E o log não traz o texto da pergunta

  Cenário: Passar do limite de requisições devolve 429
    Dado o limite de 2 requisições por minuto nas rotas com LLM
    Quando a mesma pessoa faz 3 perguntas no mesmo minuto
    Então a terceira resposta é 429 em Problem Details com o cabeçalho Retry-After

  Cenário: Sem o Redis, o limite deixa a requisição passar
    Dado o Redis do limite fora do ar
    Quando a pessoa faz uma pergunta ao Miau-ricio
    Então a pergunta é respondida

  Cenário: A saúde das dependências aponta o Ollama fora do ar
    Dado o Ollama fora do ar e as outras dependências no ar
    Quando a equipe consulta a saúde das dependências
    Então a resposta é 503
    E a dependência "ollama" aparece com falha
    E a resposta não expõe endereços internos

  # --- fase 2: consentimento -----------------------------------------------------------

  Cenário: Sem o consentimento, os agentes não respondem
    Dado uma pessoa que não aceitou o termo de consentimento
    Quando a pessoa faz uma pergunta ao Miau-ricio
    Então a resposta é 403 em Problem Details com o link do termo

  Cenário: Com o termo aceito, os agentes respondem
    Dado uma pessoa que aceitou a versão atual do termo
    Quando a pessoa faz uma pergunta ao Miau-ricio
    Então a pergunta é respondida

  Cenário: Uma versão nova do termo pede um aceite novo
    Dado uma pessoa que aceitou uma versão antiga do termo
    Quando a pessoa consulta o consentimento
    Então o consentimento aparece como não aceito para a versão atual

  Cenário: A pessoa revoga o consentimento
    Dado uma pessoa que aceitou a versão atual do termo
    Quando a pessoa revoga o consentimento
    E a pessoa faz uma pergunta ao Miau-ricio
    Então a resposta é 403 em Problem Details com o link do termo

  Cenário: O termo é público
    Quando alguém lê o termo de consentimento sem identificador
    Então a resposta traz a versão atual e o texto, com o Langfuse e o LLM juiz entre os destinos dos dados

  # --- fase 2: avaliação da pessoa -----------------------------------------------------

  Cenário: A resposta traz o identificador para ser avaliada
    Dado uma pessoa que aceitou a versão atual do termo
    Quando a pessoa faz uma pergunta ao Miau-ricio
    Então a resposta traz o id_da_resposta

  Cenário: A pessoa avalia uma resposta como não útil, pedindo uma receita
    Dado uma pessoa que aceitou a versão atual do termo
    E uma resposta do Miau-ricio à pergunta "Tem receita com chuchu?"
    Quando a pessoa avalia a resposta como não útil, com o motivo "nao_encontrou_receita" e o comentário "torta de chuchu"
    Então a avaliação é gravada com a pergunta, o motivo e o comentário
    E o Langfuse recebe o score "avaliacao_da_pessoa" com valor 0 no trace da resposta

  Cenário: Vale a última avaliação da pessoa
    Dado uma pessoa que aceitou a versão atual do termo
    E uma resposta do Miau-ricio à pergunta "Tem receita com chuchu?"
    Quando a pessoa avalia a resposta como não útil, com o motivo "resposta_errada" e o comentário ""
    E a pessoa avalia a resposta como útil
    Então existe uma só avaliação dessa pessoa para a resposta, marcada como útil

  Cenário: Dados pessoais no comentário são mascarados
    Dado uma pessoa que aceitou a versão atual do termo
    E uma resposta do Miau-ricio à pergunta "Tem receita com chuchu?"
    Quando a pessoa avalia a resposta como não útil, com o motivo "outro" e o comentário "me liga no 61 99999-0000"
    Então o comentário gravado não traz o telefone

  Cenário: Avaliar uma resposta que a API não emitiu dá 404
    Dado uma pessoa que aceitou a versão atual do termo
    Quando a pessoa avalia como útil a resposta "00000000000000000000000000000000"
    Então a resposta é 404 em Problem Details

  Cenário: Motivo desconhecido dá 422
    Dado uma pessoa que aceitou a versão atual do termo
    E uma resposta do Miau-ricio à pergunta "Tem receita com chuchu?"
    Quando a pessoa avalia a resposta como não útil, com o motivo "nao_gostei" e o comentário ""
    Então a resposta é 422 em Problem Details

  Cenário: A curadoria separa os pedidos de receita dos candidatos à regressão
    Dado as avaliações gravadas:
      | pergunta                   | util | motivo                | comentario        |
      | Tem receita com chuchu?    | não  | nao_encontrou_receita | Torta de chuchu   |
      | Tem receita com chuchu?    | não  | nao_encontrou_receita | torta de  chuchu  |
      | Quanto tempo dura o ovo?   | não  | resposta_errada       |                   |
      | Como guardar alface?       | sim  |                       |                   |
    Quando a curadoria roda
    Então os pedidos de receita trazem "torta de chuchu" com 2 pedidos
    E os candidatos à regressão trazem só "Quanto tempo dura o ovo?"

  # --- fase 2b: conta, e-mail, Google e histórico --------------------------------------

  Cenário: O cadastro cria a conta não verificada e manda o link por e-mail
    Quando a pessoa se cadastra com o e-mail "ana@exemplo.test" e a senha "senha-forte-1"
    Então a resposta é 201 com a verificação pendente
    E um e-mail com o link de verificação é enviado para "ana@exemplo.test"
    E a senha não fica guardada em texto

  Cenário: Sem o e-mail verificado, o login é recusado
    Dado uma conta cadastrada com o e-mail "ana@exemplo.test" e a senha "senha-forte-1"
    Quando a pessoa entra com o e-mail "ana@exemplo.test" e a senha "senha-forte-1"
    Então a resposta é 403 em Problem Details

  Cenário: O link do e-mail verifica a conta e o login abre a sessão
    Dado uma conta cadastrada com o e-mail "ana@exemplo.test" e a senha "senha-forte-1"
    Quando a pessoa abre o link de verificação do e-mail
    E a pessoa entra com o e-mail "ana@exemplo.test" e a senha "senha-forte-1"
    Então a sessão é aberta com o token de acesso e o cookie de renovação
    E a sessão traz o identificador anônimo da conta

  Cenário: Senha errada não entra
    Dado uma conta verificada com o e-mail "ana@exemplo.test" e a senha "senha-forte-1"
    Quando a pessoa entra com o e-mail "ana@exemplo.test" e a senha "outra-senha-9"
    Então a resposta é 401 em Problem Details

  Cenário: A renovação troca o cookie e o antigo deixa de valer
    Dado uma pessoa logada
    Quando a sessão é renovada
    Então a sessão é aberta com o token de acesso e o cookie de renovação
    E o cookie antigo não renova mais

  Cenário: O primeiro login pelo Google cria a conta já verificada
    Dado um ID token válido do Google para "bia@exemplo.test"
    Quando a pessoa entra com o Google
    Então a sessão é aberta com o token de acesso e o cookie de renovação
    E a conta de "bia@exemplo.test" está verificada

  Cenário: Um ID token de outro público é recusado
    Dado um ID token do Google emitido para outro aplicativo
    Quando a pessoa entra com o Google
    Então a resposta é 401 em Problem Details

  Cenário: O histórico guarda as conversas da pessoa logada por 3 dias
    Dado uma pessoa logada que aceitou o termo
    Quando a pessoa faz a pergunta "Como conservar alface?" logada
    E a pessoa consulta o histórico
    Então o histórico traz a pergunta "Como conservar alface?" com a resposta

  Cenário: Conversas com mais de 3 dias somem do histórico
    Dado uma pessoa logada com uma conversa de 4 dias atrás no histórico
    Quando a pessoa consulta o histórico
    Então o histórico está vazio

  Cenário: Sem login, não há histórico
    Quando alguém consulta o histórico sem estar logado
    Então a resposta é 401 em Problem Details
