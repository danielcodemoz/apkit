"""Macros de toque: guião de passos (tap/swipe/key/text/wait/launch) e gravação a partir de getevent.

Formato de texto (uma linha por passo; # é comentário):
    tap 360 800
    swipe 360 1200 360 400 300
    key back            (back, home, recents, enter, vol_up, ...)
    text olá            (escreve no campo em foco; só ASCII é fiável)
    wait 1.5
    launch com.exemplo.app
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass

from . import tools


@dataclass
class Step:
    op: str
    args: tuple = ()

    def to_line(self) -> str:
        if self.op == "wait":
            return "wait %.2f" % self.args[0]
        if self.op in ("tap", "swipe"):
            return "%s %s" % (self.op, " ".join(str(int(a)) for a in self.args))
        return "%s %s" % (self.op, " ".join(str(a) for a in self.args))


def parse_macro(text: str) -> tuple[list[Step], list[str]]:
    """-> (passos, erros 'linha N: ...')."""
    steps: list[Step] = []
    errs: list[str] = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        op, _, rest = line.partition(" ")
        op = op.lower()
        parts = rest.split()
        try:
            if op == "tap" and len(parts) == 2:
                steps.append(Step("tap", (int(parts[0]), int(parts[1]))))
            elif op == "swipe" and len(parts) in (4, 5):
                v = [int(p) for p in parts]
                if len(v) == 4:
                    v.append(300)
                steps.append(Step("swipe", tuple(v)))
            elif op == "key" and len(parts) == 1:
                steps.append(Step("key", (parts[0],)))
            elif op == "text" and rest.strip():
                steps.append(Step("text", (rest.strip(),)))
            elif op == "wait" and len(parts) == 1:
                steps.append(Step("wait", (max(0.0, min(float(parts[0]), 300.0)),)))
            elif op == "launch" and len(parts) == 1:
                steps.append(Step("launch", (parts[0],)))
            else:
                errs.append("linha %d: %s" % (n, raw.strip()))
        except ValueError:
            errs.append("linha %d: %s" % (n, raw.strip()))
    return steps, errs


def format_macro(steps: list[Step]) -> str:
    return "\n".join(s.to_line() for s in steps) + ("\n" if steps else "")


def run_macro(adb, steps: list[Step], stop: threading.Event, on_step=None) -> tuple[bool, str]:
    """Executa os passos. Devolve (ok, mensagem). `stop` interrompe."""
    for i, s in enumerate(steps):
        if stop.is_set():
            return False, "stopped"
        if on_step:
            on_step(i, s)
        ok = True
        if s.op == "tap":
            ok = adb.tap(*s.args)
        elif s.op == "swipe":
            ok = adb.swipe(*s.args)
        elif s.op == "key":
            ok = adb.key(s.args[0])
        elif s.op == "text":
            ok = adb.text(s.args[0])
        elif s.op == "launch":
            ok = adb.launch(s.args[0])[0]
        elif s.op == "wait":
            end = time.time() + s.args[0]
            while time.time() < end and not stop.is_set():
                time.sleep(0.05)
        if not ok:
            return False, "falhou no passo %d: %s" % (i + 1, s.to_line())
    return True, ""


# ---------------------------------------------------------------------------
# gravação de toques via `getevent -lt` (melhor esforço: um dedo, toques e deslizes)
# ---------------------------------------------------------------------------
_EV = re.compile(r"\[\s*(?P<t>\d+\.\d+)\]\s+\S+:\s+(?P<type>EV_\w+)\s+(?P<code>\w+)\s+(?P<val>\w+)")
_MAX = re.compile(r"ABS_MT_POSITION_([XY])\s*:.*?max\s+(\d+)")


def parse_getevent_max(text: str) -> tuple[int, int] | None:
    mx = my = 0
    for m in _MAX.finditer(text):
        if m.group(1) == "X":
            mx = int(m.group(2))
        else:
            my = int(m.group(2))
    return (mx, my) if mx and my else None


def steps_from_getevent(text: str, maxes: tuple[int, int], screen: tuple[int, int]) -> list[Step]:
    """Converte a saída de `getevent -lt` em passos (tap/swipe/wait)."""
    sx = screen[0] / max(maxes[0], 1)
    sy = screen[1] / max(maxes[1], 1)
    steps: list[Step] = []
    x = y = None
    start: list | None = None
    last_end = None
    for line in text.splitlines():
        m = _EV.search(line)
        if not m:
            continue
        t = float(m.group("t"))
        code, val = m.group("code"), m.group("val")
        if code == "ABS_MT_POSITION_X":
            x = int(val, 16)
            if start and start[1] is None:
                start[1] = x
        elif code == "ABS_MT_POSITION_Y":
            y = int(val, 16)
            if start and start[2] is None:
                start[2] = y
        elif code == "BTN_TOUCH" and val.upper() == "DOWN":
            start = [t, x, y]
        elif code == "BTN_TOUCH" and val.upper() == "UP" and start:
            t0, x0, y0 = start
            start = None
            if x0 is None or y0 is None or x is None or y is None:
                x = y = None
                continue
            x_end, y_end = x, y
            x = y = None
            dur = max(int((t - t0) * 1000), 50)
            ax, ay, bx, by = int(x0 * sx), int(y0 * sy), int(x_end * sx), int(y_end * sy)
            if last_end is not None and t0 - last_end > 0.15:
                steps.append(Step("wait", (round(t0 - last_end, 2),)))
            last_end = t
            if abs(ax - bx) < 25 and abs(ay - by) < 25 and dur < 450:
                steps.append(Step("tap", (ax, ay)))
            else:
                steps.append(Step("swipe", (ax, ay, bx, by, dur)))
    return steps


class TouchRecorder:
    """Corre `adb shell getevent -lt` até `stop()`."""

    def __init__(self, adb, screen: tuple[int, int]) -> None:
        self.adb = adb
        self.screen = screen
        self.lines: list[str] = []
        self.proc = None
        r = adb.shell("getevent", "-pl", timeout=10)
        self.maxes = parse_getevent_max(r.out) or screen

    def start(self) -> None:
        cmd = [self.adb.path or "adb"]
        if self.adb.serial:
            cmd += ["-s", self.adb.serial]
        cmd += ["shell", "getevent", "-lt"]
        self.proc = tools.popen(cmd)

        def rd():
            try:
                for raw in iter(self.proc.stdout.readline, b""):
                    self.lines.append(raw.decode("utf-8", "replace").rstrip())
            except Exception:
                pass

        threading.Thread(target=rd, daemon=True).start()

    def stop(self) -> list[Step]:
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
        except Exception:
            pass
        time.sleep(0.2)
        return steps_from_getevent("\n".join(self.lines), self.maxes, self.screen)
