"""O verificador de geometria tem de apanhar o que escapou na v0.2.1: sobreposição dentro de um Flow (place) e desalinhamentos."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from ui_helpers import needs_x, pump  # noqa: E402

pytestmark = needs_x


@pytest.fixture()
def root():
    import customtkinter as ctk

    r = ctk.CTk()
    r.geometry("700x300+0+0")
    yield r
    r.destroy()


def build(root, widths):
    import customtkinter as ctk

    from apkit.widgets import Flow, btn

    fl = Flow(root, gap=8)
    fl.pack(fill="x", padx=20, pady=20)
    bs = [fl.add(btn(fl, "Botão %d" % i, None, "secondary", height=36, width=w)) for i, w in enumerate(widths)]
    pump(root, 0.5)
    return fl, bs


def test_clean_flow_has_no_issues(root):
    from apkit import layout_check

    build(root, [100, 120, 90])
    assert layout_check.check_alignment(root) == []


def test_flow_overlap_is_detected(root):
    from apkit import layout_check

    fl, bs = build(root, [100, 120, 90])
    bs[1].place(x=bs[0].winfo_x() + 40, y=bs[0].winfo_y())  # simula a sobreposição «Enviar»/subtítulo
    pump(root, 0.2)
    issues = layout_check.check_alignment(root)
    assert any("sobreposição" in i or "folgas" in i for i in issues), issues


def test_vertical_misalignment_and_uneven_gaps_are_detected(root):
    from apkit import layout_check

    fl, bs = build(root, [100, 120, 90])
    bs[2].place(x=bs[2].winfo_x(), y=bs[2].winfo_y() + 12)
    pump(root, 0.2)
    assert any("desalinhados" in i for i in layout_check.check_alignment(root))
    fl2, bs2 = build(root, [100, 120, 90])
    bs2[1].place(x=bs2[1].winfo_x() + 25, y=bs2[1].winfo_y())
    pump(root, 0.2)
    assert any("folgas desiguais" in i for i in layout_check.check_alignment(root))


def test_files_header_does_not_overlap_when_narrow(tmp_path, monkeypatch):
    """Regressão (c): «Enviar para o telemóvel» sobre o subtítulo em janelas estreitas."""
    from ui_helpers import close_app, make_app, wait_until

    from apkit import layout_check

    a = make_app(tmp_path, monkeypatch)
    try:
        assert wait_until(a, lambda: a.device_ready, 40)
        for w in (880, 1024, 1366):
            a.geometry("%dx700+0+0" % w)
            a.show_page("files")
            pump(a, 0.8)
            assert layout_check.check(a) == [], w
    finally:
        close_app(a)
