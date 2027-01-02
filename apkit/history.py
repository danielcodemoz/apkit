"""Local ledger of successful APKit installs. No APKs, paths or device IDs."""
from contextlib import closing, contextmanager
from datetime import datetime
import sqlite3

from . import paths


@contextmanager
def database():
    with closing(sqlite3.connect(paths.appdata() / "installations.sqlite3", timeout=2)) as db:
        db.row_factory = sqlite3.Row
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS installs (
                id INTEGER PRIMARY KEY AUTOINCREMENT, package TEXT NOT NULL, label TEXT NOT NULL,
                version TEXT NOT NULL, code TEXT NOT NULL, model TEXT NOT NULL, stamp TEXT NOT NULL)""")
            yield db


def record(info, model):
    if not info.package:
        return
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    with database() as db:
        db.execute("INSERT INTO installs(package,label,version,code,model,stamp) VALUES (?,?,?,?,?,?)",
                   (info.package, info.label or info.package, info.version_name or "",
                    str(info.version_code or ""), model or "", stamp))


def recent():
    with database() as db:
        return db.execute("SELECT * FROM installs ORDER BY id DESC").fetchall()


def forget(ids):
    # Remove only confirmed rows, even when another install finishes during confirmation.
    with database() as db:
        db.executemany("DELETE FROM installs WHERE id=?", ((i,) for i in ids))
