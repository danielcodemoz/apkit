"""`APKit.exe --selfcheck out.json`: verifica ferramentas incluídas, licenças e arranque da interface (usado no CI)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from . import __version__, tools


PARSE_ERRORS = ("unrecognized option", "unknown option", "invalid option", "requires an argument", "unexpected additional argument",
                "ambiguous option")


def _check_scrcpy_flags(res: dict, prob: list) -> None:
    """Corre o scrcpy REAL com as linhas de comandos que o APKit gera (e um número de série falso): se alguma opção
    não for aceite, o scrcpy diz-o antes de procurar o telemóvel. Apanha incompatibilidades com a versão incluída."""
    from . import mirror

    scr = tools.find_tool("scrcpy")
    if not scr:
        return
    ver = tools.scrcpy_version()
    opts = {"mirror_max_size": 1024, "mirror_bitrate": "4M", "mirror_awake": True, "mirror_screen_off": True,
            "mirror_show_touches": True, "mirror_audio": False, "right_click": "menu", "always_on_top": True}
    res["scrcpy_flag_checks"] = {}
    for label, emb in (("window", False), ("embedded", True)):
        cmd = mirror.build_scrcpy_cmd(scr, "APKIT-SELFCHECK-NO-SUCH-DEVICE", "APKit-selfcheck", opts, 500, 900, emb, ver)
        env = {"ADB": tools.find_tool("adb") or "adb"}
        r = tools.run(cmd, timeout=40, env=env)
        text = ((r.out or "") + "\n" + (r.err or "")).strip()
        bad = [e for e in PARSE_ERRORS if e in text.lower()]
        res["scrcpy_flag_checks"][label] = {"cmd": cmd[1:], "rc": r.rc, "output": text[-600:], "parse_errors": bad}
        if bad:
            prob.append("scrcpy rejeitou opções (%s): %s" % (label, ", ".join(bad)))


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
    _check_scrcpy_flags(res, prob)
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
