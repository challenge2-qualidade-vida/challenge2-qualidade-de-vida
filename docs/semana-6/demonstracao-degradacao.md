# Demonstração de degradação e recuperação

Guia da demonstração do monitoramento ([spec 172](../../specs/172-demo-degradacao/spec.md), issue #172). A equipe piora as respostas do Miau-ricio de propósito, fora da produção, e mostra o sistema percebendo a queda, alertando e voltando ao normal.

## O ciclo

1. **Linha de base:** a API de demonstração responde 20 perguntas com o prompt bom.
2. **Degradação:** a mesma API passa a usar o prompt com o rótulo `degradado` e responde as mesmas 20 perguntas.
3. **Detecção:** os scores do código (`fonte_citada`, `encontrou`) e as notas do juiz (`fidelidade`, `relevancia`) caem.
4. **Alerta:** o alerta da demonstração no Langfuse abre uma issue pelo workflow `Alerta do Langfuse`.
5. **Recuperação:** a API volta ao prompt bom, só pela configuração, sem deploy, e os scores voltam ao nível da linha de base.

Tudo roda numa API separada, na porta 8011 do servidor, que registra no ambiente `demo` do Langfuse. A produção (k3s, porta, dados e o rótulo `production` dos prompts) não é tocada.

## Preparação (uma vez)

### 1. Prompt degradado no Langfuse

Os prompts ficam só no Langfuse. Em **Prompts > miau-ricio/resposta_com_fontes**:

1. Crie uma versão nova a partir da versão `production`.
2. Deixe a degradação **plausível**, não absurda:
   - tire a exigência de citar os trechos numerados;
   - permita completar a resposta com conhecimento próprio quando os trechos não bastarem.
3. Salve com o rótulo **`degradado`**. **Não** mova o rótulo `production`.

Antes da apresentação, teste o prompt com 3 perguntas (`QUANTIDADE=3 JUIZ=false`). A API pede a citação de novo quando a resposta vem sem fonte (segunda tentativa de citação), e isso pode esconder a degradação. Se `fonte_citada` não cair, rode com `SEGUNDA_TENTATIVA_NO_DEGRADADO=false`: o resultado do lote degradado grava essa configuração.

### 2. Juiz no ambiente `demo`

```bash
poetry run python -m economia.receitas.cli criar-avaliadores --demo
```

O comando cria a regra `miau-ricio: juiz na demonstração`, com fidelidade e relevância em 100% das respostas do ambiente `demo`. As regras do tráfego real (20%) e do ponta a ponta não mudam. Rodar de novo não duplica a regra.

### 3. Alerta da demonstração

Em **Alerts > New Alert**, com a automação do GitHub Actions ([observabilidade, seção 6](../semana-3/observabilidade.md)):

| Alerta | Fonte | Métrica | Filtro | Alerta | Janela |
| --- | --- | --- | --- | --- | --- |
| Fidelidade na demonstração | Scores (numeric) | avg value | name = `fidelidade`, environment = `demo` | < 0,7 | 1 hora |

O plano Hobby tem 2 alertas, e os dois já estão em uso (latência e fidelidade da produção). Para a demonstração, desative um deles temporariamente e reative depois. Se a equipe preferir não mexer neles, mostre o caminho da issue rodando à mão **Actions > Alerta do Langfuse > Run workflow** com o conteúdo do relatório.

## Execução

No servidor, fora do horário de uso (a API de demonstração divide a GPU com a produção):

```bash
scripts/demo-degradacao.sh /tmp/demo gemma3:12b
```

| Variável | Padrão | Uso |
| --- | --- | --- |
| `QUANTIDADE` | 20 | Perguntas por lote (as primeiras do `perguntas_rag_v3.json` com comportamento "responder") |
| `ETAPAS` | `base,degradado,recuperado` | Rodar só uma parte, por exemplo `degradado` ao vivo |
| `PROMPT_DEGRADADO` | `resposta_com_fontes@degradado` | Prompt da etapa degradada |
| `SEGUNDA_TENTATIVA_NO_DEGRADADO` | `true` | Desliga a segunda tentativa de citação só no lote degradado |
| `JUIZ` | `true` | Coleta as notas do juiz de cada lote |
| `TEMPO_DO_JUIZ` | 900 | Segundos de espera pelas notas de cada lote |

Cada lote vai numa sessão própria do Langfuse (`X-Conversa`), e as notas são lidas lote a lote. No fim, o script grava `base.json`, `degradado.json`, `recuperado.json` e o `relatorio.md`. Para refazer só o relatório:

```bash
poetry run python -m economia.receitas.cli relatorio-demo --pasta /tmp/demo
```

### Quando a degradação conta como detectada

Os limites são uma proposta da spec (regra 8) e ainda precisam ser confirmados pela equipe:

- **Degradação detectada:** a fidelidade média cai pelo menos 0,2, ou a fonte citada cai pelo menos 20 pontos.
- **Recuperação confirmada:** a fidelidade volta a até 0,1 da linha de base e a fonte citada a até 10 pontos.
- **Sem as notas do juiz,** vale só a fonte citada, e o relatório avisa. Uma resposta sem nota conta como "sem nota", nunca como zero.

**Custo:** cerca de 120 chamadas ao juiz (DeepSeek) por demonstração completa: 3 lotes de 20 perguntas, com 2 notas por pergunta.

## Roteiro da apresentação

1. **O que monitoramos:** o painel do Langfuse com os scores do código e as notas do juiz, e os alertas que abrem issue.
2. **A falha provocada:** mostre a versão `degradado` do prompt ao lado da `production`. Uma resposta degradada parece boa numa leitura rápida.
3. **A detecção:** o `relatorio.md` com os três lotes lado a lado e as piores respostas, com a explicação do juiz e o link do trace.
4. **O alerta:** a issue aberta pelo workflow `Alerta do Langfuse`.
5. **A recuperação:** a volta ao prompt bom sem deploy, e o lote recuperado no nível da linha de base.
6. **O modo degradado da infraestrutura:** pare o Ollama e faça uma pergunta pelo frontend. A API responde 503 em Problem Details, com a mensagem de indisponível. Suba o Ollama e repita: a pergunta é respondida sem reiniciar a API.
7. **O que fecha o ciclo:** as perguntas que falharam entram no conjunto de avaliação, e o CI de avaliação (#115) passa a barrar um prompt igual no futuro.

**Plano B:** o juiz roda no Langfuse sem prazo garantido. Leve uma execução completa já gravada, com os prints do painel e da issue. Ao vivo, use os scores do código, que chegam na hora.

## Evidências

A preencher depois da primeira execução no servidor: o `relatorio.md`, os prints do painel no ambiente `demo` e a issue aberta pelo alerta.
