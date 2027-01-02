-- Os textos da fonte têm exatamente o formato que a conversão do staging supõe?
--
-- Por que existe: o cast só reclama do que não consegue converter. '10.999' converte, mas é
-- arredondado para 11.00 sem aviso. E o filtro de parciais depende de a marca ser "sim" ou "não".
--
-- Devolve uma linha por série com problema, só com contagens. Sem linhas, o teste passa.

with contagem as (

    select
        _codigo_sgs,
        -- dia/mês/ano, sempre com dois, dois e quatro dígitos
        count(*) filter (where regexp_full_match(data, '[0-9]{2}/[0-9]{2}/[0-9]{4}') is not true) as data_fora,
        -- ponto decimal e no máximo duas casas; o sinal é aceito porque o IPCA pode ser negativo
        count(*) filter (where regexp_full_match(valor, '-?[0-9]+([.][0-9]{1,2})?') is not true) as valor_fora,
        count(*) filter (where (_parcial in ('sim', 'não')) is not true) as parcial_fora
    from {{ source('bruto', 'sgs') }}
    group by _codigo_sgs

)

select *
from contagem
where data_fora > 0
    or valor_fora > 0
    or parcial_fora > 0
