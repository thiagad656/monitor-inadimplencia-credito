-- Cada combinação de mês e recortes aparece uma vez só?
--
-- Uma linha repetida contaria a mesma carteira duas vezes. Também garante que arrumar os nomes de
-- submodalidade não juntou duas categorias diferentes.
--
-- Devolve cada combinação repetida. Sem linhas, o teste passa.

select
    data_base, uf, segmento, cliente, cnae_ocupacao, porte,
    modalidade, submodalidade, origem, indexador,
    count(*) as vezes
from {{ ref('stg_scr_data') }}
group by all
having count(*) > 1
