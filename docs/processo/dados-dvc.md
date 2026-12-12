# Dados versionados com DVC no DagsHub

Os arquivos grandes de dados ficam no DagsHub, versionados pelo [DVC](https://dvc.org/doc). No Git ficam só os ponteiros (`*.dvc`), com o hash de cada versão. Assim, cada commit diz exatamente qual versão dos dados ele usa.

## O que fica onde

| Dados | Onde | Ponteiro no Git |
| --- | --- | --- |
| `data/raw/` (receitas e orientação usadas na indexação do Miau-ricio) | DVC | `data/raw.dvc` |
| PDFs da base de conhecimento: `artigos-cientificos/`, `composicao-nutricional/`, `orientacao-alimentar/` e `seguranca-alimentar/` | DVC | `data/base-conhecimento/<pasta>.dvc` |
| Conjunto anonimizado do benchmark de OCR | DVC | `data/benchmark_ocr_anonimizado.dvc` |
| Receitas da web da esteira do retreino (`data/base-conhecimento/receitas-web/`) | DVC, gravadas pelo `worker-retreino` (decisão de 11/12/2026) | `data/base-conhecimento/receitas-web.dvc`, levado ao Git pelo PR do `promover-colecao` |
| `fontes.json`, `FONTES.md` e `evidencias-licencas/` da base de conhecimento | Git | — |
| `data/avaliacao/` (conjuntos de perguntas e casos, resultados e linha de base) | Git | — |

As receitas da web não passam por revisão humana: a esteira do retreino grava cada versão com `dvc add` no servidor, envia ao DagsHub quando a coleção passa na avaliação e vai para o canário, e abre o PR do ponteiro quando alguém promove a coleção à produção. Para ter na sua máquina a versão da produção, basta `git pull` e `dvc pull data/base-conhecimento/receitas-web.dvc`. O fluxo completo está no [guia do Airflow](airflow.md).

`data/avaliacao/` fica no Git porque os testes de unidade, o workflow Avaliação e a documentação leem os JSONs direto do repositório. As fotos originais de notas fiscais não vão para nenhum remoto (RN30).

O remoto `origin` é o repositório privado `pedrolucasdourado/challenge2-qualidade-de-vida` no DagsHub (`.dvc/config`). O plano gratuito aceita 2 colaboradores em repositório privado.

## Primeira vez

1. **Instale o DVC.** No Mac, sem permissão de administrador, use um ambiente virtual só seu:

   ```bash
   python3 -m venv ~/.venvs/dvc
   ~/.venvs/dvc/bin/pip install dvc
   mkdir -p ~/.local/bin && ln -sf ~/.venvs/dvc/bin/dvc ~/.local/bin/dvc
   ```

   Ponha `export PATH="$HOME/.local/bin:$PATH"` no fim do `~/.zshrc` e abra um terminal novo. Com permissão de administrador, `brew install dvc` também serve.

   O Python baixado do python.org vem sem os certificados raiz, e o `dvc push` falha com `CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain`. Não desligue a verificação: aponte o DVC para os certificados do pacote `certifi`, que vem com ele:

   ```bash
   export SSL_CERT_FILE="$(~/.venvs/dvc/bin/python -c 'import certifi; print(certifi.where())')"
   ```

   Ponha essa linha também no `~/.zshrc`, ou rode uma vez o `Install Certificates.command` da pasta do Python em Aplicativos.
2. **Peça acesso** ao dono do repositório no DagsHub (Settings > Collaborators).
3. **Gere um token** no DagsHub, em *User Settings > Tokens*.
4. **Grave as credenciais só na sua máquina.** Rode os comandos no terminal, na pasta do projeto, trocando `SEU_USUARIO` e `SEU_TOKEN`:

   ```bash
   dvc remote modify origin --local auth basic
   dvc remote modify origin --local user SEU_USUARIO
   dvc remote modify origin --local password SEU_TOKEN
   ```

   Os comandos gravam o arquivo `.dvc/config.local`, que está no `.gitignore` do DVC e nunca vai para o Git. Não cole os comandos dentro desse arquivo: o DVC não consegue ler o arquivo e todo comando falha com `config file error`.
5. **Confira a conexão:**

   ```bash
   dvc status -c
   ```

   `Cache and remote 'origin' are in sync` indica que a chave funcionou. Um erro `401` ou `403` indica usuário ou token errado, ou falta de acesso ao repositório.

## Uso no dia a dia

- **Baixar os dados da versão do commit atual:** `dvc pull`. Para uma pasta só: `dvc pull data/raw.dvc`.
- **Mudar os dados** (um PDF novo na base, por exemplo):

  ```bash
  dvc add data/base-conhecimento/orientacao-alimentar
  git add data/base-conhecimento/orientacao-alimentar.dvc
  git commit -m "build(dvc): adiciona <documento> à base de conhecimento"
  dvc push
  ```

  Faça o `dvc push` antes de abrir o PR: sem ele, o ponteiro no Git aponta para uma versão que ninguém consegue baixar.
- **Voltar os dados a uma versão anterior:** `git checkout <commit> -- <arquivo>.dvc` e `dvc checkout <arquivo>.dvc`.

Um documento novo na base de conhecimento continua precisando da entrada no `fontes.json` e da licença em `evidencias-licencas/` (critérios em `data/base-conhecimento/README.md`).

## Decisões

- 29/11/2026: DVC com remoto no DagsHub para o benchmark de OCR.
- 01/12/2026: os dados brutos e os PDFs da base de conhecimento também vão para o DVC; `data/avaliacao/` fica no Git (#138).

Detalhes e justificativas em [decisoes.md](../decisoes.md).
