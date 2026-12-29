"""Dados do Brasil pelo Banco Central, via biblioteca python-bcb.

Series usadas (SGS):
  432   - Meta Selic definida pelo Copom (% a.a.)
  4390  - Taxa Selic efetiva acumulada no mes (% a.m.)
  433   - IPCA, variacao mensal (%)
  13522 - IPCA, acumulado em 12 meses (%)
  1     - Dolar americano (venda) - PTAX diaria (R$/US$)

Focus: Sistema de Expectativas de Mercado (ExpectativasMercadoAnuais),
base de calculo 0 (todas as respostas dos ultimos 30 dias).

Cada item carrega a propria fonte, a propria data e o proprio erro. Quando a
fonte nao responde, o valor vem do cache e vai marcado como cache.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date

from . import cache

FONTE_SGS = "BCB / SGS"
FONTE_FOCUS = "BCB / Focus (Expectativas de Mercado)"

SERIES = {
    "selic_meta": (432, "Meta Selic (Copom)", "% a.a."),
    "selic_mes": (4390, "Selic efetiva no mês", "% a.m."),
    "ipca_mes": (433, "IPCA do mês", "%"),
    "ipca_12m": (13522, "IPCA em 12 meses", "%"),
    "ptax": (1, "Dólar PTAX (venda)", "R$/US$"),
}


@dataclass
class Indicador:
    chave: str
    rotulo: str
    unidade: str
    valor: float | None = None
    data_dado: str | None = None     # data de referencia do dado
    fonte: str = FONTE_SGS
    erro: str | None = None
    do_cache: bool = False
    buscado_em: str | None = None

    @property
    def ok(self) -> bool:
        return self.valor is not None


@dataclass
class ItemFocus:
    indicador: str
    unidade: str
    mediana: float | None = None
    media: float | None = None
    ano: str = ""
    data_pesquisa: str | None = None
    erro: str | None = None
    do_cache: bool = False
    buscado_em: str | None = None


def _cair_para_cache(item: Indicador, chave_cache: str, erro: str) -> Indicador:
    dado, buscado_em = cache.get(chave_cache)
    item.erro = erro
    if dado:
        item.valor = dado.get("valor")
        item.data_dado = dado.get("data_dado")
        item.do_cache = True
        item.buscado_em = buscado_em
    return item


def buscar_series() -> list[Indicador]:
    """Le as series do SGS, uma a uma, para que a falha de uma nao derrube as outras."""
    from bcb import sgs  # import tardio: a tela abre antes da rede responder

    resultado: list[Indicador] = []
    for chave, (codigo, rotulo, unidade) in SERIES.items():
        item = Indicador(chave, rotulo, unidade)
        chave_cache = f"sgs:{chave}"
        erro: str | None = None
        for tentativa in range(3):
            try:
                df = sgs.get(codigo, last=1)
                if df is None or df.empty:
                    raise ValueError("sem dados")
                item.valor = float(df.iloc[-1, 0])
                item.data_dado = df.index[-1].strftime("%Y-%m-%d")
                cache.put(chave_cache, {"valor": item.valor, "data_dado": item.data_dado})
                erro = None
                break
            except Exception as exc:
                erro = f"serie {codigo}: {type(exc).__name__}: {exc}"[:160]
                if tentativa < 2:
                    time.sleep(2 + 2 * tentativa)
        resultado.append(item if erro is None else _cair_para_cache(item, chave_cache, erro))
    return resultado


FOCUS_INDICADORES = [
    ("IPCA", "%"),
    ("Selic", "% a.a."),
    ("Câmbio", "R$/US$"),
    ("PIB Total", "%"),
]


def ano_seguinte() -> str:
    return str(date.today().year + 1)


def buscar_focus(ano: str | None = None) -> list[ItemFocus]:
    """Expectativa do mercado para o ano que vem, pelo boletim Focus."""
    from bcb import Expectativas

    alvo = ano or ano_seguinte()
    itens: list[ItemFocus] = []
    endpoint = None
    erro_endpoint = None
    for tentativa in range(3):
        try:
            endpoint = Expectativas().get_endpoint("ExpectativasMercadoAnuais")
            break
        except Exception as exc:
            erro_endpoint = f"Focus indisponivel: {type(exc).__name__}: {exc}"[:160]
            if tentativa < 2:
                time.sleep(2 + 2 * tentativa)

    for nome, unidade in FOCUS_INDICADORES:
        item = ItemFocus(indicador=nome, unidade=unidade, ano=alvo)
        chave_cache = f"focus:{alvo}:{nome}"
        if endpoint is None:
            dado, buscado_em = cache.get(chave_cache)
            item.erro = erro_endpoint
            if dado:
                item.mediana = dado.get("mediana")
                item.media = dado.get("media")
                item.data_pesquisa = dado.get("data_pesquisa")
                item.do_cache = True
                item.buscado_em = buscado_em
            itens.append(item)
            continue
        erro_consulta: str | None = None
        for tentativa in range(3):
            try:
                df = _consultar_focus(endpoint, nome, alvo)
                if df is None or len(df) == 0:
                    raise ValueError(f"sem expectativa publicada para {nome}/{alvo}")
                linha = df.iloc[0]
                item.mediana = float(linha["Mediana"])
                item.media = float(linha["Media"])
                data = linha["Data"]
                item.data_pesquisa = (
                    data.strftime("%Y-%m-%d") if hasattr(data, "strftime") else str(data)[:10]
                )
                cache.put(
                    chave_cache,
                    {
                        "mediana": item.mediana,
                        "media": item.media,
                        "data_pesquisa": item.data_pesquisa,
                    },
                )
                erro_consulta = None
                break
            except Exception as exc:
                erro_consulta = f"{nome}: {type(exc).__name__}: {exc}"[:160]
                if tentativa < 2:
                    time.sleep(2 + 2 * tentativa)
        if erro_consulta:
            dado, buscado_em = cache.get(chave_cache)
            item.erro = erro_consulta
            if dado:
                item.mediana = dado.get("mediana")
                item.media = dado.get("media")
                item.data_pesquisa = dado.get("data_pesquisa")
                item.do_cache = True
                item.buscado_em = buscado_em
        itens.append(item)
    return itens


def _consultar_focus(endpoint, nome: str, alvo: str):
    """Ultima projecao publicada para um indicador e um ano de referencia."""
    return (
        endpoint.query()
        .filter(
            endpoint.Indicador == nome,
            endpoint.DataReferencia == alvo,
            endpoint.baseCalculo == 0,
        )
        .select(
            endpoint.Indicador,
            endpoint.Data,
            endpoint.Mediana,
            endpoint.Media,
            endpoint.DataReferencia,
        )
        .orderby(endpoint.Data.desc())
        .limit(1)
        .collect()
    )
