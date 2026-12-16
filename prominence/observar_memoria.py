"""(Desenvolvimento) Observa a tela e os objetos do jogo na memória ao mesmo tempo, para descobrir onde
ficam: de quem é a vez, suas cartas e quem desistiu. Só leitura.

1. Junta os objetos do jogo (classes do módulo do jogo e Blueprints), com o tamanho de cada um.
2. No primeiro minuto guarda tudo e descobre quais bytes mudam; depois guarda só esses, a cada segundo,
   junto com o que a tela mostra (sua vez, suas cartas quando você espia, mesa, marcadores, pote).
3. Salva em prominence/busca_memoria/ (npz + json) a cada minuto, para a análise.

Uso: py -3.12 prominence/observar_memoria.py [minutos]"""
import json
import os
import sys
import time

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
sys.path.insert(0, AQUI)

import unreal as U  # noqa: E402
import assistente as A  # noqa: E402
import leitor_cartas as K  # noqa: E402
import leitor_marcadores as M  # noqa: E402
import leitor_numeros as N  # noqa: E402
from PIL import ImageGrab  # noqa: E402

PASTA = os.path.join(AQUI, "busca_memoria")
TAM_MAX = 0x1800


def objetos_do_jogo(u):
    """[(endereço, tamanho, classe, nome)] dos objetos vivos do jogo (sem os padrões Default__)."""
    contagem, lista = {}, []
    num = u.i32(u.gobjects + 20) or 0
    for i in range(num):
        o = u.objeto(i)
        if not o:
            continue
        c = u.classe(o)
        if not c:
            continue
        cn = u.nome_obj(c) or ""
        pacote = u.nome_obj(u.u64(c + U.UOBJ_OUTER)) or ""
        if not (pacote == "/Script/Bounty" or cn.startswith("BP_")):
            continue
        on = u.nome_obj(o) or ""
        if on.startswith("Default__"):
            continue
        contagem[cn] = contagem.get(cn, 0) + 1
        tam = u.i32(c + U.USTRUCT_SIZE) or 0x400
        lista.append((o, min(max(tam, 0x100), TAM_MAX), cn, on))
    # classes com muitas instâncias costumam ser enfeite (fichas, cartas de fundo): deixa de fora
    return [x for x in lista if contagem[x[2]] <= 20]


def main():
    minutos = float(sys.argv[1]) if len(sys.argv) > 1 else 30
    os.makedirs(PASTA, exist_ok=True)
    u = U.Unreal()
    u.achar_gnames()
    u.achar_gobjects()
    objs = objetos_do_jogo(u)
    inicio_obj = np.cumsum([0] + [t for _, t, _, _ in objs])
    total = int(inicio_obj[-1])
    with open(os.path.join(PASTA, "objetos.json"), "w", encoding="utf-8") as f:
        json.dump([{"end": o, "tam": t, "classe": c, "nome": n, "inicio": int(i)}
                   for (o, t, c, n), i in zip(objs, inicio_obj[:-1])], f, ensure_ascii=False)
    print(f"{len(objs)} objetos, {total // 1024} KB por foto", flush=True)

    L, LN = K.Leitor(), N.LeitorNumeros()

    def foto():
        buf = np.zeros(total, dtype=np.uint8)
        for (o, t, _, _), i in zip(objs, inicio_obj[:-1]):
            b = u.ler(o, t)
            if b:
                buf[i:i + len(b)] = np.frombuffer(b, dtype=np.uint8)
        return buf

    def tela():
        jan = A.achar_janela()
        if not jan:
            return None
        img = K.referencia(ImageGrab.grab(bbox=jan[1], all_screens=True))
        mao, mesa = L.ler(img)
        vez = bool(L.mesa_na_tela(img) and L.sua_vez(img))
        marc = [(m["tipo"], m["valor"], m["seu"], m["x"]) for m in M.ler_marcadores(img, LN)]
        f, p = LN.ler_numeros(img)
        return {"t": round(time.time(), 2), "vez": vez, "mao": mao, "mesa": mesa, "marcadores": marc,
                "fichas": f, "pote": p}

    # 3 primeiros minutos: tudo, para achar os bytes que mudam
    fotos, telas = [], []
    fim_aprendizado = time.time() + 180
    while time.time() < fim_aprendizado:
        telas.append(tela())
        fotos.append(foto())
        time.sleep(0.6)
    pilha = np.stack(fotos)
    variaveis = np.nonzero(pilha.min(axis=0) != pilha.max(axis=0))[0]
    print(f"{len(variaveis)} bytes mudaram nos 3 primeiros minutos", flush=True)
    serie = [x[variaveis] for x in fotos]
    np.save(os.path.join(PASTA, "variaveis.npy"), variaveis)

    def salvar():
        np.save(os.path.join(PASTA, "serie.npy"), np.stack(serie))
        with open(os.path.join(PASTA, "telas.json"), "w", encoding="utf-8") as f:
            json.dump(telas, f)

    fim = time.time() + minutos * 60
    ult_salvo = time.time()
    while time.time() < fim:
        t0 = time.time()
        telas.append(tela())
        serie.append(foto()[variaveis])
        if time.time() - ult_salvo > 60:
            salvar()
            ult_salvo = time.time()
            print(time.strftime("%H:%M:%S"), len(serie), "fotos", flush=True)
        time.sleep(max(0.0, 0.8 - (time.time() - t0)))
    salvar()
    print("fim", flush=True)


if __name__ == "__main__":
    main()
