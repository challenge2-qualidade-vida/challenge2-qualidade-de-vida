# Spec: leitura do PDF dos recibos

| Campo | Valor |
| --- | --- |
| Issue | #94 |
| Status | Em revisão |
| Contexto delimitado | Leitura de documentos |
| Agente | Recibaldo |

## Problema

A tela Recibo e a API (`POST /api/v1/documentos`) já recebem o PDF da nota fiscal (#92, #95), mas o worker recusa o arquivo ("o processador de documentos fiscais PDF ainda não foi integrado") e o frontend esconde a opção. Quem recebe a NFC-e por e-mail ou baixa o PDF do site da SEFAZ precisa tirar um print para conseguir enviar.

## Comportamento esperado

1. A pessoa escolhe o PDF da nota na tela Recibo, com uma pergunta, como já faz com a foto.
2. O worker transforma a **primeira página** do PDF numa imagem (PyMuPDF, a 200 dpi) e passa essa imagem pela mesma leitura da foto (spec 93): OCR com docTR e RapidOCR, conferência da soma, revisão das leituras duvidosas, resposta do Miau-ricio e gasto do mês.
3. O mesmo caminho atende o PDF digital (com camada de texto) e o PDF digitalizado (só imagem), sem um leitor separado para cada um.
4. A imagem intermediária é apagada no fim, junto com o PDF (a nota não fica guardada).
5. PDF corrompido, protegido por senha ou sem páginas termina em `falhou`, com uma mensagem que diz o que fazer.

## Termos do domínio

Nota fiscal (`NotaFiscal`), item lido (`ItemDaNota`), revisão (`RevisaoDaNota`), gasto do mês (`GastoDoMes`) e Recibaldo, do [modelo de domínio](../../docs/arquitetura/modelo-de-dominio.md). Nenhum termo novo.

## Regras de negócio

- RN01: os valores vêm da leitura e das funções determinísticas, nunca do LLM.
- RN02 e RN03: o gasto tem data e documento de origem; cada valor lido tem origem.
- As regras de confiança e de revisão são as da spec 93, sem mudança.

## Entradas e saídas

Sem mudança no contrato da API. O documento continua com `tipo: "pdf"` e passa pelas mesmas situações da imagem (`processando`, `concluido`, `revisao_pendente`, `foto_ilegivel`, `falhou`).

## Fora do escopo

- Ler as páginas depois da primeira. A NFC-e cabe numa página; juntar várias páginas numa imagem só reduziria demais a letra para o OCR.
- Usar o texto embutido do PDF digital sem OCR. O OCR da página renderizada sai limpo e reaproveita toda a conferência da spec 93.
- Boletos.

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature).

## Dependências

- #92 (validação do arquivo na API), #93 (leitura da foto), #95 (tela Recibo).
- PyMuPDF (`pymupdf`), que já está no `pyproject.toml`.

## Riscos e limitações

- Um PDF com a nota a partir da segunda página não é lido.
- A leitura do PDF leva o mesmo tempo da foto (cerca de 1 min na CPU do servidor).
