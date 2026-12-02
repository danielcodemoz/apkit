"""QA de geometria (v0.2.1): abre o APKit num ecrã de LxA píxeis com escala S (1.0/1.25/1.5), percorre os separadores,
tira capturas e corre o verificador de sobreposições/cortes.

Uso: python tools/qa_layout.py <largura> <altura> <escala> <pasta_de_saida> [mirror]   (precisa de DISPLAY)
Só serve para QA; sai com código 1 se houver problemas.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

W, H, S, OUT = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]), Path(sys.argv[4])
MIRROR = len(sys.argv) > 5 and sys.argv[5] == "mirror"
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
tmp = Path(tempfile.mkdtemp(prefix="apkit-lay-"))
os.environ.update(APKIT_APPDATA=str(tmp / "ad"), APKIT_HOME=str(tmp / "home"), APKIT_DOWNLOADS=str(tmp / "dl"),
                  FAKE_ADB_STATE=str(tmp / "st"), APKIT_ADB=str(root / "tests/fake/adb"), APKIT_SCRCPY=str(root / "tests/fake/scrcpy"))
(tmp / "home" / "APK-teste").mkdir(parents=True)
for n in ("MeuPredio", "CleanDays", "StatusGo"):
    src = Path("/tmp/apkit-home/APK-teste") / (n + ".apk")
    if src.exists():
        shutil.copy(src, tmp / "home" / "APK-teste")
OUT.mkdir(parents=True, exist_ok=True)

import customtkinter as ctk  # noqa: E402
from PIL import ImageGrab  # noqa: E402

ctk.set_widget_scaling(S)
ctk.set_window_scaling(S)
from apkit import layout_check, ui  # noqa: E402

app = ui.App()


def pump(sec):
    t0 = time.time()
    while time.time() - t0 < sec:
        app.update()
        time.sleep(0.03)


def unpost(w):
    import tkinter as tk
    for c in w.winfo_children():
        if isinstance(c, tk.Menu):
            try:
                c.unpost()
            except tk.TclError:
                pass
        unpost(c)


t0 = time.time()
while time.time() - t0 < 25 and not app.device_ready:
    app.update()
    time.sleep(0.05)
THEME = os.environ.get("QA_THEME", "")
if THEME:
    from apkit import theme as th
    app.cfg.theme = THEME
    th.apply(THEME, app.cfg.accent_for(THEME))
    app.rebuild_ui("apps")
app.geometry("%dx%d+0+0" % (int(W / S), int(H / S)))
pump(1.5)
if MIRROR:
    app.cfg.mirror_visible = True
    app.apply_mirror_visibility()
    app.after(10, app.toggle_mirror)
    pump(2.5)
bad = 0
tag = "%dx%d@%d" % (W, H, round(S * 100))
for page in ("device", "apps", "errors", "files", "settings"):
    app.show_page(page)
    pump(1.2)
    unpost(app)
    pump(0.2)
    issues = layout_check.check(app)
    if os.environ.get("QA_DEBUG") and issues:
        from apkit.widgets import Flow

        def flows(w):
            for c in w.winfo_children():
                if isinstance(c, Flow):
                    print("   FLOW", c.winfo_width(), c.winfo_rootx(), c._sig, c._job, [(i.winfo_rootx() - c.winfo_rootx(), i.winfo_width(), i.winfo_reqwidth()) for i in c.items], flush=True)
                    c._sig = None
                    c.relayout()
                    app.update()
                    print("   AFTER", c.winfo_width(), [(i.winfo_rootx() - c.winfo_rootx(), i.winfo_width()) for i in c.items], flush=True)
                flows(c)
        flows(app.pages[page])
    ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).crop(
        (app.winfo_rootx(), app.winfo_rooty(), app.winfo_rootx() + app.winfo_width(), app.winfo_rooty() + app.winfo_height())
    ).save(OUT / ("%s-%s%s%s.png" % (tag, page, "-mirror" if MIRROR else "", "-" + THEME if THEME else "")))
    print("%s %-9s %s" % (tag, page, "OK" if not issues else "%d problema(s)" % len(issues)), flush=True)
    for i in issues:
        print("    -", i, flush=True)
    bad += len(issues)
app.destroy()
sys.exit(1 if bad else 0)
