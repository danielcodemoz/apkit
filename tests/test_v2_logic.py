import os
import threading
import zipfile
from pathlib import Path

import pytest

from apkit import exports, macros, parsers, paths
from apkit.adbclient import Adb, AdbError

FAKE = str(Path(__file__).parent / "fake" / "adb")


@pytest.fixture()
def adb(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("adb falso é um script com shebang")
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


LS = """total 16
drwxrwx--x  4 u0_a123 media_rw 3452 2026-12-01 10:00 .
drwxrwx--x  4 u0_a123 media_rw 3452 2026-12-01 10:00 ..
-rw-rw----  1 u0_a123 media_rw 12345 2026-12-01 09:12 zeta.txt
drwxrwx--x  2 u0_a123 media_rw 3452 2026-11-30 18:03 Alpha dir
lrwxrwxrwx  1 root    root       21 2026-01-01 00:00 sdcard -> /storage/self/primary
"""


def test_parse_ls_sorted_dirs_first():
    items = parsers.parse_ls(LS)
    assert [i.name for i in items] == ["Alpha dir", "sdcard", "zeta.txt"] or items[0].is_dir
    names = {i.name: i for i in items}
    assert names["Alpha dir"].is_dir and names["zeta.txt"].size == 12345
    assert names["sdcard"].link == "/storage/self/primary"
    assert parsers.ls_error("ls: /x: Permission denied") == "permission"
    assert parsers.ls_error("ls: /x: No such file or directory") == "missing"


def test_remote_paths():
    assert parsers.join_remote("/sdcard", "a") == "/sdcard/a"
    assert parsers.join_remote("/", "sdcard") == "/sdcard"
    assert parsers.parent_remote("/sdcard/Download") == "/sdcard"
    assert parsers.parent_remote("/sdcard") == "/"
    assert parsers.parent_remote("/") == "/"


def test_misc_parsers():
    assert parsers.parse_meminfo("MemTotal: 1000 kB\nMemAvailable: 400 kB")["used"] == 600 * 1024
    assert parsers.parse_pss("TOTAL PSS:   145,300  TOTAL RSS: 1") == 145300 * 1024
    assert parsers.parse_pss("   TOTAL    1234   x") == 1234 * 1024
    assert parsers.parse_orientation("  SurfaceOrientation: 1") == 1
    assert parsers.parse_orientation("mCurrentRotation=ROTATION_270") == 3
    assert parsers.parse_screen_state("mWakefulness=Asleep") is False
    assert parsers.parse_screen_state("Display Power: state=ON") is True
    assert parsers.parse_density_override("Physical density: 320\nOverride density: 420") == 420
    a, b = (100, 50), (200, 100)
    assert parsers.cpu_percent((1000, 800), (2000, 1300)) == pytest.approx(50.0)
    assert parsers.cpu_percent(None, a) is None
    assert parsers.parse_cpu_stat("cpu  10 0 10 80 0 0 0 0 0 0\ncpu0 1") == (100, 80)


def test_geometry_helpers():
    assert parsers.fit_aspect(400, 400, 720, 1600) == (180, 400)
    assert parsers.fit_aspect(200, 1000, 720, 1600) == (200, 444)
    assert parsers.device_point(0, 0, 180, 400, 720, 1600) == (0, 0)
    assert parsers.device_point(90, 200, 180, 400, 720, 1600) == (359, 799)
    assert parsers.device_point(999, -5, 180, 400, 720, 1600) == (719, 0)


def test_ui_dump_and_node_at(adb):
    nodes = adb.ui_dump()
    n = parsers.node_at(nodes, 300, 750)
    assert n.rid.endswith("btn_login") and n.short_class == "Button" and n.clickable
    assert parsers.node_at(nodes, 300, 350).text == "Bem-vindo"
    assert parsers.node_at(nodes, 5, 5).cls.endswith("FrameLayout")
    assert parsers.parse_ui_dump("garbage") == []


def test_list_dir_and_errors(adb):
    items = adb.list_dir("/sdcard")
    assert {i.name for i in items} >= {"Download", "DCIM"}
    assert all(i.is_dir for i in items if i.name in ("Download", "DCIM"))
    files = adb.list_dir("/sdcard/Download")
    assert {f.name for f in files} == {"notas.txt", "StatusGo.apk"}
    with pytest.raises(AdbError) as e:
        adb.list_dir("/sdcard/nope")
    assert e.value.code == "ls_missing"
    with pytest.raises(AdbError) as e:
        adb.list_dir("/sdcard/Android/data")
    assert e.value.code == "ls_permission"


def test_file_ops(adb, tmp_path):
    ok, _ = adb.mkdir("/sdcard/Download/novo")
    assert ok
    f = tmp_path / "x.txt"
    f.write_text("hi")
    ok, _ = adb.push_to(str(f), "/sdcard/Download/novo")
    assert ok
    assert "x.txt" in {i.name for i in adb.list_dir("/sdcard/Download/novo")}
    out = adb.pull_remote("/sdcard/Download/novo/x.txt")
    assert out.read_text() == "hi" and out.parent.name == "Ficheiros"
    ok, _ = adb.remove("/sdcard/Download/novo", recursive=True)
    assert ok
    with pytest.raises(AdbError):
        adb.list_dir("/sdcard/Download/novo")
    assert not (tmp_path / "dl" / "APKit" / "Ficheiros" / "nada").exists()


def test_keys_and_density_and_diag(adb, tmp_path):
    assert adb.key("back") and adb.key("home") and adb.key("recents")
    assert adb.text("ola mundo") and adb.tap(10, 20) and adb.swipe(1, 2, 3, 4, 100)
    assert adb.set_density(420)
    assert adb.density_state() == (320, 420)
    assert adb.set_density(None)
    assert adb.density_state() == (320, None)
    assert adb.screen_on() is True and adb.orientation() == 0
    assert adb.meminfo()["total"] > 0 and adb.app_memory("com.x") == 145300 * 1024
    assert "Tasks" in adb.cpu_snapshot()
    assert adb.statusbar("expand-notifications")
    cmds = (tmp_path / "st" / "cmd.txt").read_text()
    assert "input keyevent 4" in cmds and "input text ola%smundo" in cmds and "wm density 420" in cmds
    assert "cmd statusbar expand-notifications" in cmds
    rc, text = adb.run_command("echo hello")
    assert rc == 0 and "shell-ok" in text


def test_screencap_bytes_and_backup(adb, tmp_path):
    data = adb.screencap_bytes()
    assert data.startswith(b"\x89PNG")
    p = adb.backup_data("com.statusgo.app.debug", "StatusGo")
    assert p.suffix == ".tar" and p.parent.name == "StatusGo" and p.stat().st_size > 10
    ok, _ = adb.restore_data("com.statusgo.app.debug", str(p))
    assert ok


def test_macro_parse_and_run(adb, tmp_path):
    steps, errs = macros.parse_macro("# c\ntap 10 20\nswipe 1 2 3 4\nkey back\ntext oi\nwait 0.1\nlaunch com.a.b\nboom\ntap x y")
    assert len(steps) == 6 and len(errs) == 2
    assert steps[1].args == (1, 2, 3, 4, 300)
    assert macros.parse_macro(macros.format_macro(steps))[0] == steps
    ok, msg = macros.run_macro(adb, steps[:5], threading.Event())
    assert ok, msg
    cmds = (tmp_path / "st" / "cmd.txt").read_text()
    assert "input tap 10 20" in cmds and "input swipe 1 2 3 4 300" in cmds
    stop = threading.Event()
    stop.set()
    assert macros.run_macro(adb, steps, stop) == (False, "stopped")


GETEVENT = """[ 100.000000] /dev/input/event3: EV_KEY       BTN_TOUCH            DOWN
[ 100.000010] /dev/input/event3: EV_ABS       ABS_MT_POSITION_X    00000168
[ 100.000020] /dev/input/event3: EV_ABS       ABS_MT_POSITION_Y    00000320
[ 100.080000] /dev/input/event3: EV_KEY       BTN_TOUCH            UP
[ 102.000000] /dev/input/event3: EV_KEY       BTN_TOUCH            DOWN
[ 102.000010] /dev/input/event3: EV_ABS       ABS_MT_POSITION_X    0000010e
[ 102.000020] /dev/input/event3: EV_ABS       ABS_MT_POSITION_Y    00000500
[ 102.100000] /dev/input/event3: EV_ABS       ABS_MT_POSITION_Y    00000100
[ 102.300000] /dev/input/event3: EV_KEY       BTN_TOUCH            UP
"""


def test_getevent_to_steps():
    assert macros.parse_getevent_max("ABS_MT_POSITION_X  : value 0, min 0, max 719, fuzz 0\n"
                                     "ABS_MT_POSITION_Y  : value 0, min 0, max 1611, fuzz 0") == (719, 1611)
    steps = macros.steps_from_getevent(GETEVENT, (719, 1611), (719, 1611))
    ops = [s.op for s in steps]
    assert ops == ["tap", "wait", "swipe"]
    assert steps[0].args == (360, 800)
    assert steps[2].args[:4] == (270, 1280, 270, 256) and 250 <= steps[2].args[4] <= 350


def test_exports(adb, tmp_path):
    rows = [("crash", "FATAL EXCEPTION: main"), ("error", "E Flutter: x" * 30), ("warn", "slow")]
    im = exports.render_log_png(rows, "Titulo", "sub")
    assert im.width == 1400 and im.height > 150
    p = exports.save_log_png(rows, "T", "s", "StatusGo")
    assert p.parent == tmp_path / "dl" / "APKit" / "StatusGo" and p.read_bytes().startswith(b"\x89PNG")
    txt = exports.app_status_text(app_name="StatusGo", package="p", device="OPPO", android="16", serial="s",
                                  installed="1.0", apk_version="1.1", running=True, counts={"crash": 1})
    assert "Falhas         : 1" in txt
    r = exports.write_report(txt, "StatusGo")
    assert r.suffix == ".txt" and r.exists()
    z, warns = exports.bug_bundle(adb, app_name="StatusGo", package="com.statusgo.app.debug", report_text=txt,
                                  rows=rows, device_text="d")
    names = zipfile.ZipFile(z).namelist()
    assert {"LEIA-ME.txt", "dispositivo.txt", "relatorio.txt", "captura.png"} <= set(names)
    assert z.suffix == ".zip" and z.parent.name == "StatusGo"


def test_quick_state(adb):
    q = adb.quick_state()
    assert q["airplane"] is False and q["wifi"] is True and q["dark"] is False and q["font_scale"] == 1.0
    assert parsers.parse_quick_state("1\n1\n0\n0\nnull\n3\nNight mode: yes\n1.3")["dark"] is True
    assert parsers.parse_quick_state("1\n1\n0\n0\nnull\n3\nNight mode: yes\n1.3")["data"] is None
    assert adb.cpu_stat()[0] > 0
