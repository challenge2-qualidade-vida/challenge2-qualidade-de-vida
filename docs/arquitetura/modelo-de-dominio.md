# Modelo de domínio do EconoMIA (DDD)

> **Status:** revisto em 30/11/2026 para o escopo novo (#122). Supermercados, preços de produtos, promoções, encartes, fontes de salvaguarda e o agente de planejamento saíram do projeto (ver [decisões](../decisoes.md)). A versão anterior, do épico #30, está no histórico do Git.

Este documento define a **linguagem ubíqua**, os **contextos delimitados** e as **regras de negócio** do EconoMIA. Specs, cenários BDD, código, testes e prompts usam os mesmos termos definidos aqui. Quando um termo novo surgir, ele entra primeiro neste documento.

## 1. O negócio

O EconoMIA é um assistente de finanças pessoais e de alimentação. A pessoa conversa com a **Mia** e envia os próprios recibos (notas fiscais) e boletos. O sistema lê os documentos, organiza os gastos por mês e por categoria, mostra o histórico e a tendência, compara com a renda e o orçamento que a pessoa informar e sugere receitas com os alimentos que ela comprou.

| Agente | Papel |
| --- | --- |
| **Mia** | A cara do EconoMIA: o chatbot. Conversa com a pessoa, entende o pedido, aciona os outros agentes, confere o que eles devolvem antes de a resposta aparecer e verifica alegações sobre alimentação |
| **Miau-ricio** | Receitas e alimentação, com RAG: receitas com os ingredientes disponíveis (inclusive os alimentos dos recibos) e perguntas sobre alimentação, sempre com as fontes |
| **Recibaldo** | Leitura de recibos (notas fiscais) e boletos: extrai os itens, os valores e as datas, pede revisão do que ficou duvidoso e entrega os dados ao Cifrão e ao Miau-ricio |
| **Cifrão** | Diagnóstico financeiro: gasto por mês e por categoria, histórico e tendência, renda e orçamento, contas a pagar e um diagnóstico em texto |

**O que o sistema faz:** organiza os dados da própria pessoa, calcula totais e variações e explica os critérios usados.
**O que o sistema não faz:** não decide pela pessoa, não paga contas, não dá recomendação de investimento e não informa preço de produto em estabelecimento.

**Princípio de usabilidade:** a pessoa informa o mínimo possível. O que pode vir do recibo ou do boleto, ou ser deduzido pelo sistema, não é pedido a ela. Funcionalidades que dependem de a pessoa informar dados extras (como a validade de cada alimento) ficam fora do MVP.

## 2. Contextos delimitados

| Contexto | Responsabilidade | Agente | Usa RAG? | Pasta no código |
| --- | --- | --- | --- | --- |
| **Conversa** | Interpretação do pedido, roteamento entre os agentes, memória da conversa e resposta final | Mia | Não | `conversa` |
| **Verificação** | Conferência do que os agentes devolvem (cálculos, fontes, regras atendidas, limitações) e verificação de alegações sobre alimentação | Mia | Não. Confere a fundamentação | `verificacao` |
| **Pesquisa de evidências** | Ingestão, fragmentação, indexação e recuperação semântica de documentos científicos e de orientação alimentar, com a proveniência de cada trecho (documento, fonte, hash e páginas). Não classifica alegações como verdadeiras ou falsas | Research Agent (etapa da verificação da Mia) | Sim (coleção exclusiva no Qdrant, uma por modelo de embeddings) | `pesquisa_evidencias` |
| **Receitas e nutrição** | Receitas a partir dos ingredientes disponíveis, aproveitamento e conservação de alimentos, alimentação saudável e informação nutricional | Miau-ricio | Sim (receitas, Guia Alimentar, aproveitamento e conservação). TACO é consulta estruturada | `receitas` |
| **Leitura de documentos** | Leitura de recibos (notas fiscais) e boletos, extração de itens e valores, verificações de leitura e revisão pela pessoa | Recibaldo | Não. Multimodal (OCR) | `leitura_documentos` |
| **Finanças** | Gastos por mês e por categoria, histórico e tendência, renda, orçamento, contas a pagar e diagnóstico financeiro | Cifrão | Não. Os números vêm do banco estruturado | `financas` |

### Mapa de contextos

```mermaid
flowchart LR
    Conversa[Conversa<br/>Mia] -->|aciona| Receitas[Receitas e nutrição<br/>Miau-ricio]
    Conversa -->|aciona| Leitura[Leitura de documentos<br/>Recibaldo]
    Conversa -->|aciona| Financas[Finanças<br/>Cifrão]
    Conversa -->|alegação| Verificacao[Verificação<br/>Mia]
    Leitura -->|ExtracaoRevisada, BoletoRevisado| Financas
    Leitura -->|alimentos dos recibos| Receitas
    Verificacao -->|busca evidências| Evidencias[Pesquisa de evidências]
    Verificacao -.->|confere| Receitas
    Verificacao -.->|confere| Leitura
    Verificacao -.->|confere| Financas
```

- **A Mia é a porta de entrada:** a pessoa só conversa com a Mia. A Mia identifica a intenção e aciona o agente certo pela camada `aplicacao` dele.
- **Leitura de documentos alimenta Finanças e Receitas:** o valor pago de um recibo revisado e o valor de um boleto revisado viram gasto no Cifrão; os alimentos confirmados de um recibo viram, quando a pessoa pede, ingredientes disponíveis para o Miau-ricio (RN21).
- **Verificação observa os outros contextos:** não altera dados, só aponta inconsistências. Nada que não passou pela Mia chega à tela (RN14).
- **Pesquisa de evidências recupera, Verificação confere:** a Pesquisa de evidências devolve trechos e fontes; classificar a alegação, conferir e redigir o veredito continua com a Mia. Os outros contextos usam a camada `aplicacao` da Pesquisa de evidências, nunca a infraestrutura dela.

## 3. Linguagem ubíqua

### Conversa

| Termo | Definição | Nome no código |
| --- | --- | --- |
| Pedido | Mensagem da pessoa em linguagem natural, com ou sem documento anexo | `Pedido` |
| Intenção | O que a pessoa quer fazer, identificado a partir do pedido (receita, pergunta sobre alimentação, enviar documento, ver gastos, verificar alegação) | `Intencao` |
| Conversa | Sequência de pedidos e respostas entre a pessoa e a Mia. A memória da conversa vale por 24 horas | `Conversa` |
| Identificador anônimo | Código aleatório (UUID v4) gerado no navegador, que reconhece a mesma pessoa entre conversas enquanto não existe login. Não contém nem deriva de dado pessoal (RN30). Com o login, dá lugar ao id da conta | `IdentificadorAnonimo` |
| Notificação | Aviso à pessoa de que uma tarefa terminou (leitura de documento, busca de receitas, conta perto do vencimento), guardado até ela ler | `Notificacao` |
| Avaliação da pessoa | O que a pessoa achou de uma resposta da Mia, do Miau-ricio ou da verificação: útil ou não útil, com um motivo e um comentário opcionais. Vale a última avaliação da pessoa para cada resposta (aprovado em 10/12/2026) | `AvaliacaoDaPessoa` |
| Conta | **Proposto (10/12/2026).** Cadastro da pessoa: nome, e-mail, se o e-mail foi verificado, como ela entra (senha ou Google) e o identificador anônimo dela, que liga os gastos, o consentimento e as avaliações feitas antes do login | `Conta` |
| Sessão | **Proposto (10/12/2026).** Acesso aberto de uma conta: token de acesso de 15 minutos e token de renovação de 7 dias | `Sessao` |
| Histórico de conversas | **Proposto (10/12/2026).** As perguntas e respostas da pessoa logada nos últimos 3 dias (RN41) | `HistoricoDeConversas` |
| Motivo da avaliação | Por que a resposta não foi útil: `nao_encontrou_receita`, `resposta_errada`, `nao_respondeu` ou `outro` | `MotivoDaAvaliacao` |

### Verificação

| Termo | Definição | Nome no código |
| --- | --- | --- |
| Recomendação | Resposta final à pessoa, com os critérios e as limitações | `Recomendacao` |
| Critério | Regra usada para chegar a uma recomendação | `Criterio` |
| Limitação | O que o sistema não sabe ou não pode garantir numa resposta | `Limitacao` |
| Alegação | Afirmação sobre alimentação enviada para verificação (ex.: "ovo aumenta o colesterol") | `Alegacao` |
| Evidência recuperada | Evidência recuperada pela Pesquisa de evidências como a Verificação a enxerga: trecho, seção, fonte e score. Um adaptador da Verificação traduz o que o caso de uso da Pesquisa de evidências devolve. O score não é probabilidade de veracidade | `EvidenciaRecuperada` |
| Classificação da alegação | Quanto a base já cobre a alegação: **reciclada** (cobre a alegação inteira), **parcial** (cobre só uma parte) ou **nova** (não cobre) | `ClassificacaoDaAlegacao` |
| Análise da alegação | Classificação, justificativa ancorada nas evidências citadas e confiança, produzidas pelo Analysis Agent | `AnaliseDaAlegacao` |
| Resultado da validação | Aprovação ou reprovação da análise, com os motivos e, quando reprovada, o agente que refaz o trabalho (Research ou Analysis) | `ResultadoDaValidacao` |
| Veredito | Resposta final da verificação de uma alegação, adaptada ao perfil de leitura, com a classificação, a explicação e as fontes | `Veredito` |
| Perfil de leitura | Forma de apresentar o veredito: `consumidor_geral` (explicação completa) ou `consumidor_rapido` (resposta curta) | `PerfilDeLeitura` |
| Estado da verificação | O que os agentes leem e escrevem durante uma verificação: a alegação, o perfil, o limite da busca, as evidências, a análise, a validação, os motivos da reprovação, os retornos, o histórico e o veredito | `EstadoDaVerificacao` |
| Etapa da verificação | Registro de um nó executado no grafo da verificação: o agente, a entrada, a saída e os segundos. A lista de etapas é o histórico que a interface mostra | `EtapaDaVerificacao` |

### Pesquisa de evidências

| Termo | Definição | Nome no código |
| --- | --- | --- |
| Fonte de evidência | Origem bibliográfica de um documento científico: título, instituição, ano e link | `FonteEvidencia` |
| Documento de evidência | PDF científico ou de orientação incorporado à base de evidências, com `FonteEvidencia`, caminho do arquivo e hash SHA-256 do texto | `DocumentoEvidencia` |
| Trecho de evidência | Parte recuperável de um documento de evidência, com as páginas inicial e final e a seção | `TrechoEvidencia` |
| Evidência recuperada | Trecho de evidência devolvido pela busca, com o documento de origem e a similaridade de cosseno com a pergunta (entre -1 e 1). Só é devolvida com score igual ou acima do limiar de similaridade do modelo (o mesmo da RN11) | `EvidenciaRecuperada` |

### Receitas e nutrição

| Termo | Definição | Nome no código |
| --- | --- | --- |
| Alimento | Alimento genérico (ex.: arroz branco tipo 1) que liga o item do recibo, o ingrediente da receita e a informação nutricional da TACO | `Alimento` (compartilhado) |
| Receita | Preparo com ingredientes e modo de fazer, sempre com fonte | `Receita` |
| Ingrediente | Alimento usado numa receita, com quantidade | `Ingrediente` |
| Ingredientes disponíveis | Alimentos que a pessoa tem para cozinhar num pedido: os que ela diz na pergunta e, se ela pedir, os dos recibos recentes. Valem só para aquele pedido e não ficam salvos (não há despensa) | `IngredientesDisponiveis` |
| Restrição alimentar | Limite que a receita não pode violar (alergia, dieta) | `Restricao` |
| Busca de receitas | Extração de novas receitas na fonte, disparada quando a base não tem receitas para os ingredientes pedidos (RN26). **Proposto (11/12/2026, spec 186):** aberta para uma pessoa depois de um 👎 numa resposta do Miau-ricio, com os alimentos, a situação (`buscando`, `concluida` ou `sem_resultado`) e as receitas encontradas na web | `BuscaDeReceitas`, `SituacaoDaBusca` |
| Informação nutricional | Calorias e nutrientes de um alimento, vindos da tabela TACO, por 100 g da parte comestível | `InformacaoNutricional` |
| Nutriente | **Proposto (30/11/2026, spec 22).** Coluna da TACO informada na resposta: energia, proteína, carboidrato, gorduras totais, fibra, colesterol, cálcio e magnésio | `Nutriente` |
| Valor nutricional | **Proposto (30/11/2026, spec 22).** Valor de um nutriente na TACO e a situação dele: medido, traço ("Tr"), não analisado ("NA") ou sem dado. Traço e não analisado nunca viram zero | `ValorNutricional`, `SituacaoDoValor` |
| Fonte | Documento de onde veio uma informação (título, instituição, ano) | `Fonte` |
| Trecho | Parte de um documento da base de conhecimento usada pelo RAG | `Trecho` |
| Documento | Texto de orientação da base de conhecimento (ex.: Guia Alimentar), com `Fonte` e dividido em seções (`Secao`). É de onde saem os trechos que não são receitas | `Documento` |
| Resposta com fontes | Resposta do Miau-ricio com os trechos usados e as fontes montadas pelo código (RN10), ou a indicação de que a base não tem a informação (RN11) | `RespostaComFontes` |

### Leitura de documentos

| Termo | Definição | Nome no código |
| --- | --- | --- |
| Documento enviado | Foto ou PDF que a pessoa envia, com uma pergunta opcional, para o Recibaldo ler | `DocumentoParaLeitura` |
| Recibo | Comprovante de uma compra. No MVP, a nota fiscal de consumidor (NFC-e), de qualquer estabelecimento | `NotaFiscal` |
| Boleto | **Proposto (30/11/2026, #122).** Documento de cobrança com beneficiário, valor, vencimento e linha digitável (ou código de barras) | `Boleto` |
| Linha digitável | **Proposto (30/11/2026, #122).** Sequência numérica do boleto, conferida pelos dígitos verificadores, de onde saem o valor e o vencimento | `LinhaDigitavel` |
| Item extraído | Descrição, quantidade, preço unitário e valor de um item lido de um recibo, com nível de confiança | `ItemExtraido` |
| Origem do valor | De onde veio um valor: `lido` (OCR) ou `informado_pela_pessoa` (corrigido na revisão) | `OrigemDoValor` |
| Revisão | Confirmação, correção ou remoção pela pessoa dos itens e campos extraídos | `Revisao` |
| Verificação de leitura | Checagem determinística de um item ou campo lido: confiança, coerência entre quantidade, preço e valor, soma com o total, concordância entre os dois OCRs, dígitos verificadores da linha digitável | `VerificacaoDeLeitura` |
| Motivo de revisão | Por que um item ou campo foi para revisão: `confianca_baixa`, `valor_incoerente`, `soma_nao_fecha`, `leituras_divergentes` ou `campo_nao_lido` | `MotivoDeRevisao` |
| Situação do item extraído | `confirmado` ou `a_confirmar` | `SituacaoDoItem` |
| Categoria do estabelecimento | Mercado, farmácia ou outro, atribuída a cada recibo (RN32) | `CategoriaDoEstabelecimento` |
| Recorte de correção | Trecho da foto com a linha de um item corrigido pela pessoa, guardado só com o aceite, sem ligação com ela (RN35) | `RecorteDeCorrecao` |
| Termo de consentimento | Texto com versão que a pessoa aceita antes do primeiro uso do EconoMIA (revisão proposta em 10/12/2026; antes, só antes do primeiro documento), com os dados guardados, a finalidade, onde ficam, por quanto tempo e com quem são compartilhados (RN25) | `TermoDeConsentimento` |

### Finanças

| Termo | Definição | Nome no código |
| --- | --- | --- |
| Gasto | **Proposto (30/11/2026, #122).** Valor pago registrado a partir de um recibo ou boleto revisado, com data, categoria e o documento de origem (RN02) | `Gasto` |
| Categoria de gasto | Agrupamento dos gastos. Para recibos, é a categoria do estabelecimento (RN32); para boletos, a definir (seção 5) | `CategoriaDeGasto` |
| Gasto do mês | Soma dos gastos da pessoa num mês, por categoria (RN33) | `GastoDoMes` |
| Mês presumido | Marca de um gasto cuja data não foi lida: vale o mês do envio (RN02) | `mes_presumido` |
| Histórico de gastos | Gastos dos meses anteriores da pessoa, por categoria | `HistoricoDeGastos` |
| Tendência | **Proposto (30/11/2026, #122).** Variação do gasto de uma categoria em relação aos meses anteriores, calculada pelo código (RN39) | `Tendencia` |
| Renda | **Proposto (30/11/2026, #122).** Valor mensal que a pessoa informa, opcional | `Renda` |
| Orçamento | **Proposto (30/11/2026, #122).** Limite de gasto que a pessoa define para um mês, no total ou por categoria, opcional | `Orcamento` |
| Comprometimento da renda | **Proposto (30/11/2026, #122).** Parte da renda já usada pelos gastos e pelas contas a pagar do mês (RN38) | `ComprometimentoDaRenda` |
| Conta a pagar | **Proposto (30/11/2026, #122).** Boleto revisado ainda não pago, com beneficiário, valor, vencimento e situação: `a_pagar`, `vencida` ou `paga` (RN36, RN37) | `ContaAPagar` |
| Diagnóstico financeiro | **Proposto (30/11/2026, #122).** Resumo do mês para a pessoa: os números calculados pelo código e um texto redigido pelo LLM a partir deles, com alertas, critérios e limitações (RN40) | `DiagnosticoFinanceiro` |

## 4. Blocos de construção

### Objetos de valor

| Objeto de valor | Regra |
| --- | --- |
| `Dinheiro` | Valor em reais guardado em centavos (inteiro). Nunca usar ponto flutuante para dinheiro |
| `Quantidade` | Valor numérico mais `UnidadeDeMedida` (kg, g, L, mL, unidade) |
| `Periodo` | Data de início e data de fim |
| `MesDeReferencia` | Ano e mês (`AAAA-MM`) a que um gasto pertence |
| `NivelDeConfianca` | Valor entre 0 e 1 atribuído a um item ou campo extraído |
| `OrigemDoValor` | `lido` ou `informado_pela_pessoa` |
| `LinhaDigitavel` | 47 (boleto bancário) ou 48 dígitos (arrecadação), válida só com os dígitos verificadores corretos |

### Entidades e agregados

| Agregado (raiz) | Contém | Contexto |
| --- | --- | --- |
| `Alimento` | nome genérico, categoria, `InformacaoNutricional` | Compartilhado |
| `Receita` | `Ingrediente` (cada um ligado a um `Alimento`), `Fonte` | Receitas e nutrição |
| `BuscaDeReceitas` | ingredientes pedidos, situação (em andamento, concluída, sem resultado), receitas encontradas | Receitas e nutrição |
| `NotaFiscal` | `ItemExtraido`, `CategoriaDoEstabelecimento`, total, data de emissão, `Revisao` | Leitura de documentos |
| `Boleto` | beneficiário, `Dinheiro`, vencimento, `LinhaDigitavel`, `Revisao` | Leitura de documentos |
| `GastoDoMes` | `MesDeReferencia`, `CategoriaDeGasto`, `Dinheiro`, quantidade de documentos | Finanças |
| `ContaAPagar` | beneficiário, `Dinheiro`, vencimento, situação | Finanças |
| `Orcamento` | `MesDeReferencia`, limite total e limites por categoria | Finanças |
| `DiagnosticoFinanceiro` | gastos do mês, `Tendencia` por categoria, comprometimento da renda, alertas, `Criterio`, `Limitacao` | Finanças |
| `Recomendacao` | `Criterio`, `Limitacao` | Verificação |

### Eventos de domínio

| Evento | Quando acontece | Quem reage |
| --- | --- | --- |
| `NotaFiscalLida` | A leitura de um recibo termina | Leitura de documentos (pedir revisão do que ficou a confirmar) |
| `ExtracaoRevisada` | A pessoa confirma ou corrige os itens de um recibo | Finanças (registrar o gasto) e Receitas e nutrição (alimentos disponíveis, RN21) |
| `BoletoLido` | A leitura de um boleto termina | Leitura de documentos (pedir revisão do que ficou a confirmar) |
| `BoletoRevisado` | A pessoa confirma ou corrige os dados de um boleto | Finanças (registrar a conta a pagar e o gasto, RN36) |
| `OrcamentoExcedido` | O gasto do mês passa do orçamento, no total ou numa categoria | Finanças (alerta no diagnóstico) e Conversa (notificar a pessoa) |
| `RecomendacaoGerada` | Um agente devolve um resultado para a pessoa | Verificação (conferir antes de redigir) |
| `BuscaDeReceitasSolicitada` | A base não tem receitas para os ingredientes pedidos (RN26) | Receitas e nutrição (extrair novas receitas da fonte) |
| `BuscaDeReceitasConcluida` | A busca de receitas termina, com ou sem resultado | Conversa (notificar a pessoa) |

## 5. Regras de negócio

| # | Regra | Contexto |
| --- | --- | --- |
| RN01 | Cálculos monetários, somas e comparações numéricas são feitos por funções determinísticas e testadas, nunca pelo LLM | Todos |
| RN02 | **Revista em 30/11/2026 (#122).** Todo gasto tem data e documento de origem (recibo ou boleto). Quando a data do documento não é lida, vale o mês do envio, marcado como mês presumido | Finanças, Leitura de documentos |
| RN03 | **Revista em 30/11/2026 (#122).** Todo valor lido de um documento tem origem: lido pelo OCR ou informado pela pessoa na revisão. O valor corrigido pela pessoa passa a valer como informado por ela | Leitura de documentos |
| RN04 | **Revista em 30/11/2026 (#122).** O EconoMIA não informa preço atual de produto em estabelecimento. O LLM e os documentos recuperados por similaridade não são fonte de preço; a pergunta sobre preço atual recebe um aviso, sem passar pela base | Receitas e nutrição, Conversa |
| RN09 | Itens extraídos com nível de confiança abaixo de 0,90 (90%) passam por revisão da pessoa antes de entrar em cálculos ou recomendações. **Alterada em 29/11/2026:** o limite passou de 0,85 para 0,90. **Ampliada em 29/11/2026 ([spec 93](../../specs/93-ocr-imagens/spec.md)):** também vão para revisão os itens que falham em qualquer verificação de leitura: confiança abaixo do limite, valor incoerente com quantidade e preço, soma que não fecha com o total, leituras divergentes entre os OCRs ou campo não lido | Leitura de documentos |
| RN10 | Respostas baseadas na base de conhecimento citam a fonte | Receitas e nutrição, Verificação |
| RN11 | Quando a base não tem a informação, o sistema diz que não encontrou, sem inventar | Receitas e nutrição, Verificação |
| RN12 | Calorias e nutrientes vêm da tabela TACO, não do LLM. Vale para a consulta por alimento ([spec 22](../../specs/22-taco-consulta-estruturada/spec.md)); a estimativa por receita continua fora do MVP (seção 5) | Receitas e nutrição |
| RN13 | Receitas priorizam os ingredientes disponíveis e, entre elas, as que não exigem comprar nenhum ingrediente. Se a pessoa pedir receitas só com os itens que informou, nenhuma receita sugerida usa outro ingrediente. A priorização por alimentos perto do vencimento foi cortada: exigiria que a pessoa informasse a validade de cada alimento (princípio de usabilidade, seção 1) | Receitas e nutrição |
| RN14 | Toda recomendação informa os critérios usados e as limitações conhecidas. A Mia confere o resultado de cada agente antes de a resposta ser redigida, e nada que não passou por ela chega à tela | Verificação |
| RN15 | Dados pessoais não são guardados sem necessidade. O CPF do recibo é descartado na leitura. A chave de acesso é usada só durante a leitura e também é descartada: o banco guarda apenas um código derivado dela (HMAC-SHA256 com uma chave secreta do sistema), que serve para detectar recibo enviado duas vezes. Se o recibo já foi enviado, o sistema avisa e não o registra de novo. A imagem do documento é descartada depois da leitura, e os dados dos documentos são apagados quando a pessoa exclui a conta. **Exceção proposta (29/11/2026, RN35):** com o aceite da pessoa, guardam-se os recortes das linhas de itens corrigidos, nunca a imagem inteira | Leitura de documentos |
| RN21 | O sistema não mantém despensa. Quando a pessoa pede receitas com os recibos recentes, os alimentos confirmados desses recibos viram ingredientes disponíveis. A pessoa pode tirar ou acrescentar itens antes da sugestão (princípio de usabilidade, seção 1) | Leitura de documentos, Receitas e nutrição |
| RN25 | Antes de enviar o primeiro documento, a pessoa aceita o termo de consentimento. O termo informa que o sistema guarda os gastos, as contas a pagar e um código derivado da chave de acesso de cada recibo, para detectar recibos repetidos, e que tudo é apagado quando a pessoa exclui a conta. **Revisão proposta (10/12/2026, spec 180-feedback-e-llmops):** antes do primeiro uso do EconoMIA, e não só do primeiro documento, a pessoa aceita o termo. O termo tem versão e informa os dados guardados, a finalidade, onde ficam, por quanto tempo e com quem são compartilhados, inclusive fora do Brasil (Langfuse e o LLM juiz, LGPD art. 33). O aceite fica registrado com a versão e a data e pode ser revogado. Uma versão nova do termo pede um aceite novo | Leitura de documentos, Finanças, Conversa |
| RN26 | **Proposta (11/12/2026, spec 186).** Quando a pessoa diz, com um 👎, que a resposta do Miau-ricio não trouxe a receita que queria, o sistema avisa que vai buscar novas receitas com os alimentos do pedido, busca nos sites de receitas da decisão de 11/12/2026 (só com os nomes dos alimentos, RN30) e notifica a pessoa quando a busca termina, mostrando as receitas com a fonte (RN10) e o aviso de que ainda não foram revisadas. Se a busca não encontrar receitas, o sistema explica que não encontrou, sem inventar receita (RN11). As receitas da busca entram na base pela esteira do retreino (#179), sem revisão humana desde 11/12/2026: ficam se a coleção nova passar na avaliação e no canário | Receitas e nutrição, Conversa |
| RN27 | Receitas com ingrediente que viola uma restrição alimentar da pessoa (alergia, dieta) não aparecem. O sistema informa quantas receitas ficaram de fora e por qual restrição, e a pessoa pode pedir para vê-las mesmo assim, com o ingrediente restrito destacado | Receitas e nutrição |
| RN28 | Uma receita pode ser sugerida quando faltam até 2 ingredientes, ou quando os ingredientes que faltam podem ser substituídos por outros disponíveis. A sugestão informa quais ingredientes faltam e quais substituições foram consideradas. Receitas sem nada faltando aparecem primeiro | Receitas e nutrição |
| RN30 | Dados pessoais e dados sensíveis (nome, e-mail, restrições de saúde como alergias, itens e estabelecimentos dos recibos, beneficiário e linha digitável dos boletos, renda e gastos) não são enviados ao Langfuse. Eles são retirados ou mascarados antes do registro das chamadas ao LLM, porque o Langfuse Cloud guarda os dados fora do Brasil, o que seria transferência internacional (LGPD, art. 33), e restrições de saúde são dado sensível. **Revista em 15/11/2026 (spec 29):** as perguntas reais da API passam a ser registradas, sempre depois de uma função determinística de mascaramento que troca e-mail, CPF, telefone, número de cartão e chave de NFC-e por marcadores; se a função falhar, vai só o marcador de falha, sem o conteúdo. A pessoa é identificada só pelo `IdentificadorAnonimo`. O mascaramento por padrões não pega nomes nem restrições de saúde por extenso: antes de as restrições (RN27) chegarem ao Miau-ricio, esta regra precisa ser revista. **Ampliada em 30/11/2026 (#122):** o mascaramento passa a cobrir a linha digitável e o código de barras de boletos | Todos |
| RN31 | **Proposta (08/11/2026, RAG v1).** Entre receitas recuperadas com similaridade quase igual (diferença de até `TOLERANCIA_EMPATE`, 0,01 na versão 1, medida a partir da primeira do grupo), vem primeiro a que tem menos ingredientes faltando. O LLM só extrai da pergunta os ingredientes disponíveis; a contagem do que falta e a ordenação são funções determinísticas (RN01). Aplica a RN13 na ordem do top-5 enquanto a correspondência completa por `Alimento` (RN28) não existe | Receitas e nutrição |
| RN32 | **Proposta (29/11/2026, POC seção 8.6).** O Recibaldo atribui a cada recibo a categoria do estabelecimento (mercado, farmácia ou outro) por regras determinísticas sobre a razão social e os itens. Na dúvida, fica "outro", e a pessoa pode corrigir na revisão | Leitura de documentos |
| RN33 | **Proposta (29/11/2026, POC seção 8.6).** Depois da revisão, o valor pago do recibo soma no gasto do mês da pessoa, na categoria do recibo e no mês da emissão. A soma é feita pelo código, em centavos (RN01) | Finanças |
| RN34 | **Proposta (29/11/2026, POC seção 8.6).** Se a pergunta enviada com um recibo de farmácia ou de outra categoria que não seja mercado pedir uma receita, o sistema responde que é um recibo daquela categoria e pergunta se a pessoa quer usar os alimentos que encontrou nele; sem alimento, diz que não encontrou itens para receita | Leitura de documentos, Receitas e nutrição |
| RN35 | **Proposta (29/11/2026, POC seção 8.7).** Na primeira revisão, a pessoa escolhe uma vez se quer ajudar a melhorar a leitura; a escolha fica registrada com a data e a versão do texto e pode ser mudada. Com o aceite, o sistema guarda só o recorte da linha do item corrigido e o texto correto, sem ligação com a pessoa nem com a data da compra, com tarja sólida sobre qualquer dado pessoal. Sem o aceite, nada da imagem é guardado (RN15) | Leitura de documentos |
| RN36 | **Proposta (30/11/2026, #122).** O Recibaldo lê do boleto o beneficiário, o valor e o vencimento. Valor e vencimento saem da linha digitável (ou do código de barras) e só valem com os dígitos verificadores corretos; se não conferirem, ou se o valor impresso divergir do valor da linha, o boleto vai para revisão (RN09). Depois da revisão, o boleto vira uma conta a pagar, e o valor conta no gasto do mês do vencimento | Leitura de documentos, Finanças |
| RN37 | **Proposta (30/11/2026, #122).** A conta a pagar fica `a_pagar` até a pessoa marcá-la como paga. Depois do vencimento sem a marca, fica `vencida`, e o Cifrão avisa. O sistema não paga contas nem acessa banco | Finanças |
| RN38 | **Proposta (30/11/2026, #122).** Renda e orçamento são opcionais e informados pela pessoa. Com eles, o Cifrão mostra o comprometimento da renda (gastos e contas a pagar do mês sobre a renda) e o quanto resta do orçamento, no total e por categoria. Sem eles, mostra só os gastos | Finanças |
| RN39 | **Proposta (30/11/2026, #122).** A tendência de uma categoria compara o gasto do mês com os meses anteriores da própria pessoa. Sem histórico suficiente (número mínimo de meses a definir), o Cifrão mostra só os valores, sem afirmar tendência. Meses com gasto presumido ou com documentos a confirmar aparecem marcados | Finanças |
| RN40 | **Proposta (30/11/2026, #122).** O diagnóstico financeiro em texto é redigido pelo LLM só a partir dos números calculados pelo código. A Mia confere que todo valor citado no texto existe nos dados calculados (RN01, RN14). O diagnóstico informa os critérios e as limitações (documentos a confirmar fora do total, meses presumidos, renda não informada) e não faz recomendação de investimento | Finanças, Verificação |
| RN41 | **Proposta (10/12/2026, spec 180-feedback-e-llmops).** O histórico de conversas da pessoa logada vale por 3 dias. Depois disso, as mensagens são apagadas. A pessoa pode apagar o histórico antes. Sem login, nada é guardado | Conversa |

As specs citam as regras pelo número (ex.: "Atende RN02 e RN03"). Os números não são reaproveitados.

### Regras removidas em 30/11/2026

Estas regras eram do escopo de supermercado e preços, que saiu do projeto (#122). Specs e documentos antigos ainda podem citá-las.

| # | Era sobre |
| --- | --- |
| RN05 | Comparação de embalagens pelo preço por unidade |
| RN06, RN07 | Sugestões da lista de compras e ajustes quando a lista passa do orçamento |
| RN08 | Oportunidades de economia e melhor dia para comprar |
| RN16 a RN19 | Preços de salvaguarda (Ceasa-DF e outras fontes públicas) e a extração bimestral |
| RN20 | Perfil da casa com o histórico de compras para o planejamento |
| RN22 | Comparação do preço de um item com as notas anteriores |
| RN23, RN24 | Prioridade dos itens da lista e ordem dos ajustes ao orçamento |
| RN29 | Adicionar os ingredientes que faltam à lista de compras |

### Finanças e boletos: a definir

- **Categorias dos boletos:** quais categorias de gasto os boletos recebem (ex.: moradia, energia, água, educação, outro) e se saem do beneficiário por regras ou da escolha da pessoa.
- **Linha digitável guardada?** Ela é necessária para mostrar a conta a pagar com o código para pagamento, mas identifica a cobrança. Opções: guardar até a conta ser marcada como paga e depois descartar, ou não guardar.
- **Boleto pago antes do envio:** se a pessoa envia um boleto já pago, se ele entra direto como `paga`.
- **Histórico mínimo da tendência (RN39):** quantos meses (ex.: 2 ou 3).
- **Renda:** um valor fixo mensal ou informado mês a mês; se aceita mais de uma fonte de renda.
- **Recibo e boleto da mesma compra:** como evitar contar duas vezes um gasto que aparece num recibo e num boleto.

### Chave de acesso do recibo

> **Decisão:** opção B, guardar só o código derivado da chave (03/11/2026). Está nas RN15 e RN25.

A RN15 descarta o CPF. A chave de acesso (44 dígitos) é o que identifica cada nota fiscal. Sem ela, o sistema não consegue saber se **o mesmo recibo foi enviado duas vezes**, o que contaria o mesmo gasto duas vezes no gasto do mês. A chave não traz o CPF, mas, junto com a conta da pessoa, mostra onde e quando ela comprou. Por isso é tratada como dado pessoal (LGPD).

| Opção | Como funciona | Detecta repetição? | LGPD |
| --- | --- | --- | --- |
| A. Guardar a chave | Salva a chave como está, só para detectar repetição, e apaga junto com a conta | Sim, exata | Exige finalidade declarada no consentimento. Quem tiver acesso ao banco pode consultar a nota na Sefaz |
| B. Guardar só um código derivado da chave (escolhida) | A chave é lida, usada na hora e descartada. O banco guarda só um código gerado a partir dela com uma chave secreta do sistema (HMAC-SHA256), que não permite recuperar a chave original | Sim, exata | Pseudonimização (LGPD, art. 13, § 4º). Continua sendo dado pessoal, mas sem a chave no banco não dá para consultar a nota |
| C. Comparar dados da compra | Não guarda a chave. Detecta repetição pela combinação de CNPJ, data e hora e valor total, também guardada como código derivado | Quase sempre. Pode errar em compras iguais no mesmo minuto | Guarda menos dado, mas a detecção é aproximada |
| D. Guardar por pouco tempo | Guarda a chave só até a revisão e depois troca pelo código da opção B | Sim | Igual à B depois da revisão |

Em todas as opções, a imagem do documento não é guardada depois da leitura, e os dados são apagados quando a pessoa exclui a conta.

### Receitas: a definir

- Quais ingredientes básicos (sal, água, óleo) contam como sempre disponíveis e não entram na contagem da RN28.
- De onde vêm as substituições de ingrediente da RN28: da própria receita, de outros ingredientes do mesmo `Alimento` ou de uma tabela da equipe.
- O que conta como "recibos recentes" na RN21 (por exemplo, os últimos 30 dias).

### Fonte de receitas

> **Decisão (05/11/2026, Paulo Vitor):** a base de receitas vem de dois datasets, o **afrodite.json** (português) e uma amostra do **RecipeNLG** (inglês). Ela substitui a extração do TudoGostoso, decidida em 03/11/2026. Ver [decisoes.md](../decisoes.md).

| Dataset | Idioma | Receitas | Link por receita | Licença |
| --- | --- | --- | --- | --- |
| [afrodite.json](https://github.com/adrianosferreira/afrodite.json) | Português, pratos brasileiros | 8.183 | Não | Não declarada. O repositório diz que os dados foram obtidos por um web crawler, sem informar o site |
| [RecipeNLG](https://recipenlg.cs.put.poznan.pl/) (cópia completa no [Hugging Face](https://huggingface.co/datasets/SandhyaKilari/RecipeNLG_dataset)) | Inglês | cerca de 2,2 milhões; a versão 1 usa uma amostra | Sim (`link`) | Uso não comercial em pesquisa e ensino, pelos termos do dataset original (a conferir) |

Riscos e limites:

- **afrodite.json:** sem licença e com origem desconhecida. É usado só para fins acadêmicos, e a citação diz que a receita vem do dataset, sem a página original.
- **RecipeNLG:** em inglês. A pergunta em português recupera receitas em inglês pela busca semântica entre idiomas, e a resposta é sempre em português. A correspondência de ingredientes (RN28) vai precisar casar `Alimento` em português com ingredientes em inglês.
- **RN26 sem fonte:** a busca sob demanda dependia do TudoGostoso. Com datasets estáticos, ela ficou **a definir**. **Revisto em 11/12/2026 (spec 186):** a fonte passa a ser a lista de sites de receitas da #179.

A **base inicial de receitas** do RAG sai desses datasets, depois da curadoria (receitas sem ingredientes ou sem modo de preparo saem). Separado dela, o projeto mantém um **conjunto de perguntas com gabarito** para medir a recuperação e comparar LLM × RAG (semana 3).

### Fora do MVP

| Funcionalidade | Regra prevista | Origem |
| --- | --- | --- |
| Informação nutricional estimada por receita | Calorias e nutrientes de uma receita ou porção são estimados a partir da TACO por cálculo determinístico, nunca pelo LLM (RN01, RN12), e a resposta deixa claro que é uma estimativa | Decisão da equipe, 03/11/2026 (fluxo F14) |
| Leitura de PDF e HEIC | O worker lê fotos JPG e PNG; PDF é aceito na entrada, mas ainda não é lido (#94) | Entrega da semana 5 |

## 6. Organização do código

A arquitetura (monolito modular, processos, componentes) e a organização das pastas estão na [visão geral da arquitetura](visao-geral.md). A regra que vale para todos os contextos: a camada `dominio` não importa nada de `infraestrutura`, de frameworks nem de LLM. Isso mantém as regras de negócio testáveis sem banco e sem chamadas de API.
