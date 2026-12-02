"""Win32: meter a janela do scrcpy dentro de um frame do Tk (SetParent) e fechá-la com a app.

Fora do Windows tudo isto é um no-op (as funções devolvem 0/False) para o código
poder ser importado e testado em Linux.
"""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess

IS_WIN = os.name == "nt"
log = logging.getLogger("apkit")

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
WS_POPUP = 0x80000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_BORDER = 0x00800000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_CLIPSIBLINGS = 0x04000000
WS_CLIPCHILDREN = 0x02000000
WS_EX_APPWINDOW = 0x00040000
WS_EX_WINDOWEDGE = 0x00000100
WS_EX_CLIENTEDGE = 0x00000200
WS_EX_DLGMODALFRAME = 0x00000001
WS_EX_STATICEDGE = 0x00020000
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
SW_HIDE = 0
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000


def child_style(style: int) -> int:
    """Estilo de uma janela de topo -> estilo de janela filha sem moldura nem barra de título."""
    bad = WS_POPUP | WS_CAPTION | WS_THICKFRAME | WS_BORDER | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
    return ((style & 0xFFFFFFFF) & ~bad) | WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS | WS_CLIPCHILDREN


def child_exstyle(ex: int) -> int:
    bad = WS_EX_APPWINDOW | WS_EX_WINDOWEDGE | WS_EX_CLIENTEDGE | WS_EX_DLGMODALFRAME | WS_EX_STATICEDGE
    return (ex & 0xFFFFFFFF) & ~bad


def fit_box(avail_w: int, avail_h: int, aspect_w: int, aspect_h: int, pad: int = 0) -> tuple[int, int, int, int]:
    """Maior caixa com a proporção aspect_w:aspect_h que cabe em avail_w x avail_h (menos `pad` de cada lado),
    centrada: devolve (x, y, w, h). Função pura, testada."""
    aw, ah = max(avail_w - 2 * pad, 1), max(avail_h - 2 * pad, 1)
    if aspect_w <= 0 or aspect_h <= 0:
        aspect_w, aspect_h = 9, 19
    if aw * aspect_h <= ah * aspect_w:
        w, h = aw, max(1, aw * aspect_h // aspect_w)
    else:
        w, h = max(1, ah * aspect_w // aspect_h), ah
    return pad + (aw - w) // 2, pad + (ah - h) // 2, w, h


class WinInfo:
    """Uma janela de topo encontrada com EnumWindows."""

    __slots__ = ("hwnd", "pid", "title", "cls", "visible")

    def __init__(self, hwnd: int, pid: int, title: str, cls: str, visible: bool) -> None:
        self.hwnd, self.pid, self.title, self.cls, self.visible = hwnd, pid, title, cls, visible

    def __repr__(self) -> str:  # pragma: no cover
        return "WinInfo(hwnd=%#x pid=%d class=%r title=%r visible=%s)" % (self.hwnd, self.pid, self.cls, self.title, self.visible)


def pick_window(wins: list, title: str = "", pid: int = 0) -> "WinInfo | None":
    """Escolhe, entre as janelas de topo, a do scrcpy: título exacto (o APKit dá-lhe um título único) e, em
    desempate, o mesmo processo; sem título, a primeira visível do processo. Função pura, testada."""
    cand = [w for w in wins if title and w.title == title]
    if cand:
        mine = [w for w in cand if pid and w.pid == pid]
        return (mine or cand)[0]
    if pid:
        mine = [w for w in wins if w.pid == pid and w.visible and w.cls.startswith("SDL")]
        return mine[0] if mine else None
    return None


class Win32:
    """Pequeno invólucro de user32 com assinaturas correctas (HWND de 64 bits)."""

    def __init__(self) -> None:
        self.ok = False
        self.last_error = ""
        if not IS_WIN:
            return
        from ctypes import wintypes

        u = ctypes.windll.user32
        H = ctypes.c_void_p
        u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        u.FindWindowW.restype = H
        u.SetParent.argtypes = [H, H]
        u.SetParent.restype = H
        u.GetParent.argtypes = [H]
        u.GetParent.restype = H
        u.IsWindow.argtypes = [H]
        u.IsWindow.restype = wintypes.BOOL
        u.IsWindowVisible.argtypes = [H]
        u.IsWindowVisible.restype = wintypes.BOOL
        u.SetWindowPos.argtypes = [H, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.SetWindowPos.restype = wintypes.BOOL
        u.ShowWindow.argtypes = [H, ctypes.c_int]
        u.GetWindowThreadProcessId.argtypes = [H, ctypes.POINTER(wintypes.DWORD)]
        u.GetWindowThreadProcessId.restype = wintypes.DWORD
        u.WindowFromPoint.argtypes = [wintypes.POINT]
        u.WindowFromPoint.restype = H
        u.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        u.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        u.SetFocus.argtypes = [H]
        u.SetFocus.restype = H
        u.GetFocus.restype = H
        u.GetClientRect.argtypes = [H, ctypes.POINTER(wintypes.RECT)]
        u.GetWindowRect.argtypes = [H, ctypes.POINTER(wintypes.RECT)]
        u.GetWindowTextW.argtypes = [H, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.argtypes = [H, wintypes.LPWSTR, ctypes.c_int]
        u.UpdateWindow.argtypes = [H]
        u.GetAsyncKeyState.restype = ctypes.c_short
        self._enum_t = ctypes.WINFUNCTYPE(wintypes.BOOL, H, wintypes.LPARAM)
        u.EnumWindows.argtypes = [self._enum_t, wintypes.LPARAM]
        get = getattr(u, "GetWindowLongPtrW", None) or u.GetWindowLongW
        setl = getattr(u, "SetWindowLongPtrW", None) or u.SetWindowLongW
        get.argtypes = [H, ctypes.c_int]
        get.restype = ctypes.c_ssize_t
        setl.argtypes = [H, ctypes.c_int, ctypes.c_ssize_t]
        setl.restype = ctypes.c_ssize_t
        self._get, self._set, self.u = get, setl, u
        self.ok = True

    # -- pesquisa ----------------------------------------------------------------
    def find_window(self, title: str) -> int:
        if not self.ok:
            return 0
        return self.u.FindWindowW(None, title) or 0

    def top_windows(self) -> list:
        """Todas as janelas de topo (hwnd, pid, título, classe, visível)."""
        if not self.ok:
            return []
        from ctypes import wintypes

        out: list = []
        u = self.u

        def cb(hwnd, _lp):
            try:
                pid = wintypes.DWORD()
                u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                t = ctypes.create_unicode_buffer(256)
                u.GetWindowTextW(hwnd, t, 256)
                c = ctypes.create_unicode_buffer(128)
                u.GetClassNameW(hwnd, c, 128)
                out.append(WinInfo(int(hwnd or 0), int(pid.value), t.value, c.value, bool(u.IsWindowVisible(hwnd))))
            except Exception:
                pass
            return True

        u.EnumWindows(self._enum_t(cb), 0)
        return out

    def find_scrcpy(self, title: str, pid: int = 0) -> "WinInfo | None":
        return pick_window(self.top_windows(), title, pid)

    def is_window(self, hwnd: int) -> bool:
        return bool(self.ok and hwnd and self.u.IsWindow(hwnd))

    def parent_of(self, hwnd: int) -> int:
        return int(self.u.GetParent(hwnd) or 0) if self.ok and hwnd else 0

    def client_size(self, hwnd: int) -> tuple[int, int]:
        from ctypes import wintypes

        r = wintypes.RECT()
        if not self.ok or not hwnd or not self.u.GetClientRect(hwnd, ctypes.byref(r)):
            return 0, 0
        return r.right - r.left, r.bottom - r.top

    def window_rect(self, hwnd: int) -> tuple[int, int, int, int]:
        from ctypes import wintypes

        r = wintypes.RECT()
        if not self.ok or not hwnd or not self.u.GetWindowRect(hwnd, ctypes.byref(r)):
            return 0, 0, 0, 0
        return r.left, r.top, r.right, r.bottom

    def pid_of(self, hwnd: int) -> int:
        from ctypes import wintypes

        pid = wintypes.DWORD()
        self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)

    def styles(self, hwnd: int) -> tuple[int, int]:
        return (self._get(hwnd, GWL_STYLE) & 0xFFFFFFFF, self._get(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF)

    def dpi_info(self, hwnd: int) -> str:
        """DPI e contexto de sensibilidade DPI de uma janela (só para o registo)."""
        try:
            u = self.u
            u.GetDpiForWindow.argtypes = [ctypes.c_void_p]
            dpi = u.GetDpiForWindow(hwnd)
            u.GetWindowDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            u.GetWindowDpiAwarenessContext.restype = ctypes.c_void_p
            u.GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            aw = u.GetAwarenessFromDpiAwarenessContext(u.GetWindowDpiAwarenessContext(hwnd))
            return "dpi=%s awareness=%s" % (dpi, {0: "unaware", 1: "system", 2: "per-monitor"}.get(aw, aw))
        except Exception as ex:  # Windows < 10 1607
            return "dpi=? (%s)" % ex

    def add_clipchildren(self, hwnd: int) -> None:
        """O anfitrião não deve pintar por cima da janela filha (evita cintilação)."""
        if self.ok and hwnd:
            self._set(hwnd, GWL_STYLE, self._get(hwnd, GWL_STYLE) | WS_CLIPCHILDREN)

    # -- incorporação ----------------------------------------------------------------
    def embed(self, child: int, parent: int, w: int, h: int, x: int = 0, y: int = 0) -> bool:
        """Torna `child` uma janela filha de `parent`, sem moldura, em (x, y) com w x h.

        Ordem recomendada pela Microsoft (SetParent, observações): o estilo WS_CHILD é posto ANTES do SetParent e o
        WS_POPUP retirado; na v0.2.0 o SetParent corria primeiro e a janela ficava num estado misto (popup com pai).
        Cada passo vai para o apkit.log."""
        if not self.ok:
            return False
        st0, ex0 = self.styles(child)
        log.info("embed: hwnd=%#x pai=%#x estilo=%#010x ex=%#010x | filha: %s | pai: %s", child, parent, st0, ex0,
                 self.dpi_info(child), self.dpi_info(parent))
        self.add_clipchildren(parent)
        self._set(child, GWL_STYLE, child_style(st0))
        self._set(child, GWL_EXSTYLE, child_exstyle(ex0))
        ctypes.windll.kernel32.SetLastError(0)
        prev = self.u.SetParent(child, parent)
        err = ctypes.windll.kernel32.GetLastError()
        got = self.parent_of(child)
        log.info("embed: SetParent devolveu %#x (erro %s); GetParent=%#x (esperado %#x)", int(prev or 0), err, got, parent)
        if got != parent:
            self.last_error = "SetParent falhou (erro %s)" % err
            self._set(child, GWL_STYLE, st0)  # devolve a janela ao estado original
            self._set(child, GWL_EXSTYLE, ex0)
            return False
        ok = bool(self.u.SetWindowPos(child, None, x, y, max(w, 1), max(h, 1),
                                      SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW))
        self.u.UpdateWindow(child)
        st1, ex1 = self.styles(child)
        log.info("embed: SetWindowPos(%d,%d %dx%d)=%s; estilo agora=%#010x ex=%#010x", x, y, w, h, ok, st1, ex1)
        return ok and bool(st1 & WS_CHILD)

    def resize(self, child: int, w: int, h: int, x: int = 0, y: int = 0) -> bool:
        if not self.ok or not child:
            return False
        return bool(self.u.SetWindowPos(child, None, x, y, max(w, 1), max(h, 1), SWP_NOZORDER | SWP_NOACTIVATE))

    def release(self, child: int) -> None:
        """Devolve a janela ao ambiente de trabalho (antes de fechar o anfitrião)."""
        if self.ok and child and self.is_window(child):
            st, ex = self.styles(child)
            self._set(child, GWL_STYLE, (st & ~WS_CHILD) | WS_POPUP)
            self.u.SetParent(child, None)

    def cursor_pos(self) -> tuple[int, int]:
        from ctypes import wintypes

        pt = wintypes.POINT()
        self.u.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    def window_at(self, x: int, y: int) -> int:
        from ctypes import wintypes

        return self.u.WindowFromPoint(wintypes.POINT(int(x), int(y))) or 0

    def button_state(self, vk: int) -> tuple[bool, bool]:
        """(carregado agora, carregado desde a última chamada)."""
        v = self.u.GetAsyncKeyState(vk)
        return bool(v & 0x8000), bool(v & 0x0001)

    def hide(self, child: int) -> None:
        if self.ok and child:
            self.u.ShowWindow(child, SW_HIDE)

    def focus(self, child: int) -> None:
        """Dá o foco do teclado à janela embebida (processos diferentes precisam de AttachThreadInput)."""
        if not self.ok or not child:
            return
        from ctypes import wintypes

        pid = wintypes.DWORD()
        t_child = self.u.GetWindowThreadProcessId(child, ctypes.byref(pid))
        t_me = ctypes.windll.kernel32.GetCurrentThreadId()
        self.u.AttachThreadInput(t_me, t_child, True)
        self.u.SetFocus(child)
        self.u.AttachThreadInput(t_me, t_child, False)

    def has_focus(self, child: int) -> bool:
        """O foco do teclado desta thread (ligada à do scrcpy) está na janela embebida?"""
        from ctypes import wintypes

        pid = wintypes.DWORD()
        t_child = self.u.GetWindowThreadProcessId(child, ctypes.byref(pid))
        t_me = ctypes.windll.kernel32.GetCurrentThreadId()
        self.u.AttachThreadInput(t_me, t_child, True)
        try:
            return int(self.u.GetFocus() or 0) == int(child)
        finally:
            self.u.AttachThreadInput(t_me, t_child, False)


def enable_mixed_dpi_hosting() -> None:
    """Windows 10 1803+: permite que a janela principal tenha filhas de outro processo com outro modo de DPI
    (o SetParent falhava/reescalava o scrcpy). Chamar antes de criar a janela principal."""
    if not IS_WIN:
        return
    try:
        f = ctypes.windll.user32.SetThreadDpiHostingBehavior
        f.argtypes = [ctypes.c_int]
        f.restype = ctypes.c_int
        prev = f(1)
        log.info("DPI_HOSTING_BEHAVIOR_MIXED activo (anterior=%s)", prev)
    except Exception as ex:  # Windows mais antigo
        log.info("SetThreadDpiHostingBehavior indisponível: %s", ex)


_job = None


def kill_on_exit(proc: subprocess.Popen) -> bool:
    """Põe o processo num Job Object que o termina se o APKit morrer (mesmo à força)."""
    global _job
    if not IS_WIN:
        return False
    try:
        k = ctypes.windll.kernel32

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32),
                        ("SchedulingClass", ctypes.c_uint32)]

        class IOC(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class EXT(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("Io", IOC), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k.CreateJobObjectW.restype = ctypes.c_void_p
        k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        if _job is None:
            _job = k.CreateJobObjectW(None, None)
            info = EXT()
            info.Basic.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            k.SetInformationJobObject(_job, 9, ctypes.byref(info), ctypes.sizeof(info))
        return bool(k.AssignProcessToJobObject(_job, int(proc._handle)))  # type: ignore[attr-defined]
    except Exception:
        return False
