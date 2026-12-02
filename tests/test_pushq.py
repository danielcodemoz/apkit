import os
import time
from pathlib import Path

import pytest

from apkit import pushq
from apkit.adbclient import Adb

FAKE = str(Path(__file__).parent / "fake" / "adb")


@pytest.fixture()
def adb(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("adb falso é um script com shebang")
    monkeypatch.setenv("APKIT_ADB", FAKE)
    monkeypatch.setenv("FAKE_ADB_STATE", str(tmp_path / "st"))
    monkeypatch.setenv("APKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "ad"))
    from apkit import tools
    tools._cache.clear()
    a = Adb()
    a.set_serial("a356d0bb")
    return a


def wait(q, timeout=60):
    t = time.time()
    while q.running or not q.finished:
        time.sleep(0.05)
        assert time.time() - t < timeout, "fila encravada"


def tree(tmp_path):
    root = tmp_path / "Fotos João"
    (root / "sub dir" / "ç").mkdir(parents=True)
    (root / "a.txt").write_text("a")
    (root / "sub dir" / "b ã.txt").write_text("bb")
    (root / "sub dir" / "ç" / "c.bin").write_bytes(b"c" * 5000)
    (root / "vazia").mkdir()
    one = tmp_path / "solo.txt"
    one.write_text("x")
    return root, one


def test_plan_expands_folders_recursively(tmp_path):
    root, one = tree(tmp_path)
    p = pushq.plan_push([str(root), str(one)], "/sdcard/Download")
    remotes = sorted(j.remote for j in p.jobs)
    assert remotes == ["/sdcard/Download/Fotos João/a.txt", "/sdcard/Download/Fotos João/sub dir/b ã.txt",
                       "/sdcard/Download/Fotos João/sub dir/ç/c.bin", "/sdcard/Download/solo.txt"]
    assert "/sdcard/Download/Fotos João/vazia" in p.dirs  # pastas vazias também são criadas
    assert p.tops == [("Fotos João", True), ("solo.txt", False)]
    assert p.total == 1 + 2 + 5000 + 1


def test_plan_big_folder_goes_as_single_tree_job(tmp_path, monkeypatch):
    monkeypatch.setattr(pushq, "TREE_MIN", 3)
    d = tmp_path / "muitos"
    d.mkdir()
    for i in range(5):
        (d / ("f%d" % i)).write_text("x")
    p = pushq.plan_push([str(d)], "/sdcard/Download")
    assert len(p.jobs) == 1 and p.jobs[0].kind == "tree"


def test_policy_both_and_skip(tmp_path):
    root, one = tree(tmp_path)
    p = pushq.plan_push([str(root), str(one)], "/sdcard/Download")
    existing = {"solo.txt", "Fotos João"}
    p2 = pushq.apply_policy(p, existing & {n for n, _ in p.tops}, "both", existing)
    assert any(j.remote == "/sdcard/Download/solo (1).txt" for j in p2.jobs)
    assert any(j.remote == "/sdcard/Download/Fotos João (1)/sub dir/b ã.txt" for j in p2.jobs)
    assert "/sdcard/Download/Fotos João (1)/vazia" in p2.dirs
    p = pushq.plan_push([str(root), str(one)], "/sdcard/Download")
    p3 = pushq.apply_policy(p, {"solo.txt"}, "skip", {"solo.txt"})
    assert [j.status for j in p3.jobs if j.top == "solo.txt"] == ["skip"]


def test_queue_pushes_everything_and_reports_per_file(adb, tmp_path, monkeypatch):
    root, one = tree(tmp_path)
    monkeypatch.setenv("FAKE_ADB_PUSH_FAIL", "b ã")
    p = pushq.plan_push([str(root), str(one)], "/sdcard/Download")
    q = pushq.PushQueue(adb)
    assert q.start(p)
    assert not q.start(p)  # uma fila de cada vez
    wait(q)
    s = q.snapshot()
    assert s["ok"] == 3 and s["failed"] == 1 and s["finished"]
    bad = [j for j in q.results() if j.status == "fail"]
    assert bad[0].name.endswith("b ã.txt") and "permissão" in bad[0].err
    names = {i.name for i in adb.list_dir("/sdcard/Download/Fotos João")}
    assert {"a.txt", "sub dir", "vazia"} <= names
    assert "solo.txt" in {i.name for i in adb.list_dir("/sdcard/Download")}
    assert adb.list_names("/sdcard/Download") >= {"solo.txt", "Fotos João"}


def test_queue_cancel_removes_partial_and_marks_rest(adb, tmp_path, monkeypatch):
    big = tmp_path / "grande.bin"
    big.write_bytes(os.urandom(6 * 1024 * 1024))
    other = tmp_path / "outro.txt"
    other.write_text("o")
    monkeypatch.setenv("FAKE_ADB_BPS", str(2 * 1024 * 1024))  # ~3 s
    p = pushq.plan_push([str(big), str(other)], "/sdcard/Download")
    q = pushq.PushQueue(adb)
    q.start(p)
    t = time.time()
    seen_progress = 0
    while time.time() - t < 20:
        s = q.snapshot()
        seen_progress = max(seen_progress, s["cur_sent"])
        if s["cur_sent"] > 0:
            break
        time.sleep(0.1)
    assert seen_progress > 0, "o progresso do ficheiro grande tem de aparecer"
    q.cancel()
    wait(q)
    st = [j.status for j in q.results()]
    assert st == ["cancel", "cancel"]
    assert "grande.bin" not in {i.name for i in adb.list_dir("/sdcard/Download")}
    assert q.snapshot()["cancelled"]


def test_speed_and_eta_are_reported(adb, tmp_path, monkeypatch):
    f = tmp_path / "v.bin"
    f.write_bytes(os.urandom(6 * 1024 * 1024))
    monkeypatch.setenv("FAKE_ADB_BPS", str(3 * 1024 * 1024))
    q = pushq.PushQueue(adb)
    q.start(pushq.plan_push([str(f)], "/sdcard/Download"))
    got = None
    t = time.time()
    while time.time() - t < 20 and q.running:
        s = q.snapshot()
        if s["speed"] > 0 and s["eta"] is not None:
            got = s
            break
        time.sleep(0.1)
    wait(q)
    assert got and got["total"] == 6 * 1024 * 1024 and got["speed"] > 100 * 1024


def test_large_file_push_time_has_little_overhead(adb, tmp_path):
    f = tmp_path / "enorme.bin"
    with f.open("wb") as fh:
        fh.truncate(300 * 1024 * 1024)
    t = time.time()
    direct = adb.run("push", str(f), "/sdcard/Download/direto.bin", timeout=300)
    t_direct = time.time() - t
    assert direct.ok
    q = pushq.PushQueue(adb)
    t = time.time()
    q.start(pushq.plan_push([str(f)], "/sdcard/Download"))
    wait(q, 300)
    t_queue = time.time() - t
    print("push 300 MB: adb directo %.2fs, fila %.2fs" % (t_direct, t_queue))
    assert q.snapshot()["ok"] == 1
    assert t_queue < t_direct * 1.5 + 2.0  # a fila (mkdir + sondagem) quase não acrescenta tempo
