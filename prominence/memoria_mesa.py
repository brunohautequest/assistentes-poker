"""Estado da mesa lido da memória do jogo (só leitura). Mapa achado em 15/12 (Unreal Engine 4.27):

GameClient (objeto BP_GameClient_C, que recebe tudo do servidor do jogo):
  +0x2a8 dealer       +0x2ac small blind   +0x2b0 big blind
  +0x2b4 de quem é a vez  +0x2b8..+0x2c4 flop e turn (int32, 1..52)
  +0x2c8 small blind (int64)  +0x2d0 big blind (int64)
  +0x2dc situação da mão: 2 entre mãos, 3 apostando, 4 pagando o pote
  +0x2e0 vetor dos lugares (ponteiros), +0x2e8 quantos lugares
Registro de cada lugar:
  +0x18 fichas (int64)   +0x20 número do lugar   +0x28 aposta nesta rodada
  +0x30 o que já pôs nas rodadas anteriores (int64)
  +0x64 estado: 1 esperando a próxima mão, 2 desistiu nesta rodada, 3 desistiu antes, 4 jogando, 5 all-in
  +0x24 e +0x48 as duas cartas (1..52)  +0x40 ID da Steam (pessoas)  +0x50 nome  +0x78 nome de bot ("Npc:...")
Seu lugar: o registro com o seu ID da Steam (do registro do Windows).
Cartas: 1..13 ouros, 14..26 paus, 27..39 copas, 40..52 espadas, do 2 ao Ás.
River: 5ª carta da lista de bytes em GameClient+0x628 (com proteção contra a sobra da mão anterior).
Antes do flop, a lista do flop/turn ainda tem as cartas da mão passada: sem fichas em rodada anterior = mesa vazia.

As cartas de quem não é você só são lidas para bots (nome começando com "Npc:") e só quando você liga
o VER CARTAS. Cartas de pessoas de verdade nunca são lidas."""
import struct
import threading
import time

import unreal as U

NAIPES = "dchs"
VALORES = "23456789TJQKA"


def meu_steam_id():
    """ID da Steam de quem está logado (para achar o seu lugar na mesa)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess") as k:
            conta = winreg.QueryValueEx(k, "ActiveUser")[0]
        return str(76561197960265728 + int(conta)) if conta else None
    except Exception:
        return None


def carta(v):
    """1..52 -> 'Kc' etc.; None se não for carta."""
    if not 1 <= v <= 52:
        return None
    v -= 1
    return VALORES[v % 13] + NAIPES[v // 13]


class MesaMemoria:
    def __init__(self):
        self.u = None
        self.gc = None
        self.ok = False
        self.erro = None
        self._classe_card = None
        self._cartas = []
        self._t_cartas = 0.0
        self._buscando = False
        self._trava = threading.Lock()
        self.steam_id = meu_steam_id()
        self._ids = {}  # registro do lugar -> ID da Steam (ou "" se não tiver: bot)
        self._chave_turn = None   # flop+turn da mão atual
        self._rio_velho = None    # o que havia no lugar do river quando saiu o turn (sobra da mão passada)
        self._procurando = True   # procurando a mesa agora (em segundo plano)
        self._t_procura = 0.0     # quando terminou a última procura
        self._t_falha = None      # desde quando a leitura está falhando
        threading.Thread(target=self._procurar, daemon=True).start()

    # ---------- preparação ----------
    def _procurar(self):
        """Acha a mesa na memória. Roda quando o app abre e de novo sempre que a leitura falha:
        o app abriu antes de você sentar numa mesa, você trocou de mesa ou o jogo foi reaberto."""
        try:
            u = self.u
            if u is None or not u.ler(u.gobjects, 8):  # primeira vez, ou o jogo foi fechado/reaberto
                u = U.Unreal()
                u.achar_gnames()
                u.achar_gobjects()
                with self._trava:
                    self.u, self.gc, self._classe_card, self._cartas = u, None, None, []
            gc = self._achar_objetos()
            if gc is None:
                with self._trava:
                    self.gc = None
            self.ok = gc is not None
            self.erro = None if self.ok else "não achei a mesa (entre numa mesa)"
        except (Exception, SystemExit) as e:  # jogo fechado ou versão diferente: fica a leitura de tela
            self.ok = False
            self.erro = str(e) if isinstance(e, SystemExit) else repr(e)
        finally:
            self._t_procura = time.time()
            self._procurando = False

    def _achar_objetos(self):
        u = self.u
        num = u.i32(u.gobjects + 20) or 0
        gc, cartas = None, []
        for i in range(num):
            o = u.objeto(i)
            if not o:
                continue
            c = u.classe(o)
            if self._classe_card and c == self._classe_card:
                cartas.append(o)
                continue
            nome_c = u.nome_obj(c) if c else None
            if nome_c == "BP_GameClient_C":
                if not (u.nome_obj(o) or "").startswith("Default__"):
                    gc = o
            elif nome_c == "Class" and u.nome_obj(o) == "Card":
                self._classe_card = o
        if self._classe_card and not cartas:
            cartas = [o for o in (u.objeto(i) for i in range(num)) if o and u.classe(o) == self._classe_card]
        with self._trava:
            if gc and gc != self.gc:
                self.gc = gc
                self._ids = {}  # mesa nova: os registros dos lugares são outros
                self._chave_turn = self._rio_velho = None
            self._cartas = [o for o in cartas if not (u.nome_obj(o) or "").startswith("Default__")]
            self._t_cartas = time.time()
        return gc

    def _cartas_dos_objetos(self):
        """Valores das cartas viradas na mesa pelos objetos Card (usado só para o river)."""
        if time.time() - self._t_cartas > 2.0 and not self._buscando:
            self._buscando = True

            def buscar():
                try:
                    self._achar_objetos()
                except Exception:
                    pass
                self._buscando = False
            threading.Thread(target=buscar, daemon=True).start()
        with self._trava:
            objs = list(self._cartas)
        vals = []
        for o in objs:
            b = self.u.ler(o + 0x238, 1)
            if b and 1 <= b[0] <= 52:
                vals.append(b[0])
        return vals

    # ---------- leitura ----------
    def _texto(self, p):
        b = self.u.ler(p, 48) if p else None
        if not b:
            return None
        s = b.split(b"\0")[0]
        return s.decode("latin-1") if s and all(32 <= c < 127 for c in s) else None

    def ler(self, ver_cartas=False):
        """Estado da mesa (dict) ou None se a memória não estiver disponível."""
        r = None
        if self.ok:
            try:
                r = self._ler(ver_cartas)
            except Exception as e:
                self.erro = repr(e)
        agora = time.time()
        if r is not None:
            self._t_falha = None
            return r
        # sem leitura há 3 s: procura a mesa de novo em segundo plano (no máximo a cada 5 s)
        self._t_falha = self._t_falha or agora
        if agora - self._t_falha >= 3 and agora - self._t_procura >= 5 and not self._procurando:
            self._procurando = True
            threading.Thread(target=self._procurar, daemon=True).start()
        return None

    def _ler(self, ver_cartas):
        u, gc = self.u, self.gc
        g = u.ler(gc + 0x2a0, 0x50)
        if not g:
            self.ok = False
            return None
        i32 = lambda o: struct.unpack_from("<i", g, o - 0x2a0)[0]
        i64 = lambda o: struct.unpack_from("<q", g, o - 0x2a0)[0]
        dealer, sb_l, bb_l, vez_l = i32(0x2a8), i32(0x2ac), i32(0x2b0), i32(0x2b4)
        situacao = i32(0x2dc)
        sb, bb = i64(0x2c8), i64(0x2d0)
        arr, n = i64(0x2e0), i32(0x2e8)
        if not (0 < n <= 10) or not self.steam_id:
            return None
        # seu lugar: o registro com o seu ID da Steam (+0x40 -> texto)
        meu = None
        for k in range(n):
            p = u.u64(arr + 8 * k)
            if not p:
                continue
            if p not in self._ids:
                self._ids[p] = self._texto(u.u64(u.u64(p + 0x40))) or ""
            if self._ids[p] == self.steam_id:
                meu = k
        if meu is None:
            return None  # não achei você na mesa: fica a leitura de tela
        lugares = []
        for k in range(n):
            p = u.u64(arr + 8 * k)
            b = u.ler(p, 0x90) if p else None
            if not b:
                continue
            fichas = struct.unpack_from("<q", b, 0x18)[0]
            aposta = struct.unpack_from("<i", b, 0x28)[0]
            antes = struct.unpack_from("<q", b, 0x30)[0]
            estado = struct.unpack_from("<i", b, 0x64)[0]
            ocupado = fichas > 0 or aposta > 0 or antes > 0 or estado in (2, 3, 4, 5)
            nome_bot = self._texto(struct.unpack_from("<Q", b, 0x78)[0])
            bot = bool(nome_bot and nome_bot.startswith("Npc:"))
            lug = {"lugar": k, "fichas": fichas, "aposta": aposta, "antes": antes, "estado": estado,
                   "ocupado": ocupado, "voce": k == meu, "bot": bot,
                   "nome": nome_bot[4:] if bot else None, "cartas": None}
            if k == meu:
                lug["cartas"] = [carta(struct.unpack_from("<i", b, 0x24)[0]),
                                 carta(struct.unpack_from("<i", b, 0x48)[0])]
            elif ver_cartas and bot and estado in (4, 5):
                # só bots, só com o VER CARTAS ligado
                lug["cartas"] = [carta(struct.unpack_from("<i", b, 0x24)[0]),
                                 carta(struct.unpack_from("<i", b, 0x48)[0])]
            lugares.append(lug)
        eu = next((l for l in lugares if l["voce"]), None)
        if eu is None:
            return None
        # mesa: flop e turn do GameClient; river pelos objetos de carta
        mesa_v = [v for v in struct.unpack_from("<4i", g, 0x2b8 - 0x2a0) if 1 <= v <= 52]
        if len(mesa_v) not in (0, 3, 4):
            mesa_v = mesa_v[:3] if len(mesa_v) > 3 else []
        if len(mesa_v) == 4:
            # river: 5ª carta da lista de bytes em +0x628 (as 4 primeiras = flop e turn). Ali sobra a carta da
            # mão passada até sair o river novo: vale quando mudou desde o turn ou quando está virada na mesa.
            b = u.ler(gc + 0x628, 5) or b""
            if len(b) == 5 and list(b[:4]) == mesa_v:
                if tuple(mesa_v) != self._chave_turn:
                    self._chave_turn, self._rio_velho = tuple(mesa_v), b[4]
                rio = b[4]
                if 1 <= rio <= 52 and rio not in mesa_v and (rio != self._rio_velho or rio in self._cartas_dos_objetos()):
                    mesa_v.append(rio)
        if not any(l["antes"] for l in lugares):
            mesa_v = []  # ninguém pôs fichas em rodada anterior: ainda é antes do flop (sobra da mão passada)
        mesa = [carta(v) for v in mesa_v]
        mao = [c for c in (eu["cartas"] or []) if c]
        na_mao = [l for l in lugares if l["estado"] in (4, 5)]
        ocupados = [l for l in lugares if l["ocupado"]]
        maior = max((l["aposta"] for l in lugares), default=0)
        pote = sum(l["aposta"] + l["antes"] for l in lugares)
        return {
            "meu_lugar": meu, "dealer": dealer, "sb_lugar": sb_l, "bb_lugar": bb_l, "vez_lugar": vez_l,
            "situacao": situacao, "sb": sb, "bb": bb, "lugares": lugares,
            "mao": mao if len(mao) == 2 and eu["estado"] in (2, 3, 4, 5) else [],  # recebeu cartas nesta mão
            "mesa": mesa, "fichas": eu["fichas"], "pote": pote,
            "maior_aposta": maior, "minha_aposta": eu["aposta"], "pagar": max(0, maior - eu["aposta"]),
            "sua_vez": situacao == 3 and vez_l == meu and eu["estado"] in (4, 5),
            "na_mesa": len(ocupados), "adversarios_na_mao": len([l for l in na_mao if not l["voce"]]),
            "desistiram": len([l for l in ocupados if l["estado"] in (2, 3)]),
            "posicao": self._posicao(lugares, meu, dealer, sb_l, bb_l),
            "aumentou": not mesa and maior > bb,
            "cartas_bots": {l["lugar"]: (l["nome"], l["cartas"]) for l in lugares
                            if l["bot"] and l["cartas"] and all(l["cartas"])},
        }

    @staticmethod
    def _posicao(lugares, meu, dealer, sb_l, bb_l):
        """Sua posição antes do flop: quantos falam depois de você, se é small/big blind."""
        jogando = [l["lugar"] for l in lugares if l["estado"] in (2, 3, 4, 5)]  # receberam cartas nesta mão
        if meu not in jogando or bb_l not in jogando:
            return None
        n = len(jogando)
        total = len(lugares)
        ordem = sorted(jogando, key=lambda s: (s - bb_l - 1) % total)  # começa depois do big blind
        k = len(ordem) - 1 - ordem.index(meu)
        if meu in (sb_l, bb_l):
            categoria = "blinds"
        elif k <= 2 or (k == 3 and n >= 5):
            categoria = "tarde"
        elif k <= 4:
            categoria = "meio"
        else:
            categoria = "cedo"
        return {"categoria": categoria, "depois_de_voce": k, "jogadores": n, "voce_e_sb": meu == sb_l,
                "voce_e_bb": meu == bb_l, "dealer_e_voce": meu == dealer}
