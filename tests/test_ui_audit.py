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
        {"mode": "device", "installed": {"com.example.alpha": {"name": "1.0", "code": 1}}, "running": {}, "logs": []}))
    from apkit import tools, ui

    tools._cache.clear()
    from ui_helpers import seed_sample_apps

    seed_sample_apps(tmp_path)
    a = ui.App(restore_apps=True)
    a.state_file = tmp_path / "state" / "state.json"
    assert wait_until(a, lambda: a.device_ready, 40)
    yield a
    try:
        a._stop.set()  # pára o monitor (senão vaza para os testes seguintes e polui o registo do adb falso)
        a._wake.set()
        a.shutdown_device()
        a.shutdown_mirror()
        a.shutdown_errors()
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
    bad = Path(app.cfg.apps[0].apk).parent / "AppAlfa.apk"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_bytes(b"isto nao e um apk")
    e = app.cfg.apps[0]
    e.apk = str(bad)
    shown = []
    monkeypatch.setattr(app, "dialog", lambda *a, **k: shown.append(a) or "ok")
    app.reinstall_app(e)
    assert wait_until(app, lambda: shown, 15), "devia mostrar o erro"
    st = json.loads(app.state_file.read_text())
    assert "com.example.alpha" in st["installed"] and not st.get("kept"), "a app não pode ter sido desinstalada"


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


def _fill_form_and_ok(app, values, delay=400):
    """Preenche os campos de texto (por ordem) do último diálogo aberto e carrega em OK (o 1.º botão criado)."""
    import customtkinter as ctk

    from apkit import dialogs

    def go():
        top = [w for w in app.winfo_children() if isinstance(w, dialogs.Dialog)][-1]
        entries = []

        def walk(w):
            for c in w.winfo_children():
                if isinstance(c, ctk.CTkEntry):
                    entries.append(c)
                walk(c)

        walk(top.body)
        for e, v in zip(entries, values):
            e.delete(0, "end")
            e.insert(0, v)
        top.foot.winfo_children()[0].invoke()

    app.after(delay, go)


def test_add_app_form_end_to_end(app):
    _fill_form_and_ok(app, ["Minha App", "com.minha.app", ""])
    app.add_app()
    assert app.cfg.find("com.minha.app") is not None
    assert "com.minha.app" in app.cards
    _fill_form_and_ok(app, ["Outra", "pacote invalido", ""])
    shown = []
    app.dialog = lambda *a, **k: shown.append(a) or "ok"
    app.add_app()
    assert app.cfg.find("pacote invalido") is None and shown


def test_deep_link_dialog_sends_one_quoted_argument(app, tmp_path):
    e = app.cfg.apps[0]
    _fill_form_and_ok(app, ["https://x.com/a?b=1&c=2", "android.intent.action.VIEW"])
    app.app_intent(e)
    log = tmp_path / "state" / "am_start.txt"
    assert wait_until(app, log.exists, 15)
    line = log.read_text().strip().splitlines()[-1]
    assert "'https://x.com/a?b=1&c=2'" in line and line.endswith(e.package)


def test_new_folder_form_creates_remote_dir(app, tmp_path):
    app.show_page("files")
    pump(app, 0.5)
    _fill_form_and_ok(app, ["Pasta Nova"])
    app.files_mkdir()
    made = tmp_path / "state" / "fs" / "sdcard" / "Pasta Nova"
    assert wait_until(app, made.is_dir, 15)


def test_app_actions_smoke_without_callback_errors(app, monkeypatch, caplog, tmp_path):
    """Corre as acções do menu «⋯ Mais» contra o adb falso e garante que nenhum callback da interface rebenta."""
    import logging

    caplog.set_level(logging.ERROR, logger="apkit")
    monkeypatch.setattr(app, "dialog", lambda title, msg, buttons=None: buttons[0][0] if buttons else "ok")
    monkeypatch.setattr("apkit.dialogs.show_text", lambda *a, **k: None)
    monkeypatch.setattr("apkit.ui.open_path", lambda p: None)
    monkeypatch.setattr("apkit.dialogs.ask", lambda parent, title, msg, buttons, width=520: buttons[0][0])
    e = app.cfg.apps[0]
    assert wait_until(app, lambda: app.pkg_info.get(e.package) is not None, 20)
    for fn in (app.open_app, app.stop_app, app.clear_cache, app.clear_app, app.app_info, app.app_memory, app.app_settings,
               lambda x: app.app_network(x, False), lambda x: app.app_network(x, True), app.app_export_apk,
               app.export_status_txt, app.export_errors_png, lambda x: app.export_bundle(x)):
        fn(e)
        pump(app, 1.2)
    pump(app, 1)
    # exportações criadas só agora, em Transferências\APKit\<app>; esperar por elas (em vez de um tempo fixo) evita falhas em CI lento
    out = tmp_path / "dl" / "APKit" / e.name

    def _exports_ready():
        files = [p for p in out.rglob("*") if p.is_file()]
        got = {p.name.split("_")[0] for p in files}
        return {"estado", "erros", "bugreport"} <= got and any(p.suffix == ".apk" for p in files)

    wait_until(app, _exports_ready, 40)
    pump(app, 1)
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR], [r.getMessage() for r in caplog.records]
    names = sorted(p.name.split("_")[0] for p in out.rglob("*") if p.is_file())
    assert "estado" in names and "erros" in names and "bugreport" in names and any(p.suffix == ".apk" for p in out.rglob("*"))


def test_crash_on_launch_shows_in_error_log_and_counts(app, monkeypatch, tmp_path):
    st = json.loads(app.state_file.read_text())
    st["crash_on_launch"] = {"com.example.alpha": True}
    app.state_file.write_text(json.dumps(st))
    monkeypatch.setattr(app, "dialog", lambda *a, **k: "ok")
    e = app.cfg.apps[0]
    app.select_app(e.package)
    app.show_page("errors")
    assert wait_until(app, lambda: app.logstream is not None and app.logstream.alive, 20)
    pump(app, 1.0)
    app.open_app(e)
    assert wait_until(app, lambda: app.counts["crash"] >= 1, 20)
    text = app.log_box.get("1.0", "end")
    assert "FATAL EXCEPTION" in text and "NullPointerException" in text
    assert "this error belongs to someone else" not in text  # erros de outras apps não aparecem
    # exportar o TXT cria o ficheiro só agora
    shown = []
    monkeypatch.setattr(app, "saved_dialog", lambda *a, **k: shown.append(a))
    app.export_errors_txt()
    assert shown and Path(shown[0][1]).read_text(encoding="utf-8").count("FATAL EXCEPTION") >= 1
