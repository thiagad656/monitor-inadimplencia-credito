-- Os textos da fonte têm exatamente o formato que a conversão do staging supõe?
--
-- Por que existe: o cast só reclama do que não consegue converter. '10,999' converte, mas é
-- arredondado para 11.00 sem aviso. Este teste olha o texto original e pega esses casos.
--
-- Devolve uma linha por coluna com problema. Sem linhas, o teste passa.

{% set colunas_em_reais = [
    'a_vencer_ate_90_dias', 'a_vencer_de_91_ate_360_dias', 'a_vencer_de_361_ate_1080_dias',
    'a_vencer_de_1081_ate_1800_dias', 'a_vencer_de_1801_ate_5400_dias', 'a_vencer_acima_de_5400_dias',
    'carteira_a_vencer', 'vencido_de_15_ate_90_dias', 'vencido_acima_de_90_dias', 'carteira_vencida',
    'carteira_ativa', 'carteira_inadimplencia', 'ativo_problematico'
] %}

with contagem as (

    select
        -- número de operações: -1 ou um inteiro positivo, sem zero à esquerda
        count(*) filter (
            where regexp_full_match(numero_de_operacoes, '-1|[1-9][0-9]*') is not true
        ) as numero_de_operacoes
        -- valores em reais: dígitos, vírgula e duas casas; sem sinal e sem ponto de milhar
        {% for coluna in colunas_em_reais %}
        , count(*) filter (where regexp_full_match({{ coluna }}, '[0-9]+,[0-9]{2}') is not true) as {{ coluna }}
        {% endfor %}
    from {{ source('bruto', 'scr_data') }}

)

select coluna, linhas_fora_do_formato
from (unpivot contagem on * into name coluna value linhas_fora_do_formato)
where linhas_fora_do_formato > 0
