"""Ecrã inteiro do telemóvel: janela própria do APKit, sem moldura, a cobrir o monitor onde está o APKit, para onde o scrcpy
é mudado (rehost); ao sair, volta à coluna. A máquina de estados é independente do Tk (testada com objectos falsos).

Estados: idle -> entering -> active -> exiting -> idle. Qualquer falha ao entrar volta a idle com a coluna intacta."""
from __future__ import annotations

import logging
import time
from typing import Callable

log = logging.getLogger("apkit")

VK_ESCAPE = 0x1B
VK_F11 = 0x7A


class FullscreenController:
    def __init__(self, get_session: Callable, get_column_host: Callable, monitor_rect: Callable, make_window: Callable,
                 destroy_window: Callable, notify: Callable[[str], None], keys_down: Callable[[], bool] | None = None) -> None:
        self.get_session = get_session
        self.get_column_host = get_column_host
        self.monitor_rect = monitor_rect
        self.make_window = make_window
        self.destroy_window = destroy_window
        self.notify = notify
        self.keys_down = keys_down or (lambda: False)
        self.state = "idle"
        self.win = None  # o que `make_window` devolveu (janela + frame)
        self._keys_prev = False
        self.last_error = ""
        self.last_exit = 0.0
        self.debounce = 0.5  # a mesma tecla (F11) sai pelo sondeio e chegaria outra vez como evento do Tk: não voltar a entrar

    @property
    def active(self) -> bool:
        return self.state in ("entering", "active", "exiting")

    def toggle(self) -> bool:
        if self.state == "active":
            return self.exit()
        return self.enter()

    def enter(self) -> bool:
        if self.state != "idle" or time.monotonic() - self.last_exit < self.debounce:
            return False
        s = self.get_session()
        if not (s and s.state == "embedded") or s.method == "capture":
            self.notify("unavailable")
            return False
        self.state = "entering"
        self.last_error = ""
        try:
            rect = self.monitor_rect()
            self.win = self.make_window(rect)
        except Exception as ex:
            return self._fail("não consegui criar a janela de ecrã inteiro: %s" % ex)
        try:
            ok = bool(s.rehost(self.win.frame))
        except Exception as ex:
            ok, self.last_error = False, str(ex)
        if not ok:
            self._restore_column(s)
            return self._fail(self.last_error or "o scrcpy não aceitou a nova janela")
        try:
            s.fit(self.win.frame.winfo_width(), self.win.frame.winfo_height())
        except Exception:
            log.exception("fullscreen fit")
        self._keys_prev = self.keys_down()  # a tecla que abriu (clique) não conta
        self.state = "active"
        return True

    def exit(self) -> bool:
        if self.state != "active":
            return False
        self.state = "exiting"
        s = self.get_session()
        if s is not None:
            self._restore_column(s)
        self._close()
        self.state = "idle"
        self.last_exit = time.monotonic()
        if s is not None:
            try:
                s.refresh()
            except Exception:
                log.exception("fullscreen refresh")
        return True

    def abort(self) -> None:
        """A sessão acabou (ou o APKit fecha): destrói a janela sem mexer no scrcpy."""
        if self.win is not None:
            self._close()
        self.state = "idle"
        self.last_exit = time.monotonic()

    def poll(self) -> None:
        """Chamado a ~12 Hz enquanto activo: Esc / F11 (o teclado fica com a janela do scrcpy, não com o Tk)."""
        if self.state != "active":
            return
        down = bool(self.keys_down())
        if down and not self._keys_prev:
            self.exit()
            return
        self._keys_prev = down
        s = self.get_session()
        if s is None or s.state != "embedded":  # a sessão morreu durante o ecrã inteiro
            self.abort()

    # -- interno ------------------------------------------------------------------
    def _restore_column(self, s) -> None:
        try:
            s.rehost(self.get_column_host())
        except Exception:
            log.exception("fullscreen: voltar à coluna")

    def _close(self) -> None:
        w, self.win = self.win, None
        if w is not None:
            try:
                self.destroy_window(w)
            except Exception:
                pass

    def _fail(self, why: str) -> bool:
        log.warning("ecrã inteiro: %s", why)
        self.last_error = why
        self._close()
        self.state = "idle"
        self.notify("failed")
        return False
