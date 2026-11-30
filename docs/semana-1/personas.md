# EconoMIA — Relatório técnico-estratégico

> **Escopo antigo.** Este documento é uma entrega da semana 1, de quando o EconoMIA era um assistente de compras de supermercado com preços dos mercados. Em 30/11/2026 o escopo mudou (#122): a Mia é o chatbot, o Miau-ricio cuida das receitas, o Recibaldo lê recibos e boletos e o Cifrão faz o diagnóstico financeiro. Ver o [modelo de domínio](../arquitetura/modelo-de-dominio.md) e o [escopo do MVP](../produto/escopo-do-mvp.md).

**Inteligência Artificial Aplicada ao Planejamento Doméstico, Gestão Orçamentária e Consumo Consciente**

**Instituto Eldorado · Universidade de Brasília**  
**Brasília – DF · 2026**

## Equipe

- Guilherme Barros Jacintho Ribeiro
- Isabel Azar de Holanda
- Mariah Gladys de Oliveira
- Paulo Vitor Gomes de Brito Matos
- Pedro Lucas Dourado Santos

---

## Resumo

A organização das compras domésticas envolve decisões relacionadas ao orçamento disponível, à comparação de preços, à seleção de produtos e ao aproveitamento dos alimentos. A dificuldade de reunir informações de diferentes estabelecimentos, identificar promoções efetivamente vantajosas e planejar o consumo pode comprometer a gestão financeira doméstica e contribuir para o desperdício.

Nesse contexto, o projeto EconoMIA propõe o desenvolvimento de um assistente inteligente de planejamento doméstico, inicialmente direcionado às compras de supermercado. A solução busca integrar recursos de Inteligência Artificial, Ciência de Dados e desenvolvimento de software para apoiar a organização de listas de compras, a comparação de preços, o planejamento orçamentário e o aproveitamento de alimentos.

Este relatório apresenta a caracterização do público-alvo e a construção de três personas com base em uma pesquisa estruturada com 42 respondentes, dos quais 18 residiam no Distrito Federal. A partir dos padrões identificados, foram elaborados mapas de empatia e jornadas do usuário.

**Palavras-chave:** Inteligência Artificial; Ciência de Dados; Planejamento Doméstico; Gestão Orçamentária; Consumo Consciente; Experiência do Usuário.

## 1. Introdução

A organização das compras domésticas envolve identificar produtos necessários, estabelecer prioridades, distribuir o orçamento disponível e escolher os estabelecimentos mais adequados. Essas atividades podem se tornar complexas diante da variação dos preços, da falta de tempo para pesquisar ofertas e da dificuldade de relacionar necessidades domésticas aos recursos financeiros disponíveis.

Informações relevantes encontram-se dispersas em encartes promocionais, notas fiscais, listas de compras e receitas. A ausência de integração dificulta identificar oportunidades reais de economia e planejar o consumo. Diante desse cenário, o EconoMIA propõe utilizar a Inteligência Artificial como ferramenta de apoio à tomada de decisão.

## 2. Objetivos

### 2.1 Objetivo geral

Identificar e caracterizar os principais perfis de usuários do EconoMIA, utilizando dados de pesquisa para compreender suas necessidades e orientar decisões relacionadas ao desenvolvimento da solução.

### 2.2 Objetivos específicos

- Analisar os resultados da pesquisa sobre hábitos e dificuldades relacionados às compras de supermercado.
- Identificar padrões comportamentais e necessidades recorrentes.
- Construir personas representativas dos principais perfis identificados.
- Elaborar mapas de empatia e jornadas do usuário.
- Relacionar as necessidades identificadas às funcionalidades propostas para o EconoMIA.

## 3. Metodologia

A construção das personas foi fundamentada em pesquisa estruturada sobre hábitos de compra, comparação de preços, planejamento financeiro e aproveitamento de alimentos. A pesquisa contou com 42 participantes, sendo 18 residentes do Distrito Federal. Para a análise regional, foram considerados os resultados referentes a esse grupo.

A análise buscou identificar padrões relacionados ao interesse em ferramentas de comparação de preços, preferência por canais digitais, experiência com aplicativos, falta de tempo para pesquisar preços, experiências com promoções, listas vinculadas ao orçamento e receitas com ingredientes disponíveis.

A partir dos padrões observados, foram construídos três perfis comportamentais: dois prioritários e um complementar. Mapas de empatia e jornadas são sínteses interpretativas das necessidades identificadas.

> **Nota metodológica:** as personas são representações sintéticas, não indivíduos reais. Características demográficas e comportamentais são hipóteses representativas, não afirmações comprovadas sobre todos os participantes.

## 4. Resultados da pesquisa

No recorte de 18 participantes residentes no Distrito Federal, foram identificados os seguintes resultados:

| Indicador analisado | Resultado |
|---|---:|
| Interesse em ferramenta de comparação de preços | 88,9% (16/18) |
| Preferência por aplicativos de celular | 83,3% (15/18) |
| Nunca utilizaram aplicativos específicos de comparação | 77,8% (14/18) |
| Relataram falta de tempo para comparar preços | 72,2% (13/18) |
| Já se frustraram com promoções | 61,1% (11/18) |
| Interesse em listas dentro do orçamento | 61,1% (11/18) |
| Interesse em receitas com ingredientes disponíveis | 55,6% (10/18) |

Os resultados indicam oportunidades para integrar comparação de preços, planejamento orçamentário e aproveitamento de alimentos. A preferência por aplicativos de celular reforça a importância de uma experiência acessível em dispositivos móveis.

## 5. Construção das personas

A análise permitiu identificar três perfis comportamentais com necessidades distintas e complementares.

### 5.1 Persona 1 — Lucas: o economizador sem tempo

**Classificação:** Persona prioritária.

#### Caracterização

Lucas representa um consumidor jovem, com orçamento restrito e rotina que exige praticidade. Sua principal preocupação é fazer o dinheiro disponível atender às necessidades do mês. A falta de tempo e mobilidade dificulta pesquisar presencialmente em diferentes estabelecimentos.

#### Objetivos

- Fazer o orçamento render.
- Identificar estabelecimentos com preços vantajosos.
- Evitar deslocamentos desnecessários.
- Organizar listas dentro de um limite financeiro.
- Aproveitar alimentos já disponíveis.

#### Principais dificuldades

- Orçamento limitado.
- Falta de tempo para pesquisar preços.
- Dificuldade de identificar promoções vantajosas.
- Mobilidade reduzida.
- Necessidade de adaptar compras ao dinheiro disponível.

#### Mapa de empatia

| Dimensão | Análise |
|---|---|
| Pensa e sente | Preocupação com o orçamento e receio de faltar dinheiro. |
| Vê | Diferenças de preços, propagandas e ofertas difíceis de comparar. |
| Ouve | Comentários sobre aumento do custo de vida e necessidade de economizar. |
| Fala e faz | Pesquisa preços quando possível e prioriza produtos essenciais. |
| Dores | Falta de tempo, orçamento restrito e dificuldade de encontrar ofertas próximas. |
| Ganhos | Economia, praticidade e organização financeira. |

#### Jornada do usuário

| Etapa | Comportamento | Dificuldade | Oportunidade para o EconoMIA |
|---|---|---|---|
| Necessidade | Percebe que precisa comprar. | Não sabe se o dinheiro será suficiente. | Informar orçamento disponível. |
| Planejamento | Organiza produtos prioritários. | Pode esquecer itens ou ultrapassar o limite. | Lista vinculada ao orçamento. |
| Pesquisa | Procura preços. | Falta de tempo e mobilidade. | Comparar preços disponíveis. |
| Decisão | Escolhe onde comprar. | Oferta distante pode não compensar. | Considerar preço e localização, quando houver dados. |
| Compra | Realiza a compra. | Pode reorganizar a lista. | Acompanhar itens e gastos estimados. |
| Pós-compra | Utiliza os alimentos. | Pode faltar dinheiro para ingredientes adicionais. | Sugerir receitas com alimentos disponíveis. |

#### Contribuição do EconoMIA

A solução deverá priorizar comparação de preços, planejamento dentro do orçamento e praticidade. Receitas com ingredientes disponíveis podem ajudar a reduzir gastos adicionais.

### 5.2 Persona 2 — Mariana: a responsável pelo abastecimento

**Classificação:** Persona prioritária.

#### Caracterização

Mariana representa uma pessoa que participa ativamente da organização e do abastecimento de um domicílio compartilhado. Sua rotina envolve conciliar necessidades de diferentes moradores, controlar gastos e evitar a falta de produtos essenciais. Também procura reduzir o desperdício.

#### Objetivos

- Organizar as compras da casa.
- Controlar gastos domésticos.
- Evitar a falta de produtos essenciais.
- Reduzir desperdício de alimentos.
- Facilitar a participação dos moradores.

#### Principais dificuldades

- Sobrecarga de planejamento.
- Necessidades diferentes entre moradores.
- Dificuldade de acompanhar produtos disponíveis.
- Desperdício de alimentos.
- Dificuldade de relacionar compras, orçamento e consumo.

#### Mapa de empatia

| Dimensão | Análise |
|---|---|
| Pensa e sente | Preocupação em manter a casa abastecida e controlar gastos. |
| Vê | Produtos acabando, alimentos esquecidos e aumento dos preços. |
| Ouve | Pedidos dos moradores e comentários sobre o que falta. |
| Fala e faz | Organiza listas, pesquisa preços e equilibra estabelecimentos. |
| Dores | Sobrecarga, desperdício e dificuldade de controle. |
| Ganhos | Organização compartilhada, economia e aproveitamento dos alimentos. |

#### Jornada do usuário

| Etapa | Comportamento | Dificuldade | Oportunidade para o EconoMIA |
|---|---|---|---|
| Necessidades | Verifica o que falta em casa. | Informações dispersas e risco de esquecer produtos. | Lista compartilhada. |
| Planejamento | Define prioridades e orçamento. | Equilibrar necessidades e recursos. | Lista integrada ao orçamento. |
| Pesquisa | Compara preços. | Tempo gasto na pesquisa. | Centralizar preços disponíveis. |
| Compra | Realiza compras da casa. | Dificuldade de acompanhar custo total. | Acompanhar lista e gastos. |
| Registro | Organiza produtos e gastos. | Trabalho manual. | Leitura de notas fiscais com conferência. |
| Consumo | Organiza refeições. | Produtos esquecidos e desperdício. | Sugestões de receitas e aproveitamento. |

#### Contribuição do EconoMIA

O EconoMIA poderá atuar como ferramenta de organização doméstica, integrando listas, orçamento, registro de compras e aproveitamento de alimentos.

### 5.3 Persona 3 — Alex: o consumidor criterioso

**Classificação:** Persona complementar.

#### Caracterização

Alex representa um consumidor analítico, que considera qualidade, marca, embalagem e procedência das informações. Seu processo de decisão não se limita ao preço final: procura compreender se a oferta apresenta vantagem e se as informações são confiáveis.

#### Objetivos

- Comparar produtos equivalentes.
- Identificar promoções vantajosas.
- Verificar origem e atualização dos preços.
- Considerar marcas e preferências.
- Tomar decisões com autonomia.

#### Principais dificuldades

- Promoções com condições pouco claras.
- Diferenças entre embalagens.
- Falta de informação sobre origem dos preços.
- Dificuldade de comparar custo por unidade.
- Desconfiança de recomendações baseadas somente no menor preço.

#### Mapa de empatia

| Dimensão | Análise |
|---|---|
| Pensa e sente | Quer segurança de que está fazendo uma boa escolha. |
| Vê | Promoções, embalagens e informações nem sempre comparáveis. |
| Ouve | Notícias sobre produtos e práticas comerciais. |
| Fala e faz | Compara embalagens, lê rótulos e verifica informações. |
| Dores | Falta de transparência e dificuldade de confiar nos preços. |
| Ganhos | Informações rastreáveis, comparações justas e autonomia. |

#### Jornada do usuário

| Etapa | Comportamento | Dificuldade | Oportunidade para o EconoMIA |
|---|---|---|---|
| Necessidade | Define produtos desejados. | Muitas marcas e embalagens. | Pesquisa por produto e marca. |
| Pesquisa | Compara preços e características. | Preços finais dificultam comparação. | Preço por unidade de medida. |
| Verificação | Analisa confiabilidade. | Não conhece origem ou atualização. | Exibir fonte e data. |
| Avaliação | Considera preço e preferências. | Recomendação baseada apenas no menor preço. | Apresentar critérios de comparação. |
| Decisão | Escolhe alternativa adequada. | Informações incompletas. | Informações transparentes. |
| Pós-compra | Compara valores anteriores. | Falta de histórico. | Consultar histórico se houver dados suficientes. |

#### Contribuição do EconoMIA

A solução deverá priorizar transparência, rastreabilidade e comparação justa. A apresentação da fonte e da data dos preços contribui para a confiança e a autonomia.

## 6. Análise comparativa e priorização

| Persona | Prioridade | Necessidade central | Funcionalidades relacionadas |
|---|---|---|---|
| Lucas | Alta | Economizar dinheiro e tempo. | Comparação de preços, orçamento, listas e receitas. |
| Mariana | Alta | Organizar compras e reduzir desperdício. | Lista compartilhada, orçamento, leitura de notas e receitas. |
| Alex | Complementar | Confiar nas informações e avaliar custo-benefício. | Filtros, comparação por unidade, origem e atualização. |

A priorização considera a aderência das necessidades identificadas à proposta central do EconoMIA. Lucas e Mariana concentram necessidades diretamente relacionadas à economia doméstica, à organização das compras e ao aproveitamento de alimentos. Alex amplia a compreensão do público ao destacar a importância da qualidade e da transparência das informações.

## 7. Implicações para o desenvolvimento do produto

### 7.1 Planejamento orçamentário

Informar um limite financeiro e organizar uma lista de compras de acordo com esse valor atende especialmente às necessidades de Lucas e Mariana.

### 7.2 Comparação de preços

A comparação entre estabelecimentos e produtos equivalentes constitui funcionalidade central, alinhada ao interesse demonstrado pelos participantes.

### 7.3 Transparência das informações

Apresentar origem e data de atualização dos preços contribui para a confiança e atende às necessidades de Alex.

### 7.4 Aproveitamento de alimentos

Recomendar receitas a partir dos ingredientes disponíveis poderá apoiar a redução do desperdício.

### 7.5 Experiência mobile

A preferência por aplicativos de celular reforça a importância de uma experiência simples e adequada a dispositivos móveis.

## 8. Limitações

- A pesquisa contou com 42 participantes, dos quais 18 residiam no Distrito Federal.
- O recorte regional não representa necessariamente toda a população do Distrito Federal.
- As personas são sínteses interpretativas e não correspondem a indivíduos reais.
- Características demográficas não devem ser interpretadas como regras universais.
- Mapas de empatia e jornadas são hipóteses fundamentadas na pesquisa e deverão ser refinados por testes com usuários.
- As oportunidades funcionais descritas não representam necessariamente funcionalidades já implementadas.

## 9. Considerações finais

A construção das personas permitiu organizar as necessidades identificadas na pesquisa em três perfis comportamentais complementares. O economizador sem tempo evidencia a importância da praticidade e da economia. A responsável pelo abastecimento destaca a necessidade de organização doméstica e redução do desperdício. O consumidor criterioso demonstra a relevância da transparência e da confiabilidade das informações.

Em conjunto, esses perfis reforçam a proposta do EconoMIA de integrar planejamento financeiro, comparação de preços e aproveitamento de alimentos em uma única experiência. A Inteligência Artificial deverá funcionar como instrumento de apoio à tomada de decisão, oferecendo informações organizadas e recomendações explicáveis, sem substituir a autonomia do consumidor.

## Referências

- ECONOMIA. *Pesquisa sobre compras de mercado*. Formulário de pesquisa aplicado aos participantes do projeto EconoMIA. 2026.
- ECONOMIA. *Documentação de definição do problema, proposta de solução e funcionalidades do projeto*. 2026.

> **Observação:** completar os dados bibliográficos das fontes conforme os documentos e materiais efetivamente utilizados na pesquisa e no desenvolvimento do projeto.
