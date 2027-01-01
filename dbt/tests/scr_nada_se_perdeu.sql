-- O staging tem as mesmas linhas e a mesma carteira ativa que a camada bruta, mês a mês?
--
-- A soma do lado bruto é feita por outro caminho: tira a vírgula e soma centavos inteiros
-- ('2916,41' vira 291641). Se usasse a mesma conta do staging, os dois lados errariam juntos.
--
-- O mês do lado bruto vem do nome do arquivo (scrdata_202610.csv), também para ser independente.
-- Devolve uma linha por mês com diferença. Sem linhas, o teste passa.

with bruto as (

    select
        regexp_extract(_arquivo_csv, '([0-9]{6})', 1) as mes,
        count(*) as linhas,
        sum(cast(replace(carteira_ativa, ',', '') as bigint)) as centavos
    from {{ source('bruto', 'scr_data') }}
    group by 1

),

tratado as (

    select
        strftime(data_base, '%Y%m') as mes,
        count(*) as linhas,
        cast(sum(carteira_ativa) * 100 as hugeint) as centavos
    from {{ ref('stg_scr_data') }}
    group by 1

)

select
    mes,
    bruto.linhas as linhas_bruto,
    tratado.linhas as linhas_tratado,
    bruto.centavos as centavos_bruto,
    tratado.centavos as centavos_tratado
from bruto
full outer join tratado using (mes)
-- "is distinct from" também acusa o mês que só existe em um dos lados (o outro fica nulo)
where bruto.linhas is distinct from tratado.linhas
    or bruto.centavos is distinct from tratado.centavos
