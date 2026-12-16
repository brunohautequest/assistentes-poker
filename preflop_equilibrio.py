"""Pré-flop por equilíbrio: consulta as tabelas de modelos/preflop_equilibrio.json, calculadas por CFR
em gerar_preflop.py (veja lá o jogo simplificado usado no cálculo).

Cada tabela diz, para cada uma das 169 mãos iniciais, com que frequência a estratégia de equilíbrio
desiste (F), passa (X), paga (C), aumenta (R) ou vai all-in (A), conforme a situação, quantos jogadores
há na mesa, quantos falam depois de você e quantos big blinds você tem."""
import json
import math
import os

AQUI = os.path.dirname(os.path.abspath(__file__))
ARQUIVO = os.path.join(AQUI, "modelos", "preflop_equilibrio.json")

# situações cuja tabela depende de quantos jogadores há na mesa (quem aumentou pode estar em várias posições)
DEPENDE_DA_MESA = {"contra_abertura", "contra_abertura_chamada", "contra_4bet", "contra_allin_frio",
                   "contra_allin_apos_3bet"}
MESA_PADRAO = 6

_dados = None
_carregado = False


def carregar():
    global _dados, _carregado
    if not _carregado:
        _carregado = True
        try:
            with open(ARQUIVO, encoding="utf-8") as f:
                _dados = json.load(f)
            _dados["_ix"] = {n: i for i, n in enumerate(_dados["nomes"])}
        except Exception:
            _dados = None
    return _dados


def disponivel():
    return carregar() is not None


def pilha_da_tabela(em_bb):
    """Tamanho de pilha calculado mais próximo (em escala proporcional)."""
    d = carregar()
    pilhas = d["pilhas"]
    em_bb = max(pilhas[0], min(pilhas[-1], em_bb or pilhas[-1]))
    return min(pilhas, key=lambda p: abs(math.log(p / em_bb)))


def consultar(tipo, nota, em_bb, atras, jogadores=None):
    """Frequências {F/X/C/R/A: 0..1} para a mão 'nota' (ex.: 'A7s'), ou None se não houver tabela.
    atras: quantos jogadores falam depois de você antes do flop (None = posição desconhecida: média das
    posições possíveis). jogadores: quantos na mesa (None = 6). Também devolve 'tamanho' (o aumento
    usado no cálculo, em big blinds), quando houver."""
    d = carregar()
    if d is None or nota not in d["_ix"]:
        return None
    tab = d["tabelas"][str(pilha_da_tabela(em_bb))]
    maximo = d.get("max_jogadores", 8)
    N = max(2, min(maximo, jogadores or MESA_PADRAO))
    if atras is not None and atras >= N:
        N = min(maximo, atras + 1)
    i = d["_ix"][nota]

    def item(at):
        if tipo in DEPENDE_DA_MESA:
            for n in (N,) + tuple(range(N + 1, maximo + 1)) + tuple(range(N - 1, 1, -1)):
                x = tab.get(f"{tipo}|{n}|{at}")
                if x:
                    return x
            return None
        return tab.get(f"{tipo}|0|{at}")

    if atras is not None:
        candidatos = [item(atras)]
    else:  # posição desconhecida: média das posições fora dos blinds (ou de todas, se não houver)
        fora_blinds = [item(a) for a in range(2, N)]
        candidatos = [x for x in fora_blinds if x] or [item(a) for a in range(0, N)]
    candidatos = [x for x in candidatos if x]
    if not candidatos:
        return None
    freq = {}
    for x in candidatos:
        for t in ("F", "X", "C", "R", "A"):
            if t in x:
                freq[t] = freq.get(t, 0.0) + x[t][i] / 100.0 / len(candidatos)
    total = sum(freq.values()) or 1.0
    freq = {t: v / total for t, v in freq.items()}
    tamanhos = [x["tamanho"] for x in candidatos if x.get("tamanho")]
    if tamanhos:
        freq["tamanho"] = max(set(tamanhos), key=tamanhos.count)
    return freq


_FORCA = None


def _forca():
    """Classificação das mãos pela chance contra 1 mão qualquer (modelos/ranking_allin.json): 0 = melhor."""
    global _FORCA
    if _FORCA is None:
        try:
            with open(os.path.join(AQUI, "modelos", "ranking_allin.json"), encoding="utf-8") as f:
                _FORCA = {k: v["percentil"] for k, v in json.load(f).items()}
        except Exception:
            _FORCA = {}
    return _FORCA


def faixa_que_continua(tipo, em_bb, atras, jogadores=None):
    """Para ajustar a tabela a aumentos maiores que os do cálculo: lista das mãos da tabela ordenadas
    da que mais continua (re-aumenta/paga) para a que menos, com a fração acumulada das combinações."""
    d = carregar()
    if d is None:
        return []
    forca = _forca()
    lista = []
    for nota in d["nomes"]:
        f = consultar(tipo, nota, em_bb, atras, jogadores)
        if not f:
            continue
        agressivo = f.get("R", 0) + f.get("A", 0)
        continua = agressivo + f.get("C", 0)
        lista.append((continua, agressivo, nota))
    # mais continua primeiro; empate (ex.: várias mãos que sempre aumentam): a mais forte primeiro
    lista.sort(key=lambda x: (-round(x[0], 2), forca.get(x[2], 1.0)))
    combos = {n: 6 if len(n) == 2 else 4 if n.endswith("s") else 12 for n in d["nomes"]}
    total = sum(combos.values())
    acumulado, saida = 0, []
    for continua, agressivo, nota in lista:
        acumulado += combos[nota]
        saida.append((nota, acumulado / total, continua, agressivo))
    return saida
