"""Win32: meter a janela do scrcpy dentro de um frame do Tk (SetParent) e fechá-la com a app.

Fora do Windows tudo isto é um no-op (as funções devolvem 0/False) para o código
poder ser importado e testado em Linux.
"""
from __future__ import annotations

import ctypes
import os
import subprocess

IS_WIN = os.name == "nt"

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


class Win32:
    """Pequeno invólucro de user32 com assinaturas correctas (HWND de 64 bits)."""

    def __init__(self) -> None:
        self.ok = False
        if not IS_WIN:
            return
        from ctypes import wintypes

        u = ctypes.windll.user32
        H = ctypes.c_void_p
        u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        u.FindWindowW.restype = H
        u.SetParent.argtypes = [H, H]
        u.SetParent.restype = H
        u.IsWindow.argtypes = [H]
        u.IsWindow.restype = wintypes.BOOL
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
        get = getattr(u, "GetWindowLongPtrW", None) or u.GetWindowLongW
        setl = getattr(u, "SetWindowLongPtrW", None) or u.SetWindowLongW
        get.argtypes = [H, ctypes.c_int]
        get.restype = ctypes.c_ssize_t
        setl.argtypes = [H, ctypes.c_int, ctypes.c_ssize_t]
        setl.restype = ctypes.c_ssize_t
        self._get, self._set, self.u = get, setl, u
        self.ok = True

    def find_window(self, title: str) -> int:
        if not self.ok:
            return 0
        return self.u.FindWindowW(None, title) or 0

    def is_window(self, hwnd: int) -> bool:
        return bool(self.ok and hwnd and self.u.IsWindow(hwnd))

    def embed(self, child: int, parent: int, w: int, h: int) -> bool:
        """Torna `child` uma janela filha de `parent`, sem moldura, a ocupar w x h."""
        if not self.ok:
            return False
        self.u.SetParent(child, parent)
        self._set(child, GWL_STYLE, child_style(self._get(child, GWL_STYLE)))
        self._set(child, GWL_EXSTYLE, child_exstyle(self._get(child, GWL_EXSTYLE)))
        return bool(self.u.SetWindowPos(child, None, 0, 0, max(w, 1), max(h, 1),
                                        SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW))

    def resize(self, child: int, w: int, h: int) -> bool:
        if not self.ok or not child:
            return False
        return bool(self.u.SetWindowPos(child, None, 0, 0, max(w, 1), max(h, 1), SWP_NOZORDER | SWP_NOACTIVATE))

    def cursor_pos(self) -> tuple[int, int]:
        from ctypes import wintypes

        pt = wintypes.POINT()
        self.u.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    def window_at(self, x: int, y: int) -> int:
        from ctypes import wintypes

        return self.u.WindowFromPoint(wintypes.POINT(int(x), int(y))) or 0

    def right_button_down(self) -> bool:
        self.u.GetAsyncKeyState.restype = ctypes.c_short
        return bool(self.u.GetAsyncKeyState(0x02) & 0x8000)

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
