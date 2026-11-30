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

1. A pessoa escolhe uma **imagem** (JPEG ou PNG) ou um **PDF** e escreve uma **pergunta** sobre ele (ex.: "O que posso cozinhar com isso e arroz?"). O envio leva o identificador anônimo da pessoa (UUID v4 do navegador, sem dado pessoal), no cabeçalho `X-Identificador-Anonimo`, para o gasto do mês (RN33).
2. Antes de enviar, a tela confere o que dá para conferir no aparelho e mostra o aviso sem chamar a API:
   - pergunta vazia;
   - nenhum arquivo;
   - formato que não é imagem nem PDF;
   - arquivo vazio;
   - arquivo maior que 10 MB.
3. Ao enviar, a tela mostra o **estado do processamento**: enviando, recebido, validado, encaminhado, lendo e leitura concluída. A API responde assim que encaminha o documento, e a tela **consulta o resultado** a cada 1,5 s até um status final: `concluido`, `revisao_pendente`, `foto_ilegivel` ou `falhou` (#93). A tela não diz que a extração terminou enquanto a API não devolver o resultado.
   - Com `falhou`, a tela mostra a `mensagem_erro` da API (ou uma mensagem padrão) e marca só as etapas até `encaminhado`.
   - Depois de 80 consultas (cerca de 2 minutos, porque a leitura passa pelo OCR e pelo Miau-ricio) sem terminar, a tela para de consultar e avisa que a leitura está demorando.
   - Se a pessoa enviar outro documento ou sair da tela, a consulta do envio anterior para.
4. Com a leitura terminada, a tela mostra:
   - a **resposta** do assistente à pergunta, com as quebras de linha e as fontes do Miau-ricio;
   - a **categoria** da nota (mercado, farmácia ou outro), a data, o total e os problemas da nota inteira em linguagem simples (ex.: "a soma dos itens não bate com o total");
   - os **itens lidos**, com descrição, quantidade, valor, desconto e se o item é alimento. Quantidade, unidade e valor podem vir vazios, e a tela mostra "—". Os itens `a_confirmar` aparecem destacados com "conferir" e o motivo (RN09);
   - o **gasto do mês** da categoria, quando a nota fica sem pendências (RN33). Se a data da nota não foi lida, avisa que vale o mês do envio.
5. **Foto ilegível** (`foto_ilegivel`): a tela mostra o pedido de outra foto como alerta, sem itens, e um botão para escolher outra foto.
6. **Revisão** (RN09): em cada item a conferir, a pessoa pode **confirmar**, **corrigir** (descrição e valor) ou **remover**. O botão "Enviar revisão" manda tudo num único `POST /documentos/{id}/revisao`, e a tela mostra a nova resposta, a nota atualizada e o gasto.
7. **Nota de farmácia com alimento** (`tipo_de_resposta` `confirmar_alimentos`, RN34): a tela lista os alimentos e pergunta se pode usá-los na receita. "Sim" confirma esses itens pela revisão e traz a receita; "Não" mantém a resposta.
8. Erros da API aparecem como Problem Details, com a mensagem da API: 400, 404, 413, 415, 422, 500 e 503.

A tela fica atrás da flag **`documentos`**, fora de `VITE_FUNCIONALIDADES=todas`, pelo mesmo motivo da tela Verificar: a comparação visual com o site antigo usa `todas`. Para a demo com dados falsos: `npm run dev:demo`. Para a entrega, com a leitura real: `npm run dev:entrega`, que manda só `/documentos` para a API (`ECONOMIA_API`, padrão `http://127.0.0.1:8010`) e deixa o login e as outras telas nos dados falsos, porque o backend ainda não tem essas rotas.

A tela **Cupom** continua como está: ela lê o QR code da NFC-e para registrar preços, um fluxo diferente deste.

## Termos do domínio

Do [modelo de domínio](../../docs/arquitetura/modelo-de-dominio.md): nota fiscal (`NotaFiscal`), item extraído (`ItemExtraido`), revisão (`Revisao`) e Recibaldo. Na tela, "documento" é o arquivo enviado: imagem ou PDF de uma nota fiscal.

## Regras de negócio

- **RN01:** a tela não calcula nada. Valores (em centavos), confiança e a marcação de revisão vêm da API, e a tela só formata com `reais()`.
- **RN09:** item com confiança abaixo de 0,90, valor incoerente ou leitura divergente passa por revisão. Quem decide é a API, pela `situacao` do item (`a_confirmar`) e pelos `motivos`; a tela só destaca e envia o que a pessoa decidiu.
- **RN33:** o gasto do mês é somado pela API. A tela só mostra `gasto_do_mes`.
- **RN34:** numa nota que não é de mercado, o alimento só vai para a receita depois de a pessoa confirmar.
- **RN15:** a tela não guarda o arquivo nem a resposta no aparelho. Nada vai para o `localStorage`, só o identificador anônimo.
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

`GET /documentos/{documento_id}` devolve o estado atual (404 se não existe ou expirou). Com a leitura terminada (#93):

```json
{
  "documento_id": "3f2c…",
  "tipo": "imagem",
  "pergunta": "O que posso cozinhar com isso e arroz?",
  "status": "revisao_pendente",
  "tipo_de_resposta": "receita",
  "resposta": "…\n\nFontes:\n- …",
  "itens": [],
  "mensagem_erro": null,
  "nota": {
    "data_emissao": "2026-11-26", "total_centavos": 3606, "desconto_documento_centavos": 0,
    "categoria": "mercado", "motivos": [], "mecanismo": "ocr",
    "itens": [
      { "indice": 1, "descricao": "CENDURA KG", "quantidade": "0.175", "unidade": "KG",
        "preco_unitario_centavos": 379, "valor_total_centavos": 66, "desconto_centavos": 0,
        "confianca": 0.62, "situacao": "a_confirmar", "motivos": ["confianca_baixa"], "alimento": true }
    ]
  },
  "alimentos": ["TOMATE ITALIA XG"],
  "gasto_do_mes": null
}
```

- `status`: `recebido`, `validado`, `encaminhado`, `processando`, `concluido`, `revisao_pendente`, `foto_ilegivel` ou `falhou`.
- `tipo_de_resposta`: `receita`, `confirmar_alimentos`, `sem_alimentos`, `resumo` ou `foto_ilegivel`.
- `nota` vem `null` até a leitura terminar e na foto ilegível. A `quantidade` vem como texto (`"0.175"`), e os valores em centavos.
- `gasto_do_mes`: `{ "mes": "2026-11", "categoria": "mercado", "valor_da_nota_centavos": 3606, "acumulado_centavos": 7212, "mes_presumido": false }`, ou `null`.

`POST /documentos/{documento_id}/revisao`, com `{ "itens": [{ "indice": 1, "acao": "corrigir", "descricao": "CENOURA KG", "valor_total_centavos": 66 }] }` (ações `confirmar`, `corrigir` e `remover`), devolve o estado inteiro atualizado. Erros: 400 (item inexistente), 404 e 409 (documento sem nota lida).

Com `VITE_DADOS_FALSOS=1`, os dados falsos imitam a fila: o `POST` devolve `encaminhado`, a primeira consulta devolve `processando` e a segunda, a nota fictícia lida, com um item a conferir. A revisão falsa confirma os itens e devolve `concluido` com o gasto. Também simulam os erros 413, 415 e 422.

## Fora do escopo

- A rota de verdade, a validação no servidor, o OCR e a leitura de PDF (#92, #93 e #94, Isabel).
- Áudio e vídeo.
- Guardar o histórico de documentos enviados.
- Login de verdade: no modo `dev:entrega`, o login continua nos dados falsos.

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature), cobertos pelos testes do Vitest em `frontend/src/testes/documentos.teste.ts`.

## Dependências

- **#92 (PR #103):** as rotas, o formato da resposta e os códigos de erro.
- **#93 (branch `feat/93-ocr-imagens`):** a leitura das fotos, a revisão, a categoria e o gasto do mês. A tela só lê de verdade com esse backend no ar.
- **#94:** a leitura de PDFs; até lá, o PDF termina em `falhou`.

## Riscos e limitações

- O contrato segue o PR #103. Se a #92 mudar os nomes antes do merge, muda o `provisorio.yaml` e a tela se ajusta.
- A consulta repetida usa um intervalo fixo. Se a leitura passar de 2 minutos, a pessoa precisa enviar de novo.
