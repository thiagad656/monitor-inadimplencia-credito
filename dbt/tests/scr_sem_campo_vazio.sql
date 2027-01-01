-- Todo recorte está preenchido, sem nulo e sem texto vazio?
--
-- Por que existe: a ingestão guarda campo vazio como '' (texto vazio), que não é nulo. O teste pronto
-- do dbt, not_null, deixaria passar. E accepted_values, nas listas do _modelos.yml, ignora nulos.
-- Os valores em reais e as operações não entram aqui: scr_formato_bruto já cobre os dois casos.
--
-- Devolve uma linha por coluna com problema. Sem linhas, o teste passa.

{% set recortes = ['uf', 'segmento', 'cliente', 'cnae_ocupacao', 'porte', 'modalidade',
                   'submodalidade', 'origem', 'indexador'] %}

with contagem as (

    select
        count(*) filter (where data_base is null) as data_base
        {% for coluna in recortes %}
        , count(*) filter (where coalesce(trim({{ coluna }}), '') = '') as {{ coluna }}
        {% endfor %}
    from {{ ref('stg_scr_data') }}

)

select coluna, linhas_vazias
from (unpivot contagem on * into name coluna value linhas_vazias)
where linhas_vazias > 0
