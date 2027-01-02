-- Todo período do staging já tinha terminado no dia do download?
--
-- Não usa a marca _parcial: refaz a conta com a data do download. Se a marca da ingestão estivesse
-- errada, o filtro do staging deixaria passar um valor provisório, e este teste pega.
--
-- _baixado_em está em UTC; Brasília é UTC-3 (sem horário de verão desde 2019).
-- Devolve cada período não encerrado. Sem linhas, o teste passa.

select
    codigo_sgs,
    data_base,
    _baixado_em
from {{ ref('stg_sgs') }}
where data_base >= cast(cast(_baixado_em as timestamp) - interval 3 hour as date)
