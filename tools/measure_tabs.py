"""Mede o tempo de mudar de separador (Xvfb + adb falso): 1.ª visita (construção) e visitas seguintes.

Uso: python tools/measure_tabs.py [rondas=6] [saida.json]. O tempo conta até a interface estar mesmo desenhada
(show_page + update() completo), que é o que o utilizador vê."""
from __future__ import annotations

import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 6
OUT = sys.argv[2] if len(sys.argv) > 2 else ""
tmp = Path(tempfile.mkdtemp(prefix="apkit-tabs-"))
os.environ.update(APKIT_APPDATA=str(tmp / "ad"), APKIT_HOME=str(tmp / "home"), APKIT_DOWNLOADS=str(tmp / "dl"),
                  FAKE_ADB_STATE=str(tmp / "st"))
os.environ.setdefault("APKIT_ADB", str(ROOT / "tests" / "fake" / "adb"))
os.environ.setdefault("APKIT_SCRCPY", str(ROOT / "tests" / "fake" / "scrcpy"))

from apkit import ui  # noqa: E402

app = ui.App()
app.geometry("1366x768+0+0")


def settle(sec):
    t = time.time() + sec
    while time.time() < t:
        app.update()
        time.sleep(0.02)


settle(4)  # arranque + ligação ao telemóvel falso
order = ["apps", "device", "errors", "files", "settings"]
was_built = set(app.pages)  # a página aberta no arranque já está construída
first: dict[str, float | None] = {}
rest: dict[str, list[float]] = {p: [] for p in order}
for r in range(ROUNDS):
    for p in order:
        settle(0.3)
        t0 = time.perf_counter()
        app.show_page(p)
        app.update_idletasks()
        app.update()
        dt = (time.perf_counter() - t0) * 1000
        if r == 0:
            first[p] = dt
        elif r > 0:
            rest[p].append(dt)
res = {p: {"first_ms": (round(first[p], 1) if first.get(p) is not None else None), "median_ms": round(statistics.median(rest[p]), 1), "max_ms": round(max(rest[p]), 1)}
       for p in order}
print(json.dumps(res, indent=1))
if OUT:
    Path(OUT).write_text(json.dumps(res, indent=1))
try:
    app._on_close()
except Exception:
    pass
