# Guia de implementação: tela Documento integrada à leitura de notas

> Para a entrega da #80. Liga a tela Documento da branch `develop_gui` (#95, PR #100) ao backend da #93 (branch `feat/93-ocr-imagens`). Escrito em 30/11/2026.

## 1. Situação de partida

A tela Documento existe na `develop_gui` (`frontend/src/telas/Documento.tsx`). Ela fica escondida até ligar a flag `documentos`. Foi escrita para o contrato provisório da #92, que a #93 mudou. Se a tela for ligada à API real sem ajustes, ela fica consultando por 60 s e termina em "está demorando".

| Ponto | A tela espera (`openapi/provisorio.yaml`) | A API da #93 devolve |
|---|---|---|
| Login | `/auth/login` e `/auth/renovar` antes de mostrar qualquer tela | O backend não tem `/auth` |
| Outras telas | `/opcoes`, `/configuracoes`, `/llm` etc. ao abrir a sessão | O backend não tem essas rotas |
| Fim da leitura | `extraido` ou `falhou` | `concluido`, `revisao_pendente`, `foto_ilegivel` ou `falhou` |
| Itens | `itens[]` com `revisar`, `confianca` e `valor_total` | `itens` vazio; os itens ficam em `nota.itens[]`, com `situacao`, `motivos`, `alimento` e `valor_total_centavos`. A `quantidade` vem como texto (`"0.606"`) |
| Revisão | Não existe | `POST /documentos/{id}/revisao` com confirmar, corrigir ou remover |
| Pessoa | Nada | Cabeçalho `X-Identificador-Anonimo` (UUID v4), para somar o gasto do mês |
| Resposta | Texto curto | Texto com quebras de linha e o bloco "Fontes:" do Miau-ricio |
| Novos campos | – | `tipo_de_resposta`, `alimentos`, `gasto_do_mes`, `nota.categoria`, `nota.motivos` |
| Proxy do Vite | `/api/v1` → `localhost:8001` | A API da demo está na porta 8010 |

## 2. Contrato da API da #93

`GET /api/v1/documentos/{id}`, quando a leitura termina:

```json
{
  "documento_id": "…", "tipo": "imagem", "pergunta": "O que posso cozinhar com isso e arroz?",
  "status": "revisao_pendente",
  "tipo_de_resposta": "receita",
  "resposta": "… texto da receita …\n\nFontes:\n- …",
  "itens": [], "mensagem_erro": null,
  "nota": {
    "cnpj_emitente": "02660007000165", "data_emissao": "2026-11-26",
    "total_centavos": 3606, "desconto_documento_centavos": 0,
    "categoria": "mercado", "motivos": [], "mecanismo": "ocr",
    "itens": [
      { "indice": 1, "descricao": "CENDURA KG", "quantidade": "0.175", "unidade": "KG",
        "preco_unitario_centavos": 379, "valor_total_centavos": 66, "desconto_centavos": 0,
        "confianca": 0.62, "situacao": "a_confirmar", "motivos": ["confianca_baixa"], "alimento": true }
    ]
  },
  "alimentos": ["TOMATE ITALIA XG", "CEBOLA KG"],
  "gasto_do_mes": { "mes": "2026-11", "categoria": "mercado", "valor_da_nota_centavos": 3606,
                    "acumulado_centavos": 7212, "mes_presumido": false }
}
```

- `status`: `encaminhado` → `processando` → `concluido`, `revisao_pendente`, `foto_ilegivel` ou `falhou`. Os quatro últimos são finais. A revisão só é aceita em `revisao_pendente` e `concluido`.
- `tipo_de_resposta`: `receita`, `confirmar_alimentos` (nota de farmácia com alimento), `sem_alimentos`, `resumo` ou `foto_ilegivel`.
- `nota.categoria`: `mercado`, `farmacia` ou `outro`.
- `situacao` do item: `confirmado`, `a_confirmar` ou `removido`.
- `motivos`, do item ou da nota: `confianca_baixa`, `valor_incoerente`, `soma_nao_fecha`, `leituras_divergentes` e `campo_nao_lido`.
- `gasto_do_mes`: só vem quando a nota ficou sem pendências. Com `mes_presumido`, o mês é o do envio, porque a data da nota não foi lida.

`POST /api/v1/documentos/{id}/revisao`:

```json
{ "itens": [
  { "indice": 1, "acao": "corrigir", "descricao": "CENOURA KG", "valor_total_centavos": 66 },
  { "indice": 4, "acao": "confirmar" },
  { "indice": 2, "acao": "remover" }
] }
```

A rota devolve o estado inteiro de novo, no mesmo formato do `GET`, com a resposta refeita. Numa nota de farmácia, confirmar um item com `alimento: true` é o "sim" para usá-lo na receita. Erros: 404 (documento não existe), 409 (documento sem nota) e 400 (índice inválido).

## 3. Passos

### 0. Branch e spec (≈20 min)

- Criar a branch a partir da `develop_gui`, ligada à #95, que está aberta:

  ```bash
  git worktree add ../economia-gui origin/develop_gui
  cd ../economia-gui && scripts/nova-branch.sh feat 95 tela-leitura-nota
  ```

  O worktree deixa o backend da #93 rodando nesta pasta enquanto o frontend roda na outra.
- Acrescentar a `specs/95-envio-de-documentos/` os cenários novos: item a confirmar com revisão, farmácia com alimento, foto ilegível e gasto do mês. Pelo AGENTS.md, a funcionalidade não é implementada sem spec.

### 1. Modo "entrega": dados falsos, menos os documentos (≈30 min)

O backend não tem login nem as rotas das outras telas. Para a demo, todo o resto continua nos dados falsos e só `/documentos` vai à API real.

- `src/api/transporte.ts`: ler `VITE_API_REAL`, uma lista de prefixos como `documentos`. Quando a URL começa com `/api/v1/<prefixo>`, usar o `fetch` real; nos outros casos, `responderComDadosFalsos`.
- `vite.config.ts`: alvo do proxy por variável, `process.env.ECONOMIA_API ?? "http://localhost:8001"`.
- `package.json`: novo script

  ```json
  "dev:entrega": "VITE_DADOS_FALSOS=1 VITE_API_REAL=documentos VITE_FUNCIONALIDADES=documentos ECONOMIA_API=http://127.0.0.1:8010 vite"
  ```

- O login continua pelos dados falsos: qualquer e-mail e senha entram. A tela Documento deixa claro que a leitura é real.

### 2. Contrato no OpenAPI provisório (≈40 min)

Em `frontend/openapi/provisorio.yaml`:

- `StatusDoDocumento`: acrescentar `concluido`, `revisao_pendente` e `foto_ilegivel`. Manter `extraido` enquanto os dados falsos o usarem, ou trocá-lo de vez no passo 6.
- Novos esquemas: `ItemDaNotaLida`, `NotaLida`, `GastoDoMes`, `AcaoNaRevisao` e `RevisaoDaNota`, com os campos da seção 2.
- `ResultadoDoDocumento`: acrescentar `tipo_de_resposta`, `nota` (`NotaLida` ou null), `alimentos` e `gasto_do_mes` (`GastoDoMes` ou null).
- `/documentos` (POST): parâmetro de cabeçalho `X-Identificador-Anonimo`, opcional.
- Nova rota `POST /documentos/{documento_id}/revisao`, com corpo `RevisaoDaNota` e resposta `ResultadoDoDocumento`.
- Rodar `npm run tipos-api` para gerar o `esquema.d.ts` de novo.

### 3. Lógica da tela em `util/documentos.ts` (≈1 h)

Toda a lógica fica em funções puras, testáveis sem navegador:

- `terminou(status)`: verdadeiro para `concluido`, `revisao_pendente`, `foto_ilegivel` e `falhou`.
- `etapasAlcancadas`: os três status finais novos marcam todas as etapas, até "Leitura concluída".
- `avisoDaEtapa`:
  - `foto_ilegivel`: mostrar a própria `resposta`, que pede outra foto, como alerta;
  - `revisao_pendente`: "Confira os itens marcados com ⚠️ antes de usar estes valores.";
  - `concluido`: nenhum aviso.
- `itensDaNota(resultado)`: devolve os itens de `nota.itens`, com `revisar = situacao === "a_confirmar"`, a quantidade convertida de texto para número e os itens removidos escondidos.
- `textoDoMotivo(motivo)`, em linguagem simples:
  - `confianca_baixa`: "leitura com pouca confiança";
  - `valor_incoerente`: "quantidade × preço não bate com o valor";
  - `soma_nao_fecha`: "a soma dos itens não bate com o total";
  - `leituras_divergentes`: "as duas leituras deram valores diferentes";
  - `campo_nao_lido`: "um campo não foi lido".
- `rotuloDaCategoria`: 🛒 Mercado, 💊 Farmácia ou 🧾 Outro.
- `textoDoGasto(gasto)`: "Gasto com mercado em novembro/2026: R$ 72,12 (esta nota: R$ 36,06)". Com `mes_presumido`, acrescentar "mês do envio, a data da nota não foi lida". Os valores passam por `reais()`, que já recebe centavos.
- `acompanharDocumento`: com o OCR e o Miau-ricio, uma leitura leva até cerca de 90 s. Subir `tentativas` para 80 (2 min com 1,5 s de intervalo).
- `acoesDaRevisao(edicoes)`: transforma o que a pessoa marcou na tela no corpo de `RevisaoDaNota`.

### 4. Identificador anônimo (≈15 min)

- Trazer `identificadorAnonimo()` de `frontend/src/identificadores.ts` da `main`, ou de `feat/93`, para `src/util/identificadores.ts`. É um UUID v4 guardado no `localStorage`, sem dado pessoal (RN30).
- No `api.POST("/documentos", …)` da tela, passar `params: { header: { "X-Identificador-Anonimo": identificadorAnonimo() } }`.

### 5. Tela `telas/Documento.tsx` (≈2 h)

Na ordem em que aparece na tela:

1. **Processamento:** fica como está, com as etapas novas.
2. **Foto ilegível:** cartão de alerta com a `resposta` e o botão "Enviar outra foto", que limpa o arquivo.
3. **Resposta do Recibaldo:** mostrar em qualquer status final que tenha `resposta`, com `white-space: pre-line` para manter as quebras de linha e o bloco "Fontes:".
4. **Confirmação de alimento,** quando `tipo_de_resposta === "confirmar_alimentos"`: listar os itens com `alimento: true` e os botões "Sim, usar na receita" e "Não". O "Sim" envia `confirmar` para esses índices pela revisão.
5. **Nota lida:** categoria, data e total (`nota.total_centavos`), mais os motivos da nota (`nota.motivos`), escritos com `textoDoMotivo`.
6. **Itens lidos:** tabela com descrição, quantidade, valor (e desconto, quando houver), 🍽️ para os alimentos e a leitura (✅, ou ⚠️ com o motivo). Nas linhas `a_confirmar`, três botões:
   - **Confirmar.**
   - **Corrigir:** abre campos para a descrição e o valor, com o `CampoDinheiro` que já existe, que trabalha em centavos.
   - **Remover.**

   O botão "Enviar revisão" junta as ações num único `POST /revisao` e troca o estado pela resposta. Durante o envio, os botões ficam desabilitados.
7. **Gasto do mês:** cartão com `textoDoGasto`, só quando `gasto_do_mes` vier preenchido.

Ajustes de texto:

- `PASSOS_DO_DOCUMENTO`: "Pergunte, por exemplo: o que posso cozinhar com isso?" e "O Recibaldo lê a nota, marca o que conferir e chama o Miau-ricio para a receita".
- Placeholder da pergunta: "Ex.: o que posso cozinhar com isso e arroz?".
- **Nota de exemplo:** o cupom desenhado no canvas não foi testado no OCR real. No modo entrega, esconder o botão "Testar com uma nota de exemplo", ou conferir antes que o docTR o lê.

Regras que continuam valendo: a tela não calcula valores, só formata os centavos com `reais()` (RN01), e o arquivo e a resposta ficam só na memória (RN15).

### 6. Dados falsos (≈30 min)

Em `src/api/dados-falsos/documentos.ts`, passar a devolver o contrato novo, para `dev:demo` e os testes visuais continuarem funcionando:

- a nota fictícia em `nota.itens`, com um item `a_confirmar`;
- `status` igual a `revisao_pendente`;
- `gasto_do_mes` preenchido;
- uma resposta falsa para `POST /revisao`, que confirma os itens e passa a `concluido`.

### 7. Testes (≈1 h)

- `src/testes/documentos.teste.ts`, com `npm run teste`:
  - `terminou` e `etapasAlcancadas` com os status novos;
  - `itensDaNota`, incluindo a quantidade em texto e os itens removidos;
  - `textoDoMotivo`, `textoDoGasto` (com e sem `mes_presumido`) e `acoesDaRevisao`;
  - o envio com o cabeçalho do identificador;
  - `acompanharDocumento` parando em `revisao_pendente` e em `foto_ilegivel`.
- `transporte`: o modo híbrido manda `/api/v1/documentos` ao `fetch` real e o resto aos dados falsos.
- `npm run verificar` (tipos) e `npm run build`.
- Teste visual (`npm run teste:visual`): atualizar a captura da tela Documento, se ela mudar.

### 8. Rodar e registrar as evidências (≈40 min)

1. **Backend,** nesta pasta (`feat/93-ocr-imagens`): Redis, PostgreSQL na porta 55432, a API na 8010 e o worker, como em [andamento-entrega.md](andamento-entrega.md).
2. **Frontend,** no worktree: `cd frontend && npm install && npm run dev:entrega` e abrir http://localhost:5173. Entrar com qualquer e-mail e abrir a aba Documento.
3. **Roteiro,** com as fotos anonimizadas de `data/benchmark_ocr_anonimizado/imagens/`:

   | # | Foto | Pergunta | O que conferir na tela |
   |---|---|---|---|
   | 1 | `dab4d8cb1642.jpg` | O que posso cozinhar com isso e arroz? | Mercado, receita com fontes e CENDURA com ⚠️. Corrigir para CENOURA KG e enviar: concluído e gasto do mês |
   | 2 | `7ce3c5dc6a56.jpg` | Quero uma receita | Farmácia e a pergunta sobre o chocolate. "Sim, usar na receita" traz a receita com chocolate |
   | 3 | `3272b03ea3dd.jpg` | Quero uma receita | Farmácia e "não encontrei itens para receita" |
   | 4 | `2787795908de.jpg` | Quanto gastei? | Alerta de foto ilegível e o botão "Enviar outra foto" |

4. **Capturas de tela** dos quatro casos em `docs/semana-5/evidencias/tela_*.png`. Antes de commitar, conferir que nelas não aparece nenhum item de farmácia além do chocolate. Nas fotos anonimizadas os medicamentos aparecem; se aparecerem, cortar a tabela ou usar só os casos 1 e 4.
5. **Documento da entrega:** acrescentar a seção "Interface" em [entrega-multimodal.md](entrega-multimodal.md), com as capturas.

### 9. PR (≈15 min)

- O título segue o padrão, por exemplo `feat(frontend): integra a tela Documento à leitura de notas`; o corpo leva `Closes #95` e `Refs #80`; as labels são `semana-5`, `ux` e `enhancement`; os revisores são os do AGENTS.md.
- **A base precisa ser combinada.** A tela nasceu na `develop_gui`, que ainda não foi integrada à `main` e não tem PR aberto. O caminho natural é um PR da `feat/95-tela-leitura-nota` para a `develop_gui`. Combinar com a equipe, já que a `develop` ainda não existe.
- O PR do backend (#93, branch `feat/93-ocr-imagens`) vai em separado. A tela só funciona com ele no ar.

## 4. Fora deste guia

- Login real (`/auth`) e as rotas das outras telas no backend.
- Tipar a resposta do `GET /documentos/{id}` com um modelo Pydantic no backend, para o OpenAPI real descrever o contrato e o `provisorio.yaml` deixar de ser preciso nesta rota. Hoje a rota devolve `dict[str, object]`.
- PDF (#94) e HEIC.
- O opt-in "ajudar a melhorar a leitura" com o recorte da linha corrigida. A decisão está registrada, mas ainda não foi implementada.

## 5. Tempo estimado

Cerca de 7 h no total. Se faltar tempo, cortar nesta ordem:

1. os dados falsos (passo 6), deixando `dev:demo` no contrato antigo;
2. o "Corrigir" da revisão, ficando só confirmar e remover;
3. os testes visuais.

O caminho mínimo para a demo é: passos 1 a 5 e o passo 8.
