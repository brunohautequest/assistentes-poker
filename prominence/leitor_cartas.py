"""Leitura das cartas do Prominence Poker.

As cartas aparecem planas no canto de baixo à esquerda da tela:
  - suas cartas (só quando você clica no olho), em cima;
  - as cartas da mesa, embaixo, um pouco em leque.
Em cada carta, o valor (A, K, Q, J, 10...2) fica no canto de cima e o naipe logo abaixo.
O leitor acha esses desenhos (pretos ou vermelhos sobre o branco da carta) e compara com modelos
guardados em prominence/modelos/ (valor_<X>_<n>.png e naipe_<s>_<n>.png).
Tudo é medido numa tela de referência de 1920x1080.
"""
import glob
import os
import time

import cv2
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
PASTA_MODELOS = os.path.join(AQUI, "modelos")
REF = (1920, 1080)
REGIAO_MAO = (90, 640, 300, 800)     # suas cartas (quando você olha)
REGIAO_MESA = (100, 800, 480, 975)   # as 5 cartas da mesa
TAM = (28, 36)                       # tamanho em que os desenhos são comparados (largura, altura)
LIMIAR = 0.80                        # semelhança mínima com um modelo
LIMIAR_JANELA = 0.60                 # idem, procurando o naipe deslizando o modelo na janela
# Vagas das cartas (centro do desenho do valor, medido nas gravações): suas 2 e as 5 da mesa
VAGAS_MAO = [(134, 686), (205, 678)]
VAGAS_MESA = [(140, 871), (201, 851), (262, 852), (324, 831), (384, 836)]
LIMIAR_VAGA = 0.40                   # fração de branco na vaga: carta virada para cima (0.48 a 0.77)
REGIAO_MENU = (880, 870, 1040, 1015) # onde fica o X (desistir) do menu de ações, na sua vez
LIMIAR_MENU = 0.70
BOTAO_ESQUERDO = (898, 840)          # botão da esquerda do menu de ações: ✓ (passar) ou seta (pagar)
REGIAO_SELO = (220, 660, 380, 750)   # selo "REP" ao lado das suas cartas: só aparece na mesa
LIMIAR_SELO = 0.70                   # (nas gravações: mesa acima de 0.9; menus e animações abaixo de 0.5)


def _branco_vaga(v, centro):
    x, y = centro
    r = v[y - 22:y + 22, x - 16:x + 16].astype(np.int16)
    return float((r.min(axis=2) > 185).mean())


def referencia(img):
    """Recebe a imagem da janela do jogo (PIL ou array RGB) e devolve array RGB 1920x1080."""
    a = np.asarray(img.convert("RGB")) if hasattr(img, "convert") else img
    if a.shape[1] != REF[0] or a.shape[0] != REF[1]:
        a = cv2.resize(a, REF, interpolation=cv2.INTER_AREA)
    return a


def _tinta(recorte):
    """Máscaras de tinta preta e vermelha dentro da área das cartas (sem encolher a área, para não
    cortar desenhos encostados na borda)."""
    r = recorte.astype(np.int16)
    branco = (r.min(axis=2) > 185).astype(np.uint8)
    fechado = cv2.morphologyEx(branco, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    contornos, _ = cv2.findContours(fechado, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area = np.zeros_like(branco)
    for c in contornos:
        x, y, w, h = cv2.boundingRect(c)
        if w >= 35 and h >= 50:
            cv2.drawContours(area, [c], -1, 1, -1)
    preto = (r.max(axis=2) < 110) & (area > 0)
    vermelho = (r[..., 0] > 140) & (r[..., 1] < 90) & (r[..., 2] < 100) & (area > 0)
    return {"p": preto.astype(np.float32), "v": vermelho.astype(np.float32)}


def _desenhos(recorte):
    """Acha os desenhos (componentes pretos ou vermelhos) em cima do branco das cartas.
    Devolve [(x0, y0, x1, y1, cor, mascara_binaria)] em coordenadas do recorte."""
    r = recorte.astype(np.int16)
    branco = (r.min(axis=2) > 185).astype(np.uint8)
    # área das cartas: o branco com os buracos (os desenhos) preenchidos
    fechado = cv2.morphologyEx(branco, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    contornos, _ = cv2.findContours(fechado, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area_cartas = np.zeros_like(branco)
    for c in contornos:
        x, y, w, h = cv2.boundingRect(c)
        if w < 35 or h < 50:
            continue
        m = np.zeros_like(branco)
        cv2.drawContours(m, [c], -1, 1, -1)
        if branco[m > 0].mean() < 0.45:  # carta virada (o verso com o olho) tem pouco branco
            continue
        area_cartas |= m
    area_cartas = cv2.erode(area_cartas, np.ones((5, 5), np.uint8))
    preto = (r.max(axis=2) < 110)
    vermelho = (r[..., 0] > 140) & (r[..., 1] < 90) & (r[..., 2] < 100)
    saida = []

    def componentes(m, cor, x_off=0, y_off=0, pode_separar=True):
        n, rot, est, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        for i in range(1, n):
            x, y, w, h, area = est[i]
            if (h > 80 or w > 70) and pode_separar:
                # grudou na sombra entre duas cartas (ex.: o ♣ do 6 encostado na carta de cima):
                # tira as linhas finas e procura de novo lá dentro
                sub = cv2.morphologyEx((rot[y:y + h, x:x + w] == i).astype(np.uint8), cv2.MORPH_OPEN,
                                       np.ones((5, 5), np.uint8))
                componentes(sub, cor, x_off + x, y_off + y, pode_separar=False)
                continue
            fino_alto = w >= 3 and h >= 25 and area >= 40  # o "1" do 10 vermelho é bem fino
            if (area < 60 and not fino_alto) or h < 14 or (w < 6 and not fino_alto) or h > 80 or w > 70:
                continue
            saida.append([x + x_off, y + y_off, x + x_off + w, y + y_off + h, cor, (rot[y:y + h, x:x + w] == i)])

    for cor, tinta in (("p", preto), ("v", vermelho)):
        componentes((tinta & (area_cartas > 0)).astype(np.uint8), cor)
    # junta o "1" e o "0" do 10 (lado a lado, mesma altura, mesma cor)
    saida.sort(key=lambda d: d[0])
    juntos = []
    for d in saida:
        if juntos:
            a = juntos[-1]
            altura = min(a[3], d[3]) - max(a[1], d[1])
            if (a[4] == d[4] and -4 <= d[0] - a[2] <= 8 and altura > 0.7 * (d[3] - d[1])
                    and abs((a[3] - a[1]) - (d[3] - d[1])) < 10 and (a[2] - a[0]) < 0.5 * (a[3] - a[1])
                    and (d[3] - d[1]) >= 25):
                x0, y0, x1, y1 = min(a[0], d[0]), min(a[1], d[1]), max(a[2], d[2]), max(a[3], d[3])
                m = np.zeros((y1 - y0, x1 - x0), bool)
                m[a[1] - y0:a[3] - y0, a[0] - x0:a[2] - x0] |= a[5]
                m[d[1] - y0:d[3] - y0, d[0] - x0:d[2] - x0] |= d[5]
                juntos[-1] = [x0, y0, x1, y1, a[4], m]
                continue
        juntos.append(d)
    return [tuple(d) for d in juntos]


def _normalizar(mascara):
    return cv2.resize(mascara.astype(np.float32), TAM, interpolation=cv2.INTER_AREA)


class Leitor:
    def __init__(self, pasta=PASTA_MODELOS):
        self.modelos = []  # (tipo, nome, imagem normalizada)
        self.naipes = {}   # nome -> [máscaras do naipe no tamanho original]
        for arq in sorted(glob.glob(os.path.join(pasta, "*.png"))):
            partes = os.path.basename(arq)[:-4].split("_")
            if len(partes) < 2 or partes[0] not in ("valor", "naipe"):
                continue
            img = cv2.imread(arq, cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            self.modelos.append((partes[0], partes[1], _normalizar(img > 127)))
            if partes[0] == "naipe":
                self.naipes.setdefault(partes[1], []).append((img > 127).astype(np.float32))
        self._modelo_menu = cv2.imread(os.path.join(pasta, "menu_x.png"), cv2.IMREAD_GRAYSCALE)
        self._modelo_selo = cv2.imread(os.path.join(pasta, "selo_rep.png"), cv2.IMREAD_GRAYSCALE)
        self._icones = {}
        for tipo in ("passar", "pagar"):
            m = cv2.imread(os.path.join(pasta, f"menu_{tipo}.png"), cv2.IMREAD_GRAYSCALE)
            if m is not None:
                self._icones[tipo] = (m > 127).astype(np.float32)[8:-8, 8:-8]

    def pode_passar(self, img):
        """Na sua vez: o botão da esquerda do menu mostra ✓ (dá para passar sem pagar) ou a seta
        (precisa pagar). Devolve True, False ou None (se não deu para saber)."""
        if len(self._icones) != 2:
            return None
        x, y = BOTAO_ESQUERDO
        r = referencia(img)[y - 32:y + 32, x - 32:x + 32].astype(np.int16)
        a = (r.max(axis=2) > 130).astype(np.float32)
        notas = {t: float(cv2.matchTemplate(a, m, cv2.TM_CCOEFF_NORMED).max()) for t, m in self._icones.items()}
        if max(notas.values()) < 0.5:
            return None
        return notas["passar"] > notas["pagar"]

    def mesa_na_tela(self, img):
        """Você está numa mesa com o canto das cartas visível (o selo REP aparece). Em menus e
        animações o selo não aparece."""
        if self._modelo_selo is None:
            return False
        cinza = cv2.cvtColor(referencia(img), cv2.COLOR_RGB2GRAY)
        x0, y0, x1, y1 = REGIAO_SELO
        return float(cv2.matchTemplate(cinza[y0:y1, x0:x1], self._modelo_selo, cv2.TM_CCOEFF_NORMED).max()) >= LIMIAR_SELO

    def _naipe_perto(self, tinta, val):
        """Procura o naipe na janela logo abaixo do valor, deslizando os modelos (acha o naipe
        mesmo quando ele encosta na borda da carta de cima). Devolve (nome, nota)."""
        cor = val["cor"]
        hv = val["y1"] - val["y0"]
        m = tinta[cor]
        x0, x1 = max(0, val["x0"] - int(0.2 * hv)), min(m.shape[1], val["x1"] + int(0.95 * hv))
        y0, y1 = max(0, val["y1"] - int(0.3 * hv)), min(m.shape[0], val["y1"] + int(1.25 * hv))
        janela = m[y0:y1, x0:x1]
        melhor = (None, 0.0)
        for nome in ("hd" if cor == "v" else "sc"):
            for t in self.naipes.get(nome, []):
                for esc in (0.8, 0.9, 1.0, 1.1):
                    th = max(8, int(hv * esc * 0.93))
                    tw = max(8, int(th * t.shape[1] / t.shape[0]))
                    if th >= janela.shape[0] or tw >= janela.shape[1]:
                        continue
                    nota = float(cv2.matchTemplate(janela, cv2.resize(t, (tw, th)), cv2.TM_CCOEFF_NORMED).max())
                    if nota > melhor[1]:
                        melhor = (nome, nota)
        return melhor

    def _classificar(self, mascara, cor):
        """Devolve (tipo, nome, nota) do modelo mais parecido."""
        a = _normalizar(mascara).ravel()
        a = a - a.mean()
        melhor = (None, None, -1.0)
        for tipo, nome, m in self.modelos:
            if tipo == "naipe" and ((nome in "hd") != (cor == "v")):
                continue  # copas/ouros são vermelhos; espadas/paus, pretos
            b = m.ravel() - m.mean()
            nota = float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-9))
            if nota > melhor[2]:
                melhor = (tipo, nome, nota)
        return melhor

    def _cartas(self, v, regiao, com_posicao=False):
        x0, y0, x1, y1 = regiao
        recorte = v[y0:y1, x0:x1]
        desenhos = self._desenhos_classificados(recorte)
        valores = [d for d in desenhos if d["tipo"] == "valor"]
        naipes = [d for d in desenhos if d["tipo"] == "naipe"]
        tinta = None
        cartas = []
        for val in sorted(valores, key=lambda d: d["x0"]):
            centro = (x0 + (val["x0"] + val["x1"]) / 2, y0 + (val["y0"] + val["y1"]) / 2)
            # o naipe fica logo abaixo do valor, um pouco para a direita, e tem a mesma cor
            abaixo = [s for s in naipes if 0 <= s["y0"] - val["y1"] + 12 <= 45 and s["cor"] == val["cor"]
                      and -15 <= (s["x0"] + s["x1"]) / 2 - (val["x0"] + val["x1"]) / 2 <= 45]
            if abaixo:
                s = min(abaixo, key=lambda s: s["y0"] - val["y1"])
                naipes.remove(s)
                cartas.append((val["nome"] + s["nome"], centro))
                continue
            if tinta is None:
                tinta = _tinta(recorte)
            nome, nota = self._naipe_perto(tinta, val)
            if nome and nota >= LIMIAR_JANELA:
                cartas.append((val["nome"] + nome, centro))
        return cartas if com_posicao else [c for c, _ in cartas]

    # ---------- vagas, sua vez e aprendizado ----------
    def vagas(self, img):
        """Quantas vagas têm carta virada para cima: (suas, mesa, verso_visivel).
        verso_visivel: a carta virada com o olho está na tela (o canto das cartas está aparecendo)."""
        v = referencia(img)
        mao = [_branco_vaga(v, c) for c in VAGAS_MAO]
        mesa = [_branco_vaga(v, c) for c in VAGAS_MESA]
        return (sum(b > LIMIAR_VAGA for b in mao), sum(b > LIMIAR_VAGA for b in mesa),
                0.06 < mao[0] < 0.35)

    def sua_vez(self, img):
        """É a sua vez quando o menu de ações (com o X de desistir embaixo) aparece no meio de baixo."""
        if self._modelo_menu is None:
            return False
        cinza = cv2.cvtColor(referencia(img), cv2.COLOR_RGB2GRAY)
        x0, y0, x1, y1 = REGIAO_MENU
        return float(cv2.matchTemplate(cinza[y0:y1, x0:x1], self._modelo_menu, cv2.TM_CCOEFF_NORMED).max()) >= LIMIAR_MENU

    def aprender(self, img, mao_certa, mesa_certa):
        """Recebe as cartas certas (lidas pelo Claude) e guarda como modelo novo o desenho do valor
        que o leitor não reconheceu. Só aprende quando tudo bate: as cartas que o leitor leu são as
        mesmas do Claude, cada carta não lida tem um desenho desconhecido na vaga dela, e a cor
        do desenho combina com o naipe. Devolve a lista do que aprendeu."""
        v = referencia(img)
        aprendidos = []
        for regiao, centros, certas in ((REGIAO_MAO, VAGAS_MAO, mao_certa), (REGIAO_MESA, VAGAS_MESA, mesa_certa)):
            if not certas:
                continue
            lidas = self._cartas(v, regiao, com_posicao=True)
            por_vaga = {}
            for carta, (cx, cy) in lidas:
                k = min(range(len(centros)), key=lambda i: abs(centros[i][0] - cx) + abs(centros[i][1] - cy))
                if abs(centros[k][0] - cx) <= 30 and abs(centros[k][1] - cy) <= 35:
                    por_vaga[k] = carta
            if any(k >= len(certas) or certas[k] != c for k, c in por_vaga.items()):
                continue  # o leitor e o Claude discordam numa carta lida: não aprende nada aqui
            x0, y0, x1, y1 = regiao
            desconhecidos = []
            for bx0, by0, bx1, by1, cor, m in _desenhos(v[y0:y1, x0:x1]):
                _, _, nota = self._classificar(m, cor)
                if nota < LIMIAR and 25 <= by1 - by0 <= 80 and bx1 - bx0 >= 10:
                    desconhecidos.append((x0 + (bx0 + bx1) / 2, y0 + (by0 + by1) / 2, cor, m))
            for k, carta in enumerate(certas):
                if k in por_vaga or k >= len(centros):
                    continue
                perto = [d for d in desconhecidos if abs(d[0] - centros[k][0]) <= 25 and abs(d[1] - centros[k][1]) <= 30
                         and (d[2] == "v") == (carta[1] in "hd")]
                if len(perto) != 1:
                    continue
                nome = f"valor_{carta[0]}_auto{int(time.time() * 1000) % 10 ** 9}.png"
                cv2.imwrite(os.path.join(PASTA_MODELOS, nome), (perto[0][3] * 255).astype(np.uint8))
                self.modelos.append(("valor", carta[0], _normalizar(perto[0][3])))
                aprendidos.append(carta)
        return aprendidos

    def _desenhos_classificados(self, recorte):
        saida = []
        for x0, y0, x1, y1, cor, m in _desenhos(recorte):
            tipo, nome, nota = self._classificar(m, cor)
            if nota >= LIMIAR:
                saida.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "tipo": tipo, "nome": nome, "nota": nota,
                              "cor": cor})
                continue
            # não parece nada: pode ser um desenho grudado na borda da carta de cima (o ♣ do 6
            # encostado no 9, o 8 da sua mão encostado na outra carta). Tira as linhas finas e
            # tenta de novo com os pedaços (valores só com o corte mais leve, para não comer o traço).
            for k in (3, 5, 7):
                aberto = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
                n, rot, est, _ = cv2.connectedComponentsWithStats(aberto, connectivity=8)
                achou = False
                for i in range(1, n):
                    sx, sy, w, h, area = est[i]
                    if area < 150 or h < 18:
                        continue
                    t2, n2, nota2 = self._classificar(rot[sy:sy + h, sx:sx + w] == i, cor)
                    if nota2 >= LIMIAR and (t2 == "naipe" or k == 3):
                        saida.append({"x0": x0 + sx, "y0": y0 + sy, "x1": x0 + sx + w, "y1": y0 + sy + h,
                                      "tipo": t2, "nome": n2, "nota": nota2, "cor": cor})
                        achou = True
                if achou:
                    break
        return saida

    def ler(self, img):
        """Devolve (sua_mao, mesa): listas de cartas tipo 'Ah', 'Td', '7c'."""
        v = referencia(img)
        mao = self._cartas(v, REGIAO_MAO)
        mesa = self._cartas(v, REGIAO_MESA)
        return (mao if len(mao) == 2 else []), mesa
