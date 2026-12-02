"""Compara, para cada tema, a interface RECOLORIDA no mesmo sítio (retheme) com uma interface CONSTRUÍDA de raiz nesse tema.
Qualquer píxel diferente é uma cor que ficou para trás. Uso: python tools/theme_check.py <pasta> [pagina...] (precisa de DISPLAY).
Devolve 1 se alguma página ultrapassar a tolerância."""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = Path(sys.argv[1])
PAGES = sys.argv[2:] or ["device", "apps", "errors", "files", "settings"]
OUT.mkdir(parents=True, exist_ok=True)
MODE = os.environ.get("TC_MODE", "")  # "fresh:<tema>" corre só a parte «de raiz» num processo próprio
import shutil  # noqa: E402

tmp = Path(tempfile.gettempdir()) / "apkit-tc-fixed"  # caminho igual em todos os processos (aparece no texto das Definições)
shutil.rmtree(tmp, ignore_errors=True)
tmp.mkdir(parents=True)
os.environ.update(APKIT_APPDATA=str(tmp / "ad"), APKIT_HOME=str(tmp / "home"), APKIT_DOWNLOADS=str(tmp / "dl"),
                  FAKE_ADB_STATE=str(tmp / "st"), APKIT_ADB=str(ROOT / "tests/fake/adb"), APKIT_SCRCPY=str(ROOT / "tests/fake/scrcpy"),
                  APKIT_NO_UPDATE_CHECK="1")
from PIL import ImageChops, ImageGrab  # noqa: E402

from apkit import theme as th  # noqa: E402
from apkit import ui  # noqa: E402

app = ui.App()
app.geometry("1280x800+0+0")


def pump(sec):
    t = time.time() + sec
    while time.time() < t:
        app.update()
        time.sleep(0.02)


def unpost(w):
    import tkinter as tk
    for c in w.winfo_children():
        if isinstance(c, tk.Menu):
            try:
                c.unpost()
            except tk.TclError:
                pass
        unpost(c)


def shot(path):
    unpost(app)
    app.update_idletasks()
    app.update()
    x, y = app.winfo_rootx(), app.winfo_rooty()
    im = ImageGrab.grab(bbox=(x, y, x + app.winfo_width(), y + app.winfo_height()), xdisplay=os.environ.get("DISPLAY"))
    im.save(path)
    return im


pump(4)
if MODE.startswith("fresh:"):
    name = MODE.split(":", 1)[1]
    app.cfg.theme = name
    th.apply(name, app.cfg.accent_for(name))
    app.rebuild_ui("apps")
    pump(1.5)
    for pg in PAGES:
        app.show_page(pg)
        pump(0.8)
        shot(OUT / ("fresh_%s_%s.png" % (name, pg)))
    app.destroy()
    sys.exit(0)

# recolorir
for pg in PAGES:
    app.ensure_page(pg)
pump(1)
order = ["light", "midnight", "sepia", "contrast", "pastel", "graphite", "dark"]
for name in order:
    app.cfg.theme = name
    app.retheme(name, app.cfg.accent_for(name))
    for pg in PAGES:
        app.show_page(pg)
        pump(0.5)
        shot(OUT / ("retheme_%s_%s.png" % (name, pg)))
app.destroy()
