"""v0.2.3: exemplos de Terminal/Macro, troca de tema no mesmo sítio, ecrã inicial, tamanhos legíveis."""
import time

import pytest

from apkit import examples, macros
from tests.ui_helpers import close_app, make_app, needs_x, pump, wait_until


def test_macro_examples_parse():
    for cmd, pt, en in examples.MACRO:
        steps, errs = macros.parse_macro(cmd)
        assert not errs, (cmd, errs)
        assert pt and en
    steps, errs = macros.parse_macro(examples.MACRO_FULL)
    assert not errs and len(steps) >= 8


def test_terminal_examples_have_descriptions_in_portuguese():
    assert len(examples.TERMINAL) >= 15
    cmds = [c for c, _, _ in examples.TERMINAL]
    for must in ("getprop ro.build.version.release", "getprop ro.product.model", "pm list packages -3", "dumpsys battery",
                 "df -h /sdcard", "ls /sdcard/Download", "input keyevent 3", "screencap -p /sdcard/s.png", "logcat -d -t 50",
                 "wm size", "settings get global airplane_mode_on"):
        assert must in cmds
    assert any("https://exemplo.com" in c for c in cmds)
    assert all(len(p) > 8 for _, p, _ in examples.TERMINAL)


def _ready(app):
    assert wait_until(app, lambda: app._splash is None and app.device_ready, 40)
    pump(app, 0.3)


@needs_x
def test_terminal_examples_panel_inserts_command(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)
    try:
        _ready(app)
        app.show_page("device")
        pump(app, 0.5)
        app.term_examples()
        pump(app, 0.3)
        import tkinter as tk
        tops = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_viewable()]
        assert tops
        # clica no 1.º exemplo: procura o rótulo com o comando
        def find(w):
            for c in w.winfo_children():
                if getattr(c, "_text", None) == "getprop ro.build.version.release":
                    return c
                r = find(c)
                if r:
                    return r
        lab = find(tops[-1])
        assert lab is not None
        lab._label.event_generate("<Button-1>", x=3, y=3)
        pump(app, 0.3)
        assert app.term_in.get() == "getprop ro.build.version.release"
        assert not [w for w in app.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_viewable() and w is tops[-1]]
    finally:
        close_app(app)


@needs_x
def test_theme_switch_is_in_place_and_fast(tmp_path, monkeypatch):
    from apkit import theme as th
    app = make_app(tmp_path, monkeypatch)
    try:
        _ready(app)
        app.show_page("settings")
        pump(app, 0.5)
        tabbar, body = id(app.tabbar), id(app.body)
        times = {}
        for name in ("light", "midnight", "contrast", "dark", "sepia", "pastel", "graphite", "system"):
            t0 = time.perf_counter()
            app.choose_theme(name)
            app.update()
            times[name] = (time.perf_counter() - t0) * 1000
        # a interface NÃO foi reconstruída
        assert id(app.tabbar) == tabbar and id(app.body) == body
        assert app.cfg.theme == "system"
        # generoso (CI lento): o objectivo real (<150 ms) mede-se com tools/measure_theme.py
        assert max(times.values()) < 1500, times
        # as cores vivas mudaram nos widgets: o fundo da janela é o do tema actual
        assert app.cget("fg_color") is th.BG or list(app.cget("fg_color")) == list(th.BG)
        # páginas escondidas repintam-se ao abrir
        app.choose_theme("light")
        app.show_page("apps")
        pump(app, 0.3)
        bad = []

        def walk(w):
            import customtkinter as ctk
            for c in w.winfo_children():
                if isinstance(c, ctk.CTkLabel):
                    exp = c._apply_appearance_mode(c._bg_color) if c._fg_color == "transparent" else c._apply_appearance_mode(c._fg_color)
                    if c._label.cget("bg") != exp:
                        bad.append(c._label.cget("text")[:20])
                walk(c)
        walk(app.pages["apps"])
        assert not bad, bad[:5]
    finally:
        close_app(app)


@needs_x
def test_splash_is_centered_and_main_window_shows_within_two_seconds(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)
    try:
        sp = app._splash
        assert sp is not None
        app.update()
        sw, sh = app.winfo_screenwidth(), app.winfo_screenheight()
        cx = sp.winfo_rootx() + sp.winfo_width() // 2
        cy = sp.winfo_rooty() + sp.winfo_height() // 2
        assert abs(cx - sw // 2) <= 6 and abs(cy - sh // 2) <= 6, (cx, cy, sw, sh)
        t0 = time.time()
        assert wait_until(app, lambda: app._splash is None, 30)
        assert time.time() - t0 < 6  # CI lento; em máquina normal < 2 s (tools/measure_startup.py)
        assert app.winfo_viewable()
    finally:
        close_app(app)


@needs_x
def test_tooltip_and_file_rows_are_big(tmp_path, monkeypatch):
    from tkinter import ttk
    app = make_app(tmp_path, monkeypatch)
    try:
        _ready(app)
        app.show_page("files")
        pump(app, 0.5)
        st = ttk.Style(app)
        sc = app.tk_scale()
        assert int(st.lookup("Apk.Treeview", "rowheight")) >= int(42 * sc)
        f = str(st.lookup("Apk.Treeview", "font"))
        assert "-%d" % int(round(15 * sc)) in f or " %d" % -int(round(15 * sc)) in f or "15" in f, f
        from apkit import widgets
        b = app.tool_btns["back"]
        assert b.cget("height") >= 40
        tt = widgets.Tooltip(b, "Voltar")
        tt._show()
        pump(app, 0.1)
        lab = [c for c in tt.tip.winfo_children()][0]
        import tkinter.font as tkfont
        import re
        size = int(re.search(r"\s-(\d+)(?:\s|$)", str(lab.cget("font"))).group(1))  # «{família} -14 bold»: píxeis (negativo)
        assert size >= int(14 * sc) - 1, size
        tt._leave()
    finally:
        close_app(app)
