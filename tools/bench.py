"""Medições de velocidade (v0.2.6) no ambiente SIMULADO (Xvfb + adb/scrcpy falsos): arranque, abertura das abas, chamadas adb por
segundo e tempo de arranque do espelho. Os números servem para comparar versões na mesma máquina; não são tempos do Windows real.

Uso: python tools/bench.py <startup|tabs|adb|mirror|all> [saida.json]    (precisa de DISPLAY)"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def child(mode: str) -> dict:
    t_proc = time.perf_counter()
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / "tests"))
    tmp = Path(tempfile.mkdtemp(prefix="apkit-bench-"))
    log = tmp / "adb.log"
    os.environ.update(APKIT_APPDATA=str(tmp / "ad"), APKIT_HOME=str(tmp / "home"), APKIT_DOWNLOADS=str(tmp / "dl"),
                      FAKE_ADB_STATE=str(tmp / "st"), FAKE_ADB_LOG=str(log), APKIT_ADB=str(root / "tests/fake/adb"),
                      APKIT_SCRCPY=str(root / "tests/fake/scrcpy"))
    from ui_helpers import seed_sample_apps

    seed_sample_apps(tmp)
    from apkit import config

    c = config.load_config()
    c.mirror_auto_open = False
    c.update_check = False
    config.save_config(c)
    t0 = time.perf_counter()
    from apkit import ui

    out = {"import_s": time.perf_counter() - t0}
    t0 = time.perf_counter()
    app = ui.App()
    out["ctor_s"] = time.perf_counter() - t0
    hb = {"last": time.perf_counter(), "max": 0.0}

    def beat():
        n = time.perf_counter()
        hb["max"] = max(hb["max"], n - hb["last"] - 0.005)  # atraso do ciclo de eventos para lá dos 5 ms pedidos
        hb["last"] = n
        app.after(5, beat)

    app.after(5, beat)
    t_vis = t_dev = t_pre = None
    t0 = time.perf_counter()
    stall = 0.0
    while time.perf_counter() - t0 < 25:
        t_u = time.perf_counter()
        app.update()
        stall = max(stall, time.perf_counter() - t_u)  # o maior bloqueio do ciclo de eventos (uma chamada a update() só volta depois dos callbacks)
        now = time.perf_counter() - t0
        if t_vis is None and app._splash is None:
            t_vis = now
        if t_dev is None and app.device_ready:
            t_dev = now
        if t_pre is None and t_vis is not None and not app._prebuild and len(app.pages) >= 5:
            t_pre = now
        if mode == "cold" and t_vis is not None:
            break
        if t_vis is not None and t_dev is not None and t_pre is not None:
            break
        time.sleep(0.005)
    out["startup_max_stall_s"] = hb["max"]
    hb["max"] = 0.0
    out.update(window_visible_s=t_vis, device_ready_s=t_dev, all_pages_built_s=t_pre, total_to_visible_s=out["import_s"] + out["ctor_s"] + (t_vis or 0))

    stalls = {"max": 0.0}

    def pump(sec):
        e = time.perf_counter() + sec
        while time.perf_counter() < e:
            t_u = time.perf_counter()
            app.update()
            time.sleep(0.005)

    if mode == "cold":  # clicar nas abas mal a janela aparece (nada pré-construído ainda): o pior caso para quem tem pressa
        res, worst = {}, 0.0
        for pid in ("device", "errors", "files", "settings", "apps"):
            t = time.perf_counter()
            app.show_page(pid)
            app.update_idletasks()
            res[pid] = time.perf_counter() - t
            worst = max(worst, res[pid])
            pump(0.05)
        out["cold_click_to_visible_s"] = res
        out["cold_worst_s"] = worst
        pump(3)
        out["cold_max_event_loop_stall_s"] = hb["max"]
        for name, fn in (("guia", lambda: app.guide_open(0)),):
            t = time.perf_counter()
            fn()
            app.update_idletasks()
            out["cold_dialog_" + name + "_s"] = time.perf_counter() - t
            pump(0.5)
    if mode == "tabs":
        pump(0.3)
        hb["max"] = 0.0
        res = {}
        for rnd in ("1ª visita", "2ª visita"):
            for pid in ("device", "errors", "files", "settings", "apps"):
                app.update()
                t = time.perf_counter()
                app.show_page(pid)
                app.update_idletasks()
                res["%s/%s" % (rnd, pid)] = time.perf_counter() - t
                pump(0.3)
        out["tabs_s"] = res
        out["tabs_max_stall_s"] = hb["max"]
        # diálogos / guias: clique -> janela desenhada
        dl = {}
        for name, fn in (("guia", lambda: app.guide_open(0)), ("sem_fios", lambda: app.wireless_open(0))):
            t = time.perf_counter()
            fn()
            app.update_idletasks()
            dl[name] = time.perf_counter() - t
            pump(0.3)
        out["dialogs_s"] = dl
        # barra de rolamento/lista: 40 passos de scroll na lista de apps
        app.show_page("apps")
        pump(0.3)
        t = time.perf_counter()
        worst = 0.0
        for _ in range(40):
            t1 = time.perf_counter()
            app.event_generate("<MouseWheel>", delta=-120)
            app.update()
            worst = max(worst, time.perf_counter() - t1)
        out["scroll_40_total_s"] = time.perf_counter() - t
        out["scroll_worst_step_s"] = worst
        # parado, com o telemóvel ligado: maior bloqueio em 10 s
        hb["max"] = 0.0
        pump(10)
        out["idle_10s_max_stall_s"] = hb["max"]
    if mode == "adb":
        calls = {}
        pump(2)
        for pid in ("apps", "device", "errors", "files", "settings"):
            app.show_page(pid)
            pump(1.0)
            n0 = len(log.read_text().splitlines()) if log.exists() else 0
            lines0 = log.read_text().splitlines() if log.exists() else []
            pump(15)
            lines = log.read_text().splitlines()[len(lines0):]
            kinds = {}
            for ln in lines:
                w = ln.split()
                k = w[0] if w[:1] != ["-s"] else (w[2] if len(w) > 2 else "?")
                if k == "shell" and len(w) > 3:
                    k = "shell " + (w[w.index("shell") + 1] if "shell" in w else "")
                kinds[k] = kinds.get(k, 0) + 1
            calls[pid] = {"por_segundo": round(len(lines) / 15, 2), "total_15s": len(lines), "tipos": kinds}
        out["adb_calls"] = calls
    if mode == "mirror":
        from apkit import ui_mirror  # noqa: F401

        t = time.perf_counter()
        app.start_mirror()
        out["start_mirror_call_s"] = time.perf_counter() - t
        t = time.perf_counter()
        while time.perf_counter() - t < 15 and not (app.msession and app.msession.proc):
            app.update()
            time.sleep(0.002)
        out["until_scrcpy_spawned_s"] = time.perf_counter() - t
        app.stop_mirror()
        pump(0.2)
    try:
        app._on_close()
    except Exception:
        pass
    return out


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode in ("startup", "cold", "tabs", "adb", "mirror") and os.environ.get("APKIT_BENCH_CHILD"):
        print("BENCH " + json.dumps(child(mode)))
        return
    modes = ["startup", "cold", "tabs", "adb", "mirror"] if mode == "all" else [mode]
    res = {}
    for m in modes:
        runs = []
        n = 3 if m in ("startup", "cold", "tabs", "mirror") else 1
        for _ in range(n):
            r = subprocess.run([sys.executable, __file__, m], env={**os.environ, "APKIT_BENCH_CHILD": "1"}, capture_output=True, text=True, timeout=240)
            line = [x for x in r.stdout.splitlines() if x.startswith("BENCH ")]
            if not line:
                print(r.stdout[-500:], r.stderr[-800:])
                continue
            runs.append(json.loads(line[0][6:]))
        res[m] = runs
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
