"""Decisão de jogada do Prominence Poker, feita dentro do app (sem API), no estilo equilibrado.

Usa o que a janelinha lê da tela: suas cartas, a mesa, o pote, suas fichas, se dá para passar (✓),
quanto falta pagar e quantos adversários ainda estão na mão. A conta principal:
  - antes do flop: a força da mão inicial (entre as X% melhores) e o preço para entrar;
  - depois do flop: a chance de vencer contra quem ainda está na mão (e, se alguém apostou,
    contra as mãos mais fortes que um apostador costuma ter) comparada com o preço:
    preço = valor a pagar / (pote + valor a pagar). Se a chance for maior que o preço, pagar compensa.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import estrategia as E  # noqa: E402  (motor de probabilidades)

SIMULACOES = 3000


def fichas_txt(x):
    return f"{x:,}".replace(",", ".")


def _arredondar(v):
    if v >= 5000:
        return int(round(v / 500.0) * 500)
    if v >= 500:
        return int(round(v / 50.0) * 50)
    return max(10, int(round(v / 10.0) * 10))


def _sugestao(acao, explicacao, valor=None, **extra):
    r = {"acao": acao, "valor": valor, "explicacao": explicacao}
    r.update(extra)
    return r


def _do_motor(acao, detalhe, fichas, info):
    """Converte a resposta do motor do assistente do Discord (texto com $) para o formato daqui."""
    texto = re.sub(r"\$(\d+)", lambda m: fichas_txt(int(m.group(1))), detalhe)
    if acao.startswith("RAISE"):
        m = re.search(r"\$(\d+)", acao)
        return _sugestao("RAISE", texto, int(m.group(1)) if m else None, **info)
    if acao.startswith("CALL (ALL IN"):
        return _sugestao("CALL", texto + " (pagar é ir all-in)", **info)
    if acao.startswith("ALL IN"):
        return _sugestao("ALL IN", texto, fichas, **info)
    if acao.startswith("CALL"):
        return _sugestao("CALL", texto, **info)
    return _sugestao(acao.split()[0], texto, **info)


def decidir(mao, mesa, vencer, pote, fichas, pode_passar, pagar, adversarios, maior_aposta=None, big_blind=None,
            aumentou=True, posicao=None, aumentou_antes=False):
    """Como _decidir_base, e no fim da explicação uma linha "Por quê: ..." para aprender enquanto joga."""
    s = _decidir_base(mao, mesa, vencer, pote, fichas, pode_passar, pagar, adversarios, maior_aposta, big_blind,
                      aumentou, posicao, aumentou_antes)
    if not s or "Por quê:" in s.get("explicacao", ""):
        return s
    if mesa and s.get("chance") is not None:
        porque = E.porque_pos_flop(s["acao"], s["chance"], s.get("para_pagar") or 0, s.get("pote") or 0,
                                   s.get("adversarios_na_mao") or 1, mao, mesa, fmt=fichas_txt)
    elif not mesa:
        porque = E.porque_da_mao(E.notacao(mao))
        if E.poucas_fichas(mesa, fichas, big_blind):
            porque = (E.porque_poucas_fichas(s["acao"], s.get("para_pagar") or 0, s.get("pote") or 0) + " " + porque).strip()
    else:
        porque = ""
    if porque:
        s["explicacao"] += "\nPor quê: " + porque
    return s


def _decidir_base(mao, mesa, vencer, pote, fichas, pode_passar, pagar, adversarios, maior_aposta=None, big_blind=None,
                  aumentou=True, posicao=None, aumentou_antes=False):
    """Devolve a sugestão {acao, valor, explicacao, ...} ou None se faltar o essencial.
    vencer: {n: chance de vencer contra n adversários} (já calculada pela janelinha).
    aumentou: antes do flop, se algum adversário aumentou (seta verde); senão, pagar é só completar o blind.
    posicao: {categoria: cedo/meio/tarde/blinds, depois_de_voce, voce_e_sb, voce_e_bb} ou None.
    aumentou_antes: antes do flop, se você já aumentou nesta mão (agora é re-aumento contra você).
    Antes do flop, com o big blind conhecido, usa o mesmo motor do assistente do Discord: tabela de
    equilíbrio (CFR) pela posição e pilha e, com até 12 big blinds, o modo de poucas fichas (all-in ou desiste)."""
    if len(mao) == 2 and not mesa and big_blind and pode_passar is not None:
        n = max(1, min(5, adversarios or 2))
        pagar_pf = 0 if pode_passar else pagar
        if pagar_pf is not None:
            info = {"adversarios_na_mao": n, "pote": pote or None, "para_pagar": pagar_pf}
            if E.poucas_fichas(mesa, fichas, big_blind):
                acao, detalhe, _ = E.sugerir_poucas_fichas(mao, n, vencer.get(n, 0.5), pote or 0, pagar_pf,
                                                           big_blind, fichas, posicao)
            else:
                acao, detalhe, _ = E.sugerir_preflop(mao, n, pote or 0, pagar_pf, big_blind, fichas, posicao,
                                                     aumentou_antes=aumentou_antes)
            return _do_motor(acao, detalhe, fichas, info)
    if len(mao) != 2 or pode_passar is None:
        return None
    n = max(1, min(5, adversarios or 2))
    if pode_passar:
        pagar = 0
    if pagar is None:
        return None
    pote = pote or 0
    preco = pagar / (pote + pagar) if pagar and (pote + pagar) else 0.0
    tudo = bool(fichas) and pagar >= fichas  # pagar é ir all-in
    info = {"adversarios_na_mao": n, "pote": pote or None, "para_pagar": pagar}

    # ---------------- antes do flop ----------------
    if not mesa:
        a, b = (E.converter(c) for c in mao)
        pct = E.PERCENTIL[(a, b)]
        nota = E.notacao(mao)
        bb = big_blind or maior_aposta or 0
        if pagar == 0:
            if pct <= 0.10 and bb:
                valor = _arredondar(3.5 * bb)
                return _sugestao("RAISE", f"{nota} está entre as 10% melhores mãos: aumente para ~{fichas_txt(valor)} "
                                          "(uns 3,5 big blinds).", valor, **info)
            return _sugestao("CHECK", f"{nota} está entre as {100 * pct:.0f}% melhores; ninguém aumentou: passe e veja o "
                                      "flop de graça.", **info)
        if not aumentou:
            # ninguém aumentou: pagar é só completar o big blind
            if pct <= 0.10 and bb and not tudo:
                valor = _arredondar(3.5 * bb)
                return _sugestao("RAISE", f"{nota} está entre as 10% melhores mãos e ninguém aumentou: aumente para "
                                          f"~{fichas_txt(valor)} (uns 3,5 big blinds).", valor, **info)
            if pct <= 0.50:
                return _sugestao("CALL", f"{nota} está entre as {100 * pct:.0f}% melhores e ninguém aumentou: pague "
                                         f"{fichas_txt(pagar)} para completar o blind e ver o flop.", **info)
            return _sugestao("FOLD", f"{nota} está entre as {100 * pct:.0f}% melhores: mesmo sem aumento, é mão fraca "
                                     "demais para entrar.", **info)
        if pct <= 0.05 and not tudo:
            valor = _arredondar(3 * (maior_aposta or pagar))
            return _sugestao("RAISE", f"{nota} está entre as 5% melhores mãos: aumente para ~{fichas_txt(valor)} "
                                      "(3x a aposta).", valor, **info)
        if tudo:
            limite = 0.08
        elif preco <= 0.20:
            limite = 0.50
        elif preco <= 0.34:
            limite = 0.25
        else:
            limite = 0.10
        if pct <= limite:
            return _sugestao("CALL", f"{nota} está entre as {100 * pct:.0f}% melhores mãos; para pagar {fichas_txt(pagar)} "
                                     f"(preço de {100 * preco:.0f}% do pote), dá para entrar com as {100 * limite:.0f}% "
                                     "melhores.", **info)
        return _sugestao("FOLD", f"{nota} está entre as {100 * pct:.0f}% melhores; para pagar {fichas_txt(pagar)} "
                                 f"(preço de {100 * preco:.0f}% do pote) só valem as {100 * limite:.0f}% melhores.", **info)

    # ---------------- depois do flop ----------------
    chance = vencer.get(n)
    contra = f"contra {n} adversário{'s' if n > 1 else ''}"
    if pagar:
        # quem aposta costuma ter mão melhor que a média: refaz a conta contra essas mãos
        faixa = E.faixa_de_quem_apostou(pagar, pote, False, big_blind)
        if faixa:
            chance = E.chance_de_vencer(mao, mesa, n, SIMULACOES, faixa=faixa)
            contra += " (com quem apostou tendo mão melhor que a média)"
    if chance is None:
        return None
    info["chance"] = chance
    ultima = len(mesa) == 5
    # regras da análise das maiores derrotas: sem jogo feito contra 2+ não aposta; par fraco no river não
    # aposta grande (contra 2+ passa; contra 1, no máximo 1/3 do pote)
    segurar = E._segurar_aposta(mao, mesa, n)
    if pagar == 0 and segurar == "passa":
        motivo = (f"sem jogo feito com as suas cartas contra {n} adversários" if not E.mao_feita(mao, mesa)
                  else f"só um par fraco no river contra {n} adversários")
        return _sugestao("CHECK", f"Sua chance é {100 * chance:.0f}% {contra}, mas {motivo}: passe. Apostar aqui "
                                  "só aumenta um pote em que você provavelmente está atrás.", **info)
    if pagar == 0 and segurar == "pequena":
        if chance >= 0.50:
            valor = _arredondar(pote / 3)
            return _sugestao("BET", f"Par fraco no river contra 1 adversário ({100 * chance:.0f}%): no máximo uma "
                                    f"aposta pequena, ~{fichas_txt(valor)} (1/3 do pote).", valor, **info)
        return _sugestao("CHECK", f"Par fraco no river ({100 * chance:.0f}% {contra}): passe.", **info)
    if pagar == 0:
        if chance >= 0.60:
            valor = _arredondar(0.66 * pote)
            return _sugestao("BET", f"Sua chance é {100 * chance:.0f}% {contra}: aposte ~{fichas_txt(valor)} "
                                    "(2/3 do pote) para ganhar mais.", valor, **info)
        if chance >= 0.50 and not ultima:
            valor = _arredondar(0.5 * pote)
            return _sugestao("BET", f"Sua chance é {100 * chance:.0f}% {contra}: aposte ~{fichas_txt(valor)} "
                                    "(metade do pote).", valor, **info)
        return _sugestao("CHECK", f"Sua chance é {100 * chance:.0f}% {contra}: passe sem pagar.", **info)
    margem = 0.05 if tudo else 0.02
    if chance >= 0.70 and chance >= preco + 0.25 and not tudo and segurar != "passa":
        valor = _arredondar(max(3 * (maior_aposta or pagar), pote))
        return _sugestao("RAISE", f"Sua chance é {100 * chance:.0f}% {contra}, bem acima do preço ({100 * preco:.0f}%): "
                                  f"aumente para ~{fichas_txt(valor)}.", valor, **info)
    if chance >= preco + margem:
        return _sugestao("CALL", f"Sua chance é {100 * chance:.0f}% {contra}; pagar {fichas_txt(pagar)} num pote de "
                                 f"{fichas_txt(pote)} exige {100 * preco:.0f}%: vale pagar.", **info)
    return _sugestao("FOLD", f"Sua chance é {100 * chance:.0f}% {contra}; pagar {fichas_txt(pagar)} num pote de "
                             f"{fichas_txt(pote)} exige {100 * preco:.0f}%: não compensa.", **info)


def decidir_vendo(mao, mesa, chance, pote, fichas, pagar, maior_aposta, bots, desconhecidos):
    """Decisão com as cartas dos bots à vista (VER CARTAS): a chance já é a de verdade contra as mãos deles.
    bots: [(nome, [c1, c2])]; desconhecidos: adversários na mão que não são bots (cartas escondidas)."""
    pote = pote or 0
    preco = pagar / (pote + pagar) if pagar and (pote + pagar) else 0.0
    tudo = bool(fichas) and pagar >= fichas
    vistos = ", ".join(f"{n or 'bot'} {E.bonita(a)} {E.bonita(b)}" for n, (a, b) in bots)
    contra = f"vendo as cartas de {vistos}" + (f" e mais {desconhecidos} com cartas escondidas" if desconhecidos else "")
    info = {"adversarios_na_mao": len(bots) + desconhecidos, "pote": pote or None, "para_pagar": pagar,
            "chance": chance}
    base = f"Sua chance real é {100 * chance:.0f}% ({contra})"
    porque = ("\nPor quê: com as cartas dos bots à vista, a chance não é estimativa: é a conta das cartas que "
              "faltam sair contra as mãos que eles têm de verdade.")
    if not pagar:
        if chance >= 0.6:
            valor = _arredondar(0.66 * pote) if pote else None
            return _sugestao("BET", f"{base}: aposte ~{fichas_txt(valor) if valor else '2/3 do pote'} para ganhar mais."
                             + porque, valor, **info)
        return _sugestao("CHECK", f"{base}: passe sem pagar." + porque, **info)
    if chance >= 0.7 and chance >= preco + 0.25 and not tudo:
        valor = _arredondar(max(3 * (maior_aposta or pagar), pote))
        return _sugestao("RAISE", f"{base}, bem acima do preço ({100 * preco:.0f}%): aumente para ~{fichas_txt(valor)}."
                         + porque, valor, **info)
    if chance >= preco + 0.02:
        return _sugestao("CALL", f"{base}; pagar {fichas_txt(pagar)} exige {100 * preco:.0f}%: vale pagar." + porque,
                         **info)
    return _sugestao("FOLD", f"{base}; pagar {fichas_txt(pagar)} exige {100 * preco:.0f}%: não compensa." + porque,
                     **info)


NUMEROS_REDONDOS = [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 25000, 50000, 100000]


def big_blind_e_posicao(marcadores, pote, adversarios):
    """Antes do flop: o tamanho do big blind e a sua posição, pelos marcadores dos blinds.
    - big blind: a maior aposta azul (blind ou pagamento) enquanto ninguém aumentou; sem marcador,
      o pote do começo da mão (pequeno + grande blind = 1,5 big blind);
    - sua posição: o que VOCÊ pôs no pote = pote - apostas dos adversários (o seu marcador só aparece
      um instante no começo da mão). Se for o big blind, você é o BB; se for metade, o SB; se for zero,
      numa mesa de 3 (você + 2) você é o dealer, a posição mais tarde.
    Só decide a posição quando ninguém aumentou nem desistiu ainda (aí as contas fecham certinho).
    Devolve (big_blind ou None, posicao ou None)."""
    limpo = not any(m["tipo"] in ("aposta", "desistiu") for m in marcadores)
    if any(m["tipo"] == "aposta" for m in marcadores):
        bb = None  # alguém já aumentou: os valores não são mais os blinds
    else:
        azuis = [m["valor"] for m in marcadores if m["tipo"] == "pagou" and m["valor"]]
        bb = max(azuis) if azuis else None
        if bb is None and pote:
            bb = min(NUMEROS_REDONDOS, key=lambda x: abs(x - pote / 1.5))
    if not (limpo and bb and pote):
        return bb, None
    deles = sum(m["valor"] for m in marcadores if not m.get("seu") and m["tipo"] == "pagou" and m["valor"])
    seu = pote - deles
    n = max(1, adversarios or 2)
    if seu >= 0.9 * bb:
        return bb, {"categoria": "blinds", "voce_e_bb": True, "voce_e_sb": False, "depois_de_voce": 0}
    if seu >= 0.4 * bb:
        return bb, {"categoria": "blinds", "voce_e_bb": False, "voce_e_sb": True, "depois_de_voce": 1}
    if seu <= 0.1 * bb and n <= 2:
        return bb, {"categoria": "tarde", "voce_e_bb": False, "voce_e_sb": False, "depois_de_voce": n}
    return bb, None


def quanto_pagar(marcadores, pote, pode_passar, preflop, aposta_sua=None):
    """Valor a pagar: a maior aposta desta rodada nos marcadores dos adversários, menos o que você
    já pôs nesta rodada. Antes do flop, o que você pôs (seu blind) é o que sobra no pote depois de
    tirar as apostas dos adversários. Devolve (pagar, maior_aposta, aumentou), em que aumentou diz se
    algum adversário apostou ou aumentou (seta verde) nesta rodada."""
    seus = [m["valor"] for m in marcadores if m.get("seu") and m["tipo"] != "desistiu" and m["valor"]]
    marcadores = [m for m in marcadores if not m.get("seu")]
    aumentou = any(m["tipo"] == "aposta" for m in marcadores)
    apostas = [m["valor"] for m in marcadores if m["tipo"] != "desistiu" and m["valor"]]
    maior = max(apostas) if apostas else None
    if pode_passar:
        return 0, maior, aumentou
    if not apostas:
        return None, None, aumentou
    if seus:
        aposta_sua = max(seus)  # o seu marcador mostra quanto você já pôs nesta rodada
    if aposta_sua is None:
        aposta_sua = 0
        if preflop and pote:
            aposta_sua = max(0, min(pote - sum(apostas), maior))
    return max(0, maior - aposta_sua), maior, aumentou
