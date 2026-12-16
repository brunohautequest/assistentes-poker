"""Assistente de Poker Night: lê a tela do Discord e mostra numa janelinha a chance de vencer
e a jogada sugerida. Tem dois modos:
  - Sugerir: só mostra a jogada; quem clica é você.
  - Jogar sozinho: clica nos botões do Poker Night seguindo a sugestão.
Troque de modo pelo botão da janelinha ou pela tecla F8.

Uso:  py -3.12 assistente.py
      py -3.12 assistente.py --prints capturas   (testa com prints salvos, sem o Discord)
"""
import ctypes
import glob
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import traceback
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes

import discord_tela  # noqa: F401  (ajusta a escala do Windows antes de criar a janelinha)

AQUI = os.path.dirname(os.path.abspath(__file__))
ARQ_POSICAO = os.path.join(AQUI, "posicao.json")
ARQ_ESTADO = os.path.join(AQUI, "estado.json")  # guarda o modo (sugerir / jogar sozinho) entre reinícios
ARQ_LOG = os.path.join(AQUI, "assistente.log")
INTERVALO = 0.15        # segundos entre leituras (cada leitura leva ~0,1 a 0,3 s)
INTERVALO_PRINTS = 0.8  # no modo de teste com prints gravados

FUNDO = "#16181d"
TEXTO = "#e8eaed"
APAGADO = "#9aa0a6"
VERMELHO_NAIPE = "#ff5a6e"


def _registrar_erro():
    with open(ARQ_LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + traceback.format_exc() + "\n")


def tecla_f8(fila, modo_auto):
    """Fica esperando a tecla F8 (de qualquer lugar do Windows) para ligar/desligar o modo automático."""
    user32 = ctypes.windll.user32
    if not user32.RegisterHotKey(None, 1, 0x4000, 0x77):  # MOD_NOREPEAT, VK_F8
        fila.put(("aviso", "A tecla F8 já está em uso por outro programa; use o botão."))
        return
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0312:  # WM_HOTKEY
            if modo_auto.is_set():
                modo_auto.clear()
            else:
                modo_auto.set()
            fila.put(("modo", modo_auto.is_set()))


def trabalhador(fila, parar, modo_auto, pasta_prints=None):
    """Roda em segundo plano: tira print, lê a mesa e manda o resumo para a janelinha.
    No modo automático, também faz a jogada."""
    try:
        from PIL import Image

        import cartas as C
        from acompanhamento import Acompanhamento
        from discord_tela import achar_janela_discord, capturar
        from jogador import Jogador
        from mesa import ler_mesa
        from registro import Registro
        rec = C.Reconhecedor()
        acomp = Acompanhamento()
        def avisar(texto):
            fila.put(("aviso", texto))
            try:  # guarda os avisos do "jogar sozinho" para eu analisar depois
                os.makedirs(os.path.join(AQUI, "registro"), exist_ok=True)
                with open(os.path.join(AQUI, "registro", "avisos.txt"), "a", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S  ") + texto + "\n")
            except Exception:
                pass

        jogador = Jogador(avisar=avisar, ligado=modo_auto.is_set)
        reg = Registro() if pasta_prints is None else None  # anota as jogadas de cada jogador
    except Exception:
        _registrar_erro()
        fila.put(("status", "Erro ao iniciar. Veja o arquivo assistente.log."))
        return

    prints = sorted(glob.glob(os.path.join(pasta_prints, "*.png"))) if pasta_prints else None
    intervalo = INTERVALO_PRINTS if prints is not None else INTERVALO
    localizador = C.LocalizadorArea()
    paralelo = ThreadPoolExecutor(max_workers=1)  # cartas e texto são lidos ao mesmo tempo
    janela, t_janela = None, 0.0
    diag = Diagnostico()
    ciclo = 0  # a cada 4 leituras, lê também os jogadores e as fichas (texto da mesa inteira)
    i = 0
    while not parar.is_set():
        inicio = time.time()
        try:
            if prints is not None:
                if i >= len(prints):
                    fila.put(("status", "Fim dos prints de teste."))
                    break
                img = Image.open(prints[i]).convert("RGB")
                i += 1
            else:
                if not janela or inicio - t_janela > 2.0:
                    janela, t_janela = achar_janela_discord(), inicio
                if not janela:
                    fila.put(("status", "Não achei o Discord. Abra o app do Discord (sem minimizar)."))
                    parar.wait(2)
                    continue
                img = capturar(janela)
            v, _ = localizador.achar(img)
            if v is None:
                fila.put(("status", "Abra o Poker Night na call do Discord."))
            else:
                cartas_lidas = paralelo.submit(rec.ler, v)
                ciclo += 1
                info = ler_mesa(v, completo=(ciclo % 4 == 1 or prints is not None))
                mesa, mao, normal = cartas_lidas.result()
                acomp.atualizar(mesa, mao, normal, info)
                resumo = acomp.resumo()
                fila.put(("dados", resumo))
                if prints is None:
                    diag.observar(v, resumo, info, mesa, mao)
                if reg is not None:
                    try:
                        reg.anotar_sugestao(acomp.mesa, info.get("sua_vez"), resumo.get("acao"))
                    except Exception:
                        _registrar_erro()
                if reg is not None and info.get("linhas"):
                    try:
                        reg.observar(v, info, acomp.mao, acomp.mesa, acomp.pote, acomp.big_blind,
                                     sugestao=resumo.get("acao"), posicao=acomp.posicao,
                                     poucas_fichas=resumo.get("poucas_fichas"))
                        fila.put(("placar", reg.placar()))
                    except Exception:
                        _registrar_erro()  # um erro no registro não atrapalha as sugestões
                if modo_auto.is_set() and prints is None:
                    jogador.considerar(resumo, info)
        except Exception:
            _registrar_erro()
            janela = None
            fila.put(("status", "Erro na leitura (detalhes em assistente.log)."))
        parar.wait(max(0.02, intervalo - (time.time() - inicio)))


class Diagnostico:
    """Quando é a sua vez e o assistente fica sem sugestão por mais de 1,5 s, guarda a imagem
    da mesa (só a área do jogo) e o que foi lido, na pasta 'diagnostico', para eu corrigir depois.
    Guarda no máximo 40 imagens."""
    PASTA = os.path.join(AQUI, "diagnostico")
    MAXIMO = 40

    def __init__(self):
        self._desde = None
        self._salvos = len(glob.glob(os.path.join(self.PASTA, "*.png")))

    def observar(self, v, r, info, mesa_lida, mao_lida):
        sem_jogada = (r.get("chance") is None or not r.get("acao")
                      or r["acao"].startswith(("Aguardando", "Espere", "Prévia")))
        if not (info.get("sua_vez") and sem_jogada):
            self._desde = None
            return
        agora = time.time()
        if self._desde is None:
            self._desde = agora
            return
        if agora - self._desde < 1.5 or self._salvos >= self.MAXIMO:
            return
        self._desde = agora + 5  # no máximo uma imagem a cada ~6 s
        from PIL import Image
        os.makedirs(self.PASTA, exist_ok=True)
        nome = time.strftime("%Y%m%d-%H%M%S")
        Image.fromarray(v).save(os.path.join(self.PASTA, nome + ".png"))
        with open(os.path.join(self.PASTA, "leituras.txt"), "a", encoding="utf-8") as f:
            f.write(f"{nome}  lido: mao={mao_lida} mesa={mesa_lida} botoes={info.get('botoes')} "
                    f"pote={info.get('pote')} pagar={info.get('pagar')} | mostrado: mao={r['mao']} "
                    f"mesa={r['mesa']} pote={r['pote']} pagar={r['pagar']} acao={r['acao']}\n")
        self._salvos += 1


class Janela:
    def __init__(self, pasta_prints=None):
        self.raiz = tk.Tk()
        self.raiz.title("Assistente Poker Night")
        self.raiz.overrideredirect(True)
        self.raiz.attributes("-topmost", True)
        self.raiz.attributes("-alpha", 0.95)
        self.raiz.configure(bg="#3a3f4b")
        x, y = self._posicao_salva()
        self.raiz.geometry(f"+{x}+{y}")

        self.caixa = tk.Frame(self.raiz, bg=FUNDO, padx=14, pady=10)
        self.caixa.pack(padx=2, pady=2)

        topo = tk.Frame(self.caixa, bg=FUNDO)
        topo.pack(fill="x")
        tk.Label(topo, text="♠ Assistente Poker Night", bg=FUNDO, fg=APAGADO,
                 font=("Segoe UI", 9)).pack(side="left")
        fechar = tk.Label(topo, text="✕", bg=FUNDO, fg=APAGADO, font=("Segoe UI", 10), cursor="hand2")
        fechar.pack(side="right")
        fechar.bind("<Button-1>", lambda e: self.fechar())

        self.cartas = tk.Text(self.caixa, height=2, width=34, bg=FUNDO, fg=TEXTO, bd=0,
                              highlightthickness=0, font=("Segoe UI", 13), cursor="arrow")
        self.cartas.tag_configure("vermelho", foreground=VERMELHO_NAIPE)
        self.cartas.tag_configure("rotulo", foreground=APAGADO, font=("Segoe UI", 10))
        self.cartas.pack(fill="x", pady=(6, 0))

        self.jogo = tk.Label(self.caixa, text="", bg=FUNDO, fg=TEXTO, font=("Segoe UI", 10), anchor="w")
        self.jogo.pack(fill="x")
        self.chance = tk.Label(self.caixa, text="", bg=FUNDO, fg=TEXTO,
                               font=("Segoe UI Semibold", 15), anchor="w")
        self.chance.pack(fill="x", pady=(4, 0))
        self.valores = tk.Label(self.caixa, text="", bg=FUNDO, fg=APAGADO, font=("Segoe UI", 10), anchor="w")
        self.valores.pack(fill="x")
        self.acao = tk.Label(self.caixa, text="", bg=FUNDO, fg=TEXTO, font=("Segoe UI Black", 20), anchor="w")
        self.acao.pack(fill="x", pady=(6, 0))
        self.detalhe = tk.Label(self.caixa, text="", bg=FUNDO, fg=APAGADO, font=("Segoe UI", 9),
                                anchor="w", justify="left", wraplength=400)
        self.detalhe.pack(fill="x")
        self.status = tk.Label(self.caixa, text="Iniciando…", bg=FUNDO, fg=APAGADO,
                               font=("Segoe UI", 8), anchor="w")
        self.status.pack(fill="x", pady=(6, 0))

        # Modo automático
        self.modo_auto = threading.Event()
        self.teste = pasta_prints is not None
        try:
            with open(ARQ_ESTADO, encoding="utf-8") as f:
                if json.load(f).get("modo_auto") and pasta_prints is None:
                    self.modo_auto.set()  # volta no modo em que estava antes de reiniciar
        except Exception:
            pass
        self.botao_modo = tk.Label(self.caixa, text="", font=("Segoe UI Semibold", 10), cursor="hand2",
                                   pady=5)
        self.botao_modo.pack(fill="x", pady=(8, 0))
        self.botao_modo.bind("<Button-1>", lambda e: self._troca_modo())
        self.aviso = tk.Label(self.caixa, text="", bg=FUNDO, fg=APAGADO, font=("Segoe UI", 9),
                              anchor="w", justify="left", wraplength=320)
        self.aviso.pack(fill="x", pady=(4, 0))
        self.placar = tk.Label(self.caixa, text="", bg=FUNDO, fg=TEXTO, font=("Segoe UI Semibold", 9),
                               anchor="w")
        self.placar.pack(fill="x", pady=(2, 0))
        self.ajuste = tk.Label(self.caixa, text="", bg=FUNDO, fg="#7fd1a8", font=("Segoe UI", 8),
                               anchor="w", justify="left", wraplength=400)
        self.ajuste.pack(fill="x", pady=(2, 0))
        self._mostra_modo()

        for w in (self.raiz, self.caixa, topo, self.cartas, self.jogo, self.chance, self.valores,
                  self.acao, self.detalhe, self.status, self.aviso, self.placar):
            w.bind("<ButtonPress-1>", self._comeca_arrastar, add="+")
            w.bind("<B1-Motion>", self._arrasta, add="+")

        self.fila = queue.Queue()
        self.parar = threading.Event()
        threading.Thread(target=trabalhador, args=(self.fila, self.parar, self.modo_auto, pasta_prints),
                         daemon=True).start()
        threading.Thread(target=tecla_f8, args=(self.fila, self.modo_auto), daemon=True).start()
        self.raiz.after(150, self._olha_fila)

    # ---------- modo automático ----------
    def _troca_modo(self):
        if self.modo_auto.is_set():
            self.modo_auto.clear()
        else:
            self.modo_auto.set()
        self._mostra_modo()

    def _mostra_modo(self):
        if not self.teste:  # no modo de teste com prints, não mexe no modo guardado
            try:
                with open(ARQ_ESTADO, "w", encoding="utf-8") as f:
                    json.dump({"modo_auto": self.modo_auto.is_set()}, f)
            except Exception:
                pass
        if self.modo_auto.is_set():
            self.botao_modo.config(text="▶ JOGANDO SOZINHO  (clique ou F8 para parar)",
                                   bg="#34c759", fg="#0b0d10")
            self.aviso.config(text="Ele vai clicar nos botões do Poker Night quando for a sua vez.")
        else:
            self.botao_modo.config(text="Modo: só sugerir  (clique ou F8 para jogar sozinho)",
                                   bg="#2a2e36", fg=TEXTO)
            self.aviso.config(text="")

    # ---------- posição / arrastar ----------
    def _posicao_salva(self):
        try:
            with open(ARQ_POSICAO, encoding="utf-8") as f:
                p = json.load(f)
            return int(p["x"]), int(p["y"])
        except Exception:
            return 40, 120

    def _comeca_arrastar(self, e):
        self._dx, self._dy = e.x_root - self.raiz.winfo_x(), e.y_root - self.raiz.winfo_y()

    def _arrasta(self, e):
        self.raiz.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def fechar(self):
        try:
            with open(ARQ_POSICAO, "w", encoding="utf-8") as f:
                json.dump({"x": self.raiz.winfo_x(), "y": self.raiz.winfo_y()}, f)
        except Exception:
            pass
        self.parar.set()
        self.raiz.destroy()

    # ---------- atualização ----------
    def _olha_fila(self):
        ultimo = None
        try:
            while True:
                tipo, conteudo = self.fila.get_nowait()
                if tipo == "aviso":
                    self.aviso.config(text=time.strftime("%H:%M:%S  ") + conteudo)
                elif tipo == "modo":
                    self._mostra_modo()
                elif tipo == "placar":
                    self.placar.config(text=conteudo)
                else:
                    ultimo = (tipo, conteudo)
        except queue.Empty:
            pass
        if ultimo:
            tipo, conteudo = ultimo
            if tipo == "status":
                self.status.config(text=conteudo)
            else:
                self._mostra(conteudo)
        self.raiz.after(150, self._olha_fila)

    def _escreve_cartas(self, rotulo, cartas):
        from estrategia import bonita
        self.cartas.insert("end", rotulo, "rotulo")
        if not cartas:
            self.cartas.insert("end", "—  ")
        for c in cartas:
            self.cartas.insert("end", bonita(c) + " ", "vermelho" if c[1] in "hd" else ())
        self.cartas.insert("end", "  ")

    def _mostra(self, r):
        self.ajuste.config(text=r.get("perfil_texto") or "")
        self.cartas.config(state="normal")
        self.cartas.delete("1.0", "end")
        self._escreve_cartas("Mão  ", r["mao"])
        self.cartas.insert("end", "\n")
        self._escreve_cartas("Mesa ", r["mesa"])
        self.cartas.config(state="disabled")

        n = r["adversarios"]
        if r["chance"] is None:
            self.jogo.config(text="")
            self.chance.config(text="Esperando suas cartas…")
            self.acao.config(text="", fg=TEXTO)
            self.detalhe.config(text="")
        else:
            self.jogo.config(text=r["jogo"])
            contra = f"contra {n} adversário" + ("s" if n != 1 else "")
            if n == 0:
                contra = "contra 1 adversário (não consegui contar)"
            self.chance.config(text=f"Chance de vencer: {r['chance']:.0%}   ({contra})")
            self.acao.config(text=r["acao"] or "", fg=r["cor"])
            detalhe = r["detalhe"]
            if r.get("apostador_forte"):
                if r.get("perfil_texto") and not r["mesa"]:
                    detalhe += " (A chance já considera o jeito desses bots de aumentar.)"
                else:
                    detalhe += " (A chance já considera que quem apostou costuma ter mão boa.)"
            self.detalhe.config(text=detalhe)

        partes = []
        if r["pote"] is not None:
            partes.append(f"Pote ${r['pote']}")
        if r["pagar"] is not None:
            partes.append("Nada a pagar" if r["pagar"] == 0 else f"Para pagar ${r['pagar']}")
        p = r.get("posicao")
        if p:
            partes.append({"cedo": "Posição: cedo", "meio": "Posição: meio", "tarde": "Posição: tarde",
                           "blinds": "Posição: blinds"}[p["categoria"]])
        if r.get("fichas_bb"):
            partes.append(f"{r['fichas_bb']:.0f} BB" + (" (poucas!)" if r.get("poucas_fichas") else ""))
        self.valores.config(text="  •  ".join(partes))

        if r["sua_vez"]:
            self.raiz.configure(bg=r["cor"] if r["chance"] is not None else "#3a3f4b")
            self.status.config(text="É a sua vez!")
        else:
            self.raiz.configure(bg="#3a3f4b")
            self.status.config(text="Lendo a mesa… (não é a sua vez)")

    def rodar(self):
        self.raiz.mainloop()


if __name__ == "__main__":
    pasta = None
    if "--prints" in sys.argv:
        pasta = os.path.join(AQUI, sys.argv[sys.argv.index("--prints") + 1])
    Janela(pasta).rodar()
