"""Operações de alto nível sobre o adb (todas bloqueantes: chamar em threads)."""
from __future__ import annotations

import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from . import parsers, paths, tools
from .parsers import Device, InstallResult, PkgInfo


class Adb:
    def __init__(self) -> None:
        self.serial: str | None = None

    # -- localização ------------------------------------------------------
    @property
    def path(self) -> str | None:
        return tools.find_tool("adb")

    def _base(self, serial: bool = True) -> list[str]:
        p = self.path
        if not p:
            raise FileNotFoundError("adb")
        cmd = [p]
        if serial and self.serial:
            cmd += ["-s", self.serial]
        return cmd

    def run(self, *args: str, timeout: float = 15.0, serial: bool = True) -> tools.Result:
        try:
            return tools.run(self._base(serial) + list(args), timeout=timeout)
        except FileNotFoundError:
            return tools.Result(127, "", "adb not found", missing=True)

    def shell(self, *args: str, timeout: float = 15.0) -> tools.Result:
        return self.run("shell", *args, timeout=timeout)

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

    def device_info(self, model: str = "") -> dict:
        def prop(name: str) -> str:
            r = self.shell("getprop", name, timeout=8)
            return r.out.strip() if r.ok else ""

        market = prop("ro.product.marketname") or prop("ro.vendor.oplus.market.name") or prop("ro.config.marketing_name")
        mdl = prop("ro.product.model") or model
        return {
            "name": parsers.friendly_model(market, mdl),
            "model": mdl,
            "android": prop("ro.build.version.release"),
            "abi": prop("ro.product.cpu.abi"),
        }

    # -- apps ----------------------------------------------------------------
    def package_info(self, package: str) -> PkgInfo | None:
        r = self.shell("dumpsys", "package", package, timeout=20)
        if not r.ok:
            return None
        return parsers.parse_dumpsys_version(r.out, package)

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

    def uninstall(self, package: str) -> tuple[bool, str]:
        r = self.run("uninstall", package, timeout=60)
        return parsers.parse_success(r.out), r.text

    def launch(self, package: str) -> tuple[bool, str]:
        r = self.shell("monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1", timeout=20)
        return parsers.parse_monkey_ok(r.text), r.text

    def force_stop(self, package: str) -> bool:
        return self.shell("am", "force-stop", package, timeout=15).ok

    def clear_data(self, package: str) -> tuple[bool, str]:
        r = self.shell("pm", "clear", package, timeout=30)
        return parsers.parse_success(r.out), r.text

    # -- captura / vídeo ------------------------------------------------------
    def screenshot(self, label: str = "") -> Path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = "%s%s.png" % (parsers.safe_filename(label) + "_" if label else "", ts)
        dest = paths.capturas() / name
        remote = "/sdcard/apkit_cap.png"
        r = self.shell("screencap", "-p", remote, timeout=20)
        if not r.ok:
            raise RuntimeError(r.text or "screencap failed")
        p = self.run("pull", remote, str(dest), timeout=60)
        self.shell("rm", remote, timeout=8)
        if not p.ok or not dest.exists():
            raise RuntimeError(p.text or "pull failed")
        return dest


class Recorder:
    """adb shell screenrecord, com paragem limpa (SIGINT no telemóvel)."""

    LIMIT = 180  # o screenrecord do Android pára aos 180 s

    def __init__(self, adb: Adb, label: str = "") -> None:
        self.adb = adb
        self.serial = adb.serial
        self.started = time.time()
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.remote = "/sdcard/apkit_rec_%s.mp4" % ts
        self.dest = paths.videos() / ("%s%s.mp4" % (parsers.safe_filename(label) + "_" if label else "", ts))
        self.proc: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def start(self) -> None:
        cmd = [self.adb.path or "adb"]
        if self.serial:
            cmd += ["-s", self.serial]
        cmd += ["shell", "screenrecord", "--time-limit", str(self.LIMIT), self.remote]
        self.proc = tools.popen(cmd)
        threading.Thread(target=self._drain, daemon=True).start()

    def _drain(self) -> None:
        try:
            assert self.proc and self.proc.stdout
            for _ in iter(self.proc.stdout.readline, b""):
                pass
        except Exception:
            pass

    @property
    def running(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    @property
    def elapsed(self) -> float:
        return time.time() - self.started

    def finish(self) -> Path:
        """Pára a gravação (se ainda a correr), traz o mp4 para o PC e limpa."""
        with self._lock:
            if self.running:
                r = self.adb.shell("pkill", "-SIGINT", "screenrecord", timeout=8)
                if not r.ok:
                    self.adb.shell("kill -2 $(pidof screenrecord)", timeout=8)
                try:
                    assert self.proc
                    self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.proc.terminate()
            time.sleep(0.8)  # o ficheiro precisa de ser fechado no telemóvel
            p = self.adb.run("pull", self.remote, str(self.dest), timeout=180)
            self.adb.shell("rm", self.remote, timeout=8)
            if not p.ok or not self.dest.exists():
                raise RuntimeError(p.text or "pull failed")
            return self.dest

    def abort(self) -> None:
        try:
            if self.running and self.proc:
                self.adb.shell("pkill", "-SIGINT", "screenrecord", timeout=5)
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
        cmd += ["logcat", "-v", "threadtime", "-T", "1"]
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
