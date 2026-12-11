# Exclusão dos dados de uma pessoa (LGPD, art. 18)

Como atender o pedido de exclusão que o [termo de consentimento](../../src/economia/conversa/infraestrutura/termo_de_consentimento.md) promete ("Seus direitos"). Item H1 da [maturidade de LLMOps](../semana-3/maturidade-llmops.md) e [spec 180](../../specs/180-feedback-e-llmops/spec.md).

## O que é apagado

Tudo do EconoMIA fica ligado ao **identificador anônimo** da pessoa (o UUID criado no navegador, guardado também na conta quando ela faz login). O comando apaga, por ele:

| Lugar | O que sai |
| --- | --- |
| Conta e histórico | A conta (nome, e-mail, hash da senha, código do Google) e as conversas guardadas |
| Consentimento | Os aceites e as revogações do termo |
| Avaliações da pessoa | Os 👍 e 👎, com o motivo e o comentário |
| Gastos | Os gastos de cada recibo (`gasto`) e o acumulado antigo (`gasto_do_mes`) |
| Traces no Langfuse | Os traces das perguntas ao Miau-ricio, com as notas do juiz e a avaliação da pessoa |

**O que some sozinho:** no Redis, a memória das conversas e as respostas que podiam ser avaliadas vencem em 24 horas; as fotos de recibos são apagadas depois da leitura. **Limite conhecido:** os traces da verificação e do chat da Mia levam a conversa (`session_id`), não o identificador da pessoa, e por isso não são achados pelo comando. Eles têm só o texto mascarado (RN30). Se a pessoa informar o id da conversa, apague esses traces à mão no Langfuse (**Traces**, filtro por sessão, **Delete**).

## Passo a passo

1. **Receber o pedido** pelo canal da equipe. Anote a data do pedido.
2. **Achar a pessoa.** Com conta: pelo e-mail dela. Sem conta: peça o identificador anônimo. Ele aparece no `localStorage` do navegador (`economia.identificador-anonimo`) e a pessoa consegue copiá-lo pelas ferramentas do navegador.
3. **Conferir antes**, sem apagar nada, numa máquina com acesso ao banco da produção (no servidor, com `DATABASE_URL` da produção) e com as chaves do Langfuse:

   ```bash
   poetry run python -m economia.conversa.cli excluir-dados --email pessoa@exemplo.test
   ```

   O comando mostra quantos registros há em cada lugar.
4. **Apagar**, com o mesmo comando e `--confirmar`:

   ```bash
   poetry run python -m economia.conversa.cli excluir-dados --email pessoa@exemplo.test --confirmar
   ```

   O log registra o evento `dados_da_pessoa_excluidos`, com a contagem por lugar e um hash curto do identificador (nunca o identificador nem o e-mail). No Langfuse, a exclusão é assíncrona: os traces somem em alguns minutos.
5. **Responder à pessoa** que os dados foram excluídos, com a data. Peça que ela limpe os dados do site no navegador, para o identificador antigo não voltar a ser usado.

Sem as chaves do Langfuse, o comando para e pede `--sem-langfuse`; nesse caso, apague os traces à mão no Langfuse (**Traces**, filtro **User ID** igual ao identificador, **Delete**).
