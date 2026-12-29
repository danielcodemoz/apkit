"""Definições (guardadas em %APPDATA%\\APKit): temas com pré-visualização, idioma, janela, espelho, pastas, registos."""
from __future__ import annotations

import logging
import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from . import __version__, config as cfgmod, dialogs, diagnostics, icons, paths, tools, update
from . import theme as th
from .i18n import T, get_lang, set_lang
from .widgets import F, Flow, PageHeader, btn, card, entry, label, option, segmented, separator, switch, tip

log = logging.getLogger("apkit")

SIZES = [("720", "720 px"), ("1024", "1024 px"), ("1280", "1280 px"), ("1920", "1920 px"), ("0", "set.size_orig")]
LINES = ["1000", "2500", "5000", "10000", "20000"]


class SettingsMixin:
    # ------------------------------------------------------------------ página
    def build_page_settings(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        hd = PageHeader(f, T("nav.settings"), T("set.subtitle", path=str(paths.appdata())))
        hd.grid(row=0, column=0, sticky="ew", padx=th.PAD, pady=(18, 8))
        hd.add(btn(hd.actions, T("set.about"), self.about_dialog, "secondary", "info", height=th.H_MD))
        hd.add(btn(hd.actions, T("set.reset"), self.reset_settings_ui, "danger", "undo", height=th.H_MD))
        sc = ctk.CTkScrollableFrame(f, fg_color="transparent", corner_radius=0)
        sc.grid(row=1, column=0, sticky="nsew", padx=(th.PAD - 6, th.PAD - 14), pady=(0, 8))
        sc.columnconfigure((0, 1), weight=1, uniform="s")
        self._reflow_job = None
        self._tiles, self._swatches = {}, {}
        self._secs, self._secs_parent = [], sc
        sc.bind("<Configure>", lambda e: self._reflow_later(sc))

        def part(fn):
            def run():
                fn(sc)
                self._narrow = None
                self._reflow(sc)
            return run

        # Mostrar primeiro o cabeçalho. Deixar passar os cliques entre grupos.
        self.defer_build(f, [
            part(self._build_theme_section), part(self._build_window_section),
            part(self._build_mirror_section),
            lambda: self._build_profile_rows(self._mirror_controls),
            lambda: self._build_mirror_switches(self._mirror_controls),
            lambda: self._build_mirror_actions(self._mirror_controls),
            part(self._build_files_section), part(self._build_system_section),
        ])

    def _reflow_later(self, sc):
        if self._reflow_job:
            sc.after_cancel(self._reflow_job)
        self._reflow_job = sc.after(120, lambda: self._reflow(sc))

    def _reflow(self, sc):
        """Com pouca largura (janela ~1024) os cartões ficam numa só coluna, sem esmagar os controlos."""
        try:
            narrow = sc.winfo_width() < 820
            if narrow == getattr(self, "_narrow", None):
                return
            self._narrow = narrow
            r = 0
            for c, row, col, span in self._secs:
                if narrow:
                    c.grid_configure(row=r, column=0, columnspan=2)
                    r += 1
                else:
                    c.grid_configure(row=row, column=col, columnspan=span)
        except tk.TclError:
            pass

    def _sec(self, parent, title, ic, row, col, span=1):
        c = card(parent)
        c.grid(row=row, column=col, columnspan=span, sticky="nsew", padx=6, pady=6)
        if not hasattr(self, "_secs") or getattr(self, "_secs_parent", None) is not parent:
            self._secs, self._secs_parent = [], parent
        self._secs.append((c, row, col, span))
        h = ctk.CTkFrame(c, fg_color="transparent", corner_radius=0)
        h.pack(fill="x", padx=16, pady=(14, 6))
        ctk.CTkLabel(h, text="", image=icons.icon(ic, "accent", 18)).pack(side="left")
        label(h, title, 15, "bold").pack(side="left", padx=8)
        b = ctk.CTkFrame(c, fg_color="transparent", corner_radius=0)
        b.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        return b

    def _row(self, parent, text, widget_fn, hint=""):
        """Texto à esquerda (quebra a linha) e controlo à direita com largura própria: nunca se sobrepõem."""
        r = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
        r.pack(fill="x", pady=4)
        r.columnconfigure(0, weight=1)
        lb = label(r, text, 13)
        lb.grid(row=0, column=0, sticky="w")
        lb.configure(justify="left", wraplength=170)
        w = widget_fn(r)
        w.grid(row=0, column=1, sticky="e", padx=(10, 0))

        def fit(e, lb=lb, w=w):
            try:
                width = max(e.width - w.winfo_reqwidth() - 24, 90)
                if lb.cget("wraplength") != width:
                    lb.configure(wraplength=width)
            except tk.TclError:
                pass

        r.bind("<Configure>", fit)
        if hint:
            tip(r, hint)
        return w

    def set_val(self, key, value, restart_mirror=False):
        setattr(self.cfg, key, value)
        self.save_cfg()
        if restart_mirror and self.mirror_alive():
            self.toast(T("msg.mirror_restart_hint"), "info", 5)

    # ------------------------------------------------------------------ aparência
    def _build_theme_section(self, sc):
        b = self._sec(sc, T("set.appearance"), "palette", 0, 0, 2)
        label(b, T("set.theme_hint"), 12, color=th.MUTED).pack(anchor="w", pady=(0, 8))
        grid = ctk.CTkFrame(b, fg_color="transparent", corner_radius=0)
        grid.pack(fill="x")
        names = th.THEME_NAMES
        self._tiles: dict = {}
        self._swatches: dict = {}
        cols = 4
        for i, name in enumerate(names):
            grid.columnconfigure(i % cols, weight=1, uniform="t")
            tile = self._theme_tile(grid, name)
            tile.grid(row=i // cols, column=i % cols, padx=6, pady=6, sticky="nsew")
        ar = ctk.CTkFrame(b, fg_color="transparent", corner_radius=0)
        ar.pack(fill="x", pady=(10, 0))
        label(ar, T("set.accent"), 13).pack(side="left", padx=(0, 12))
        cur = th.accent_name()
        for name in th.ACCENT_NAMES:
            sel = name == cur
            sw = ctk.CTkButton(ar, text="✓" if sel else "", width=30, height=30, corner_radius=15,
                               fg_color=th.accent_swatch(name), hover_color=th.accent_swatch(name),
                               text_color="#FFFFFF", border_width=3 if sel else 0, border_color=th.TEXT, font=F(13, "bold"),
                               command=lambda n=name: self.choose_accent(n))
            sw.pack(side="left", padx=4)
            self._swatches[name] = sw
            tip(sw, T("acc." + name))
        self._accent_note = label(b, T("set.accent_note", theme=self.theme_label(self.cfg.theme)), 12, color=th.FAINT,
                                  wraplength=420, justify="left")
        self._accent_note.pack(anchor="w", pady=(6, 0))

        def fit_note(e, lb=self._accent_note):
            try:
                lb.configure(wraplength=max(int(e.width / self.tk_scale()) - 8, 120))
            except tk.TclError:
                pass

        b.bind("<Configure>", fit_note, add="+")
        self.on_theme(self.settings_retheme)
        lg = ctk.CTkFrame(b, fg_color="transparent", corner_radius=0)
        lg.pack(fill="x", pady=(12, 0))
        label(lg, T("set.language"), 13).pack(side="left", padx=(0, 12))
        seg = segmented(lg, ["Português", "English"], command=self.choose_lang)
        seg.set("Português" if get_lang() == "pt" else "English")
        seg.pack(side="left")

    def theme_label(self, name: str) -> str:
        if name == "system":
            return T("th.system")
        return th.THEMES[name]["pt" if get_lang() == "pt" else "en"]

    def _theme_tile(self, parent, name: str):
        sel = self.cfg.theme == name
        outer = ctk.CTkFrame(parent, fg_color=th.accent() if sel else th.BORDER, corner_radius=12)
        inner = ctk.CTkFrame(outer, fg_color=th.SURFACE, corner_radius=10)
        inner.pack(padx=2 if sel else 1, pady=2 if sel else 1, fill="both", expand=True)
        cv = tk.Canvas(inner, height=104, highlightthickness=0, bd=0, bg=th.pick(th.SURFACE))
        cv.pack(padx=8, pady=(8, 2), fill="x")
        acc = self.cfg.accent_for(name)

        def paint(e=None):
            W = max(cv.winfo_width(), 60)
            cv.delete("all")
            if name == "system":
                self._draw_preview(cv, th.preview_colors("dark", acc), 0, W // 2)
                self._draw_preview(cv, th.preview_colors("light", acc), W // 2, W)
            else:
                self._draw_preview(cv, th.preview_colors(name, acc), 0, W)

        cv.bind("<Configure>", paint)
        row = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        row.pack(fill="x", padx=10, pady=(0, 8))
        nl = label(row, self.theme_label(name), 13, "bold" if sel else "normal")
        nl.pack(side="left")
        nl.configure(justify="left")

        def fit_name(e, nl=nl):  # só quebra a linha quando o mosaico é estreito (nada cortado)
            try:
                nl.configure(wraplength=max(int(e.width / self.tk_scale()) - 30, 60))
            except tk.TclError:
                pass

        row.bind("<Configure>", fit_name, add="+")
        chk = ctk.CTkLabel(row, text="", image=icons.icon("check", "accent", 16))
        if sel:
            chk.pack(side="right")
        self._tiles[name] = dict(outer=outer, inner=inner, name=nl, check=chk, paint=paint, cv=cv)
        for w in (outer, inner, cv, row) + tuple(row.winfo_children()):
            w.bind("<Button-1>", lambda e=None, n=name: self.choose_theme(n))
        return outer

    def settings_retheme(self):
        """Tema/acento novo: marca o mosaico escolhido e a cor escolhida, e repinta as pré-visualizações (no mesmo sítio)."""
        cur = self.cfg.theme
        for name, t in getattr(self, "_tiles", {}).items():
            try:
                sel = name == cur
                t["outer"].configure(fg_color=th.accent() if sel else th.BORDER)
                t["inner"].pack_configure(padx=2 if sel else 1, pady=2 if sel else 1)
                t["name"].configure(font=F(13, "bold" if sel else "normal"))
                if sel:
                    t["check"].pack(side="right")
                else:
                    t["check"].pack_forget()
                t["cv"].configure(bg=th.pick(th.SURFACE))
                t["paint"]()
            except tk.TclError:
                pass
        try:
            self._accent_note.configure(text=T("set.accent_note", theme=self.theme_label(cur)))
        except (AttributeError, tk.TclError):
            pass
        acc = th.accent_name()
        for name, sw in getattr(self, "_swatches", {}).items():
            try:
                sel = name == acc
                sw.configure(text="✓" if sel else "", border_width=3 if sel else 0, fg_color=th.accent_swatch(name),
                             hover_color=th.accent_swatch(name))
            except tk.TclError:
                pass

    def _draw_preview(self, cv: tk.Canvas, c: dict, x0: int, x1: int):
        """Mini janela com as cores do tema (barra de abas, cartão, botão do acento, linhas de registo)."""
        w = x1 - x0
        cv.create_rectangle(x0, 0, x1, 104, fill=c["bg"], outline="")
        cv.create_rectangle(x0, 0, x1, 18, fill=c["bar"], outline="")
        for i, lab in enumerate((0.1, 0.3, 0.5)):
            xx = x0 + w * lab
            cv.create_rectangle(xx, 6, xx + w * 0.14, 10, fill=c["accent"] if i == 1 else c["faint"], outline="")
        cv.create_rectangle(x0 + w * 0.3, 16, x0 + w * 0.44, 18, fill=c["accent"], outline="")
        mw = int(w * 0.30)
        cv.create_rectangle(x1 - mw - 6, 24, x1 - 6, 98, fill=c["mirror"], outline=c["border"])
        cv.create_rectangle(x0 + 6, 24, x1 - mw - 12, 52, fill=c["surface"], outline=c["border"])
        cv.create_rectangle(x0 + 12, 30, x0 + 12 + w * 0.12, 34, fill=c["text"], outline="")
        cv.create_rectangle(x0 + 12, 38, x0 + 12 + w * 0.2, 41, fill=c["muted"], outline="")
        cv.create_rectangle(x1 - mw - 12 - w * 0.12, 36, x1 - mw - 18, 46, fill=c["accent"], outline="")
        cv.create_rectangle(x0 + 6, 56, x1 - mw - 12, 98, fill=c["log"], outline=c["border"])
        for j, (col, ww) in enumerate(((c["err"], 0.28), (c["warn"], 0.2), (c["muted"], 0.32), (c["ok"], 0.18))):
            cv.create_rectangle(x0 + 12, 62 + j * 8, x0 + 12 + w * ww, 65 + j * 8, fill=col, outline="")

    def choose_theme(self, name: str):
        if name == self.cfg.theme:
            return
        self.cfg.theme = name
        self.save_cfg()
        self.retheme(name, self.cfg.accent_for(name))
        self.toast(T("msg.theme_applied", name=self.theme_label(name)), "ok", 3)

    def choose_accent(self, acc: str):
        self.cfg.set_accent(self.cfg.theme, acc)
        self.save_cfg()
        self.retheme(self.cfg.theme, acc)

    def choose_lang(self, value: str):
        lang = "pt" if value == "Português" else "en"
        if lang == get_lang():
            return
        self.cfg.lang = lang
        set_lang(lang)
        self.save_cfg()
        self.rebuild_ui("settings")

    # ------------------------------------------------------------------ janela e registos
    def _build_window_section(self, sc):
        b = self._sec(sc, T("set.window"), "apps", 1, 0)
        states = [("maximized", T("set.win_max")), ("normal", T("set.win_normal")), ("remember", T("set.win_remember"))]
        var = tk.StringVar(value=dict(states)[self.cfg.window_state])
        self._row(b, T("set.win_state"), lambda p: option(p, [s[1] for s in states], var, width=190,
                                                         command=lambda v: self.set_val("window_state", next(k for k, t in states if t == v))))
        top = tk.BooleanVar(value=self.cfg.always_on_top)

        def on_top():
            self.cfg.always_on_top = top.get()
            self.attributes("-topmost", top.get())
            self.save_cfg()

        self._row(b, T("set.on_top"), lambda p: switch(p, "", top, command=on_top, width=44))
        separator(b).pack(fill="x", pady=8)
        label(b, T("set.logs"), 13, "bold").pack(anchor="w", pady=(0, 2))
        levels = [(l, T("lvl." + l)) for l in ("crash", "error", "warn", "info")]
        lv = tk.StringVar(value=T("lvl." + self.cfg.log_level))

        def on_level(v):
            self.cfg.log_level = next(k for k, t in levels if t == v)
            self.save_cfg()
            self.rerender_log()

        self._row(b, T("set.log_level"), lambda p: option(p, [t for _, t in levels], lv, command=on_level, width=190))
        ml = tk.StringVar(value=str(self.cfg.log_max_lines))

        def on_lines(v):
            self.cfg.log_max_lines = int(v)
            self.save_cfg()
            import collections

            self.log_store = collections.deque(self.log_store, maxlen=int(v))

        self._row(b, T("set.log_lines"), lambda p: option(p, LINES, ml, command=on_lines, width=190))
        al = tk.BooleanVar(value=self.cfg.alerts)
        self._row(b, T("set.alerts"), lambda p: switch(p, "", al, command=lambda: self.set_val("alerts", al.get()), width=44))

    # ------------------------------------------------------------------ espelho
    def _build_mirror_section(self, sc):
        b = self._sec(sc, T("set.mirror"), "phone", 1, 1)
        modes = [("window", T("set.mode_window")), ("embedded", T("set.mode_embedded"))]
        mv = tk.StringVar(value=dict(modes)[self.cfg.mirror_mode])
        self._row(b, T("set.mode"), lambda p: option(p, [t for _, t in modes], mv, width=210, command=self.choose_mirror_mode))
        label(b, T("set.mode_hint"), 11, color=th.FAINT, wraplength=360, justify="left").pack(anchor="w", pady=(0, 4))
        if self.cfg.mirror_mode == "embedded":
            em = [("auto", T("set.embed_auto")), ("setparent", T("set.embed_setparent")), ("setparent_root", T("set.embed_root")),
                  ("overlay", T("set.embed_overlay")), ("capture", T("set.embed_capture"))]
            ev = tk.StringVar(value=dict(em).get(self.cfg.mirror_embed_method, em[0][1]))
            self._row(b, T("set.embed_method"), lambda p: option(p, [t for _, t in em], ev, width=210,
                                                                command=lambda v: (self.set_val("mirror_embed_method", next(k for k, t in em if t == v)),
                                                                                   self.toast(T("set.embed_applied"), "info", 5))))
            label(b, T("set.embed_hint"), 11, color=th.FAINT, wraplength=360, justify="left").pack(anchor="w", pady=(0, 4))
        auto = tk.BooleanVar(value=self.cfg.mirror_auto_open)
        self._row(b, T("set.auto_open"), lambda p: switch(p, "", auto, command=lambda: self.set_val("mirror_auto_open", auto.get()), width=44))
        self._mirror_controls = b

    def _build_mirror_switches(self, b):
        for key, tkey in (("mirror_awake", "set.awake"), ("mirror_screen_off", "set.screen_off"),
                          ("mirror_show_touches", "set.touches"), ("mirror_audio", "set.audio")):
            v = tk.BooleanVar(value=getattr(self.cfg, key))
            self._row(b, T(tkey), lambda p, v=v, key=key: switch(p, "", v, command=lambda: self.set_val(key, v.get(), True), width=44))
        if self.cfg.mirror_mode == "embedded":
            rc = [("menu", T("set.rc_menu")), ("back", T("set.rc_back"))]
            rv = tk.StringVar(value=dict(rc)[self.cfg.right_click])
            self._row(b, T("set.right_click"), lambda p: option(p, [t for _, t in rc], rv, width=210,
                                                               command=lambda v: self.set_val("right_click", next(k for k, t in rc if t == v), True)))

    def _build_mirror_actions(self, b):
        self._row(b, T("set.guide"), lambda p: btn(p, T("set.guide_open"), lambda: self.guide_open(0), "secondary", "help", height=34))
        gv = tk.BooleanVar(value=not self.cfg.guide_hide)
        self._row(b, T("set.guide_auto"), lambda p: switch(p, "", gv, command=lambda: self.set_val("guide_hide", not gv.get()), width=44))
        self._row(b, T("set.shortcut"), lambda p: btn(p, T("set.shortcut_btn"), self.make_shortcut, "secondary", "plus", height=34))
        self._row(b, T("dev.wireless"), lambda p: btn(p, T("set.wifi_open"), self.wireless_open, "secondary", "wifi", height=34))
        rm = [("auto", T("set.rec_auto")), ("screenrecord", "screenrecord"), ("scrcpy", "scrcpy")]
        rmv = tk.StringVar(value=dict(rm)[self.cfg.record_method])
        self._row(b, T("set.rec_method"), lambda p: option(p, [t for _, t in rm], rmv, width=190,
                                                          command=lambda v: self.set_val("record_method", next(k for k, t in rm if t == v))))

    # -- fluidez: perfis + fps / débito / resolução (v0.2.5) -------------------------------
    def _build_profile_rows(self, b):
        from . import profiles

        names = {"rapido": T("set.prof_rapido"), "equilibrado": T("set.prof_equilibrado"), "qualidade": T("set.prof_qualidade"),
                 "personalizado": T("set.prof_personalizado")}
        pv = tk.StringVar(value=names[self.cfg.mirror_profile if self.cfg.mirror_profile in names else "personalizado"])
        sizes = [(str(v), T("set.size_orig") if v == 0 else "%d px" % v) for v in profiles.SIZE_CHOICES]
        fpss = [(str(v), "%d fps" % v) for v in profiles.FPS_CHOICES] + [("0", T("set.fps_free"))]
        sv = tk.StringVar(value=dict(sizes).get(str(self.cfg.mirror_max_size), "%d px" % self.cfg.mirror_max_size))
        fv = tk.StringVar(value=dict(fpss).get(str(self.cfg.mirror_fps), "%d fps" % self.cfg.mirror_fps))
        bv = tk.StringVar(value=self.cfg.mirror_bitrate)

        def pick_profile(v):
            key = next(k for k, t in names.items() if t == v)
            if key != "personalizado":
                profiles.apply_profile(self.cfg, key)
                sv.set(dict(sizes).get(str(self.cfg.mirror_max_size), ""))
                fv.set(dict(fpss).get(str(self.cfg.mirror_fps), ""))
                bv.set(self.cfg.mirror_bitrate)
            else:
                self.cfg.mirror_profile = "personalizado"
            self.save_cfg()
            if self.mirror_alive():
                self.toast(T("msg.profile_applied"), "info", 5)

        def custom(key, val):
            setattr(self.cfg, key, val)
            self.cfg.mirror_profile = profiles.detect_profile(self.cfg)
            pv.set(names[self.cfg.mirror_profile])
            self.save_cfg()
            if self.mirror_alive():
                self.toast(T("msg.mirror_restart_hint"), "info", 5)

        self._row(b, T("set.profile"), lambda p: option(p, [names[k] for k in profiles.ORDER], pv, width=190, command=pick_profile))
        label(b, T("set.profile_hint"), 11, color=th.FAINT, wraplength=360, justify="left").pack(anchor="w", pady=(0, 4))
        self._row(b, T("set.fps"), lambda p: option(p, [t for _, t in fpss], fv, width=190,
                                                    command=lambda v: custom("mirror_fps", int(next(k for k, t in fpss if t == v)))))
        self._row(b, T("set.size"), lambda p: option(p, [t for _, t in sizes], sv, width=190,
                                                    command=lambda v: custom("mirror_max_size", int(next(k for k, t in sizes if t == v)))))
        self._row(b, T("set.bitrate"), lambda p: option(p, list(profiles.BITRATE_CHOICES), bv, width=190,
                                                       command=lambda v: custom("mirror_bitrate", v)))

    # ------------------------------------------------------------------ pastas
    def _build_files_section(self, sc):
        b = self._sec(sc, T("set.storage"), "folder", 2, 0)
        label(b, T("set.storage_hint"), 12, color=th.MUTED, wraplength=380, justify="left").pack(anchor="w", pady=(0, 6))
        r = ctk.CTkFrame(b, fg_color="transparent", corner_radius=0)
        r.pack(fill="x")
        self.storage_e = entry(r)
        self.storage_e.pack(side="left", fill="x", expand=True)
        self.storage_e.insert(0, str(paths.storage_root()))
        btn(r, "", self.pick_storage, "tool", "folder", height=34).pack(side="left", padx=(6, 0))
        r2 = Flow(b)
        r2.pack(fill="x", pady=(8, 0))
        r2.add(btn(r2, T("set.storage_save"), self.save_storage, "secondary", "check", height=32, size=12))
        r2.add(btn(r2, T("set.storage_default"), lambda: self.apply_storage(""), "ghost", "undo", height=32, size=12))
        r2.add(btn(r2, T("btn.open_folder"), lambda: self.open_folder(paths.storage_root()), "ghost", "folder", height=32, size=12))

    def make_shortcut(self):
        from . import shortcut

        ok, info = shortcut.create("desktop")
        self.toast(T("set.shortcut_ok", path=info) if ok else T("set.shortcut_fail", why=info), "ok" if ok else "warn", 6)

    def choose_mirror_mode(self, value: str):
        mode = "embedded" if value == T("set.mode_embedded") else "window"
        if mode == self.cfg.mirror_mode:
            return
        self.stop_mirror()
        self.cfg.mirror_mode = mode
        self.save_cfg()
        self.rebuild_ui("settings")

    def pick_storage(self):
        self.flush_deferred()  # o campo da pasta está numa secção construída em fatias
        d = filedialog.askdirectory(parent=self, title=T("set.storage"), initialdir=str(paths.storage_root().parent))
        if d:
            self.storage_e.delete(0, "end")
            self.storage_e.insert(0, d)
            self.apply_storage(d)

    def save_storage(self):
        self.flush_deferred()  # o campo da pasta está numa secção construída em fatias
        self.apply_storage(self.storage_e.get().strip())

    def apply_storage(self, d: str):
        self.flush_deferred()  # o campo da pasta está numa secção construída em fatias
        d = os.path.expandvars(os.path.expanduser(d.strip())) if d else ""  # aceita %USERPROFILE%\\... e ~
        if d and (not Path(d).is_absolute() or Path(d).is_file()):
            self.toast(T("msg.storage_bad"), "err", 8)  # um caminho relativo dependia da pasta onde o APKit arrancou
            return
        self.cfg.storage_dir = d
        paths.set_storage_root(d)
        self.save_cfg()
        self.storage_e.delete(0, "end")
        self.storage_e.insert(0, str(paths.storage_root()))
        self.toast(T("msg.storage_set", path=str(paths.storage_root())), "ok", 5)

    # ------------------------------------------------------------------ sistema
    def _build_system_section(self, sc):
        b = self._sec(sc, T("set.system"), "settings", 2, 1)
        up = tk.BooleanVar(value=self.cfg.update_check)

        def on_up():
            self.set_val("update_check", up.get())
            if up.get():
                self.check_updates()

        self._row(b, T("set.update"), lambda p: switch(p, "", up, command=on_up, width=44))
        r = ctk.CTkFrame(b, fg_color="transparent", corner_radius=0)
        r.pack(fill="x", pady=4)
        btn(r, T("set.update_now"), lambda: self.check_updates(), "secondary", "refresh", height=32, size=12).pack(side="left")
        self.update_lbl = label(r, "", 12, color=th.MUTED)
        self.update_lbl.pack(side="left", padx=10)
        label(b, T("set.update_note"), 11, color=th.FAINT, wraplength=380, justify="left").pack(anchor="w", pady=(2, 8))
        separator(b).pack(fill="x", pady=8)
        separator(b).pack(fill="x", pady=8)
        tp = [("system", T("set.tools_pref_system")), ("bundled", T("set.tools_pref_bundled"))]
        tv = tk.StringVar(value=dict(tp)[self.cfg.tools_prefer])

        def on_pref(v):
            mode = next(k for k, t in tp if t == v)
            self.cfg.tools_prefer = mode
            self.save_cfg()
            tools.set_prefer(mode)
            self.rebuild_ui("settings")

        self._row(b, T("set.tools_pref"), lambda p: option(p, [t for _, t in tp], tv, width=210, command=on_pref))
        sm = tools.scrcpy_meta()
        adb_p, scr_p = tools.find_tool("adb"), tools.find_tool("scrcpy")
        def tools_text(ver):
            return "adb: %s [%s]\nscrcpy: %s [%s] %s" % (adb_p or "—", tools.tool_source(adb_p) or "—", scr_p or "—",
                                                        tools.tool_source(scr_p) or "—", ver)

        # a versão do scrcpy vem de um subprocesso: nunca na thread da interface (aparece quando estiver pronta)
        cached = tools._ver_cache.get(scr_p, None) if scr_p else ""
        tl = label(b, tools_text(cached or ""), 11, color=th.FAINT, wraplength=360, justify="left")
        tl.pack(anchor="w", pady=(2, 6))
        if scr_p and cached is None:
            self.bg(tools.scrcpy_version, lambda v: tl.winfo_exists() and tl.configure(text=tools_text(v if isinstance(v, str) else "")))
        r3 = Flow(b, gap=th.GAP)
        r3.pack(fill="x", pady=(4, 0))
        r3.add(btn(r3, T("diag.button"), self.export_diagnostic, "secondary", "bug", height=th.H_SM, size=12))
        r3.add(btn(r3, T("set.open_logs"), lambda: self.open_folder(paths.logs_dir()), "ghost", "folder", height=th.H_SM, size=12))

    def _update_status(self, msg):
        if hasattr(self, "update_lbl") and self.update_lbl.winfo_exists():
            self.update_lbl.configure(text=msg)

    def check_updates(self, silent: bool = False):
        if getattr(self, "_updating", False):
            if not silent:
                self.toast(T("upd.busy"))
            return
        self._updating = True
        if not silent:
            self._update_status(T("upd.checking"))

        def done(info):
            try:
                if silent and not self.cfg.update_check:
                    return
                st = info.get("status") if isinstance(info, dict) else "unavailable"
                if st != "newer":
                    if not silent:
                        msg = T("upd.latest", v=__version__) if st in ("latest", "ahead") else T("upd.unavailable")
                        self._update_status(msg)
                        self.toast(msg)
                    return
                msg = T("upd.newer", tag=info["tag"])
                self._update_status(msg)
                if self.dialog(T("set.update"), msg + "\n\n" + T("upd.ask", size=round(info["size"] / 1048576, 1)),
                               [("get", T("upd.get"), "primary"), ("no", T("upd.later"), "ghost")]) != "get":
                    return
                self._download_update(info)
                return
            finally:
                if not getattr(self, "_downloading", False):
                    self._updating = False

        self.bg(lambda: update.check(__version__), done)

    def _download_update(self, info):
        self._downloading = True

        def progress(n):
            def show():
                msg = T("upd.progress", pct=n)
                self._update_status(msg)
                self.toast(msg, "info", 10)
            self.post(show)

        def failed():
            self._downloading = self._updating = False
            self._update_status(T("upd.failed"))
            self.toast(T("upd.failed"), "err", 10)

        def launched(result):
            if isinstance(result, Exception):
                failed()
            else:
                self._on_close()

        def ready(path):
            if not isinstance(path, Path):
                failed()
                return
            self._update_status(T("upd.ready"))
            if self.dialog(T("upd.ready"), T("upd.close"),
                           [("install", T("upd.install"), "primary"), ("later", T("upd.later"), "ghost")]) == "install":
                self.bg(lambda: update.launch(path, info), launched)
            else:
                self._downloading = self._updating = False
                self._update_status(T("upd.newer", tag=info["tag"]))
                path.unlink(missing_ok=True)

        self.bg(lambda: update.download(info, progress, self._stop), ready)

    def reset_settings_ui(self):
        if self.dialog(T("set.reset"), T("set.reset_q"), [("yes", T("set.reset"), "danger"), ("no", T("btn.cancel"), "ghost")]) != "yes":
            return
        self.cfg.reset_settings()
        set_lang(self.cfg.lang)
        paths.set_storage_root(self.cfg.storage_dir)
        th.apply(self.cfg.theme, "")
        self.attributes("-topmost", False)
        self.save_cfg()
        self.rebuild_ui("settings")
        self.toast(T("msg.reset_done"), "ok", 4)

    # ------------------------------------------------------------------ diagnóstico
    def embed_diag_text(self) -> str:
        s = self.msession
        if s is not None:
            self.last_embed_diag = s.diagnostics()
        base = getattr(self, "last_embed_diag", "") or "(ainda não houve ecrã incorporado nesta sessão)"
        return base + "\nfluidez: perfil=%s, %s fps, %s px, %s | %s" % (
            self.cfg.mirror_profile, self.cfg.mirror_fps, self.cfg.mirror_max_size, self.cfg.mirror_bitrate, self.lag.summary())

    def export_diagnostic(self):
        self.toast(T("diag.working"), "info", 20)
        extra = {"Janela": "%dx%d" % (self.winfo_width(), self.winfo_height()), "Escala Tk": "%.2f" % float(self.tk.call("tk", "scaling")),
                 "Modo do ecrã": self.cfg.mirror_mode,
                 "Incorporação (método configurado)": self.cfg.mirror_embed_method,
                 "@incorporacao.txt": self.embed_diag_text(),
                 "Telemóvel": "%s" % (self.dev_info or "(nenhum)")}

        def done(p):
            if isinstance(p, Exception):
                self.dialog(T("dlg.error"), T("diag.fail", err=str(p)[:300]))
                return
            self.toast("")
            self.saved_dialog("diag.saved", p)

        self.bg(lambda: diagnostics.build(self.adb, extra), done)

    # ------------------------------------------------------------------ Sobre
    def about_dialog(self):
        """Sobre: pequeno e de tamanho fixo; licenças e avisos ficam atrás de botões (janelas com texto deslizável)."""
        sm = tools.scrcpy_meta()
        d = dialogs.Dialog(self, T("about.title"), 460, heading=" ")
        d.winfo_children()[0].pack_forget()  # sem título grande repetido: o cabeçalho é o próprio logótipo
        top = ctk.CTkFrame(d.body, fg_color="transparent", corner_radius=0)
        top.pack(fill="x", pady=(4, 0))
        from . import icon as iconmod

        im = iconmod.make_icon(56)
        self._about_img = ctk.CTkImage(light_image=im, dark_image=im, size=(56, 56))
        ctk.CTkLabel(top, text="", image=self._about_img).pack(side="left")
        tt = ctk.CTkFrame(top, fg_color="transparent", corner_radius=0)
        tt.pack(side="left", padx=14)
        label(tt, "APKit %s" % __version__, 20, "bold").pack(anchor="w")
        label(tt, "© 2026 Daniel Marcos", 12, color=th.FAINT).pack(anchor="w")
        label(d.body, T("about.tag"), 12, color=th.MUTED, justify="left", wraplength=410).pack(anchor="w", pady=(10, 6))
        separator(d.body).pack(fill="x", pady=(2, 8))
        label(d.body, "scrcpy %s (Apache-2.0) · adb · FFmpeg · SDL3 · libusb\ncustomtkinter · tkinterdnd2 · Pillow" % sm.get("version", "?"),
              11, color=th.MUTED, justify="left", wraplength=410).pack(anchor="w")

        def notices():
            txt = ("scrcpy %s — Genymobile / Romain Vimont\n© 2018 Genymobile · © 2018-2026 Romain Vimont\n"
                   "Apache License 2.0 — %s\n\nadb (Android Debug Bridge) — © The Android Open Source Project (Apache-2.0),\n"
                   "Android SDK Platform-Tools — %s\n\nFFmpeg (LGPL), SDL3 (zlib), libusb (LGPL), customtkinter (MIT),\n"
                   "tkinterdnd2 (MIT), Pillow (HPND).\n\n%s" % (sm.get("version", "?"), sm.get("homepage", ""),
                                                           "https://developer.android.com/studio/terms", T("about.notmod")))
            dialogs.show_text(self, T("about.third"), txt, T("btn.close"), T("btn.copy"), width=620, height=300)

        def view(rel_candidates, title):
            base = tools.resource_dir()
            for rel in rel_candidates:
                p = base / rel
                if p.exists():
                    dialogs.show_text(self, title, p.read_text(encoding="utf-8", errors="replace"), T("btn.close"), T("btn.copy"), width=800, height=400)
                    return
            self.toast(T("about.missing"), "warn")

        d.button(T("btn.close"), None, "primary")
        d.button(T("about.b_third"), None, "secondary", None, keep=True, command=notices)
        d.button(T("about.b_lic"), None, "secondary", None, keep=True,
                 command=lambda: view(["third_party/licenses/scrcpy-LICENSE-Apache-2.0.txt", "licenses/scrcpy-LICENSE-Apache-2.0.txt"], "scrcpy — Apache License 2.0"))
        d.button(T("about.b_notices"), None, "secondary", None, keep=True,
                 command=lambda: view(["THIRD-PARTY-NOTICES.md"], "THIRD-PARTY-NOTICES"))
        d.run()
