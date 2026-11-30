# Frontend da EconoMIA (React + Vite + TypeScript)

Interface da EconoMIA com o visual da `develop_gui` (cena 3D, gatos e animações) e só as telas que o backend atende, no escopo revisto em 30/11/2026 (#122). As regras da pasta estão em [AGENTS.md](AGENTS.md).

| Tela | Gato | Rota do backend |
| --- | --- | --- |
| Início | a turma | nenhuma |
| Recibo | Recibaldo | `POST /documentos`, `GET /documentos/{id}`, `POST /documentos/{id}/revisao` |
| Receitas | Miau-ricio | `POST /receitas/perguntas` |
| Verificar | Mia | `POST /verificacoes` |
| Configurações | Mia | nenhuma |

As telas de supermercado e preços (Cesta, Perto de mim, Tabela de preços e o Cupom pelo QR code da SEFAZ) saíram com o escopo novo e estão no histórico do Git. O Cifrão (diagnóstico financeiro) ainda não tem tela nem rota; aparece no Início como "em breve". O chat da Mia, que vai acionar todos os gatos por `POST /conversas` com SSE, também não existe ainda: a tela Receitas pergunta direto ao Miau-ricio.

## Rodar

Com o backend no ar (API em `localhost:8000`, worker RQ, Redis, PostgreSQL e Qdrant, como no `docker compose up`):

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```

O Vite repassa `/api/v1` para a API (`vite.config.ts`). Para outra porta: `ECONOMIA_API=http://127.0.0.1:8010 npm run dev`.

**Só o login é falso.** O backend ainda não tem `/auth`, então o login, o cadastro, a renovação e a saída são respondidos em `src/api/login-falso`: qualquer e-mail e senha entram (por exemplo `teste@exemplo.test`), e nada da conta vai ao servidor. Todas as outras chamadas vão à API de verdade. Quando o `/auth` existir, `VITE_LOGIN_FALSO=0` manda o login à API também.

| Variável | Para quê |
| --- | --- |
| `ECONOMIA_API` | Endereço da API para o proxy do Vite (padrão `http://localhost:8000`) |
| `VITE_LOGIN_FALSO=0` | Usa o `/auth` da API em vez do login falso |

## Contrato com o backend

O contrato fica em [`openapi/provisorio.yaml`](openapi/provisorio.yaml) e gera os tipos com `npm run tipos-api`. Ele segue as rotas do FastAPI; a única rota que o backend não tem é o `/auth`. Dinheiro em centavos e erros em Problem Details (RFC 9457).

## Testes

```bash
npm test             # Vitest: cenários das specs 95 e 98, login falso e utilidades
npm run build        # tipos da API, tsc e build
```

Os exemplos de resposta que os testes usam ficam em `src/testes/exemplos/` e não entram no site.
