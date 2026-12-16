"""Lugares da mesa, botão do dealer (D) e a sua posição na mão.

A ação no Poker Night anda no sentido horário: depois do dealer vem o small blind, depois o
big blind, e antes do flop o primeiro a falar é quem está logo depois do big blind."""
import math
import os
import re

import cv2
import numpy as np

from mesa import REGIAO_POTE, REGIAO_VOCE, _cor_da_plaquinha, _dentro, plaquinha_ativa

AQUI = os.path.dirname(os.path.abspath(__file__))
CENTRO_MESA = (955, 560)          # centro da mesa (área do jogo, tamanho de referência)
REGIAO_CARTAS = (600, 440, 1300, 700)   # cartas da mesa (texto lido ali não é nome de jogador)
REGIAO_DEALER = (150, 100, 1750, 1000)
_modelo_dealer = None

ACOES = [("SMALL BLIND", "SB"), ("BIG BLIND", "BB"), ("ALL IN", "ALL IN"), ("ALLIN", "ALL IN"),
         ("RAISE", "RAISE"), ("BET", "BET"), ("CALL", "CALL"), ("CHECK", "CHECK"), ("FOLD", "FOLD"),
         ("SHOW CARDS", "SHOW"), ("WINNER", "WINNER")]
JOGOS = ["ROYAL FLUSH", "STRAIGHT FLUSH", "FOUR OF A KIND", "FULL HOUSE", "FLUSH", "STRAIGHT",
         "THREE OF A KIND", "TWO PAIR", "ONE PAIR", "HIGH CARD"]
NAO_SAO_NOMES = {"BOT", "B0T", "8OT", "POT", "SHOP", "SPECTATE", "INVITE", "ADD", "LUC", "CIT", "CITY",
                 "LUCK", "FOLD", "CHECK", "CALL", "RAISE", "BET", "WINNER", "SHOW", "CARDS", "BLIND"}


def _centro(caixa):
    return (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2


def _numero(txt):
    m = re.search(r"\$\s*([0-9][0-9,.]*)", txt)
    if not m:
        return None
    d = re.sub(r"[^0-9]", "", m.group(1))
    return int(d) if d else None


def ler_lugares(v, linhas):
    """Jogadores sentados, a partir do texto lido na mesa. Cada um é um dict com:
    x, y, nome, fichas, ativo (ainda na mão), acao, valor, jogo (mostrado no fim), bot, voce."""
    lugares = []
    textos = [(t.strip(), c) for t, c in linhas if t.strip()]
    # 1) as fichas ("$123" numa plaquinha de cor lisa) marcam cada lugar
    for t, c in textos:
        if re.fullmatch(r"\$[0-9][0-9,.]*", t) and not _dentro(c, REGIAO_POTE):
            voce = _dentro(c, REGIAO_VOCE)
            cor = _cor_da_plaquinha(v, c)
            if not voce and cor is None:
                continue
            x, y = _centro(c)
            ativo = voce or plaquinha_ativa(cor)
            lugares.append({"x": x, "y": y, "fichas": _numero(t), "nome": None, "ativo": ativo,
                            "acao": None, "valor": None, "jogo": None, "bot": False, "voce": voce})
    # 2) nome logo acima das fichas (se as fichas não foram lidas, o nome marca o lugar)
    for t, c in textos:
        limpo = re.sub(r"[^A-Z0-9_]", "", t.upper())
        if len(limpo) < 3 or limpo in NAO_SAO_NOMES or " " in t or "$" in t or _dentro(c, REGIAO_POTE):
            continue
        x, y = _centro(c)
        dono = next((l for l in lugares if abs(l["x"] - x) < 60 and -45 < y - l["y"] < -12), None)
        if dono:
            dono["nome"] = limpo
        elif not _dentro(c, REGIAO_VOCE) and not _dentro(c, REGIAO_CARTAS):
            cor = _cor_da_plaquinha(v, c)
            azul = plaquinha_ativa(cor)
            cinza = cor is not None and np.ptp(cor) < 14 and 70 < cor.mean() < 180
            if azul or cinza:
                lugares.append({"x": x, "y": y + 27, "fichas": None, "nome": limpo, "ativo": bool(azul),
                                "acao": None, "valor": None, "jogo": None, "bot": False, "voce": False})
    # 3) ação e jogo mostrado logo abaixo; selo "BOT" no avatar, ao lado
    for t, c in textos:
        T = t.upper()
        x, y = _centro(c)
        acao = next((cod for chave, cod in ACOES if chave in T), None)
        jogo = next((j for j in JOGOS if j in T), None)
        # "OTZ" é como o "BOT" sai quando o X vermelho de quem desistiu fica em cima
        eh_bot = re.sub(r"[^A-Z0-9]", "", T) in ("BOT", "B0T", "8OT", "OTZ", "BOTZ")
        for l in lugares:
            dx, dy = x - l["x"], y - l["y"]
            if acao and abs(dx) < 100 and 15 < dy < 75 and not l["acao"]:
                l["acao"], l["valor"] = acao, _numero(t)
            elif jogo and abs(dx) < 100 and 15 < dy < 110:
                l["jogo"] = jogo
            elif eh_bot and 110 < abs(dx) < 210 and -15 < dy < 75:
                l["bot"] = True
    for l in lugares:
        l["nome_lido"] = l["nome"]
        if l["voce"]:
            l["nome"] = "(você)"
    return lugares


def achar_dealer(v):
    """Centro do botão D na área do jogo, ou None."""
    global _modelo_dealer
    if _modelo_dealer is None:
        t = cv2.imread(os.path.join(AQUI, "modelos", "botao_dealer.png"))
        _modelo_dealer = cv2.cvtColor(t, cv2.COLOR_BGR2GRAY)
    x0, y0, x1, y1 = REGIAO_DEALER
    g = cv2.cvtColor(np.ascontiguousarray(v[y0:y1, x0:x1]), cv2.COLOR_RGB2GRAY)
    r = cv2.matchTemplate(g, _modelo_dealer, cv2.TM_CCOEFF_NORMED)
    _, nota, _, loc = cv2.minMaxLoc(r)
    if nota < 0.85:
        return None  # fraco: botão em movimento ou escondido
    h, w = _modelo_dealer.shape
    cx, cy = int(loc[0] + x0 + w / 2), int(loc[1] + y0 + h / 2)
    # confere as cores: centro branco e anel vermelho (cerca de 17 px do centro)
    centro = v[cy, cx].astype(int)
    anel = [v[cy, cx - 17].astype(int), v[cy, cx + 17].astype(int), v[cy - 17, cx].astype(int)]
    vermelho = sum(1 for a in anel if a[0] > 150 and a[0] - a[1] > 60 and a[0] - a[2] > 40)
    if centro.min() < 220 or vermelho < 2:
        return None
    return float(cx), float(cy)


def _angulo(l):
    return math.degrees(math.atan2(l["y"] - CENTRO_MESA[1], l["x"] - CENTRO_MESA[0])) % 360


def calcular_posicao(lugares, dealer):
    """Sua posição na mão. Devolve dict ou None:
      categoria: 'cedo', 'meio', 'tarde' ou 'blinds'
      depois_de_voce: quantos jogadores falam depois de você antes do flop
      jogadores: quantos estão sentados na mão
      em_posicao: depois do flop, você é o último a falar entre os que ainda estão na mão
      dealer_e_voce, voce_e_sb, voce_e_bb"""
    if dealer is None or len(lugares) < 2:
        return None
    voce = next((l for l in lugares if l["voce"]), None)
    if voce is None:
        return None
    ordem = sorted(lugares, key=_angulo)
    d = min(ordem, key=lambda l: (l["x"] - dealer[0]) ** 2 + (l["y"] - dealer[1]) ** 2)
    if (d["x"] - dealer[0]) ** 2 + (d["y"] - dealer[1]) ** 2 > 170 ** 2:
        return None  # botão D longe de qualquer jogador: leitura duvidosa
    i = ordem.index(d)
    depois_do_dealer = ordem[i + 1:] + ordem[:i + 1]   # SB, BB, ..., dealer (último)
    n = len(depois_do_dealer)
    if n == 2:  # mano a mano: o dealer é o small blind e fala primeiro antes do flop
        sb, bb = d, depois_do_dealer[0]
        preflop = [sb, bb]
    else:
        sb, bb = depois_do_dealer[0], depois_do_dealer[1]
        preflop = depois_do_dealer[2:] + depois_do_dealer[:2]
    k = len(preflop) - 1 - preflop.index(voce)
    if voce is sb or voce is bb:
        categoria = "blinds"
    elif k <= 2 or (k == 3 and n >= 5):
        categoria = "tarde"
    elif k == 3 or k == 4:
        categoria = "meio"
    else:
        categoria = "cedo"
    ativos_depois = [l for l in depois_do_dealer if l["ativo"] or l["voce"]]
    return {"categoria": categoria, "depois_de_voce": k, "jogadores": n,
            "em_posicao": bool(ativos_depois) and ativos_depois[-1] is voce,
            "dealer_e_voce": d is voce, "voce_e_sb": sb is voce, "voce_e_bb": bb is voce,
            "sb": sb.get("nome"), "bb": bb.get("nome"), "dealer": d.get("nome")}
