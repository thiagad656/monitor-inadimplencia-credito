-- Cada série tem um valor só por período?
--
-- Uma data repetida duplicaria o mês em qualquer join. O risco maior é na série 432, que vem do BCB em
-- dois arquivos: se as janelas se sobrepusessem, os dias em comum entrariam duas vezes.
--
-- Devolve cada período repetido. Sem linhas, o teste passa.

select
    codigo_sgs,
    data_base,
    count(*) as vezes
from {{ ref('stg_sgs') }}
group by all
having count(*) > 1
