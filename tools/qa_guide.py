"""QA dos modais (v0.2.5): abre o guia de primeira ligação, o assistente sem fios e o emparelhamento, e fotografa cada passo.

Uso: python tools/qa_guide.py <largura> <altura> <escala> <pasta_de_saida> <claro|escuro>   (precisa de DISPLAY; só QA)"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

W, H, S, OUT, THEME = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]), Path(sys.argv[4]), sys.argv[5]
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / "tests"))
tmp = Path(tempfile.mkdtemp(prefix="apkit-guide-"))
os.environ.update(APKIT_APPDATA=str(tmp / "ad"), APKIT_HOME=str(tmp / "home"), APKIT_DOWNLOADS=str(tmp / "dl"),
                  FAKE_ADB_STATE=str(tmp / "st"), APKIT_ADB=str(root / "tests/fake/adb"), APKIT_SCRCPY=str(root / "tests/fake/scrcpy"))
OUT.mkdir(parents=True, exist_ok=True)
(tmp / "st").mkdir(parents=True)


def set_state(**kw):
    p = tmp / "st" / "state.json"
    s = json.loads(p.read_text()) if p.exists() else {"mode": "device", "installed": {}, "running": {}, "logs": []}
    s.update(kw)
    p.write_text(json.dumps(s))


set_state(mode="none", mdns=[["adb-X-1", "_adb-tls-pairing._tcp.", "192.168.1.23:41221"]])
import customtkinter as ctk  # noqa: E402
from PIL import ImageGrab  # noqa: E402

ctk.set_widget_scaling(S)
ctk.set_window_scaling(S)
from apkit import guide, theme as th, ui, ui_guide  # noqa: E402

app = ui.App()
PHONES = []
app._guide_probe = lambda: list(PHONES)
app.cfg.theme = "dark" if THEME == "escuro" else "light"
th.apply(app.cfg.theme, app.cfg.accent_for(app.cfg.theme))
app.rebuild_ui("apps")
app.geometry("%dx%d+0+0" % (int(W / S), int(H / S)))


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


def shot_app(name):
    unpost(app)
    app.update()
    x, y = app.winfo_rootx(), app.winfo_rooty()
    ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).crop((x, y, x + app.winfo_width(), y + app.winfo_height())).save(OUT / ("%s_%s.png" % (name, THEME)))


def snap(win, name):
    pump(0.5)
    win.update_idletasks()
    x, y, w, h = win.winfo_rootx(), win.winfo_rooty(), win.winfo_width(), win.winfo_height()
    ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).crop((x, y, x + w, y + h)).save(OUT / ("%s_%s.png" % (name, THEME)))
    print("ok", name, w, h)
    # geometria: nada do conteúdo pode ficar para lá do rodapé
    need = win.winfo_reqheight()
    if need > h + 2:
        print("PROBLEMA: %s precisa de %d px e só tem %d" % (name, need, h))


pump(2.5)
g = app._guide
assert g is not None, "o guia devia abrir sozinho no primeiro arranque"
snap(g, "g1_cabo")
shot_app("primeiro_arranque_completo")
g.close()
pump(0.6)
shot_app("primeiro_arranque_vazio")
print("apps na lista:", len(app.cfg.apps), "| wifi_last:", app.cfg.wifi_last, "| pasta do programa limpa:",
      not any(root.glob("*.json")))
g = app.guide_open(0)
PHONES.append(guide.UsbPhone("22d9", "CPH2669", "oppo"))
for _ in range(60):
    if app._guide_state == "usb_no_debug":
        break
    pump(0.25)
g.show(1)
snap(g, "g2_depuracao_oppo")
g.brand.set(guide.BRAND_NAMES["samsung"])
g._paint_brand()
snap(g, "g2_depuracao_samsung")
set_state(mode="unauthorized")
for _ in range(40):
    if app._guide_state == "unauthorized":
        break
    pump(0.25)
g.show(2)
snap(g, "g3_autorizar")
set_state(mode="device")
for _ in range(60):
    if app._guide_state == "ready":
        break
    pump(0.25)
g.show(3)
pump(2.5)
snap(g, "g4_preparar")
g.show(4)
snap(g, "g5_semfios")
g.show(5)
snap(g, "g6_pronto")
g.close()
app.update()

app.wireless_open(0)
wz = app._wiz
snap(wz, "w1_cabo")
wz.show(1)
snap(wz, "w2_ligar")
ui_guide.wireless.local_ips = lambda: ["192.168.1.10"]
wz.run_setup()
for _ in range(80):
    if wz.outcome:
        break
    pump(0.25)
snap(wz, "w2_ligar_resultado")
wz.show(2)
snap(wz, "w3_pronto")
wz.close()
g = app.guide_open(5)
snap(g, "g6_pronto_semfios")
g.close()

# rede diferente
ui_guide.wireless.local_ips = lambda: ["10.0.0.5"]
app.wireless_open(1)
wz = app._wiz
wz.run_setup()
for _ in range(80):
    if wz.outcome:
        break
    pump(0.25)
snap(wz, "w2_outra_rede")
wz.close()

pw = ui_guide.PairWizard(app)
snap(pw, "p1_intro")
pw.show(1)
pw.search()
pump(2.0)
pw.code.set("123456")
snap(pw, "p2_formulario")
pw.close()
app.show_page("settings")
pump(1.5)
app.update()
shot_app("definicoes")
app._on_close()
