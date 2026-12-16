"""Registro da mesa, em duas partes:

1) registro/jogadas.csv: cada jogada de cada jogador (bots e amigos), para comparar o estilo
   de cada um (ver relatorio.py). Vem dos avisos que o Poker Night mostra embaixo de cada jogador
   (CALL $10, RAISE $35, FOLD, CHECK, ALL IN, BIG BLIND...) e, no fim da mão, do jogo que cada um
   mostrou (ONE PAIR etc.).
2) registro/maos.csv: o seu placar, mão a mão: fichas no começo e no fim, sua posição, o que você
   fez, o que o assistente sugeriu e se você seguiu a sugestão."""
import csv
import os
import time

from posicao import ler_lugares

AQUI = os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(AQUI, "registro")
ARQUIVO = os.path.join(PASTA, "jogadas.csv")
ARQUIVO_MAOS = os.path.join(PASTA, "maos.csv")
COLUNAS = ["momento", "mao", "rua", "jogador", "bot", "acao", "valor", "fichas", "pote", "mesa"]
COLUNAS_MAOS = ["mao", "momento", "cartas", "posicao", "poucas_fichas", "big_blind", "fichas_inicio",
                "fichas_fim", "resultado", "suas_acoes", "sugestoes", "seguiu", "mesa"]
RUAS = {0: "preflop", 3: "flop", 4: "turn", 5: "river"}


def _parecidos(a, b):
    """Nomes iguais com no máximo 1 letra diferente (o leitor de texto às vezes erra uma letra)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    curto, longo = (a, b) if len(a) < len(b) else (b, a)
    return any(longo[:i] + longo[i + 1:] == curto for i in range(len(longo)))


def _tipo_sugestao(texto):
    """'CALL ($10)' -> 'CALL', 'APOSTE ~$20' -> 'BET', 'Prévia: ...' -> None."""
    t = (texto or "").upper()
    if not t or t.startswith(("PRÉVIA", "PREVIA", "AGUARDANDO", "ESPERE")):
        return None
    for chave, tipo in (("ALL IN", "ALL IN"), ("FOLD", "FOLD"), ("CHECK", "CHECK"), ("CALL", "CALL"),
                        ("RAISE", "RAISE"), ("APOSTE", "BET"), ("BLEFE", "BET")):
        if chave in t:
            return tipo
    return None


def _combina(sugerido, feito):
    if sugerido == feito:
        return True
    agressivo = {"BET", "RAISE", "ALL IN"}
    return sugerido in agressivo and feito in agressivo


class Registro:
    def __init__(self):
        os.makedirs(PASTA, exist_ok=True)
        for arquivo, colunas in ((ARQUIVO, COLUNAS), (ARQUIVO_MAOS, COLUNAS_MAOS)):
            if not os.path.exists(arquivo):
                with open(arquivo, "w", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow(colunas)
        self.mao_id = self._ultimo_id() + 1
        self._rua = None
        self._mao_minha = None
        self._pote_antes = 0
        self._queda_pote = 0       # leituras seguidas com o pote de volta só nos blinds
        self._ultimo = {}          # jogador -> (acao, valor) já anotada nesta rua
        self._nomes = {}           # nome lido -> quantas vezes apareceu
        self._nome_do_lugar = {}   # posição da plaquinha -> nome
        self._bots = set()
        self._meu_nome = None      # o seu nome na mesa (aprendido da sua plaquinha)
        self._desistiram = set()   # (jogador, mão) de quem já deu FOLD
        self._mao = None           # a sua mão em andamento (para o placar)
        self._fechar = None        # mão anterior esperando as fichas do começo da próxima
        self.sessao_maos = 0
        self.sessao_resultado = 0

    @staticmethod
    def _ultimo_id():
        """Maior número de mão já usado (nas jogadas e no placar das mãos), para não repetir
        número depois de reiniciar o assistente."""
        ids = [0]
        for arquivo in (ARQUIVO, ARQUIVO_MAOS):
            try:
                with open(arquivo, encoding="utf-8") as f:
                    ids += [int(l["mao"]) for l in csv.DictReader(f) if (l.get("mao") or "").isdigit()]
            except Exception:
                pass
        return max(ids)

    def _nome_certo(self, nome):
        """Junta variações de leitura do mesmo nome (ex.: TAGDIM e TACDIM, RENWILL e RENWU)."""
        for conhecido, n in sorted(self._nomes.items(), key=lambda x: -x[1]):
            if conhecido == nome or n < 3 or n <= self._nomes.get(nome, 0):
                continue
            mesmo_comeco = len(nome) >= 4 and conhecido[:4] == nome[:4]
            if _parecidos(conhecido, nome) or mesmo_comeco:
                return conhecido
        return nome

    def _jogadores(self, v, info):
        """Lugares da mesa com o nome já corrigido (e o último nome visto, se não deu para ler)."""
        lugares = info.get("lugares")
        if lugares is None:
            lugares = ler_lugares(v, info.get("linhas") or [])
        saida = []
        for a in lugares:
            if a.get("voce") and a.get("nome_lido"):
                self._meu_nome = a["nome_lido"]  # aprende o seu nome na mesa
        for a in lugares:
            a = dict(a)
            lugar = (round(a["x"] / 60), round(a["y"] / 60))
            if not a["voce"] and a["nome"] and self._meu_nome and _parecidos(a["nome"], self._meu_nome):
                a["voce"] = True  # é você, lido fora do lugar de sempre
            if a["voce"]:
                a["nome"] = "(você)"
            elif a["nome"]:
                self._nomes[a["nome"]] = self._nomes.get(a["nome"], 0) + 1
                a["nome"] = self._nome_certo(a["nome"])
                self._nome_do_lugar[lugar] = a["nome"]
            else:
                a["nome"] = self._nome_do_lugar.get(lugar)
            if a["bot"] and a["nome"]:
                self._bots.add(a["nome"])
            if a["nome"]:
                saida.append(a)
        return saida

    # ---------- placar da sua mão ----------
    def _fichas_no_comeco(self, voce, rua):
        """Suas fichas no começo da mão: as que estão na frente + o que você já pôs nesta rodada
        (blind ou aposta), enquanto ainda for antes do flop."""
        if not voce or voce.get("fichas") is None or rua != "preflop":
            return None
        posto = voce.get("valor") or 0
        if voce.get("acao") not in ("SB", "BB", "CALL", "RAISE", "BET", "ALL IN"):
            posto = 0
        return voce["fichas"] + posto

    def _gravar_mao(self, m, fim):
        resultado = fim - m["inicio"]
        seguiu = []
        for rua, sugerido in m["sugestoes"].items():
            feito = next((a for r, a, _ in m["acoes"] if r == rua and a not in ("SB", "BB")), None)
            if sugerido and feito:
                seguiu.append(_combina(sugerido, feito))
        seguiu_txt = "-" if not seguiu else "sim" if all(seguiu) else "não" if not any(seguiu) else "parcial"
        linha = [m["id"], m["momento"], m["cartas"], m["posicao"] or "", "sim" if m["poucas"] else "não",
                 m["bb"], m["inicio"], fim, resultado,
                 "; ".join(f"{r}:{a}{' ' + str(v) if v else ''}" for r, a, v in m["acoes"]),
                 "; ".join(f"{r}:{s}" for r, s in m["sugestoes"].items() if s), seguiu_txt, m["mesa"]]
        with open(ARQUIVO_MAOS, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(linha)
        self.sessao_maos += 1
        self.sessao_resultado += resultado

    def anotar_sugestao(self, mesa, sua_vez, sugestao):
        """Chamado a cada leitura (não só nas completas): guarda a sugestão que estava na tela
        quando era a sua vez, antes de você jogar naquela rua."""
        if self._mao is None or not sua_vez:
            return
        rua = RUAS.get(len(mesa), "preflop")
        tipo = _tipo_sugestao(sugestao)
        jogou = any(r == rua for r, a, _ in self._mao["acoes"])
        if tipo and not jogou and not self._mao.get("desistiu"):
            self._mao["sugestoes"][rua] = tipo

    def placar(self):
        if not self.sessao_maos:
            return ""
        sinal = "+" if self.sessao_resultado >= 0 else "−"
        return f"Placar da sessão: {sinal}${abs(self.sessao_resultado)} em {self.sessao_maos} mãos"

    def _e_mao_nova(self, mao_minha, mesa, pote, bb):
        """Mão nova: suas cartas mudaram, ou o pote voltou a ter só os blinds.
        Uma ficha voando por cima do pote faz ler '$5' por um instante (mãos 146/147 e 148/149
        viraram duas cada), então o pote baixo precisa aparecer em leituras seguidas: 2 sem cartas
        suas na mesa, 3 se suas cartas continuam as mesmas (aí quase sempre é leitura errada)."""
        if mao_minha and mao_minha != self._mao_minha and not mesa:
            self._queda_pote = 0
            return True
        mesmas_cartas = bool(mao_minha) and mao_minha == self._mao_minha
        if pote is not None and not mesa and pote <= 1.5 * bb < self._pote_antes:
            self._queda_pote += 1
            if self._queda_pote >= (3 if mesmas_cartas else 2):
                self._queda_pote = 0
                return True
        elif pote is not None:
            self._queda_pote = 0
        return False

    # ---------- anotação ----------
    def observar(self, v, info, mao_minha, mesa, pote, big_blind, sugestao=None, posicao=None,
                 poucas_fichas=False):
        """Chamado a cada leitura completa da mesa. Devolve as jogadas novas anotadas."""
        if not info.get("linhas") and info.get("lugares") is None:
            return []
        jogadores = self._jogadores(v, info)
        voce = next((a for a in jogadores if a["voce"]), None)
        bb = big_blind or 10
        rua = RUAS.get(len(mesa), "preflop")

        mao_nova = self._e_mao_nova(mao_minha, mesa, pote, bb)
        if mao_nova:
            self.mao_id += 1
            self._desistiram = set()
            if self._mao and self._mao["inicio"] is not None:
                self._fechar = self._mao  # fecha quando souber as fichas do começo desta mão nova
            self._mao = None
        if mao_nova or rua != self._rua:
            # mão ou rua nova: os avisos que já estavam na tela são da rodada anterior
            self._ultimo = {}
            for a in jogadores:
                if a["acao"]:
                    self._ultimo[a["nome"]] = (a["acao"], a["valor"])
                if a["jogo"]:
                    self._ultimo[a["nome"] + "#jogo"] = ("MOSTROU " + a["jogo"], None)
            self._rua = rua
        if mao_minha:
            self._mao_minha = mao_minha
        if pote is not None and (self._queda_pote == 0 or mao_nova):
            self._pote_antes = pote

        # placar: começa a acompanhar a sua mão
        if mao_minha and self._mao is None and not mesa:
            self._mao = {"id": self.mao_id, "momento": time.strftime("%Y-%m-%d %H:%M:%S"),
                         "cartas": " ".join(mao_minha), "posicao": None, "poucas": False, "bb": bb,
                         "inicio": None, "acoes": [], "sugestoes": {}, "mesa": ""}
        if self._mao is not None:
            m = self._mao
            if m["inicio"] is None:
                m["inicio"] = self._fichas_no_comeco(voce, rua)
                if m["inicio"] is not None and self._fechar:
                    self._gravar_mao(self._fechar, m["inicio"])
                    self._fechar = None
            if posicao and not m["posicao"]:
                m["posicao"] = posicao.get("categoria")
            m["poucas"] = m["poucas"] or bool(poucas_fichas)
            self.anotar_sugestao(mesa, info.get("sua_vez"), sugestao)
            if mesa:
                m["mesa"] = " ".join(mesa)

        novas = []
        for a in jogadores:
            jogo = ("MOSTROU " + a["jogo"]) if a["jogo"] and not a["voce"] else None  # o seu jogo você já sabe
            for acao, valor in ((a["acao"], a["valor"]), (jogo, None)):
                if not acao:
                    continue
                chave = a["nome"] + ("#jogo" if acao.startswith("MOSTROU") else "")
                antes = self._ultimo.get(chave)
                if antes == (acao, valor):
                    continue
                self._ultimo[chave] = (acao, valor)
                # mesma ação lida antes sem o valor (ex.: "RAISE" e depois "RAISE 30"): não é jogada nova
                if antes and antes[0] == acao and (antes[1] is None or valor is None):
                    continue
                # depois de desistir, nada mais conta para esse jogador nesta mão
                if acao != "FOLD" and not acao.startswith("MOSTROU") and \
                        (a["nome"], self.mao_id) in self._desistiram:
                    continue
                if acao == "FOLD":
                    if (a["nome"], self.mao_id) in self._desistiram:
                        continue
                    self._desistiram.add((a["nome"], self.mao_id))
                novas.append([time.strftime("%Y-%m-%d %H:%M:%S"), self.mao_id, rua, a["nome"],
                              int(a["nome"] in self._bots), acao, valor if valor is not None else "",
                              a["fichas"] if a["fichas"] is not None else "",
                              pote if pote is not None else "", " ".join(mesa)])
                if a["voce"] and self._mao is not None and acao in ("FOLD", "CHECK", "CALL", "BET",
                                                                     "RAISE", "ALL IN"):
                    self._mao["acoes"].append((rua, acao, valor))
                    if acao == "FOLD":
                        self._mao["desistiu"] = True
        if novas:
            with open(ARQUIVO, "a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows(novas)
        return novas
