"""Funções puras que interpretam a saída do adb (fáceis de testar)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

# --------------------------------------------------------------------------
# adb devices -l
# --------------------------------------------------------------------------


@dataclass
class Device:
    serial: str
    state: str  # device | unauthorized | offline | no permissions | ...
    model: str = ""
    product: str = ""
    transport_id: str = ""

    @property
    def ready(self) -> bool:
        return self.state == "device"


_KV = re.compile(r"(\w+):(\S+)")


def parse_devices(output: str) -> list[Device]:
    devices: list[Device] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.startswith("List of devices") or line.startswith("*") or line.startswith("adb server"):
            continue
        parts = line.split(None, 2)
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        rest = parts[2] if len(parts) > 2 else ""
        if state == "no" and rest.startswith("permissions"):
            state = "no permissions"
            rest = rest[len("permissions"):]
        kv = dict(_KV.findall(rest))
        devices.append(
            Device(
                serial=serial,
                state=state,
                model=kv.get("model", "").replace("_", " "),
                product=kv.get("product", ""),
                transport_id=kv.get("transport_id", ""),
            )
        )
    return devices


def pick_device(devices: list[Device]) -> Device | None:
    """Escolhe o primeiro telemóvel pronto; senão o primeiro da lista."""
    for d in devices:
        if d.ready:
            return d
    return devices[0] if devices else None


KNOWN_MODELS = {
    "CPH2669": "OPPO A40",
}


def friendly_model(marketname: str, model: str) -> str:
    """Nome amigável: nome comercial do telemóvel, ou o modelo."""
    name = (marketname or "").strip()
    if name:
        return name
    m = (model or "").strip().replace("_", " ")
    return KNOWN_MODELS.get(m, m) or "Android"


# --------------------------------------------------------------------------
# dumpsys package <pkg>
# --------------------------------------------------------------------------

_VC = re.compile(r"versionCode=(\d+)")
_VN = re.compile(r"versionName=([^\s]+)")


@dataclass
class PkgInfo:
    version_name: str
    version_code: int


def parse_dumpsys_version(output: str, package: str = "") -> PkgInfo | None:
    """Versão instalada no telemóvel, ou None se a app não está instalada."""
    if not output or "Unable to find package" in output:
        return None
    text = output
    if package:
        i = text.find("Package [%s]" % package)
        if i >= 0:
            text = text[i:]
        elif "Packages:" not in text:
            return None
    m_user = re.search(r"User 0:.*?installed=(true|false)", text)
    if m_user and m_user.group(1) == "false":
        return None
    mc = _VC.search(text)
    if not mc:
        return None
    mn = _VN.search(text[mc.start():])
    return PkgInfo(mn.group(1) if mn else "?", int(mc.group(1)))


# --------------------------------------------------------------------------
# resultados de comandos
# --------------------------------------------------------------------------

_FAIL = re.compile(r"Failure\s*\[([^\]]*)\]")


@dataclass
class InstallResult:
    ok: bool
    code: str = ""  # ex.: INSTALL_FAILED_UPDATE_INCOMPATIBLE
    raw: str = ""


def parse_install_result(output: str) -> InstallResult:
    text = output.strip()
    m = _FAIL.search(text)
    if m:
        code = m.group(1).split(":")[0].strip()
        return InstallResult(False, code, text)
    if re.search(r"^Success\b", text, re.M):
        return InstallResult(True, "", text)
    if "unauthorized" in text:
        return InstallResult(False, "UNAUTHORIZED", text)
    if "no devices" in text or "device not found" in text or "offline" in text:
        return InstallResult(False, "NO_DEVICE", text)
    if "more than one device" in text:
        return InstallResult(False, "MULTIPLE_DEVICES", text)
    return InstallResult(False, "UNKNOWN", text)


def parse_success(output: str) -> bool:
    return bool(re.search(r"^Success\b", output.strip(), re.M))


def parse_monkey_ok(output: str) -> bool:
    if "No activities found" in output or "monkey aborted" in output or "Error" in output:
        return False
    return "Events injected: 1" in output or "Events injected" in output


# --------------------------------------------------------------------------
# processos do telemóvel
# --------------------------------------------------------------------------


def parse_ps_pids(output: str, package: str) -> set[int]:
    """PIDs de `ps -A -o PID,NAME` cujo nome é o pacote (ou pacote:serviço)."""
    pids: set[int] = set()
    for raw in output.splitlines():
        parts = raw.split()
        if len(parts) < 2 or not parts[0].isdigit():
            continue
        name = parts[-1]
        if name == package or name.startswith(package + ":"):
            pids.add(int(parts[0]))
    return pids


def parse_pidof(output: str) -> set[int]:
    return {int(x) for x in output.split() if x.isdigit()}


# --------------------------------------------------------------------------
# logcat (-v threadtime)
# --------------------------------------------------------------------------

_THREADTIME = re.compile(
    r"^(?P<date>\d\d-\d\d)\s+(?P<time>\d\d:\d\d:\d\d\.\d+)\s+(?P<pid>\d+)\s+(?P<tid>\d+)\s+"
    r"(?P<level>[VDIWEFAS])\s+(?P<tag>.*?)\s*:\s?(?P<msg>.*)$"
)


@dataclass
class LogLine:
    raw: str
    time: str = ""
    pid: int = 0
    level: str = ""
    tag: str = ""
    msg: str = ""


def parse_logcat_line(line: str) -> LogLine | None:
    line = line.rstrip("\r\n")
    m = _THREADTIME.match(line)
    if not m:
        return None
    return LogLine(
        raw=line,
        time=m.group("time"),
        pid=int(m.group("pid")),
        level=m.group("level"),
        tag=m.group("tag"),
        msg=m.group("msg"),
    )


CRASH_MARKERS = (
    "FATAL EXCEPTION",
    "AndroidRuntime",
    "ANR in",
    "Fatal signal",
    "*** *** ***",
    "Process: ",
    "backtrace:",
    "Force finishing",
)


def classify_log_line(
    line: LogLine,
    pids: set[int],
    package: str = "",
    include_warnings: bool = False,
) -> str | None:
    """Devolve 'crash', 'error', 'warn' ou None (linha a ignorar).

    Mantém só linhas do app seleccionado (pelo pid, ou que mencionem o pacote)
    com nível erro/fatal e tudo o que é falha grave ("FATAL EXCEPTION", ANR...).
    Sem app seleccionado (package vazio) aceita erros de todo o telemóvel.
    """
    mine = True
    if package:
        mine = line.pid in pids or package in line.msg or package in line.tag
    if not mine:
        return None
    text = line.tag + " " + line.msg
    if line.level in ("E", "F", "A"):
        if any(k in text for k in CRASH_MARKERS) or line.level in ("F", "A"):
            return "crash"
        return "error"
    if any(k in text for k in ("FATAL EXCEPTION", "ANR in", "Fatal signal")):
        return "crash"
    if include_warnings and line.level == "W":
        return "warn"
    return None


# --------------------------------------------------------------------------
# relatório
# --------------------------------------------------------------------------


def build_report(
    *,
    version: str,
    device: str,
    android: str,
    serial: str,
    app_name: str,
    package: str,
    installed_version: str,
    apk_version: str,
    lines: list[str],
    when: datetime | None = None,
) -> str:
    when = when or datetime.now()
    head = [
        "APKit - relatório de erros",
        "=" * 40,
        "Data/hora      : %s" % when.strftime("%Y-%m-%d %H:%M:%S"),
        "APKit          : %s" % version,
        "Telemóvel      : %s (Android %s)" % (device or "?", android or "?"),
        "Série          : %s" % (serial or "?"),
        "App            : %s (%s)" % (app_name or "(todas)", package or "-"),
        "Versão no tel. : %s" % (installed_version or "não instalado"),
        "Versão do APK  : %s" % (apk_version or "-"),
        "Linhas         : %d" % len(lines),
        "=" * 40,
        "",
    ]
    return "\n".join(head + lines) + "\n"


def safe_filename(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_") or "app"
