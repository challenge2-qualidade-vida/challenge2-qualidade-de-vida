# Spec: receitas e recibos depois do teste da produção

| Campo | Valor |
| --- | --- |
| Issue | #186 |
| Status | Em revisão |
| Contexto delimitado | Leitura de documentos, Conversa, Receitas e nutrição |
| Agente | Recibaldo, Mia e Miau-ricio |

## Problema

No teste da produção de 11/12/2026, com uma nota de mercado:

1. O melão da nota não foi marcado como alimento: a lista de termos do Recibaldo é pequena e não tinha "MELAO". A pessoa não tinha como corrigir a marcação.
2. Depois de mandar a nota, a pergunta "quais são os ingredientes que estavam na nota fiscal anexada?" foi para a base de receitas, que respondeu "não encontrei". A Mia só reconhece algumas expressões ("da nota", "com o que comprei") e não responde "o que tinha na nota".
3. As receitas das respostas normais do Miau-ricio não abrem. A janela com a receita completa só aparece nas sugestões, quando nenhuma receita usa todos os ingredientes.
4. O 👎 numa resposta sem a receita procurada só mostra "Obrigado pela avaliação!". A pessoa não sabe que o pedido vai virar uma busca, e o histórico mostra o texto cru, com os asteriscos do Markdown, sem as fontes nem as receitas.
5. "Baixar receita" baixa um .txt de toda a resposta, pouco útil no celular.

## Comportamento esperado

### 1. Alimentos da nota (Recibaldo)

- Um item é alimento quando a descrição tem um termo da lista do Recibaldo ou o primeiro nome de um alimento da tabela TACO (ex.: "MELAO VALENCIANO KG", "KIWI", "PERA"). Os nomes da TACO ficam numa lista gerada a partir do CSV do Miau-ricio, e um teste confere que ela continua igual ao CSV.
- Ficam de fora da lista nomes da TACO que marcariam o que não é comida no recibo: bebidas alcoólicas, refrigerante, água e palavras comuns demais ("CREME", "MARIA").
- A correção de uma letra (erro do OCR) continua só para os termos da lista do Recibaldo.
- Na revisão, cada item tem o botão 🍽️ para marcar ou desmarcar como alimento. A marcação vai com a revisão e vale mais que a regra. Ao mudar a marcação, a receita da nota é refeita com os itens marcados.
- O nome que vai para o Miau-ricio tira as unidades ("KG", "UN") e usa o nome com acento da TACO ("MELAO VALENCIANO KG" → "melão").

### 2. Itens da nota na conversa (Mia)

- A Mia também entende como referência ao último recibo: "na nota", "nota fiscal", "anexada", "que anexei", "que enviei", "do cupom", "da compra".
- "Quais itens (ingredientes, produtos, alimentos) estavam na nota?" vira a intenção `ver_recibo`. O Recibaldo responde com os itens lidos do último documento da conversa, montados pelo código, sem LLM: descrição, quantidade, valor e se é alimento. Sem documento na conversa, a Mia pede a foto.
- Num pedido de receita com o recibo, "sem banana" e "sem manga" tiram esses alimentos da busca.

### 3. Receita clicável (Miau-ricio)

- A resposta do Miau-ricio traz `receitas`: cada receita citada, com o número da fonte, o texto completo (ingredientes e modo de preparo), o que a pessoa tem, o que falta e a fonte. A contagem é do código (RN01).
- Nas telas da Mia e de Receitas, o título de cada receita citada e a fonte [n] abrem a janela da receita, a mesma das sugestões.
- Uma receita sem nada faltando mostra "nada falta", em vez de uma linha vazia.

### 4. Baixar a receita como imagem

- A janela da receita tem o botão "Baixar imagem". O navegador desenha num canvas o título, os ingredientes (com o que falta marcado), o modo de preparo e a fonte (RN10), e salva um PNG.
- No celular, quando o navegador permite compartilhar arquivos, o mesmo botão abre o compartilhamento do sistema com a imagem.
- O botão "Baixar receita" da resposta inteira sai. Cada receita é baixada na sua janela.

### 5. Busca de receitas depois do 👎 (RN26)

- Um 👎 numa resposta do Miau-ricio (na tela de Receitas ou na Mia) com alimentos da TACO na pergunta ou no comentário abre uma busca de receitas para a pessoa. A resposta da avaliação diz que a busca começou, e a tela mostra: "O Miau-ricio vai procurar receitas com <alimentos> na web. Você recebe um aviso aqui quando terminar."
- Sem alimento reconhecido, a tela agradece e não abre busca.
- A busca roda no `worker-retreino`, na fila `retreino`: é a mesma busca nos sites de receitas e a mesma extração da esteira da #179 (até 3 receitas). A pergunta não vai para a busca, só os nomes dos alimentos (RN30).
- A busca termina como `concluida` (com receitas) ou `sem_resultado`. Falha de rede também termina como `sem_resultado`, com o motivo guardado só no log.
- O app consulta as buscas da pessoa a cada 30 segundos, em qualquer tela. Quando uma termina, aparece um aviso (notificação) com o resultado. Ao abrir o aviso, a pessoa vê as receitas encontradas em cartões que abrem a janela da receita, com a fonte e o link da página (RN10) e o aviso de que a receita veio da web e ainda não foi revisada pela equipe. Sem resultado, o aviso diz que não encontrou, sem inventar receita (RN11).
- Abrir o aviso marca a busca como vista. As buscas valem por 3 dias.
- O 👎 continua pedindo o retreino da base pela DAG (#179): a busca sob demanda não substitui a revisão da licença antes de a receita entrar na base.

### 6. Histórico legível

- O histórico das Configurações mostra cada resposta como no chat: negrito sem asteriscos, fontes, receitas clicáveis, veredito e nota lida.
- "Continuar a conversa" leva a pergunta e a resposta para a tela do gato (Mia ou Receitas), onde a pessoa segue perguntando.

## Termos do domínio

- `Alimento`, `Recibo`, `Item do recibo`, `Notificação`, `Intenção`, `Conversa`, `Histórico de conversas`, `Avaliação da pessoa`.
- **Novo (proposto):** `BuscaDeReceitas`, a busca de receitas na web aberta para uma pessoa depois de um 👎 (RN26), com os alimentos, a situação (`buscando`, `concluida`, `sem_resultado`) e as receitas encontradas.
- Eventos `BuscaDeReceitasSolicitada` e `BuscaDeReceitasConcluida`, já no modelo de domínio.

## Regras de negócio

- **RN01:** o que a pessoa tem e o que falta são contados pelo código.
- **RN09:** a marcação de alimento é parte da revisão da pessoa.
- **RN10 e RN11:** toda receita mostrada cita a fonte; sem resultado, a tela diz que não encontrou.
- **RN26:** passa de "a definir" para "proposta": a fonte da busca sob demanda é a lista de sites da decisão de 11/12/2026.
- **RN30:** a busca recebe só nomes de alimentos.
- **RN34:** a confirmação dos alimentos da nota continua antes da receita.

## Entradas e saídas

- `POST /api/v1/documentos/{id}/revisao`: `AcaoNaRevisao` ganha `alimento: bool | null`.
- `RespostaDaPergunta` ganha `receitas: list[SugestaoDeReceita]`, e `SugestaoDeReceita` ganha `numero: int | null` (o número da fonte).
- `POST /api/v1/respostas/{id}/avaliacao` passa de 204 para 200, com `{"busca_de_receitas": {"id", "alimentos", "situacao"} | null}`.
- `GET /api/v1/buscas-de-receitas` (cabeçalho `X-Identificador-Anonimo`): as buscas da pessoa nos últimos 3 dias, da mais nova para a mais antiga.
- `POST /api/v1/buscas-de-receitas/{id}/vista`: 204.
- Migração `V7__busca_de_receitas.sql`.

## Fora do escopo

- Push do navegador ou e-mail: o aviso aparece só com o app aberto.
- Pôr as receitas da busca na base sem a revisão da licença.
- Marcar alimento em boletos.

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature).

## Dependências

- #179: busca nos sites de receitas, extração e worker `worker-retreino`.
- #180: avaliação da pessoa e histórico.
- Decisão de 11/12/2026 sobre a lista de sites.

## Riscos e limitações

- Os nomes da TACO podem marcar como alimento um produto que não é comida (ex.: "SALSA" num tempero industrializado). A pessoa desmarca na revisão.
- A busca depende dos sites estarem no ar e do HTML deles; sem resultado, a pessoa é avisada.
- As receitas da busca não passaram pela revisão da equipe: a tela avisa e mostra a fonte.
- O aviso depende de a pessoa estar com o app aberto.
