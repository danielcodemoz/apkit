"""Envio de ficheiros/pastas (largar + diálogo), instalação com sinal de actividade e realce da zona de largar."""
import json
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from ui_helpers import close_app, make_app, needs_x, pump, wait_until  # noqa: E402

pytestmark = needs_x


@pytest.fixture()
def app(tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    assert wait_until(a, lambda: a.device_ready, 40)
    yield a
    close_app(a)


class Ev:
    def __init__(self, app, files, widget=None):
        import tkinter
        self.data = tkinter._join(files)  # igual ao formato do tkdnd: nomes com espaços entre chaves
        self.widget = widget
        self.action = "copy"


def tree(tmp_path):
    root = tmp_path / "Fotos de João"
    (root / "férias 2026").mkdir(parents=True)
    (root / "férias 2026" / "praia ç.jpg").write_bytes(b"j" * 4000)
    (root / "nota.txt").write_text("olá")
    solo = tmp_path / "relatório final.pdf"
    solo.write_bytes(b"%PDF" * 100)
    return root, solo


def fs(tmp_path, remote):
    return tmp_path / "state" / "fs" / remote.strip("/")


def test_drop_on_files_page_pushes_folder_and_file_with_progress_panel(app, tmp_path):
    root, solo = tree(tmp_path)
    app.show_page("files")
    pump(app, 0.5)
    assert str(app.dest_dir()) == app.fpath
    app.on_drop(Ev(app, [str(root), str(solo)], app.tree))
    assert wait_until(app, lambda: app.pq.running or app.pq.finished, 15)
    assert app.pq_panel.winfo_ismapped() or app.pq.finished
    assert wait_until(app, lambda: app.pq.finished and not app._pq_job, 20)
    s = app.pq.snapshot()
    assert s["ok"] == 3 and s["failed"] == 0
    base = fs(tmp_path, app.fpath)
    assert (base / "Fotos de João" / "férias 2026" / "praia ç.jpg").stat().st_size == 4000
    assert (base / "relatório final.pdf").exists()
    assert "Enviados 3" in app.msg.cget("text") and app.msg.cget("text").startswith("✓")
    assert len(app.pq_tree.get_children()) == 3
    assert "✓" in app.pq_tree.item("0", "values")[1]


def test_quick_destination_download_and_cancel(app, tmp_path, monkeypatch):
    big = tmp_path / "video.mp4"
    big.write_bytes(os.urandom(5 * 1024 * 1024))
    monkeypatch.setenv("FAKE_ADB_BPS", str(1024 * 1024))
    app.show_page("files")
    app.dest_var.set("Transferências")
    assert app.dest_dir() == "/sdcard/Download"
    app.files_drop([str(big)])
    assert wait_until(app, lambda: app.pq.running and app.pq.snapshot()["cur_sent"] > 0, 20)
    assert "A enviar" in app.act_lbl.cget("text") or app.act_lbl.cget("text")
    app.pq_cancel()
    assert wait_until(app, lambda: app.pq.finished and not app._pq_job, 20)
    assert app.pq.snapshot()["cancelled"]
    assert not fs(tmp_path, "/sdcard/Download/video.mp4").exists()
    assert app.msg.cget("text").startswith("✗")


def test_overwrite_conflict_asks_and_keeps_both(app, tmp_path):
    f = tmp_path / "notas.txt"  # a fake FS já tem /sdcard/Download/notas.txt
    f.write_text("novo")
    app.show_page("files")
    app.dest_var.set("Transferências")
    seen = {}

    def answer(title, msg, buttons=None):
        seen["buttons"] = [b[0] for b in buttons]
        seen["msg"] = msg
        return "both"

    app.dialog = answer
    app.files_drop([str(f)])
    assert wait_until(app, lambda: app.pq.finished and not app._pq_job and "buttons" in seen, 20)
    assert seen["buttons"] == ["replace", "both", "skip", "cancel"] and "notas.txt" in seen["msg"]
    assert (fs(tmp_path, "/sdcard/Download/notas (1).txt")).read_text() == "novo"


def test_drop_on_mirror_column_sends_to_download_and_installs_apks(app, tmp_path):
    from test_adbclient import make_apk

    other = tmp_path / "foto ã.png"
    other.write_bytes(b"png")
    apk = make_apk(tmp_path, "com.drop.test", "1.0", 1)
    app.show_page("apps")
    app.on_drop(Ev(app, [str(other), apk], app.mcol))
    assert wait_until(app, lambda: app.cfg.find("com.drop.test") is not None, 30)
    assert wait_until(app, lambda: app.pq.finished and not app._pq_job, 20)
    assert fs(tmp_path, "/sdcard/Download/foto ã.png").exists()
    state = lambda: json.loads((tmp_path / "state" / "state.json").read_text())["installed"]  # noqa: E731
    assert wait_until(app, lambda: "com.drop.test" in state(), 20)


def test_drop_of_multiple_apks_and_folder_with_accents(app, tmp_path):
    from test_adbclient import make_apk

    d = tmp_path / "Meus APKs ção"
    d.mkdir()
    a1 = make_apk(d, "com.multi.one", "1.0", 1)
    a2 = make_apk(d, "com.multi.two", "1.0", 1)
    seen = []
    app.install_many = lambda files: seen.append(sorted(Path(f).name for f in files))
    app.show_page("apps")
    app.on_drop(Ev(app, [str(d)], app.cards_frame))
    assert wait_until(app, lambda: bool(seen), 4)
    assert seen == [sorted([Path(a1).name, Path(a2).name])]


def test_drop_zone_highlight_follows_enter_and_leave(app):
    app.show_page("files")
    pump(app, 0.3)
    ev = Ev(app, [], app.tree)
    app.on_drop_enter(ev)
    assert int(app.dropzone.cget("border_width")) == 2
    app.on_drop_leave(ev)
    app.on_drop_enter(ev)  # sair de um filho e entrar noutro não pode apagar o realce
    pump(app, 0.4)
    assert int(app.dropzone.cget("border_width")) == 2
    app.on_drop_leave(ev)
    pump(app, 0.4)
    assert int(app.dropzone.cget("border_width")) == 1
    app.show_page("apps")
    app.on_drop_enter(Ev(app, [], app.mcol))
    assert int(app.mcol.cget("border_width")) == 2
    app.on_drop_leave(Ev(app, [], app.mcol))
    pump(app, 0.4)
    assert int(app.mcol.cget("border_width")) == 0


def test_install_shows_activity_then_success_line_and_badge(app, tmp_path, monkeypatch):
    from test_adbclient import make_apk

    apk = make_apk(tmp_path, "com.feedback.app", "3.0", 30)
    app.install_apk(apk)
    seen = {"act": False, "btn": False}

    def watch():
        seen["act"] |= "A instalar" in app.act_lbl.cget("text")
        return app.cfg.find("com.feedback.app") is not None and "Instalado com sucesso" in app.msg.cget("text")

    assert wait_until(app, watch, 30)
    assert seen["act"], "a barra de baixo tem de mostrar «A instalar…» enquanto corre"
    assert app.msg.cget("text").startswith("✓ Instalado com sucesso: ")
    assert wait_until(app, lambda: "com.feedback.app" in app.pkg_info, 15)
    assert wait_until(app, lambda: app.act_lbl.cget("text") == "", 5)
    c = app.cards["com.feedback.app"]
    assert wait_until(app, lambda: any("igual ao APK" in w.cget("text") for w in c.badges.winfo_children()), 10)


def test_failed_install_shows_reason_in_status_line(app, tmp_path):
    bad = tmp_path / "estragado.apk"
    bad.write_bytes(b"nao e um apk")
    shown = {}
    app.dialog = lambda t, m, b=None: shown.setdefault("m", m)
    app.install_apk(str(bad))
    assert wait_until(app, lambda: app.msg.cget("text").startswith("✗"), 20)
    assert "estragado.apk" in app.msg.cget("text")
