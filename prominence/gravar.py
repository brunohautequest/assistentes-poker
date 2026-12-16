"""Grava a tela do Prominence Poker enquanto você joga (só observa: não clica em nada).

Uso: py -3.12 prominence/gravar.py [segundos]   (padrão: 1500 = 25 min)
Saída: prominence/gravacoes/AAAAMMDD-HHMMSS/
  - video.avi: o trecho todo em tamanho pequeno (5 quadros por segundo)
  - quadros/: imagens em 1920x1080 quando a tela muda bastante e logo antes/depois de cada clique
  - eventos.jsonl: hora, cliques do mouse (em coordenadas da tela do jogo) e se o jogo estava na frente
"""
import ctypes
import json
import os
import sys
import threading
import time
from ctypes import wintypes

import cv2
import numpy as np
from PIL import ImageGrab

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))
user32 = ctypes.windll.user32
FPS = 5
TAMANHO_QUADRO = (1920, 1080)


def achar_janela():
    """(hwnd, (esq, topo, dir, baixo)) da janela do Prominence Poker, ou None."""
    achadas = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value.strip() == "Prominence Poker":
                r = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                achadas.append((hwnd, (r.left, r.top, r.right, r.bottom)))
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    return max(achadas, key=lambda a: (a[1][2] - a[1][0]) * (a[1][3] - a[1][1])) if achadas else None


class Cliques:
    """Anota os cliques do mouse (botão esquerdo e direito), com posição e hora."""

    def __init__(self):
        self.lista = []
        self._parar = threading.Event()
        threading.Thread(target=self._vigiar, daemon=True).start()

    def _vigiar(self):
        antes = {0x01: False, 0x02: False}
        while not self._parar.is_set():
            for botao in antes:
                agora = bool(user32.GetAsyncKeyState(botao) & 0x8000)
                if agora and not antes[botao]:
                    p = wintypes.POINT()
                    user32.GetCursorPos(ctypes.byref(p))
                    self.lista.append((time.time(), p.x, p.y, "esq" if botao == 0x01 else "dir"))
                antes[botao] = agora
            time.sleep(0.01)

    def pegar(self):
        l, self.lista = self.lista, []
        return l

    def parar(self):
        self._parar.set()


def main():
    duracao = float(sys.argv[1]) if len(sys.argv) > 1 else 1500
    pasta = os.path.join(AQUI, "gravacoes", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(os.path.join(pasta, "quadros"), exist_ok=True)
    video = cv2.VideoWriter(os.path.join(pasta, "video.avi"), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (960, 540))
    eventos = open(os.path.join(pasta, "eventos.jsonl"), "w", encoding="utf-8")
    cliques = Cliques()
    inicio = time.time()
    ultimo_salvo, t_ultimo_salvo = None, 0.0
    salvos = quadros = 0
    print("gravando em", pasta, flush=True)
    while time.time() - inicio < duracao:
        t0 = time.time()
        jan = achar_janela()
        if not jan:
            time.sleep(1)
            continue
        hwnd, (esq, topo, dir_, baixo) = jan
        img = ImageGrab.grab(bbox=(esq, topo, dir_, baixo), all_screens=True)
        a = np.asarray(img.convert("RGB"))
        quadros += 1
        pequeno = cv2.resize(a, (960, 540), interpolation=cv2.INTER_AREA)
        video.write(cv2.cvtColor(pequeno, cv2.COLOR_RGB2BGR))
        larg, alt = dir_ - esq, baixo - topo
        cl = [(round(t - inicio, 2), round((x - esq) * TAMANHO_QUADRO[0] / larg), round((y - topo) * TAMANHO_QUADRO[1] / alt), b)
              for t, x, y, b in cliques.pegar()]
        na_frente = user32.GetForegroundWindow() == hwnd
        # salva em tamanho cheio quando a tela muda bastante (no máximo 2 por segundo) ou há clique
        cinza = cv2.cvtColor(pequeno, cv2.COLOR_RGB2GRAY).astype(np.int16)
        mudou = ultimo_salvo is None or float(np.abs(cinza - ultimo_salvo).mean()) > 4.0
        if cl or (mudou and t0 - t_ultimo_salvo >= 0.5):
            nome = f"{t0 - inicio:07.2f}.jpg"
            cv2.imwrite(os.path.join(pasta, "quadros", nome),
                        cv2.cvtColor(cv2.resize(a, TAMANHO_QUADRO, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR),
                        [cv2.IMWRITE_JPEG_QUALITY, 90])
            ultimo_salvo, t_ultimo_salvo = cinza, t0
            salvos += 1
        eventos.write(json.dumps({"t": round(t0 - inicio, 2), "hora": time.strftime("%H:%M:%S", time.localtime(t0)),
                                  "na_frente": na_frente, "cliques": cl}, ensure_ascii=False) + "\n")
        eventos.flush()
        time.sleep(max(0.0, 1 / FPS - (time.time() - t0)))
    cliques.parar()
    video.release()
    eventos.close()
    print(f"gravado em {pasta}: {quadros} quadros, {salvos} em tamanho cheio, {time.time() - inicio:.0f} s")


if __name__ == "__main__":
    main()
