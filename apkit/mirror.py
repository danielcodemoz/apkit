"""Espelho do ecrã: scrcpy incluído no APKit e embebido numa área da janela."""
from __future__ import annotations

import logging
import os
import random
import subprocess
import threading
import time
from collections import deque

from . import embed, tools

log = logging.getLogger("apkit")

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
    if embedded:
        # sem moldura nem barra de título; o tamanho é imposto depois, quando o APKit põe a janela dentro da coluna
        cmd += ["--window-borderless", "--window-x", "0", "--window-y", "0"]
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
    if embedded and _major(version) >= 2:
        # Alt+F (ecrã inteiro) numa janela filha tiraria o scrcpy da coluna; os atalhos passam para a tecla Windows
        cmd += ["--shortcut-mod=lsuper"]
    if opts.get("always_on_top"):
        cmd += ["--always-on-top"]
    return cmd


class MirrorSession:
    """Uma sessão de espelho.

    Modo `embedded` (por omissão): a janela do scrcpy é colocada dentro do `host` com SetParent (Win32).
      Estados: starting -> embedded | window (falhou: reabre em janela normal, com o motivo) -> exited
    Modo `window`: o scrcpy abre a sua própria janela (o caminho da v0.1).
      Estados: starting -> window -> exited
    Chamar `poll()` de vez em quando (≈250 ms) a partir da thread da interface.
    """

    EMBED_TIMEOUT = 25.0  # a janela só aparece depois do 1.º vídeo; no 1.º uso o telemóvel pede autorização (demora)
    WINDOW_OK_AFTER = 1.5
    REATTACH_TIMEOUT = 4.0

    def __init__(self, serial: str, adb_path: str | None, host, opts: dict, mode: str = "window",
                 log_path=None, title: str = "", friendly_title: str = "") -> None:
        self.serial = serial
        self.adb_path = adb_path
        self.host = host
        self.opts = opts
        self.mode = mode
        self.friendly_title = friendly_title or title or "APKit"
        self.title = title or ("APKit-mirror-%d-%04d" % (os.getpid(), random.randint(0, 9999)))
        self.state = "idle"
        self.proc: subprocess.Popen | None = None
        self.hwnd = 0
        self.out: deque = deque(maxlen=60)
        self.t0 = 0.0
        self.win = embed.Win32()
        self.returncode: int | None = None
        self.fell_back = False  # a incorporação falhou e o espelho passou para a janela normal
        self.fallback_reason = ""
        self.aspect: tuple[int, int] = (0, 0)  # proporção real da janela do scrcpy (largura, altura)
        self.aspect_changed = False
        self._set_size = (0, 0)
        self._lost_at = 0.0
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
        self.cmd = build_scrcpy_cmd(scr, self.serial, self.title if embedded else self.friendly_title, self.opts, w, h,
                                    embedded, self.version)
        env = {"ADB": self.adb_path} if self.adb_path else None
        self._open_log()
        self._log("%s scrcpy %s modo=%s\n$ %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), self.version or "?",
                                                   "embedded" if embedded else "window", " ".join(self.cmd)))
        self.proc = tools.popen(self.cmd, env=env)
        log.info("scrcpy lançado (pid %s, modo %s): %s", self.proc.pid, "embedded" if embedded else "window", " ".join(self.cmd))
        embed.kill_on_exit(self.proc)  # morre com o APKit, mesmo que este seja terminado à força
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

    def _fall_back_to_window(self, reason: str = "") -> None:
        """A incorporação não funcionou: fecha e reabre o scrcpy numa janela normal."""
        self.fallback_reason = reason
        msg = "A incorporação falhou (%s): a abrir em janela normal." % (reason or "sem motivo")
        self._log(msg)
        log.warning("mirror: %s", msg)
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

    def _host_hwnd(self) -> int:
        try:
            return int(self.host.winfo_id())
        except Exception:
            return 0

    def _try_embed(self, info) -> bool:
        """Põe a janela encontrada dentro do anfitrião. Regista cada passo no apkit.log."""
        host = self._host_hwnd()
        if not host:
            self._fall_back_to_window("o frame do ecrã ainda não existe")
            return False
        self.host.update_idletasks()
        w, h = max(self.host.winfo_width(), 1), max(self.host.winfo_height(), 1)
        cw, ch = self.win.client_size(info.hwnd)
        if cw > 0 and ch > 0:
            self.aspect = (cw, ch)
        log.info("mirror: janela do scrcpy encontrada hwnd=%#x pid=%s classe=%s título=%r tamanho=%dx%d; anfitrião=%#x %dx%d",
                 info.hwnd, info.pid, info.cls, info.title, cw, ch, host, w, h)
        if self.win.embed(info.hwnd, host, w, h):
            self.hwnd = info.hwnd
            self._set_size = (w, h)
            self.aspect_changed = True  # o UI volta a calcular a caixa com a proporção real
            self.state = "embedded"
            self._lost_at = 0.0
            log.info("mirror: incorporado (hwnd=%#x). %s", info.hwnd, self.win.dpi_info(info.hwnd))
            return True
        self._fall_back_to_window(self.win.last_error or "SetParent/SetWindowPos recusado")
        return False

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
            log.info("mirror: scrcpy terminou com o código %s", self.returncode)
            self._close_log()
            return self.state
        embedded_launch = "--window-borderless" in self.cmd
        if self.state == "starting":
            if not embedded_launch:
                if time.time() - self.t0 > self.WINDOW_OK_AFTER:
                    self.state = "window"
            else:
                info = self.win.find_scrcpy(self.title, self.proc.pid if self.proc else 0)
                if info:
                    self._try_embed(info)
                elif time.time() - self.t0 > self.EMBED_TIMEOUT:
                    self._fall_back_to_window("a janela do scrcpy não apareceu em %.0f s" % self.EMBED_TIMEOUT)
        elif self.state == "embedded":
            self._watch_embedded()
        return self.state

    def _watch_embedded(self) -> None:
        """Janela perdida (o scrcpy recriou-a) -> volta a incorporar; tamanho próprio do scrcpy (rodar) -> nova proporção."""
        if not self.win.is_window(self.hwnd):
            now = time.time()
            self._lost_at = self._lost_at or now
            info = self.win.find_scrcpy(self.title, self.proc.pid if self.proc else 0)
            if info:
                log.info("mirror: janela recriada, a incorporar de novo")
                self._try_embed(info)
            elif now - self._lost_at > self.REATTACH_TIMEOUT:
                self._fall_back_to_window("a janela incorporada desapareceu")
            return
        host = self._host_hwnd()
        if host and self.win.parent_of(self.hwnd) != host and self._set_size[0]:
            log.info("mirror: a janela deixou de estar no anfitrião, a incorporar de novo")
            self._try_embed(embed.WinInfo(self.hwnd, self.proc.pid if self.proc else 0, self.title, "", True))
            return
        cw, ch = self.win.client_size(self.hwnd)
        sw, sh = self._set_size
        if cw > 0 and ch > 0 and sw and (abs(cw - sw) > 2 or abs(ch - sh) > 2):
            # o scrcpy mudou o tamanho da janela sozinho (rodar o ecrã, nova resolução): é a nova proporção
            if abs(cw * sh - ch * sw) > 0.02 * cw * sh:
                log.info("mirror: o scrcpy redimensionou a janela para %dx%d (era %dx%d): nova proporção", cw, ch, sw, sh)
                self.aspect = (cw, ch)
                self.aspect_changed = True
            self.win.resize(self.hwnd, sw, sh)  # repõe o tamanho da coluna

    def fit(self, w: int, h: int) -> None:
        if self.state == "embedded":
            if self.win.resize(self.hwnd, w, h):
                self._set_size = (max(w, 1), max(h, 1))

    def rehost(self, frame) -> bool:
        """Muda a janela do scrcpy para outro frame (ecrã inteiro)."""
        if self.state != "embedded":
            return False
        self.host = frame
        frame.update_idletasks()
        ok = self.win.embed(self.hwnd, frame.winfo_id(), frame.winfo_width(), frame.winfo_height())
        self._set_size = (max(frame.winfo_width(), 1), max(frame.winfo_height(), 1))
        return ok

    def focus(self) -> None:
        if self.state == "embedded":
            self.win.focus(self.hwnd)

    def stop(self) -> None:
        """Termina o scrcpy sem bloquear a interface (o kill, se for preciso, corre noutra thread)."""
        proc = self.proc
        try:
            if self.state == "embedded" and self.hwnd:
                self.win.hide(self.hwnd)  # some já da coluna; o processo é terminado a seguir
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
