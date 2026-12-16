"""(Uso de desenvolvimento) Gera modelos/ranking_allin.json: para cada mão inicial (169 tipos),
a chance de vencer contra 1 mão qualquer indo até o fim, e em que fração das melhores mãos ela está.
É a classificação usada na estratégia de poucas fichas (all-in ou desiste)."""
import json
import os
import random

import estrategia as E

AQUI = os.path.dirname(os.path.abspath(__file__))
SIMULACOES = 6000


def tipos():
    v = E.VALORES[::-1]  # A, K, ..., 2
    for i, a in enumerate(v):
        for j, b in enumerate(v):
            if i == j:
                yield a + b, [a + "s", b + "h"], 6
            elif i < j:
                yield a + b + "s", [a + "s", b + "s"], 4
                yield a + b + "o", [a + "s", b + "h"], 12


def main():
    random.seed(7)
    lista = []
    for nome, mao, combos in tipos():
        lista.append((E.chance_de_vencer(mao, [], 1, simulacoes=SIMULACOES), nome, combos))
    lista.sort(reverse=True)
    total = sum(c for _, _, c in lista)
    acumulado, ranking = 0, {}
    for chance, nome, combos in lista:
        acumulado += combos
        ranking[nome] = {"chance": round(chance, 4), "percentil": round(acumulado / total, 4)}
    with open(os.path.join(AQUI, "modelos", "ranking_allin.json"), "w", encoding="utf-8") as f:
        json.dump(ranking, f, indent=0)
    for nome in ("AA", "KK", "AKs", "A7o", "A2o", "K9o", "87s", "Q4o", "22", "72o"):
        print(nome, ranking[nome])


if __name__ == "__main__":
    main()
