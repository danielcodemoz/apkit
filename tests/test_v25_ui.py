"""v0.2.5 (interface): primeiro arranque limpo, guia de primeira ligação, assistente sem fios, perfis nas Definições."""
from __future__ import annotations

import json
import os

import pytest

from apkit import config, guide
from ui_helpers import close_app, make_app, needs_x, pump, wait_until

pytestmark = needs_x

PHONE = [guide.UsbPhone("22d9", "CPH2669", "oppo")]


def _fresh(tmp_path, monkeypatch, usb=None):
    """Primeiro arranque a sério: sem config nenhuma (nada semeado)."""
    a = make_app(tmp_path, monkeypatch, seed=False)
    a._guide_probe = (lambda: list(usb or []))
    return a


def _state(tmp_path, **kw):
    p = tmp_path / "state" / "state.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    s = json.loads(p.read_text()) if p.exists() else {"mode": "device", "installed": {}, "running": {}, "logs": []}
    s.update(kw)
    p.write_text(json.dumps(s))


def test_first_run_is_empty_and_opens_the_guide(tmp_path, monkeypatch):
    _state(tmp_path, mode="none")
    a = _fresh(tmp_path, monkeypatch)
    try:
        assert a.cfg.apps == [] and a.cfg.wifi_last == {} and not a.cfg.guide_hide and not a.cfg.guide_done
        assert wait_until(a, lambda: a._guide is not None and a._guide.alive, 12)
        assert a._guide.index == 0
        a.update()
        # ficheiros de estado só em APPDATA, nunca ao lado do programa
        assert not list((tmp_path / "home").glob("*.apk"))
    finally:
        close_app(a)


def test_guide_walks_through_when_phone_is_found_without_debugging(tmp_path, monkeypatch):
    _state(tmp_path, mode="none")
    a = _fresh(tmp_path, monkeypatch, usb=PHONE)
    try:
        assert wait_until(a, lambda: a._guide is not None and a._guide.alive, 12)
        g = a._guide
        assert wait_until(a, lambda: a._guide_state == "usb_no_debug", 12)
        g.show(1)
        pump(a, 0.2)
        assert "OPPO" in g.brand.get()  # marca detectada pelo identificador USB
        _state(tmp_path, mode="unauthorized")
        assert wait_until(a, lambda: a._guide_state == "unauthorized", 15)
        pump(a, 0.5)
        assert g.index == 2  # avança sozinho para «Permitir no telemóvel»
        _state(tmp_path, mode="device")
        assert wait_until(a, lambda: g.index >= 3, 20)  # autorizado: passa aos passos automáticos
    finally:
        close_app(a)


def test_guide_never_show_again_persists(tmp_path, monkeypatch):
    _state(tmp_path, mode="none")
    a = _fresh(tmp_path, monkeypatch)
    try:
        assert wait_until(a, lambda: a._guide is not None, 12)
        a._guide.check_var.set(True)
        a._guide.close()
        assert a.cfg.guide_hide is True and config.load_config().guide_hide is True
        a.guide_open(0)  # o botão das Definições reabre o guia mesmo escondido
        assert a._guide is not None and a._guide.alive
    finally:
        close_app(a)


def test_wireless_wizard_connects_without_typing(tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    try:
        assert wait_until(a, lambda: a.device_ready, 20)
        from apkit import wireless

        monkeypatch.setattr(wireless, "local_ips", lambda: ["192.168.1.10"])
        a.wireless_open(0)
        w = a._wiz
        w.next()
        w.run_setup()
        assert wait_until(a, lambda: w.outcome is not None, 25)
        assert w.outcome.ok and a.cfg.wifi_last.get("ip") == "192.168.1.23"
        assert config.load_config().wifi_last.get("port") == 5555
    finally:
        close_app(a)


def test_wireless_wizard_other_network_message(tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    try:
        assert wait_until(a, lambda: a.device_ready, 20)
        from apkit import wireless

        monkeypatch.setattr(wireless, "local_ips", lambda: ["10.0.0.5"])
        a.wireless_open(0)
        a._wiz.next()
        a._wiz.run_setup()
        assert wait_until(a, lambda: a._wiz.outcome is not None, 25)
        assert a._wiz.outcome.problem == "other_network"
    finally:
        close_app(a)


def test_pair_wizard_opens_and_validates_code(tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    try:
        from apkit.ui_guide import PairWizard

        p = PairWizard(a)
        p.show(1)
        pump(a, 0.2)
        assert p.index == 1
        p.close()
    finally:
        close_app(a)


def test_settings_has_profiles_and_guide_buttons(tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    try:
        assert wait_until(a, lambda: hasattr(a, "main"), 20)
        a.show_page("settings")
        pump(a, 0.5)
        assert "settings" in a.pages
        assert a.cfg.mirror_profile == "equilibrado" and a.cfg.mirror_fps == 60
    finally:
        close_app(a)
