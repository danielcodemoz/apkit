"""v0.2.5: ícone (tamanhos reais do .ico, contraste), privacidade (nada pessoal no repositório) e atalho."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from PIL import Image

from apkit import icon, shortcut

ROOT = Path(__file__).resolve().parents[1]


def _lum(c):
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_ico_has_ten_real_sizes_and_png_256(tmp_path):
    p = icon.save_ico(tmp_path / "x.ico")
    assert icon.ico_sizes(p) == [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    data = p.read_bytes()
    n = struct.unpack_from("<H", data, 4)[0]
    off256 = struct.unpack_from("<I", data, 6 + 16 * (n - 1) + 12)[0]
    assert data[off256:off256 + 8] == b"\x89PNG\r\n\x1a\n"  # 256 comprimido em PNG
    off16 = struct.unpack_from("<I", data, 6 + 12)[0]
    assert struct.unpack_from("<I", data, off16)[0] == 40  # 16 px em BMP clássico (máxima compatibilidade)
    assert Image.open(p).size == (256, 256)


def test_every_size_fills_the_canvas_with_strong_contrast():
    for s in icon.SIZES:
        im = icon.make_icon(s)
        assert im.size == (s, s)
        px = im.load()
        assert px[s // 2, s // 2][3] == 255 and px[1, s // 2][3] == 255  # fundo cheio até à margem (sem moldura vazia)
        # a caixa tem de se ver contra o fundo: as 3 faces têm contraste mínimo com o verde-azulado
    for face in (icon.TOP, icon.LEFT, icon.RIGHT):
        assert _contrast(face, icon.BG) >= 2.3
    assert _contrast(icon.TOP, icon.RIGHT) >= 1.8  # as faces distinguem-se entre si


def test_small_sizes_have_a_bigger_box_and_no_tape():
    a, b = icon._geometry(16), icon._geometry(256)
    assert a["half"] > b["half"] and not a["tape"] and b["tape"]


def test_app_user_model_id_is_neutral():
    assert icon.APP_ID.startswith("APKit.DesktopApp.")
    assert icon.set_app_id() in (True, False)  # fora do Windows devolve False e não faz nada


def test_shortcut_script_quotes_and_target():
    s = shortcut.powershell_script(Path("C:/x/APKit.lnk"), "C:/o'brien/APKit.exe", "C:/o'brien")
    assert "o''brien" in s and "IconLocation='C:/o''brien/APKit.exe,0'" in s
    assert shortcut.create("desktop")[0] is False or sys.platform == "win32"  # no Linux de testes: «só no programa para Windows»


def test_repository_has_nothing_personal():
    sys.path.insert(0, str(ROOT / "tools"))
    import privacy_check

    assert privacy_check.scan(ROOT) == []


def test_first_run_defaults_are_empty():
    from apkit import config

    c = config.Config()
    assert c.apps == [] and c.wifi_last == {} and config.default_apps() == []
    assert not c.guide_hide and not c.guide_done
