# Dicionário de métricas

Só entram neste projeto métricas com definição oficial publicada. Cada linha cita a fonte.
Se uma métrica precisar de uma definição própria, ela fica marcada como **derivada**, com a fórmula
e a justificativa.

Fonte principal: **Metodologia do SCR.data, Versão 2**:
<https://www.bcb.gov.br/pda/desig/metodologia_versao2.pdf>

## Métricas do SCR.data

| Métrica | Coluna(s) | Definição oficial (resumo) | Tipo |
|---|---|---|---|
| Carteira ativa | `carteira_ativa` | `carteira_a_vencer` + `carteira_vencida`, nas modalidades 01 a 13 do leiaute do doc. 3040 | oficial |
| Carteira a vencer | `carteira_a_vencer` | soma das seis faixas `a_vencer_*` (de até 90 dias até acima de 5.400 dias) | oficial |
| Carteira vencida | `carteira_vencida` | `vencido_de_15_ate_90_dias` + `vencido_acima_de_90_dias` | oficial |
| Carteira inadimplida | `carteira_inadimplencia` | carteira (a vencer + vencida) das operações com pelo menos uma parcela vencida há mais de 90 dias | oficial |
| **Inadimplência** | Σ `carteira_inadimplencia` / Σ `carteira_ativa` | carteira com parcela vencida há mais de 90 dias ÷ carteira total | oficial (**métrica principal**) |
| Ativo problemático | Σ `ativo_problematico` / Σ `carteira_ativa` | operações vencidas há mais de 90 dias + operações com indícios de que a obrigação não será integralmente honrada. **A partir de jan/2025**, só operações que a IF classifica como ativo problemático (característica especial 19) | oficial (**secundária**: tem quebra em 2025) |
| Número de operações | `numero_de_operacoes` | quantidade de operações no recorte; `-1` indica quantidade não informada | oficial |

### Regras de agregação

- **Taxas são sempre razão das somas:** `SUM(carteira_inadimplencia) / SUM(carteira_ativa)` no nível
  do recorte. **Nunca** se faz a média de taxas já calculadas, porque isso dá o mesmo peso a recortes
  de R$ 1 mil e de R$ 1 bi.
- **Unidade das taxas:** proporção (0–1) nos modelos e percentual com 1 casa decimal na exibição.
  Variações são reportadas em **pontos percentuais (p.p.)**, não em "%".
- **Valores monetários:** exibidos em R$ bilhões com no máximo 1 casa decimal. A precisão exibida
  nunca é maior que a incerteza.
- **`-1` em `numero_de_operacoes`:** vira nulo em `numero_de_operacoes_num`, com a flag
  `operacoes_nao_informadas = true`. Não se imputa nenhum valor. Aparece em 27,4% das linhas da V2
  (jul/2012 a out/2026). A metodologia da V2 não explica o código; sigilo é só hipótese, já que valores
  de 1 a 15 aparecem normalmente. A regra anterior, `<= 15`, era da metodologia da V1 e não ocorre na
  V2 (corrigido em 2027-01-01).

## Séries complementares (SGS/BCB)

> Confira cada código no [SGS](https://www3.bcb.gov.br/sgspub/) antes da ingestão e atualize esta tabela.

| Série | Código SGS | Uso | Status |
|---|---|---|---|
| Inadimplência da carteira de crédito, PF, total | 21084 | conciliação com o SCR.data | ✅ conferido no portal de dados abertos |
| Inadimplência da carteira de crédito, PJ, total | 21083 | conciliação | ✅ conferido |
| Inadimplência da carteira de crédito, total | 21082 | conciliação | ✅ conferido |
| Inadimplência, recursos livres, PF | 21112 | análise de sensibilidade | ✅ conferido |
| Selic acumulada no mês, anualizada (base 252) | 4189 | variável explicativa | ✅ conferido no portal de dados abertos |
| IPCA acumulado em 12 meses | 13522 | controle | ✅ conferido |
| Taxa de desocupação (PNAD Contínua) | 24369 | controle | ✅ conferido |

### Prazos de divulgação e defasagens

Registrado em 2026-12-24. O prazo é o **típico**, contado a partir do fim do mês de referência; a data
exata varia de mês para mês.

| Série | Código SGS | O que o número cobre | Prazo típico de divulgação | Costuma ser revisada? |
|---|---|---|---|---|
| Selic acumulada no mês, anualizada | 4189 | o mês inteiro | 1º dia útil do mês seguinte (⏳ dedução, sem data oficial encontrada) | ⏳ conferir |
| IPCA acumulado em 12 meses | 13522 | os 12 meses até o mês de referência | 2ª semana do mês seguinte (por volta dos dias 9 a 12) | ⏳ conferir |
| Taxa de desocupação (PNAD Contínua) | 24369 | média móvel de 3 meses, terminando no mês de referência | última semana do mês seguinte (por volta dos dias 27 a 29) | ⏳ conferir |

**Regra do backtest:** em cada mês simulado, o modelo só usa dados cujo mês de referência já terminou
e cuja data de publicação já tinha passado naquela data simulada.

Folga da taxa de desocupação (24369): simulando sempre o fim do mês, o backtest usa o dado de 2 meses antes. A folga de 2 meses evita que o backtest use dados que ainda não existiam na data simulada. O prazo típico de divulgação é de cerca de 30 dias, e a ficha do SGS fala em cerca de 50, mas atrasos podem acontecer; com a folga, o resultado fica mais fiel ao que o modelo conseguiria na vida real.

**Na ingestão:** cada valor é gravado com o mês de referência e a data do download. Se o download
aconteceu antes do fim do mês de referência, o valor é parcial e não entra no modelo.

### Conciliação SCR.data × SGS 21084

As duas séries vêm do SCR, mas **a metodologia do SCR.data avisa que os números podem divergir de
outras publicações do BCB**. O teste de conciliação no dbt compara a inadimplência PF total
calculada a partir do SCR.data com a série 21084, mês a mês, e **falha se a diferença absoluta passar
de 0,2 p.p.**. A tolerância é definida e justificada aqui **antes** de rodar o teste pela
primeira vez:

- Tolerância: 0,2 p.p. (definida em 2026-12-24, antes de rodar o teste)
- Justificativa: 0,2 é um equilíbrio entre um limite frouxo, que deixaria passar erro de cálculo, e um
  limite apertado demais, que reprovaria por arredondamentos e pequenas variações de metodologia.
- Se o teste falhar, a causa é investigada; o limite não é aumentado para o teste passar.
