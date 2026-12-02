"""Filtro do ruído do sistema no separador Erros."""
import pytest

from apkit import parsers as P
from tests.ui_helpers import close_app, make_app, needs_x, pump, wait_until

PKG = "com.meupredio.app"
TS = "12-02 14:01:32.123"


def L(pid, level, tag, msg):
    return P.parse_logcat_line("%s %5d %5d %s %s: %s" % (TS, pid, pid, level, tag, msg))


NOISE = [
    (777, "E", "SatelliteAppTracker", "foo"), (777, "E", "AppCache", "x " + PKG), (777, "E", "HealthPackageChangesMonitor", "x"),
    (777, "E", "NotificationPrefHelper", "x"), (777, "E", "MidiService", "x"), (777, "E", "OplusAppQuickStart", "x " + PKG),
    (777, "E", "GmscoreIpa", "x"), (777, "E", "WorkSourceUtil", "x"), (777, "E", "Icing", "x"), (777, "E", "Finsky", "x " + PKG),
    (777, "E", "OplusQConfigSetting", "x"), (777, "E", "HCPackageInfoUtils", "x"), (777, "E", "PackageUtils", "x"),
    (777, "E", "PackageManagerServiceUtilsExtImpl", "x"), (777, "E", "OplusDexoptUtils", "x"), (777, "E", "QosSceneRecognizer", "x"),
    (777, "E", "OplusThermalStats", "x"), (777, "E", "SchedAssist", "x"), (777, "E", "ashmem", "x"),
    (777, "E", "OplusPredictiveBackController", "x"), (777, "E", "OplusBracketLog", "x"), (777, "E", "IJankManager", "x"),
    (777, "E", "UAH_CLIENT", "x"), (777, "E", "runtime_flags", "x"),
    (777, "E", "SomethingElse", "android.content.pm.PackageManager$NameNotFoundException: " + PKG),
]


@pytest.mark.parametrize("pid,lvl,tag,msg", NOISE)
def test_known_system_noise_is_noise(pid, lvl, tag, msg):
    assert P.is_system_noise(L(pid, lvl, tag, msg), {4242}, PKG)


def test_own_process_and_real_crashes_are_never_noise():
    pids = {4242}
    assert not P.is_system_noise(L(4242, "E", "SchedAssist", "mine"), pids, PKG)  # pid da app
    assert not P.is_system_noise(L(777, "E", "AndroidRuntime", "FATAL EXCEPTION: main"), pids, PKG)
    assert not P.is_system_noise(L(777, "E", "ActivityManager", "ANR in " + PKG), pids, PKG)
    assert not P.is_system_noise(L(777, "F", "libc", "Fatal signal 11 (SIGSEGV)"), pids, PKG)
    assert not P.is_system_noise(L(777, "E", "MyAppTag", "something " + PKG), pids, PKG)  # tag desconhecida: não esconde


@needs_x
def test_ui_hides_noise_counts_visible_view_and_toggle(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)
    try:
        assert wait_until(app, lambda: app.device_ready, 40)
        app.select_app(PKG)
        app.show_page("errors")
        app.pids.add(4242)
        raw = lambda pid, lvl, tag, msg: "%s %5d %5d %s %s: %s" % (TS, pid, pid, lvl, tag, msg)
        lines = [raw(4242, "E", "MyApp", "own error"),
                 raw(777, "E", "SchedAssist", "noise " + PKG),
                 raw(777, "E", "Finsky", "noise2 " + PKG),
                 raw(777, "E", "Other", "NameNotFoundException " + PKG),
                 raw(4242, "E", "AndroidRuntime", "FATAL EXCEPTION: main")]
        for ln in lines:
            ll = P.parse_logcat_line(ln)
            kind = P.classify_log_line(ll, app.pids, PKG, min_level="info")
            assert kind
            app.accept_log(kind, ll.raw, P.is_system_noise(ll, app.pids, PKG))
        assert app.noise_n == 3
        assert app.counts["error"] == 1 and app.counts["crash"] == 1  # só o que está à vista
        shown = [t for k, t, tag, raw_, nz in app.log_store if app.visible(k, t, tag, nz)]
        assert len(shown) == 2 and all("noise" not in t for t in shown)
        app.render_log_header()
        assert "3 de ruído do sistema escondidas" in app.err_counts.cget("text")
        # ligar o ruído mostra tudo e actualiza os contadores
        app.noise_var.set(True)
        app.toggle_noise()
        assert app.counts["error"] == 4 and len(app.visible_rows()) == 5 and "escondidas" not in app.err_counts.cget("text")
        app.noise_var.set(False)
        app.toggle_noise()
        assert app.counts["error"] == 1 and len(app.visible_rows()) == 2
        # o relatório completo inclui tudo, o normal não
        from pathlib import Path
        saved = []
        monkeypatch.setattr(app, "saved_dialog", lambda *a, **k: saved.append(a))
        app.export_errors_txt()
        small = Path(saved[-1][1]).read_text(encoding="utf-8")
        app.export_errors_txt(True)
        full = Path(saved[-1][1]).read_text(encoding="utf-8")
        assert "SchedAssist" not in small and "SchedAssist" in full and "own error" in small
    finally:
        close_app(app)
