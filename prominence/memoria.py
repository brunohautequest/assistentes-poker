"""Leitura (só leitura) da memória do Prominence Poker, para achar onde ele guarda números públicos da
mesa: fichas de cada jogador, pote, quem está sentado e quem desistiu. Não escreve nada no jogo.

Não procura nem lê as cartas fechadas dos adversários: isso seria trapaça contra as outras pessoas.

Uso (desenvolvimento):
  py -3.12 prominence/memoria.py procurar 30550      -> guarda os endereços com esse número
  py -3.12 prominence/memoria.py refinar 29850       -> dos guardados, fica com os que agora valem isso
  py -3.12 prominence/memoria.py mostrar             -> mostra os endereços que sobraram e o valor atual"""
import ctypes
import json
import os
import sys
from ctypes import wintypes

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
ARQ_CANDIDATOS = os.path.join(AQUI, "memoria_candidatos.json")
NOME_PROCESSO = "Prominence-Win64-Shipping.exe"

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
MEM_COMMIT = 0x1000
PAGE_READWRITE = 0x04
PAGE_WRITECOPY = 0x08
PAGE_EXECUTE_READWRITE = 0x40
PAGE_GUARD = 0x100

k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                ("AllocationProtect", wintypes.DWORD), ("PartitionId", wintypes.WORD),
                ("RegionSize", ctypes.c_size_t), ("State", wintypes.DWORD), ("Protect", wintypes.DWORD),
                ("Type", wintypes.DWORD)]


k32.OpenProcess.restype = wintypes.HANDLE
k32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
k32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                  ctypes.POINTER(ctypes.c_size_t)]


def pid_do_jogo():
    import subprocess
    saida = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {NOME_PROCESSO}", "/FO", "CSV", "/NH"],
                           capture_output=True, text=True).stdout
    for linha in saida.splitlines():
        partes = [p.strip('"') for p in linha.split('","')]
        if len(partes) > 1 and partes[0].lower() == NOME_PROCESSO.lower():
            return int(partes[1])
    return None


def abrir():
    pid = pid_do_jogo()
    if not pid:
        raise SystemExit("O Prominence Poker não está aberto.")
    h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not h:
        raise SystemExit(f"Não consegui abrir o processo para leitura (erro {ctypes.get_last_error()}).")
    return h


def regioes(h):
    """Regiões de memória graváveis do jogo (onde ficam os dados que mudam durante a partida)."""
    end = 0
    mbi = MBI()
    while k32.VirtualQueryEx(h, ctypes.c_void_p(end), ctypes.byref(mbi), ctypes.sizeof(mbi)):
        base, tam = mbi.BaseAddress or 0, mbi.RegionSize
        if (mbi.State == MEM_COMMIT and not (mbi.Protect & PAGE_GUARD)
                and mbi.Protect & (PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READWRITE)):
            yield base, tam
        end = base + tam
        if end >= 0x7FFFFFFFFFFF:
            break


def ler(h, endereco, tamanho):
    buf = (ctypes.c_char * tamanho)()
    lidos = ctypes.c_size_t()
    if not k32.ReadProcessMemory(h, ctypes.c_void_p(endereco), buf, tamanho, ctypes.byref(lidos)):
        return None
    return bytes(buf[:lidos.value])


TIPOS = {"i32": np.int32, "i64": np.int64, "f32": np.float32, "f64": np.float64}


def procurar(valor):
    h = abrir()
    achados = []
    total = 0
    for base, tam in regioes(h):
        for ini in range(0, tam, 64 << 20):
            pedaco = ler(h, base + ini, min(64 << 20, tam - ini))
            if not pedaco:
                continue
            total += len(pedaco)
            for nome, tipo in TIPOS.items():
                larg = np.dtype(tipo).itemsize
                n = len(pedaco) // larg
                arr = np.frombuffer(pedaco[:n * larg], dtype=tipo)
                idx = np.nonzero(arr == tipo(valor))[0]
                achados += [(base + ini + int(i) * larg, nome) for i in idx[:200000]]
    with open(ARQ_CANDIDATOS, "w", encoding="utf-8") as f:
        json.dump(achados, f)
    print(f"li {total / 2**30:.2f} GB; {len(achados)} lugares com {valor}:",
          {t: sum(1 for _, x in achados if x == t) for t in TIPOS})


def procurar_faixa(lo, hi):
    """Lugares com número entre lo e hi (a tela arredonda: "29.51K" pode ser de 29.505 a 29.515)."""
    h = abrir()
    achados = []
    for base, tam in regioes(h):
        for ini in range(0, tam, 64 << 20):
            pedaco = ler(h, base + ini, min(64 << 20, tam - ini))
            if not pedaco:
                continue
            for nome in ("i32", "i64", "f32", "f64"):
                tipo = TIPOS[nome]
                larg = np.dtype(tipo).itemsize
                n = len(pedaco) // larg
                arr = np.frombuffer(pedaco[:n * larg], dtype=tipo)
                idx = np.nonzero((arr >= lo) & (arr <= hi))[0]
                achados += [(base + ini + int(i) * larg, nome) for i in idx[:500000]]
    with open(ARQ_CANDIDATOS, "w", encoding="utf-8") as f:
        json.dump(achados, f)
    print(f"{len(achados)} lugares entre {lo} e {hi}:", {t: sum(1 for _, x in achados if x == t) for t in TIPOS})
    return len(achados)


def refinar_faixa(lo, hi):
    h = abrir()
    with open(ARQ_CANDIDATOS, encoding="utf-8") as f:
        achados = json.load(f)
    ficam = []
    for e, t in achados:
        v = valor_em(h, e, t)
        if v is not None and lo <= v <= hi:
            ficam.append((e, t))
    with open(ARQ_CANDIDATOS, "w", encoding="utf-8") as f:
        json.dump(ficam, f)
    print(f"{len(achados)} -> {len(ficam)} lugares entre {lo} e {hi}")
    return len(ficam)


def faixa_da_tela(v):
    """Valor lido na tela -> faixa possível do valor de verdade (com K a tela mostra de 10 em 10)."""
    return (v - 10, v + 10) if v >= 10000 else (v, v)


def valor_em(h, endereco, nome):
    tipo = TIPOS[nome]
    b = ler(h, endereco, np.dtype(tipo).itemsize)
    return None if not b else np.frombuffer(b, dtype=tipo)[0].item()


def refinar(valor):
    h = abrir()
    with open(ARQ_CANDIDATOS, encoding="utf-8") as f:
        achados = json.load(f)
    ficam = [(e, t) for e, t in achados if valor_em(h, e, t) == valor]
    with open(ARQ_CANDIDATOS, "w", encoding="utf-8") as f:
        json.dump(ficam, f)
    print(f"{len(achados)} -> {len(ficam)} lugares com {valor}")


def mostrar():
    h = abrir()
    with open(ARQ_CANDIDATOS, encoding="utf-8") as f:
        achados = json.load(f)
    for e, t in achados[:40]:
        print(hex(e), t, valor_em(h, e, t))
    print(f"({len(achados)} no total)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "mostrar"
    if cmd == "procurar":
        procurar(float(sys.argv[2]) if "." in sys.argv[2] else int(sys.argv[2]))
    elif cmd == "refinar":
        refinar(float(sys.argv[2]) if "." in sys.argv[2] else int(sys.argv[2]))
    else:
        mostrar()
