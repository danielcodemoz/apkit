import os
import json
import zipfile

import pytest

from apkit import bundle
from apkit.axml import ApkError
from test_axml import build_manifest


def _apk(z, name, package="com.example.demo", **kw):
    z.writestr(name, _apk_bytes(package, **kw))


def _apk_bytes(package, **kw):
    import io

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("AndroidManifest.xml", build_manifest(True, package, kw.get("vname", "3.0"), kw.get("vcode", 30)))
    return buf.getvalue()


def test_choose_splits_filters_abis():
    names = ["splits/base-master.apk", "splits/base-arm64_v8a.apk", "splits/base-armeabi_v7a.apk",
             "splits/base-x86_64.apk", "splits/base-xxhdpi.apk", "splits/base-pt.apk"]
    got = bundle.choose_splits(names, ["arm64-v8a", "armeabi-v7a"])
    assert "splits/base-arm64_v8a.apk" in got and "splits/base-armeabi_v7a.apk" not in got
    assert "splits/base-x86_64.apk" not in got and "splits/base-xxhdpi.apk" in got and "splits/base-pt.apk" in got


def test_apks_bundle(tmp_path):
    p = tmp_path / "demo.apks"
    with zipfile.ZipFile(p, "w") as z:
        _apk(z, "splits/base-master.apk")
        _apk(z, "splits/base-arm64_v8a.apk")
        _apk(z, "splits/base-x86.apk")
        z.writestr("toc.pb", b"x")
    plan = bundle.plan_install(str(p), ["arm64-v8a"])
    try:
        assert plan.package == "com.example.demo" and plan.version == "3.0"
        assert [os.path.basename(x) for x in plan.apks] == ["base-master.apk", "base-arm64_v8a.apk"]
    finally:
        plan.cleanup()


def test_xapk_with_obb(tmp_path):
    p = tmp_path / "game.xapk"
    with zipfile.ZipFile(p, "w") as z:
        _apk(z, "com.example.demo.apk")
        _apk(z, "config.arm64_v8a.apk")
        z.writestr("Android/obb/com.example.demo/main.1.com.example.demo.obb", b"obb")
        z.writestr("manifest.json", json.dumps({
            "package_name": "com.example.demo", "name": "Game",
            "split_apks": [{"file": "com.example.demo.apk", "id": "base"}, {"file": "config.arm64_v8a.apk", "id": "x"}],
            "expansions": [{"file": "Android/obb/com.example.demo/main.1.com.example.demo.obb",
                            "install_path": "Android/obb/com.example.demo/main.1.com.example.demo.obb"}]}))
    plan = bundle.plan_install(str(p), ["arm64-v8a"])
    try:
        assert plan.label == "Game" and len(plan.apks) == 2 and plan.obbs[0][1].startswith("/sdcard/Android/obb/")
    finally:
        plan.cleanup()


def test_bad_bundles(tmp_path):
    assert bundle.is_bundle("X.APKS") and bundle.is_bundle("a.xapk") and not bundle.is_bundle("a.apk")
    bad = tmp_path / "bad.apks"
    bad.write_bytes(b"nope")
    with pytest.raises(ApkError):
        bundle.plan_install(str(bad))
    empty = tmp_path / "e.xapk"
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("readme.txt", "x")
    with pytest.raises(ApkError):
        bundle.plan_install(str(empty))
