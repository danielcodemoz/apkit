"""Ícones desenhados por código (PIL), num único estilo de traço fino arredondado.

`icon("play", "text")` devolve um CTkImage na cor do tema actual. Nenhum ficheiro externo.
"""
from __future__ import annotations

import math

import customtkinter as ctk
from PIL import Image, ImageDraw

from . import theme as th

SS = 4  # supersampling

_cache: dict = {}


def clear_cache() -> None:
    """Mantida por compatibilidade: os ícones vivos são repintados por refresh(), não esquecidos."""
    refresh()


def _color(role: str) -> str:
    if role.startswith("#"):
        return role
    m = {
        "text": th.TEXT, "muted": th.MUTED, "faint": th.FAINT, "accent": th.accent(), "ok": th.OK, "warn": th.WARN,
        "err": th.ERR, "white": th.WHITE, "on_accent": th.on_accent(), "star": th.STAR,
    }
    return th.pick(m.get(role, th.TEXT))


class _P:
    """Pincel em coordenadas de uma grelha 24x24."""

    def __init__(self, size: int, col: str, w: float = 1.8):
        self.S = size * SS
        self.k = self.S / 24.0
        self.col = col
        self.w = max(int(round(w * self.k)), 2)
        self.im = Image.new("RGBA", (self.S, self.S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def pt(self, x, y):
        return (x * self.k, y * self.k)

    def line(self, *pts, w=None):
        P = [self.pt(*p) for p in pts]
        w = int(w) if w else self.w
        self.d.line(P, fill=self.col, width=w, joint="curve")
        r = w / 2
        for x, y in (P[0], P[-1]):  # extremidades redondas
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=self.col)

    def rect(self, x1, y1, x2, y2, r=2.5, fill=False, w=None):
        a, b = self.pt(x1, y1), self.pt(x2, y2)
        if fill:
            self.d.rounded_rectangle([a, b], radius=r * self.k, fill=self.col)
        else:
            self.d.rounded_rectangle([a, b], radius=r * self.k, outline=self.col, width=int(w or self.w))

    def circle(self, cx, cy, r, fill=False, w=None):
        a, b = self.pt(cx - r, cy - r), self.pt(cx + r, cy + r)
        if fill:
            self.d.ellipse([a, b], fill=self.col)
        else:
            self.d.ellipse([a, b], outline=self.col, width=int(w or self.w))

    def arc(self, cx, cy, r, a0, a1, w=None):
        a, b = self.pt(cx - r, cy - r), self.pt(cx + r, cy + r)
        self.d.arc([a, b], a0, a1, fill=self.col, width=int(w or self.w))

    def poly(self, *pts, fill=True):
        P = [self.pt(*p) for p in pts]
        if fill:
            self.d.polygon(P, fill=self.col)
        else:
            self.d.line(P + [P[0]], fill=self.col, width=self.w, joint="curve")

    def erase_circle(self, cx, cy, r):
        a, b = self.pt(cx - r, cy - r), self.pt(cx + r, cy + r)
        self.d.ellipse([a, b], fill=(0, 0, 0, 0))

    def done(self, size: int) -> Image.Image:
        return self.im.resize((size, size), Image.LANCZOS)


def _star(p: _P, fill: bool):
    pts = []
    for i in range(10):
        r = 10 if i % 2 == 0 else 4.3
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((12 + r * math.cos(a), 12.6 + r * math.sin(a)))
    p.poly(*pts, fill=fill)


def _draw(name: str, p: _P) -> None:
    if name == "apps":
        for x, y in ((3.5, 3.5), (13.5, 3.5), (3.5, 13.5), (13.5, 13.5)):
            p.rect(x, y, x + 7, y + 7, 2)
    elif name == "phone":
        p.rect(6.5, 2.5, 17.5, 21.5, 3)
        p.line((10.5, 18.5), (13.5, 18.5))
    elif name == "device":
        p.rect(7, 2.5, 17, 21.5, 2.8)
        p.line((10.5, 18.5), (13.5, 18.5))
        p.circle(12, 6, 0.6, fill=True)
    elif name == "alert":
        p.poly((12, 3.5), (21, 19.5), (3, 19.5), fill=False)
        p.line((12, 9.5), (12, 14))
        p.circle(12, 16.9, 0.7, fill=True)
    elif name == "folder":
        p.poly((3, 6.5), (9, 6.5), (11, 9), (21, 9), (21, 19), (3, 19), fill=False)
    elif name == "folder_open":
        p.poly((3, 6.5), (9, 6.5), (11, 9), (19, 9), (19, 11), (3, 11), fill=False)
        p.poly((3, 11), (22, 11), (19.5, 19), (3, 19), fill=False)
    elif name == "settings":
        for i in range(8):
            a = i * math.pi / 4
            p.line((12 + 6.2 * math.cos(a), 12 + 6.2 * math.sin(a)), (12 + 9 * math.cos(a), 12 + 9 * math.sin(a)), w=3.2 * p.k)
        p.circle(12, 12, 6.2, w=2.0 * p.k)
        p.circle(12, 12, 2.4, w=1.6 * p.k)
    elif name == "help":
        p.circle(12, 12, 9.2)
        p.arc(12, 9.7, 3.0, 180, 400, w=1.8 * p.k)
        p.line((12, 12.7), (12, 14.2))
        p.circle(12, 17.1, 0.75, fill=True)
    elif name == "info":
        p.circle(12, 12, 9.2)
        p.line((12, 11), (12, 16.5))
        p.circle(12, 7.6, 0.8, fill=True)
    elif name == "play":
        p.poly((8, 5), (19, 12), (8, 19))
    elif name == "stop":
        p.rect(6.5, 6.5, 17.5, 17.5, 2.5, fill=True)
    elif name == "pause":
        p.rect(7, 5.5, 10.5, 18.5, 1.2, fill=True)
        p.rect(13.5, 5.5, 17, 18.5, 1.2, fill=True)
    elif name == "record":
        p.circle(12, 12, 6.5, fill=True)
        p.circle(12, 12, 9.4, w=1.6 * p.k)
    elif name == "refresh":
        p.arc(12, 12, 7.6, 40, 330)
        p.poly((17.8, 2.8), (19.3, 9.6), (12.6, 8.2))
    elif name == "rotate":
        p.rect(4.5, 9.5, 14.5, 19.5, 2.2)
        p.arc(13, 11, 8, 280, 20)
        p.poly((20.6, 5.2), (21.4, 11.5), (15.4, 9.3))
    elif name == "camera":
        p.rect(2.8, 7, 21.2, 19.5, 3)
        p.poly((8.5, 7), (9.6, 4.3), (14.4, 4.3), (15.5, 7), fill=False)
        p.circle(12, 13.2, 3.6)
    elif name == "install":
        p.line((12, 3.5), (12, 14.5))
        p.line((7.5, 10.5), (12, 15), (16.5, 10.5))
        p.line((4, 19.5), (20, 19.5))
    elif name == "upload":
        p.line((12, 15), (12, 4))
        p.line((7.5, 8), (12, 3.5), (16.5, 8))
        p.line((4, 19.5), (20, 19.5))
    elif name == "download":
        p.line((12, 3.5), (12, 14.5))
        p.line((7.5, 10.5), (12, 15), (16.5, 10.5))
        p.line((5, 19.5), (19, 19.5))
    elif name == "trash":
        p.line((4, 6.5), (20, 6.5))
        p.line((9.5, 6.5), (9.5, 4), (14.5, 4), (14.5, 6.5))
        p.poly((6, 6.5), (7, 20), (17, 20), (18, 6.5), fill=False)
        p.line((10.2, 10.5), (10.2, 16))
        p.line((13.8, 10.5), (13.8, 16))
    elif name == "more":
        for x in (5.5, 12, 18.5):
            p.circle(x, 12, 1.7, fill=True)
    elif name == "star":
        _star(p, False)
    elif name == "star_fill":
        _star(p, True)
    elif name == "plus":
        p.line((12, 5), (12, 19))
        p.line((5, 12), (19, 12))
    elif name == "x":
        p.line((6, 6), (18, 18))
        p.line((18, 6), (6, 18))
    elif name == "check":
        p.line((5, 12.5), (10, 17.5), (19, 7))
    elif name == "copy":
        p.rect(8.5, 8.5, 19.5, 19.5, 2.5)
        p.line((15.5, 5.5), (6.5, 5.5), (5.5, 6.5), (5.5, 15.5))
    elif name == "file":
        p.poly((6, 3.5), (14, 3.5), (19, 8.5), (19, 20.5), (6, 20.5), fill=False)
        p.line((14, 3.5), (14, 8.5), (19, 8.5))
        p.line((9, 13), (16, 13))
        p.line((9, 16.5), (16, 16.5))
    elif name == "image":
        p.rect(3.5, 4.5, 20.5, 19.5, 2.5)
        p.circle(9, 10, 1.7, fill=True)
        p.line((4.5, 17.5), (10, 12.5), (14, 16), (16.5, 13.8), (19.5, 17))
    elif name == "search":
        p.circle(10.5, 10.5, 6.3)
        p.line((15.2, 15.2), (20, 20))
    elif name == "wifi":
        p.arc(12, 18, 12, 232, 308)
        p.arc(12, 18, 7.6, 230, 310)
        p.arc(12, 18, 3.2, 225, 315)
        p.circle(12, 18.2, 1.1, fill=True)
    elif name == "signal":
        for i, h in enumerate((5, 9, 13, 17)):
            x = 4.5 + i * 4.4
            p.rect(x, 20 - h, x + 2.6, 20, 1, fill=True)
    elif name == "plane":
        p.poly((12, 2.8), (14, 9.5), (21.5, 14), (21.5, 16), (14, 13.5), (13.3, 19), (16, 20.8), (16, 22), (12, 21),
               (8, 22), (8, 20.8), (10.7, 19), (10, 13.5), (2.5, 16), (2.5, 14), (10, 9.5), fill=False)
    elif name == "moon":
        p.circle(12, 12, 8.5, fill=True)
        p.erase_circle(16.5, 8.6, 7.4)
    elif name == "sun":
        p.circle(12, 12, 4.2)
        for i in range(8):
            a = i * math.pi / 4
            p.line((12 + 7 * math.cos(a), 12 + 7 * math.sin(a)), (12 + 9.6 * math.cos(a), 12 + 9.6 * math.sin(a)))
    elif name == "shield":
        p.poly((12, 3), (20, 6), (20, 12), (12, 21), (4, 12), (4, 6), fill=False)
        p.line((8.5, 11.8), (11, 14.3), (15.8, 9))
    elif name == "globe":
        p.circle(12, 12, 9)
        p.line((3, 12), (21, 12))
        p.d.ellipse([p.pt(7.5, 3), p.pt(16.5, 21)], outline=p.col, width=p.w)
    elif name == "bolt":
        p.poly((13.5, 2.5), (5.5, 13.5), (11.5, 13.5), (10, 21.5), (18.5, 10), (12.5, 10), fill=False)
    elif name == "link":
        p.rect(3, 9, 12.5, 15, 3)
        p.rect(11.5, 9, 21, 15, 3)
        p.line((9, 12), (15, 12))
    elif name == "external":
        p.rect(4, 7, 17, 20, 2.5)
        p.line((11, 13), (20, 4))
        p.line((14, 4), (20, 4), (20, 10))
    elif name == "terminal":
        p.rect(3, 4.5, 21, 19.5, 3)
        p.line((7, 9.5), (10.5, 12), (7, 14.5))
        p.line((12.5, 15), (17, 15))
    elif name == "back":
        p.poly((17, 5), (7, 12), (17, 19))
    elif name == "home":
        p.circle(12, 12, 7.2)
    elif name == "recents":
        p.rect(5.5, 5.5, 18.5, 18.5, 2.5)
    elif name == "power":
        p.arc(12, 13, 7.6, -50, 230)
        p.line((12, 3.5), (12, 12))
    elif name == "volume_up":
        p.poly((4, 9.5), (8, 9.5), (13, 5.5), (13, 18.5), (8, 14.5), (4, 14.5), fill=False)
        p.arc(13, 12, 4.4, -50, 50)
        p.arc(13, 12, 8, -50, 50)
    elif name == "volume_down":
        p.poly((4, 9.5), (8, 9.5), (13, 5.5), (13, 18.5), (8, 14.5), (4, 14.5), fill=False)
        p.arc(13, 12, 4.4, -50, 50)
    elif name == "fullscreen":
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            cx, cy = 12 + sx * 8, 12 + sy * 8
            p.line((cx - sx * 5, cy), (cx, cy), (cx, cy - sy * 5))
    elif name == "eye":
        p.d.ellipse([p.pt(2.5, 6.5), p.pt(21.5, 17.5)], outline=p.col, width=p.w)
        p.circle(12, 12, 2.8, fill=True)
    elif name == "eye_off":
        p.d.ellipse([p.pt(2.5, 6.5), p.pt(21.5, 17.5)], outline=p.col, width=p.w)
        p.line((4, 20), (20, 4))
    elif name == "screen_off":
        p.rect(3.5, 4.5, 20.5, 16.5, 2.5)
        p.line((9, 20.5), (15, 20.5))
    elif name == "touch":
        p.circle(12, 10, 4.5)
        p.line((12, 14.5), (12, 21))
        p.arc(12, 10, 8, 200, 340)
    elif name == "pin":
        p.poly((8, 3.5), (16, 3.5), (15, 10), (18, 14), (6, 14), (9, 10), fill=False)
        p.line((12, 14), (12, 21))
    elif name == "cursor":
        p.poly((6, 3.5), (18.5, 12), (12, 13.5), (9.5, 20), fill=False)
    elif name == "palette":
        p.circle(12, 12, 9)
        for (x, y) in ((8, 9), (12, 7), (16, 9.5)):
            p.circle(x, y, 1.1, fill=True)
    elif name == "list":
        for y in (7, 12, 17):
            p.line((8.5, y), (20, y))
            p.circle(4.7, y, 0.9, fill=True)
    elif name == "pulse":
        p.line((2.5, 12.5), (7, 12.5), (9.5, 6), (13, 19), (15.5, 12.5), (21.5, 12.5))
    elif name == "box":
        p.poly((12, 3), (20.5, 7.5), (20.5, 16.5), (12, 21), (3.5, 16.5), (3.5, 7.5), fill=False)
        p.line((3.5, 7.5), (12, 12), (20.5, 7.5))
        p.line((12, 12), (12, 21))
    elif name == "bug":
        p.d.ellipse([p.pt(7.5, 8), p.pt(16.5, 20.5)], outline=p.col, width=p.w)
        p.circle(12, 6, 2.2)
        p.line((7.5, 12), (3.5, 10))
        p.line((16.5, 12), (20.5, 10))
        p.line((7.5, 16), (3.5, 18))
        p.line((16.5, 16), (20.5, 18))
        p.line((12, 9), (12, 20))
    elif name == "cut":
        p.circle(7, 17, 2.8)
        p.circle(17, 17, 2.8)
        p.line((8.5, 14.8), (17, 4))
        p.line((15.5, 14.8), (7, 4))
    elif name == "undo":
        p.arc(12, 14, 6.5, 190, 20)
        p.poly((3.5, 9), (9.5, 7), (8.5, 13.5))
    else:  # desconhecido: quadrado
        p.rect(5, 5, 19, 19, 3)


_masks: dict = {}


def _mask(name: str, size: int) -> Image.Image:
    """Forma do ícone (canal alfa), desenhada uma só vez: mudar de cor/tema é só pintar de novo (microsegundos)."""
    m = _masks.get((name, size))
    if m is None:
        p = _P(size, "#FFFFFF")
        _draw(name, p)
        m = p.done(size).getchannel("A")
        _masks[(name, size)] = m
    return m


def pil_icon(name: str, color: str = "text", size: int = 18) -> Image.Image:
    m = _mask(name, size)
    im = Image.new("RGBA", m.size, _color(color))
    im.putalpha(m)
    return im


def icon(name: str, color: str = "text", size: int = 18) -> ctk.CTkImage:
    """CTkImage «vivo»: guarda-se por (nome, papel da cor, tamanho) e `refresh()` repinta-o na cor do tema novo,
    o que actualiza de imediato todos os botões que o usam (sem reconstruir nada)."""
    key = (name, color, size)
    img = _cache.get(key)
    if img is None:
        im = pil_icon(name, color, size * 2)  # nítido em ecrãs de alta densidade
        img = ctk.CTkImage(light_image=im, dark_image=im, size=(size, size))
        _cache[key] = img
    return img


def refresh() -> int:
    """Repinta todos os ícones já criados com as cores do tema actual. Devolve quantos."""
    n = 0
    for (name, role, size), img in list(_cache.items()):
        if role.startswith("#"):
            continue
        im = pil_icon(name, role, size * 2)
        img._light_image = img._dark_image = im  # (CTkImage.configure pararia no primeiro botão já destruído)
        img._scaled_light_photo_images, img._scaled_dark_photo_images = {}, {}
        for cb in list(img._configure_callback_list):
            try:
                cb()
            except Exception:  # widget destruído: deixa de ser avisado
                try:
                    img._configure_callback_list.remove(cb)
                except ValueError:
                    pass
        n += 1
    return n


ALL_ICONS = [
    "apps", "phone", "device", "alert", "folder", "folder_open", "settings", "help", "info", "play", "stop", "pause",
    "record", "refresh", "rotate", "camera", "install", "upload", "download", "trash", "more", "star", "star_fill",
    "plus", "x", "check", "copy", "file", "image", "search", "wifi", "signal", "plane", "moon", "sun", "shield",
    "globe", "bolt", "link", "external", "terminal", "back", "home", "recents", "power", "volume_up", "volume_down",
    "fullscreen", "eye", "eye_off", "screen_off", "touch", "pin", "cursor", "palette", "list", "pulse", "box", "bug",
    "cut", "undo",
]
