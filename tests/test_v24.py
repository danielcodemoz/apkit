"""v0.2.4: repetição silenciosa da abertura do ecrã, gate de «1.º vídeo» antes de incorporar, ecrã inteiro (máquina de
estados), «já instalado» (classificação e diálogos), largura da coluna."""
from __future__ import annotations

import os
import stat
import time
from collections import deque
from types import SimpleNamespace

import pytest

from apkit import fullscreen, installcheck, mirror
from ui_helpers import close_app, make_app, needs_x, pump, wait_until


# ------------------------------------------------------------------ registo do scrcpy
def test_video_size_from_log():
    assert mirror.video_size_from_log(["INFO: Renderer: direct3d11", "INFO: Initial texture: 720x1612"]) == (720, 1612)
    assert mirror.video_size_from_log(["INFO: Texture: 720x1612", "INFO: Texture: 1612x720"]) == (1612, 720)
    assert mirror.video_size_from_log(["scrcpy 5.0.1", "[server] Device: [OPPO]"]) == (0, 0)
    assert mirror.video_size_from_log([]) == (0, 0)


class _Win:
    ok = True

    def __init__(self):
        self.found = SimpleNamespace(hwnd=77)

    def find_scrcpy(self, title, pid=0):
        return self.found


def _sess(lines):
    s = mirror.MirrorSession("x", None, None, {}, mode="embedded", title="t")
    s.win = _Win()
    s.proc = SimpleNamespace(poll=lambda: None, pid=1, returncode=None)
    s.cmd = ["scrcpy", "--window-borderless"]
    s.state, s.t0 = "starting", time.time()
    s.out = deque(lines, maxlen=60)
    s.begun = 0
    s._begin = lambda info: setattr(s, "begun", s.begun + 1)  # type: ignore[method-assign]
    return s


def test_window_is_not_embedded_before_the_first_frame():
    """A janela já existe mas o scrcpy ainda não desenhou o 1.º vídeo: não se mexe nela (corrida da 1.ª abertura)."""
    s = _sess(["scrcpy 5.0.1", "[server] Device: [OPPO] OPPO CPH2669", "INFO: Video decoding: d3d11va"])
    s.poll()
    s.poll()
    assert s.begun == 0
    s.out.append("INFO: Initial texture: 720x1612")  # 1.º vídeo desenhado, mas a janela ainda tem de estabilizar
    s.poll()
    assert s.begun == 0
    s._win_seen -= s.SETTLE + 0.05
    s.poll()
    assert s.begun == 1


def test_gate_gives_up_after_ready_max():
    s = _sess(["scrcpy 5.0.1"])  # nunca aparece a linha da textura
    s.poll()
    assert s.begun == 0
    s._win_seen -= s.READY_MAX + 0.1
    s.poll()
    assert s.begun == 1


def test_no_gate_without_log_lines():
    s = _sess([])  # (testes com a janela SDL falsa: o processo não escreve nada)
    s.poll()
    assert s.begun == 1


def test_begin_uses_log_video_size_as_aspect():
    s = mirror.MirrorSession("x", None, None, {}, mode="embedded", title="t")
    s.out = deque(["INFO: Initial texture: 720x1612"])
    assert s.video_size() == (720, 1612) and s.first_frame_drawn()


# ------------------------------------------------------------------ repetição silenciosa
def test_exit_is_failure_rules(tmp_path, monkeypatch):
    from apkit.ui_mirror import MirrorMixin

    f = MirrorMixin.mirror_exit_is_failure
    assert f(1, True, False)
    assert not f(0, True, False)       # código 0: nunca é erro
    assert not f(1, True, True)        # fechado pelo utilizador
    assert not f(-15, True, False)
    assert not f(1, False, False)      # saiu depois de muito tempo: não é «não abriu»


def _script(tmp_path, body):
    p = tmp_path / "scrcpy-x"
    p.write_text("#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 'scrcpy 5.0.1'; exit 0; fi\n" + body)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return p


@needs_x
def test_open_retries_silently_then_works(tmp_path, monkeypatch):
    cnt = tmp_path / "cnt"
    sc = _script(tmp_path, 'n=$(cat "%s" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "%s"\n'
                           'if [ $n -lt 3 ]; then echo "INFO: Device: x"; exit 1; fi\necho "INFO: Device: ok"; sleep 60\n' % (cnt, cnt))
    a = make_app(tmp_path, monkeypatch, scrcpy=sc)
    shown = []
    try:
        assert wait_until(a, lambda: a.device_ready, 40)
        a.cfg.mirror_mode = "window"
        a.mirror_failed_dialog = lambda: shown.append(a.m_error)
        a.start_mirror()
        assert wait_until(a, lambda: a.m_state == "window" and a.mirror_alive(), 15), (a.m_state, cnt.read_text())
        assert not shown, "não devia mostrar erro: a 3.ª tentativa funcionou"
        assert int(cnt.read_text()) == 3
        assert a._mirror_retries == 0
    finally:
        close_app(a)


@needs_x
def test_open_shows_error_only_after_retries(tmp_path, monkeypatch):
    cnt = tmp_path / "cnt"
    sc = _script(tmp_path, 'n=$(cat "%s" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "%s"\n'
                           'echo "INFO: Device: x"; echo "INFO: Video decoding: d3d11va"; exit 1\n' % (cnt, cnt))
    a = make_app(tmp_path, monkeypatch, scrcpy=sc)
    shown = []
    try:
        assert wait_until(a, lambda: a.device_ready, 40)
        a.cfg.mirror_mode = "window"
        a.mirror_failed_dialog = lambda: shown.append(a.m_error)
        a.start_mirror()
        assert wait_until(a, lambda: a.m_state == "failed", 15)
        assert int(cnt.read_text()) == 1 + a.MIRROR_RETRIES
        assert len(shown) == 1
        assert "Video decoding" not in shown[0] and "código 1" in shown[0]  # não é o registo cru
    finally:
        close_app(a)


@needs_x
def test_exit_code_zero_is_not_an_error(tmp_path, monkeypatch):
    sc = _script(tmp_path, 'echo "INFO: Device: x"; exit 0\n')
    a = make_app(tmp_path, monkeypatch, scrcpy=sc)
    shown = []
    try:
        assert wait_until(a, lambda: a.device_ready, 40)
        a.cfg.mirror_mode = "window"
        a.mirror_failed_dialog = lambda: shown.append(1)
        a.start_mirror()
        assert wait_until(a, lambda: a.msession is None and a.m_state == "idle", 10)
        pump(a, 1.5)
        assert not shown and a.m_state == "idle"
    finally:
        close_app(a)


# ------------------------------------------------------------------ ecrã inteiro (máquina de estados)
class FakeSession:
    def __init__(self, method="setparent", ok=True):
        self.state, self.method, self.ok = "embedded", method, ok
        self.hosts, self.fits, self.refreshed = [], [], 0

    def rehost(self, frame):
        self.hosts.append(frame)
        return self.ok if frame is not COLUMN else True

    def fit(self, w, h):
        self.fits.append((w, h))

    def refresh(self):
        self.refreshed += 1


COLUMN = object()


def _ctl(sess, raise_make=False, keys=lambda: False):
    notes, closed = [], []

    def make(rect):
        if raise_make:
            raise RuntimeError("sem janela")
        return SimpleNamespace(frame=SimpleNamespace(winfo_width=lambda: rect[2], winfo_height=lambda: rect[3]), rect=rect)

    c = fullscreen.FullscreenController(lambda: sess, lambda: COLUMN, lambda: (0, 0, 1920, 1080), make,
                                        lambda w: closed.append(w), notes.append, keys)
    c.debounce = 0.0
    return c, notes, closed


def test_fullscreen_enter_and_exit_returns_to_column():
    s = FakeSession()
    c, notes, closed = _ctl(s)
    assert c.toggle() and c.state == "active"
    assert s.fits[-1] == (1920, 1080) and s.hosts[-1] is not COLUMN
    assert c.toggle() and c.state == "idle"
    assert s.hosts[-1] is COLUMN and closed and s.refreshed == 1


def test_fullscreen_needs_embedded_session_not_capture():
    c, notes, _ = _ctl(FakeSession(method="capture"))
    assert not c.enter() and notes == ["unavailable"] and c.state == "idle"
    c, notes, _ = _ctl(None)
    assert not c.enter() and notes == ["unavailable"]


def test_fullscreen_window_failure_keeps_column():
    s = FakeSession()
    c, notes, closed = _ctl(s, raise_make=True)
    assert not c.enter() and c.state == "idle" and notes == ["failed"] and not s.hosts


def test_fullscreen_rehost_refused_restores_column():
    s = FakeSession(ok=False)
    c, notes, closed = _ctl(s)
    assert not c.enter()
    assert c.state == "idle" and s.hosts[-1] is COLUMN and closed and notes == ["failed"]


def test_fullscreen_keys_exit_and_session_death():
    s = FakeSession()
    down = [False]
    c, _, closed = _ctl(s, keys=lambda: down[0])
    c.enter()
    c.poll()
    assert c.state == "active"
    down[0] = True  # F11/Esc carregado
    c.poll()
    assert c.state == "idle" and s.hosts[-1] is COLUMN
    down[0] = False
    s2 = FakeSession()
    c2, _, closed2 = _ctl(s2)
    c2.enter()
    s2.state = "exited"
    c2.poll()
    assert c2.state == "idle" and closed2  # sem tocar no scrcpy morto


def test_fullscreen_debounce_blocks_instant_reentry():
    s = FakeSession()
    c, _, _ = _ctl(s)
    c.debounce = 5.0
    c.enter()
    c.exit()
    assert not c.enter()  # a mesma tecla F11 chegaria outra vez como evento do Tk


# ------------------------------------------------------------------ «já instalado»
def test_classify():
    cl = installcheck.classify
    assert cl(5, "1.0", None) == "new"
    assert cl(5, "1.0", 5, "1.0") == "same"
    assert cl(6, "1.1", 5, "1.0") == "upgrade"
    assert cl(4, "0.9", 5, "1.0") == "downgrade"
    assert cl(0, "1.0", 0, "1.0") == "same"
    assert cl(0, "1.1", 0, "1.0") == "upgrade"


def test_inspect_reads_apk_and_phone_version(tmp_path):
    from test_adbclient import make_apk

    apk = make_apk(tmp_path, "com.example.chk", "2.0", 20)
    look = lambda pkg: SimpleNamespace(version_name="2.0", version_code=20)  # noqa: E731
    it = installcheck.inspect([str(apk)], [], look)[0]
    assert (it.package, it.vcode, it.kind, it.installed) == ("com.example.chk", 20, "same", True)
    it = installcheck.inspect([str(apk)], [], lambda p: SimpleNamespace(version_name="1.0", version_code=10))[0]
    assert it.kind == "upgrade" and it.inst_ver == "1.0"
    it = installcheck.inspect([str(apk)], [], lambda p: SimpleNamespace(version_name="3.0", version_code=30))[0]
    assert it.kind == "downgrade"
    it = installcheck.inspect([str(apk)], [], lambda p: None)[0]
    assert it.kind == "new" and not installcheck.needs_prompt([it])
    bad = tmp_path / "x.apk"
    bad.write_bytes(b"nope")
    it = installcheck.inspect([str(bad)], [], look)[0]
    assert it.kind == "error" and it.error



# ------------------------------------------------------------------ «já instalado»: fluxo na interface
import json  # noqa: E402


def _state(tmp_path):
    f = tmp_path / "state" / "state.json"
    return json.loads(f.read_text()) if f.exists() else {"mode": "device", "installed": {}, "running": {}, "logs": []}


def _set_installed(tmp_path, pkg, name, code, **extra):
    st = _state(tmp_path)
    st["installed"][pkg] = {"name": name, "code": code, "splits": 1}
    st.update(extra)
    (tmp_path / "state" / "state.json").write_text(json.dumps(st))


@pytest.fixture()
def iapp(tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    assert wait_until(a, lambda: a.device_ready and a._splash is None, 40)
    a.asked = []
    a.answers = []

    def fake_dialog(title, msg, buttons=None, stack=False, width=520):
        a.asked.append((title, msg, [b[0] for b in (buttons or [])]))
        return a.answers.pop(0) if a.answers else (buttons[-1][0] if buttons else "ok")

    a.dialog = fake_dialog
    yield a
    close_app(a)


def _log_lines(tmp_path):
    p = tmp_path / "state" / "ops.log"
    return p.read_text().splitlines() if p.exists() else []


@needs_x
def test_same_version_asks_and_cancel_does_nothing(iapp, tmp_path):
    from test_adbclient import make_apk

    apk = make_apk(tmp_path, "com.example.same", "2.0", 20)
    _set_installed(tmp_path, "com.example.same", "2.0", 20)
    n0 = len([ln for ln in _log_lines(tmp_path) if ln.startswith("install")])
    iapp.answers = ["no"]
    iapp.install_many([str(apk)])
    assert wait_until(iapp, lambda: bool(iapp.asked), 15)
    title, msg, ids = iapp.asked[0]
    assert "já está instalada" in title.lower() or "já está instalada" in msg.lower()
    assert ids == ["re", "un", "no"]
    pump(iapp, 1.0)
    assert len([ln for ln in _log_lines(tmp_path) if ln.startswith("install")]) == n0  # nada foi instalado


@needs_x
def test_same_version_reinstall_keeps_data(iapp, tmp_path):
    from test_adbclient import make_apk

    apk = make_apk(tmp_path, "com.example.same2", "2.0", 20)
    _set_installed(tmp_path, "com.example.same2", "2.0", 20)
    iapp.answers = ["re"]
    iapp.install_many([str(apk)])
    assert wait_until(iapp, lambda: any(ln.startswith("install") and "-r" in ln for ln in _log_lines(tmp_path)), 20), _log_lines(tmp_path)[-5:]
    assert not any(ln.startswith("uninstall") and "com.example.same2" in ln for ln in _log_lines(tmp_path))


@needs_x
def test_same_version_uninstall_and_install(iapp, tmp_path):
    from test_adbclient import make_apk

    apk = make_apk(tmp_path, "com.example.same3", "2.0", 20)
    _set_installed(tmp_path, "com.example.same3", "2.0", 20)
    iapp.answers = ["un"]
    iapp.install_many([str(apk)])
    assert wait_until(iapp, lambda: any(ln.startswith("uninstall") and "com.example.same3" in ln for ln in _log_lines(tmp_path)), 20)
    assert wait_until(iapp, lambda: "com.example.same3" in _state(tmp_path)["installed"], 20)


@needs_x
def test_upgrade_and_downgrade_messages(iapp, tmp_path):
    from test_adbclient import make_apk

    up = make_apk(tmp_path, "com.example.upd", "3.0", 30)
    _set_installed(tmp_path, "com.example.upd", "2.0", 20)
    iapp.answers = ["go"]
    iapp.install_many([str(up)])
    assert wait_until(iapp, lambda: bool(iapp.asked), 15)
    assert "2.0" in iapp.asked[0][1] and "3.0" in iapp.asked[0][1] and "substituir" in iapp.asked[0][1]
    assert wait_until(iapp, lambda: _state(tmp_path)["installed"]["com.example.upd"]["code"] == 30, 20)

    old = make_apk(tmp_path / "o", "com.example.upd", "1.0", 10) if (tmp_path / "o").mkdir() is None else None
    iapp.asked.clear()
    iapp.answers = ["dg"]
    iapp.install_many([str(old)])
    assert wait_until(iapp, lambda: bool(iapp.asked), 15)
    assert "downgrade" in iapp.asked[0][1].lower() and iapp.asked[0][2] == ["dg", "un", "no"]
    assert wait_until(iapp, lambda: _state(tmp_path)["installed"]["com.example.upd"]["code"] == 10, 20)


@needs_x
def test_new_apk_installs_without_asking(iapp, tmp_path):
    from test_adbclient import make_apk

    apk = make_apk(tmp_path, "com.example.brandnew", "1.0", 1)
    iapp.install_many([str(apk)])
    assert wait_until(iapp, lambda: "com.example.brandnew" in _state(tmp_path)["installed"], 20)
    assert not iapp.asked


@needs_x
def test_batch_shows_one_summary_and_can_skip_installed(iapp, tmp_path):
    from test_adbclient import make_apk

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    new = make_apk(tmp_path / "a", "com.example.bnew", "1.0", 1)
    same = make_apk(tmp_path / "b", "com.example.bsame", "2.0", 20)
    _set_installed(tmp_path, "com.example.bsame", "2.0", 20)
    iapp.answers = ["skip"]
    iapp.install_many([str(new), str(same)])
    assert wait_until(iapp, lambda: "com.example.bnew" in _state(tmp_path)["installed"], 25)
    summary = iapp.asked[0]
    assert summary[2] == ["all", "skip", "no"] and "com.example.bnew" in summary[1] or "nova instalação" in summary[1]
    assert "já instalada" in summary[1]
    assert sum(1 for t, m, i in iapp.asked if i == ["all", "skip", "no"]) == 1  # um único resumo para todos


@needs_x
def test_signature_mismatch_offers_uninstall(iapp, tmp_path):
    from test_adbclient import make_apk

    apk = make_apk(tmp_path, "com.example.sig", "3.0", 30)
    _set_installed(tmp_path, "com.example.sig", "2.0", 20, incompatible={"com.example.sig": True})
    iapp.answers = ["go", "yes"]  # confirma a actualização; depois aceita desinstalar e instalar
    iapp.install_many([str(apk)])
    assert wait_until(iapp, lambda: any("assinada" in m or "chave" in m for t, m, i in iapp.asked), 25), iapp.asked
    assert wait_until(iapp, lambda: _state(tmp_path)["installed"].get("com.example.sig", {}).get("code") == 30, 30)


# ------------------------------------------------------------------ largura da coluna
def test_column_pct_setting_is_validated():
    from apkit.config import Config

    assert Config.from_json({"mirror_col_pct": 40}).mirror_col_pct == 40
    assert Config.from_json({"mirror_col_pct": 5}).mirror_col_pct == 0
    assert Config.from_json({"mirror_col_pct": 90}).mirror_col_pct == 0
    assert Config.from_json({"mirror_col_pct": "x"}).mirror_col_pct == 0
    assert Config().mirror_col_pct == 0


def _fake_app(width, pct=0, auto=520, embedded=True):
    from apkit import ui_mirror

    ns = SimpleNamespace(cfg=SimpleNamespace(mirror_col_pct=pct), logical_width=lambda: width,
                         embedded_mode=lambda: embedded, auto_col_w=lambda: auto)
    return lambda: ui_mirror.MirrorMixin.col_target_w(ns)


def test_column_width_rules():
    assert _fake_app(1920)() == 520                    # automático: o que o telemóvel precisa
    assert _fake_app(1280, auto=900)() == int(1280 * 0.45)   # nunca mais de 45 % por omissão
    assert _fake_app(1366, pct=50)() == int(1366 * 0.5)      # escolha do utilizador (divisor)
    assert _fake_app(1000, pct=65)() <= 1000 - 610           # a lista da esquerda mantém espaço
    assert _fake_app(1920, pct=25)() >= 320                  # mínimo
    assert _fake_app(880)() == 270                           # janela mínima: a esquerda fica com ≥ 610
    assert 262 <= _fake_app(1920, embedded=False)() <= 372   # modo janela: como antes

