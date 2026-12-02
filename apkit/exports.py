"""Exportações: relatório TXT, PNG do registo/janela e pacote ZIP de bug (tudo em Downloads\\APKit\\<app>\\)."""
from __future__ import annotations

import os
import time
import zipfile
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import __version__, parsers, paths

_FONT_CANDIDATES = ["consola.ttf", "Consolas.ttf", "DejaVuSansMono.ttf", "LiberationMono-Regular.ttf", "cour.ttf"]


def _font(size: int):
    for name in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


MAX_CHUNKS_PER_ROW = 4
MAX_PNG_LINES = 400

KIND_COLORS = {  # (texto, fundo|None)
    "crash": ("#FF8F85", "#3A1E1D"),
    "error": ("#F0A09A", None),
    "warn": ("#E3C068", None),
    "info": ("#B5BDC6", None),
    "sys": ("#8B949E", None),
}


def render_log_png(rows: list[tuple[str, str]], title: str, subtitle: str, max_rows: int = 160, width: int = 1400) -> Image.Image:
    """Desenha o registo (lista de (tipo, texto)) numa imagem escura legível."""
    f = _font(15)
    fb = _font(20)
    fs = _font(13)
    rows = rows[-max_rows:]
    lh = 22
    # quebra linhas longas
    wrapped: list[tuple[str, str]] = []
    per = max((width - 40) // 9, 40)
    for kind, text in rows:
        text = text.replace("\t", "    ")
        chunks = [text[i:i + per] for i in range(0, len(text), per)] or [""]
        if len(chunks) > MAX_CHUNKS_PER_ROW:  # linhas gigantes (JSON no logcat) não podem esticar a imagem sem fim
            chunks = chunks[:MAX_CHUNKS_PER_ROW]
            chunks[-1] = chunks[-1][:-1] + "…"
        for i, c in enumerate(chunks):
            wrapped.append((kind, ("   " if i else "") + c))
    wrapped = wrapped[-MAX_PNG_LINES:]  # 160 linhas x 5000 caracteres davam uma imagem de ~110 000 px (centenas de MB)
    height = 90 + lh * max(len(wrapped), 1) + 30
    im = Image.new("RGB", (width, height), "#101316")
    d = ImageDraw.Draw(im)
    d.text((20, 18), title, font=fb, fill="#E5E8EB")
    d.text((20, 50), subtitle, font=fs, fill="#8B949E")
    d.line([(20, 78), (width - 20, 78)], fill="#2A3036", width=1)
    y = 90
    for kind, text in wrapped:
        fg, bg = KIND_COLORS.get(kind, KIND_COLORS["info"])
        if bg:
            d.rectangle([14, y - 2, width - 14, y + lh - 4], fill=bg)
        d.text((20, y), text, font=f, fill=fg)
        y += lh
    d.text((20, height - 24), "APKit %s" % __version__, font=fs, fill="#5F6872")
    return im


def save_log_png(rows, title: str, subtitle: str, app_name: str) -> Path:
    tmp = paths.tmp_dir() / ("log_%d.png" % int(time.time() * 1000))
    render_log_png(rows, title, subtitle).save(tmp, format="PNG")
    return paths.store(tmp, paths.out_file(app_name, "erros", "png"))


def save_window_png(widget, app_name: str) -> Path:
    """Captura a janela do APKit (ecrã real; só funciona com a janela visível)."""
    from PIL import ImageGrab

    widget.update_idletasks()
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    w, h = widget.winfo_width(), widget.winfo_height()
    try:
        im = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    except TypeError:
        im = ImageGrab.grab(bbox=(x, y, x + w, y + h))
    tmp = paths.tmp_dir() / ("win_%d.png" % int(time.time() * 1000))
    im.convert("RGB").save(tmp, format="PNG")
    return paths.store(tmp, paths.out_file(app_name, "janela", "png"))


def app_status_text(*, app_name: str, package: str, device: str, android: str, serial: str, installed: str,
                    apk_version: str, running: bool, counts: dict, details: str = "") -> str:
    lines = [
        "APKit - estado da app",
        "=" * 40,
        "Data/hora      : %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "APKit          : %s" % __version__,
        "App            : %s (%s)" % (app_name, package),
        "Telemóvel      : %s (Android %s) [%s]" % (device or "?", android or "?", serial or "?"),
        "Versão no tel. : %s" % (installed or "não instalado"),
        "Versão do APK  : %s" % (apk_version or "-"),
        "A correr       : %s" % ("sim" if running else "não"),
        "Falhas         : %d" % counts.get("crash", 0),
        "Erros          : %d" % counts.get("error", 0),
        "Avisos         : %d" % counts.get("warn", 0),
    ]
    if details:
        lines += ["", details]
    return "\n".join(lines) + "\n"


def write_report(text: str, app_name: str, prefix: str = "relatorio") -> Path:
    return paths.write_text(paths.out_file(app_name, prefix, "txt"), text)


def bug_bundle(adb, *, app_name: str, package: str, report_text: str, rows: list[tuple[str, str]],
               device_text: str, video: Path | None = None, screenshot: bool = True) -> tuple[Path, list[str]]:
    """Cria um ZIP com: informação, relatório, logcat, estado da app, captura e (opcional) vídeo.

    Devolve (caminho, avisos). Cada parte que falhar é registada nos avisos, sem falhar o resto."""
    warns: list[str] = []
    tmp = paths.tmp_dir() / ("bundle_%d.zip" % int(time.time() * 1000))
    try:
        _write_bundle(adb, tmp, warns, app_name, package, report_text, rows, device_text, video, screenshot)
    except BaseException:
        tmp.unlink(missing_ok=True)  # não deixar um ZIP a meio na pasta temporária
        raise
    return paths.store(tmp, paths.out_file(app_name, "bugreport", "zip")), warns


def _write_bundle(adb, tmp, warns, app_name, package, report_text, rows, device_text, video, screenshot) -> None:
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LEIA-ME.txt", "Pacote de diagnóstico do APKit %s\nApp: %s (%s)\nGerado: %s\n"
                   % (__version__, app_name, package, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        z.writestr("dispositivo.txt", device_text)
        z.writestr("relatorio.txt", report_text)
        z.writestr("erros_filtrados.txt", "\n".join(t for _, t in rows) + "\n")
        r = adb.run("logcat", "-d", "-v", "threadtime", "-t", "3000", timeout=40)
        if r.ok or r.out:
            z.writestr("logcat.txt", r.out)
        else:
            warns.append("logcat")
        if package:
            r = adb.shell("dumpsys", "package", package, timeout=30)
            if r.ok:
                z.writestr("pacote_%s.txt" % package, r.out)
            else:
                warns.append("dumpsys package")
        r = adb.shell("dumpsys", "meminfo", package or "-a", timeout=30)
        if r.ok:
            z.writestr("memoria.txt", r.out[:200000])
        if screenshot:
            try:
                z.writestr("captura.png", adb.screencap_bytes())
            except Exception:
                warns.append("captura")
        if video and Path(video).is_file():  # o vídeo já está comprimido: ZIP_STORED poupa tempo e CPU
            z.write(video, "video" + Path(video).suffix, compress_type=zipfile.ZIP_STORED)


def device_summary(info: dict, live: dict | None = None, mem: dict | None = None) -> str:
    live = live or {}
    lines = ["APKit %s" % __version__, "Nome      : %s" % info.get("name", "?"), "Modelo    : %s" % info.get("model", "?"),
             "Android   : %s (API %s)" % (info.get("android", "?"), info.get("sdk", "?")),
             "ABI       : %s" % info.get("abi", "?"), "Ecrã      : %s @ %s dpi" % (info.get("size", "?"), info.get("density", "?")),
             "Segurança : %s" % info.get("patch", "?"), "Série     : %s" % info.get("serial", "?")]
    if "level" in live:
        lines.append("Bateria   : %s%% (%s)" % (live["level"], live.get("status", "")))
    st = live.get("storage")
    if st:
        lines.append("Armazen.  : %s livres de %s" % (parsers.human_bytes(st["avail"]), parsers.human_bytes(st["total"])))
    if mem:
        lines.append("RAM       : %s usados de %s" % (parsers.human_bytes(mem["used"]), parsers.human_bytes(mem["total"])))
    return "\n".join(lines) + "\n"
