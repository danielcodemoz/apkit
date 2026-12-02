"""Fila de envio de ficheiros/pastas para o telemóvel (adb push), sem UI.

- `plan_push` expande pastas (recursivo) em trabalhos «um ficheiro de cada vez»;
- `PushQueue` corre numa thread própria, mede velocidade/ETA, deixa cancelar, e diz o resultado de CADA ficheiro;
- para ficheiros grandes lê o tamanho do ficheiro no telemóvel (1 chamada leve por segundo) para mostrar o progresso;
- pastas enormes (> TREE_MIN ficheiros) seguem num único `adb push <pasta>` (muito mais rápido que 1 processo por ficheiro).
"""
from __future__ import annotations

import collections
import logging
import os
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import parsers, tools
from .adbclient import q

log = logging.getLogger("apkit")

TREE_MIN = 400  # pastas com mais ficheiros que isto vão num único adb push
POLL_MIN_BYTES = 4 * 1024 * 1024  # só acompanha o tamanho remoto em ficheiros a partir daqui
POLL_EVERY = 1.0


@dataclass
class Job:
    local: str
    remote: str
    size: int
    name: str  # nome mostrado (relativo à pasta largada)
    kind: str = "file"  # file | tree
    status: str = "wait"  # wait | run | ok | fail | skip | cancel
    err: str = ""
    sent: int = 0
    top: str = ""  # nome de topo no destino (para conflitos)


@dataclass
class Plan:
    jobs: list[Job] = field(default_factory=list)
    dirs: list[str] = field(default_factory=list)  # pastas remotas a criar
    tops: list[tuple[str, bool]] = field(default_factory=list)  # (nome de topo, é pasta)
    remote_dir: str = ""
    skipped: list[str] = field(default_factory=list)  # ilegíveis/inexistentes

    @property
    def total(self) -> int:
        return sum(j.size for j in self.jobs)


def join(remote_dir: str, *parts: str) -> str:
    return "/".join([remote_dir.rstrip("/")] + [p.strip("/") for p in parts if p])


def plan_push(files: list[str], remote_dir: str) -> Plan:
    """Expande ficheiros e pastas em trabalhos. Pastas mantêm a estrutura dentro de `remote_dir/<nome da pasta>`."""
    plan = Plan(remote_dir=remote_dir)
    dirs: set[str] = set()
    for f in files:
        p = Path(f)
        try:
            if p.is_dir():
                top = p.name or p.drive.rstrip(":\\/") or "pasta"
                plan.tops.append((top, True))
                allf: list[Path] = []
                for root, subdirs, names in os.walk(p, followlinks=False):
                    subdirs.sort()
                    rel = Path(root).relative_to(p)
                    dirs.add(join(remote_dir, top, *rel.parts))
                    for n in sorted(names):
                        allf.append(Path(root) / n)
                if len(allf) > TREE_MIN:
                    size = 0
                    for a in allf:
                        try:
                            size += a.stat().st_size
                        except OSError:
                            pass
                    plan.jobs.append(Job(str(p), join(remote_dir, top), size, top + "/ (%d)" % len(allf), "tree", top=top))
                    dirs = {d for d in dirs if not d.startswith(join(remote_dir, top))}
                    continue
                for a in allf:
                    try:
                        size = a.stat().st_size
                    except OSError:
                        plan.skipped.append(str(a))
                        continue
                    rel = a.relative_to(p)
                    plan.jobs.append(Job(str(a), join(remote_dir, top, *rel.parts), size, "/".join((top,) + rel.parts), top=top))
            elif p.is_file():
                plan.tops.append((p.name, False))
                plan.jobs.append(Job(str(p), join(remote_dir, p.name), p.stat().st_size, p.name, top=p.name))
            else:
                plan.skipped.append(str(p))
        except OSError as e:
            log.warning("push: %s ilegível: %s", f, e)
            plan.skipped.append(str(p))
    plan.dirs = sorted(dirs)
    return plan


def unique_name(name: str, taken: set[str], is_dir: bool) -> str:
    """«foto.jpg» -> «foto (1).jpg»."""
    stem, ext = (name, "") if is_dir or "." not in name.strip(".") else (name.rsplit(".", 1)[0], "." + name.rsplit(".", 1)[1])
    i = 1
    while True:
        cand = "%s (%d)%s" % (stem, i, ext)
        if cand not in taken:
            return cand
        i += 1


def apply_policy(plan: Plan, conflicts: set[str], policy: str, existing: set[str]) -> Plan:
    """policy: replace | skip | both. Só mexe nos nomes de topo em conflito."""
    if not conflicts or policy == "replace":
        return plan
    taken = set(existing)
    rename: dict[str, str] = {}
    for name, is_dir in plan.tops:
        if name in conflicts and policy == "both":
            new = unique_name(name, taken, is_dir)
            taken.add(new)
            rename[name] = new
    keep: list[Job] = []
    for j in plan.jobs:
        if j.top in conflicts:
            if policy == "skip":
                j.status, j.err = "skip", ""
                keep.append(j)
                continue
            new = rename[j.top]
            base = join(plan.remote_dir, j.top)
            j.remote = join(plan.remote_dir, new) + j.remote[len(base):]
            j.name = new + j.name[len(j.top):]
        keep.append(j)
    plan.jobs = keep
    if policy == "skip":
        plan.dirs = [d for d in plan.dirs if not any(d == join(plan.remote_dir, c) or d.startswith(join(plan.remote_dir, c) + "/")
                                                    for c in conflicts)]
    else:
        nd = []
        for d in plan.dirs:
            for old, new in rename.items():
                b = join(plan.remote_dir, old)
                if d == b or d.startswith(b + "/"):
                    d = join(plan.remote_dir, new) + d[len(b):]
                    break
            nd.append(d)
        plan.dirs = nd
    return plan


def friendly_error(text: str) -> str:
    t = (text or "").strip()
    low = t.lower()
    if "no space left" in low or "enospc" in low:
        return "sem espaço no telemóvel"
    if "permission denied" in low or "eacces" in low:
        return "sem permissão nessa pasta"
    if "read-only" in low:
        return "pasta só de leitura"
    kind = parsers.classify_adb_error(t)
    if kind:
        return {"unauthorized": "telemóvel não autorizado", "offline": "telemóvel offline"}.get(kind, "telemóvel desligado")
    line = [ln for ln in t.splitlines() if ln.strip()]
    s = line[-1].strip() if line else "erro desconhecido"
    return s.replace("adb: error: ", "")[:140]


class PushQueue:
    def __init__(self, adb) -> None:
        self.adb = adb
        self.lock = threading.Lock()
        self.jobs: list[Job] = []
        self.remote_dir = ""
        self.running = False
        self.finished = False
        self.cancelled = False
        self.t0 = 0.0
        self.t1 = 0.0
        self._cancel = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._samples: collections.deque = collections.deque(maxlen=64)
        self.done_bytes = 0
        self.total_bytes = 0
        self.thread: threading.Thread | None = None
        self.on_finish = None  # chamado na thread do trabalho
        self.generation = 0

    # -- estado --------------------------------------------------------------
    def busy(self) -> bool:
        return self.running

    def snapshot(self) -> dict:
        with self.lock:
            jobs = self.jobs
            n = len(jobs)
            cur = next((j for j in jobs if j.status == "run"), None)
            fin = sum(1 for j in jobs if j.status in ("ok", "fail", "skip", "cancel"))
            sent = self.done_bytes + (cur.sent if cur else 0)
            now = time.time()
            speed = 0.0
            if len(self._samples) >= 2:
                t_a, b_a = self._samples[0]
                t_b, b_b = self._samples[-1]
                if t_b - t_a > 0.4:
                    speed = max(0.0, (b_b - b_a) / (t_b - t_a))
            remaining = max(0, self.total_bytes - sent)
            eta = remaining / speed if speed > 1024 else None
            return dict(n=n, finished_n=fin, current=cur.name if cur else "", cur_size=cur.size if cur else 0,
                        cur_sent=cur.sent if cur else 0, sent=sent, total=self.total_bytes, speed=speed, eta=eta,
                        running=self.running, finished=self.finished, cancelled=self.cancelled,
                        ok=sum(1 for j in jobs if j.status == "ok"), failed=sum(1 for j in jobs if j.status == "fail"),
                        skipped=sum(1 for j in jobs if j.status == "skip"),
                        elapsed=((self.t1 or now) - self.t0) if self.t0 else 0.0, remote_dir=self.remote_dir,
                        generation=self.generation)

    def rows(self) -> list[tuple[str, int, str, str]]:
        """(nome, tamanho, estado, texto) por trabalho."""
        with self.lock:
            out = []
            for j in self.jobs:
                if j.status == "run":
                    pct = int(100 * j.sent / j.size) if j.size else 0
                    st = "%d %%" % min(pct, 99) if j.kind == "file" else "a enviar…"
                elif j.status == "ok":
                    st = "✓ enviado"
                elif j.status == "fail":
                    st = "✗ " + j.err
                elif j.status == "skip":
                    st = "ignorado"
                elif j.status == "cancel":
                    st = "cancelado"
                else:
                    st = "em espera"
                out.append((j.name, j.size, j.status, st))
            return out

    def results(self) -> list[Job]:
        with self.lock:
            return list(self.jobs)

    # -- controlo -------------------------------------------------------------
    def start(self, plan: Plan) -> bool:
        if self.running:
            return False
        jobs = plan.jobs
        with self.lock:
            self.jobs = jobs
            self.remote_dir = plan.remote_dir
            self.running, self.finished, self.cancelled = True, False, False
            self.done_bytes = 0
            self.total_bytes = sum(j.size for j in jobs if j.status == "wait")
            self.t0, self.t1 = time.time(), 0.0
            self._samples.clear()
            self._samples.append((self.t0, 0))
            self.generation += 1
            self._cancel.clear()
        self.thread = threading.Thread(target=self._run, args=(plan.dirs,), daemon=True, name="pushq")
        self.thread.start()
        return True

    def cancel(self) -> None:
        self._cancel.set()
        p = self._proc
        if p is not None and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass

    # -- trabalho ----------------------------------------------------------------
    def _run(self, dirs: list[str]) -> None:
        log.info("envio: %d trabalhos, %d bytes, destino %s", len(self.jobs), self.total_bytes, self.remote_dir)
        try:
            for i in range(0, len(dirs), 40):  # 1 só chamada ao telemóvel por 40 pastas
                chunk = dirs[i:i + 40]
                r = self.adb.sh("mkdir -p " + " ".join(q(d) for d in chunk), timeout=30)
                if not r.ok:
                    log.warning("envio: mkdir falhou: %s", r.text.strip()[-200:])
            device_gone = ""
            for j in list(self.jobs):
                if j.status != "wait":
                    continue
                if self._cancel.is_set():
                    j.status = "cancel"
                    continue
                if device_gone:
                    j.status, j.err = "fail", device_gone
                    continue
                with self.lock:
                    j.status = "run"
                ok, err = self._push_one(j)
                with self.lock:
                    if self._cancel.is_set() and not ok:
                        j.status = "cancel"
                    elif ok:
                        j.status, j.sent = "ok", j.size
                    else:
                        j.status, j.err = "fail", err
                    self.done_bytes += j.size if ok else 0
                    self._samples.append((time.time(), self.done_bytes))
                if not ok and err in ("telemóvel desligado", "telemóvel offline", "telemóvel não autorizado"):
                    device_gone = err
        except Exception:
            log.exception("envio")
            with self.lock:
                for j in self.jobs:
                    if j.status in ("wait", "run"):
                        j.status, j.err = "fail", "erro interno"
        finally:
            with self.lock:
                self.running, self.finished = False, True
                self.cancelled = self._cancel.is_set()
                self.t1 = time.time()
            log.info("envio terminado: %s", {k: v for k, v in self.snapshot().items() if k in ("ok", "failed", "skipped", "elapsed", "cancelled")})
            cb = self.on_finish
            if cb:
                try:
                    cb()
                except Exception:
                    log.exception("envio on_finish")

    def _push_one(self, j: Job) -> tuple[bool, str]:
        try:
            args = ["push", j.local, (j.remote.rsplit("/", 1)[0] + "/") if j.kind == "tree" else j.remote]
            cmd = self.adb._base() + args
        except FileNotFoundError:
            return False, "adb não encontrado"
        t0 = time.time()
        try:
            proc = tools.popen(cmd)
        except OSError as e:
            return False, str(e)
        self._proc = proc
        out = b""
        last_poll = 0.0
        limit = max(300.0, j.size / (400 * 1024))  # nunca fica preso para sempre
        try:
            while True:
                try:
                    out, _ = proc.communicate(timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
                    pass
                if self._cancel.is_set():
                    proc.terminate()
                    try:
                        proc.wait(5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    if j.kind == "file":
                        self.adb.sh("rm -f " + q(j.remote), timeout=10)  # não deixa ficheiros a meio
                    return False, "cancelado"
                now = time.time()
                if now - t0 > limit:
                    proc.kill()
                    return False, "demorou demasiado"
                if j.kind == "file" and j.size >= POLL_MIN_BYTES and now - last_poll >= POLL_EVERY and now - t0 > 0.8:
                    last_poll = now
                    r = self.adb.sh("stat -c %%s %s 2>/dev/null" % q(j.remote), timeout=8)
                    try:
                        sz = int(r.out.strip().splitlines()[-1])
                    except (ValueError, IndexError):
                        sz = None
                    if sz is not None:
                        with self.lock:
                            j.sent = min(sz, j.size)
                            self._samples.append((now, self.done_bytes + j.sent))
        finally:
            self._proc = None
        if self._cancel.is_set() and proc.returncode != 0:
            if j.kind == "file":
                self.adb.sh("rm -f " + q(j.remote), timeout=10)  # não deixa ficheiros a meio
            return False, "cancelado"
        text = out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out or "")
        ok = proc.returncode == 0 and "failed to copy" not in text
        if ok:
            log.info("envio ok: %s -> %s (%.1fs)", j.local, j.remote, time.time() - t0)
            return True, ""
        log.warning("envio falhou: %s -> %s: %s", j.local, j.remote, text.strip()[-300:])
        return False, friendly_error(text)
