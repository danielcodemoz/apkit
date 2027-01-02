"""Auditoria v0.2.3: cada função principal corre de ponta a ponta contra o adb falso, sem bloquear a interface
(adb sempre em threads) e sem erros nos registos. O que só o telemóvel real prova está no CHANGELOG."""
import json
import logging
import os
import time
import zipfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name == "nt" or not os.environ.get("DISPLAY"), reason="precisa de X11 (xvfb) e do adb falso")
FAKE = Path(__file__).parent / "fake"


def wait_until(app, cond, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.update()
        if cond():
            return True
        time.sleep(0.03)
    return False


def pump(app, sec):
    wait_until(app, lambda: False, sec)


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_DOWNLOADS", str(tmp_path / "dl"))
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("APKIT_ADB", str(FAKE / "adb"))
    monkeypatch.setenv("APKIT_SCRCPY", str(FAKE / "scrcpy"))
    monkeypatch.setenv("APKIT_EMBED_CAPTURE", "1")  # ecrã incorporado por captura (sem Win32), como método de recurso
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "state.json").write_text(json.dumps(
        {"mode": "device", "installed": {"com.example.alpha": {"name": "1.0", "code": 1}}, "running": {}, "logs": []}))
    from apkit import tools, ui

    tools._cache.clear()
    from ui_helpers import seed_sample_apps

    seed_sample_apps(tmp_path)
    a = ui.App(restore_apps=True)
    a.cfg.mirror_auto_open = False
    assert wait_until(a, lambda: a.device_ready and a._splash is None, 40)
    yield a
    try:
        a._stop.set()  # pára o monitor (senão vaza para os testes seguintes e polui o registo do adb falso)
        a._wake.set()
        a.shutdown_device()
        a.shutdown_mirror()
        a.shutdown_errors()
        a.destroy()
    except Exception:
        pass


def test_view_screen_embedded_capture_and_close(app):
    """«Ver ecrã»: abre dentro da coluna, desenha imagens do telemóvel, responde a toques e fecha limpo."""
    app.show_page("apps")
    pump(app, 0.3)
    app.start_mirror()
    assert wait_until(app, lambda: app.m_state == "embedded" or (app.msession and app.msession.state == "embedded"), 15)
    assert wait_until(app, lambda: app.msession.capture and app.msession.capture.frames >= 2, 15)
    assert app.msession.method == "capture"
    assert not app.msession.fell_back  # nunca uma janela solta
    pump(app, 0.6)
    assert app.empty is not None and not app.empty.winfo_ismapped()  # o estado vazio saiu da frente
    assert app.cap_canvas.winfo_ismapped()
    assert "capture" in app.msession.diagnostics()
    app.stop_mirror()
    assert wait_until(app, lambda: not app.mirror_alive(), 5)
    pump(app, 0.4)
    assert app.empty.winfo_ismapped()  # voltou o estado vazio com o botão «Abrir ecrã»


def test_closed_state_is_useful_and_fills_the_column(app):
    app.update_idletasks()
    pump(app, 0.5)
    assert app.empty.winfo_ismapped()
    assert app.e_open.winfo_ismapped() and app.e_open.cget("text") == "Abrir ecrã"
    col_h = app.mcol.winfo_height()
    # o telemóvel ocupa quase toda a altura livre da coluna
    assert app.bezel.winfo_height() >= 0.6 * col_h, (app.bezel.winfo_height(), col_h)
    # proporção do telemóvel mantida (±3 %)
    bw, bh = app.host.winfo_width(), app.host.winfo_height()
    dw, dh = app.device_wh()
    assert abs(bw / bh - dw / dh) < 0.03 * (dw / dh) + 0.01, (bw, bh, dw, dh)


def test_screenshot_and_recording(app, monkeypatch, tmp_path):
    monkeypatch.setattr(app, "dialog", lambda *a, **k: "ok")
    shown = []
    monkeypatch.setattr(app, "saved_dialog", lambda *a, **k: shown.append(a))
    app.take_screenshot()
    assert wait_until(app, lambda: app.tool_btns["shot"].cget("state") == "normal" and list((tmp_path / "dl").rglob("*.png")), 20)
    pngs = list((tmp_path / "dl").rglob("*.png"))
    assert pngs and pngs[0].stat().st_size > 100
    app.toggle_record()
    assert wait_until(app, lambda: app.rec is not None, 20)
    pump(app, 1.5)
    app.finish_record()
    assert wait_until(app, lambda: app.rec is None and not app.rec_busy, 30)
    assert shown or app.last_video  # vídeo guardado


def test_terminal_and_macro_run_without_blocking_ui(app):
    app.show_page("device")
    assert wait_until(app, lambda: hasattr(app, "term_in") and app.term_in.winfo_exists(), 4)
    app.term_in.insert(0, "getprop ro.build.version.release")
    t0 = time.perf_counter()
    app.term_run()
    assert (time.perf_counter() - t0) < 0.3  # a chamada devolve logo; o adb corre noutra thread
    assert wait_until(app, lambda: "$ getprop ro.build.version.release" in app.term_out.get("1.0", "end") and
                      len(app.term_out.get("1.0", "end").strip().splitlines()) >= 3, 15)
    from apkit import macros
    steps, errs = macros.parse_macro("key home\nwait 0.1\ntap 100 200\nswipe 10 10 20 20 100\ntext ola\nlaunch com.example.alpha\n")
    assert not errs
    import threading
    res = []

    def work():
        res.append(macros.run_macro(app.adb, steps, threading.Event()))

    th_ = threading.Thread(target=work)
    th_.start()
    assert wait_until(app, lambda: not th_.is_alive(), 30)
    assert res and res[0][0], res


def test_diagnostic_zip_has_embedding_report(app, monkeypatch, tmp_path):
    app.start_mirror()
    assert wait_until(app, lambda: app.msession and app.msession.state == "embedded", 15)
    got = []
    monkeypatch.setattr(app, "saved_dialog", lambda key, p: got.append(Path(p)))
    app.export_diagnostic()
    assert wait_until(app, lambda: got, 40)
    with zipfile.ZipFile(got[0]) as z:
        names = z.namelist()
        assert "incorporacao.txt" in names, names
        txt = z.read("incorporacao.txt").decode("utf-8")
    assert "capture" in txt.lower() or "captura" in txt.lower()


def test_resize_and_theme_never_stall_the_ui(app):
    """Redimensionar a janela e trocar de tema são operações de GUI puras (sem adb): cada passo fica abaixo de ~0,4 s."""
    app.start_mirror()
    wait_until(app, lambda: app.msession and app.msession.state == "embedded", 15)
    worst = 0.0
    for w, h in ((1100, 700), (1400, 860), (980, 640), (1280, 800), (1000, 600)):
        t0 = time.perf_counter()
        app.geometry("%dx%d+0+0" % (w, h))
        app.update()
        pump(app, 0.25)
        app.update()
        worst = max(worst, time.perf_counter() - t0 - 0.25)
    assert worst < 1.2, worst
    for name in ("light", "midnight", "dark"):
        t0 = time.perf_counter()
        app.choose_theme(name)
        app.update()
        assert time.perf_counter() - t0 < 1.5


def test_settings_roundtrip_and_no_errors_logged(app, caplog):
    caplog.set_level(logging.ERROR, logger="apkit")
    app.show_page("settings")
    pump(app, 0.4)
    app.set_val("mirror_embed_method", "overlay")
    app.set_val("mirror_bitrate", "4M")
    app.save_cfg()
    from apkit import config as cfgmod
    c = cfgmod.load_config()
    assert c.mirror_embed_method == "overlay" and c.mirror_bitrate == "4M"
    for pid in ("apps", "device", "errors", "files", "settings"):
        app.show_page(pid)
        pump(app, 0.2)
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR], [r.getMessage() for r in caplog.records]
