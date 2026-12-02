"""v0.2.6: o ícone do APKit tem de ser o que a janela usa (o CustomTkinter punha o dele, azul, 200 ms depois)."""
from __future__ import annotations

import os

import customtkinter as ctk
import pytest

from apkit import icon
from ui_helpers import needs_x


class FakeWin:
    def __init__(self):
        self.calls = []

    def iconbitmap(self, bitmap=None, default=None):
        self.calls.append((bitmap, default))


def test_apply_window_icon_uses_iconbitmap_with_our_file(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "ad"))
    icon._ico_cache.clear()
    w = FakeWin()
    assert icon.apply_window_icon(w)
    bitmap, default = w.calls[0]
    assert default is None and bitmap.endswith("apkit.ico") and os.path.exists(bitmap)  # bitmap (da janela), não só default (da classe)
    assert icon.ico_sizes(bitmap) == list(icon.SIZES)


def test_ctk_blue_icon_hook_is_replaced_for_every_window_type():
    orig = (ctk.CTk._windows_set_titlebar_icon, ctk.CTkToplevel._windows_set_titlebar_icon)
    try:
        assert icon.install_ctk_patch()
        for cls in (ctk.CTk, ctk.CTkToplevel):
            assert cls._windows_set_titlebar_icon.__module__ == "apkit.icon"  # já não é o do CustomTkinter
    finally:
        ctk.CTk._windows_set_titlebar_icon, ctk.CTkToplevel._windows_set_titlebar_icon = orig


def test_patched_hook_never_calls_ctk_default_icon(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_APPDATA", str(tmp_path / "ad"))
    icon._ico_cache.clear()
    orig = (ctk.CTk._windows_set_titlebar_icon, ctk.CTkToplevel._windows_set_titlebar_icon)
    try:
        icon.install_ctk_patch()
        w = FakeWin()
        ctk.CTkToplevel._windows_set_titlebar_icon(w)
        assert [c[0] for c in w.calls if "CustomTkinter_icon" in str(c[0])] == [] and len(w.calls) == 1
    finally:
        ctk.CTk._windows_set_titlebar_icon, ctk.CTkToplevel._windows_set_titlebar_icon = orig


def test_app_id_is_new_and_neutral():
    assert icon.APP_ID == "APKit.DesktopApp.2"  # novo: não herda associações antigas da barra de tarefas
    assert "daniel" not in icon.APP_ID.lower()


@needs_x
def test_real_windows_get_the_patch_through_app(tmp_path, monkeypatch):
    from ui_helpers import close_app, make_app

    a = make_app(tmp_path, monkeypatch)
    try:
        assert ctk.CTkToplevel._windows_set_titlebar_icon.__module__ == "apkit.icon"
    finally:
        close_app(a)
