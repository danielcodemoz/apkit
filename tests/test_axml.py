"""Testa o leitor de AXML com um manifesto binário gerado no próprio teste."""
import struct
import zipfile

import pytest

from apkit import axml


def _pool(strings, utf8):
    data = b""
    offs = []
    for s in strings:
        offs.append(len(data))
        if utf8:
            b = s.encode("utf-8")
            data += bytes([len(s)]) + bytes([len(b)]) + b + b"\x00"
        else:
            data += struct.pack("<H", len(s)) + s.encode("utf-16-le") + b"\x00\x00"
    while len(data) % 4:
        data += b"\x00"
    hdr = 28 + 4 * len(strings)
    size = hdr + len(data)
    flags = 0x100 if utf8 else 0
    out = struct.pack("<HHIIIIII", 1, 28, size, len(strings), 0, flags, hdr, 0)
    out += b"".join(struct.pack("<I", o) for o in offs) + data
    return out


def _start(name_i, attrs):
    # attrs: [(name_idx, type, data, raw)]
    body = struct.pack("<IIHHHHHH", 0xFFFFFFFF, name_i, 20, 20, len(attrs), 0, 0, 0)
    for n, t, d, raw in attrs:
        body += struct.pack("<IIIHBBI", 0xFFFFFFFF, n, raw, 8, 0, t, d)
    return struct.pack("<HHIII", 0x102, 16, 16 + len(body), 1, 0xFFFFFFFF) + body


def build_manifest(utf8=True, package="com.example.demo", vname="2.5.1", vcode=42):
    strings = ["versionCode", "versionName", "package", "minSdkVersion", "targetSdkVersion", "manifest", "uses-sdk",
               package, vname]
    chunks = _pool(strings, utf8)
    chunks += _start(5, [(2, 3, 7, 7), (0, 0x10, vcode, 0xFFFFFFFF), (1, 3, 8, 8)])
    chunks += _start(6, [(3, 0x10, 24, 0xFFFFFFFF), (4, 0x10, 35, 0xFFFFFFFF)])
    return struct.pack("<HHI", 3, 8, 8 + len(chunks)) + chunks


@pytest.mark.parametrize("utf8", [True, False])
def test_parse_manifest(utf8):
    info = axml.parse_manifest(build_manifest(utf8))
    assert info.package == "com.example.demo"
    assert info.version_name == "2.5.1"
    assert info.version_code == 42
    assert info.min_sdk == 24 and info.target_sdk == 35


def test_read_apk_with_abis(tmp_path):
    p = tmp_path / "demo.apk"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("AndroidManifest.xml", build_manifest())
        z.writestr("lib/arm64-v8a/libx.so", b"x")
        z.writestr("lib/x86_64/libx.so", b"x")
    info = axml.read_apk(str(p))
    assert info.package == "com.example.demo" and info.abis == ["arm64-v8a", "x86_64"]
    assert info.version_text == "2.5.1"


def test_invalid_files(tmp_path):
    bad = tmp_path / "bad.apk"
    bad.write_bytes(b"not a zip")
    with pytest.raises(axml.ApkError):
        axml.read_apk(str(bad))
    z = tmp_path / "nomanifest.apk"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("a.txt", "x")
    with pytest.raises(axml.ApkError):
        axml.read_apk(str(z))
    with pytest.raises(axml.ApkError):
        axml.read_apk(str(tmp_path / "missing.apk"))
    with pytest.raises(axml.ApkError):
        axml.parse_manifest(b"\x00\x00\x00\x00")


def _end(name_i):
    return struct.pack("<HHIIIII", 0x103, 16, 24, 1, 0xFFFFFFFF, 0xFFFFFFFF, name_i)


def build_full_manifest(package="com.example.demo"):
    names = ["package", "versionName", "versionCode", "manifest", "uses-permission", "name", "application",
             "debuggable", "activity", "intent-filter", "action", "category", "android.permission.CAMERA",
             ".MainActivity", "android.intent.action.MAIN", "android.intent.category.LAUNCHER", package, "1.2"]
    chunks = _pool(names, True)
    chunks += _start(3, [(0, 3, 16, 16), (1, 3, 17, 17), (2, 0x10, 5, 0xFFFFFFFF)])
    chunks += _start(4, [(5, 3, 12, 12)]) + _end(4)
    chunks += _start(6, [(7, 0x12, 0xFFFFFFFF, 0xFFFFFFFF)])
    chunks += _start(8, [(5, 3, 13, 13)])
    chunks += _start(9, [])
    chunks += _start(10, [(5, 3, 14, 14)]) + _end(10)
    chunks += _start(11, [(5, 3, 15, 15)]) + _end(11)
    chunks += _end(9) + _end(8) + _end(6) + _end(3)
    return struct.pack("<HHI", 3, 8, 8 + len(chunks)) + chunks


def test_manifest_activities_permissions_launcher():
    info = axml.parse_manifest(build_full_manifest())
    assert info.package == "com.example.demo" and info.version_code == 5 and info.version_name == "1.2"
    assert info.permissions == ["android.permission.CAMERA"]
    assert info.activities == ["com.example.demo.MainActivity"]
    assert info.launcher == "com.example.demo.MainActivity"
    assert info.debuggable is True
