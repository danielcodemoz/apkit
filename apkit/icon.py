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
SS = 16  # sobreamostragem


def _geometry(size: int) -> dict:
    """Parâmetros do desenho por tamanho (grelha 0–100)."""
    if size <= 24:
        return dict(radius=14, half=44, top=7, tape=False, snap=True)
    if size <= 32:
        return dict(radius=16, half=43, top=8, tape=False, snap=True)
    if size <= 48:
        return dict(radius=18, half=40, top=10, tape=True, snap=True)
    return dict(radius=20, half=38, top=12, tape=True, snap=False)


def make_icon(size: int = 256) -> Image.Image:
    g = _geometry(size)
    S = size * SS
    k = S / 100.0
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def px(v: float) -> float:
        """Em tamanhos pequenos alinha o vértice a meio píxel (arestas nítidas em vez de esborratadas)."""
        if not g["snap"]:
            return v * k
        step = SS / 2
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
    px = im.convert("RGBA").load()
    rows = []
    for y in range(h - 1, -1, -1):
        rows.append(b"".join(struct.pack("BBBB", px[x, y][2], px[x, y][1], px[x, y][0], px[x, y][3]) for x in range(w)))
    pad = ((w + 31) // 32) * 4
    mask = b"\x00" * (pad * h)
    hdr = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, w * h * 4 + len(mask), 0, 0, 0, 0)
    return hdr + b"".join(rows) + mask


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


APP_ID = "APKit.DesktopApp.1"  # AppUserModelID: o Windows agrupa a barra de tarefas pelo APKit (e não pelo Python) e usa o nosso ícone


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


if __name__ == "__main__":  # python -m apkit.icon build/apkit.ico
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "apkit.ico"
    print(save_ico(out))
