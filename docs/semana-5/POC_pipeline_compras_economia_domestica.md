# POC: Pipeline de Compras e Economia Doméstica

> **Escopo antigo.** Este documento é uma entrega da semana 5, de quando o EconoMIA era um assistente de compras de supermercado com preços dos mercados. Em 30/11/2026 o escopo mudou (#122): a Mia é o chatbot, o Miau-ricio cuida das receitas, o Recibaldo lê recibos e boletos e o Cifrão faz o diagnóstico financeiro. Ver o [modelo de domínio](../arquitetura/modelo-de-dominio.md) e o [escopo do MVP](../produto/escopo-do-mvp.md).

**Projeto:** EconoMIA
**Frente:** Backend e Engenharia de Dados
**Entrega:** Semana 5, 30/11/2026

## 1. Contexto

O EconoMIA tem como objetivo auxiliar o usuário a tomar decisões de compra mais econômicas e conscientes, considerando preços, produtos adquiridos, composição dos alimentos e possibilidades de aproveitamento dos itens disponíveis.

Uma parte importante desse processo é transformar documentos de compras, como notas fiscais, encartes e outros arquivos, em informações estruturadas que possam ser utilizadas pelos agentes do sistema.

A prova de conceito propõe uma pipeline capaz de receber documentos e perguntas em linguagem natural, identificar informações relevantes, validar os dados extraídos e encaminhá-los aos componentes responsáveis por análises de preços e alimentação.

## 2. Objetivo da POC

Demonstrar a viabilidade técnica de uma pipeline de processamento de documentos de compras, integrando entrada multimodal, extração de informações, validação e encaminhamento dos dados aos agentes do EconoMIA.

A POC busca demonstrar:

- Recebimento de uma pergunta textual acompanhada de um documento.
- Entrada de documentos em PDF ou imagem.
- Extração e estruturação de informações de compras.
- Validação dos dados identificados.
- Tratamento de informações ambíguas ou com baixa confiança.
- Encaminhamento dos itens aos agentes de acordo com suas responsabilidades.

## 3. Escopo funcional

### 3.1 Entrada de dados

O usuário poderá enviar uma pergunta textual acompanhada de um documento de compra.

**Formatos previstos:**

- PDF.
- JPG/JPEG.
- PNG.

A API recebe o arquivo, valida seu formato, tamanho, conteúdo e integridade, registra o processamento e encaminha a tarefa para execução assíncrona.

### 3.2 Interpretação e estruturação dos itens: Recibaldo

O Recibaldo é responsável por interpretar o conteúdo extraído dos documentos e estruturar os itens de compra identificados, utilizando o contrato normalizado como entrada.

**Informações esperadas:**

- Descrição do produto.
- Quantidade.
- Unidade de medida.
- Valor total.
- Confiança associada à extração ou à estruturação dos itens, quando fornecida pelo mecanismo utilizado.

O processamento deve preservar todos os itens identificados, sem descartar automaticamente produtos que não sejam alimentos. A extração não decide se um item é alimento: essa decisão pertence às etapas de validação, interpretação e roteamento (ver seção 8).

### 3.3 Validação e revisão

Os dados extraídos passam por uma etapa de validação.

Itens com baixa confiança, descrição ambígua, informações inconsistentes ou sem evidências suficientes de validação devem ser sinalizados para revisão.

A validação evita que informações incertas sejam tratadas como dados confirmados e utilizadas indevidamente nas etapas seguintes.

Os limites para revisão devem ser configuráveis e definidos após avaliação com documentos reais. A ausência de uma pontuação de confiança não deve ser interpretada como certeza.

### 3.4 Encaminhamento aos agentes

Após a validação, os itens são encaminhados conforme a finalidade de cada agente. O roteamento é feito item a item, e não pelo documento inteiro, porque uma mesma nota fiscal pode conter alimentos e produtos não alimentícios.

**Cifrão: análise de preços**

- Recebe todos os itens identificados e validados, inclusive produtos não alimentícios.
- Atua na análise de preços e oportunidades de economia.

**Miau-ricio: receitas e alimentação**

- Recebe somente alimentos confirmados.
- Utiliza os ingredientes disponíveis para apoiar sugestões de receitas e aproveitamento alimentar.

Essa separação respeita as responsabilidades dos agentes e evita que produtos não alimentícios sejam tratados como ingredientes.

## 4. Fluxo proposto

1. Usuário envia pergunta e documento.
2. API recebe e valida o arquivo.
3. Documento é encaminhado para processamento assíncrono.
4. A camada de extração lê o documento (PDF digital, PDF escaneado ou imagem).
5. O conteúdo extraído é representado no contrato normalizado comum.
6. Recibaldo estrutura os itens de compra a partir do conteúdo normalizado.
7. A etapa de validação identifica inconsistências e itens que precisam de revisão.
8. Cada item é classificado individualmente.
9. Itens confirmados são encaminhados ao Cifrão.
10. Somente alimentos confirmados são encaminhados ao Miau-ricio.
11. Os agentes utilizam os dados para produzir informações úteis ao usuário.

## 5. Estratégia técnica

A POC considera uma abordagem progressiva de processamento:

**Primeira etapa: processamento determinístico**

- Validação de arquivos.
- Identificação de formatos.
- Extração de texto quando disponível.
- Estruturação dos dados.
- Validação de campos e consistência.
- Aplicação de regras de negócio.

**Segunda etapa: processamento de imagens e documentos complexos**

- OCR para documentos digitalizados.
- Tratamento de imagens.
- Normalização de descrições e unidades.
- Identificação de informações que não puderam ser extraídas diretamente.

**Terceira etapa: uso de modelos de linguagem**

- Apoio à interpretação de descrições ambíguas.
- Classificação assistida de produtos.
- Apoio à normalização de informações.

O uso de LLM não deve substituir validações determinísticas nem realizar cálculos financeiros. Valores monetários devem permanecer representados em centavos inteiros, com cálculos executados pelo código.

## 6. Arquitetura e tecnologias relacionadas

A proposta utiliza os componentes já adotados no projeto:

| Componente | Responsabilidade |
|---|---|
| FastAPI | Recebimento e disponibilização dos endpoints |
| Redis | Armazenamento temporário dos estados de processamento |
| RQ | Execução assíncrona das tarefas |
| Worker | Processamento dos documentos |
| Camada de extração | Leitura de PDF (PyMuPDF, com OCR quando necessário) e de imagens (OCR) |
| Contrato normalizado (Pydantic) | Interface comum entre a extração e os agentes |
| Recibaldo | Estruturação dos itens de compra |
| Cifrão | Análise de preços |
| Miau-ricio | Utilização dos alimentos confirmados |
| PostgreSQL | Persistência relacional conforme as necessidades do domínio |

## 7. Estado atual e evidências

**Implementado**

- Endpoint de entrada de documentos multimodais.
- Recebimento de pergunta textual e arquivo.
- Validação de extensão, MIME, tamanho real, conteúdo e integridade.
- Suporte de entrada a JPG, JPEG, PNG e PDF.
- Encaminhamento assíncrono com Redis e RQ.
- Registro e consulta de estados de processamento.
- Worker com despacho por tipo de documento.
- Limpeza de arquivos temporários.
- Testes automatizados para API, aplicação, infraestrutura e worker.

A implementação está registrada na PR #103, vinculada à issue #92.

**Validado localmente**

- 559 testes aprovados na execução completa.
- Ruff aprovado.
- Verificação do lockfile aprovada.
- Verificação de diferenças do Git aprovada.

**Ainda não implementado nesta etapa**

- OCR efetivo de documentos digitalizados.
- Extração real de itens a partir de PDFs e imagens no worker.
- Contrato normalizado compartilhado entre extratores e agentes.
- Classificação e roteamento de itens.
- Idempotência por hash do arquivo e versão do pipeline.
- Fluxo completo de revisão manual.
- Integração operacional ponta a ponta entre Recibaldo, Cifrão e Miau-ricio.

Esses pontos devem ser tratados como evolução da solução, e não como funcionalidades já comprovadas pela implementação atual.

## 8. Decisões arquiteturais, escopo e evolução

Esta seção registra decisões técnicas tomadas após a revisão da arquitetura. Ela distingue o que já está implementado, o que está planejado para o MVP e o que fica como evolução futura. Nenhum item marcado como MVP ou evolução deve ser tratado como funcionalidade já comprovada.

| Tema | Já existe (PR #103) | MVP | Evolução futura |
|---|---|---|---|
| PDF digital e escaneado | Despacho por tipo de documento no worker; processadores ainda são placeholders | Decidir por página, combinando quantidade de texto e proporção da área ocupada por imagem; páginas com pouco texto e imagem predominante seguem para OCR | Páginas híbridas, tabelas e documentos complexos |
| Roteamento por item | Responsabilidades dos agentes definidas (Cifrão e Miau-ricio) | Classificar cada item; Cifrão recebe todos os itens validados e Miau-ricio somente alimentos confirmados; regras determinísticas antes de LLM | Classificação mais precisa, confiança e revisão humana |
| Contrato normalizado | API multimodal recebe e encaminha documentos | Modelos Pydantic compartilhados (trechos, página, origem, confiança, metadados e lista opcional de itens de compra) | Tabelas e estruturas complexas sem quebrar consumidores |
| Armazenamento e fila | Arquivo temporário em disco; Redis e RQ recebem apenas referências e identificadores | Manter; adicionar limite de páginas e proteção contra PDF malformado | Armazenamento persistente (S3 ou equivalente) |
| Idempotência e estado | documento_id, estados no Redis, POST e GET em /api/v1/documentos | Chave hash_arquivo + versao_pipeline; confirmar que o GET cobre resultado final, falha, timeout e retry | Política de cache, expiração, retentativas e rastreabilidade |
| OCR e visão computacional | Não implementado | OCR para imagens e PDFs escaneados, avaliado em comprovantes reais com limite de qualidade definido | Comparar com modelo de visão como alternativa ou fallback (qualidade, custo, execução local) |

### 8.1 Decisões registradas

**Detecção de PDF escaneado.** A avaliação ocorre por página, e não apenas pela quantidade de caracteres. Combina quantidade de texto extraído, proporção da área ocupada por imagens e presença de conteúdo textual e visual na mesma página. Uma página com pouco texto e uma imagem ocupando quase toda a área é candidata a OCR. Esse critério é uma heurística, não uma garantia de identificação: uma página pode conter imagem de fundo, tabela digital ou conteúdo híbrido. Os limiares devem ser testados com documentos reais.

**Separação entre extração, interpretação e roteamento.** A extração produz trechos e metadados; o Recibaldo estrutura os itens; a etapa de validação verifica consistência e evidências; e o roteador distribui os itens confirmados aos agentes. Essa separação evita acoplar a leitura do documento às regras específicas de cada agente.

**Idempotência.** A identificação do documento deve considerar o hash do arquivo e a versão do pipeline. O `documento_id` identifica a execução, enquanto a combinação de hash e versão permite reconhecer reprocessamentos e evitar reaproveitamento indevido de resultados gerados por versões anteriores.

**Consulta do processamento.** O endpoint `GET /api/v1/documentos/{documento_id}` deve permitir consultar o estado e o resultado do processamento, incluindo situações de sucesso, falha e processamento ainda em andamento.

**OCR e visão computacional.** A primeira implementação deve priorizar OCR tradicional, com avaliação de qualidade em documentos reais. Modelos de visão podem ser considerados como alternativa ou fallback, conforme os resultados de qualidade, custo e viabilidade de execução local.

**Observabilidade.** O processamento deve registrar o estado e os resultados de cada etapa, permitindo identificar falhas na extração, interpretação, validação e roteamento.

### 8.2 Contrato normalizado

O contrato normalizado funciona como uma interface comum entre a camada de extração e os componentes responsáveis pela interpretação dos documentos.

A proposta conceitual utiliza modelos Pydantic para representar trechos extraídos, itens de compra e metadados:

```python
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class Confianca(BaseModel):
    valor: float = Field(ge=0, le=1)
    mecanismo: Literal["ocr", "visao", "llm", "regra_deterministica"]


class TrechoExtraido(BaseModel):
    texto: str
    pagina: int
    origem: Literal["texto_nativo", "ocr", "visao"]
    confianca: Confianca | None = None


class ItemCompra(BaseModel):
    descricao: str
    quantidade: Decimal | None = None
    unidade_medida: str | None = None
    valor_total_centavos: int | None = None
    confianca: Confianca | None = None


class DocumentoNormalizado(BaseModel):
    documento_id: str
    formato_original: Literal["pdf", "imagem"]
    trechos: list[TrechoExtraido]
    itens_compra: list[ItemCompra] = Field(default_factory=list)
    metadados: dict = Field(default_factory=dict)
```

**Pontos do contrato**

- `formato_original` indica o formato do arquivo recebido e serve para rastreabilidade e auditoria. Não classifica o conteúdo, e os agentes não devem depender dele para decidir o que fazer com os itens.
- `unidade_medida` cobre a informação que a seção 3.2 promete extrair.
- `quantidade` como `Decimal` evita imprecisões em valores decimais. O Pydantic v2 serializa `Decimal` como texto no JSON, e os consumidores do GET devem estar preparados para esse comportamento. Se o grupo preferir simplicidade, `float` é aceitável para quantidade, desde que o dinheiro permaneça em centavos inteiros.
- `origem` e `mecanismo` têm papéis distintos: origem diz de onde veio o conteúdo do trecho, e mecanismo diz quem calculou a nota de confiança. Os vocabulários coincidem onde fazem sentido (OCR e visão). Texto nativo de PDF não tem pontuação confiável e fica com confiança ausente. O mecanismo `regra_deterministica` somente deve ser registrado quando houver uma pontuação efetivamente calculada por uma regra documentada. A execução de validações determinísticas, por si só, não exige a geração de uma pontuação de confiança. Seus resultados devem ser registrados separadamente como evidências de validação.
- A confiança não é obrigatória. O mecanismo de extração ou interpretação pode não fornecer uma pontuação confiável; nesse caso, o campo deve permanecer ausente.

**Quem preenche o contrato.** Os extratores (PDF e imagem) entregam `formato_original` e `trechos`. O Recibaldo interpreta os trechos e preenche `itens_compra` em etapa posterior. O contrato representa os dois resultados em momentos distintos: logo após a extração, `itens_compra` fica vazio.

### 8.3 Escala e origem da confiança

Os valores de confiança, quando fornecidos por um mecanismo, usam um intervalo normalizado de 0 a 1, com validação no modelo (`Field(ge=0, le=1)`). Os valores produzidos por OCR, modelos de visão, modelos de linguagem e regras determinísticas não são diretamente comparáveis, porque cada mecanismo utiliza critérios próprios.

Por isso, a origem da confiança é registrada, permitindo identificar qual mecanismo produziu o valor. Os limites para encaminhamento à revisão devem ser configuráveis e calibrados com documentos reais, considerando o desempenho de cada mecanismo.

A confiança pode ser registrada em dois níveis:

- **Por trecho:** confiança na leitura de determinado conteúdo do documento.
- **Por item:** confiança na estruturação e identificação de cada item de compra. No MVP, esse valor único resume a etapa de estruturação; a confiança de leitura permanece nos trechos de origem.

**Regras**

- A confiança não é obrigatória. Se um mecanismo não fornecer pontuação confiável, registra-se ausência em vez de inventar uma nota.
- A confiança declarada por um LLM costuma ser mal calibrada e não deve ser o único critério para confirmar um item. A calibração com documentos reais vale especialmente para esse mecanismo.
- Regras determinísticas podem produzir resultados de validação, correspondência ou consistência sem necessariamente produzir uma pontuação de confiança. Não se deve atribuir uma nota artificial a uma regra. Caso exista uma pontuação calculada, seu método deve ser documentado e validado.
- A confiança do item não substitui a confiança dos trechos que deram origem a ele. As duas informações representam etapas diferentes e devem permanecer rastreáveis.

A escala comum de 0 a 1 padroniza a representação numérica, mas não torna as pontuações equivalentes entre mecanismos.

**Tratamento de itens sem pontuação de confiança**

A ausência de uma pontuação de confiança não implica automaticamente que o item deva ser encaminhado para revisão manual. A decisão deve considerar a origem dos dados e os resultados das validações aplicáveis.

Itens extraídos de texto nativo de PDF, por exemplo, podem não possuir uma pontuação de confiança, mas ainda assim apresentar consistência suficiente para serem confirmados.

Um item sem pontuação poderá ser confirmado quando:

- Os campos obrigatórios estiverem presentes e forem válidos.
- Os valores e as quantidades passarem pelas verificações de consistência aplicáveis.
- As validações determinísticas previstas para o tipo de documento forem aprovadas.
- Não houver divergências ou ambiguidades que exijam intervenção humana.

As validações podem incluir conferência de totais, consistência entre quantidade e valores, integridade dos campos e comparação com o total informado no documento, quando essas informações estiverem disponíveis.

A comparação entre a soma dos itens e o total do documento deve considerar descontos, acréscimos, tributos e demais componentes da nota fiscal. A divergência não deve ser interpretada isoladamente como erro de extração, nem a igualdade dos totais como prova suficiente de que todos os itens foram identificados corretamente.

A aprovação das validações deve ser registrada como evidência, sem gerar artificialmente uma pontuação de confiança. As evidências de validação pertencem à etapa de validação e não ao contrato de extração.

Itens que não atenderem aos critérios de validação, apresentarem inconsistências ou não puderem ser avaliados adequadamente devem ser encaminhados para revisão.

| Situação | Decisão |
|---|---|
| OCR com confiança adequada e validações aprovadas | Pode ser confirmado |
| PDF digital sem pontuação, mas com validações aprovadas | Pode ser confirmado |
| Item sem pontuação e sem evidências suficientes de consistência | Revisão |

Confiança e validação são dimensões diferentes. A confiança representa a avaliação produzida pelo mecanismo de extração ou interpretação. A validação representa a verificação de regras e consistência dos dados. Uma não substitui a outra, e a ausência de pontuação não é tratada como certeza nem como falha automática: a confirmação depende de evidências verificáveis e das regras de validação definidas para cada tipo de documento.

Com isso, a POC contempla rastreabilidade, calibração e revisão orientada por evidências, sem presumir que pontuações produzidas por mecanismos diferentes tenham o mesmo significado.

### 8.4 Ordem de implementação

| Ordem | Trabalho | Resultado |
|---:|---|---|
| 1 | Contrato normalizado | Interface comum entre extratores e agentes |
| 2 | Issue #94 | Extração de PDF digital e escaneado |
| 3 | Issue #93 | OCR de imagens |
| 4 | Roteador de itens | Distribuição para os agentes |
| 5 | Issue #96 | Integração e testes ponta a ponta |

O contrato normalizado e o roteador podem exigir ajustes ou novas issues, conforme a organização do escopo pelo grupo.

### 8.5 OCR escolhido e confirmação das leituras duvidosas (29/11/2026)

O [benchmark de OCR](benchmark-ocr.md) comparou sete motores em 31 fotos reais anotadas. Ficou decidido (ver [decisões](../decisoes.md)):

- **docTR** como OCR principal e **RapidOCR** como fallback. O modelo de visão (LLM) fica fora da leitura, porque inventou texto numa foto ilegível e é 50 vezes mais lento na CPU.
- O limite de confiança da RN09 passou de 0,85 para **0,90**.
- A confiança sozinha não pega erro em valor. Por isso, a [spec 93](../../specs/93-ocr-imagens/spec.md) manda para a confirmação da pessoa os itens que falham numa **verificação de leitura**: confiança baixa, quantidade × preço diferente do valor, soma dos itens diferente do total, leituras divergentes entre os dois OCRs ou campo não lido.

### 8.6 Categoria da nota e gasto mensal (proposta de 29/11/2026)

**Proposta, a detalhar numa spec.** Além dos itens, a nota lida passa a gerar duas informações:

1. **Categoria do estabelecimento:** mercado, farmácia ou outro (ótica, loja, restaurante). O Recibaldo atribui a categoria por regras determinísticas sobre a razão social e os itens ("DROGARIA", "FARMACIA" → farmácia; "SUPERMERCADO", "ALIMENTOS", "ATACAD" → mercado). Na dúvida, fica "outro", e a pessoa pode corrigir na revisão.
2. **Gasto do mês por categoria:** depois da revisão (`ExtracaoRevisada`), o valor pago da nota soma no gasto daquela pessoa (casa), no mês da emissão e na categoria da nota. A soma é feita pelo código, em centavos (RN01).

A categoria muda a resposta à pergunta enviada junto com a nota:

| Categoria da nota | Pergunta pede uma receita | Resposta |
|---|---|---|
| Mercado | Sim | O Miau-ricio recebe os alimentos confirmados da nota, mais os ingredientes citados no texto da pergunta, e sugere receitas |
| Farmácia | Sim | O sistema responde que é uma nota fiscal de farmácia e que não é possível sugerir receitas com aqueles itens. O gasto continua registrado |
| Outro | Sim | Igual à farmácia, citando a categoria |

**Ponto em aberto:** notas de farmácia às vezes têm alimento (um chocolate, por exemplo). A regra acima decide pela categoria da nota, não pelo item. Isso difere do roteamento item a item da seção 3.4, e a equipe precisa confirmar qual vale.

### 8.7 Retroalimentação da leitura (proposta de 29/11/2026)

**Proposta, a detalhar numa spec.** O objetivo é usar as correções das pessoas para melhorar a leitura, guardando o mínimo possível:

1. **Na primeira revisão**, aparece uma vez a pergunta: "Quer ajudar a melhorar a leitura das notas? Guardamos só o recorte das linhas que você corrigir, sem os seus dados." As opções são **ajudar** e **não ajudar**. A escolha fica registrada (data e versão do texto), e a pessoa pode mudar depois.
2. **Se a pessoa aceitar**, o sistema guarda só o **recorte da linha do item que ela corrigiu**, com o texto correto. O recorte fica sem ligação com a pessoa e com a data da compra, e qualquer dígito de CPF ou nome que caia nele é **tarjado** (tarja sólida, nunca desfoque).
3. **A imagem inteira continua descartada** depois da leitura (RN15). Isso exige uma exceção escrita na RN15: os recortes das linhas corrigidas, só com o aceite.
4. **Usos**, do mais simples ao mais caro:
   - medir quantas perguntas foram à toa e calibrar o limite de 0,90;
   - montar um dicionário de correções ("GYN0PAC" → "GYNOPAC");
   - com alguns milhares de recortes, fazer o ajuste fino do reconhecimento do docTR.

   A GPU do servidor (Radeon RX 9060 XT) tem suporte oficial do PyTorch pelo ROCm 6.4.2 no Linux.

Itens de farmácia são dado sensível (LGPD, art. 11): por isso o recorte não guarda quem comprou nem quando, e o aceite é separado do termo da RN25.

## 9. Critérios de viabilidade

A POC será considerada tecnicamente viável quando demonstrar:

- Recebimento seguro de documentos.
- Capacidade de encaminhar tarefas para processamento assíncrono.
- Estruturação dos dados extraídos em um contrato consistente.
- Separação entre itens alimentícios e não alimentícios.
- Identificação de informações incertas para revisão.
- Encaminhamento dos dados aos agentes respeitando suas responsabilidades.
- Preservação da precisão dos valores monetários.
- Tratamento explícito de itens sem pontuação de confiança, permitindo confirmação mediante validações determinísticas aprovadas ou encaminhamento para revisão quando necessário.

## 10. Limitações e riscos

- A qualidade da extração depende da legibilidade e estrutura do documento.
- Notas fiscais e encartes podem apresentar formatos diferentes.
- Descrições comerciais podem ser abreviadas ou ambíguas.
- OCR pode produzir erros de reconhecimento.
- A classificação incorreta de um item pode comprometer as análises posteriores.
- A utilização de LLM exige validação posterior e não deve ser fonte de cálculos financeiros.
- Pontuações de confiança de mecanismos diferentes não são diretamente comparáveis.
- Reaproveitar resultados por hash sem versionar o pipeline pode devolver resultados desatualizados.
- A ausência de uma pontuação de confiança exige tratamento explícito, pois não representa necessariamente uma extração correta ou incorreta.

## 11. Próximos passos

- Conferir o contrato normalizado proposto com os modelos existentes no repositório.
- Definir e implementar o contrato normalizado compartilhado.
- Implementar a extração de PDF digital e escaneado (#94).
- Implementar o OCR de imagens (#93).
- Implementar o roteador de itens e a etapa de revisão de itens com baixa confiança ou sem evidências suficientes de validação.
- Integrar o Recibaldo ao fluxo dos agentes e encaminhar os itens ao Cifrão e ao Miau-ricio.
- Executar testes integrados com documentos reais de compras (#96).
- Calibrar os limites de revisão por mecanismo e avaliar precisão, cobertura e desempenho da pipeline.
- Escrever as specs da categoria da nota e do gasto mensal (8.6) e da retroalimentação da leitura (8.7).

## 12. Conclusão

A proposta apresenta uma arquitetura incremental para transformar documentos de compras em dados estruturados e utilizáveis pelo EconoMIA.

A implementação da entrada multimodal e do processamento assíncrono estabelece uma base técnica para essa evolução. A extração efetiva, o contrato normalizado, a revisão e a integração completa com os agentes constituem as próximas etapas necessárias para validar o fluxo de ponta a ponta.

A POC permite separar as funcionalidades já implementadas das etapas ainda em desenvolvimento, oferecendo uma base objetiva para decisões técnicas e continuidade do projeto.