# Spec: Informação nutricional pela tabela TACO, como consulta estruturada

| Campo | Valor |
| --- | --- |
| Issue | #22 |
| Status | Em revisão |
| Contexto delimitado | Receitas e nutrição |
| Agente | Miau-ricio |

## Problema

Hoje a TACO entra no RAG como texto (decisão de 10/11/2026). Dividida por página, a tabela perde a ligação entre os números e as colunas, e o LLM lê o valor errado:

- ovo cozido com 2,9 g de proteína (a TACO diz 13,3 g; 2,9 g é a gordura saturada, em outra tabela);
- feijão carioca cozido com 62,92 g de fibra por 100 g (a TACO diz 8,5 g);
- acurácia de 20% a 40% nas perguntas de nutrição, em todos os modelos ([avaliacao-rag.md](../../docs/semana-2/avaliacao-rag.md), seção 5; [llm-puro-vs-rag.md](../../docs/semana-3/llm-puro-vs-rag.md)).

Isso fere a RN01 (o LLM não calcula nem informa valores) e a RN12 (calorias e nutrientes vêm da TACO, não do LLM). Responder um número errado citando uma fonte oficial é pior do que não responder.

## Comportamento esperado

1. A pessoa pergunta ao Miau-ricio sobre calorias ou nutrientes de um alimento ("quantas calorias tem o arroz branco cozido?").
2. Uma regra determinística reconhece a pergunta nutricional pelos termos dos nutrientes (calorias, proteína, carboidrato, gordura, fibra, colesterol, cálcio, magnésio) ou por um pedido geral ("valor nutricional", "nutrientes").
3. O código procura o alimento na Tabela 1 da TACO (parte centesimal, 597 alimentos) e monta a resposta com os valores da tabela, por 100 g da parte comestível. O LLM não participa.
4. A resposta cita a TACO como fonte, com a página do PDF (RN10), e avisa que os valores são por 100 g e que marca, receita e preparo mudam o valor real.
5. Se a pergunta não diz qual versão do alimento (ex.: "batata"), a resposta usa a melhor correspondência e lista as outras versões da TACO, pedindo que a pessoa diga qual é.
6. Se o alimento não está na TACO, a resposta diz que não encontrou (RN11). A pergunta **não** segue para o RAG, para o LLM não estimar um valor.
7. Perguntas que não são nutricionais seguem o fluxo atual do RAG.

## Termos do domínio

- **Alimento**, **Informação nutricional** (`InformacaoNutricional`) e **Resposta com fontes** (`RespostaComFontes`), do [modelo de domínio](../../docs/arquitetura/modelo-de-dominio.md).
- **Nutriente** (`Nutriente`), **valor nutricional** (`ValorNutricional`) e a situação de cada valor na TACO (`SituacaoDoValor`: medido, traço, não analisado, sem dado) são propostos por esta spec para inclusão no modelo de domínio.

## Regras de negócio

- **RN01:** os valores vêm da tabela, por código determinístico. O LLM não informa nem calcula valores nutricionais.
- **RN10:** a resposta cita a fonte (TACO, 4ª edição, NEPA/Unicamp, 2011, com a página).
- **RN11:** sem o alimento na TACO, dizer que não encontrou.
- **RN12:** calorias e nutrientes vêm da tabela TACO, não do LLM.
- Regras desta spec:
  - Os valores ficam exatamente como na TACO (`Decimal`), por 100 g da parte comestível. Não há conversão para porções nesta versão.
  - "Tr" (traço) é informado como "traços", e "NA" como "não analisado na TACO". Nenhum dos dois vira zero.
  - Sem nutriente citado na pergunta, a resposta traz energia, proteína, carboidrato, gorduras totais e fibra.
  - A busca do alimento exige que o nome principal da descrição da TACO (a parte antes da primeira vírgula, como "Arroz" ou "Feijão") esteja na pergunta. Os desempates estão em `encontrar_alimentos` (`receitas/dominio/nutricao.py`).

## Entradas e saídas

Entrada: a mesma pergunta em texto que o Miau-ricio já recebe (`POST` da pergunta na API ou `perguntar` na CLI).

Saída: `RespostaComFontes`, sem mudar o formato da API:

- `texto`: a resposta montada pelo código, com a referência `[1]`;
- `encontrou`: verdadeiro quando o alimento está na TACO;
- `trechos`: um trecho com a linha da TACO (`id` `taco-2011-<número>`, página do PDF), mostrado como fonte [1];
- `fontes`: a TACO.

Dados: `src/economia/receitas/infraestrutura/dados/taco_tabela1_centesimal.csv`, gerado do PDF por `scripts/taco/extrair_tabela_taco.py` e versionado dentro do pacote (a imagem Docker só leva `src/`). Colunas: número, descrição, grupo, página e os 11 valores centesimais (umidade, energia em kcal e kJ, proteína, lipídeos, colesterol, carboidrato, fibra, cinzas, cálcio e magnésio).

## Fora do escopo

- Calcular a informação nutricional de uma receita inteira ou de uma porção (fica para depois, também por cálculo determinístico).
- As demais colunas da Tabela 1 (sódio, potássio, ferro, vitaminas) e as tabelas de ácidos graxos e aminoácidos.
- Ligar o item do recibo do Recibaldo ao alimento da TACO.
- Tirar a TACO do RAG como texto e ajustar as perguntas `nutricao` da avaliação (decisão separada, em `docs/decisoes.md`).

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature).

## Dependências

- PDF da TACO já na base: `data/base-conhecimento/composicao-nutricional/taco_4_edicao_2011.pdf`.
- `pdfplumber`, só no grupo de desenvolvimento, para gerar o CSV (decisão em `docs/decisoes.md`).

## Riscos e limitações

- A busca do alimento é por palavras. Nomes populares que a TACO escreve de outro jeito (ex.: "aipim" para "mandioca") podem não ser achados; os sinônimos ficam numa lista no domínio, a ampliar com as perguntas reais.
- A regra que reconhece a pergunta nutricional pode deixar passar formas de perguntar que não citam um nutriente. Nesse caso, a pergunta vai para o RAG, onde a TACO ainda está como texto.
- A TACO é de 2011 e não tem produtos industrializados de marca (ex.: Big Mac): esses casos respondem que não encontraram.
- Licença: "reprodução total ou parcial permitida, desde que citada a fonte" (NEPA/Unicamp).
