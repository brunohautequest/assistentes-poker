"""(Desenvolvimento) Grava, a cada 0,5 s, a parte interna do GameClient (estado da mesa) e os registros dos
9 lugares, junto com o que a tela mostra. Só leitura. Saída: prominence/busca_memoria/mesa_*.npy/json"""
import json, os, sys, time, struct
import numpy as np
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import unreal as U, leitor_cartas as K, leitor_numeros as N
from PIL import ImageGrab
u = U.Unreal(); u.achar_gnames(); u.achar_gobjects()
gc = None
for i in range(u.num_objetos):
    o = u.objeto(i)
    if o and u.nome_obj(u.classe(o)) == "BP_GameClient_C" and not u.nome_obj(o).startswith("Default__"):
        gc = o
L, LN = K.Leitor(), N.LeitorNumeros()
fotos, telas = [], []
fim = time.time() + float(sys.argv[1]) * 60
while time.time() < fim:
    t0 = time.time()
    g = u.ler(gc, 0xBE0) or b"\0" * 0xBE0
    arr = struct.unpack_from("<Q", g, 0x2e0)[0]
    regs = b""
    for k in range(9):
        p = u.u64(arr + 8 * k)
        regs += (u.ler(p, 0x140) if p else None) or b"\0" * 0x140
    img = K.referencia(ImageGrab.grab(bbox=(0, 0, 2560, 1440), all_screens=True))
    mao, mesa = L.ler(img)
    f, pote = LN.ler_numeros(img)
    telas.append({"t": round(t0, 2), "vez": bool(L.mesa_na_tela(img) and L.sua_vez(img)), "mao": mao, "mesa": mesa,
                  "fichas": f, "pote": pote})
    fotos.append(np.frombuffer(g + regs, dtype=np.uint8))
    time.sleep(max(0, 0.5 - (time.time() - t0)))
pasta = os.path.join(AQUI, "busca_memoria")
np.save(os.path.join(pasta, "mesa_fotos.npy"), np.stack(fotos))
json.dump(telas, open(os.path.join(pasta, "mesa_telas.json"), "w"))
print("fim", len(fotos), "fotos")
