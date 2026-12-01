# Spec: chat da Mia com texto e imagem

| Campo | Valor |
| --- | --- |
| Issue | Sem issue (parte do épico #80; a issue precisa ser criada pela equipe). Implementada na branch `feat/95-tela-leitura-nota` a pedido da pessoa desenvolvedora |
| Status | Em revisão |
| Contexto delimitado | Conversa |
| Agente | Mia, acionando o Miau-ricio, o Recibaldo e a verificação de alegações |

## Problema

O EconoMIA tem uma tela por gato: Recibo (Recibaldo), Receitas (Miau-ricio) e Verificar (Mia). A pessoa precisa saber qual tela usar. O assistente multimodal da semana 5 (#80) pede uma porta de entrada única, que receba **texto e imagem** e chame o agente certo.

## Comportamento esperado

Uma tela **Mia** no frontend, com uma conversa em que a pessoa escreve e, se quiser, anexa a foto de um recibo. As telas de cada gato continuam como estão.

1. Ao abrir a tela, o frontend cria uma conversa (`POST /api/v1/conversas`) e guarda o id enquanto a página está aberta.
2. Cada mensagem vai em `POST /api/v1/conversas/{id}/mensagens`, com o texto e, opcionalmente, o arquivo. A resposta chega por SSE.
3. A Mia identifica a **intenção** e aciona um agente:

   | Intenção | Quando | Quem responde |
   | --- | --- | --- |
   | `ler_recibo` | Há um arquivo anexado | Recibaldo: lê a foto no worker, com a pergunta como contexto (spec 93) |
   | `verificar_alegacao` | O texto pede para conferir uma afirmação ("é verdade que…", "mito", "faz mal", "cura", "verifique") | Mia, pela verificação de alegações (spec 82). Vai só a afirmação, sem o pedido em volta: "É verdade que ovo aumenta o colesterol?" vira "Ovo aumenta o colesterol", porque a moldura tira a busca de evidências do limiar |
   | `ver_gastos` | O texto fala de gastos, orçamento ou boletos | Cifrão, que ainda não existe: a Mia diz que ainda não consegue mostrar os gastos (RN11) |
   | `receitas_e_alimentacao` | Todo o resto | Miau-ricio (spec 24) |

   Nesta versão, a intenção sai de **regras determinísticas** sobre o texto. A identificação pelo LLM, prevista em `fluxos-e-contratos.md`, depende de um prompt novo no Langfuse (`mia/identificar_intencao`) e fica para depois (ver "Riscos e limitações").
4. **Recibo anexado:** a Mia valida o arquivo como a #92 (formato, tamanho, conteúdo), encaminha ao Recibaldo e avisa que a leitura começou (evento `tarefa`). A resposta da Mia só sai quando a leitura termina: a mesma resposta da tela Recibo (receita, pedido de confirmação, resumo ou foto ilegível), com a nota lida para a pessoa revisar ali mesmo.
5. **Receita com o que comprou:** se a pessoa pede uma receita "com isso", "com o que comprei" ou "com a nota" e a conversa tem um recibo lido, a Mia manda ao Miau-ricio os alimentos desse recibo. Se ele não encontrar receita com a lista inteira, a Mia tenta as mesmas combinações da leitura do recibo (sem um alimento de cada vez, os três primeiros), até 8 tentativas.
6. **Conferência (RN14):** antes de a resposta ir para a tela, a Mia confere o resultado do agente:
   - Miau-ricio: resposta que diz ter encontrado, mas sem nenhuma fonte, não é mostrada; a Mia diz que não encontrou com segurança (RN10, RN11).
   - Verificação: veredito sem aprovação da validação vai com o aviso de que não foi possível concluir.
   - Recibaldo: nota com itens a conferir vai com o aviso de revisão (RN09).
7. A **memória** da conversa fica no Redis por 24 horas: as últimas mensagens, o agente de cada resposta e o id do último recibo enviado.

## Termos do domínio

Do [modelo de domínio](../../docs/arquitetura/modelo-de-dominio.md): conversa (`Conversa`), pedido (`Pedido`), intenção (`Intencao`), identificador anônimo (`IdentificadorAnonimo`), recibo (`NotaFiscal`), alegação (`Alegacao`), veredito (`Veredito`). Os valores da intenção (`ler_recibo`, `verificar_alegacao`, `ver_gastos`, `receitas_e_alimentacao`) detalham o termo "Intenção" do modelo.

## Regras de negócio

- **RN01:** a Mia não calcula nada; os valores vêm dos agentes.
- **RN09:** itens duvidosos do recibo passam pela revisão da pessoa, na própria conversa.
- **RN10 e RN11:** respostas da base citam a fonte; sem informação, a Mia diz que não encontrou.
- **RN14:** nada que não passou pela conferência da Mia chega à tela.
- **RN15:** a foto do recibo é apagada depois da leitura.
- **RN30:** o identificador da pessoa e o da conversa são UUID v4, sem dado pessoal.

## Entradas e saídas

`POST /api/v1/conversas` → `201` com `{ "id": "<uuid v4>" }`.

`POST /api/v1/conversas/{id}/mensagens`, `multipart/form-data`:

| Campo | Obrigatório | Conteúdo |
| --- | --- | --- |
| `texto` | Sim, se não houver arquivo | Até 1.000 caracteres |
| `arquivo` | Não | JPG, JPEG, PNG ou PDF, até 10 MB, validado como na #92 |

Cabeçalho opcional `X-Identificador-Anonimo` (UUID v4), para o gasto do mês do recibo. Erros antes do stream em Problem Details: `400` (sem texto nem arquivo), `404` (conversa inexistente ou expirada), `413`, `415`, `422`.

Resposta `text/event-stream`, com os eventos de `fluxos-e-contratos.md`:

| Evento | Dados |
| --- | --- |
| `agente` | `{ "agente": "miauricio" \| "recibaldo" \| "mia" \| "cifrao", "intencao": "…" }`: quem vai responder |
| `tarefa` | `{ "id": "<documento_id>" }`: a leitura do recibo foi encaminhada |
| `texto` | Um trecho do texto da resposta (um parágrafo por evento) |
| `blocos` | `{ "agente", "intencao", "aviso", "receitas": RespostaDaPergunta \| null, "veredito": RespostaDaAlegacao \| null, "documento": estado do documento (#93) \| null }` |
| `erro` | Problem Details, quando um agente falha no meio da resposta |
| `fim` | `{}` |

## Fora do escopo

- Identificar a intenção com o LLM (precisa do prompt no Langfuse).
- O Cifrão (gastos, histórico, orçamento): a Mia só avisa que ainda não sabe.
- Boletos e comprovantes de pagamento: continuam lidos como recibo e podem sair errados.
- Redigir de novo, com o LLM, a resposta do agente: a Mia mostra o texto do agente conferido.
- Login de verdade e histórico de conversas entre sessões do navegador.

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature), com os passos em `tests/bdd/test_chat_da_mia.py` e os testes da tela em `frontend/src/testes/conversa.teste.ts`.

## Dependências

- Spec 24 (Miau-ricio), spec 82 (verificação), #92 e spec 93 (leitura de recibos).
- Redis, já usado pela fila e pelo estado dos documentos.

## Riscos e limitações

- **Intenção por regras:** frases ambíguas podem ir ao agente errado; a pessoa pode usar a tela do gato direto.
- **Espera do recibo:** a conexão SSE fica aberta enquanto o worker lê a foto (até 150 s). Passando disso, a Mia avisa que a leitura continua e manda acompanhar na tela Recibo.
- **Conferência simples:** a conferência da RN14 cobre fontes, aprovação do veredito e revisão do recibo, não todas as regras do modelo.
