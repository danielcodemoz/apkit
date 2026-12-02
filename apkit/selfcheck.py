"""`APKit.exe --selfcheck out.json`: verifica ferramentas incluídas, licenças e arranque da interface (usado no CI)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from . import __version__, tools


def run(out: str) -> int:
    res: dict = {"version": __version__, "frozen": bool(getattr(sys, "frozen", False)), "problems": []}
    prob = res["problems"]
    res["bundle_dir"] = str(tools.bundle_dir() or "")
    for name, args in (("adb", ["version"]), ("scrcpy", ["--version"])):
        p = tools.find_tool(name, refresh=True)
        res[name] = p or ""
        if not p:
            prob.append("%s não encontrado" % name)
            continue
        r = tools.run([p] + args, timeout=20)
        res[name + "_version"] = (r.out or r.err).strip().splitlines()[0] if (r.out or r.err).strip() else ""
        if r.rc != 0:
            prob.append("%s %s falhou (%s)" % (name, args[0], r.rc))
    meta = tools.scrcpy_meta()
    res["scrcpy_pinned"] = meta.get("version", "")
    if res.get("scrcpy_version") and meta.get("version") and meta["version"] not in res["scrcpy_version"]:
        prob.append("versão do scrcpy (%s) difere da fixada (%s)" % (res["scrcpy_version"], meta["version"]))
    base = tools.resource_dir()
    for rel in ("third_party/licenses/scrcpy-LICENSE-Apache-2.0.txt", "third_party/scrcpy.json", "THIRD-PARTY-NOTICES.md", "NOTICE"):
        ok = (base / rel).exists()
        res.setdefault("files", {})[rel] = ok
        if not ok:
            prob.append("falta " + rel)
    try:
        from .ui import App

        app = App()
        t0 = time.time()
        while time.time() - t0 < 3:
            app.update()
            time.sleep(0.05)
        res["ui"] = "ok"
        res["tabs"] = sorted(getattr(app, "pages", {}).keys())
        app.destroy()
    except Exception as ex:  # noqa: BLE001
        res["ui"] = "erro: %r" % ex
        prob.append("a interface não arrancou: %r" % ex)
    res["ok"] = not prob
    Path(out).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if res["ok"] else 1
