"""Bateria de testes do assistente (rodar depois de qualquer mudança).

Uso: py -3.12 testes/rodar_testes.py
Termina com "TUDO OK" ou com a lista do que falhou. Não clica em nada e não mexe no registro."""
import glob
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

AQUI = os.path.dirname(os.path.abspath(__file__))
PROJETO = os.path.dirname(AQUI)
sys.path.insert(0, PROJETO)
os.chdir(PROJETO)

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import cartas as C  # noqa: E402
import estrategia as E  # noqa: E402
from mesa import ler_mesa  # noqa: E402

falhas = []


def confere(nome, ok, detalhe=""):
    print(("  ok    " if ok else "  FALHA ") + nome + (f"  ({detalhe})" if detalhe else ""))
    if not ok:
        falhas.append(nome)


# A verdade de cada mão nos prints gravados (capturas/)
MAOS = [(range(0, 11), {"7c", "Ac"}, ["Ks", "Qc", "7s", "8c", "9s"]),
        (range(12, 38), {"4h", "7s"}, ["7h", "2d", "Ah", "8s", "Qc"]),
        (range(42, 64), {"7s", "3d"}, ["Ad", "As", "6h", "9d", "3h"]),
        (range(67, 85), {"3h", "7c"}, ["Th", "Jc", "6d", "Kd", "8h"]),
        (range(87, 88), {"5d"}, [])]
ERROS_CONHECIDOS = {84}  # fim de mão com as cartas levantadas: 7c lido como 7s
VEZ_ESPERADA = {17, 20, 23, 24, 25, 26, 29, 30, 44, 45, 48, 49, 51, 56, 68}


def verdade(i):
    for faixa, mao, mesa in MAOS:
        if i in faixa:
            return mao, mesa
    return None, None


def subsequencia(lida, certa):
    it = iter(certa)
    return all(c in it for c in lida)


def main():
    capturas = sorted(glob.glob(os.path.join(PROJETO, "capturas", "*.png")))
    rec = C.Reconhecedor()

    print("1) Cartas nos prints gravados")
    erros, lidas, vezes = [], 0, set()
    for i, f in enumerate(capturas):
        v = C.area_do_jogo(Image.open(f))
        if v is None:
            continue
        rec._mesa_antes = rec._mao_antes = None
        mesa, mao, normal = rec.ler(v)
        mao_certa, mesa_certa = verdade(i)
        if mao_certa is not None:
            lidas += bool(mao) + bool(mesa)
            if any(c not in mao_certa for c in mao) or (mesa and not subsequencia(mesa, mesa_certa)):
                erros.append(i)
        if ler_mesa(v, completo=False)["sua_vez"]:
            vezes.add(i)
    novos = sorted(set(erros) - ERROS_CONHECIDOS)
    confere("nenhuma carta lida errado (fora os casos conhecidos)", not novos,
            f"erros em {erros}; conhecidos {sorted(ERROS_CONHECIDOS)}")
    confere("leituras de cartas suficientes", lidas >= 115, f"{lidas} leituras")
    confere("sua vez detectada nos prints certos", vezes == VEZ_ESPERADA,
            f"a mais {sorted(vezes - VEZ_ESPERADA)}, faltando {sorted(VEZ_ESPERADA - vezes)}")

    print("2) Casos que já deram problema ao vivo (testes/casos)")
    v = np.asarray(Image.open(os.path.join(AQUI, "casos", "mao_2s_Qh.png")).convert("RGB"))
    rec._mesa_antes = rec._mao_antes = None
    _, mao, _ = rec.ler(v)
    confere("Dama inclinada (mão 2s Qh)", sorted(mao) == ["2s", "Qh"], str(mao))
    v = np.asarray(Image.open(os.path.join(AQUI, "casos", "mao_3s_9c_brilho_rosa.jpg")).convert("RGB"))
    rec._mesa_antes = rec._mao_antes = None
    _, mao, _ = rec.ler(v)
    confere("brilho rosa passando pela carta não vira 3 de ouros (mão 3s 9c)", sorted(mao) == ["3s", "9c"], str(mao))
    v = np.asarray(Image.open(os.path.join(AQUI, "casos", "mesa_6s_Qc_3c_5d_4s.png")).convert("RGB"))
    rec._mesa_antes = rec._mao_antes = None
    mesa, mao, _ = rec.ler(v)
    info = ler_mesa(v)
    confere("paus e espadas na mesa (6s Qc 3c 5d 4s)", mesa == ["6s", "Qc", "3c", "5d", "4s"], str(mesa))
    confere("pote com ícone de fichas ao lado ($951)", info["pote"] == 951, str(info["pote"]))
    confere("valor a pagar ($675)", info["pagar"] == 675, str(info["pagar"]))
    v = np.asarray(Image.open(os.path.join(AQUI, "casos", "mesa_verde_2_adversarios.png")).convert("RGB"))
    ativos = [a for a in ler_mesa(v)["assentos"] if a[2] == "ativo"]
    confere("mesa de tema verde: plaquinhas verdes contam como na mão (2 adversários)", len(ativos) == 2,
            str(ler_mesa(v)["assentos"]))
    v = np.asarray(Image.open(os.path.join(AQUI, "casos", "mesa_verde_2_desistiram.png")).convert("RGB"))
    ativos = [a for a in ler_mesa(v)["assentos"] if a[2] == "ativo"]
    confere("mesa de tema verde: quem desistiu (cinza) não conta", len(ativos) == 0)
    v = np.asarray(Image.open(os.path.join(AQUI, "casos", "menu_modo.png")).convert("RGB"))
    confere("menu de modo não conta como sua vez", not ler_mesa(v, completo=False)["sua_vez"])
    v = np.asarray(Image.open(os.path.join(AQUI, "casos", "level_up.png")).convert("RGB"))
    confere("faixa 'LEVEL UP!' em cima do avatar não conta como sua vez", not ler_mesa(v, completo=False)["sua_vez"])
    img = Image.open(os.path.join(AQUI, "casos", "sua_vez_relogio_no_fim.webp")).convert("RGB")
    v = np.asarray(img.resize((C.REF_L, C.REF_A), Image.LANCZOS))
    info = ler_mesa(v, completo=False)
    confere("relógio já no fim ainda conta como sua vez", info["relogio"] > 0.03 and info["sua_vez"],
            f"relógio {info['relogio']:.3f}")

    print("3) Posição conferida com os blinds mostrados na mesa")
    certos = errados = 0
    for f in capturas:
        v = C.area_do_jogo(Image.open(f))
        if v is None:
            continue
        info = ler_mesa(v)
        p = info["posicao"]
        rot = {l["acao"]: l["nome"] for l in info["lugares"] if l["acao"] in ("SB", "BB") and l["nome"]}
        if p and rot:
            if all(p[k.lower()] == n for k, n in rot.items()):
                certos += 1
            else:
                errados += 1
    confere("posição bate com os blinds", errados == 0 and certos >= 6, f"{certos} certos, {errados} errados")

    print("4) Estratégia (casos de bom senso)")
    pos_tarde = {"categoria": "tarde", "depois_de_voce": 2, "jogadores": 6, "em_posicao": True,
                 "voce_e_sb": False, "voce_e_bb": False}
    confere("AA aumenta", E.sugerir(["As", "Ad"], [], 3, 0.8, 15, 10, 1000, 10)[0].startswith("RAISE"))
    config_original = dict(E.CONFIG)
    E.CONFIG["entrada_minima"] = False
    confere("sem entrada mínima: 72o desiste", E.sugerir(["7s", "2d"], [], 3, 0.2, 15, 10, 1000, 10)[0] == "FOLD")
    E.CONFIG["entrada_minima"] = True
    confere("com entrada mínima: 72o paga os $10 quando ninguém aumentou",
            E.sugerir(["7s", "2d"], [], 3, 0.2, 15, 10, 1000, 10)[0] == "CALL ($10)")
    confere("com entrada mínima: small blind completa os $5",
            E.sugerir(["7s", "2d"], [], 3, 0.2, 15, 5, 1000, 10)[0] == "CALL ($5)")
    confere("com entrada mínima: 72o ainda desiste quando alguém aumenta",
            E.sugerir(["7s", "2d"], [], 3, 0.2, 45, 30, 1000, 10)[0] == "FOLD")
    E.CONFIG.clear()
    E.CONFIG.update(config_original)
    confere("poucas fichas com AKo vai all-in", E.sugerir(["Ah", "Kd"], [], 3, 0.6, 15, 10, 80, 10)[0] == "ALL IN")
    confere("sem ajuste: J9o em posição tarde rouba",
            E.sugerir(["Jd", "9c"], [], 4, 0.3, 15, 10, 1000, 10, pos_tarde)[0].startswith("RAISE"))
    aj = {"sem_roubo": True, "sem_blefe": True, "valor_maior": True, "aumentos_soltos": True}
    confere("com ajuste contra bots: J9o só paga",
            E.sugerir(["Jd", "9c"], [], 4, 0.3, 15, 10, 1000, 10, pos_tarde, aj)[0].startswith("CALL"))
    confere("com ajuste contra bots: sem blefe no turn",
            E.sugerir(["9h", "4c"], ["Ks", "7d", "2s", "Jc"], 1, 0.2, 100, 0, 1000, 10, pos_tarde, aj)[0] == "CHECK")
    ch = E.chance_de_vencer(["As", "Ad"], [], 1, simulacoes=4000)
    confere("chance de AA contra 1 adversário ~85%", 0.82 < ch < 0.88, f"{ch:.3f}")
    # regras da análise das maiores derrotas (mãos 78, 123 e 128)
    confere("sem jogo feito contra 2+: não aposta (mão 123: A8 com par só da mesa)",
            E.sugerir(["8c", "As"], ["6d", "4c", "6c"], 2, 0.35, 187, 0, 3000, 10)[0] == "CHECK")
    confere("sem jogo feito contra 4: não aposta (mão 128: K alto)",
            E.sugerir(["9c", "Kc"], ["Jh", "3c", "Qs"], 4, 0.24, 435, 0, 3000, 10)[0] == "CHECK")
    confere("par fraco no river contra 3: não aposta (mão 78: par de 10 com dama na mesa)",
            E.sugerir(["5s", "Th"], ["7c", "Qc", "Ts", "4s", "2h"], 3, 0.40, 1120, 0, 3000, 10)[0] == "CHECK")
    pequena = E.sugerir(["5s", "Th"], ["7c", "Qc", "Ts", "4s", "2h"], 1, 0.74, 600, 0, 3000, 10)
    confere("par fraco no river contra 1: só aposta pequena (1/3 do pote)",
            pequena[0].startswith("APOSTE") and "1/3" in pequena[1], pequena[0])
    confere("trinca no flop contra 2 continua apostando",
            E.sugerir(["9c", "9s"], ["Kh", "Js", "9h"], 2, 0.80, 200, 0, 3000, 10)[0].startswith("APOSTE"))
    # pré-flop por equilíbrio (tabelas do CFR)
    import preflop_equilibrio as PE
    confere("tabela de equilíbrio do pré-flop carregada", PE.disponivel())
    def pos(atras, jogadores=6):
        return {"categoria": "x", "depois_de_voce": atras, "jogadores": jogadores, "em_posicao": False,
                "voce_e_sb": atras == 1, "voce_e_bb": atras == 0}
    config_original = dict(E.CONFIG)
    E.CONFIG["entrada_minima"] = False
    confere("equilíbrio: 65s no botão abre",
            E.sugerir(["6h", "5h"], [], 2, 0.3, 15, 10, 1000, 10, pos(2))[0].startswith("RAISE"))
    confere("equilíbrio: K9o na primeira posição (6 na mesa) desiste",
            E.sugerir(["Kh", "9c"], [], 5, 0.3, 15, 10, 1000, 10, pos(5))[0] == "FOLD")
    confere("equilíbrio: AA contra aumento re-aumenta",
            E.sugerir(["As", "Ad"], [], 3, 0.8, 40, 25, 1000, 10, pos(3))[0].startswith("RAISE"))
    confere("equilíbrio: 72o no big blind contra aumento desiste",
            E.sugerir(["7s", "2d"], [], 2, 0.3, 40, 15, 1000, 10, pos(0))[0] == "FOLD")
    confere("equilíbrio: big blind defende K7o contra aumento do botão",
            E.sugerir(["Ks", "7d"], [], 1, 0.5, 40, 15, 1000, 10, pos(0))[0].startswith("CALL"))
    confere("equilíbrio: AKs contra all-in paga",
            E.sugerir(["As", "Ks"], [], 1, 0.6, 1015, 1000, 1000, 10, pos(3))[0].startswith("CALL (ALL IN"))
    confere("equilíbrio: KJo contra all-in desiste",
            E.sugerir(["Ks", "Jd"], [], 1, 0.4, 1015, 1000, 1000, 10, pos(3))[0] == "FOLD")
    confere("equilíbrio: depois de aumentar, T4o desiste do re-aumento",
            E.sugerir(["Ts", "4d"], [], 1, 0.3, 120, 75, 1000, 10, pos(2), aumentou_antes=True)[0] == "FOLD")
    kk = E.sugerir(["Ks", "Kd"], [], 1, 0.7, 120, 75, 1000, 10, pos(2), aumentou_antes=True)[0]
    confere("equilíbrio: depois de aumentar, KK contra re-aumento aumenta de novo",
            kk == "ALL IN" or kk.startswith("RAISE"), kk)
    grande = E.sugerir(["Qs", "9d"], [], 3, 0.4, 95, 80, 1000, 10, pos(0))
    confere("equilíbrio: aumento enorme (8x) aperta a faixa (Q9o no BB desiste)", grande[0] == "FOLD", grande[0])
    E.CONFIG.clear()
    E.CONFIG.update(config_original)

    print("5) Modo jogar sozinho (cliques simulados)")
    import jogador as J
    feitos = []
    jog = J.Jogador(avisar=lambda t: None, ligado=lambda: True)
    jog._apertar_botao = lambda n, b: feitos.append(("botao", n)) or True
    jog._aumentar = lambda alvo, b, fichas=None: (feitos.append(("aumentar", alvo)) or True, alvo)
    J.PAUSA_ANTES = 0
    r = {"mao": ["Ah", "Ad"], "mesa": [], "pagar": 10, "pote": 15, "acao": "RAISE ~$30", "chance": 0.85}
    info = {"sua_vez": True, "botoes": ["CALL ($10)", "FOLD", "RAISE"]}
    jog.considerar(r, info)
    primeiro = list(feitos)
    jog.considerar(r, info)
    confere("joga só depois de 2 leituras iguais", primeiro == [] and feitos == [("aumentar", 30)], str(feitos))
    jog.considerar(dict(r, acao="FOLD", mao=["7s", "2d"]), {"sua_vez": False, "botoes": ["", "", ""]})
    confere("não joga fora da sua vez", feitos == [("aumentar", 30)])
    v = np.asarray(Image.open(os.path.join(AQUI, "casos", "painel_so_all_in.webp")).convert("RGB")
                   .resize((C.REF_L, C.REF_A), Image.LANCZOS))
    p = J.ler_painel(v)
    confere("painel de aumento só com ALL IN: acha CONFIRM e ALL IN",
            "CONFIRM" in p and p["CONFIRM"][0] > 1350 and "ALL IN" in p, str(sorted(p)))
    v = C.area_do_jogo(Image.open(capturas[45]))
    p = J.ler_painel(v)
    confere("painel de aumento completo: acha CONFIRM, POT e os atalhos",
            all(k in p for k in ("CONFIRM", "POT", "1/2", "3/4", "ALL IN")), str(sorted(p)))
    jog_valor = J.Jogador(avisar=lambda t: None, ligado=lambda: True)
    jog_valor._tela = lambda: (None, v, None)
    confere("lê o valor da aposta no painel ($25)", jog_valor._valor_no_painel(p["CONFIRM"]) == 25)
    vpot = np.asarray(Image.open(os.path.join(AQUI, "casos", "painel_modo_pot.png")).convert("RGB"))
    ppot = J.ler_painel(vpot)
    confere("painel no modo POT: acha 0.5X, 1.0X, 1.5X, 2.0X, ALL IN e CONFIRM",
            all(k in ppot for k in ("0.5X", "1.0X", "1.5X", "2.0X", "ALL IN", "CONFIRM")), str(sorted(ppot)))
    # trava: aposta de ~$40 em que o valor do painel ficou em $1015 (all-in) não pode ser confirmada
    trava = J.Jogador(avisar=lambda t: None, ligado=lambda: True)
    tocados = []
    trava._esperar_painel = lambda tentativas=6: {"CONFIRM": (1458, 1008), "ALL IN": (1052, 1030)}
    trava._valor_no_painel = lambda confirm: 1015
    trava._clicar_simples = lambda alvo_v: tocados.append(alvo_v) or True
    trava._confirmar = lambda confirm: tocados.append("CONFIRM") or True
    trava._fechar_painel = lambda confirm=None: tocados.append("FECHAR")
    ok, valor = trava._completar_painel(40, fichas=1055)
    confere("aposta de ~$40 com o painel em $1015: não confirma e fecha o painel (nada de ALL IN sem querer)",
            not ok and "CONFIRM" not in tocados and "FECHAR" in tocados and (1052, 1030) not in tocados,
            str(tocados))
    v3 = np.asarray(Image.open(os.path.join(AQUI, "casos", "painel_3_atalhos.png")).convert("RGB"))
    p3 = J.ler_painel(v3)
    confere("painel com só 3 atalhos (1.5X, 2.0X, ALL IN): não inventa atalhos fora do painel",
            "1.5X" in p3 and "2.0X" in p3 and "ALL IN" in p3 and "CONFIRM" in p3
            and "0.5X" not in p3 and "1.0X" not in p3, str(sorted(p3)))
    vnp = np.asarray(Image.open(os.path.join(AQUI, "casos", "painel_pot_confirm_nao_pegou.png")).convert("RGB"))
    confere("painel que ficou aberto depois do CONFIRM é visto como aberto",
            J.Jogador._painel_aberto(vnp) and J.Jogador._painel_aberto(v3))
    # caixa do valor: casos em que a leitura simples errava ($506 -> 606, $546 -> 46) ou falhava ($96, $596)
    import glob as _glob
    certos_caixa = []
    for arq in sorted(_glob.glob(os.path.join(AQUI, "casos", "caixa_valor_*.png"))):
        esperado = int(os.path.basename(arq)[len("caixa_valor_"):-4])
        lido = J.ler_caixa_valor(Image.open(arq).convert("RGB"))
        certos_caixa.append((esperado, lido))
    confere("lê o valor da caixa do painel ($28, $38, $96, $506, $546, $596)",
            len(certos_caixa) == 6 and all(e == l for e, l in certos_caixa), str(certos_caixa))

    # escolha do atalho: simula um painel no modo POT
    def painel_simulado(pote, inicial, atalhos):
        jog_s = J.Jogador(avisar=lambda t: None, ligado=lambda: True)
        estado_s = {"valor": inicial, "toques": []}
        posicoes = {nome: (400 + 150 * i, 1025) for i, nome in enumerate(atalhos)}
        painel = dict(posicoes, CONFIRM=(1458, 1008))
        painel["ALL IN"] = (1052, 1025)

        def toque(alvo_v):
            for nome, pos in posicoes.items():
                if pos == alvo_v:
                    estado_s["valor"] = int(float(nome[:-1]) * pote) if nome.endswith("X") else estado_s["valor"]
                    estado_s["toques"].append(nome)
            if alvo_v == (1458 - 130, 1008):
                estado_s["valor"] += 10; estado_s["toques"].append("+")
            if alvo_v == (1458 - 293, 1008):
                estado_s["valor"] -= 10; estado_s["toques"].append("-")
            return True
        jog_s._esperar_painel = lambda tentativas=10: painel
        jog_s._valor_no_painel = lambda confirm: estado_s["valor"]
        jog_s._clicar_simples = toque
        jog_s._confirmar = lambda confirm: estado_s["toques"].append("CONFIRM") or True
        jog_s._fechar_painel = lambda confirm=None: estado_s["toques"].append("FECHAR")
        return jog_s, estado_s
    J_sleep2 = J.time.sleep
    J.time.sleep = lambda s: None
    try:
        js, es = painel_simulado(932, 10, ["0.5X", "1.0X", "1.5X", "2.0X"])
        ok_s, val_s = js._completar_painel(930, fichas=3000)
        confere("pote $932, aposta ~$930: usa o 1.0X ($932) em vez de subir de $10 em $10 a partir do 0.5X",
                ok_s and val_s == 932 and es["toques"].count("+") == 0 and es["toques"][-1] == "CONFIRM",
                str(es["toques"]))
        js, es = painel_simulado(25, 20, ["1.5X", "2.0X"])
        ok_s, val_s = js._completar_painel(40, fichas=3000)
        confere("aumento ~$40 com atalhos $50 e $37: fica com o mais perto, sem toques extras",
                ok_s and val_s == 37 and "+" not in es["toques"], str(es["toques"]))
        js, es = painel_simulado(100, 10, ["0.5X", "1.0X", "1.5X", "2.0X"])
        ok_s, val_s = js._completar_painel(10, fichas=3000)
        confere("aposta mínima ($10) já está na caixa: confirma direto", ok_s and es["toques"] == ["CONFIRM"],
                str(es["toques"]))
        js, es = painel_simulado(100, 10, ["0.5X", "1.0X", "1.5X", "2.0X"])
        js._valor_no_painel = lambda confirm: None
        ok_s, val_s = js._completar_painel(60, fichas=3000)
        confere("sem conseguir ler o valor: não confirma", not ok_s and "CONFIRM" not in es["toques"],
                str(es["toques"]))
    finally:
        J.time.sleep = J_sleep2
    # CONFIRM que não pega (22:54, 23:13, 23:14): o painel continua aberto; aperta de novo
    conf = J.Jogador(avisar=lambda t: None, ligado=lambda: True)
    estado = {"aberto": True, "toques": 0}

    def toque_confirm(sx, sy):
        estado["toques"] += 1
        estado["aberto"] = estado["toques"] < 2  # o 1º toque não pega, o 2º fecha o painel
        return True
    conf._tela = lambda: ((0, (0, 0, 1918, 1079)), np.zeros((1079, 1918, 3), "uint8"), (0, 0, 1918, 1079))
    conf._painel_aberto = lambda v: estado["aberto"]
    conf._tocar = toque_confirm
    conf._fechar_painel = lambda confirm=None: estado.update(fechou=True)
    J_sleep = J.time.sleep
    J.time.sleep = lambda s: None
    try:
        relogio_j = [0.0]
        J_time = J.time.time
        J.time.time = lambda: relogio_j.__setitem__(0, relogio_j[0] + 0.1) or relogio_j[0]
        ok_conf = conf._confirmar((1458, 1008))
    finally:
        J.time.sleep = J_sleep
        J.time.time = J_time
    confere("CONFIRM que não pegou: confere 2 vezes, aperta de novo e só então diz que jogou",
            ok_conf and estado["toques"] == 2 and not estado.get("fechou"), str(estado))
    v44 = C.area_do_jogo(Image.open(capturas[44]))
    p44 = J.ler_painel(v44)
    confere("o CONFIRM do botão (painel ainda abrindo) não é confundido com o do painel",
            "CONFIRM" in p44 and p44["CONFIRM"][0] < 1350)
    jog_falha = J.Jogador(avisar=lambda t: None, ligado=lambda: True)
    jog_falha._aumentar = lambda alvo, b, fichas=None: (False, None)
    jog_falha._passivo = lambda: (True, "CHECK")
    ok, texto = jog_falha.executar("APOSTE ~$50", ["CHECK", "FOLD", "BET"])
    confere("se a aposta falhar, faz CHECK/CALL em vez de deixar o tempo acabar", ok and texto.startswith("CHECK"),
            texto)
    import ctypes
    import toque
    confere("aperta os botões com o toque virtual (sem mouse)",
            hasattr(J.Jogador, "_tocar") and not hasattr(J.Jogador, "_clique_mouse")
            and ctypes.sizeof(toque.POINTER_TOUCH_INFO) == 144)

    print("6) 'Sua vez' não pisca com uma leitura falha")
    import acompanhamento as A
    relogio = [100.0]
    tempo_original = A.time.time
    A.time.time = lambda: relogio[0]
    try:
        ac = A.Acompanhamento()
        vez = {"sua_vez": True, "botoes": ["CALL ($10)", "FOLD", "RAISE"]}
        falhou = {"sua_vez": False, "botoes": ["", "", ""]}
        pre = {"sua_vez": False, "botoes": ["CHECK", "CHECK/FOLD", "CALL ANY"]}
        ac.atualizar([], [], False, vez)
        relogio[0] += 0.3
        ac.atualizar([], [], False, falhou)
        segura = ac.sua_vez
        relogio[0] += 0.8
        ac.atualizar([], [], False, falhou)
        solta = not ac.sua_vez
        ac.atualizar([], [], False, vez)
        ac.atualizar([], [], False, pre)
        confere("uma leitura falha não tira a sua vez; 0,6 s sem sinal tira; pré-ação tira na hora",
                segura and solta and not ac.sua_vez)
        # mãos 86-88 e 93-95: 7c 4d -> 7d 4d por ~1 s -> 7c 4d contava como 3 mãos
        am = A.Acompanhamento()
        am._atualiza_mao(["7c", "4d"], True, 0.0)
        for t in (0.3, 0.6, 0.9, 1.2):
            am._atualiza_mao(["7d", "4d"], True, t)
        segura_naipe = am.mao == ["7c", "4d"]
        am._atualiza_mao(["7c", "4d"], True, 1.5)
        am._atualiza_mao(["Ah", "Kd"], True, 2.0)
        nova_na_hora = am.mao == ["Ah", "Kd"]
        for t in (2.3, 3.5, 5.0):
            am._atualiza_mao(["Ac", "Kd"], True, t)
        troca_se_durar = am.mao == ["Ac", "Kd"]
        confere("naipe lido errado por ~1 s não vira mão nova; mão nova de verdade entra na hora",
                segura_naipe and nova_na_hora and troca_se_durar, str(am.mao))
        # mãos 146/147: pote $25 lido como $5 por um instante (ficha voando) virava mão nova
        import registro as R
        rg = object.__new__(R.Registro)
        rg._mao_minha, rg._pote_antes, rg._queda_pote = ["Tc", "3h"], 25, 0
        piscada = [rg._e_mao_nova(["Tc", "3h"], [], 5, 10)]
        piscada.append(rg._e_mao_nova(["Tc", "3h"], [], 25, 10))  # volta ao normal
        sem_cartas = object.__new__(R.Registro)
        sem_cartas._mao_minha, sem_cartas._pote_antes, sem_cartas._queda_pote = ["Tc", "3h"], 65, 0
        seq = [sem_cartas._e_mao_nova([], [], 15, 10), sem_cartas._e_mao_nova([], [], 15, 10)]
        cartas_novas = object.__new__(R.Registro)
        cartas_novas._mao_minha, cartas_novas._pote_antes, cartas_novas._queda_pote = ["Tc", "3h"], 65, 0
        confere("pote lido baixo por um instante não vira mão nova; pote nos blinds por 2 leituras ou "
                "cartas novas viram", piscada == [False, False] and seq == [False, True]
                and cartas_novas._e_mao_nova(["Ah", "Kd"], [], 15, 10), f"{piscada} {seq}")
        # mão 107/108: 7c Js com Jc na mesa foi lida como 7c Jc (impossível) e virou mão nova
        am = A.Acompanhamento()
        am._atualiza_mao(["7c", "Js"], True, 0.0)
        am.mesa = ["Ad", "Jc", "7s", "9h"]
        for t in (1.0, 1.3, 1.6, 5.0):
            am._atualiza_mao(["7c", "Jc"], True, t)
        confere("carta que está na mesa não é aceita na sua mão", am.mao == ["7c", "Js"] and len(am.mesa) == 4,
                str(am.mao))
    finally:
        A.time.time = tempo_original

    print("7) Velocidade")
    from acompanhamento import Acompanhamento
    loc, ac, par = C.LocalizadorArea(), Acompanhamento(), ThreadPoolExecutor(1)
    imgs = [Image.open(f).convert("RGB") for f in capturas[14:26]]
    tempos = []
    for n, img in enumerate([im for im in imgs for _ in range(4)]):
        t = time.perf_counter()
        v, _ = loc.achar(img)
        if v is None:
            continue
        fut = par.submit(rec.ler, v)
        info = ler_mesa(v, completo=(n % 4 == 0))
        ac.atualizar(*fut.result(), info)
        ac.resumo()
        tempos.append(time.perf_counter() - t)
    med = statistics.median(tempos)
    confere("leitura rápida (mediana < 250 ms)", med < 0.25, f"{med * 1000:.0f} ms")

    print()
    if falhas:
        print("FALHOU:", ", ".join(falhas))
        sys.exit(1)
    print("TUDO OK")


if __name__ == "__main__":
    main()
