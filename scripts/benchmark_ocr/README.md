# Benchmark de OCR (semana 5, #93)

Compara OCRs gratuitos e pré-treinados, rodando na CPU, sobre fotos reais de cupons e
comprovantes. O roteiro, a amostra e os resultados estão em
[docs/semana-5/benchmark-ocr.md](../../docs/semana-5/benchmark-ocr.md).

## Dados pessoais

As imagens têm CPF, nomes, agência e conta. Nada delas entra no Git:

- as imagens originais e tudo o que é gerado (`data/benchmark_ocr/`) estão no `.gitignore`;
- os textos lidos pelos OCRs passam por `anonimizacao.py` antes de ir para o disco;
- as métricas são calculadas em memória, sobre o texto cru;
- nenhuma imagem sai da máquina: os OCRs e o Ollama rodam localmente.

## Como rodar

```bash
cd scripts/benchmark_ocr
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python --index-strategy unsafe-best-match -r requirements.txt

# 1. normaliza as imagens (HEIC -> JPEG, rotação do EXIF) e gera os mosaicos
.venv/bin/python preparar.py --origem "../../EconoMIA -Benchmark OCR -Notas " --destino ../../data/benchmark_ocr

# 2. um motor por vez (ou todos em sequência)
.venv/bin/python benchmark.py --motor rapidocr
./rodar_todos.sh

# 3. tabela comparativa
.venv/bin/python relatorio.py > ../../data/benchmark_ocr/resumo.md
```

O ambiente é separado do Poetry do projeto de propósito: a biblioteca escolhida só entra
no `pyproject.toml` depois de registrada em `docs/decisoes.md`.

O Tesseract precisa do binário do sistema: `sudo apt install tesseract-ocr tesseract-ocr-por`.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `preparar.py` | Normaliza as imagens e gera `indice.json` e os mosaicos de classificação |
| `motores.py` | Adaptadores: Tesseract, RapidOCR, PaddleOCR, EasyOCR, docTR e modelos de visão do Ollama |
| `benchmark.py` | Roda um motor sobre a amostra anotada e grava `resultados/<motor>/` |
| `relatorio.py` | Junta as métricas de todos os motores numa tabela |
| `analisar_confianca.py` | Compara a confiança do docTR nas palavras lidas certo e errado, para calibrar o limite de revisão |
| `pagina_revisao.py` | Página para conferir as anotações ao lado das fotos; com `--servir`, marca cada uma como revisada |
| `conferencia.py` | Confere se itens, descontos e acréscimos anotados fecham com o total |
| `anonimizar_imagens.py` | Tarja os dados pessoais das fotos da amostra (OCR + regras de texto + QR code) |
| `pagina_anonimizacao.py` | Rota `/anonimizacao` da página de revisão: desenhar tarjas a mais e marcar a foto como conferida |
| `exportar_conjunto.py` | Monta o conjunto anonimizado (só fotos conferidas) e o manifesto de hashes para o DVC |
| `anonimizacao.py` | Mascara CPF, nomes, agência e conta antes de gravar o texto |

## Anotações

Cada imagem da amostra (`data/benchmark_ocr/amostra.json`) tem um
`data/benchmark_ocr/anotacoes/<id>.json` com o CNPJ do emitente, a data, o total, o
desconto da nota que não é de um item (`descontos_documento_centavos`), os acréscimos
(`acrescimos_centavos`) e os itens: descrição, quantidade, unidade, valor bruto
(quantidade × preço unitário) e desconto do item (`desconto_centavos`). Tudo em centavos.
As anotações não guardam dados pessoais.

O `conferencia.py` confere cada anotação: soma dos itens − descontos + acréscimos = total
(tolerância de 1 centavo por item). A página de revisão mostra essa conta em cada card. Todas estão com `revisado_por_pessoa: false`:
alguém da equipe precisa conferir antes de usar os números como referência.

Para conferir e marcar como revisado pela página (servidor só em `127.0.0.1`):

```bash
.venv/bin/python pagina_revisao.py --servir   # abre em http://127.0.0.1:8765
```

O botão "Marcar como revisado" grava `revisado_por_pessoa` no JSON. Para corrigir um valor,
edite o JSON indicado no card e recarregue a página.

## Conjunto anonimizado no DVC (DagsHub)

As fotos originais nunca saem da máquina de quem as tem. O que vai para o remoto do DVC
(DagsHub) é o conjunto anonimizado: fotos tarjadas e conferidas por uma pessoa, anotações
e um manifesto com o SHA-256 de cada arquivo (decisão de 29/11/2026 em `docs/decisoes.md`).

**Para quem tem as fotos originais** (montar uma versão nova do conjunto):

```bash
cd scripts/benchmark_ocr
.venv/bin/python anonimizar_imagens.py            # tarjas automáticas
.venv/bin/python pagina_revisao.py --servir       # conferir em /anonimizacao:
                                                  # arrastar tarja o que faltou;
                                                  # no modo liberar, retira tarja errada
.venv/bin/python exportar_conjunto.py             # só as fotos conferidas
cd ../..
dvc add data/benchmark_ocr_anonimizado
git add data/benchmark_ocr_anonimizado.dvc data/.gitignore
dvc push
```

**Para o resto da equipe** (usar o conjunto):

```bash
uv tool install dvc
dvc remote modify origin --local auth basic
dvc remote modify origin --local user <seu usuário do DagsHub>
dvc remote modify origin --local password <seu token do DagsHub>
dvc pull
cd scripts/benchmark_ocr
BENCHMARK_OCR_DADOS=data/benchmark_ocr_anonimizado .venv/bin/python benchmark.py --motor doctr
```

O `--local` grava o usuário e o token em `.dvc/config.local`, que o Git ignora. Nunca
ponha o token no `.dvc/config`. Cada `metricas.json` registra a `versao_do_conjunto`
(SHA-256 do manifesto) usada.
