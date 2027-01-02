# Monitor de Inadimplência do Crédito no Brasil

Análise estatística da inadimplência do crédito no Brasil a partir do **SCR.data** (Banco Central).
O plano prevê camadas testadas em dbt, modelos de defasagem em Python e dashboard em Power BI.

> **Status:** 🚧 Fase 1 de 5 concluída: hipóteses registradas e dados brutos ingeridos (SCR.data Versão 2, de julho de 2012 a outubro de 2026, e séries do SGS). Fase 2 em andamento: staging do SCR.data e das séries do SGS prontos, com testes de qualidade; próximo passo, a camada intermediária.

---

## ⚠️ Limitações (leia antes dos resultados)

Este projeto mede **associações em dados agregados**. Antes de interpretar qualquer número:

1. **Os dados são agregados, não individuais.** O SCR.data publica somas por recorte (modalidade ×
   UF × porte × …). Não dá para tirar conclusões sobre tomadores individuais (falácia ecológica).
2. **Há quebras de metodologia conhecidas na série:**
   - até mai/2016, entravam operações acima de R$ 1.000; a partir de jun/2016, acima de R$ 200;
   - a partir de jan/2025, o ativo problemático passa a contar só as operações que a instituição
     classifica como tal, e a Res. CMN 4.966 entra em vigor;
   - a Versão 1 do SCR.data não é usada aqui: tem outro leiaute de colunas, e os arquivos vão só até dez/2025 (o portal informa jun/2025).
3. **Número de operações incompleto:** em 27,4% das linhas, `numero_de_operacoes` vem como `-1`, sem
   explicação na metodologia da Versão 2. Aqui vira nulo, com uma coluna de aviso, então totais de
   operações ficam subestimados. A metodologia da Versão 1 também diz que recortes com poucas operações
   são agrupados em "Outros créditos"; a da Versão 2 não confirma isso. Se ainda valer, somas por
   modalidade podem não bater com o total do sistema.
4. **O SCR.data pode divergir de outras publicações do BCB** (por exemplo, a série SGS 21084). A
   conciliação neste projeto usará uma **tolerância declarada**, não igualdade exata
   ([dicionário](docs/dicionario_metricas.md)).
5. **O BCB republica arquivos de anos anteriores.** Todo resultado ficará atrelado a uma data de
   extração, registrada no manifesto de ingestão.
6. **Poder estatístico limitado:** são cerca de 13 anos de dados mensais, com poucos ciclos completos
   de juros. Por isso, espera-se que os intervalos de confiança sejam largos.
7. **As faixas de renda são nominais em salários-mínimos** e a composição de cada faixa muda ao
   longo do tempo.

## Pergunta de negócio

> Em quais modalidades e faixas de renda a inadimplência de Pessoa Física está piorando, e quanto
> da variação acompanha a Selic, com quantos meses de defasagem?

## Resposta curta

Ainda não há resultados. Formato previsto para a fase 4, sempre em faixas e com IC 95%:

> Entre **[X] e [Y] p.p.** (IC 95%) de aumento acumulado na inadimplência PF por ponto de Selic, com
> pico de associação entre **[a] e [b] meses**. Modalidades com tendência de alta nos últimos 12
> meses: **[…]**. Isso é associação, não causa: veja abaixo o que isso não prova.

| Hipótese | Previsão registrada | Resultado |
|---|---|---|
| H1: Selic ↔ inadimplência PF com defasagem | soma dos β > 0; pico entre 6 e 12 meses | _pendente_ |
| H2: modalidades sem garantia mais sensíveis | diferença > 0 | _pendente_ |
| H3: renda baixa com nível e sensibilidade maiores | H3a e H3b | _pendente_ |
| H4: desemprego explica parte da associação | efeito da Selic cai, mas se mantém | _pendente_ |
| H5: previsão melhor que o ingênuo | MAE menor, teste DM | _pendente_ |

As hipóteses foram registradas **antes** de abrir os dados: [HYPOTHESES.md](HYPOTHESES.md)
(commit `7368542`, tag `v0-preregistro`).

## O que isso não prova

- **Não prova que a Selic causa inadimplência.** Juros, emprego, renda e oferta de crédito se movem
  juntos. Os modelos vão controlar algumas dessas variáveis, não todas.
- **Não diz nada sobre um cliente ou uma instituição específicos.**
- **Não é recomendação de política monetária nem de concessão de crédito.**

## Arquitetura planejada

```
BCB SCR.data (ZIP anual)  ─┐
BCB SGS (Selic, IPCA,      ─┤  ingestion/  ──►  data/raw/       (BRUTO: ZIP original + Parquet só-texto
         desocupação)       │                                     + manifesto de linhagem)
                            │
                            └►  dbt/models/staging/      (TRATADO: tipos, nulos)
                                dbt/models/intermediate/
                                dbt/models/marts/        (ANALÍTICO: fatos e dimensões)
                                        │
                     ┌──────────────────┼───────────────────┐
                analysis/ (statsmodels)  powerbi/ (modelo dimensional)  reports/ (memorando, pitch)
```

Os testes de dados ficarão no dbt (nulos, unicidade, valores aceitos, conciliação com o SGS) e rodarão
no GitHub Actions a cada push. Decisões de arquitetura: [docs/decisoes.md](docs/decisoes.md).

## Estrutura planejada

Hoje existem este README, a `LICENSE`, o `HYPOTHESES.md`, a pasta `docs/`, a ingestão do SCR.data e do SGS (`ingestion/` e `tests/`) e o dbt com as fontes e o staging dos dois conjuntos (`dbt/`). O restante entra ao longo das fases.

```
├── HYPOTHESES.md            hipóteses pré-registradas (com data via commit)
├── docs/
│   ├── dicionario_metricas.md   definições oficiais citadas
│   └── decisoes.md              registro de decisões (ADRs)
├── ingestion/               scripts de ingestão → data/raw
├── dbt/                     camadas tratada e analítica + testes de dados
├── analysis/                notebooks e modelos estatísticos
├── powerbi/                 projeto Power BI (.pbip)
├── reports/                 memorando de 1 página, pitch de 5 min (EN)
├── tests/                   testes do código Python
└── .github/workflows/       CI
```

## Como rodar a ingestão

No PowerShell, na raiz do repositório:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python ingestion/ingerir_scr_data.py --desde 2026   # teste com um ano só
.venv\Scripts\python ingestion/ingerir_scr_data.py                # série completa, cerca de 6 GB em disco
.venv\Scripts\python ingestion/ingerir_sgs.py                     # séries do SGS, poucos segundos
.venv\Scripts\python -m pytest                                    # testes, sem internet
```

Os dados vão para `data/raw/`, fora do Git. Só o `manifesto.csv` é versionado.

As séries do SGS ganham a coluna `_parcial`: `sim` quando o período ainda não tinha terminado no dia do
download. Esses valores não entram no modelo ([dicionário](docs/dicionario_metricas.md)).

## Como rodar o dbt

Depois da ingestão, de dentro da pasta `dbt/` (os caminhos dos dados partem dela):

```powershell
.venv\Scripts\python -m pip install -r requirements.txt   # na raiz, só na primeira vez
cd dbt
..\.venv\Scripts\dbt debug   # confere a configuração e a conexão
..\.venv\Scripts\dbt ls --resource-type source   # lista as fontes declaradas
..\.venv\Scripts\dbt build   # cria os modelos e roda todos os testes
```

O dbt lê os Parquets de `data/raw/parquet` direto, sem copiar. O banco fica em `data/monitor.duckdb`,
fora do Git.

Os testes de qualidade ficam em `dbt/tests/`, um arquivo por pergunta, e em `dbt/models/staging/_modelos.yml`.
Se um teste falhar, o `dbt build` termina com erro.

## O que mudou em relação ao meu projeto anterior

| No projeto Lending Club | Neste projeto |
|---|---|
| Fórmula financeira própria | Só métricas oficiais, com definição citada |
| Valores com precisão falsa | Faixas e IC 95% (planejado) |
| Conclusões causais sem teste | Hipóteses pré-registradas e linguagem de associação |
| Carga não idempotente, sem testes de dados | Ingestão idempotente com manifesto e testes no dbt e em CI (planejado) |
| Limitações no fim (ou ausentes) | Limitações no topo |

## Fontes e licença

- **SCR.data:** Banco Central do Brasil, Departamento de Monitoramento do Sistema Financeiro.
  [Portal de dados abertos](https://dadosabertos.bcb.gov.br/dataset/scr_data) ·
  [Metodologia V2](https://www.bcb.gov.br/pda/desig/metodologia_versao2.pdf). Licença **ODbL**:
  bases derivadas publicadas precisam manter atribuição e a mesma licença.
- **Séries temporais:** [SGS/BCB](https://www3.bcb.gov.br/sgspub/).
- Código: licença [MIT](LICENSE).

---
Thiago da Silva · [LinkedIn](https://www.linkedin.com/in/thiago--dasilva/) · [GitHub](https://github.com/thiagad656)