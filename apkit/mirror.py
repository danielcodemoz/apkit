"""Espelho do ecrã: scrcpy incluído no APKit e embebido numa área da janela."""
from __future__ import annotations

import logging
import re
import os
import random
import subprocess
import threading
import time
from collections import deque

from . import embed, profiles, tools

log = logging.getLogger("apkit")

SIZE_CHOICES = ["720", "1024", "1280", "1920", "0"]  # 0 = tamanho original
BITRATE_CHOICES = ["2M", "4M", "8M", "16M"]


METHOD_NAMES = {"setparent": "SetParent no frame", "setparent_root": "SetParent na janela principal",
                "overlay": "sobreposição seguida", "capture": "captura de imagens"}
EMBED_METHODS = ("setparent", "setparent_root", "overlay", "capture")


def embed_chain(pref: str = "auto") -> list[str]:
    """Ordem pela qual os métodos são tentados. «auto» = todos pela ordem de fiabilidade; um método forçado vai primeiro
    e os restantes seguem-se como recuo (o utilizador nunca fica sem ecrã dentro da coluna)."""
    base = list(EMBED_METHODS)
    if pref in base:
        base.remove(pref)
        base.insert(0, pref)
    return base


def _major(version: str) -> int:
    try:
        return int(version.split(".")[0])
    except (ValueError, IndexError):
        return 0


TEXTURE_RE = re.compile(r"texture:?\s*(\d+)\s*x\s*(\d+)", re.I)


def video_size_from_log(lines) -> tuple[int, int]:
    """Última dimensão de vídeo anunciada pelo scrcpy no registo (função pura, testada)."""
    size = (0, 0)
    for ln in list(lines):
        m = TEXTURE_RE.search(ln)
        if m and int(m.group(1)) > 0 and int(m.group(2)) > 0:
            size = (int(m.group(1)), int(m.group(2)))
    return size


def build_scrcpy_cmd(scrcpy: str, serial: str, title: str, opts: dict, width: int = 0, height: int = 0,
                     embedded: bool = False, version: str = "", pos: tuple[int, int] = (0, 0), fullscreen: bool = False) -> list[str]:
    """Linha de comandos do scrcpy (função pura, testada). O modo normal (janela própria) usa só as
    opções já provadas na v0.1 (formas curtas, aceites por todas as versões do scrcpy)."""
    cmd = [scrcpy]
    if serial:
        cmd += ["-s", serial]
    cmd += ["--window-title", title]
    if embedded:
        # sem moldura nem barra de título; o tamanho é imposto depois, quando o APKit põe a janela dentro da coluna
        cmd += ["--window-borderless", "--window-x", str(int(pos[0])), "--window-y", str(int(pos[1]))]
    if fullscreen:
        # ecrã inteiro NATIVO do scrcpy, no monitor do APKit (a janela nasce nesse monitor e o SDL põe-na em ecrã inteiro)
        cmd += ["-f", "--window-x", str(int(pos[0])), "--window-y", str(int(pos[1]))]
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
    cmd += profiles.scrcpy_video_args(opts, _major(version))  # fps, codec h264, sem buffer, sem «hover»
    if embedded and opts.get("right_click", "menu") == "menu" and _major(version) >= 3:
        cmd += ["--mouse-bind=-hsn"]  # o botão direito fica livre para o menu do APKit
    if fullscreen and _major(version) >= 2:
        cmd += ["--shortcut-mod=lsuper"]  # Alt+F não deve tirar o scrcpy do ecrã inteiro (a saída é do APKit: Esc/F11)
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

    VERIFY_SECS = 0.9  # a janela tem de aguentar o método tanto tempo (o SDL pode repor o estilo)
    EMBED_TIMEOUT = 25.0  # a janela só aparece depois do 1.º vídeo; no 1.º uso o telemóvel pede autorização (demora)
    WINDOW_OK_AFTER = 1.5
    REATTACH_TIMEOUT = 4.0
    READY_MAX = 3.0  # a janela só é incorporada depois de o scrcpy desenhar o 1.º vídeo (no máximo, tanto tempo)
    WATCH_EVERY = 0.3  # intervalo entre vigilâncias da janela incorporada
    SETTLE = 0.35  # e de a janela estar estável este tempo (reparent a meio da criação do SDL fazia o scrcpy sair)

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
        self.method = ""  # método de incorporação em uso: setparent | setparent_root | overlay | capture
        self.chain: list[str] = []  # métodos ainda por tentar
        self.attempts: list[dict] = []  # diagnóstico: o que foi tentado e porque falhou
        self._cur = ""  # método em verificação
        self._verify_t0 = 0.0
        self._orig: tuple[int, int] = (0, 0)  # estilo e exstyle originais da janela do scrcpy
        self._root = 0
        self._ov_rect = (0, 0, 0, 0)
        self._ov_shown: bool | None = None
        self.capture = None  # ScreenCapture (método de emergência)
        self.visible = True  # o UI diz se o ecrã deve estar à vista (página activa, janela não minimizada, sem diálogos)
        self.log_path = log_path
        self._logf = None
        self.version = ""
        self._win_seen = 0.0  # quando a janela do scrcpy foi vista pela 1.ª vez
        self._gate_logged = False
        self._watch_t = 0.0
        self.user_stopped = False  # fechada pelo utilizador (nunca é um erro)
        self.exit_after = 0.0  # segundos entre o arranque e a saída do processo

    # -- ciclo de vida ---------------------------------------------------------
    def _launch(self, embedded: bool) -> None:
        scr = tools.find_tool("scrcpy", refresh=True)
        if not scr:
            raise FileNotFoundError("scrcpy")
        self.version = tools.scrcpy_version()
        w = h = 0
        pos = (0, 0)
        if embedded:
            self.host.update_idletasks()
            x, y, w, h = self._host_geom()  # já nasce no sítio da coluna (sem piscar no canto do ecrã)
            pos = (x, y)
        fs = bool(self.opts.get("fullscreen")) and not embedded
        if fs:
            pos = (int(self.opts.get("fs_x", 0)), int(self.opts.get("fs_y", 0)))
        self.cmd = build_scrcpy_cmd(scr, self.serial, self.title if embedded else self.friendly_title, self.opts, w, h,
                                    embedded, self.version, pos, fullscreen=fs)
        env = {"ADB": self.adb_path} if self.adb_path else None
        self._open_log()
        self._log("%s scrcpy %s modo=%s\n$ %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), self.version or "?",
                                                   "embedded" if embedded else "window", " ".join(self.cmd)))
        self.chain = embed_chain(str(self.opts.get("mirror_embed_method") or "auto")) if embedded else []
        self.proc = tools.popen(self.cmd, env=env)
        log.info("scrcpy lançado (pid %s, modo %s): %s", self.proc.pid, "embedded" if embedded else "window", " ".join(self.cmd))
        embed.kill_on_exit(self.proc)  # morre com o APKit, mesmo que este seja terminado à força
        self.t0 = time.time()
        self.state = "starting"
        threading.Thread(target=self._drain, args=(self.proc,), daemon=True).start()

    def start(self) -> None:
        self.out.clear()
        if self.mode == "embedded" and not self.win.ok and os.environ.get("APKIT_EMBED_CAPTURE"):
            # (só para QA em Linux/CI) ecrã incorporado por captura, sem scrcpy: exercita a mesma coluna do Windows
            self.t0 = time.time()
            self.version = ""
            self.cmd = []
            self._start_capture()
            return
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

    def video_size(self) -> tuple[int, int]:
        """Tamanho real do vídeo, lido do registo do scrcpy («Initial texture: 720x1612» / «Texture: ...»); (0, 0) se ainda não há."""
        return video_size_from_log(self.out)

    def first_frame_drawn(self) -> bool:
        return self.video_size()[0] > 0

    def error_lines(self) -> list[str]:
        """Linhas de erro do scrcpy (ERROR/FATAL/exception), para decidir se há uma mensagem útil a mostrar."""
        return [ln for ln in self.out if re.search(r"\b(ERROR|FATAL)\b|exception|failed", ln, re.I)]

    @property
    def alive(self) -> bool:
        if self.method == "capture" and self.capture is not None:
            return not self.capture._stop.is_set()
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
        self.method, self._cur, self._orig = "", "", (0, 0)
        self._launch(embedded=False)

    def _host_hwnd(self) -> int:
        try:
            return int(self.host.winfo_id())
        except Exception:
            return 0

    # -- cadeia de métodos de incorporação ----------------------------------------------
    def _rec(self, method: str, ok: bool, detail: str) -> None:
        self.attempts.append({"method": method, "ok": ok, "detail": detail, "t": round(time.time() - self.t0, 2)})
        line = "incorporação [%s]: %s%s" % (METHOD_NAMES.get(method, method), "OK" if ok else "FALHOU", (" — " + detail) if detail else "")
        log.info("mirror: %s", line)
        self._log(line)

    def _host_geom(self) -> tuple[int, int, int, int]:
        """(x, y, w, h) do frame do ecrã em coordenadas de ecrã (píxeis físicos), medidas pelo Win32."""
        h = self._host_hwnd()
        w, hh = self.win.client_size(h) if h else (0, 0)
        if w > 0 and hh > 0:
            x, y = self.win.client_origin(h)
            return x, y, w, hh
        try:
            return self.host.winfo_rootx(), self.host.winfo_rooty(), max(self.host.winfo_width(), 1), max(self.host.winfo_height(), 1)
        except Exception:
            return 0, 0, 1, 1

    def _begin(self, info) -> None:
        """Janela do scrcpy encontrada: guarda o estado original e tenta o primeiro método da cadeia."""
        self.hwnd = info.hwnd
        if not self._orig[0]:
            self._orig = self.win.styles(info.hwnd)
        cw, ch = self.win.client_size(info.hwnd)
        if cw > 0 and ch > 0:
            self.aspect = (cw, ch)
        vw, vh = self.video_size()
        if vw > 0:
            self.aspect = (vw, vh)  # a proporção exacta do vídeo (sem barras pretas dentro da janela)
        host = self._host_hwnd()
        self._root = self.win.root_of(host) if host else 0
        if host:
            self.win.clip_ancestors(host)
            self.win.add_clipchildren(host)
        log.info("mirror: janela do scrcpy encontrada: %s | anfitrião=%#x raiz=%#x | %s", self.win.snapshot(info.hwnd), host,
                 self._root, self.win.dpi_info(host) if host else "")
        self._next_method()

    def _next_method(self) -> None:
        """Tenta o próximo método; se a cadeia acabou, mostra o aviso e abre a janela normal."""
        while self.chain:
            m = self.chain.pop(0)
            if m == "capture":
                if self._start_capture():
                    return
                continue
            if self._apply(m):
                self._cur, self._verify_t0, self.state = m, time.time(), "starting"
                return
        why = "; ".join("%s: %s" % (METHOD_NAMES.get(a["method"], a["method"]), a["detail"]) for a in self.attempts if not a["ok"])
        self._fall_back_to_window(why or "nenhum método de incorporação disponível")

    def _apply(self, m: str) -> bool:
        w = self.win
        hostw = self._host_hwnd()
        if not hostw:
            self._rec(m, False, "o frame do ecrã ainda não existe")
            return False
        self.host.update_idletasks()
        x, y, cw, ch = self._host_geom()
        if m == "setparent":
            ok, why = w.to_child(self.hwnd, hostw, 0, 0, cw, ch)
        elif m == "setparent_root":
            if not self._root:
                self._rec(m, False, "sem janela de topo (GA_ROOT)")
                return False
            lx, ly = w.screen_to_client(self._root, x, y)
            ok, why = w.to_child(self.hwnd, self._root, lx, ly, cw, ch, top=True)
        elif m == "overlay":
            if not self._root:
                self._rec(m, False, "sem janela de topo (GA_ROOT)")
                return False
            ok, why = w.to_overlay(self.hwnd, self._root, x, y, cw, ch)
        else:
            self._rec(m, False, "método desconhecido")
            return False
        if not ok:
            self._rec(m, False, why)
            w.restore(self.hwnd, *self._orig)
            return False
        self._set_size = (cw, ch)
        self._ov_rect = (x, y, cw, ch)
        return True

    def _verify(self) -> None:
        """Durante VERIFY_SECS confirma que o método se mantém; só então o estado passa a «embedded»."""
        m, w = self._cur, self.win
        if m == "overlay":
            ok, why = w.overlay_ok(self.hwnd)
        else:
            parent = self._host_hwnd() if m == "setparent" else self._root
            cw, ch = self._set_size
            ok, why = w.child_ok(self.hwnd, parent, cw, ch)
        if not ok:
            self._rec(m, False, why + " | " + w.snapshot(self.hwnd))
            w.restore(self.hwnd, *self._orig)
            self._cur = ""
            self._next_method()
            return
        if time.time() - self._verify_t0 >= self.VERIFY_SECS:
            self.method, self._cur = m, ""
            self._rec(m, True, w.snapshot(self.hwnd))
            self.aspect_changed = True
            self.state = "embedded"
            self._lost_at = 0.0
            self.sync(self.visible, force=True)

    def _start_capture(self) -> bool:
        """Último recurso: sem janela do scrcpy; o ecrã vem de capturas do adb (poucas imagens por segundo)."""
        from . import capture

        try:
            if self.alive:
                self.proc.terminate()  # type: ignore[union-attr]
        except Exception:
            pass
        self.hwnd = 0
        self.capture = capture.ScreenCapture(self.adb_path, self.serial)
        self.capture.start()
        self.method, self.state = "capture", "embedded"
        self._rec("capture", True, "capturas do adb (modo de emergência)")
        self.aspect_changed = True
        return True

    def poll(self) -> str:
        """Actualiza e devolve o estado."""
        if self.state in ("idle", "exited"):
            return self.state
        if self.method == "capture":
            return self.state  # sem processo do scrcpy: o UI desenha as capturas
        if self.proc is not None and self.proc.poll() is not None:
            self.returncode = self.proc.returncode
            self.exit_after = time.time() - self.t0
            self.state = "exited"
            self.hwnd = 0
            time.sleep(0.05)  # deixa a thread de leitura despejar as últimas linhas (a mensagem de erro)
            self._log("scrcpy terminou com o código %s após %.1f s (estado anterior: %s, método: %s)" % (
                self.returncode, self.exit_after, self.state, self.method or "-"))
            log.info("mirror: scrcpy terminou com o código %s após %.1f s", self.returncode, self.exit_after)
            self._close_log()
            return self.state
        embedded_launch = "--window-borderless" in self.cmd
        if self.state == "starting":
            if not embedded_launch:
                if time.time() - self.t0 > self.WINDOW_OK_AFTER:
                    self.state = "window"
            elif self._cur:
                self._verify()
            else:
                info = self.win.find_scrcpy(self.title, self.proc.pid if self.proc else 0)
                if info:
                    now = time.time()
                    self._win_seen = self._win_seen or now
                    waited = now - self._win_seen
                    if self.out and waited < self.READY_MAX and (not self.first_frame_drawn() or waited < self.SETTLE):
                        if not self._gate_logged:  # corrida da 1.ª abertura: não mexer na janela antes de o scrcpy estar pronto
                            self._gate_logged = True
                            self._log("a janela do scrcpy já existe; a esperar pelo 1.º vídeo antes de a incorporar")
                        return self.state
                    self._begin(info)
                elif time.time() - self.t0 > self.EMBED_TIMEOUT:
                    self._rec("scrcpy", False, "a janela do scrcpy não apareceu em %.0f s" % self.EMBED_TIMEOUT)
                    self.chain = ["capture"]  # sem janela para incorporar: resta a captura de imagens
                    self._next_method()
        elif self.state == "embedded":
            now = time.monotonic()
            if now - self._watch_t >= self.WATCH_EVERY:  # vigiar a janela 3 vezes por segundo chega (cada passo é uma chamada Win32)
                self._watch_t = now
                self._watch_embedded()
        return self.state

    def _watch_embedded(self) -> None:
        """Janela perdida (o scrcpy recriou-a) -> repete o método; o SDL repôs o estilo -> próximo método;
        tamanho próprio do scrcpy (rodar) -> nova proporção."""
        if not self.win.is_window(self.hwnd):
            now = time.time()
            self._lost_at = self._lost_at or now
            info = self.win.find_scrcpy(self.title, self.proc.pid if self.proc else 0)
            if info:
                log.info("mirror: janela recriada, a incorporar de novo")
                self.chain = [self.method] + [m for m in embed_chain("auto") if m != self.method]
                self.state = "starting"
                self._orig = (0, 0)
                self._begin(info)
            elif now - self._lost_at > self.REATTACH_TIMEOUT:
                self._fall_back_to_window("a janela incorporada desapareceu")
            return
        vw, vh = self.video_size()  # rodar o telemóvel: o scrcpy anuncia a nova dimensão do vídeo
        if vw > 0 and self.aspect[0] > 0 and abs(vw * self.aspect[1] - vh * self.aspect[0]) > 0.02 * vw * self.aspect[1]:
            self.aspect = (vw, vh)
            self.aspect_changed = True
        m = self.method
        if m == "overlay":
            ok, why = self.win.overlay_ok(self.hwnd)
        else:
            ok, why = self.win.child_ok(self.hwnd, self._host_hwnd() if m == "setparent" else self._root, *self._set_size)
        if not ok:
            log.warning("mirror: %s deixou de se manter (%s): a passar ao método seguinte", METHOD_NAMES.get(m, m), why)
            self._rec(m, False, "depois de incorporado: " + why)
            self.win.restore(self.hwnd, *self._orig)
            order = embed_chain("auto")
            self.chain = order[order.index(m) + 1:] if m in order else []
            self.state, self.method = "starting", ""
            self._next_method()
            return
        cw, ch = self.win.client_size(self.hwnd)
        sw, sh = self._set_size
        if cw > 0 and ch > 0 and sw and (abs(cw - sw) > 2 or abs(ch - sh) > 2):
            # o scrcpy mudou o tamanho da janela sozinho (rodar o ecrã, nova resolução): é a nova proporção
            if abs(cw * sh - ch * sw) > 0.02 * cw * sh:
                log.info("mirror: o scrcpy redimensionou a janela para %dx%d (era %dx%d): nova proporção", cw, ch, sw, sh)
                self.aspect = (cw, ch)
                self.aspect_changed = True
            self._ov_rect = (0, 0, 0, 0)
            self.sync(self.visible, force=True)  # repõe o tamanho da coluna

    # -- seguir a coluna (sobreposição e SetParent na janela de topo) ----------------------
    def sync(self, visible: bool = True, force: bool = False) -> None:
        """Mantém a janela do scrcpy exactamente sobre o frame do ecrã. Barato: só chama o Win32 se algo mudou."""
        self.visible = visible
        if self.state != "embedded" or not self.hwnd or self.method in ("", "capture", "setparent"):
            if self.method == "setparent" and self.hwnd:
                self._show(visible)
            return
        w = self.win
        x, y, cw, ch = self._host_geom()
        show = bool(visible and cw > 8 and ch > 8 and not w.is_iconic(self._root))
        if self.method == "overlay" and w.owner_of(self.hwnd) != self._root:
            # o dono não ficou definido: nunca cobrir outras aplicações; só se mostra com o APKit (ou o ecrã) em primeiro plano
            fg = int(w.u.GetForegroundWindow() or 0)
            show = show and fg in (self._root, self.hwnd)
        self._show(show)
        if not show:
            return
        if self.method == "overlay":
            if (x, y, cw, ch) != self._ov_rect or force:
                if w.move(self.hwnd, x, y, cw, ch):
                    self._ov_rect = (x, y, cw, ch)
                    self._set_size = (cw, ch)
        else:  # setparent_root: coordenadas relativas à janela de topo
            lx, ly = w.screen_to_client(self._root, x, y)
            if (lx, ly, cw, ch) != self._ov_rect or force:
                if w.move(self.hwnd, lx, ly, cw, ch, top=True):
                    self._ov_rect = (lx, ly, cw, ch)
                    self._set_size = (cw, ch)

    def _show(self, v: bool) -> None:
        if v != self._ov_shown:
            self._ov_shown = v
            self.win.show(self.hwnd, v)

    def diagnostics(self) -> str:
        """Texto para o Diagnóstico: método usado, tentativas e erros Win32."""
        lines = ["método em uso: %s" % (METHOD_NAMES.get(self.method, self.method) or "(nenhum)"),
                 "estado: %s" % self.state, "ordem configurada: %s" % self.opts.get("mirror_embed_method", "auto")]
        for a in self.attempts:
            lines.append("  [%5.1fs] %-14s %s %s" % (a["t"], a["method"], "OK    " if a["ok"] else "FALHOU", a["detail"]))
        if self.win.ok and self.hwnd:
            lines.append("janela: " + self.win.snapshot(self.hwnd))
        if self.fallback_reason:
            lines.append("recuo para janela normal: " + self.fallback_reason)
        return "\n".join(lines)

    def fit(self, w: int, h: int) -> None:
        if self.state != "embedded":
            return
        if self.method == "setparent":
            if self.win.resize(self.hwnd, w, h):
                self._set_size = (max(w, 1), max(h, 1))
        else:
            self.sync(self.visible, force=True)

    def rehost(self, frame) -> bool:
        """Muda a janela do scrcpy para outro frame (ecrã inteiro)."""
        if self.state != "embedded":
            return False
        self.host = frame
        frame.update_idletasks()
        if self.method == "setparent":
            ok = self.win.embed(self.hwnd, frame.winfo_id(), frame.winfo_width(), frame.winfo_height())
            self._set_size = (max(frame.winfo_width(), 1), max(frame.winfo_height(), 1))
            return ok
        self._root = self.win.root_of(frame.winfo_id())
        if self.method == "overlay":
            self.win.set_owner(self.hwnd, self._root)
        elif self.method == "setparent_root":  # mudou a janela de topo: pendura-se na nova
            x, y, cw, ch = self._host_geom()
            lx, ly = self.win.screen_to_client(self._root, x, y)
            ok, why = self.win.to_child(self.hwnd, self._root, lx, ly, cw, ch, top=True)
            self._set_size = (cw, ch)
            if not ok:
                self._rec("setparent_root", False, "ecrã inteiro: " + why)
                return False
        self.sync(self.visible, force=True)
        return True

    def hide_for_overlay(self) -> bool:
        """Só os métodos em que a janela do scrcpy é irmã/dona (não filha do frame) precisam de se esconder atrás de diálogos."""
        return self.method in ("overlay", "setparent_root")

    def refresh(self) -> None:
        """Repõe a janela no sítio e obriga-a a repintar (mudança de página, fecho de um diálogo, tema, restaurar da janela)."""
        if self.state != "embedded" or not self.hwnd or self.method == "capture":
            return
        self._ov_shown = None
        self.sync(self.visible, force=True)
        if self.visible:
            self.win.redraw(self.hwnd)

    def refresh_visible(self, visible: bool) -> None:
        self.visible = visible
        self.refresh()

    def focus(self) -> None:
        if self.state == "embedded" and self.hwnd:
            self.win.focus(self.hwnd)

    def stop(self) -> None:
        """Termina o scrcpy sem bloquear a interface (o kill, se for preciso, corre noutra thread)."""
        proc = self.proc
        self.user_stopped = True
        try:
            if self.capture is not None:
                self.capture.stop()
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
