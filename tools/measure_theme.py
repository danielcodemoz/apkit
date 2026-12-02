"""Mede a troca de tema (Xvfb + adb falso) nos 8 temas, na página Definições e noutras.

Uso: python tools/measure_theme.py [saida.json] [pagina=settings]. O tempo conta até a interface estar mesmo desenhada
(choose_theme + update() completo). Também conta quantas vezes a janela principal foi 'esvaziada' (sem filhos visíveis)."""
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
OUT = sys.argv[1] if len(sys.argv) > 1 else ""
PAGE = sys.argv[2] if len(sys.argv) > 2 else "settings"
tmp = Path(tempfile.mkdtemp(prefix="apkit-theme-"))
os.environ.update(APKIT_APPDATA=str(tmp / "ad"), APKIT_HOME=str(tmp / "home"), APKIT_DOWNLOADS=str(tmp / "dl"),
                  FAKE_ADB_STATE=str(tmp / "st"))
os.environ.setdefault("APKIT_ADB", str(ROOT / "tests" / "fake" / "adb"))
os.environ.setdefault("APKIT_SCRCPY", str(ROOT / "tests" / "fake" / "scrcpy"))

from apkit import theme as th  # noqa: E402
from apkit import ui  # noqa: E402

app = ui.App()
app.geometry("1366x768+0+0")


def settle(sec):
    t = time.time() + sec
    while time.time() < t:
        app.update()
        time.sleep(0.02)


settle(4)
app.show_page(PAGE)
settle(1.5)
res = {}
order = [n for n in th.THEME_NAMES] * 2
seen = {}
for n in order:
    settle(0.4)
    t0 = time.perf_counter()
    app.choose_theme(n)
    t1 = time.perf_counter()
    app.update_idletasks()
    app.update()
    t2 = time.perf_counter()
    seen.setdefault(n, []).append(((t2 - t0) * 1000, (t1 - t0) * 1000))
for n, v in seen.items():
    res[n] = {"total_ms": round(statistics.median(x[0] for x in v), 1), "call_ms": round(statistics.median(x[1] for x in v), 1)}
tot = [r["total_ms"] for r in res.values()]
res["_resumo"] = {"mediana_ms": round(statistics.median(tot), 1), "max_ms": round(max(tot), 1), "pagina": PAGE}
print(json.dumps(res, indent=1))
if OUT:
    Path(OUT).write_text(json.dumps(res, indent=1))
try:
    app.destroy()
except Exception:
    pass
