"""(Uso de desenvolvimento) Pré-flop por equilíbrio, calculado por CFR (minimização de arrependimento).

Para cada tamanho de pilha (em big blinds) e cada posição, os jogadores jogam o pré-flop contra si
mesmos milhares de vezes; a cada rodada cada um passa a escolher mais o que se arrependeu de não ter
feito. A média das estratégias converge para o equilíbrio do jogo simplificado abaixo.

Jogo simplificado (o que entra no cálculo):
- Sem antes; blinds 0,5 / 1; todos com a mesma pilha.
- O primeiro a entrar só aumenta (2,5 BB; do small blind 3 BB) ou vai all-in; só o small blind pode
  completar (limp), e aí o big blind passa, aumenta (3,5 BB) ou vai all-in.
- Contra um aumento: desiste, paga, re-aumenta (3x se vai falar depois do aumentador no flop, 4x se
  vai falar antes, +1x por quem já pagou) ou vai all-in. Paga no máximo 1 jogador fora dos blinds, e no
  máximo 3 jogadores veem o flop.
- Contra o re-aumento: quem já tinha posto fichas desiste, paga, aumenta de novo (2,3x) ou vai all-in;
  quem ainda não tinha entrado só desiste ou vai all-in. Só o primeiro a pagar o re-aumento continua.
- Contra all-in: quem já tinha posto fichas por vontade própria pode pagar; quem não tinha entrado só
  paga se ninguém pagou antes. Com 3 ou mais no pote, a chance de cada um vem das chances mano a mano.
- Aumento que passaria de 45% da pilha vira all-in.
- Depois do flop não se joga: quem vê o flop leva a fração do pote pela chance de vencer, ajustada
  por posição (quem fala por último aproveita melhor a chance) e pelo tipo de mão (do mesmo naipe e
  cartas seguidas aproveitam mais; cartas soltas de naipes diferentes, menos). All-in: chance pura.

Gera modelos/preflop_equilibrio.json, usado por estrategia.py.
Uso: py -3.12 gerar_preflop.py [iteracoes]"""
import json
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "modelos", "preflop_equilibrio.json")

PILHAS = [15, 20, 25, 30, 40, 50, 70, 100]
MAX_ATRAS = 7            # até 8 jogadores na mesa
ABERTURA = 2.5
ABERTURA_SB = 3.0
ISOLAR_BB = 3.5
LIMITE_ALLIN = 0.45      # aumento acima disso (fração da pilha) vira all-in
ITERACOES = 1500
# Aproveitamento da chance depois do flop (ver docstring)
PERDA_FORA_POSICAO = 0.25    # quem fala primeiro no flop aproveita 25% menos (pote grande e fichas atrás)
BONUS = {"par": 0.03, "naipe": 0.08, "seguidas": {0: 0.05, 1: 0.03, 2: 0.015}, "soltas": 0.08}

_D = None


def _dados():
    global _D
    if _D is None:
        d = np.load(os.path.join(AQUI, "modelos", "equidade_169.npz"))
        nomes = [str(x) for x in d["nomes"]]
        combos = d["combos"].astype(float)
        _D = {"nomes": nomes, "eq": d["equidade"], "cn": d["compat"] / 1225.0,
              "w": combos / combos.sum(), "bonus": _bonus(nomes)}
    return _D


def _bonus(nomes):
    """Quanto cada tipo de mão aproveita a mais (ou a menos) da sua chance depois do flop."""
    v = "23456789TJQKA"
    b = np.zeros(len(nomes))
    for k, n in enumerate(nomes):
        if len(n) == 2:
            b[k] = BONUS["par"]
            continue
        alto, baixo = v.index(n[0]) + 2, v.index(n[1]) + 2
        buraco = alto - baixo - 1
        x = 0.0
        if n.endswith("s"):
            x += BONUS["naipe"]
        if alto == 14 and baixo <= 5:
            buraco = baixo - 2  # A-5, A-4... também fazem sequência
        x += BONUS["seguidas"].get(buraco, 0.0)
        if n.endswith("o") and buraco >= 2 and alto < 14 and baixo < 10:
            x -= BONUS["soltas"]
        b[k] = x
    return b


# ---------------- árvore do jogo ----------------
class No:
    __slots__ = ("jogador", "acoes", "filhos", "arrep", "soma", "tipo", "inv", "pote", "vivos",
                 "allin", "chave", "R")


def _rotulo(acao, valor):
    return acao if acao in ("F", "C", "X", "A") else f"{acao}{valor:g}"


def construir(k, pilha):
    """Árvore para quando o primeiro a entrar tem k jogadores depois dele (k+1 jogadores)."""
    n = k + 1
    if k == 1:
        sb, bb = 0, 1
    else:
        sb, bb = k - 1, k
    ordem_flop = {sb: 0, bb: 1}
    for i in range(n):
        if i not in ordem_flop:
            ordem_flop[i] = 2 + i
    inv = [0.0] * n
    inv[sb], inv[bb] = 0.5, 1.0
    estado = {"inv": inv, "fora": set(), "aposta": 1.0, "aumentos": 0, "aumentador": None,
              "fila": list(range(n)), "voluntario": set(), "pagaram": 0, "pagaram_fora_blinds": 0,
              "hist": []}
    nos = []

    def tamanho(p, est):
        """Valor (total) do próximo aumento de p, ou None se não houver aumento além do all-in."""
        a = est["aumentos"]
        if a == 0:
            if est["aposta"] == 1.0 and est["inv"][p] < 1.0 and not est["voluntario"]:
                return ABERTURA_SB if p == sb else ABERTURA
            return ISOLAR_BB  # big blind contra o limp
        if a == 1:
            r = est["aumentador"]
            depois = ordem_flop[p] > ordem_flop[r]
            return est["aposta"] * (3 if depois else 4) + est["aposta"] * est["pagaram"]
        if a == 2:
            return est["aposta"] * 2.3
        return None

    def acoes_de(p, est):
        falta = est["aposta"] - est["inv"][p]
        lista = []
        if falta > 0:
            lista.append(("F", 0))
        else:
            lista.append(("X", 0))
        allin_na_mesa = est["aposta"] >= pilha
        if falta > 0:
            pode_pagar = False
            if allin_na_mesa:
                # contra all-in: quem já tinha posto fichas por vontade própria sempre pode pagar;
                # quem ainda não tinha entrado só paga se ninguém pagou antes
                pode_pagar = p in est["voluntario"] or est["pagaram"] == 0
            elif est["aumentos"] >= 2:
                pode_pagar = est["pagaram"] == 0 and p in est["voluntario"]
            elif est["aumentos"] == 1:
                cego = p in (sb, bb)
                pode_pagar = est["pagaram"] < 2 and (cego or est["pagaram_fora_blinds"] == 0)
            else:  # ninguém aumentou: só o small blind completa
                pode_pagar = p == sb and k == 1
            if pode_pagar:
                lista.append(("C", 0))
        if not allin_na_mesa:
            frio = p not in est["voluntario"] and est["aumentos"] >= 2
            t = None if frio else tamanho(p, est)
            if t is not None and t < LIMITE_ALLIN * pilha:
                lista.append(("R", t))
            lista.append(("A", pilha))
        return lista

    def terminal(est):
        no = No()
        vivos = [i for i in range(n) if i not in est["fora"]]
        no.jogador = None
        no.inv = np.array(est["inv"])
        no.pote = float(sum(est["inv"]))
        no.vivos = vivos
        no.allin = max(est["inv"]) >= pilha
        no.chave = " ".join(est["hist"])
        if len(vivos) == 1:
            no.tipo = "desistiram"
        else:
            no.tipo = "allin" if no.allin else "flop"
            # aproveitamento da chance por posição no flop
            spr = (pilha - max(est["inv"])) / no.pote
            escala = min(1.0, spr / 8.0)
            ordem = sorted(vivos, key=lambda i: ordem_flop[i])
            R = {}
            for pos, i in enumerate(ordem):
                if no.allin:
                    R[i] = 1.0
                elif pos == len(ordem) - 1:
                    R[i] = 1.0
                elif pos == 0:
                    R[i] = 1.0 - PERDA_FORA_POSICAO * escala
                else:
                    R[i] = 1.0 - PERDA_FORA_POSICAO / 2 * escala
            no.R = (R, 0.0 if no.allin else min(1.0, spr / 10.0))
        nos.append(no)
        return no

    def proximo(est):
        while est["fila"]:
            p = est["fila"][0]
            if p in est["fora"] or est["inv"][p] >= pilha:
                est["fila"].pop(0)
                continue
            return p
        return None

    def expandir(est):
        vivos = [i for i in range(n) if i not in est["fora"]]
        if est["hist"] == ["0:F"]:
            # o primeiro a entrar desistiu: a mão segue sem ele (é outra tabela); para ele, fim
            no = No()
            no.jogador, no.tipo, no.vivos = None, "abandonou", vivos
            no.inv, no.pote, no.allin, no.chave = np.array(est["inv"]), 0.0, False, "0:F"
            nos.append(no)
            return no
        if len(vivos) == 1:
            return terminal(est)
        p = proximo(est)
        if p is None:
            return terminal(est)
        no = No()
        no.jogador = p
        no.chave = " ".join(est["hist"])
        no.tipo = "decisao"
        acoes = acoes_de(p, est)
        no.acoes = [_rotulo(a, v) for a, v in acoes]
        no.filhos = []
        for a, v in acoes:
            e = {"inv": list(est["inv"]), "fora": set(est["fora"]), "aposta": est["aposta"],
                 "aumentos": est["aumentos"], "aumentador": est["aumentador"], "fila": list(est["fila"][1:]),
                 "voluntario": set(est["voluntario"]), "pagaram": est["pagaram"],
                 "pagaram_fora_blinds": est["pagaram_fora_blinds"],
                 "hist": est["hist"] + [f"{p}:{_rotulo(a, v)}"]}
            if a == "F":
                e["fora"].add(p)
            elif a == "C":
                e["inv"][p] = min(est["aposta"], pilha)
                e["voluntario"].add(p)
                e["pagaram"] += 1
                if p not in (sb, bb):
                    e["pagaram_fora_blinds"] += 1
                if est["aposta"] >= pilha or est["aumentos"] >= 2:
                    # só o primeiro paga; quem ainda falaria e não está all-in só desiste
                    pass
            elif a in ("R", "A"):
                alvo = min(v, pilha)
                e["inv"][p] = alvo
                e["aposta"] = alvo
                e["aumentos"] = est["aumentos"] + 1
                e["aumentador"] = p
                e["voluntario"].add(p)
                e["pagaram"] = 0
                e["pagaram_fora_blinds"] = 0
                e["fila"] = [(p + j) % n for j in range(1, n)]
            no.filhos.append(expandir(e))
        no.arrep = np.zeros((len(acoes), 169))
        no.soma = np.zeros((len(acoes), 169))
        nos.append(no)
        return no

    raiz = expandir(estado)
    return raiz, nos


# ---------------- CFR ----------------
class Solver:
    def __init__(self, k, pilha):
        self.k, self.pilha, self.n = k, pilha, k + 1
        self.raiz, self.nos = construir(k, pilha)
        d = _dados()
        self.w, self.cn, self.eq, self.bonus = d["w"], d["cn"], d["eq"], d["bonus"]
        self._cache = {}
        for no in self.nos:
            if no.jogador is None and no.tipo in ("flop", "allin"):
                R, esc = no.R
                no.R = {}
                for i in no.vivos:
                    for j in no.vivos:
                        if i != j:
                            no.R[(i, j)] = self._matriz(R[i], R[j], esc)
        self.t = 0

    def _matriz(self, ri, rj, esc):
        chave = (round(ri, 3), round(rj, 3), round(esc, 3))
        if chave not in self._cache:
            a = self.eq * (ri * (1 + self.bonus * esc))[:, None]
            b = (1 - self.eq) * (rj * (1 + self.bonus * esc))[None, :]
            s = np.where(a + b > 0, a / np.maximum(a + b, 1e-12), 0.5)
            self._cache[chave] = self.cn * s
        return self._cache[chave]

    def _outros(self, massa):
        """Para cada jogador, o produto das massas de alcance dos outros."""
        n = self.n
        esq = np.ones(n)
        dir_ = np.ones(n)
        for i in range(1, n):
            esq[i] = esq[i - 1] * massa[i - 1]
            dir_[n - 1 - i] = dir_[n - i] * massa[n - i]
        return esq * dir_

    def _valor_terminal(self, no, alcance):
        n = self.n
        massa = alcance @ self.w
        outros = self._outros(massa)
        vals = np.zeros((n, 169))
        if no.tipo == "abandonou":
            vals[0] = -no.inv[0] * outros[0]
            return vals
        if no.tipo == "desistiram":
            ganho = -no.inv.copy()
            ganho[no.vivos[0]] += no.pote
            vals += (outros * ganho)[:, None]
            return vals
        vivos = no.vivos
        vals += (-no.inv * outros)[:, None]          # quem desistiu perde o que pôs
        m_fora = 1.0
        for o in range(n):
            if o not in vivos:
                m_fora *= massa[o]
        if len(vivos) == 2:
            i, j = vivos
            for a, b in ((i, j), (j, i)):
                vals[a] = m_fora * (no.pote * (no.R[(a, b)] @ alcance[b]) - no.inv[a] * (self.cn @ alcance[b]))
            return vals
        # três ou mais: chance de cada um ~ produto das chances mano a mano, normalizado
        A, B, bruto = {}, {}, {}
        for a in vivos:
            B[a] = self.cn @ alcance[a]
        for a in vivos:
            bruto[a] = np.ones(169)
            A[a] = np.ones(169)
            for o in vivos:
                if o != a:
                    bruto[a] = bruto[a] * (no.R[(a, o)] @ alcance[o])
                    A[a] = A[a] * B[o]
        total = sum(float(self.w @ (alcance[a] * bruto[a])) for a in vivos)
        juntos = np.mean([float(self.w @ (alcance[a] * A[a])) for a in vivos])
        kappa = juntos / total if total > 1e-15 else 1.0
        for a in vivos:
            vals[a] = m_fora * (kappa * no.pote * bruto[a] - no.inv[a] * A[a])
        return vals

    def _cfr(self, no, alcance):
        if no.jogador is None:
            return self._valor_terminal(no, alcance)
        p = no.jogador
        pos = no.arrep
        s = pos.sum(axis=0)
        estr = np.where(s > 0, pos / np.where(s > 0, s, 1), 1.0 / len(no.acoes))
        vals = np.zeros((self.n, 169))
        meu = np.zeros((len(no.acoes), 169))
        for a, filho in enumerate(no.filhos):
            al = alcance.copy()
            al[p] = alcance[p] * estr[a]
            v = self._cfr(filho, al)
            meu[a] = v[p]
            vals += v
        vals[p] = (estr * meu).sum(axis=0)
        no.arrep += meu - vals[p]
        np.maximum(no.arrep, 0, out=no.arrep)    # CFR+
        no.soma += self.t * alcance[p] * estr
        return vals

    def rodar(self, iteracoes):
        for _ in range(iteracoes):
            self.t += 1
            self._cfr(self.raiz, np.ones((self.n, 169)))

    def media(self, no):
        s = no.soma.sum(axis=0)
        return np.where(s > 0, no.soma / np.where(s > 0, s, 1), 1.0 / len(no.acoes))


def _tipo_acao(rotulo):
    return rotulo[0]


def classificar(k, hist, ator):
    """Que situação é esta decisão (do ponto de vista de quem decide), ou None se não interessa.
    hist: lista de (jogador, tipo de ação F/C/X/R/A) até aqui."""
    tipos = [a for _, a in hist]
    quem = [j for j, _ in hist]
    if not hist:
        return "abrir"
    if k == 1 and hist == [(0, "C")] and ator == 1:
        return "bb_limp"
    if k == 1 and hist == [(0, "C"), (1, "R")] and ator == 0:
        return "contra_limp_iso"
    if k == 1 and hist == [(0, "C"), (1, "A")] and ator == 0:
        return "contra_allin_apos_limp"
    if hist[0][0] != 0:
        return None
    primeiro = hist[0][1]
    resto = hist[1:]
    if primeiro == "A":
        if all(a == "F" for _, a in resto) and quem[1:] == list(range(1, ator)) and ator > 0:
            return "contra_allin_frio"
        return None
    if primeiro != "R":
        return None
    # contra a abertura (ninguém re-aumentou ainda; todos entre o aumentador e você já falaram)
    if ator > 0 and quem[1:] == list(range(1, ator)) and all(a in ("F", "C") for _, a in resto):
        chamadas = sum(1 for _, a in resto if a == "C")
        if chamadas == 0:
            return "contra_abertura"
        if chamadas == 1:
            return "contra_abertura_chamada"
        return None
    # um único re-aumento (R ou A) e todo o resto desistiu, sem ninguém pagar
    agressivos = [(j, a) for j, a in resto if a in ("R", "A")]
    if any(a == "C" for _, a in resto) or not agressivos:
        return None
    if len(agressivos) == 1:
        t, a = agressivos[0]
        if ator == 0 and quem[1:] == list(range(1, k + 1)):
            return "contra_3bet" if a == "R" else "contra_allin_apos_abrir"
        return None
    if len(agressivos) == 2 and agressivos[1][0] == 0 and agressivos[0][1] == "R":
        t = agressivos[0][0]
        esperado = list(range(1, k + 1)) + [0]
        if ator == t and quem[1:] == esperado:
            return "contra_4bet" if agressivos[1][1] == "R" else "contra_allin_apos_3bet"
    return None


def resolver(args):
    k, pilha, iteracoes = args
    t0 = time.time()
    sv = Solver(k, pilha)
    sv.rodar(iteracoes)
    w = sv.w
    situacoes = []
    raiz_desiste = None

    def andar(no, hist, alcance):
        nonlocal raiz_desiste
        if no.jogador is None:
            return
        p = no.jogador
        estr = sv.media(no)
        tipo = classificar(k, hist, p)
        if tipo:
            massa = alcance @ w
            peso = float(np.prod([massa[q] for q in range(sv.n) if q != p]))
            linhas = {}
            tamanho = None
            for a, rot in enumerate(no.acoes):
                t = _tipo_acao(rot)
                linhas[t] = linhas.get(t, 0) + estr[a]
                if t == "R":
                    tamanho = float(rot[1:])
            situacoes.append({"tipo": tipo, "k_jogo": k, "atras": k - p, "peso": peso, "tamanho": tamanho,
                              "linhas": {t: np.round(v, 3).tolist() for t, v in linhas.items()}})
            if tipo == "abrir":
                raiz_desiste = float(w @ linhas["F"])
        if len(hist) >= 10:
            return
        for a, filho in enumerate(no.filhos):
            al = alcance.copy()
            al[p] = alcance[p] * estr[a]
            andar(filho, hist + [(p, _tipo_acao(no.acoes[a]))], al)

    andar(sv.raiz, [], np.ones((sv.n, 169)))
    return k, pilha, situacoes, raiz_desiste, len(sv.nos), time.time() - t0


DEPENDE_DA_MESA = {"contra_abertura", "contra_abertura_chamada", "contra_4bet", "contra_allin_frio",
                   "contra_allin_apos_3bet"}


def juntar(brutos, desiste):
    """Junta as situações de todos os jogos numa tabela por (tipo, jogadores na mesa, quantos falam
    depois de você). Quando quem aumentou pode estar em várias posições, pesa cada uma pela chance de
    a mão chegar ali (todos antes dele desistirem, ele aumentar, os do meio desistirem)."""
    tabela = {}
    for pilha in PILHAS:
        acum = {}
        for k in range(1, MAX_ATRAS + 1):
            for s in brutos[(k, pilha)]:
                mesas = range(2, MAX_ATRAS + 2) if s["tipo"] in DEPENDE_DA_MESA else [0]
                for N in mesas:
                    if N and k > N - 1:
                        continue
                    peso = s["peso"]
                    if N:
                        for k2 in range(k + 1, N):
                            peso *= desiste[(k2, pilha)]
                    chave = f'{s["tipo"]}|{N}|{s["atras"]}'
                    a = acum.setdefault(chave, {"peso": 0.0, "linhas": {}, "tamanhos": {}})
                    a["peso"] += peso
                    for t, v in s["linhas"].items():
                        a["linhas"][t] = a["linhas"].get(t, 0) + peso * np.array(v)
                    if s["tamanho"]:
                        a["tamanhos"][s["tamanho"]] = a["tamanhos"].get(s["tamanho"], 0) + peso
        saida = {}
        for chave, a in acum.items():
            if a["peso"] <= 0:
                continue
            soma = sum(a["linhas"].values())
            soma = np.where(soma > 0, soma, 1)
            item = {t: [int(round(100 * x)) for x in v / soma] for t, v in a["linhas"].items()}
            if a["tamanhos"]:
                item["tamanho"] = max(a["tamanhos"], key=a["tamanhos"].get)
            saida[chave] = item
        tabela[str(pilha)] = saida
    return tabela


def main():
    iteracoes = int(sys.argv[1]) if len(sys.argv) > 1 else ITERACOES
    tarefas = [(k, p, iteracoes) for p in PILHAS for k in range(1, MAX_ATRAS + 1)]
    tarefas.sort(key=lambda x: (-x[0], -x[1]))  # as maiores primeiro
    nucleos = max(1, (os.cpu_count() or 2) - 2)
    brutos, desiste = {}, {}
    t = time.time()
    with Pool(nucleos) as pool:
        for k, pilha, situacoes, rd, nnos, dt in pool.imap_unordered(resolver, tarefas):
            brutos[(k, pilha)] = situacoes
            desiste[(k, pilha)] = rd
            print(f"k={k} pilha={pilha}: {nnos} nós, {len(situacoes)} situações, {dt:.0f} s", flush=True)
    resultado = {"pilhas": PILHAS, "nomes": _dados()["nomes"], "abertura": ABERTURA,
                 "abertura_sb": ABERTURA_SB, "isolar_bb": ISOLAR_BB, "limite_allin": LIMITE_ALLIN,
                 "iteracoes": iteracoes, "max_jogadores": MAX_ATRAS + 1,
                 "tabelas": juntar(brutos, desiste)}
    with open(SAIDA, "w", encoding="utf-8") as f:
        json.dump(resultado, f, separators=(",", ":"))
    print(f"pronto em {time.time() - t:.0f} s -> {SAIDA} ({os.path.getsize(SAIDA) // 1024} KB)")


if __name__ == "__main__":
    main()
