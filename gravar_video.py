"""Grava um trecho do jogo em vídeo (só a área do Poker Night) e anota, quadro a quadro:
os botões de baixo, se é a sua vez, o relógio, o pote, o painel de aumento e onde você clicou.

Uso: py -3.12 gravar_video.py [segundos]   (padrão: 300)
Saída: gravacoes/AAAAMMDD-HHMMSS/ com video.avi, eventos.jsonl e quadros/ (imagens dos momentos
importantes, em tamanho cheio)."""
import ctypes
import json
import os
import sys
import threading
import time
from ctypes import wintypes

import cv2
import numpy as np
from PIL import Image

import cartas as C
import mesa as M
from discord_tela import achar_janela_discord, capturar
from jogador import ler_painel

AQUI = os.path.dirname(os.path.abspath(__file__))
user32 = ctypes.windll.user32
FPS = 5


class Cliques:
    """Anota os cliques do botão esquerdo do mouse (posição na tela e hora)."""

    def __init__(self):
        self.lista = []
        self._parar = threading.Event()
        threading.Thread(target=self._vigiar, daemon=True).start()

    def _vigiar(self):
        apertado = False
        while not self._parar.is_set():
            agora = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
            if agora and not apertado:
                p = wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(p))
                self.lista.append((time.time(), p.x, p.y))
            apertado = agora
            time.sleep(0.01)

    def pegar(self):
        l, self.lista = self.lista, []
        return l

    def parar(self):
        self._parar.set()


def main():
    duracao = float(sys.argv[1]) if len(sys.argv) > 1 else 300
    pasta = os.path.join(AQUI, "gravacoes", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(os.path.join(pasta, "quadros"), exist_ok=True)
    video = cv2.VideoWriter(os.path.join(pasta, "video.avi"), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (960, 540))
    eventos = open(os.path.join(pasta, "eventos.jsonl"), "w", encoding="utf-8")
    cliques = Cliques()
    loc = C.LocalizadorArea()
    inicio = time.time()
    anterior = None
    quadros = 0
    while time.time() - inicio < duracao:
        t0 = time.time()
        jan = achar_janela_discord()
        if not jan:
            time.sleep(1)
            continue
        img = capturar(jan)
        v, pos = loc.achar(img)
        cl = cliques.pegar()
        if v is None:
            time.sleep(0.5)
            continue
        quadros += 1
        video.write(cv2.cvtColor(cv2.resize(v, (960, 540), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR))
        info = M.ler_mesa(v, completo=False)
        # cliques em coordenadas da área do jogo
        (esq, topo, _, _), (x0, y0, x1, _) = jan[1], pos
        esc = (x1 - x0) / C.REF_L
        cliques_jogo = [(round(t - inicio, 2), round((x - esq - x0) / esc), round((y - topo - y0) / esc))
                        for t, x, y in cl]
        estado = (tuple(info["botoes"]), info["painel_aberto"], info["sua_vez"])
        painel = ler_painel(v) if (info["painel_aberto"] or "CONFIRM" in "".join(info["botoes"])) else None
        reg = {"t": round(t0 - inicio, 2), "hora": time.strftime("%H:%M:%S", time.localtime(t0)),
               "botoes": info["botoes"], "sua_vez": info["sua_vez"],
               "relogio": round(info["relogio"], 3), "pote": info["pote"], "pagar": info["pagar"],
               "painel": {k: [round(a), round(b)] for k, (a, b) in painel.items()} if painel else None,
               "cliques": cliques_jogo}
        eventos.write(json.dumps(reg, ensure_ascii=False) + "\n")
        eventos.flush()
        # guarda em tamanho cheio os momentos importantes: mudança de botões/painel, cliques e,
        # na sua vez ou com o painel aberto, um quadro a cada 0,4 s (para ver o que o automático fez)
        importante = info["sua_vez"] or painel is not None
        if estado != anterior or cliques_jogo or (importante and quadros % 2 == 0):
            Image.fromarray(v).save(os.path.join(pasta, "quadros", f"{t0 - inicio:07.2f}.jpg"), quality=90)
        anterior = estado
        time.sleep(max(0.0, 1 / FPS - (time.time() - t0)))
    cliques.parar()
    video.release()
    eventos.close()
    print(f"gravado em {pasta}: {quadros} quadros em {time.time() - inicio:.0f} s")


if __name__ == "__main__":
    main()
