"""Pastas usadas pelo APKit (todas no perfil do utilizador, sem admin)."""
from __future__ import annotations

import os
from pathlib import Path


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


def apk_teste() -> Path:
    return home() / "APK-teste"


def _sub(name: str) -> Path:
    p = apk_teste() / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def capturas() -> Path:
    return _sub("capturas")


def videos() -> Path:
    return _sub("videos")


def relatorios() -> Path:
    return _sub("relatorios")


def checklists() -> Path:
    p = appdata() / "checklists"
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_file() -> Path:
    return appdata() / "config.json"


def log_file() -> Path:
    return appdata() / "apkit.log"
