"""Relatório do estilo de cada jogador, a partir do registro/jogadas.csv.

Uso:  py -3.12 relatorio.py            (usa registro/jogadas.csv)
      py -3.12 relatorio.py arquivo.csv
"""
import csv
import math
import os
import sys
from collections import defaultdict

AQUI = os.path.dirname(os.path.abspath(__file__))
ARQUIVO = os.path.join(AQUI, "registro", "jogadas.csv")
ARQUIVO_MAOS = os.path.join(AQUI, "registro", "maos.csv")
SAIDA = os.path.join(AQUI, "registro", "relatorio.txt")


def seus_resultados(arquivo=ARQUIVO_MAOS):
    """Placar mão a mão: total, por posição, pela sua decisão antes do flop, por seguir ou não a
    sugestão e no modo de poucas fichas."""
    if not os.path.exists(arquivo):
        return "SEUS RESULTADOS: ainda não há mãos suas registradas."
    with open(arquivo, encoding="utf-8") as f:
        maos = [l for l in csv.DictReader(f) if l.get("resultado", "").lstrip("-").isdigit()]
    if not maos:
        return "SEUS RESULTADOS: ainda não há mãos suas registradas."
    for m in maos:
        m["res"] = int(m["resultado"])
        m["bb_"] = int(m["big_blind"]) if m.get("big_blind", "").isdigit() else 10
        pre = [a for a in m["suas_acoes"].split("; ") if a.startswith("preflop:")]
        m["decisao"] = pre[0].split(":")[1].split()[0] if pre else "(sem ação lida)"

    def bloco(titulo, chave):
        grupos = defaultdict(list)
        for m in maos:
            grupos[chave(m) or "?"].append(m)
        linhas = [titulo]
        for nome, ms in sorted(grupos.items(), key=lambda x: -len(x[1])):
            total = sum(m["res"] for m in ms)
            em_bb = sum(m["res"] / m["bb_"] for m in ms)
            linhas.append(f"  {nome:18s} {len(ms):4d} mãos   {total:+7d} fichas   "
                          f"{em_bb / len(ms) * 100:+7.0f} BB por 100 mãos")
        return linhas

    total = sum(m["res"] for m in maos)
    em_bb = sum(m["res"] / m["bb_"] for m in maos)
    linhas = ["SEUS RESULTADOS",
              f"  {len(maos)} mãos, {total:+d} fichas ({em_bb:+.0f} big blinds, "
              f"{em_bb / len(maos) * 100:+.0f} BB por 100 mãos)"]
    if len(maos) < 100:
        linhas.append("  (Com menos de 100 mãos o resultado ainda é muito influenciado pela sorte.)")
    linhas.append("")
    linhas += bloco("Por posição:", lambda m: m["posicao"])
    linhas += bloco("Pela sua decisão antes do flop:", lambda m: m["decisao"])
    linhas += bloco("Seguiu a sugestão do assistente?", lambda m: m["seguiu"].replace("-", "sem sugestão lida"))
    linhas += bloco("Modo de poucas fichas (all-in ou desiste):", lambda m: m["poucas_fichas"])
    ordem = sorted(maos, key=lambda m: m["res"])
    ganhos = [m for m in ordem[::-1] if m["res"] > 0][:3]
    perdas = [m for m in ordem if m["res"] < 0][:3]
    linhas.append("Maiores ganhos: " + (", ".join(f"{m['cartas']} ({m['res']:+d})" for m in ganhos) or "nenhum"))
    linhas.append("Maiores perdas: " + (", ".join(f"{m['cartas']} ({m['res']:+d})" for m in perdas) or "nenhuma"))
    return "\n".join(linhas)

DECISOES = {"FOLD", "CHECK", "CALL", "BET", "RAISE", "ALL IN"}
ENTRA = {"CALL", "BET", "RAISE", "ALL IN"}
AUMENTA = {"BET", "RAISE", "ALL IN"}
MINIMO = 15  # mãos com decisão para o perfil começar a valer


def intervalo(sim, total):
    """Faixa provável (95%) da porcentagem verdadeira, pelo método de Wilson."""
    if total == 0:
        return 0.0, 1.0
    p, z = sim / total, 1.96
    centro = (p + z * z / (2 * total)) / (1 + z * z / total)
    margem = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return max(0.0, centro - margem), min(1.0, centro + margem)


def estilo(joga, agressivo):
    if joga >= 0.45 and agressivo < 0.30:
        return "paga muito (raramente desiste e quase não aposta)"
    if joga >= 0.40 and agressivo >= 0.45:
        return "agressivo (joga muitas mãos e aposta muito)"
    if joga < 0.22 and agressivo >= 0.40:
        return "seletivo e agressivo (entra pouco, mas quando entra aposta)"
    if joga < 0.22:
        return "fechado e passivo (entra pouco e aposta pouco)"
    return "equilibrado"


def ler(arquivo):
    with open(arquivo, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def calcular(linhas):
    jog = defaultdict(lambda: {"bot": False, "maos": set(), "pre_decidiu": set(), "pre_entrou": set(),
                               "pre_aumentou": set(), "desistiu": set(), "pos_agr": 0, "pos_call": 0,
                               "pos_check": 0, "apostou_mao": set(), "mostrou": defaultdict(int),
                               "blefes": 0, "tam_aposta": []})
    mostrados = defaultdict(dict)  # (jogador) -> mão -> jogo mostrado
    for l in linhas:
        nome, mao, rua, acao = l["jogador"], l["mao"], l["rua"], l["acao"]
        j = jog[nome]
        j["bot"] = j["bot"] or l.get("bot") == "1"
        if acao in DECISOES:
            j["maos"].add(mao)
        if acao.startswith("MOSTROU"):
            jogo = acao.replace("MOSTROU ", "")
            j["mostrou"][jogo] += 1
            mostrados[nome][mao] = jogo
            continue
        if rua == "preflop":
            if acao in DECISOES:
                j["pre_decidiu"].add(mao)
            if acao in ENTRA:
                j["pre_entrou"].add(mao)
            if acao in AUMENTA:
                j["pre_aumentou"].add(mao)
        else:
            if acao in AUMENTA:
                j["pos_agr"] += 1
                j["apostou_mao"].add(mao)
                try:
                    if l["valor"] and l["pote"] and int(l["pote"]) > int(l["valor"]):
                        j["tam_aposta"].append(int(l["valor"]) / (int(l["pote"]) - int(l["valor"])))
                except ValueError:
                    pass
            elif acao == "CALL":
                j["pos_call"] += 1
            elif acao == "CHECK":
                j["pos_check"] += 1
        if acao == "FOLD":
            j["desistiu"].add(mao)
    for nome, j in jog.items():
        j["blefes"] = sum(1 for m in j["apostou_mao"] if mostrados[nome].get(m) == "HIGH CARD")
    return jog


def relatorio(arquivo=ARQUIVO):
    if not os.path.exists(arquivo):
        return "Ainda não há jogadas registradas. Abra o assistente e jogue algumas mãos."
    jog = calcular(ler(arquivo))
    linhas = []
    cab = f"{'Jogador':14s} {'Bot':4s} {'Mãos':>5s} {'Joga':>6s} {'Aumenta':>8s} {'Agressivo':>10s} {'Desiste':>8s} {'Blefes':>7s}  Estilo"
    linhas += [cab, "-" * len(cab)]
    perfis = []
    for nome, j in sorted(jog.items(), key=lambda x: (not x[1]["bot"], x[0])):
        n_pre = len(j["pre_decidiu"])
        n = len(j["maos"])
        if n == 0:
            continue
        joga = len(j["pre_entrou"]) / n_pre if n_pre else 0
        aumenta = len(j["pre_aumentou"]) / n_pre if n_pre else 0
        acoes_pos = j["pos_agr"] + j["pos_call"] + j["pos_check"]
        agressivo = j["pos_agr"] / acoes_pos if acoes_pos else 0
        desiste = len(j["desistiu"]) / n
        if n_pre >= MINIMO:
            texto_estilo = estilo(joga, agressivo)
        else:
            texto_estilo = f"poucos dados (faltam {MINIMO - n_pre} mãos)"
        linhas.append(f"{nome[:14]:14s} {'sim' if j['bot'] else 'não':4s} {n:5d} {joga:6.0%} {aumenta:8.0%} "
                      f"{agressivo:10.0%} {desiste:8.0%} {j['blefes']:7d}  {texto_estilo}")
        if j["bot"] and nome != "(você)":
            perfis.append((nome, len(j["pre_entrou"]), n_pre, j["pos_agr"], acoes_pos))

    linhas.append("")
    linhas.append("Joga = em quantas mãos entra antes do flop por vontade própria (sem contar os blinds).")
    linhas.append("Aumenta = em quantas mãos aumenta antes do flop. Agressivo = depois do flop, quantas das")
    linhas.append("ações são apostas/aumentos. Blefes = vezes que apostou e no fim mostrou só carta alta.")
    linhas.append("")
    linhas.append(conclusao(perfis))
    return "\n".join(linhas)


def conclusao(perfis):
    """Compara os bots: diferentes de verdade só quando as faixas prováveis não se cruzam."""
    com_dados = [p for p in perfis if p[2] >= MINIMO]
    if len(com_dados) < 2:
        faltam = [f"{p[0]} ({max(0, MINIMO - p[2])})" for p in perfis]
        return ("CONCLUSÃO: ainda não dá para comparar os bots. Cada bot precisa de pelo menos "
                f"{MINIMO} mãos registradas. Faltam: " + (", ".join(faltam) if faltam else "nenhum bot visto ainda") + ".")
    achados = []
    for medida, i_sim, i_tot in (("entra em mãos", 1, 2), ("aposta depois do flop", 3, 4)):
        faixas = [(p[0], p[i_sim] / p[i_tot] if p[i_tot] else 0, intervalo(p[i_sim], p[i_tot]))
                  for p in com_dados if p[i_tot] >= 5]
        if len(faixas) < 2:
            continue
        alto = max(faixas, key=lambda x: x[1])
        baixo = min(faixas, key=lambda x: x[1])
        if baixo[2][1] < alto[2][0]:
            achados.append(f"{alto[0]} {medida} bem mais ({alto[1]:.0%}) que {baixo[0]} ({baixo[1]:.0%})")
    if achados:
        return "CONCLUSÃO: os bots parecem ter estilos diferentes: " + "; ".join(achados) + "."
    return ("CONCLUSÃO: até agora os bots parecem jogar do mesmo jeito (as diferenças cabem no acaso). "
            "Com mais mãos registradas a comparação fica mais segura.")


def _maos_em_ordem(linhas):
    """Jogadas antes do flop agrupadas por mão, na ordem em que aconteceram."""
    por_mao = defaultdict(list)
    for l in linhas:
        if l["rua"] == "preflop" and l["acao"] in DECISOES:
            por_mao[l["mao"]].append(l)
    return por_mao


def reacao_a_aumentos(linhas):
    """Para cada jogador: quando alguém já tinha aumentado antes do flop, quantas vezes ele
    desistiu, pagou ou aumentou de novo (re-aumento)."""
    reacao = defaultdict(lambda: {"vezes": 0, "desistiu": 0, "pagou": 0, "reaumentou": 0, "bot": False})
    for mao, jogadas in _maos_em_ordem(linhas).items():
        houve_aumento, ja_contou = False, set()
        for l in jogadas:
            nome, acao = l["jogador"], l["acao"]
            reacao[nome]["bot"] = reacao[nome]["bot"] or l.get("bot") == "1"
            if houve_aumento and nome not in ja_contou:
                ja_contou.add(nome)
                r = reacao[nome]
                r["vezes"] += 1
                r["desistiu"] += acao == "FOLD"
                r["pagou"] += acao == "CALL"
                r["reaumentou"] += acao in ("RAISE", "ALL IN")
            if acao in ("RAISE", "ALL IN"):
                houve_aumento = True
    return reacao


def seus_roubos(linhas, maos):
    """Suas tentativas de roubar os blinds: aumento antes do flop, em posição tarde ou no small
    blind, sem ninguém ter aumentado antes. Mostra quantas levaram re-aumento e o resultado."""
    resultado = {m["mao"]: int(m["resultado"]) for m in maos if m.get("resultado", "").lstrip("-").isdigit()}
    posicao = {m["mao"]: m.get("posicao") for m in maos}
    tentativas = []
    for mao, jogadas in _maos_em_ordem(linhas).items():
        if mao not in resultado or posicao.get(mao) not in ("tarde", "blinds"):
            continue
        antes_aumento, minha, depois = False, None, False
        for l in jogadas:
            if l["jogador"] == "(você)" and minha is None:
                minha = l["acao"]
                if minha in ("RAISE", "ALL IN") and not antes_aumento:
                    continue
                break
            if minha is None and l["acao"] in ("RAISE", "ALL IN"):
                antes_aumento = True
            if minha in ("RAISE", "ALL IN") and l["acao"] in ("RAISE", "ALL IN"):
                depois = True
        if minha in ("RAISE", "ALL IN") and not antes_aumento:
            tentativas.append((mao, depois, resultado[mao]))
    return tentativas


def analise_profunda(arq_jogadas=ARQUIVO, arq_maos=ARQUIVO_MAOS):
    if not os.path.exists(arq_jogadas):
        return ""
    linhas = ler(arq_jogadas)
    maos = []
    if os.path.exists(arq_maos):
        with open(arq_maos, encoding="utf-8") as f:
            maos = list(csv.DictReader(f))
    saida = ["COMO CADA UM REAGE QUANDO ALGUÉM AUMENTA ANTES DO FLOP",
             f"{'Jogador':14s} {'Bot':4s} {'Vezes':>6s} {'Desiste':>8s} {'Paga':>6s} {'Re-aumenta':>11s}"]
    reacao = reacao_a_aumentos(linhas)
    bots_desiste, bots_reaumenta, bots_vezes = 0, 0, 0
    for nome, r in sorted(reacao.items(), key=lambda x: (not x[1]["bot"], -x[1]["vezes"])):
        if r["vezes"] == 0:
            continue
        v = r["vezes"]
        saida.append(f"{nome[:14]:14s} {'sim' if r['bot'] else 'não':4s} {v:6d} {r['desistiu'] / v:8.0%} "
                     f"{r['pagou'] / v:6.0%} {r['reaumentou'] / v:11.0%}")
        if r["bot"]:
            bots_vezes += v
            bots_desiste += r["desistiu"]
            bots_reaumenta += r["reaumentou"]
    roubos = seus_roubos(linhas, maos)
    saida.append("")
    if roubos:
        levaram = sum(1 for _, d, _ in roubos if d)
        total = sum(r for _, _, r in roubos)
        saida.append(f"SEUS ROUBOS DE BLINDS: {len(roubos)} tentativas, {levaram} levaram re-aumento, "
                     f"resultado {total:+d} fichas.")
    else:
        saida.append("SEUS ROUBOS DE BLINDS: nenhuma tentativa registrada ainda.")

    # O que os dados estão dizendo (só fala quando há dados suficientes)
    saida.append("")
    saida.append("O QUE OS DADOS ESTÃO DIZENDO:")
    dicas = []
    if bots_vezes >= 20:
        lo, hi = intervalo(bots_reaumenta, bots_vezes)
        if lo > 0.15:
            dicas.append(f"- Os bots re-aumentam muito quando alguém aumenta ({bots_reaumenta / bots_vezes:.0%} das "
                         "vezes). Aumentar com mão fraca para roubar os blinds tende a sair caro; e os aumentos "
                         "deles não indicam mão tão forte, então vale pagar mais com mãos boas.")
        lo, hi = intervalo(bots_desiste, bots_vezes)
        if hi < 0.35:
            dicas.append(f"- Os bots quase não desistem diante de aumento ({bots_desiste / bots_vezes:.0%}). "
                         "Blefe pouco contra eles e aposte alto quando tiver mão boa.")
        elif lo > 0.55:
            dicas.append(f"- Os bots desistem muito diante de aumento ({bots_desiste / bots_vezes:.0%}). "
                         "Aumentar para roubar os blinds e blefar tende a funcionar.")
    if len(roubos) >= 10:
        levaram = sum(1 for _, d, _ in roubos if d)
        if levaram / len(roubos) > 0.5:
            dicas.append(f"- Seus roubos de blinds levam re-aumento em {levaram / len(roubos):.0%} das vezes: "
                         "vale roubar só com mãos melhores.")
    if not dicas:
        faltam = max(0, 20 - bots_vezes)
        dicas.append("- Ainda não há dados suficientes para afirmar nada com segurança"
                     + (f" (faltam cerca de {faltam} situações de bots diante de aumento)." if faltam else "."))
    saida += dicas
    return "\n".join(saida)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        texto = relatorio(sys.argv[1])
    else:
        texto = (seus_resultados() + "\n\n" + "=" * 77 + "\nESTILO DE CADA JOGADOR\n\n" + relatorio()
                 + "\n\n" + "=" * 77 + "\n" + analise_profunda())
    print(texto)
    if len(sys.argv) == 1 and os.path.isdir(os.path.dirname(SAIDA)):
        with open(SAIDA, "w", encoding="utf-8") as f:
            f.write(texto + "\n")
