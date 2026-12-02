"""Ligação sem fios (v0.2.5): tudo o que não é interface (testado com o adb falso e com texto de exemplo).

Caminho 1 (com cabo, qualquer Android): `adb tcpip` -> descobrir o IP do telemóvel -> `adb connect` -> confirmar.
Caminho 2 (Android 11+, sem cabo): `adb pair` com o código de 6 dígitos -> descobrir a porta de ligação por mDNS -> `adb connect`.
O utilizador nunca escreve IP nem porta no caminho 1, e no caminho 2 só o que o telemóvel mostra (ou nada, com mDNS)."""
from __future__ import annotations

import re
import socket
import time
from dataclasses import dataclass, field
from typing import Callable

DEFAULT_PORT = 5555
IP_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")


# -- texto do telemóvel -> IP ---------------------------------------------------------
def _valid_ip(ip: str) -> bool:
    try:
        p = [int(x) for x in ip.split(".")]
    except ValueError:
        return False
    return len(p) == 4 and all(0 <= x <= 255 for x in p) and p[0] not in (0, 127) and not (p[0] == 169 and p[1] == 254)


def parse_ip_route(text: str) -> str:
    """`ip route` -> IP da interface Wi-Fi. Prefere a linha da wlan* (`... dev wlan0 ... src 192.168.1.23`)."""
    best = ""
    for line in text.splitlines():
        m = re.search(r"\bdev\s+(\S+).*?\bsrc\s+(\d{1,3}(?:\.\d{1,3}){3})", line)
        if not m or not _valid_ip(m.group(2)):
            continue
        if m.group(1).startswith("wlan"):
            return m.group(2)
        if not best and not m.group(1).startswith(("rmnet", "ccmni", "lo", "dummy", "tun")):
            best = m.group(2)
    return best


def parse_addr_show(text: str) -> str:
    """`ip -f inet addr show wlan0` -> IP."""
    for m in re.finditer(r"\binet\s+(\d{1,3}(?:\.\d{1,3}){3})/\d+", text):
        if _valid_ip(m.group(1)):
            return m.group(1)
    return ""


def parse_prop_ip(text: str) -> str:
    m = IP_RE.search(text or "")
    return m.group(1) if m and _valid_ip(m.group(1)) else ""


def subnet24(ip: str) -> str:
    return ".".join(ip.split(".")[:3]) if ip else ""


def same_network(ip_a: str, ip_b: str) -> bool:
    """Heurística /24 (a rede doméstica comum). Vazio = desconhecido (assume que sim)."""
    if not ip_a or not ip_b:
        return True
    return subnet24(ip_a) == subnet24(ip_b)


def local_ips() -> list[str]:
    """Endereços IPv4 do computador (sem ligar a ninguém)."""
    out: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))  # endereço de documentação: não envia nada, só escolhe a interface
        out.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if _valid_ip(ip) and ip not in out:
                out.append(ip)
    except OSError:
        pass
    return [i for i in out if _valid_ip(i)]


# -- mDNS (`adb mdns services`) --------------------------------------------------------
@dataclass
class MdnsService:
    name: str
    kind: str  # pairing | connect
    host: str
    port: int

    @property
    def hostport(self) -> str:
        return "%s:%d" % (self.host, self.port)


def parse_mdns(text: str) -> list[MdnsService]:
    """`adb mdns services`: «adb-XXXX-yyy  _adb-tls-pairing._tcp.  192.168.1.5:37123»."""
    out: list[MdnsService] = []
    for line in text.splitlines():
        m = re.search(r"^\s*(\S+)\s+_adb-tls-(pairing|connect)\._tcp\.?\s+(\d{1,3}(?:\.\d{1,3}){3}):(\d{2,5})", line)
        if m:
            out.append(MdnsService(m.group(1), m.group(2), m.group(3), int(m.group(4))))
    return out


def parse_tcpip_result(text: str) -> bool:
    t = text.lower()
    return "restarting in tcp mode" in t or "already in tcp" in t or ("tcp mode" in t and "error" not in t)


# -- resultado de cada passo (a interface mostra a lista) -----------------------------
@dataclass
class Step:
    key: str       # tcpip | ip | connect | verify | pair | mdns
    ok: bool
    text: str      # mensagem em português
    detail: str = ""


@dataclass
class Outcome:
    ok: bool
    ip: str = ""
    port: int = DEFAULT_PORT
    steps: list[Step] = field(default_factory=list)
    problem: str = ""   # no_wifi | other_network | tcpip | connect | verify | no_usb | pair | ...

    @property
    def hostport(self) -> str:
        return "%s:%d" % (self.ip, self.port) if self.ip else ""


def phone_ip(adb) -> str:
    """IP do telemóvel na Wi-Fi: `ip route` -> `ip addr show wlan0` -> propriedade DHCP."""
    r = adb.sh("ip route", timeout=8)
    ip = parse_ip_route(r.out) if r.ok else ""
    if not ip:
        r = adb.sh("ip -f inet addr show wlan0", timeout=8)
        ip = parse_addr_show(r.out) if r.ok else ""
    if not ip:
        r = adb.sh("getprop dhcp.wlan0.ipaddress", timeout=8)
        ip = parse_prop_ip(r.out) if r.ok else ""
    return ip


def setup_cable(adb, port: int = DEFAULT_PORT, pc_ips: list[str] | None = None, progress: Callable[[Step], None] | None = None,
                sleep: Callable[[float], None] = time.sleep) -> Outcome:
    """Com o cabo ligado: activa o modo TCP/IP, descobre o IP, liga-se e confirma. Nunca pede IP nem porta."""
    o = Outcome(False, port=port)

    def add(key, ok, text, detail=""):
        st = Step(key, ok, text, detail)
        o.steps.append(st)
        if progress:
            progress(st)

    ip = phone_ip(adb)
    if not ip:
        add("ip", False, "O telemóvel não está ligado à Wi‑Fi (ou não consegui ver o endereço).")
        o.problem = "no_wifi"
        return o
    o.ip = ip
    mine = pc_ips if pc_ips is not None else local_ips()
    if mine and not any(same_network(ip, m) for m in mine):
        add("ip", False, "O telemóvel está na rede %s.x e o computador em %s.x." % (subnet24(ip), ", ".join(sorted({subnet24(m) + ".x" for m in mine}))),
            "redes diferentes")
        o.problem = "other_network"
        return o
    add("ip", True, "Endereço do telemóvel: %s" % ip)
    r = adb.run("tcpip", str(port), timeout=15)
    if not (r.ok and parse_tcpip_result(r.text)):
        add("tcpip", False, "O telemóvel não aceitou o modo sem fios.", r.text.strip()[-200:])
        o.problem = "tcpip"
        return o
    add("tcpip", True, "Modo sem fios activado na porta %d." % port)
    sleep(1.6)  # o adbd reinicia em modo TCP
    ok, text = False, ""
    for attempt in range(3):
        r = adb.run("connect", "%s:%d" % (ip, port), timeout=20, serial=False)
        text = r.text.strip()
        ok = ("connected to" in text or "already connected" in text) and "failed" not in text and "cannot" not in text
        if ok:
            break
        sleep(1.2)
    if not ok:
        add("connect", False, "Não consegui ligar a %s:%d." % (ip, port), text[-200:])
        o.problem = "connect"
        return o
    add("connect", True, "Ligado a %s:%d." % (ip, port))
    devs, _ = adb.devices()
    if any(d.serial == "%s:%d" % (ip, port) and d.ready for d in devs):
        add("verify", True, "Confirmado: o telemóvel responde sem fios.")
        o.ok = True
    else:
        add("verify", False, "Liguei-me, mas o telemóvel ainda não aparece como pronto.")
        o.problem = "verify"
    return o


def reconnect(adb, last: dict, pc_ips: list[str] | None = None) -> Outcome:
    """Volta a ligar ao último telemóvel sem fios (IP e porta guardados)."""
    ip, port = str(last.get("ip") or ""), int(last.get("port") or DEFAULT_PORT)
    o = Outcome(False, ip, port)
    if not ip:
        o.problem = "nothing_saved"
        o.steps.append(Step("connect", False, "Ainda não há nenhum telemóvel sem fios guardado."))
        return o
    mine = pc_ips if pc_ips is not None else local_ips()
    if mine and not any(same_network(ip, m) for m in mine):
        o.problem = "other_network"
        o.steps.append(Step("connect", False, "Estás noutra rede: o telemóvel estava em %s.x e o computador está em %s." % (
            subnet24(ip), ", ".join(sorted({subnet24(m) + ".x" for m in mine})))))
        return o
    r = adb.run("connect", "%s:%d" % (ip, port), timeout=15, serial=False)
    text = r.text.strip()
    ok = ("connected to" in text or "already connected" in text) and "failed" not in text and "cannot" not in text
    o.ok = ok
    if not ok:
        o.problem = "connect"
    o.steps.append(Step("connect", ok, ("Ligado a %s:%d." % (ip, port)) if ok else
                        "Não consegui ligar a %s:%d. O telemóvel está ligado à mesma Wi‑Fi e com o modo sem fios activo?" % (ip, port), text[-200:]))
    return o


def disconnect(adb, last: dict | None = None, usb_serial: str = "") -> Outcome:
    """Desliga o modo sem fios: `adb disconnect` e (com cabo) `adb usb` para o telemóvel voltar ao modo normal."""
    o = Outcome(True)
    hp = ""
    if last and last.get("ip"):
        hp = "%s:%d" % (last["ip"], int(last.get("port") or DEFAULT_PORT))
    r = adb.run("disconnect", *([hp] if hp else []), timeout=10, serial=False)
    o.steps.append(Step("disconnect", r.ok, "Ligação sem fios terminada.", r.text.strip()[-120:]))
    if usb_serial:
        r2 = adb.run("usb", timeout=10)
        o.steps.append(Step("usb", r2.ok, "O telemóvel voltou ao modo normal (USB)."))
    return o


def discover(adb) -> list[MdnsService]:
    r = adb.run("mdns", "services", timeout=10, serial=False)
    return parse_mdns(r.out) if r.ok else []


def pair_and_connect(adb, pair_hostport: str, code: str, pc_ips: list[str] | None = None, sleep: Callable[[float], None] = time.sleep) -> Outcome:
    """Android 11+: emparelha com o código e liga-se (a porta de ligação vem do mDNS: não se escreve)."""
    o = Outcome(False)
    host = pair_hostport.split(":")[0]
    mine = pc_ips if pc_ips is not None else local_ips()
    if mine and not any(same_network(host, m) for m in mine):
        o.problem = "other_network"
        o.steps.append(Step("pair", False, "O telemóvel (%s.x) e o computador (%s) estão em redes diferentes." % (
            subnet24(host), ", ".join(sorted({subnet24(m) + ".x" for m in mine})))))
        return o
    ok, text = adb.pair(pair_hostport, code.strip())
    if not ok:
        o.problem = "pair"
        o.steps.append(Step("pair", False, "O emparelhamento falhou. Confirma o código de 6 dígitos e a porta que o telemóvel mostra (mudam a cada vez).", text[-200:]))
        return o
    o.steps.append(Step("pair", True, "Emparelhado."))
    o.ip = host
    sleep(1.0)
    svc = [s for s in discover(adb) if s.kind == "connect" and s.host == host]
    if not svc:
        sleep(1.5)
        svc = [s for s in discover(adb) if s.kind == "connect" and s.host == host]
    if not svc:
        o.problem = "no_connect_port"
        o.steps.append(Step("mdns", False, "Emparelhado, mas não encontrei a porta de ligação. Na página «Depuração sem fios» vê o «Endereço IP e porta» e usa «Endereço manual»."))
        return o
    o.port = svc[0].port
    o.steps.append(Step("mdns", True, "Porta de ligação encontrada (%d)." % o.port))
    r = adb.run("connect", o.hostport, timeout=20, serial=False)
    ok = "connected to" in r.text or "already connected" in r.text
    o.ok = ok
    o.problem = "" if ok else "connect"
    o.steps.append(Step("connect", ok, ("Ligado a %s." % o.hostport) if ok else "Não consegui ligar a %s." % o.hostport, r.text.strip()[-200:]))
    return o
