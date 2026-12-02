"""Ajudas partilhadas pelos testes de interface (X11 + adb/scrcpy falsos)."""
import os
import time
from pathlib import Path

import pytest

FAKE = Path(__file__).parent / "fake"
needs_x = pytest.mark.skipif(os.name == "nt" or not os.environ.get("DISPLAY"), reason="precisa de X11 (xvfb) e do adb falso")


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


def make_app(tmp_path, monkeypatch, scrcpy=None, adb_log=True):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_DOWNLOADS", str(tmp_path / "dl"))
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "state"))
    if adb_log:
        monkeypatch.setenv("FAKE_ADB_LOG", str(tmp_path / "adb.log"))
    monkeypatch.setenv("APKIT_ADB", str(FAKE / "adb"))
    monkeypatch.setenv("APKIT_SCRCPY", str(scrcpy or FAKE / "scrcpy"))
    from apkit import tools, ui

    tools._cache.clear()
    tools._ver_cache.clear() if hasattr(tools, "_ver_cache") else None
    return ui.App()


def close_app(a):
    try:
        a._on_close()  # pára as threads (monitor, logcat) como ao fechar a janela; senão vazam entre testes
    except Exception:
        try:
            a.destroy()
        except Exception:
            pass
