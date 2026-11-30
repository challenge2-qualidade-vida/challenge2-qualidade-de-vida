# Entrega da semana 5: assistente multimodal

> Entrega da #80 (implementação na #93), em 30/11/2026. O EconoMIA cruza duas modalidades: **texto** (a pergunta da pessoa) e **imagem** (a foto da nota fiscal), para responder com receitas a partir do que foi comprado e para registrar o gasto do mês.

## 1. Modalidades e formatos aceitos

| Modalidade | Formato | Onde entra | Situação |
|---|---|---|---|
| Texto | Pergunta em português | Campo `pergunta` do `POST /api/v1/documentos`, junto com a foto | ✅ |
| Imagem | JPG, JPEG e PNG, até 10 MiB; o conteúdo é conferido, não só a extensão (#92) | Campo `arquivo` do mesmo `POST` | ✅ |
| PDF | Aceito na entrada (#92) | O worker ainda não lê o conteúdo (#94) | ⬜ |
| HEIC (iPhone) | Não aceito pela API | No navegador, o iPhone costuma converter para JPEG | ⬜ |

## 2. Fluxo

```
POST /api/v1/documentos  (pergunta + foto + X-Identificador-Anonimo)
  → API valida o arquivo e enfileira (Redis + RQ)            ← #92
  → worker (Recibaldo):
      1. OCR docTR na rotação certa (testa 0°, 90°, 180°, 270°)
         confiança média < 0,75 → "foto ilegível, envie outra"
      2. regras NFC-e → itens (descrição, quantidade, preço, valor, desconto)
         CNPJ, total ou soma com problema → RapidOCR na página desvirada
         soma ainda não fecha → LLM organiza o texto em JSON (o código confere a conta)
      3. verificações de leitura (spec 93): confiança < 0,90, quantidade × preço ≠ valor,
         soma ≠ total, leituras divergentes, campo não lido → item "a confirmar"
      4. categoria da nota (mercado, farmácia, outro) e quais itens são alimento
      5. resposta, cruzando a pergunta com a nota:
           mercado + pede receita     → Miau-ricio (RAG de receitas) com os alimentos
           farmácia com alimento      → "é nota de farmácia, identifiquei X… confirma?"
           sem alimento               → "não encontrei itens para receita"
           não pede receita           → resumo da nota
      6. nota sem pendências → soma no gasto do mês (PostgreSQL)
GET  /api/v1/documentos/{id}          → status, categoria, itens, motivos, resposta, gasto
POST /api/v1/documentos/{id}/revisao  → confirmar, corrigir ou remover itens → nova resposta
```

As escolhas vêm do [benchmark de OCR](benchmark-ocr.md): o docTR leu melhor entre sete motores, e o RapidOCR é o fallback por ser rápido. O modelo de visão (LLM) ficou fora da leitura porque inventou texto numa foto ilegível.

## 3. Como os dados da imagem viram a resposta

Exemplo real, com a foto anonimizada de um cupom de supermercado e a pergunta "O que posso cozinhar com isso e arroz?" ([evidências](evidencias/)):

| Etapa | O que a imagem forneceu | Como foi usado |
|---|---|---|
| OCR | `0005 0001538 PEITO BOVINO KG` / `0,606 N6r 34.99 21,20` | Item com quantidade 0,606 kg, preço R$ 34,99 e valor R$ 21,20 |
| Fallback | O docTR leu o CNPJ errado ("02.60.007/000-5"); o RapidOCR leu "02.660.007/0001-65" | CNPJ completado sem pedir nada à pessoa |
| Verificação | 0,606 × 34,99 = 21,20; a soma dos 6 itens = R$ 36,06 = o total | Itens confirmados; só "CENDURA" (cenoura lida errado) ficou "a confirmar" por confiança baixa |
| Categoria | "LR COMERCIAL DE **ALIMENTOS** LTDA" | Mercado |
| Cruzamento com o texto | Alimentos confirmados: tomate, cebola, carne bovina, repolho; da pergunta: arroz | O Miau-ricio recebe "Que receita posso fazer com tomate, cebola, carne bovina, repolho e arroz?" e responde com receitas e **fontes** (RN10) |
| Revisão | A pessoa corrige "CENDURA" para "CENOURA" | Nota concluída; R$ 36,06 somam no gasto de mercado de novembro/2026 |

Na nota de farmácia com um chocolate, a resposta é "Esta é uma nota fiscal de farmácia, mas identifiquei o item CHOC PRESTIGIO 33G, que pode ser usado numa receita. Confirma que quer usar?". Depois da confirmação pelo `POST /revisao`, vem a receita.

## 4. Limitações conhecidas

- **Amostra pequena:** os limites (0,90 por palavra e 0,75 por página) foram calibrados em 31 fotos, quase todas de farmácia, com só um cupom completo de supermercado.
- **Alimento por lista de termos:** um alimento fora da lista não vai para o Miau-ricio. Um erro de OCR de uma letra é tolerado ("CENDURA" → cenoura).
- **Busca do Miau-ricio sensível à lista:** com muitos ingredientes, ou com um que destoa, a busca fica abaixo do limiar. O Recibaldo tenta outras combinações (lista inteira, sem um de cada vez, os três primeiros) antes de dizer que não encontrou.
- **Layouts de cupom:** o parser cobre os layouts do benchmark (item em uma ou em duas linhas, desconto em linha própria, "Desconto/Subtotal", coluna já com desconto). Layouts novos podem cair no LLM ou na revisão.
- **PDF e HEIC:** ainda não são lidos (seção 1).
- **CPU:** cada foto leva de 3 a 12 s de OCR (até 4 rotações), mais o tempo do Miau-ricio.
- **Gasto do mês sem data:** quando a data da nota não é lida, vale o mês do envio, marcado com `mes_presumido`.
- **Pendentes (spec 93):** o evento `ExtracaoRevisada`, a entrega dos itens ao Cifrão e a origem "informado pelo usuário" (RN03) dependem do contexto `financas` (Cifrão).

## 5. Casos de falha e mitigação

| Falha | Exemplo visto | Mitigação |
|---|---|---|
| Foto ilegível | Foto tremida: confiança média 0,62 | Abaixo de 0,75, a resposta pede outra foto e não mostra itens |
| Valor lido errado com confiança alta | No benchmark, o único valor errado teve confiança 0,9999 | Verificações determinísticas: quantidade × preço, soma com o total, as duas leituras de OCR comparadas |
| Modelo de visão inventando texto | O qwen3.5 devolveu um cupom inteiro para a foto tremida | O LLM não lê a imagem; só organiza o texto do OCR, e a conta dele é conferida pelo código. Se não fechar, a leitura por regras fica |
| Foto deitada ou de cabeça para baixo | 5 das 31 fotos | O docTR testa as 4 rotações e fica com a de maior confiança |
| CNPJ ou total ilegível | CNPJ do Veneza lido como "02.60.007/000-5" | O RapidOCR lê a mesma página; os campos que faltam são completados |
| Soma dos itens ≠ total | Total lido R$ 208,36 em vez de R$ 208,86 | Documento marcado `soma_nao_fecha`; tentativa com RapidOCR e LLM; senão, revisão da pessoa |
| Pergunta que não acha receita | "peito bovino kg" não passa do limiar | Nome genérico do alimento ("carne bovina") e outras combinações; sem resultado, diz que não encontrou (RN11) |
| Dados pessoais no texto | CPF, nome e endereço do consumidor no cupom | `mascarar_documento` antes de qualquer registro (RN30); o CPF não entra no resultado (RN15); a foto é apagada depois da leitura |

## 6. Como rodar a demo

```bash
docker compose up --build   # api, worker, redis, postgres, flyway (migrações) e qdrant
```

```bash
curl -s -X POST localhost:8000/api/v1/documentos \
  -H "X-Identificador-Anonimo: 3f2b8c1e-7a4d-4e9b-9c2a-5d6e7f8a9b0c" \
  -F "pergunta=O que posso cozinhar com isso e arroz?" \
  -F "arquivo=@nota.jpg;type=image/jpeg"
```

```bash
curl -s localhost:8000/api/v1/documentos/<documento_id>
```

```bash
curl -s -X POST localhost:8000/api/v1/documentos/<documento_id>/revisao \
  -H "Content-Type: application/json" \
  -d '{"itens":[{"indice":1,"acao":"corrigir","descricao":"CENOURA KG"}]}'
```

As fotos de teste (anonimizadas) estão no DagsHub, versionadas pelo DVC: rode `dvc pull` e use `data/benchmark_ocr_anonimizado/imagens/`. O ambiente usado na gravação das evidências está em [andamento-entrega.md](andamento-entrega.md).

## 7. Evidências

Em [evidencias/](evidencias/), com os itens que não são alimento trocados por "[item não alimentício]" e sem o identificador da pessoa:

| Caso | Arquivos | Resultado |
|---|---|---|
| 1. Mercado + "o que posso cozinhar com isso e arroz?" | `1_mercado_*.json` | Receita com fontes; "CENDURA" a confirmar; depois da revisão, nota concluída e gasto somado |
| 2. Farmácia com chocolate + "quero uma receita" | `2_farmacia_chocolate_*.json` | Pedido de confirmação; depois da revisão, receita com chocolate |
| 3. Farmácia sem alimento | `3_farmacia_sem_alimento_resultado.json` | "Não encontrei itens que possam ser usados numa receita" |
| 4. Foto tremida | `4_foto_ilegivel_resultado.json` | "Envie outra foto" |
| Gasto do mês | `gasto_do_mes.txt` | Mercado de 11/2026 com 2 notas (R$ 72,12); farmácia por mês da emissão |

**Testes:** 795 passando (unidade e BDD, incluindo 15 cenários da [spec 93](../../specs/93-ocr-imagens/cenarios.feature)), com 90% de cobertura e os 10 contratos de arquitetura do import-linter mantidos.
