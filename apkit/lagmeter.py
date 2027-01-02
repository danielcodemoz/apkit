"""Medidor de atrasos do ciclo da interface (v0.2.5). Uma janela do scrcpy incorporada partilha a fila de entrada com o
Tk: se o Tk fica ocupado, o vídeo engasga. Mede-se de borla com o `_pump` (intervalo adaptativo)."""
from __future__ import annotations

import logging
import time

log = logging.getLogger("apkit")


class LagMeter:
    EXPECTED = 0.100
    BAD = 0.120  # atraso acima disto = engasgo visível

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.last = 0.0
        self.worst = 0.0
        self.count = 0
        self.samples = 0
        self.total = 0.0
        self.worst_page = ""
        self.log_every = 0.0

    def sample(self, active: bool, page: str = "", expected: float | None = None) -> float:
        """Regista um disparo do temporizador; devolve o atraso (s). Só conta com o ecrã aberto (`active`)."""
        now = self.clock()
        late = 0.0
        if self.last and active:
            late = max(now - self.last - (self.EXPECTED if expected is None else expected), 0.0)
            self.samples += 1
            self.total += late
            if late > self.BAD:
                self.count += 1
                if late > self.worst:
                    self.worst, self.worst_page = late, page
                if late > 0.25 and now - self.log_every > 5:
                    self.log_every = now
                    log.warning("interface ocupada %.0f ms na página «%s» com o ecrã aberto (engasga o vídeo)", late * 1000, page)
        self.last = now
        return late

    def summary(self) -> str:
        if not self.samples:
            return "sem medições (ecrã não esteve aberto)"
        return "atraso médio %.0f ms, pior %.0f ms (página «%s»), %d atrasos acima de %.0f ms em %d ciclos" % (
            self.total / self.samples * 1000, self.worst * 1000, self.worst_page or "-", self.count, self.BAD * 1000, self.samples)
