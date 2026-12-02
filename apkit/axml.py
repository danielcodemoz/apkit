"""Leitor mínimo de AndroidManifest.xml binário (AXML) em Python puro.

Não precisa do Android SDK nem de aapt: abre o .apk (zip), lê o manifesto
binário e devolve pacote, versão, SDK mínimo/alvo e ABIs incluídas.
"""
from __future__ import annotations

import struct
import zipfile
from dataclasses import dataclass, field

RES_STRING_POOL = 0x0001
RES_XML_START_ELEMENT = 0x0102
RES_XML_END_ELEMENT = 0x0103
RES_XML_RESOURCE_MAP = 0x0180

TYPE_REFERENCE = 0x01
TYPE_STRING = 0x03
TYPE_INT_DEC = 0x10
TYPE_INT_HEX = 0x11
TYPE_BOOLEAN = 0x12

# ids de recursos do android:* usados quando o nome do atributo vem vazio
_RES_NAMES = {
    0x0101021B: "versionCode",
    0x0101021C: "versionName",
    0x0101020C: "minSdkVersion",
    0x01010270: "targetSdkVersion",
    0x01010001: "label",
    0x01010572: "versionCodeMajor",
}


class ApkError(Exception):
    pass


@dataclass
class ApkInfo:
    package: str = ""
    version_name: str = ""
    version_code: int = 0
    min_sdk: int = 0
    target_sdk: int = 0
    label: str = ""
    debuggable: bool = False
    activities: list[str] = field(default_factory=list)
    permissions: list[str] = field(default_factory=list)
    launcher: str = ""
    abis: list[str] = field(default_factory=list)
    path: str = ""

    @property
    def version_text(self) -> str:
        if not self.version_name and not self.version_code:
            return "?"
        return self.version_name or str(self.version_code)


def _read_string_pool(data: bytes, off: int) -> tuple[list[str], int]:
    _type, _hs, size, count, _style_count, flags, strings_start, _styles_start = struct.unpack_from(
        "<HHIIIIII", data, off
    )
    utf8 = bool(flags & 0x100)
    offsets = struct.unpack_from("<%dI" % count, data, off + 28)
    base = off + strings_start
    out: list[str] = []
    for o in offsets:
        p = base + o
        try:
            if utf8:
                n = data[p]
                p += 1
                if n & 0x80:
                    n = ((n & 0x7F) << 8) | data[p]
                    p += 1
                n = data[p]
                p += 1
                if n & 0x80:
                    n = ((n & 0x7F) << 8) | data[p]
                    p += 1
                out.append(data[p : p + n].decode("utf-8", "replace"))
            else:
                n = struct.unpack_from("<H", data, p)[0]
                p += 2
                if n & 0x8000:
                    n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]
                    p += 2
                out.append(data[p : p + n * 2].decode("utf-16-le", "replace"))
        except (IndexError, struct.error):
            out.append("")
    return out, size


def parse_manifest(data: bytes) -> ApkInfo:
    if len(data) < 8 or struct.unpack_from("<H", data, 0)[0] != 0x0003:
        raise ApkError("Manifesto inválido (não é AXML)")
    info = ApkInfo()
    strings: list[str] = []
    resmap: list[int] = []
    off = 8
    seen_manifest = False
    cur_activity = ""
    filt_actions: set[str] = set()
    filt_cats: set[str] = set()
    while off + 8 <= len(data):
        ctype, _hs, csize = struct.unpack_from("<HHI", data, off)
        if csize < 8:
            break
        if ctype == RES_STRING_POOL:
            strings, _ = _read_string_pool(data, off)
        elif ctype == RES_XML_RESOURCE_MAP:
            n = (csize - 8) // 4
            resmap = list(struct.unpack_from("<%dI" % n, data, off + 8))
        elif ctype == RES_XML_START_ELEMENT:
            name_idx = struct.unpack_from("<I", data, off + 20)[0]
            attr_start, attr_size, attr_count = struct.unpack_from("<HHH", data, off + 24)
            name = strings[name_idx] if 0 <= name_idx < len(strings) else ""
            attrs: dict[str, tuple[int, int, int]] = {}
            a0 = off + 16 + attr_start
            for i in range(attr_count):
                ao = a0 + i * (attr_size or 20)
                _ns, an, raw, _sz, _r0, dtype, ddata = struct.unpack_from("<IIIHBBI", data, ao)
                aname = strings[an] if 0 <= an < len(strings) else ""
                if not aname and 0 <= an < len(resmap):
                    aname = _RES_NAMES.get(resmap[an], "")
                attrs[aname] = (raw, dtype, ddata)

            def sval(key: str) -> str:
                if key not in attrs:
                    return ""
                raw, dtype, ddata = attrs[key]
                if dtype == TYPE_STRING and 0 <= ddata < len(strings):
                    return strings[ddata]
                if raw != 0xFFFFFFFF and 0 <= raw < len(strings):
                    return strings[raw]
                if dtype in (TYPE_INT_DEC, TYPE_INT_HEX):
                    return str(ddata)
                return ""

            def ival(key: str) -> int:
                if key not in attrs:
                    return 0
                _raw, dtype, ddata = attrs[key]
                return ddata if dtype in (TYPE_INT_DEC, TYPE_INT_HEX, TYPE_BOOLEAN) else 0

            if name == "manifest" and not seen_manifest:
                seen_manifest = True
                info.package = sval("package")
                info.version_name = sval("versionName")
                info.version_code = ival("versionCode")
                major = ival("versionCodeMajor")
                if major:
                    info.version_code |= major << 32
            elif name == "uses-sdk":
                info.min_sdk = ival("minSdkVersion")
                info.target_sdk = ival("targetSdkVersion")
            elif name == "application":
                _raw, dtype, _d = attrs.get("label", (0, 0, 0))
                if dtype == TYPE_STRING:
                    info.label = sval("label")
                info.debuggable = ival("debuggable") != 0
            elif name in ("uses-permission", "uses-permission-sdk-23"):
                perm = sval("name")
                if perm and perm not in info.permissions:
                    info.permissions.append(perm)
            elif name in ("activity", "activity-alias"):
                n = sval("name")
                cur_activity = (info.package + n) if n.startswith(".") else (n if "." in n else info.package + "." + n)
                if name == "activity" and cur_activity not in info.activities:
                    info.activities.append(cur_activity)
            elif name == "intent-filter":
                filt_actions, filt_cats = set(), set()
            elif name == "action":
                filt_actions.add(sval("name"))
            elif name == "category":
                filt_cats.add(sval("name"))
        elif ctype == RES_XML_END_ELEMENT:
            name_idx = struct.unpack_from("<I", data, off + 20)[0]
            name = strings[name_idx] if 0 <= name_idx < len(strings) else ""
            if name == "intent-filter" and cur_activity and not info.launcher:
                if "android.intent.action.MAIN" in filt_actions and "android.intent.category.LAUNCHER" in filt_cats:
                    info.launcher = cur_activity
            elif name in ("activity", "activity-alias"):
                cur_activity = ""
        off += csize
    if not info.package:
        raise ApkError("Pacote não encontrado no manifesto")
    return info


def read_apk(path: str) -> ApkInfo:
    """Lê pacote/versão de um .apk. Levanta ApkError se não for um APK válido."""
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "AndroidManifest.xml" not in names:
                raise ApkError("Não é um APK (falta AndroidManifest.xml)")
            info = parse_manifest(z.read("AndroidManifest.xml"))
            abis = sorted({n.split("/")[1] for n in names if n.startswith("lib/") and n.count("/") >= 2})
            info.abis = abis
    except zipfile.BadZipFile as e:
        raise ApkError("Ficheiro não é um APK válido") from e
    except OSError as e:
        raise ApkError(str(e)) from e
    except (struct.error, IndexError) as e:
        raise ApkError("Manifesto ilegível") from e
    info.path = path
    return info
