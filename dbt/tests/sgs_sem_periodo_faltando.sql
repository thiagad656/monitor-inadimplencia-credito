-- Todas as séries estão aqui, começam quando deveriam e não têm mês (ou dia, na 432) faltando?
--
-- Um mês ausente deslocaria as defasagens do modelo: "6 meses antes" viraria 7 sem ninguém notar.
--
-- O início esperado é o primeiro período que a API do BCB entrega (na 432, o que a ingestão pede).
-- Se uma série encurtar, perde-se histórico, e o teste acusa.
--
-- Devolve uma linha por problema. Sem linhas, o teste passa.

{% set inicio_esperado = {
    4189: '1986-08-01', 13522: '1980-12-01', 24369: '2012-03-01', 21082: '2011-03-01',
    21083: '2011-03-01', 21084: '2011-03-01', 21112: '2011-03-01', 432: '2012-01-01'
} %}

with esperado as (

    select *
    from (
        values
        {% for codigo, inicio in inicio_esperado.items() %}
            ({{ codigo }}, date '{{ inicio }}'){{ ',' if not loop.last }}
        {% endfor %}
    ) as t (codigo_sgs, inicio)

),

periodos as (

    select
        codigo_sgs,
        frequencia,
        data_sgs,
        lag(data_sgs) over (partition by codigo_sgs order by data_sgs) as anterior
    from {{ ref('stg_sgs') }}

)

select
    codigo_sgs,
    min(data_sgs) as data_do_problema,
    'série ausente ou com outro início' as problema
from esperado
left join periodos using (codigo_sgs)
group by codigo_sgs, inicio
having min(data_sgs) is distinct from inicio

union all

select
    codigo_sgs,
    data_sgs,
    'período faltando ou repetido antes desta data'
from periodos
where case frequencia  -- na primeira data, "anterior" é nulo, e passa
    when 'mensal' then date_diff('month', anterior, data_sgs) <> 1
    when 'diaria' then date_diff('day', anterior, data_sgs) <> 1
end
