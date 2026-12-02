"""A cadeia de métodos de incorporação (SetParent no frame -> SetParent na janela principal -> sobreposição -> captura)
com um Win32 simulado: o que acontece quando cada método falha, é recusado ou é desfeito pelo SDL."""
import time

from apkit import embed, mirror


class FakeHost:
    def __init__(self):
        self.x, self.y, self.w, self.h = 100, 50, 300, 640

    def update_idletasks(self): ...
    def winfo_id(self): return 0x1111
    def winfo_width(self): return self.w
    def winfo_height(self): return self.h
    def winfo_rootx(self): return self.x
    def winfo_rooty(self): return self.y


class FakeProc:
    pid = 4242
    returncode = None

    def poll(self): return None
    def terminate(self): ...


class FakeWin:
    """Simula o Win32. `refuse` = métodos que devolvem erro; `undo` = métodos que o SDL desfaz logo a seguir."""
    ok = True
    last_error = ""

    def __init__(self, refuse=(), undo=()):
        self.refuse, self.undo = set(refuse), set(undo)
        self.calls = []
        self.child = {"parent": 0, "owner": 0, "style": embed.WS_POPUP | embed.WS_CAPTION, "visible": True, "rect": (0, 0, 360, 800)}
        self.cur = ""
        self.shown = []

        class U:
            @staticmethod
            def GetForegroundWindow(): return 0x2222
        self.u = U()

    def find_scrcpy(self, title, pid=0): return embed.WinInfo(0x9999, pid, title, "SDL_app", True)
    def styles(self, h): return self.child["style"], 0
    def client_size(self, h): return (360, 800) if h == 0x9999 else (300, 640)
    def client_origin(self, h): return (100, 50)
    def root_of(self, h): return 0x2222
    def snapshot(self, h): return "snap(%s)" % self.cur
    def dpi_info(self, h): return "dpi=96"
    def screen_to_client(self, h, x, y): return x - 10, y - 10
    def is_window(self, h): return True
    def is_iconic(self, h): return False
    def owner_of(self, h): return self.child["owner"]
    def parent_of(self, h): return self.child["parent"]
    def hide(self, h): ...
    def clip_ancestors(self, h): return 0
    def add_clipchildren(self, h): ...
    def redraw(self, h): ...
    def focus(self, h): ...
    def show(self, h, v): self.shown.append(v)
    def set_owner(self, h, o): self.child["owner"] = o
    def resize(self, h, w, hh): return True

    def move(self, h, x, y, w, hh, top=False):
        self.child["rect"] = (x, y, w, hh)
        return True

    def to_child(self, child, parent, x, y, w, h, top=False):
        m = "setparent_root" if top else "setparent"
        self.calls.append(m)
        if m in self.refuse:
            return False, "SetParent recusado (erro 5 (Acesso negado))"
        self.cur = m
        self.child.update(parent=parent, style=embed.WS_CHILD | embed.WS_VISIBLE, rect=(x, y, w, h))
        return True, ""

    def to_overlay(self, child, owner, x, y, w, h):
        self.calls.append("overlay")
        if "overlay" in self.refuse:
            return False, "SetWindowPos recusado"
        self.cur = "overlay"
        self.child.update(owner=owner, style=embed.WS_POPUP, rect=(x, y, w, h))
        return True, ""

    def child_ok(self, child, parent, w, h):
        if self.cur in self.undo:
            return False, "o estilo WS_CHILD foi retirado"
        return (self.child["parent"] == parent), "pai errado"

    def overlay_ok(self, child):
        if "overlay" in self.undo:
            return False, "a moldura voltou"
        return True, ""

    def restore(self, child, st0, ex0):
        self.calls.append("restore")
        self.child.update(parent=0, owner=0, style=st0)


def make(win, pref="auto"):
    s = mirror.MirrorSession("serial", None, FakeHost(), {"mirror_embed_method": pref}, mode="embedded", title="t")
    s.win = win
    s.proc = FakeProc()
    s.cmd = ["--window-borderless"]
    s.chain = mirror.embed_chain(pref)
    s.state, s.t0 = "starting", time.time()
    s.VERIFY_SECS = 0.0
    s._launch = lambda embedded: setattr(s, "relaunched", embedded)  # type: ignore[method-assign]
    return s


def run(s, n=12):
    for _ in range(n):
        s.poll()
        if s.state in ("embedded", "window", "exited") and s.method != "":
            break
        if s.state == "starting" and not s._cur and not s.chain and getattr(s, "relaunched", None) is not None:
            break
    return s


def test_chain_order_and_forced_first():
    assert mirror.embed_chain("auto") == ["setparent", "setparent_root", "overlay", "capture"]
    assert mirror.embed_chain("overlay") == ["overlay", "setparent", "setparent_root", "capture"]


def test_setparent_works_first_try():
    w = FakeWin()
    s = run(make(w))
    assert s.state == "embedded" and s.method == "setparent" and w.calls == ["setparent"]


def test_setparent_refused_then_root_parent_works():
    w = FakeWin(refuse={"setparent"})
    s = run(make(w))
    assert s.state == "embedded" and s.method == "setparent_root"
    assert [a["method"] for a in s.attempts if not a["ok"]] == ["setparent"]
    assert "Acesso negado" in s.attempts[0]["detail"]  # o erro Win32 real chega ao diagnóstico


def test_sdl_undoes_style_then_overlay_takes_over_and_is_positioned_on_the_host():
    w = FakeWin(undo={"setparent", "setparent_root"})
    s = run(make(w), 30)
    assert s.state == "embedded" and s.method == "overlay", (s.state, s.method, s.attempts)
    assert w.child["owner"] == 0x2222
    assert w.child["rect"] == (100, 50, 300, 640)  # exactamente sobre o frame do ecrã
    fails = [a["method"] for a in s.attempts if not a["ok"]]
    assert fails == ["setparent", "setparent_root"]
    # a coluna mexe-se: a janela segue
    s.host.x, s.host.y = 140, 90
    s._ov_rect = (0, 0, 0, 0)
    s.win.client_origin = lambda h: (140, 90)  # type: ignore[method-assign]
    s.sync(True)
    assert w.child["rect"][:2] == (140, 90)
    s.sync(False)
    assert w.shown[-1] is False
    s.sync(True)
    assert w.shown[-1] is True


def test_overlay_is_not_shown_when_covered_by_dialog():
    w = FakeWin(refuse={"setparent", "setparent_root"})
    s = run(make(w))
    assert s.method == "overlay"
    s.sync(False)
    assert w.shown[-1] is False


def test_forced_overlay_goes_first():
    w = FakeWin()
    s = run(make(w, "overlay"))
    assert s.method == "overlay" and w.calls == ["overlay"]


def test_everything_refused_ends_in_capture_without_warning(monkeypatch):
    from apkit import capture

    started = []

    class Cap:
        def __init__(self, *a): ...
        def start(self): started.append(1)
        def stop(self): ...
    monkeypatch.setattr(capture, "ScreenCapture", Cap)
    w = FakeWin(refuse={"setparent", "setparent_root", "overlay"})
    s = run(make(w))
    assert s.state == "embedded" and s.method == "capture" and started and not s.fell_back
    d = s.diagnostics()
    assert "captura de imagens" in d and "Acesso negado" in d and "overlay" in d


def test_diagnostics_lists_every_attempt():
    w = FakeWin(refuse={"setparent"})
    s = run(make(w))
    d = s.diagnostics()
    assert "SetParent" in d and "FALHOU" in d and "OK" in d and "método em uso" in d


def test_overlay_without_owner_never_covers_other_apps():
    w = FakeWin(refuse={"setparent", "setparent_root"})
    s = run(make(w))
    w.child["owner"] = 0  # o Windows recusou o dono
    s._ov_shown = None
    w.u.GetForegroundWindow = staticmethod(lambda: 0x7777)  # outra app em primeiro plano
    s.sync(True)
    assert w.shown[-1] is False
    w.u.GetForegroundWindow = staticmethod(lambda: 0x2222)
    s.sync(True)
    assert w.shown[-1] is True


def test_overlay_loses_style_after_embedding_falls_to_next_method(monkeypatch):
    from apkit import capture

    class Cap:
        def __init__(self, *a): ...
        def start(self): ...
        def stop(self): ...
    monkeypatch.setattr(capture, "ScreenCapture", Cap)
    w = FakeWin(refuse={"setparent", "setparent_root"})
    s = run(make(w))
    assert s.method == "overlay"
    w.undo.add("overlay")
    s.poll()
    assert s.method == "capture"
