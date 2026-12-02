"""Ecrã inteiro do telemóvel (v0.2.5): o ecrã inteiro NATIVO do scrcpy (`-f`), no monitor onde está o APKit.

Na v0.2.4 a janela do scrcpy era mudada para uma janela do APKit que cobria o monitor e o resultado era um ecrã preto
(o vídeo não sobrevive a um segundo SetParent entre janelas de topo diferentes). Agora não se mexe na janela: o scrcpy
actual fecha-se e abre-se outro já em ecrã inteiro (o SDL trata das barras laterais pretas e da proporção); ao sair
volta a abrir-se o ecrã normal, incorporado na coluna, pelo caminho de sempre. Um botão discreto e Esc/F11 saem.

Estados: idle -> entering (à espera de o scrcpy anterior acabar) -> active -> idle. Tudo é injectado (testado sem Tk)."""
from __future__ import annotations

import logging
import time
from typing import Callable

log = logging.getLogger("apkit")

VK_ESCAPE = 0x1B
VK_F11 = 0x7A


class FullscreenController:
    WAIT_OLD = 3.0  # máx. segundos à espera de o scrcpy anterior terminar antes de abrir o de ecrã inteiro
    EARLY = 5.0  # se o de ecrã inteiro acaba com erro antes disto, é uma falha (avisa)

    def __init__(self, available: Callable[[], bool], stop_session: Callable[[], None], session_gone: Callable[[], bool],
                 launch: Callable[[tuple], bool], restore: Callable[[], None], monitor_rect: Callable[[], tuple],
                 make_pill: Callable, destroy_pill: Callable, notify: Callable[[str], None],
                 keys_down: Callable[[], bool] | None = None, lift_pill: Callable | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.available, self.stop_session, self.session_gone = available, stop_session, session_gone
        self.launch, self.restore, self.monitor_rect = launch, restore, monitor_rect
        self.make_pill, self.destroy_pill, self.notify = make_pill, destroy_pill, notify
        self.keys_down = keys_down or (lambda: False)
        self.lift_pill = lift_pill
        self.clock = clock
        self.state = "idle"
        self.pill = None
        self.rect = (0, 0, 0, 0)
        self.last_error = ""
        self.last_exit = -10.0
        self.debounce = 0.5  # F11 sai pelo sondeio e chegaria outra vez como evento do Tk: não voltar a entrar logo a seguir
        self._t_enter = 0.0
        self._t_active = 0.0
        self._t_lift = 0.0
        self._keys_prev = False

    @property
    def active(self) -> bool:
        return self.state in ("entering", "active")

    def toggle(self) -> bool:
        return self.exit() if self.active else self.enter()

    def enter(self) -> bool:
        if self.state != "idle" or self.clock() - self.last_exit < self.debounce:
            return False
        if not self.available():
            self.notify("unavailable")
            return False
        try:
            self.rect = tuple(self.monitor_rect())
        except Exception as ex:
            return self._fail("não consegui medir o monitor: %s" % ex, restore=False)
        self.state = "entering"
        self._t_enter = self.clock()
        self.last_error = ""
        try:
            self.stop_session()  # o ecrã normal fecha-se (a coluna mostra «ecrã inteiro activo» até voltar)
        except Exception:
            log.exception("fullscreen: parar o ecrã normal")
        self._keys_prev = self.keys_down()  # o clique/tecla que abriu não conta como «sair»
        self.poll()  # se o anterior já acabou, abre já
        return True

    def exit(self) -> bool:
        if not self.active:
            return False
        self._finish(restore=True)
        return True

    def abort(self) -> None:
        """O APKit fecha ou o utilizador parou o ecrã: sem reabrir nada."""
        if self.state != "idle":
            self._finish(restore=False)

    def session_ended(self, failed: bool) -> None:
        """O scrcpy de ecrã inteiro terminou sozinho (janela fechada, telemóvel desligado, erro)."""
        if self.state == "active":
            early = self.clock() - self._t_active < self.EARLY
            self._finish(restore=True)
            if failed and early:
                self.last_error = "o scrcpy fechou ao abrir o ecrã inteiro"
                self.notify("failed")
        elif self.state == "entering":
            self._fail("o scrcpy de ecrã inteiro não arrancou", restore=True)

    def poll(self) -> None:
        """Chamado a ~12 Hz enquanto activo (Esc / F11: o teclado fica com a janela do scrcpy, não com o Tk)."""
        if self.state == "entering":
            if self.session_gone() or self.clock() - self._t_enter > self.WAIT_OLD:
                self._open()
            return
        if self.state != "active":
            return
        down = bool(self.keys_down())
        if down and not self._keys_prev:
            self.exit()
            return
        self._keys_prev = down
        now = self.clock()
        if self.pill is not None and self.lift_pill and now - self._t_lift > 0.5:
            self._t_lift = now  # o botão tem de ficar por cima do ecrã inteiro
            try:
                self.lift_pill(self.pill)
            except Exception:
                pass

    # -- interno ------------------------------------------------------------------
    def _open(self) -> None:
        try:
            ok = bool(self.launch(self.rect))
        except Exception as ex:
            ok, self.last_error = False, str(ex)
        if not ok:
            self._fail(self.last_error or "não consegui abrir o scrcpy em ecrã inteiro", restore=True)
            return
        try:
            self.pill = self.make_pill(self.rect)
        except Exception:
            log.exception("fullscreen: botão de sair")
            self.pill = None
        self._t_active = self.clock()
        self._keys_prev = self.keys_down()
        self.state = "active"

    def _finish(self, restore: bool) -> None:
        self.state = "idle"
        self.last_exit = self.clock()
        p, self.pill = self.pill, None
        if p is not None:
            try:
                self.destroy_pill(p)
            except Exception:
                pass
        try:
            self.stop_session()
        except Exception:
            log.exception("fullscreen: parar o scrcpy")
        if restore:
            try:
                self.restore()
            except Exception:
                log.exception("fullscreen: voltar ao ecrã normal")

    def _fail(self, why: str, restore: bool) -> bool:
        log.warning("ecrã inteiro: %s", why)
        self.last_error = why
        self._finish(restore=restore)
        self.notify("failed")
        return False
