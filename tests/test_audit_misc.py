"""Auditoria: configuração, nomes de ficheiros no Windows, colisões de destino e pacotes divididos."""
import json
import zipfile
from pathlib import Path

import pytest

from apkit import bundle, config, paths


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "ad"))
    monkeypatch.setenv("APKIT_DOWNLOADS", str(tmp_path / "dl"))
    return tmp_path


def test_config_with_utf8_bom_is_read(env):
    f = paths.config_file()
    f.write_bytes(b"\xef\xbb\xbf" + json.dumps({"lang": "en", "apps": [{"name": "X", "package": "com.x.y"}]}).encode())
    c = config.load_config()
    assert c.lang == "en" and [a.package for a in c.apps] == ["com.x.y"]


@pytest.mark.parametrize("body", ["[]", '"texto"', "42", "null", '{"apps": 5}', '{"apps": {"a": 1}}'])
def test_config_wrong_json_types_do_not_crash(env, body):
    paths.config_file().write_text(body, encoding="utf-8")
    c = config.load_config()  # não pode levantar AttributeError/TypeError no arranque
    assert c.lang == "pt"


def test_corrupt_config_is_kept_as_bad(env):
    f = paths.config_file()
    f.write_text("{not json", encoding="utf-8")
    config.load_config()
    assert f.with_suffix(".json.bad").read_text(encoding="utf-8") == "{not json"


def test_config_dedupes_packages_and_validates_mirror_size(env):
    c = config.Config.from_json({"mirror_max_size": -5, "apps": [
        {"name": "A", "package": "com.a.b"}, {"name": "B", "package": "com.a.b"}, {"name": "C", "package": "com.c.d"}]})
    assert [a.name for a in c.apps] == ["A", "C"]
    assert c.mirror_max_size == 1024


@pytest.mark.parametrize("raw,want", [
    ("CON", "_CON"), ("nul.txt", "_nul.txt"), ("com1", "_com1"), ("Meu Prédio", "Meu Prédio"),
    ("a:b?c", "a_b_c"), ("fim. ", "fim"), ("", "Dispositivo"), ("x" * 300, "x" * 100),
])
def test_safe_dirname_windows_rules(raw, want):
    assert paths.safe_dirname(raw) == want


def test_store_never_overwrites(env):
    dest = paths.storage_root() / "App" / "video.mp4"
    got = []
    for i in range(3):
        tmp = paths.tmp_dir() / ("t%d.bin" % i)
        tmp.write_bytes(b"%d" % i)
        got.append(paths.store(tmp, dest))
    assert [p.name for p in got] == ["video.mp4", "video_1.mp4", "video_2.mp4"]
    assert [p.read_bytes() for p in got] == [b"0", b"1", b"2"]


def _fake_apk(path: Path):
    """Zip mínimo; o read_apk real é substituído nos testes que precisam dele."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("AndroidManifest.xml", b"x")


def test_bundle_paths_follow_what_was_really_extracted(env, monkeypatch):
    """Nomes de entrada com caracteres inválidos no Windows são limpos pelo zipfile; o plano tem de usar o caminho real."""
    z = env / "app.apks"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("splits/base-master.apk", b"a")
        zf.writestr("splits/../../escape.apk", b"b")  # tentativa de sair da pasta temporária
    seen = []

    class Info:
        package, label, version_name, version_code = "com.x.y", "X", "1", 1

    monkeypatch.setattr(bundle, "read_apk", lambda p: (seen.append(p), Info())[1])
    plan = bundle.plan_install(str(z))
    try:
        root = Path(plan.tmpdir).resolve()
        assert plan.apks and all(Path(a).resolve().is_relative_to(root) for a in plan.apks)
        assert all(Path(a).is_file() for a in plan.apks)
    finally:
        plan.cleanup()


def test_setup_logging_rotates_and_logs_uncaught_exceptions(env):
    import logging
    import logging.handlers
    import sys
    import threading

    from apkit import ui

    root = logging.getLogger()
    before = list(root.handlers)
    old_hook, old_thook = sys.excepthook, threading.excepthook
    try:
        ui.setup_logging()
        ui.setup_logging()  # idempotente: um só handler
        mine = [h for h in root.handlers if isinstance(h, logging.handlers.RotatingFileHandler)]
        assert len(mine) == 1 and mine[0].maxBytes == 1_000_000 and mine[0].backupCount == 2
        try:
            raise RuntimeError("falha-de-teste")
        except RuntimeError:
            sys.excepthook(*sys.exc_info())
        for h in mine:
            h.flush()
        assert "falha-de-teste" in paths.log_file().read_text(encoding="utf-8")
    finally:
        for h in list(root.handlers):
            if h not in before:
                root.removeHandler(h)
                h.close()
        sys.excepthook, threading.excepthook = old_hook, old_thook


def test_bug_bundle_failure_leaves_no_partial_zip(env):
    from apkit import exports

    class Boom:
        def run(self, *a, **k):
            raise RuntimeError("adb caiu")

    with pytest.raises(RuntimeError):
        exports.bug_bundle(Boom(), app_name="X", package="", report_text="r", rows=[], device_text="d", screenshot=False)
    assert not list(paths.tmp_dir().glob("bundle_*.zip"))


def test_log_png_height_is_bounded_for_huge_lines():
    from apkit import exports

    rows = [("error", "x" * 5000) for _ in range(160)]
    im = exports.render_log_png(rows, "t", "s")
    assert im.height <= 90 + 22 * exports.MAX_PNG_LINES + 30
    assert im.width == 1400
