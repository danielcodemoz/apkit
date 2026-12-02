"""Pacote de diagnóstico (ZIP) para o utilizador enviar quando algo corre mal: registos, versões, último erro do scrcpy."""
from __future__ import annotations

import json
import os
import platform
import sys
import time
import zipfile
from pathlib import Path

from . import __version__, paths, tools


def _tail(p: Path, n: int = 3000) -> str:
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-n:])
    except OSError:
        return "(sem ficheiro)"


def _ver(path: str | None, args: list[str]) -> str:
    if not path:
        return "(não encontrado)"
    r = tools.run([path] + args, timeout=15)
    t = (r.out or r.err).strip()
    return (t.splitlines()[0] if t else "(sem resposta)") + ("" if r.ok else "  [código %s]" % r.rc)


def collect(adb, extra: dict | None = None) -> dict[str, str]:
    """Devolve {nome_do_ficheiro: texto} (função pura em relação ao disco de saída; testada)."""
    adb_p, scr_p = tools.find_tool("adb"), tools.find_tool("scrcpy")
    out: dict[str, str] = {}
    sysinfo = [
        "APKit %s%s" % (__version__, " (exe)" if getattr(sys, "frozen", False) else ""),
        "Data: " + time.strftime("%Y-%m-%d %H:%M:%S"),
        "Sistema: %s %s" % (platform.system(), platform.version()),
        "Python: " + sys.version.split()[0],
        "Ambiente: " + ", ".join("%s=%s" % (k, os.environ[k]) for k in sorted(os.environ) if k.startswith("APKIT_")),
    ]
    for k, v in (extra or {}).items():
        if k.startswith("@"):  # ficheiro próprio dentro do ZIP
            out[k[1:]] = str(v)
        else:
            sysinfo.append("%s: %s" % (k, v))
    out["sistema.txt"] = "\n".join(sysinfo)
    out["ferramentas.txt"] = "\n".join([
        "Preferência: " + tools.PREFER,
        "Pasta incluída: %s" % (tools.bundle_dir() or "(nenhuma)"),
        "adb: %s [%s]" % (adb_p or "-", tools.tool_source(adb_p)),
        "    " + _ver(adb_p, ["version"]),
        "scrcpy: %s [%s]" % (scr_p or "-", tools.tool_source(scr_p)),
        "    " + _ver(scr_p, ["--version"]),
    ])
    try:
        r = adb.run("devices", "-l", timeout=12, serial=False)
        out["adb_devices.txt"] = r.text or "(vazio)"
    except Exception as ex:  # noqa: BLE001
        out["adb_devices.txt"] = "erro: %r" % ex
    try:
        cfg = json.loads(paths.config_file().read_text(encoding="utf-8"))
        out["definicoes.json"] = json.dumps(cfg, indent=2, ensure_ascii=False)
    except (OSError, ValueError):
        out["definicoes.json"] = "(sem ficheiro)"
    out["apkit.log"] = _tail(paths.log_file())
    out["scrcpy_ultimo.log"] = _tail(paths.scrcpy_log_file(), 400)
    out["LEIA-ME.txt"] = ("Pacote de diagnóstico do APKit.\nNão contém palavras-passe. Inclui caminhos de ficheiros, o nome do "
                          "telemóvel e os registos do APKit/scrcpy. Envia este ZIP a quem te está a ajudar.\n")
    return out


def build(adb, extra: dict | None = None) -> Path:
    """Cria o ZIP em Downloads\\APKit\\Diagnóstico\\ (a pasta só aparece agora)."""
    files = collect(adb, extra)
    dest = paths.app_dir("Diagnóstico") / ("diagnostico_%s.zip" % paths.stamp())
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return dest
