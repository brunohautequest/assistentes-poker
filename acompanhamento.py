"""Junta as leituras de vários prints seguidos para não se confundir com animações
(cartas voando, mouse em cima das cartas etc.) e monta a sugestão."""
import time

import estrategia as E
import perfil as P

VALIDADE_ASSENTO = 8.0   # segundos que um jogador visto continua contando
VALIDADE_PAGAR = 1.5     # segundos que o valor a pagar lido continua valendo
VALIDADE_POTE = 10.0     # segundos que o pote lido continua valendo
SEM_MAO_LIMPA = 4.0      # segundos sem ver suas cartas para considerar que a mão acabou
SEM_MESA_LIMPA = 3.0     # segundos sem ver a mesa para limpá-la
TROCA_SO_NAIPE = 2.5     # segundos que uma leitura com só o naipe diferente precisa durar para valer
SIMULACOES = 4000        # simulações para a chance de vencer (erro de ~1%)


class Acompanhamento:
    def __init__(self):
        self.mao = []
        self._mao_cand = None
        self._t_cand = 0.0
        self._t_mao = 0.0
        self.mesa = []
        self._mesa_cand = None
        self._t_mesa = 0.0
        self.assentos = []          # [x, y, estado, instante]
        self.pote = None
        self._pote_cand = None
        self._t_pote = 0.0
        self.pagar = None
        self._t_pagar = 0.0
        self.sua_vez = False
        self.suas_fichas = None
        self.big_blind = None
        self.posicao = None          # sua posição na mão (ver posicao.py)
        self._lugares = []           # [lugar, instante]: lugares vistos nas últimas leituras
        self._dealer = None          # (x, y, instante) do botão D
        self.perfil = P.PerfilMesa()  # como os bots reagem (dos dados gravados) e os ajustes
        self._cache_chance = {}
        self._acao_na_vez = None      # última sugestão mostrada enquanto era a sua vez
        self.aumentou_antes = False   # nesta mão você já aumentou antes do flop (a sugestão era aumentar)

    # ---------- cartas ----------
    def _nova_mao(self, lida):
        self.mao = lida
        self.mesa = []
        self._mao_cand = None
        self._mesa_cand = None

    def _atualiza_mao(self, lida, normal, agora):
        if self.mesa and set(lida) & set(self.mesa):
            return  # carta que já está na mesa não pode estar na sua mão: leitura errada
        if len(lida) == 2 and lida[0] != lida[1]:
            self._t_mao = agora
            if lida == self.mao:
                self._mao_cand = None
                return
            if normal and self.mao and sorted(c[0] for c in lida) == sorted(c[0] for c in self.mao):
                # mesmos valores, só o naipe mudou (ex.: 7♣ lido como 7♦ por ~1 s quando a ficha do
                # blind passa por cima da carta): quase sempre é erro de leitura, não mão nova.
                # Só troca se a leitura nova se mantiver por TROCA_SO_NAIPE segundos.
                if lida != self._mao_cand:
                    self._mao_cand, self._t_cand = lida, agora
                elif agora - self._t_cand >= TROCA_SO_NAIPE:
                    self._nova_mao(lida)
                return
            if normal and not (self.mao and self.mesa):
                self._nova_mao(lida)  # cartas na posição normal: leitura confiável, aceita na hora
                return
            if normal and lida == self._mao_cand:
                self._nova_mao(lida)  # no meio de uma mão, só troca se a leitura nova se repetir
                return
            if normal:
                self._mao_cand = lida
                return
            if self.mao:
                return  # com o mouse em cima das cartas: não troca uma mão já lida
            if lida == self._mao_cand:
                self._nova_mao(lida)
            else:
                self._mao_cand = lida
        elif not lida and self.mao and agora - self._t_mao > SEM_MAO_LIMPA:
            self.mao = []

    def _atualiza_mesa(self, lida, agora):
        valida = (len(lida) in (3, 4, 5) and len(set(lida)) == len(lida)
                  and not set(lida) & set(self.mao))
        if valida:
            self._t_mesa = agora
            if lida == self.mesa:
                self._mesa_cand = None
                return
            if not self.mesa or lida[:len(self.mesa)] == self.mesa:
                self.mesa = lida  # flop novo, ou turn / river chegando: aceita na hora
                self._mesa_cand = None
                return
            if lida == self._mesa_cand:  # mesa diferente da que eu tinha: só troca se repetir
                self.mesa = lida
                self._mesa_cand = None
            else:
                self._mesa_cand = lida
        elif not lida and self.mesa and agora - self._t_mesa > SEM_MESA_LIMPA:
            self.mesa = []

    def _atualiza_pote(self, lido, agora):
        if lido is None:
            if agora - self._t_pote > VALIDADE_POTE:
                self.pote = None
            return
        # dentro da mesma mão o pote só cresce; um valor menor (fora o 0 do fim da mão)
        # costuma ser leitura errada, então só aceito se repetir
        if self.pote and 0 < lido < self.pote and lido != self._pote_cand:
            self._pote_cand = lido
            return
        self.pote, self._t_pote, self._pote_cand = lido, agora, None

    def _atualiza_assentos(self, lidos, agora):
        for x, y, estado in lidos:
            for a in self.assentos:
                if (a[0] - x) ** 2 + (a[1] - y) ** 2 < 90 ** 2:
                    a[0], a[1], a[2], a[3] = x, y, estado, agora
                    break
            else:
                self.assentos.append([x, y, estado, agora])
        self.assentos = [a for a in self.assentos if agora - a[3] < VALIDADE_ASSENTO]

    def adversarios(self):
        return sum(1 for a in self.assentos if a[2] == "ativo")

    def _atualiza_posicao(self, info, agora):
        """Junta os lugares vistos nas últimas leituras (o leitor de texto às vezes pula alguém)
        e calcula a sua posição. Antes do flop ela é recalculada; depois fica fixa na mão
        (só o 'em posição' muda, conforme os outros desistem)."""
        if "lugares" not in info:
            return
        from posicao import calcular_posicao
        for novo in info["lugares"]:
            for item in self._lugares:
                if (item[0]["x"] - novo["x"]) ** 2 + (item[0]["y"] - novo["y"]) ** 2 < 60 ** 2:
                    if not novo.get("nome"):
                        novo["nome"] = item[0].get("nome")
                    item[0], item[1] = novo, agora
                    break
            else:
                self._lugares.append([novo, agora])
        self._lugares = [item for item in self._lugares if agora - item[1] < 15]
        if info.get("dealer"):
            self._dealer = (info["dealer"][0], info["dealer"][1], agora)
        if not self._dealer or agora - self._dealer[2] > 30:
            return
        p = calcular_posicao([item[0] for item in self._lugares], self._dealer[:2])
        if not p:
            return
        if not self.mesa or self.posicao is None:
            self.posicao = p
        else:
            self.posicao["em_posicao"] = p["em_posicao"]

    # ---------- entrada ----------
    def atualizar(self, mesa_lida, mao_lida, mao_normal, info):
        agora = time.time()
        mao_antes = self.mao
        self._atualiza_mao(mao_lida, mao_normal, agora)
        if self.mao != mao_antes and self.mao:
            self.pote, self._pote_cand = None, None  # mão nova: o pote antigo não vale mais
            self.posicao = None
            self.aumentou_antes = False
            self._acao_na_vez = None
        self._atualiza_mesa(mesa_lida, agora)
        self._atualiza_assentos(info.get("assentos", []), agora)
        self._atualiza_posicao(info, agora)
        pote_lido = info.get("pote")
        if pote_lido == 0 and info.get("sua_vez"):
            pote_lido = None  # é a sua vez, então a mão está rolando: pote $0 é leitura errada
            if self.pote == 0:
                self.pote = None
        self._atualiza_pote(pote_lido, agora)
        if info.get("suas_fichas") is not None:
            self.suas_fichas = info["suas_fichas"]
        if info.get("pagar") is None and info.get("pagar_tudo") and self.suas_fichas:
            info["pagar"] = self.suas_fichas  # "CALL (ALL IN)"
        if info.get("pagar") is not None:
            self.pagar, self._t_pagar = info["pagar"], agora
        elif info.get("painel_aberto"):
            self._t_pagar = agora  # painel de aumento aberto: o valor a pagar continua o mesmo
        elif agora - self._t_pagar > VALIDADE_PAGAR:
            self.pagar = None
        # sua vez: liga na hora com qualquer sinal; para desligar, espera 0,6 s sem sinal
        # (uma leitura falha isolada não faz o aviso piscar). Os botões de pré-ação
        # (CHECK/FOLD, CALL ANY) mostram na hora que não é a sua vez.
        botoes = info.get("botoes") or ["", "", ""]
        pre_acao = "CHECK/FOLD" in botoes[1] or "CALL ANY" in botoes[2]
        era_vez = self.sua_vez
        if info.get("sua_vez"):
            self._t_vez = agora
            self.sua_vez = True
        else:
            self.sua_vez = not pre_acao and agora - getattr(self, "_t_vez", 0.0) < 0.6
        if era_vez and not self.sua_vez and not self.mesa and self._acao_na_vez:
            # acabou a sua vez antes do flop: se a sugestão era aumentar, conta que você aumentou
            if self._acao_na_vez.startswith(("RAISE", "ALL IN")):
                self.aumentou_antes = True
        if info.get("suas_fichas") is not None:
            self.suas_fichas = info["suas_fichas"]
        if info.get("big_blind"):
            self.big_blind = info["big_blind"]

    # ---------- saída ----------
    def resumo(self):
        """Tudo que a janelinha precisa mostrar."""
        bb = self.big_blind or E.BIG_BLIND_PADRAO
        r = {"mao": self.mao, "mesa": self.mesa, "pote": self.pote, "pagar": self.pagar,
             "sua_vez": self.sua_vez, "adversarios": self.adversarios(),
             "chance": None, "jogo": "", "acao": None, "detalhe": "", "cor": "#9aa0a6",
             "posicao": self.posicao, "fichas": self.suas_fichas,
             "fichas_bb": (self.suas_fichas / bb) if self.suas_fichas else None}
        dados = self.perfil.atual()
        ajustes = dados["ajustes"] if dados else None
        r["perfil_texto"] = P.descricao(dados)
        if len(self.mao) != 2:
            return r
        n = max(1, r["adversarios"])
        faixa = E.faixa_de_quem_apostou(self.pagar, self.pote, not self.mesa, self.big_blind, ajustes)
        chave = (tuple(self.mao), tuple(self.mesa), n, faixa)
        if chave not in self._cache_chance:
            self._cache_chance = {chave: E.chance_de_vencer(self.mao, self.mesa, n,
                                                            simulacoes=SIMULACOES, faixa=faixa)}
        r["chance"] = self._cache_chance[chave]
        r["apostador_forte"] = faixa is not None
        r["jogo"] = E.nome_do_jogo(self.mao, self.mesa)
        r["acao"], r["detalhe"], r["cor"] = E.sugerir(self.mao, self.mesa, n, r["chance"],
                                                     self.pote, self.pagar, self.suas_fichas,
                                                     self.big_blind, self.posicao, ajustes,
                                                     aumentou_antes=self.aumentou_antes)
        if self.sua_vez and not self.mesa and self.pagar is not None:
            self._acao_na_vez = r["acao"]
        r["poucas_fichas"] = E.poucas_fichas(self.mesa, self.suas_fichas, self.big_blind)
        return r
