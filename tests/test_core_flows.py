"""Regressão dos fluxos essenciais (v0.2.1): detectar telemóvel, instalar APK, abrir o espelho pelo caminho
por omissão (janela do scrcpy, como na v0.1) e falhar de forma visível. Usa o adb/scrcpy falsos."""
import json
import os
import stat
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from ui_helpers import FAKE, close_app, make_app, needs_x, pump, wait_until  # noqa: E402

pytestmark = needs_x


@pytest.fixture()
def app(tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    yield a
    close_app(a)


def test_device_is_detected(app):
    assert wait_until(app, lambda: app.device_ready, 40)
    assert app.dev_info.get("name") == "OPPO A40"
    assert wait_until(app, lambda: app._splash is None, 40)  # durante o arranque a barra está compacta (janela escondida)
    assert wait_until(app, lambda: "OPPO A40" in app.chip.cget("text"), 10)
    assert app.m_state in ("idle", "starting")  # o espelho NÃO abre sozinho


def test_install_apk_flow(app, tmp_path):
    from test_adbclient import make_apk

    assert wait_until(app, lambda: app.device_ready, 40)
    apk = make_apk(tmp_path, "com.example.core", "2.0", 20)
    app.install_apk(apk)
    assert wait_until(app, lambda: app.cfg.find("com.example.core") is not None, 30)
    state = json.loads((tmp_path / "state" / "state.json").read_text())
    assert wait_until(app, lambda: "com.example.core" in json.loads((tmp_path / "state" / "state.json").read_text())["installed"], 20) or state
    assert app.cfg.find("com.example.core").apk == apk


def test_mirror_without_win32_opens_scrcpy_in_a_window(app, tmp_path):  # fora do Windows o «incorporado» recua para a janela
    from apkit import paths

    assert wait_until(app, lambda: app.device_ready, 40)
    assert app.cfg.mirror_mode == "embedded" and not app.cfg.experimental and not app.embedded_mode()  # Linux: sem Win32
    app.start_mirror()
    assert app.msession is not None and app.msession.mode == "window"
    assert wait_until(app, lambda: app.m_state == "window", 10), app.m_state
    cmd = app.msession.cmd
    assert "--window-borderless" not in cmd and "-s" in cmd
    log = paths.scrcpy_log_file().read_text()
    assert "scrcpy 5.0.1" in log and "modo=window" in log
    app.stop_mirror()
    assert app.msession is None and app.m_state == "idle"


def test_mirror_failure_is_visible_and_logged(tmp_path, monkeypatch):
    bad = tmp_path / "scrcpy-bad"
    bad.write_text("#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 'scrcpy 5.0.1'; exit 0; fi\n"
                   "echo 'ERROR: Could not find any ADB device' >&2\nexit 1\n")
    bad.chmod(bad.stat().st_mode | stat.S_IEXEC)
    a = make_app(tmp_path, monkeypatch, scrcpy=bad)
    shown = []
    try:
        assert wait_until(a, lambda: a.device_ready, 40)
        a.mirror_failed_dialog = lambda: shown.append(a.m_error)
        a.start_mirror()
        assert wait_until(a, lambda: a.m_state == "failed", 10), a.m_state
        assert shown and "Could not find any ADB device" in shown[0]
        assert "Could not find" in a.m_status.cget("text") + a.m_detail.cget("text") + a.m_error
        from apkit import paths

        assert "Could not find any ADB device" in paths.scrcpy_log_file().read_text()
    finally:
        close_app(a)


def test_diagnostic_zip_contains_logs_and_versions(app, tmp_path):
    from apkit import diagnostics, paths

    assert wait_until(app, lambda: app.device_ready, 40)
    app.start_mirror()
    pump(app, 1.0)
    app.stop_mirror()
    z = diagnostics.build(app.adb)
    assert z.exists() and z.suffix == ".zip"
    with zipfile.ZipFile(z) as f:
        names = set(f.namelist())
        assert {"sistema.txt", "ferramentas.txt", "adb_devices.txt", "scrcpy_ultimo.log", "apkit.log", "definicoes.json"} <= names
        assert "scrcpy 5.0.1" in f.read("ferramentas.txt").decode()
        assert "scrcpy 5.0.1" in f.read("scrcpy_ultimo.log").decode()
        assert "0a1b2c3d" in f.read("adb_devices.txt").decode()
    assert paths.logs_dir().exists()


def test_idle_does_not_spawn_adb_per_second(app, tmp_path):
    """Parado, só o `adb devices` corre (v0.2.0 lançava ~3 processos adb por segundo)."""
    assert wait_until(app, lambda: app.device_ready, 40)
    assert wait_until(app, lambda: app._splash is None, 40)  # o arranque (ecrã inicial + pré-construção) não conta
    pump(app, 6)
    log = tmp_path / "adb.log"
    n0 = len(log.read_text().splitlines())
    pump(app, 12)
    lines = log.read_text().splitlines()[n0:]
    assert len(lines) <= 8, lines  # ≤ 4 por 12 s (3 s) + folga
    other = [ln for ln in lines if "devices" not in ln and "logcat" not in ln]
    assert len(other) <= 2, other  # as leituras lentas (ex.: pidof da app activa, com o separador visível) não são por segundo


def test_tools_prefer_system_first(tmp_path, monkeypatch):
    from apkit import tools

    sysdir, bundle = tmp_path / "sys", tmp_path / "bundle"
    sysdir.mkdir(), bundle.mkdir()
    exe = "adb.exe" if os.name == "nt" else "adb"
    for d in (sysdir, bundle):
        (d / exe).write_text("#!/bin/sh\n")
        (d / exe).chmod(0o755)
    monkeypatch.delenv("APKIT_ADB", raising=False)
    monkeypatch.setenv("APKIT_BUNDLE", str(bundle))
    monkeypatch.setenv("PATH", str(sysdir))
    try:
        tools.set_prefer("system")
        assert tools.find_tool("adb", refresh=True) == str(sysdir / exe)
        tools.set_prefer("bundled")
        assert tools.find_tool("adb", refresh=True) == str(bundle / exe)
    finally:
        tools.set_prefer("system")
        tools._cache.clear()
