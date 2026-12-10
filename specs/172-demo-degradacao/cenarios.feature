# language: pt
Funcionalidade: Demonstração de degradação e recuperação da qualidade das respostas
  Como equipe do EconoMIA
  Quero provocar uma queda de qualidade nas respostas do Miau-ricio fora da produção
  Para mostrar o monitoramento detectando, alertando e o sistema voltando ao normal

  Cenário: A API de demonstração usa o prompt do rótulo configurado
    Dado a configuração PROMPT_DE_RESPOSTA "resposta_com_fontes@degradado"
    Quando a API de demonstração responde uma pergunta
    Então o prompt lido é "miau-ricio/resposta_com_fontes" com o rótulo "degradado"
    E os outros prompts do Miau-ricio continuam com o rótulo "production"

  Cenário: A demonstração registra no ambiente próprio
    Dado a configuração LANGFUSE_AMBIENTE "demo"
    Quando a API de demonstração responde uma pergunta
    Então o registro da pergunta no Langfuse fica no ambiente "demo"

  Cenário: A regra do juiz da demonstração avalia todas as respostas do ambiente demo
    Dado os evaluators de fidelidade e relevância no Langfuse
    Quando o comando criar-avaliadores roda com a opção --demo
    Então existe a regra "miau-ricio: juiz na demonstração" com amostra de 100%
    E a regra filtra o ambiente "demo" e a observação "miau-ricio.pergunta"
    E as regras do tráfego real e do ponta a ponta não mudam

  Cenário: Rodar o --demo de novo não duplica a regra
    Dado a regra "miau-ricio: juiz na demonstração" já criada
    Quando o comando criar-avaliadores roda com a opção --demo
    Então continua existindo uma única regra com esse nome

  Cenário: Cada lote vai numa sessão própria
    Dado uma demonstração com as etapas "base", "degradado" e "recuperado"
    Quando o script da demonstração roda
    Então as perguntas de cada etapa levam o mesmo X-Conversa
    E as três etapas têm X-Conversa diferentes

  Cenário: Os lotes usam as mesmas perguntas na mesma ordem
    Dado a quantidade de 20 perguntas por lote
    Quando o script da demonstração monta os lotes
    Então os três lotes têm as mesmas 20 perguntas com comportamento esperado "responder", na mesma ordem

  Cenário: O relatório aponta a degradação pela fidelidade
    Dado a fidelidade média de 0,92 no lote "base"
    E a fidelidade média de 0,55 no lote "degradado"
    Quando o relatório da demonstração é gerado
    Então a diferença de fidelidade do lote "degradado" é -0,37
    E o relatório diz que a degradação foi detectada

  Cenário: O relatório aponta a degradação pela fonte citada, mesmo sem as notas do juiz
    Dado a taxa de fonte_citada de 95% no lote "base"
    E a taxa de fonte_citada de 60% no lote "degradado"
    E nenhuma nota do juiz no lote "degradado"
    Quando o relatório da demonstração é gerado
    Então o relatório diz que a degradação foi detectada
    E o relatório mostra 20 respostas sem nota no lote "degradado"

  Cenário: Uma queda pequena não conta como degradação
    Dado a fidelidade média de 0,92 no lote "base"
    E a fidelidade média de 0,85 no lote "degradado"
    E a taxa de fonte_citada de 95% nos dois lotes
    Quando o relatório da demonstração é gerado
    Então o relatório diz que a degradação não foi detectada

  Cenário: O relatório confirma a recuperação
    Dado a fidelidade média de 0,92 no lote "base"
    E a fidelidade média de 0,88 no lote "recuperado"
    E a taxa de fonte_citada de 95% no lote "base" e de 90% no lote "recuperado"
    Quando o relatório da demonstração é gerado
    Então o relatório diz que a recuperação foi confirmada

  Cenário: Resposta sem nota do juiz não conta como zero
    Dado um lote com 20 respostas e 18 notas de fidelidade com média 0,9
    Quando o relatório da demonstração é gerado
    Então a fidelidade média do lote é 0,9
    E o relatório mostra 2 respostas sem nota

  Cenário: A demonstração nunca mexe no rótulo production
    Quando o script da demonstração roda as três etapas
    Então nenhum rótulo de prompt é movido no Langfuse
    E a configuração da produção não é alterada

  Cenário: Com o Ollama fora do ar, a API responde 503 com Problem Details
    Dado o Ollama fora do ar
    Quando a pessoa faz uma pergunta ao Miau-ricio
    Então a API responde 503 no formato Problem Details
    E a mensagem diz que o serviço está indisponível no momento

  Cenário: Quando o Ollama volta, a API volta a responder sem reiniciar
    Dado o Ollama fora do ar e uma pergunta respondida com 503
    Quando o Ollama volta a responder
    E a pessoa faz a mesma pergunta
    Então a API responde a pergunta normalmente
