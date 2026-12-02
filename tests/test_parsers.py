from pathlib import Path

from apkit import parsers as P

S = Path(__file__).parent / "samples"


def sample(name):
    return (S / name).read_text(encoding="utf-8")


def test_devices_ok():
    d = P.parse_devices(sample("devices_ok.txt"))
    assert len(d) == 1
    assert d[0].serial == "R5CT1234ABC" and d[0].state == "device" and d[0].ready
    assert d[0].model == "CPH2669"
    assert P.friendly_model("", d[0].model) == "OPPO A40"
    assert P.friendly_model("OPPO A40", "CPH2669") == "OPPO A40"


def test_devices_unauthorized_and_empty():
    d = P.parse_devices(sample("devices_unauthorized.txt"))
    assert d[0].state == "unauthorized" and not d[0].ready
    assert P.parse_devices(sample("devices_empty.txt")) == []
    assert P.pick_device([]) is None


def test_devices_mixed_with_daemon_noise():
    d = P.parse_devices(sample("devices_mixed.txt"))
    assert [x.state for x in d] == ["offline", "device"]
    assert d[1].model == "Pixel 7"
    assert P.pick_device(d).serial == "192.168.1.20:5555"  # prefere o que está pronto


def test_devices_no_permissions():
    d = P.parse_devices(sample("devices_noperm.txt"))
    assert d[0].state == "no permissions"


def test_dumpsys_version():
    info = P.parse_dumpsys_version(sample("dumpsys_installed.txt"), "com.cleandays.cleandays")
    assert info and info.version_name == "1.1.0" and info.version_code == 2001


def test_dumpsys_missing_and_uninstalled():
    assert P.parse_dumpsys_version(sample("dumpsys_missing.txt"), "com.nope.app") is None
    assert P.parse_dumpsys_version("", "x.y") is None
    assert P.parse_dumpsys_version(sample("dumpsys_uninstalled_keepdata.txt"), "com.kept.app") is None


def test_install_results():
    assert P.parse_install_result("Performing Streamed Install\nSuccess\n").ok
    r = P.parse_install_result("adb: failed to install a.apk: Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package]")
    assert not r.ok and r.code == "INSTALL_FAILED_UPDATE_INCOMPATIBLE"
    r = P.parse_install_result("Failure [INSTALL_FAILED_USER_RESTRICTED: Install canceled by user]")
    assert r.code == "INSTALL_FAILED_USER_RESTRICTED"
    assert P.parse_install_result("adb.exe: device unauthorized.").code == "UNAUTHORIZED"
    assert P.parse_install_result("adb: no devices/emulators found").code == "NO_DEVICE"
    assert P.parse_install_result("???").code == "UNKNOWN"


def test_ps_pids():
    out = sample("ps_a.txt")
    assert P.parse_ps_pids(out, "com.cleandays.cleandays") == {9876, 9911}
    assert P.parse_ps_pids(out, "com.nothing") == set()
    assert P.parse_pidof("123 456\n") == {123, 456}


def test_monkey_and_success():
    assert P.parse_monkey_ok("Events injected: 1\n## Network stats")
    assert not P.parse_monkey_ok("** No activities found to run, monkey aborted.")
    assert P.parse_success("Success\n") and not P.parse_success("Failed")


def _lines():
    return [P.parse_logcat_line(x) for x in sample("logcat_sample.txt").splitlines()]


def test_logcat_line_parse():
    ls = _lines()
    assert ls[-1] is None  # separador "--------- beginning of crash"
    assert ls[1].pid == 9876 and ls[1].level == "E" and ls[1].tag == "AndroidRuntime"
    assert ls[2].msg.startswith("Process:")
    assert ls[0].level == "I"


def test_logcat_filter_by_pid_and_package():
    pkg, pids = "com.cleandays.cleandays", {9876}
    kinds = [P.classify_log_line(l, pids, pkg) for l in _lines() if l]
    # I ignorada, 4 linhas do crash, OtherApp ignorada, W ignorada, Flutter erro, ANR (menciona o pacote), F nativo
    assert kinds == [None, "crash", "crash", "crash", "crash", None, None, "error", "crash", "crash"]


def test_logcat_filter_warnings_and_no_package():
    ls = [l for l in _lines() if l]
    warn = ls[6]
    assert P.classify_log_line(warn, {9876}, "com.cleandays.cleandays", include_warnings=True) == "warn"
    # sem app seleccionado entram erros de qualquer processo
    assert P.classify_log_line(ls[5], set(), "") == "error"


def test_report_text():
    t = P.build_report(version="0.1.0", device="OPPO A40", android="14", serial="S", app_name="CleanDays",
                       package="com.cleandays.cleandays", installed_version="1.1.0 (2001)", apk_version="1.1.0 (2001)",
                       lines=["a", "b"])
    assert "OPPO A40 (Android 14)" in t and "com.cleandays.cleandays" in t and t.endswith("a\nb\n")
    assert P.safe_filename("com.x/y z") == "com.x_y_z"


# ---------------------------------------------------------------- v0.2: novos parsers

def test_battery_df_wm():
    b = P.parse_battery(sample("battery.txt"))
    assert b["level"] == 78 and b["temp_c"] == 30.1 and b["status"] == "charging" and b["powered"]
    df = P.parse_df(sample("df.txt"))
    assert df["total"] == 112000000 * 1024 and df["avail"] == 70000000 * 1024
    assert P.parse_wm_size("Physical size: 720x1612\nOverride size: 1080x2400\n") == (1080, 2400)
    assert P.parse_wm_size("Physical size: 720x1612") == (720, 1612)
    assert P.parse_wm_density("Physical density: 320") == 320
    assert P.parse_abilist("arm64-v8a,armeabi-v7a") == ["arm64-v8a", "armeabi-v7a"]
    assert P.human_bytes(1536) == "1.5 KB" and P.human_bytes(10) == "10 B"


def test_pm_path_and_file_size():
    out = "package:/data/app/x/base.apk\npackage:/data/app/x/split_config.arm64_v8a.apk\n"
    assert P.parse_pm_path(out) == ["/data/app/x/base.apk", "/data/app/x/split_config.arm64_v8a.apk"]
    assert P.parse_file_size("12345\n") == 12345
    assert P.parse_file_size("-rw-rw---- 1 shell sdcard_rw 98765 2026-12-02 11:13 /sdcard/a.mp4") == 98765
    assert P.parse_file_size("stat: '/sdcard/x': No such file or directory") is None
    assert P.parse_file_size("") is None


def test_package_details():
    d = P.parse_package_details(sample("dumpsys_a16.txt"), "com.statusgo.app.debug")
    assert d.version_name == "1.1.0-debug" and d.version_code == 3 and d.target_sdk == 36 and d.min_sdk == 26
    assert d.debuggable and d.uid == "10234" and d.installer == ""
    assert d.first_install.startswith("2026-12-02") and d.abi == "arm64-v8a"
    assert d.runtime == {"android.permission.CAMERA": False, "android.permission.POST_NOTIFICATIONS": True}
    assert d.install_perms == {"android.permission.INTERNET": True}
    assert "android.permission.CAMERA" in d.requested
    assert d.activities == ["com.statusgo.app.debug.MainActivity"] or d.activities == ["com.statusgo.app.MainActivity"]
    assert P.parse_package_details("Unable to find package: x", "x") is None


def test_adb_errors_and_wireless():
    assert P.classify_adb_error("adb: device unauthorized.") == "unauthorized"
    assert P.classify_adb_error("adb: no devices/emulators found") == "no_device"
    assert P.classify_adb_error("error: device 'abc' not found") == "no_device"
    assert P.classify_adb_error("error: device offline") == "offline"
    assert P.classify_adb_error("error: more than one device/emulator") == "more_than_one"
    assert P.classify_adb_error("Success") == ""
    assert P.parse_pair_result("Successfully paired to 192.168.1.5:37123 [guid=x]")[0]
    assert not P.parse_pair_result("Failed: Wrong password")[0]
    assert P.parse_connect_result("connected to 192.168.1.5:5555")[0]
    assert P.parse_connect_result("already connected to 192.168.1.5:5555")[0]
    assert not P.parse_connect_result("failed to connect to '10.0.0.1:5555': Connection refused")[0]
    assert P.valid_hostport("192.168.1.5:5555") and not P.valid_hostport("192.168.1.5") and not P.valid_hostport("a:99999")


def test_screenrecord_diagnosis_simulated_outputs():
    assert P.diagnose_screenrecord("ERROR: could not open '/sdcard/x.mp4' for write, Permission denied") == "permission"
    assert P.diagnose_screenrecord("Configuring recorder for 1080x2400 video/avc\nEncoder failed (err=-38)") == "encoder"
    assert P.diagnose_screenrecord("ERROR: unable to configure codec") == "encoder"
    assert P.diagnose_screenrecord("write failed: No space left on device") == "storage"
    assert P.diagnose_screenrecord("Usage: screenrecord [options] <filename>") == "usage"
    assert P.diagnose_screenrecord("", 137) == "killed"
    assert P.diagnose_screenrecord("") == "unknown"
    assert P.scaled_size(1080, 2400, 1280) == "576x1280" and P.scaled_size(720, 1612, 1280) == "570x1280"
    assert P.scaled_size(600, 800, 1280) == "600x800"
    assert P.is_mp4(b"\x00\x00\x00\x18ftypmp42") and not P.is_mp4(b"")


def test_log_levels():
    ls = [l for l in _lines() if l]
    pkg, pids = "com.cleandays.cleandays", {9876}
    assert P.classify_log_line(ls[0], pids, pkg, min_level="info") == "info"
    assert P.classify_log_line(ls[0], pids, pkg) is None
    assert P.classify_log_line(ls[6], pids, pkg, min_level="warn") == "warn"
    assert P.classify_log_line(ls[7], pids, pkg, min_level="crash") is None  # erro simples fica fora
    assert P.classify_log_line(ls[1], pids, pkg, min_level="crash") == "crash"
