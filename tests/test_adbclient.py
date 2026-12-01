"""Integração com um adb falso (script Python): só em Linux/macOS."""
import os
import shutil
import sys
from pathlib import Path

import pytest

from apkit import tools
from apkit.adbclient import Adb

pytestmark = pytest.mark.skipif(os.name == "nt", reason="adb falso é um script com shebang")
FAKE = Path(__file__).parent / "fake"
APK = Path(__file__).parent / "data"


@pytest.fixture()
def adb(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_ADB", str(FAKE / "adb"))
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "appdata"))
    tools._cache.clear()
    a = Adb()
    devs, err = a.devices()
    assert not err and devs[0].ready
    a.serial = devs[0].serial
    return a


def make_apk(tmp_path, package="com.example.demo", vname="1.0", vcode=1):
    import zipfile

    from test_axml import build_manifest

    p = tmp_path / ("%s_%s.apk" % (package, vcode))
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("AndroidManifest.xml", build_manifest(True, package, vname, vcode))
    return str(p)


def test_device_info_and_missing_adb(adb, monkeypatch):
    info = adb.device_info("CPH2669")
    assert info["name"] == "OPPO A40" and info["android"] == "14"
    monkeypatch.setenv("APKIT_ADB", "/does/not/exist")
    monkeypatch.setenv("PATH", "")
    tools._cache.clear()
    assert Adb().devices() == ([], "missing")


def test_install_launch_clear_uninstall(adb, tmp_path):
    apk = make_apk(tmp_path, vname="1.0", vcode=1)
    assert adb.package_info("com.example.demo") is None
    assert adb.install(apk).ok
    inst = adb.package_info("com.example.demo")
    assert inst.version_name == "1.0" and inst.version_code == 1
    old = make_apk(tmp_path, vname="0.9", vcode=0)
    r = adb.install(old)
    assert not r.ok and r.code == "INSTALL_FAILED_VERSION_DOWNGRADE"
    assert adb.install(old, downgrade=True).ok
    assert adb.launch("com.example.demo")[0]
    assert adb.pids("com.example.demo")
    assert adb.force_stop("com.example.demo")
    assert not adb.pids("com.example.demo")
    assert adb.clear_data("com.example.demo")[0]
    assert adb.uninstall("com.example.demo")[0]
    assert adb.package_info("com.example.demo") is None
    assert not adb.launch("com.example.demo")[0]


def test_screenshot_and_record(adb, tmp_path):
    shot = adb.screenshot("Meu Prédio")
    assert shot.exists() and shot.suffix == ".png" and shot.parent.name == "capturas"
    from apkit.adbclient import Recorder
    import time

    rec = Recorder(adb, "Demo")
    rec.start()
    time.sleep(0.6)
    assert rec.running
    mp4 = rec.finish()
    assert mp4.exists() and mp4.suffix == ".mp4" and mp4.parent.name == "videos"
    assert not rec.running
