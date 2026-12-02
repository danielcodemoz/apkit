"""Pastas usadas pelo APKit (todas no perfil do utilizador, sem admin).

Ficheiros gerados (capturas, vídeos, relatórios, APKs exportados) vão para
``%USERPROFILE%\\Downloads\\APKit\\<nome da app>\\``. As pastas só são criadas
no momento em que um ficheiro é mesmo guardado (ver :func:`out_file`).
"""
from __future__ import annotations

import os
import re
import shutil
from datetime import datetime
from pathlib import Path

_root_override: str = ""


def home() -> Path:
    return Path(os.environ.get("APKIT_HOME") or Path.home())


def appdata() -> Path:
    base = os.environ.get("APKIT_APPDATA") or os.environ.get("APPDATA")
    if base:
        p = Path(base) / "APKit"
    else:  # Linux/macOS (só para desenvolvimento)
        p = home() / ".config" / "APKit"
    p.mkdir(parents=True, exist_ok=True)
    return p


def tmp_dir() -> Path:
    p = appdata() / "tmp"
    p.mkdir(parents=True, exist_ok=True)
    return p


def downloads() -> Path:
    """Pasta Transferências do utilizador (respeita pastas movidas no Windows)."""
    env = os.environ.get("APKIT_DOWNLOADS")
    if env:
        return Path(env)
    if os.name == "nt" and not os.environ.get("APKIT_HOME"):
        try:  # SHGetKnownFolderPath(FOLDERID_Downloads)
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD),
                            ("d", ctypes.c_ubyte * 8)]

            g = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) == 0:
                return Path(out.value)
        except Exception:
            pass
    return home() / "Downloads"


def set_storage_root(path: str) -> None:
    global _root_override
    _root_override = (path or "").strip()


def storage_root() -> Path:
    return Path(_root_override) if _root_override else downloads() / "APKit"


_RESERVED = {"CON", "PRN", "AUX", "NUL", *("COM%d" % i for i in range(1, 10)), *("LPT%d" % i for i in range(1, 10))}


def safe_dirname(name: str) -> str:
    """Nome seguro como pasta/ficheiro no Windows (sem caracteres proibidos, nomes reservados, `.`/espaço no fim)."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (name or "").strip())[:100].strip(" .")
    if s.split(".")[0].upper() in _RESERVED:
        s = "_" + s
    return s or "Dispositivo"


def app_dir(app_name: str) -> Path:
    """Pasta de saída de uma app (não é criada aqui)."""
    return storage_root() / safe_dirname(app_name)


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def out_file(app_name: str, prefix: str, ext: str, suffix: str = "", sub: str = "") -> Path:
    """Caminho final para um ficheiro novo (não cria nada)."""
    d = app_dir(app_name)
    if sub:
        d = d / sub
    return d / ("%s_%s%s.%s" % (prefix, stamp(), suffix, ext.lstrip(".")))


def store(tmp_file: Path, dest: Path) -> Path:
    """Move `tmp_file` para `dest`, criando a pasta só agora (guardado de verdade)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    base, n = dest, 1
    while dest.exists():  # nunca sobrepõe: nome_1, nome_2, ...
        dest = base.with_name("%s_%d%s" % (base.stem, n, base.suffix))
        n += 1
    shutil.move(str(tmp_file), str(dest))
    return dest


def write_text(dest: Path, text: str) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    return dest


def apk_teste() -> Path:
    """Pasta onde Daniel guarda APKs de teste (só leitura; usada como pasta inicial)."""
    return home() / "APK-teste"


def checklists() -> Path:
    p = appdata() / "checklists"
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_file() -> Path:
    return appdata() / "config.json"


def logs_dir() -> Path:
    p = appdata() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def log_file() -> Path:
    return logs_dir() / "apkit.log"


def scrcpy_log_file() -> Path:
    return logs_dir() / "scrcpy.log"
