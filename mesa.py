"""Lê o resto da mesa do Poker Night: pote, quanto falta pagar, se é sua vez e quantos
adversários ainda estão na mão."""
import re

import numpy as np
from PIL import Image

from leitor_texto import ler_linhas, ler_texto, ler_valor

# Regiões dentro da área do jogo (tamanho de referência 1918x1079)
BOTOES = [(600, 1000, 818, 1048), (850, 1000, 1068, 1048), (1100, 1000, 1318, 1048)]
REGIAO_POTE = (780, 380, 1110, 455)
RECORTE_POTE = (820, 395, 1075, 442)   # só o valor do pote (leitura rápida)
REGIAO_SEU_AVATAR = (730, 760, 880, 890)
LIMIAR_RELOGIO = 0.03  # fração mínima de verde do relógio na região do seu avatar
REGIAO_AO_LADO_DO_AVATAR = (560, 790, 720, 850)  # verde aqui = faixa "LEVEL UP!", não o relógio
REGIAO_VOCE = (840, 770, 1090, 895)    # seu nome, suas fichas e o nome da sua mão
AZUL_ATIVO = np.array([82, 101, 159])  # cor da plaquinha de quem ainda está na mão
VERDE_ATIVO = np.array([80, 130, 75])  # a mesma plaquinha nas mesas de tema verde (o feltro é [96, 150, 103])

_VALOR = re.compile(r"^\$[0-9][0-9,.]*$")


def _numero(txt):
    d = re.sub(r"[^0-9]", "", txt.replace("O", "0").replace("o", "0"))
    return int(d) if d else None


def _dentro(caixa, regiao):
    cx, cy = (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2
    return regiao[0] <= cx <= regiao[2] and regiao[1] <= cy <= regiao[3]


def _cor_da_plaquinha(v, caixa):
    """Cor do fundo ao lado do texto (duas faixas, à esquerda e à direita).
    Só vale se o fundo for de cor lisa, como nas plaquinhas dos jogadores; senão devolve None."""
    x0, y0, x1, y1 = (int(c) for c in caixa)
    h = v.shape[0]
    y0, y1 = max(y0, 0), min(y1, h)
    tiras = [v[y0:y1, max(x0 - 22, 0):max(x0 - 6, 0)], v[y0:y1, x1 + 6:x1 + 22]]
    tiras = [t.reshape(-1, 3) for t in tiras if t.size]
    if not tiras:
        return None
    px = np.concatenate(tiras).astype(float)
    if px.std(axis=0).max() > 6:
        return None
    return np.median(px, axis=0)


def plaquinha_ativa(cor):
    """A cor de fundo é a de uma plaquinha de jogador que ainda está na mão (azul, ou verde nas
    mesas de tema verde; a margem do verde é pequena para não confundir com o feltro)."""
    return cor is not None and bool(np.abs(cor - AZUL_ATIVO).max() < 30 or np.abs(cor - VERDE_ATIVO).max() < 10)


def _fracao_verde(v, regiao):
    x0, y0, x1, y1 = regiao
    a = v[y0:y1, x0:x1].astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return float(((g > r) & (r > b + 20) & (g > 150) & (g - b > 50)).mean())


def _relogio_no_avatar(v):
    """Fração do seu avatar coberta pelo relógio verde-claro da vez (0 = sem relógio).
    Se a área logo à esquerda do avatar também estiver verde, é a faixa 'LEVEL UP!' passando por
    cima (ela atravessa a tela), e não o relógio, que fica só dentro da foto: devolve 0."""
    if _fracao_verde(v, REGIAO_AO_LADO_DO_AVATAR) > 0.25:
        return 0.0
    return _fracao_verde(v, REGIAO_SEU_AVATAR)


def ler_botoes(v):
    """Texto dos 3 botões de baixo, ex.: ['CALL ($10)', 'FOLD', 'RAISE']."""
    img = Image.fromarray(v)
    return [ler_texto(img.crop(b), so_branco=True).upper().strip() for b in BOTOES]


def ler_mesa(v, completo=True):
    """v: área do jogo (array RGB, tamanho de referência). Devolve um dicionário.
    completo=False lê só os botões e o pote (bem mais rápido); os jogadores, suas fichas e o
    big blind ficam de fora (None / lista vazia)."""
    info = {"pote": None, "pagar": None, "sua_vez": False, "assentos": [],
            "suas_fichas": None, "big_blind": None, "botoes": []}
    if not completo:
        info.update(_ler_botoes_e_pote(v))
        return info
    info.update(_ler_botoes_e_pote(v))
    info = _ler_texto_da_mesa(v, info)
    # lugares de cada jogador, botão D e a sua posição na mão
    from posicao import achar_dealer, calcular_posicao, ler_lugares
    info["lugares"] = ler_lugares(v, info.get("linhas", []))
    info["dealer"] = achar_dealer(v)
    info["posicao"] = calcular_posicao(info["lugares"], info["dealer"])
    return info


def _ler_botoes_e_pote(v, com_pote=True):
    info = {"pagar": None, "sua_vez": False}

    # Botões de baixo
    img = Image.fromarray(v)
    botoes = ler_botoes(v)
    info["botoes"] = botoes
    esq, meio, dir_ = botoes
    # A sua vez é percebida por qualquer um destes sinais:
    #  1) os botões de jogar (FOLD no meio e RAISE/BET à direita);
    #  2) o painel de aumento aberto (ele esconde os botões);
    #  3) o relógio verde em cima do seu avatar (aparece antes dos botões),
    #     menos no fim da mão, quando o relógio é só para mostrar as cartas (SHOW CARDS).
    botoes_de_jogar = "OLD" in meio and "CHECK" not in meio and dir_.startswith(("RAI", "BET", "CONF", "ALL"))
    painel = any(("1/2" in b or "3/4" in b or "ALL I" in b or b == "CONFIRM") for b in botoes)
    fim_de_mao = any(("SHOW" in b or "SHOV" in b or "ARDS" in b) for b in botoes)
    info["painel_aberto"] = painel
    info["relogio"] = _relogio_no_avatar(v)
    if com_pote:
        info["pote"] = ler_valor(img.crop(RECORTE_POTE))
    # O relógio verde (fatia que vai diminuindo) é o sinal mais firme. Fora da sua vez a área
    # medida nunca passou de 1,6% de verde (ao vivo e nos prints), então 3% basta: o relógio é
    # percebido até sobrar ~5% do tempo. Só vale com a mesa à vista (pote lido): em menus e na
    # loja dá alarme falso; e no fim da mão o relógio é só para mostrar as cartas (SHOW CARDS).
    relogio = info["relogio"] > LIMIAR_RELOGIO and not fim_de_mao and info.get("pote") is not None
    info["sua_vez"] = botoes_de_jogar or painel or relogio
    if esq.startswith(("CALL", "ALL IN", "ALLIN")):
        # tolera o "$" lido como "S" e o "0" lido como "O"
        m = re.search(r"\(?\s*[\$Ss]?\s*([0-9OoIl][0-9OoIl,.]*)\s*\)?\s*$", esq.replace("CALL ANY", ""))
        info["pagar"] = _numero(m.group(1).replace("I", "1").replace("l", "1")) if m else None
        if info["pagar"] is None and ("ALL IN" in esq or "ALLIN" in esq):
            info["pagar_tudo"] = True  # "CALL (ALL IN)": pagar custa todas as suas fichas
    elif esq.startswith("CHECK"):
        info["pagar"] = 0
    return info


def _ler_texto_da_mesa(v, info):
    """Texto da mesa: pote, suas fichas e as plaquinhas (nome/fichas) dos outros jogadores."""
    img = Image.fromarray(v)
    esq = info["botoes"][0] if info.get("botoes") else ""
    textos = []  # (x_centro, y_centro, 'ativo' | 'fora')
    linhas = ler_linhas(img)
    info["linhas"] = [((" ".join(p for p, _ in ln)),
                       (min(c[0] for _, c in ln), min(c[1] for _, c in ln),
                        max(c[2] for _, c in ln), max(c[3] for _, c in ln))) for ln in linhas]
    for linha in linhas:
        frase = " ".join(p for p, _ in linha).upper()
        m = re.search(r"BIG BLIND \$?([0-9][0-9,.]*)", frase)
        if m:
            info["big_blind"] = _numero(m.group(1))
        if any(k in frase for k in PALAVRAS_IGNORAR):
            continue
        for txt, caixa in linha:
            cx, cy = (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2
            if _dentro(caixa, REGIAO_POTE):
                t = re.sub(r"^[sS]", "$", txt).replace("o", "0").replace("O", "0")  # "so" = "$0"
                if _VALOR.match(t) and info["pote"] is None:
                    info["pote"] = _numero(t)
                continue
            if _dentro(caixa, REGIAO_VOCE):
                if _VALOR.match(txt) and _dentro(caixa, REGIAO_SUAS_FICHAS):
                    info["suas_fichas"] = _numero(txt)
                continue
            if not _dentro(caixa, REGIAO_ASSENTOS) or _dentro(caixa, REGIAO_CARTAS_MESA):
                continue
            if len(re.sub(r"[^A-Z0-9]", "", txt.upper())) < 2:
                continue
            cor = _cor_da_plaquinha(v, caixa)
            if cor is None:
                continue
            if plaquinha_ativa(cor):
                textos.append((cx, cy, "ativo"))
            elif np.ptp(cor) < 14 and 70 < cor.mean() < 180:
                textos.append((cx, cy, "fora"))

    # Junta nome e fichas do mesmo jogador (textos próximos = mesma plaquinha)
    assentos = []
    for cx, cy, estado in textos:
        for a in assentos:
            if (a[0] - cx) ** 2 + (a[1] - cy) ** 2 < 90 ** 2:
                if estado == "ativo":
                    a[2] = "ativo"
                break
        else:
            assentos.append([cx, cy, estado])
    info["assentos"] = [tuple(a) for a in assentos]
    if info["pagar"] is None and ("ALL IN" in esq or "ALLIN" in esq):
        info["pagar"] = info["suas_fichas"]  # "CALL (ALL IN)": pagar = colocar todas as suas fichas
    return info


PALAVRAS_IGNORAR = ("BET", "RAISE", "CALL", "CHECK", "WINNER", "ALL IN", "FOLD", "POT", "SHOP",
                    "ADD BOT", "SPECTATE", "INVITE", "BLIND", "SMALL", "BIG ")
REGIAO_SUAS_FICHAS = (880, 810, 1060, 850)
REGIAO_ASSENTOS = (150, 120, 1700, 930)
REGIAO_CARTAS_MESA = (600, 440, 1300, 640)
