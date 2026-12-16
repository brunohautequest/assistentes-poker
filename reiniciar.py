"""Reinicia o assistente com segurança, para aplicar uma versão nova:
 - espera não ser a sua vez (até 2 minutos), para não sumir a sugestão na hora de jogar;
 - guarda a posição da janelinha (o modo sugerir/jogar sozinho já fica guardado em estado.json);
 - fecha só o assistente desta pasta e abre de novo.

Uso: py -3.12 reiniciar.py"""
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)


def e_sua_vez():
    try:
        import cartas as C
        from discord_tela import achar_janela_discord, capturar
        from mesa import ler_mesa
        jan = achar_janela_discord()
        if not jan:
            return False
        v = C.area_do_jogo(capturar(jan))
        return v is not None and ler_mesa(v, completo=False)["sua_vez"]
    except Exception:
        return False


def guardar_posicao():
    u = ctypes.windll.user32
    u.FindWindowW.restype = ctypes.c_void_p
    h = u.FindWindowW(None, "Assistente Poker Night")
    if h:
        r = wintypes.RECT()
        u.GetWindowRect(ctypes.c_void_p(h), ctypes.byref(r))
        with open(os.path.join(AQUI, "posicao.json"), "w", encoding="utf-8") as f:
            json.dump({"x": r.left, "y": r.top}, f)


def processos_do_assistente():
    saida = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('pyw.exe','pythonw.exe','python.exe','py.exe') "
         "-and $_.CommandLine -like '*assistente.py*' } | ForEach-Object { \"$($_.ProcessId)|$($_.CommandLine)\" }"],
        capture_output=True, text=True).stdout
    pids = []
    for linha in saida.splitlines():
        if "|" in linha:
            pid, cmd = linha.split("|", 1)
            # só o assistente desta pasta (aberto pelo atalho, que roda a partir daqui)
            if "assistente.py" in cmd.lower() and ("--prints" not in cmd.lower()):
                pids.append(int(pid))
    return pids


def main():
    inicio = time.time()
    while e_sua_vez() and time.time() - inicio < 120:
        time.sleep(2)
    guardar_posicao()
    for pid in processos_do_assistente():
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    time.sleep(0.5)
    subprocess.Popen(["pyw", "-3.12", os.path.join(AQUI, "assistente.py")], cwd=AQUI,
                     creationflags=0x00000008)  # DETACHED_PROCESS
    time.sleep(6)
    print("reiniciado; processos:", processos_do_assistente())


if __name__ == "__main__":
    main()
