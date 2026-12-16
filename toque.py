"""Toque virtual: simula um toque de tela sensível ao toque num ponto da tela.
Diferente do clique do mouse, não mexe no cursor."""
import ctypes
import time
from ctypes import wintypes

import discord_tela  # noqa: F401  (escala do Windows ajustada: coordenadas em pixels reais)

user32 = ctypes.windll.user32

PT_TOUCH = 2
POINTER_FLAG_INRANGE = 0x00000002
POINTER_FLAG_INCONTACT = 0x00000004
POINTER_FLAG_DOWN = 0x00010000
POINTER_FLAG_UPDATE = 0x00020000
POINTER_FLAG_UP = 0x00040000
TOUCH_MASK_CONTACTAREA = 0x1
TOUCH_MASK_ORIENTATION = 0x2
TOUCH_MASK_PRESSURE = 0x4
TOUCH_FEEDBACK_NONE = 0x3


class POINTER_INFO(ctypes.Structure):
    _fields_ = [("pointerType", wintypes.DWORD), ("pointerId", ctypes.c_uint32),
                ("frameId", ctypes.c_uint32), ("pointerFlags", ctypes.c_uint32),
                ("sourceDevice", wintypes.HANDLE), ("hwndTarget", wintypes.HWND),
                ("ptPixelLocation", wintypes.POINT), ("ptHimetricLocation", wintypes.POINT),
                ("ptPixelLocationRaw", wintypes.POINT), ("ptHimetricLocationRaw", wintypes.POINT),
                ("dwTime", wintypes.DWORD), ("historyCount", ctypes.c_uint32),
                ("InputData", ctypes.c_int32), ("dwKeyStates", wintypes.DWORD),
                ("PerformanceCount", ctypes.c_uint64), ("ButtonChangeType", ctypes.c_int)]


class POINTER_TOUCH_INFO(ctypes.Structure):
    _fields_ = [("pointerInfo", POINTER_INFO), ("touchFlags", ctypes.c_uint32),
                ("touchMask", ctypes.c_uint32), ("rcContact", wintypes.RECT),
                ("rcContactRaw", wintypes.RECT), ("orientation", ctypes.c_uint32),
                ("pressure", ctypes.c_uint32)]


user32.InitializeTouchInjection.argtypes = [ctypes.c_uint32, wintypes.DWORD]
user32.InitializeTouchInjection.restype = wintypes.BOOL
user32.InjectTouchInput.argtypes = [ctypes.c_uint32, ctypes.POINTER(POINTER_TOUCH_INFO)]
user32.InjectTouchInput.restype = wintypes.BOOL

_iniciado = False


def _iniciar():
    global _iniciado
    if not _iniciado:
        if not user32.InitializeTouchInjection(1, TOUCH_FEEDBACK_NONE):
            raise OSError(f"InitializeTouchInjection falhou (erro {ctypes.GetLastError()})")
        _iniciado = True


def _contato(x, y, flags):
    t = POINTER_TOUCH_INFO()
    t.pointerInfo.pointerType = PT_TOUCH
    t.pointerInfo.pointerId = 0
    t.pointerInfo.pointerFlags = flags
    t.pointerInfo.ptPixelLocation = wintypes.POINT(x, y)
    t.touchMask = TOUCH_MASK_CONTACTAREA | TOUCH_MASK_ORIENTATION | TOUCH_MASK_PRESSURE
    t.rcContact = wintypes.RECT(x - 2, y - 2, x + 2, y + 2)
    t.orientation = 90
    t.pressure = 32000
    return t


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("_tamanho", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _devolver_cursor(onde):
    """O Windows esconde o cursor e o leva para o ponto tocado: devolve para onde estava e
    faz reaparecer (um 'movimento' de 0 pixel do mouse)."""
    user32.SetCursorPos(onde.x, onde.y)
    for dx in (1, -1):  # 1 pixel pra lá e pra cá: o Windows entende como mouse e mostra o cursor
        mov = _INPUT()
        mov.type = 0  # INPUT_MOUSE
        mov.mi = _MOUSEINPUT(dx, 0, 0, 0x0001, 0, 0)  # MOUSEEVENTF_MOVE (relativo)
        user32.SendInput(1, ctypes.byref(mov), ctypes.sizeof(_INPUT))
    user32.SetCursorPos(onde.x, onde.y)


def tocar(x, y):
    """Toca no ponto (x, y) da tela (pixels). Devolve True se o Windows aceitou o toque.
    O cursor do mouse volta para onde estava logo em seguida."""
    _iniciar()
    onde = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(onde))
    try:
        baixo = _contato(x, y, POINTER_FLAG_DOWN | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT)
        if not user32.InjectTouchInput(1, ctypes.byref(baixo)):
            return False
        time.sleep(0.05)
        segura = _contato(x, y, POINTER_FLAG_UPDATE | POINTER_FLAG_INRANGE | POINTER_FLAG_INCONTACT)
        user32.InjectTouchInput(1, ctypes.byref(segura))
        time.sleep(0.05)
        cima = _contato(x, y, POINTER_FLAG_UP)
        return bool(user32.InjectTouchInput(1, ctypes.byref(cima)))
    finally:
        time.sleep(0.03)
        _devolver_cursor(onde)
