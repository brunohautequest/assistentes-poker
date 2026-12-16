"""Calcula a chance de vencer (simulando milhares de mãos) e sugere a jogada no estilo equilibrado."""
import math
import random
import zlib

import preflop_equilibrio as PE

VALORES = "23456789TJQKA"
NAIPES = "cdhs"
SIMBOLO = {"c": "♣", "d": "♦", "h": "♥", "s": "♠"}
NOME_VALOR = {2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9", 10: "10",
              11: "Valete", 12: "Dama", 13: "Rei", 14: "Ás"}
NOME_VALOR_PLURAL = {2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9", 10: "10",
                     11: "Valetes", 12: "Damas", 13: "Reis", 14: "Ases"}
NOME_JOGO = ["Carta alta", "Um par", "Dois pares", "Trinca", "Sequência", "Flush",
             "Full house", "Quadra", "Straight flush"]
BARALHO = [v + n for v in VALORES for n in NAIPES]


def converter(c):
    return VALORES.index(c[0]) + 2, NAIPES.index(c[1])


def bonita(c):
    """'Td' -> '10♦'"""
    return ("10" if c[0] == "T" else c[0]) + SIMBOLO[c[1]]


def _topo_sequencia(mascara):
    if mascara & (1 << 14):
        mascara |= 2  # Ás também vale 1 (A-2-3-4-5)
    for topo in range(14, 4, -1):
        precisa = 0b11111 << (topo - 4)
        if mascara & precisa == precisa:
            return topo
    return 0


def _pega(lista, n):
    return (lista + [0] * n)[:n]


def avaliar(cartas):
    """Força de um jogo de 5 a 7 cartas [(valor, naipe), ...]. Número maior = jogo melhor."""
    qtd = [0] * 15
    mask_naipe = [0, 0, 0, 0]
    qtd_naipe = [0, 0, 0, 0]
    mascara = 0
    for v, n in cartas:
        qtd[v] += 1
        mask_naipe[n] |= 1 << v
        qtd_naipe[n] += 1
        mascara |= 1 << v
    flush = 0
    for n in range(4):
        if qtd_naipe[n] >= 5:
            mn = mask_naipe[n]
            t = _topo_sequencia(mn)
            if t:
                return (8 << 20) | (t << 16)
            f = [v for v in range(14, 1, -1) if mn >> v & 1][:5]
            flush = (5 << 20) | (f[0] << 16) | (f[1] << 12) | (f[2] << 8) | (f[3] << 4) | f[4]
            break
    quadras, trincas, pares, soltas = [], [], [], []
    for v in range(14, 1, -1):
        q = qtd[v]
        if q == 4:
            quadras.append(v)
        elif q == 3:
            trincas.append(v)
        elif q == 2:
            pares.append(v)
        elif q == 1:
            soltas.append(v)
    if quadras:
        q = quadras[0]
        k = max([v for v in range(2, 15) if qtd[v] and v != q] or [0])
        return (7 << 20) | (q << 16) | (k << 12)
    if trincas and (len(trincas) >= 2 or pares):
        t = trincas[0]
        p = max(trincas[1] if len(trincas) > 1 else 0, pares[0] if pares else 0)
        return (6 << 20) | (t << 16) | (p << 12)
    if flush:
        return flush
    t = _topo_sequencia(mascara)
    if t:
        return (4 << 20) | (t << 16)
    if trincas:
        k = _pega(soltas, 2)
        return (3 << 20) | (trincas[0] << 16) | (k[0] << 12) | (k[1] << 8)
    if len(pares) >= 2:
        p1, p2 = pares[0], pares[1]
        k = max([v for v in range(2, 15) if qtd[v] and v not in (p1, p2)] or [0])
        return (2 << 20) | (p1 << 16) | (p2 << 12) | (k << 8)
    if pares:
        k = _pega(soltas, 3)
        return (1 << 20) | (pares[0] << 16) | (k[0] << 12) | (k[1] << 8) | (k[2] << 4)
    k = _pega(soltas, 5)
    return (k[0] << 16) | (k[1] << 12) | (k[2] << 8) | (k[3] << 4) | k[4]


def nome_do_jogo(mao, mesa):
    """Nome do seu jogo atual, ex.: 'Um par de Ases'."""
    if len(mao) != 2:
        return ""
    if not mesa:
        a, b = (converter(c) for c in mao)
        if a[0] == b[0]:
            return f"Par de {NOME_VALOR_PLURAL[a[0]]} na mão"
        alto = NOME_VALOR[max(a[0], b[0])]
        return f"{alto} alto" + (" (mesmo naipe)" if a[1] == b[1] else "")
    forca = avaliar([converter(c) for c in mao + mesa])
    cat = forca >> 20
    v1 = (forca >> 16) & 15
    v2 = (forca >> 12) & 15
    if cat == 1:
        return f"Um par de {NOME_VALOR_PLURAL[v1]}"
    if cat == 2:
        return f"Dois pares ({NOME_VALOR_PLURAL[v1]} e {NOME_VALOR_PLURAL[v2]})"
    if cat == 3:
        return f"Trinca de {NOME_VALOR_PLURAL[v1]}"
    if cat == 6:
        return f"Full house ({NOME_VALOR_PLURAL[v1]} com {NOME_VALOR_PLURAL[v2]})"
    if cat == 7:
        return f"Quadra de {NOME_VALOR_PLURAL[v1]}"
    if cat == 0:
        return f"Carta alta ({NOME_VALOR[v1]})"
    return NOME_JOGO[cat]


def _chen(a, b):
    """Nota de força das 2 cartas iniciais (fórmula de Chen)."""
    pontos = {14: 10, 13: 8, 12: 7, 11: 6}
    alto, baixo = max(a[0], b[0]), min(a[0], b[0])
    s = pontos.get(alto, alto / 2)
    if alto == baixo:
        s = max(5, s * 2)
    else:
        buraco = alto - baixo - 1
        s -= {0: 0, 1: 1, 2: 2, 3: 4}.get(buraco, 5)
        if buraco <= 1 and alto < 12:
            s += 1
    if a[1] == b[1]:
        s += 2
    return math.ceil(s)


def _tabela_percentil():
    """Para cada par de cartas iniciais: em que fração das melhores mãos ela está (0 = melhor)."""
    todas = [converter(c) for c in BARALHO]
    combos = [(todas[i], todas[j]) for i in range(52) for j in range(i + 1, 52)]
    combos.sort(key=lambda p: (_chen(*p), max(p[0][0], p[1][0]), min(p[0][0], p[1][0])), reverse=True)
    tabela = {}
    for pos, (a, b) in enumerate(combos):
        tabela[(a, b)] = tabela[(b, a)] = (pos + 1) / len(combos)
    return tabela


PERCENTIL = _tabela_percentil()


def _aj(ajustes, chave):
    """Se o ajuste contra os bots (ver perfil.py) está ligado."""
    return bool(ajustes and ajustes.get(chave))


def faixa_de_quem_apostou(pagar, pote, preflop, big_blind, ajustes=None):
    """Quem aposta costuma ter mão melhor que a média. Devolve a fração das melhores mãos
    que o apostador provavelmente tem (ex.: 0.35 = está entre as 35% melhores), ou None.
    Contra bots que aumentam com muita coisa, a faixa antes do flop é mais larga."""
    if not pagar:
        return None
    if preflop:
        if big_blind and pagar <= big_blind:
            return None  # só está pagando o big blind, não houve aumento
        soltos = _aj(ajustes, "aumentos_soltos")
        if big_blind and pagar <= 3 * big_blind:
            return 0.6 if soltos else 0.35
        return 0.4 if soltos else 0.2
    antes = max((pote or 0) - pagar, 1)
    r = pagar / antes
    if r <= 0.35:
        return 0.6
    if r <= 0.6:
        return 0.45
    if r <= 1.0:
        return 0.35
    return 0.25


def chance_de_vencer(mao, mesa, adversarios, simulacoes=2500, faixa=None):
    """Probabilidade (0 a 1) de ganhar contra 'adversarios' com cartas desconhecidas.
    Empates contam como fração do pote. Se 'faixa' for dada, um dos adversários (quem apostou)
    só recebe mãos entre as 'faixa' melhores."""
    adversarios = max(1, adversarios)
    conhecidas = set(mao + mesa)
    resto = [converter(c) for c in BARALHO if c not in conhecidas]
    minha = [converter(c) for c in mao]
    mesa_c = [converter(c) for c in mesa]
    faltam = 5 - len(mesa_c)
    precisa = faltam + 2 * adversarios
    ganhos = 0.0
    sorteio = random.sample
    for _ in range(simulacoes):
        s = sorteio(resto, precisa)
        if faixa:
            for _tentativa in range(40):
                if PERCENTIL[(s[faltam], s[faltam + 1])] <= faixa:
                    break
                s = sorteio(resto, precisa)
        board = mesa_c + s[:faltam]
        eu = avaliar(minha + board)
        melhor_outro = 0
        empates = 0
        perdeu = False
        for i in range(adversarios):
            j = faltam + 2 * i
            o = avaliar(s[j:j + 2] + board)
            if o > eu:
                perdeu = True
                break
            if o == eu:
                empates += 1
            melhor_outro = max(melhor_outro, o)
        if perdeu:
            continue
        ganhos += 1.0 / (1 + empates)
    return ganhos / simulacoes


def chance_contra_conhecidas(mao, mesa, conhecidas, desconhecidos=0, simulacoes=4000):
    """Chance de vencer sabendo as cartas de alguns adversários (lista de pares, ex.: [['As','Kd']]);
    'desconhecidos' adversários recebem cartas ao acaso. Empate conta como fração do pote."""
    usadas = set(mao + mesa + [c for par in conhecidas for c in par])
    resto = [converter(c) for c in BARALHO if c not in usadas]
    minha = [converter(c) for c in mao]
    mesa_c = [converter(c) for c in mesa]
    deles = [[converter(c) for c in par] for par in conhecidas]
    faltam = 5 - len(mesa_c)
    precisa = faltam + 2 * desconhecidos
    ganhos = 0.0
    for _ in range(simulacoes):
        s = random.sample(resto, precisa)
        board = mesa_c + s[:faltam]
        eu = avaliar(minha + board)
        maos = deles + [s[faltam + 2 * i:faltam + 2 * i + 2] for i in range(desconhecidos)]
        melhor, empates = 0, 0
        perdeu = False
        for m in maos:
            o = avaliar(m + board)
            if o > eu:
                perdeu = True
                break
            if o == eu:
                empates += 1
        if not perdeu:
            ganhos += 1.0 / (1 + empates)
    return ganhos / simulacoes


def _arred(x):
    return max(5, int(round(x / 5.0)) * 5)


# ---------------- Tabela de mãos iniciais (antes do flop) ----------------
# Notação: 'AKs' = Ás e Rei do mesmo naipe, 'AKo' = naipes diferentes, '77' = par de 7.
NIVEL_1 = {"AA", "KK", "QQ", "JJ", "AKs", "AKo"}                                  # premium
NIVEL_2 = {"TT", "99", "AQs", "AQo", "AJs", "KQs"}                                # forte
NIVEL_3 = {"88", "77", "ATs", "KJs", "KTs", "QJs", "QTs", "JTs", "AJo", "KQo"}    # boa
NIVEL_4 = {"66", "55", "44", "33", "22", "A9s", "A8s", "A7s", "A6s", "A5s", "A4s", "A3s", "A2s",
           "K9s", "Q9s", "J9s", "T9s", "98s", "87s", "76s", "65s",
           "ATo", "KJo", "KTo", "QJo", "QTo", "JTo"}                              # jogável
NOME_NIVEL = {1: "premium", 2: "forte", 3: "boa", 4: "jogável", 5: "fraca"}
BIG_BLIND_PADRAO = 10  # o Poker Night usa blinds de $5 / $10


def _carregar_config():
    """Opções em config.json (ex.: {"entrada_minima": true})."""
    import json
    import os
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


CONFIG = _carregar_config()


def notacao(mao):
    """['7c', 'Ac'] -> 'A7s'"""
    a, b = mao
    if VALORES.index(a[0]) < VALORES.index(b[0]):
        a, b = b, a
    if a[0] == b[0]:
        return a[0] + b[0]
    return a[0] + b[0] + ("s" if a[1] == b[1] else "o")


NOME_POSICAO = {"cedo": "posição cedo", "meio": "posição do meio", "tarde": "posição tarde",
                "blinds": "nos blinds"}


def _ampla(nota):
    """Mão que vale jogar mano a mano ou roubando os blinds: tem Ás, duas cartas altas,
    ou é do mesmo naipe e com cartas próximas."""
    alto, baixo = sorted((VALORES.index(nota[0]) + 2, VALORES.index(nota[1]) + 2), reverse=True)
    return alto == 14 or baixo >= 9 or (nota.endswith("s") and alto - baixo <= 3)


def nivel_preflop(mao, adversarios, posicao=None):
    """Nível da mão inicial (1 = premium ... 5 = fraca).
    Contra 1 adversário dá para jogar mais mãos. Fora isso, se a posição for conhecida, o ajuste é
    por ela (posição tarde: mais mãos; cedo: menos); se não for, pelo número de adversários."""
    nota = notacao(mao)
    nivel = 5
    for n, grupo in ((1, NIVEL_1), (2, NIVEL_2), (3, NIVEL_3), (4, NIVEL_4)):
        if nota in grupo:
            nivel = n
            break
    categoria = posicao.get("categoria") if posicao else None
    if adversarios <= 1 or categoria == "tarde":
        if nivel in (3, 4):
            nivel -= 1
        elif nivel == 5 and _ampla(nota):
            nivel = 4
    elif categoria == "cedo" or (categoria is None and adversarios >= 4):
        if nivel in (3, 4):
            nivel += 1
    return nivel


# ---------------- Poucas fichas: all-in ou desiste ----------------
LIMITE_POUCAS_FICHAS = 12  # big blinds


def _carregar_ranking_allin():
    """Classificação das mãos para all-in (gerada por gerar_ranking.py): em que fração das
    melhores mãos cada uma está, pela chance de vencer contra 1 mão qualquer."""
    import json
    import os
    try:
        caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos", "ranking_allin.json")
        with open(caminho, encoding="utf-8") as f:
            return {k: v["percentil"] for k, v in json.load(f).items()}
    except Exception:
        return {}


RANKING_ALLIN = _carregar_ranking_allin()


def percentil_allin(mao):
    nota = notacao(mao)
    if nota in RANKING_ALLIN:
        return RANKING_ALLIN[nota]
    return PERCENTIL[(converter(mao[0]), converter(mao[1]))]


def poucas_fichas(mesa, suas_fichas, big_blind):
    """Se está antes do flop com até 12 big blinds (aí o melhor é ir all-in ou desistir)."""
    bb = big_blind or BIG_BLIND_PADRAO
    return not mesa and bool(suas_fichas) and suas_fichas / bb <= LIMITE_POUCAS_FICHAS


def sugerir_poucas_fichas(mao, adversarios, chance, pote, pagar, big_blind, suas_fichas, posicao,
                          ajustes=None):
    """Com poucas fichas: vai all-in com uma faixa de mãos que depende de quantos big blinds você
    tem e de quantos jogadores ainda falam depois de você; senão desiste (ou passa, se der).
    Contra bots que quase não desistem, a faixa é um pouco mais apertada (eles pagam o all-in)."""
    bb = big_blind or BIG_BLIND_PADRAO
    em_bb = suas_fichas / bb
    nota = notacao(mao)
    pct = percentil_allin(mao)  # 0.05 = entre as 5% melhores mãos
    base = f"Você tem só {em_bb:.0f} big blinds: com poucas fichas o melhor é ir all-in ou desistir."
    if pagar <= bb:  # ninguém aumentou: você pode ser o primeiro a ir all-in
        faixa = 0.50 if em_bb <= 5 else 0.38 if em_bb <= 8 else 0.28
        depois = posicao["depois_de_voce"] if posicao else adversarios
        faixa *= 1.4 if depois <= 1 else 1.0 if depois <= 3 else 0.7
        if adversarios <= 1:
            faixa = max(faixa, 0.55)
        if _aj(ajustes, "sem_roubo"):
            faixa *= 0.85  # os bots pagam o all-in com muita coisa
        faixa = min(faixa, 0.75)
        if pct <= faixa:
            return ("ALL IN", f"{base} {nota} está entre as {pct:.0%} melhores mãos; aqui vale all-in "
                              f"com as {faixa:.0%} melhores.", "#34c759")
        if pagar == 0:
            return "CHECK", f"{base} {nota} é fraca demais para all-in; passe de graça.", "#0a84ff"
        return "FOLD", f"{base} {nota} é fraca demais para all-in agora (só as {faixa:.0%} melhores).", "#ff453a"
    # alguém já aumentou ou foi all-in: paga (indo all-in) se a chance compensar
    precisa = min(pagar, suas_fichas) / (pote + min(pagar, suas_fichas)) if pote else 0.5
    if chance >= precisa:
        return ("ALL IN", f"{base} Contra o aumento, sua chance ({chance:.0%}) passa do que precisa "
                          f"({precisa:.0%}).", "#34c759")
    return "FOLD", f"{base} Contra o aumento, sua chance ({chance:.0%}) não chega a {precisa:.0%}.", "#ff453a"


def _sugerir_preflop_niveis(mao, adversarios, pote, pagar, big_blind=None, suas_fichas=None, posicao=None,
                            ajustes=None):
    """(Reserva, se a tabela de equilíbrio não estiver disponível.)
    Decisão antes do flop pela tabela de mãos iniciais. Devolve (acao, detalhe, cor).
    'ajustes' (ver perfil.py) adapta a decisão ao jeito dos bots da mesa."""
    n = max(1, adversarios)
    bb = big_blind or BIG_BLIND_PADRAO
    nivel = nivel_preflop(mao, n, posicao)
    nota = notacao(mao)
    quem = f"{n} adversário" + ("s" if n != 1 else "")
    categoria = posicao.get("categoria") if posicao else None
    onde = f", {NOME_POSICAO[categoria]}" if categoria else ""
    base = f"{nota} é mão {NOME_NIVEL[nivel]} contra {quem}{onde}."
    roubo = categoria == "tarde" or bool(posicao and posicao.get("voce_e_sb"))
    maior = _aj(ajustes, "valor_maior")      # bots pagam muito: aumentos maiores com mão boa
    soltos = _aj(ajustes, "aumentos_soltos")  # bots aumentam com muita coisa

    def aumento(valor, texto):
        if suas_fichas is not None and valor >= suas_fichas:
            return "ALL IN", f"{base} {texto} (isso já é todas as suas fichas).", "#34c759"
        return f"RAISE ~${valor}", f"{base} {texto}", "#34c759"

    if pagar == 0:  # você está no big blind e ninguém aumentou
        if nivel <= 2 or (nivel == 3 and n <= 2):
            if maior:
                return aumento(_arred(bb * 5), "Esses bots pagam muito: aumente bem (cerca de 5x o big blind).")
            return aumento(_arred(bb * 4), "Aumente para cerca de 4x o big blind.")
        return "CHECK", f"{base} Veja o flop de graça.", "#0a84ff"

    if pagar <= bb:  # ninguém aumentou ainda: só os blinds
        if nivel <= 2 or (nivel == 3 and n <= 2):
            if maior:
                return aumento(_arred(bb * 4), "Esses bots pagam muito: aumente bem (cerca de 4x o big blind).")
            return aumento(_arred(bb * 3), "Aumente para cerca de 3x o big blind.")
        if roubo and nivel <= 4 and not _aj(ajustes, "sem_roubo"):
            return aumento(_arred(bb * 2.5), "Poucos jogadores falam depois de você: aumente para "
                                             "roubar os blinds (cerca de 2,5x o big blind).")
        if nivel <= 4:
            extra = (" Esses bots quase nunca desistem, então aumentar para roubar os blinds não funciona: "
                     "entre só pagando.") if roubo and _aj(ajustes, "sem_roubo") else ""
            return f"CALL (${pagar})", f"{base} Entre pagando para ver o flop.{extra}", "#0a84ff"
        return "FOLD", f"{base} Não vale entrar.", "#ff453a"

    # alguém aumentou
    vezes = pagar / bb
    if suas_fichas is not None and pagar >= suas_fichas:  # pagar seria all-in
        if nivel <= 2 or (soltos and nivel == 3):
            extra = " Os bots aumentam com muita coisa." if soltos and nivel == 3 else ""
            return (f"CALL (ALL IN ${suas_fichas})",
                    f"{base} Vale pagar mesmo sendo todas as suas fichas.{extra}", "#0a84ff")
        return "FOLD", f"{base} Não vale arriscar todas as fichas.", "#ff453a"
    if nivel == 1 or (soltos and nivel == 2):
        texto = "Aumente de novo para cerca de 3x a aposta."
        if soltos and nivel == 2:
            texto = "Os bots aumentam com muita coisa: com essa mão, aumente de novo (cerca de 3x)."
        return aumento(_arred(pagar * 3), texto)
    defende = bool(posicao and posicao.get("voce_e_bb")) and nivel == 4 and vezes <= 3
    limite = {2: 8, 3: 6 if soltos else 4, 4: 3 if soltos else 2.5}
    if (nivel in limite and vezes <= limite[nivel]) or defende:
        extra = " No big blind você já pôs fichas, então vale defender." if defende else ""
        if soltos and nivel in (3, 4):
            extra += " Os aumentos desses bots não indicam mão tão forte."
        return f"CALL (${pagar})", f"{base} Pague o aumento de ${pagar} e veja o flop.{extra}", "#0a84ff"
    return "FOLD", f"{base} O aumento de ${pagar} está caro demais para essa mão.", "#ff453a"



# ---------------- "Por quê": explicação para aprender enquanto joga ----------------
def porque_da_mao(nota, em_bb=None):
    """O que essa mão inicial costuma fazer (para explicar a decisão)."""
    v = "23456789TJQKA"
    a, b = v.index(nota[0]) + 2, v.index(nota[1]) + 2
    naipe = nota.endswith("s")
    partes = []
    if len(nota) == 2:
        partes.append("par alto já é forte sozinho" if a >= 10 else
                      "par baixo ou médio ganha principalmente quando vira trinca (cerca de 1 flop em 8)")
    else:
        buraco = a - b - 1
        if a == 14:
            if b >= 10:
                partes.append("Ás com carta alta: quando faz par, costuma ser o par mais alto e com a melhor carta "
                              "de apoio")
            elif naipe:
                partes.append("Ás do mesmo naipe: pode fazer o flush mais alto")
            else:
                partes.append("Ás com carta baixa de naipes diferentes: quando faz par de Ás, perde para quem tem "
                              "Ás com carta melhor")
        elif b >= 10:
            partes.append("duas cartas altas: fazem par alto com frequência")
        if naipe and a != 14:
            partes.append("mesmo naipe: às vezes faz flush")
        if buraco <= 1 and a <= 13 and b >= 4:
            partes.append("cartas seguidas (ou quase): fazem sequência")
        if not naipe and a in (12, 13) and b < 10:
            partes.append("carta alta com carta baixa de naipes diferentes: quando faz o par da carta alta, perde "
                          "para quem tem a mesma carta com apoio melhor")
        elif not naipe and buraco >= 2 and a < 12 and b < 10:
            partes.append("cartas baixas, soltas e de naipes diferentes: raramente fazem jogo forte")
    projeto = (len(nota) == 2 and a < 10) or (naipe and a < 14 and b < 10)
    if em_bb and em_bb <= 25 and projeto:
        partes.append(f"com {em_bb:.0f} big blinds sobram poucas fichas para ganhar depois do flop, então mão "
                      "que depende de melhorar vale menos")
    if not partes:
        return ""
    t = "; ".join(partes)
    return t[0].upper() + t[1:] + "."


def porque_pos_flop(acao, chance, pagar, pote, n, mao, mesa, fmt=lambda x: f"${x}"):
    """Por que a decisão depois do flop: a regra do preço, apostar por valor, quando passar."""
    a = acao.replace("Prévia:", "").split()[0].upper() if acao else ""
    t = []
    if pagar:
        total = pote + pagar
        preco = pagar / total if total else 0.5
        t.append(f"Pagar {fmt(pagar)} para disputar {fmt(total)} exige vencer em pelo menos {preco:.0%} das vezes "
                 f"(valor a pagar ÷ pote com o seu pagamento). Sua chance é {chance:.0%}.")
        if a == "FOLD":
            t.append("Abaixo do preço, pagar perde fichas no longo prazo, mesmo ganhando de vez em quando.")
        elif a == "CALL":
            t.append("Acima do preço, pagar ganha fichas no longo prazo, mesmo perdendo de vez em quando.")
        elif a in ("RAISE", "ALL"):
            t.append("Bem acima do preço: aumentar põe mais fichas no pote enquanto você está na frente.")
        t.append("Quem aposta costuma ter mão melhor que a média, então a chance é calculada contra essas mãos.")
    else:
        if a in ("APOSTE", "BET"):
            t.append(f"Com {chance:.0%} de chance você está na frente: apostar faz mãos piores e quem espera carta "
                     "pagarem; passar daria a próxima carta de graça.")
        elif a == "BLEFE":
            t.append("Com mão fraca, o único jeito de ganhar é o outro desistir; contra 1 adversário (ou falando por "
                     "último) isso acontece o bastante para valer.")
        elif a == "CHECK":
            if n >= 2 and len(mao) == 2 and mesa and not mao_feita(mao, mesa):
                t.append("Contra 2 ou mais adversários, alguém costuma ter algo, e esses jogadores quase nunca "
                         "desistem: sem jogo feito com as suas cartas, aposta só é paga por mão melhor.")
            else:
                t.append(f"Com {chance:.0%} de chance não há vantagem clara: passar é de graça, e uma aposta seria "
                         "paga principalmente por mão melhor.")
    return " ".join(t)


def porque_poucas_fichas(acao, pagar, pote):
    if pagar and acao.startswith(("CALL", "FOLD")) and not acao.startswith("CALL (ALL"):
        return ""
    return ("Com até 12 big blinds, aumentar e depois desistir gasta parte grande das fichas. Indo all-in, muitas "
            "vezes todos desistem e você leva os blinds; quando pagam, a mão escolhida ainda tem boa chance.")


# ---------------- Pré-flop por equilíbrio (tabelas calculadas por CFR, ver gerar_preflop.py) ----------------
NOME_ACAO = {"F": "desistir", "X": "passar", "C": "pagar", "R": "aumentar", "A": "all-in"}
COR_ACAO = {"F": "#ff453a", "X": "#0a84ff", "C": "#0a84ff", "R": "#34c759", "A": "#34c759"}
_cache_faixa = {}


def _pct(freq):
    itens = sorted(((v, t) for t, v in freq.items() if t in NOME_ACAO and v >= 0.01), reverse=True)
    return " · ".join(f"{NOME_ACAO[t]} {v:.0%}" for v, t in itens)


def _faixa(tipo, em_bb, atras, jogadores):
    """Mãos da tabela da mais forte para a mais fraca (com a fração acumulada) e a fração das combinações
    com que o equilíbrio continua (entra, paga ou aumenta) nesta situação."""
    chave = (tipo, PE.pilha_da_tabela(em_bb), atras, jogadores)
    if chave not in _cache_faixa:
        lista = PE.faixa_que_continua(tipo, em_bb, atras, jogadores)
        combos = {n: 6 if len(n) == 2 else 4 if n.endswith("s") else 12 for n, _, _, _ in lista}
        total = sum(combos.values()) or 1
        f0 = sum(c * combos[n] for n, _, c, _ in lista) / total
        _cache_faixa[chave] = (lista, f0)
    return _cache_faixa[chave]


def _ajuste_de_preco(tipo, nota, em_bb, atras, jogadores, aumento_bb, padrao_bb, morto_bb):
    """Aumento maior que o do cálculo: a faixa que continua encolhe na proporção do preço
    (quanto o aumentador arrisca para levar o que já está no pote). Devolve (tipo de ação, texto)."""
    lista, f0 = _faixa(tipo, em_bb, atras, jogadores)
    if not lista:
        return None, ""
    def defesa(x):
        return morto_bb / (morto_bb + x)
    f = f0 * defesa(aumento_bb) / defesa(padrao_bb)
    for n, acumulado, continua, agressivo in lista:
        if n == nota:
            texto = (f"O aumento ({aumento_bb:.1f}x o big blind) é maior que o da tabela ({padrao_bb:g}x): "
                     f"pelo preço, só vale continuar com as {f:.0%} melhores mãos desta tabela "
                     f"(esta está entre as {acumulado:.0%}).")
            if acumulado > f:
                return "F", texto
            return ("R" if agressivo >= 0.5 * max(continua, 1e-9) else "C"), texto
    return None, ""


def sugerir_preflop(mao, adversarios, pote, pagar, big_blind=None, suas_fichas=None, posicao=None,
                    ajustes=None, aumentou_antes=None):
    """Decisão antes do flop pela tabela de equilíbrio (CFR). Devolve (acao, detalhe, cor).
    aumentou_antes: se você já aumentou nesta mão antes do flop (então agora é re-aumento contra você).
    Sem a tabela, usa a tabela antiga de níveis de mão."""
    if not PE.disponivel() or len(mao) != 2:
        return _sugerir_preflop_niveis(mao, adversarios, pote, pagar, big_blind, suas_fichas, posicao, ajustes)
    n = max(1, adversarios)
    bb = big_blind or BIG_BLIND_PADRAO
    nota = notacao(mao)
    em_bb = (suas_fichas / bb) if suas_fichas else 100.0
    pilha_tab = PE.pilha_da_tabela(em_bb)
    sou_bb = bool(posicao and posicao.get("voce_e_bb"))
    sou_sb = bool(posicao and posicao.get("voce_e_sb"))
    atras = posicao.get("depois_de_voce") if posicao else None
    if sou_bb:
        atras = 0
    elif sou_sb:
        atras = 1
    jogadores = (posicao.get("jogadores") if posicao else None) or None
    if jogadores is None:
        jogadores = max(n + 1, (atras or 0) + 1)
    pote_bb = (pote or 0) / bb
    pagar_bb = pagar / bb
    meu_bb = 1.0 if sou_bb else 0.5 if sou_sb else 0.0   # o que você já pôs (blind)
    maior = _aj(ajustes, "valor_maior")
    fator = 1.3 if maior else 1.0
    notas_extra = []
    if maior:
        notas_extra.append("Esses bots pagam muito: aumentos um pouco maiores que os da tabela.")
    if sou_bb:
        onde = "no big blind"
    elif sou_sb:
        onde = "no small blind"
    elif atras is not None:
        onde = f"{atras} jogador{'es' if atras != 1 else ''} fala{'m' if atras != 1 else ''} depois de você"
    else:
        onde = "posição desconhecida (média das posições)"
    base = f"{nota}, {onde}, {em_bb:.0f} big blinds (tabela de {pilha_tab})"

    def valor_aumento(alvo_bb):
        v = _arred(alvo_bb * fator * bb)
        if suas_fichas and v >= 0.45 * suas_fichas:
            return None  # aumento desse tamanho já é quase tudo: vai all-in
        return v

    def por_que(tipo, opcoes, escolha):
        """Explicação para aprender: a lógica da situação, onde a mão fica na faixa e o que ela faz."""
        t = []
        if tipo == "abrir":
            if sou_sb:
                t.append("No small blind só falta o big blind falar e você já pôs meio blind: por isso se entra "
                         "com muitas mãos, várias vezes só completando.")
            elif atras is None:
                t.append("Sem saber a sua posição, uso a média das posições.")
            elif atras >= 4:
                t.append(f"Com {atras} jogadores ainda para falar, é provável que algum tenha mão forte: daqui "
                         "se entra com poucas mãos.")
            else:
                t.append(f"Só {atras} jogador{'es' if atras != 1 else ''} fala{'m' if atras != 1 else ''} depois de "
                         "você: muitas vezes todos desistem e você leva os blinds, então dá para entrar com mais mãos.")
        elif tipo == "bb_limp":
            t.append("O small blind só completou, o que costuma ser mão média. No big blind você vê o flop de "
                     "graça; aumenta com as mãos que estão na frente, para cobrar delas.")
        elif tipo == "bb_varios":
            t.append("Vários entraram só pagando: muita gente para passar. Aumenta só com mão forte; com o resto, "
                     "vê o flop de graça.")
        elif tipo in ("contra_abertura", "contra_abertura_chamada"):
            t.append("Quem aumenta antes do flop costuma ter mão melhor que a média; para continuar, você precisa "
                     "de mão que vá bem contra essas.")
            if sou_bb:
                t.append("No big blind você já pôs 1 big blind e é o último a falar, então paga mais barato: por "
                         "isso defende mais mãos.")
            if tipo == "contra_abertura_chamada":
                t.append("Com alguém que já pagou, o pote é maior, mas são dois adversários.")
            if escolha in ("R", "A"):
                t.append("Re-aumentar com as melhores cobra mais de quem paga com mão pior, e muitas vezes ganha o "
                         "pote na hora.")
        elif tipo == "contra_3bet":
            t.append("Re-aumento depois do seu aumento costuma ser mão forte. Continue só com mãos que vão bem "
                     "contra ele; desistir aqui custa só o seu aumento.")
        elif tipo == "contra_allin":
            total = (pote or 0) + pagar
            preco = pagar / total if total else 0.5
            t.append(f"Pagar custa quase todas as fichas e exige vencer em pelo menos {preco:.0%} das vezes; quem "
                     "vai all-in costuma ter mão forte, então só as melhores pagam.")
        if tipo in ("abrir", "bb_limp", "contra_abertura", "contra_abertura_chamada", "contra_3bet", "contra_allin"):
            tabela = {"contra_allin": "contra_allin_apos_abrir" if aumentou_antes else "contra_allin_frio"}.get(tipo, tipo)
            lista, f0 = _faixa(tabela, em_bb, 1 if (tipo == "abrir" and sou_sb) else atras,
                               2 if (tipo == "abrir" and sou_sb) or tipo == "bb_limp" else jogadores)
            pos = next((acum for n_, acum, _, _ in lista if n_ == nota), None)
            if pos is not None and f0 > 0:
                verbo = {"abrir": "entra", "bb_limp": "aumenta"}.get(tipo, "continua")
                t.append(f"{nota} está entre as {max(pos, 0.01):.0%} melhores mãos para esta situação, e o equilíbrio "
                         f"{verbo} com as {f0:.0%} melhores.")
        mao_txt = porque_da_mao(nota, em_bb)
        if mao_txt:
            t.append(mao_txt)
        if opcoes and max(opcoes.values()) < 0.8:
            t.append("O equilíbrio varia a jogada com essa mão para não ficar previsível; a sugestão segue a mais "
                     "frequente.")
        return " ".join(t)

    def responder(freq, situacao, alvo_bb=None, forcar=None, extra="", tipo=None):
        opcoes = {t: v for t, v in freq.items() if t in NOME_ACAO}
        escolha = forcar or max(opcoes, key=opcoes.get)
        texto = f"{base}, {situacao}. Pelo equilíbrio: {_pct(opcoes)}."
        if extra:
            texto += " " + extra
        if notas_extra and escolha in ("R",):
            texto += " " + " ".join(notas_extra)
        porque = por_que(tipo, opcoes, escolha)
        if porque:
            texto += "\nPor quê: " + porque
        if escolha == "R":
            v = valor_aumento(alvo_bb) if alvo_bb else None
            if v is None:
                escolha = "A"
            else:
                return f"RAISE ~${v}", texto, COR_ACAO["R"]
        if escolha == "A":
            return "ALL IN", texto, COR_ACAO["A"]
        if escolha == "C":
            if pagar == 0:
                return "CHECK", texto, COR_ACAO["X"]
            if suas_fichas is not None and pagar >= suas_fichas:
                return f"CALL (ALL IN ${suas_fichas})", texto, COR_ACAO["C"]
            return f"CALL (${pagar})", texto, COR_ACAO["C"]
        if escolha == "X" or (escolha == "F" and pagar == 0):
            return "CHECK", texto, COR_ACAO["X"]
        return "FOLD", texto, COR_ACAO["F"]

    # 1) ninguém aumentou e você pode passar (big blind)
    if pagar == 0:
        limpers = max(0, round(pote_bb - 2.0)) if pote else 0
        alvo = PE.carregar()["isolar_bb"] + limpers
        if limpers == 0:  # só o small blind completou: é o caso calculado
            freq = PE.consultar("bb_limp", nota, em_bb, 0, 2)
            if freq:
                return responder(freq, "o small blind só completou", alvo_bb=alvo, tipo="bb_limp")
        else:
            # mais gente entrou só pagando: fora do jogo calculado. Aumenta só com as mãos que o
            # equilíbrio re-aumentaria contra um aumento (por valor); senão passa.
            ref = PE.consultar("contra_abertura", nota, em_bb, 0, jogadores)
            if ref:
                valor = ref.get("R", 0) + ref.get("A", 0)
                freq = {"R": valor, "X": 1 - valor}
                return responder(freq, f"{limpers + 1} entraram só pagando", alvo_bb=alvo, tipo="bb_varios",
                                 extra="Com vários que só pagaram (fora do cálculo), aumenta só com as mãos "
                                       "que o equilíbrio re-aumentaria contra um aumento.")
    # 2) ninguém aumentou: só os blinds (e talvez quem entrou só pagando)
    elif pagar_bb <= 1.01:
        limpers = max(0, round(pote_bb - 1.5)) if pote else 0
        if sou_sb and limpers == 0:
            freq = PE.consultar("abrir", nota, em_bb, 1, 2)
            alvo = PE.carregar()["abertura_sb"]
        else:
            freq = PE.consultar("abrir", nota, em_bb, atras, jogadores)
            alvo = PE.carregar()["abertura"] + limpers
        if freq:
            situacao = "ninguém aumentou antes de você"
            if limpers:
                situacao += f" ({limpers} entr{'aram' if limpers > 1 else 'ou'} só pagando; aumento +1 big blind por um)"
            forcar, extra = None, ""
            escolha = max((t for t in freq if t in NOME_ACAO), key=freq.get)
            if (escolha == "R" and _aj(ajustes, "sem_roubo") and atras is not None and atras <= 2
                    and not sou_bb):
                cedo = PE.consultar("abrir", nota, em_bb, 4, max(jogadores, 5))
                if cedo and cedo.get("R", 0) + cedo.get("A", 0) < 0.5:
                    forcar = "C"
                    extra = ("Esses bots quase nunca desistem, então aumentar para roubar os blinds não "
                             "funciona: entre só pagando.")
            return responder(freq, situacao, alvo_bb=alvo, forcar=forcar, extra=extra, tipo="abrir")
    # 3) alguém aumentou
    else:
        d = PE.carregar()
        if aumentou_antes:  # o que você já pôs: o seu aumento (supõe o tamanho da tabela)
            aumento_bb = pagar_bb + (d["abertura_sb"] if sou_sb else d["abertura"])
        else:
            aumento_bb = pagar_bb + meu_bb  # valor total do aumento
        compromete = suas_fichas is not None and (pagar >= suas_fichas or pagar_bb >= 0.45 * em_bb)
        if compromete:
            tipo = "contra_allin_apos_abrir" if aumentou_antes else "contra_allin_frio"
            freq = PE.consultar(tipo, nota, em_bb, atras, jogadores)
            if freq:
                freq = {"C": freq.get("C", 0), "F": freq.get("F", 0)}
                situacao = ("contra um all-in (ou aumento de quase todas as fichas) depois do seu aumento"
                            if aumentou_antes else "contra um all-in (ou aumento de quase todas as fichas)")
                return responder(freq, situacao, tipo="contra_allin")
        elif aumentou_antes:
            freq = PE.consultar("contra_3bet", nota, em_bb, atras, jogadores)
            if freq:
                return responder(freq, "contra o re-aumento depois do seu aumento", alvo_bb=aumento_bb * 2.3,
                                 tipo="contra_3bet")
        else:
            soltos = _aj(ajustes, "aumentos_soltos")
            mesa_tab = (atras + 2) if (soltos and atras is not None) else jogadores
            morto = 1.5 + max(0.0, pote_bb - 1.5 - aumento_bb) if pote else 1.5
            # para achar quem pagou o aumento: sem saber a posição, supõe que você já tinha o big blind
            aumento_det = aumento_bb if posicao else pagar_bb + 1.0
            chamada = pote and (pote_bb - 1.5 - aumento_det) >= 0.7 * aumento_det
            tipo = "contra_abertura_chamada" if chamada else "contra_abertura"
            freq = PE.consultar(tipo, nota, em_bb, atras, mesa_tab)
            if freq is None and chamada:
                tipo, freq = "contra_abertura", PE.consultar("contra_abertura", nota, em_bb, atras, mesa_tab)
            if freq:
                situacao = "contra um aumento" + (" e uma chamada" if tipo == "contra_abertura_chamada" else "")
                if soltos:
                    situacao += " (bots que aumentam com muita coisa: tabela contra o aumento mais solto)"
                padrao = d["abertura_sb"] if sou_bb and atras == 0 and jogadores == 2 else d["abertura"]
                mult = (4 if (sou_sb or sou_bb) else 3) + (1 if tipo == "contra_abertura_chamada" else 0)
                alvo = aumento_bb * mult
                if aumento_bb > 1.5 * padrao:
                    escolha, extra = _ajuste_de_preco(tipo, nota, em_bb, atras, mesa_tab, aumento_bb, padrao, morto)
                    if escolha:
                        return responder(freq, situacao, alvo_bb=alvo, forcar=escolha, extra=extra, tipo=tipo)
                return responder(freq, situacao, alvo_bb=alvo, tipo=tipo)
    return _sugerir_preflop_niveis(mao, adversarios, pote, pagar, big_blind, suas_fichas, posicao, ajustes)


def mao_feita(mao, mesa):
    """Você tem um jogo feito com as SUAS cartas: par na mão, par com a mesa, ou sequência/flush/full
    que use suas cartas. Par só da mesa ou projeto (de flush, de sequência) não contam."""
    if mao[0][0] == mao[1][0]:
        return True
    valores_mesa = [c[0] for c in mesa]
    if any(c[0] in valores_mesa for c in mao):
        return True
    cat = avaliar([converter(c) for c in mao + mesa]) >> 20
    if cat >= 4:
        return len(mesa) < 5 or cat > (avaliar([converter(c) for c in mesa]) >> 20)
    return False


def par_fraco(mao, mesa):
    """Seu jogo é um par só, e não é o par mais alto possível com a mesa (par de cima ou par na mão
    acima de todas as cartas da mesa)."""
    if len(mao) != 2 or not mesa:
        return False
    if avaliar([converter(c) for c in mao + mesa]) >> 20 != 1:
        return False
    maior_mesa = max(VALORES.index(c[0]) for c in mesa)
    if mao[0][0] == mao[1][0]:
        return VALORES.index(mao[0][0]) < maior_mesa  # par na mão abaixo da carta mais alta da mesa
    valores_mesa = [c[0] for c in mesa]
    pares = [VALORES.index(c[0]) for c in mao if c[0] in valores_mesa]
    return not pares or max(pares) < maior_mesa


def _segurar_aposta(mao, mesa, n):
    """Regras da análise das maiores derrotas (bots quase nunca desistem diante de aposta):
    - sem jogo feito contra 2 ou mais adversários: não aposta nem aumenta;
    - par fraco no river: contra 2 ou mais, não aposta; contra 1, só aposta pequena (1/3 do pote).
    Devolve None (pode apostar normalmente), "passa" ou "pequena"."""
    if mesa and n >= 2 and not mao_feita(mao, mesa):
        return "passa"
    if len(mesa) == 5 and par_fraco(mao, mesa):
        return "passa" if n >= 2 else "pequena"
    return None


def sugerir(mao, mesa, adversarios, chance, pote, pagar, suas_fichas=None, big_blind=None, posicao=None,
            ajustes=None, aumentou_antes=None):
    """Sugestão no estilo equilibrado. Devolve (acao, detalhe, cor); o detalhe termina com uma linha
    "Por quê: ..." explicando a lógica da decisão, para aprender enquanto joga.
    'ajustes' (ver perfil.py) adapta a sugestão ao jeito dos bots da mesa."""
    acao, detalhe, cor = _sugerir_base(mao, mesa, adversarios, chance, pote, pagar, suas_fichas, big_blind,
                                       posicao, ajustes, aumentou_antes)
    if pagar is None or not pote or "Por quê:" in detalhe or len(mao) != 2:
        return acao, detalhe, cor
    porque = ""
    if not mesa:
        if poucas_fichas(mesa, suas_fichas, big_blind):
            porque = porque_poucas_fichas(acao, pagar, pote)
        elif detalhe.startswith("Entrada mínima"):
            porque = ("Pela tabela seria desistir, mas você pediu para entrar pagando quando ninguém aumentou "
                      "(jogo com os amigos).")
    else:
        porque = porque_pos_flop(acao, chance, pagar, pote, max(1, adversarios), mao, mesa)
    if porque:
        detalhe += "\nPor quê: " + porque
    return acao, detalhe, cor


def _sugerir_base(mao, mesa, adversarios, chance, pote, pagar, suas_fichas=None, big_blind=None, posicao=None,
                  ajustes=None, aumentou_antes=None):
    """Sugestão no estilo equilibrado, sem a linha "Por quê" (ver sugerir)."""
    maior = _aj(ajustes, "valor_maior")
    n = max(1, adversarios)
    justa = 1.0 / (n + 1)        # chance "média" de cada jogador
    forca = chance / justa       # 1.0 = mão mediana; 2.0 = o dobro da média
    preflop = not mesa

    if pote == 0:
        return "Aguardando…", "Esperando a próxima mão começar.", "#9aa0a6"
    if pagar is None:
        # ainda não é a sua vez: mostra o que fazer se ninguém apostar/aumentar antes de você
        if preflop:
            supor, quando = (big_blind or BIG_BLIND_PADRAO), "Se ninguém aumentar antes de você."
        else:
            supor, quando = 0, "Se ninguém apostar antes de você."
        acao, detalhe, cor = sugerir(mao, mesa, adversarios, chance, pote, supor, suas_fichas, big_blind,
                                     posicao, ajustes)
        return f"Prévia: {acao}", f"{quando} {detalhe}", cor
    if preflop:
        if poucas_fichas(mesa, suas_fichas, big_blind):
            acao, detalhe, cor = sugerir_poucas_fichas(mao, n, chance, pote, pagar, big_blind, suas_fichas,
                                                       posicao, ajustes)
        else:
            acao, detalhe, cor = sugerir_preflop(mao, n, pote, pagar, big_blind, suas_fichas, posicao, ajustes,
                                                 aumentou_antes)
        # Entrada mínima (config.json): ninguém aumentou e entrar custa no máximo o big blind,
        # então paga em vez de desistir (pedido seu, para jogar com os amigos sem ficar chato)
        if acao == "FOLD" and CONFIG.get("entrada_minima") and pagar <= (big_blind or BIG_BLIND_PADRAO):
            return (f"CALL (${pagar})", f"Entrada mínima: ninguém aumentou, então entre pagando ${pagar} "
                                        f"(a tabela sugeriria desistir).", "#0a84ff")
        return acao, detalhe, cor
    if pote is None:  # não consegui ler o pote: uso uma estimativa
        pote = max(3 * pagar, 4 * (big_blind or BIG_BLIND_PADRAO))
    segurar = _segurar_aposta(mao, mesa, n) if len(mao) == 2 else None

    if pagar == 0:
        if segurar == "passa":
            motivo = ("sem jogo feito com as suas cartas contra " + f"{n} adversários" if not mao_feita(mao, mesa)
                      else "só um par fraco no river contra " + f"{n} adversários")
            return ("CHECK", f"Passe: {motivo}. Esses jogadores quase nunca desistem, então apostar aqui só "
                             "aumenta um pote em que você provavelmente está atrás.", "#0a84ff")
        if segurar == "pequena":
            return (f"APOSTE ~${_arred(pote / 3)}", "Par fraco no river contra 1 adversário: no máximo uma "
                                                     "aposta pequena (1/3 do pote); aposta grande só é paga por "
                                                     "mão melhor.", "#34c759")
        forte = chance >= 0.70 or (forca >= 1.9 and chance >= 0.5)
        boa = chance >= 0.5 or forca >= 1.5
        if forte:
            if maior:
                return (f"APOSTE ~${_arred(pote)}", "Mão forte: aposte o tamanho do pote. Esses bots pagam "
                                                    "muito, então aposta alta rende mais fichas.", "#34c759")
            return (f"APOSTE ~${_arred(pote * 0.75)}", "Mão forte: aposte (botão 3/4 do pote) para ganhar "
                                                       "mais fichas.", "#34c759")
        if boa:
            if maior:
                return (f"APOSTE ~${_arred(pote * 0.75)}", "Mão boa: aposte 3/4 do pote. Esses bots pagam "
                                                           "muito.", "#34c759")
            return f"APOSTE ~${_arred(pote * 0.5)}", "Mão boa: aposta média (botão 1/2 do pote).", "#34c759"
        # blefe de vez em quando, no turn/river: contra 1 adversário (~1 a cada 5 mãos), ou contra
        # até 2 quando você é o último a falar (em posição: ~1 a cada 3,5 mãos).
        # Contra bots que quase nunca desistem, não blefa.
        semente = zlib.crc32(("".join(mao) + "".join(mesa[:3])).encode()) % 100
        em_posicao = bool(posicao and posicao.get("em_posicao"))
        limite = 30 if em_posicao else 20
        if (not _aj(ajustes, "sem_blefe") and (n == 1 or (em_posicao and n <= 2)) and len(mesa) >= 4
                and chance < 0.35 and semente < limite):
            quem = "você é o último a falar" if em_posicao else "só tem 1 adversário"
            return (f"BLEFE ~${_arred(pote * 0.5)}",
                    f"Mão fraca, mas {quem}: um blefe de 1/2 do pote pode fazer desistirem.",
                    "#ff9f0a")
        extra = " Contra esses bots não vale blefar: eles quase nunca desistem." if _aj(ajustes, "sem_blefe") else ""
        return "CHECK", f"Mão fraca/média: passe a vez sem apostar.{extra}", "#0a84ff"

    precisa = pagar / (pote + pagar) if pote + pagar > 0 else 0.5
    all_in = suas_fichas is not None and pagar >= suas_fichas
    explica = f"Para valer a pena pagar ${pagar}, você precisa vencer {precisa:.0%} das vezes."

    if not all_in and segurar != "passa" and (chance >= 0.75 or (chance >= precisa + 0.30 and forca >= 1.8)):
        if preflop:
            valor = _arred(pagar * 3)
            return (f"RAISE ~${valor}", f"Mão forte: aumente para cerca de 3x a aposta. {explica}", "#34c759")
        if maior:
            valor = _arred(pagar + (pote + pagar))
            return (f"RAISE ~${valor}", f"Mão forte: aumente bem (cerca do tamanho do pote); esses bots "
                                        f"pagam muito. {explica}", "#34c759")
        valor = _arred(pagar + (pote + pagar) * 0.75)
        return (f"RAISE ~${valor}", f"Mão forte: aumente (botão 3/4 do pote). {explica}", "#34c759")
    if chance >= precisa + 0.05 or (all_in and chance >= precisa):
        return f"CALL (${pagar})", f"Vale a pena pagar. {explica}", "#0a84ff"
    return "FOLD", f"Não vale pagar. {explica}", "#ff453a"
