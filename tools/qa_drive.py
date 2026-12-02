"""QA visual headless (v0.2): corre o APKit sob Xvfb com adb/scrcpy falsos e tira capturas.

Uso (ver tools/qa.sh): python tools/qa_drive.py <pasta_de_saida> [passos,separados,por,virgula]
Só serve para QA na box/CI; não faz parte do .exe.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/apkit-qa")
ONLY = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
OUT.mkdir(parents=True, exist_ok=True)

from apkit import ui  # noqa: E402
from apkit import theme as th  # noqa: E402

app = ui.App()


def pump(sec=0.5):
    t0 = time.time()
    while time.time() - t0 < sec:
        app.update()
        time.sleep(0.03)


def wait_until(cond, timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.update()
        if cond():
            return True
        time.sleep(0.05)
    return False


def unpost_menus(w=None):
    """No Xvfb sem gestor de janelas os menus do customtkinter ficam mapeados em (0,0): esconde-os."""
    import tkinter as tk
    for c in (w or app).winfo_children():
        if isinstance(c, tk.Menu):
            try:
                c.unpost()
            except tk.TclError:
                pass
        unpost_menus(c)


def shot(name, wait=0.6):
    pump(wait)
    unpost_menus()
    pump(0.1)
    app.update_idletasks()
    ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).crop((app.winfo_rootx(), app.winfo_rooty(), app.winfo_rootx() + app.winfo_width(), app.winfo_rooty() + app.winfo_height())).save(OUT / (name + ".png"))
    print("shot", name, flush=True)


def full(name, wait=0.6):
    pump(wait)
    ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).save(OUT / (name + ".png"))
    print("shot", name, flush=True)


def want(n):
    return ONLY is None or n in ONLY



import json  # noqa: E402

import customtkinter as ctk  # noqa: E402
import tkinter as tk  # noqa: E402

STATE = Path(os.environ["FAKE_ADB_STATE"]) / "state.json"
HOME = Path(os.environ["APKIT_HOME"])
DL = Path(os.environ.get("APKIT_DOWNLOADS", "/tmp/apkit-dl"))
results: dict = {}


def state(**kw):
    s = json.loads(STATE.read_text()) if STATE.exists() else {"mode": "device", "installed": {}, "running": {}}
    s.update(kw)
    STATE.write_text(json.dumps(s))


_names: list[str] = []
_seen = [0]


def _watch():
    tops = [w for w in app.winfo_children() if isinstance(w, ctk.CTkToplevel)]
    if tops:
        _seen[0] += 1
        if _seen[0] >= 4:
            _seen[0] = 0
            name = _names.pop(0) if _names else "dialog-%d" % int(time.time())
            shot(name, 0.2)
            for w in tops:
                w.destroy()
    else:
        _seen[0] = 0
    app.after(250, _watch)


def modal(name, fn, delay=0):
    """Chama `fn` (abre um diálogo modal, talvez só depois de uma tarefa em segundo plano); o vigia fotografa e fecha."""
    _names.append(name)
    app.after(10, fn)
    wait_until(lambda: False, 0.1)
    t0 = time.time()
    while time.time() - t0 < 25 and name in _names:
        app.update()
        time.sleep(0.05)


def menu_shot(name, opener, delay=0.7):
    opener()
    shot(name, delay)
    for m in list(app._menus):
        m.close()


app.after(300, _watch)
# --- splash (a janela principal ainda está escondida)
pump(0.5)
if want("splash"):
    full("01-splash", 0.5)
pump(2.0)
wait_until(lambda: app.device_ready, 25)
pump(2.5)
for step in ("main",):
    pass
if want("main"):
    app.show_page("apps")
    shot("02-apps")
if want("device"):
    app.show_page("device")
    shot("04-device", 2.5)
if want("errors"):
    app.show_page("errors")
    shot("05-errors", 1.5)
if want("files"):
    app.show_page("files")
    shot("06-files", 3)
if want("settings"):
    app.show_page("settings")
    shot("07-settings", 1.0)

if want("flow"):
    app.show_page("apps")
    state(crash_on_launch={"com.cleandays.cleandays": True})
    ents = {e.package: e for e in app.cfg.apps}
    cd = ents["com.cleandays.cleandays"]
    app.select_app(cd.package)
    app.install_entry(cd)
    ok = wait_until(lambda: app.pkg_info.get(cd.package), 60)
    results["installed"] = bool(ok)
    pump(1.5)
    shot("08-apps-installed")
    app.open_app(cd)
    results["crash"] = wait_until(lambda: app.counts["crash"] >= 1, 20)
    app.show_page("errors")
    shot("09-errors-crash", 1.5)
    menu_shot("10-export-menu", app.export_menu)
    app.show_page("apps")
    # menu "Mais" do cartão
    card = next(c for c in app.cards.values() if c.entry.package == cd.package) if hasattr(app, "cards") else None
    if card is not None:
        menu_shot("11-more-menu", lambda: app.app_menu(cd, card.b_more))
    modal("12-app-info", lambda: app.app_info(cd))
    modal("13-permissions", lambda: app.app_permissions(cd))
    # capturas e gravação
    app.take_screenshot()
    results["shot"] = wait_until(lambda: app._thumb is not None, 20)
    shot("14-screenshot-thumb", 0.6)
    app.toggle_record()
    wait_until(lambda: app.rec is not None, 20)
    pump(3.5)
    app.record_tick()
    shot("15-recording", 0.3)
    modal("16-video-saved", app.toggle_record)
    pump(1)
    # menu de contexto no ecrã
    menu_shot("17-context-menu", lambda: app.mirror_context(app.host.winfo_rootx() + 90, app.host.winfo_rooty() + 200))
    modal("18-inspect", lambda: app.inspect_at((540, 300)))
    results["downloads"] = sorted(str(p.relative_to(DL)) for p in DL.rglob("*") if p.is_file()) if DL.exists() else []

if want("dialogs"):
    modal("19-help", app.show_help)
    app.show_page("device")
    modal("20-wireless", app.wireless_dialog)
    modal("21-about", app.about_dialog)

if want("themes"):
    for name in th.THEME_NAMES:
        app.cfg.theme = name
        th.apply(name, app.cfg.accent_for(name))
        app.rebuild_ui("apps")
        shot("theme-" + name, 1.0)
        app.show_page("settings")
        shot("theme-settings-" + name, 0.8)
    app.cfg.theme = "dark"
    th.apply("dark", app.cfg.accent_for("dark"))
    app.rebuild_ui("apps")
    pump(1)

if want("light"):
    app.cfg.theme = "light"
    th.apply("light", app.cfg.accent_for("light"))
    app.rebuild_ui("apps")
    pump(1)
    shot("03-light-apps")
    app.show_page("errors")
    shot("03b-light-errors")

if want("hide"):
    app.toggle_mirror_panel()
    app.show_page("apps")
    shot("22-mirror-hidden", 1)
    app.toggle_mirror_panel()

if want("nophone"):
    state(mode="none")
    wait_until(lambda: not app.device_ready, 12)
    shot("23-no-phone", 1.5)
    state(mode="device")

(OUT / "results.json").write_text(json.dumps(results, indent=2, default=str))
print("done", json.dumps(results, default=str), flush=True)
app.shutdown_mirror()
app.destroy()
