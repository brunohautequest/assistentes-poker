"""Reconhece as cartas do Poker Night: as da mesa e as duas da sua mão."""
import glob
import os

import cv2
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
REF_L, REF_A = 1918, 1079  # tamanho de referência da área do jogo

# Regiões dentro da área do jogo (no tamanho de referência)
REGIAO_MESA = (600, 440, 1300, 640)    # x0, y0, x1, y1
REGIAO_MAO = (820, 590, 1140, 840)

ESCALA_MAO1 = 1.1     # as cartas da sua mão são um pouco maiores que as da mesa
ESCALA_MAO2 = 1.05
ANGULO_MAO2 = 24.0    # a segunda carta da mão fica inclinada (graus, sentido horário)
# Jeitos que as cartas da mão aparecem (escala, ângulo): o normal primeiro,
# depois quando ficam maiores (mouse em cima delas)
JEITOS_MAO1 = [(ESCALA_MAO1, 0.0), (1.2, -2.0), (1.3, 0.0)]
JEITOS_MAO2 = [(ESCALA_MAO2, ANGULO_MAO2), (1.2, 18.0), (1.2, ANGULO_MAO2)]
DESLOC_NAIPE = 27.0   # distância do centro do valor até o centro do naipe pequeno
LIMIAR_VALOR = 0.80
LIMIAR_INCLINADA = 0.65   # nota mínima na carta inclinada (com folga sobre o 2º colocado)
LIMIAR_NAIPE = 0.70
RAIO_NAIPE = 21           # meia largura da janela onde o naipe pequeno é procurado


def area_do_jogo(img, com_posicao=False):
    """Recebe o print da janela do Discord (PIL) e devolve só a área do Poker Night,
    no tamanho de referência, como array RGB. Devolve None se não achar.
    Com com_posicao=True devolve também onde a área está no print: (x0, y0, x1, y1)."""
    a = np.asarray(img.convert("RGB"))
    g = a.max(axis=2)
    h, w = g.shape

    def maior_trecho(claro, folga=25):
        """Maior trecho de 'claro', aceitando buracos pequenos (até 'folga' pixels)."""
        trechos, ini, fim = [], None, None
        for i, c in enumerate(claro):
            if c:
                if ini is None:
                    ini = i
                elif i - fim > folga:
                    trechos.append((ini, fim + 1))
                    ini = i
                fim = i
        if ini is not None:
            trechos.append((ini, fim + 1))
        return max(trechos, key=lambda t: t[1] - t[0]) if trechos else (0, 0)

    faixa = g[int(h * 0.4):int(h * 0.6)]
    x0, x1 = maior_trecho((faixa > 8).mean(axis=0) > 0.9)
    if x1 - x0 < 400:
        return (None, None) if com_posicao else None
    coluna = g[:, x0:x1]
    y0, y1 = maior_trecho((coluna > 8).mean(axis=1) > 0.9)
    alt = round((x1 - x0) * REF_A / REF_L)  # o jogo é sempre 16:9
    if abs((y1 - y0) - alt) > alt * 0.08 or y0 + alt > h:
        return (None, None) if com_posicao else None
    y1 = y0 + alt
    v = a[y0:y1, x0:x1]
    if v.shape[1] != REF_L or v.shape[0] != REF_A:
        v = cv2.resize(v, (REF_L, REF_A), interpolation=cv2.INTER_AREA)
    if com_posicao:
        return v, (x0, y0, x1, y1)
    return v


class LocalizadorArea:
    """Acha a área do jogo e guarda a posição: procurar de novo só a cada poucos segundos
    (ou quando o tamanho da janela muda) deixa cada leitura bem mais rápida."""

    def __init__(self, validade=3.0):
        self.validade = validade
        self._pos = None
        self._tam = None
        self._quando = 0.0

    def achar(self, img):
        """Igual a area_do_jogo(img, com_posicao=True)."""
        import time
        agora = time.time()
        if self._pos and img.size == self._tam and agora - self._quando < self.validade:
            x0, y0, x1, y1 = self._pos
            v = np.asarray(img.crop((x0, y0, x1, y1)).convert("RGB"))
            if v.shape[1] != REF_L or v.shape[0] != REF_A:
                v = cv2.resize(v, (REF_L, REF_A), interpolation=cv2.INTER_AREA)
            return v, self._pos
        v, pos = area_do_jogo(img, com_posicao=True)
        self._pos, self._tam, self._quando = pos, img.size, agora
        return v, pos


def _perfil_naipe(janela):
    """Larguras da parte de cima do naipe (do topo até a parte mais larga), em 10 pontos, de 0 a 1."""
    b = (janela > 110).astype(np.uint8)
    n, rot, st, cen = cv2.connectedComponentsWithStats(b, 8)
    if n < 2:
        return None
    h, w = b.shape
    i = max(range(1, n), key=lambda k: st[k, 4] - 0.5 * ((cen[k][0] - w / 2) ** 2 + (cen[k][1] - h / 2) ** 2) ** 0.5)
    m = rot == i
    larg = np.array([np.ptp(np.where(m[r])[0]) + 1 for r in range(h) if m[r].any()], dtype=float)
    topo = int(np.argmax(larg >= 0.95 * larg.max()))
    parte = larg[: topo + 1]
    if len(parte) < 4:
        return None
    x = np.linspace(0, len(parte) - 1, 10)
    return np.interp(x, np.arange(len(parte)), parte) / larg.max()


def _assinatura(v, regiao):
    """Miniatura da região, para saber rápido se ela mudou."""
    x0, y0, x1, y1 = regiao
    return v[y0:y1:4, x0:x1:4].astype(np.int16)


def _parecidas(a, b):
    return a.shape == b.shape and np.abs(a - b).mean() < 1.5 and (np.abs(a - b) > 40).mean() < 0.002


def tinta(v):
    """Imagem onde o desenho das cartas (preto ou vermelho) fica claro e o fundo branco fica escuro."""
    return (255 - v.min(axis=2)).astype(np.uint8)


def _girar(t, angulo):
    if not angulo:
        return t
    h, w = t.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), -angulo, 1.0)
    cos, sen = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * sen + w * cos + 1), int(h * cos + w * sen + 1)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(t, m, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=0)


class Reconhecedor:
    def __init__(self, pasta=os.path.join(AQUI, "modelos")):
        self.valores = {}
        self.naipes = {}
        self.naipes2 = {}  # naipes recortados direto da 2ª carta da mão (já inclinados)
        for f in glob.glob(os.path.join(pasta, "*.png")):
            nome = os.path.splitext(os.path.basename(f))[0]
            img = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
            tipo, k = nome.split("_")
            destino = {"valor": self.valores, "naipe": self.naipes, "naipe2": self.naipes2}.get(tipo)
            if destino is not None:  # outros arquivos da pasta (ex.: botão do dealer) não são cartas
                destino[k] = img
        self._cache = {}
        self._mesa_antes = None   # (assinatura da região, resultado)
        self._mao_antes = None

    def _modelo(self, tipo, k, escala, angulo):
        chave = (tipo, k, escala, angulo)
        if chave not in self._cache:
            if tipo == "naipe" and angulo > 10 and k in self.naipes2:
                t = self.naipes2[k]
                if escala != ESCALA_MAO2:
                    f = escala / ESCALA_MAO2
                    t = cv2.resize(t, None, fx=f, fy=f, interpolation=cv2.INTER_LINEAR)
                self._cache[chave] = _girar(t, angulo - ANGULO_MAO2)
                return self._cache[chave]
            t = (self.valores if tipo == "valor" else self.naipes)[k]
            if escala != 1.0:
                t = cv2.resize(t, None, fx=escala, fy=escala, interpolation=cv2.INTER_LINEAR)
            self._cache[chave] = _girar(t, angulo)
        return self._cache[chave]

    def _achar_valores(self, ink, escala, angulo):
        """Mapa do melhor valor em cada posição: devolve lista de (nota, x_centro, y_centro, valor).
        Na carta inclinada, aceita também uma nota um pouco menor (a partir de 0,65) quando o
        valor fica bem à frente do segundo colocado naquele lugar (pelo menos 0,12)."""
        inclinada = angulo > 10
        piso = LIMIAR_INCLINADA if inclinada else LIMIAR_VALOR - 0.1
        achados, mapas = [], {}
        for k in self.valores:
            t = self._modelo("valor", k, escala, angulo)
            if t.shape[0] >= ink.shape[0] or t.shape[1] >= ink.shape[1]:
                continue
            r = cv2.matchTemplate(ink, t, cv2.TM_CCOEFF_NORMED)
            mapas[k] = (r, t.shape)
            ys, xs = np.where(r >= piso)
            for y, x in zip(ys, xs):
                achados.append((float(r[y, x]), x + t.shape[1] / 2, y + t.shape[0] / 2, k))
        achados.sort(reverse=True)

        def segundo_lugar(cx, cy, k):
            melhor = 0.0
            for k2, (r, (h, w)) in mapas.items():
                if k2 == k:
                    continue
                x, y = int(cx - w / 2), int(cy - h / 2)
                trecho = r[max(y - 10, 0):y + 11, max(x - 10, 0):x + 11]
                if trecho.size:
                    melhor = max(melhor, float(trecho.max()))
            return melhor

        escolhidos = []
        for a in achados:
            if a[0] < piso:
                break
            if not all((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2 > (35 * escala) ** 2 for b in escolhidos):
                continue
            if a[0] >= LIMIAR_VALOR or (inclinada and a[0] - segundo_lugar(a[1], a[2], a[3]) >= 0.12):
                escolhidos.append(a)
        return escolhidos

    @staticmethod
    def _contorno(img):
        """Só a borda do desenho (para diferenciar paus de espadas pelo formato)."""
        b = (img > 110).astype(np.uint8) * 255
        return cv2.morphologyEx(b, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))

    def _naipe(self, v_rgb, ink, cx, cy, escala, angulo):
        rad = np.radians(angulo)
        d = DESLOC_NAIPE * escala
        nx, ny = cx - d * np.sin(rad), cy + d * np.cos(rad)
        r = int(RAIO_NAIPE * escala)
        x0, y0 = int(max(nx - r, 0)), int(max(ny - r, 0))
        x1, y1 = int(min(nx + r, ink.shape[1])), int(min(ny + r, ink.shape[0]))
        janela = ink[y0:y1, x0:x1]
        cor = v_rgb[y0:y1, x0:x1].astype(int)
        marca = janela > 90
        if marca.sum() < 20:
            return None, 0.0
        # Cor do naipe: conta pixels claramente pretos e claramente vermelhos. Rosa/magenta (brilhos
        # de animação passando por cima da carta) não conta como vermelho; o verde da mesa não conta.
        px = cor[marca]
        pretos = int((px.max(axis=1) < 110).sum())
        vermelhos = int(((px[:, 0] - px[:, 1] > 60) & (px[:, 2] - px[:, 1] < 60)).sum())
        vermelho = vermelhos > pretos
        candidatos = "hd" if vermelho else "sc"
        # Paus e espadas são parecidos: além da imagem, compara também só o contorno
        janela_contorno = None if vermelho else self._contorno(janela)
        notas, formato = {}, {}
        for k in candidatos:
            notas[k], formato[k] = 0.0, 0.0
            for de in (0.95, 1.0, 1.05):          # pequenas variações de tamanho e inclinação
                for da in (-2.0, 0.0, 2.0):
                    t = self._modelo("naipe", k, round(escala * de, 3), angulo + da)
                    if t.shape[0] > janela.shape[0] or t.shape[1] > janela.shape[1]:
                        continue
                    notas[k] = max(notas[k], float(cv2.matchTemplate(janela, t, cv2.TM_CCOEFF_NORMED).max()))
                    if janela_contorno is not None:
                        formato[k] = max(formato[k], float(cv2.matchTemplate(
                            janela_contorno, self._contorno(t), cv2.TM_CCOEFF_NORMED).max()))
        if not vermelho and abs(angulo) < 5:
            # Carta reta: o perfil de larguras separa bem paus (gomo de cima e depois um salto)
            # de espadas (vai alargando aos poucos)
            p = _perfil_naipe(janela)
            if p is not None:
                dist = {k: float(((p - self._perfil_modelo(k)) ** 2).sum()) for k in "sc"}
                k1 = min(dist, key=dist.get)
                if abs(dist["s"] - dist["c"]) >= 0.008 and notas[k1] >= LIMIAR_NAIPE:
                    return k1, notas[k1]
        total = {k: notas[k] + formato[k] for k in candidatos}
        (k1, t1), (_, t2) = sorted(total.items(), key=lambda x: -x[1])
        if notas[k1] < LIMIAR_NAIPE or t1 - t2 < 0.02:   # fraco ou em dúvida entre dois naipes
            return None, notas[k1]
        return k1, notas[k1]

    def _perfil_modelo(self, k):
        chave = ("perfil", k)
        if chave not in self._cache:
            self._cache[chave] = _perfil_naipe(self.naipes[k])
        return self._cache[chave]

    def _ler_regiao(self, v, regiao, escala, angulo):
        x0, y0, x1, y1 = regiao
        sub = v[y0:y1, x0:x1]
        ink = tinta(sub)
        cartas = []
        for nota, cx, cy, valor in self._achar_valores(ink, escala, angulo):
            # carta acinzentada (mão encerrada ou você desistiu): ignora
            r = int(20 * escala)
            fundo = sub[int(max(cy - r, 0)):int(cy + r), int(max(cx - r, 0)):int(cx + r)].min(axis=2)
            if fundo.size == 0 or np.percentile(fundo, 85) < 200:
                continue
            naipe, _ = self._naipe(sub, ink, cx, cy, escala, angulo)
            if naipe:
                cartas.append((cx + x0, cy + y0, valor + naipe, nota))
        return cartas

    def ler(self, v):
        """Recebe a área do jogo (array RGB, tamanho de referência).
        Devolve (mesa, mao, mao_normal): listas de cartas tipo 'Ah', 'Td', '7c', e se a mão
        foi lida na posição normal (mais confiável do que com o mouse em cima das cartas)."""
        # Se a parte da tela não mudou desde a última leitura, reaproveita o resultado
        assin_mesa = _assinatura(v, REGIAO_MESA)
        if self._mesa_antes is not None and _parecidas(assin_mesa, self._mesa_antes[0]):
            mesa_txt = self._mesa_antes[1]
        else:
            mesa = self._ler_regiao(v, REGIAO_MESA, 1.0, 0.0)
            mesa.sort(key=lambda c: c[0])
            mesa_txt = [c[2] for c in mesa]
            self._mesa_antes = (assin_mesa, mesa_txt)

        assin_mao = _assinatura(v, REGIAO_MAO)
        if self._mao_antes is not None and _parecidas(assin_mao, self._mao_antes[0]):
            return mesa_txt, self._mao_antes[1], self._mao_antes[2]
        # a 2ª carta (inclinada) primeiro; a 1ª tem que estar à esquerda dela
        c2, j2 = self._uma_carta(v, JEITOS_MAO2)
        c1, j1 = self._uma_carta(v, JEITOS_MAO1, a_esquerda_de=c2)
        mao_txt = [c[2] for c in (c1, c2) if c]
        normal = (j1 == 0 and j2 == 0)
        self._mao_antes = (assin_mao, mao_txt, normal)
        return mesa_txt, mao_txt, normal

    def _uma_carta(self, v, jeitos, a_esquerda_de=None):
        for i, (escala, angulo) in enumerate(jeitos):
            achadas = self._ler_regiao(v, REGIAO_MAO, escala, angulo)
            if a_esquerda_de:
                achadas = [c for c in achadas if c[0] < a_esquerda_de[0] - 25]
            if achadas:
                return max(achadas, key=lambda c: c[3]), i
        return None, None
