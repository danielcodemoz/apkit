"""Atalho do APKit no Ambiente de trabalho / menu Iniciar (v0.2.5), com o ícone do próprio .exe (recurso do PyInstaller)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def exe_path() -> str:
    """O .exe do APKit (só existe no programa empacotado)."""
    return sys.executable if getattr(sys, "frozen", False) else ""


def powershell_script(lnk: Path, target: str, workdir: str) -> str:
    q = lambda s: "'" + s.replace("'", "''") + "'"  # noqa: E731
    return ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut(%s);$s.TargetPath=%s;$s.WorkingDirectory=%s;"
            "$s.IconLocation=%s;$s.Description='APKit';$s.Save()" % (q(str(lnk)), q(target), q(workdir), q(target + ",0")))


def desktop_dir() -> Path:
    return Path(os.environ.get("APKIT_DESKTOP") or (Path(os.environ.get("USERPROFILE") or Path.home()) / "Desktop"))


def start_menu_dir() -> Path:
    base = os.environ.get("APPDATA")
    return Path(base) / "Microsoft/Windows/Start Menu/Programs" if base else Path.home()


def create(kind: str = "desktop") -> tuple[bool, str]:
    """Cria o atalho. Devolve (ok, caminho ou motivo)."""
    exe = exe_path()
    if os.name != "nt" or not exe:
        return False, "só no programa para Windows (APKit.exe)"
    folder = desktop_dir() if kind == "desktop" else start_menu_dir()
    lnk = folder / "APKit.lnk"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", powershell_script(lnk, exe, str(Path(exe).parent))],
                           capture_output=True, text=True, timeout=20, creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError) as ex:
        return False, str(ex)
    return (lnk.exists(), str(lnk) if lnk.exists() else (r.stderr or "falhou").strip()[-200:])
