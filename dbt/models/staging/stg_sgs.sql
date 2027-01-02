-- Séries do SGS tratadas: uma linha por série e período encerrado, com tipos certos.
-- Aqui não se junta com o SCR.data, não se calcula variação nem defasagem; isso fica para as camadas seguintes.
--
-- cast e strptime, e nunca try_cast: se um valor não puder ser convertido, a consulta para com erro.

with bruto as (

    select * from {{ source('bruto', 'sgs') }}

),

-- Nome curto e frequência de cada código, para as consultas não dependerem de números decorados.
catalogo as (

    select *
    from (
        values
            (4189, 'selic_mes', 'mensal'),
            (13522, 'ipca_12m', 'mensal'),
            (24369, 'desocupacao', 'mensal'),
            (21082, 'inadimplencia_total', 'mensal'),
            (21083, 'inadimplencia_pj', 'mensal'),
            (21084, 'inadimplencia_pf', 'mensal'),
            (21112, 'inadimplencia_pf_livres', 'mensal'),
            (432, 'selic_meta', 'diaria')
    ) as t (codigo_sgs, serie, frequencia)

),

convertido as (

    select
        cast(_codigo_sgs as integer) as codigo_sgs,
        -- O SGS escreve dia/mês/ano. O formato vai explícito para 01/10 nunca ser lido como 10 de janeiro.
        cast(strptime(data, '%d/%m/%Y') as date) as data_sgs,
        -- decimal, como no SCR.data: guarda o número exatamente como foi publicado
        cast(valor as decimal(18, 2)) as valor_pct,
        _arquivo_json,
        _json_sha256,
        _baixado_em
    from bruto
    -- Período que não tinha terminado no dia do download tem valor provisório, ou é data futura (série 432).
    -- "is distinct from" mantém uma linha sem marca, para o teste de formato acusar em vez de ela sumir.
    where _parcial is distinct from 'sim'

),

tratado as (

    select
        codigo_sgs,
        catalogo.serie,
        catalogo.frequencia,

        -- Último dia do período, como no SCR.data. O SGS marca outubro como 01/10 e o SCR.data, como 31/10:
        -- sem isto, um join entre os dois não acharia nenhum mês em comum, e não daria erro.
        case catalogo.frequencia
            when 'mensal' then last_day(convertido.data_sgs)
            when 'diaria' then convertido.data_sgs
        end as data_base,

        convertido.valor_pct,

        -- linhagem: a data como o SGS publica e o arquivo de onde a linha saiu
        convertido.data_sgs,
        convertido._arquivo_json,
        convertido._json_sha256,
        convertido._baixado_em

    from convertido
    -- left join: um código fora do catálogo continua na tabela, sem nome, e os testes acusam
    left join catalogo using (codigo_sgs)

)

select * from tratado
