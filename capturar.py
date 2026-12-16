"""Grava prints da janela do Discord enquanto você joga Poker Night.
Os prints vão para a pasta 'capturas'. Feche esta janela (ou aperte Ctrl+C) para parar."""
import os
import time

import numpy as np

from discord_tela import achar_janela_discord, capturar

PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "capturas")
MAXIMO = 300
INTERVALO = 2.0


def main():
    os.makedirs(PASTA, exist_ok=True)
    print("Gravando prints do Discord a cada 2 segundos (só quando a tela muda).")
    print("Jogue algumas mãos de Poker Night. Para parar: feche esta janela ou aperte Ctrl+C.\n")
    anterior = None
    salvos = 0
    avisou = False
    while salvos < MAXIMO:
        janela = achar_janela_discord()
        if not janela:
            if not avisou:
                print("Não achei a janela do Discord. Abra o Discord (sem minimizar)...")
                avisou = True
            time.sleep(INTERVALO)
            continue
        avisou = False
        img = capturar(janela)
        miniatura = np.asarray(img.convert("L").resize((320, 180)), dtype=np.int16)
        mudou = (anterior is None or anterior.shape != miniatura.shape
                 or (np.abs(miniatura - anterior) > 25).sum() > 40)
        if mudou:
            salvos += 1
            nome = time.strftime("%Y%m%d-%H%M%S") + f"-{salvos:03d}.png"
            img.save(os.path.join(PASTA, nome))
            print(f"[{salvos}/{MAXIMO}] salvo {nome} ({img.width}x{img.height})")
            anterior = miniatura
        time.sleep(INTERVALO)
    print("\nChegou no limite de prints. Pode fechar.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nParado.")
