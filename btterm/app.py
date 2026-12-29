"""BTERM BR - terminal de mercado brasileiro em uma tela so.

Fontes: Banco Central do Brasil (python-bcb) para juros, inflacao, dolar PTAX e
Focus; Yahoo Finance (yfinance) para cotacoes.

Promessa: nenhum numero aqui e inventado. Todo valor na tela veio de uma
dessas duas fontes. Quando uma fonte nao responde, o painel STATUS DAS FONTES
diz qual falhou e de quando e o ultimo dado que temos.
"""

from __future__ import annotations

from datetime import datetime

from rich.console import Group
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widget import Widget
from textual.widgets import DataTable, Static

from .sources import bcb as fonte_bcb
from .sources import market as fonte_mercado
from .sources.market import Ativo
from .widgets.grafico import grafico_linha, sparkline

VERDE = "#26de81"
VERMELHO = "#fc5c65"
AMBAR = "#ffb000"
CINZA = "#7f8c8d"

# periodos do grafico: rotulo, dias corridos (None = tudo) e nome por extenso
PERIODOS: list[tuple[str, int | None, str]] = [
    ("1M", 30, "ÚLTIMO MÊS"),
    ("3M", 90, "ÚLTIMOS 3 MESES"),
    ("6M", 180, "ÚLTIMOS 6 MESES"),
    ("1A", 365, "ÚLTIMO ANO"),
    ("2A", 730, "ÚLTIMOS 2 ANOS"),
    ("5A", None, "ÚLTIMOS 5 ANOS"),
]
PERIODO_PADRAO = 2  # 6M

# etiqueta curta de cada grupo, mostrada na primeira linha dele
TAG_GRUPO = {
    "ÍNDICE": "IDX",
    "AÇÕES": "AÇÃO",
    "ETF": "ETF",
    "CÂMBIO": "FX",
    "GLOBAL": "MUNDO",
    "COMMODITIES": "COMM",
    "CRIPTO": "CRIPTO",
}


def num(valor: float | None, casas: int = 2) -> str:
    """Numero no formato brasileiro. None vira travessao: nunca um palpite."""
    if valor is None:
        return "—"
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "@").replace(".", ",").replace("@", ".")


def pct(valor: float | None) -> str:
    if valor is None:
        return "—"
    return f"{valor:+.2f}%".replace(".", ",")


def cor_var(valor: float | None) -> str:
    if valor is None:
        return CINZA
    if valor > 0:
        return VERDE
    if valor < 0:
        return VERMELHO
    return CINZA


def data_br(iso: str | None) -> str:
    if not iso:
        return "—"
    partes = iso.split("-")
    if len(partes) != 3:
        return iso
    return f"{partes[2]}/{partes[1]}/{partes[0]}"


def hora_br(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%d/%m %H:%M")
    except ValueError:
        return iso


def momento_br(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        quando = datetime.fromisoformat(iso).astimezone()
        return quando.strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return iso


class ListaAtivos(DataTable):
    """Lista de ativos. As setas trocam de ativo; esquerda/direita tambem."""

    BINDINGS = [
        Binding("left", "cursor_up", "Anterior", show=False),
        Binding("right", "cursor_down", "Próximo", show=False),
        Binding("k", "cursor_up", "Anterior", show=False),
        Binding("j", "cursor_down", "Próximo", show=False),
    ]


class PainelGrafico(Widget):
    """Grafico grande do ativo escolhido, desenhado em braille."""

    def __init__(self) -> None:
        super().__init__()
        self.ativo: Ativo | None = None
        self.periodo: int = PERIODO_PADRAO

    def seletor(self) -> str:
        """Barrinha de periodos, com o atual entre colchetes."""
        # Sem colchetes: o titulo da borda passa por markup e "[1M]" viraria tag.
        return " ".join(
            f"‹{rot}›" if i == self.periodo else f" {rot} "
            for i, (rot, _, _) in enumerate(PERIODOS)
        )

    def mostrar(self, ativo: Ativo | None, periodo: int | None = None) -> None:
        if periodo is not None:
            self.periodo = periodo
        self.ativo = ativo
        rotulo, dias, _nome = PERIODOS[self.periodo]
        if ativo is None:
            self.border_title = "GRÁFICO"
            self.border_subtitle = ""
        else:
            self.border_title = (
                f"{ativo.grupo} · {ativo.simbolo} · {ativo.rotulo}"
                f" · {ativo.moeda} ──  {self.seletor()}"
            )
            if ativo.fechamentos:
                datas, fechamentos = ativo.serie(dias)
                primeiro, ultimo = fechamentos[0], fechamentos[-1]
                variacao = (ultimo / primeiro - 1.0) * 100.0 if primeiro else None
                selo = " · cache" if ativo.do_cache else ""
                if ativo.ao_vivo and ativo.hora_dado:
                    quando = f"cotação de hoje, {ativo.hora_dado}"
                else:
                    quando = f"fech. {data_br(ativo.data_dado)}"
                self.border_subtitle = (
                    f"{fonte_mercado.FONTE} · {quando} · {rotulo}: {pct(variacao)}"
                    f" em {len(fechamentos)} pregões{selo}"
                    " · teclas 1 a 6, ou ‹ › com os colchetes"
                )
            else:
                self.border_subtitle = f"Fonte: {fonte_mercado.FONTE} · sem serie"
        self.refresh()

    def render(self):
        ativo = self.ativo
        if ativo is None:
            return Text("Carregando série...", style=CINZA)
        if not ativo.fechamentos:
            motivo = ativo.erro or "sem dados"
            return Text(
                f"Sem série histórica para {ativo.simbolo}.\nMotivo: {motivo}",
                style=VERMELHO,
            )
        datas, fechamentos = ativo.serie(PERIODOS[self.periodo][1])
        primeiro, ultimo = fechamentos[0], fechamentos[-1]
        cor = VERDE if ultimo >= primeiro else VERMELHO
        return grafico_linha(
            fechamentos,
            datas,
            largura=self.size.width,
            altura=self.size.height,
            casas=ativo.casas,
            cor=cor,
        )


class TerminalBR(App):
    CSS_PATH = "app.tcss"
    TITLE = "BTERM BR"

    BINDINGS = [
        *[
            Binding(str(i + 1), f"periodo({i})", rot, show=False)
            for i, (rot, _, _) in enumerate(PERIODOS)
        ],
        Binding("[", "periodo_passo(-1)", "Período menor", show=False),
        Binding("]", "periodo_passo(1)", "Período maior", show=False),
        Binding("r", "atualizar", "Atualizar"),
        Binding("q", "quit", "Sair"),
        Binding("ctrl+c", "quit", "Sair", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.periodo: int = PERIODO_PADRAO
        self.ativos: list[Ativo] = [
            Ativo(a.chave, a.rotulo, a.simbolo, a.grupo, a.moeda, a.casas)
            for a in fonte_mercado.UNIVERSO
        ]
        self.indicadores: list[fonte_bcb.Indicador] = []
        self.focus: list[fonte_bcb.ItemFocus] = []
        self.mercado_em: str | None = None
        self.bcb_em: str | None = None
        self.carregando_mercado = True
        self.carregando_bcb = True

    # ------------------------------------------------------------------ UI
    def compose(self) -> ComposeResult:
        yield Static(id="barra")
        yield Static(id="banda")
        with Horizontal(id="miolo"):
            with Vertical(id="coluna_esq"):
                yield ListaAtivos(id="lista", cursor_type="row", zebra_stripes=True)
                yield PainelGrafico()
            yield Static(id="brasil")
        yield Static(id="status")

    def on_mount(self) -> None:
        tabela = self.query_one("#lista", ListaAtivos)
        tabela.border_title = "ATIVOS · VARIAÇÃO DO DIA"
        tabela.border_subtitle = f"Fonte: {fonte_mercado.FONTE} · carregando..."
        tabela.add_column("", width=7, key="grupo")
        tabela.add_column("ATIVO", width=17, key="ativo")
        tabela.add_column("TICKER", width=10, key="ticker")
        tabela.add_column("ÚLTIMO", width=11, key="ultimo")
        tabela.add_column("VAR% DIA", width=9, key="var")
        tabela.add_column(PERIODOS[self.periodo][0], width=14, key="spark")
        tabela.add_column("DADO DE", width=13, key="data")
        for ativo in self.ativos:
            tabela.add_row(
                "",
                Text(ativo.rotulo, style="bold"),
                Text(ativo.simbolo, style=CINZA),
                "—",
                "—",
                "·" * 14,
                "—",
                key=ativo.chave,
            )
        tabela.focus()

        grafico = self.query_one(PainelGrafico)
        grafico.border_title = "GRÁFICO"
        grafico.border_subtitle = "aguardando dados"

        painel = self.query_one("#brasil", Static)
        painel.border_title = "BRASIL · JUROS, INFLAÇÃO, CÂMBIO E FOCUS"
        painel.border_subtitle = "Fonte: BCB · carregando..."

        status = self.query_one("#status", Static)
        status.border_title = "STATUS DAS FONTES"

        self.pintar_barra()
        self.pintar_banda()
        self.pintar_brasil()
        self.pintar_status()

        self.buscar_mercado()
        self.buscar_bcb()
        self.set_interval(1, self.pintar_barra)
        self.set_interval(30, self.buscar_mercado)
        self.set_interval(1800, self.buscar_bcb)

    # ------------------------------------------------------------- periodo
    def action_periodo(self, indice: int) -> None:
        if 0 <= indice < len(PERIODOS) and indice != self.periodo:
            self.periodo = indice
            self.aplicar_periodo()

    def action_periodo_passo(self, passo: int) -> None:
        novo = min(len(PERIODOS) - 1, max(0, self.periodo + passo))
        self.action_periodo(novo)

    def aplicar_periodo(self) -> None:
        self.query_one(PainelGrafico).mostrar(
            self.query_one(PainelGrafico).ativo, self.periodo
        )
        self.pintar_lista()

    # ------------------------------------------------------------- buscas
    def action_atualizar(self) -> None:
        self.carregando_mercado = True
        self.carregando_bcb = True
        self.pintar_status()
        self.buscar_mercado()
        self.buscar_bcb()

    @property
    def _trabalho_mercado(self):
        return fonte_mercado.buscar_cotacoes

    def buscar_mercado(self) -> None:
        self.run_worker(self._worker_mercado, thread=True, exclusive=True, group="mercado")

    def _worker_mercado(self) -> None:
        alvos = [
            Ativo(a.chave, a.rotulo, a.simbolo, a.grupo, a.moeda, a.casas)
            for a in fonte_mercado.UNIVERSO
        ]
        resultado = fonte_mercado.buscar_cotacoes(alvos)
        self.call_from_thread(self.aplicar_mercado, resultado)

    def buscar_bcb(self) -> None:
        self.run_worker(self._worker_bcb, thread=True, exclusive=True, group="bcb")

    def _worker_bcb(self) -> None:
        try:
            series = fonte_bcb.buscar_series()
        except Exception as exc:  # pragma: no cover
            series = []
            self.log(f"SGS falhou inteiro: {exc}")
        try:
            focus = fonte_bcb.buscar_focus()
        except Exception as exc:  # pragma: no cover
            focus = []
            self.log(f"Focus falhou inteiro: {exc}")
        self.call_from_thread(self.aplicar_bcb, series, focus)

    def aplicar_mercado(self, resultado: list[Ativo]) -> None:
        self.ativos = resultado
        self.carregando_mercado = False
        self.mercado_em = datetime.now().astimezone().isoformat(timespec="seconds")
        self.pintar_lista()
        self.pintar_banda()
        self.pintar_barra()
        self.pintar_status()
        self.atualizar_grafico()

    def aplicar_bcb(
        self, series: list[fonte_bcb.Indicador], focus: list[fonte_bcb.ItemFocus]
    ) -> None:
        self.indicadores = series
        self.focus = focus
        self.carregando_bcb = False
        self.bcb_em = datetime.now().astimezone().isoformat(timespec="seconds")
        self.pintar_brasil()
        self.pintar_banda()
        self.pintar_status()

    # ------------------------------------------------------------ pintura
    def pintar_barra(self) -> None:
        agora = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        barra = Text()
        barra.append(" BTERM BR ", style=f"bold black on {AMBAR}")
        barra.append("  TERMINAL DE MERCADO · BRASIL  ", style="bold white")
        barra.append(f" {agora} ", style="white")
        vivos = sum(1 for a in self.ativos if a.ao_vivo)
        if vivos:
            barra.append(f" ● {vivos} cotados hoje ", style=VERDE)
        barra.append(" [↑↓] ativo  [1-6] período  [r] atualizar  [q] sair", style=CINZA)
        self.query_one("#barra", Static).update(barra)

    def _por_chave(self, chave: str) -> Ativo | None:
        for ativo in self.ativos:
            if ativo.chave == chave:
                return ativo
        return None

    def pintar_banda(self) -> None:
        """Faixa de cima, em duas linhas: indices e, embaixo, cambio e commodities."""

        def bloco(faixa: Text, rotulo: str, chave: str, casas: int, prefixo: str = "") -> None:
            ativo = self._por_chave(chave)
            faixa.append(f" {rotulo} ", style=f"bold {AMBAR}")
            if ativo is None or not ativo.ok:
                faixa.append("— ", style=CINZA)
            else:
                faixa.append(f"{prefixo}{num(ativo.preco, casas)} ", style="bold white")
                faixa.append(f"{pct(ativo.var_pct)} ", style=f"bold {cor_var(ativo.var_pct)}")
                if ativo.do_cache:
                    faixa.append("⚠ ", style=AMBAR)
            faixa.append("│", style=CINZA)

        primeira = Text()
        bloco(primeira, "IBOV", "ibov", 0)
        bloco(primeira, "S&P 500", "sp500", 2)
        bloco(primeira, "NASDAQ", "nasdaq", 2)
        bloco(primeira, "VIX", "vix", 2)
        bloco(primeira, "BTC", "btc", 0, "US$ ")

        segunda = Text()
        ptax = next((i for i in self.indicadores if i.chave == "ptax"), None)
        segunda.append(" PTAX ", style=f"bold {AMBAR}")
        if ptax and ptax.ok:
            segunda.append(f"R$ {num(ptax.valor, 4)} ", style="bold white")
            segunda.append(f"({data_br(ptax.data_dado)}) ", style=CINZA)
            if ptax.do_cache:
                segunda.append("⚠ ", style=AMBAR)
        else:
            segunda.append("— ", style=CINZA)
        segunda.append("│", style=CINZA)
        bloco(segunda, "DÓLAR", "usdbrl", 4, "R$ ")
        bloco(segunda, "EURO", "eurbrl", 4, "R$ ")
        bloco(segunda, "BRENT", "brent", 2, "US$ ")
        bloco(segunda, "OURO", "ouro", 2, "US$ ")

        ibov = self._por_chave("ibov")
        if ibov is not None and ibov.ao_vivo and ibov.hora_dado:
            primeira.append(f" ● B3 {ibov.hora_dado}", style=VERDE)

        self.query_one("#banda", Static).update(Group(primeira, segunda))

    def pintar_lista(self) -> None:
        tabela = self.query_one("#lista", ListaAtivos)
        datas = {a.data_dado for a in self.ativos if a.data_dado}
        ultima = max(datas) if datas else None
        try:
            tabela.columns["spark"].label = Text(PERIODOS[self.periodo][0])
        except Exception as exc:
            self.log(f"não consegui renomear a coluna do gráfico: {exc}")
        vivos = sum(1 for a in self.ativos if a.ao_vivo)
        tabela.border_subtitle = (
            f"{fonte_mercado.FONTE} · ● = cotação de hoje, com a hora ({vivos}/{len(self.ativos)})"
            " · B3 chega com ~15 min de atraso · var. vs fech. anterior"
        )
        visto: set[str] = set()
        for ativo in self.ativos:
            marca = Text("", style=CINZA)
            if ativo.grupo not in visto:
                visto.add(ativo.grupo)
                marca = Text(TAG_GRUPO.get(ativo.grupo, ativo.grupo[:6]), style=f"bold {AMBAR}")
            rotulo = Text(ativo.rotulo, style="bold")
            if ativo.do_cache:
                rotulo.append(" ⚠", style=AMBAR)
            elif ativo.erro:
                rotulo.append(" ✖", style=VERMELHO)
            preco = Text(num(ativo.preco, ativo.casas), style="bold white")
            variacao = Text(pct(ativo.var_pct), style=f"bold {cor_var(ativo.var_pct)}")
            recorte = ativo.serie(PERIODOS[self.periodo][1])[1]
            mini = Text(
                sparkline(recorte, 14) if recorte else "·" * 14,
                style=cor_var(ativo.var_pct),
            )
            if ativo.ao_vivo and ativo.hora_dado:
                partes = (ativo.data_dado or "").split("-")
                curta = f"{partes[2]}/{partes[1]}" if len(partes) == 3 else ""
                dia = Text(f"● {curta} {ativo.hora_dado}", style=VERDE)
            else:
                dia = Text(data_br(ativo.data_dado), style=CINZA)
            try:
                tabela.update_cell(ativo.chave, "grupo", marca, update_width=False)
                tabela.update_cell(ativo.chave, "ativo", rotulo, update_width=False)
                tabela.update_cell(
                    ativo.chave, "ticker", Text(ativo.simbolo, style=CINZA), update_width=False
                )
                tabela.update_cell(ativo.chave, "ultimo", preco, update_width=False)
                tabela.update_cell(ativo.chave, "var", variacao, update_width=False)
                tabela.update_cell(ativo.chave, "spark", mini, update_width=False)
                tabela.update_cell(ativo.chave, "data", dia, update_width=False)
            except Exception as exc:
                self.log(f"nao consegui atualizar a linha {ativo.chave}: {exc}")

    def pintar_brasil(self) -> None:
        painel = self.query_one("#brasil", Static)
        linhas: list[Text] = []

        def indicador(chave: str) -> fonte_bcb.Indicador | None:
            return next((i for i in self.indicadores if i.chave == chave), None)

        def bloco(titulo: str) -> None:
            linhas.append(Text(titulo, style=f"bold {AMBAR}"))

        def linha_ind(item: fonte_bcb.Indicador | None, casas: int = 2) -> None:
            if item is None:
                linhas.append(Text("  carregando...", style=CINZA))
                return
            texto = Text("  ")
            texto.append(f"{item.rotulo:<22}", style="white")
            if item.ok:
                texto.append(f"{num(item.valor, casas):>9} ", style="bold white")
                texto.append(f"{item.unidade}", style=CINZA)
            else:
                texto.append("      —  ", style=CINZA)
            linhas.append(texto)
            detalhe = Text("    ")
            detalhe.append(f"ref. {data_br(item.data_dado)}", style=CINZA)
            if item.do_cache:
                detalhe.append(f"  ⚠ cache {hora_br(item.buscado_em)}", style=AMBAR)
            linhas.append(detalhe)

        bloco("JUROS")
        linha_ind(indicador("selic_meta"))
        linha_ind(indicador("selic_mes"))
        linhas.append(Text(""))
        bloco("INFLAÇÃO (IPCA/IBGE, via SGS)")
        linha_ind(indicador("ipca_mes"))
        linha_ind(indicador("ipca_12m"))
        linhas.append(Text(""))
        bloco("CÂMBIO")
        linha_ind(indicador("ptax"), casas=4)
        linhas.append(Text(""))

        ano = fonte_bcb.ano_seguinte()
        bloco(f"FOCUS · O QUE O MERCADO ESPERA PARA {ano}")
        if not self.focus:
            linhas.append(Text("  carregando...", style=CINZA))
        else:
            cabecalho = Text("  ")
            cabecalho.append(f"{'INDICADOR':<14}{'MEDIANA':>9}{'MEDIA':>9}", style=CINZA)
            linhas.append(cabecalho)
            for item in self.focus:
                texto = Text("  ")
                texto.append(f"{item.indicador:<14}", style="white")
                if item.mediana is not None:
                    texto.append(f"{num(item.mediana, 2):>9}", style="bold white")
                    texto.append(f"{num(item.media, 2):>9}", style="white")
                else:
                    texto.append(f"{'—':>9}{'—':>9}", style=CINZA)
                linhas.append(texto)
            datas = [i.data_pesquisa for i in self.focus if i.data_pesquisa]
            if datas:
                rodape = Text("    ")
                rodape.append(f"coleta de {data_br(max(datas))}", style=CINZA)
                if any(i.do_cache for i in self.focus):
                    rodape.append("  ⚠ cache", style=AMBAR)
                linhas.append(rodape)

        painel.update(Group(*linhas))
        if self.carregando_bcb and not self.indicadores:
            painel.border_subtitle = "Fonte: BCB · carregando..."
        else:
            painel.border_subtitle = (
                f"Fonte: BCB · SGS + Focus · lido {hora_br(self.bcb_em)}"
            )

    def pintar_status(self) -> None:
        """Lista o que falhou, agrupado por fonte, com a data do ultimo dado."""
        status = self.query_one("#status", Static)
        linhas: list[Text] = []
        total_falhas = 0

        def grupo(fonte: str, nomes: list[str], ultimos: list[str], carimbos: list[str]) -> None:
            if not nomes:
                return
            texto = Text("  ✖ ", style=VERMELHO)
            texto.append(fonte, style="bold white")
            texto.append(f" — {len(nomes)} sem resposta: ", style=CINZA)
            amostra = ", ".join(nomes[:3]) + (f" e mais {len(nomes) - 3}" if len(nomes) > 3 else "")
            texto.append(amostra, style="white")
            if ultimos:
                # ordena em ISO (YYYY-MM-DD) e so depois formata, para nao
                # comparar "29/11" com "02/12" e escolher a data errada.
                texto.append(f" · últ. dado {data_br(max(ultimos))}", style=AMBAR)
                if carimbos:
                    texto.append(f", lido {hora_br(max(carimbos))}", style=AMBAR)
            else:
                texto.append(" · sem dado anterior em cache", style=AMBAR)
            linhas.append(texto)

        # Yahoo Finance
        falhos = [a for a in self.ativos if a.erro]
        total_falhas += len(falhos)
        grupo(
            fonte_mercado.FONTE,
            [a.simbolo for a in falhos],
            [a.data_dado for a in falhos if a.do_cache and a.data_dado],
            [a.buscado_em for a in falhos if a.buscado_em],
        )

        # BCB / SGS
        falhos_sgs = [i for i in self.indicadores if i.erro]
        total_falhas += len(falhos_sgs)
        grupo(
            fonte_bcb.FONTE_SGS,
            [i.rotulo for i in falhos_sgs],
            [i.data_dado for i in falhos_sgs if i.do_cache and i.data_dado],
            [i.buscado_em for i in falhos_sgs if i.buscado_em],
        )

        # BCB / Focus
        falhos_focus = [i for i in self.focus if i.erro]
        total_falhas += len(falhos_focus)
        grupo(
            "BCB / Focus",
            [i.indicador for i in falhos_focus],
            [i.data_pesquisa for i in falhos_focus if i.do_cache and i.data_pesquisa],
            [i.buscado_em for i in falhos_focus if i.buscado_em],
        )

        # detalhe do primeiro erro, para nao esconder a causa
        primeiro = next(
            (x.erro for x in (falhos + falhos_sgs + falhos_focus) if x.erro), None
        )
        if primeiro:
            linhas.append(Text(f"    motivo do 1º: {primeiro}"[:118], style=CINZA))

        cabecalho = Text()
        cabecalho.append("  Cotações: ", style=CINZA)
        cabecalho.append(
            "buscando..." if self.carregando_mercado else momento_br(self.mercado_em),
            style="white",
        )
        cabecalho.append("   Banco Central: ", style=CINZA)
        cabecalho.append(
            "buscando..." if self.carregando_bcb else momento_br(self.bcb_em), style="white"
        )
        if total_falhas:
            cabecalho.append(f"   {total_falhas} item(ns) sem resposta", style=VERMELHO)
        else:
            cabecalho.append("   todas as fontes responderam", style=VERDE)

        status.update(Group(cabecalho, *linhas[:4]))

    # ------------------------------------------------------------- eventos
    def atualizar_grafico(self) -> None:
        tabela = self.query_one("#lista", ListaAtivos)
        if tabela.row_count == 0:
            return
        try:
            chave = tabela.coordinate_to_cell_key(tabela.cursor_coordinate).row_key.value
        except Exception:
            chave = self.ativos[0].chave if self.ativos else None
        if chave:
            self.query_one(PainelGrafico).mostrar(self._por_chave(chave), self.periodo)

    def on_data_table_row_highlighted(self, evento: DataTable.RowHighlighted) -> None:
        chave = evento.row_key.value
        if chave:
            self.query_one(PainelGrafico).mostrar(self._por_chave(chave), self.periodo)


def executar() -> None:
    TerminalBR().run()
