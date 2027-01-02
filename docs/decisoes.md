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
- **Nota (2027-01-01):** o exemplo `<= 15` do contexto vem da metodologia da V1. Na V2, usada no projeto
  (ADR-007), ele não aparece; o que aparece é `-1`, sem explicação oficial. A decisão não muda.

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

## ADR-007: Só a Versão 2 do SCR.data, a partir de julho de 2012

- **Data:** 2026-12-26
- **Contexto:** a ADR-001 previa ingerir também a V1 se a V2 não cobrisse o histórico desde 2012.
  Os arquivos mostraram que a V2 começa em jul/2012 e que a V1 tem dados desde jan/2012. As duas
  versões têm leiautes e definições diferentes. Emendar as duas poderia criar um degrau artificial
  em jul/2012 e levar à conclusão errada de que a inadimplência mudou de repente.
- **Decisão:** usar somente a V2, com a série a partir de jul/2012. Esta ADR substitui o trecho da
  ADR-001 sobre completar o histórico com a V1. A janela segue a definida no `HYPOTHESES.md`, que
  começa no primeiro mês da V2.
- **Alternativa descartada:** completar jan a jun/2012 com a V1 e harmonizar no dbt.
- **Consequências:** a série perde 6 meses de histórico, mas toda ela vem de uma única fonte, sem
  emenda entre versões. As quebras que existem dentro da própria V2 continuam (limite de R$ 200 a
  partir de jun/2016 e ativo problemático a partir de jan/2025) e seguem listadas nas limitações.

## ADR-008: Limites de aviso e de erro para a diferença na carteira ativa

- **Data:** 2027-01-02
- **Contexto:** a metodologia da V2 define `carteira_ativa` como `carteira_a_vencer` + `carteira_vencida`.
  Nos arquivos do BCB, essa conta não fecha em 25.324 das 44.013.161 linhas, todas até dez/2016, menos
  uma de dez/2024. A carteira ativa publicada é sempre a menor das duas. No pior mês (abr/2016), a
  diferença soma 0,0023% da carteira.
- **Não é arredondamento:** com duas casas decimais, três valores arredondados explicam no máximo 1,5
  centavo por linha. Só 12 das 25.324 linhas cabem nisso; a diferença mediana é de R$ 5.269,54 e a maior,
  de R$ 20,7 milhões. A origem é outra, e a metodologia não a explica. A causa fica em aberto.
- **Decisão:** manter a `carteira_ativa` como o BCB publica e testar a diferença de cada mês, em % da
  carteira do mês, com dois limites: **aviso acima de 0,005%** e **erro acima de 0,01%**.
- **Como os limites foram escolhidos:** **depois** de ver a diferença, não antes. São cerca de 2 e 4 vezes
  o pior mês. Não há tolerância oficial do BCB para essa conta; é uma escolha do projeto. Os limites servem
  para notar se uma republicação piorar a diferença, não para provar que os dados estão certos.
- **Alternativas descartadas:** tolerância zero, que falharia sempre por um problema da fonte; limite em
  reais, que perde o sentido conforme a carteira cresce; recalcular a carteira ativa, que trocaria a
  métrica oficial por uma própria.
- **Consequências:** no `dbt build`, o aviso aparece como `WARN` e não para nada; o erro faz o comando
  falhar e impede a criação dos modelos que dependem deste. Se um deles aparecer, a causa é investigada;
  o limite não é aumentado para o teste passar. O teste olha o mês inteiro: em recortes menores a diferença pesa mais, até 0,31% da carteira no pior caso de PF por
  submodalidade (nov/2015). Mesmo aí, usar a soma das partes levaria uma inadimplência de 5,00% a 4,98%.
- **Não confundir** com a tolerância de 0,2 p.p. da conciliação com a série SGS 21084, que foi definida
  antes de rodar o teste e está no dicionário de métricas.
