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
GWLP_HWNDPARENT = -8
WS_EX_TOOLWINDOW = 0x00000080
HWND_TOP = 0
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SW_SHOWNA = 8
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

        u = ctypes.WinDLL("user32", use_last_error=True)  # GetLastError fiável (ctypes.get_last_error)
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
        u.GetAncestor.argtypes = [H, wintypes.UINT]
        u.GetAncestor.restype = H
        u.ClientToScreen.argtypes = [H, ctypes.POINTER(wintypes.POINT)]
        u.ScreenToClient.argtypes = [H, ctypes.POINTER(wintypes.POINT)]
        u.IsIconic.argtypes = [H]
        u.IsIconic.restype = wintypes.BOOL
        u.IsWindowEnabled.argtypes = [H]
        u.MoveWindow.argtypes = [H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
        u.MoveWindow.restype = wintypes.BOOL
        u.GetForegroundWindow.restype = H
        u.GetWindow.argtypes = [H, wintypes.UINT]
        u.GetWindow.restype = H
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

    def clip_ancestors(self, hwnd: int) -> int:
        """WS_CLIPCHILDREN em todos os ascendentes do frame do ecrã (até à janela de topo): quando o Tk repinta a página ou
        o tema, não pinta por cima da janela do scrcpy (ficava um rectângulo em branco). Devolve quantos tocou."""
        n = 0
        p = self.parent_of(hwnd) if self.ok and hwnd else 0
        while p and n < 16:
            self.add_clipchildren(p)
            n += 1
            p = self.parent_of(p)
        return n

    # -- erros e diagnóstico -------------------------------------------------------
    @staticmethod
    def err() -> int:
        """Último erro Win32 da thread (só fiável com WinDLL(use_last_error=True))."""
        return ctypes.get_last_error() if IS_WIN else 0

    @staticmethod
    def err_text(code: int) -> str:
        if not IS_WIN or not code:
            return str(code)
        try:
            return "%d (%s)" % (code, ctypes.FormatError(code).strip())
        except Exception:
            return str(code)

    def snapshot(self, hwnd: int) -> str:
        """Estado de uma janela numa linha (para o registo/diagnóstico)."""
        if not self.ok or not hwnd:
            return "hwnd=0"
        if not self.is_window(hwnd):
            return "hwnd=%#x (já não existe)" % hwnd
        st, ex = self.styles(hwnd)
        l, t, r, b = self.window_rect(hwnd)
        return "hwnd=%#x pai=%#x dono=%#x estilo=%#010x ex=%#010x visível=%s ret=(%d,%d,%d,%d) %s" % (
            hwnd, self.parent_of(hwnd), self.owner_of(hwnd), st, ex, bool(self.u.IsWindowVisible(hwnd)), l, t, r, b,
            self.dpi_info(hwnd))

    # -- geometria no ecrã ---------------------------------------------------------
    def root_of(self, hwnd: int) -> int:
        """A janela de topo (GA_ROOT) que contém `hwnd`: o HWND do Tk (winfo_id) é um filho do «wrapper» real."""
        return int(self.u.GetAncestor(hwnd, 2) or 0) if self.ok and hwnd else 0

    def owner_of(self, hwnd: int) -> int:
        return int(self.u.GetWindow(hwnd, 4) or 0) if self.ok and hwnd and hasattr(self.u, "GetWindow") else 0

    def client_origin(self, hwnd: int) -> tuple[int, int]:
        """Canto superior esquerdo da área cliente de `hwnd` em coordenadas de ecrã (píxeis físicos)."""
        from ctypes import wintypes

        pt = wintypes.POINT(0, 0)
        if self.ok and hwnd and self.u.ClientToScreen(hwnd, ctypes.byref(pt)):
            return pt.x, pt.y
        return 0, 0

    def screen_to_client(self, hwnd: int, x: int, y: int) -> tuple[int, int]:
        from ctypes import wintypes

        pt = wintypes.POINT(int(x), int(y))
        if self.ok and hwnd and self.u.ScreenToClient(hwnd, ctypes.byref(pt)):
            return pt.x, pt.y
        return x, y

    def is_iconic(self, hwnd: int) -> bool:
        return bool(self.ok and hwnd and self.u.IsIconic(hwnd))

    def is_visible(self, hwnd: int) -> bool:
        return bool(self.ok and hwnd and self.u.IsWindowVisible(hwnd))

    # -- método 1/2: SetParent -------------------------------------------------------
    def to_child(self, child: int, parent: int, x: int, y: int, w: int, h: int, top: bool = False) -> tuple[bool, str]:
        """Torna `child` filha de `parent`: estilo WS_CHILD ANTES do SetParent (recomendação da Microsoft),
        SetParent, verificação do pai e SetWindowPos. Devolve (ok, motivo). Todos os erros Win32 reais vão no motivo."""
        if not self.ok:
            return False, "sem Win32"
        st0, ex0 = self.styles(child)
        self.add_clipchildren(parent)
        ctypes.set_last_error(0)
        self._set(child, GWL_STYLE, child_style(st0))
        e1 = self.err()
        self._set(child, GWL_EXSTYLE, child_exstyle(ex0))
        ctypes.set_last_error(0)
        prev = self.u.SetParent(child, parent)
        e2 = self.err()
        got = self.parent_of(child)
        log.info("SetParent(%#x -> %#x): devolveu %#x, erro %s; GetParent=%#x; SetWindowLong erro %s", child, parent,
                 int(prev or 0), self.err_text(e2), got, self.err_text(e1))
        if got != parent:
            return False, "SetParent não ficou (GetParent=%#x, erro %s)" % (got, self.err_text(e2))
        flags = SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW | (0 if top else SWP_NOZORDER)
        ctypes.set_last_error(0)
        ok = bool(self.u.SetWindowPos(child, HWND_TOP if top else None, x, y, max(w, 1), max(h, 1), flags))
        e3 = self.err()
        if not ok:
            log.warning("SetWindowPos falhou (erro %s); a tentar MoveWindow", self.err_text(e3))
            ctypes.set_last_error(0)
            ok = bool(self.u.MoveWindow(child, x, y, max(w, 1), max(h, 1), True))
            e3 = self.err()
            self.u.ShowWindow(child, SW_SHOWNA)
            if not ok:
                return False, "SetWindowPos/MoveWindow recusado (erro %s)" % self.err_text(e3)
        self.u.UpdateWindow(child)
        return True, ""

    def child_ok(self, child: int, parent: int, w: int, h: int) -> tuple[bool, str]:
        """O scrcpy/SDL pode repor o estilo depois: confirma que a janela AINDA é filha do `parent`, visível e com o tamanho."""
        if not self.is_window(child):
            return False, "a janela desapareceu"
        st, _ = self.styles(child)
        gp = self.parent_of(child)
        if gp != parent:
            return False, "o pai mudou para %#x" % gp
        if not (st & WS_CHILD):
            return False, "o estilo WS_CHILD foi retirado (estilo=%#010x)" % st
        if not self.is_visible(child):
            return False, "a janela ficou invisível"
        return True, ""

    def embed(self, child: int, parent: int, w: int, h: int, x: int = 0, y: int = 0) -> bool:
        """Compatibilidade: SetParent para um frame. Regista o motivo em `last_error`."""
        ok, why = self.to_child(child, parent, x, y, w, h)
        self.last_error = why
        return ok

    def move(self, child: int, x: int, y: int, w: int, h: int, top: bool = False) -> bool:
        if not self.ok or not child:
            return False
        flags = SWP_NOACTIVATE | (0 if top else SWP_NOZORDER)
        return bool(self.u.SetWindowPos(child, HWND_TOP if top else None, x, y, max(w, 1), max(h, 1), flags))

    def resize(self, child: int, w: int, h: int, x: int = 0, y: int = 0) -> bool:
        return self.move(child, x, y, w, h)

    def restore(self, child: int, st0: int, ex0: int) -> None:
        """Devolve a janela ao estado de janela de topo original (depois de um método ter falhado)."""
        if self.ok and child and self.is_window(child):
            self.u.ShowWindow(child, SW_HIDE)
            self._set(child, GWL_STYLE, st0)
            self._set(child, GWL_EXSTYLE, ex0)
            ctypes.set_last_error(0)
            self.u.SetParent(child, None)
            self._set(child, GWLP_HWNDPARENT, 0)
            self.u.SetWindowPos(child, None, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)

    # -- método 3: sobreposição (sem SetParent) ---------------------------------------
    def to_overlay(self, child: int, owner: int, x: int, y: int, w: int, h: int) -> tuple[bool, str]:
        """A janela do scrcpy continua a ser uma janela de topo, mas sem moldura, sem botão na barra de tarefas, com o
        APKit como DONO (fica sempre por cima dele, esconde-se ao minimizar) e posta exactamente em (x, y, w, h) do ecrã."""
        if not self.ok:
            return False, "sem Win32"
        st0, ex0 = self.styles(child)
        bad = WS_CAPTION | WS_THICKFRAME | WS_BORDER | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_CHILD
        self.u.ShowWindow(child, SW_HIDE)
        ctypes.set_last_error(0)
        self._set(child, GWL_STYLE, ((st0 & ~bad) | WS_POPUP) & 0xFFFFFFFF)
        self._set(child, GWL_EXSTYLE, (((ex0 & ~(WS_EX_APPWINDOW | WS_EX_WINDOWEDGE | WS_EX_CLIENTEDGE | WS_EX_DLGMODALFRAME
                                                 | WS_EX_STATICEDGE)) | WS_EX_TOOLWINDOW) & 0xFFFFFFFF))
        ctypes.set_last_error(0)
        self._set(child, GWLP_HWNDPARENT, owner)  # GWLP_HWNDPARENT numa janela de topo = definir o DONO
        e = self.err()
        got = self.owner_of(child)
        log.info("overlay: dono pretendido %#x, actual %#x (erro %s)", owner, got, self.err_text(e))
        ctypes.set_last_error(0)
        ok = bool(self.u.SetWindowPos(child, HWND_TOP, x, y, max(w, 1), max(h, 1),
                                      SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW))
        e2 = self.err()
        if not ok:
            return False, "SetWindowPos recusado (erro %s)" % self.err_text(e2)
        self.u.ShowWindow(child, SW_SHOWNA)
        if got != owner:
            log.warning("overlay: o dono não ficou definido; a janela segue o APKit mas pode ficar atrás dele")
        return True, ""

    def overlay_ok(self, child: int) -> tuple[bool, str]:
        if not self.is_window(child):
            return False, "a janela desapareceu"
        st, _ = self.styles(child)
        if st & (WS_CAPTION | WS_THICKFRAME):
            return False, "a moldura voltou (estilo=%#010x)" % st
        return True, ""

    def show(self, child: int, visible: bool) -> None:
        if self.ok and child and self.is_window(child):
            self.u.ShowWindow(child, SW_SHOWNA if visible else SW_HIDE)

    def set_owner(self, child: int, owner: int) -> None:
        if self.ok and child:
            self._set(child, GWLP_HWNDPARENT, owner)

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

    def redraw(self, hwnd: int) -> bool:
        """Obriga a janela (e as filhas) a repintar-se já. O SDL só apresenta imagem quando há um vídeo novo: um ecrã parado
        ficaria em branco depois de o anfitrião ter pintado por cima; o WM_PAINT faz o scrcpy desenhar de novo."""
        if not (self.ok and hwnd and self.is_window(hwnd)):
            return False
        try:
            RDW = 0x0001 | 0x0004 | 0x0080 | 0x0100  # INVALIDATE | INTERNALPAINT | ALLCHILDREN | UPDATENOW
            self.u.RedrawWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
            return bool(self.u.RedrawWindow(hwnd, None, None, RDW))
        except Exception:
            return False

    def key_down(self, vk: int) -> bool:
        """A tecla está carregada neste momento (para Esc/F11 no ecrã inteiro: o SDL fica com o teclado)."""
        return bool(self.ok and (self.u.GetAsyncKeyState(vk) & 0x8000))

    def monitor_rect(self, hwnd: int) -> tuple[int, int, int, int] | None:
        """(x, y, largura, altura) do monitor inteiro onde está a janela, em píxeis físicos (None se não souber)."""
        if not (self.ok and hwnd):
            return None
        try:
            from ctypes import wintypes

            u = self.u
            u.MonitorFromWindow.restype = ctypes.c_void_p
            u.MonitorFromWindow.argtypes = [ctypes.c_void_p, wintypes.DWORD]
            mon = u.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST

            class MI(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                            ("dwFlags", wintypes.DWORD)]

            mi = MI()
            mi.cbSize = ctypes.sizeof(MI)
            u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MI)]
            if mon and u.GetMonitorInfoW(mon, ctypes.byref(mi)):
                r = mi.rcMonitor
                return r.left, r.top, r.right - r.left, r.bottom - r.top
        except Exception:
            pass
        return None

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
