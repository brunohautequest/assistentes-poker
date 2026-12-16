"""Modo "jogar sozinho": aperta os botões do Poker Night seguindo a jogada sugerida.

Usa o toque virtual (toque.py): o Windows simula um toque de tela sensível ao toque no botão,
sem levar o cursor do mouse até lá (o cursor só some por ~0,1 s e volta pro lugar). O Poker Night
precisa estar visível na frente: se tiver outra janela em cima do botão, ele não toca e avisa.
"""
import ctypes
import re
import time
from ctypes import wintypes

from PIL import Image

import cartas as C
from discord_tela import NOMES_DISCORD, _nome_processo, achar_janela_discord, capturar
from leitor_texto import ler_linhas, ler_numero_claro, ler_valor
from mesa import ler_botoes
from toque import tocar

user32 = ctypes.windll.user32
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND

# Posições dentro da área do jogo (tamanho de referência 1918x1079)
BOTAO = {1: (709, 1024), 2: (959, 1024), 3: (1209, 1024)}

# Painel de aumento: os botões são achados pela leitura de texto, porque o painel muda de formato:
#  - modo BANK (frações das suas fichas): MIN, 1/4, 1/2, 3/4, ALL IN
#  - modo POT (múltiplos do pote):        0.5X, 1.0X, 1.5X, 2.0X, ALL IN
#  - com poucas fichas: só ALL IN
# O "-", o "+", a caixa do valor e o X de fechar ficam sempre na mesma distância do CONFIRM.
FAIXA_PAINEL = (300, 860, 1750, 1079)
DO_CONFIRM = {"-": (-293, 0), "+": (-130, 0), "FECHAR": (108, -57)}
CAIXA_DO_CONFIRM = (-268, -25, -153, 22)  # caixa do valor, em relação ao CONFIRM
ATALHOS = ("MIN", "1/4", "1/2", "3/4", "0.5X", "1.0X", "1.5X", "2.0X")
# do maior para o menor (para achar o maior valor que não passe do desejado)
ORDEM_ATALHOS = ("2.0X", "1.5X", "3/4", "1.0X", "1/2", "0.5X", "1/4", "MIN")


def _atalho(texto):
    """Reconhece o nome de um atalho mesmo com erro de leitura ('1-5X', '2.OX', 'O.5X')."""
    t = texto.upper().replace("O", "0").replace("-", ".").replace(",", ".").replace(" ", "")
    if t in ("0.5X", "1.0X", "1.5X", "2.0X", "MIN", "1/4", "1/2", "3/4"):
        return t
    if t == "M1N":
        return "MIN"
    return None

PAUSA_ANTES = 1.2   # segundos esperando antes de jogar (deixa a tela assentar)
TOLERANCIA = 0.10   # aposta até 10% longe do valor sugerido já serve (não precisa ajustar)
MAX_TOQUES_AJUSTE = 15  # toques no "+"/"-" (cada um muda $10): mais que isso estoura o tempo


def ler_caixa_valor(caixa):
    """Valor da caixa do painel ('$506'). Lê de 3 jeitos e fica com o que a maioria disser
    (nos quadros gravados, a leitura simples errava ou falhava em ~1 de cada 10)."""
    leituras = [ler_numero_claro(caixa, 150, 2), ler_numero_claro(caixa, 200, 3), ler_numero_claro(caixa, 150, 4)]
    validas = [x for x in leituras if x is not None]
    for x in validas:
        if validas.count(x) >= 2:
            return x
    return leituras[0] if leituras[0] is not None else (validas[0] if validas else None)


def _so_branco(img):
    """Só o texto branco (os atalhos do painel são letras brancas em fundo escuro)."""
    import numpy as np
    a = np.asarray(img.convert("RGB")).min(axis=2)
    return Image.fromarray(np.where(a > 170, 0, 255).astype("uint8")).convert("RGB")


def ler_painel(v):
    """Acha os botões do painel de aumento na parte de baixo da tela.
    Devolve {nome: (x, y)} com o que achou: CONFIRM, ALL IN, POT, BANK e os atalhos
    (MIN, 1/4, 1/2, 3/4 no modo BANK; 0.5X, 1.0X, 1.5X, 2.0X no modo POT)."""
    x0, y0, x1, y1 = FAIXA_PAINEL
    faixa = Image.fromarray(v).crop(FAIXA_PAINEL)
    achados = {}
    for img in (faixa, _so_branco(faixa)):
        img = img.resize((img.width * 2, img.height * 2))
        for linha in ler_linhas(img):
            palavras = [(p.upper().strip(), c) for p, c in linha]
            for i, (p, c) in enumerate(palavras):
                cx, cy = (c[0] + c[2]) / 4 + x0, (c[1] + c[3]) / 4 + y0
                atalho = _atalho(p)
                if atalho and atalho not in achados:
                    achados[atalho] = (cx, cy)
                elif p in ("CONFIRM", "POT", "BANK") and p not in achados:
                    achados[p] = (cx, cy)
                elif p == "ALL" and "ALL IN" not in achados:
                    if i + 1 < len(palavras) and palavras[i + 1][0] == "IN":
                        c2 = palavras[i + 1][1]
                        cx = (c[0] + c2[2]) / 4 + x0
                    achados["ALL IN"] = (cx, cy)
                elif p == "ALLIN" and "ALL IN" not in achados:
                    achados["ALL IN"] = (cx, cy)
    _completar_atalhos(achados)
    return achados


def _completar_atalhos(achados):
    """Os 5 botões de atalho ficam numa fila, igualmente espaçados. Se a leitura pulou algum
    (ex.: o 1.0X), calcula a posição dele a partir dos outros."""
    for fila in (("0.5X", "1.0X", "1.5X", "2.0X", "ALL IN"), ("MIN", "1/4", "1/2", "3/4", "ALL IN")):
        conhecidos = [(i, achados[n]) for i, n in enumerate(fila) if n in achados]
        if sum(1 for n in fila[:4] if n in achados) < 2:
            continue
        (i1, (xa, ya)), (i2, (xb, yb)) = conhecidos[0], conhecidos[-1]
        passo = (xb - xa) / (i2 - i1)
        # Só completa no formato de 5 botões (~152 px entre eles). Com poucas fichas o painel tem
        # menos atalhos, maiores e em outras posições: aí os que faltam simplesmente não existem.
        if not 125 <= passo <= 180:
            continue
        y = sum(p[1] for _, p in conhecidos) / len(conhecidos)
        for i, n in enumerate(fila):
            if n not in achados:
                x = xa + (i - i1) * passo
                if 350 <= x <= 1150:
                    achados[n] = (x, y)


class Jogador:
    def __init__(self, avisar, ligado):
        """avisar(texto): mostra uma mensagem na janelinha. ligado(): se o modo automático está ligado."""
        self.avisar = avisar
        self.ligado = ligado
        self._area = C.LocalizadorArea()
        self._candidata = None
        self._feita = None
        self._tentativas = {}

    # ---------------- tela ----------------
    def _tela(self):
        jan = achar_janela_discord()
        if not jan:
            return None, None, None
        v, pos = self._area.achar(capturar(jan))
        return jan, v, pos

    @staticmethod
    def _para_tela(jan, pos, vx, vy):
        _, (esq, topo, _, _) = jan
        x0, y0, x1, _ = pos
        esc = (x1 - x0) / C.REF_L
        return int(esq + x0 + vx * esc), int(topo + y0 + vy * esc)

    def _valor_no_painel(self, confirm):
        """Valor da aposta na caixa do painel (ou None)."""
        _, v, _ = self._tela()
        if v is None:
            return None
        cx, cy = confirm
        a, b, c, d = CAIXA_DO_CONFIRM
        caixa = Image.fromarray(v).crop((int(cx + a), int(cy + b), int(cx + c), int(cy + d)))
        return ler_caixa_valor(caixa)

    @staticmethod
    def _painel_aberto(v):
        """O painel de aumento está aberto se aparece um CONFIRM embaixo (no painel ou no botão),
        ou pelo menos 2 atalhos do painel (0.5X, 1/2...), caso o CONFIRM não seja lido."""
        p = ler_painel(v)
        if "CONFIRM" in p or sum(1 for k in ATALHOS if k in p) >= 2:
            return True
        return ler_botoes(v)[2] == "CONFIRM"

    # ---------------- toques ----------------
    def _tocar(self, sx, sy):
        """Toque virtual no ponto da tela, se o que estiver ali for o Discord."""
        alvo = user32.WindowFromPoint(wintypes.POINT(sx, sy))
        raiz = user32.GetAncestor(alvo, 2) if alvo else None  # GA_ROOT
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(raiz, ctypes.byref(pid))
        nome = _nome_processo(pid.value)
        if nome not in NOMES_DISCORD:
            if nome.startswith("python"):
                self.avisar("A janelinha do assistente está em cima do botão. Arraste-a para o lado.")
            else:
                self.avisar("Tem outra janela na frente do Discord. Deixe o Poker Night visível.")
            return False
        try:
            if tocar(sx, sy):
                return True
        except OSError:
            pass
        self.avisar("O Windows não aceitou o toque virtual.")
        return False

    def _clicar_simples(self, alvo_v):
        """Toca num ponto da área do jogo sem conferir o resultado."""
        jan, v, pos = self._tela()
        if v is None:
            return False
        return self._tocar(*self._para_tela(jan, pos, *alvo_v))

    def _clicar_conferindo(self, alvo_v, deu_certo, ainda_antes, espera=1.6):
        """Toca e confere se a tela mudou como esperado. Se nada mudou, tenta mais uma vez
        (só se a tela ainda estiver igual a antes do toque)."""
        for _ in range(2):
            jan, v, pos = self._tela()
            if v is None:
                return False
            if not ainda_antes(v):
                return deu_certo(v)
            if not self._tocar(*self._para_tela(jan, pos, *alvo_v)):
                return False
            inicio = time.time()
            while time.time() - inicio < espera:
                time.sleep(0.25)
                _, v2, _ = self._tela()
                if v2 is not None and deu_certo(v2):
                    return True
        return False

    # ---------------- jogadas ----------------
    def _apertar_botao(self, n, botoes):
        return self._clicar_conferindo(
            BOTAO[n],
            deu_certo=lambda v: ler_botoes(v) != botoes,
            ainda_antes=lambda v: ler_botoes(v) == botoes)

    def _esperar_painel(self, tentativas=10):
        """Espera o painel de aumento aparecer. Devolve as posições achadas (sempre com o CONFIRM
        do painel, que fica à direita) ou None."""
        for n in range(tentativas):
            if n == tentativas // 2:
                self._area = C.LocalizadorArea()  # procura a área do jogo de novo, do zero
            _, v, _ = self._tela()
            if v is not None:
                p = ler_painel(v)
                if "CONFIRM" in p and p["CONFIRM"][0] > 1350:  # o CONFIRM do painel, não o do botão
                    return p
            time.sleep(0.35)
        return None

    def _painel_fechou(self, espera=3.0):
        """Confere com firmeza que o painel fechou depois do CONFIRM: precisa de 2 leituras seguidas
        sem painel (uma leitura só pode falhar durante a animação do botão sendo apertado)."""
        seguidas = 0
        inicio = time.time()
        while time.time() - inicio < espera:
            time.sleep(0.3)
            _, v, _ = self._tela()
            if v is None:
                continue
            seguidas = seguidas + 1 if not self._painel_aberto(v) else 0
            if seguidas >= 2:
                return True
        return False

    def _fechar_painel(self, confirm=None):
        cx, cy = confirm or (1458, 1009)
        dx, dy = DO_CONFIRM["FECHAR"]
        self._clicar_simples((cx + dx, cy + dy))

    def _confirmar(self, confirm):
        """Aperta o CONFIRM e confere com firmeza se o painel fechou. Se não fechou, aperta de novo
        (uma vez); se ainda assim não fechar, fecha no X."""
        for _ in range(2):
            jan, v, pos = self._tela()
            if v is None:
                break
            if not self._painel_aberto(v):
                return self._painel_fechou()
            if not self._tocar(*self._para_tela(jan, pos, *confirm)):
                break
            if self._painel_fechou():
                return True
        self._fechar_painel(confirm)
        return False

    def _aumentar(self, alvo, botoes, fichas=None):
        """Abre o painel de aumento, escolhe o valor (ou ALL IN) e confirma.
        Devolve (deu_certo, valor confirmado ou None)."""
        if not self._clicar_conferindo(BOTAO[3], deu_certo=self._painel_aberto,
                                       ainda_antes=lambda v: ler_botoes(v) == botoes):
            return False, None
        return self._completar_painel(alvo, fichas)

    def _ajustar(self, confirm, apertar, valor, alvo, subir):
        """Aperta '+' (subir) ou '-' até o valor chegar perto do desejado (no máximo MAX_TOQUES_AJUSTE
        toques, para não estourar o tempo da jogada). Devolve o valor final."""
        parado = 0
        for _ in range(MAX_TOQUES_AJUSTE):
            if valor is None or not self.ligado():
                break
            if abs(valor - alvo) <= TOLERANCIA * alvo:
                break
            if (subir and valor >= alvo) or (not subir and valor <= alvo):
                break
            self._clicar_simples(apertar)
            time.sleep(0.25)
            novo = self._valor_no_painel(confirm)
            parado = parado + 1 if novo == valor else 0
            if parado >= 2:  # o valor parou de mudar (chegou no mínimo/máximo)
                break
            valor = novo
        return valor

    def _completar_painel(self, alvo, fichas=None):
        """Com o painel de aumento aberto: escolhe o valor (alvo=None é ALL IN) e confirma.
        Só aperta ALL IN quando a jogada é all-in de verdade. Antes de confirmar, confere o valor:
        se estiver muito acima do desejado e não der para baixar, fecha o painel (não confirma).
        Devolve (deu_certo, valor confirmado ou None)."""
        p = self._esperar_painel()
        if p is None:
            self.avisar("O painel de aumento não apareceu como esperado.")
            self._fechar_painel()
            return False, None
        confirm = p["CONFIRM"]

        def perto(nome):
            dx, dy = DO_CONFIRM[nome]
            return confirm[0] + dx, confirm[1] + dy

        quer_all_in = alvo is None or (fichas is not None and alvo >= fichas)
        valor = self._valor_no_painel(confirm)
        if quer_all_in:
            if "ALL IN" not in p:
                self.avisar("Não achei o botão ALL IN no painel.")
                self._fechar_painel(confirm)
                return False, None
            self._clicar_simples(p["ALL IN"])
            time.sleep(0.4)
            valor = self._valor_no_painel(confirm)
        else:
            def perto_do_alvo(x):
                return x is not None and abs(x - alvo) <= TOLERANCIA * alvo

            if not perto_do_alvo(valor):
                # atalhos, do maior para o menor, até achar um que não passe do valor desejado;
                # fica com o mais perto do desejado (o último que passou ou o primeiro abaixo)
                acima = None  # (atalho, valor) do último que passou do desejado
                for atalho in ORDEM_ATALHOS:
                    if atalho not in p:
                        continue
                    if not self.ligado():
                        self._fechar_painel(confirm)
                        return False, None
                    self._clicar_simples(p[atalho])
                    time.sleep(0.4)
                    novo = self._valor_no_painel(confirm)
                    if novo is None:
                        continue
                    valor = novo
                    if valor <= alvo:
                        if acima and acima[1] - alvo < alvo - valor:  # o de cima estava mais perto
                            self._clicar_simples(p[acima[0]])
                            time.sleep(0.4)
                            valor = self._valor_no_painel(confirm) or acima[1]
                        break
                    acima = (atalho, valor)
            # ajuste fino com "+"/"-" (de $10 em $10) só se ainda estiver longe e der em poucos toques
            if valor is not None and not perto_do_alvo(valor):
                if valor < alvo:
                    valor = self._ajustar(confirm, perto("+"), valor, alvo, subir=True)
                else:
                    valor = self._ajustar(confirm, perto("-"), valor, alvo, subir=False)
            if valor is None:
                valor = self._valor_no_painel(confirm)
            if valor is None:  # sem saber o valor, não confirma (pode ser bem mais que o desejado)
                self.avisar(f"Não consegui ler o valor no painel (queria ~${alvo}); não confirmei.")
                self._fechar_painel(confirm)
                return False, None
            # trava de segurança: nunca confirmar um valor muito acima do desejado
            muito_alto = valor is not None and valor > max(alvo * 2.5, alvo + 50)
            quase_tudo = (valor is not None and fichas and valor >= 0.9 * fichas and alvo < 0.6 * fichas)
            if muito_alto or quase_tudo:
                self.avisar(f"O valor no painel ficou em ${valor}, bem acima dos ~${alvo} desejados; não confirmei.")
                self._fechar_painel(confirm)
                return False, valor
        if not self.ligado():
            self._fechar_painel(confirm)
            return False, None
        return self._confirmar(confirm), valor

    def _painel_abriu(self):
        """Depois de apertar um botão: o painel de aumento abriu? (ex.: o botão era ALL IN)"""
        _, v, _ = self._tela()
        if v is None:
            return False
        p = ler_painel(v)
        return "CONFIRM" in p and p["CONFIRM"][0] > 1350

    def executar(self, acao, botoes, painel_aberto=False, fichas=None):
        """Faz a jogada sugerida. Devolve (deu_certo, texto). 'fichas' (as suas) evita all-in sem querer."""
        b1, b2, b3 = botoes
        agressiva = acao.startswith(("APOSTE", "BLEFE", "RAISE", "ALL IN"))
        m = re.search(r"\$(\d+)", acao)
        alvo = None if acao.startswith("ALL IN") or not m else int(m.group(1))

        def descricao(valor):
            if alvo is None:
                return "ALL IN"
            return f"aposta/aumento de ${valor}" if valor is not None else f"aposta/aumento ~${alvo}"

        if painel_aberto:
            # o painel de aumento já está aberto (sobrou de antes ou você abriu)
            if agressiva:
                ok, valor = self._completar_painel(alvo, fichas)
                return ok, descricao(valor)
            self._fechar_painel()
            return False, "o painel de aumento estava aberto; fechei"
        if acao == "FOLD":
            if not b2.startswith("FOLD"):
                return False, "não achei o botão FOLD"
            return self._apertar_botao(2, botoes), "FOLD"
        if acao == "CHECK":
            if not b1.startswith("CHECK"):
                return False, "não achei o botão CHECK"
            return self._apertar_botao(1, botoes), "CHECK"
        if acao.startswith("CALL"):
            if not (b1.startswith("CALL") or b1.startswith("ALL")):
                return False, "não achei o botão CALL"
            ok = self._apertar_botao(1, botoes)
            if ok and self._painel_abriu():  # pagar era ir all-in e o jogo pede confirmação
                ok, _ = self._completar_painel(None, fichas)
            return ok, b1
        if agressiva:
            if b3.startswith("ALL") and alvo is None:  # o botão de aumentar já é ALL IN
                ok, _ = self._aumentar(None, botoes, fichas)
                return ok, "ALL IN"
            if b3 not in ("RAISE", "BET"):
                if b1.startswith(("CALL", "ALL")):  # não dá para aumentar como sugerido: só pagar
                    ok = self._apertar_botao(1, botoes)
                    if ok and self._painel_abriu():
                        ok, _ = self._completar_painel(None, fichas)
                    return ok, b1
                return False, "não achei o botão de apostar"
            ok, valor = self._aumentar(alvo, botoes, fichas)
            texto = descricao(valor)
            if ok:
                return True, texto
            # a aposta não deu certo: em vez de deixar o tempo acabar (o jogo daria FOLD),
            # faz CHECK ou CALL
            ok, passivo = self._passivo()
            if ok:
                return True, f"{passivo} ({texto} não deu certo; fiz {passivo} para não perder a vez)"
            return False, texto
        return False, ""

    def _passivo(self):
        """Fecha o painel de aumento (se ficou aberto) e aperta CHECK ou CALL."""
        time.sleep(0.4)
        if self._painel_abriu():
            self._fechar_painel()
            time.sleep(0.6)
        _, v, _ = self._tela()
        if v is None:
            return False, ""
        atuais = ler_botoes(v)
        if atuais[0].startswith(("CHECK", "CALL")) and "OLD" in atuais[1]:
            return self._apertar_botao(1, atuais), atuais[0]
        return False, ""

    def considerar(self, r, info):
        """Chamado a cada leitura da mesa. Joga quando é a sua vez e a sugestão se repetiu
        em 2 leituras seguidas (para não agir em cima de uma leitura errada)."""
        acao = r.get("acao") or ""
        botoes = info.get("botoes") or ["", "", ""]
        if (not info.get("sua_vez") or r.get("chance") is None or r.get("pote") == 0
                or acao.startswith(("Aguardando", "Espere", "Prévia")) or len(r.get("mao", [])) != 2):
            self._candidata = None
            return
        chave = (tuple(r["mao"]), tuple(r["mesa"]), r.get("pagar"), r.get("pote"), acao, tuple(botoes))
        if chave == self._feita:
            return
        if chave != self._candidata:
            self._candidata = chave
            return
        if self._tentativas.get(chave, 0) >= 2:
            return
        self._tentativas[chave] = self._tentativas.get(chave, 0) + 1
        time.sleep(PAUSA_ANTES)
        if not self.ligado():
            return
        ok, texto = self.executar(acao, botoes, bool(info.get("painel_aberto")), r.get("fichas"))
        if ok:
            self._feita = chave
            self._tentativas.clear()
            self.avisar(f"Joguei: {texto}")
        else:
            self.avisar(f"Não consegui jogar ({texto or acao}). Jogue você desta vez.")
            self._guardar_falha(acao, botoes, texto)

    def _guardar_falha(self, acao, botoes, texto):
        """Salva a imagem da mesa e o que foi lido quando uma jogada falha (para eu analisar)."""
        try:
            import os
            pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diagnostico")
            os.makedirs(pasta, exist_ok=True)
            if len([f for f in os.listdir(pasta) if f.endswith(".png")]) >= 40:
                return
            _, v, _ = self._tela()
            if v is None:
                return
            nome = time.strftime("%Y%m%d-%H%M%S") + "-falha_jogada"
            Image.fromarray(v).save(os.path.join(pasta, nome + ".png"))
            with open(os.path.join(pasta, "leituras.txt"), "a", encoding="utf-8") as f:
                f.write(f"{nome}  jogada que falhou: acao={acao} botoes={botoes} motivo={texto} "
                        f"painel_agora={ler_painel(v)}\n")
        except Exception:
            pass
