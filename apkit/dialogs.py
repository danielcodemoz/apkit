"""Caixas de diálogo modais no estilo do APKit."""
from __future__ import annotations

import tkinter as tk
from typing import Callable

import customtkinter as ctk

from . import theme as th
from .widgets import F, btn, entry, label, option, switch


class Dialog(ctk.CTkToplevel):
    """Diálogo modal. Usar `body` para o conteúdo e `button()` para os botões do rodapé."""

    def __init__(self, parent, title: str, width: int = 520, heading: str | None = None):
        super().__init__(parent)
        self.parent = parent
        self.title(title)
        self.configure(fg_color=th.BG)
        self.resizable(False, False)
        self.width = width
        self.result = None
        self.on_close: Callable | None = None  # corre uma vez ao fechar (botão, Esc ou X da janela)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        label(self, heading or title, 18, "bold").pack(fill="x", padx=24, pady=(20, 8))
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=24)
        self.foot = ctk.CTkFrame(self, fg_color="transparent")
        self.foot.pack(fill="x", padx=24, pady=(14, 20))

    def button(self, text: str, value=None, kind="secondary", icon=None, command: Callable | None = None, keep=False,
               stack: bool = False):
        def go():
            if command:
                command()
            if not keep:
                # `value=None` (ex.: «Fechar», ou o OK de um formulário cujo `command` já preencheu
                # `self.result`) não pode apagar o resultado já definido.
                if value is not None:
                    self.result = value
                self.close()

        b = btn(self.foot, text, go, kind, icon, height=36)
        if stack:  # botões longos (3 ou mais opções): um por linha, na largura toda
            b.pack(fill="x", pady=3)
        else:
            b.pack(side="right", padx=(8, 0))
        return b

    def close(self):
        cb, self.on_close = self.on_close, None
        if cb:
            try:
                cb()
            except Exception:
                pass
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()

    def run(self, max_h: float = 0.88):
        """Mostra o diálogo. Tamanhos em píxeis LÓGICOS: o CTk multiplica a geometria pela escala do Windows (125/150 %),
        por isso a altura pedida (física) tem de ser dividida pela escala; antes os diálogos ficavam 25-50 % maiores."""
        self.update_idletasks()
        sc = self._get_window_scaling() or 1.0
        h = min(int(self.winfo_reqheight() / sc) + 2, int(self.winfo_screenheight() / sc * max_h))
        w = min(self.width, int(self.winfo_screenwidth() / sc) - 24)
        try:
            p = self.parent.winfo_toplevel()
            x = p.winfo_rootx() + max((p.winfo_width() - int(w * sc)) // 2, 0)
            y = p.winfo_rooty() + max((p.winfo_height() - int(h * sc)) // 3, 0)
        except Exception:
            x, y = 100, 80
        x = max(0, min(x, self.winfo_screenwidth() - int(w * sc)))
        y = max(0, min(y, self.winfo_screenheight() - int(h * sc) - 40))
        self.geometry("%dx%d+%d+%d" % (w, h, x, y))
        self.transient(self.parent.winfo_toplevel())
        try:
            self.wait_visibility()
            self.grab_set()
        except Exception:
            pass
        self.focus_force()
        self.parent.wait_window(self)
        return self.result


def ask(parent, title: str, message: str, buttons: list[tuple[str, str, str]], width: int = 520, stack: bool = False) -> str:
    """`buttons` = [(id, texto, estilo)] com estilo primary|danger|ghost|secondary. Devolve o id escolhido.
    `stack=True`: um botão por linha (de cima para baixo, pela ordem dada; o último é o cancelar, também o resultado do Esc)."""
    d = Dialog(parent, title, width)
    d.result = buttons[-1][0]
    label(d.body, message, 13, color=th.MUTED, justify="left", wraplength=width - 52).pack(fill="x", anchor="w")
    for bid, text, kind in (buttons if stack else reversed(buttons)):
        d.button(text, bid, "secondary" if kind == "ghost" else kind, stack=stack)
    return d.run()


def form(parent, title: str, fields: list[dict], ok_text: str, cancel_text: str, width: int = 560,
         intro: str = "") -> dict | None:
    """Formulário. fields: dict(key, label, value, kind=text|choice|switch|multiline, choices, browse=callable, hint)."""
    d = Dialog(parent, title, width)
    if intro:
        label(d.body, intro, 12, color=th.MUTED, justify="left", wraplength=width - 52).pack(fill="x", pady=(0, 8))
    widgets: dict = {}
    for f in fields:
        kind = f.get("kind", "text")
        if kind != "switch":
            label(d.body, f["label"], 12, color=th.MUTED).pack(fill="x", pady=(6, 2))
        if kind == "switch":
            v = tk.BooleanVar(value=bool(f.get("value", False)))
            switch(d.body, f["label"], v).pack(anchor="w", pady=6)
            widgets[f["key"]] = v
        elif kind == "choice":
            v = tk.StringVar(value=f.get("value") or f["choices"][0])
            option(d.body, f["choices"], v, width=width - 60).pack(anchor="w")
            widgets[f["key"]] = v
        elif kind == "multiline":
            t = ctk.CTkTextbox(d.body, height=f.get("height", 140), font=th.mono(12), fg_color=th.SURFACE2,
                               border_color=th.BORDER, border_width=1, text_color=th.TEXT, corner_radius=8)
            t.pack(fill="x")
            t.insert("1.0", f.get("value", ""))
            widgets[f["key"]] = t
        else:
            row = ctk.CTkFrame(d.body, fg_color="transparent")
            row.pack(fill="x")
            e = entry(row, placeholder_text=f.get("placeholder", ""))
            e.pack(side="left", fill="x", expand=True)
            e.insert(0, f.get("value", ""))
            widgets[f["key"]] = e
            if f.get("browse"):
                btn(row, f.get("browse_text", "…"), lambda e=e, fn=f["browse"]: _do_browse(e, fn), "secondary").pack(
                    side="left", padx=(8, 0))
        if f.get("hint"):
            label(d.body, f["hint"], 11, color=th.FAINT, wraplength=width - 52, justify="left").pack(fill="x")

    def collect():
        out = {}
        for k, w in widgets.items():
            if isinstance(w, ctk.CTkTextbox):
                out[k] = w.get("1.0", "end").strip()
            elif isinstance(w, (tk.BooleanVar, tk.StringVar)):
                out[k] = w.get()
            else:
                out[k] = w.get().strip()
        d.result = out

    d.button(ok_text, None, "primary", command=collect)
    d.button(cancel_text, None, "secondary", command=lambda: None)
    first = next((w for w in widgets.values() if isinstance(w, ctk.CTkEntry)), None)
    if first:
        d.after(150, first.focus_set)
    return d.run()


def _do_browse(e, fn) -> None:
    res = fn()
    if res:
        e.delete(0, "end")
        e.insert(0, res)


def show_text(parent, title: str, text: str, close_text: str, copy_text: str = "", width: int = 760,
              extra: list[tuple[str, Callable]] | None = None, height: int = 420) -> None:
    d = Dialog(parent, title, width)
    box = ctk.CTkTextbox(d.body, height=height, font=th.mono(12), fg_color=th.LOG_BG, border_color=th.BORDER,
                         border_width=1, text_color=th.TEXT, corner_radius=8, wrap="none")
    box.pack(fill="both", expand=True)
    box.insert("1.0", text)
    box.configure(state="disabled")
    d.button(close_text, None, "primary")
    if copy_text:
        def cp():
            parent.clipboard_clear()
            parent.clipboard_append(text)

        d.button(copy_text, None, "secondary", "copy", command=cp, keep=True)
    for t, fn in extra or []:
        d.button(t, None, "secondary", command=fn, keep=True)
    d.run()


def help_window(parent, title: str, items: list[tuple[str, str]], close_text: str, shortcuts: list[tuple[str, str]] | None = None,
                shortcuts_title: str = "") -> None:
    d = Dialog(parent, title, 760)
    sc = ctk.CTkScrollableFrame(d.body, fg_color=th.SURFACE, corner_radius=12, height=520)
    sc.pack(fill="both", expand=True)
    if shortcuts:
        c = ctk.CTkFrame(sc, fg_color=th.SURFACE2, corner_radius=10)
        c.pack(fill="x", padx=6, pady=6)
        label(c, shortcuts_title, 14, "bold").pack(fill="x", padx=14, pady=(10, 4))
        g = ctk.CTkFrame(c, fg_color="transparent")
        g.pack(fill="x", padx=14, pady=(0, 10))
        g.columnconfigure(1, weight=1)
        for i, (k, v) in enumerate(shortcuts):
            ctk.CTkLabel(g, text=k, font=th.mono(12), text_color=th.accent(), anchor="w", width=190).grid(row=i, column=0, sticky="w", pady=1)
            ctk.CTkLabel(g, text=v, font=F(12), text_color=th.MUTED, anchor="w", justify="left", wraplength=470).grid(row=i, column=1, sticky="w", pady=1)
    for head, body in items:
        c = ctk.CTkFrame(sc, fg_color=th.SURFACE2, corner_radius=10)
        c.pack(fill="x", padx=6, pady=6)
        label(c, head, 14, "bold", wraplength=640, justify="left").pack(fill="x", padx=14, pady=(10, 2))
        label(c, body, 12, color=th.MUTED, wraplength=640, justify="left").pack(fill="x", padx=14, pady=(0, 10))
    d.button(close_text, None, "primary")
    d.run()
