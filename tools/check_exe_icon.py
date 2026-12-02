"""Verifica os ícones embutidos num .exe (recurso RT_GROUP_ICON/RT_ICON): têm de ser os 10 tamanhos do APKit, byte a byte.

Uso: python tools/check_exe_icon.py dist/APKit.exe     (precisa de `pip install pefile`; sai com 1 se não bater certo)"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pefile  # noqa: E402

from apkit import icon  # noqa: E402


def embedded(exe: str) -> dict[int, bytes]:
    pe = pefile.PE(exe)
    out: dict[int, bytes] = {}
    for e in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        if e.id == 3:  # RT_ICON
            for g in e.directory.entries:
                for l in g.directory.entries:
                    out[g.id] = pe.get_data(l.data.struct.OffsetToData, l.data.struct.Size)
    return out


def main(exe: str) -> int:
    data = embedded(exe)
    import io

    from PIL import Image

    have = list(data.values())
    missing = []
    for s in icon.SIZES:
        mine = icon.make_icon(s)
        if s >= 256:  # PNG: o ficheiro pode ser re-codificado; o que conta são os píxeis
            ok = any(b[:4] == b"\x89PNG" and Image.open(io.BytesIO(b)).convert("RGBA").tobytes() == mine.tobytes() for b in have)
        else:
            ok = icon._dib(mine) in have
        if not ok:
            missing.append(s)
    want = icon.SIZES
    print("ícones no .exe: %d (esperados %d)" % (len(have), len(want)))
    for s in icon.SIZES:
        print("  %3d px: %s" % (s, "igual ao do APKit" if s not in missing else "DIFERENTE/EM FALTA"))
    return 1 if missing or len(have) != len(want) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
