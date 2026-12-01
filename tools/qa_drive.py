"""QA headless: corre o APKit sob Xvfb com o adb falso e tira capturas de ecrã.

Uso (ver tools/qa.sh):  python tools/qa_drive.py <pasta_de_saida>
Só serve para QA visual na box/CI; não faz parte do .exe.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/apkit-qa")
OUT.mkdir(parents=True, exist_ok=True)
STATE = Path(os.environ["FAKE_ADB_STATE"]) / "state.json"
HOME = Path(os.environ["APKIT_HOME"])

from apkit import ui  # noqa: E402

app = ui.App()
results: dict[str, object] = {}


def state(**kw):
    s = json.loads(STATE.read_text()) if STATE.exists() else {"mode": "device", "installed": {}, "running": {}}
    s.update(kw)
    STATE.write_text(json.dumps(s))


def shot(name):
    app.update_idletasks()
    ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).crop((0, 0, app.winfo_width() + 4, app.winfo_height() + 4)).save(
        OUT / (name + ".png"))
    print("shot", name, flush=True)


steps = []


def step(delay):
    def deco(fn):
        steps.append((delay, fn))
        return fn
    return deco


def wait_until(cond, timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.update()
        if cond():
            return True
        time.sleep(0.05)
    return False


def pump(sec):
    t0 = time.time()
    while time.time() - t0 < sec:
        app.update()
        time.sleep(0.03)


def close_dialogs():
    import customtkinter as ctk
    for w in app.winfo_children():
        if isinstance(w, ctk.CTkToplevel):
            w.destroy()


_dlg_name = [None]
_dlg_n = [0]


def _dialog_watcher():
    import customtkinter as ctk
    tops = [w for w in app.winfo_children() if isinstance(w, ctk.CTkToplevel)]
    if tops:
        # dá tempo a desenhar e depois fotografa e fecha
        _dlg_n[0] += 1
        if _dlg_n[0] >= 3:
            _dlg_n[0] = 0
            name = _dlg_name[0] or "dialog-%d" % int(time.time())
            _dlg_name[0] = None
            shot(name)
            for w in tops:
                w.destroy()
    else:
        _dlg_n[0] = 0
    app.after(200, _dialog_watcher)


def run():
    app.after(200, _dialog_watcher)
    pump(1.0)
    state(mode="none")
    wait_until(lambda: not app.device_ready and app.device is None, 8)
    pump(0.5)
    shot("01-sem-telemovel")
    state(mode="unauthorized")
    wait_until(lambda: app.device is not None and app.device.state == "unauthorized", 8)
    pump(0.5)
    shot("02-unauthorized")
    state(mode="device", crash_on_launch={"com.statusgo.app.debug": True})
    assert wait_until(lambda: app.device_ready and app.dev_info.get("name"), 10), "device not ready"
    wait_until(lambda: "com.meupredio.app" in app.pkg_info, 10)
    pump(0.5)
    shot("03-ligado-nada-instalado")
    results["device_name"] = app.dev_info.get("name")
    results["dnd_enabled"] = app._dnd

    # arrastar e largar (simulado): instala os 3 APK
    apkdir = HOME / "APK-teste"
    app.handle_files([str(apkdir / "CleanDays.apk"), str(apkdir / "StatusGo.apk"), str(apkdir / "MeuPredio.apk")])
    assert wait_until(lambda: all(app.pkg_info.get(p) for p in
                                  ("com.cleandays.cleandays", "com.statusgo.app.debug", "com.meupredio.app")), 40), \
        "install via drop failed: %r" % app.pkg_info
    results["installed"] = {k: (v.version_name, v.version_code) for k, v in app.pkg_info.items() if v}
    pump(1.0)
    shot("04-instalados")

    # abrir StatusGo -> crash no painel de erros
    sg = app.cfg.find("com.statusgo.app.debug")
    app.select_app("com.statusgo.app.debug")
    app.open_app(sg)
    assert wait_until(lambda: app.counts["crash"] >= 1, 15), "crash not captured"
    pump(0.5)
    results["crash_lines"] = list(app.log_lines)
    shot("05-erros-crash")

    # lista de verificação
    app._on_tab(app.tab_seg._value_list[1] if hasattr(app.tab_seg, "_value_list") else "Lista de verificação")
    pump(0.3)
    for i in ("opens", "texts", "rotate"):
        app.chk_vars[i].set(True)
        app._on_check(i)
    app.chk_entry.insert(0, "Login com Google")
    app.add_check_item()
    pump(0.5)
    shot("06-checklist")
    results["checklist_file"] = [p.name for p in (Path(os.environ["APKIT_APPDATA"]) / "APKit" / "checklists").glob("*.json")]
    app._on_tab(app.tab_seg._value_list[0])

    # captura de ecrã
    app.take_screenshot()
    assert wait_until(lambda: app._thumb is not None, 15), "screenshot failed"
    pump(0.5)
    shot("07-captura-thumb")
    results["shots"] = [p.name for p in (HOME / "APK-teste" / "capturas").glob("*.png")]

    # gravar vídeo 2 s
    app.toggle_record()
    pump(2.2)
    shot("08-gravar")
    app.toggle_record()
    _dlg_name[0] = "08b-video-guardado"
    wait_until(lambda: not app._rec_finishing and app.recorder is None, 15)
    pump(1.5)
    results["videos"] = [p.name for p in (HOME / "APK-teste" / "videos").glob("*.mp4")]
    close_dialogs()

    # relatório (o diálogo é modal: fecha-se por temporizador)
    _dlg_name[0] = "09-relatorio-guardado"
    app.save_report()
    results["reports"] = [p.name for p in (HOME / "APK-teste" / "relatorios").glob("*.txt")]

    # inglês + espelho
    app._on_lang("EN")
    app.toggle_mirror()
    pump(1.5)
    shot("10-english-mirror")
    results["mirror_running"] = bool(app.mirror_proc and app.mirror_proc.poll() is None)
    app.toggle_mirror()
    pump(0.5)
    app._on_lang("PT")

    # erro: INSTALL_FAILED_USER_RESTRICTED
    state(restricted=True)
    _dlg_name[0] = "11-erro-restricted"
    app.install_apk(str(apkdir / "CleanDays.apk"))
    pump(2.5)
    state(restricted=False)

    # ajuda
    app.show_help()
    pump(1.0)
    shot("12-ajuda")
    close_dialogs()

    # desligar a meio
    state(mode="none")
    wait_until(lambda: not app.device_ready, 8)
    pump(1.0)
    shot("13-desligado")
    results["after_unplug_ready"] = app.device_ready
    (OUT / "results.json").write_text(json.dumps(results, indent=2, default=str))
    print("RESULTS", json.dumps(results, default=str), flush=True)
    app._on_close()


app.after(300, lambda: None)
try:
    run()
except Exception:
    import traceback
    traceback.print_exc()
    shot("zz-failure")
    sys.exit(1)
