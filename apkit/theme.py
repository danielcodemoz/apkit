"""Temas do APKit. Cada tema tem uma base neutra e UM acento calmo (escolhido nas Definições).

As cores são expostas como atributos do módulo (BG, SURFACE, TEXT, ...) em forma de tuplas
(c, c) para o customtkinter; `apply()` troca-as e a interface reconstrói-se com o novo tema.
"""
from __future__ import annotations

import os

import customtkinter as ctk

FONT = "Segoe UI" if os.name == "nt" else None

# Grelha de espaçamento e alturas (todas as páginas usam estes valores): 4 / 8 / 12 / 16 / 20
PAD = 20          # margem lateral das páginas
GAP = 8           # espaço entre controlos vizinhos
CARD_PAD = 16     # margem interior dos cartões
RADIUS = 10
H_TINY, H_SM, H_MD, H_LG = 24, 30, 36, 40   # alturas de controlos: ligação, compacto, normal (botões/campos/menus), destaque
ICON = 17         # tamanho dos ícones nos botões

# nome -> (rótulo PT, rótulo EN, base, paleta). Amarelo só em avisos/estrela dos favoritos.
THEMES: dict[str, dict] = {
    "dark": dict(
        base="dark", accent="teal", pt="Escuro", en="Dark",
        bg="#14171A", bar="#0F1214", surface="#1B1F23", surface2="#242A2F", raised="#2C3339", border="#2A3036",
        text="#E5E8EB", muted="#8B949E", faint="#5F6872", log="#101316", mirror="#0B0D0F",
        ok="#58B98C", warn="#E0B040", err="#F0786E", err_soft="#35201F", err_hover="#4A2826", crash="#3A1E1D", star="#E3B341"),
    "light": dict(
        base="light", accent="teal", pt="Claro", en="Light",
        bg="#F3F4F6", bar="#FFFFFF", surface="#FFFFFF", surface2="#F0F2F4", raised="#E4E7EB", border="#DADDE2",
        text="#1C2127", muted="#66707B", faint="#98A1AB", log="#FAFBFC", mirror="#E2E5E9",
        ok="#2F7D5B", warn="#A66A00", err="#B3392F", err_soft="#F6E3E1", err_hover="#E9C9C6", crash="#F9E1DE", star="#C99700"),
    "pastel": dict(
        base="light", accent="violet", pt="Pastel", en="Pastel",
        bg="#F6F2FA", bar="#FFFDFF", surface="#FFFFFF", surface2="#F1EBF7", raised="#E6DDF0", border="#E0D6EA",
        text="#2E2640", muted="#7A6F8E", faint="#A99FBB", log="#FBF8FE", mirror="#E9E1F2",
        ok="#3F8F6B", warn="#A8701A", err="#B84A5A", err_soft="#F8E4E8", err_hover="#EFCBD2", crash="#FAE3E7", star="#D19A1E"),
    "midnight": dict(
        base="dark", accent="blue", pt="Azul-nocturno", en="Midnight blue",
        bg="#0D1320", bar="#0A0F1A", surface="#141C2E", surface2="#1C2640", raised="#25314F", border="#223050",
        text="#E4EAF6", muted="#8794B3", faint="#5A6788", log="#0A101C", mirror="#070B14",
        ok="#5CC196", warn="#E2B64A", err="#F27F86", err_soft="#2E1B26", err_hover="#442433", crash="#34192A", star="#E6B94A"),
    "graphite": dict(
        base="dark", accent="slate", pt="Grafite", en="Graphite",
        bg="#1E1F21", bar="#18191A", surface="#27282B", surface2="#303236", raised="#3A3C41", border="#36383C",
        text="#E8E8EA", muted="#9A9CA3", faint="#6C6E75", log="#17181A", mirror="#111213",
        ok="#6CBF93", warn="#DDB046", err="#EE7F77", err_soft="#38231F", err_hover="#4D2C27", crash="#3D2320", star="#E0B040"),
    "sepia": dict(
        base="light", accent="amber", pt="Sépia / Papel", en="Sepia / Paper",
        bg="#F1E8D4", bar="#F8F1E0", surface="#FBF6E9", surface2="#EFE5CE", raised="#E5D9BC", border="#DDD0B2",
        text="#3A3023", muted="#7B6D58", faint="#A89A82", log="#FDF9EF", mirror="#E7DCC2",
        ok="#4F7F4A", warn="#9A6410", err="#A8402F", err_soft="#F3DDD2", err_hover="#E8C7B9", crash="#F5DACF", star="#B9851B"),
    "contrast": dict(
        base="dark", accent="teal", pt="Alto contraste", en="High contrast", bright=True,
        bg="#000000", bar="#000000", surface="#0A0A0A", surface2="#161616", raised="#262626", border="#8C8C8C",
        text="#FFFFFF", muted="#D0D0D0", faint="#A0A0A0", log="#000000", mirror="#000000",
        ok="#5CF2A0", warn="#FFD84D", err="#FF7B72", err_soft="#2A0A0A", err_hover="#4A1010", crash="#3A0000", star="#FFD84D"),
}
THEME_NAMES = ["system"] + list(THEMES)

# nome -> (base claro, hover claro, suave claro, base escuro, hover escuro, suave escuro)
ACCENTS = {
    "teal": ("#0F766E", "#0B5F58", "#D7ECE9", "#1E9C92", "#27B3A7", "#173633"),
    "blue": ("#2F5FB3", "#254E96", "#DCE6F6", "#4C86DB", "#639AEA", "#1B2A41"),
    "green": ("#2F7D4F", "#256640", "#DAEDE1", "#4BAA73", "#62C085", "#1B3325"),
    "violet": ("#5B4FB8", "#4A3F9C", "#E3E0F5", "#8479E0", "#968DEB", "#27233F"),
    "rose": ("#B04A6B", "#963C5A", "#F4DFE6", "#D8708F", "#E383A0", "#3A222B"),
    "amber": ("#9A6410", "#7F520C", "#F1E2C4", "#C98A2B", "#DB9D3F", "#3A2B14"),
    "slate": ("#4B5D70", "#3C4C5D", "#DEE4EA", "#7C93AB", "#92A8BF", "#262E37"),
}
ACCENT_NAMES = list(ACCENTS)

_theme = "dark"       # nome escolhido (pode ser "system")
_resolved = "dark"    # tema real em uso
_accent = "teal"


class Col(list):
    """Cor «viva»: lista [claro, escuro] que o customtkinter aceita como tupla. Os widgets guardam ESTE objecto;
    trocar de tema é alterar o conteúdo no mesmo sítio e mandar redesenhar (sem reconstruir a interface)."""
    __slots__ = ()
    __hash__ = object.__hash__

    def set(self, v: str) -> None:
        self[:] = [v, v]


def _t(v: str) -> "Col":
    c = Col()
    c.set(v)
    return c


_live: dict[str, Col] = {}
_ACC, _ACC_H, _ACC_S, _ON_ACC = _t("#000000"), _t("#000000"), _t("#000000"), _t("#FFFFFF")


def system_is_dark() -> bool:
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
        except Exception:
            return True
    try:
        return (os.environ.get("APKIT_SYSTEM_THEME") or "dark").lower() != "light"
    except Exception:
        return True


def resolve(name: str) -> str:
    if name == "system":
        return "dark" if system_is_dark() else "light"
    return name if name in THEMES else "dark"


def _lighten(hexcol: str, k: float = 0.28) -> str:
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(int(c + (255 - c) * k) for c in (r, g, b))


def _lum(hexcol: str) -> float:
    r, g, b = (int(hexcol[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def apply(name: str, accent: str = "", set_mode: bool = True) -> str:
    """Activa um tema (e opcionalmente o acento) ALTERANDO as cores vivas no mesmo sítio. Devolve o nome real do tema.
    set_mode=False não mexe no modo claro/escuro do customtkinter (o chamador trata do redesenho)."""
    global _theme, _resolved, _accent
    _theme = name if name in THEME_NAMES else "dark"
    _resolved = resolve(_theme)
    th = THEMES[_resolved]
    _accent = accent if accent in ACCENTS else th["accent"]
    g = globals()
    for k, var in (("bg", "BG"), ("bar", "BAR"), ("surface", "SURFACE"), ("surface2", "SURFACE2"),
                   ("raised", "RAISED"), ("border", "BORDER"), ("text", "TEXT"), ("muted", "MUTED"),
                   ("faint", "FAINT"), ("log", "LOG_BG"), ("mirror", "MIRROR_BG"), ("ok", "OK"), ("warn", "WARN"),
                   ("err", "ERR"), ("err_soft", "ERR_SOFT"), ("err_hover", "ERR_HOVER"), ("crash", "CRASH_BG"),
                   ("star", "STAR")):
        c = _live.get(var)
        if c is None:
            c = _live[var] = _t(th[k])
        else:
            c.set(th[k])
        g[var] = c
    if "WHITE" not in _live:
        _live["WHITE"] = g["WHITE"] = _t("#FFFFFF")
    base, hover, soft = _acc()
    _ACC.set(base)
    _ACC_H.set(hover)
    _ACC_S.set(soft)
    _ON_ACC.set("#0B0B0B" if _lum(base) > 0.55 else "#FFFFFF")
    if set_mode:
        ctk.set_appearance_mode(th["base"])
    return _resolved


def base_mode() -> str:
    return THEMES[_resolved]["base"]


def theme_name() -> str:
    return _theme


def resolved_name() -> str:
    return _resolved


def is_dark() -> bool:
    return THEMES[_resolved]["base"] == "dark"


def _acc(name: str | None = None, resolved: str | None = None) -> tuple[str, str, str]:
    th = THEMES[resolved or _resolved]
    a = ACCENTS[name or _accent]
    if th["base"] == "dark":
        base, hover, soft = a[3], a[4], a[5]
    else:
        base, hover, soft = a[0], a[1], a[2]
    if th.get("bright"):
        base, hover = _lighten(base, 0.35), _lighten(hover, 0.5)
    return base, hover, soft


def accent() -> Col:
    return _ACC


def accent_hover() -> Col:
    return _ACC_H


def accent_soft() -> Col:
    return _ACC_S


def on_accent() -> Col:
    """Cor do texto sobre o acento (preto ou branco conforme o contraste)."""
    return _ON_ACC


def accent_name() -> str:
    return _accent


def accent_swatch(name: str) -> tuple:
    return _t(_acc(name)[0])


def accent_hex() -> str:
    return _acc()[0]


def pick(color) -> str:
    """Resolve uma cor (tupla ou texto) para uma cor simples (widgets tk puros, PIL)."""
    if isinstance(color, (tuple, list)):
        return color[0]
    return color


def preview_colors(name: str, accent_name_: str = "") -> dict:
    """Cores de um tema para desenhar a pré-visualização (sem o activar)."""
    r = resolve(name)
    th = dict(THEMES[r])
    base, hover, soft = _acc(accent_name_ or th["accent"], r)
    th.update(accent=base, accent_soft=soft)
    return th


def family() -> str:
    """Nome de família para fontes tk/ttk dadas em píxeis (a «TkDefaultFont» é um nome de fonte, não uma família)."""
    if FONT:
        return FONT
    try:
        import tkinter.font as tkfont

        return tkfont.nametofont("TkDefaultFont").actual("family")
    except Exception:
        return "DejaVu Sans"


def font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT, size=size, weight=weight)


def mono(size: int = 12) -> ctk.CTkFont:
    return ctk.CTkFont(family="Consolas" if os.name == "nt" else "DejaVu Sans Mono", size=size)


apply("dark")
