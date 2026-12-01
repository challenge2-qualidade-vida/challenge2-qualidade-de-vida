# Frontend da EconoMIA: regras da pasta

Vale para pessoas e assistentes de IA que mexem em `frontend/`. As regras gerais estão no `AGENTS.md` da raiz da `main`.

## O que é

App React + Vite + TypeScript que consome a API do grupo sob `/api/v1`, com o visual aprovado da `develop_gui`. Desde 30/11/2026 (#122), só tem as telas que o backend atende (Mia, Recibo, Receitas e Verificar); só o login é falso, em `src/api/login-falso`.

## Termos

Use os termos do [modelo de domínio](../docs/arquitetura/modelo-de-dominio.md) (na `main`) nos nomes de componentes, tipos e variáveis, em português e sem acentos:

| Na tela | No código |
| --- | --- |
| Recibo, item lido | `NotaFiscal`, `ItemDaNota` |
| Categoria do estabelecimento | `CategoriaDaNota` (mercado, farmácia, outro) |
| Gasto do mês | `GastoDoMes` |
| Revisão | `RevisaoDaNota` |
| Alegação, veredito | `Alegacao`, `Veredito` |
| Conversa, pedido | `Conversa`, `Pedido` |

Supermercado, preços de produtos, promoções, encartes e lista de compras saíram do escopo (#122): não reintroduza esses termos.

## Regras

- **Visual:** não mude cores, textos, espaçamentos nem animações. O CSS é o original, em `src/estilos/estilo.css`. Mudança de visual só com pedido do Guilherme.
- **API:** só pelo cliente gerado (`src/api/cliente.ts`). Nada de `fetch` escrito à mão para a API. A única exceção é o stream SSE do chat da Mia, em `src/api/sse.ts`, porque o openapi-fetch não lê streams.
- **Contrato:** os tipos vêm de `openapi/provisorio.yaml` (`npm run tipos-api`). Não edite `src/api/esquema.d.ts` à mão.
- **Erros:** toda resposta de erro é Problem Details. Use `ProblemaDaApi` e `mensagemDoProblema` (`src/api/problemas.ts`).
- **Dinheiro:** a API manda centavos (inteiro). Formate só na tela, com `reais()` de `src/util/formato.ts`. O frontend não calcula valores (RN01).
- **Dados no aparelho:** só o identificador anônimo. Nada de dado pessoal ou sensível no `localStorage`. O token de acesso fica só na memória.
- **Sem dados falsos:** as telas chamam a API de verdade. Exemplos de resposta só nos testes, em `src/testes/exemplos/`.
- **Efeitos:** a cena 3D, os gatos vivos e as animações ficam em `src/efeitos/`. Eles leem o DOM pelos mesmos ids e classes do site antigo, então não troque ids nem classes.

## Limites

- `src/telas/` pode importar `componentes/`, `estado/`, `api/`, `util/` e `efeitos/`.
- `src/componentes/` não importa `telas/`.
- `src/api/` não importa nada de React.

## Comandos

```bash
npm install
npm run dev             # com a API em localhost:8000 (ECONOMIA_API muda o endereço)
npm run verificar       # checagem de tipos
npm test                # testes de unidade (Vitest)
```
