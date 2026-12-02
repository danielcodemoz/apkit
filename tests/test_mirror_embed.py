from apkit import embed, mirror, tools


def test_child_style_removes_frame_and_adds_child():
    top = embed.WS_POPUP | embed.WS_CAPTION | embed.WS_THICKFRAME | embed.WS_SYSMENU | embed.WS_MINIMIZEBOX | embed.WS_VISIBLE
    s = embed.child_style(top)
    assert s & embed.WS_CHILD and s & embed.WS_VISIBLE
    for bad in (embed.WS_POPUP, embed.WS_CAPTION, embed.WS_THICKFRAME, embed.WS_SYSMENU, embed.WS_MINIMIZEBOX):
        assert not s & bad
    ex = embed.child_exstyle(embed.WS_EX_APPWINDOW | embed.WS_EX_WINDOWEDGE | 0x8)
    assert not ex & embed.WS_EX_APPWINDOW and not ex & embed.WS_EX_WINDOWEDGE and ex & 0x8


def test_win32_wrapper_is_noop_off_windows():
    w = embed.Win32()
    if not embed.IS_WIN:
        assert not w.ok and w.find_window("x") == 0 and not w.embed(1, 2, 3, 4) and not w.is_window(5)
        assert embed.kill_on_exit(None) is False  # type: ignore[arg-type]


def test_build_cmd_embedded_defaults():
    opts = {"mirror_max_size": 1024, "mirror_bitrate": "8M", "mirror_awake": True, "mirror_screen_off": False,
            "mirror_show_touches": True, "mirror_audio": False}
    cmd = mirror.build_scrcpy_cmd("scrcpy.exe", "a356d0bb", "APKit-mirror-1", opts, 600, 900)
    assert cmd[:3] == ["scrcpy.exe", "-s", "a356d0bb"]
    for flag in ("--window-borderless", "--stay-awake", "--show-touches", "--no-audio"):
        assert flag in cmd
    assert "--turn-screen-off" not in cmd
    assert "--mouse-bind=-hsn" in cmd  # botão direito livre para o menu do APKit
    assert cmd[cmd.index("--max-size") + 1] == "1024" and cmd[cmd.index("--video-bit-rate") + 1] == "8M"
    assert cmd[cmd.index("--window-title") + 1] == "APKit-mirror-1"
    assert cmd[cmd.index("--window-width") + 1] == "600"


def test_build_cmd_floating_and_original_size():
    cmd = mirror.build_scrcpy_cmd("scrcpy", "", "t", {"mirror_max_size": 0, "mirror_screen_off": True, "mirror_audio": True},
                                  embedded=False)
    assert "--mouse-bind=-hsn" not in mirror.build_scrcpy_cmd("s", "", "t", {"right_click": "back"})
    assert "--window-borderless" not in cmd and "-s" not in cmd and "--max-size" not in cmd
    assert "--turn-screen-off" in cmd and "--no-audio" not in cmd


def test_bundle_lookup_prefers_bundle_dir(tmp_path, monkeypatch):
    import os

    b = tmp_path / "bundle"
    b.mkdir()
    exe = "scrcpy.exe" if os.name == "nt" else "scrcpy"
    (b / exe).write_text("x")
    (b / ("adb.exe" if os.name == "nt" else "adb")).write_text("x")
    monkeypatch.setenv("APKIT_BUNDLE", str(b))
    monkeypatch.delenv("APKIT_SCRCPY", raising=False)
    monkeypatch.delenv("APKIT_ADB", raising=False)
    tools._cache.clear()
    assert tools.find_tool("scrcpy", refresh=True) == str(b / exe)
    assert tools.bundle_dir() == b
    monkeypatch.setenv("APKIT_SCRCPY", "/tmp/override")
    tools._cache.clear()
    assert tools.find_tool("scrcpy", refresh=True) != str(b / exe) or not os.path.isfile("/tmp/override")
    assert tools.scrcpy_meta()["version"] == "5.0.1"
