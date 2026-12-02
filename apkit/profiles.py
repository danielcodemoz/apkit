"""Perfis de fluidez do ecrã do telemóvel (v0.2.5): Rápido / Equilibrado / Qualidade (funções puras, testadas).

Cada perfil fixa a resolução máxima, o débito e o limite de imagens por segundo. Quem mexer num dos três valores à mão
fica em «Personalizado» (os valores ficam como estão)."""
from __future__ import annotations

PROFILES: dict[str, dict] = {
    "rapido": {"mirror_max_size": 720, "mirror_bitrate": "4M", "mirror_fps": 60},
    "equilibrado": {"mirror_max_size": 1024, "mirror_bitrate": "8M", "mirror_fps": 60},
    "qualidade": {"mirror_max_size": 0, "mirror_bitrate": "16M", "mirror_fps": 60},
}
ORDER = ("rapido", "equilibrado", "qualidade", "personalizado")
DEFAULT = "equilibrado"
FPS_CHOICES = (15, 24, 30, 45, 60, 90, 120)
BITRATE_CHOICES = ("2M", "4M", "6M", "8M", "12M", "16M", "24M")
SIZE_CHOICES = (480, 720, 1024, 1280, 1920, 0)  # 0 = tamanho original


def apply_profile(cfg, name: str) -> bool:
    """Copia os valores do perfil para a configuração. «personalizado» não muda nada."""
    vals = PROFILES.get(name)
    cfg.mirror_profile = name if (vals or name == "personalizado") else DEFAULT
    if not vals:
        return False
    for k, v in vals.items():
        setattr(cfg, k, v)
    return True


def detect_profile(cfg) -> str:
    """O perfil cujos valores coincidem com a configuração; senão «personalizado»."""
    for name, vals in PROFILES.items():
        if all(getattr(cfg, k, None) == v for k, v in vals.items()):
            return name
    return "personalizado"


def scrcpy_video_args(opts: dict, major: int) -> list[str]:
    """Opções de vídeo do scrcpy para fluidez (só as que a versão aceita)."""
    out: list[str] = []
    fps = int(opts.get("mirror_fps") or 0)
    if major >= 2:
        if fps > 0:
            out += ["--max-fps", str(fps)]
        out += ["--video-codec=h264", "--video-buffer=0"]
    if major >= 3:
        out += ["--no-mouse-hover"]  # sem tráfego de «rato por cima» para o telemóvel
    return out
