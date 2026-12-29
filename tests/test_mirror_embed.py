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


def test_build_cmd_window_mode_is_the_v01_path():
    """Modo por omissão: só opções curtas e simples, sem nada de incorporação."""
    opts = {"mirror_max_size": 1024, "mirror_bitrate": "4M", "mirror_awake": True, "mirror_screen_off": False,
            "mirror_show_touches": True, "mirror_audio": False}
    cmd = mirror.build_scrcpy_cmd("scrcpy.exe", "0a1b2c3d", "APKit-mirror-1", opts, version="5.0.1")
    assert cmd[:3] == ["scrcpy.exe", "-s", "0a1b2c3d"]
    assert cmd[cmd.index("-m") + 1] == "1024" and cmd[cmd.index("-b") + 1] == "4M"
    for flag in ("-w", "-t", "--no-audio"):
        assert flag in cmd
    for bad in ("--window-borderless", "--window-x", "--window-width", "--mouse-bind=-hsn", "--shortcut-mod=lsuper", "-S"):
        assert bad not in cmd
    assert cmd[cmd.index("--window-title") + 1] == "APKit-mirror-1"


def test_build_cmd_embedded_is_borderless_with_safe_shortcuts():
    cmd = mirror.build_scrcpy_cmd("scrcpy", "x", "t", {"right_click": "menu"}, 600, 900, embedded=True, version="5.0.1")
    for flag in ("--window-borderless", "--mouse-bind=-hsn", "--shortcut-mod=lsuper"):
        assert flag in cmd
    assert "--window-width" not in cmd  # o tamanho é imposto pelo APKit depois de incorporar
    assert "--mouse-bind=-hsn" not in mirror.build_scrcpy_cmd("s", "", "t", {"right_click": "back"}, embedded=True, version="5.0.1")


def test_build_cmd_respects_old_scrcpy_versions():
    old = mirror.build_scrcpy_cmd("scrcpy", "", "t", {"mirror_audio": False}, version="1.25")
    assert "--no-audio" not in old and "-s" not in old
    assert "--no-audio" in mirror.build_scrcpy_cmd("scrcpy", "", "t", {"mirror_audio": False}, version="2.4")
    assert "-S" in mirror.build_scrcpy_cmd("scrcpy", "", "t", {"mirror_screen_off": True})
    assert "-b" not in mirror.build_scrcpy_cmd("scrcpy", "", "t", {"mirror_bitrate": "8M"})


def test_bundle_lookup_prefers_bundle_dir(tmp_path, monkeypatch):
    import os

    b = tmp_path / "bundle"
    b.mkdir()
    exe = "scrcpy.exe" if os.name == "nt" else "scrcpy"
    (b / exe).write_text("x")
    (b / ("adb.exe" if os.name == "nt" else "adb")).write_text("x")
    monkeypatch.setattr(tools, "PREFER", "bundled")  # independente do scrcpy presente no PATH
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
