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


def _visible_kids(w):
    return [c for c in w.winfo_children() if c.winfo_ismapped() and c.winfo_width() > 1 and c.winfo_height() > 1
            and not isinstance(c, (tk.Toplevel, tk.Menu))]


def _has_scroll(c) -> bool:
    for d in c.winfo_children():
        if isinstance(d, ctk.CTkScrollableFrame):
            return True
        if isinstance(d, tk.Canvas) and any(isinstance(e, ctk.CTkScrollableFrame) for e in d.winfo_children()):
            return True
    return False


def check_alignment(root, tol: int = 2) -> list[str]:
    """Harmonia visual: (1) itens de uma mesma linha de um Flow ficam centrados na vertical e com folga igual;
    (2) os blocos de uma página partilham a mesma margem esquerda/direita; (3) botões de uma grelha têm o mesmo tamanho
    e espaçamento; (4) itens do Flow não se sobrepõem (o Flow usa place(), que a verificação de irmãos ignora)."""
    from .widgets import Flow

    root.update_idletasks()
    issues: list[str] = []

    def walk(w):
        kids = _visible_kids(w)
        if isinstance(w, Flow):
            items = [c for c in kids if c.winfo_manager() == "place"]
            rows: list[list] = []
            for c in sorted(items, key=lambda c: (c.winfo_rooty(), c.winfo_rootx())):
                if rows and abs(c.winfo_rooty() + c.winfo_height() / 2 - rows[-1][0][1]) <= max(tol, rows[-1][0][2] / 2):
                    rows[-1].append(c)
                else:
                    rows.append([c])
                    rows[-1].insert(0, (None, c.winfo_rooty() + c.winfo_height() / 2, c.winfo_height()))
            for r in rows:
                hdr, row = r[0], r[1:]
                if len(row) < 2:
                    continue
                centres = [c.winfo_rooty() + c.winfo_height() / 2 for c in row]
                if max(centres) - min(centres) > tol + 1:
                    issues.append("itens da mesma linha desalinhados na vertical em %s (%d px)" % (_name(w), max(centres) - min(centres)))
                row = sorted(row, key=lambda c: c.winfo_rootx())
                gaps = [row[i + 1].winfo_rootx() - (row[i].winfo_rootx() + row[i].winfo_width()) for i in range(len(row) - 1)]
                if max(gaps) - min(gaps) > tol + 1:
                    issues.append("folgas desiguais numa linha de %s: %s" % (_name(w), gaps))
                for a, b in zip(row, row[1:]):
                    if a.winfo_rootx() + a.winfo_width() > b.winfo_rootx() + 1:
                        issues.append("sobreposição no Flow: %s x %s" % (_name(a), _name(b)))
        if getattr(w, "_align_page", False):  # páginas: blocos principais alinhados à mesma margem
            blocks = [c for c in kids if c.winfo_manager() == "grid" and c.winfo_width() > w.winfo_width() * 0.6
                      and not _has_scroll(c)]  # áreas com scroll têm a margem compensada pelos cartões (de propósito)
            for side, key in (("esquerda", lambda c: c.winfo_rootx()), ("direita", lambda c: c.winfo_rootx() + c.winfo_width())):
                vals = [key(c) for c in blocks]
                if vals and max(vals) - min(vals) > tol + 1:
                    issues.append("blocos da página sem a mesma margem %s: %s" % (side, sorted(set(vals))))
        if getattr(w, "_align_grid", False):  # grelha de botões (coluna do ecrã)
            btns = [c for c in kids if isinstance(c, ctk.CTkButton)]
            if btns:
                hs = {c.winfo_height() for c in btns}
                if max(hs) - min(hs) > tol:
                    issues.append("botões da grelha com alturas diferentes: %s" % sorted(hs))
                ws = {c.winfo_width() for c in btns}
                if max(ws) - min(ws) > tol + 1:
                    issues.append("botões da grelha com larguras diferentes: %s" % sorted(ws))
                ys = sorted({c.winfo_rooty() for c in btns})
                if len(ys) > 2:
                    dy = [ys[i + 1] - ys[i] for i in range(len(ys) - 1)]
                    if max(dy) - min(dy) > tol:
                        issues.append("linhas da grelha com espaçamento desigual: %s" % dy)
                xs = sorted({c.winfo_rootx() for c in btns})
                if len(xs) > 2:
                    dx = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
                    if max(dx) - min(dx) > tol + 1:
                        issues.append("colunas da grelha com espaçamento desigual: %s" % dx)
        for c in kids:
            walk(c)

    walk(root)
    return sorted(set(issues))


def check(root, min_overlap: int = 6) -> list[str]:
    """Devolve uma lista de problemas (vazia = tudo certo)."""
    getattr(root, "flush_deferred", lambda: None)()  # páginas construídas em fatias: verificar a página completa
    root.update_idletasks()
    issues: list[str] = check_alignment(root)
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
        # texto cortado: o widget recebeu menos largura do que pediu (o contentor não chegou)
        if isinstance(w, (ctk.CTkButton, ctk.CTkLabel)) and w.winfo_ismapped():
            try:
                text = w.cget("text")
                if text and not (isinstance(w, ctk.CTkLabel) and int(w.cget("wraplength") or 0) > 0):
                    got, req = w.winfo_width(), w.winfo_reqwidth()
                    if req > 30 and got + 3 < req:
                        issues.append("texto cortado %s (pediu %d, recebeu %d)" % (_name(w), req, got))
                    else:  # largura fixada à força (ex.: botão de 28 px com texto): estima o texto e dá 15 % de folga
                        sc = w._get_widget_scaling() if hasattr(w, "_get_widget_scaling") else 1.0
                        need = max(w._font.measure(t) for t in (text.splitlines() or [text])) * sc
                        if need > 30 and got < need * 0.85 - 6:
                            issues.append("texto cortado %s (precisa ~%d, tem %d)" % (_name(w), need, got))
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
                if _in_scroll(w, vertical_ok=True):  # com scroll só interessa o corte na horizontal
                    cy0, cy1 = y0, y1
                    cx0, cx1 = _clip_chain(w, root)[0], _clip_chain(w, root)[2]
                    full, vis = (x1 - x0), max(cx1 - cx0, 0)
                if full > 20 and vis < full * 0.95:
                    issues.append("cortado por um contentor %s (%d%% visível) x=%d..%d clip=%d..%d" % (_name(w), 100 * vis // full, x0, x1, cx0, cx1))

    def _in_scroll(w, vertical_ok=False):
        p = w.master
        while p is not None:
            if isinstance(p, ctk.CTkScrollableFrame):
                return True
            p = getattr(p, "master", None)
        return False

    walk(root)
    return sorted(set(issues))
