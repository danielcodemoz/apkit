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
