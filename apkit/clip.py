"""Área de transferência do Windows para imagens (CF_DIB). Fora do Windows devolve False."""
from __future__ import annotations

import io
import os


def copy_image(im) -> bool:
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        out = io.BytesIO()
        im.convert("RGB").save(out, "BMP")
        data = out.getvalue()[14:]  # sem o cabeçalho de ficheiro BMP: fica um DIB
        k, u = ctypes.windll.kernel32, ctypes.windll.user32
        k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        k.GlobalAlloc.restype = ctypes.c_void_p
        k.GlobalLock.argtypes = [ctypes.c_void_p]
        k.GlobalLock.restype = ctypes.c_void_p
        k.GlobalUnlock.argtypes = [ctypes.c_void_p]
        u.OpenClipboard.argtypes = [ctypes.c_void_p]
        u.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
        u.SetClipboardData.restype = ctypes.c_void_p
        k.GlobalFree.argtypes = [ctypes.c_void_p]
        h = k.GlobalAlloc(0x0042, len(data))  # GMEM_MOVEABLE | GMEM_ZEROINIT
        if not h:
            return False
        p = k.GlobalLock(h)
        if not p:
            k.GlobalFree(h)
            return False
        ctypes.memmove(p, data, len(data))
        k.GlobalUnlock(h)
        if not u.OpenClipboard(None):
            k.GlobalFree(h)  # ninguém ficou com o bloco: libertar
            return False
        try:
            u.EmptyClipboard()
            ok = bool(u.SetClipboardData(8, h))  # CF_DIB (em caso de sucesso o Windows passa a ser o dono do bloco)
            if not ok:
                k.GlobalFree(h)
            return ok
        finally:
            u.CloseClipboard()
    except Exception:
        return False
