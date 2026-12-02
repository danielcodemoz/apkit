"""Ecrã de abertura: logótipo animado (~2 s), depois a janela principal abre."""
from __future__ import annotations

import time
import tkinter as tk

from PIL import Image, ImageTk

from . import icon
from . import theme as th

W, H = 520, 330
DURATION = 2.0


def _mix(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(int(x + (y - x) * t) for x, y in zip(ca, cb))


def _ease_out_back(t: float) -> float:
    c1, c3 = 1.4, 2.4
    t = max(0.0, min(1.0, t)) - 1
    return 1 + c3 * t ** 3 + c1 * t ** 2


class Splash(tk.Toplevel):
    def __init__(self, root: tk.Misc, subtitle: str = "", version: str = ""):
        super().__init__(root)
        self.overrideredirect(True)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.bg = th.pick(th.BG)
        self.border = th.pick(th.BORDER)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry("%dx%d+%d+%d" % (W, H, (sw - W) // 2, (sh - H) // 3))
        self.configure(bg=self.border)
        self.cv = tk.Canvas(self, width=W - 2, height=H - 2, bg=self.bg, highlightthickness=0, bd=0)
        self.cv.pack(padx=1, pady=1)
        self.logo = icon.make_icon(220)
        self.t0 = time.time()
        self.subtitle = subtitle
        self.version = version
        self.txt = th.pick(th.TEXT)
        self.muted = th.pick(th.MUTED)
        self.acc = th.pick(th.accent())
        self._photo = None
        self.done = False
        self.logo_id = self.cv.create_image(W // 2, 120, anchor="center")
        self.ring = self.cv.create_oval(0, 0, 0, 0, outline=self.acc, width=2)
        self.title = self.cv.create_text(W // 2, 232, text="APKit", fill=self.bg, font=(th.FONT or "TkDefaultFont", 26, "bold"))
        self.sub = self.cv.create_text(W // 2, 264, text=subtitle, fill=self.bg, font=(th.FONT or "TkDefaultFont", 11))
        self.ver = self.cv.create_text(W - 16, H - 16, text=version, fill=self.bg, anchor="se", font=(th.FONT or "TkDefaultFont", 9))
        self.cv.create_rectangle(60, H - 34, W - 62, H - 32, fill=_mix(self.bg, self.muted, 0.25), width=0)
        self.bar = self.cv.create_rectangle(60, H - 34, 60, H - 32, fill=self.acc, width=0)
        self.tick()

    @property
    def elapsed(self) -> float:
        return time.time() - self.t0

    def tick(self) -> None:
        if self.done:
            return
        t = self.elapsed
        # logótipo: cresce com um pequeno ressalto e aparece em fade
        k = _ease_out_back(t / 0.75)
        a = max(0.0, min(1.0, t / 0.45))
        size = max(int(150 * (0.55 + 0.45 * k)), 8)
        im = self.logo.resize((size, size), Image.BILINEAR)
        if a < 1.0:
            alpha = im.getchannel("A").point(lambda v: int(v * a))
            im.putalpha(alpha)
        base = Image.new("RGBA", (size, size), self.bg)
        base.alpha_composite(im)
        self._photo = ImageTk.PhotoImage(base.convert("RGB"))
        self.cv.itemconfigure(self.logo_id, image=self._photo)
        # anel que expande e desvanece
        rt = max(0.0, (t - 0.3) / 1.2)
        if 0 < rt < 1:
            r = 70 + 70 * rt
            self.cv.coords(self.ring, W // 2 - r, 120 - r, W // 2 + r, 120 + r)
            self.cv.itemconfigure(self.ring, outline=_mix(self.acc, self.bg, rt))
        else:
            self.cv.coords(self.ring, 0, 0, 0, 0)
        self.cv.itemconfigure(self.title, fill=_mix(self.bg, self.txt, (t - 0.45) / 0.5))
        self.cv.itemconfigure(self.sub, fill=_mix(self.bg, self.muted, (t - 0.8) / 0.5))
        self.cv.itemconfigure(self.ver, fill=_mix(self.bg, th.pick(th.FAINT), (t - 0.8) / 0.5))
        p = max(0.0, min(1.0, t / DURATION))
        self.cv.coords(self.bar, 60, H - 34, 60 + (W - 122) * (1 - (1 - p) ** 2), H - 32)
        self.after(16, self.tick)

    def finish(self) -> None:
        self.done = True
        try:
            self.destroy()
        except tk.TclError:
            pass
