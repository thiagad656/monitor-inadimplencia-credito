-- Tirando os parciais, o staging tem as mesmas linhas e os mesmos valores que a camada bruta?
--
-- Compara linha a linha, e por outro caminho: a data volta a ser texto, e o valor bruto vira centésimos
-- inteiros sem passar por cast de decimal ('13.6' vira 1360). Se usasse a mesma conta do staging, os dois
-- lados errariam juntos.
--
-- Devolve uma linha por série com diferença, só com contagens. Sem linhas, o teste passa.

with bruto as (

    select
        _codigo_sgs as codigo,
        data,
        cast(
            split_part(valor, '.', 1) || rpad(split_part(valor, '.', 2), 2, '0') as bigint
        ) as centesimos
    from {{ source('bruto', 'sgs') }}
    where _parcial = 'não'

),

tratado as (

    select
        cast(codigo_sgs as varchar) as codigo,
        strftime(data_sgs, '%d/%m/%Y') as data,
        cast(valor_pct * 100 as bigint) as centesimos
    from {{ ref('stg_sgs') }}

)

select
    codigo,
    count(*) filter (where tratado.centesimos is null) as so_no_bruto,
    count(*) filter (where bruto.centesimos is null) as so_no_staging,
    count(*) filter (where bruto.centesimos <> tratado.centesimos) as valor_diferente
from bruto
full outer join tratado using (codigo, data)
where bruto.centesimos is distinct from tratado.centesimos
group by codigo
