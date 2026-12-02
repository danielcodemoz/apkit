"""Guia de primeira ligação (v0.2.5): lógica sem interface — detectar o telemóvel no USB mesmo com a depuração desligada,
decidir em que passo o utilizador está e o texto por marca para activar a depuração USB. Testado sem Tk."""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass

# -- marcas: identificador USB (VID) -> chave; passos por marca (português) ------------------------
VENDOR_IDS = {
    "22d9": "oppo",        # OPPO / Realme / OnePlus (ColorOS)
    "2a70": "oppo",        # OnePlus (OxygenOS = ColorOS)
    "04e8": "samsung",
    "2717": "xiaomi",      # Xiaomi / Redmi / POCO
    "2a45": "generic",     # Meizu
    "12d1": "generic",     # Huawei
    "18d1": "generic",     # Google
    "22b8": "generic",     # Motorola
    "0e8d": "tecno",       # MediaTek (muitos Tecno/Infinix)
    "1782": "tecno",       # Spreadtrum/Unisoc (Tecno/Infinix)
    "0fce": "generic",     # Sony
    "0bb4": "generic",     # HTC
    "1004": "generic",     # LG
    "05c6": "generic",     # Qualcomm (modo de programador)
    "19d2": "generic",     # ZTE
    "2916": "generic",     # Yota
    "0489": "generic",     # Foxconn / Nokia
}
BRAND_NAMES = {"oppo": "OPPO / Realme / OnePlus (ColorOS)", "samsung": "Samsung (One UI)", "xiaomi": "Xiaomi / Redmi / POCO (HyperOS, MIUI)",
               "tecno": "Tecno / Infinix (HiOS, XOS)", "generic": "Outra marca (Android)"}
BRAND_ORDER = ("oppo", "samsung", "xiaomi", "tecno", "generic")

_COMMON_TAIL = ("Volta atrás e abre «Opções de programador» (no fim de «Definições» ou em «Definições adicionais»).",
                "Liga «Depuração USB» e confirma.")
GUIDE_STEPS: dict[str, tuple[str, ...]] = {
    "oppo": ("Abre Definições › Sobre o telemóvel › Versão.", "Toca 7 vezes seguidas em «Número da compilação» (ou «Número da versão») e põe o PIN se pedir.",
             "Volta a Definições › Definições adicionais › Opções de programador.", "Liga «Depuração USB» e confirma. Em ColorOS liga também «Instalar via USB»."),
    "samsung": ("Abre Definições › Acerca do telefone › Informações do software.", "Toca 7 vezes em «Número da compilação» e põe o PIN se pedir.",
                "Volta a Definições e abre «Opções do programador» (no fim da lista).", "Liga «Depuração USB» e confirma."),
    "xiaomi": ("Abre Definições › Sobre o telefone.", "Toca 7 vezes em «Versão do HyperOS» (ou «Versão MIUI»).",
               "Volta a Definições › Definições adicionais › Opções de programador.", "Liga «Depuração USB» e «Instalar via USB» e confirma."),
    "tecno": ("Abre Definições › Sobre o telefone › Versão.", "Toca 7 vezes em «Número da compilação».",
              "Volta a Definições › Sistema (ou Definições do sistema) › Opções de programador.", "Liga «Depuração USB» e confirma."),
    "generic": ("Abre Definições › Sobre o telemóvel › Versão.", "Toca 7 vezes em «Número da compilação».",
                _COMMON_TAIL[0], _COMMON_TAIL[1]),
}
UNIVERSAL_PATH = "Definições › Sobre o telemóvel › Versão › toca 7 vezes no «Número da compilação» › Opções de programador › Depuração USB"


def brand_from_text(text: str) -> str:
    t = (text or "").lower()
    if any(k in t for k in ("oppo", "realme", "oneplus", "coloros", "cph")):
        return "oppo"
    if "samsung" in t or "galaxy" in t:
        return "samsung"
    if any(k in t for k in ("xiaomi", "redmi", "poco", "miui", "hyperos")):
        return "xiaomi"
    if any(k in t for k in ("tecno", "infinix", "itel", "hios", "xos")):
        return "tecno"
    return "generic"


# -- USB: o Windows/Linux sabem que há um telemóvel mesmo sem depuração ----------------------
@dataclass
class UsbPhone:
    vid: str
    name: str
    brand: str

    @property
    def label(self) -> str:
        return self.name or ("USB %s" % self.vid.upper())


_VID_RE = re.compile(r"VID_([0-9A-Fa-f]{4})", re.I)
_HINT_WORDS = ("android", "mtp", "adb", "portable devices", "phone", "telemóvel", "composite adb", "cph", "galaxy", "redmi")


def parse_pnp_json(text: str) -> list[UsbPhone]:
    """Saída de `Get-PnpDevice ... | ConvertTo-Json` -> telemóveis Android prováveis (função pura)."""
    text = (text or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    out: list[UsbPhone] = []
    seen: set[str] = set()
    for d in data if isinstance(data, list) else []:
        if not isinstance(d, dict):
            continue
        iid = str(d.get("InstanceId") or "")
        name = str(d.get("FriendlyName") or "")
        cls = str(d.get("Class") or "")
        m = _VID_RE.search(iid)
        if not m:
            continue
        vid = m.group(1).lower()
        hinted = any(w in name.lower() for w in _HINT_WORDS) or cls.upper() in ("WPD", "ANDROIDUSBDEVICECLASS")
        if vid not in VENDOR_IDS and not hinted:
            continue
        if any(w in name.lower() for w in ("hub", "root", "keyboard", "mouse", "teclado", "rato", "webcam", "bluetooth", "audio", "storage device")):
            continue
        if vid in seen:
            continue
        seen.add(vid)
        out.append(UsbPhone(vid, name, VENDOR_IDS.get(vid) or brand_from_text(name)))
    return out


def parse_lsusb(text: str) -> list[UsbPhone]:
    """Linux (desenvolvimento/QA): `lsusb` -> telemóveis pelo VID conhecido."""
    out: list[UsbPhone] = []
    for line in (text or "").splitlines():
        m = re.search(r"ID\s+([0-9a-fA-F]{4}):[0-9a-fA-F]{4}\s*(.*)", line)
        if m and m.group(1).lower() in VENDOR_IDS and m.group(1).lower() not in ("05c6",):
            vid = m.group(1).lower()
            out.append(UsbPhone(vid, m.group(2).strip(), VENDOR_IDS[vid]))
    return out


PS_SCRIPT = ("Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -like 'USB\\VID_*' -or "
             "$_.InstanceId -like 'USB\\\\VID_*' } | Select-Object FriendlyName,InstanceId,Class | ConvertTo-Json -Compress")


def probe_usb(timeout: float = 12.0) -> list[UsbPhone]:
    """Lista os telemóveis Android ligados por USB (o que o sistema vê, com ou sem depuração). Nunca levanta excepções."""
    try:
        if os.name == "nt":
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", PS_SCRIPT],
                               capture_output=True, text=True, timeout=timeout, creationflags=0x08000000)
            return parse_pnp_json(r.stdout)
        r = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=5)
        return parse_lsusb(r.stdout)
    except (OSError, subprocess.SubprocessError):
        return []


# -- em que passo está o utilizador? ------------------------------------------------------------
def guide_state(devices, usb_phones, adb_error: str = "") -> str:
    """none | usb_no_debug | unauthorized | offline | ready (função pura).

    `devices` = lista de Device do `adb devices`; `usb_phones` = o que o sistema vê no USB."""
    if any(d.ready for d in devices):
        return "ready"
    if any(d.state == "unauthorized" for d in devices):
        return "unauthorized"
    if any(d.state == "offline" for d in devices):
        return "offline"
    if usb_phones and not adb_error:
        return "usb_no_debug"
    if usb_phones:
        return "usb_no_debug"
    return "none"


def modal_for(state: str) -> str:
    """Que passo do guia mostrar quando o estado muda (vazio = nenhum)."""
    return {"usb_no_debug": "debug", "unauthorized": "authorize", "offline": "authorize"}.get(state, "")
