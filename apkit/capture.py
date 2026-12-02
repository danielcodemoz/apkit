"""Método de emergência para ver o ecrã dentro da coluna quando nenhum método de incorporação do scrcpy resulta:
capturas contínuas com `adb exec-out screencap` (cru, sem compressão PNG no telemóvel) desenhadas num canvas Tk.
Dá poucas imagens por segundo (≈2–5, conforme o telemóvel e o cabo), mas o ecrã fica SEMPRE dentro do APKit."""
from __future__ import annotations

import logging
import struct
import subprocess
import threading
import time

from . import tools

log = logging.getLogger("apkit")


def parse_screencap(data: bytes):
    """Saída crua do `screencap`: cabeçalho (largura, altura, formato[, espaço de cor]) + RGBA. Devolve uma imagem PIL ou None.
    O cabeçalho tem 12 bytes (Android ≤ 8) ou 16 (Android ≥ 9): deduz-se pelo tamanho total."""
    from PIL import Image

    if len(data) < 16:
        return None
    w, h = struct.unpack_from("<II", data, 0)
    if not (16 <= w <= 16384 and 16 <= h <= 16384):
        try:  # talvez seja um PNG (screencap -p)
            import io

            return Image.open(io.BytesIO(data)).convert("RGB")
        except Exception:
            return None
    body = w * h * 4
    head = len(data) - body
    if head not in (12, 16, 20):
        return None
    return Image.frombuffer("RGBA", (w, h), data[head:head + body], "raw", "RGBA", 0, 1).convert("RGB")


class ScreenCapture:
    def __init__(self, adb_path: str | None, serial: str) -> None:
        self.adb_path = adb_path or tools.find_tool("adb")
        self.serial = serial
        self._lock = threading.Lock()
        self._frame = None
        self._new = False
        self._stop = threading.Event()
        self.target: tuple[int, int] = (0, 0)  # tamanho para onde a thread já reduz a imagem
        self.size: tuple[int, int] = (0, 0)  # tamanho real do telemóvel
        self.error = ""
        self.fps = 0.0
        self.frames = 0
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop.clear()
        self.thread = threading.Thread(target=self._run, daemon=True, name="capture")
        self.thread.start()

    def stop(self) -> None:
        self._stop.set()

    def take(self):
        """A imagem mais recente (uma só vez), ou None."""
        with self._lock:
            if not self._new:
                return None
            self._new = False
            return self._frame

    def _grab(self) -> bytes:
        cmd = [self.adb_path or "adb"] + (["-s", self.serial] if self.serial else []) + ["exec-out", "screencap"]
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15,
                           creationflags=tools.popen_flags())
        if p.returncode != 0 or not p.stdout:
            raise RuntimeError((p.stderr or b"").decode("utf-8", "replace").strip()[-200:] or "screencap sem dados")
        return p.stdout

    def _run(self) -> None:
        from PIL import Image

        fails, t_prev, ema = 0, time.time(), 0.0
        while not self._stop.is_set():
            try:
                img = parse_screencap(self._grab())
                if img is None:
                    raise RuntimeError("formato de captura desconhecido")
                self.size = img.size
                tw, th_ = self.target
                if tw > 8 and th_ > 8 and (tw, th_) != img.size:
                    img = img.resize((tw, th_), Image.BILINEAR)
                with self._lock:
                    self._frame, self._new = img, True
                self.frames += 1
                fails, self.error = 0, ""
                now = time.time()
                ema = 0.7 * ema + 0.3 * (1.0 / max(now - t_prev, 0.01)) if ema else 1.0 / max(now - t_prev, 0.01)
                self.fps, t_prev = ema, now
            except Exception as ex:
                fails += 1
                self.error = str(ex)
                log.warning("captura: %s", ex)
                if self._stop.wait(min(0.5 * fails, 3.0)):
                    break
