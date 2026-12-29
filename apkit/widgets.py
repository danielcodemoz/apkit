"""Componentes de interface do APKit: botões com ícone, cartões, menus, abas, gráficos."""
from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from . import icons
from . import theme as th


def F(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    return th.font(size, weight)


def label(parent, text="", size=13, weight="normal", color=None, anchor="w", **kw):
    return ctk.CTkLabel(parent, text=text, font=F(size, weight), text_color=color or th.TEXT, anchor=anchor, **kw)


def card(parent, **kw):
    kw.setdefault("fg_color", th.SURFACE)
    kw.setdefault("border_color", th.BORDER)
    kw.setdefault("border_width", 1)
    kw.setdefault("corner_radius", 12)
    return ctk.CTkFrame(parent, **kw)


def snap_height(h: int) -> int:
    """Todas as alturas de botões caem em 4 valores (24/30/36/40): linhas de controlos alinhadas em todos os separadores."""
    return th.H_TINY if h <= 26 else th.H_SM if h <= 32 else th.H_MD if h <= 38 else th.H_LG


def btn(parent, text="", command=None, kind="secondary", icon=None, width=None, height=34, size=13, icon_size=None, **kw):
    """Botão com ícone. kind: primary | secondary | ghost | danger | tool (só ícone)."""
    height = snap_height(height)
    ic_col = {"primary": "on_accent", "danger": "err"}.get(kind, "text")
    styles = {
        "primary": dict(fg_color=th.accent(), hover_color=th.accent_hover(), text_color=th.on_accent(), border_width=0),
        "secondary": dict(fg_color=th.SURFACE2, hover_color=th.RAISED, text_color=th.TEXT, border_width=1,
                          border_color=th.BORDER),
        "ghost": dict(fg_color="transparent", hover_color=th.RAISED, text_color=th.TEXT, border_width=0),
        "danger": dict(fg_color=th.ERR_SOFT, hover_color=th.ERR_HOVER, text_color=th.ERR, border_width=0),
        "tool": dict(fg_color=th.SURFACE2, hover_color=th.RAISED, text_color=th.TEXT, border_width=1,
                     border_color=th.BORDER),
    }[kind]
    styles.update(kw)
    isz = icon_size or (17 if kind != "tool" else 18)
    img = icons.icon(icon, ic_col, isz) if icon else None
    if kind == "tool" and width is None:
        width = height
    font = F(size, "bold" if kind == "primary" else "normal")
    if text:  # largura medida pelo texto (+ícone + margens): nunca corta nem sobrepõe os vizinhos
        try:
            need = int(font.measure(text)) + 26 + (isz + 8 if img else 0)
        except Exception:
            need = 28 + 8 * len(text)
        width = max(width or 0, need, 40)
    b = ctk.CTkButton(parent, text=text, image=img, compound="left", command=command, height=height,
                      width=width or 28, corner_radius=8, font=font, text_color_disabled=th.FAINT, **styles)
    if not text and img:
        b.configure(width=width or height)
    b._icon_name = icon  # type: ignore[attr-defined]
    return b


def set_icon(button, name: str, color: str = "text", size: int = 17) -> None:
    button.configure(image=icons.icon(name, color, size))


def chip(parent, text, kind="neutral"):
    col = {"neutral": (th.SURFACE2, th.MUTED), "ok": (th.accent_soft(), th.accent()), "warn": (th.SURFACE2, th.WARN),
           "err": (th.ERR_SOFT, th.ERR), "accent": (th.accent_soft(), th.accent())}[kind]
    return ctk.CTkLabel(parent, text=text, font=F(11, "bold" if kind != "neutral" else "normal"), text_color=col[1],
                        fg_color=col[0], corner_radius=6, height=20, padx=8)


def switch(parent, text, variable, command=None, **kw):
    return ctk.CTkSwitch(parent, text=text, variable=variable, command=command, font=F(13), text_color=th.TEXT,
                         progress_color=th.accent(), fg_color=th.RAISED, button_color="#FFFFFF" if th.is_dark() else "#FFFFFF",
                         button_hover_color="#F0F0F0", switch_width=38, switch_height=20, **kw)


def entry(parent, **kw):
    kw.setdefault("height", th.H_MD)
    kw.setdefault("corner_radius", 8)
    return ctk.CTkEntry(parent, font=F(13), fg_color=th.SURFACE2, border_color=th.BORDER, text_color=th.TEXT,
                        placeholder_text_color=th.FAINT, **kw)


def option(parent, values, variable=None, command=None, width=150, **kw):
    return ctk.CTkOptionMenu(parent, values=values, variable=variable, command=command, width=width, height=th.H_MD,
                             corner_radius=8, font=F(13), dropdown_font=F(13), dynamic_resizing=False, fg_color=th.SURFACE2,
                             button_color=th.RAISED, button_hover_color=th.BORDER, text_color=th.TEXT,
                             dropdown_fg_color=th.SURFACE, dropdown_text_color=th.TEXT,
                             dropdown_hover_color=th.RAISED, **kw)


def segmented(parent, values, variable=None, command=None, **kw):
    return ctk.CTkSegmentedButton(parent, values=values, variable=variable, command=command, font=F(12),
                                  fg_color=th.SURFACE2, selected_color=th.accent(), selected_hover_color=th.accent_hover(),
                                  unselected_color=th.SURFACE2, unselected_hover_color=th.RAISED,
                                  text_color=th.TEXT, corner_radius=8, height=th.H_MD, **kw)


def separator(parent, vertical=False):
    if vertical:
        return ctk.CTkFrame(parent, width=1, fg_color=th.BORDER)
    return ctk.CTkFrame(parent, height=1, fg_color=th.BORDER)


# ---------------------------------------------------------------------------
# dica de ferramenta
# ---------------------------------------------------------------------------
class Tooltip:
    def __init__(self, widget, text: str):
        self.w, self.text, self.tip, self.job = widget, text, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, _e=None):
        self._leave()
        self.job = self.w.after(350, self._show)

    def _show(self):
        if not self.text:
            return
        try:
            try:
                sc = ctk.ScalingTracker.get_widget_scaling(self.w)
            except Exception:
                sc = 1.0
            x = self.w.winfo_rootx() + 4
            y = self.w.winfo_rooty() + self.w.winfo_height() + 6
            self.tip = tk.Toplevel(self.w)
            self.tip.overrideredirect(True)
            self.tip.attributes("-topmost", True)
            # 14 px lógicos (≥ 13–14 px pedidos), com folga à volta: legível sem esforço
            lab = tk.Label(self.tip, text=self.text, bg=th.pick(th.RAISED), fg=th.pick(th.TEXT), bd=0,
                           padx=int(12 * sc), pady=int(7 * sc), font=(th.family(), -int(round(14 * sc)), "bold"),
                           highlightthickness=1, highlightbackground=th.pick(th.BORDER), justify="left")
            lab.pack()
            self.tip.update_idletasks()
            sw, sh = self.tip.winfo_screenwidth(), self.tip.winfo_screenheight()
            tw, th_ = self.tip.winfo_reqwidth(), self.tip.winfo_reqheight()
            if x + tw > sw - 8:
                x = max(8, sw - tw - 8)
            if y + th_ > sh - 8:  # sem espaço por baixo: põe por cima do botão
                y = max(8, self.w.winfo_rooty() - th_ - 6)
            self.tip.geometry("+%d+%d" % (x, y))
        except Exception:
            self.tip = None

    def _leave(self, _e=None):
        if self.job:
            try:
                self.w.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        if self.tip:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None


def tip(widget, text: str):
    Tooltip(widget, text)
    return widget


# ---------------------------------------------------------------------------
# menu de contexto / "⋯ Mais"
# ---------------------------------------------------------------------------
class PopupMenu:
    """Menu flutuante. items: dict(text, icon, command, kind=normal|danger, check=None|bool, enabled=True)
    ou dict(sep=True) ou dict(header='texto')."""

    ROW = 32

    def __init__(self, master, items: list[dict], width: int = 250):
        self.master = master
        self.items = items
        self.width = width
        self.top: tk.Toplevel | None = None

    def _split(self, max_h: int) -> list[list[dict]]:
        def h(it):
            return 9 if it.get("sep") else (26 if it.get("header") else self.ROW)

        total = sum(h(i) for i in self.items)
        if total <= max_h:
            return [self.items]
        cols: list[list[dict]] = [[]]
        acc = 0
        per = total / 2 + 20
        for it in self.items:
            if acc + h(it) > per and len(cols) < 2 and not it.get("sep"):
                cols.append([])
                acc = 0
            cols[-1].append(it)
            acc += h(it)
        return cols

    def show(self, x: int, y: int) -> None:
        self.close()
        root = self.master.winfo_toplevel()
        sh = root.winfo_screenheight()
        sw = root.winfo_screenwidth()
        cols = self._split(sh - 80)
        top = tk.Toplevel(root)
        self.top = top
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=th.pick(th.BORDER))
        outer = ctk.CTkFrame(top, fg_color=th.SURFACE, corner_radius=0)
        outer.pack(padx=1, pady=1, fill="both", expand=True)
        for ci, items in enumerate(cols):
            col = ctk.CTkFrame(outer, fg_color="transparent", width=self.width)
            col.grid(row=0, column=ci, sticky="n", padx=(4, 4), pady=4)
            for it in items:
                self._row(col, it)
        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        x = max(0, min(x, sw - w - 4))
        if y + h > sh - 40:
            y = max(4, y - h) if y - h > 4 else max(4, sh - h - 40)
        top.geometry("%dx%d+%d+%d" % (w, h, x, y))
        top.bind("<Escape>", lambda e: self.close())
        top.bind("<Button-1>", self._click, add="+")
        try:
            top.focus_force()
            top.grab_set()
        except Exception:
            pass
        top.bind("<FocusOut>", self._focus_out)

    def _focus_out(self, _e=None):
        if not self.top:
            return
        try:
            f = self.top.focus_get()
        except Exception:
            f = None
        if f is None:
            self.top.after(150, self._maybe_close)

    def _maybe_close(self):
        try:
            if self.top and self.top.focus_displayof() is None:
                self.close()
        except Exception:
            self.close()

    def _click(self, e):
        if not self.top:
            return
        x0, y0 = self.top.winfo_rootx(), self.top.winfo_rooty()
        if not (x0 <= e.x_root <= x0 + self.top.winfo_width() and y0 <= e.y_root <= y0 + self.top.winfo_height()):
            self.close()

    def _row(self, parent, it: dict):
        if it.get("sep"):
            separator(parent).pack(fill="x", padx=8, pady=4)
            return
        if it.get("header"):
            label(parent, it["header"], 11, "bold", th.FAINT).pack(fill="x", padx=12, pady=(6, 2))
            return
        kind = it.get("kind", "normal")
        enabled = it.get("enabled", True)
        col = "err" if kind == "danger" else ("text" if enabled else "faint")
        name = it.get("icon")
        if it.get("check") is not None:
            name = "check" if it["check"] else None
            col = "accent"
        img = icons.icon(name, col, 16) if name else icons.icon("more", "faint", 16) if False else None
        txt = ("    " if (img is None and it.get("check") is not None) else "") + it["text"]
        b = ctk.CTkButton(parent, text=txt, image=img, compound="left", anchor="w", height=self.ROW - 2, width=self.width,
                          corner_radius=6, fg_color="transparent", hover_color=th.ERR_SOFT if kind == "danger" else th.RAISED,
                          text_color=th.ERR if kind == "danger" else (th.TEXT if enabled else th.FAINT), font=F(13),
                          state="normal" if enabled else "disabled", text_color_disabled=th.FAINT,
                          command=lambda c=it.get("command"): self._run(c))
        b.pack(fill="x", pady=1)
        if it.get("hint"):
            tip(b, it["hint"])

    def _run(self, cmd):
        self.close()
        if cmd:
            self.master.after(20, cmd)

    def close(self) -> None:
        t, self.top = self.top, None
        if t is not None:
            try:
                t.grab_release()
            except Exception:
                pass
            try:
                t.destroy()
            except Exception:
                pass


class ExamplesPanel:
    """Painel de exemplos clicáveis (comando em letra mono + descrição), com deslize. Clicar num exemplo chama `on_pick`."""

    def __init__(self, anchor, title: str, items: list[tuple[str, str]], on_pick, width: int = 520, hint: str = ""):
        self.anchor, self.on_pick, self.top = anchor, on_pick, None
        root = anchor.winfo_toplevel()
        sc = 1.0
        try:
            sc = ctk.ScalingTracker.get_window_scaling(root)
        except Exception:
            pass
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        top = tk.Toplevel(root)
        self.top = top
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=th.pick(th.BORDER))
        outer = ctk.CTkFrame(top, fg_color=th.SURFACE, corner_radius=0)
        outer.pack(padx=1, pady=1, fill="both", expand=True)
        head = ctk.CTkFrame(outer, fg_color="transparent", corner_radius=0)
        head.pack(fill="x", padx=14, pady=(12, 2))
        label(head, title, 15, "bold").pack(side="left")
        x = btn(head, "", self.close, "ghost", "x", height=th.H_SM)
        x.pack(side="right")
        if hint:
            label(outer, hint, 13, color=th.MUTED, wraplength=width - 30, justify="left").pack(fill="x", padx=14, pady=(0, 6))
        max_h = int(min(sh * 0.62, 560 * sc) / sc)
        body = ctk.CTkScrollableFrame(outer, fg_color="transparent", width=width - 30, height=max_h - 60)
        body.pack(fill="both", expand=True, padx=(8, 4), pady=(0, 8))
        for it in items:
            self._row(body, it[0], it[1], width - 60, it[2] if len(it) > 2 else it[0])
        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        ax, ay = anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height() + 6
        ax = max(4, min(ax, sw - w - 8))
        if ay + h > sh - 40:
            ay = max(4, anchor.winfo_rooty() - h - 6)
        top.geometry("%dx%d+%d+%d" % (w, h, ax, ay))
        top.bind("<Escape>", lambda e: self.close())
        top.bind("<Button-1>", self._click, add="+")
        try:
            top.focus_force()
            top.grab_set()
        except Exception:
            pass

    def _row(self, parent, cmd: str, desc: str, wrap: int, shown: str = ""):
        fr = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=8, cursor="hand2")
        fr.pack(fill="x", pady=1)
        l1 = ctk.CTkLabel(fr, text=shown or cmd, font=th.mono(14), text_color=th.accent(), anchor="w", justify="left", wraplength=wrap)
        l1.pack(fill="x", padx=12, pady=(7, 0))
        l2 = ctk.CTkLabel(fr, text=desc, font=F(13), text_color=th.MUTED, anchor="w", justify="left", wraplength=wrap)
        l2.pack(fill="x", padx=12, pady=(0, 7))

        def enter(_e=None):
            fr.configure(fg_color=th.RAISED)

        def leave(_e=None):
            fr.configure(fg_color="transparent")

        for w in (fr, l1, l2):
            w.bind("<Enter>", enter)
            w.bind("<Leave>", leave)
            w.bind("<Button-1>", lambda e=None, c=cmd: self._pick(c))

    def _pick(self, cmd: str):
        self.close()
        self.on_pick(cmd)

    def _click(self, e):
        if not self.top:
            return
        x0, y0 = self.top.winfo_rootx(), self.top.winfo_rooty()
        if not (x0 <= e.x_root <= x0 + self.top.winfo_width() and y0 <= e.y_root <= y0 + self.top.winfo_height()):
            self.close()

    def close(self):
        t, self.top = self.top, None
        if t is not None:
            try:
                t.grab_release()
            except Exception:
                pass
            try:
                t.destroy()
            except Exception:
                pass


def popup_below(widget, items: list[dict], width: int = 250, align: str = "left") -> PopupMenu:
    m = PopupMenu(widget, items, width)
    widget.update_idletasks()
    x = widget.winfo_rootx()
    if align == "right":
        x = x + widget.winfo_width() - width - 10
    m.show(x, widget.winfo_rooty() + widget.winfo_height() + 4)
    return m


# ---------------------------------------------------------------------------
# barra de abas (estilo "separadores com sublinhado")
# ---------------------------------------------------------------------------
class TabBar(ctk.CTkFrame):
    def __init__(self, master, tabs: list[tuple[str, str, str]], on_select, **kw):
        super().__init__(master, fg_color=th.BAR, corner_radius=0, height=48, **kw)
        self.on_select = on_select
        self.buttons: dict[str, ctk.CTkButton] = {}
        self.lines: dict[str, ctk.CTkFrame] = {}
        self.tabs = tabs
        self.level = 0
        from . import icon as _icon

        self.logo_img = ctk.CTkImage(light_image=_icon.make_icon(96), dark_image=_icon.make_icon(96), size=(28, 28))
        ctk.CTkLabel(self, text="", image=self.logo_img, width=28, height=28).pack(side="left", padx=(14, 0))
        self.inner = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.inner.pack(side="left", padx=(8, 0))
        for tid, text, ic in tabs:
            cell = ctk.CTkFrame(self.inner, fg_color="transparent", corner_radius=0)
            cell.pack(side="left", padx=2)
            b = ctk.CTkButton(cell, text=text, image=icons.icon(ic, "muted", 18), compound="left", height=40, width=110,
                              corner_radius=6, fg_color="transparent", hover_color=th.RAISED, text_color=th.MUTED,
                              font=F(14), command=lambda t=tid: self.select(t))
            b.pack(side="top")
            ln = ctk.CTkFrame(cell, width=1, height=2, fg_color="transparent", corner_radius=1)  # width=1: o padrão (200) alargava cada separador
            ln.pack(side="top", fill="x", padx=10)
            self.buttons[tid], self.lines[tid] = b, ln
        self.right = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.right.pack(side="right", padx=12)
        self.current = ""

    def set_level(self, level: int) -> None:
        """0 = ícone + texto, 1 = texto mais curto/estreito, 2 = só ícones (com dica)."""
        self.level = level
        for tid, text, _ic in self.tabs:
            b = self.buttons[tid]
            b.configure(text="" if level == 2 else text + ("  " + getattr(self, "badges", {}).get(tid, "") if getattr(self, "badges", {}).get(tid) else ""), width=44 if level == 2 else (92 if level == 1 else 110))
            if not hasattr(b, "_tipped"):
                tip(b, text)
                b._tipped = True

    def select(self, tid: str, notify: bool = True) -> None:
        if tid == self.current:
            return
        ic = {t[0]: t[2] for t in self.tabs}
        for t in (self.current, tid):
            if t not in self.buttons:
                continue
            b = self.buttons[t]
            on = t == tid
            b.configure(text_color=th.accent() if on else th.MUTED, image=icons.icon(ic[t], "accent" if on else "muted", 18),
                        font=F(14, "bold" if on else "normal"))
            self.lines[t].configure(fg_color=th.accent() if on else "transparent")
        self.current = tid
        if notify:
            self.on_select(tid)

    def set_badge(self, tid: str, text: str) -> None:
        ic = {t[0]: t[1] for t in self.tabs}
        self.badges = getattr(self, "badges", {})
        self.badges[tid] = text
        self.buttons[tid].configure(text=("" if self.level == 2 else ic[tid] + ("  " + text if text else "")))


# ---------------------------------------------------------------------------
# minigráfico
# ---------------------------------------------------------------------------
class Sparkline(tk.Canvas):
    def __init__(self, master, width=220, height=54, maxv=100.0, unit="%", **kw):
        super().__init__(master, width=width, height=height, bg=th.pick(th.SURFACE2), highlightthickness=0, bd=0, **kw)
        self.values: list[float] = []
        self.maxv = maxv
        self.unit = unit
        self.W, self.H = width, height
        self.bind("<Configure>", self._cfg)

    def _cfg(self, e):
        self.W, self.H = e.width, e.height
        self.redraw()

    def retheme(self):
        self.configure(bg=th.pick(th.SURFACE2))
        self.redraw()

    def push(self, v: float | None, keep: int = 60) -> None:
        self.values.append(v if v is not None else 0.0)
        del self.values[:-keep]
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        W, H = self.W, self.H
        for i in (1, 2, 3):
            y = H * i / 4
            self.create_line(0, y, W, y, fill=th.pick(th.BORDER))
        vals = self.values
        if len(vals) < 2:
            return
        n = 60
        step = W / (n - 1)
        pts = []
        for i, v in enumerate(vals[-n:]):
            x = W - (len(vals[-n:]) - 1 - i) * step
            y = H - 4 - (min(v, self.maxv) / self.maxv) * (H - 8)
            pts += [x, y]
        acc = th.pick(th.accent())
        self.create_line(*pts, fill=acc, width=2, smooth=True)
        self.create_text(W - 6, 8, text="%.0f%s" % (vals[-1], self.unit), fill=th.pick(th.MUTED), anchor="e",
                         font=(th.FONT or "TkDefaultFont", 9))


class Flow(ctk.CTkFrame):
    """Fila de controlos que quebra para a linha de baixo quando a largura não chega (nada fica cortado nem sobreposto).
    Usa place() com posições calculadas (uma grelha partilharia a largura das colunas entre linhas)."""

    def __init__(self, master, gap: int = 6, **kw):
        super().__init__(master, fg_color="transparent", height=36, **kw)
        self.gap = gap
        self.items: list[tk.Widget] = []
        self._sig = None
        self._job = None
        self.bind("<Configure>", self._soon)

    def add(self, w, expand_min: int = 0):
        self.items.append(w)
        self._sig = None
        self._soon()
        return w

    def _soon(self, _e=None):
        if self._job is None:
            self._job = self.after_idle(self.relayout)

    def relayout(self):
        self._job = None
        try:
            width = self.winfo_width()
            if width <= 1 or not self.items:
                return
            sig = (width, tuple(w.winfo_reqwidth() for w in self.items))
            if sig == self._sig:
                return
            self._sig = sig
            sc = self._get_widget_scaling() or 1.0
            gap = int(self.gap * sc)
            rows: list[list] = [[]]  # [(widget, x, rw, rh)]
            x = 0
            for w in self.items:
                if w.winfo_reqwidth() > width and isinstance(w, ctk.CTkButton) and not getattr(w, "_wrapped", False):
                    # botão mais largo que a linha: o texto passa para duas linhas em vez de ser cortado
                    w._wrapped = True
                    try:
                        w._text_label.configure(wraplength=max(width - int(70 * sc), 80), justify="left")
                        w.configure(height=max(int(w.cget("height")), 46), width=max(int(width / sc) - 8, 60))
                    except Exception:
                        pass
                rw, rh = w.winfo_reqwidth(), w.winfo_reqheight()
                if x > 0 and x + rw > width:
                    rows.append([])
                    x = 0
                rows[-1].append((w, x, rw, rh))
                x += rw + gap
            y = 0
            for i, row in enumerate(rows):
                rowh = max(rh for _, _, _, rh in row)
                for w, wx, rw, rh in row:  # centrados na vertical dentro da linha (interruptor, campos e botões alinhados)
                    w.place(x=wx / sc, y=(y + (rowh - rh) // 2) / sc)  # o CTk volta a multiplicar pela escala
                y += rowh + (gap // 2 + 2 if i < len(rows) - 1 else 0)
            rowh = 0
            self.configure(height=int((y + rowh) / sc) + 2)
        except tk.TclError:
            pass


class PageHeader(ctk.CTkFrame):
    """Cabeçalho igual em todos os separadores: título + subtítulo à esquerda e acções à direita. Se não couberem
    na mesma linha, as acções passam para uma 2.ª linha alinhada à esquerda (e quebram, se for preciso) e o
    subtítulo ocupa a largura toda: nunca há sobreposição, em qualquer largura ou escala."""

    def __init__(self, master, title: str, subtitle: str = "", **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self.columnconfigure(0, weight=1)
        self.titles = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.titles.grid(row=0, column=0, sticky="w")
        self.title_lbl = label(self.titles, title, 24, "bold")
        self.title_lbl.pack(anchor="w")
        self.sub = label(self.titles, subtitle, 13, color=th.MUTED, justify="left")
        self.sub.pack(anchor="w")
        self.actions = Flow(self, gap=th.GAP)
        self._wide: bool | None = None
        self._sig = None
        self._job = None
        self.bind("<Configure>", self._soon)

    def add(self, w):
        self.actions.add(w)
        self._soon()
        return w

    def _soon(self, _e=None):
        if self._job is None:
            self._job = self.after_idle(self.relayout)

    def relayout(self):
        self._job = None
        try:
            width = self.winfo_width()
            items = self.actions.items
            if width <= 1:
                return
            sc = self._get_widget_scaling() or 1.0
            nat = sum(w.winfo_reqwidth() for w in items) + int(th.GAP * sc) * max(len(items) - 1, 0)
            sig = (width, nat, self.title_lbl.winfo_reqwidth())
            if sig == self._sig:
                return
            self._sig = sig
            wide = not items or (self.title_lbl.winfo_reqwidth() + nat + int(32 * sc) <= width)
            avail = (width - (nat + int(24 * sc) if wide and items else 0)) / sc
            self.sub.configure(wraplength=max(int(avail) - 4, 160))
            if not items:
                return
            if wide:
                self.actions.configure(width=int(nat / sc) + 2)
                self.actions.grid(row=0, column=1, sticky="e", pady=0)
            else:
                self.actions.configure(width=int(width / sc))
                self.actions.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
            self._wide = wide
        except tk.TclError:
            pass


def autowrap(lbl, container, reserve=None, minimum: int = 140) -> None:
    """Faz o texto quebrar linha conforme a largura disponível em `container` (menos `reserve` widget ou px)."""
    def fit(_e=None):
        try:
            r = reserve.winfo_reqwidth() if hasattr(reserve, "winfo_reqwidth") else int(reserve or 0)
            lbl.configure(wraplength=max(container.winfo_width() - r - 36, minimum), justify="left")
        except tk.TclError:
            pass
    container.bind("<Configure>", fit, add="+")
