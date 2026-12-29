import hashlib
import io
import json
from threading import Event

import pytest

from apkit import update


def release():
    return dict(tag_name="setup-v0.3.0", draft=False, prerelease=False, assets=[{
        "browser_download_url": update.asset_url("0.3.0"), "name": "APKit-0.3.0-Setup-x64.exe",
        "state": "uploaded", "digest": "sha256:" + hashlib.sha256(b"sample").hexdigest(), "size": 6}])


def check(d):
    return update.check("0.2.9", lambda: (200, json.dumps(d)))


def test_versions():
    assert update.is_newer("v0.10.0", "0.9.5")
    assert not update.is_newer("v0.2.0", "0.2.0")
    assert check(release())["status"] == "newer"
    assert update.check("0.3.0", lambda: (200, json.dumps(release())))["status"] == "latest"
    assert update.check("1.0.0", lambda: (200, json.dumps(release())))["status"] == "ahead"
    for code in (0, 404, 403, 200):
        assert update.check("0.2.9", lambda: (code, "not json"))["status"] == "unavailable"


@pytest.mark.parametrize("attrs", [{"prerelease": True}, {"draft": True}, {"assets": []},
                                   {"tag_name": "v0.3.0"}, {"tag_name": "setup-v0.3.0-beta"}])
def test_reject_release(attrs):
    assert check({**release(), **attrs})["status"] == "unavailable"


@pytest.mark.parametrize("attrs", [{"size": 0}, {"size": update.LIMIT+1}, {"digest": None},
                                   {"name": "anything.exe"}, {"browser_download_url": "https://example.org/a.exe"}])
def test_reject_asset(attrs):
    r = release()
    r["assets"][0].update(attrs)
    assert check(r)["status"] == "unavailable"


def test_download(tmp_path, monkeypatch):
    def temp(**_):
        (tmp_path / "out").mkdir()
        return str(tmp_path / "out")
    monkeypatch.setattr(update.tempfile, "mkdtemp", temp)
    info = check(release())
    def source(data):
        def opener(url, timeout):
            s = io.BytesIO(data)
            s.status, s.url = 200, url
            return s
        return opener
    for invalid in (b"bad", b"tamper", b"sample!"):
        with pytest.raises(ValueError):
            update.download(info, print, Event(), source(invalid))
        assert not list(tmp_path.iterdir())
    stop = Event()
    stop.set()
    with pytest.raises(ValueError):
        update.download(info, print, stop, source(b"sample"))
    assert not update.trusted("https://github.com.example.com/test")
    assert not update.trusted("http://github.com/test")
    progress = []
    path = update.download(info, progress.append, Event(), source(b"sample"))
    assert path.read_bytes() == b"sample" and progress[-1] == 100
    path.write_bytes(b"tamper")
    with pytest.raises(ValueError):
        update.launch(path, info)

def test_prompt_requires_two_confirmations(monkeypatch, tmp_path):
    from apkit.ui_settings import SettingsMixin
    from types import SimpleNamespace

    info = check(release())
    calls = []
    monkeypatch.setattr(update, "check", lambda current: info)
    def download(info, progress, stop):
        calls.append("download")
        progress(75)
        path = tmp_path / "demo.exe"
        path.write_bytes(b"sample")
        return path
    monkeypatch.setattr(update, "download", download)
    monkeypatch.setattr(update, "launch", lambda path, meta: calls.append("install"))

    class Fake(SettingsMixin):
        cfg = SimpleNamespace(update_check=True)
        _stop = Event()
        def toast(self, *args):
            pass
        def post(self, fn):
            fn()
        def bg(self, fn, done):
            done(fn())
        def dialog(self, *args):
            return next(self.answers)
        def _on_close(self):
            calls.append("close")

    app = Fake()
    app.answers = iter(["no", "get", "later", "get", "install"])
    app.check_updates(silent=True)
    assert calls == []
    app.check_updates()
    assert calls == ["download"] and not (tmp_path / "demo.exe").exists()
    app.check_updates()
    assert calls == ["download", "download", "install", "close"]
