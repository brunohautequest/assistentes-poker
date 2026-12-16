"""(Uso de desenvolvimento) Roda a leitura de cartas em todos os prints da pasta 'capturas'."""
import glob
import os
import sys
import time

from PIL import Image

import cartas as C

AQUI = os.path.dirname(os.path.abspath(__file__))


def main():
    rec = C.Reconhecedor()
    fs = sorted(glob.glob(os.path.join(AQUI, "capturas", "*.png")))
    so = set(int(x) for x in sys.argv[1:])
    total = 0.0
    for i, f in enumerate(fs):
        if so and i not in so:
            continue
        img = Image.open(f)
        t = time.time()
        v = C.area_do_jogo(img)
        if v is None:
            print(i, "(sem jogo)")
            continue
        mesa, mao, normal = rec.ler(v)
        total += time.time() - t
        print(i, "mesa", " ".join(mesa) or "-", "| mao", " ".join(mao) or "-",
              "" if normal or not mao else "(mão fora da posição normal)")
    print("tempo médio por print: %.3fs" % (total / max(len(so) or len(fs), 1)))


if __name__ == "__main__":
    main()
