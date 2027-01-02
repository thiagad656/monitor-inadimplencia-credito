-- A soma carteira_a_vencer + carteira_vencida fica perto da carteira_ativa publicada, mês a mês?
--
-- Deveria ser igual, mas na própria fonte não é (ver ADR-008). Por isso há um limite, em % da carteira
-- do mês. É um teste genérico: a conta fica aqui, uma vez só, e o _modelos.yml a usa duas vezes,
-- com um limite de aviso e um de erro.
--
-- abs() antes da soma: sem ele, uma diferença para mais em uma linha esconderia outra para menos.
-- Devolve uma linha por mês acima do limite. Sem linhas, o teste passa.

{% test diferenca_carteira_ativa(model, limite_pct) %}

select
    data_base,
    100 * sum(abs(carteira_a_vencer + carteira_vencida - carteira_ativa)) / sum(carteira_ativa) as diferenca_pct
from {{ model }}
group by data_base
having diferenca_pct > {{ limite_pct }}

{% endtest %}
