"""Verifica que nada pessoal do autor vai no repositório nem no ZIP da release (v0.2.5).

Uso: python tools/privacy_check.py <pasta> [<pasta>...]      (sai com 1 se encontrar algo)
Procura (sem distinguir maiúsculas, em UTF-8 e UTF-16) nomes de apps, número de série e caminhos pessoais, e ficheiros .apk."""
from __future__ import annotations

import sys
from pathlib import Path

TOKENS = ["meupredio", "meu prédio", "meu predio", "cleandays", "statusgo", "apk-teste", "a356d0bb",
          "c:\\users\\user\\", "users\\daniel", "\\daniel\\"]
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", "node_modules", "third_party"}
BIN_EXT = {".png", ".ico", ".pyc", ".dll", ".pyd", ".zip"}


def scan(root: Path) -> list[str]:
    bad: list[str] = []
    me = Path(__file__).resolve()
    for p in root.rglob("*"):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.relative_to(root).parts) or p.resolve() == me:
            continue
        if p.suffix.lower() == ".apk":
            bad.append("%s: ficheiro .apk" % p)
            continue
        if p.suffix.lower() in BIN_EXT:
            continue
        try:
            data = p.read_bytes()
        except OSError:
            continue
        low8 = data.lower()
        try:
            low16 = data.decode("utf-16-le", "ignore").lower().encode("utf-16-le", "ignore")
        except Exception:
            low16 = b""
        for t in TOKENS:
            if t.encode("utf-8") in low8 or t.encode("utf-16-le") in low16:
                bad.append("%s: contém «%s»" % (p, t))
    return bad


if __name__ == "__main__":
    problems: list[str] = []
    for a in sys.argv[1:] or ["."]:
        problems += scan(Path(a))
    for line in problems:
        print(line)
    print("privacidade: %s" % ("FALHOU (%d)" % len(problems) if problems else "ok"))
    raise SystemExit(1 if problems else 0)
