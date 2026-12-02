"""Auditoria da interface (precisa de X11/xvfb e do adb falso)."""
import json
import os
import threading
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name == "nt" or not os.environ.get("DISPLAY"), reason="precisa de X11 (xvfb) e do adb falso")
FAKE = Path(__file__).parent / "fake"


def wait_until(app, cond, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.update()
        if cond():
            return True
        time.sleep(0.05)
    return False


def pump(app, sec):
    wait_until(app, lambda: False, sec)


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_DOWNLOADS", str(tmp_path / "dl"))
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("APKIT_ADB", str(FAKE / "adb"))
    monkeypatch.setenv("APKIT_SCRCPY", str(FAKE / "scrcpy"))
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "state.json").write_text(json.dumps(
        {"mode": "device", "installed": {"com.meupredio.app": {"name": "1.0", "code": 1}}, "running": {}, "logs": []}))
    from apkit import tools, ui

    tools._cache.clear()
    a = ui.App()
    a.state_file = tmp_path / "state" / "state.json"
    assert wait_until(a, lambda: a.device_ready, 40)
    yield a
    try:
        a.shutdown_device()
        a.shutdown_mirror()
        a.destroy()
    except Exception:
        pass


def test_queue_keeps_running_while_a_modal_dialog_is_open(app):
    """Antes, um diálogo aberto a partir de um callback parava a fila (_pump só reagendava no fim)."""
    from apkit import dialogs

    seen = {}

    def cb():
        app.after(300, lambda: app.post(lambda: seen.setdefault("ran", True)))

        def close():
            seen["during"] = seen.get("ran", False)
            [w for w in app.winfo_children() if isinstance(w, dialogs.Dialog)][-1].close()

        app.after(1200, close)
        app.dialog("t", "m")

    app.post(cb)
    assert wait_until(app, lambda: "during" in seen, 10)
    assert seen["during"] is True


def test_reinstall_with_unreadable_apk_does_not_uninstall(app, monkeypatch):
    bad = Path(app.cfg.apps[0].apk).parent / "MeuPredio.apk"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_bytes(b"isto nao e um apk")
    e = app.cfg.apps[0]
    e.apk = str(bad)
    shown = []
    monkeypatch.setattr(app, "dialog", lambda *a, **k: shown.append(a) or "ok")
    app.reinstall_app(e)
    assert wait_until(app, lambda: shown, 15), "devia mostrar o erro"
    st = json.loads(app.state_file.read_text())
    assert "com.meupredio.app" in st["installed"] and not st.get("kept"), "a app não pode ter sido desinstalada"


def test_status_report_does_not_block_the_ui_thread(app, monkeypatch):
    main = threading.current_thread()
    where = []
    real = app.adb.package_details

    def slow(pkg):
        where.append(threading.current_thread())
        return real(pkg)

    monkeypatch.setattr(app.adb, "package_details", slow)
    shown = []
    monkeypatch.setattr(app, "saved_dialog", lambda *a, **k: shown.append(a))
    app.export_status_txt(app.cfg.apps[0])
    assert wait_until(app, lambda: shown, 15)
    assert where and all(t is not main for t in where)


def test_bundle_card_shows_split_package_not_unreadable(app):
    from apkit import config
    from apkit.i18n import T

    e = config.AppEntry("Split", "com.split.app", str(Path(app.cfg.apps[0].apk).parent / "x.apks"))
    app.cfg.apps.append(e)
    Path(e.apk).parent.mkdir(parents=True, exist_ok=True)
    Path(e.apk).write_bytes(b"PK")
    app.render_cards()
    txt = app.cards["com.split.app"].v_apk.cget("text")
    assert txt == T("card.apk_bundle", name="x.apks")


def test_settings_reject_relative_storage_dir(app):
    from apkit import paths

    before = paths.storage_root()
    app.show_page("settings")
    app.apply_storage("pasta/relativa")
    assert paths.storage_root() == before and app.cfg.storage_dir == ""
    app.apply_storage(str(Path(os.environ["APKIT_HOME"]) / "meus ficheiros"))
    assert paths.storage_root().name == "meus ficheiros"


def test_paused_log_buffer_is_bounded(app):
    cap = app.pending.maxlen
    assert cap and cap == app.cfg.log_max_lines
    app.paused = True
    for i in range(cap + 50):
        app.add_log("info", "linha %d" % i, "Tag", "")
    assert len(app.pending) == cap and len(app.log_store) <= cap


def test_test_only_apk_offers_install_with_dash_t(app, monkeypatch, tmp_path):
    from test_adbclient import make_apk

    apk = make_apk(tmp_path, "com.test.only", "1.0", 1)
    st = json.loads(app.state_file.read_text())
    st["test_only"] = {"com.test.only": True}
    app.state_file.write_text(json.dumps(st))
    asked = []

    def fake_dialog(title, msg, buttons=None):
        asked.append(msg)
        return "yes" if buttons and buttons[0][0] == "yes" else "ok"

    monkeypatch.setattr(app, "dialog", fake_dialog)
    app.install_apk(apk)
    assert wait_until(app, lambda: "com.test.only" in json.loads(app.state_file.read_text())["installed"], 20)
    assert any("-t" in m for m in asked)


def test_menu_registry_is_bounded(app):
    assert app._menus.maxlen
