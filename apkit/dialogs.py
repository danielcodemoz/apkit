"""Caixas de diálogo modais no estilo do APKit."""
from __future__ import annotations

import customtkinter as ctk

from . import theme as th


def _font(size=14, weight="normal"):
    return ctk.CTkFont(family=th.FONT, size=size, weight=weight)


def _center(win, parent, w, h):
    try:
        parent.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
        win.geometry("%dx%d+%d+%d" % (w, h, max(x, 0), max(y, 0)))
    except Exception:
        win.geometry("%dx%d" % (w, h))


def _modal(win, parent):
    win.transient(parent)
    try:
        win.wait_visibility()
        win.grab_set()
    except Exception:
        pass
    win.focus_force()
    parent.wait_window(win)


def ask(parent, title: str, message: str, buttons: list[tuple[str, str, str]], width: int = 520) -> str:
    """Mostra uma mensagem; `buttons` = [(id, texto, estilo)] com estilo primary|danger|ghost.
    Devolve o id do botão carregado (ou o último id se a janela for fechada)."""
    result = {"v": buttons[-1][0]}
    win = ctk.CTkToplevel(parent)
    win.title(title)
    win.configure(fg_color=th.BG)
    win.resizable(False, False)
    lines = sum(len(part) // 60 + 1 for part in message.split("\n"))
    h = min(150 + lines * 21, 640)
    _center(win, parent, width, h)

    ctk.CTkLabel(win, text=title, font=_font(19, "bold"), text_color=th.YELLOW, anchor="w").pack(
        fill="x", padx=24, pady=(20, 6)
    )
    ctk.CTkLabel(
        win, text=message, font=_font(14), text_color=th.TEXT, anchor="w", justify="left", wraplength=width - 52
    ).pack(fill="x", anchor="n", padx=24, pady=(0, 10))
    row = ctk.CTkFrame(win, fg_color="transparent")
    row.pack(fill="x", padx=24, pady=(0, 20))

    def choose(v):
        result["v"] = v
        win.destroy()

    for bid, text, style in reversed(buttons):
        kw = dict(fg_color=th.TEAL, hover_color=th.TEAL_HOVER, text_color="white")
        if style == "danger":
            kw = dict(fg_color=th.RED, hover_color=th.RED_HOVER, text_color="white")
        elif style == "ghost":
            kw = dict(fg_color=th.TEAL_SOFT, hover_color=th.BORDER, text_color=th.TEXT)
        elif style == "accent":
            kw = dict(fg_color=th.YELLOW, hover_color=th.YELLOW_HOVER, text_color="#1F2937")
        ctk.CTkButton(row, text=text, height=40, corner_radius=12, font=_font(14, "bold"),
                      command=lambda b=bid: choose(b), **kw).pack(side="right", padx=(8, 0))
    _modal(win, parent)
    return result["v"]


def form(parent, title: str, fields: list[tuple[str, str, str]], ok_text: str, cancel_text: str,
         browse=None, browse_text: str = "...") -> dict | None:
    """Formulário simples. fields = [(chave, rótulo, valor_inicial)].
    `browse(chave) -> str|None` acrescenta um botão ao lado do campo 'apk'."""
    out: dict = {"v": None}
    win = ctk.CTkToplevel(parent)
    win.title(title)
    win.configure(fg_color=th.BG)
    win.resizable(False, False)
    _center(win, parent, 560, 120 + 78 * len(fields))
    ctk.CTkLabel(win, text=title, font=_font(19, "bold"), text_color=th.YELLOW, anchor="w").pack(
        fill="x", padx=24, pady=(20, 8)
    )
    entries: dict[str, ctk.CTkEntry] = {}
    for key, label, val in fields:
        ctk.CTkLabel(win, text=label, font=_font(13), text_color=th.MUTED, anchor="w").pack(fill="x", padx=24)
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=24, pady=(2, 10))
        e = ctk.CTkEntry(row, height=38, corner_radius=10, font=_font(14), fg_color=th.SURFACE, border_color=th.BORDER)
        e.pack(side="left", fill="x", expand=True)
        e.insert(0, val)
        entries[key] = e
        if browse and key == "apk":
            def do_browse(k=key):
                res = browse(entries)
                if res:
                    pass
            ctk.CTkButton(row, text=browse_text, width=110, height=38, corner_radius=10, font=_font(13, "bold"),
                          fg_color=th.TEAL_SOFT, hover_color=th.BORDER, command=do_browse).pack(side="left", padx=(8, 0))
    btns = ctk.CTkFrame(win, fg_color="transparent")
    btns.pack(fill="x", padx=24, pady=(4, 18))

    def ok():
        out["v"] = {k: e.get().strip() for k, e in entries.items()}
        win.destroy()

    ctk.CTkButton(btns, text=ok_text, height=40, corner_radius=12, font=_font(14, "bold"),
                  fg_color=th.TEAL, hover_color=th.TEAL_HOVER, command=ok).pack(side="right")
    ctk.CTkButton(btns, text=cancel_text, height=40, corner_radius=12, font=_font(14, "bold"),
                  fg_color=th.TEAL_SOFT, hover_color=th.BORDER, command=win.destroy).pack(side="right", padx=8)
    _modal(win, parent)
    return out["v"]


def help_window(parent, title: str, items: list[tuple[str, str]], close_text: str) -> None:
    win = ctk.CTkToplevel(parent)
    win.title(title)
    win.configure(fg_color=th.BG)
    _center(win, parent, 700, 640)
    ctk.CTkLabel(win, text=title, font=_font(22, "bold"), text_color=th.YELLOW, anchor="w").pack(
        fill="x", padx=24, pady=(18, 6)
    )
    sc = ctk.CTkScrollableFrame(win, fg_color=th.SURFACE, corner_radius=16)
    sc.pack(fill="both", expand=True, padx=20, pady=(0, 10))
    for head, body in items:
        card = ctk.CTkFrame(sc, fg_color=th.CARD, corner_radius=14)
        card.pack(fill="x", padx=6, pady=6)
        ctk.CTkLabel(card, text=head, font=_font(15, "bold"), text_color=th.TEXT, anchor="w", justify="left",
                     wraplength=600).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(card, text=body, font=_font(13), text_color=th.MUTED, anchor="w", justify="left",
                     wraplength=600).pack(fill="x", padx=16, pady=(0, 12))
    ctk.CTkButton(win, text=close_text, height=40, corner_radius=12, font=_font(14, "bold"),
                  fg_color=th.TEAL, hover_color=th.TEAL_HOVER, command=win.destroy).pack(pady=(0, 16))
    win.transient(parent)
    try:
        win.after(100, win.focus_force)
    except Exception:
        pass
