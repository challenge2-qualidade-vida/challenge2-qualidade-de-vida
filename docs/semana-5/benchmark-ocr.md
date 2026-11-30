# Benchmark de OCR para comprovantes de compra

> **Status:** rodada de 29/11/2026, referente à issue #93. Decisões registradas em [decisões](../decisoes.md): **docTR como OCR principal** e **RapidOCR como fallback** (validadas com fontes) e **limite de confiança de 0,90** na RN09. As 31 anotações foram revisadas pela equipe. A confirmação das leituras duvidosas está na [spec 93](../../specs/93-ocr-imagens/spec.md), aprovada.

## 1. Objetivo

A POC da semana 5 ([seção 8.1](POC_pipeline_compras_economia_domestica.md)) decidiu começar a leitura de imagens pelo **OCR tradicional** e deixar os **modelos de visão** como alternativa ou fallback, conforme qualidade, custo e execução local. Este benchmark mede isso em fotos reais de cupons e comprovantes, comparando OCRs gratuitos e pré-treinados que rodam na CPU do servidor da equipe.

## 2. Dados

A pasta de origem tem **346 imagens** (210 JPG/JPEG, 54 PNG e 82 HEIC). Classificadas à vista:

| Tipo | Quantidade aproximada |
|---|---:|
| Cupons NFC-e fotografados (quase todos de farmácia) | ~240 |
| Prints de comprovantes de banco digital | ~60 |
| Comprovantes bancários em papel (depósito, TED, boleto) | ~40 |
| Outros (recibo estrangeiro, cupom ECF antigo, Correios, receituário) | poucos |

Há só **dois cupons de supermercado**: um cortado e outro (Veneza, com itens vendidos por quilo) acrescentado em 29/11/2026. O layout da NFC-e é o mesmo em qualquer comércio, mas a amostra precisa de mais cupons de supermercado antes da avaliação final.

### 2.1 Amostra anotada

Para cobrir os casos difíceis, as 31 imagens foram escolhidas por categoria, não sorteadas:

| Categoria | Imagens | O que testa |
|---|---:|---|
| `nfce_reta` | 10 | Cupom de frente, bem iluminado |
| `nfce_girada` | 5 | Foto deitada (90°) ou de cabeça para baixo (180°) |
| `nfce_dificil` | 6 | Papel amassado, impressão falhada, cupom pequeno no meio da foto, foto tremida |
| `comprovante_digital` | 4 | Print de app (Nubank, Inter, PicPay, TED) |
| `comprovante_papel` | 3 | Comprovante de caixa eletrônico |
| `outro` | 2 | Recibo do Panamá em espanhol; cupom fiscal ECF |
| `nfce_supermercado` | 1 | Itens por quilo (quantidade com 3 casas); a soma dos itens fecha com o total |

Cada anotação registra o CNPJ do emitente, a data, o total em centavos e os itens (descrição, quantidade, unidade e valor). **As anotações não guardam dados pessoais.** Uma das imagens (foto tremida) é ilegível de propósito: serve para medir se o OCR inventa texto.

## 3. OCRs comparados

| Motor | Tipo | Licença | Versão |
|---|---|---|---|
| Tesseract | OCR clássico (LSTM) | Apache 2.0 | 5.5.0, `por` |
| RapidOCR | Modelos do PaddleOCR em ONNX | Apache 2.0 | 1.4.4 |
| PaddleOCR | Detecção + classificação de ângulo + reconhecimento | Apache 2.0 | 2.10 |
| EasyOCR | CRAFT + CRNN (PyTorch) | Apache 2.0 | 1.7.2, `pt` |
| docTR | DBNet + CRNN (PyTorch), com detecção de orientação | Apache 2.0 | 1.2.0 |
| gemma3:12b | Modelo de visão pelo Ollama | Gemma Terms | já instalado |
| qwen3.5:9b | Modelo de visão pelo Ollama | Apache 2.0 | já instalado |

Todos rodaram na CPU (16 núcleos, sem GPU), localmente: nenhuma imagem saiu da máquina.

## 4. Métricas

Para cada imagem, o texto do OCR é comparado com a anotação:

- **Total, CNPJ e data:** o texto contém o valor anotado? A comparação aceita variações de formato (`85,50` ou `85.50`, `1.784,03`, `04/12/17` ou `04/12/2017`, CNPJ com ou sem pontuação).
- **Descrição dos itens:** fração dos itens cuja descrição aparece no texto com similaridade de pelo menos 85% (`rapidfuzz.partial_ratio`, sem espaços nem acentos).
- **Valor dos itens:** fração dos itens cujo valor aparece no texto.
- **Tempo:** mediana por imagem, sem contar a carga do modelo.
- **Confiança:** média da confiança por trecho, quando o motor a fornece.

Estas métricas medem se a **informação foi lida**. Elas não medem se o texto está na ordem certa, nem se o motor **inventou** algo (ver 5.2).

## 5. Resultados

Rodada final de 29/11/2026: 31 imagens, anotações revisadas pela equipe.

| Motor | Total | CNPJ | Data | Descr. itens | Valor itens | Seg./imagem | Confiança |
|---|---:|---:|---:|---:|---:|---:|---:|
| **docTR** | **100%** | 71% | **96%** | **95%** | 99% | 1,7 | 94% |
| **qwen3.5:9b** (visão) | 97% | **90%** | **96%** | **95%** | **100%** | 41,2 | — |
| RapidOCR | 97% | 71% | 78% | 87% | 94% | **0,8** | 94% |
| PaddleOCR | 97% | 67% | 78% | 84% | 92% | 1,2 | 93% |
| gemma3:12b (visão) | 86% | 67% | 70% | 69% | 87% | 17,5 | — |
| EasyOCR | 79% | 43% | 74% | 47% | 75% | 7,3 | 59% |
| Tesseract | 62% | 29% | 65% | 48% | 57% | 1,4 | 59% |

### 5.1 Por categoria

- **Cupom reto:** o qwen3.5 leu 100% de tudo, e o docTR, 100% de tudo menos um valor de item (97%). RapidOCR e PaddleOCR erraram a data em 3 de 7, por juntarem os números.
- **Cupom girado:** é o que mais separa os motores. O docTR, com a detecção de orientação ligada, leu 100%. EasyOCR e Tesseract leram 0%. RapidOCR e PaddleOCR ficaram em ~80%, porque o classificador de ângulo deles corrige linhas tortas, não a página inteira.
- **Cupom difícil:** o docTR leu 100% dos totais e das datas, mas não leu nenhum CNPJ (0%) nesta categoria. O qwen3.5 leu 80% dos CNPJs.
- **Comprovantes bancários:** todos os bons motores leram o valor; não há itens.
- **Cupom de supermercado** (itens por quilo): o RapidOCR leu 100% de tudo, inclusive o CNPJ e todas as descrições. O docTR não leu o CNPJ e errou uma descrição (83%). É um exemplo de onde o fallback ajuda.

### 5.2 Riscos encontrados

- **O modelo de visão inventa texto.** Na foto tremida, que nenhuma pessoa lê com segurança, o qwen3.5 devolveu um cupom completo: data, hora, parcelas, juros e códigos de autorização. A maior parte disso não dá para ler na imagem. Os OCRs tradicionais devolveram texto quebrado ("ONP", "VALOR TOTALRE"), que já indica que a leitura foi ruim. Esse é o motivo para não usar o modelo de visão como leitor principal sem validação (RN01, RN04).
- **Nenhum motor disse "ilegível"** na foto tremida, nem o modelo de visão, que tinha essa instrução no prompt. Detectar foto ruim precisa de uma regra própria: confiança média baixa, pouco texto reconhecido ou falha na validação dos totais.
- **O modelo de visão não dá confiança** e é 20 a 50 vezes mais lento na CPU (17 a 41 s por imagem, contra 1 a 2 s).
- **O qwen3.5 juntou o cupom inteiro numa linha só** em uma das imagens. A leitura tem os valores, mas perde a estrutura de linhas que o Recibaldo usaria para montar os itens.

## 6. Escolha

Registrada em [decisões](../decisoes.md) em 29/11/2026:

1. **OCR principal: docTR.** Teve a melhor leitura entre os OCRs tradicionais, trata fotos giradas, dá confiança por palavra (o que alimenta o campo `confianca` do contrato normalizado da POC) e roda em ~1,7 s por imagem na CPU. Ele usa PyTorch, que o projeto já tem por causa do sentence-transformers.
2. **Fallback: RapidOCR**, no lugar do modelo de visão, por causa do tempo do qwen3.5 (~41 s por imagem contra ~0,8 s). Nas leituras em que o docTR falhou, os dois recuperam quase o mesmo: o RapidOCR, 5 de 9 (quase todas de CNPJ); o qwen3.5, 6 de 9. A diferença está no custo e no risco: o qwen3.5 leva 50 vezes mais tempo e inventou um cupom inteiro na foto ilegível. No fallback, o RapidOCR recebe a página já desvirada pelo docTR, porque sozinho ele erra nas fotos giradas.
3. **O modelo de visão fica fora do fluxo.**
4. **Tesseract e EasyOCR descartados** para fotos de cupom.

## 6.1 Confiança e revisão

Para calibrar quando pedir confirmação à pessoa, o [analisar_confianca.py](../../scripts/benchmark_ocr/analisar_confianca.py) comparou, palavra por palavra, a confiança do docTR nas leituras certas e nas erradas (palavras parecidas com a anotada, mas diferentes):

| Tipo | Palavras comparadas | Lidas errado | Confiança mediana (certas) | Confiança mediana (erradas) |
|---|---:|---:|---:|---:|
| Valores (total e itens) | 110 | 1 | 0,9995 | 0,9999 |
| Palavras das descrições | 169 | 17 | 0,9998 | 0,957 |

| Limite | Erros de descrição abaixo do limite (seriam perguntados) | Leituras certas perguntadas à toa |
|---:|---:|---:|
| 0,85 (RN09 até 29/11/2026) | 29% | 3% |
| **0,90 (RN09 desde 29/11/2026)** | **41%** | **5%** |
| 0,95 | 41% | 8% |

Conclusões:

- **Nos valores, a confiança não pega o erro.** O único valor lido errado saiu com 0,9999. A proteção dos valores precisa ser determinística: quantidade × preço = valor, soma dos itens = total, e as leituras do docTR e do RapidOCR concordando.
- **Nas descrições, a confiança ajuda**, mas não resolve sozinha: com 0,90, pega 41% dos erros.
- **A confiança média da página separa a foto ilegível:** 0,62 na foto tremida, contra 0,84 na pior foto legível.

Por isso a [spec 93](../../specs/93-ocr-imagens/spec.md), aprovada em 29/11/2026, ampliou a RN09: o item vai para confirmação quando falha em qualquer **verificação de leitura** (confiança, coerência de valores, soma com o total, divergência entre os OCRs, campo não lido), e a pessoa vê o motivo. A amostra é pequena (1 erro de valor, 17 de descrição): os limites precisam ser recalculados com mais fotos.

## 7. Anonimização (RN30)

As imagens têm CPF, nomes, endereço, agência e conta. No benchmark:

- as imagens e tudo o que é gerado ficam fora do Git (`.gitignore`);
- as métricas são calculadas em memória, e só o texto anonimizado vai para o disco;
- todo o processamento é local.

O `mascarar_texto` do projeto pega CPF, e-mail, telefone, cartão e chave de NFC-e, mas **não pega nomes**. Os cupons e comprovantes trazem nomes em lugares previsíveis, e o benchmark acrescenta regras para eles ([anonimizacao.py](../../scripts/benchmark_ocr/anonimizacao.py)):

| Caso | Exemplo (fictício) | Vira |
|---|---|---|
| Nome ao lado do CPF | `CPF: 123.456.789-09 FULANO DE TAL` | `CPF: [CPF] [NOME]` |
| Nome na linha de baixo do CPF | `CONSUMIDOR-CPF: ...` / `FULANO DE TAL` | `[NOME]` |
| CPF parcialmente oculto | `123.***.***-09` | `[CPF]` |
| Rótulos de pessoa | `Titular`, `Favorecido`, `Pagador`, `Nome:`, `Endereço:` | `[NOME]` |
| Agência e conta | `Agência 0001 Conta 1234567-8` | `Agência [CONTA] Conta [CONTA]` |
| Saudação de fidelidade | `OLAFULANO, SEJA BEM-VINDO` | `OLA [NOME], SEJA BEM-VINDO` |

Na implementação da #93, essas regras devem ir para `compartilhado/mascaramento.py`, com testes, e ser aplicadas ao texto do OCR antes de qualquer registro no Langfuse ou no Redis. Ainda ficam de fora o endereço do consumidor sem rótulo e o nome do operador de caixa.

## 8. Limitações

- **Amostra pequena (31) e concentrada em farmácia.** Antes de fechar os limites de revisão, é preciso ampliar com cupons de supermercado.
- **"Contém o valor" pode dar falso positivo:** o mesmo número pode aparecer em outra linha do cupom, como o subtotal igual ao total.
- **As métricas não penalizam texto inventado.** Por isso o risco do modelo de visão aparece na análise qualitativa (5.2), não na tabela.
- **Só o docTR foi testado com detecção de orientação.** Os outros motores podem melhorar com a página corrigida antes do OCR.

## 9. Próximos passos

1. Acrescentar cupons de supermercado (há só um completo) e recalibrar os limites.
2. Implementar a [spec 93](../../specs/93-ocr-imagens/spec.md).
3. Testar o docTR com outras arquiteturas (`parseq`, `db_mobilenet`) e o RapidOCR com a página desvirada pelo docTR.
4. Medir a etapa seguinte: o Recibaldo montando os itens a partir do texto do docTR (precisão por item, soma dos itens comparada ao total).
5. Levar as regras de anonimização para `compartilhado/mascaramento.py`, com testes.

## 10. Como reproduzir

As instruções estão em [scripts/benchmark_ocr/README.md](../../scripts/benchmark_ocr/README.md). Para rodar todos os motores, um por vez:

```bash
cd scripts/benchmark_ocr && ./rodar_todos.sh
```
