"""Verificador de geometria para QA/testes: acha botões sobrepostos, controlos fora da janela e texto cortado.

Só mede widgets visíveis (mapeados) e ignora o interior dos widgets compostos do customtkinter (botão = canvas + rótulo).
"""
from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

_COMPOSITE = (ctk.CTkButton, ctk.CTkSwitch, ctk.CTkOptionMenu, ctk.CTkEntry, ctk.CTkComboBox, ctk.CTkSegmentedButton,
              ctk.CTkCheckBox, ctk.CTkRadioButton, ctk.CTkProgressBar, ctk.CTkSlider, ctk.CTkTextbox, ctk.CTkLabel)


def _rect(w):
    return w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height()


def _name(w) -> str:
    t = ""
    try:
        t = w.cget("text")
    except Exception:
        pass
    return "%s[%s]" % (type(w).__name__, (t or w.winfo_name())[:24])


def _inside_composite(w) -> bool:
    p = w.master
    while p is not None:
        if isinstance(p, _COMPOSITE):
            return True
        p = getattr(p, "master", None)
    return False


def _clip_chain(w, root):
    """Rectângulo visível de `w` (interseção com todos os ancestrais mapeados)."""
    x0, y0, x1, y1 = _rect(w)
    p = w.master
    while p is not None and p is not root:
        px0, py0, px1, py1 = _rect(p)
        x0, y0, x1, y1 = max(x0, px0), max(y0, py0), min(x1, px1), min(y1, py1)
        p = getattr(p, "master", None)
    return x0, y0, x1, y1


def check(root, min_overlap: int = 6) -> list[str]:
    """Devolve uma lista de problemas (vazia = tudo certo)."""
    root.update_idletasks()
    issues: list[str] = []
    rx0, ry0, rx1, ry1 = _rect(root)

    def walk(w):
        kids = [c for c in w.winfo_children() if c.winfo_ismapped() and c.winfo_width() > 1 and c.winfo_height() > 1
                and not isinstance(c, (tk.Toplevel, tk.Menu))]
        if not isinstance(w, _COMPOSITE) and not isinstance(w, tk.Canvas):
            # irmãos que se sobrepõem (ignora o que é de propósito: place/ranhuras de ecrã)
            lay = [c for c in kids if c.winfo_manager() in ("pack", "grid")]
            for i in range(len(lay)):
                for j in range(i + 1, len(lay)):
                    a, b = _rect(lay[i]), _rect(lay[j])
                    ow = min(a[2], b[2]) - max(a[0], b[0])
                    oh = min(a[3], b[3]) - max(a[1], b[1])
                    if ow > min_overlap and oh > min_overlap:
                        issues.append("sobreposição %s x %s (%dx%d px)" % (_name(lay[i]), _name(lay[j]), ow, oh))
        for c in kids:
            if isinstance(c, ctk.CTkScrollableFrame):
                pass
            walk(c)
        # texto cortado (botões/rótulos sem quebra de linha)
        if isinstance(w, (ctk.CTkButton, ctk.CTkLabel)) and w.winfo_ismapped():
            try:
                text = w.cget("text")
                if text and not (isinstance(w, ctk.CTkLabel) and int(w.cget("wraplength") or 0) > 0):
                    need = (max(w._font.measure(t) for t in (text.splitlines() or [text])) + (24 if (isinstance(w, ctk.CTkButton) and w.cget("image")) else 0)) * (
                        w._get_widget_scaling() if hasattr(w, "_get_widget_scaling") else 1.0)
                    got = w.winfo_width()
                    if isinstance(w, ctk.CTkButton) and got + 4 + need * 0.05 < need and need > 30:
                        issues.append("texto cortado %s (precisa %d, tem %d)" % (_name(w), need, got))
                    elif isinstance(w, ctk.CTkLabel) and got + 8 + got * 0.04 < max(w._font.measure(t) for t in (text.splitlines() or [text])) * w._get_widget_scaling() and need > 30:
                        issues.append("texto cortado %s (precisa %d, tem %d)" % (_name(w), need, got))
            except Exception:
                pass
        # fora da janela (na horizontal; na vertical só se não estiver dentro de uma área com scroll)
        if w is not root and w.winfo_ismapped() and isinstance(w, (ctk.CTkButton, ctk.CTkLabel, ctk.CTkEntry, ctk.CTkSwitch,
                                                                       ctk.CTkOptionMenu)):
            x0, y0, x1, y1 = _rect(w)
            if x1 > rx1 + 2 or x0 < rx0 - 2:
                if not _in_scroll(w):
                    issues.append("fora da janela (horizontal) %s x=%d..%d janela=%d..%d" % (_name(w), x0, x1, rx0, rx1))
            else:
                cx0, cy0, cx1, cy1 = _clip_chain(w, root)
                full = (x1 - x0) * (y1 - y0)
                vis = max(cx1 - cx0, 0) * max(cy1 - cy0, 0)
                if full > 100 and vis < full * 0.9 and not _in_scroll(w, vertical_ok=True):
                    issues.append("cortado por um contentor %s (%d%% visível)" % (_name(w), 100 * vis // full))

    def _in_scroll(w, vertical_ok=False):
        p = w.master
        while p is not None:
            if isinstance(p, ctk.CTkScrollableFrame):
                return True
            p = getattr(p, "master", None)
        return False

    walk(root)
    return sorted(set(issues))
