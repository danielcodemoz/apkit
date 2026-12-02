"""Auditoria: escape de argumentos do shell remoto, `input text`, fins de linha e outros casos de borda do adb."""
import pytest

from apkit import adbclient, parsers, tools
from apkit.adbclient import Adb, q


class Rec:
    """Substitui tools.run e regista a linha de comandos."""

    def __init__(self, out="", rc=0):
        self.calls, self.out, self.rc = [], out, rc

    def __call__(self, args, timeout=15.0):
        self.calls.append(list(args))
        return tools.Result(self.rc, self.out, "")


@pytest.fixture()
def adb(monkeypatch):
    a = Adb()
    monkeypatch.setattr(Adb, "path", property(lambda self: "adb"))
    rec = Rec()
    monkeypatch.setattr(tools, "run", rec)
    a.rec = rec
    return a


def shell_tail(adb, i=-1):
    c = adb.rec.calls[i]
    assert c[:2] == ["adb", "shell"] or c[2:4] == ["shell"] or "shell" in c
    return c[c.index("shell") + 1:]


def test_q_quotes_shell_metacharacters():
    assert q("abc.def/x-1") == "abc.def/x-1"
    assert q("a b") == "'a b'"
    assert q("") == "''"
    assert q("it's") == "'it'\"'\"'s'"
    assert q("a&b;$c") == "'a&b;$c'"


def test_deep_link_with_ampersand_is_one_quoted_argument(adb):
    adb.start_activity("com.x.app", action="android.intent.action.VIEW", uri="https://x.com/a?b=1&c=2;d")
    t = shell_tail(adb)
    assert "'https://x.com/a?b=1&c=2;d'" in t
    assert t[:2] == ["am", "start"]


def test_inner_class_activity_dollar_is_quoted(adb):
    adb.start_activity("com.x.app", activity="com.x.app.Main$Inner")
    assert "'com.x.app/com.x.app.Main$Inner'" in shell_tail(adb)


def test_app_locale_reset_has_no_empty_argument(adb):
    adb.set_app_locale("com.x.app", "")
    t = shell_tail(adb)
    assert "--locales" not in t and "''" not in t
    adb.set_app_locale("com.x.app", "pt-MZ")
    assert shell_tail(adb)[-2:] == ["--locales", "pt-MZ"]


def test_remote_paths_with_quotes_and_spaces(adb):
    adb.list_dir("/sdcard/Meu 'dir'")
    cmd = shell_tail(adb)[-1]
    assert cmd == "ls -la '/sdcard/Meu '\"'\"'dir'\"'\"'/' 2>&1"
    adb.mkdir("/sdcard/a b")
    assert "mkdir -p '/sdcard/a b'" in shell_tail(adb)[-1]
    adb.remove("/sdcard/x y", recursive=True)
    assert "rm -rf '/sdcard/x y'" in shell_tail(adb)[-1]
    adb.remote_size("/sdcard/it's.txt")
    assert "it'\"'\"'s.txt" in shell_tail(adb)[-1]


def test_input_text_chunks():
    assert parsers.input_text_chunks("olá mundo") == ["olá%smundo"]
    assert parsers.input_text_chunks("100%") == ["100%"]
    assert parsers.input_text_chunks("100%s") == ["100%", "s"]   # `%s` literal não pode virar espaço
    assert parsers.input_text_chunks("a %s b") == ["a%s%", "s%sb"]
    assert parsers.input_text_chunks("") == []


def test_text_sends_each_chunk_quoted(adb):
    adb.text("it's 50%s & more")
    sent = [c[c.index("shell") + 1:] for c in adb.rec.calls]
    assert [s[:2] for s in sent] == [["input", "text"]] * 2
    assert sent[0][2] == "'it'\"'\"'s%s50%'"
    assert sent[1][2] == "'s%s&%smore'"


def test_crlf_variants_are_normalised():
    assert tools.clean_text(b"a\r\nb\r\r\nc\n") == "a\nb\nc\n"
    assert tools.clean_text(None) == ""


def test_live_status_includes_cpu_stat(monkeypatch):
    a = Adb()
    monkeypatch.setattr(Adb, "path", property(lambda self: "adb"))

    def fake(args, timeout=15.0):
        if "/proc/stat" in args:
            return tools.Result(0, "cpu  100 0 50 800 10 0 0 0 0 0\ncpu0 1 1 1 1\n", "")
        return tools.Result(0, "", "")

    monkeypatch.setattr(tools, "run", fake)
    assert a.live_status()["cpu_stat"] == (960, 810)


def test_am_start_task_brought_to_front_is_success(adb):
    adb.rec.out = ("Starting: Intent { act=android.intent.action.VIEW dat=https://x.com pkg=com.x.app }\n"
                   "Warning: Activity not started, its current task has been brought to the front")
    ok, text = adb.start_activity("com.x.app", action="android.intent.action.VIEW", uri="https://x.com")
    assert ok
    adb.rec.out = "Error: Activity not started, unable to resolve Intent { act=android.intent.action.VIEW }"
    assert adb.start_activity("com.x.app", action="android.intent.action.VIEW", uri="meuapp://x")[0] is False


def test_requested_permissions_with_suffix_are_parsed():
    dump = ("Packages:\n  Package [com.x.app] (abc):\n    userId=10234\n    versionCode=1 minSdk=24 targetSdk=35\n"
            "    versionName=1.0\n    requested permissions:\n      android.permission.INTERNET\n"
            "      android.permission.READ_SMS: restricted=true\n      android.permission.CAMERA\n"
            "    install permissions:\n      android.permission.INTERNET: granted=true\n")
    d = parsers.parse_package_details(dump, "com.x.app")
    assert d.requested == ["android.permission.INTERNET", "android.permission.READ_SMS", "android.permission.CAMERA"]
