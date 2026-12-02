"""Auditoria automática (v0.2.1): carrega em TODOS os botões/interruptores/opções de cada separador e em TODOS os itens
dos menus (adb/scrcpy falsos, diálogos respondidos automaticamente) e exige que nada lance excepções nem fique registado
como erro. Apanha o tipo de bug que só aparece quando alguém clica."""
import logging
import os
import sys
import tkinter as tk

import customtkinter as ctk
import pytest

sys.path.insert(0, os.path.dirname(__file__))
from ui_helpers import close_app, make_app, needs_x, pump, wait_until  # noqa: E402

pytestmark = needs_x


class Catch(logging.Handler):
    def __init__(self):
        super().__init__(logging.ERROR)
        self.records = []

    def emit(self, record):
        self.records.append(record)


@pytest.fixture()
def exercised(tmp_path, monkeypatch):
    from apkit import dialogs, widgets
    from tkinter import filedialog

    # diálogos: respondem sozinhos (botão não-perigoso), formulários cancelam, selectores de ficheiros cancelam
    monkeypatch.setattr(dialogs, "ask", lambda parent, title, msg, buttons, width=520: next((b[0] for b in buttons if b[2] != "danger"), buttons[0][0]))
    monkeypatch.setattr(dialogs.Dialog, "run", lambda self, max_h=0.88: (self.update_idletasks(), self.destroy(), None)[-1])
    monkeypatch.setattr(dialogs, "form", lambda *a, **k: None)
    monkeypatch.setattr(dialogs, "show_text", lambda *a, **k: None)
    monkeypatch.setattr(dialogs, "help_window", lambda *a, **k: None)
    for n in ("askopenfilename", "askopenfilenames", "askdirectory", "asksaveasfilename"):
        monkeypatch.setattr(filedialog, n, lambda *a, **k: "")
    app = make_app(tmp_path, monkeypatch)
    menus = []

    def show(self, x, y):
        menus.append(self)  # não abre: quem testa chama os itens

    monkeypatch.setattr(widgets.PopupMenu, "show", show)
    h = Catch()
    logging.getLogger().addHandler(h)
    logging.getLogger().setLevel(logging.INFO)
    yield app, menus, h
    logging.getLogger().removeHandler(h)
    close_app(app)


def _clickables(w, out):
    for c in w.winfo_children():
        if isinstance(c, (ctk.CTkButton, ctk.CTkSwitch, ctk.CTkCheckBox, ctk.CTkSegmentedButton, ctk.CTkOptionMenu)):
            out.append(c)
        if isinstance(c, (tk.Toplevel, tk.Menu)):
            continue
        _clickables(c, out)
    return out


def _fire(wdg):
    try:
        if isinstance(wdg, ctk.CTkSegmentedButton):
            vals = wdg.cget("values")
            if vals:
                wdg.set(vals[-1])
                cmd = wdg.cget("command")
                if cmd:
                    cmd(vals[-1])
        elif isinstance(wdg, ctk.CTkOptionMenu):
            vals = wdg.cget("values")
            cmd = wdg.cget("command")
            if vals and cmd:
                cmd(vals[0])
        elif isinstance(wdg, (ctk.CTkSwitch, ctk.CTkCheckBox)):
            wdg.toggle()
        else:
            wdg.invoke()
    except tk.TclError:
        pass  # widget destruído entretanto (reconstrução da interface): normal


def _run_menus(app, menus):
    while menus:
        m = menus.pop(0)
        for it in m.items:
            cmd = it.get("command")
            if cmd and it.get("enabled", True):
                cmd()
                pump(app, 0.05)


def test_every_button_and_menu_item_runs_without_errors(exercised):
    app, menus, h = exercised
    assert wait_until(app, lambda: app.device_ready, 40)
    app.cfg.experimental = True  # também as funções experimentais
    app.rebuild_ui("apps")
    pump(app, 0.5)
    skipped = {"Repor", "Reset"}
    for page in ("apps", "device", "errors", "files", "settings"):
        app.show_page(page)
        pump(app, 0.4)
        n = idx = 0
        while True:
            items = _clickables(app.pages[page], [])  # recolhe de novo: a interface pode ter sido reconstruída
            if idx >= len(items):
                break
            b = items[idx]
            idx += 1
            try:
                if not b.winfo_exists():
                    continue
                label = b.cget("text") if isinstance(b, (ctk.CTkButton, ctk.CTkSwitch)) else ""
            except tk.TclError:
                continue
            if any(s in (label or "") for s in skipped):
                continue
            print("CLICK", page, repr(label), flush=True)
            _fire(b)
            n += 1
            pump(app, 0.08)
            _run_menus(app, menus)
        assert n > 3, "a página %s quase não tem controlos clicáveis" % page
    # a coluna do espelho e a barra de cima
    for b in _clickables(app.mcol, []) + _clickables(app.tabbar, []):
        try:
            if b.winfo_exists():
                _fire(b)
                pump(app, 0.08)
                _run_menus(app, menus)
        except tk.TclError:
            pass
    app.stop_mirror()
    pump(app, 0.5)
    bad = [(r.name, r.getMessage(), (r.exc_info or (0, 0, 0))[1]) for r in h.records]
    assert not bad, bad
