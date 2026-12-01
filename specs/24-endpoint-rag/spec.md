# Spec: endpoint do RAG e tela de perguntas

| Campo | Valor |
| --- | --- |
| Issue | #24 (épico #15) |
| Status | Em revisão |
| Contexto delimitado | Receitas e nutrição |
| Agente | Miau-ricio |

## Problema

Hoje o RAG do Miau-ricio só responde pela linha de comando (`perguntar "..."`) e pelo notebook. Quem não roda Python não consegue fazer uma pergunta, ver a resposta e conferir as fontes. A demonstração da semana 2 pede exatamente isso: a consulta enviada, a resposta baseada nos trechos e as fontes usadas.

## Comportamento esperado

1. **Endpoint.** A API recebe uma pergunta e devolve a resposta do RAG com as fontes. É o mesmo caso de uso `ResponderPergunta` da linha de comando, com as mesmas regras.
2. **Tela simples.** Uma página em `frontend/` com:
   - um campo para a pergunta e o botão "Perguntar";
   - exemplos de perguntas para clicar;
   - o aviso de que a resposta pode levar alguns segundos;
   - a resposta, com as citações `[n]` ligadas à lista de fontes;
   - a lista de fontes (título, instituição, ano, link e licença);
   - os trechos recuperados, com o score de cada um numa barra, o limiar e a marcação dos que foram citados;
   - os ingredientes que faltam, quando a resposta sugere receitas;
   - uma mensagem clara quando a base não tem a informação (RN11), quando a pergunta é de preço (RN04) e quando a API está fora do ar.
3. **Rota de saúde.** `GET /saude` responde se a API está no ar.
4. **Receitas mais próximas (30/11/2026).** Quando a pessoa pede uma receita com alguns ingredientes, a busca acha receitas acima do limiar, mas nenhuma serve para a resposta (o LLM não cita nenhum trecho ou diz que não encontrou), a resposta continua sendo "não encontrei" (RN11), com `encontrou: false`. O texto diz que não há na base uma receita com todos aqueles ingredientes juntos e lista **até 3 receitas mais próximas**: as recuperadas acima do limiar que usam pelo menos um dos ingredientes da pessoa, primeiro as que têm **menos ingredientes faltando** e, no empate, as que usam mais ingredientes da pessoa. Receitas cuja lista de ingredientes na base não permite contar o que falta (um item só, ou a lista colada sem separador) vão por último e saem com `lista_completa: false`, porque nelas "nada faltando" não quer dizer que a pessoa tem tudo. Cada sugestão traz o título, os ingredientes da pessoa que ela usa, os que faltam, a fonte e o texto da receita na base (ingredientes e modo de preparo), que a tela mostra quando a pessoa clica na sugestão. A lista, os ingredientes e as fontes são montados pelo código, nunca pelo LLM (RN01, RN10).

## Termos do domínio

`RespostaComFontes`, `Fonte`, `Trecho`, `Receita`, `Ingrediente`.

## Regras de negócio

- RN04: pergunta de preço atual recebe o aviso, sem passar pela base.
- RN10: toda resposta baseada na base cita as fontes, montadas pelo código.
- RN11: sem informação na base, a resposta diz que não encontrou.
- RN01: os ingredientes que faltam são contados pelo código, não pelo LLM.

## Entradas e saídas

`POST /api/v1/receitas/perguntas`

Requisição:

```json
{"pergunta": "Como guardar folhas verdes na geladeira?"}
```

A pergunta é obrigatória, com 1 a 500 caracteres depois de tirar os espaços. Fora disso, a resposta é 422.

Resposta 200:

```json
{
  "texto": "Guarde as folhas na geladeira, num saco plástico [1].",
  "encontrou": true,
  "fontes": [
    {
      "numero": 1,
      "titulo": "Hortaliça não é só salada: Geladeira",
      "descricao": "Hortaliça não é só salada: Geladeira (2ª ed. rev.) (Embrapa Hortaliças), 2020. p. 1. https://... Licença: CC BY-NC-ND 4.0.",
      "url": "https://www.infoteca.cnptia.embrapa.br/infoteca/handle/doc/1129028",
      "licenca": "CC BY-NC-ND 4.0 (Infoteca-e, Embrapa)",
      "tipo": "conhecimento"
    }
  ],
  "ingredientes_disponiveis": [],
  "faltando": [],
  "trechos_recuperados": [
    {
      "posicao": 1,
      "titulo": "Hortaliça não é só salada: Geladeira",
      "tipo": "conhecimento",
      "origem": "Hortaliça não é só salada: Geladeira (2ª ed. rev.)",
      "score": 0.9171,
      "acima_do_limiar": true,
      "fonte": 1,
      "resumo": "Folhas: retirar as folhas danificadas..."
    }
  ],
  "limiar": 0.845,
  "segundos": 3.2
}
```

- `fontes[n].numero` é o número usado no texto (`[1]`, `[2]`...).
- `faltando` traz, para cada receita usada, o título e os ingredientes que faltam.
- `trechos_recuperados` é a evidência da busca: os trechos enviados ao LLM, com o score de similaridade, e o número da fonte quando o trecho foi citado. Quando nenhum trecho passa do `limiar`, a lista traz os mais próximos, todos com `acima_do_limiar: false`, para mostrar por que a resposta foi "não encontrei".
- Com `encontrou: false`, `fontes` e `faltando` vêm vazios e `texto` traz a mensagem da RN11 ou o aviso da RN04.
- `sugestoes` só vem preenchida com `encontrou: false`, no caso do item 4: `[{ "titulo", "usa": ["ovo"], "faltam": ["farinha de trigo"], "fonte", "url", "licenca", "lista_completa": true, "receita": "Ingredientes:\n- …\n\nModo de preparo:\n…" }]`. Sem receita próxima, vem vazia.
- Se o LLM ou o banco vetorial estiver fora do ar, a resposta é 503, com a mensagem "O Miau-ricio está indisponível agora. Tente de novo em instantes."

`GET /saude` → `{"status": "ok"}`

## Fora do escopo

- Login, histórico de perguntas e conversa com o orquestrador (`/api/v1/conversas`).
- Docker da API e do front (critério da #24 que fica para a #38).
- Respostas em streaming (SSE). A tela espera a resposta inteira.
- O front completo do produto. Esta tela é a demonstração do RAG.

## Critérios de aceitação

Ver [cenarios.feature](cenarios.feature).

## Dependências

- [Spec 15](../15-rag-receitas/spec.md): o caso de uso `ResponderPergunta`.
- [Spec 16](../16-ampliar-base-conhecimento/spec.md): a base de 20 fontes.
- Qdrant e Ollama no ar.

## Riscos e limitações

- Na CPU, uma resposta pode levar minutos. Por isso a tela avisa que pode demorar.
- O Ollama atende uma pergunta por vez (`OLLAMA_NUM_PARALLEL=1`). Pedidos ao mesmo tempo esperam na fila.
