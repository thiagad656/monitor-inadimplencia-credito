-- Os valores respeitam o que cada série pode ser?
--   1. inadimplência e desocupação são partes de um todo: ficam entre 0 e 100%;
--   2. a Selic, efetiva ou meta, é maior que zero;
--   3. a inadimplência total é uma média ponderada de PF e PJ, então fica entre as duas em todo mês.
--
-- Pega ponto decimal perdido (4.25 lido como 425) e série baixada com o código errado.
-- Devolve uma linha por série e regra, só com contagens: nenhum valor de inadimplência aparece.
-- Sem linhas, o teste passa.

select
    serie,
    'fora da faixa possível' as problema,
    count(*) as periodos
from {{ ref('stg_sgs') }}
where (serie like 'inadimplencia%' or serie = 'desocupacao') and valor_pct not between 0 and 100
    or serie like 'selic%' and valor_pct <= 0
group by serie

union all

select
    'inadimplencia_total',
    'fora do intervalo entre PF e PJ',
    count(*)
from {{ ref('stg_sgs') }} as total
inner join {{ ref('stg_sgs') }} as pf on pf.data_base = total.data_base and pf.serie = 'inadimplencia_pf'
inner join {{ ref('stg_sgs') }} as pj on pj.data_base = total.data_base and pj.serie = 'inadimplencia_pj'
where total.serie = 'inadimplencia_total'
    and total.valor_pct not between least(pf.valor_pct, pj.valor_pct) and greatest(pf.valor_pct, pj.valor_pct)
having count(*) > 0
