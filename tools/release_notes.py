"""Imprime as notas de uma versão (secção `## [x.y.z]` do CHANGELOG.md). Uso: release_notes.py v0.2.0"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def notes(tag: str) -> str:
    ver = tag.lstrip("v")
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"^## \[%s\][^\n]*\n(.*?)(?=^## \[|\Z)" % re.escape(ver), text, re.S | re.M)
    body = m.group(1).strip() if m else "APKit %s" % tag
    footer = ("\n\n---\nPortátil para Windows: extrai o zip e abre `APKit.exe` (traz scrcpy e adb; não precisa de instalação nem de "
              "administrador). Licenças e avisos de terceiros em `LICENSES/`, `NOTICE` e `THIRD-PARTY-NOTICES.md`.")
    return body + footer


if __name__ == "__main__":
    print(notes(sys.argv[1] if len(sys.argv) > 1 else "v0.2.0"))
