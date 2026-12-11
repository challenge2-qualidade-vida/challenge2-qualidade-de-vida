# language: pt

Funcionalidade: Registro e consulta de gastos pelo Cifrão
  Como pessoa usuária do EconoMIA
  Quero que meus documentos revisados sejam registrados como gastos
  Para consultar meus gastos mensais e meu histórico financeiro

  Cenário: Registrar o gasto de um documento revisado
    Dado que existe um documento revisado sem pendências de confirmação
    E que o documento possui identificador, pessoa, mês, categoria e valor pago
    Quando o Cifrão registrar o gasto do documento
    Então deve existir um registro financeiro associado ao documento
    E o valor deve ser armazenado em centavos inteiros
    E o registro deve preservar o mês e a categoria informados

  Cenário: Não registrar novamente um documento já registrado
    Dado que existe um documento cujo gasto já foi registrado
    Quando o Cifrão receber novamente o mesmo documento
    Então o registro existente deve ser preservado
    E o total gasto não deve ser alterado
    E a quantidade de documentos não deve aumentar

  Cenário: Registrar documentos diferentes no mesmo mês
    Dado que existem dois documentos revisados diferentes da mesma pessoa
    E que ambos pertencem ao mesmo mês e à mesma categoria
    Quando o Cifrão registrar os dois gastos
    Então devem existir dois registros financeiros
    E o total mensal deve corresponder à soma dos dois valores

  Cenário: Separar gastos por pessoa
    Dado que duas pessoas possuem documentos revisados no mesmo mês
    Quando o Cifrão registrar os gastos
    Então cada pessoa deve consultar somente os próprios gastos
    E os valores de uma pessoa não devem compor o total da outra

  Cenário: Separar gastos por categoria
    Dado que uma pessoa possui documentos revisados de categorias diferentes
    Quando o Cifrão consultar o gasto mensal
    Então deve apresentar o valor de cada categoria separadamente
    E o total deve corresponder à soma das categorias

  Cenário: Não registrar documento com item pendente de confirmação
    Dado que um documento possui pelo menos um item pendente de confirmação
    Quando o fluxo de revisão for concluído sem resolver essa pendência
    Então o documento não deve gerar registro financeiro

  Cenário: Registrar gasto com mês presumido
    Dado que um documento revisado não possui data de emissão identificada
    E que o mês do envio foi informado como referência
    Quando o Cifrão registrar o gasto
    Então deve utilizar o mês do envio
    E deve marcar o registro como mês presumido

  Cenário: Consultar o gasto mensal
    Dado que uma pessoa possui gastos registrados em um determinado mês
    Quando consultar o gasto desse mês
    Então deve receber o total em centavos
    E os valores por categoria
    E a quantidade de documentos registrados
    E a quantidade de documentos com mês presumido

  Cenário: Consultar histórico de meses anteriores
    Dado que uma pessoa possui gastos registrados em meses diferentes
    Quando consultar o gasto de um mês
    Então deve receber os valores históricos dos meses anteriores disponíveis
    E cada mês deve apresentar seus totais e valores por categoria
    E os dados devem pertencer somente à pessoa consultada

  Cenário: Não misturar gastos de meses diferentes
    Dado que uma pessoa possui gastos em meses diferentes
    Quando consultar um mês específico
    Então o total mensal deve considerar somente os documentos daquele mês
    E os meses anteriores devem aparecer separadamente no histórico

  Cenário: Rejeitar mês de referência inválido
    Dado que a consulta recebe um mês fora do formato AAAA-MM
    Quando o Cifrão validar a consulta
    Então deve rejeitar o mês inválido

  Cenário: Rejeitar identificador anônimo inválido
    Dado que a consulta recebe um identificador que não é um UUID v4 válido
    Quando o Cifrão validar a identificação da pessoa
    Então deve rejeitar a consulta

  Cenário: Não utilizar ponto flutuante nos cálculos
    Dado que existem gastos com valores em centavos
    Quando o Cifrão calcular o total mensal
    Então a soma deve utilizar inteiros
    E o resultado deve corresponder exatamente à soma dos valores registrados
