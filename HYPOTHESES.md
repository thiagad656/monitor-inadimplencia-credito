# Hipóteses pré-registradas

> **Status: registrado em 2026-12-24**, antes de qualquer consulta aos dados de inadimplência.
> O registro vale pelo **hash e pela data do commit**. Depois dele:
> - as seções "Plano de análise" e "Hipóteses" **não são editadas**;
> - mudanças de plano entram em **Desvios do plano**, com data e motivo;
> - o resultado de cada hipótese é **acrescentado** no campo "Resultado".

| Campo | Valor |
|---|---|
| Autor | Thiago da Silva |
| Data do registro | 2026-12-24 |
| Commit do registro | 7368542 (tag `v0-preregistro`) |
| Data de corte dos dados | último mês disponível no SCR.data na data da primeira ingestão completa |

## O que eu já sabia antes de registrar

Este registro não parte do zero. Antes dele, consultei:

- a metodologia do SCR.data (Versão 2): nomes de colunas, categorias de modalidade e de porte/renda;
- o portal de dados abertos (períodos e formatos dos arquivos);
- o conhecimento geral de noticiário: a Selic subiu muito em 2021–2022 e a inadimplência das famílias
  ficou alta em seguida.

**Ainda não abri** os CSVs mensais, a série SGS 21084 nem gráficos de inadimplência por modalidade ou renda.

## Pergunta de negócio

> Em quais modalidades e faixas de renda a inadimplência de Pessoa Física está piorando, e quanto
> da variação acompanha a Selic, com quantos meses de defasagem?

## Plano de análise (fixado antes dos dados)

**Métrica principal.** Inadimplência = Σ `carteira_inadimplencia` / Σ `carteira_ativa`, calculada
para cada recorte como **razão das somas**, nunca média de razões. Definição em
[docs/dicionario_metricas.md](docs/dicionario_metricas.md).

**Janela.** Do primeiro mês disponível na Versão 2 até a data de corte. Os **últimos 24 meses**
ficam separados para validação fora da amostra.

**Variáveis explicativas** (séries do SGS/BCB; códigos conferidos no dicionário):
Selic, taxa de desocupação (PNAD Contínua) e IPCA em 12 meses.

**Passos estatísticos, nesta ordem:**

1. **Estacionariedade:** testes ADF e KPSS em cada série. Se a série não for estacionária, os modelos usam
   primeiras diferenças (Δ inadimplência em pontos percentuais).
2. **Defasagens:** de 0 a 18 meses. O limite é fixo. A escolha dentro dele é feita por BIC, para não
   garimpar a defasagem que "dá certo".
3. **Modelo:** defasagens distribuídas (ARDL):
   `Δinad_t = α + Σₖ βₖ·ΔSelic_{t−k} + Σⱼ γⱼ·Δdesocupação_{t−j} + dummies + ε_t`,
   com erros-padrão robustos a autocorrelação (Newey-West/HAC).
   O efeito de interesse é a soma dos βₖ (efeito acumulado), reportada com IC 95%.
4. **Quebras conhecidas** (dummies definidas antes de ver os dados):
   - jun/2016: o limiar de reporte do SCR caiu de R$ 1.000 para R$ 200;
   - mar/2020 a dez/2021: pandemia, prorrogações e repactuações;
   - jan/2025: mudança no critério de ativo problemático e entrada em vigor da Res. CMN 4.966.
     Se a mudança afeta a inadimplência >90 dias é uma pergunta a testar, não uma premissa.
5. **Comparações múltiplas:** os testes por modalidade × faixa de renda usam correção de
   Benjamini-Hochberg (FDR de 5%).
6. **Critério de "piorando":** inclinação positiva da inadimplência nos últimos 12 meses (regressão
   linear com erros HAC), com IC 95% acima de zero. Recortes com carteira pequena (abaixo do 10º
   percentil de `carteira_ativa`) são reportados, mas não ranqueados.
7. **Previsão simples:** comparada a um modelo ingênuo (último valor e sazonal ingênuo) em backtest
   com origem móvel nos 24 meses separados. Métrica: MAE em p.p. A previsão só é chamada de "útil"
   se o MAE for menor que o do modelo ingênuo.
   Em cada mês simulado, o modelo só usa dados cujo mês de referência já terminou e cuja data de
   publicação já tinha passado naquela data simulada (prazos no dicionário de métricas).

**Linguagem.** Os resultados são **associações** em dados agregados e observacionais. Nenhum
resultado deste projeto sustenta afirmação causal (veja "O que isso não prova" no README).

## Hipóteses

Cada hipótese tem uma previsão mensurável e um critério escrito antes. Em "Resultado" entra uma
destas opções: **Confirmada**, **Refutada** ou **Inconclusiva**, com o número e o IC 95%.

### H1 — A Selic está associada à inadimplência PF agregada, com defasagem

- **Previsão:** a soma dos βₖ (ΔSelic defasada, k = 0..18) é **positiva**. A defasagem de maior
  correlação cruzada fica **entre 6 e 12 meses**.
- **Por que espero isso (2026-12-24):** espero de 6 a 12 meses porque a Selic alta age no médio a longo
  prazo. O juro alto tende a desacelerar a economia, a pessoa pode perder o emprego, a renda cai e ela
  passa a rolar dívida, até deixar de pagar. E só depois de mais de 90 dias de atraso essa dívida conta
  como inadimplente.
- **Confirma se:** a soma dos βₖ for > 0 com IC 95% acima de zero **e** a defasagem de pico estiver
  em [6, 12].
- **Refuta se:** a soma dos βₖ for ≤ 0 com IC 95% abaixo de zero.
- **Inconclusiva se:** o IC 95% contiver zero, ou se o sinal for positivo com pico fora de [6, 12]
  (nesse caso, reportar o sinal e o mês do pico).
- **Resultado:** _(preencher)_

### H2 — Modalidades sem garantia são mais sensíveis do que as com garantia

- **Previsão:** o efeito acumulado da Selic é maior em **cartão de crédito e empréstimo sem
  consignação** do que em **consignado e financiamento imobiliário**.
  O mapeamento exato das categorias fica em `dbt/seeds/` e é commitado antes de rodar o modelo.
- **Por que espero isso (2026-12-24):** quem está no rotativo e renegocia com a Selic mais alta fica com
  uma dívida mais cara; quem tem financiamento com taxa prefixada não é impactado pelo aumento. Além
  disso, a pessoa prioriza a casa, que está alienada, e o consignado é descontado direto da folha.
- **Confirma se:** a diferença entre os efeitos acumulados (sem garantia − com garantia) for > 0
  com IC 95% acima de zero, após a correção de BH.
- **Refuta se:** a diferença for ≤ 0 com IC 95% abaixo de zero.
- **Inconclusiva se:** o IC 95% da diferença contiver zero.
- **Resultado:** _(preencher)_

### H3 — A renda mais baixa tem inadimplência mais alta e é mais sensível à Selic

- **H3a (nível):** a faixa "até 2 salários-mínimos" tem inadimplência maior que a faixa "acima de 10
  salários-mínimos" em **pelo menos 90% dos meses** da janela.
  Confirma com 90% ou mais dos meses; inconclusiva entre 50% e 90%; refuta com 50% ou menos. O
  percentual exato é sempre reportado.
- **H3b (sensibilidade):** o efeito acumulado da Selic na faixa até 2 SM é maior do que na faixa
  acima de 10 SM (IC 95% da diferença acima de zero).
  Refuta se o IC 95% da diferença ficar todo abaixo de zero; inconclusiva se contiver zero.
- **Por que espero isso (2026-12-24):** quem ganha menos já tem o orçamento apertado, com o custo de vida
  comprometendo boa parte da renda. É um cobertor curto: tira de um lugar para cobrir outro. Quem tem
  renda maior tem, em tese, mais folga no orçamento para absorver a alta.
- **Cuidado registrado:** as faixas são nominais em salários-mínimos. A composição de cada faixa
  muda ao longo do tempo, então uma diferença entre faixas não é uma diferença entre as mesmas pessoas.
- **Resultado H3a:** _(preencher)_ · **Resultado H3b:** _(preencher)_

### H4 — O desemprego explica parte, mas não toda, a associação com a Selic

- **Previsão:** ao incluir a taxa de desocupação no modelo de H1, a soma dos βₖ **mantém o sinal
  positivo** e **diminui de magnitude**.
- **Confirma se:** o sinal se mantiver positivo com IC 95% acima de zero e o valor cair em relação
  ao modelo sem desocupação.
- **Refuta se:** com o controle, o IC 95% ficar todo abaixo de zero, **ou** ficar todo acima de zero sem
  que o valor caia em relação ao modelo sem desocupação.
- **Inconclusiva se:** com o controle, o IC 95% contiver zero. A leitura é "não dá para saber": o efeito
  pode ser pequeno demais para medir, ou a associação da H1 pode ser em boa parte ciclo econômico.
- **Principal × secundária (decidido em 2026-12-20):**
  - **Principal (H1, efeito total, sem desemprego no modelo):** a análise principal é o efeito total
    da Selic, porque o banco precisa saber quanto provisionar, e isso dá uma ordem de grandeza da
    perda esperada. Para a provisão, calote é calote, venha da perda de emprego ou da dívida.
  - **Secundária (H4, com desemprego como controle):** busca tirar o desemprego do jogo. O que sobra
    é a associação da Selic pelos outros canais (dívida que se renova, como rotativo e cheque
    especial, e crédito mais apertado), medidos juntos. Espero que seja menor que a principal,
    porque o canal do desemprego foi retirado. A diferença entre as duas dá uma pista de quanto
    passa pelo desemprego.
  - **Limitação:** essa diferença é aproximada, não uma medida do canal, porque o desemprego também
    muda por choques externos à Selic, como a pandemia ou uma crise política.
- **Resultado:** _(preencher)_

### H5 — Uma previsão simples supera o modelo ingênuo

- **Previsão:** o modelo ARDL tem MAE menor que o sazonal ingênuo no backtest de 24 meses, para a
  inadimplência PF agregada, no horizonte de 3 meses.
- **Confirma se:** o MAE do ARDL for menor que o do ingênuo e o teste de Diebold-Mariano tiver p < 0,05.
- **Refuta se:** o MAE do ARDL for maior ou igual ao do ingênuo.
- **Inconclusiva se:** o MAE do ARDL for menor, mas o teste de Diebold-Mariano tiver p ≥ 0,05. Com só 24
  meses de teste, uma diferença pequena pode ser sorte.
- **Resultado:** _(preencher)_

## Fora de escopo (declarado antes)

- Efeito causal da Selic: os dados são agregados e observacionais, sem experimento nem identificação causal.
- Análise por instituição financeira individual ou por tomador.
- Previsão de longo prazo (mais de 6 meses).

## Desvios do plano

| Data | O que mudou | Por quê | Impacto nas conclusões |
|---|---|---|---|
| 2026-12-26 | A H4 passa a ser comparada com a H1 reestimada nos mesmos meses. A H1 principal continua com a série toda. | A série de desocupação (SGS 24369) só começa em mar/2012. Com até 18 meses de defasagem, a H4 perde os primeiros meses, e uma diferença para a H1 poderia vir do período, não do desemprego. | Nenhum resultado tinha sido calculado. O critério "o valor cair" da H4 usa a H1 dos mesmos meses. A conclusão da H1 não muda. |
