"""Espelho do ecrã: scrcpy incluído no APKit e embebido numa área da janela."""
from __future__ import annotations

import os
import random
import subprocess
import threading
import time
from collections import deque

from . import embed, tools

SIZE_CHOICES = ["720", "1024", "1280", "1920", "0"]  # 0 = tamanho original
BITRATE_CHOICES = ["2M", "4M", "8M", "16M"]


def build_scrcpy_cmd(scrcpy: str, serial: str, title: str, opts: dict, width: int = 0, height: int = 0,
                     embedded: bool = True) -> list[str]:
    """Linha de comandos do scrcpy para as opções do APKit (função pura, testada)."""
    cmd = [scrcpy]
    if serial:
        cmd += ["-s", serial]
    cmd += ["--window-title", title]
    if embedded:
        cmd += ["--window-borderless", "--window-x", "0", "--window-y", "0"]
        if width > 0 and height > 0:
            cmd += ["--window-width", str(width), "--window-height", str(height)]
    ms = int(opts.get("mirror_max_size") or 0)
    if ms > 0:
        cmd += ["--max-size", str(ms)]
    br = str(opts.get("mirror_bitrate") or "")
    if br:
        cmd += ["--video-bit-rate", br]
    if opts.get("mirror_awake", True):
        cmd += ["--stay-awake"]
    if opts.get("mirror_screen_off", False):
        cmd += ["--turn-screen-off"]
    if opts.get("mirror_show_touches", False):
        cmd += ["--show-touches"]
    if not opts.get("mirror_audio", False):
        cmd += ["--no-audio"]
    if opts.get("right_click", "menu") == "menu":
        # o botão direito fica livre para o menu do APKit (o do meio continua a ser Início)
        cmd += ["--mouse-bind=-hsn"]
    if opts.get("always_on_top"):
        cmd += ["--always-on-top"]
    return cmd


class MirrorSession:
    """Uma sessão de espelho. Estados: starting -> embedded | floating -> exited.

    `host` é o tk.Frame onde a janela do scrcpy é colocada (só no Windows).
    Chamar `poll()` a cada ~200 ms a partir da thread da interface.
    """

    EMBED_TIMEOUT = 12.0

    def __init__(self, serial: str, adb_path: str | None, host, opts: dict) -> None:
        self.serial = serial
        self.adb_path = adb_path
        self.host = host
        self.opts = opts
        self.title = "APKit-mirror-%d-%04d" % (os.getpid(), random.randint(0, 9999))
        self.state = "idle"
        self.proc: subprocess.Popen | None = None
        self.hwnd = 0
        self.out: deque = deque(maxlen=60)
        self.t0 = 0.0
        self.win = embed.Win32()
        self.returncode: int | None = None

    # -- ciclo de vida ---------------------------------------------------------
    def start(self) -> None:
        scr = tools.find_tool("scrcpy", refresh=True)
        if not scr:
            raise FileNotFoundError("scrcpy")
        self.host.update_idletasks()
        w, h = max(self.host.winfo_width(), 1), max(self.host.winfo_height(), 1)
        embedded = self.win.ok
        cmd = build_scrcpy_cmd(scr, self.serial, self.title, self.opts, w, h, embedded)
        env = {"ADB": self.adb_path} if self.adb_path else None
        self.proc = tools.popen(cmd, env=env)
        embed.kill_on_exit(self.proc)
        self.t0 = time.time()
        self.state = "starting"
        threading.Thread(target=self._drain, daemon=True).start()

    def _drain(self) -> None:
        proc = self.proc
        try:
            for raw in iter(proc.stdout.readline, b""):  # type: ignore[union-attr]
                self.out.append(raw.decode("utf-8", "replace").rstrip())
        except Exception:
            pass

    @property
    def alive(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    def poll(self) -> str:
        """Actualiza e devolve o estado."""
        if self.state in ("idle", "exited"):
            return self.state
        if self.proc is not None and self.proc.poll() is not None:
            self.returncode = self.proc.returncode
            self.state = "exited"
            self.hwnd = 0
            return self.state
        if self.state == "starting":
            if not self.win.ok:
                if time.time() - self.t0 > 1.0:
                    self.state = "floating"  # fora do Windows a janela fica separada
            else:
                hwnd = self.win.find_window(self.title)
                if hwnd:
                    parent = self.host.winfo_id()
                    w, h = self.host.winfo_width(), self.host.winfo_height()
                    if self.win.embed(hwnd, parent, w, h):
                        self.hwnd = hwnd
                        self.state = "embedded"
                    else:
                        self.state = "floating"
                elif time.time() - self.t0 > self.EMBED_TIMEOUT:
                    self.state = "floating"  # a janela nunca apareceu: deixa o scrcpy como está
        elif self.state == "embedded" and not self.win.is_window(self.hwnd):
            self.state = "floating"
        return self.state

    def fit(self, w: int, h: int) -> None:
        if self.state == "embedded":
            self.win.resize(self.hwnd, w, h)

    def rehost(self, frame) -> bool:
        """Muda a janela do scrcpy para outro frame (ecrã inteiro)."""
        if self.state != "embedded":
            return False
        self.host = frame
        frame.update_idletasks()
        return self.win.embed(self.hwnd, frame.winfo_id(), frame.winfo_width(), frame.winfo_height())

    def focus(self) -> None:
        if self.state == "embedded":
            self.win.focus(self.hwnd)

    def stop(self) -> None:
        try:
            if self.alive:
                self.proc.terminate()  # type: ignore[union-attr]
                try:
                    self.proc.wait(timeout=3)  # type: ignore[union-attr]
                except subprocess.TimeoutExpired:
                    self.proc.kill()  # type: ignore[union-attr]
        except Exception:
            pass
        self.hwnd = 0
        self.state = "exited"

    def tail(self, n: int = 8) -> str:
        return "\n".join(list(self.out)[-n:])
