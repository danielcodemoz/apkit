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
    a.set_serial("a356d0bb")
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
