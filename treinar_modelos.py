"""(Uso de desenvolvimento) Recorta os símbolos de valor e naipe a partir de prints já conhecidos
e salva na pasta 'modelos'. Só precisa rodar de novo se o visual do Poker Night mudar.

Cada recorte guarda só o desenho do próprio símbolo: pedaços de símbolos vizinhos que caem
dentro da margem (ex.: o topo do naipe logo abaixo da letra Q) são apagados."""
import glob
import os

import cv2
import numpy as np
from PIL import Image

from cartas import area_do_jogo, tinta

AQUI = os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(AQUI, "modelos")

# (print, canto superior esquerdo da carta dentro da área do jogo, carta, é carta da mão?)
EXEMPLOS = [
    (0, (647, 470), "Ks", False), (0, (770, 470), "Qc", False), (0, (893, 470), "7s", False),
    (0, (1016, 470), "8c", False), (0, (1140, 470), "9s", False),
    (30, (647, 470), "7h", False), (30, (770, 470), "2d", False), (30, (893, 470), "Ah", False),
    (58, (893, 470), "6h", False), (58, (1016, 470), "9d", False), (58, (1140, 470), "3h", False),
    (80, (647, 470), "Th", False), (80, (770, 470), "Jc", False), (80, (1016, 470), "Kd", False),
    (30, (862, 666), "4h", True), (87, (862, 648), "5d", True),
]
ESCALA_MAO = 1.1


def componentes(ink, limiar=95):
    """Partes do desenho: lista de (x, y, largura, altura, área, rótulo) e a imagem de rótulos."""
    m = (ink > limiar).astype(np.uint8)
    n, rotulos, st, _ = cv2.connectedComponentsWithStats(m, 8)
    lista = [tuple(int(t) for t in st[i]) + (i,) for i in range(1, n) if st[i, 4] > 15]
    return lista, rotulos


def recortar(ink, rotulos, grupo, margem=3):
    """Recorta o grupo de partes, apagando tudo que não for delas (com 2 px de folga na borda)."""
    mascara = np.isin(rotulos, [c[5] for c in grupo]).astype(np.uint8)
    mascara = cv2.dilate(mascara, np.ones((5, 5), np.uint8))
    limpo = (ink * mascara).astype(np.uint8)
    xa = max(min(c[0] for c in grupo) - margem, 0)
    ya = max(min(c[1] for c in grupo) - margem, 0)
    xb = max(c[0] + c[2] for c in grupo) + margem
    yb = max(c[1] + c[3] for c in grupo) + margem
    return limpo[ya:yb, xa:xb]


def main():
    os.makedirs(PASTA, exist_ok=True)
    for f in glob.glob(os.path.join(PASTA, "*.png")):
        os.remove(f)
    capturas = sorted(glob.glob(os.path.join(AQUI, "capturas", "*.png")))
    for idx, (x0, y0), carta, mao in EXEMPLOS:
        v = area_do_jogo(Image.open(capturas[idx]))
        ink = tinta(v)[y0:y0 + 90, x0:x0 + 55]
        cs, rotulos = componentes(ink)
        cs = [c for c in cs if c[0] > 3 and c[1] > 3]
        topo = min(c[1] for c in cs)
        valor = [c for c in cs if c[1] <= topo + 4]
        naipe = [c for c in cs if topo + 20 < c[1] < topo + 40 and c[4] > 150]
        naipe = min(naipe, key=lambda c: c[1])

        r = recortar(ink, rotulos, valor)
        if mao:  # traz para o tamanho das cartas da mesa
            r = cv2.resize(r, None, fx=1 / ESCALA_MAO, fy=1 / ESCALA_MAO, interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(PASTA, f"valor_{carta[0]}.png"), r)
        if not mao and not os.path.exists(os.path.join(PASTA, f"naipe_{carta[1]}.png")):
            cv2.imwrite(os.path.join(PASTA, f"naipe_{carta[1]}.png"), recortar(ink, rotulos, [naipe]))

    # Naipes da 2ª carta da mão (inclinada), recortados do jeito que aparecem
    from cartas import ANGULO_MAO2, DESLOC_NAIPE, ESCALA_MAO2, REGIAO_MAO, Reconhecedor
    rec = Reconhecedor(PASTA)
    x0, y0, x1, y1 = REGIAO_MAO
    for idx, naipe in [(20, "s"), (72, "c"), (48, "d")]:
        v = area_do_jogo(Image.open(capturas[idx]))
        ink = tinta(v[y0:y1, x0:x1])
        _, cx, cy, _ = max(rec._achar_valores(ink, ESCALA_MAO2, ANGULO_MAO2))
        rad, d = np.radians(ANGULO_MAO2), DESLOC_NAIPE * ESCALA_MAO2
        nx, ny = cx - d * np.sin(rad), cy + d * np.cos(rad)
        cs, rotulos = componentes(ink)
        cs = [c for c in cs if c[4] > 150]
        c = min(cs, key=lambda c: (c[0] + c[2] / 2 - nx) ** 2 + (c[1] + c[3] / 2 - ny) ** 2)
        cv2.imwrite(os.path.join(PASTA, f"naipe2_{naipe}.png"), recortar(ink, rotulos, [c]))
    print("modelos:", sorted(os.listdir(PASTA)))


if __name__ == "__main__":
    main()
