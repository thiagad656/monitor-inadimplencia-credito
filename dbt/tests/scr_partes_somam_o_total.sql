-- Os valores de cada linha são coerentes entre si, como manda a metodologia do BCB?
--   1. as seis faixas a_vencer_* somam a carteira_a_vencer;
--   2. as duas faixas vencido_* somam a carteira_vencida;
--   3. a carteira inadimplida não passa da carteira ativa;
--   4. carteira_a_vencer + carteira_vencida = carteira_ativa, com tolerância.
--
-- As regras 1 a 3 são exatas. A 4 não fecha na própria fonte em 25.324 linhas, todas até dez/2016, menos
-- uma de dez/2024: a carteira_ativa publicada é menor que a soma. A maior diferença em um mês é
-- de 0,002% da carteira (abr/2016). O staging mantém o valor publicado, e o teste aceita até 0,01%
-- da carteira do mês. Esse limite foi definido em 2027-01-01, depois de ver a diferença.
--
-- Devolve uma linha por mês com problema, só com contagens. Sem linhas, o teste passa.

with por_mes as (

    select
        data_base,
        count(*) filter (
            where a_vencer_ate_90_dias + a_vencer_de_91_ate_360_dias + a_vencer_de_361_ate_1080_dias
                + a_vencer_de_1081_ate_1800_dias + a_vencer_de_1801_ate_5400_dias + a_vencer_acima_de_5400_dias
                <> carteira_a_vencer
        ) as a_vencer_nao_fecha,
        count(*) filter (
            where vencido_de_15_ate_90_dias + vencido_acima_de_90_dias <> carteira_vencida
        ) as vencida_nao_fecha,
        count(*) filter (where carteira_inadimplencia > carteira_ativa) as inadimplida_maior_que_ativa,
        sum(abs(carteira_a_vencer + carteira_vencida - carteira_ativa)) / sum(carteira_ativa)
            as diferenca_relativa_ativa
    from {{ ref('stg_scr_data') }}
    group by data_base

)

select *
from por_mes
where a_vencer_nao_fecha > 0
    or vencida_nao_fecha > 0
    or inadimplida_maior_que_ativa > 0
    or diferenca_relativa_ativa > 0.0001
