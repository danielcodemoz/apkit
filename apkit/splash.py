"""Ecrã de abertura: logótipo animado (~2 s), depois a janela principal abre."""
from __future__ import annotations

import logging
import os
import time
import tkinter as tk

from PIL import Image, ImageTk

from . import icon
from . import theme as th

W, H = 520, 330     # tamanho lógico (a 96 ppp); a janela e o desenho escalam com o ecrã onde abre
DURATION = 1.0      # mínimo que o ecrã inicial fica visível (a animação dura ~0,8 s); depois sai assim que a janela principal está pronta


def target_monitor(root: tk.Misc) -> tuple[int, int, int, int, float]:
    """(esq, topo, largura, altura, escala) do monitor onde está o rato (ou, sem rato, a janela/ecrã principal), em píxeis
    físicos. A escala vem dos ppp desse monitor: 1.0 = 96 ppp, 1.25 = 120 ppp, ..."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            u = ctypes.WinDLL("user32", use_last_error=True)
            pt = wintypes.POINT()
            u.GetCursorPos(ctypes.byref(pt))
            u.MonitorFromPoint.restype = ctypes.c_void_p
            u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
            mon = u.MonitorFromPoint(pt, 2)  # MONITOR_DEFAULTTONEAREST

            class MI(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

            mi = MI()
            mi.cbSize = ctypes.sizeof(MI)
            u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MI)]
            if u.GetMonitorInfoW(mon, ctypes.byref(mi)):
                r = mi.rcWork
                scale = 1.0
                try:
                    dx, dy = ctypes.c_uint(), ctypes.c_uint()
                    ctypes.WinDLL("shcore").GetDpiForMonitor(ctypes.c_void_p(mon), 0, ctypes.byref(dx), ctypes.byref(dy))
                    if dx.value:
                        scale = dx.value / 96.0
                except Exception:
                    scale = max(root.winfo_fpixels("1i") / 96.0, 1.0)
                return r.left, r.top, r.right - r.left, r.bottom - r.top, max(scale, 1.0)
    except Exception:
        pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight(), max(root.winfo_fpixels("1i") / 96.0, 1.0)


def _mix(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(int(x + (y - x) * t) for x, y in zip(ca, cb))


def _ease_out_back(t: float) -> float:
    c1, c3 = 1.4, 2.4
    t = max(0.0, min(1.0, t)) - 1
    return 1 + c3 * t ** 3 + c1 * t ** 2


log = logging.getLogger("apkit")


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
        mx, my, mw, mh, k = target_monitor(root)
        self.k = k
        self.W, self.H = int(W * k), int(H * k)
        self.x, self.y = mx + (mw - self.W) // 2, my + (mh - self.H) // 2
        self.geometry("%dx%d+%d+%d" % (self.W, self.H, self.x, self.y))
        self.configure(bg=self.border)
        self.cv = tk.Canvas(self, width=self.W - 2, height=self.H - 2, bg=self.bg, highlightthickness=0, bd=0)
        self.cv.pack(padx=1, pady=1)
        self.update_idletasks()
        self._place_exact()
        self.logo = icon.make_icon(int(220 * k))
        self.t0 = time.time()
        self.subtitle = subtitle
        self.version = version
        self.txt = th.pick(th.TEXT)
        self.muted = th.pick(th.MUTED)
        self.acc = th.pick(th.accent())
        self._photo = None
        self.done = False
        s_ = self.s
        self.logo_id = self.cv.create_image(self.W // 2, s_(120), anchor="center")
        self.ring = self.cv.create_oval(0, 0, 0, 0, outline=self.acc, width=2)
        fam = th.FONT or "TkDefaultFont"
        self.title = self.cv.create_text(self.W // 2, s_(232), text="APKit", fill=self.bg, font=(fam, -s_(34), "bold"))
        self.sub = self.cv.create_text(self.W // 2, s_(264), text=subtitle, fill=self.bg, font=(fam, -s_(15)))
        self.ver = self.cv.create_text(self.W - s_(16), self.H - s_(16), text=version, fill=self.bg, anchor="se", font=(fam, -s_(12)))
        self.cv.create_rectangle(s_(60), self.H - s_(34), self.W - s_(62), self.H - s_(32), fill=_mix(self.bg, self.muted, 0.25), width=0)
        self.bar = self.cv.create_rectangle(s_(60), self.H - s_(34), s_(60), self.H - s_(32), fill=self.acc, width=0)
        log.info("ecrã inicial: monitor %d,%d %dx%d escala %.2f -> %dx%d em %d,%d", mx, my, mw, mh, k, self.W, self.H, self.x, self.y)
        self.tick()

    def s(self, v: float) -> int:
        return int(round(v * self.k))

    def _place_exact(self) -> None:
        """Se o gestor de janelas não pôs a janela onde foi pedido, empurra-a (SetWindowPos) para o centro do monitor."""
        try:
            gx, gy = self.winfo_rootx(), self.winfo_rooty()
            if abs(gx - self.x) <= 3 and abs(gy - self.y) <= 3:
                return
            log.warning("ecrã inicial: ficou em %d,%d em vez de %d,%d; a corrigir", gx, gy, self.x, self.y)
            if os.name == "nt":
                import ctypes

                u = ctypes.WinDLL("user32", use_last_error=True)
                u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
                hwnd = int(self.wm_frame(), 16)
                u.SetWindowPos(ctypes.c_void_p(hwnd), ctypes.c_void_p(-1), self.x, self.y, self.W, self.H, 0x0010)  # TOPMOST, NOACTIVATE
            else:
                self.geometry("+%d+%d" % (self.x, self.y))
        except Exception:
            log.exception("ecrã inicial: posição")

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
        size = max(int(self.s(150) * (0.55 + 0.45 * k)), 8)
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
            r = self.s(70 + 70 * rt)
            self.cv.coords(self.ring, self.W // 2 - r, self.s(120) - r, self.W // 2 + r, self.s(120) + r)
            self.cv.itemconfigure(self.ring, outline=_mix(self.acc, self.bg, rt))
        else:
            self.cv.coords(self.ring, 0, 0, 0, 0)
        self.cv.itemconfigure(self.title, fill=_mix(self.bg, self.txt, (t - 0.45) / 0.5))
        self.cv.itemconfigure(self.sub, fill=_mix(self.bg, self.muted, (t - 0.8) / 0.5))
        self.cv.itemconfigure(self.ver, fill=_mix(self.bg, th.pick(th.FAINT), (t - 0.8) / 0.5))
        p = max(0.0, min(1.0, t / (DURATION + 0.2)))
        self.cv.coords(self.bar, self.s(60), self.H - self.s(34), self.s(60) + self.s(W - 122) * (1 - (1 - p) ** 2), self.H - self.s(32))
        self.after(16, self.tick)

    def finish(self) -> None:
        self.done = True
        try:
            self.destroy()
        except tk.TclError:
            pass
