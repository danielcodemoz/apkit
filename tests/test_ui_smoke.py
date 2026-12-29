"""Teste de fumo da interface (precisa de um ecrã X: no CI Linux corre com xvfb-run). Usa o adb/scrcpy falsos."""
import os
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name == "nt" or not os.environ.get("DISPLAY"), reason="precisa de X11 (xvfb) e do adb falso")
FAKE = Path(__file__).parent / "fake"


def pump(app, sec):
    t0 = time.time()
    while time.time() - t0 < sec:
        app.update()
        time.sleep(0.03)


def wait_until(app, cond, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.update()
        if cond():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_DOWNLOADS", str(tmp_path / "dl"))
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("APKIT_ADB", str(FAKE / "adb"))
    monkeypatch.setenv("APKIT_SCRCPY", str(FAKE / "scrcpy"))
    from apkit import tools, ui

    tools._cache.clear()
    from ui_helpers import seed_sample_apps

    seed_sample_apps(tmp_path)
    a = ui.App(restore_apps=True)
    yield a
    try:
        a._on_close()
    except Exception:
        pass


def test_start_pages_themes_and_mirror_toggle(app):
    from apkit import theme as th

    assert wait_until(app, lambda: app.device_ready, 40), "o telemóvel falso devia ficar pronto"
    for page in ("device", "apps", "errors", "files", "settings"):
        app.show_page(page)
        pump(app, 0.4)
    for name in th.THEME_NAMES:
        app.cfg.theme = name
        th.apply(name, app.cfg.accent_for(name))
        app.rebuild_ui("settings")
        pump(app, 0.3)
    app.toggle_mirror_panel()
    assert not app.cfg.mirror_visible
    app.toggle_mirror_panel()
    assert app.cfg.mirror_visible
    # o menu de contexto abre e fecha sem erros
    app.mirror_context(app.host.winfo_rootx() + 50, app.host.winfo_rooty() + 80)
    pump(app, 0.3)
    for m in list(app._menus):
        m.close()
    assert app.device_wh()[0] > 0


def test_selfcheck_json(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("APKIT_ADB", str(FAKE / "adb"))
    monkeypatch.setenv("APKIT_SCRCPY", str(FAKE / "scrcpy"))
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "state"))
    from apkit import selfcheck, tools

    tools._cache.clear()
    out = tmp_path / "sc.json"
    assert selfcheck.run(str(out)) == 0
    import json

    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["ok"] and d["ui"] == "ok" and d["scrcpy_pinned"]
