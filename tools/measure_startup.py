"""Mede o arranque (Xvfb + adb falso): importação, abertura do ecrã inicial, janela principal visível, páginas.
Uso: python tools/measure_startup.py [rondas=3] [saida.json]"""
from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
OUT = sys.argv[2] if len(sys.argv) > 2 else ""
CODE = r'''
import os, sys, time
t_proc = float(os.environ["T_PROC"])
t0 = time.time()
sys.path.insert(0, os.environ["ROOT"])
import apkit.ui as ui
t_imp = time.time()
app = ui.App()
t_init = time.time()
res = {"python_ate_imports_s": t_imp - t_proc, "import_s": t_imp - t0, "app_init_s": t_init - t_imp}
sp_shown = t_init
shown = None
t_end = time.time() + 25
while time.time() < t_end:
    app.update()
    time.sleep(0.005)
    if shown is None and app._splash is None and app.winfo_viewable():
        shown = time.time()
        break
res["splash_visivel_s"] = (shown - t_init) if shown else None
res["arranque_total_s"] = (shown - t_proc) if shown else None
res["paginas"] = sorted(app.pages)
print("RESULT", __import__("json").dumps(res))
app.destroy()
'''
rows = []
for r in range(ROUNDS):
    tmp = Path(tempfile.mkdtemp(prefix="apkit-st-"))
    env = dict(os.environ, APKIT_APPDATA=str(tmp / "ad"), APKIT_HOME=str(tmp / "home"), APKIT_DOWNLOADS=str(tmp / "dl"),
               FAKE_ADB_STATE=str(tmp / "st"), APKIT_ADB=str(ROOT / "tests/fake/adb"), APKIT_SCRCPY=str(ROOT / "tests/fake/scrcpy"),
               ROOT=str(ROOT), T_PROC=str(time.time()))
    p = subprocess.run([sys.executable, "-c", CODE], env=env, capture_output=True, text=True, timeout=120)
    for ln in p.stdout.splitlines():
        if ln.startswith("RESULT"):
            rows.append(json.loads(ln[7:]))
    if not rows or p.returncode:
        print(p.stderr[-800:])
keys = [k for k in rows[0] if isinstance(rows[0][k], (int, float))] if rows else []
summary = {k: round(statistics.median(x[k] for x in rows if x.get(k) is not None), 3) for k in keys}
summary["paginas_construidas_antes_da_janela"] = rows[-1]["paginas"] if rows else []
print(json.dumps(summary, indent=1, ensure_ascii=False))
if OUT:
    Path(OUT).write_text(json.dumps(summary, indent=1, ensure_ascii=False))
