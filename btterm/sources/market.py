"""Cotacoes via yfinance (Yahoo Finance).

Regra da casa: nenhum numero sai daqui sem ter vindo da API. Se o simbolo nao
responde, o campo fica vazio e o erro viaja junto, para a tela poder dizer o
que falhou.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import yfinance as yf

from . import cache

FONTE = "Yahoo Finance (yfinance)"

# Buscamos 5 anos de fechamentos diarios de uma vez. Custa o mesmo que 6 meses
# (uma requisicao por ativo) e deixa a troca de periodo na tela instantanea,
# sem ir na rede de novo.
PERIODO_HISTORICO = "5y"

# Quanto do historico vai para o cache em disco. Menos que a serie inteira,
# para o arquivo nao crescer demais; o que passa disso so existe online.
PONTOS_EM_CACHE = 400


@dataclass
class Ativo:
    chave: str
    rotulo: str
    simbolo: str
    grupo: str           # ACOES | INDICE | COMMODITIES E CRIPTO
    moeda: str
    casas: int = 2
    # preenchidos pela busca
    preco: float | None = None
    fechamento_anterior: float | None = None
    var_pct: float | None = None
    fechamentos: list[float] = field(default_factory=list)
    datas: list[str] = field(default_factory=list)
    data_dado: str | None = None     # data do ultimo ponto (YYYY-MM-DD)
    hora_dado: str | None = None     # hora da cotacao, quando ela e de hoje
    ao_vivo: bool = False            # True: a cotacao e do pregao de hoje
    erro: str | None = None
    do_cache: bool = False
    buscado_em: str | None = None    # so quando vem do cache

    @property
    def ok(self) -> bool:
        return self.preco is not None

    def serie(self, dias: int | None = None) -> tuple[list[str], list[float]]:
        """Recorte da serie pelos ultimos `dias` corridos. None = tudo."""
        if dias is None or not self.datas:
            return self.datas, self.fechamentos
        corte = (date.today() - timedelta(days=dias)).strftime("%Y-%m-%d")
        for i, d in enumerate(self.datas):
            if d >= corte:
                if len(self.datas) - i < 2:  # nunca menos de dois pontos
                    return self.datas[-2:], self.fechamentos[-2:]
                return self.datas[i:], self.fechamentos[i:]
        return self.datas[-2:], self.fechamentos[-2:]


UNIVERSO: list[Ativo] = [
    # ---------------------------------------------------------------- indice
    Ativo("ibov",   "IBOVESPA",        "^BVSP",    "ÍNDICE", "pts", 0),
    # ----------------------------------------------------------------- acoes
    Ativo("petr4",  "PETROBRAS PN",    "PETR4.SA",  "AÇÕES", "R$"),
    Ativo("vale3",  "VALE ON",         "VALE3.SA",  "AÇÕES", "R$"),
    Ativo("itub4",  "ITAU PN",         "ITUB4.SA",  "AÇÕES", "R$"),
    Ativo("bbdc4",  "BRADESCO PN",     "BBDC4.SA",  "AÇÕES", "R$"),
    Ativo("bbas3",  "BANCO DO BRASIL",  "BBAS3.SA", "AÇÕES", "R$"),
    Ativo("bpac11", "BTG PACTUAL UNT", "BPAC11.SA", "AÇÕES", "R$"),
    Ativo("itsa4",  "ITAUSA PN",       "ITSA4.SA",  "AÇÕES", "R$"),
    Ativo("abev3",  "AMBEV ON",        "ABEV3.SA",  "AÇÕES", "R$"),
    Ativo("b3sa3",  "B3 ON",           "B3SA3.SA",  "AÇÕES", "R$"),
    Ativo("wege3",  "WEG ON",          "WEGE3.SA",  "AÇÕES", "R$"),
    Ativo("embj3",  "EMBRAER ON",      "EMBJ3.SA",  "AÇÕES", "R$"),
    Ativo("prio3",  "PRIO ON",         "PRIO3.SA",  "AÇÕES", "R$"),
    Ativo("suzb3",  "SUZANO ON",       "SUZB3.SA",  "AÇÕES", "R$"),
    Ativo("ggbr4",  "GERDAU PN",       "GGBR4.SA",  "AÇÕES", "R$"),
    Ativo("csna3",  "SID NACIONAL ON", "CSNA3.SA",  "AÇÕES", "R$"),
    Ativo("rent3",  "LOCALIZA ON",     "RENT3.SA",  "AÇÕES", "R$"),
    Ativo("rail3",  "RUMO ON",         "RAIL3.SA",  "AÇÕES", "R$"),
    Ativo("eqtl3",  "EQUATORIAL ON",   "EQTL3.SA",  "AÇÕES", "R$"),
    Ativo("cple3",  "COPEL ON",        "CPLE3.SA",  "AÇÕES", "R$"),
    Ativo("sbsp3",  "SABESP ON",       "SBSP3.SA",  "AÇÕES", "R$"),
    Ativo("vivt3",  "VIVO ON",         "VIVT3.SA",  "AÇÕES", "R$"),
    Ativo("radl3",  "RAIA DROGASIL ON", "RADL3.SA", "AÇÕES", "R$"),
    Ativo("lren3",  "LOJAS RENNER ON", "LREN3.SA",  "AÇÕES", "R$"),
    Ativo("mglu3",  "MAGAZINE LUIZA ON", "MGLU3.SA", "AÇÕES", "R$"),
    Ativo("asai3",  "ASSAI ON",        "ASAI3.SA",  "AÇÕES", "R$"),
    Ativo("tots3",  "TOTVS ON",        "TOTS3.SA",  "AÇÕES", "R$"),
    Ativo("ugpa3",  "ULTRAPAR ON",     "UGPA3.SA",  "AÇÕES", "R$"),
    Ativo("csan3",  "COSAN ON",        "CSAN3.SA",  "AÇÕES", "R$"),
    Ativo("klbn11", "KLABIN UNT",      "KLBN11.SA", "AÇÕES", "R$"),
    # A JBS listou na NYSE; na B3 o que negocia e o BDR JBSS32.
    Ativo("jbss32", "JBS (BDR)",       "JBSS32.SA", "AÇÕES", "R$"),
    # ------------------------------------------------------------------ etfs
    Ativo("bova11", "ISHARES IBOV",    "BOVA11.SA", "ETF", "R$"),
    Ativo("smal11", "ISHARES SMALL CAP", "SMAL11.SA", "ETF", "R$"),
    Ativo("ivvb11", "ISHARES S&P 500", "IVVB11.SA", "ETF", "R$"),
    # ---------------------------------------------------------------- cambio
    Ativo("usdbrl", "DOLAR À VISTA",   "USDBRL=X", "CÂMBIO", "R$/US$", 4),
    Ativo("eurbrl", "EURO À VISTA",    "EURBRL=X", "CÂMBIO", "R$/€", 4),
    # ---------------------------------------------------------------- global
    Ativo("sp500",  "S&P 500",         "^GSPC", "GLOBAL", "pts"),
    Ativo("nasdaq", "NASDAQ COMPOSITE", "^IXIC", "GLOBAL", "pts"),
    Ativo("vix",    "VIX (VOLATILIDADE)", "^VIX", "GLOBAL", "pts"),
    # ----------------------------------------------------------- commodities
    Ativo("brent",  "PETROLEO BRENT",  "BZ=F", "COMMODITIES", "US$/bbl"),
    Ativo("wti",    "PETROLEO WTI",    "CL=F", "COMMODITIES", "US$/bbl"),
    Ativo("ouro",   "OURO",            "GC=F", "COMMODITIES", "US$/oz"),
    Ativo("prata",  "PRATA",           "SI=F", "COMMODITIES", "US$/oz"),
    Ativo("cobre",  "COBRE",           "HG=F", "COMMODITIES", "US$/lb", 3),
    Ativo("cafe",   "CAFE ARABICA",    "KC=F", "COMMODITIES", "¢US$/lb"),
    # ---------------------------------------------------------------- cripto
    Ativo("btc",    "BITCOIN",         "BTC-USD", "CRIPTO", "US$", 0),
    Ativo("eth",    "ETHEREUM",        "ETH-USD", "CRIPTO", "US$"),
]



def _hoje_na_bolsa(meta: dict) -> str:
    """Data de hoje no fuso da bolsa do ativo (YYYY-MM-DD)."""
    nome = meta.get("exchangeTimezoneName") or "UTC"
    try:
        fuso = ZoneInfo(nome)
    except Exception:
        fuso = ZoneInfo("UTC")
    return datetime.now(fuso).strftime("%Y-%m-%d")


def _buscar_um(ativo: Ativo, tentativas: int = 3) -> Ativo:
    ultimo_erro = "sem resposta"
    for tentativa in range(tentativas):
        try:
            papel = yf.Ticker(ativo.simbolo)
            hist = papel.history(period=PERIODO_HISTORICO, interval="1d", auto_adjust=False)
            if hist is None or hist.empty:
                ultimo_erro = f"{ativo.simbolo}: sem dados no Yahoo"
            else:
                fechamentos = [
                    float(v) for v in hist["Close"].tolist() if v == v  # descarta NaN
                ]
                indices = [d for d, v in zip(hist.index, hist["Close"].tolist()) if v == v]
                if len(fechamentos) < 2:
                    ultimo_erro = f"{ativo.simbolo}: serie curta demais"
                else:
                    datas = [d.strftime("%Y-%m-%d") for d in indices]

                    # Cotacao do pregao em andamento. O candle diario de hoje
                    # pode ainda nao existir (comeco do pregao) ou estar atras
                    # do ultimo negocio, entao a cotacao ao vivo manda.
                    meta = getattr(papel, "history_metadata", None) or {}
                    preco_vivo = meta.get("regularMarketPrice")
                    momento = meta.get("regularMarketTime")
                    hora_dado = None
                    ao_vivo = False
                    if preco_vivo is not None and hasattr(momento, "strftime"):
                        dia_cotacao = momento.strftime("%Y-%m-%d")
                        # So e cotacao "de hoje" se o dia dela for o dia de hoje
                        # NA BOLSA do ativo. Sem isso, um mercado que fechou
                        # ontem passaria por pregao em andamento.
                        if dia_cotacao != _hoje_na_bolsa(meta):
                            preco_vivo = None
                    if preco_vivo is not None and hasattr(momento, "strftime"):
                        preco_vivo = float(preco_vivo)
                        if datas[-1] == dia_cotacao:
                            # o candle de hoje ja existe: a cotacao ao vivo o substitui
                            fechamentos[-1] = preco_vivo
                            ao_vivo = True
                        elif dia_cotacao > datas[-1]:
                            # pregao aberto e o candle de hoje ainda nao veio
                            fechamentos.append(preco_vivo)
                            datas.append(dia_cotacao)
                            ao_vivo = True
                        if ao_vivo:
                            hora_dado = momento.strftime("%H:%M")

                    ativo.fechamentos = fechamentos
                    ativo.datas = datas
                    ativo.preco = fechamentos[-1]
                    ativo.fechamento_anterior = fechamentos[-2]
                    ativo.var_pct = (fechamentos[-1] / fechamentos[-2] - 1.0) * 100.0
                    ativo.data_dado = datas[-1]
                    ativo.hora_dado = hora_dado
                    ativo.ao_vivo = ao_vivo
                    ativo.erro = None
                    ativo.do_cache = False
                    return ativo
        except Exception as exc:  # rede, rate limit, simbolo invalido
            ultimo_erro = f"{ativo.simbolo}: {type(exc).__name__}: {exc}"[:160]
        if tentativa + 1 < tentativas:
            time.sleep(2 + 3 * tentativa)

    # Falhou: cai para o ultimo dado bom, sempre marcado como cache.
    dado, buscado_em = cache.get(f"yf:{ativo.chave}")
    ativo.erro = ultimo_erro
    if dado:
        ativo.preco = dado.get("preco")
        ativo.fechamento_anterior = dado.get("fechamento_anterior")
        ativo.var_pct = dado.get("var_pct")
        ativo.data_dado = dado.get("data_dado")
        ativo.hora_dado = dado.get("hora_dado")
        ativo.fechamentos = list(dado.get("fechamentos") or [])
        ativo.datas = list(dado.get("datas") or [])
        ativo.do_cache = True
        ativo.ao_vivo = False
        ativo.buscado_em = buscado_em
    return ativo


def buscar_cotacoes(ativos: list[Ativo] | None = None) -> list[Ativo]:
    alvos = ativos if ativos is not None else [
        Ativo(a.chave, a.rotulo, a.simbolo, a.grupo, a.moeda, a.casas) for a in UNIVERSO
    ]
    # Poucas threads de proposito: o Yahoo responde 429 quando se abusa.
    with ThreadPoolExecutor(max_workers=5) as pool:
        resultado = list(pool.map(_buscar_um, alvos))

    # Uma gravacao so no fim, em vez de uma por ativo: com 47 ativos a cada
    # 30 segundos, gravar por ativo reescreveria o arquivo inteiro 47 vezes.
    dados = cache.load()
    carimbo = cache.agora_iso()
    for ativo in resultado:
        if ativo.erro or ativo.preco is None:
            continue
        dados[f"yf:{ativo.chave}"] = {
            "buscado_em": carimbo,
            "dado": {
                "preco": ativo.preco,
                "fechamento_anterior": ativo.fechamento_anterior,
                "var_pct": ativo.var_pct,
                "data_dado": ativo.data_dado,
                "hora_dado": ativo.hora_dado,
                "fechamentos": ativo.fechamentos[-PONTOS_EM_CACHE:],
                "datas": ativo.datas[-PONTOS_EM_CACHE:],
            },
        }
    cache.save(dados)
    return resultado


def agora_hhmm() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M")
