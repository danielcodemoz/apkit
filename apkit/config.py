"""Configuração (lista de apps) e listas de verificação, em JSON no %APPDATA%\\APKit."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import paths
from .parsers import safe_filename


@dataclass
class AppEntry:
    name: str
    package: str
    apk: str = ""


def default_apps() -> list[AppEntry]:
    base = paths.apk_teste()
    return [
        AppEntry("Meu Prédio", "com.meupredio.app", str(base / "MeuPredio.apk")),
        AppEntry("CleanDays", "com.cleandays.cleandays", str(base / "CleanDays.apk")),
        AppEntry("StatusGo", "com.statusgo.app.debug", str(base / "StatusGo.apk")),
    ]


@dataclass
class Config:
    lang: str = "pt"
    apps: list[AppEntry] = field(default_factory=default_apps)
    selected: str = ""
    mirror_small: bool = True
    mirror_awake: bool = True
    mirror_screen_off: bool = False
    allow_downgrade: bool = False
    include_warnings: bool = False

    def find(self, package: str) -> AppEntry | None:
        for a in self.apps:
            if a.package == package:
                return a
        return None

    # ------------------------------------------------------------------
    def to_json(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_json(cls, d: dict) -> "Config":
        c = cls()
        c.lang = d.get("lang", "pt") if d.get("lang") in ("pt", "en") else "pt"
        apps = []
        for a in d.get("apps", []):
            if isinstance(a, dict) and a.get("package"):
                apps.append(AppEntry(str(a.get("name") or a["package"]), str(a["package"]), str(a.get("apk") or "")))
        if "apps" in d:
            c.apps = apps
        for k in ("mirror_small", "mirror_awake", "mirror_screen_off", "allow_downgrade", "include_warnings"):
            if isinstance(d.get(k), bool):
                setattr(c, k, d[k])
        c.selected = str(d.get("selected") or "")
        return c


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load_config() -> Config:
    f = paths.config_file()
    try:
        return Config.from_json(json.loads(f.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return Config()


def save_config(c: Config) -> None:
    try:
        _atomic_write(paths.config_file(), json.dumps(c.to_json(), ensure_ascii=False, indent=2))
    except OSError:
        pass


# --------------------------------------------------------------------------
# Lista de verificação por app + versão
# --------------------------------------------------------------------------

DEFAULT_CHECK_IDS = ["opens", "texts", "rotate", "offline", "back", "perms"]


def checklist_path(package: str, version: str) -> Path:
    return paths.checklists() / ("%s_%s.json" % (safe_filename(package), safe_filename(version or "sem-versao")))


def load_checklist(package: str, version: str) -> dict:
    """Devolve {'done': {id: bool}, 'custom': [{'id', 'text', 'done'}]}."""
    try:
        d = json.loads(checklist_path(package, version).read_text(encoding="utf-8"))
        done = {str(k): bool(v) for k, v in (d.get("done") or {}).items()}
        custom = [
            {"id": str(c["id"]), "text": str(c["text"]), "done": bool(c.get("done"))}
            for c in d.get("custom", [])
            if isinstance(c, dict) and c.get("id") and c.get("text")
        ]
        return {"done": done, "custom": custom}
    except (OSError, ValueError, TypeError, KeyError):
        return {"done": {}, "custom": []}


def save_checklist(package: str, version: str, data: dict) -> None:
    payload = {"package": package, "version": version, "done": data.get("done", {}), "custom": data.get("custom", [])}
    try:
        _atomic_write(checklist_path(package, version), json.dumps(payload, ensure_ascii=False, indent=2))
    except OSError:
        pass
