# Spec: envio de imagens e PDFs no frontend

| Campo | Valor |
| --- | --- |
| Issue | #95 (Refs #80) |
| Status | Em revisão |
| Contexto delimitado | Leitura de documentos |
| Agente | Recibaldo |

## Problema

A entrega da semana 5 pede um **assistente multimodal**, com pelo menos duas modalidades e uma demonstração do fluxo. A API vai receber uma pergunta junto com uma imagem ou um PDF de nota fiscal (#92, Isabel), mas falta onde a pessoa envia o arquivo, acompanha o processamento e lê a resposta.

## Comportamento esperado

Uma tela **Documento** no frontend da `develop_gui`, com o Recibaldo:

1. A pessoa escolhe uma **imagem** (JPEG ou PNG) ou um **PDF** e escreve uma **pergunta** sobre ele (ex.: "Quanto gastei com hortifrúti?").
2. Antes de enviar, a tela confere o que dá para conferir no aparelho e mostra o aviso sem chamar a API:
   - pergunta vazia;
   - nenhum arquivo;
   - formato que não é imagem nem PDF;
   - arquivo vazio;
   - arquivo maior que 10 MB.
3. Ao enviar, a tela mostra o **estado do processamento**: enviando, recebido, validado, encaminhado, lendo e leitura concluída. A API responde assim que encaminha o documento, e a tela **consulta o resultado** a cada 1,5 s até o status `extraido` ou `falhou`. A tela não diz que a extração terminou enquanto a API não devolver o resultado.
   - Com `falhou`, a tela mostra a `mensagem_erro` da API (ou uma mensagem padrão) e marca só as etapas até `encaminhado`.
   - Depois de 40 consultas (cerca de 1 minuto) sem terminar, a tela para de consultar e avisa que a leitura está demorando.
   - Se a pessoa enviar outro documento ou sair da tela, a consulta do envio anterior para.
4. Com a extração concluída, a tela mostra:
   - a **resposta** do assistente à pergunta;
   - os **itens extraídos**, com descrição, quantidade e valor. Quantidade, unidade e valor podem vir vazios (a leitura não conseguiu), e a tela mostra "—". Os itens marcados para revisão aparecem destacados com "conferir" (RN09).
5. Erros da API aparecem como Problem Details, com a mensagem da API: 400, 404, 413, 415, 422, 500 e 503.

A tela fica atrás da flag **`documentos`**, fora de `VITE_FUNCIONALIDADES=todas`, pelo mesmo motivo da tela Verificar: a comparação visual com o site antigo usa `todas`. Para a demo: `npm run dev:demo`.

A tela **Cupom** continua como está: ela lê o QR code da NFC-e para registrar preços, um fluxo diferente deste.

## Termos do domínio

Do [modelo de domínio](../../docs/arquitetura/modelo-de-dominio.md): nota fiscal (`NotaFiscal`), item extraído (`ItemExtraido`), revisão (`Revisao`) e Recibaldo. Na tela, "documento" é o arquivo enviado: imagem ou PDF de uma nota fiscal.

## Regras de negócio

- **RN01:** a tela não calcula nada. Valores (em centavos), confiança e a marcação de revisão vêm da API, e a tela só formata com `reais()`.
- **RN09:** item com confiança abaixo de 0,85 passa por revisão. Quem decide é a API, pelo campo `revisar`, e a tela só destaca.
- **RN15:** a tela não guarda o arquivo nem a resposta no aparelho. Nada vai para o `localStorage`.
- Limite de **10 MB** por arquivo, igual ao da #92. A checagem na tela só evita um envio que seria recusado; a API continua validando tudo.

## Entradas e saídas

Contrato em `frontend/openapi/provisorio.yaml`, alinhado com as rotas da #92 (PR #103).

`POST /documentos`, `multipart/form-data`, com os campos `pergunta` (texto) e `arquivo` (JPG, JPEG, PNG ou PDF). A API confere a extensão contra o MIME, então, quando o navegador não informa o tipo, a tela envia o MIME da extensão. Responde **202** com o documento encaminhado:

```json
{
  "documento_id": "3f2c…",
  "tarefa_id": "…",
  "tipo": "imagem",
  "pergunta": "Quanto gastei com hortifrúti?",
  "status": "encaminhado",
  "resposta": null,
  "itens": null
}
```

`GET /documentos/{documento_id}` devolve o estado atual (404 se não existe ou expirou):

```json
{
  "documento_id": "3f2c…",
  "tipo": "imagem",
  "pergunta": "Quanto gastei com hortifrúti?",
  "status": "extraido",
  "resposta": "Você gastou R$ 32,47 com hortifrúti nesta nota.",
  "itens": [
    { "descricao": "BANANA PRATA KG", "quantidade": 1.2, "unidade": "KG", "valor_total": 659, "confianca": 0.78, "revisar": true }
  ],
  "mensagem_erro": null
}
```

- `tipo`: `imagem` ou `pdf`.
- `status`: `recebido`, `validado`, `encaminhado`, `processando`, `extraido` ou `falhou`.
- `resposta` e `itens` vêm `null` até o status `extraido`. `mensagem_erro` vem preenchida com `falhou`.
- `valor_total` vem em centavos. `quantidade`, `unidade` e `valor_total` podem vir `null`.

Com `VITE_DADOS_FALSOS=1`, os dados falsos imitam a fila: o `POST` devolve `encaminhado`, a primeira consulta devolve `processando` e a segunda, a nota fictícia lida, com um item para revisão. Também simulam os erros 413, 415 e 422.

## Fora do escopo

- A rota de verdade, a validação no servidor, o OCR e a leitura de PDF (#92, #93 e #94, Isabel).
- Salvar a revisão dos itens: isso continua na tela Cupom.
- Áudio e vídeo.
- Guardar o histórico de documentos enviados.

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature), cobertos pelos testes do Vitest em `frontend/src/testes/documentos.teste.ts`.

## Dependências

- **#92 (PR #103):** as rotas, o formato da resposta e os códigos de erro. Enquanto o worker não tiver os extratores (#93 e #94), a leitura de verdade termina em `falhou`; a demo usa os dados falsos.
- **#93 e #94:** o conteúdo dos itens extraídos de imagens e de PDFs.

## Riscos e limitações

- O contrato segue o PR #103. Se a #92 mudar os nomes antes do merge, muda o `provisorio.yaml` e a tela se ajusta.
- A consulta repetida usa um intervalo fixo. Se a leitura passar de 1 minuto, a pessoa precisa enviar de novo.
