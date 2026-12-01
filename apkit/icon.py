"""Ícone da app gerado por código: quadrado arredondado verde-azulado com caixote amarelo."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

TEAL = (15, 118, 110)
TEAL_DARK = (17, 94, 89)
YELLOW = (250, 204, 21)
YELLOW_MID = (234, 179, 8)
YELLOW_DARK = (202, 138, 4)


def make_icon(size: int = 256) -> Image.Image:
    k = 4  # supersampling para bordas suaves
    S = 256 * k
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # fundo com um degradê vertical suave dentro de um quadrado arredondado
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / S
        c = tuple(int(TEAL[i] + (TEAL_DARK[i] - TEAL[i]) * t) for i in range(3)) + (255,)
        gd.line([(0, y), (S, y)], fill=c)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=56 * k, fill=255)
    img.paste(grad, (0, 0), mask)

    def P(*pts):
        return [(x * k, y * k) for x, y in pts]

    top = P((128, 50), (200, 91), (128, 132), (56, 91))
    left = P((56, 91), (128, 132), (128, 214), (56, 173))
    right = P((128, 132), (200, 91), (200, 173), (128, 214))
    d.polygon(left, fill=YELLOW_MID)
    d.polygon(right, fill=YELLOW_DARK)
    d.polygon(top, fill=YELLOW)
    # fita adesiva (faixa que atravessa a face de cima)
    ox, oy = -10, 5.7
    d.polygon(P((92 - ox, 70.5 - oy), (92 + ox, 70.5 + oy), (164 + ox, 111.5 + oy), (164 - ox, 111.5 - oy)), fill=TEAL_DARK)
    # contorno suave
    for poly in (top, left, right):
        d.line(poly + [poly[0]], fill=(120, 70, 0, 120), width=2 * k)
    img = img.resize((size, size), Image.LANCZOS)
    return img


def save_ico(path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    make_icon(256).save(path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    return path


if __name__ == "__main__":  # python -m apkit.icon build/apkit.ico
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "apkit.ico"
    print(save_ico(out))
