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


def _major(version: str) -> int:
    try:
        return int(version.split(".")[0])
    except (ValueError, IndexError):
        return 0


def build_scrcpy_cmd(scrcpy: str, serial: str, title: str, opts: dict, width: int = 0, height: int = 0,
                     embedded: bool = False, version: str = "") -> list[str]:
    """Linha de comandos do scrcpy (função pura, testada). O modo normal (janela própria) usa só as
    opções já provadas na v0.1 (formas curtas, aceites por todas as versões do scrcpy)."""
    cmd = [scrcpy]
    if serial:
        cmd += ["-s", serial]
    cmd += ["--window-title", title]
    if embedded:  # experimental
        cmd += ["--window-borderless", "--window-x", "0", "--window-y", "0"]
        if width > 0 and height > 0:
            cmd += ["--window-width", str(width), "--window-height", str(height)]
    ms = int(opts.get("mirror_max_size") or 0)
    if ms > 0:
        cmd += ["-m", str(ms)]
    br = str(opts.get("mirror_bitrate") or "")
    if br and br != "8M":  # 8M já é a predefinição do scrcpy
        cmd += ["-b", br]
    if opts.get("mirror_awake", True):
        cmd += ["-w"]
    if opts.get("mirror_screen_off", False):
        cmd += ["-S"]
    if opts.get("mirror_show_touches", False):
        cmd += ["-t"]
    if not opts.get("mirror_audio", False) and _major(version) >= 2:
        cmd += ["--no-audio"]
    if embedded and opts.get("right_click", "menu") == "menu" and _major(version) >= 3:
        cmd += ["--mouse-bind=-hsn"]  # o botão direito fica livre para o menu do APKit
    if opts.get("always_on_top"):
        cmd += ["--always-on-top"]
    return cmd


class MirrorSession:
    """Uma sessão de espelho.

    Modo `window` (por omissão, o caminho da v0.1): o scrcpy abre a sua própria janela.
      Estados: starting -> window -> exited
    Modo `embedded` (experimental): a janela é colocada dentro do `host` com SetParent.
      Estados: starting -> embedded | window (falhou: reabre em janela normal) -> exited
    Chamar `poll()` de vez em quando (≈250 ms) a partir da thread da interface.
    """

    EMBED_TIMEOUT = 5.0
    WINDOW_OK_AFTER = 1.5

    def __init__(self, serial: str, adb_path: str | None, host, opts: dict, mode: str = "window",
                 log_path=None, title: str = "") -> None:
        self.serial = serial
        self.adb_path = adb_path
        self.host = host
        self.opts = opts
        self.mode = mode
        self.title = title or ("APKit-mirror-%d-%04d" % (os.getpid(), random.randint(0, 9999)))
        self.state = "idle"
        self.proc: subprocess.Popen | None = None
        self.hwnd = 0
        self.out: deque = deque(maxlen=60)
        self.t0 = 0.0
        self.win = embed.Win32()
        self.returncode: int | None = None
        self.fell_back = False  # a incorporação falhou e o espelho passou para a janela normal
        self.cmd: list[str] = []
        self.log_path = log_path
        self._logf = None
        self.version = ""

    # -- ciclo de vida ---------------------------------------------------------
    def _launch(self, embedded: bool) -> None:
        scr = tools.find_tool("scrcpy", refresh=True)
        if not scr:
            raise FileNotFoundError("scrcpy")
        self.version = tools.scrcpy_version()
        w = h = 0
        if embedded:
            self.host.update_idletasks()
            w, h = max(self.host.winfo_width(), 1), max(self.host.winfo_height(), 1)
        self.cmd = build_scrcpy_cmd(scr, self.serial, self.title, self.opts, w, h, embedded, self.version)
        env = {"ADB": self.adb_path} if self.adb_path else None
        self._open_log()
        self._log("%s scrcpy %s modo=%s\n$ %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), self.version or "?",
                                                   "embedded" if embedded else "window", " ".join(self.cmd)))
        self.proc = tools.popen(self.cmd, env=env)
        if embedded:
            embed.kill_on_exit(self.proc)
        self.t0 = time.time()
        self.state = "starting"
        threading.Thread(target=self._drain, args=(self.proc,), daemon=True).start()

    def start(self) -> None:
        self.out.clear()
        self._launch(embedded=(self.mode == "embedded" and self.win.ok))
        if self.mode == "embedded" and not self.win.ok:
            self.fell_back = True

    def _open_log(self) -> None:
        if self.log_path and self._logf is None:
            try:
                self._logf = open(self.log_path, "w", encoding="utf-8")
            except OSError:
                self._logf = None

    def _log(self, line: str) -> None:
        if self._logf:
            try:
                self._logf.write(line + "\n")
                self._logf.flush()
            except (OSError, ValueError):
                pass

    def _drain(self, proc) -> None:
        try:
            for raw in iter(proc.stdout.readline, b""):  # type: ignore[union-attr]
                line = raw.decode("utf-8", "replace").rstrip()
                self.out.append(line)
                self._log(line)
        except Exception:
            pass

    @property
    def alive(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    def _fall_back_to_window(self) -> None:
        """A incorporação não funcionou: fecha e reabre o scrcpy numa janela normal."""
        self._log("A incorporação falhou ou demorou > %.0f s: a abrir em janela normal." % self.EMBED_TIMEOUT)
        try:
            if self.alive:
                self.proc.terminate()  # type: ignore[union-attr]
                try:
                    self.proc.wait(timeout=3)  # type: ignore[union-attr]
                except subprocess.TimeoutExpired:
                    self.proc.kill()  # type: ignore[union-attr]
        except Exception:
            pass
        self.fell_back = True
        self.hwnd = 0
        self._launch(embedded=False)

    def poll(self) -> str:
        """Actualiza e devolve o estado."""
        if self.state in ("idle", "exited"):
            return self.state
        if self.proc is not None and self.proc.poll() is not None:
            self.returncode = self.proc.returncode
            self.state = "exited"
            self.hwnd = 0
            time.sleep(0.05)  # deixa a thread de leitura despejar as últimas linhas (a mensagem de erro)
            self._log("scrcpy terminou com o código %s" % self.returncode)
            self._close_log()
            return self.state
        embedded_launch = "--window-borderless" in self.cmd
        if self.state == "starting":
            if not embedded_launch:
                if time.time() - self.t0 > self.WINDOW_OK_AFTER:
                    self.state = "window"
            else:
                hwnd = self.win.find_window(self.title)
                if hwnd:
                    parent = self.host.winfo_id()
                    w, h = self.host.winfo_width(), self.host.winfo_height()
                    if self.win.embed(hwnd, parent, w, h):
                        self.hwnd = hwnd
                        self.state = "embedded"
                    else:
                        self._fall_back_to_window()
                elif time.time() - self.t0 > self.EMBED_TIMEOUT:
                    self._fall_back_to_window()
        elif self.state == "embedded" and not self.win.is_window(self.hwnd):
            self._fall_back_to_window()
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
        """Termina o scrcpy sem bloquear a interface (o kill, se for preciso, corre noutra thread)."""
        proc = self.proc
        try:
            if proc is not None and proc.poll() is None:
                proc.terminate()

                def reap(p=proc):
                    try:
                        p.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        try:
                            p.kill()
                        except Exception:
                            pass
                    except Exception:
                        pass

                threading.Thread(target=reap, daemon=True).start()
        except Exception:
            pass
        self.hwnd = 0
        self.state = "exited"
        self._close_log()

    def _close_log(self) -> None:
        if self._logf:
            try:
                self._logf.close()
            except OSError:
                pass
            self._logf = None

    def tail(self, n: int = 8) -> str:
        return "\n".join(list(self.out)[-n:])
