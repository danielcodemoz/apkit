"""Incorporação Win32: geometria (todas as plataformas) e um teste real com uma janela SDL3 (Windows, a mesma SDL3.dll do scrcpy)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from apkit import embed, mirror

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- funções puras (Linux e Windows)
@pytest.mark.parametrize("aw,ah,w,h", [(300, 600, 1080, 2400), (300, 300, 1080, 2400), (600, 300, 2400, 1080),
                                       (1, 1, 9, 19), (500, 900, 0, 0)])
def test_fit_box_keeps_aspect_and_stays_inside_and_centered(aw, ah, w, h):
    x, y, bw, bh = embed.fit_box(aw, ah, w, h, pad=0)
    assert 0 <= x and 0 <= y and x + bw <= aw and y + bh <= ah and bw >= 1 and bh >= 1
    if w and h and aw > 20 and ah > 20:
        assert abs(bw / bh - w / h) < 0.03
    assert abs((aw - bw) - 2 * x) <= 1 and abs((ah - bh) - 2 * y) <= 1  # centrada


def test_fit_box_padding():
    x, y, w, h = embed.fit_box(300, 500, 1, 2, pad=10)
    assert x >= 10 and y >= 10 and x + w <= 290 and y + h <= 490


def _w(hwnd, pid, title, cls="SDL_app", vis=True):
    return embed.WinInfo(hwnd, pid, title, cls, vis)


def test_pick_window_prefers_exact_title_then_pid():
    wins = [_w(1, 10, "Outra"), _w(2, 11, "APKit-mirror-1"), _w(3, 12, "APKit-mirror-1"), _w(4, 12, "x")]
    assert embed.pick_window(wins, "APKit-mirror-1", 12).hwnd == 3
    assert embed.pick_window(wins, "APKit-mirror-1").hwnd == 2
    assert embed.pick_window(wins, "nada", 0) is None
    assert embed.pick_window(wins, "", 12).hwnd == 3  # sem título: a primeira janela SDL visível do processo
    assert embed.pick_window([_w(5, 7, "t", "Chrome_Widget")], "", 7) is None


def test_child_style_strips_frame_and_adds_child():
    st = embed.WS_POPUP | embed.WS_CAPTION | embed.WS_THICKFRAME | embed.WS_VISIBLE
    c = embed.child_style(st)
    assert c & embed.WS_CHILD and c & embed.WS_VISIBLE and not c & (embed.WS_POPUP | embed.WS_CAPTION | embed.WS_THICKFRAME)


# ---------------------------------------------------------------- Windows: janela SDL3 real incorporada num frame do Tk
def _sdl_dll() -> Path | None:
    cands = [os.environ.get("APKIT_SDL3_DLL", ""), str(ROOT / "third_party" / "scrcpy-bin" / "SDL3.dll")]
    for c in cands:
        if c and Path(c).exists():
            return Path(c)
    return None


needs_win = pytest.mark.skipif(not embed.IS_WIN or _sdl_dll() is None, reason="precisa do Windows e da SDL3.dll do scrcpy")


class Dummy:
    def __init__(self, title, w=360, h=800, mode=""):
        self.title = title
        self.p = subprocess.Popen([sys.executable, str(ROOT / "tests" / "fake" / "sdl_window.py"), str(_sdl_dll()), title, str(w), str(h)]
                                  + ([mode] if mode else []),
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  creationflags=0x08000000)
        self.lines: list[str] = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for ln in self.p.stdout:
            self.lines.append(ln.strip())

    def wait_for(self, prefix, timeout=15, start=0):
        t = time.time() + timeout
        while time.time() < t:
            for ln in self.lines[start:]:
                if ln.startswith(prefix):
                    return ln
            time.sleep(0.05)
        raise AssertionError("não chegou %r; recebido: %s" % (prefix, self.lines))

    def send(self, cmd):
        self.p.stdin.write(cmd + "\n")
        self.p.stdin.flush()

    def close(self):
        try:
            self.p.kill()
        except Exception:
            pass


def _pump(root, secs):
    t = time.time() + secs
    while time.time() < t:
        root.update()
        time.sleep(0.01)


def _until(root, cond, timeout=15):
    t = time.time() + timeout
    while time.time() < t:
        root.update()
        v = cond()
        if v:
            return v
        time.sleep(0.02)
    return None


def _new_tk():
    """tk.Tk() no runner do Windows falha de vez em quando («Can't find a usable init.tcl»): repete antes de desistir."""
    import tkinter as tk

    last = None
    for _ in range(4):
        try:
            return tk.Tk()
        except tk.TclError as e:  # pragma: no cover - só no CI
            last = e
            time.sleep(1.0)
    raise last  # type: ignore[misc]



@needs_win
def test_sdl3_window_is_embedded_resized_follows_rotation_and_gets_mouse():
    import ctypes
    import tkinter as tk

    root = _new_tk()
    root.geometry("700x900+50+50")
    host = tk.Frame(root, bg="black", width=300, height=620)
    host.place(x=40, y=40, width=300, height=620)
    root.update()
    title = "APKit-test-%d" % os.getpid()
    d = Dummy(title)
    try:
        d.wait_for("READY")
        sess = mirror.MirrorSession("x", None, host, {}, mode="embedded", title=title)
        sess.proc, sess.cmd, sess.state, sess.t0 = d.p, ["--window-borderless"], "starting", time.time()
        sess.chain = mirror.embed_chain("setparent")
        assert sess.win.ok
        assert _until(root, lambda: sess.poll() == "embedded", 15), (sess.state, d.lines, sess.win.top_windows())
        assert sess.method == "setparent", sess.diagnostics()
        w32 = sess.win
        # pai, estilo e tamanho
        assert w32.parent_of(sess.hwnd) == host.winfo_id()
        st, ex = w32.styles(sess.hwnd)
        assert st & embed.WS_CHILD and not st & (embed.WS_CAPTION | embed.WS_THICKFRAME | embed.WS_POPUP), hex(st)
        assert w32.client_size(sess.hwnd) == (300, 620)
        assert sess.aspect[0] > 0 and sess.aspect_changed
        # redimensionar o anfitrião -> a janela segue
        host.place(x=40, y=40, width=240, height=500)
        root.update()
        sess.fit(240, 500)
        _until(root, lambda: w32.client_size(sess.hwnd) == (240, 500), 5)
        assert w32.client_size(sess.hwnd) == (240, 500)
        d.wait_for("SIZE 240 500", 10)  # a SDL3 também soube do novo tamanho
        # rato: um clique real no centro do anfitrião chega à janela SDL (processo diferente)
        n0 = len(d.lines)
        _pump(root, 0.3)
        x = host.winfo_rootx() + 120
        y = host.winfo_rooty() + 250
        u = ctypes.windll.user32
        ok_set = u.SetCursorPos(x, y)
        _pump(root, 0.2)
        cur = w32.cursor_pos()
        under = w32.window_at(*cur)
        u.mouse_event(0x0002, 0, 0, 0, 0)  # left down
        u.mouse_event(0x0004, 0, 0, 0, 0)  # left up
        how = "rato real"
        try:
            down = d.wait_for("DOWN", 4, n0)
        except AssertionError:
            # o runner do CI pode não ter entrada de rato real: entrega o clique como mensagem à janela filha
            diag = "SetCursorPos=%s cursor=%s esperado=%s janela_sob_cursor=%#x hwnd=%#x foreground=%#x eventos=%s" % (
                ok_set, cur, (x, y), under, sess.hwnd, u.GetForegroundWindow() or 0, d.lines)
            how = "WM_LBUTTONDOWN (%s)" % diag
            lp = (250 & 0xFFFF) << 16 | (120 & 0xFFFF)
            u.PostMessageW(ctypes.c_void_p(sess.hwnd), 0x0200, 0, lp)  # WM_MOUSEMOVE
            _pump(root, 0.3)
            u.PostMessageW(ctypes.c_void_p(sess.hwnd), 0x0201, 1, lp)
            u.PostMessageW(ctypes.c_void_p(sess.hwnd), 0x0202, 0, lp)
            try:
                down = d.wait_for("DOWN", 8, n0)
            except AssertionError as ex:
                raise AssertionError("%s || %s" % (ex, diag))
        print("clique recebido pelo SDL3 via", how, down)
        px, py = (int(v) for v in down.split()[1:3])
        assert abs(px - 120) <= 3 and abs(py - 250) <= 3, (how, down)
        # o scrcpy rodou o ecrã sozinho: nova proporção e janela reposta
        sess.aspect_changed = False
        d.send("ROTATE")
        assert _until(root, lambda: (sess.poll(), sess.aspect_changed)[1], 8)
        assert sess.aspect[0] > sess.aspect[1] or sess.aspect[1] != 500  # (largura, altura) da janela rodada
        # fechar: o processo morre
        sess.stop()
        assert _until(root, lambda: d.p.poll() is not None, 8) is not None
    finally:
        d.close()
        root.destroy()


@needs_win
def test_window_not_found_times_out_to_fallback(monkeypatch):
    import tkinter as tk

    root = _new_tk()
    host = tk.Frame(root, width=200, height=300)
    host.pack()
    root.update()
    sess = mirror.MirrorSession("x", None, host, {}, mode="embedded", title="APKit-nao-existe-%d" % os.getpid())
    called = []
    monkeypatch.setattr(sess, "_launch", lambda embedded: called.append(embedded))
    d = Dummy("outro-titulo")
    try:
        sess.proc, sess.cmd, sess.state = d.p, ["--window-borderless"], "starting"
        sess.t0 = time.time() - sess.EMBED_TIMEOUT - 1
        sess.poll()
        # sem janela do scrcpy para incorporar: a captura de imagens do adb assume (o ecrã continua dentro da coluna)
        assert sess.method == "capture" and sess.state == "embedded" and not sess.fell_back and called == []
        assert any(a["method"] == "scrcpy" and not a["ok"] and "não apareceu" in a["detail"] for a in sess.attempts)
    finally:
        try:
            sess.capture.stop()
        except Exception:
            pass
        d.close()
        root.destroy()


def _session(root, host, d, pref):
    sess = mirror.MirrorSession("x", None, host, {"mirror_embed_method": pref}, mode="embedded", title=d.title)
    sess.proc, sess.cmd, sess.state, sess.t0 = d.p, ["--window-borderless"], "starting", time.time()
    sess.chain = mirror.embed_chain(pref)
    sess._launch = lambda embedded: setattr(sess, "relaunched", embedded)  # type: ignore[method-assign]
    return sess


def _host_screen_rect(host):
    return host.winfo_rootx(), host.winfo_rooty(), host.winfo_width(), host.winfo_height()


@needs_win
@pytest.mark.parametrize("method", ["setparent", "setparent_root", "overlay"])
def test_each_method_works_with_a_real_sdl3_window(method):
    """Cada método, forçado, mete a janela SDL3 real sobre/dentro do frame do ecrã e segue-o."""
    import tkinter as tk

    root = _new_tk()
    root.geometry("700x900+60+60")
    host = tk.Frame(root, bg="black", width=300, height=620)
    host.place(x=40, y=40, width=300, height=620)
    root.update()
    d = Dummy("APKit-m-%s-%d" % (method, os.getpid()))
    try:
        d.wait_for("READY")
        sess = _session(root, host, d, method)
        assert _until(root, lambda: (sess.poll(), sess.state == "embedded")[1], 20), (sess.diagnostics(), d.lines)
        assert sess.method == method, sess.diagnostics()
        w = sess.win
        print(sess.diagnostics())
        st, ex = w.styles(sess.hwnd)
        assert not st & (embed.WS_CAPTION | embed.WS_THICKFRAME)
        sess.sync(True, force=True)
        _pump(root, 0.3)
        if method == "overlay":
            assert not st & embed.WS_CHILD and w.owner_of(sess.hwnd) == w.root_of(host.winfo_id())
            assert ex & embed.WS_EX_TOOLWINDOW
            gx, gy, gw, gh = _host_screen_rect(host)
            l, t, r, b = w.window_rect(sess.hwnd)
            assert (l, t, r - l, b - t) == (gx, gy, gw, gh), ((l, t, r - l, b - t), (gx, gy, gw, gh))
            # o APKit é movido: a janela segue
            root.geometry("+200+120")
            _until(root, lambda: _host_screen_rect(host)[:2] != (gx, gy), 3)
            _pump(root, 0.2)
            sess.sync(True)
            nx, ny, nw, nh = _host_screen_rect(host)
            l, t, r, b = w.window_rect(sess.hwnd)
            assert (l, t) == (nx, ny) and (nx, ny) != (gx, gy)
            # diálogo/outra página: esconde-se; volta a aparecer
            sess.sync(False)
            assert not w.is_visible(sess.hwnd)
            sess.sync(True)
            assert w.is_visible(sess.hwnd)
            # minimizar o APKit esconde-o também (é a janela dona)
            root.iconify()
            _pump(root, 0.5)
            assert not w.is_visible(sess.hwnd) or w.is_iconic(w.root_of(host.winfo_id()))
            root.deiconify()
            _pump(root, 0.3)
            sess.sync(True)
        elif method == "setparent":
            assert st & embed.WS_CHILD and w.parent_of(sess.hwnd) == host.winfo_id()
        else:
            assert st & embed.WS_CHILD and w.parent_of(sess.hwnd) == w.root_of(host.winfo_id())
            gx, gy, gw, gh = _host_screen_rect(host)
            ox, oy = w.client_origin(sess.hwnd)
            assert (ox, oy) == (gx, gy)
        assert w.client_size(sess.hwnd) == (300, 620)
        assert sess.fell_back is False
        sess.stop()
        assert _until(root, lambda: d.p.poll() is not None, 8) is not None
    finally:
        d.close()
        root.destroy()


@needs_win
def test_sdl_that_resets_the_style_falls_through_to_overlay():
    """Um SDL que tira o WS_CHILD (o que se suspeitou no portátil do Daniel): os dois SetParent são desfeitos e a
    sobreposição assume, sem janela solta e sem aviso."""
    import tkinter as tk

    root = _new_tk()
    root.geometry("700x900+60+60")
    host = tk.Frame(root, bg="black", width=300, height=620)
    host.place(x=40, y=40, width=300, height=620)
    root.update()
    d = Dummy("APKit-reset-%d" % os.getpid(), mode="reset")
    try:
        d.wait_for("READY")
        sess = _session(root, host, d, "auto")
        assert _until(root, lambda: (sess.poll(), sess.state == "embedded")[1], 30), (sess.diagnostics(), d.lines)
        print(sess.diagnostics())
        assert sess.method == "overlay", sess.diagnostics()
        failed = [a["method"] for a in sess.attempts if not a["ok"]]
        assert failed[:2] == ["setparent", "setparent_root"], sess.diagnostics()
        assert not getattr(sess, "relaunched", None) and not sess.fell_back
        _pump(root, 1.0)
        assert sess.poll() == "embedded" and sess.method == "overlay"  # e aguenta
        gx, gy, gw, gh = _host_screen_rect(host)
        l, t, r, b = sess.win.window_rect(sess.hwnd)
        assert (l, t, r - l, b - t) == (gx, gy, gw, gh)
    finally:
        d.close()
        root.destroy()
