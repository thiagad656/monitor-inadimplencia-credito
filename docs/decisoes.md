# Registro de decisões (ADRs)

Formato curto: contexto → decisão → consequências. Decisões não são apagadas; quando mudam, entra uma
nova ADR que substitui a anterior.

---

## ADR-001: Versão 2 do SCR.data como fonte principal

- **Data:** 2026-11-10
- **Contexto:** o BCB mantém duas versões. A V1 (`planilha_{ANO}.zip`) **parou na data-base
  jun/2025**. A V2 (`scrdata_{ANO}.zip`) é a versão atualizada, tem outro leiaute (`segmento` no
  lugar de `tcb`/`sr`, `cnae_ocupacao`, `submodalidade`, faixas de vencido separadas) e uma nova
  definição de ativo problemático a partir de jan/2025.
- **Decisão:** usar a V2 como fonte principal. Na primeira ingestão completa, verificar o primeiro
  ano disponível na V2 (`--desde 2012`; os anos não publicados aparecem como `indisponivel` no log).
  Se a V2 não cobrir o histórico desde 2012, ingerir também a V1 (`--versao 1`) e harmonizar no dbt,
  com uma ADR própria.
- **Consequências:** a ingestão suporta as duas versões, com colunas obrigatórias por versão. O
  conjunto da V1 é mínimo e precisa ser confirmado na primeira carga.

## ADR-002: Camada bruta só com texto

- **Data:** 2026-11-10
- **Contexto:** a fonte usa formatos que precisam de regra explícita, como `<= 15` em contagens e,
  possivelmente, vírgula decimal e campos vazios. Converter na ingestão esconderia essas regras num
  script Python que o dbt não testa.
- **Decisão:** `data/raw/parquet` guarda **todas as colunas como `string`**, exatamente como vieram,
  mais as colunas de linhagem (`_versao_scrdata`, `_arquivo_zip`, `_arquivo_csv`, `_zip_sha256`,
  `_ingerido_em`). Toda conversão de tipo acontece no `staging` do dbt, com testes.
- **Consequências:** a camada bruta pode ser reconstruída a partir dos ZIPs a qualquer momento, e
  cada regra de limpeza fica visível e versionada em SQL.

## ADR-003: Idempotência por impressão digital do ZIP e CRC de cada CSV

- **Data:** 2026-11-10
- **Contexto:** o BCB republica arquivos de anos anteriores. O projeto anterior (Lending Club)
  tinha carga não idempotente.
- **Decisão:**
  1. Antes de baixar, um HEAD compara ETag, Last-Modified e tamanho com o manifesto.
  2. Se algo mudou, o arquivo é baixado e comparado por SHA-256. ZIPs são guardados com o hash no nome
     e **nunca sobrescritos**, então as versões antigas ficam como histórico.
  3. Cada mês só é reescrito se o CRC32 do CSV (lido do índice do ZIP) mudou.
  4. A escrita é atômica: arquivo temporário seguido de `os.replace`.
- **Consequências:** rodar duas vezes não muda nada; uma republicação reescreve só os meses
  alterados. O custo é o disco, porque as versões antigas dos ZIPs ficam guardadas.

## ADR-004: DuckDB como motor principal e BigQuery como opcional

- **Data:** 2026-11-10
- **Contexto:** a série completa tem dezenas de milhões de linhas. O sandbox do BigQuery tem limite
  de armazenamento e expiração de tabelas. O CI do GitHub Actions não deve depender de credenciais
  nem baixar gigabytes a cada push.
- **Decisão:** usar `dbt-duckdb` lendo o Parquet da camada bruta, no desenvolvimento e no CI. No CI,
  os testes do dbt rodam sobre uma **amostra pequena versionada** (fixture), não sobre a base inteira.
  O BigQuery fica como segundo `target` no `profiles.yml`, para demonstrar portabilidade, se der tempo.
- **Consequências:** o pipeline é reproduzível localmente sem custo. Fica uma decisão pendente sobre
  como o Power BI lê os marts (exportar Parquet/CSV dos marts ou conectar ao BigQuery).

## ADR-005: Power BI no formato de projeto (.pbip)

- **Data:** 2026-11-10
- **Decisão:** salvar o relatório como Power BI Project (`.pbip`). O modelo semântico fica em texto
  (TMDL) e é versionável no Git, ao contrário do `.pbix` binário.

## ADR-006: Selic efetiva (SGS 4189) no modelo, meta (SGS 432) como referência

- **Data:** 2026-12-20
- **Contexto:** o modelo compara inadimplência e Selic mês a mês. Há duas séries candidatas: a
  Selic efetiva e a Selic meta definida pelo Copom.
- **Decisão:** usar a Selic efetiva (4189). Escolhi a efetiva porque ela representa o custo real do
  dinheiro, não só a meta divulgada pelo Banco Central. Além disso, ela é mensal, como as outras
  séries do projeto, e mede o mês inteiro; a meta só muda nas reuniões do Copom, em degraus, e um
  mesmo mês pode ter duas metas.
- **Alternativa descartada:** Selic meta (432) no modelo. Ela continua no dashboard como referência,
  por exemplo marcando as decisões do Copom, para o público reconhecer o número do noticiário.
- **Consequências:** o modelo usa um valor por mês sem precisar de média artificial. O dashboard
  mostra duas taxas próximas, mas diferentes, e isso precisa estar explicado na legenda.
