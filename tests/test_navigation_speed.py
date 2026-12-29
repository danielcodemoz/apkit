"""Regressões de arranque e navegação, sem telemóvel ou ambiente gráfico."""
import sys
from types import SimpleNamespace

from apkit import icon, ui, widgets


def test_use_packaged_icon_without_regenerating(tmp_path, monkeypatch):
    path = tmp_path / "APKit.ico"
    path.write_bytes(icon.ico_bytes())
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "APKit.exe"))
    monkeypatch.setattr(icon, "_ico_cache", {})
    monkeypatch.setattr(icon, "save_ico", lambda _: 1 / 0)
    assert icon.ico_path() == str(path)
    assert icon.ico_sizes(path) == list(icon.SIZES)


def test_only_last_click_constructs_a_page():
    pending, highlights, opened = {}, [], []
    def schedule(ms, fn, value):
        pending[value] = lambda: fn(value)
        return value
    app = SimpleNamespace(pages={}, _nav_job=None, after=schedule, after_cancel=pending.pop,
                          _highlight_page=highlights.append, show_page=opened.append)
    for pid in ("device", "files", "apps"):
        ui.App.request_page(app, pid)
    assert highlights == ["device", "files", "apps"]
    assert list(pending) == ["apps"]
    pending.pop("apps")()
    assert opened == ["apps"]


def test_only_changed_buttons_redraw(monkeypatch):
    drawn = []
    def widget(name):
        return SimpleNamespace(configure=lambda **kw: drawn.append(name))
    monkeypatch.setattr(widgets, "F", lambda *args: None)
    monkeypatch.setattr(widgets.icons, "icon", lambda *args: None)
    tabs = [(k, k, k) for k in ("apps", "files", "errors", "device")]
    bar = SimpleNamespace(current="apps", tabs=tabs,
                          buttons={k: widget(k) for k, _, _ in tabs},
                          lines={k: widget(k+"-line") for k, _, _ in tabs})
    widgets.TabBar.select(bar, "device", notify=False)
    widgets.TabBar.select(bar, "device", notify=False)
    assert drawn == ["apps", "apps-line", "device", "device-line"]

def test_cached_tab_does_not_wait_for_a_timer():
    opened = []
    app = SimpleNamespace(pages={"files": object()}, show_page=opened.append)
    ui.App.request_page(app, "files")
    assert opened == ["files"]
