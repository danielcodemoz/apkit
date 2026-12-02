"""Diálogos modais (precisa de um ecrã X: no CI Linux corre com xvfb-run)."""
import os

import pytest

pytestmark = pytest.mark.skipif(os.name == "nt" or not os.environ.get("DISPLAY"), reason="precisa de X11 (xvfb)")


@pytest.fixture()
def root():
    import customtkinter as ctk

    r = ctk.CTk()
    r.withdraw()
    yield r
    try:
        r.destroy()
    except Exception:
        pass


def _click(root, dlg_getter, index):
    """Carrega no botão `index` (0 = o do canto direito, ou seja, o primeiro criado) do último diálogo aberto."""
    def go():
        from apkit import dialogs

        top = [w for w in root.winfo_children() if isinstance(w, dialogs.Dialog)][-1]
        top.foot.winfo_children()[index].invoke()

    root.after(300, go)


def test_form_returns_values_on_ok_and_none_on_cancel(root):
    from apkit import dialogs

    fields = [dict(key="name", label="Nome", value="abc"), dict(key="on", label="Ligar", kind="switch", value=True),
              dict(key="c", label="Escolha", kind="choice", choices=["x", "y"], value="y")]
    _click(root, None, 0)  # primeiro botão criado = OK
    res = dialogs.form(root, "t", fields, "OK", "Cancelar")
    assert res == {"name": "abc", "on": True, "c": "y"}
    _click(root, None, 1)  # Cancelar
    assert dialogs.form(root, "t", fields, "OK", "Cancelar") is None


def test_ask_returns_clicked_id_and_last_button_when_closed(root):
    from apkit import dialogs

    btns = [("yes", "Sim", "danger"), ("no", "Não", "ghost")]
    # os botões são criados em ordem inversa: índice 0 = «no», 1 = «yes»
    _click(root, None, 1)
    assert dialogs.ask(root, "t", "m", btns) == "yes"

    def close():
        top = [w for w in root.winfo_children() if isinstance(w, dialogs.Dialog)][-1]
        top.close()

    root.after(300, close)
    assert dialogs.ask(root, "t", "m", btns) == "no"
