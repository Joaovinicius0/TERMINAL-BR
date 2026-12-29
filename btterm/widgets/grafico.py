"""Desenho de series no terminal: sparkline de uma linha e grafico grande.

O grafico grande usa braille (U+2800): cada celula do terminal vira uma
matriz de 2x4 pontos, o que da uma linha bem mais limpa do que ASCII.
"""

from __future__ import annotations

from rich.console import Group
from rich.text import Text

BLOCOS = "▁▂▃▄▅▆▇█"

# bits do braille: [linha][coluna]
_PONTOS = [
    [0x01, 0x08],
    [0x02, 0x10],
    [0x04, 0x20],
    [0x40, 0x80],
]


def _reamostrar(valores: list[float], largura: int) -> list[float]:
    if largura <= 0 or not valores:
        return []
    if len(valores) <= largura:
        return list(valores)
    passo = len(valores) / largura
    return [valores[min(len(valores) - 1, int(i * passo))] for i in range(largura)]


def sparkline(valores: list[float], largura: int = 16) -> str:
    """Mini grafico de uma linha so, para a coluna da lista de ativos."""
    pontos = _reamostrar(valores, largura)
    if len(pontos) < 2:
        return "·" * largura
    menor, maior = min(pontos), max(pontos)
    if maior == menor:
        meio = BLOCOS[len(BLOCOS) // 2]
        return meio * len(pontos)
    faixa = maior - menor
    return "".join(
        BLOCOS[min(len(BLOCOS) - 1, int((v - menor) / faixa * (len(BLOCOS) - 1) + 0.5))]
        for v in pontos
    )


class TelaBraille:
    def __init__(self, largura_celulas: int, altura_celulas: int) -> None:
        self.lc = max(1, largura_celulas)
        self.ac = max(1, altura_celulas)
        self.px_x = self.lc * 2
        self.px_y = self.ac * 4
        self.grade = [[0] * self.lc for _ in range(self.ac)]

    def ponto(self, x: int, y: int) -> None:
        if 0 <= x < self.px_x and 0 <= y < self.px_y:
            self.grade[y // 4][x // 2] |= _PONTOS[y % 4][x % 2]

    def reta(self, x0: int, y0: int, x1: int, y1: int) -> None:
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        erro = dx + dy
        while True:
            self.ponto(x0, y0)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * erro
            if e2 >= dy:
                erro += dy
                x0 += sx
            if e2 <= dx:
                erro += dx
                y0 += sy

    def linhas(self) -> list[str]:
        return [
            "".join(chr(0x2800 + v) if v else " " for v in linha) for linha in self.grade
        ]


def _formatar(valor: float, casas: int) -> str:
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "@").replace(".", ",").replace("@", ".")


def grafico_linha(
    valores: list[float],
    datas: list[str],
    largura: int,
    altura: int,
    casas: int = 2,
    cor: str = "green",
    rotulo_vazio: str = "sem dados",
) -> Group:
    """Monta o grafico grande: eixo Y a esquerda, datas embaixo."""
    if len(valores) < 2 or largura < 20 or altura < 5:
        return Group(Text(rotulo_vazio, style="dim"))

    gutter = 11
    largura_tela = max(10, largura - gutter)
    altura_tela = max(2, altura - 2)  # duas linhas para o eixo X

    menor, maior = min(valores), max(valores)
    if maior == menor:
        maior = menor + 1.0
    tela = TelaBraille(largura_tela, altura_tela)
    px_x, px_y = tela.px_x, tela.px_y
    n = len(valores)

    def para_px(i: int, v: float) -> tuple[int, int]:
        x = int(i * (px_x - 1) / (n - 1))
        y = int((maior - v) / (maior - menor) * (px_y - 1))
        return x, y

    anterior = para_px(0, valores[0])
    for i in range(1, n):
        atual = para_px(i, valores[i])
        tela.reta(anterior[0], anterior[1], atual[0], atual[1])
        anterior = atual

    linhas_tela = tela.linhas()
    # rotulos do eixo Y, de cima para baixo
    rotulos: dict[int, str] = {}
    marcas = max(2, min(5, altura_tela))
    for k in range(marcas):
        linha = int(k * (altura_tela - 1) / (marcas - 1))
        valor = maior - (maior - menor) * (linha / max(1, altura_tela - 1))
        rotulos[linha] = _formatar(valor, casas)

    saida: list[Text] = []
    for idx, linha in enumerate(linhas_tela):
        rotulo = rotulos.get(idx, "")
        texto = Text(f"{rotulo:>{gutter - 1}} ", style="bright_black")
        texto.append("│" if rotulo else "│", style="bright_black")
        texto.append(linha[1:] if linha else "", style=cor)
        saida.append(texto)

    eixo = Text(" " * (gutter - 1) + " └" + "─" * max(0, largura_tela - 1), style="bright_black")
    saida.append(eixo)

    primeira, ultima = datas[0], datas[-1]
    meio = datas[len(datas) // 2]
    def br(d: str) -> str:
        partes = d.split("-")
        return f"{partes[2]}/{partes[1]}/{partes[0][2:]}" if len(partes) == 3 else d

    esq, cen, dir_ = br(primeira), br(meio), br(ultima)
    corpo = largura_tela
    livre = max(0, corpo - len(esq) - len(cen) - len(dir_))
    rodape = esq + " " * (livre // 2) + cen + " " * (livre - livre // 2) + dir_
    saida.append(Text(" " * gutter + rodape[:corpo], style="bright_black"))
    return Group(*saida)
