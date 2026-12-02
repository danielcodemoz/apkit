import re
from pathlib import Path

from apkit import config, i18n


def test_config_defaults_and_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "appdata"))
    c = config.load_config()
    assert [a.package for a in c.apps] == ["com.meupredio.app", "com.cleandays.cleandays", "com.statusgo.app.debug"]
    assert c.apps[0].apk.endswith("MeuPredio.apk") and "APK-teste" in c.apps[0].apk
    c.lang = "en"
    c.apps.append(config.AppEntry("X", "com.x.y", ""))
    config.save_config(c)
    c2 = config.load_config()
    assert c2.lang == "en" and c2.find("com.x.y") is not None and len(c2.apps) == 4


def test_config_corrupt_file_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path))
    (tmp_path / "APKit").mkdir()
    (tmp_path / "APKit" / "config.json").write_text("{not json", encoding="utf-8")
    assert config.load_config().lang == "pt"


def test_checklist_per_app_and_version(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path))
    data = {"done": {"opens": True}, "custom": [{"id": "c1", "text": "Login", "done": True}]}
    config.save_checklist("com.a.b", "1.0", data)
    assert config.load_checklist("com.a.b", "1.0") == data
    assert config.load_checklist("com.a.b", "1.1") == {"done": {}, "custom": []}  # versão nova = lista nova
    assert config.checklist_path("com.a.b", "1.0").parent.name == "checklists"
    assert set(config.DEFAULT_CHECK_IDS) == {"opens", "texts", "rotate", "offline", "back", "perms"}


def test_i18n_complete():
    for key, v in i18n.S.items():
        assert v.get("pt") and v.get("en"), key
        ph = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
        assert ph(v["pt"]) == ph(v["en"]), key
    for code, v in i18n.INSTALL_ERRORS.items():
        assert v["pt"] and v["en"], code
    assert len(i18n.HELP["pt"]) == len(i18n.HELP["en"]) >= 6
    helptext = " ".join(t + b for t, b in i18n.HELP["pt"])
    assert "INSTALL_FAILED_USER_RESTRICTED" in helptext and "unauthorized" in helptext


def test_every_key_used_in_code_exists():
    src = "\n".join(p.read_text(encoding="utf-8") for p in Path(i18n.__file__).parent.glob("*.py") if p.name != "i18n.py")
    used = set(re.findall(r'\bT\("([a-z_.0-9]+)"', src))
    used |= set(re.findall(r'"((?:btn|opt|mirror|drop|apps|log|st|msg|dlg|field|badge|busy|tab|err|card|help)\.[a-z_0-9]+)"', src))
    missing = sorted(k for k in used if not k.endswith(".") and k not in i18n.S)
    assert not missing, missing
    for i in config.DEFAULT_CHECK_IDS:
        assert "chk." + i in i18n.S


def test_all_string_literals_that_look_like_keys_exist():
    """Qualquer "prefixo.chave" no código cujo prefixo seja de i18n tem de existir (apanha chaves fora de T(...))."""
    src = "\n".join(p.read_text(encoding="utf-8") for p in Path(i18n.__file__).parent.glob("*.py")
                    if p.name not in ("i18n.py", "i18n2.py"))
    prefixes = {k.split(".")[0] for k in i18n.S}
    ignore = {"os.name", "os.path"}
    bad = sorted(k for k in set(re.findall(r'"([a-z]+\.[a-z_0-9]+)"', src))
                 if k.split(".")[0] in prefixes and k not in i18n.S and k not in ignore and not k.endswith("."))
    assert not bad, bad


def test_placeholders_match_between_languages():
    for key, e in i18n.S.items():
        pt, en = e.get("pt", ""), e.get("en", "")
        assert set(re.findall(r"{(\w+)}", pt)) == set(re.findall(r"{(\w+)}", en)), key
        assert pt and en, key


def test_language_switch():
    i18n.set_lang("en")
    assert i18n.T("st.none") == "No phone"
    i18n.set_lang("pt")
    assert i18n.T("st.none") == "Sem telemóvel"
    assert "{" not in i18n.T("st.connected", name="OPPO A40") and "OPPO A40" in i18n.T("st.connected", name="OPPO A40")
    assert i18n.install_error_text("INSTALL_FAILED_USER_RESTRICTED").startswith("O telemóvel bloqueou")


def test_settings_roundtrip_and_validation(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path))
    c = config.load_config()
    assert c.theme == "dark" and c.window_state == "maximized" and c.right_click == "menu" and c.update_check is False
    c.theme, c.mirror_max_size, c.log_level = "sepia", 1280, "warn"
    c.set_accent("sepia", "rose")
    c.apps[0].fav = True
    config.save_config(c)
    c2 = config.load_config()
    assert (c2.theme, c2.accent_for("sepia"), c2.accent_for("dark"), c2.mirror_max_size, c2.log_level) == ("sepia", "rose", "", 1280, "warn")
    assert c2.apps[0].fav is True
    bad = config.Config.from_json({"theme": "neon", "theme_accents": {"dark": "x", "light": "blue", "neon": "teal"}, "window_state": "huge", "mirror_max_size": "big",
                                   "log_max_lines": 1, "update_check": "yes"})
    assert bad.theme == "dark" and bad.theme_accents == {"light": "blue"} and bad.window_state == "maximized"
    assert bad.mirror_max_size == 1024 and bad.log_max_lines == 500 and bad.update_check is False
    c2.reset_settings()
    assert c2.theme == "dark" and c2.theme_accents == {} and c2.apps[0].fav is True


def test_every_theme_complete():
    from apkit import theme
    need = {"base", "accent", "pt", "en", "bg", "bar", "surface", "surface2", "raised", "border", "text", "muted",
            "faint", "log", "mirror", "ok", "warn", "err", "err_soft", "err_hover", "crash", "star"}
    for name, t in theme.THEMES.items():
        assert need <= set(t), name
        assert t["base"] in ("dark", "light") and t["accent"] in theme.ACCENTS
        theme.apply(name)
        assert theme.resolved_name() == name and theme.BG[0] == t["bg"]
        for acc in theme.ACCENT_NAMES:
            theme.apply(name, acc)
            assert theme.accent_name() == acc
    theme.apply("dark")
