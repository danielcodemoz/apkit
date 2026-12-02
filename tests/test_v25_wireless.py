"""v0.2.5: ligação sem fios (parsers + assistente com o adb falso), guia de primeira ligação (detecção USB, estados, marcas)."""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest

from apkit import guide, wireless
from test_audit_fake import FAKE, adb  # noqa: F401  (fixture)

PC = ["192.168.1.10"]
needs_fake = pytest.mark.skipif(os.name == "nt", reason="adb falso é um script com shebang")
NOSLEEP = lambda s: None  # noqa: E731

ROUTE = """10.20.0.0/16 dev rmnet_data1 proto kernel scope link src 10.20.4.9
192.168.1.0/24 dev wlan0 proto kernel scope link src 192.168.1.23
"""


# ------------------------------------------------------------------ parsers
def test_parse_ip_route_prefers_wlan_over_mobile_data():
    assert wireless.parse_ip_route(ROUTE) == "192.168.1.23"
    assert wireless.parse_ip_route("10.0.0.0/8 dev rmnet0 src 10.1.1.1") == ""  # só dados móveis: sem Wi-Fi
    assert wireless.parse_ip_route("") == ""


def test_parse_addr_and_prop():
    assert wireless.parse_addr_show("    inet 192.168.0.77/24 brd 192.168.0.255 scope global wlan0") == "192.168.0.77"
    assert wireless.parse_addr_show("    inet 169.254.3.4/16") == ""
    assert wireless.parse_prop_ip("192.168.43.5\n") == "192.168.43.5"
    assert wireless.parse_prop_ip("") == ""


def test_same_network():
    assert wireless.same_network("192.168.1.23", "192.168.1.10")
    assert not wireless.same_network("192.168.1.23", "192.168.0.10")
    assert wireless.same_network("", "192.168.0.10")  # desconhecido: não bloqueia


def test_parse_mdns():
    t = ("List of discovered mdns services\n"
         "adb-ABC123-xyz\t_adb-tls-connect._tcp.\t192.168.1.23:37099\n"
         "adb-ABC123-xyz\t_adb-tls-pairing._tcp.\t192.168.1.23:41221\n")
    s = wireless.parse_mdns(t)
    assert [(x.kind, x.hostport) for x in s] == [("connect", "192.168.1.23:37099"), ("pairing", "192.168.1.23:41221")]
    assert wireless.parse_mdns("List of discovered mdns services\n") == []


def test_parse_tcpip_result():
    assert wireless.parse_tcpip_result("restarting in TCP mode port: 5555")
    assert not wireless.parse_tcpip_result("error: device unauthorized")


# ------------------------------------------------------------------ assistente com o adb falso
def _state(tmp_path):
    return tmp_path / "st" / "state.json"


def _set(tmp_path, **kw):
    p = _state(tmp_path)
    s = json.loads(p.read_text()) if p.exists() else {"mode": "device", "installed": {}, "running": {}, "logs": []}
    s.update(kw)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(s))


@needs_fake
def test_setup_cable_happy_path(adb, tmp_path):
    seen = []
    o = wireless.setup_cable(adb, pc_ips=PC, progress=seen.append, sleep=NOSLEEP)
    assert o.ok and o.ip == "192.168.1.23" and o.hostport == "192.168.1.23:5555"
    assert [s.key for s in o.steps] == ["ip", "tcpip", "connect", "verify"] and all(s.ok for s in o.steps)
    assert [s.key for s in seen] == [s.key for s in o.steps]  # a interface vê cada passo à medida que acontece


@needs_fake
def test_setup_cable_no_wifi(adb, tmp_path):
    _set(tmp_path, no_wifi=True)
    o = wireless.setup_cable(adb, pc_ips=PC, sleep=NOSLEEP)
    assert not o.ok and o.problem == "no_wifi"


@needs_fake
def test_setup_cable_other_network_is_explained(adb, tmp_path):
    o = wireless.setup_cable(adb, pc_ips=["192.168.0.4"], sleep=NOSLEEP)
    assert not o.ok and o.problem == "other_network"
    assert "192.168.1.x" in o.steps[-1].text and "192.168.0.x" in o.steps[-1].text
    st = _state(tmp_path)
    assert not st.exists() or "tcpip" not in json.loads(st.read_text())  # nem chegou a mexer no telemóvel


@needs_fake
def test_reconnect_and_disconnect(adb, tmp_path):
    last = {"ip": "192.168.1.23", "port": 5555}
    o = wireless.reconnect(adb, last, pc_ips=PC)
    assert o.ok
    assert wireless.reconnect(adb, {}, pc_ips=PC).problem == "nothing_saved"
    assert wireless.reconnect(adb, last, pc_ips=["10.0.0.2"]).problem == "other_network"
    bad = wireless.reconnect(adb, {"ip": "10.9.9.9", "port": 5555}, pc_ips=["10.9.9.2"])
    assert not bad.ok and bad.problem == "connect"
    d = wireless.disconnect(adb, last, usb_serial="0a1b2c3d")
    assert d.ok and [s.key for s in d.steps] == ["disconnect", "usb"]
    assert "wifi" not in json.loads(_state(tmp_path).read_text())


@needs_fake
def test_pair_flow_uses_mdns_for_the_connect_port(adb, tmp_path):
    _set(tmp_path, mdns=[["adb-X-1", "_adb-tls-connect._tcp.", "192.168.1.23:37099"]])
    o = wireless.pair_and_connect(adb, "192.168.1.23:41221", "123456", pc_ips=PC, sleep=NOSLEEP)
    assert o.ok and o.port == 37099 and o.ip == "192.168.1.23"
    w = wireless.pair_and_connect(adb, "192.168.1.23:41221", "000000", pc_ips=PC, sleep=NOSLEEP)
    assert not w.ok and w.problem == "pair"
    n = wireless.pair_and_connect(adb, "192.168.0.99:41221", "123456", pc_ips=PC, sleep=NOSLEEP)
    assert n.problem == "other_network"


@needs_fake
def test_pair_without_mdns_port_gives_a_hint(adb, tmp_path):
    o = wireless.pair_and_connect(adb, "192.168.1.23:41221", "123456", pc_ips=PC, sleep=NOSLEEP)
    assert not o.ok and o.problem == "no_connect_port"


# ------------------------------------------------------------------ guia: USB, marcas, estados
PNP = json.dumps([
    {"FriendlyName": "USB Root Hub", "InstanceId": "USB\\ROOT_HUB30\\4&1", "Class": "USB"},
    {"FriendlyName": "CPH2669", "InstanceId": "USB\\VID_22D9&PID_2764\\0123", "Class": "WPD"},
    {"FriendlyName": "Teclado", "InstanceId": "USB\\VID_046D&PID_C31C\\9", "Class": "Keyboard"},
])


def test_parse_pnp_finds_phone_without_debugging():
    p = guide.parse_pnp_json(PNP)
    assert len(p) == 1 and p[0].brand == "oppo" and p[0].vid == "22d9" and p[0].label == "CPH2669"
    one = json.dumps({"FriendlyName": "SAMSUNG Android", "InstanceId": "USB\\VID_04E8&PID_6860\\1", "Class": "AndroidUsbDeviceClass"})
    assert guide.parse_pnp_json(one)[0].brand == "samsung"  # um só dispositivo vem como objecto, não lista
    assert guide.parse_pnp_json("") == [] and guide.parse_pnp_json("not json") == []


def test_parse_lsusb():
    t = "Bus 001 Device 004: ID 2717:ff48 Xiaomi Inc. Mi/Redmi series (MTP)\nBus 001 Device 001: ID 1d6b:0002 Linux Foundation 2.0 root hub"
    p = guide.parse_lsusb(t)
    assert [x.brand for x in p] == ["xiaomi"]


def test_guide_state_and_modal():
    dev = lambda st: SimpleNamespace(state=st, ready=st == "device")  # noqa: E731
    phone = [guide.UsbPhone("22d9", "CPH2669", "oppo")]
    assert guide.guide_state([], []) == "none"
    assert guide.guide_state([], phone) == "usb_no_debug"
    assert guide.guide_state([dev("unauthorized")], phone) == "unauthorized"
    assert guide.guide_state([dev("device")], phone) == "ready"
    assert guide.guide_state([dev("offline")], []) == "offline"
    assert guide.modal_for("usb_no_debug") == "debug" and guide.modal_for("unauthorized") == "authorize"
    assert guide.modal_for("ready") == "" and guide.modal_for("none") == ""


def test_every_brand_has_steps_and_text():
    for b in guide.BRAND_ORDER:
        assert len(guide.GUIDE_STEPS[b]) == 4 and b in guide.BRAND_NAMES
    assert guide.brand_from_text("OPPO CPH2669") == "oppo" and guide.brand_from_text("Galaxy S23") == "samsung"
    assert guide.brand_from_text("Pixel") == "generic" and "7 vezes" in guide.UNIVERSAL_PATH
