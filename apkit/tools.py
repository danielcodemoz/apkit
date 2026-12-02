"""Localizar adb/scrcpy e correr processos sem janelas de consola."""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000


def popen_flags() -> int:
    return CREATE_NO_WINDOW if os.name == "nt" else 0


def _candidates(name: str) -> list[str]:
    exe = name + (".exe" if os.name == "nt" else "")
    out: list[str] = []
    if os.name != "nt":
        return out
    local = os.environ.get("LOCALAPPDATA", "")
    prof = os.environ.get("USERPROFILE", str(Path.home()))
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    if local:
        wg = os.path.join(local, "Microsoft", "WinGet")
        out.append(os.path.join(wg, "Links", exe))
        # scrcpy via WinGet traz o adb na mesma pasta
        out += sorted(glob.glob(os.path.join(wg, "Packages", "Genymobile.scrcpy*", "**", exe), recursive=True))
        out += sorted(glob.glob(os.path.join(wg, "Packages", "Google.PlatformTools*", "**", exe), recursive=True))
        out.append(os.path.join(local, "Android", "Sdk", "platform-tools", exe))
    out += [
        os.path.join(prof, "scoop", "apps", "scrcpy", "current", exe),
        os.path.join(prof, "scoop", "apps", "adb", "current", "platform-tools", exe),
        os.path.join(pf, "scrcpy", exe),
        os.path.join(pf86, "scrcpy", exe),
        os.path.join(pf, "platform-tools", exe),
        os.path.join("C:\\", "platform-tools", exe),
        os.path.join("C:\\", "scrcpy", exe),
    ]
    return out


_cache: dict[str, str | None] = {}


def resource_dir() -> Path:
    """Pasta dos ficheiros incluídos (no .exe do PyInstaller ou no repositório)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[1]


def bundle_dir() -> Path | None:
    """Pasta com o scrcpy + adb incluídos no APKit, se existir."""
    env = os.environ.get("APKIT_BUNDLE")
    cands = [Path(env)] if env else []
    cands += [resource_dir() / "scrcpy", resource_dir() / "third_party" / "scrcpy-bin"]
    if getattr(sys, "frozen", False):  # ao lado do .exe (zip portátil)
        cands.append(Path(sys.executable).parent / "scrcpy")
    for c in cands:
        if (c / ("scrcpy.exe" if os.name == "nt" else "scrcpy")).is_file() or (c / ("adb.exe" if os.name == "nt" else "adb")).is_file():
            return c
    return None


def scrcpy_meta() -> dict:
    import json

    for p in (resource_dir() / "third_party" / "scrcpy.json", resource_dir() / "scrcpy.json"):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return {"name": "scrcpy", "version": "?", "homepage": "https://github.com/Genymobile/scrcpy"}


def find_tool(name: str, refresh: bool = False) -> str | None:
    """Procura primeiro no PATH, depois na pasta do WinGet e em sítios comuns."""
    if not refresh and name in _cache and _cache[name]:
        return _cache[name]
    found: str | None = None
    env = os.environ.get("APKIT_" + name.upper())
    if env and os.path.isfile(env):
        found = env
    if not found:  # 1.º o scrcpy/adb incluídos no APKit
        b = bundle_dir()
        if b:
            cand = b / (name + (".exe" if os.name == "nt" else ""))
            if cand.is_file():
                found = str(cand)
    if not found:
        found = shutil.which(name)
    if not found:
        for c in _candidates(name):
            if os.path.isfile(c):
                found = c
                break
    _cache[name] = found
    return found


@dataclass
class Result:
    rc: int
    out: str
    err: str
    timed_out: bool = False
    missing: bool = False

    @property
    def ok(self) -> bool:
        return self.rc == 0 and not self.timed_out and not self.missing

    @property
    def text(self) -> str:
        return (self.out + ("\n" + self.err if self.err.strip() else "")).strip()


_CRLF = re.compile(r"\r+\n")


def clean_text(b: bytes | None) -> str:
    """Bytes do adb -> texto: UTF-8 tolerante e fins de linha normalizados (`\\r\\r\\n` do adb antigo também)."""
    return _CRLF.sub("\n", (b or b"").decode("utf-8", "replace"))


def run(args: list[str], timeout: float = 15.0) -> Result:
    """Corre um comando sem consola e sem bloquear para sempre."""
    try:
        p = subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            creationflags=popen_flags(),
        )
    except FileNotFoundError:
        return Result(127, "", "not found", missing=True)
    except subprocess.TimeoutExpired as e:
        return Result(124, clean_text(e.stdout), "timeout", timed_out=True)
    except OSError as e:
        return Result(126, "", str(e), missing=True)
    return Result(
        p.returncode,
        clean_text(p.stdout),
        clean_text(p.stderr),
    )


def popen(args: list[str], env: dict[str, str] | None = None) -> subprocess.Popen:
    e = os.environ.copy()
    if env:
        e.update(env)
    return subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=popen_flags(),
        env=e,
    )
