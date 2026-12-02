"""Auditoria com o adb falso (não corre no Windows: o fake é um script com shebang)."""
import os
from pathlib import Path

import pytest

from apkit import paths
from apkit.adbclient import Adb, AdbError

FAKE = str(Path(__file__).parent / "fake" / "adb")
pytestmark = pytest.mark.skipif(os.name == "nt", reason="adb falso é um script com shebang")


@pytest.fixture()
def adb(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_ADB", FAKE)
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "st"))
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "ad"))
    monkeypatch.setenv("APKIT_DOWNLOADS", str(tmp_path / "dl"))
    from apkit import tools

    tools._cache.clear()
    a = Adb()
    a.set_serial("0a1b2c3d")
    return a


def test_screencap_fallback_never_writes_into_downloads(adb, tmp_path):
    data = adb.screencap_bytes()  # o exec-out do fake falha -> usa screencap + pull
    assert data.startswith(b"\x89PNG")
    dl = tmp_path / "dl"
    assert not dl.exists() or not any(dl.rglob("*")), "não pode criar pastas/ficheiros em Transferências"
    assert not list(paths.tmp_dir().glob("cap_*.png")), "o ficheiro temporário tem de ser apagado"


def test_pull_remote_sanitises_windows_invalid_names(adb, tmp_path):
    fs = tmp_path / "st" / "fs" / "sdcard" / "Download"
    fs.mkdir(parents=True)
    (fs / "a:b?c.txt").write_text("x")
    out = adb.pull_remote("/sdcard/Download/a:b?c.txt")
    assert out.name == "a_b_c.txt" and out.read_text() == "x"


def test_is_dir(adb, tmp_path):
    root = tmp_path / "st" / "fs" / "sdcard"
    (root / "Download").mkdir(parents=True)
    (root / "Download" / "f.txt").write_text("x")
    assert adb.is_dir("/sdcard/Download") is True
    assert adb.is_dir("/sdcard/Download/f.txt") is False
    assert adb.is_dir("/sdcard/nao existe") is False


def test_install_test_only_needs_dash_t(adb, tmp_path):
    import json

    from test_adbclient import make_apk

    apk = make_apk(tmp_path, "com.test.only", "1.0", 1)
    (tmp_path / "st").mkdir(exist_ok=True)
    (tmp_path / "st" / "state.json").write_text(json.dumps(
        {"mode": "device", "installed": {}, "running": {}, "logs": [], "test_only": {"com.test.only": True}}))
    r = adb.install(apk)
    assert not r.ok and r.code == "INSTALL_FAILED_TEST_ONLY"
    assert adb.install(apk, test_only=True).ok


def test_recorder_tick_does_not_spawn_while_finish_holds_the_lock(adb):
    import time as _t

    from apkit.adbclient import Recorder

    rec = Recorder(adb, "t", (720, 1612))
    spawned = []

    class P:
        def poll(self):
            return 0

    rec.segments = [{"proc": P(), "out": [], "t0": _t.time() - 1000, "remote": "/sdcard/x.mp4"}]
    rec.attempt = {"size": "", "rate": "1", "dir": "/sdcard"}
    rec._spawn = lambda att, i: spawned.append(i) or {"proc": P(), "out": [], "t0": _t.time(), "remote": "/sdcard/y.mp4"}
    with rec._lock:  # finish() em curso
        rec.tick()
    assert spawned == [] and len(rec.segments) == 1
    rec.tick()  # sem finish(): passa ao segmento seguinte
    assert spawned == [2] and len(rec.segments) == 2
