"""Ecrã inteiro nativo (v0.2.5): máquina de estados com objectos falsos + linha de comandos do scrcpy."""
from __future__ import annotations

from apkit import fullscreen, mirror


class Rig:
    def __init__(self, avail=True, launch_ok=True, gone=True, keys=False):
        self.t = 100.0
        self.avail, self.launch_ok, self.gone, self.keys = avail, launch_ok, gone, keys
        self.events, self.notes = [], []
        self.c = fullscreen.FullscreenController(
            available=lambda: self.avail, stop_session=lambda: self.events.append("stop"), session_gone=lambda: self.gone,
            launch=self._launch, restore=lambda: self.events.append("restore"), monitor_rect=lambda: (1920, 0, 1920, 1080),
            make_pill=lambda r: self.events.append("pill") or object(), destroy_pill=lambda p: self.events.append("unpill"),
            notify=self.notes.append, keys_down=lambda: self.keys, lift_pill=lambda p: self.events.append("lift"),
            clock=lambda: self.t)
        self.c.debounce = 0.0

    def _launch(self, rect):
        self.events.append(("launch", rect))
        return self.launch_ok


def test_enter_opens_native_fullscreen_on_the_monitor_and_exit_restores():
    r = Rig()
    assert r.c.enter() and r.c.state == "active"
    assert r.events[:2] == ["stop", ("launch", (1920, 0, 1920, 1080))] and "pill" in r.events
    assert r.c.toggle() and r.c.state == "idle"
    assert r.events[-3:] == ["unpill", "stop", "restore"]


def test_waits_for_the_old_scrcpy_before_launching():
    r = Rig(gone=False)
    assert r.c.enter() and r.c.state == "entering"
    r.c.poll()
    assert ("launch", (1920, 0, 1920, 1080)) not in r.events
    r.gone = True
    r.c.poll()
    assert r.c.state == "active"


def test_gives_up_waiting_after_timeout():
    r = Rig(gone=False)
    r.c.enter()
    r.t += r.c.WAIT_OLD + 0.1
    r.c.poll()
    assert r.c.state == "active"


def test_unavailable_without_phone():
    r = Rig(avail=False)
    assert not r.c.enter() and r.notes == ["unavailable"] and r.events == []


def test_launch_failure_goes_back_to_normal_screen_with_a_warning():
    r = Rig(launch_ok=False)
    r.c.enter()
    assert r.c.state == "idle" and r.notes == ["failed"] and r.events[-1] == "restore"


def test_esc_or_f11_exits_but_the_opening_key_does_not():
    r = Rig(keys=True)  # a tecla que abriu ainda está carregada
    r.c.enter()
    r.c.poll()
    assert r.c.state == "active"
    r.keys = False
    r.c.poll()
    r.keys = True
    r.c.poll()
    assert r.c.state == "idle" and r.events[-1] == "restore"


def test_pill_is_lifted_periodically():
    r = Rig()
    r.c.enter()
    r.t += 1
    r.c.poll()
    assert "lift" in r.events


def test_window_closed_by_user_restores_without_warning():
    r = Rig()
    r.c.enter()
    r.t += 60
    r.c.session_ended(failed=False)
    assert r.c.state == "idle" and r.events[-1] == "restore" and r.notes == []


def test_early_crash_warns_and_restores():
    r = Rig()
    r.c.enter()
    r.t += 1
    r.c.session_ended(failed=True)
    assert r.c.state == "idle" and r.notes == ["failed"] and r.events[-1] == "restore"


def test_abort_never_restores():
    r = Rig()
    r.c.enter()
    r.c.abort()
    assert r.c.state == "idle" and "restore" not in r.events and r.events[-2:] == ["unpill", "stop"]


def test_debounce_blocks_reentry():
    r = Rig()
    r.c.debounce = 5.0
    r.c.enter()
    r.c.exit()
    assert not r.c.enter()
    r.t += 6
    assert r.c.enter()


def test_scrcpy_fullscreen_command():
    cmd = mirror.build_scrcpy_cmd("scrcpy", "S1", "t", {"mirror_max_size": 1024, "mirror_fps": 60}, version="5.0.1",
                                  pos=(1960, 40), fullscreen=True)
    assert "-f" in cmd and cmd[cmd.index("--window-x") + 1] == "1960" and cmd[cmd.index("--window-y") + 1] == "40"
    assert "--shortcut-mod=lsuper" in cmd and "--window-borderless" not in cmd
    normal = mirror.build_scrcpy_cmd("scrcpy", "S1", "t", {}, version="5.0.1")
    assert "-f" not in normal and "--window-x" not in normal


def test_fluidity_args():
    cmd = mirror.build_scrcpy_cmd("scrcpy", "S1", "t", {"mirror_fps": 60}, version="5.0.1")
    assert cmd[cmd.index("--max-fps") + 1] == "60" and "--video-codec=h264" in cmd and "--video-buffer=0" in cmd
    assert "--no-mouse-hover" in cmd
    old = mirror.build_scrcpy_cmd("scrcpy", "S1", "t", {"mirror_fps": 60}, version="1.25")
    assert "--max-fps" not in old and "--video-codec=h264" not in old and "--no-mouse-hover" not in old
    assert "--max-fps" not in mirror.build_scrcpy_cmd("scrcpy", "S1", "t", {"mirror_fps": 0}, version="5.0.1")


def test_profiles_roundtrip():
    from apkit import config, profiles

    c = config.Config()
    assert c.mirror_profile == "equilibrado" and profiles.detect_profile(c) == "equilibrado"
    profiles.apply_profile(c, "rapido")
    assert (c.mirror_max_size, c.mirror_bitrate, c.mirror_fps) == (720, "4M", 60) and profiles.detect_profile(c) == "rapido"
    c.mirror_fps = 30
    assert profiles.detect_profile(c) == "personalizado"
    profiles.apply_profile(c, "personalizado")
    assert c.mirror_fps == 30 and c.mirror_profile == "personalizado"
    old = config.Config.from_json({"schema": 4, "mirror_max_size": 1920, "mirror_bitrate": "16M"})
    assert old.mirror_profile == "equilibrado" and old.mirror_max_size == 1024


def test_lag_meter():
    from apkit.lagmeter import LagMeter

    t = [0.0]
    m = LagMeter(clock=lambda: t[0])
    for step in (0.1, 0.1, 0.5, 0.1):
        t[0] += step
        m.sample(True, "device")
    assert m.count == 1 and 0.39 < m.worst < 0.41 and "device" in m.summary()
    m2 = LagMeter(clock=lambda: t[0])
    t[0] += 1
    m2.sample(False)
    t[0] += 1
    m2.sample(False)
    assert m2.samples == 0
