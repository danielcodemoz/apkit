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


LEVEL_ORDER = {"crash": 0, "error": 1, "warn": 2, "info": 3}

# Ruído do sistema: etiquetas (tags) do ColorOS/OPPO, serviços do Google e do Android que despejam erros sem relação com a
# app testada (p. ex. NameNotFoundException do próprio pacote logo a seguir à instalação). Só conta quando a linha NÃO vem
# do processo da app; as falhas reais (FATAL EXCEPTION, ANR, AndroidRuntime) nunca são ruído.
NOISE_TAGS = frozenset(t.lower() for t in (
    "SatelliteAppTracker", "AppCache", "HealthPackageChangesMonitor", "NotificationPrefHelper", "MidiService",
    "OplusAppQuickStart", "GmscoreIpa", "WorkSourceUtil", "Icing", "Finsky", "OplusQConfigSetting", "HCPackageInfoUtils",
    "PackageUtils", "PackageManagerServiceUtilsExtImpl", "OplusDexoptUtils", "QosSceneRecognizer", "OplusThermalStats",
    "SchedAssist", "ashmem", "OplusPredictiveBackController", "OplusBracketLog", "IJankManager", "UAH_CLIENT",
    "runtime_flags"))
NOISE_TAG_PREFIXES = ("oplus", "coloros", "heytap")
REAL_CRASH_MARKERS = ("FATAL EXCEPTION", "ANR in", "Fatal signal", "AndroidRuntime")


def is_system_noise(line: LogLine, pids: set[int], package: str = "") -> bool:
    """True para linhas de ruído do sistema (não são da app nem falhas reais). Função pura, testada."""
    if line.pid in pids:
        return False  # o processo da própria app: nunca é ruído
    text = line.tag + " " + line.msg
    if any(k in text for k in REAL_CRASH_MARKERS) or line.level in ("F", "A"):
        return False
    tag = line.tag.strip().lower()
    if tag in NOISE_TAGS or tag.startswith(NOISE_TAG_PREFIXES):
        return True
    if "NameNotFoundException" in line.msg:  # Play Protect/ColorOS a perguntar pelo pacote depois de instalar
        return True
    return False


def classify_log_line(
    line: LogLine,
    pids: set[int],
    package: str = "",
    include_warnings: bool = False,
    min_level: str = "",
) -> str | None:
    """Devolve 'crash', 'error', 'warn', 'info' ou None (linha a ignorar).

    Mantém só linhas do app seleccionado (pelo pid, ou que mencionem o pacote).
    `min_level`: 'crash' (só falhas), 'error' (por omissão), 'warn' (+avisos) ou
    'info' (+informação, só do app). Sem app seleccionado (package vazio) aceita
    erros de todo o telemóvel (nunca informação, para não inundar).
    """
    level = min_level or ("warn" if include_warnings else "error")
    if level not in LEVEL_ORDER:
        level = "error"
    mine = True
    if package:
        mine = line.pid in pids or package in line.msg or package in line.tag
    if not mine:
        return None
    text = line.tag + " " + line.msg
    crash = any(k in text for k in CRASH_MARKERS)
    kind: str | None = None
    if line.level in ("F", "A"):
        kind = "crash"
    elif line.level == "E":
        kind = "crash" if crash else "error"
    elif any(k in text for k in ("FATAL EXCEPTION", "ANR in", "Fatal signal")):
        kind = "crash"
    elif line.level == "W":
        kind = "warn"
    elif line.level in ("I", "D", "V") and package:
        kind = "info"
    if kind is None:
        return None
    return kind if LEVEL_ORDER[kind] <= LEVEL_ORDER[level] else None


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


# --------------------------------------------------------------------------
# informação do telemóvel
# --------------------------------------------------------------------------


def parse_battery(output: str) -> dict:
    """`dumpsys battery` -> {level, status, temp_c, powered}."""
    d: dict = {}
    for raw in output.splitlines():
        line = raw.strip()
        if ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        d[k] = v
    out: dict = {}
    try:
        out["level"] = int(d["level"])
    except (KeyError, ValueError):
        pass
    try:
        out["temp_c"] = int(d["temperature"]) / 10.0
    except (KeyError, ValueError):
        pass
    status = {"2": "charging", "3": "discharging", "4": "not_charging", "5": "full"}.get(d.get("status", ""), "")
    if status:
        out["status"] = status
    out["powered"] = any(d.get(k) == "true" for k in ("AC powered", "USB powered", "Wireless powered"))
    return out


def parse_df(output: str) -> dict:
    """`df -k /data` (ou `df /data`) -> {total, used, avail} em bytes."""
    lines = [x for x in output.splitlines() if x.strip()]
    for line in reversed(lines):
        parts = line.split()
        nums = [p for p in parts[1:4] if p.isdigit()]
        if len(nums) == 3:
            total, used, avail = (int(n) * 1024 for n in nums)
            return {"total": total, "used": used, "avail": avail}
    return {}


def parse_wm_size(output: str) -> tuple[int, int] | None:
    """`wm size` -> (largura, altura); o 'Override' tem prioridade."""
    best = None
    for m in re.finditer(r"(Physical|Override) size:\s*(\d+)x(\d+)", output):
        val = (int(m.group(2)), int(m.group(3)))
        if m.group(1) == "Override" or best is None:
            best = val
    return best


def parse_wm_density(output: str) -> int | None:
    best = None
    for m in re.finditer(r"(Physical|Override) density:\s*(\d+)", output):
        if m.group(1) == "Override" or best is None:
            best = int(m.group(2))
    return best


def input_text_chunks(value: str) -> list[str]:
    """Texto para `adb shell input text`, em pedaços.

    O `input text` do Android troca `%s` por espaço e não tem escape para `%`: um `%` literal seguido de
    `s` tem de ir noutro comando (senão virava um espaço). Os espaços passam a `%s`."""
    chunks: list[str] = []
    cur = ""
    literal_pct = False  # o último carácter de `cur` é um `%` escrito pelo utilizador
    for ch in value:
        if ch == " ":
            cur += "%s"
            literal_pct = False
        elif ch == "s" and literal_pct:
            chunks.append(cur)
            cur, literal_pct = "s", False
        else:
            cur += ch
            literal_pct = ch == "%"
    if cur:
        chunks.append(cur)
    return chunks


def parse_pm_path(output: str) -> list[str]:
    return [x.strip()[len("package:"):] for x in output.splitlines() if x.strip().startswith("package:")]


def parse_file_size(output: str) -> int | None:
    """Tamanho de `stat -c %s f` ou de `ls -l f`; None se o ficheiro não existe."""
    text = output.strip()
    if not text or "No such file" in text or "not found" in text:
        return None
    if text.isdigit():
        return int(text)
    m = re.search(r"^[-lrwxsStT]{10}\S*\s+\d+\s+\S+\s+\S+\s+(\d+)\s", text, re.M)
    return int(m.group(1)) if m else None


def parse_abilist(output: str) -> list[str]:
    return [x for x in re.split(r"[,\s]+", output.strip()) if x]


# --------------------------------------------------------------------------
# dumpsys package (detalhe)
# --------------------------------------------------------------------------


@dataclass
class PkgDetails:
    package: str = ""
    version_name: str = ""
    version_code: int = 0
    min_sdk: int = 0
    target_sdk: int = 0
    uid: str = ""
    first_install: str = ""
    last_update: str = ""
    installer: str = ""
    code_path: str = ""
    abi: str = ""
    debuggable: bool = False
    flags: list = None  # type: ignore[assignment]
    requested: list = None  # type: ignore[assignment]
    runtime: dict = None  # type: ignore[assignment]  # permissão -> concedida
    install_perms: dict = None  # type: ignore[assignment]
    activities: list = None  # type: ignore[assignment]

    def __post_init__(self):
        self.flags = self.flags or []
        self.requested = self.requested or []
        self.runtime = self.runtime or {}
        self.install_perms = self.install_perms or {}
        self.activities = self.activities or []


def parse_package_details(output: str, package: str) -> PkgDetails | None:
    if not output or "Unable to find package" in output:
        return None
    i = output.find("Package [%s]" % package)
    if i < 0:
        return None
    text = output[i:]
    # termina no próximo "Package [" de outro pacote, ou numa secção de topo
    m_next = re.search(r"\n(?:  Package \[|[A-Z][^\n]*:\n)", text[10:])
    if m_next:
        text = text[: 10 + m_next.start()]
    d = PkgDetails(package=package)

    def g(pat: str, cast=str):
        m = re.search(pat, text)
        if not m:
            return cast()
        try:
            return cast(m.group(1))
        except ValueError:
            return cast()

    d.version_code = g(r"versionCode=(\d+)", int)
    d.version_name = g(r"versionName=(\S+)")
    d.min_sdk = g(r"minSdk=(\d+)", int)
    d.target_sdk = g(r"targetSdk=(\d+)", int)
    d.uid = g(r"userId=(\d+)")
    d.first_install = g(r"firstInstallTime=([^\n]+)").strip()
    d.last_update = g(r"lastUpdateTime=([^\n]+)").strip()
    inst = g(r"installerPackageName=(\S+)")
    d.installer = "" if inst == "null" else inst
    d.code_path = g(r"codePath=(\S+)")
    d.abi = g(r"primaryCpuAbi=(\S+)")
    fl = re.search(r"\n\s+flags=\[([^\]]*)\]", text)
    d.flags = fl.group(1).split() if fl else []
    d.debuggable = "DEBUGGABLE" in d.flags

    section = ""
    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("requested permissions:"):
            section = "req"
            continue
        if s.startswith("install permissions:"):
            section = "inst"
            continue
        if s.startswith("runtime permissions:"):
            section = "run"
            continue
        if s.endswith(":") and not s.startswith("android.") and not s.startswith("com."):
            section = ""
            continue
        if section == "req":
            m = re.match(r"^([\w.]+)(?::\s.*)?$", s)  # o Android 13+ pode acrescentar «: restricted=true» ao nome
            if m:
                d.requested.append(m.group(1))
        elif section in ("inst", "run"):
            m = re.match(r"^([\w.]+): granted=(true|false)", s)
            if m:
                (d.runtime if section == "run" else d.install_perms)[m.group(1)] = m.group(2) == "true"
            elif s and not m:
                section = "" if not re.match(r"^[\w.]+:", s) else section
    # actividades do resolver (só as que têm intent-filter)
    acts = []
    for m in re.finditer(r"\s%s/(\S+) filter" % re.escape(package), output):
        n = m.group(1)
        n = package + n if n.startswith(".") else n
        if n not in acts:
            acts.append(n)
    d.activities = acts
    return d


def human_bytes(n: float) -> str:
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024
    return "%.1f TB" % n


# --------------------------------------------------------------------------
# erros do adb e ligação sem fios
# --------------------------------------------------------------------------


def classify_adb_error(text: str) -> str:
    """Código curto para mensagens de erro do adb: no_device|unauthorized|offline|more_than_one|''."""
    t = (text or "").lower()
    if "unauthorized" in t:
        return "unauthorized"
    if "more than one device" in t:
        return "more_than_one"
    if "device offline" in t:
        return "offline"
    if "no devices" in t or re.search(r"device ('[^']*' )?not found", t) or "no such device" in t \
            or "device disconnected" in t or "device still authorizing" in t:
        return "no_device"
    return ""


def parse_pair_result(output: str) -> tuple[bool, str]:
    t = output.strip()
    if "Successfully paired" in t:
        return True, t
    return False, t


def parse_connect_result(output: str) -> tuple[bool, str]:
    t = output.strip()
    ok = ("connected to" in t or "already connected" in t) and "failed" not in t and "cannot" not in t
    return ok, t


HOSTPORT_RE = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3}|[A-Za-z0-9._-]+):(\d{2,5})$")


def valid_hostport(s: str) -> bool:
    m = HOSTPORT_RE.match(s.strip())
    return bool(m) and 1 <= int(m.group(2)) <= 65535


# --------------------------------------------------------------------------
# screenrecord: diagnóstico da saída de erro
# --------------------------------------------------------------------------


def diagnose_screenrecord(output: str, rc: int | None = None) -> str:
    """Código da causa provável: permission|encoder|storage|usage|secure|no_binary|killed|unknown."""
    t = (output or "").lower()
    if "permission denied" in t or "operation not permitted" in t or "eacces" in t:
        return "permission"
    if "no space left" in t or "enospc" in t:
        return "storage"
    if "no such file or directory" in t and "screenrecord" not in t.split("no such file")[0][-40:]:
        return "path"
    if any(k in t for k in ("unable to configure", "configure failed", "unsupported", "mediacodec", "codec",
                           "encoder", "invalid argument", "err=-", "illegalargument", "try --size")):
        return "encoder"
    if "usage:" in t or "unknown option" in t or "invalid option" in t:
        return "usage"
    if "secure" in t or "flag_secure" in t:
        return "secure"
    if "not found" in t and "screenrecord" in t:
        return "no_binary"
    if rc in (137, 143, -9, -15):
        return "killed"
    return "unknown"


def scaled_size(width: int, height: int, long_edge: int) -> str:
    """Tamanho WxH com o lado maior limitado a `long_edge` (números pares, mantém proporção)."""
    scale = min(1.0, long_edge / float(max(width, height)))
    w = max(2, int(width * scale) // 2 * 2)
    h = max(2, int(height * scale) // 2 * 2)
    return "%dx%d" % (w, h)


def is_mp4(header: bytes) -> bool:
    return len(header) >= 12 and header[4:8] == b"ftyp"


# --------------------------------------------------------------------------
# ficheiros, memória, ecrã, orientação
# --------------------------------------------------------------------------


@dataclass
class RemoteFile:
    name: str
    is_dir: bool = False
    size: int = 0
    date: str = ""
    perm: str = ""
    link: str = ""


_LS = re.compile(
    r"^(?P<perm>[dlcbps-][rwxsStT?-]{8,9})[.+@]?\s+(?:\d+\s+)?(?:(?P<owner>\S+)\s+(?P<group>\S+)\s+)?"
    r"(?:(?P<size>\d+)\s+)?(?P<date>\d{4}-\d{2}-\d{2})\s+(?P<time>\d{1,2}:\d{2})\s+(?P<name>.+?)\s*$"
)


def parse_ls(output: str) -> list[RemoteFile]:
    """`ls -la` do Android (toybox) -> lista de ficheiros/pastas (pastas primeiro, por nome)."""
    items: list[RemoteFile] = []
    for raw in output.splitlines():
        m = _LS.match(raw.strip())
        if not m:
            continue
        name = m.group("name")
        link = ""
        if m.group("perm").startswith("l") and " -> " in name:
            name, link = name.split(" -> ", 1)
        if name in (".", ".."):
            continue
        is_dir = m.group("perm").startswith("d") or (bool(link) and link.endswith("/"))
        items.append(RemoteFile(name, is_dir, int(m.group("size") or 0), m.group("date") + " " + m.group("time"),
                                m.group("perm"), link))
    items.sort(key=lambda f: (not f.is_dir, f.name.lower()))
    return items


def ls_error(output: str) -> str:
    low = output.lower()
    if "permission denied" in low:
        return "permission"
    if "no such file" in low:
        return "missing"
    if "not a directory" in low:
        return "notdir"
    return ""


def join_remote(base: str, name: str) -> str:
    return (base.rstrip("/") + "/" + name) if base != "/" else "/" + name


def parent_remote(path: str) -> str:
    p = path.rstrip("/")
    if not p or "/" not in p:
        return "/"
    return p.rsplit("/", 1)[0] or "/"


def parse_meminfo(output: str) -> dict:
    """`cat /proc/meminfo` -> {total, avail, used} em bytes."""
    d: dict = {}
    for line in output.splitlines():
        m = re.match(r"(\w+):\s+(\d+)\s*kB", line)
        if m:
            d[m.group(1)] = int(m.group(2)) * 1024
    out: dict = {}
    if "MemTotal" in d:
        out["total"] = d["MemTotal"]
        avail = d.get("MemAvailable", d.get("MemFree", 0))
        out["avail"] = avail
        out["used"] = d["MemTotal"] - avail
    return out


def parse_pss(output: str) -> int | None:
    """`dumpsys meminfo <pacote>` -> PSS total em bytes."""
    m = re.search(r"TOTAL PSS:\s*([\d,.]+)", output) or re.search(r"^\s*TOTAL\s+([\d,.]+)", output, re.M)
    if not m:
        return None
    try:
        return int(re.sub(r"[,.]", "", m.group(1))) * 1024
    except ValueError:
        return None


def parse_orientation(output: str) -> int | None:
    """0..3 a partir de `dumpsys input` (SurfaceOrientation) ou `dumpsys window` (mCurrentRotation)."""
    m = re.search(r"SurfaceOrientation:\s*(\d)", output)
    if m:
        return int(m.group(1))
    m = re.search(r"mCurrentRotation=ROTATION_(\d+)", output)
    if m:
        return {"0": 0, "90": 1, "180": 2, "270": 3}.get(m.group(1))
    m = re.search(r"mCurrentRotation=(\d)", output)
    return int(m.group(1)) if m else None


def parse_screen_state(output: str) -> bool | None:
    """True = ecrã ligado. `dumpsys power`: mWakefulness=Awake|Asleep|Dozing, Display Power: state=ON|OFF."""
    m = re.search(r"mWakefulness=(\w+)", output)
    if m:
        return m.group(1).lower() == "awake"
    m = re.search(r"Display Power: state=(\w+)", output)
    if m:
        return m.group(1).upper() == "ON"
    return None


def parse_density_override(output: str) -> int | None:
    m = re.search(r"Override density:\s*(\d+)", output)
    return int(m.group(1)) if m else None


# --------------------------------------------------------------------------
# CPU e hierarquia de UI (uiautomator)
# --------------------------------------------------------------------------


def parse_cpu_stat(output: str) -> tuple[int, int] | None:
    """Primeira linha de /proc/stat -> (total, parado)."""
    for line in output.splitlines():
        if line.startswith("cpu "):
            try:
                v = [int(x) for x in line.split()[1:]]
            except ValueError:
                return None
            if len(v) < 4:
                return None
            idle = v[3] + (v[4] if len(v) > 4 else 0)
            return sum(v[:8]), idle
    return None


def cpu_percent(prev: tuple[int, int] | None, cur: tuple[int, int] | None) -> float | None:
    if not prev or not cur or cur[0] <= prev[0]:
        return None
    dt, di = cur[0] - prev[0], cur[1] - prev[1]
    return max(0.0, min(100.0, 100.0 * (dt - di) / dt))


@dataclass
class UiNode:
    cls: str = ""
    text: str = ""
    rid: str = ""
    desc: str = ""
    package: str = ""
    bounds: tuple = (0, 0, 0, 0)
    clickable: bool = False
    depth: int = 0

    @property
    def area(self) -> int:
        x1, y1, x2, y2 = self.bounds
        return max(x2 - x1, 0) * max(y2 - y1, 0)

    @property
    def short_class(self) -> str:
        return self.cls.rsplit(".", 1)[-1]


_BOUNDS = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


def parse_ui_dump(xml: str) -> list[UiNode]:
    """XML do `uiautomator dump` -> lista plana de nós (com profundidade)."""
    import xml.etree.ElementTree as ET

    i = xml.find("<?xml")
    j = xml.find("<hierarchy")
    start = i if i >= 0 else j
    if start < 0:
        return []
    end = xml.rfind("</hierarchy>")
    body = xml[start:end + len("</hierarchy>")] if end >= 0 else xml[start:]
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return []
    out: list[UiNode] = []

    def walk(el, depth):
        for ch in el:
            if ch.tag != "node":
                continue
            m = _BOUNDS.fullmatch(ch.get("bounds", ""))
            b = tuple(int(x) for x in m.groups()) if m else (0, 0, 0, 0)
            out.append(UiNode(ch.get("class", ""), ch.get("text", ""), ch.get("resource-id", ""),
                              ch.get("content-desc", ""), ch.get("package", ""), b,
                              ch.get("clickable") == "true", depth))
            walk(ch, depth + 1)

    walk(root, 0)
    return out


def node_at(nodes: list[UiNode], x: int, y: int) -> UiNode | None:
    """O nó mais pequeno (mais fundo) que contém o ponto."""
    best: UiNode | None = None
    for n in nodes:
        x1, y1, x2, y2 = n.bounds
        if x1 <= x < x2 and y1 <= y < y2 and n.area > 0:
            if best is None or n.area < best.area or (n.area == best.area and n.depth >= best.depth):
                best = n
    return best


def device_point(px: float, py: float, host_w: float, host_h: float, dev_w: int, dev_h: int) -> tuple[int, int]:
    """Posição no ecrã do APKit (relativa ao espelho) -> pixel do telemóvel."""
    if host_w <= 0 or host_h <= 0:
        return 0, 0
    x = int(max(0.0, min(1.0, px / host_w)) * (dev_w - 1))
    y = int(max(0.0, min(1.0, py / host_h)) * (dev_h - 1))
    return x, y


def fit_aspect(avail_w: int, avail_h: int, dev_w: int, dev_h: int) -> tuple[int, int]:
    """Maior caixa com a proporção do telemóvel que cabe em avail_w x avail_h."""
    if dev_w <= 0 or dev_h <= 0 or avail_w <= 0 or avail_h <= 0:
        return max(avail_w, 1), max(avail_h, 1)
    s = min(avail_w / dev_w, avail_h / dev_h)
    return max(int(dev_w * s), 1), max(int(dev_h * s), 1)


def parse_quick_state(output: str) -> dict:
    """Saída de `settings get ...` (8 linhas, ver Adb.quick_state) -> estados dos interruptores rápidos."""
    lines = [x.strip() for x in output.splitlines()]
    lines += [""] * (8 - len(lines))

    def b(v: str) -> bool | None:
        return None if v in ("", "null") else v not in ("0", "false")

    night = lines[6].lower()
    try:
        fs = float(lines[7])
    except ValueError:
        fs = 1.0
    return {
        "airplane": b(lines[0]), "touches": b(lines[1]), "autorotate": b(lines[2]), "wifi": b(lines[3]),
        "data": b(lines[4]), "awake": (lines[5] not in ("", "0", "null")), "dark": ("yes" in night) if night else None,
        "font_scale": fs,
    }
