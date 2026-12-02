"""Mede CPU e RAM do APKit parado (Xvfb + adb falso) e quantos processos adb arrancam por minuto.

Uso: python tools/measure_idle.py [segundos_por_fase=25] [saida.json]
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
SEC = float(sys.argv[1]) if len(sys.argv) > 1 else 25
OUT = sys.argv[2] if len(sys.argv) > 2 else ""
tmp = Path(tempfile.mkdtemp(prefix="apkit-measure-"))
LOG = tmp / "adb.log"
os.environ.update(APKIT_APPDATA=str(tmp / "ad"), APKIT_HOME=str(tmp / "home"), APKIT_DOWNLOADS=str(tmp / "dl"),
                  FAKE_ADB_STATE=str(tmp / "st"), FAKE_ADB_LOG=str(LOG))
fake = Path(__file__).resolve().parents[1] / "tests" / "fake"
os.environ.setdefault("APKIT_ADB", str(fake / "adb"))
os.environ.setdefault("APKIT_SCRCPY", str(fake / "scrcpy"))

from apkit import ui  # noqa: E402

app = ui.App()


def rss_mb() -> float:
    for ln in open("/proc/self/status"):
        if ln.startswith("VmRSS"):
            return int(ln.split()[1]) / 1024
    return 0.0


def cpu() -> float:
    t = os.times()
    return t.user + t.system


def cpu_children() -> float:
    t = os.times()
    return t.children_user + t.children_system


def pump(sec):
    """Deixa o Tk correr como na vida real (mainloop), em vez de um update() em ciclo que gasta CPU por si."""
    app.after(int(sec * 1000), app.quit)
    app.mainloop()


def phase(name, page):
    app.show_page(page)
    pump(3)  # deixa assentar
    n0 = len(LOG.read_text().splitlines()) if LOG.exists() else 0
    c0, k0, w0 = cpu(), cpu_children(), time.time()
    pump(SEC)
    c1, k1, w1 = cpu(), cpu_children(), time.time()
    n1 = len(LOG.read_text().splitlines()) if LOG.exists() else 0
    return {"page": page, "cpu_pct": round(100 * (c1 - c0) / (w1 - w0), 2),
            "child_cpu_pct": round(100 * (k1 - k0) / (w1 - w0), 2), "adb_spawns_per_min": round((n1 - n0) * 60 / (w1 - w0), 1),
            "rss_mb": round(rss_mb(), 1)}


pump(6)
res = {"version": ui.__version__, "start_rss_mb": round(rss_mb(), 1), "phases": [phase("apps", "apps"), phase("errors", "errors"),
                                                                                  phase("device", "device")]}
try:
    app.shutdown_mirror()
    app.destroy()
except Exception:
    pass
print(json.dumps(res, indent=2))
if OUT:
    Path(OUT).write_text(json.dumps(res, indent=2))
