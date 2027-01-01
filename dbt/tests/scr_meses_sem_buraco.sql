-- A série é mensal, sem mês faltando, e cada linha está na pasta do ano certo?
--
-- Um mês ausente deslocaria as defasagens do modelo: "6 meses antes" viraria 7 sem ninguém notar.
-- Devolve uma linha por problema. Sem linhas, o teste passa.

with meses as (

    select
        data_base,
        ano,
        lag(data_base) over (order by data_base) as mes_anterior
    from (select distinct data_base, ano from {{ ref('stg_scr_data') }})

)

select *
from meses
where data_base <> last_day(data_base)
    or year(data_base) <> ano
    or date_diff('month', mes_anterior, data_base) <> 1  -- no primeiro mês é nulo, e passa
