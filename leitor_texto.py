"""Leitura de texto na tela usando o OCR que já vem no Windows."""
import asyncio
import re

from PIL import Image, ImageOps
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

_motor = OcrEngine.try_create_from_language(Language("en-US"))
_loop = asyncio.new_event_loop()


async def _ler(img):
    bgra = img.convert("RGBA").tobytes("raw", "BGRA")
    w = DataWriter()
    w.write_bytes(bgra)
    bmp = SoftwareBitmap.create_copy_from_buffer(w.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                 img.width, img.height)
    res = await _motor.recognize_async(bmp)
    return res.text


async def _ler_linhas(img):
    bgra = img.convert("RGBA").tobytes("raw", "BGRA")
    w = DataWriter()
    w.write_bytes(bgra)
    bmp = SoftwareBitmap.create_copy_from_buffer(w.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                 img.width, img.height)
    res = await _motor.recognize_async(bmp)
    linhas = []
    for ln in res.lines:
        palavras = []
        for p in ln.words:
            r = p.bounding_rect
            palavras.append((p.text, (r.x, r.y, r.x + r.width, r.y + r.height)))
        linhas.append(palavras)
    return linhas


def ler_linhas(img):
    """Lê a imagem inteira. Devolve uma lista de linhas; cada linha é [(palavra, (x0,y0,x1,y1)), ...]."""
    return _loop.run_until_complete(_ler_linhas(img))


def ler_texto(img, escala=3, texto_claro=True, so_branco=False):
    """Lê o texto de um recorte. texto_claro=True quando a letra é clara sobre fundo escuro.
    so_branco=True considera só pixels brancos como letra (ignora contornos coloridos)."""
    if so_branco:
        import numpy as np
        a = np.asarray(img.convert("RGB")).min(axis=2)
        g = Image.fromarray(np.where(a > 170, 0, 255).astype("uint8"))
    else:
        g = img.convert("L")
        if texto_claro:
            g = ImageOps.invert(g)
        g = ImageOps.autocontrast(g)
    g = g.resize((g.width * escala, g.height * escala), Image.LANCZOS)
    borda = ImageOps.expand(g, border=20, fill=255)
    return _loop.run_until_complete(_ler(borda.convert("RGB")))


def ler_numero_claro(img, limiar=150, escala=2):
    """Lê um número escrito em branco sobre fundo escuro (ex.: a caixa '$506' do painel de aumento).
    Pixels mais claros que 'limiar' viram letra preta sobre fundo branco. Devolve int ou None."""
    import numpy as np
    a = np.asarray(img.convert("RGB")).min(axis=2)
    g = Image.fromarray(np.where(a > limiar, 0, 255).astype("uint8"))
    g = g.resize((g.width * escala, g.height * escala), Image.LANCZOS)
    txt = _loop.run_until_complete(_ler(ImageOps.expand(g, border=30, fill=255).convert("RGB")))
    txt = re.sub(r"^\s*[S$]\s*(?=[0-9OoIl])", "", txt.replace(" ", ""))  # o "$" às vezes vira "S"
    m = re.search(r"([0-9OoIlS][0-9OoIlS.,]*)", txt)
    if not m:
        return None
    d = re.sub(r"[^0-9]", "", m.group(1).replace("O", "0").replace("o", "0").replace("I", "1")
               .replace("l", "1").replace("S", "5"))
    return int(d) if d else None


def ler_valor(img, **kw):
    """Lê um valor em dólar tipo '$1,250' e devolve o número (int) ou None."""
    txt = ler_texto(img, **kw)
    # O número que vem logo depois do "$" tem prioridade (ao lado do pote há um ícone de fichas
    # que às vezes é lido como "OQ" ou "oo")
    m = re.search(r"\$\s*([0-9OoIl][0-9OoIl.,]*)", txt)
    if m:
        d = re.sub(r"[^0-9]", "", m.group(1).replace("O", "0").replace("o", "0")
                   .replace("I", "1").replace("l", "1"))
        if d:
            return int(d)
    txt = re.sub(r"^\s*[Ss](?=\s*[0-9OoIl])", "$", txt)  # "S0" / "so" no começo = "$0"
    txt = txt.replace("O", "0").replace("o", "0").replace("S", "5").replace("l", "1").replace("I", "1")
    m = re.search(r"\$?\s*([0-9][0-9.,\s]*)", txt)
    if not m:
        return None
    digitos = re.sub(r"[^0-9]", "", m.group(1))
    return int(digitos) if digitos else None
