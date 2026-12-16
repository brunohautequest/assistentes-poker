"""(Uso de desenvolvimento) Gera modelos/equidade_169.npz: para cada par de tipos de mão inicial
(169 x 169), a chance de a primeira vencer a segunda indo até o fim (empate = meio), e quantas
combinações da segunda sobram quando você tem a primeira (cartas bloqueadas).
É a base do cálculo do pré-flop por equilíbrio (gerar_preflop.py).

Uso: py -3.12 gerar_equidades.py [mesas]   (padrão: 24000 mesas sorteadas)"""
import os
import random
import sys
import time
from multiprocessing import Pool

import numpy as np

import estrategia as E

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "modelos", "equidade_169.npz")
CARTAS = [E.converter(c) for c in E.BARALHO]          # 52 cartas, índice 0..51
COMBOS = [(i, j) for i in range(52) for j in range(i + 1, 52)]   # 1326 pares de cartas


def nomes_169():
    """AA, AKs, AKo, ..., 22 (169 tipos), e o tipo de cada um dos 1326 pares de cartas."""
    v = E.VALORES[::-1]
    nomes = []
    for i, a in enumerate(v):
        for j, b in enumerate(v):
            if i == j:
                nomes.append(a + b)
            elif i < j:
                nomes.append(a + b + "s")
                nomes.append(a + b + "o")
    indice = {n: k for k, n in enumerate(nomes)}
    tipo = []
    for i, j in COMBOS:
        tipo.append(indice[E.notacao([E.BARALHO[i], E.BARALHO[j]])])
    return nomes, np.array(tipo)


def _lote(args):
    semente, quantas = args
    rnd = random.Random(semente)
    n = len(COMBOS)
    vitorias = np.zeros((n, n), dtype=np.float32)
    jogos = np.zeros((n, n), dtype=np.float32)
    a = np.array([c[0] for c in COMBOS])
    b = np.array([c[1] for c in COMBOS])
    for _ in range(quantas):
        mesa = rnd.sample(range(52), 5)
        ms = set(mesa)
        mc = [CARTAS[k] for k in mesa]
        forca = np.full(n, -1, dtype=np.int64)
        for k, (i, j) in enumerate(COMBOS):
            if i in ms or j in ms:
                continue
            forca[k] = E.avaliar([CARTAS[i], CARTAS[j]] + mc)
        ok = forca >= 0
        f = forca[ok]
        idx = np.nonzero(ok)[0]
        # pares de mãos que não dividem carta
        aa, bb = a[idx], b[idx]
        livre = ~((aa[:, None] == aa[None, :]) | (aa[:, None] == bb[None, :]) |
                  (bb[:, None] == aa[None, :]) | (bb[:, None] == bb[None, :]))
        v = (f[:, None] > f[None, :]).astype(np.float32) + 0.5 * (f[:, None] == f[None, :])
        sub = np.ix_(idx, idx)
        vitorias[sub] += v * livre
        jogos[sub] += livre
    return vitorias, jogos


def main():
    total = int(sys.argv[1]) if len(sys.argv) > 1 else 24000
    nucleos = max(1, (os.cpu_count() or 2) - 2)
    por = total // nucleos
    t = time.time()
    with Pool(nucleos) as p:
        partes = p.map(_lote, [(1000 + k, por) for k in range(nucleos)])
    vit = sum(x[0] for x in partes)
    jog = sum(x[1] for x in partes)
    nomes, tipo = nomes_169()
    m = len(nomes)
    # junta por tipo de mão
    V = np.zeros((m, m))
    J = np.zeros((m, m))
    np.add.at(V, (tipo[:, None], tipo[None, :]), vit)
    np.add.at(J, (tipo[:, None], tipo[None, :]), jog)
    equidade = np.where(J > 0, V / np.maximum(J, 1), 0.5)
    # combinações compatíveis: para cada combo do tipo i, quantos combos do tipo j não dividem carta
    combos = np.bincount(tipo, minlength=m).astype(float)
    compat = np.zeros((m, m))
    for k, (i, j) in enumerate(COMBOS):
        for k2, (i2, j2) in enumerate(COMBOS):
            if i != i2 and i != j2 and j != i2 and j != j2:
                compat[tipo[k], tipo[k2]] += 1
    compat /= combos[:, None]
    np.savez(SAIDA, nomes=np.array(nomes), equidade=equidade, compat=compat, combos=combos, mesas=total)
    print(f"{total} mesas em {time.time() - t:.0f} s -> {SAIDA}")
    ix = {n: k for k, n in enumerate(nomes)}
    for x, y in (("AA", "KK"), ("AKo", "QQ"), ("AKs", "22"), ("72o", "AA"), ("JTs", "AKo")):
        print(x, "x", y, round(equidade[ix[x], ix[y]], 3))


if __name__ == "__main__":
    main()
