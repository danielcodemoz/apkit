"""Ícone do APKit (v0.2.5), desenhado por código: quadrado verde-azulado com uma caixa amarela, em formas grandes e simples.

Feito para ser legível em 16 px na barra de tarefas: sem contornos finos, contraste alto, margem mínima. Cada tamanho é
desenhado de raiz (não é uma redução da versão grande): a caixa é maior e sem fita até 32 px, e os vértices são alinhados à
grelha de pixéis. O `.ico` é escrito à mão com 10 tamanhos reais (16 a 256; BMP de 32 bits até 128 e PNG comprimido a 256)."""
from __future__ import annotations

import struct
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

BG = (7, 82, 78)            # verde-azulado escuro e liso (sem degradê): a caixa amarela destaca-se e lê-se em 16 px
BG_DARK = (8, 84, 79)
TOP = (255, 214, 51)         # face de cima (clara)
LEFT = (245, 176, 0)         # face da esquerda
RIGHT = (214, 128, 0)        # face da direita (mais escura): contraste forte com as outras duas e com o fundo
TAPE = (255, 244, 200)      # fita clara: lê-se como fita-cola sem criar um buraco na caixa

SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
SS = 16  # sobreamostragem (nos tamanhos grandes usa-se metade: o custo cresce com o quadrado e não se nota)


def _geometry(size: int) -> dict:
    """Parâmetros do desenho por tamanho (grelha 0–100)."""
    if size <= 24:
        return dict(radius=14, half=44, top=7, tape=False, snap=True)
    if size <= 32:
        return dict(radius=16, half=43, top=8, tape=False, snap=True)
    if size <= 48:
        return dict(radius=18, half=40, top=10, tape=True, snap=True)
    return dict(radius=20, half=38, top=12, tape=True, snap=False)


_made: dict[int, Image.Image] = {}


def make_icon(size: int = 256) -> Image.Image:
    """Ícone do tamanho pedido (guardado em memória: o arranque pedia os mesmos 20 desenhos várias vezes, ~1,2 s)."""
    im = _made.get(size)
    if im is None:
        im = _made[size] = _draw(size)
    return im.copy()


def _draw(size: int) -> Image.Image:
    g = _geometry(size)
    ss = SS if size <= 64 else SS // 2
    S = size * ss
    k = S / 100.0
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def px(v: float) -> float:
        """Em tamanhos pequenos alinha o vértice a meio píxel (arestas nítidas em vez de esborratadas)."""
        if not g["snap"]:
            return v * k
        step = ss / 2
        return round(v * k / step) * step

    def pts(*p):
        return [(px(x), px(y)) for x, y in p]

    # fundo: quadrado arredondado a toda a largura (margem mínima)
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=g["radius"] * k, fill=BG + (255,))
    cx, h, t = 50, g["half"], g["top"]
    ty = t                        # topo da caixa
    by = 100 - t                  # fundo da caixa
    up = ty + (by - ty) * 0.25    # vértices laterais de cima
    lo = ty + (by - ty) * 0.75    # vértices laterais de baixo
    cy = ty + (by - ty) * 0.5     # centro
    T, R, C, L = (cx, ty), (cx + h, up), (cx, cy), (cx - h, up)
    Lb, B, Rb = (cx - h, lo), (cx, by), (cx + h, lo)
    d.polygon(pts(L, C, B, Lb), fill=LEFT + (255,))
    d.polygon(pts(C, R, Rb, B), fill=RIGHT + (255,))
    d.polygon(pts(T, R, C, L), fill=TOP + (255,))
    if g["tape"]:  # fita larga em cima (só onde há píxeis para ela)
        m1 = ((T[0] + L[0]) / 2, (T[1] + L[1]) / 2)
        m2 = ((R[0] + C[0]) / 2, (R[1] + C[1]) / 2)
        a = ((R[0] - C[0]) * 0.2, (R[1] - C[1]) * 0.2)
        d.polygon(pts((m1[0] - a[0], m1[1] - a[1]), (m1[0] + a[0], m1[1] + a[1]), (m2[0] + a[0], m2[1] + a[1]),
                      (m2[0] - a[0], m2[1] - a[1])), fill=TAPE + (255,))
    return img.resize((size, size), Image.LANCZOS if size >= 64 else Image.BOX)


# -- .ico escrito à mão -----------------------------------------------------------------------
def _dib(im: Image.Image) -> bytes:
    """Imagem BMP de 32 bits (BGRA, de baixo para cima) + máscara AND, como dentro de um .ico clássico."""
    w, h = im.size
    pixels = im.convert("RGBA").tobytes("raw", "BGRA", 0, -1)
    pad = ((w + 31) // 32) * 4
    mask = b"\x00" * (pad * h)
    hdr = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, w * h * 4 + len(mask), 0, 0, 0, 0)
    return hdr + pixels + mask


def _png(im: Image.Image) -> bytes:
    b = BytesIO()
    im.save(b, format="PNG", optimize=True, compress_level=9)
    return b.getvalue()


def ico_bytes(sizes=SIZES) -> bytes:
    imgs = [(s, make_icon(s)) for s in sizes]
    blobs = [(s, _png(i) if s >= 256 else _dib(i)) for s, i in imgs]
    head = struct.pack("<HHH", 0, 1, len(blobs))
    off = 6 + 16 * len(blobs)
    entries, data = b"", b""
    for s, blob in blobs:
        entries += struct.pack("<BBBBHHII", 0 if s >= 256 else s, 0 if s >= 256 else s, 0, 0, 1, 32, len(blob), off + len(data))
        data += blob
    return head + entries + data


def save_ico(path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(ico_bytes())
    return path


def ico_sizes(path: str | Path) -> list[int]:
    """Tamanhos reais dentro de um .ico (para os testes)."""
    b = Path(path).read_bytes()
    n = struct.unpack_from("<H", b, 4)[0]
    return [struct.unpack_from("<B", b, 6 + 16 * i)[0] or 256 for i in range(n)]


APP_ID = "APKit.DesktopApp.2"  # AppUserModelID: o Windows agrupa a barra de tarefas pelo APKit (e não pelo Python) e usa o nosso ícone


def set_app_id() -> bool:
    """Define o AppUserModelID do processo (Windows). Tem de ser antes de criar a primeira janela."""
    import os

    if os.name != "nt":
        return False
    try:
        import ctypes

        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID) == 0
    except Exception:
        return False


# -- ícone da janela ---------------------------------------------------------------------------------------------
# Causa do «ícone azul» da v0.2.5: o CustomTkinter, 200 ms depois de criar cada janela (CTk e CTkToplevel), põe o SEU ícone
# azul («CTk») com `iconbitmap(<ico do CTk>)` se ninguém tiver chamado `iconbitmap(<ficheiro>)` antes. O APKit só chamava
# `iconbitmap(default=...)` aos 250 ms, que só define o ícone-padrão da classe e perde para o ícone que o CTk pôs na janela.
# Correcção: (1) trocar o método do CTk que põe o ícone azul por um que põe o do APKit, em TODAS as janelas (diálogos e guias
# incluídos); (2) a janela principal aplica-o logo à cabeça; (3) além do Tk, envia WM_SETICON (pequeno + grande) ao Windows.
_ico_cache: dict[str, str] = {}
_hicons: list = []  # mantém os HICON vivos enquanto o programa corre


def ico_path() -> str:
    """Caminho do .ico do APKit (escrito em %APPDATA% na 1.ª vez)."""
    if "p" not in _ico_cache:
        from . import paths

        from . import __version__

        import sys
        # A versão instalada e a portátil já incluem os dez tamanhos.
        if getattr(sys, "frozen", False):
            bundled = Path(sys.executable).with_name("APKit.ico")
            if bundled.is_file() and bundled.stat().st_size >= 1000:
                _ico_cache["p"] = str(bundled)
                return str(bundled)
        f = paths.appdata() / ("apkit-%s.ico" % __version__)  # só se escreve uma vez por versão (antes era a cada arranque)
        if not f.exists() or f.stat().st_size < 1000:
            save_ico(f)
        _ico_cache["p"] = str(f)
    return _ico_cache["p"]


def _win_set_icon(win, path: str) -> bool:
    """WM_SETICON pequeno + grande com o tamanho certo para o monitor (DPI). Só Windows."""
    import ctypes
    from ctypes import wintypes

    u = ctypes.windll.user32
    u.GetParent.restype = wintypes.HWND
    u.LoadImageW.restype = wintypes.HANDLE
    u.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    child = win.winfo_id()
    hwnd = u.GetParent(child) or child  # no Tk a janela de topo é o pai do widget interno
    ok = False
    for which, (cx, cy) in ((0, (u.GetSystemMetrics(49), u.GetSystemMetrics(50))), (1, (u.GetSystemMetrics(11), u.GetSystemMetrics(12)))):
        h = u.LoadImageW(None, path, 1, cx, cy, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if h:
            _hicons.append(h)
            u.SendMessageW(hwnd, 0x80, which, h)  # WM_SETICON: ICON_SMALL=0 (barra de título), ICON_BIG=1 (barra de tarefas, Alt+Tab)
            ok = True
    return ok


def apply_window_icon(win) -> bool:
    """Põe o ícone do APKit numa janela (CTk ou CTkToplevel). Usa o `iconbitmap` do CTk (assim o CTk sabe que já foi chamado)."""
    import os

    try:
        path = ico_path()
        win.iconbitmap(path)
    except Exception:
        return False
    if os.name == "nt":
        try:
            _win_set_icon(win, path)
        except Exception:
            pass
    return True


def install_ctk_patch() -> bool:
    """Troca o ícone azul do CustomTkinter pelo do APKit em todas as janelas. Chamar antes de criar a primeira janela."""
    try:
        import customtkinter as ctk
    except Exception:
        return False

    def _mine(self):
        try:
            apply_window_icon(self)
        except Exception:
            pass

    for cls in (ctk.CTk, ctk.CTkToplevel):
        cls._windows_set_titlebar_icon = _mine  # type: ignore[method-assign]
    return True


if __name__ == "__main__":  # python -m apkit.icon build/apkit.ico
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "apkit.ico"
    print(save_ico(out))
