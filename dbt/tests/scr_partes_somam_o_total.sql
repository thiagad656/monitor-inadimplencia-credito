-- Os valores de cada linha são coerentes entre si, como manda a metodologia do BCB?
--   1. as seis faixas a_vencer_* somam a carteira_a_vencer;
--   2. as duas faixas vencido_* somam a carteira_vencida;
--   3. a carteira inadimplida não passa da carteira ativa.
--
-- As três regras são exatas, sem tolerância. A quarta (a vencer + vencida = ativa) não fecha na própria
-- fonte e tem limite de aviso e de erro: ver diferenca_carteira_ativa no _modelos.yml e a ADR-008.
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
        count(*) filter (where carteira_inadimplencia > carteira_ativa) as inadimplida_maior_que_ativa
    from {{ ref('stg_scr_data') }}
    group by data_base

)

select *
from por_mes
where a_vencer_nao_fecha > 0
    or vencida_nao_fecha > 0
    or inadimplida_maior_que_ativa > 0
