"""Janelinha do Prominence Poker: mostra suas cartas, as cartas da mesa, o seu jogo
e as probabilidades (chance de vencer e chance de formar cada jogo até o river).

Uso: py -3.12 prominence/assistente.py   (ou "Abrir assistente Prominence.bat")
Suas cartas só aparecem no jogo quando você clica no olho (a carta virada no canto de baixo
à esquerda): clique nele uma vez em cada mão nova e a janelinha guarda as cartas.
"""
import ctypes
import itertools
import json
import os
import random
import sys
import threading
import time
import tkinter as tk

from PIL import ImageGrab

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))

import leitor_cartas as K   # noqa: E402  (leitor das cartas do Prominence)
import leitor_numeros as N  # noqa: E402  (pote e suas fichas)
import leitor_marcadores as M  # noqa: E402  (apostas e desistências dos adversários)
import decisao as D         # noqa: E402  (decisão da jogada, sem API)
import estrategia as E      # noqa: E402  (motor de probabilidades do assistente do Discord)
from gravar import achar_janela  # noqa: E402

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

ARQ_POSICAO = os.path.join(AQUI, "posicao.json")
INTERVALO = 0.15          # segundos entre leituras da tela
SEM_MESA_NOVA_MAO = 6.0   # segundos sem cartas na mesa (depois de ter tido) = mão nova
                          # (no fim da mão a animação do vencedor esconde as cartas por ~5 s)
MAX_ADVERSARIOS = 5
SIMULACOES = 3000


# ---------------- acompanhamento da mão ----------------
class Mao:
    """Junta as leituras: a mesa só cresce dentro da mão (no fim da mão o jogo apaga as cartas
    que não entraram no jogo vencedor, então uma leitura com menos cartas não apaga a mesa);
    suas cartas ficam guardadas depois que você olha."""

    def __init__(self):
        self.mao = []
        self.mesa = []
        self._t_sem_mesa = None
        self._cand = None

    def atualizar(self, mao_lida, mesa_lida, agora):
        if not mesa_lida:
            if self.mesa:
                if self._t_sem_mesa is None:
                    self._t_sem_mesa = agora
                elif agora - self._t_sem_mesa >= SEM_MESA_NOVA_MAO:
                    self.mesa, self.mao, self._t_sem_mesa = [], [], None  # mão nova
        else:
            self._t_sem_mesa = None
            if mesa_lida[:len(self.mesa)] == self.mesa:
                self.mesa = mesa_lida                    # flop, turn, river chegando
                self._cand = None
            elif set(mesa_lida) <= set(self.mesa):
                pass                                     # fim da mão: cartas apagadas
            elif len(set(mesa_lida) & set(self.mesa)) >= 2:
                # mesma mão, mas o leitor pulou alguma carta: junta as novas
                self.mesa = (self.mesa + [c for c in mesa_lida if c not in self.mesa])[:5]
                self._cand = None
            elif mesa_lida == self._cand:
                self.mesa, self.mao, self._cand = mesa_lida, [], None  # mesa de outra mão
            else:
                self._cand = mesa_lida
        if len(mao_lida) == 2 and not set(mao_lida) & set(self.mesa):
            self.mao = mao_lida

    def corrigir(self, mao, mesa):
        """Cartas lidas pelo Claude quando o leitor não reconheceu alguma."""
        if mesa:
            self.mesa, self._cand, self._t_sem_mesa = list(mesa), None, None
        if len(mao) == 2 and not set(mao) & set(self.mesa):
            self.mao = list(mao)


# ---------------- probabilidades ----------------
def chance_de_formar(mao, mesa):
    """Chance de cada jogo (categoria) no fim da mão, com as cartas que faltam na mesa."""
    conhecidas = set(mao + mesa)
    resto = [c for c in E.BARALHO if c not in conhecidas]
    faltam = 5 - len(mesa)
    base = [E.converter(c) for c in mao + mesa]
    contagem = [0] * 9
    if faltam <= 2:
        combos = list(itertools.combinations(resto, faltam))
    else:
        combos = [random.sample(resto, faltam) for _ in range(SIMULACOES)]
    for extra in combos:
        cat = E.avaliar(base + [E.converter(c) for c in extra]) >> 20
        contagem[cat] += 1
    total = len(combos)
    return [x / total for x in contagem]


NOMES_EN = ["High card", "Pair", "Two pair", "Three of a kind", "Straight", "Flush", "Full house",
            "Four of a kind", "Straight flush"]
_UM = {2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9", 10: "10", 11: "Jack", 12: "Queen",
       13: "King", 14: "Ace"}
_VARIOS = {2: "2s", 3: "3s", 4: "4s", 5: "5s", 6: "6s", 7: "7s", 8: "8s", 9: "9s", 10: "10s", 11: "Jacks",
           12: "Queens", 13: "Kings", 14: "Aces"}


def nome_ingles(mao, mesa):
    """Combinação atual em inglês: 'Pair of Queens', 'Flush, Ace high', 'Ace-Queen suited'..."""
    if len(mao) != 2:
        return ""
    a, b = (E.converter(c) for c in mao)
    if not mesa:
        if a[0] == b[0]:
            return f"Pair of {_VARIOS[a[0]]}"
        alto, baixo = max(a[0], b[0]), min(a[0], b[0])
        return f"{_UM[alto]}-{_UM[baixo]} {'suited' if a[1] == b[1] else 'offsuit'}"
    v = E.avaliar([E.converter(c) for c in mao + mesa])
    cat, r1, r2 = v >> 20, (v >> 16) & 15, (v >> 12) & 15
    if cat == 0:
        return f"High card, {_UM[r1]}"
    if cat == 1:
        return f"Pair of {_VARIOS[r1]}"
    if cat == 2:
        return f"Two pair, {_VARIOS[r1]} and {_VARIOS[r2]}"
    if cat == 3:
        return f"Three of a kind, {_VARIOS[r1]}"
    if cat == 4:
        return f"Straight, {_UM[r1]} high"
    if cat == 5:
        return f"Flush, {_UM[r1]} high"
    if cat == 6:
        return f"Full house, {_VARIOS[r1]} over {_VARIOS[r2]}"
    if cat == 7:
        return f"Four of a kind, {_VARIOS[r1]}"
    return "Royal flush" if r1 == 14 else f"Straight flush, {_UM[r1]} high"


def calcular(mao, mesa):
    r = {"jogo": nome_ingles(mao, mesa), "vencer": {}, "formar": None}
    for n in range(1, MAX_ADVERSARIOS + 1):
        r["vencer"][n] = E.chance_de_vencer(mao, mesa, n, SIMULACOES)
    if len(mesa) < 5:
        r["formar"] = chance_de_formar(mao, mesa)
    return r


def _registrar(texto):
    with open(os.path.join(AQUI, "assistente.log"), "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {texto}\n")


def fichas_txt(x):
    return f"{x:,}".replace(",", ".")


COMPARAR = "--comparar" in sys.argv  # modo comparação: pede também a sugestão do Claude e registra as duas


def contexto_para_o_claude(mao, mesa, calc, pote=None, fichas=None, pode_passar=None):
    """Texto com os números da janelinha, mandado junto com a tela no modo comparação."""
    ruas = {0: "antes do flop", 3: "flop", 4: "turn", 5: "river"}
    linhas = [f"Suas cartas: {' '.join(E.bonita(c) for c in mao)}",
              f"Mesa ({ruas.get(len(mesa), '')}): {' '.join(E.bonita(c) for c in mesa) or 'nenhuma carta'}",
              f"Jogo atual: {calc['jogo']}",
              "Chance de vencer: " + "; ".join(f"contra {n}: {100 * p:.1f}%" for n, p in calc["vencer"].items())]
    if calc["formar"]:
        linhas.append("Chance de formar até o river: " + "; ".join(
            f"{E.NOME_JOGO[i]} {100 * p:.1f}%" for i, p in enumerate(calc["formar"]) if p >= 0.005))
    if pote:
        linhas.append(f"Pote (já lido): {fichas_txt(pote)}")
    if fichas:
        linhas.append(f"Suas fichas (já lido): {fichas_txt(fichas)}")
    if pode_passar is not None:
        linhas.append("Dá para passar sem pagar (✓ no menu): " + ("sim" if pode_passar else "não, há aposta para pagar"))
    return "\n".join(linhas)


# ---------------- leitura da tela (em outra linha de execução) ----------------
class Trabalhador(threading.Thread):
    ESPERA_FALHA = 1.0      # segundos que uma carta não lida precisa ficar na tela antes de chamar o Claude
    INTERVALO_CLAUDE = 4.0  # no mínimo esse tempo entre duas leituras feitas pelo Claude

    def __init__(self):
        super().__init__(daemon=True)
        self.leitor = K.Leitor()
        self.numeros = N.LeitorNumeros()
        self.claude = None
        self.mao = Mao()
        self.trava = threading.Lock()         # estado mostrado na janelinha
        self.trava_leitor = threading.Lock()  # o leitor é usado também pela leitura do Claude
        self.trava_mao = threading.Lock()
        self.estado = {"jogo_aberto": False, "mao": [], "mesa": [], "calc": None, "fonte_claude": False,
                       "sugestao": None, "claude": "ligando o Claude…", "aprendidas": 0,
                       "pote": None, "fichas": None, "locais": 0, "posicao": None, "bb": None, "contagem": None}
        self._calc_chave = None
        self._falha_desde = None
        self._falha_chave = None
        self._ja_perguntado = set()
        self._ult_leitura_claude = 0.0
        self._lendo = False
        self._vez_hist = []
        self._vez_antes = False
        self._turno = 0
        self._turnos_contados = set()
        # acompanhamento da mão: assentos dos adversários (pela posição do marcador) e o pote no começo da rodada
        self._assentos = {}
        self._rua = 0
        self._pote_rua = 0
        self._pote_antes = None
        self._decisao_chave = None
        self._bb = None            # big blind da mesa (guardado de uma mão para outra)
        # correções feitas por você na janelinha: total de jogadores na mesa (vale até você mudar ou voltar
        # ao automático) e quantos desistiram (soma à contagem lida; vale só para a mão atual)
        self._mesa_fixa = None
        self._ajuste_fold = 0
        # leitura da memória do jogo (só leitura): fichas de cada um, quantos sentados, quanto pagar (reserva)
        try:
            import memoria_mesa
            self.mem = memoria_mesa.MesaMemoria()
        except Exception as e:
            _registrar(f"memória: {e!r}")
            self.mem = None
        self._mem = None
        self.ver_cartas = False      # botão VER CARTAS (só bots)
        self._mem_validada = False
        self._t_sem_mem = 0.0
        self._vez_mem_antes = False
        self._posicao_mao = None   # sua posição nesta mão (vista antes de alguém aumentar)
        # modo comparação
        self._comparados = {}  # turno -> última sugestão interna registrada
        self._pasta_comp = None
        if COMPARAR:
            self._pasta_comp = os.path.join(AQUI, "comparacao", time.strftime("%Y%m%d-%H%M%S"))
            os.makedirs(self._pasta_comp, exist_ok=True)
            self.estado["claude_sug"] = None

    def _ligar_claude(self):
        try:
            from claude_ajuda import Claude
            self.claude = Claude()
        except Exception as e:
            _registrar(f"Claude: {e!r}")
            self.claude = None
        self._atualizar_status_claude()

    def religar_claude(self):
        """Depois de colar uma chave nova: tenta ligar o Claude de novo."""
        with self.trava:
            self.estado["claude"] = "ligando o Claude…"
        threading.Thread(target=self._ligar_claude, daemon=True).start()

    def run(self):
        threading.Thread(target=self._ligar_claude, daemon=True).start()  # a leitura não espera o Claude
        while True:
            inicio = time.time()
            try:
                self._passo()
            except Exception as e:  # nunca deixar a janelinha travar por causa de uma leitura
                _registrar(repr(e))
            time.sleep(max(0.0, INTERVALO - (time.time() - inicio)))

    def _atualizar_status_claude(self):
        c = self.claude
        if c is None:
            texto = "Claude desligado (não carregou; veja prominence/assistente.log)"
        elif c.erro and not c.disponivel:
            texto = f"Claude desligado: {c.erro}"
        elif c.erro:
            texto = f"Claude: {c.erro}"
        else:
            texto = f"Claude ligado só para ler carta desconhecida · {c.consultas} consulta{'s' if c.consultas != 1 else ''}"
        with self.trava:
            self.estado["claude"] = texto

    def _passo(self):
        jan = achar_janela()
        if not jan:
            with self.trava:
                self.estado["jogo_aberto"] = False
            return
        _, caixa = jan
        img = K.referencia(ImageGrab.grab(bbox=caixa, all_screens=True))  # reduz para 1920x1080 uma vez só
        agora = time.time()
        # 1º a memória do jogo (exata); a tela só entra quando a memória não está disponível
        mem = self.mem.ler(self.ver_cartas) if self.mem and hasattr(self.mem, "gc") else None
        if mem and self._memoria_confere(img, mem):
            self._t_sem_mem = 0.0
            self._passo_memoria(mem)
            return
        if not mem:
            self._t_sem_mem = self._t_sem_mem or agora
            if agora - self._t_sem_mem > 5:
                self._mem_validada = False  # mesa nova ou jogo reaberto: confere de novo
        with self.trava_leitor:
            mao_lida, mesa_lida = self.leitor.ler(img)
            n_mao, n_mesa, verso = self.leitor.vagas(img)
            na_mesa = self.leitor.mesa_na_tela(img)
            vez = na_mesa and self.leitor.sua_vez(img)
            pode_passar = self.leitor.pode_passar(img) if vez else None
        marcadores = []
        if na_mesa:
            fichas, pote = self.numeros.ler_numeros(img)
            marcadores = M.ler_marcadores(img, self.numeros)
            with self.trava:
                if fichas is not None:
                    self.estado["fichas"] = fichas
                if pote is not None:
                    self.estado["pote"] = pote
        with self.trava_mao:
            antes = (tuple(self.mao.mao), tuple(self.mao.mesa))
            self.mao.atualizar(mao_lida, mesa_lida, agora)
            mao, mesa = list(self.mao.mao), list(self.mao.mesa)
        if (tuple(mao), tuple(mesa)) != antes:
            with self.trava:
                self.estado["fonte_claude"] = False
        if na_mesa:
            self._acompanhar_mao(antes, mao, mesa, marcadores)
            self._mem = self.mem.ler() if self.mem else None
            # só confia na memória se as suas fichas nela baterem com as da tela (a tela arredonda com K);
            # quando a tela não lê as fichas num instante, mantém a última conferência
            if self._mem and fichas is not None:
                self._mem_valida = abs(self._mem["fichas"] - fichas) <= max(10, 0.002 * fichas)
            if not getattr(self, "_mem_valida", False):
                self._mem = None
            with self.trava:
                self.estado["mem"] = self._mem
        with self.trava:
            self.estado.update(jogo_aberto=True, mao=mao, mesa=mesa)
        self._conferir_falha(img, agora, mao_lida, mesa_lida, n_mao, n_mesa, na_mesa)
        chave = (tuple(mao), tuple(mesa))
        if chave != self._calc_chave:
            self._calc_chave = chave
            calc = calcular(mao, mesa) if len(mao) == 2 else None
            with self.trava:
                if self._calc_chave == chave:
                    self.estado["calc"] = calc
        self._conferir_vez(img, vez, mao, mesa, pode_passar, marcadores)

    # ----- leitura pela memória do jogo -----
    def _memoria_confere(self, img, mem):
        """Na primeira vez numa mesa, confere as suas fichas da memória com as da tela."""
        if self._mem_validada:
            return True
        fichas, _ = self.numeros.ler_numeros(img)
        if fichas is not None and abs(mem["fichas"] - fichas) <= max(10, 0.002 * fichas):
            self._mem_validada = True
        return self._mem_validada

    def _passo_memoria(self, mem):
        mao, mesa = list(mem["mao"]), list(mem["mesa"])
        if mem.get("bb"):
            self._bb = mem["bb"]
        cont = {"na_mesa": mem["na_mesa"], "desistiram": mem["desistiram"], "na_mao": mem["adversarios_na_mao"],
                "conhecido": True, "mesa_corrigida": False, "da_memoria": True, "fold_corrigido": False}
        bots = [(nome, cartas) for _, (nome, cartas) in sorted(mem["cartas_bots"].items())] if self.ver_cartas else []
        with self.trava:
            self.estado.update(jogo_aberto=True, mao=mao, mesa=mesa, pote=mem["pote"], fichas=mem["fichas"],
                               bb=self._bb, posicao=mem["posicao"], contagem=cont, mem=mem, fonte_claude=False,
                               bots=bots)
        chave = (tuple(mao), tuple(mesa))
        if chave != self._calc_chave:
            self._calc_chave = chave
            calc = calcular(mao, mesa) if len(mao) == 2 else None
            with self.trava:
                self.estado["calc"] = calc
        with self.trava:
            calc = self.estado["calc"]
        # chance de verdade contra as cartas dos bots (VER CARTAS)
        desconhecidos = max(0, mem["adversarios_na_mao"] - len(bots))
        chance_real = None
        if bots and len(mao) == 2:
            chave_b = (tuple(mao), tuple(mesa), tuple(tuple(c) for _, c in bots), desconhecidos)
            if chave_b != getattr(self, "_chave_bots", None):
                self._chave_bots = chave_b
                self._chance_real = E.chance_contra_conhecidas(mao, mesa, [c for _, c in bots], desconhecidos, 3000)
            chance_real = self._chance_real
        with self.trava:
            self.estado["chance_real"] = chance_real
        vez = mem["sua_vez"]
        if vez and not self._vez_mem_antes:
            self._turno += 1
        self._vez_mem_antes = vez
        if not vez or len(mao) != 2 or not calc:
            return
        pagar, maior = mem["pagar"], mem["maior_aposta"]
        n = max(1, mem["adversarios_na_mao"])
        chave_d = (chave, pagar, mem["pote"], n, bool(bots), chance_real)
        if chave_d == self._decisao_chave:
            return
        self._decisao_chave = chave_d
        if bots and chance_real is not None:
            s = D.decidir_vendo(mao, mesa, chance_real, mem["pote"], mem["fichas"], pagar, maior, bots, desconhecidos)
        else:
            aumentou_antes = not mesa and mem["minha_aposta"] > (mem["bb"] or 0)
            s = D.decidir(mao, mesa, calc["vencer"], mem["pote"], mem["fichas"], pagar == 0, pagar, n, maior,
                          big_blind=mem["bb"] or self._bb, aumentou=mem["aumentou"], posicao=mem["posicao"],
                          aumentou_antes=aumentou_antes)
        if not s:
            return
        with self.trava:
            self.estado["sugestao"] = {"chave": chave, "pensando": False, "r": s, "local": True, "turno": self._turno}
            if self._turno not in self._turnos_contados:
                self._turnos_contados.add(self._turno)
                self.estado["locais"] += 1

    # ----- acompanhamento da mão (adversários e rodadas) -----
    def _acompanhar_mao(self, antes, mao, mesa, marcadores):
        with self.trava:
            pote = self.estado["pote"]
        mao_antes, mesa_antes = antes
        mao_nova = (mesa_antes and not mesa) or (mao and mao_antes and tuple(mao) != mao_antes)
        # pote bem menor que antes, ainda sem cartas na mesa: começou outra mão
        if not mesa and pote is not None and self._pote_antes and pote < 0.5 * self._pote_antes:
            mao_nova = True
        if mao_nova:
            self._assentos, self._rua, self._pote_rua, self._posicao_mao = {}, 0, 0, None
            self._ajuste_fold = 0
            if self.mem and hasattr(self.mem, "nova_mao"):
                self.mem.nova_mao()
        if len(mesa) > self._rua:
            self._rua, self._pote_rua = len(mesa), pote or self._pote_rua  # rodada nova: guarda o pote
            if self.mem and hasattr(self.mem, "nova_rodada"):
                self.mem.nova_rodada()
        if pote is not None:
            self._pote_antes = pote
        for m in marcadores:
            if not m.get("seu"):
                self._assentos[round(m["x"] / 150)] = m["tipo"]
        if not mesa and marcadores:
            # antes do flop: big blind da mesa e sua posição (pelos blinds, antes de alguém aumentar)
            bb, posicao = D.big_blind_e_posicao(marcadores, pote, self.adversarios_na_mao())
            if bb:
                self._bb = bb
            if posicao:
                self._posicao_mao = posicao
        with self.trava:
            self.estado["posicao"] = self._posicao_mao
            self.estado["bb"] = self._bb
            self.estado["contagem"] = self.contagem()

    def contagem(self):
        """Quantos jogadores na mesa (com você), quantos desistiram e quantos adversários ainda estão na mão.
        Vem dos marcadores vistos nesta mão (cada adversário que agiu) e das suas correções."""
        assentos = dict(self._assentos)
        vistos = len(assentos)
        fold_lidos = sum(1 for t in assentos.values() if t == "desistiu")
        mem = self._mem
        sentados = mem["adversarios_sentados"] if mem and mem.get("adversarios_sentados") else None
        adv_mesa = (self._mesa_fixa - 1) if self._mesa_fixa else (sentados or vistos)
        conhecido = bool(self._mesa_fixa or sentados or vistos)
        if not conhecido:
            adv_mesa = 2  # ainda não deu para ver ninguém: conto 2 adversários
        fold = max(0, min(adv_mesa, fold_lidos + self._ajuste_fold))
        return {"na_mesa": adv_mesa + 1, "desistiram": fold, "na_mao": max(0, adv_mesa - fold),
                "conhecido": conhecido, "mesa_corrigida": bool(self._mesa_fixa), "da_memoria": bool(sentados),
                "fold_corrigido": self._ajuste_fold != 0}

    def adversarios_na_mao(self):
        """Adversários ainda na mão (pela contagem acima; no mínimo 1)."""
        return max(1, self.contagem()["na_mao"])

    def _publicar_contagem(self):
        with self.trava:
            self.estado["contagem"] = self.contagem()
        self._decisao_chave = None  # refaz a sugestão com a contagem nova

    def corrigir_mesa(self, delta):
        """Botões − / + de "na mesa": fixa o total de jogadores (com você), de 2 a 9."""
        atual = self.contagem()["na_mesa"]
        self._mesa_fixa = max(2, min(9, atual + delta))
        self._publicar_contagem()

    def corrigir_desistiram(self, delta):
        """Botões − / + de "desistiram": corrige a contagem desta mão."""
        c = self.contagem()
        novo = max(0, min(c["na_mesa"] - 1, c["desistiram"] + delta))
        self._ajuste_fold += novo - c["desistiram"]
        self._publicar_contagem()

    def contagem_automatica(self):
        self._mesa_fixa = None
        self._ajuste_fold = 0
        self._publicar_contagem()

    # ----- leitura reserva pelo Claude -----
    def _conferir_falha(self, img, agora, mao_lida, mesa_lida, n_mao, n_mesa, na_mesa):
        """Carta virada para cima na tela que o leitor não leu: depois de 1 s, pergunta ao Claude.
        Só numa mesa (selo REP na tela): em menus e animações nunca chama o Claude."""
        falha = na_mesa and (n_mesa > len(mesa_lida) or (n_mao == 2 and len(mao_lida) != 2))
        if not falha:
            self._falha_desde, self._falha_chave = None, None
            return
        chave = (tuple(mao_lida), tuple(mesa_lida), n_mao, n_mesa)
        if chave != self._falha_chave or self._falha_desde is None:
            self._falha_chave, self._falha_desde = chave, agora
            return
        if (agora - self._falha_desde < self.ESPERA_FALHA or chave in self._ja_perguntado or self._lendo
                or agora - self._ult_leitura_claude < self.INTERVALO_CLAUDE
                or not (self.claude and self.claude.disponivel)):
            return
        self._ja_perguntado.add(chave)
        self._ult_leitura_claude = agora
        self._lendo = True
        threading.Thread(target=self._ler_com_claude, args=(img, n_mao, n_mesa), daemon=True).start()

    def _ler_com_claude(self, img, n_mao, n_mesa):
        try:
            v = K.referencia(img)
            from PIL import Image
            recorte = Image.fromarray(v[630:985, 90:490])
            r = self.claude.ler_cartas(recorte)
            if r is None:
                return
            mao, mesa = r
            if len(mesa) != n_mesa or (n_mao == 2 and len(mao) != 2):
                _registrar(f"Claude leu {mao} {mesa}, mas a tela mostrava {n_mao}/{n_mesa} cartas; ignorei")
                return
            with self.trava_leitor:
                aprendidas = self.leitor.aprender(img, mao, mesa)
            with self.trava_mao:
                self.mao.corrigir(mao, mesa)
            with self.trava:
                self.estado["fonte_claude"] = True
                self.estado["aprendidas"] += len(aprendidas)
            _registrar(f"Claude leu {mao} {mesa}; aprendi {aprendidas}")
        except Exception as e:
            _registrar(f"leitura pelo Claude: {e!r}")
        finally:
            self._lendo = False
            self._atualizar_status_claude()

    # ----- sugestão na sua vez (calculada aqui, sem API) -----
    def _conferir_vez(self, img, vez, mao, mesa, pode_passar, marcadores):
        self._vez_hist = (self._vez_hist + [vez])[-2:]
        firme = len(self._vez_hist) == 2 and all(self._vez_hist)
        if firme and not self._vez_antes:
            self._turno += 1
            # nova vez antes do flop, na mesma mão: se a sugestão anterior era aumentar, você aumentou
            pf = getattr(self, "_pf", None)
            if not mesa and pf and pf["mao"] == tuple(mao) and pf["ultima"] in ("RAISE", "ALL IN"):
                pf["aumentou"] = True
        self._vez_antes = firme
        with self.trava:
            calc, pote, fichas = self.estado["calc"], self.estado["pote"], self.estado["fichas"]
        if not firme or len(mao) != 2 or not calc:
            return
        preflop = not mesa
        aposta_sua = None
        if not preflop and pote is not None:
            # o que você já pôs nesta rodada: o pote agora menos o pote do começo da rodada e as apostas dos outros
            outros = sum(m["valor"] or 0 for m in marcadores if m["tipo"] != "desistiu" and not m.get("seu"))
            aposta_sua = max(0, pote - self._pote_rua - outros)
        pagar, maior, aumentou = D.quanto_pagar(marcadores, pote, pode_passar, preflop, aposta_sua)
        mem = self._mem
        self._pagar_da_memoria = False
        if pagar is None and mem and not pode_passar and mem.get("pagar"):
            # o número em cima do marcador não foi lido: usa o que a memória diz que falta pagar
            pagar, maior = mem["pagar"], mem["maior_aposta"]
            aumentou = aumentou or (preflop and self._bb and maior > self._bb)
            self._pagar_da_memoria = True
        n = self.adversarios_na_mao()
        posicao = self._posicao_mao
        if posicao and self._mesa_fixa:
            posicao = dict(posicao, jogadores=self._mesa_fixa)
        chave = (tuple(mao), tuple(mesa), pagar, pote, n, pode_passar, aumentou, self._bb,
                 posicao and posicao["categoria"], fichas, (getattr(self, "_pf", None) or {}).get("aumentou"))
        if chave == self._decisao_chave:
            return
        self._decisao_chave = chave
        pf = getattr(self, "_pf", None)
        if not pf or pf["mao"] != tuple(mao):
            pf = self._pf = {"mao": tuple(mao), "aumentou": False, "ultima": None}
        s = D.decidir(mao, mesa, calc["vencer"], pote, fichas, pode_passar, pagar, n, maior, big_blind=self._bb,
                      aumentou=aumentou, posicao=posicao, aumentou_antes=pf["aumentou"])
        if not s:
            with self.trava:
                atual = self.estado.get("sugestao")
            if atual and atual.get("r") and atual.get("turno") == self._turno and atual["chave"] == (tuple(mao), tuple(mesa)):
                return  # já tem sugestão nesta vez: uma leitura falha não apaga
            # é a sua vez, mas falta um dado para decidir: avisa na janelinha o que faltou
            if pagar is None:
                motivo = ("Não consegui ler quanto falta pagar (o número em cima do marcador do adversário). "
                          "Se a janelinha estiver em cima da mesa, mova-a para o lado: ela pode cobrir o marcador.")
            elif not mesa and not self._bb:
                motivo = "Ainda não sei o big blind desta mesa (aparece quando os blinds forem postos)."
            else:
                motivo = "Faltou um dado da tela para calcular a sugestão."
            with self.trava:
                self.estado["sugestao"] = {"chave": (tuple(mao), tuple(mesa)), "pensando": False, "r": None,
                                           "local": True, "motivo": motivo}
            return
        if self._pagar_da_memoria:
            texto, sep, porque = s.get("explicacao", "").partition("\nPor quê:")
            s["explicacao"] = texto + " (Quanto pagar veio da memória do jogo: o número do marcador não foi lido.)" + sep + porque
        if preflop:
            pf["ultima"] = s.get("acao")
        with self.trava:
            self.estado["sugestao"] = {"chave": (tuple(mao), tuple(mesa)), "pensando": False, "r": s, "local": True,
                                       "turno": self._turno}
            if self._turno not in self._turnos_contados:
                self._turnos_contados.add(self._turno)
                self.estado["locais"] += 1
        if COMPARAR:
            entradas = {"mao": mao, "mesa": mesa, "pote": pote, "fichas": fichas, "pode_passar": pode_passar,
                        "pagar": pagar, "maior_aposta": maior, "aumentou": aumentou, "adversarios": n,
                        "marcadores": [{k: m[k] for k in ("x", "y", "tipo", "valor", "seu")} for m in marcadores]}
            if self._turno not in self._comparados:
                self._comparados[self._turno] = s
                if self.claude and self.claude.disponivel:
                    contexto = contexto_para_o_claude(mao, mesa, calc, pote, fichas, pode_passar)
                    with self.trava:
                        self.estado["claude_sug"] = {"chave": (tuple(mao), tuple(mesa)), "pensando": True}
                    threading.Thread(target=self._comparar, args=(img, contexto, entradas, s, self._turno),
                                     daemon=True).start()
            elif self._comparados[self._turno] != s:
                # a sugestão interna mudou na mesma vez (chegou leitura nova): registra também
                self._comparados[self._turno] = s
                self._registrar_comparacao({"tipo": "interno_mudou", "turno": self._turno, "entradas": entradas,
                                            "interno": s})

    # ----- modo comparação (interno x Claude) -----
    def _registrar_comparacao(self, linha):
        linha["hora"] = time.strftime("%H:%M:%S")
        with open(os.path.join(self._pasta_comp, "decisoes.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")

    def _comparar(self, img, contexto, entradas, interno, turno):
        from PIL import Image
        tela = Image.fromarray(img)
        nome = f"{time.strftime('%H%M%S')}_t{turno}.jpg"
        try:
            tela.save(os.path.join(self._pasta_comp, nome), quality=88)
            r = self.claude.sugerir(tela, contexto)
            custo = self.claude.ultimo[3] if self.claude.ultimo else None
            self._registrar_comparacao({"tipo": "comparacao", "turno": turno, "imagem": nome, "entradas": entradas,
                                        "interno": interno, "claude": r, "custo_claude": custo})
            with self.trava:
                self.estado["claude_sug"] = {"chave": (tuple(entradas["mao"]), tuple(entradas["mesa"])),
                                             "pensando": False, "r": r}
        except Exception as e:
            _registrar(f"comparação: {e!r}")
        finally:
            self._atualizar_status_claude()

    def ler_estado(self):
        with self.trava:
            return dict(self.estado)


# ---------------- janelinha ----------------
FUNDO = "#14161c"
TEXTO = "#e8e8e8"
APAGADO = "#8a8f98"
VERMELHO = "#ff5a5a"
# contorno da janelinha conforme a sugestão: pagar/passar, desistir, aumentar/apostar
CONTORNO = {"CALL": "#2a4a9e", "CHECK": "#2a4a9e", "FOLD": "#b8433d",
            "RAISE": "#3c9a55", "BET": "#3c9a55", "ALL IN": "#3c9a55"}
CONTORNO_NEUTRO = "#22252e"
ESPESSURA_CONTORNO = 3


class Janela:
    def __init__(self, trabalhador):
        self.t = trabalhador
        self.raiz = tk.Tk()
        self.raiz.title("Prominence Poker - assistente")
        self.raiz.overrideredirect(True)
        self.raiz.attributes("-topmost", True)
        self.raiz.attributes("-alpha", 0.80)
        self.raiz.configure(bg=CONTORNO_NEUTRO)  # o fundo da raiz é o contorno colorido
        x, y = self._posicao_inicial()
        self.raiz.geometry(f"+{x}+{y}")
        dentro = tk.Frame(self.raiz, bg=FUNDO)
        dentro.pack(fill="both", expand=True, padx=ESPESSURA_CONTORNO, pady=ESPESSURA_CONTORNO)
        self._contorno = CONTORNO_NEUTRO

        topo = tk.Frame(dentro, bg="#22252e")
        topo.pack(fill="x")
        tk.Label(topo, text="  Prominence Poker", bg="#22252e", fg=APAGADO, font=("Segoe UI", 9)).pack(side="left")
        fechar = tk.Label(topo, text=" ✕ ", bg="#22252e", fg=APAGADO, font=("Segoe UI", 10), cursor="hand2")
        fechar.pack(side="right")
        fechar.bind("<Button-1>", lambda e: self.raiz.destroy())
        for w in (topo,) + tuple(topo.winfo_children()[:1]):
            w.bind("<ButtonPress-1>", self._comecar_arrasto)
            w.bind("<B1-Motion>", self._arrastar)
            w.bind("<ButtonRelease-1>", self._salvar_posicao)

        corpo = tk.Frame(dentro, bg=FUNDO, padx=12, pady=8)
        corpo.pack(fill="both")

        def titulo(texto, pady=(0, 2)):
            tk.Label(corpo, text=texto, bg=FUNDO, fg=APAGADO, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=pady)

        # --- 1) cartas: as suas (grandes) e as da mesa ---
        titulo("SUAS CARTAS")
        linha = tk.Frame(corpo, bg=FUNDO)
        linha.pack(anchor="w")
        self.cartas_mao = [self._carta(linha, 22) for _ in range(2)]
        titulo("MESA", pady=(8, 2))
        linha = tk.Frame(corpo, bg=FUNDO)
        linha.pack(anchor="w")
        self.cartas_mesa = [self._carta(linha, 15) for _ in range(5)]
        # --- 2) combinação atual (em inglês) ---
        self.lbl_jogo = tk.Label(corpo, text="", bg=FUNDO, fg="#ffd166", font=("Segoe UI", 15, "bold"),
                                 wraplength=280, justify="left")
        self.lbl_jogo.pack(anchor="w", pady=(10, 4))
        # --- 3) o que fazer: faixa colorida com a jogada e o valor ---
        self.lbl_sug = tk.Label(corpo, text="", bg=FUNDO, fg="white", font=("Segoe UI", 22, "bold"), pady=4)
        self.lbl_sug.pack(fill="x", pady=(2, 4))
        self.lbl_sug_titulo = tk.Label(corpo)  # (não aparece; mantido para compatibilidade)
        self.lbl_expl = tk.Label(corpo, text="", bg=FUNDO, fg=TEXTO, font=("Segoe UI", 9), wraplength=280,
                                 justify="left")
        self.lbl_expl.pack(anchor="w")
        self.lbl_porque = tk.Label(corpo, text="", bg=FUNDO, fg="#ffd166", font=("Segoe UI", 9), wraplength=280,
                                   justify="left")
        self.lbl_porque.pack(anchor="w", pady=(4, 0))
        self.lbl_comp = tk.Label(corpo, text="", bg=FUNDO, fg="#c9a7ff", font=("Segoe UI", 9), wraplength=280,
                                 justify="left")
        if COMPARAR:
            self.lbl_comp.pack(anchor="w", pady=(4, 0))
        self.lbl_aviso = tk.Label(corpo, text="", bg=FUNDO, fg=APAGADO, font=("Segoe UI", 9), wraplength=280,
                                  justify="left")
        self.lbl_aviso.pack(anchor="w")
        # --- 4) mesa: pote, fichas, contagem, VER CARTAS ---
        tk.Frame(corpo, bg="#2a2e38", height=1).pack(fill="x", pady=(8, 6))
        self.lbl_numeros = tk.Label(corpo, text="", bg=FUNDO, fg=TEXTO, font=("Segoe UI", 9), wraplength=280,
                                    justify="left")
        self.lbl_numeros.pack(anchor="w")
        self.lbl_mesa_cont = self._linha_contagem(corpo, self.t.corrigir_mesa)
        self.lbl_fold_cont = self._linha_contagem(corpo, self.t.corrigir_desistiram)
        self.lbl_fold_cont.master.pack_forget()  # linha "Desistiram" fora da janelinha (pedido seu)
        self.lbl_auto = tk.Label(corpo, text="↺ voltar à contagem automática", bg=FUNDO, fg="#5ab0ff",
                                 font=("Segoe UI", 8, "underline"), cursor="hand2")
        self.lbl_auto.bind("<Button-1>", lambda e: self.t.contagem_automatica())
        self._auto_visivel = False
        linha_bots = tk.Frame(corpo, bg=FUNDO)
        linha_bots.pack(anchor="w", fill="x", pady=(4, 0))
        self.btn_ver = tk.Label(linha_bots, text=" VER CARTAS ", bg="#2a2e38", fg=TEXTO, font=("Segoe UI", 9, "bold"),
                                cursor="hand2")
        self.btn_ver.pack(side="left")
        self.btn_ver.bind("<Button-1>", lambda e: self._alternar_ver_cartas())
        self.lbl_bots = tk.Label(corpo, text="", bg=FUNDO, fg="#ff9f68", font=("Segoe UI", 9), wraplength=280,
                                 justify="left")
        self.lbl_bots.pack(anchor="w")
        # --- 5) números de apoio, no rodapé ---
        tk.Frame(corpo, bg="#2a2e38", height=1).pack(fill="x", pady=(8, 6))
        titulo("CHANCE DE VENCER")
        self.lbl_vencer = tk.Label(corpo, text="", bg=FUNDO, fg=TEXTO, font=("Consolas", 9), justify="left")
        self.lbl_vencer.pack(anchor="w")
        self.lbl_formar_titulo = tk.Label(corpo, text="", bg=FUNDO, fg=APAGADO, font=("Segoe UI", 8, "bold"))
        self.lbl_formar_titulo.pack(anchor="w", pady=(6, 2))
        self.lbl_formar = tk.Label(corpo, text="", bg=FUNDO, fg=TEXTO, font=("Consolas", 9), justify="left")
        self.lbl_formar.pack(anchor="w")
        self.lbl_claude = tk.Label(corpo, text="", bg=FUNDO, fg=APAGADO, font=("Segoe UI", 7), wraplength=280,
                                   justify="left")
        self.lbl_claude.pack(anchor="w", pady=(6, 0))
        self._ultimo = None
        self._ultimo_claude = None
        self.raiz.after(100, self._atualizar)

    def _alternar_ver_cartas(self):
        self.t.ver_cartas = not self.t.ver_cartas
        self.t._decisao_chave = None
        self.btn_ver.configure(bg="#b8433d" if self.t.ver_cartas else "#2a2e38")

    def _mostrar_bots(self, s):
        if not self.t.ver_cartas:
            texto = ""
        elif not s.get("mem"):
            texto = "VER CARTAS precisa da leitura da memória (ainda não disponível nesta mesa)."
        elif not s.get("bots"):
            texto = "Nenhum bot com cartas nesta mão (cartas de pessoas não são mostradas)."
        else:
            partes = [f"{nome or 'bot'}: {E.bonita(a)} {E.bonita(b)}" for nome, (a, b) in s["bots"]]
            texto = "Cartas dos bots: " + " · ".join(partes)
            if s.get("chance_real") is not None:
                texto += f"\nSua chance real contra eles: {100 * s['chance_real']:.0f}%"
        if self.lbl_bots.cget("text") != texto:
            self.lbl_bots.configure(text=texto)

    def _linha_contagem(self, pai, corrigir):
        linha = tk.Frame(pai, bg=FUNDO)
        linha.pack(anchor="w", fill="x", pady=(2, 0))
        rotulo = tk.Label(linha, text="", bg=FUNDO, fg=TEXTO, font=("Segoe UI", 9))
        rotulo.pack(side="left")
        for texto, delta in ((" + ", 1), (" − ", -1)):
            b = tk.Label(linha, text=texto, bg="#2a2e38", fg=TEXTO, font=("Segoe UI", 9, "bold"), cursor="hand2")
            b.pack(side="right", padx=(3, 0))
            b.bind("<Button-1>", lambda e, d=delta: corrigir(d))
        return rotulo

    def _mostrar_contagem(self, s):
        c = s.get("contagem")
        if not s["jogo_aberto"] or not c:
            textos = ("Na mesa: —", "Desistiram: —")
        else:
            adv = c["na_mesa"] - 1
            if c["conhecido"]:
                mesa = (f"Na mesa: {c['na_mesa']} (você + {adv})" + (" · corrigido" if c["mesa_corrigida"]
                        else " · da memória" if c.get("da_memoria") else ""))
            else:
                mesa = "Na mesa: ainda não vi os adversários (conto 2)"
            fold = (f"Desistiram: {c['desistiram']} · na mão: você + {c['na_mao']}"
                    + (" · corrigido" if c["fold_corrigido"] else ""))
            textos = (mesa, fold)
        for rotulo, texto in zip((self.lbl_mesa_cont,), textos):
            if rotulo.cget("text") != texto:
                rotulo.configure(text=texto)
        corrigido = bool(c and (c["mesa_corrigida"] or c["fold_corrigido"]))
        if corrigido != self._auto_visivel:
            self._auto_visivel = corrigido
            if corrigido:
                self.lbl_auto.pack(anchor="w", after=self.lbl_mesa_cont.master)
            else:
                self.lbl_auto.pack_forget()

    # posição: lado direito da tela (longe das cartas, que ficam embaixo à esquerda)
    def _posicao_inicial(self):
        try:
            with open(ARQ_POSICAO, encoding="utf-8") as f:
                p = json.load(f)
                return int(p["x"]), int(p["y"])
        except Exception:
            return self.raiz.winfo_screenwidth() - 340, 140

    def _comecar_arrasto(self, e):
        self._dx, self._dy = e.x_root - self.raiz.winfo_x(), e.y_root - self.raiz.winfo_y()

    def _arrastar(self, e):
        self.raiz.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def _salvar_posicao(self, e=None):
        try:
            with open(ARQ_POSICAO, "w", encoding="utf-8") as f:
                json.dump({"x": self.raiz.winfo_x(), "y": self.raiz.winfo_y()}, f)
        except Exception:
            pass

    @staticmethod
    def _carta(pai, tamanho):
        c = tk.Label(pai, text="", bg="#2a2e38", fg="#2a2e38", font=("Segoe UI", tamanho, "bold"),
                     width=3 if tamanho >= 20 else 2, padx=2, pady=0)
        c.pack(side="left", padx=(0, 5))
        return c

    @staticmethod
    def _desenhar_cartas(rotulos, cartas, desconhecida=False):
        for k, r in enumerate(rotulos):
            if k < len(cartas):
                c = cartas[k]
                valor = "10" if c[0] == "T" else c[0]
                r.configure(text=valor + E.SIMBOLO[c[1]], bg="#f4f4f2", fg="#d1342f" if c[1] in "hd" else "#16181d")
            elif desconhecida:
                r.configure(text="?", bg="#2a2e38", fg=APAGADO)
            else:
                r.configure(text="", bg="#23262e", fg="#23262e")

    @staticmethod
    def _escrever_cartas(widget, cartas, vazias, texto_vazio):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        if not cartas and texto_vazio:
            widget.insert("end", texto_vazio, "a")
        for c in cartas:
            widget.insert("end", E.bonita(c) + " ", "v" if c[1] in "hd" else "p")
        for _ in range(vazias - len(cartas) if cartas or not texto_vazio else 0):
            widget.insert("end", "▢ ", "a")
        widget.configure(state="disabled")

    def _atualizar(self):
        s = self.t.ler_estado()
        chave = (s["jogo_aberto"], tuple(s["mao"]), tuple(s["mesa"]), id(s["calc"]), s["fonte_claude"])
        if chave != self._ultimo:
            self._ultimo = chave
            self._mostrar(s)
        chave_c = (id(s["sugestao"]), bool(s.get("mem")), s["aprendidas"], tuple(s["mao"]), tuple(s["mesa"]), s["locais"],
                   id(s.get("claude_sug")))
        if chave_c != self._ultimo_claude:
            self._ultimo_claude = chave_c
            self._mostrar_claude(s)
        partes = []
        if s["pote"] is not None:
            partes.append(f"Pote {fichas_txt(s['pote'])}")
        if s["fichas"] is not None:
            partes.append(f"Suas fichas {fichas_txt(s['fichas'])}")
        if s.get("bb"):
            partes.append(f"BB {fichas_txt(s['bb'])}")
        mem = s.get("mem")
        if mem and mem.get("fichas_adversarios"):
            partes.append("adversário" + ("s" if len(mem["fichas_adversarios"]) > 1 else "") + " "
                          + ", ".join(fichas_txt(f) for f in mem["fichas_adversarios"]))
        p = s.get("posicao")
        if p:
            partes.append("você é o big blind" if p.get("voce_e_bb") else "você é o small blind" if p.get("voce_e_sb")
                          else "você é o dealer")
        texto = " · ".join(partes) if s["jogo_aberto"] else ""
        if self.lbl_numeros.cget("text") != texto:
            self.lbl_numeros.configure(text=texto)
        self._mostrar_contagem(s)
        self._mostrar_bots(s)
        self.raiz.after(150, self._atualizar)

    def _pedir_chave(self):
        """Janelinha para colar a chave da API do Claude. A chave fica só neste PC, no arquivo
        prominence/chave_claude.txt, e só este assistente usa."""
        from claude_ajuda import ARQ_CHAVE
        jan = tk.Toplevel(self.raiz)
        jan.title("Chave do Claude")
        jan.attributes("-topmost", True)
        jan.configure(bg=FUNDO, padx=14, pady=12)
        jan.resizable(False, False)
        tk.Label(jan, text="Cole aqui a chave da API do Claude (começa com sk-ant-):", bg=FUNDO, fg=TEXTO,
                 font=("Segoe UI", 10)).pack(anchor="w")
        tk.Label(jan, text="Crie a chave em platform.claude.com/keys/api-keys. Ela fica salva só neste PC.",
                 bg=FUNDO, fg=APAGADO, font=("Segoe UI", 8)).pack(anchor="w", pady=(0, 6))
        campo = tk.Entry(jan, width=46, show="•", font=("Segoe UI", 10))
        campo.pack(fill="x")
        aviso = tk.Label(jan, text="", bg=FUNDO, fg=VERMELHO, font=("Segoe UI", 9))
        aviso.pack(anchor="w", pady=(4, 0))

        def salvar(e=None):
            chave = campo.get().strip()
            if not chave.startswith("sk-ant-"):
                aviso.configure(text="Isso não parece uma chave do Claude (deve começar com sk-ant-).")
                return
            with open(ARQ_CHAVE, "w", encoding="utf-8") as f:
                f.write(chave)
            jan.destroy()
            self.t.religar_claude()

        botoes = tk.Frame(jan, bg=FUNDO)
        botoes.pack(anchor="e", pady=(8, 0))
        tk.Button(botoes, text="Cancelar", command=jan.destroy).pack(side="right", padx=(6, 0))
        tk.Button(botoes, text="Salvar", command=salvar).pack(side="right")
        campo.bind("<Return>", salvar)
        jan.update_idletasks()
        jan.geometry(f"+{max(0, self.raiz.winfo_x() - jan.winfo_width() - 10)}+{self.raiz.winfo_y()}")
        jan.lift()
        jan.focus_force()
        campo.focus_set()

    @staticmethod
    def _fichas(x):
        return f"{x:,}".replace(",", ".")

    def _mostrar_claude(self, s):
        sug = s["sugestao"]
        atual = (tuple(s["mao"]), tuple(s["mesa"]))
        if not sug or sug["chave"] != atual:
            self.lbl_sug.configure(text="aguardando a sua vez" if s["mao"] else "", bg=FUNDO, fg=APAGADO,
                                   font=("Segoe UI", 11))
            self.lbl_expl.configure(text="")
            self._pintar_contorno(CONTORNO_NEUTRO)
            self.lbl_porque.configure(text="")
        elif sug["pensando"]:
            self.lbl_sug.configure(text="pensando…", bg=FUNDO, fg=APAGADO, font=("Segoe UI", 11))
            self.lbl_expl.configure(text="")
            self._pintar_contorno(CONTORNO_NEUTRO)
            self.lbl_porque.configure(text="")
        elif not sug.get("r"):
            self.lbl_sug.configure(text="—", bg=FUNDO, fg=APAGADO, font=("Segoe UI", 11))
            self.lbl_expl.configure(text=sug.get("motivo") or "Sem sugestão desta vez.")
            self._pintar_contorno(CONTORNO_NEUTRO)
            self.lbl_porque.configure(text="")
        else:
            r = sug["r"]
            self._pintar_contorno(CONTORNO.get(r["acao"], CONTORNO_NEUTRO))
            texto = r["acao"]
            if r["acao"] in ("BET", "RAISE", "ALL IN") and r.get("valor"):
                texto += f"  {self._fichas(r['valor'])}"
            elif r["acao"] == "CALL" and r.get("para_pagar"):
                texto += f"  {self._fichas(r['para_pagar'])}"
            fundo = {"FOLD": "#b8433d", "CHECK": "#2a5db0", "CALL": "#2a5db0", "BET": "#2f8f47",
                     "RAISE": "#2f8f47", "ALL IN": "#c26a1f"}.get(r["acao"], "#2a2e38")
            self.lbl_sug.configure(text=texto, bg=fundo, fg="white", font=("Segoe UI", 22, "bold"))
            texto_expl, _, porque = r.get("explicacao", "").partition("\nPor quê:")
            self.lbl_expl.configure(text=texto_expl)
            self.lbl_porque.configure(text=("Por quê:" + porque) if porque else "")
        if COMPARAR:
            cs = s.get("claude_sug")
            if not cs or cs["chave"] != atual:
                self.lbl_comp.configure(text="Modo comparação: a sugestão do Claude aparece aqui na sua vez.")
            elif cs["pensando"]:
                self.lbl_comp.configure(text="Claude: pensando…")
            elif not cs.get("r"):
                self.lbl_comp.configure(text="Claude: não respondeu desta vez.")
            else:
                r = cs["r"]
                txt = r["acao"] + (f" {self._fichas(r['valor'])}" if r["acao"] in ("BET", "RAISE") and r.get("valor") else "")
                self.lbl_comp.configure(text=f"Claude: {txt} — {r.get('explicacao', '')}")
        status = "Lendo a memória do jogo" if s.get("mem") else "Lendo a tela"
        if COMPARAR:
            status += " · modo comparação"
        if s["aprendidas"]:
            status += f" · aprendi {s['aprendidas']} desenho{'s' if s['aprendidas'] > 1 else ''} de carta"
        self.lbl_claude.configure(text=status)

    def _pintar_contorno(self, cor):
        if cor != self._contorno:
            self._contorno = cor
            self.raiz.configure(bg=cor)

    def _mostrar(self, s):
        if not s["jogo_aberto"]:
            self._desenhar_cartas(self.cartas_mao, [], True)
            self._desenhar_cartas(self.cartas_mesa, [])
            self.lbl_jogo.configure(text="")
            self.lbl_vencer.configure(text="")
            self.lbl_formar.configure(text="")
            self.lbl_formar_titulo.configure(text="")
            self.lbl_aviso.configure(text="Abra o Prominence Poker.")
            self._pintar_contorno(CONTORNO_NEUTRO)
            return
        self._desenhar_cartas(self.cartas_mao, s["mao"], True)
        self._desenhar_cartas(self.cartas_mesa, s["mesa"])
        calc = s["calc"]
        if not s["mao"] or not calc:
            self.lbl_jogo.configure(text="")
            self.lbl_vencer.configure(text="")
            self.lbl_formar.configure(text="")
            self.lbl_formar_titulo.configure(text="")
            self.lbl_aviso.configure(text="Esperando as suas cartas…" if not s["mao"] else "Calculando…")
            return
        self.lbl_jogo.configure(text=calc["jogo"])
        itens = [f"{n} adv {100 * p:3.0f}%" for n, p in calc["vencer"].items()]
        self.lbl_vencer.configure(text="   ".join(itens[:3]) + "\n" + "   ".join(itens[3:]))
        if calc["formar"]:
            itens = [f"{NOMES_EN[i]} {100 * p:.0f}%" for i, p in enumerate(calc["formar"]) if p >= 0.005]
            linhas = ["   ".join(itens[k:k + 3]) for k in range(0, len(itens), 3)]
            self.lbl_formar_titulo.configure(text="CHANCE DE FORMAR ATÉ O RIVER")
            self.lbl_formar.configure(text="\n".join(linhas))
        else:
            self.lbl_formar_titulo.configure(text="")
            self.lbl_formar.configure(text="")
        self.lbl_aviso.configure(text="")


def main():
    t = Trabalhador()
    t.start()
    Janela(t).raiz.mainloop()


if __name__ == "__main__":
    main()
