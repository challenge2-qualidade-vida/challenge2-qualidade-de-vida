# Como funciona o frontend da EconoMIA

> Guia para apresentar o frontend: o que ele faz, como foi construído, que ferramentas usa e por quê.
> Autor: Guilherme Barros (AI Engineering e frontend). Código em [`frontend/`](../../frontend/).
> Revisto em 01/12/2026 (#141) para o escopo novo (#122): saíram as telas Cesta, Cupom, Perto de mim e Tabela de preços.

## Sumário

1. [Em uma frase](#1-em-uma-frase)
2. [As ferramentas e por que cada uma](#2-as-ferramentas-e-por-que-cada-uma)
3. [Como o código está organizado](#3-como-o-código-está-organizado)
4. [As telas, uma a uma](#4-as-telas-uma-a-uma)
5. [Como o front conversa com o backend](#5-como-o-front-conversa-com-o-backend)
6. [Login e dados da pessoa](#6-login-e-dados-da-pessoa)
7. [Visual: gatos vivos, 3D e animações](#7-visual-gatos-vivos-3d-e-animações)
8. [Testes](#8-testes)
9. [Como rodar e demonstrar](#9-como-rodar-e-demonstrar)
10. [Regras de negócio que o front respeita](#10-regras-de-negócio-que-o-front-respeita)
11. [O que ainda falta](#11-o-que-ainda-falta)

---

## 1. Em uma frase

O frontend é **um aplicativo web em React + TypeScript** que mostra as telas da EconoMIA (Início, Mia, Receitas, Verificar, Recibo e Configurações) e **conversa com a API do grupo** para receber as respostas dos agentes: a Mia, o Recibaldo, o Miau-ricio e, em breve, o Cifrão.

Ele **não calcula valores**. Somas e totais vêm prontos do backend, em centavos (RN01). O front só pede, recebe e mostra.

---

## 2. As ferramentas e por que cada uma

Todas são gratuitas e de código aberto. As versões estão fixas no [`package.json`](../../frontend/package.json).

| Ferramenta | Para que serve | Por que foi escolhida |
| --- | --- | --- |
| **React 19** | Monta a interface em componentes | Decisão do grupo (#31) |
| **TypeScript 5.9** | Tipos: o editor avisa o erro antes de rodar | Com o contrato da API tipado, um campo com nome errado vira erro de compilação |
| **Vite 8** | Servidor de desenvolvimento e empacotador | Abre na hora e recarrega ao salvar; o build vai para `dist/` |
| **openapi-typescript** e **openapi-fetch** | Geram os tipos a partir do contrato da API ([`openapi/provisorio.yaml`](../../frontend/openapi/provisorio.yaml)) e fazem as chamadas tipadas | Front e backend falam a mesma língua |
| **Three.js** | A cena 3D da abertura: moedas e comida caindo na cesta | Efeito leve, carregado depois que o app abre |
| **GSAP** e **Lenis** | Animações (título entrando palavra por palavra) e rolagem suave com o mouse | Desligam com `prefers-reduced-motion` |
| **WebGL 2** | Os gatos vivos: respiram, piscam e olham para o cursor | Escrito à mão, sem biblioteca |
| **Vitest** e **jsdom** | Testes de unidade e das telas, sem navegador | Rápidos e rodam no CI |

---

## 3. Como o código está organizado

```text
frontend/src/
├── App.tsx                 decide entre a tela de acesso e o app, e monta as telas
├── telas/                  uma tela por arquivo
│   ├── Inicio.tsx          abertura, atalhos e a turma de gatos
│   ├── Mia.tsx             chat da Mia, com texto e foto do recibo (SSE)
│   ├── Conversa.tsx        perguntas direto ao Miau-ricio (tela Receitas)
│   ├── Verificar.tsx       verificação de alegações
│   ├── Documento.tsx       envio da foto do recibo e revisão (tela Recibo)
│   ├── Configuracoes.tsx   o que fica guardado no aparelho
│   └── Acesso.tsx          entrar e criar conta (login de demonstração)
├── componentes/            pedaços repetidos: estrutura, cabeçalho, gato vivo, janela da receita
├── api/                    cliente tipado, SSE da conversa, erros (Problem Details) e o login falso
├── autenticacao/           sessão da pessoa
├── estado/                 navegação entre as telas
├── util/                   funções puras e testadas: citações, documentos, Mia, receitas, verificação
├── efeitos/                cena 3D, gatos vivos, animações e a ponte entre eles e o React
├── estilos/                o CSS do app
└── testes/                 testes do Vitest e exemplos de respostas da API
```

As regras ficam em `util/`, como funções puras. As telas só chamam essas funções e desenham o resultado, o que deixa quase tudo testável sem navegador.

---

## 4. As telas, uma a uma

A navegação fica **embaixo no celular** e **na lateral no computador**.

| Tela | Arquivo | O que a pessoa faz | Rota da API |
| --- | --- | --- | --- |
| **Início** | [`telas/Inicio.tsx`](../../frontend/src/telas/Inicio.tsx) | Vê a abertura, os atalhos ("Enviar um recibo", "Pedir uma receita", "Conversar com a Mia"), a turma de gatos e a dica do dia. O atalho do Cifrão aparece desativado, como "em breve" | — |
| **Mia** | [`telas/Mia.tsx`](../../frontend/src/telas/Mia.tsx) | Conversa por texto ou anexa a foto de um recibo. A Mia mostra qual gato chamou e devolve a receita, o veredito ou a leitura do recibo | `POST /conversas`, `POST /conversas/{id}/mensagens` (SSE) |
| **Receitas** | [`telas/Conversa.tsx`](../../frontend/src/telas/Conversa.tsx) | Pergunta direto ao Miau-ricio. Vê a resposta com as fontes numeradas, os ingredientes que faltam e os trechos usados | `POST /receitas/perguntas` |
| **Verificar** | [`telas/Verificar.tsx`](../../frontend/src/telas/Verificar.tsx) | Escreve uma alegação sobre alimentação e escolhe explicação completa ou rápida. Vê o veredito com as fontes | `POST /verificacoes` |
| **Recibo** | [`telas/Documento.tsx`](../../frontend/src/telas/Documento.tsx) | Envia a foto da nota com uma pergunta, acompanha a leitura, revisa os itens duvidosos e vê o gasto do mês | `POST /documentos`, `GET /documentos/{id}`, `POST /documentos/{id}/revisao` |
| **Configurações** | [`telas/Configuracoes.tsx`](../../frontend/src/telas/Configuracoes.tsx) | Vê o que fica guardado no aparelho e apaga esses dados | — |
| **Acesso** | [`telas/Acesso.tsx`](../../frontend/src/telas/Acesso.tsx) | Entra ou cria conta (por enquanto, de demonstração) | `/auth` respondido pelo login falso |

**Por enquanto, a tela Recibo aceita só foto (JPEG ou PNG).** O worker ainda não lê PDF (#94). A chave `PDF_DISPONIVEL`, em [`util/documentos.ts`](../../frontend/src/util/documentos.ts), volta o PDF quando a #94 entrar.

---

## 5. Como o front conversa com o backend

- **Contrato tipado.** `npm run tipos-api` gera `src/api/esquema.d.ts` a partir do OpenAPI. Uma mudança no contrato aponta, na compilação, todos os lugares do front que precisam mudar.
- **Chat em tempo real (SSE).** A conversa com a Mia chega em eventos: primeiro qual gato foi chamado, depois o texto e, no fim, os blocos estruturados (receitas, veredito ou recibo). O leitor fica em [`api/sse.ts`](../../frontend/src/api/sse.ts).
- **Leitura demorada.** O recibo é lido no worker. O front recebe o `documento_id` e consulta o estado até a leitura terminar, mostrando as etapas.
- **Erros.** A API responde no formato Problem Details (RFC 9457). [`api/problemas.ts`](../../frontend/src/api/problemas.ts) transforma o erro numa mensagem que não culpa a pessoa.
- **Em desenvolvimento**, o Vite repassa `/api/v1` para o backend local (`ECONOMIA_API`, padrão `http://localhost:8000`).

---

## 6. Login e dados da pessoa

- **O login ainda é de demonstração.** O backend não tem `/auth`, então [`api/login-falso`](../../frontend/src/api/login-falso/index.ts) responde no lugar dele: qualquer e-mail e senha entram, e nada da conta vai para o servidor. `VITE_LOGIN_FALSO=0` manda o login à API, para quando o `/auth` existir.
- **Identificador anônimo.** O navegador guarda só um identificador sem nome, e-mail ou CPF, enviado no cabeçalho `X-Identificador-Anonimo` para ligar os recibos ao gasto do mês. A tela Configurações explica isso e permite apagar.
- **Fotos não ficam guardadas.** As fotos dos recibos são apagadas depois da leitura.

---

## 7. Visual: gatos vivos, 3D e animações

- **Cores e fontes.** Fundo mostarda, Fredoka nos títulos e Nunito no texto.
- **Cena 3D** ([`efeitos/cena3d.ts`](../../frontend/src/efeitos/cena3d.ts)). Na abertura, moedas e comida caem numa cesta, ao lado da Mia. A cena carrega depois que o app abre e reduz a resolução se o aparelho não acompanhar.
- **Gatos vivos** ([`efeitos/gatos.ts`](../../frontend/src/efeitos/gatos.ts)). Em WebGL 2, os gatos respiram, piscam e olham para o cursor.
- **Ponte** ([`efeitos/ponte.ts`](../../frontend/src/efeitos/ponte.ts)). Os efeitos foram escritos fora do React. Quando a tela muda, o React dispara o evento `economia:aba`, e a cena 3D sabe o que mostrar.
- **Menos movimento.** Com `prefers-reduced-motion`, as animações e a rolagem suave desligam.

---

## 8. Testes

Os testes ficam em [`src/testes/`](../../frontend/src/testes/) e rodam com `npm run teste`. Eles cobrem os cenários das specs: envio do recibo e revisão (spec 95), chat da Mia, receitas com citações, verificação, formatação de valores e o cliente da API. As respostas da API são exemplos fixos em `testes/exemplos/`, então os testes não dependem do backend.

O CI roda os testes, a verificação de tipos e o build a cada PR.

> Os testes precisam do Node 22.22 ou mais novo, por causa do `jsdom`.

---

## 9. Como rodar e demonstrar

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173, com a API em http://localhost:8000
npm run teste      # testes
npm run build      # gera dist/
```

**Roteiro de demonstração**, na produção ou local:

1. **Início:** apresente a turma de gatos.
2. **Mia:** anexe a foto de um recibo de mercado e pergunte "o que posso cozinhar com isso e arroz?". Mostre a leitura, os itens marcados para conferir e a receita com fonte.
3. **Mia:** pergunte "é verdade que ovo aumenta o colesterol?" e mostre o veredito com as fontes.
4. **Receitas:** faça uma pergunta direto ao Miau-ricio e mostre as fontes numeradas e os ingredientes que faltam.
5. **Recibo:** envie uma foto e mostre as etapas da leitura, a revisão e o gasto do mês.
6. **Configurações:** mostre que só um identificador anônimo fica no aparelho.

---

## 10. Regras de negócio que o front respeita

| Regra | Como o front cumpre |
| --- | --- |
| **RN01:** o LLM nunca calcula valores | O front não soma nem calcula. Só formata os centavos que a API manda |
| **RN10 e RN11:** respostas citam a fonte; sem informação, dizem que não encontraram | As citações `[1]`, `[2]` viram links para as fontes. Sem fonte, a tela mostra o aviso da API |
| **RN14:** a Mia confere antes de mostrar | Resposta sem fonte ou reprovada aparece com o aviso da conferência, não como resposta |
| **RN09:** revisão humana | Itens duvidosos do recibo aparecem marcados, e a pessoa confirma, corrige ou remove antes de o gasto ser somado |
| **RN30:** dados pessoais não vão ao monitoramento | O front identifica a pessoa só pelo identificador anônimo, sem nome, e-mail ou CPF. O mascaramento antes do Langfuse é feito no backend |

---

## 11. O que ainda falta

- **Login de verdade**, com e-mail, senha e JWT, quando o backend tiver o `/auth`.
- **Tela do Cifrão**: gasto do mês, histórico, renda e orçamento.
- **PDF e boletos** no Recibo, quando o backend ler esses formatos (#94).
- **Tipagem da cena 3D**: `efeitos/cena3d.ts` ainda usa `@ts-nocheck`.
