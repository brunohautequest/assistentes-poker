"""Leitura (só leitura) dos objetos do Unreal Engine 4.27 dentro do Prominence Poker, pelos nomes.

O motor guarda o nome de cada objeto e de cada campo (ex.: um jogador com o campo de fichas). Achando a
tabela de nomes (GNames) e a lista de objetos (GObjects), dá para ler os dados da mesa pelo nome do
campo, sem depender da tela. Não escreve nada no jogo e não lê as cartas fechadas dos adversários."""
import ctypes
import re
import struct
from ctypes import wintypes

import memoria as MEM

k32 = MEM.k32
psapi = ctypes.WinDLL("psapi", use_last_error=True)


class MODULEINFO(ctypes.Structure):
    _fields_ = [("lpBaseOfDll", ctypes.c_void_p), ("SizeOfImage", wintypes.DWORD), ("EntryPoint", ctypes.c_void_p)]


psapi.EnumProcessModulesEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.HMODULE), wintypes.DWORD,
                                       ctypes.POINTER(wintypes.DWORD), wintypes.DWORD]
psapi.GetModuleInformation.argtypes = [wintypes.HANDLE, wintypes.HMODULE, ctypes.POINTER(MODULEINFO), wintypes.DWORD]

# deslocamentos do UE 4.27 (jogo "cozido", sem editor)
UOBJ_CLASS, UOBJ_NAME, UOBJ_OUTER = 0x10, 0x18, 0x20
USTRUCT_SUPER, USTRUCT_CHILDPROPS, USTRUCT_SIZE = 0x40, 0x50, 0x58
FFIELD_CLASS, FFIELD_NEXT, FFIELD_NAME = 0x08, 0x20, 0x28
FPROP_ARRAYDIM, FPROP_ELEMSIZE, FPROP_OFFSET = 0x38, 0x3C, 0x4C
ITEM_TAM = 24          # FUObjectItem
POR_CHUNK = 64 * 1024  # objetos por bloco


class Unreal:
    def __init__(self):
        self.h = MEM.abrir()
        self.base, self.tam = self._modulo()
        self._nomes = {}
        self.gnames = None
        self.gobjects = None

    # ---------- leitura básica ----------
    def ler(self, end, n):
        return MEM.ler(self.h, end, n) if end else None

    def u64(self, end):
        b = self.ler(end, 8)
        return struct.unpack("<Q", b)[0] if b and len(b) == 8 else 0

    def i32(self, end):
        b = self.ler(end, 4)
        return struct.unpack("<i", b)[0] if b and len(b) == 4 else None

    def _modulo(self):
        mods = (wintypes.HMODULE * 1024)()
        precisa = wintypes.DWORD()
        psapi.EnumProcessModulesEx(self.h, mods, ctypes.sizeof(mods), ctypes.byref(precisa), 0x03)
        info = MODULEINFO()
        psapi.GetModuleInformation(self.h, mods[0], ctypes.byref(info), ctypes.sizeof(info))
        return info.lpBaseOfDll, info.SizeOfImage

    def _imagem(self):
        """Cópia da imagem do executável na memória (para achar os ponteiros globais)."""
        partes, passo = [], 1 << 20
        for ini in range(0, self.tam, passo):
            b = self.ler(self.base + ini, min(passo, self.tam - ini))
            partes.append(b if b else b"\0" * min(passo, self.tam - ini))
        return b"".join(partes)

    # ---------- GNames ----------
    def achar_gnames(self):
        """O primeiro bloco de nomes começa com "None" e depois "ByteProperty"."""
        padrao = re.compile(rb"..None..ByteProperty", re.S)
        bloco = None
        for base, tam in MEM.regioes(self.h):
            for ini in range(0, tam, 64 << 20):
                b = self.ler(base + ini, min(64 << 20, tam - ini))
                if not b:
                    continue
                m = padrao.search(b)
                if m:
                    bloco = base + ini + m.start()
                    break
            if bloco:
                break
        if not bloco:
            raise RuntimeError("não achei o primeiro bloco de nomes")
        img = self._imagem()
        alvo = struct.pack("<Q", bloco)
        i = img.find(alvo)
        while i >= 0 and i % 8:
            i = img.find(alvo, i + 1)
        if i < 0:
            raise RuntimeError("não achei o ponteiro para o bloco de nomes")
        self.gnames = self.base + i - 0x10   # FNamePool: lock(8) + bloco atual(4) + cursor(4) + Blocks[]
        return self.gnames

    def nome(self, indice):
        if indice in self._nomes:
            return self._nomes[indice]
        bloco, desloc = indice >> 16, (indice & 0xFFFF) * 2
        ptr = self.u64(self.gnames + 0x10 + bloco * 8)
        cab = self.ler(ptr + desloc, 2) if ptr else None
        if not cab:
            return None
        h = struct.unpack("<H", cab)[0]
        largo, tam = h & 1, h >> 6
        b = self.ler(ptr + desloc + 2, tam * (2 if largo else 1))
        if b is None:
            return None
        s = b.decode("utf-16-le" if largo else "latin-1", "replace")
        self._nomes[indice] = s
        return s

    def fname(self, end):
        b = self.ler(end, 8)
        if not b:
            return None
        idx, num = struct.unpack("<II", b)
        s = self.nome(idx)
        return s if s is None or num == 0 else f"{s}_{num - 1}"

    # ---------- GObjects ----------
    def achar_gobjects(self):
        """TUObjectArray: Objects**, PreAllocated*, MaxElements, NumElements, MaxChunks, NumChunks.
        O primeiro objeto é o pacote "/Script/CoreUObject"."""
        import numpy as np
        img = self._imagem()
        n = (len(img) // 32) * 32
        a = np.frombuffer(img[:n], dtype=np.int32)
        k = np.arange(0, len(a) - 8, 2)            # começo de cada possível estrutura (8 em 8 bytes)
        maxel, numel, maxch, numch = a[k + 4], a[k + 5], a[k + 6], a[k + 7]
        ok = ((numel > 0) & (numel <= maxel) & (maxel <= 4_000_000) & (numch > 0) & (numch <= maxch)
              & (maxch <= 128) & (numch == (numel + POR_CHUNK - 1) // POR_CHUNK))
        for kk in k[ok]:
            i = int(kk) * 4
            objetos = struct.unpack_from("<Q", img, i)[0]
            if not objetos:
                continue
            chunk0 = self.u64(objetos)
            obj0 = self.u64(chunk0) if chunk0 else 0
            if obj0 and self.fname(obj0 + UOBJ_NAME) == "/Script/CoreUObject":
                self.gobjects = self.base + i
                self.num_objetos = int(numel[list(k).index(kk)]) if False else struct.unpack_from("<i", img, i + 20)[0]
                return self.gobjects
        raise RuntimeError("não achei a lista de objetos")

    def objeto(self, indice):
        objetos = self.u64(self.gobjects)
        chunk = self.u64(objetos + (indice // POR_CHUNK) * 8)
        return self.u64(chunk + (indice % POR_CHUNK) * ITEM_TAM) if chunk else 0

    def todos(self):
        num = self.i32(self.gobjects + 20) or 0
        for i in range(num):
            o = self.objeto(i)
            if o:
                yield o

    def classe(self, obj):
        return self.u64(obj + UOBJ_CLASS)

    def nome_obj(self, obj):
        return self.fname(obj + UOBJ_NAME)

    def nome_completo(self, obj):
        partes = []
        o = obj
        for _ in range(8):
            if not o:
                break
            partes.append(self.nome_obj(o) or "?")
            o = self.u64(o + UOBJ_OUTER)
        return ".".join(reversed(partes))

    # ---------- campos de uma classe ----------
    def campos(self, classe):
        """[(nome, tipo, deslocamento, tamanho)] da classe e das classes-mãe."""
        saida = []
        c = classe
        for _ in range(20):
            if not c:
                break
            f = self.u64(c + USTRUCT_CHILDPROPS)
            for _ in range(2000):
                if not f:
                    break
                nome = self.fname(f + FFIELD_NAME)
                tipo = self.fname(self.u64(f + FFIELD_CLASS)) if self.u64(f + FFIELD_CLASS) else "?"
                saida.append((nome, tipo, self.i32(f + FPROP_OFFSET), self.i32(f + FPROP_ELEMSIZE),
                              self.nome_obj(c)))
                f = self.u64(f + FFIELD_NEXT)
            c = self.u64(c + USTRUCT_SUPER)
        return saida
