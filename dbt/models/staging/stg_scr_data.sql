-- SCR.data tratado: as mesmas linhas da camada bruta, agora com tipos certos.
-- Aqui não se filtra, não se soma e não se calcula taxa; isso fica para as camadas seguintes.
--
-- cast, e nunca try_cast: se um valor não puder ser convertido, o cast para com erro.
-- O try_cast trocaria o valor por nulo sem avisar, e a soma sairia menor.

with bruto as (

    select * from {{ source('bruto', 'scr_data') }}

),

tratado as (

    select
        -- mês de referência (sempre o último dia do mês)
        cast(data_base as date) as data_base,
        cast(ano as integer) as ano,

        -- recortes: juntos, identificam uma linha em cada mês
        uf,
        segmento,
        cliente,
        cnae_ocupacao,
        porte,
        modalidade,
        -- A fonte traz espaço sobrando no fim de alguns nomes e, em um deles, um caractere
        -- invisível (código 150) no lugar do hífen. Os dois fariam um filtro ou join falhar calado.
        trim(replace(submodalidade, chr(150), '-')) as submodalidade,
        origem,
        indexador,

        -- -1 é "não informado", não é quantidade. Somado como número, diminuiria o total.
        case
            when numero_de_operacoes = '-1' then null
            else cast(numero_de_operacoes as bigint)
        end as numero_de_operacoes_num,
        numero_de_operacoes = '-1' as operacoes_nao_informadas,

        -- valores em reais: '2916,41' vira 2916.41
        -- decimal guarda os centavos exatos; float acumularia erro na soma de milhões de linhas
        cast(replace(a_vencer_ate_90_dias, ',', '.') as decimal(18, 2)) as a_vencer_ate_90_dias,
        cast(replace(a_vencer_de_91_ate_360_dias, ',', '.') as decimal(18, 2)) as a_vencer_de_91_ate_360_dias,
        cast(replace(a_vencer_de_361_ate_1080_dias, ',', '.') as decimal(18, 2)) as a_vencer_de_361_ate_1080_dias,
        cast(replace(a_vencer_de_1081_ate_1800_dias, ',', '.') as decimal(18, 2)) as a_vencer_de_1081_ate_1800_dias,
        cast(replace(a_vencer_de_1801_ate_5400_dias, ',', '.') as decimal(18, 2)) as a_vencer_de_1801_ate_5400_dias,
        cast(replace(a_vencer_acima_de_5400_dias, ',', '.') as decimal(18, 2)) as a_vencer_acima_de_5400_dias,
        cast(replace(carteira_a_vencer, ',', '.') as decimal(18, 2)) as carteira_a_vencer,
        cast(replace(vencido_de_15_ate_90_dias, ',', '.') as decimal(18, 2)) as vencido_de_15_ate_90_dias,
        cast(replace(vencido_acima_de_90_dias, ',', '.') as decimal(18, 2)) as vencido_acima_de_90_dias,
        cast(replace(carteira_vencida, ',', '.') as decimal(18, 2)) as carteira_vencida,
        cast(replace(carteira_ativa, ',', '.') as decimal(18, 2)) as carteira_ativa,
        cast(replace(carteira_inadimplencia, ',', '.') as decimal(18, 2)) as carteira_inadimplencia,
        cast(replace(ativo_problematico, ',', '.') as decimal(18, 2)) as ativo_problematico,

        -- linhagem: de qual arquivo do BCB a linha saiu
        _arquivo_csv,
        _zip_sha256,
        _ingerido_em

    from bruto

)

select * from tratado
