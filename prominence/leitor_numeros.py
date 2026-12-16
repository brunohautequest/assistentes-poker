"""Leitura dos números do canto de baixo à esquerda do Prominence Poker (sem o Claude):
  - suas fichas: o número amarelo ao lado da ficha redonda, acima das cartas da mesa;
  - o pote: o número amarelo ao lado do saquinho de dinheiro, embaixo das cartas da mesa.
Usa o leitor de texto do Windows só nos pixels amarelos. Valores como 9.9K viram 9900."""
import os
import re
import sys

import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from leitor_texto import _ler, _loop  # noqa: E402  (leitor de texto do Windows)

REGIAO_FICHAS = (140, 752, 380, 830)  # tela de referência 1920x1080
REGIAO_POTE = (200, 920, 430, 1000)
NUMERO = re.compile(r"^(\d+(?:[.,]\d+)?)([KM]?)$")


def _amarelo(recorte, escuro=False):
    """Pixels amarelos. escuro=True: o dourado mais escuro das apostas em cima dos adversários."""
    r = recorte.astype(np.int16)
    if escuro:
        return (r[..., 0] > 110) & (r[..., 1] > 75) & (r[..., 2] < 70) & (r[..., 0] - r[..., 2] > 80) & (r[..., 0] >= r[..., 1])
    m = (r[..., 0] > 170) & (r[..., 1] > 110) & (r[..., 2] < 120) & (r[..., 0] - r[..., 2] > 100)
    return m


def _texto(recorte):
    m = _amarelo(recorte)
    if m.sum() < 30:
        return ""
    ys, xs = np.nonzero(m)
    m = m[max(0, ys.min() - 4):ys.max() + 5, max(0, xs.min() - 4):xs.max() + 5]
    img = Image.fromarray(np.where(m, 0, 255).astype(np.uint8))
    img = img.resize((img.width * 3, img.height * 3), Image.LANCZOS)
    return _loop.run_until_complete(_ler(ImageOps.expand(img, border=30, fill=255).convert("RGB")))


def converter(texto):
    """'9.9K' -> 9900, '450' -> 450, '1.05K' -> 1050, '2M' -> 2000000. None se não for um número."""
    t = texto.upper().replace(" ", "").replace("O", "0").replace("S", "5").replace(",", ".")
    m = NUMERO.match(t)
    if not m or ("." in m.group(1) and not m.group(2)):
        return None  # número com ponto e sem K/M: a leitura cortou o final
    valor = float(m.group(1)) * {"": 1, "K": 1000, "M": 1000000}[m.group(2)]
    return int(round(valor))


# ---------- leitura por forma (cada caractere comparado com modelos aprendidos) ----------
PASTA_MODELOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos")
TAM = (20, 28)
NOME_ARQ = {".": "ponto"}


def caracteres(recorte, escuro=False):
    """Separa os caracteres amarelos da esquerda para a direita: [(x0, y0, x1, y1, máscara)]."""
    import cv2
    if recorte is None or recorte.ndim != 3 or recorte.shape[0] < 4 or recorte.shape[1] < 4:
        return []  # recorte vazio (marcador colado na borda da tela)
    m = _amarelo(recorte, escuro).astype(np.uint8)
    n, rot, est, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    comps = [(est[i][0], est[i][1], est[i][0] + est[i][2], est[i][1] + est[i][3], rot == i)
             for i in range(1, n) if est[i][4] >= 12]
    if not comps:
        return []
    altura = max(c[3] - c[1] for c in comps)
    base = max(c[3] for c in comps)
    # só o que está na linha do número (o ponto fica embaixo, na linha); tira pedacinhos soltos do fundo
    comps = [c for c in comps if c[3] >= base - 0.35 * altura and (c[3] - c[1]) >= 0.15 * altura]
    comps.sort(key=lambda c: c[0])
    return [(x0, y0, x1, y1, mask[y0:y1, x0:x1]) for x0, y0, x1, y1, mask in comps]


def _normal(mascara):
    import cv2
    return cv2.resize(mascara.astype(np.float32), TAM, interpolation=cv2.INTER_AREA)


class LeitorNumeros:
    def __init__(self, pasta=PASTA_MODELOS):
        import cv2
        import glob
        self.modelos = []
        for arq in glob.glob(os.path.join(pasta, "num_*.png")):
            nome = os.path.basename(arq)[4:-4].split("_")[0]
            nome = "." if nome == "ponto" else nome
            img = cv2.imread(arq, cv2.IMREAD_GRAYSCALE)
            if img is not None:
                self.modelos.append((nome, _normal(img > 127)))

    def _caractere(self, x0, y0, x1, y1, m, altura):
        if (y1 - y0) < 0.45 * altura and (x1 - x0) < 0.45 * altura:
            return ".", 1.0  # pontinho pequeno embaixo
        a = _normal(m).ravel()
        a = a - a.mean()
        por_nome = {}
        for nome, t in self.modelos:
            if nome == ".":
                continue
            b = t.ravel() - t.mean()
            nota = float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-9))
            por_nome[nome] = max(por_nome.get(nome, -1.0), nota)
        if not por_nome:
            return None, -1.0
        ordem = sorted(por_nome.items(), key=lambda x: -x[1])
        nome, nota = ordem[0]
        segunda = ordem[1][1] if len(ordem) > 1 else -1.0
        if nota >= 0.65 and nota - segunda >= 0.05:
            return nome, max(nota, 0.75)  # forma clara, mesmo com nota um pouco menor
        return nome, nota

    def ler_regiao(self, recorte, escuro=False):
        cs = caracteres(recorte, escuro)
        if not cs or not self.modelos:
            return None
        altura = max(c[3] - c[1] for c in cs)
        texto = ""
        for c in cs:
            nome, nota = self._caractere(*c, altura)
            if nome is None or nota < 0.75:
                return None
            texto += nome
        return converter(texto)

    def ler_numeros(self, v):
        """v: tela de referência (array RGB 1920x1080). Devolve (suas_fichas, pote); None no que não leu.
        Lê pela forma dos caracteres; se não der, tenta o leitor de texto do Windows."""
        saida = []
        for x0, y0, x1, y1 in (REGIAO_FICHAS, REGIAO_POTE):
            recorte = v[y0:y1, x0:x1]
            valor = self.ler_regiao(recorte)
            if valor is None:
                valor = converter(_texto(recorte))
            saida.append(valor)
        return tuple(saida)
