# Spec: DAG do Airflow para extração de receitas, retreino e canário

| Campo | Valor |
| --- | --- |
| Issue | #179 |
| Status | Rascunho |
| Contexto delimitado | Receitas e nutrição |
| Agente | Miau-ricio |

## Problema

Quando o Miau-ricio não encontra uma receita para os alimentos que a pessoa informou, ele responde que não encontrou (RN11). A resposta está certa, mas a base continua sem aquela receita, e a mesma falta se repete nas próximas perguntas. Hoje ninguém fica sabendo dessas lacunas, e ampliar a base é um trabalho manual: achar a fonte, conferir a licença, indexar, avaliar e trocar a coleção da produção.

A captura no Langfuse (#178) encontra as lacunas e a deriva da qualidade. Falta o que acontece depois: um pipeline que busca receitas para as lacunas, passa pela revisão de uma pessoa, indexa, avalia e só promove a base nova se ela for pelo menos tão boa quanto a atual. Esse é o retreino do "modelo" do projeto, que aqui é o pacote prompt + LLM + índice + limiares: nenhum peso de modelo é treinado.

## Comportamento esperado

A DAG `extracao_de_receitas` roda no Airflow, no k3s do servidor. Ela é disparada pela captura da #178, com um **pedido de extração** no `conf` da execução, ou à mão, pela interface do Airflow.

A DAG só orquestra. Cada etapa chama um comando da CLI do projeto (`python -m economia.receitas.cli ...`) na imagem da aplicação, para que a lógica fique no monolito, testada pelo pytest. As etapas:

1. **`ler_pedido`:** valida o pedido. Pedido inválido encerra a execução com erro, sem chamar as outras etapas.
2. **`buscar_na_web`:** para cada lacuna, busca páginas de receitas com os alimentos dela e guarda até 3 candidatos por lacuna (URL, título, domínio e licença declarada na página, quando houver).
3. **`extrair_receitas`:** baixa cada candidato e extrai a receita (nome, ingredientes, modo de preparo e URL de origem). Página que não tem receita reconhecível é descartada, com o motivo no relatório da etapa.
4. **`abrir_revisao`:** abre um PR para a `develop` com as receitas extraídas em `data/base-conhecimento/receitas-web/` e uma entrada para cada uma no `fontes.json`, com a licença como **a conferir**. Uma pessoa confere a licença e a receita e faz o merge, ou fecha o PR. A execução termina aqui.
5. **Depois do merge:** o merge do PR dispara uma segunda execução da DAG, com o modo `indexar`, que segue pelas etapas abaixo.
6. **`reindexar`:** indexa a base inteira numa **coleção nova** do Qdrant, `base_conhecimento_e5_<hash>`, em que o hash vem dos arquivos da base. A coleção da produção não muda.
7. **`avaliar`:** roda a avaliação das receitas com o conjunto e a linha de base de `data/avaliacao/aprovacao/` contra a coleção nova.
8. **`promover_ou_barrar`:** se a avaliação passa nos limites da aprovação, a coleção nova vai para o alias **`canario`**. Se reprova, a coleção nova não é promovida e uma issue é aberta no GitHub com o relatório da avaliação.

**Canário:** a API responde cerca de 10% das conversas com a coleção do alias `canario`, escolhidas pelo hash do identificador anônimo, e marca o registro no Langfuse com `variante=canario`. A mesma pessoa cai sempre na mesma variante. A captura da #178 compara as duas variantes. Se o canário tiver taxa de `encontrou` ou média do juiz abaixo da produção, além do limite, o alias `canario` volta para a coleção da produção e uma issue é aberta. Se o canário ficar igual ou melhor depois de um mínimo de perguntas, a promoção para a produção é um passo manual (o comando `promover-colecao`), que troca o alias da produção.

## Termos do domínio

`Receita`, `Fonte`, `Trecho` e `Alimento`, do [modelo de domínio](../../docs/arquitetura/modelo-de-dominio.md).

Termos novos, propostos para o modelo de domínio (#178 e esta spec):

- **Lacuna** (`Lacuna`): grupo de alimentos que aparece em perguntas que o Miau-ricio não conseguiu responder por falta de base.
- **Pedido de extração** (`PedidoDeExtracao`): as lacunas, as taxas da janela e o motivo que levaram a captura a disparar a DAG.
- **Coleção candidata**: coleção do Qdrant indexada pela DAG, ainda não promovida.

## Regras de negócio

- **RN10:** só entra na base uma fonte registrada no `fontes.json`, com a licença conferida por uma pessoa. A busca na web nunca indexa direto: o merge do PR de revisão é obrigatório.
- **RN11:** enquanto a base não tem a receita, o Miau-ricio continua dizendo que não encontrou.
- **RN30:** o pedido de extração leva só os alimentos e o texto das perguntas, já mascarados, sem identificador da pessoa nem da conversa. Nada do pedido vai para o buscador além dos nomes dos alimentos.
- **RN01:** a escolha da coleção, os limites da aprovação e a comparação entre canário e produção são funções determinísticas com testes, nunca o LLM.
- A coleção da produção só muda por um passo manual (`promover-colecao`). A DAG nunca troca o alias da produção.
- Uma execução repetida com o mesmo pedido não abre um segundo PR: se já existe um PR aberto para as mesmas lacunas, a etapa `abrir_revisao` não faz nada.

## Entradas e saídas

**Entrada (`conf` da execução):**

```json
{
  "modo": "extrair",
  "motivo": ["lacunas", "deriva_encontrou"],
  "janela": {"inicio": "2026-12-03T00:00:00Z", "fim": "2026-12-10T00:00:00Z"},
  "lacunas": [
    {"alimentos": ["abobrinha", "grao-de-bico"], "perguntas": 4,
     "exemplos": ["O que faço com abobrinha e grão-de-bico?"]}
  ],
  "taxas": {"encontrou": 0.71, "encontrou_anterior": 0.83}
}
```

Com `"modo": "indexar"` (depois do merge), as lacunas são opcionais e a execução começa em `reindexar`.

**Saídas:**

- Modo `extrair`: um PR de revisão aberto, ou nada se não houver candidatos (com o motivo no log da execução).
- Modo `indexar`: a coleção nova no Qdrant e, conforme a avaliação, o alias `canario` apontando para ela ou uma issue com o relatório.

## Fora do escopo

- A captura no Langfuse, a deriva e o retorno 👍/👎 (#178).
- A demonstração do prompt degradado e do modo degradado (#172).
- O treino ou ajuste fino de pesos de qualquer modelo.
- A promoção automática para a produção: ela é sempre manual.
- Busca de preços (RN04).

## Critérios de aceitação

Cenários em [cenarios.feature](cenarios.feature).

## Dependências

- #178: a captura que dispara a DAG.
- Decisões de 10/12/2026 em [decisoes.md](../../docs/decisoes.md): Airflow 3 no k3s e busca na web (o provedor da busca ainda está a definir).
- Itens C1–C3 da [maturidade de LLMOps](../../docs/semana-3/maturidade-llmops.md) (coleção versionada com alias), feitos nesta issue.
- Espaço em disco no servidor (item F8): o Airflow precisa de cerca de 2 GB para a imagem.
- Um token do GitHub para o Airflow abrir PRs e issues, guardado como Secret do k3s.

## Riscos e limitações

- **Licença:** a maioria dos sites de receitas não tem licença aberta. É provável que muitos PRs de revisão sejam fechados sem merge. Isso é o esperado: a revisão humana é a proteção da RN10.
- **Extração:** as páginas de receitas variam muito. O caminho principal são os dados estruturados `schema.org/Recipe` (JSON-LD), que muitos sites publicam. Uma página sem eles é descartada, e o LLM não é usado para extrair.
- **Recursos do servidor:** o Airflow (scheduler, api-server e dag-processor) disputa memória com o Ollama. A reindexação e a avaliação usam o Ollama e o e5 e levam alguns minutos.
- **Canário com pouco tráfego:** com poucas perguntas por dia, a comparação entre canário e produção demora a ter perguntas suficientes. O mínimo de perguntas evita uma decisão com amostra pequena.
- **Prazo:** a apresentação é em 15/12 (#176). Se faltar tempo, a ordem de corte é: o canário primeiro, depois a busca na web (que pode virar uma lista fixa de URLs para a demo).
