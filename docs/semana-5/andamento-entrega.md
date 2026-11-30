# Andamento da entrega multimodal (semana 5)

> Registro de onde a implementação parou, para retomar sem perder contexto. Atualizado em 30/11/2026, por volta das 02h30. Plano aprovado: foto da nota + pergunta → resposta (#80, #93). Prazo: 30/11/2026, 08h00.

## Situação por etapa do plano

| # | Etapa | Situação |
|---|---|---|
| 0 | Preparação: dependências e configuração | ✅ `python-doctr`, `torchvision`, `rapidocr`, `onnxruntime`, `sqlalchemy` e `psycopg` no `pyproject.toml`; campos `limiar_confianca_leitura` (0,90), `limiar_confianca_pagina` (0,75), `prompt_estruturacao_itens` e `database_url` na configuração; Stack do AGENTS.md atualizada; `libgl1` e `libglib2.0-0` no Dockerfile |
| 1 | Domínio de `leitura_documentos` | ✅ `nota_fiscal.py`, `interpretacao.py` (parser NFC-e), `verificacao_de_leitura.py`, `classificacao.py` (categoria, alimento, nome genérico) e `resposta.py` (decisão da resposta). Testado à mão em 8 layouts reais; **faltam os testes de unidade** |
| 2 | Mascaramento | ✅ `mascarar_documento` em `compartilhado/mascaramento.py`; o script do benchmark usa a mesma função. **Faltam os testes de unidade** |
| 3 | Infraestrutura | ✅ `infraestrutura/ocr.py` (docTR com 4 rotações e RapidOCR na página desvirada) e `infraestrutura/estruturador_llm.py` (Ollama e prompt do Langfuse). **O prompt `recibaldo/estruturar_itens` ainda não existe no Langfuse** (precisa de confirmação para publicar) |
| 4 | Caso de uso, worker e API | ✅ `aplicacao/ler_nota_fiscal.py` (`LerNotaFiscal`, `aplicar_revisao`, serialização), o worker sem o placeholder, o `POST` com `X-Identificador-Anonimo` e o novo `POST /api/v1/documentos/{id}/revisao` |
| 5 | Gasto do mês no PostgreSQL | ✅ `migracoes/V1__gasto_do_mes.sql`, `infraestrutura/repositorio_gastos_postgres.py` (upsert com SQLAlchemy Core) e os serviços `flyway` e `worker` no `docker-compose.yml`. Visto de ponta a ponta: soma por mês e categoria, acumula entre notas e não soma duas vezes na revisão; sem data lida, usa o mês do envio (`mes_presumido`) |
| 6 | Spec e testes | ✅ 795 testes, 90% de cobertura, 15 cenários BDD da spec 93 (2 marcados `@pendente`). Falta só o contrato do prompt novo, que depende da etapa 7. Texto antigo: A suíte existente passa (701 testes) e o import-linter também (10 contratos). Faltam: cenários novos da spec 93 (categoria, alimento, receita, farmácia, gasto), os testes de unidade do domínio e do caso de uso, os passos BDD e o contrato do prompt novo |
| 7 | Prompt no Langfuse | ⬜ Criar `recibaldo/estruturar_itens` com o rótulo `production` (pedir confirmação antes) |
| 8 | Documento da entrega | ✅ [entrega-multimodal.md](entrega-multimodal.md) |
| 9 | Evidências e PR | 🟡 Evidências em [evidencias/](evidencias/) (itens não alimentícios trocados por marcador); faltam push e PR |

## Último ponto de trabalho

Os quatro casos de demo funcionam pela API:

1. **Mercado** + "O que posso cozinhar com isso e arroz?" → receita com fontes. O "CENDURA" fica para confirmar; depois da revisão, a nota fica concluída e o gasto é somado (R$ 36,06, mercado, 11/2026).
2. **Farmácia com chocolate** + "Quero uma receita com o que comprei" → "nota de farmácia, identifiquei CHOC PRESTIGIO 33G… confirma?"; depois do `POST /revisao` com `confirmar` → receita com chocolate.
3. **Farmácia sem alimento** → "não encontrei itens para receita", com o gasto em 02/2019 (data da nota).
4. **Foto tremida** → "envie outra foto".

Ajustes feitos nesta rodada:
- `ResponderDeReceitas.responder` devolve None quando o Miau-ricio não encontra (RN11).
- O caso de uso tenta outras combinações de ingredientes (`combinacoes_para_receita`): a lista inteira, a lista sem um de cada vez e os três primeiros. Sem resultado, responde que a base não tem receita com aqueles ingredientes.
- O gasto ganhou `mes_presumido`, para quando a data da nota não foi lida.

**Próximo passo:** com a confirmação da pessoa, criar o prompt `recibaldo/estruturar_itens` no Langfuse (etapa 7), dar push e abrir o PR.

## Ambiente da demo (local)

- **Redis:** container `economia-redis-demo`, porta 6379.
- **PostgreSQL:** container `economia-postgres-demo`, porta **55432** (as portas 5432, 5433 e 5434 estão ocupadas por outros projetos). A senha é o `POSTGRES_PASSWORD` do `.env`.
- **Migração:**
  ```bash
  docker run --rm --network host -v "$PWD/migracoes:/flyway/sql:ro" flyway/flyway:11 \
    -url=jdbc:postgresql://localhost:55432/economia -user=economia \
    -password="$SENHA" -locations=filesystem:/flyway/sql migrate
  ```
- **API:** configuração `api-documentos` do `.claude/launch.json`, porta **8010**. Ela lê a senha do `.env` e monta o `DATABASE_URL`.
- **Worker:**
  ```bash
  SENHA=$(grep '^POSTGRES_PASSWORD=' .env | tail -1 | cut -d= -f2-)
  DATABASE_URL=postgresql+psycopg://economia:$SENHA@localhost:55432/economia \
    poetry run rq worker --worker-class rq.worker.SimpleWorker --url redis://localhost:6379/0 documentos
  ```
  O `SimpleWorker` não faz fork, então os modelos do OCR ficam carregados entre as tarefas.
- **Não exportar o `.env` inteiro** (`set -a; . .env`): a variável `INGREDIENTES_BASICOS` quebra a leitura da configuração. A configuração já lê o `.env` sozinha.
- **Qdrant e Ollama:** os que já estão rodando na máquina (6333 e 11434).
- **Evidências:** em rascunho, na pasta de rascunho da sessão (`evidencias/1_*.json`). Vão para `docs/semana-5/evidencias/` só em texto e com fotos anonimizadas.

## Casos de demo planejados

1. **Mercado:** `data/benchmark_ocr_anonimizado/imagens/dab4d8cb1642.jpg` + "O que posso cozinhar com isso e arroz?" → receita.
2. **Farmácia com chocolate:** `7ce3c5dc6a56.jpg` + "Quero uma receita" → "nota de farmácia; identifiquei CHOC PRESTIGIO… confirma?". Depois, `POST /revisao` com `{"itens":[{"indice":4,"acao":"confirmar"}]}` → receita.
3. **Farmácia sem alimento:** `3272b03ea3dd.jpg` + "Quero uma receita" → "não encontrei itens para receita".
4. **Foto ilegível:** `2787795908de.jpg` → "envie outra foto".

## Decisões e pontos em aberto desta etapa

- O texto livre da pessoa não vai ao Miau-ricio junto com a lista, porque derruba a busca. Vão os nomes genéricos dos alimentos da nota mais os alimentos citados na pergunta.
- A lista de termos de alimento é pequena e determinística: é uma limitação a documentar.
- O `docker-compose.yml` não passa as chaves do Langfuse para a API nem para o worker (já era assim). Fica fora desta entrega.
