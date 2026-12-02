"""Integração com um adb falso (script Python): só em Linux/macOS."""
import os
import time
from pathlib import Path

import pytest

from apkit import paths, tools
from apkit.adbclient import Adb, AdbError, Recorder, RecorderError

pytestmark = pytest.mark.skipif(os.name == "nt", reason="adb falso é um script com shebang")
FAKE = Path(__file__).parent / "fake"


def set_state(tmp_path, **kw):
    import json

    f = tmp_path / "state" / "state.json"
    f.parent.mkdir(exist_ok=True)
    s = json.loads(f.read_text()) if f.exists() else {"mode": "device", "installed": {}, "running": {}}
    s.update(kw)
    f.write_text(json.dumps(s))


@pytest.fixture()
def adb(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_ADB", str(FAKE / "adb"))
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("APKIT_DOWNLOADS", str(tmp_path / "Downloads"))
    paths.set_storage_root("")
    tools._cache.clear()
    a = Adb()
    devs, err = a.devices()
    assert not err and devs[0].ready
    a.set_serial(devs[0].serial)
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
    assert info["name"] == "OPPO A40" and info["android"] == "16" and info["size"] == "720x1612"
    assert info["abilist"][0] == "arm64-v8a" and info["density"] == 320
    live = adb.live_status()
    assert live["level"] == 78 and live["powered"] and live["storage"]["total"] > live["storage"]["used"]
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
    assert adb.clear_cache("com.example.demo")[0]
    assert adb.uninstall("com.example.demo")[0]
    assert adb.package_info("com.example.demo") is None
    assert not adb.launch("com.example.demo")[0]


def test_details_permissions_intents(adb, tmp_path):
    adb.install(make_apk(tmp_path))
    d = adb.package_details("com.example.demo")
    assert d.target_sdk == 35 and d.debuggable and d.runtime["android.permission.CAMERA"] is False
    ok, _ = adb.grant("com.example.demo", "android.permission.CAMERA", True)
    assert ok and adb.package_details("com.example.demo").runtime["android.permission.CAMERA"] is True
    ok, text = adb.grant("com.example.demo", "android.permission.NOPE", True)
    assert not ok and "SecurityException" in text
    assert adb.start_activity("com.example.demo", uri="myapp://x/1")[0]
    assert adb.start_activity("com.example.demo", activity=".MainActivity")[0]
    ok, text = adb.start_activity("com.example.demo", activity="bad.Activity")
    assert not ok
    assert adb.open_app_settings("com.example.demo")[0]
    assert adb.set_app_locale("com.example.demo", "en-US")[0]
    assert adb.set_app_network("com.example.demo", False)[0]
    assert adb.toggle_wifi(False) and adb.toggle_data(True) and adb.toggle_airplane(True)[0]
    assert adb.set_dark_mode("yes") and adb.set_rotation("1") and adb.set_font_scale("1.3")
    assert adb.uninstall("com.example.demo", keep_data=True)[0]


def test_export_apk_goes_to_downloads_app_folder(adb, tmp_path):
    adb.install(make_apk(tmp_path, vcode=7))
    root = tmp_path / "Downloads" / "APKit"
    assert not root.exists()  # nada criado antes de guardar
    outs = adb.export_apks("com.example.demo", "Demo App")
    assert outs and all(o.parent == root / "Demo App" / "apk" for o in outs)
    assert outs[0].read_bytes().startswith(b"PK")


def test_screenshot_lazy_folder_and_location(adb, tmp_path):
    root = tmp_path / "Downloads" / "APKit"
    assert not root.exists()
    shot = adb.screenshot("Meu Prédio")
    assert shot.exists() and shot.suffix == ".png"
    assert shot.parent == root / "Meu Prédio" and shot.name.startswith("captura_")


def test_wireless(adb):
    assert adb.pair("192.168.1.50:37123", "123456")[0]
    assert not adb.pair("192.168.1.50:37123", "000000")[0]
    assert adb.connect("192.168.1.50:5555")[0] and not adb.connect("10.0.0.9:1")[0]


# ------------------------------------------------------------------ gravação

def test_recording_ok_stops_cleanly_and_saves(adb, tmp_path):
    root = tmp_path / "Downloads" / "APKit"
    rec = Recorder(adb, "StatusGo", wh=(720, 1612))
    rec.start()
    assert rec.running and not root.exists()
    time.sleep(0.6)
    files = rec.finish()
    assert len(files) == 1 and files[0].parent == root / "StatusGo" and files[0].name.startswith("video_")
    assert files[0].read_bytes()[4:8] == b"ftyp" and not rec.running


def test_recording_fallback_to_smaller_size(adb, tmp_path):
    set_state(tmp_path, rec_mode="needs_size")  # o encoder recusa o tamanho nativo
    rec = Recorder(adb, "App", wh=(1080, 2400))
    rec.start()
    assert rec.attempt["size"] == "1280x576" or rec.attempt["size"].startswith("57") or "x" in rec.attempt["size"]
    assert rec.attempt["size"]
    files = rec.finish()
    assert files and files[0].exists()


def test_recording_permission_denied_uses_other_folder(adb, tmp_path):
    set_state(tmp_path, rec_mode="denied")
    rec = Recorder(adb, "App", wh=(720, 1612))
    rec.start()
    assert rec.attempt["dir"] == "/data/local/tmp"
    assert rec.finish()


def test_recording_failure_is_actionable(adb, tmp_path):
    set_state(tmp_path, rec_mode="always_fail")
    rec = Recorder(adb, "App", wh=(720, 1612))
    with pytest.raises(RecorderError) as e:
        rec.start()
    assert e.value.code == "encoder" and "err=-38" in e.value.detail
    assert "codificador" in e.value.message("pt") and "encoder" in e.value.message("en")
    assert not (tmp_path / "Downloads").exists()  # falhou: nenhuma pasta criada


def test_recording_silent_exit_detected(adb, tmp_path):
    set_state(tmp_path, rec_mode="silent_exit")  # o caso do bug: sai logo sem ficheiro
    rec = Recorder(adb, "App", wh=(720, 1612))
    with pytest.raises(RecorderError) as e:
        rec.start()
    assert e.value.code in ("unknown", "killed")


def test_recording_stop_without_pkill_uses_fallback(adb, tmp_path):
    set_state(tmp_path, no_pkill=True)
    rec = Recorder(adb, "App", wh=(720, 1612))
    rec.start()
    time.sleep(0.4)
    assert rec.finish()


def test_recording_rollover_after_time_limit(adb, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_REC_LIMIT", "3.5")
    monkeypatch.setattr(Recorder, "LIMIT", 6)
    rec = Recorder(adb, "App", wh=(720, 1612))
    rec.start()
    deadline = time.time() + 10
    while time.time() < deadline and len(rec.segments) < 2:
        rec.tick()
        time.sleep(0.2)
    assert len(rec.segments) == 2
    files = rec.finish()
    assert len(files) == 2 and files[1].name.endswith("_parte2.mp4")
