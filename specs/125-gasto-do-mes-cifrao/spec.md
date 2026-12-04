# Spec: Gasto do mês registrado pelo Cifrão

| Campo | Valor |
| --- | --- |
| Issue | #125 |
| Status | Em revisão |
| Contexto delimitado | Finanças |
| Agente | Cifrão |

## Problema

Atualmente, o registro dos gastos de documentos fiscais é realizado pelo contexto de Leitura de documentos (Recibaldo). Isso mistura responsabilidades e impede que Finanças seja a fonte responsável pelos registros e consultas de gastos.

Além disso, o modelo atual acumula valores por mês e categoria, sem manter um registro individual por documento. Isso dificulta impedir duplicidades e consultar a origem de cada gasto.

## Comportamento esperado

O Cifrão registra o valor pago de cada documento fiscal somente depois que sua revisão estiver concluída e não houver itens pendentes de confirmação.

Cada documento pode gerar somente um registro financeiro. O documento_id identifica o documento e possui restrição de unicidade no banco. Receber novamente o mesmo documento não acrescenta outro gasto.

O registro associa o documento à pessoa identificada anonimamente, ao mês de referência, à categoria e ao valor pago.

O Cifrão disponibiliza consulta mensal com total gasto, valores por categoria, quantidade de documentos e quantidade de documentos cujo mês foi presumido. Também disponibiliza os valores dos meses anteriores para consulta histórica.

Quando a data do documento não estiver disponível, será utilizado o mês do envio, marcado como presumido, conforme RN02.

## Termos do domínio

- Gasto
- Dinheiro
- MesDeReferencia
- CategoriaDeGasto
- GastoDoMes
- HistoricoDeGastos
- IdentificadorAnonimo
- mes_presumido
- documento_id

## Regras de negócio

- RN01: cálculos financeiros são determinísticos e utilizam valores inteiros em centavos.
- RN02: todo gasto possui mês de referência e documento de origem. Quando a data do documento não for identificada, utiliza-se o mês do envio, marcado como presumido.
- RN30: a pessoa é identificada pelo IdentificadorAnonimo.
- RN32: para recibos, a categoria corresponde à categoria do estabelecimento: mercado, farmácia ou outro.
- RN33: depois da revisão, o valor pago do recibo é registrado no gasto mensal da pessoa, na categoria correspondente e no mês de referência.
- RN39: os valores mensais ficam disponíveis para consulta histórica por categoria.

Regras específicas:

- Um documento gera no máximo um registro de gasto.
- A repetição do mesmo documento_id não altera os valores financeiros.
- A unicidade de documento_id é garantida pelo banco de dados.
- Documento com item pendente de confirmação não gera gasto.
- O total mensal e os valores por categoria são calculados a partir dos registros individuais.
- A quantidade de documentos e a quantidade de documentos com mês presumido são calculadas a partir dos registros.
- Os valores históricos são agrupados por mês e categoria.
- O domínio financeiro não depende do domínio de Leitura de documentos.
- Valores monetários são armazenados em centavos inteiros, sem ponto flutuante.

## Entradas e saídas

### Registro de gasto

Entrada:
- documento_id: identificador único do documento;
- identificador_anonimo: UUID v4 da pessoa;
- ano_mes: mês de referência no formato AAAA-MM;
- categoria: mercado, farmacia ou outro;
- valor_centavos: valor pago em centavos inteiros;
- mes_presumido: indicador booleano.

Saída:
- confirmação do registro ou indicação de que o documento já estava registrado;
- uma repetição do documento não altera o gasto existente.

### Consulta mensal

Endpoint: GET /api/v1/gastos?mes=AAAA-MM

Cabeçalho:
- X-Identificador-Anonimo: UUID v4 da pessoa.

Resposta:
- mês consultado;
- total em centavos;
- valores em centavos por categoria;
- quantidade de documentos registrados;
- quantidade de documentos com mês presumido;
- histórico dos meses anteriores disponíveis, agrupado por mês e categoria.

A consulta considera somente os gastos associados ao identificador anônimo informado.

## Fora do escopo

- Classificação de itens e leitura de documentos.
- Revisão de notas fiscais.
- Comparação de preços de produtos.
- Cálculo de tendências e diagnóstico financeiro.
- Renda e orçamento.
- Registro de boletos e contas a pagar.
- Retificação ou exclusão de gastos já registrados.
- Migração dos valores acumulados da V1 para registros individuais, pois a origem por documento não está disponível.

## Critérios de aceitação

Os critérios estão descritos em cenarios.feature.

## Dependências

- Issue #124: publicação do evento ExtracaoRevisada.
- Configuracao.database_url para conexão com PostgreSQL.
- Migração V2 para persistência individual dos gastos.

A integração com ExtracaoRevisada será realizada quando a implementação da #124 estiver disponível na develop. Até essa integração, os casos de uso financeiros devem poder ser testados independentemente do evento.

## Riscos e limitações

- A migração V1 armazena valores acumulados, sem identificação individual dos documentos. Não é possível reconstruir os registros individuais a partir desses dados.
- A consulta histórica depende dos documentos registrados na nova estrutura.
- A idempotência depende da restrição única de documento_id no banco de dados.
- A publicação em memória do evento da #124 não oferece garantia de entrega durável diante de falhas de processo. Essa limitação deve ser considerada antes do uso com dados financeiros reais.
