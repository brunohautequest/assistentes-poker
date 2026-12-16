"""Marcadores dos adversários no Prominence Poker: o alfinete redondo (borda cinza-clara) em cima de
cada adversário, com o que ele fez nesta rodada, e a aposta dele em amarelo logo acima.
  - seta verde: apostou ou aumentou;
  - seta azul ou BB/SB em azul: pagou, ou é o blind;
  - X vermelho: desistiu (sem número em cima).
Tudo medido na tela de referência 1920x1080."""
import math

import cv2
import numpy as np


def _anel_claro(v, x, y, r):
    """Fração dos pontos do círculo de raio r que são cinza-claros (a borda do alfinete)."""
    pts = 0
    claros = 0
    for k in range(36):
        ang = 2 * math.pi * k / 36
        if math.sin(ang) > 0.6:  # a ponta do alfinete fica embaixo; ignora
            continue
        pts += 1
        # procura a borda numa faixa em volta do raio achado (o raio do círculo varia uns pixels)
        for dr in range(-6, 7, 2):
            px, py = int(x + (r + dr) * math.cos(ang)), int(y + (r + dr) * math.sin(ang))
            if 0 <= py < v.shape[0] and 0 <= px < v.shape[1]:
                p = v[py, px].astype(int)
                if p.min() > 70 and p.max() - p.min() < 35:
                    claros += 1
                    break
    return claros / pts if pts else 0.0


REGIAO_SUA = (700, 400, 1400, 650)  # o SEU marcador aparece no meio da mesa, perto de você
ALTURA_MAXIMA = 700                  # abaixo disso fica o menu de ações e o canto das cartas


def ler_marcadores(v, leitor_numeros):
    """Os marcadores com a aposta de cada um nesta rodada:
    [{"x", "y", "tipo": 'aposta'|'pagou'|'desistiu', "valor": int ou None, "seu": bool}].
    seu=True é o seu próprio marcador (no meio da mesa); os outros são dos adversários."""
    saida = []
    x0, y0, x1, y1 = REGIAO_SUA
    for cx, cy, r, tipo in alfinetes(v):
        if cy > ALTURA_MAXIMA:
            continue
        seu = x0 <= cx <= x1 and y0 <= cy <= y1
        valor = None
        if tipo != "desistiu":
            reg = v[max(0, cy - r - int(1.8 * r)):cy - r + 4, max(0, cx - int(1.9 * r)):cx + int(1.9 * r)]
            valor = leitor_numeros.ler_regiao(reg, escuro=True)
            if valor is None:
                valor = leitor_numeros.ler_regiao(reg, escuro=False)  # número em amarelo claro (câmera longe)
            if valor is None:
                continue  # aposta e pagamento sempre têm o número em cima; sem número, não é marcador
        saida.append({"x": cx, "y": cy, "tipo": tipo, "valor": valor, "seu": seu})
    return saida


def _tem_x(v, x, y, r):
    """Vermelho nas duas diagonais e pouco vermelho na horizontal e na vertical (fora do centro): é um X."""
    def vermelho(px):
        px = px.astype(int)
        return (px[..., 0] > 70) & (px[..., 1] < 50) & (px[..., 2] < 50) & (px[..., 0] > px[..., 1] + 45)
    h, w = v.shape[:2]
    pts = lambda dx, dy: [(int(y + k * dy), int(x + k * dx)) for k in np.linspace(-0.45 * r, 0.45 * r, 19)
                          if abs(k) > 0.12 * r]
    def frac(lista):
        lista = [(a, b) for a, b in lista if 0 <= a < h and 0 <= b < w]
        return vermelho(np.array([v[a, b] for a, b in lista])).mean() if lista else 0.0
    diag = min(frac(pts(1, 1)), frac(pts(1, -1)))
    reto = max(frac(pts(1, 0)), frac(pts(0, 1)))
    return diag >= 0.4 and reto <= 0.5


def alfinetes(v):
    """Devolve [(x, y, r, tipo)] com tipo 'aposta', 'pagou' ou 'desistiu'."""
    cinza = cv2.medianBlur(cv2.cvtColor(v, cv2.COLOR_RGB2GRAY), 5)
    cs = cv2.HoughCircles(cinza, cv2.HOUGH_GRADIENT, dp=1.2, minDist=60, param1=120, param2=25,
                          minRadius=22, maxRadius=60)
    # câmera mais longe (mesas grandes): marcadores pequenos, de raio ~15 a 22
    pequenos = cv2.HoughCircles(cinza, cv2.HOUGH_GRADIENT, dp=1.2, minDist=60, param1=120, param2=20,
                                minRadius=14, maxRadius=24)
    todos = [c for grupo in (cs, pequenos) if grupo is not None for c in np.round(grupo[0]).astype(int)]
    saida = []
    if not todos:
        return saida
    for x, y, r in todos:
        if y > 780 or (x < 560 and y > 600) or y < 40:
            continue  # menu de ações, canto das cartas, barra de cima
        a = int(0.62 * r)
        dentro = v[max(0, y - a):y + a, max(0, x - a):x + a].astype(int)
        if dentro.size == 0:
            continue
        R, G, B = dentro[..., 0], dentro[..., 1], dentro[..., 2]
        cores = {"aposta": ((G > 70) & (G > R + 30) & (G > B + 30)).mean(),
                 "pagou": ((B > 80) & (B > R + 40) & (B > G + 25)).mean(),
                 "desistiu": ((R > 70) & (G < 50) & (B < 50) & (R > G + 45)).mean(),  # vermelho puro (não laranja)
                 # dourado escuro: aumento (re-aumento) com o valor em cima, ex.: (85, 69, 1)
                 "ouro": ((R > 55) & (G > 42) & (B < 30) & (R >= G) & (R < G + 40) & (G > B + 35)).mean()}
        tipo, fracao = max(cores.items(), key=lambda t: t[1])
        if tipo == "ouro":
            tipo = "aposta"  # para a conta é uma aposta/aumento como o verde
        if tipo == "desistiu" and (np.median(dentro.reshape(-1, 3), axis=0).max() > 30 or not _tem_x(v, x, y, r)):
            continue  # o X de quem desistiu: vermelho nas diagonais, em fundo preto (relógio e feltro, não)
        if fracao < 0.08:
            continue
        if _anel_claro(v, x, y, r) < 0.5:
            continue
        if any(abs(x - s[0]) < r and abs(y - s[1]) < r for s in saida):
            continue
        saida.append((int(x), int(y), int(r), tipo))
    return saida
