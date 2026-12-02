"""Descarrega o scrcpy (Windows x64) fixado em third_party/scrcpy.json, verifica o SHA-256 e extrai.

Uso: python tools/fetch_scrcpy.py [pasta_destino]   (por omissão third_party/scrcpy-bin)
Nunca guardamos binários no repositório: o CI corre isto antes do PyInstaller.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
META = json.loads((ROOT / "third_party" / "scrcpy.json").read_text(encoding="utf-8"))
REQUIRED = ["scrcpy.exe", "adb.exe", "scrcpy-server", "AdbWinApi.dll", "AdbWinUsbApi.dll"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "third_party" / "scrcpy-bin"
    tmp = Path(tempfile.mkdtemp(prefix="scrcpy_dl_"))
    zpath = tmp / META["zip"]
    print("A descarregar", META["url"])
    req = urllib.request.Request(META["url"], headers={"User-Agent": "apkit-build"})
    with urllib.request.urlopen(req, timeout=120) as r, open(zpath, "wb") as f:
        shutil.copyfileobj(r, f)
    got = sha256(zpath)
    print("SHA-256 obtido  :", got)
    print("SHA-256 esperado:", META["sha256"])
    if got != META["sha256"]:
        print("ERRO: o checksum não coincide; a recusar usar este ficheiro.", file=sys.stderr)
        return 2
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    with zipfile.ZipFile(zpath) as z:
        prefix = META["folder"] + "/"
        for name in z.namelist():
            if name.endswith("/") or not name.startswith(prefix):
                continue
            target = dest / name[len(prefix):]
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
    missing = [n for n in REQUIRED if not (dest / n).exists()]
    if missing:
        print("ERRO: faltam ficheiros no pacote:", missing, file=sys.stderr)
        return 3
    print("OK: scrcpy %s extraído para %s (%d ficheiros)" % (META["version"], dest, len(list(dest.iterdir()))))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
