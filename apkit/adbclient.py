"""Operações de alto nível sobre o adb (todas bloqueantes: chamar em threads)."""
from __future__ import annotations

import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import parsers, paths, tools
from .parsers import Device, InstallResult, PkgDetails, PkgInfo


class AdbError(Exception):
    """Erro de uma operação com mensagem curta já pronta para o utilizador (em `code`)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


class Adb:
    def __init__(self) -> None:
        self.serial: str | None = None
        self._lock = threading.Lock()

    # -- localização ------------------------------------------------------
    @property
    def path(self) -> str | None:
        return tools.find_tool("adb")

    def set_serial(self, serial: str | None) -> None:
        with self._lock:
            self.serial = serial

    def _base(self, serial: bool = True) -> list[str]:
        p = self.path
        if not p:
            raise FileNotFoundError("adb")
        cmd = [p]
        with self._lock:
            ser = self.serial
        if serial and ser:
            cmd += ["-s", ser]
        return cmd

    def run(self, *args: str, timeout: float = 15.0, serial: bool = True) -> tools.Result:
        try:
            return tools.run(self._base(serial) + list(args), timeout=timeout)
        except FileNotFoundError:
            return tools.Result(127, "", "adb not found", missing=True)

    def shell(self, *args: str, timeout: float = 15.0) -> tools.Result:
        return self.run("shell", *args, timeout=timeout)

    def sh(self, command: str, timeout: float = 15.0) -> tools.Result:
        """Comando de shell numa só string (o telemóvel interpreta pipes, $(), etc.)."""
        return self.run("shell", command, timeout=timeout)

    # -- dispositivos ------------------------------------------------------
    def devices(self) -> tuple[list[Device], str]:
        """(lista, erro). erro != '' se o adb falhou/não existe."""
        if not self.path:
            return [], "missing"
        r = self.run("devices", "-l", timeout=12, serial=False)
        if r.missing:
            return [], "missing"
        if r.timed_out:
            return [], "timeout"
        return parsers.parse_devices(r.out), ""

    def prop(self, name: str) -> str:
        r = self.shell("getprop", name, timeout=8)
        return r.out.strip() if r.ok else ""

    def device_info(self, model: str = "") -> dict:
        market = self.prop("ro.product.marketname") or self.prop("ro.vendor.oplus.market.name") \
            or self.prop("ro.config.marketing_name")
        mdl = self.prop("ro.product.model") or model
        info = {
            "name": parsers.friendly_model(market, mdl),
            "model": mdl,
            "android": self.prop("ro.build.version.release"),
            "sdk": self.prop("ro.build.version.sdk"),
            "abi": self.prop("ro.product.cpu.abi"),
            "abilist": parsers.parse_abilist(self.prop("ro.product.cpu.abilist")),
            "patch": self.prop("ro.build.version.security_patch"),
            "brand": self.prop("ro.product.brand"),
        }
        size = parsers.parse_wm_size(self.shell("wm", "size", timeout=8).out)
        if size:
            info["size"] = "%dx%d" % size
            info["wh"] = size
        dens = parsers.parse_wm_density(self.shell("wm", "density", timeout=8).out)
        if dens:
            info["density"] = dens
        return info

    def live_status(self) -> dict:
        """Bateria e armazenamento (mudam com o tempo)."""
        out: dict = {}
        r = self.shell("dumpsys", "battery", timeout=8)
        if r.ok:
            out.update(parsers.parse_battery(r.out))
        r = self.shell("df", "-k", "/data", timeout=8)
        if r.ok:
            out["storage"] = parsers.parse_df(r.out)
        return out

    # -- ligação sem fios -----------------------------------------------------
    def pair(self, hostport: str, code: str) -> tuple[bool, str]:
        r = self.run("pair", hostport, code, timeout=30, serial=False)
        return parsers.parse_pair_result(r.text)

    def connect(self, hostport: str) -> tuple[bool, str]:
        r = self.run("connect", hostport, timeout=20, serial=False)
        return parsers.parse_connect_result(r.text)

    def disconnect(self, hostport: str = "") -> tuple[bool, str]:
        r = self.run("disconnect", *( [hostport] if hostport else []), timeout=10, serial=False)
        return r.ok, r.text

    def restart_server(self) -> None:
        self.run("kill-server", timeout=10, serial=False)
        self.run("start-server", timeout=20, serial=False)

    # -- apps ----------------------------------------------------------------
    def package_info(self, package: str) -> PkgInfo | None:
        r = self.shell("dumpsys", "package", package, timeout=20)
        if not r.ok:
            return None
        return parsers.parse_dumpsys_version(r.out, package)

    def package_details(self, package: str) -> PkgDetails | None:
        r = self.shell("dumpsys", "package", package, timeout=25)
        if not r.ok:
            return None
        return parsers.parse_package_details(r.out, package)

    def apk_paths(self, package: str) -> list[str]:
        r = self.shell("pm", "path", package, timeout=10)
        return parsers.parse_pm_path(r.out) if r.ok else []

    def remote_size(self, remote: str) -> int | None:
        r = self.sh("stat -c %%s '%s' 2>/dev/null || ls -l '%s' 2>/dev/null" % (remote, remote), timeout=8)
        return parsers.parse_file_size(r.out)

    def pids(self, package: str) -> set[int]:
        r = self.shell("ps", "-A", "-o", "PID,NAME", timeout=8)
        pids = parsers.parse_ps_pids(r.out, package) if r.ok else set()
        if not pids:
            r2 = self.shell("pidof", package, timeout=8)
            if r2.ok:
                pids = parsers.parse_pidof(r2.out)
        return pids

    def install(self, apk: str, downgrade: bool = False) -> InstallResult:
        args = ["install", "-r"]
        if downgrade:
            args.append("-d")
        args.append(apk)
        r = self.run(*args, timeout=300)
        if r.timed_out:
            return InstallResult(False, "TIMEOUT", "timeout")
        return parsers.parse_install_result(r.text)

    def install_multiple(self, apks: list[str], downgrade: bool = False) -> InstallResult:
        args = ["install-multiple", "-r"]
        if downgrade:
            args.append("-d")
        r = self.run(*args, *apks, timeout=600)
        if r.timed_out:
            return InstallResult(False, "TIMEOUT", "timeout")
        return parsers.parse_install_result(r.text)

    def push(self, local: str, remote: str) -> bool:
        self.sh("mkdir -p '%s'" % remote.rsplit("/", 1)[0], timeout=10)
        return self.run("push", local, remote, timeout=600).ok

    def uninstall(self, package: str, keep_data: bool = False) -> tuple[bool, str]:
        if keep_data:
            r = self.shell("pm", "uninstall", "-k", package, timeout=60)
        else:
            r = self.run("uninstall", package, timeout=60)
        return parsers.parse_success(r.out), r.text

    def launch(self, package: str) -> tuple[bool, str]:
        r = self.shell("monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1", timeout=20)
        return parsers.parse_monkey_ok(r.text), r.text

    def start_activity(self, package: str, activity: str = "", action: str = "", uri: str = "",
                       restrict_to_app: bool = True) -> tuple[bool, str]:
        """am start: -n pacote/Actividade, ou -a ACTION -d URI (opcionalmente restrito à app)."""
        args = ["am", "start"]
        if activity:
            comp = activity if "/" in activity else "%s/%s" % (package, activity)
            args += ["-n", comp]
        else:
            args += ["-a", action or "android.intent.action.VIEW"]
        if uri:
            args += ["-d", uri]
        if not activity and restrict_to_app:
            args += ["-p", package]
        r = self.shell(*args, timeout=20)
        text = r.text
        bad = any(k in text for k in ("Error", "Exception", "does not exist", "unable to resolve", "Warning: Activity not started"))
        return (r.ok and not bad), text

    def force_stop(self, package: str) -> bool:
        return self.shell("am", "force-stop", package, timeout=15).ok

    def clear_data(self, package: str) -> tuple[bool, str]:
        r = self.shell("pm", "clear", package, timeout=30)
        return parsers.parse_success(r.out), r.text

    def clear_cache(self, package: str) -> tuple[bool, str]:
        """Limpa só a cache: `pm clear --cache-only` (Android 12+); senão `run-as` (apps debuggable)."""
        r = self.shell("pm", "clear", "--cache-only", package, timeout=30)
        if parsers.parse_success(r.out):
            return True, r.text
        r2 = self.sh("run-as %s sh -c 'rm -rf cache/* code_cache/*' 2>&1; echo rc=$?" % package, timeout=20)
        if "rc=0" in r2.out:
            return True, r2.text
        return False, (r.text + "\n" + r2.text).strip()

    def open_app_settings(self, package: str) -> tuple[bool, str]:
        r = self.shell("am", "start", "-a", "android.settings.APPLICATION_DETAILS_SETTINGS", "-d", "package:" + package,
                       timeout=15)
        return r.ok and "Error" not in r.text, r.text

    def grant(self, package: str, permission: str, allow: bool) -> tuple[bool, str]:
        r = self.shell("pm", "grant" if allow else "revoke", package, permission, timeout=15)
        text = r.text
        return (r.ok and "Exception" not in text and "Error" not in text and "Unknown" not in text), text

    def set_app_locale(self, package: str, locale: str) -> tuple[bool, str]:
        """Idioma por app (Android 13+). locale vazio = voltar ao do sistema."""
        r = self.shell("cmd", "locale", "set-app-locales", package, "--locales", locale if locale else "", timeout=15)
        return r.ok and "Exception" not in r.text and "Error" not in r.text, r.text

    def set_app_network(self, package: str, enabled: bool) -> tuple[bool, str]:
        r = self.shell("cmd", "connectivity", "set-package-networking-enabled", "true" if enabled else "false",
                       package, timeout=15)
        return r.ok and "Exception" not in r.text and "Error" not in r.text and "Unknown" not in r.text, r.text

    # -- definições do telemóvel ------------------------------------------------
    def setting(self, kind: str, key: str, value: str) -> bool:
        return self.shell("settings", "put", kind, key, value, timeout=10).ok

    def toggle_wifi(self, on: bool) -> bool:
        return self.shell("svc", "wifi", "enable" if on else "disable", timeout=10).ok

    def toggle_data(self, on: bool) -> bool:
        return self.shell("svc", "data", "enable" if on else "disable", timeout=10).ok

    def toggle_airplane(self, on: bool) -> tuple[bool, str]:
        r = self.shell("cmd", "connectivity", "airplane-mode", "enable" if on else "disable", timeout=10)
        if r.ok and "Exception" not in r.text and "Unknown" not in r.text:
            return True, r.text
        self.setting("global", "airplane_mode_on", "1" if on else "0")
        r2 = self.shell("am", "broadcast", "-a", "android.intent.action.AIRPLANE_MODE", timeout=10)
        return (r2.ok and "Security" not in r2.text and "denied" not in r2.text.lower()), r2.text

    def set_dark_mode(self, mode: str) -> bool:
        """mode: yes | no | auto."""
        return self.shell("cmd", "uimode", "night", mode, timeout=10).ok

    def set_rotation(self, mode: str) -> bool:
        """mode: auto | 0 | 1 | 2 | 3 (0 vertical, 1 horizontal esq., 2 invertido, 3 horizontal dir.)."""
        if mode == "auto":
            return self.setting("system", "accelerometer_rotation", "1")
        ok = self.setting("system", "accelerometer_rotation", "0")
        return self.setting("system", "user_rotation", mode) and ok

    def set_font_scale(self, scale: str) -> bool:
        return self.setting("system", "font_scale", scale)

    def set_show_touches(self, on: bool) -> bool:
        return self.setting("system", "show_touches", "1" if on else "0")

    def set_stay_awake(self, on: bool) -> bool:
        return self.shell("svc", "power", "stayon", "true" if on else "false", timeout=10).ok

    # -- ficheiros ------------------------------------------------------------
    def pull_to(self, remote: str, dest: Path, timeout: float = 180) -> Path:
        """`adb pull` para a pasta temporária e só depois move para `dest` (pasta criada só agora)."""
        tmp = paths.tmp_dir() / ("pull_%d_%s" % (int(time.time() * 1000), dest.name))
        r = self.run("pull", remote, str(tmp), timeout=timeout)
        if not r.ok or not tmp.exists():
            raise AdbError("pull_failed", r.text)
        return paths.store(tmp, dest)

    def export_apks(self, package: str, app_name: str) -> list[Path]:
        remotes = self.apk_paths(package)
        if not remotes:
            raise AdbError("not_installed", package)
        outs = []
        for rp in remotes:
            name = Path(rp).name
            dest = paths.app_dir(app_name) / "apk" / ("%s_%s" % (paths.stamp(), name) if name != "base.apk"
                                                    else "%s_%s.apk" % (package, paths.stamp()))
            outs.append(self.pull_to(rp, dest))
        return outs

    def screenshot(self, label: str = "") -> Path:
        """Captura de ecrã: screencap + pull (com alternativa em /data/local/tmp)."""
        last = ""
        for remote in ("/sdcard/apkit_cap.png", "/data/local/tmp/apkit_cap.png"):
            r = self.shell("screencap", "-p", remote, timeout=20)
            if not r.ok:
                last = r.text
                continue
            size = self.remote_size(remote)
            if not size:
                last = "screencap criou um ficheiro vazio"
                continue
            try:
                return self.pull_to(remote, paths.out_file(label, "captura", "png"), timeout=60)
            finally:
                self.shell("rm", remote, timeout=8)
        raise AdbError("screencap_failed", last)


# ===========================================================================
# Gravação de vídeo
# ===========================================================================

REC_MESSAGES = {  # causa -> (pt, en) com a acção a tomar
    "permission": ("O telemóvel recusou escrever o vídeo (permissões). Experimenta outra pasta ou grava com o scrcpy.",
                   "The phone refused to write the video (permissions). Try another folder or record with scrcpy."),
    "encoder": ("O codificador de vídeo do telemóvel recusou o tamanho pedido. O APKit já tentou tamanhos menores sem sucesso.",
                "The phone's video encoder rejected the requested size. APKit already tried smaller sizes."),
    "storage": ("O telemóvel não tem espaço livre. Liberta espaço e tenta de novo.",
                "The phone is out of storage. Free some space and retry."),
    "path": ("A pasta de destino no telemóvel não existe ou não é acessível.",
             "The destination folder on the phone does not exist or is not accessible."),
    "usage": ("O comando screenrecord deste Android não aceitou as opções. Usa a gravação com scrcpy.",
              "This Android's screenrecord rejected the options. Use scrcpy recording."),
    "secure": ("A app marcou o ecrã como protegido (FLAG_SECURE), por isso não pode ser gravado.",
               "The app marked the screen as secure (FLAG_SECURE), so it cannot be recorded."),
    "no_binary": ("Este telemóvel não tem o comando screenrecord. Usa a gravação com scrcpy.",
                  "This phone has no screenrecord command. Use scrcpy recording."),
    "killed": ("O screenrecord foi terminado pelo sistema antes de começar (ColorOS pode matar processos do shell).",
               "screenrecord was killed by the system before starting (ColorOS may kill shell processes)."),
    "unknown": ("O screenrecord terminou sem criar o vídeo.", "screenrecord ended without creating the video."),
    "empty": ("O vídeo ficou vazio no telemóvel (a gravação foi interrompida antes de gravar imagem).",
              "The video is empty on the phone (recording was interrupted before capturing frames)."),
    "pull": ("Não consegui copiar o vídeo do telemóvel para o PC.", "Could not copy the video from the phone to the PC."),
    "device": ("O telemóvel desligou-se durante a gravação.", "The phone disconnected during recording."),
}


class RecorderError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail

    def message(self, lang: str = "pt") -> str:
        pt, en = REC_MESSAGES.get(self.code, REC_MESSAGES["unknown"])
        base = pt if lang == "pt" else en
        d = self.detail.strip()
        return base + (("\n\n" + d[-600:]) if d else "")


class Recorder:
    """adb shell screenrecord com diagnóstico, alternativas e paragem limpa.

    Porque é que a gravação falhava ("failed to stat remote object ...")? O screenrecord saía
    logo ao arrancar (por exemplo o codificador recusava o tamanho nativo do ecrã) e o
    APKit só descobria quando tentava copiar um ficheiro que nunca existiu, sem mostrar o
    erro do screenrecord. Agora: (1) a saída do screenrecord é capturada; (2) o arranque
    só conta como bem-sucedido se o processo continua vivo e o ficheiro existe no telemóvel;
    (3) se falhar, tenta tamanhos mais pequenos e outras pastas; (4) a paragem usa SIGINT no
    telemóvel e espera que o ficheiro estabilize; (5) acima de 3 minutos o APKit continua
    com um novo segmento.
    """

    LIMIT = 180  # o screenrecord do Android pára aos 180 s
    START_WAIT = 2.5

    def __init__(self, adb: Adb, label: str = "", wh: tuple[int, int] | None = None) -> None:
        self.adb = adb
        self.serial = adb.serial
        self.label = label
        self.wh = wh
        self.started = time.time()
        self.stamp = paths.stamp()
        self.segments: list[dict] = []  # {remote, proc, out(list), t0}
        self.attempt: dict = {}
        self.stopping = False
        self.error: RecorderError | None = None
        self._lock = threading.Lock()

    # -- estratégias -----------------------------------------------------------
    def _attempts(self) -> list[dict]:
        wh = self.wh
        out = [{"size": "", "rate": "6000000", "dir": "/sdcard"}]
        if wh:
            out.append({"size": parsers.scaled_size(wh[0], wh[1], 1280), "rate": "4000000", "dir": "/sdcard"})
            out.append({"size": parsers.scaled_size(wh[0], wh[1], 720), "rate": "3000000", "dir": "/sdcard/Download"})
        else:
            out.append({"size": "720x1280", "rate": "3000000", "dir": "/sdcard/Download"})
        out.append({"size": "720x1280", "rate": "2000000", "dir": "/data/local/tmp"})
        return out

    def _spawn(self, att: dict, index: int) -> dict:
        remote = "%s/apkit_rec_%s_%d.mp4" % (att["dir"], self.stamp, index)
        cmd = [self.adb.path or "adb"]
        if self.serial:
            cmd += ["-s", self.serial]
        cmd += ["shell", "screenrecord"]
        if att["size"]:
            cmd += ["--size", att["size"]]
        cmd += ["--bit-rate", att["rate"], "--time-limit", str(self.LIMIT), remote]
        seg = {"remote": remote, "out": [], "t0": time.time(), "cmd": cmd}
        seg["proc"] = tools.popen(cmd)

        def drain():
            try:
                for raw in iter(seg["proc"].stdout.readline, b""):
                    seg["out"].append(raw.decode("utf-8", "replace").rstrip())
            except Exception:
                pass

        threading.Thread(target=drain, daemon=True).start()
        return seg

    def start(self) -> None:
        """Arranca (bloqueante, ~3 s). Levanta RecorderError com a causa se nada funcionar."""
        last_out, last_code = "", "unknown"
        for att in self._attempts():
            seg = self._spawn(att, 1)
            t0 = time.time()
            while time.time() - t0 < self.START_WAIT and seg["proc"].poll() is None:
                time.sleep(0.1)
            time.sleep(0.2)
            out = "\n".join(seg["out"])
            if seg["proc"].poll() is None:
                if self._remote_exists(seg["remote"]):
                    self.attempt = att
                    self.segments = [seg]
                    self.started = time.time()
                    return
                self._kill_remote()
                out = out or "o ficheiro nunca foi criado no telemóvel"
            last_out = out
            last_code = parsers.diagnose_screenrecord(out, seg["proc"].poll())
            if parsers.classify_adb_error(out) in ("no_device", "unauthorized", "offline"):
                raise RecorderError("device", out)
        raise RecorderError(last_code, last_out)

    def _remote_exists(self, remote: str) -> bool:
        r = self.adb.sh("ls '%s' 2>&1" % remote, timeout=8)
        return r.ok and "No such file" not in r.out and remote.split("/")[-1] in r.out

    # -- estado ------------------------------------------------------------------
    @property
    def proc(self):
        return self.segments[-1]["proc"] if self.segments else None

    @property
    def running(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    @property
    def elapsed(self) -> float:
        return time.time() - self.started

    def tick(self) -> None:
        """Chamar a cada ~0.5 s: passa ao segmento seguinte quando o limite de 3 min é atingido."""
        if self.stopping or self.error or not self.segments:
            return
        seg = self.segments[-1]
        rc = seg["proc"].poll()
        if rc is None:
            return
        out = "\n".join(seg["out"])
        if rc == 0 and time.time() - seg["t0"] > self.LIMIT - 5:
            try:
                self.segments.append(self._spawn(self.attempt, len(self.segments) + 1))
            except Exception as e:  # pragma: no cover
                self.error = RecorderError("unknown", str(e))
            return
        code = parsers.diagnose_screenrecord(out, rc)
        if parsers.classify_adb_error(out) in ("no_device", "offline", "unauthorized"):
            code = "device"
        self.error = RecorderError(code, out or "o screenrecord terminou inesperadamente (código %s)" % rc)

    # -- paragem -------------------------------------------------------------------
    def _kill_remote(self) -> None:
        """SIGINT no telemóvel: é isto que faz o screenrecord fechar o mp4 como deve ser."""
        r = self.adb.shell("pkill", "-2", "screenrecord", timeout=8)
        if not r.ok:
            r = self.adb.sh("kill -2 $(pidof screenrecord)", timeout=8)
        if not r.ok:
            self.adb.shell("killall", "-2", "screenrecord", timeout=8)

    def _wait_size_stable(self, remote: str, timeout: float = 8.0) -> int:
        last, same, t0 = -1, 0, time.time()
        while time.time() - t0 < timeout:
            size = self.adb.remote_size(remote) or 0
            if size > 0 and size == last:
                same += 1
                if same >= 2:
                    return size
            else:
                same = 0
            last = size
            time.sleep(0.5)
        return max(last, 0)

    def finish(self) -> list[Path]:
        """Pára, espera que o ficheiro seja escrito, copia para o PC e limpa o telemóvel."""
        with self._lock:
            self.stopping = True
            cur = self.segments[-1] if self.segments else None
            if cur and cur["proc"].poll() is None:
                for _ in range(3):
                    self._kill_remote()
                    try:
                        cur["proc"].wait(timeout=6)
                        break
                    except subprocess.TimeoutExpired:
                        continue
                if cur["proc"].poll() is None:
                    cur["proc"].terminate()
            time.sleep(0.5)
            results: list[Path] = []
            last_err: RecorderError | None = self.error
            for i, seg in enumerate(self.segments, 1):
                size = self._wait_size_stable(seg["remote"])
                if size <= 0:
                    last_err = RecorderError("empty", "\n".join(seg["out"]))
                    continue
                suffix = "" if i == 1 else "_parte%d" % i
                dest = paths.out_file(self.label, "video", "mp4", suffix=suffix)
                try:
                    p = self.adb.pull_to(seg["remote"], dest, timeout=300)
                except AdbError as e:
                    last_err = RecorderError("pull", e.detail)
                    continue
                finally:
                    self.adb.shell("rm", seg["remote"], timeout=8)
                try:
                    head = p.open("rb").read(16)
                except OSError:
                    head = b""
                if p.stat().st_size == 0 or not parsers.is_mp4(head):
                    last_err = RecorderError("empty", "ficheiro local inválido: %s" % p.name)
                    continue
                results.append(p)
            if not results:
                raise last_err or RecorderError("unknown")
            return results

    def abort(self) -> None:
        try:
            if self.running:
                self._kill_remote()
                self.proc.terminate()
        except Exception:
            pass


class ScrcpyRecorder:
    """Alternativa: `scrcpy --no-playback --record ficheiro.mkv` (não usa o screenrecord do telemóvel).

    Usa Matroska (.mkv) porque continua legível mesmo que o processo seja terminado à força.
    """

    def __init__(self, adb: Adb, label: str = "", extra: list[str] | None = None) -> None:
        self.adb = adb
        self.label = label
        self.extra = extra or []
        self.started = time.time()
        self.tmp = paths.tmp_dir() / ("scrcpy_rec_%d.mkv" % int(time.time() * 1000))
        self.proc: subprocess.Popen | None = None
        self.out: list[str] = []
        self.error: RecorderError | None = None
        self.stopping = False

    def start(self) -> None:
        scr = tools.find_tool("scrcpy")
        if not scr:
            raise RecorderError("no_binary", "scrcpy não encontrado")
        cmd = [scr]
        if self.adb.serial:
            cmd += ["-s", self.adb.serial]
        cmd += ["--no-playback", "--no-control", "--record", str(self.tmp)] + self.extra
        env = {"ADB": self.adb.path} if self.adb.path else None
        self.proc = tools.popen(cmd, env=env)

        def drain():
            try:
                for raw in iter(self.proc.stdout.readline, b""):
                    self.out.append(raw.decode("utf-8", "replace").rstrip())
            except Exception:
                pass

        threading.Thread(target=drain, daemon=True).start()
        t0 = time.time()
        while time.time() - t0 < 4 and self.proc.poll() is None:
            time.sleep(0.2)
        if self.proc.poll() is not None:
            raise RecorderError(parsers.diagnose_screenrecord("\n".join(self.out), self.proc.poll()), "\n".join(self.out))
        self.started = time.time()

    @property
    def running(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    @property
    def elapsed(self) -> float:
        return time.time() - self.started

    def tick(self) -> None:
        if not self.stopping and not self.running and not self.error:
            self.error = RecorderError("unknown", "\n".join(self.out[-10:]))

    def finish(self) -> list[Path]:
        self.stopping = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        time.sleep(0.3)
        if not self.tmp.exists() or self.tmp.stat().st_size == 0:
            raise RecorderError("empty", "\n".join(self.out[-10:]))
        return [paths.store(self.tmp, paths.out_file(self.label, "video", "mkv"))]

    def abort(self) -> None:
        try:
            if self.running:
                self.proc.terminate()
        except Exception:
            pass


class LogStream:
    """`adb logcat` em segundo plano; as linhas vão para uma queue."""

    def __init__(self, adb: Adb, out) -> None:
        self.serial = adb.serial
        self.out = out
        self.proc: subprocess.Popen | None = None
        self.alive = False
        cmd = [adb.path or "adb"]
        if self.serial:
            cmd += ["-s", self.serial]
        cmd += ["logcat", "-v", "threadtime", "-b", "main", "-b", "system", "-b", "crash", "-T", "1"]
        self.proc = tools.popen(cmd)
        self.alive = True
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            assert self.proc and self.proc.stdout
            for raw in iter(self.proc.stdout.readline, b""):
                self.out.put((self, raw.decode("utf-8", "replace").rstrip("\r\n")))
        except Exception:
            pass
        finally:
            self.alive = False
            self.out.put((self, None))  # sinal: terminou (telemóvel desligado?)

    def stop(self) -> None:
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
        except Exception:
            pass
        self.alive = False
