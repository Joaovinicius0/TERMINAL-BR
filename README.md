# BTERM BR — terminal de mercado brasileiro

Um terminal de mercado no estilo Bloomberg, em uma tela só, rodando no seu terminal.

## Abrir

```bash
pip install -e .
btterm
```

(ou, sem instalar: `python -m btterm`)

## A tela

```
┌ faixa, 2 linhas: IBOV · S&P 500 · Nasdaq · VIX · BTC ─────────────────────┐
│                  PTAX · dólar · euro · Brent · ouro                       │
├ ATIVOS · VARIAÇÃO DO DIA ───────────────┬ BRASIL · JUROS, INFLAÇÃO,       │
│   47 ativos, variação do dia e um       │ CÂMBIO E FOCUS                  │
│   mini-gráfico de 6 meses por linha     │   Meta Selic (Copom)            │
├ GRÁFICO DO ATIVO ESCOLHIDO ─────────────┤   Selic efetiva no mês          │
│   fechamentos dos últimos 6 meses       │   IPCA do mês / 12 meses        │
│   desenhados em braille                 │   Dólar PTAX (venda)            │
│                                         │   Focus: o que o mercado        │
│                                         │   espera para o ano que vem     │
├ STATUS DAS FONTES ──────────────────────┴─────────────────────────────────┤
│   o que respondeu, o que falhou e de quando é o último dado               │
└───────────────────────────────────────────────────────────────────────────┘
```

| tecla | o que faz |
|---|---|
| `↑` `↓` (ou `←` `→`, `j` `k`) | troca de ativo; a lista rola e o gráfico grande acompanha |
| `1` `2` `3` `4` `5` `6` | período do gráfico: 1 mês, 3 meses, 6 meses, 1 ano, 2 anos, 5 anos |
| `[` `]` | diminui / aumenta o período um passo |
| `r` | busca tudo de novo agora |
| `q` | sai |

O período escolhido aparece entre `‹ ›` no título do gráfico, e vale também para os
mini-gráficos da lista — o cabeçalho daquela coluna muda junto (`1M`, `6M`, `5A`…). A troca é
instantânea: o programa baixa **5 anos de fechamentos de uma vez** (custa o mesmo que baixar 6
meses, uma requisição por ativo) e recorta na hora, sem ir à rede de novo. O rodapé do gráfico
mostra quanto o ativo andou **naquele período** e em quantos pregões.

As cotações se atualizam sozinhas a cada 30 segundos; os dados do Banco Central, a cada 30 minutos.

**Sobre "tempo real".** Durante o pregão, o terminal usa a cotação do negócio mais recente que
a fonte entrega, e não o fechamento de ontem: a linha ganha um `●` verde e a coluna **DADO DE**
mostra a hora daquela cotação. Mas o Yahoo entrega as cotações da B3 com **cerca de 15 minutos
de atraso** — então o `●` às 10:27 pode ser lido às 10:42. Isso é limite da fonte, não do
programa; cripto e câmbio chegam no minuto. Fora do pregão, a linha mostra o último fechamento,
com a data, sem o `●`.

## De onde vem cada número

**Banco Central do Brasil**, pela biblioteca [`python-bcb`](https://pypi.org/project/python-bcb/):

| dado | série |
|---|---|
| Meta Selic definida pelo Copom | SGS 432 |
| Selic efetiva acumulada no mês | SGS 4390 |
| IPCA do mês | SGS 433 |
| IPCA acumulado em 12 meses | SGS 13522 |
| Dólar PTAX (venda) | SGS 1 |
| Expectativa para o ano que vem (IPCA, Selic, Câmbio, PIB) | Focus / `ExpectativasMercadoAnuais`, base de cálculo 0 |

**Yahoo Finance**, pela biblioteca [`yfinance`](https://pypi.org/project/yfinance/) — 47 ativos,
em 7 grupos, na ordem em que aparecem na lista:

| grupo | o que tem |
|---|---|
| `IDX` índice | `^BVSP` (Ibovespa) |
| `AÇÃO` ações (30) | PETR4, VALE3, ITUB4, BBDC4, BBAS3, BPAC11, ITSA4, ABEV3, B3SA3, WEGE3, **EMBJ3**, PRIO3, SUZB3, GGBR4, CSNA3, RENT3, RAIL3, EQTL3, **CPLE3**, SBSP3, VIVT3, RADL3, LREN3, MGLU3, ASAI3, TOTS3, UGPA3, CSAN3, KLBN11, **JBSS32** |
| `ETF` fundos | BOVA11, SMAL11, IVVB11 |
| `FX` câmbio | `USDBRL=X`, `EURBRL=X` |
| `MUNDO` global | `^GSPC` (S&P 500), `^IXIC` (Nasdaq), `^VIX` |
| `COMM` commodities | `BZ=F` Brent, `CL=F` WTI, `GC=F` ouro, `SI=F` prata, `HG=F` cobre, `KC=F` café |
| `CRIPTO` | `BTC-USD`, `ETH-USD` |

Três tickers mudaram e estão corrigidos aqui — todos conferidos na fonte:

- **Embraer: `EMBJ3`** (o antigo `EMBR3.SA` não responde mais no Yahoo);
- **Copel: `CPLE3`** (`CPLE6.SA` dá 404);
- **JBS: `JBSS32`**, o BDR na B3 — a JBS listou na NYSE como `JBS`.

> **Eletrobras ficou de fora**: `ELET3`, `ELET5` e `ELET6` dão 404 no Yahoo e a busca da
> própria Yahoo não devolve nenhum ticker para a empresa. Preferi não ter a linha a ter uma
> linha quebrada. Se aparecer um ticker que responda, é só uma entrada em `UNIVERSO`.

A busca dos 47 ativos leva cerca de 3 segundos (5 threads, para não tomar 429 do Yahoo).

A variação do dia é o último fechamento dividido pelo fechamento anterior. A data de cada
ativo está na coluna **DADO DE**, e a de cada indicador do Brasil, na linha `ref.`. A etiqueta
do grupo aparece na primeira linha de cada bloco, e o título do gráfico repete o grupo e a
unidade do ativo escolhido (`COMMODITIES · SI=F · PRATA · US$/oz`).

## Nenhum número inventado

Todo valor na tela veio de uma dessas duas fontes. O que não veio aparece como `—`.

Quando uma fonte não responde, o terminal:

1. mostra o último dado bom que tem, guardado em `~/.cache/btterm/ultimo_dado.json`;
2. marca esse valor com `⚠` na lista, na faixa e no painel do Brasil, com a hora da leitura;
3. escreve no painel **STATUS DAS FONTES** qual fonte falhou, quantos itens caíram, o motivo
   e de quando é o último dado.

Se nunca houve dado bom, o campo fica `—` e o status diz *sem dado anterior em cache*.

## Rede

O programa fala com `api.bcb.gov.br`, `olinda.bcb.gov.br` e `query1/query2.finance.yahoo.com`.
Em rede com proxy ou allowlist, esses hosts precisam estar liberados.
