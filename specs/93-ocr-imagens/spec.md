# Spec: OCR de imagens de comprovantes com confirmação das leituras duvidosas

| Campo | Valor |
| --- | --- |
| Issue | #93 |
| Status | Aprovada (29/11/2026) |
| Contexto delimitado | Leitura de documentos |
| Agente | Recibaldo |

## Problema

A pessoa envia a foto de uma nota fiscal pela entrada multimodal (#92), e o worker ainda não lê o conteúdo: o processador de imagem é um placeholder. O OCR também erra. No [benchmark](../../docs/semana-5/benchmark-ocr.md), o docTR leu 95% das descrições e 100% dos valores numa amostra de 31 fotos, mas leu errado ou não leu o CNPJ em 1 de cada 4 cupons, e alguns trechos de descrição saíram trocados.

A RN09 manda para revisão os itens com confiança abaixo de 0,90 (o limite era 0,85 até 29/11/2026). O benchmark mostrou que **a confiança sozinha não pega erro em valor**: o único valor lido errado saiu com confiança 0,9999. Se a revisão depender só da confiança, um valor errado entra nos cálculos sem ninguém ver.

O princípio de usabilidade do projeto é pedir o mínimo à pessoa. Então a revisão precisa ser **dirigida**: perguntar só o que tem motivo para dúvida, e dizer qual é o motivo.

## Comportamento esperado

1. O worker lê a imagem com o **docTR** (OCR principal), com a correção de orientação ligada, e guarda a confiança de cada palavra.
2. O Recibaldo monta os itens (descrição, quantidade, unidade, preço unitário, valor) e os campos do documento (CNPJ do emitente, data, total, descontos) a partir do texto lido.
3. Cada item e cada campo passa pelas **verificações de leitura** (seção "Regras de negócio"). As verificações são determinísticas: nenhuma depende do LLM (RN01).
4. Se alguma verificação falhar, o worker lê de novo com o **RapidOCR** (fallback), sobre a página já desvirada pelo docTR, e compara as duas leituras.
5. Cada item termina numa de duas situações:
   - **confirmado:** passou em todas as verificações;
   - **a confirmar:** falhou em pelo menos uma, com a lista de **motivos de revisão**.
6. O documento termina numa de três situações:
   - **concluido:** todos os itens e campos confirmados;
   - **revisão pendente:** há itens ou campos a confirmar;
   - **foto ilegível:** a leitura não serve; o sistema pede outra foto, sem mostrar itens.
7. Na revisão, a pessoa vê só o que está a confirmar, com o valor lido e o motivo em linguagem simples. Por exemplo: "Lemos R$ 21,20 para PEITO BOVINO, mas 0,606 kg × R$ 34,99 dá R$ 21,20. Confere?" ou "A soma dos itens (R$ 35,06) não fecha com o total (R$ 36,06). Algum valor está errado?".
8. Para cada item a confirmar, a pessoa **confirma**, **corrige** ou **remove**. O valor corrigido passa a ter origem "informado pelo usuário" (RN03).
9. Enquanto houver item a confirmar, ele não entra em cálculos nem recomendações (RN09). Os itens confirmados já podem ser usados.
10. O texto do OCR é anonimizado antes de qualquer registro (Redis, logs, Langfuse), e o CPF é descartado na leitura (RN15, RN30).

## Termos do domínio

Termos que já existem no [modelo de domínio](../../docs/arquitetura/modelo-de-dominio.md):

- **Nota fiscal** (`NotaFiscal`), **Item extraído** (`ItemExtraido`), **Revisão** (`Revisao`), **Nível de confiança** (`NivelDeConfianca`), **Origem do preço** (`OrigemDoPreco`).
- Eventos `NotaFiscalLida` e `ExtracaoRevisada`.

Termos novos, incluídos no modelo de domínio com esta spec (29/11/2026):

| Termo | Definição | Nome no código |
| --- | --- | --- |
| Verificação de leitura | Checagem determinística de um item ou campo lido: confiança, coerência entre quantidade, preço e valor, soma com o total, concordância entre os dois OCRs | `VerificacaoDeLeitura` |
| Motivo de revisão | Por que um item ou campo foi para revisão. Um entre: `confianca_baixa`, `valor_incoerente`, `soma_nao_fecha`, `leituras_divergentes`, `campo_nao_lido` | `MotivoDeRevisao` |
| Situação do item extraído | `confirmado` ou `a_confirmar` | `SituacaoDoItem` |

## Regras de negócio

Atende: RN01 (o LLM não calcula valores), RN03 (origem informada pelo usuário), RN09 (revisão antes dos cálculos), RN15 (CPF descartado), RN30 (mascaramento antes do registro).

**Revisão da RN09 (aprovada em 29/11/2026):** "Itens extraídos passam por revisão do usuário antes de entrar em cálculos ou recomendações quando falham numa verificação de leitura: confiança abaixo do limite, valor incoerente com quantidade e preço, soma que não fecha com o total, leituras divergentes entre os OCRs ou campo não lido."

Verificações de leitura (todas com limites configuráveis):

| Verificação | Motivo se falhar | Limite inicial | De onde vem o limite |
| --- | --- | --- | --- |
| Menor confiança entre as palavras da descrição, da quantidade e do valor do item | `confianca_baixa` | 0,90 (RN09, decisão de 29/11/2026) | No benchmark, pega 41% das palavras lidas errado e pergunta à toa em 5% das certas, contra 29% e 3% com 0,85 |
| Quantidade × preço unitário = valor do item | `valor_incoerente` | tolerância de 1 centavo por item (arredondamento) | Cupons de itens por peso: 0,606 kg × 34,99 = 21,2039 → 21,20 |
| Soma dos valores dos itens − descontos + acréscimos = total do documento | `soma_nao_fecha` (no documento) | tolerância de 1 centavo por item | Descontos por item e no total aparecem nos cupons de farmácia |
| docTR e RapidOCR leem o mesmo número para o valor | `leituras_divergentes` | igualdade exata | Só roda quando o fallback é acionado |
| Total, data e CNPJ encontrados | `campo_nao_lido` | — | O docTR não leu o CNPJ em 25% das fotos; o RapidOCR recuperou boa parte |
| Confiança média da página | documento `foto_ilegivel` | 0,75 | No benchmark, a foto tremida teve 0,62; a pior foto legível, 0,84. Amostra pequena: calibrar |

Outras regras:

- Todos os cálculos das verificações usam centavos inteiros e `Decimal` para quantidade. Nada de `float` em dinheiro.
- Uma leitura do fallback só substitui a do docTR se passar nas verificações. Se as duas leituras divergirem, o item fica a confirmar com os dois valores à vista.
- A soma que não fecha marca o documento, não um item específico, porque não dá para saber qual valor está errado. Os itens com outros motivos aparecem primeiro na revisão.
- Confirmar uma revisão gera o evento `ExtracaoRevisada`. Só depois dele os itens corrigidos ou confirmados alimentam Finanças (Cifrão) e Receitas.
- O modelo de visão (LLM) não participa da leitura nem da decisão de confirmar (decisão de 29/11/2026: fallback RapidOCR no lugar do qwen3.5).

## Categoria da nota, alimentos, resposta e gasto do mês (30/11/2026)

Implementado junto com o OCR, conforme a POC (seção 8.6) e as RN32 a RN34. As propostas foram aprovadas por lucasdray em 29/11/2026:

- **Categoria da nota** (mercado, farmácia ou outro): regras sobre o nome da loja e, sem ele, sobre os itens (RN32).
- **Alimento:** cada item é marcado como alimento ou não por uma lista de termos, sem LLM. Um erro de OCR de uma letra é tolerado ("CENDURA" → cenoura). O nome do cupom vira o nome genérico do alimento ("PEITO BOVINO KG" → "carne bovina") antes da busca.
- **Resposta à pergunta** (as duas modalidades cruzadas):

| Situação | Resposta |
|---|---|
| A pergunta não pede receita | Resumo da nota: categoria, total e quantidade de itens |
| Pede receita e há alimentos confirmados numa nota de mercado | O Miau-ricio recebe "Que receita posso fazer com …?", com os alimentos da nota e os que a pessoa citou na pergunta |
| Pede receita, nota de farmácia ou outra, com alimento | "Esta é uma nota fiscal de farmácia, mas identifiquei o item X, que pode ser usado numa receita. Confirma que quer usar?" A confirmação vem pelo `POST /revisao` |
| Pede receita e só há alimentos a confirmar | Pede a confirmação desses itens antes da receita |
| Pede receita e não há alimento | "Esta é uma nota fiscal de {categoria} e não encontrei nela itens que possam ser usados numa receita" |
| O Miau-ricio não encontra receita (RN11) | Tenta outras combinações de ingredientes; sem resultado, diz que a base não tem receita com aqueles ingredientes |

- **Gasto do mês** (RN33): quando a nota fica sem pendências, o valor pago soma na tabela `gasto_do_mes` (PostgreSQL), por identificador anônimo, mês da emissão e categoria. A revisão de uma nota já somada não soma de novo. Sem a data lida, vale o mês do envio, com `mes_presumido: true`.

## Entradas e saídas

**Proposta**, a travar com o frontend. Resultado no `GET /api/v1/documentos/{documento_id}`:

```json
{
  "documento_id": "…",
  "status": "revisao_pendente",
  "tipo_de_resposta": "receita",
  "gasto_do_mes": null,
  "motivos_documento": ["soma_nao_fecha"],
  "campos": {
    "cnpj_emitente": {"valor": "02660007000165", "situacao": "confirmado"},
    "data_emissao": {"valor": "2026-11-26", "situacao": "confirmado"},
    "valor_total_centavos": {"valor": 3606, "situacao": "confirmado"}
  },
  "itens": [
    {
      "indice": 5,
      "descricao": "PEITO BOVINO KG",
      "quantidade": "0.606",
      "unidade": "KG",
      "preco_unitario_centavos": 3499,
      "valor_total_centavos": 2120,
      "situacao": "a_confirmar",
      "motivos": ["confianca_baixa"],
      "confianca": {"valor": 0.81, "mecanismo": "ocr"},
      "leitura_alternativa": null
    }
  ]
}
```

Revisão no `POST /api/v1/documentos/{documento_id}/revisao`:

```json
{
  "itens": [
    {"indice": 5, "acao": "confirmar"},
    {"indice": 2, "acao": "corrigir", "valor_total_centavos": 66},
    {"indice": 3, "acao": "remover"}
  ]
}
```

A resposta devolve o documento com as novas situações. Os erros seguem Problem Details (RFC 9457).

## Fora do escopo

**Pendente nesta entrega (30/11/2026):** a publicação do evento `ExtracaoRevisada`, a entrega dos itens ao Cifrão e a origem "informado pelo usuário" (RN03) no preço corrigido dependem do contexto `financas` (Cifrão), que ainda não existe. Os cenários correspondentes estão marcados `@pendente`.

- PDF digital e escaneado (#94).
- Classificar o item como alimento e mandar para o Cifrão e o Miau-ricio (roteador da POC).
- Leitura por modelo de visão (LLM).
- Mostrar à pessoa o recorte da foto onde o valor foi lido. Ajudaria a revisão, mas a RN15 manda descartar a imagem depois da leitura. Fica como questão aberta.
- Aprender com as correções (ajustar limites automaticamente).

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature).

## Dependências

- #92: entrada multimodal, fila e estados do documento.
- Decisões de 29/11/2026 em [decisões](../../docs/decisoes.md): docTR como OCR principal; RapidOCR como fallback.
- Contrato normalizado da [POC](../../docs/semana-5/POC_pipeline_compras_economia_domestica.md) (seção 8.2): `TrechoExtraido` com confiança e mecanismo.
- Regras de anonimização do benchmark ([anonimizacao.py](../../scripts/benchmark_ocr/anonimizacao.py)), que vão para `compartilhado/mascaramento.py`.
- Bibliotecas novas no `pyproject.toml`: `python-doctr` e `rapidocr-onnxruntime`.

## Riscos e limitações

- **Erro confiante:** um valor lido errado com confiança alta, num item sem quantidade e preço unitário (sem como checar a coerência) e numa nota sem total legível, passa sem revisão. A soma com o total é a principal proteção. Sem ela, o risco fica.
- **Limites calibrados em 31 fotos**, quase todas de farmácia. Antes de fechar, os limites precisam ser recalculados com mais cupons de supermercado.
- **Perguntas demais cansam a pessoa.** Se a revisão aparecer em quase toda nota, o limite de confiança precisa subir, ou a verificação precisa ficar mais precisa.
- **Layouts diferentes de cupom** (colunas, descontos por item, itens em duas linhas) dificultam montar os itens. Montar errado também gera `valor_incoerente`, o que leva a pessoa a corrigir algo que o OCR leu certo.
- **O mascaramento por padrões não pega todo nome** (por exemplo, o endereço do consumidor sem rótulo).
