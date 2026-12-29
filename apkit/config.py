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
    fav: bool = False


def default_apps() -> list[AppEntry]:
    """Primeiro arranque: a lista começa VAZIA (nada pessoal vem com o programa)."""
    return []


# definições simples (nome -> valor por omissão); o tipo do valor por omissão valida o JSON lido
SETTING_DEFAULTS: dict = {
    "lang": "pt",
    "theme": "dark",              # system | dark | light | pastel | midnight | graphite | sepia | contrast
    "theme_accents": {},          # tema -> acento escolhido (vazio = o do tema)
    "window_state": "maximized",  # maximized | normal | remember
    "win_geometry": "",
    "win_zoomed": True,
    "schema": 5,                  # 4 = v0.2.2 (ecrã incorporado por omissão); 5 = v0.2.5 (perfis de fluidez)
    "mirror_embed_method": "auto",  # auto | setparent | setparent_root | overlay | capture (o 1.º a tentar; os outros são recuo)
    "mirror_mode": "embedded",    # embedded (o ecrã dentro da coluna do APKit) | window (janela própria do scrcpy)
    "experimental": False,        # mostra as funções experimentais (macros, cópia de dados, rede/idioma por app, inspecção…)
    "tools_prefer": "system",     # system (PATH/WinGet primeiro, como na v0.1) | bundled
    "show_noise": False,          # Erros: mostrar também o ruído do sistema (por omissão fica escondido)
    "mirror_col_pct": 0,          # largura da coluna do ecrã em % da janela (0 = predefinição 42 %; arrastar o divisor guarda aqui)
    "mirror_visible": True,
    "mirror_auto_open": True,     # abre (e volta a incorporar) o ecrã ao ligar o telemóvel
    "mirror_max_size": 1024,
    "mirror_bitrate": "8M",
    "mirror_fps": 60,             # limite de imagens por segundo (0 = sem limite)
    "mirror_profile": "equilibrado",  # rapido | equilibrado | qualidade | personalizado
    "guide_hide": False,          # «Não mostrar mais o guia de primeira ligação»
    "guide_done": False,          # o guia já foi concluído uma vez
    "wifi_last": {},              # último telemóvel ligado sem fios: {ip, port, serial, name, ssid}
    "mirror_awake": True,
    "mirror_screen_off": False,
    "mirror_show_touches": False,
    "mirror_audio": False,
    "right_click": "menu",        # menu | back
    "record_method": "auto",      # auto | screenrecord | scrcpy
    "storage_dir": "",
    "log_level": "error",         # crash | error | warn | info
    "log_max_lines": 5000,
    "update_check": False,
    "alerts": True,
    "always_on_top": False,
    "allow_downgrade": False,
    "selected": "",
    "last_tab": "apps",
}
CHOICES = {
    "lang": ("pt", "en"),
    "window_state": ("maximized", "normal", "remember"),
    "right_click": ("menu", "back"),
    "mirror_mode": ("window", "embedded"),
    "mirror_embed_method": ("auto", "setparent", "setparent_root", "overlay", "capture"),
    "tools_prefer": ("system", "bundled"),
    "record_method": ("auto", "screenrecord", "scrcpy"),
    "log_level": ("crash", "error", "warn", "info"),
    "mirror_bitrate": ("2M", "4M", "6M", "8M", "12M", "16M", "24M"),
    "mirror_profile": ("rapido", "equilibrado", "qualidade", "personalizado"),
    "last_tab": ("device", "apps", "errors", "files", "settings"),
}


@dataclass
class Config:
    apps: list[AppEntry] = field(default_factory=default_apps)
    lang: str = "pt"
    theme: str = "dark"
    theme_accents: dict = field(default_factory=dict)
    wifi_last: dict = field(default_factory=dict)
    guide_hide: bool = False
    guide_done: bool = False
    window_state: str = "maximized"
    win_geometry: str = ""
    win_zoomed: bool = True
    schema: int = 5
    mirror_mode: str = "embedded"
    mirror_embed_method: str = "auto"
    experimental: bool = False
    tools_prefer: str = "system"
    mirror_col_pct: int = 0
    mirror_visible: bool = True
    mirror_auto_open: bool = True
    show_noise: bool = False
    mirror_max_size: int = 1024
    mirror_bitrate: str = "8M"
    mirror_fps: int = 60
    mirror_profile: str = "equilibrado"
    mirror_awake: bool = True
    mirror_screen_off: bool = False
    mirror_show_touches: bool = False
    mirror_audio: bool = False
    right_click: str = "menu"
    record_method: str = "auto"
    storage_dir: str = ""
    log_level: str = "error"
    log_max_lines: int = 5000
    update_check: bool = False
    alerts: bool = True
    always_on_top: bool = False
    allow_downgrade: bool = False
    selected: str = ""
    last_tab: str = "apps"

    previous_apps: list[AppEntry] = field(default_factory=list, init=False, repr=False)

    def begin_session(self):
        """Uma sessão nova não abre nem inspecciona os ficheiros da anterior."""
        self.previous_apps, self.apps = self.apps, []
        self.selected = ""

    def restore_previous(self):
        resumed = [a for a in self.previous_apps if not self.find(a.package)]
        self.apps.extend(resumed)
        self.previous_apps.clear()
        return resumed

    def find(self, package: str) -> AppEntry | None:
        for a in self.apps:
            if a.package == package:
                return a
        return None

    def accent_for(self, theme: str) -> str:
        return str(self.theme_accents.get(theme, ""))

    def set_accent(self, theme: str, accent: str) -> None:
        if accent:
            self.theme_accents[theme] = accent
        else:
            self.theme_accents.pop(theme, None)

    def reset_settings(self) -> None:
        """Volta às predefinições (mantém a lista de apps e a app seleccionada)."""
        keep = {"selected": self.selected}
        for k, v in SETTING_DEFAULTS.items():
            setattr(self, k, dict(v) if isinstance(v, dict) else v)
        for k, v in keep.items():
            setattr(self, k, v)

    # ------------------------------------------------------------------
    def to_json(self) -> dict:
        d = {k: getattr(self, k) for k in SETTING_DEFAULTS}
        active = {a.package for a in self.apps}
        d["apps"] = [asdict(a) for a in self.apps]
        d["apps"].extend(asdict(a) for a in self.previous_apps if a.package not in active)
        return d

    @classmethod
    def from_json(cls, d: dict) -> "Config":
        c = cls()
        if not isinstance(d, dict):  # ficheiro com JSON válido mas de outro tipo (ex.: uma lista)
            return c
        for k, default in SETTING_DEFAULTS.items():
            if k not in d:
                continue
            v = d[k]
            if isinstance(default, dict):
                ok = isinstance(v, dict)
                if ok and k == "wifi_last":
                    v = {str(a): (int(b) if a == "port" and str(b).isdigit() else str(b)) for a, b in v.items()
                         if str(a) in ("ip", "port", "serial", "name", "ssid", "gw")}
                elif ok:
                    v = {str(a): str(b) for a, b in v.items() if str(a) in ("system", *_theme_names()) and str(b) in _accent_names()}
            elif isinstance(default, bool):
                ok = isinstance(v, bool)
            elif isinstance(default, int):
                ok = isinstance(v, int) and not isinstance(v, bool)
            else:
                ok = isinstance(v, str)
            if ok and (k not in CHOICES or v in CHOICES[k]):
                setattr(c, k, v)
        if c.theme != "system" and c.theme not in _theme_names():
            c.theme = "dark"
        c.log_max_lines = max(500, min(c.log_max_lines, 50000))
        if c.mirror_col_pct and not 25 <= c.mirror_col_pct <= 65:
            c.mirror_col_pct = 0
        if int(d.get("schema", 1) or 1) < 3:  # definições da v0.2.0: volta ao caminho seguro do espelho
            c.mirror_mode, c.mirror_auto_open, c.mirror_visible, c.experimental = "window", False, True, False
            c.right_click = "menu"
        if int(d.get("schema", 1) or 1) < 4:  # v0.2.2: o ecrã deve estar incorporado na janela do APKit
            c.mirror_mode, c.mirror_auto_open = "embedded", True
        if int(d.get("schema", 1) or 1) < 5:  # v0.2.5: perfil «Equilibrado» (60 fps, 1024 px, 8M) por omissão
            from . import profiles
            profiles.apply_profile(c, profiles.DEFAULT)
        if not 0 <= c.mirror_fps <= 240:
            c.mirror_fps = SETTING_DEFAULTS["mirror_fps"]
        c.schema = 5
        if not 0 <= c.mirror_max_size <= 8192:  # 0 = tamanho original; o resto não é um valor válido do scrcpy
            c.mirror_max_size = SETTING_DEFAULTS["mirror_max_size"]
        apps, seen = [], set()
        raw_apps = d.get("apps", [])
        for a in raw_apps if isinstance(raw_apps, list) else []:
            if isinstance(a, dict) and a.get("package") and str(a["package"]) not in seen:  # sem duplicados
                seen.add(str(a["package"]))
                apps.append(AppEntry(str(a.get("name") or a["package"]), str(a["package"]), str(a.get("apk") or ""),
                                     bool(a.get("fav", False))))
        if "apps" in d:
            c.apps = apps
        return c


def _theme_names() -> list[str]:
    from . import theme

    return list(theme.THEMES)


def _accent_names() -> list[str]:
    from . import theme

    return list(theme.ACCENTS)


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load_config() -> Config:
    f = paths.config_file()
    try:
        # utf-8-sig: o Bloco de Notas do Windows grava com BOM e o json.loads rejeita-o
        return Config.from_json(json.loads(f.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError, AttributeError) as e:
        if isinstance(e, ValueError) and f.exists():  # ficheiro estragado: guarda-o antes de o próximo save o apagar
            try:
                os.replace(f, f.with_suffix(".json.bad"))
            except OSError:
                pass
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
