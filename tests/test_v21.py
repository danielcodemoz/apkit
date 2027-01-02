"""Testes v0.2.1: migração de definições, diagnóstico, limites de memória e geometria em vários tamanhos/escalas."""
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.path.dirname(__file__))
from ui_helpers import FAKE, close_app, make_app, needs_x, pump, wait_until  # noqa: E402


def test_old_configs_migrate_to_embedded_mirror():
    from apkit import config as cfgmod

    # v0.2.0 (schema 2): modo seguro de janela própria foi só da v0.2.1; a v0.2.2 volta ao ecrã incorporado
    c = cfgmod.Config.from_json({"schema": 2, "mirror_mode": "embedded", "mirror_auto_open": True, "right_click": "back",
                                 "experimental": True})
    assert (c.mirror_mode, c.mirror_auto_open, c.experimental, c.schema) == ("embedded", True, False, 5)
    assert c.right_click == "menu"
    # v0.2.1 (schema 3) com janela separada: passa a incorporado
    c3 = cfgmod.Config.from_json({"schema": 3, "mirror_mode": "window", "mirror_auto_open": False})
    assert c3.mirror_mode == "embedded" and c3.mirror_auto_open and c3.schema == 5
    # v0.2.2: a escolha do utilizador é respeitada
    c4 = cfgmod.Config.from_json({"schema": 4, "mirror_mode": "window", "mirror_auto_open": False})
    assert c4.mirror_mode == "window" and not c4.mirror_auto_open
    assert cfgmod.Config().mirror_mode == "embedded" and cfgmod.Config().mirror_auto_open
    assert cfgmod.Config.from_json({"mirror_mode": "bogus"}).mirror_mode == "embedded"
    assert cfgmod.Config.from_json({"tools_prefer": "bogus"}).tools_prefer == "system"


@pytest.mark.skipif(os.name == "nt", reason="usa o adb falso (script)")
def test_diagnostic_collect_without_ui(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "ad"))
    monkeypatch.setenv("APKIT_DOWNLOADS", str(tmp_path / "dl"))
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "st"))
    monkeypatch.setenv("APKIT_ADB", str(FAKE / "adb"))
    monkeypatch.setenv("APKIT_SCRCPY", str(FAKE / "scrcpy"))
    from apkit import diagnostics, paths, tools
    from apkit.adbclient import Adb

    tools._cache.clear()
    paths.scrcpy_log_file().write_text("ERROR: boom\n", encoding="utf-8")
    files = diagnostics.collect(Adb(), {"Janela": "1x1"})
    assert "ERROR: boom" in files["scrcpy_ultimo.log"] and "Janela: 1x1" in files["sistema.txt"]
    assert "scrcpy 5.0.1" in files["ferramentas.txt"] and "0a1b2c3d" in files["adb_devices.txt"]
    z = diagnostics.build(Adb())
    assert zipfile.is_zipfile(z)


@pytest.mark.skipif(os.name == "nt", reason="usa scripts de shell")
def test_scrcpy_flags_are_checked_in_selfcheck(tmp_path, monkeypatch):
    """O selfcheck corre o scrcpy com as opções reais e apanha 'unrecognized option'."""
    from apkit import selfcheck

    bad = tmp_path / "scrcpy"
    bad.write_text("#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 'scrcpy 5.0.1'; exit 0; fi\n"
                   "echo \"scrcpy: unrecognized option '--window-title'\" >&2\nexit 1\n")
    bad.chmod(0o755)
    monkeypatch.setenv("APKIT_SCRCPY", str(bad))
    monkeypatch.setenv("APKIT_ADB", str(FAKE / "adb"))
    from apkit import tools

    tools._cache.clear()
    res, prob = {}, []
    selfcheck._check_scrcpy_flags(res, prob)
    assert prob and "unrecognized option" in prob[0]
    ok = tmp_path / "ok"
    ok.write_text("#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 'scrcpy 5.0.1'; exit 0; fi\necho 'ERROR: no device' >&2\nexit 1\n")
    ok.chmod(0o755)
    monkeypatch.setenv("APKIT_SCRCPY", str(ok))
    tools._cache.clear()
    res, prob = {}, []
    selfcheck._check_scrcpy_flags(res, prob)
    assert not prob and set(res["scrcpy_flag_checks"]) == {"window", "embedded"}


@needs_x
def test_memory_is_bounded(tmp_path, monkeypatch):
    """Muitas linhas de log, pausa e terminal não fazem a memória crescer sem limite."""
    a = make_app(tmp_path, monkeypatch)
    try:
        assert wait_until(a, lambda: a.device_ready, 40)
        a.show_page("errors")
        pump(a, 0.3)
        rss0 = _rss_mb()
        a.paused = True
        for i in range(40000):
            a.add_log("error", "E/Tag: linha %d com algum texto para ocupar memória" % i, "Tag", "raw %d" % i)
        assert len(a.log_store) <= a.log_store.maxlen and len(a.pending) <= 5000
        a.paused = False
        a.pending.clear()
        for i in range(8000):
            a.add_log("error", "E/Tag: x %d" % i, "Tag", "raw")
        pump(a, 0.5)
        assert len(a.log_store) <= a.cfg.log_max_lines
        n_lines = int(float(a.log_box._textbox.index("end-1c").split(".")[0]))
        assert n_lines <= a.cfg.log_max_lines + 600
        for k in a.hist.values():
            assert k.maxlen == 60
        assert _rss_mb() - rss0 < 80
    finally:
        close_app(a)


def _rss_mb():
    if sys.platform.startswith("linux"):
        for ln in open("/proc/self/status"):
            if ln.startswith("VmRSS"):
                return int(ln.split()[1]) / 1024
    return 0.0


@needs_x
@pytest.mark.parametrize("w,h,scale", [(1024, 768, "1.0"), (1366, 768, "1.25"), (1920, 1080, "1.5")])
def test_layout_has_no_overlaps_or_cut_text(w, h, scale, tmp_path):
    """Corre tools/qa_layout.py (verificador de geometria) em 3 tamanhos/escalas."""
    env = dict(os.environ)
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "qa_layout.py"), str(w), str(h), scale, str(tmp_path)],
                       capture_output=True, text=True, timeout=240, env=env)
    assert r.returncode == 0, r.stdout[-2500:] + r.stderr[-800:]


@needs_x
def test_no_feature_is_hidden_by_default(tmp_path, monkeypatch):
    """A v0.2.1 não esconde nada: macros, cópia/restauro, rede/idioma por app, inspecção, cor, copiar ecrã, ecrã inteiro."""
    from apkit import widgets

    shown = []
    monkeypatch.setattr(widgets.PopupMenu, "show", lambda self, x, y: shown.append(self))
    a = make_app(tmp_path, monkeypatch)
    try:
        assert wait_until(a, lambda: a.device_ready, 40)
        e = a.cfg.apps[0]
        a.app_menu(e, a.cards[e.package].b_more)
        texts = " | ".join(i.get("text", "") for i in shown[-1].items)
        from apkit.i18n import T

        for k in ("more.locale", "more.net_off", "more.net_on", "more.backup", "more.restore"):
            assert T(k) in texts, k
        a.mirror_context(10, 10, use_point=False)
        texts = " | ".join(i.get("text", "") for i in shown[-1].items)
        for k in ("ctx.inspect", "ctx.color", "ctx.coords", "ctx.copy_screen", "tool.fullscreen"):
            assert T(k) in texts, k
        a.show_page("device")
        assert wait_until(a, lambda: hasattr(a, "term_in") and a.term_in.winfo_exists(), 4)
        assert T("macro.open") in " ".join(w.cget("text") for w in _all_buttons(a.pages["device"]))
    finally:
        close_app(a)


def _all_buttons(w, out=None):
    import customtkinter as ctk

    out = [] if out is None else out
    for c in w.winfo_children():
        if isinstance(c, ctk.CTkButton):
            out.append(c)
        _all_buttons(c, out)
    return out
