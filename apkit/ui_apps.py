"""Aba «Apps»: lista de cartões, instalação (APK, .apks/.xapk, vários de uma vez) e menu «⋯ Mais»."""
from __future__ import annotations

import collections
import logging
import re
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from . import history, bundle, config as cfgmod, dialogs, exports, icons, installcheck, parsers, paths
from . import theme as th
from .adbclient import AdbError
from .axml import ApkError, read_apk
from .i18n import T, install_error_text
from .widgets import F, PageHeader, PopupMenu, btn, card, chip, label, popup_below, switch, tip

log = logging.getLogger("apkit")

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    HAS_DND = True
except Exception:  # pragma: no cover
    HAS_DND = False

PKG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)+$")
APK_TYPES = [("APK / APKS / XAPK", "*.apk *.apks *.xapk *.apkm"), ("APK", "*.apk")]
LOCALES = ["(sistema)", "pt-MZ", "pt-PT", "pt-BR", "en-US", "en-GB", "es-ES", "fr-FR", "sw-TZ", "ar-SA"]


SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


class AppCard(ctk.CTkFrame):
    def __init__(self, master, app, entry: cfgmod.AppEntry):
        super().__init__(master, fg_color=th.SURFACE, corner_radius=12, border_width=1, border_color=th.BORDER)
        self.app = app
        self.entry = entry
        self.columnconfigure(2, weight=1)
        self.avatar = ctk.CTkLabel(self, text=(entry.name[:1] or "?").upper(), width=52, height=52, corner_radius=12,
                                   fg_color=th.accent_soft(), text_color=th.accent(), font=F(22, "bold"))
        self.avatar.grid(row=0, column=0, rowspan=2, padx=(16, 4), pady=14)
        self.star = ctk.CTkButton(self, text="", width=28, height=28, corner_radius=14, fg_color="transparent",
                                  hover_color=th.RAISED, command=lambda: app.toggle_fav(entry), border_width=0)
        self.star.grid(row=0, column=1, rowspan=2, padx=(0, 6))
        mid = self.mid = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        mid.grid(row=0, column=2, rowspan=2, sticky="w", pady=12)
        self.name_lbl = label(mid, entry.name, 17, "bold")
        self.name_lbl.pack(anchor="w")
        self.pkg_lbl = label(mid, entry.package, 12, color=th.MUTED)
        self.pkg_lbl.pack(anchor="w")
        self.badges = ctk.CTkFrame(mid, fg_color="transparent", corner_radius=0)
        self.badges.pack(anchor="w", pady=(6, 0))
        right = self.right = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        right.grid(row=0, column=3, rowspan=2, padx=(8, 16), pady=12, sticky="e")
        self._narrow = False
        self.v_phone = label(right, "", 12, color=th.MUTED, anchor="e")
        self.v_phone.pack(anchor="e")
        self.v_apk = label(right, "", 12, color=th.MUTED, anchor="e")
        self.v_apk.pack(anchor="e")
        row = ctk.CTkFrame(right, fg_color="transparent", corner_radius=0)
        row.pack(anchor="e", pady=(8, 0))
        try:  # largura fixa para caber «⠋ A instalar…» sem o botão mexer
            wmax = int(F(13, "bold").measure("⠋ " + T("btn.installing"))) + 26 + 25
        except Exception:
            wmax = 130
        self.b_install = btn(row, T("btn.install"), lambda: app.install_entry(entry), "primary", "install", width=wmax,
                             height=th.H_MD)
        self.b_install.pack(side="left", padx=3)
        self.b_open = btn(row, "", lambda: app.open_app(entry), "tool", "play", height=th.H_MD)
        self.b_open.pack(side="left", padx=3)
        tip(self.b_open, T("btn.open"))
        self.b_stop = btn(row, "", lambda: app.stop_app(entry), "tool", "stop", height=th.H_MD)
        self.b_stop.pack(side="left", padx=3)
        tip(self.b_stop, T("btn.stop"))
        self.b_more = btn(row, "", lambda: app.app_menu(entry, self.b_more), "tool", "more", height=th.H_MD)
        self.b_more.pack(side="left", padx=3)
        tip(self.b_more, T("more.title"))
        self.bind_click(self)
        self.refresh()
        self.bind("<Configure>", self._reflow, add="+")

    def _reflow(self, _e=None):
        """Cartão estreito: os botões passam para baixo do nome em vez de ficarem por cima dele."""
        try:
            need = 120 + self.mid.winfo_reqwidth() + self.right.winfo_reqwidth()
            narrow = self.winfo_width() < need
            if narrow == self._narrow:
                return
            self._narrow = narrow
            if narrow:
                self.mid.grid_configure(rowspan=1, pady=(12, 0))
                self.right.grid_configure(row=1, column=2, columnspan=2, rowspan=1, sticky="w", padx=(0, 12), pady=(2, 12))
                for w in (self.v_phone, self.v_apk):
                    w.pack_configure(anchor="w")
            else:
                self.mid.grid_configure(rowspan=2, pady=12)
                self.right.grid_configure(row=0, column=3, columnspan=1, rowspan=2, sticky="e", padx=(8, 16), pady=12)
                for w in (self.v_phone, self.v_apk):
                    w.pack_configure(anchor="e")
        except Exception:
            pass

    def bind_click(self, w):
        if isinstance(w, (ctk.CTkButton, ctk.CTkSwitch)):
            return
        w.bind("<Button-1>", lambda e: self.app.select_app(self.entry.package), add="+")
        for c in w.winfo_children():
            self.bind_click(c)

    def refresh(self):
        app, e = self.app, self.entry
        pkg = e.package
        sel = app.cfg.selected == pkg
        if getattr(self, "_selected", None) != sel:
            self.configure(border_color=th.accent() if sel else th.BORDER, border_width=2 if sel else 1)
            self._selected = sel
        exists = bool(e.apk and Path(e.apk).exists())
        state = (e.fav, e.apk, exists, app.device_ready, app.pkg_info.get(pkg), app.apk_info.get(pkg),
                 app.busy.get(pkg), app.is_running(pkg), app._theme_gen)
        if getattr(self, "_card_state", None) == state:
            return
        self._card_state = state
        self.star.configure(image=icons.icon("star_fill" if e.fav else "star", "star" if e.fav else "faint", 18))
        for w in self.badges.winfo_children():
            w.destroy()
        inst = app.pkg_info.get(pkg)
        ai = app.apk_info.get(pkg)
        busy = app.busy.get(pkg)
        self._busy_chip = None
        if busy:
            self._busy_chip = chip(self.badges, busy, "warn")
            self._busy_chip.pack(side="left", padx=(0, 6))
        elif not app.device_ready:
            chip(self.badges, T("badge.offline"), "neutral").pack(side="left", padx=(0, 6))
        elif not inst:
            chip(self.badges, T("badge.not_installed"), "neutral").pack(side="left", padx=(0, 6))
        else:
            kind, text = "ok", T("badge.installed")
            if ai and ai.version_code:
                if ai.version_code > inst.version_code:
                    kind, text = "warn", T("badge.update")
                elif ai.version_code == inst.version_code:
                    text = T("badge.same")
                else:
                    kind, text = "neutral", T("badge.newer_on_phone")
            chip(self.badges, text, kind).pack(side="left", padx=(0, 6))
            if app.is_running(pkg):
                chip(self.badges, T("badge.running"), "accent").pack(side="left", padx=(0, 6))
        self.v_phone.configure(text=(T("card.phone_ver", v=inst.version_name or "?", c=inst.version_code) if inst else
                                     (T("card.not_installed") if app.device_ready else T("card.phone_unknown"))))
        if not e.apk:
            self.v_apk.configure(text=T("card.apk_none"))
        elif not exists:
            self.v_apk.configure(text=T("card.apk_missing"), text_color=th.WARN)
        elif bundle.is_bundle(e.apk):
            self.v_apk.configure(text=T("card.apk_bundle", name=Path(e.apk).name), text_color=th.MUTED)
        elif ai:
            self.v_apk.configure(text=T("card.apk_ver", v=ai.version_name or "?", c=ai.version_code), text_color=th.MUTED)
        else:
            self.v_apk.configure(text=T("card.apk_unreadable"), text_color=th.WARN)
        ready = app.device_ready and not busy
        self.b_install.configure(state="normal" if (exists and ready) else "disabled",
                                 text=T("btn.install") if not busy else self.b_install.cget("text"))
        if busy:
            self.update_busy()
        for b in (self.b_open, self.b_stop):
            b.configure(state="normal" if (ready and inst) else "disabled")
        self.b_more.configure(state="normal")


    def update_busy(self):
        """Roda o indicador de actividade (chamado ~8x/s só enquanto há algo a correr)."""
        app, pkg = self.app, self.entry.package
        busy = app.busy.get(pkg)
        if not busy:
            return
        secs = int(time.time() - app.busy_t0.get(pkg, time.time()))
        frame = SPIN[app.spin_i % len(SPIN)]
        txt = "%s %s" % (frame, busy) + (" %d s" % secs if secs >= 2 else "")
        if self._busy_chip is not None:
            self._busy_chip.configure(text=txt)
        if busy == T("busy.installing"):
            self.b_install.configure(text="%s %s" % (frame, T("btn.installing")))


class AppsMixin:
    def init_apps(self):
        self.cards: dict[str, AppCard] = {}
        self._drop_queue: list[str] = []
        self._dnd = False
        self._menus: collections.deque = collections.deque(maxlen=16)  # só os últimos (cada menu é recriado ao abrir)
        self.running_pkgs: set[str] = set()
        self._drop_hl: list = []
        self._drop_clear_job = None
        self.busy_t0: dict[str, float] = {}
        self.spin_i = 0
        self._spin_job = None
        self._activities: dict[str, tuple[str, float]] = {}

    # ------------------------------------------------------------------ página
    def build_page_apps(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        hd = PageHeader(f, T("apps.title"), T("apps.subtitle"))
        hd.grid(row=0, column=0, sticky="ew", padx=th.PAD, pady=(18, 8))
        hd.add(btn(hd.actions, T("btn.install_apk"), self.pick_apks, "primary", "plus", height=th.H_MD))
        hd.add(btn(hd.actions, T("btn.add_app"), self.add_app, "secondary", "apps", height=th.H_MD))
        b = btn(hd.actions, "", self.refresh_now, "tool", "refresh", height=th.H_MD)
        hd.add(b)
        tip(b, T("btn.refresh"))
        opt = ctk.CTkFrame(f, fg_color="transparent", corner_radius=0)
        opt.grid(row=1, column=0, sticky="ew", padx=th.PAD, pady=(4, 6))
        self.dg_var = tk.BooleanVar(value=self.cfg.allow_downgrade)
        switch(opt, T("opt.downgrade"), self.dg_var, command=self.on_dg).pack(side="left")
        if self.cfg.previous_apps:
            self.resume_button = btn(opt, T("apps.resume"), self.restore_previous_apps,
                                     "secondary", height=th.H_MD)
            self.resume_button.pack(side="right")
        self.cards_frame = ctk.CTkScrollableFrame(f, fg_color="transparent", corner_radius=0)
        self.cards_frame.grid(row=2, column=0, sticky="nsew", padx=(th.PAD - 6, th.PAD - 14), pady=(0, 4))
        self.cards_frame.columnconfigure(0, weight=1)
        foot = ctk.CTkFrame(f, fg_color="transparent", corner_radius=0)
        foot.grid(row=3, column=0, sticky="ew", padx=th.PAD, pady=(0, 10))
        self.history_button = btn(foot, T("hist.open"), self.open_history, "secondary", "list", height=th.H_SM)
        self.history_button.pack(side="right", padx=(4, 0))
        tip(self.history_button, T("hist.title"))
        ctk.CTkLabel(foot, text="", image=icons.icon("info", "faint", 16)).pack(side="left")
        label(foot, T("drop.hint"), 12, color=th.FAINT).pack(side="left", padx=6)
        self.render_cards()

    def open_history(self, package=""):
        from .ui_history import HistoryDialog
        HistoryDialog(self, package).run()
        self.mirror_refresh()

    def on_dg(self):
        self.cfg.allow_downgrade = bool(self.dg_var.get())
        self.save_cfg()

    # ------------------------------------------------------------------ cartões
    def sorted_apps(self):
        return sorted(self.cfg.apps, key=lambda a: (not a.fav,))

    def render_cards(self):
        if "apps" not in self.pages:
            return
        # Reuse widgets and their DnD bindings. Commands capture the entry by identity.
        old = self.cards.copy()
        ordered = self.sorted_apps()
        keep = {e.package: e for e in ordered}
        for pkg, widget in old.items():
            if widget.entry is not keep.get(pkg) or widget.master is not self.cards_frame:
                widget.destroy()
                self.cards.pop(pkg, None)
        if not ordered:
            if not self.cards_frame.winfo_children():
                self._welcome_card(self.cards_frame).grid(row=0, column=0, sticky="ew", padx=6, pady=(14, 6))
                self.register_drop(self.cards_frame)
            return
        if not self.cards:
            for child in self.cards_frame.winfo_children():
                child.destroy()
        for i, e in enumerate(ordered):
            c = self.cards.get(e.package)
            if c is None:
                c = self.cards[e.package] = AppCard(self.cards_frame, self, e)
                self.register_drop(c)
            else:
                c.refresh()
            if getattr(c, "_card_row", None) != i:
                c.grid(row=i, column=0, sticky="ew", padx=6, pady=5)
                c._card_row = i

    def _welcome_card(self, parent):
        """Lista vazia (primeiro arranque ou sem apps): ecrã de boas-vindas em vez de uma lista em branco."""
        c = card(parent)
        inner = ctk.CTkFrame(c, fg_color="transparent", corner_radius=0)
        inner.pack(padx=24, pady=(26, 22))
        ring = ctk.CTkFrame(inner, width=72, height=72, corner_radius=36, fg_color=th.pick(th.RAISED))
        ring.pack()
        ring.pack_propagate(False)
        ctk.CTkLabel(ring, text="", image=icons.icon("install", "accent", 34)).place(relx=0.5, rely=0.5, anchor="center")
        label(inner, T("welcome.title"), 20, "bold", anchor="center").pack(pady=(14, 4))
        label(inner, T("welcome.sub"), 13, color=th.MUTED, wraplength=460, justify="center", anchor="center").pack()
        row = ctk.CTkFrame(inner, fg_color="transparent", corner_radius=0)
        row.pack(pady=(16, 0))
        btn(row, T("welcome.pick"), self.pick_apks, "primary", "folder_open", height=th.H_LG).pack(side="left", padx=4)
        btn(row, T("btn.add_app"), self.add_app, "secondary", height=th.H_LG).pack(side="left", padx=4)
        label(inner, T("welcome.phone"), 12, color=th.FAINT, wraplength=460, justify="center", anchor="center").pack(pady=(14, 0))
        return c

    def refresh_cards(self):
        for c in self.cards.values():
            try:
                c.refresh()
            except Exception:
                log.exception("card")

    def is_running(self, pkg: str) -> bool:
        return pkg in self.running_pkgs

    def toggle_fav(self, e: cfgmod.AppEntry):
        e.fav = not e.fav
        self.save_cfg()
        self.render_cards()

    def selected_entry(self):
        return self.cfg.find(self.cfg.selected) if self.cfg.selected else None

    def select_app(self, package: str, save: bool = True):
        changed = package != self.cfg.selected
        self.cfg.selected = package
        if save:
            self.save_cfg()
        if changed:
            self.on_selected_changed()
        self.refresh_cards()
        self.render_checklist()

    # ------------------------------------------------------------------ APKs
    def restore_previous_apps(self):
        self.resume_button.destroy()
        self.cfg.restore_previous()
        self.render_cards()
        self.select_app(self.cfg.selected or (self.cfg.apps[0].package if self.cfg.apps else ""))
        self.load_apk_infos()
        self._versions_due = 0
        self._wake.set()

    def load_apk_infos(self):
        self._read_generation = generation = getattr(self, "_read_generation", 0) + 1
        pending = [(e, e.apk) for e in self.cfg.apps if e.apk and not bundle.is_bundle(e.apk)]
        if not pending:
            return

        def read():
            results = []
            for entry, path in pending:
                if self._stop.is_set() or generation != self._read_generation:
                    break
                try:
                    info = read_apk(path)
                except (ApkError, OSError):
                    info = None
                results.append((entry, path, info))
            return results

        def apply(results):
            if isinstance(results, Exception) or generation != self._read_generation:
                return
            for entry, path, info in results:
                if self.cfg.find(entry.package) is entry and entry.apk == path:
                    self.apk_info[entry.package] = info
            self.refresh_cards()

        self.bg(read, apply)

    def load_apk_info(self, e: cfgmod.AppEntry):
        self.apk_info.pop(e.package, None)
        path = e.apk
        if not path or bundle.is_bundle(path):
            return

        def apply(info):
            if self.cfg.find(e.package) is e and e.apk == path:
                self.apk_info[e.package] = None if isinstance(info, Exception) else info
                self.refresh_cards()

        self.bg(lambda: read_apk(path), apply)

    def initial_dir(self):
        d = paths.downloads()  # a pasta Transferências do próprio utilizador (onde os APKs costumam estar)
        return str(d) if d.exists() else None

    def add_app(self):
        def browse():
            return filedialog.askopenfilename(parent=self, title=T("dlg.pick_apk"), filetypes=APK_TYPES,
                                              initialdir=self.initial_dir())

        res = dialogs.form(self, T("dlg.add_app"), [
            dict(key="name", label=T("field.name"), value=""),
            dict(key="package", label=T("field.package"), value=""),
            dict(key="apk", label=T("field.apk"), value="", browse=browse, browse_text=T("btn.browse")),
        ], T("btn.add"), T("btn.cancel"))
        if not res:
            return
        if res["apk"] and not bundle.is_bundle(res["apk"]):
            def complete(info):
                if isinstance(info, Exception):
                    self.dialog(T("dlg.error"), T("dlg.bad_apk", err=str(info)))
                    return
                if res["package"] and res["package"] != info.package:
                    self.dialog(T("dlg.error"), T("dlg.wrong_pkg", got=info.package, want=res["package"]))
                    return
                res["package"] = info.package
                res["name"] = res["name"] or info.label or info.package.split(".")[-1].title()
                self._add_validated(res, info)
            self.bg(lambda: read_apk(res["apk"]), complete)
            return
        self._add_validated(res)

    def _add_validated(self, res, info=None):
        if not PKG_RE.match(res["package"]):
            self.dialog(T("dlg.error"), T("dlg.bad_package"))
            return
        if self.cfg.find(res["package"]):
            self.dialog(T("dlg.error"), T("dlg.dup_package"))
            return
        self.add_entry(cfgmod.AppEntry(res["name"] or res["package"].split(".")[-1], res["package"], res["apk"]), info)

    def add_entry(self, e: cfgmod.AppEntry, info=None):
        self.cfg.previous_apps = [a for a in self.cfg.previous_apps if a.package != e.package]
        self.cfg.apps.append(e)
        self.save_cfg()
        if info is None:
            self.load_apk_info(e)
        else:
            self.apk_info[e.package] = info
        self.render_cards()
        self.select_app(e.package)
        self._versions_due = 0
        self._wake.set()

    def remove_app(self, e: cfgmod.AppEntry):
        if self.dialog(T("dlg.remove_title"), T("dlg.remove_msg", name=e.name),
                       [("yes", T("btn.remove"), "danger"), ("no", T("btn.cancel"), "ghost")]) != "yes":
            return
        self.cfg.previous_apps = [a for a in self.cfg.previous_apps if a.package != e.package]
        self.cfg.apps = [a for a in self.cfg.apps if a.package != e.package]
        if self.cfg.selected == e.package:
            self.cfg.selected = self.cfg.apps[0].package if self.cfg.apps else ""
            self.on_selected_changed()
        self.save_cfg()
        self.render_cards()
        self.render_checklist()

    def choose_apk_for(self, e: cfgmod.AppEntry):
        p = filedialog.askopenfilename(parent=self, title=T("dlg.pick_apk"), filetypes=[("APK", "*.apk")],
                                       initialdir=self.initial_dir())
        if not p:
            return
        e._pick_generation = generation = getattr(e, "_pick_generation", 0) + 1
        original = e.apk

        def complete(info):
            if self.cfg.find(e.package) is not e or e.apk != original or generation != e._pick_generation:
                return
            if isinstance(info, Exception):
                self.dialog(T("dlg.error"), T("dlg.bad_apk", err=str(info)))
                return
            if info.package != e.package:
                self.dialog(T("dlg.error"), T("dlg.wrong_pkg", got=info.package, want=e.package))
                return
            e.apk = p
            self.apk_info[e.package] = info
            self.save_cfg()
            self.refresh_cards()

        self.bg(lambda: read_apk(p), complete)

    def pick_apks(self):
        ps = filedialog.askopenfilenames(parent=self, title=T("dlg.pick_apk"), filetypes=APK_TYPES,
                                         initialdir=self.initial_dir())
        if ps:
            self.handle_files(list(ps))

    # ------------------------------------------------------------------ arrastar e largar
    def setup_dnd(self):
        self._dnd = False
        if not HAS_DND:
            return
        try:
            if not hasattr(self, "TkdndVersion"):
                self.TkdndVersion = TkinterDnD._require(self)
            self._dnd = True
            self.register_drop(self)
        except Exception:
            log.exception("dnd")
            self._dnd = False

    def register_drop(self, w):
        """Regista `w` e todos os descendentes como alvos de largar ficheiros. Cada `drop_target_register` custa ~3 ms (um
        separador tem 200+ widgets, os canvas internos do CTk incluídos): faz-se em fatias de ~12, do contentor para as folhas,
        para o clique/separador responderem logo; as zonas ficam todas activas em menos de meio segundo."""
        if not self._dnd:
            return
        todo, level = [], [w]
        while level:
            nxt = []
            for x in level:
                name = type(x).__name__
                if not any(sn in name for sn in ("Textbox", "Entry", "Segmented", "Button", "CheckBox", "Switch", "OptionMenu")):
                    todo.append(x)
                try:
                    nxt.extend(x.winfo_children())
                except tk.TclError:
                    pass
            level = nxt
        q = getattr(self, "_drop_q", None)
        if q is None:
            q = self._drop_q = []
        starting = not q
        for widget in todo:
            if not getattr(widget, "_apkit_drop_queued", False):
                widget._apkit_drop_queued = True
                q.append(widget)
        if starting and q:
            self.after(1, self._drop_step)

    def _drop_step(self):
        q = self._drop_q
        deadline = time.perf_counter() + 0.008
        for _ in range(12):
            if time.perf_counter() >= deadline:
                break
            if not q:
                return
            x = q.pop(0)
            try:
                if x.winfo_exists():
                    x.drop_target_register(DND_FILES)
                    x.dnd_bind("<<Drop>>", self.on_drop)
                    x.dnd_bind("<<DropEnter>>", self.on_drop_enter)
                    x.dnd_bind("<<DropLeave>>", self.on_drop_leave)
            except Exception:
                x._apkit_drop_queued = False
        if q and not self._stop.is_set():
            self.after(8, self._drop_step)

    # -- realce da zona de largar ----------------------------------------------------
    def drop_zone_for(self, widget):
        """A «zona» sob o cursor: coluna do telemóvel, lista de Ficheiros/Apps. None se não há zona clara."""
        w = widget
        mcol = getattr(self, "mcol", None)
        while w is not None:
            if w is mcol:
                return [mcol]
            if getattr(w, "_dropzone", False):
                if self.page == "files" and hasattr(self, "dropzone"):
                    return [self.dropzone, self.tree.master]  # a página inteira aceita; realça a faixa e a lista
                return [w]
            try:
                w = w.master
            except Exception:
                break
        if self.page == "apps" and hasattr(self, "cards_frame"):
            return [getattr(self.cards_frame, "_parent_frame", self.cards_frame)]
        if self.page == "files" and hasattr(self, "dropzone"):
            return [self.dropzone, self.tree.master]
        return []

    def on_drop_enter(self, event):
        if self._drop_clear_job:
            try:
                self.after_cancel(self._drop_clear_job)
            except Exception:
                pass
            self._drop_clear_job = None
        self.drop_highlight(self.drop_zone_for(getattr(event, "widget", None)))
        return getattr(event, "action", None) or "copy"

    def on_drop_leave(self, event):
        # a saída de um filho e a entrada noutro chegam em sequência: só apaga se ninguém voltar a entrar
        if self._drop_clear_job is None:
            self._drop_clear_job = self.after(120, self.drop_highlight_off)
        return getattr(event, "action", None) or "copy"

    def drop_highlight(self, zones):
        if zones == [z for z, _ in self._drop_hl]:
            return
        self.drop_highlight_off(keep_job=True)
        for z in zones:
            try:
                old = (z.cget("border_width"), z.cget("border_color"))
                z.configure(border_width=2, border_color=th.accent())
                self._drop_hl.append((z, old))
            except Exception:
                pass

    def drop_highlight_off(self, keep_job: bool = False):
        if not keep_job:
            self._drop_clear_job = None
        for z, (bw, bc) in self._drop_hl:
            try:
                z.configure(border_width=bw, border_color=bc)
            except Exception:
                pass
        self._drop_hl = []

    def on_drop(self, event):
        self.drop_highlight_off()
        try:
            files = list(self.tk.splitlist(event.data))
        except Exception:
            files = [event.data]
        log.info("largar: %d item(s) (%s)", len(files), self.page)
        zone = self.drop_zone_for(getattr(event, "widget", None))
        on_phone = bool(zone) and zone[0] is getattr(self, "mcol", None)
        if self.page == "files" and not on_phone:
            self.files_drop(files)
        else:
            self.handle_files(files)
        return getattr(event, "action", None)

    def handle_files(self, files: list[str]):
        """APKs/bundles -> instalar (pastas são percorridas); tudo o resto -> enviar para Transferências."""
        serial = self.adb.serial
        def complete(result):
            if isinstance(result, Exception):
                self.toast(str(result)[:140], "warn")
                return
            if serial != self.adb.serial:
                self.toast(T("msg.switching"), "warn")
                return
            self._dispatch_drop(*result)
        self.bg(lambda: self._classify_drop(files), complete)

    @staticmethod
    def _classify_drop(files):
        apks, others = [], []
        for f in files:
            p = Path(f)
            if p.is_dir():
                found = sorted(x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in (".apk",) + bundle.BUNDLE_EXTS)[:200]
                if found:
                    apks.extend(str(x) for x in found)
                else:
                    others.append(f)
            elif f.lower().endswith((".apk",) + bundle.BUNDLE_EXTS):
                apks.append(f)
            else:
                others.append(f)
        return apks, others

    def _dispatch_drop(self, apks, others):
        if not apks and not others:
            self.toast(T("drop.not_apk"), "warn")
            return
        if others:
            if self.device_ready:
                self.push_files(others, "/sdcard/Download")
            else:
                self.toast(T("msg.need_phone"), "warn")
        if apks:
            self.install_many(apks)

    # ------------------------------------------------------------------ instalação
    def install_entry(self, e: cfgmod.AppEntry):
        if e.apk:
            self.install_many([e.apk])

    def set_busy(self, pkg: str, text: str = ""):
        if text:
            self.busy.setdefault(pkg, text)
            self.busy[pkg] = text
            self.busy_t0.setdefault(pkg, time.time())
            self._ensure_spin()
        else:
            self.busy.pop(pkg, None)
            self.busy_t0.pop(pkg, None)
        self.refresh_cards()
        self.render_activity()

    # --- sinal de actividade: roda na barra de baixo e no cartão enquanto algo corre
    def activity_start(self, key: str, text: str):
        self._activities[key] = (text, time.time())
        self._ensure_spin()
        self.render_activity()

    def activity_end(self, key: str):
        self._activities.pop(key, None)
        self.render_activity()

    def _ensure_spin(self):
        if self._spin_job is None:
            self._spin_job = self.after(120, self._spin)

    def _spin(self):
        self._spin_job = None
        if not (self.busy or self._activities):
            self.render_activity()
            return
        self.spin_i += 1
        for c in list(self.cards.values()):
            try:
                c.update_busy()
            except Exception:
                pass
        self.render_activity()
        self._ensure_spin()

    def render_activity(self):
        lbl = getattr(self, "act_lbl", None)
        if lbl is None:
            return
        items = list(self._activities.values())
        if not items:
            items = [(self.busy_label(k, t), self.busy_t0.get(k, time.time())) for k, t in self.busy.items() if k != "__batch"]
        if not items:
            lbl.configure(text="")
            return
        text, t0 = items[0]
        secs = int(time.time() - t0)
        extra = " (+%d)" % (len(items) - 1) if len(items) > 1 else ""
        lbl.configure(text="%s %s%s%s" % (SPIN[self.spin_i % len(SPIN)], text, extra, " · %d s" % secs if secs >= 2 else ""))

    def busy_label(self, pkg: str, text: str) -> str:
        e = self.cfg.find(pkg)
        return "%s: %s" % (e.name if e else pkg, text)

    def result(self, ok: bool, text: str, seconds: float = 300):
        """Linha de estado que fica visível (barra de baixo) até haver outra coisa a dizer."""
        log.info("resultado %s: %s", "ok" if ok else "ERRO", text)
        self.toast(("✓ " if ok else "✗ ") + text, "ok" if ok else "err", seconds)

    def refresh_pkg(self, pkg: str):
        """Lê já a versão instalada e actualiza o emblema (sem esperar pelo ciclo de actualização)."""
        if not self.device_ready:
            return

        serial = self.adb.serial

        def done(info):
            if serial != self.adb.serial or isinstance(info, Exception):
                return
            if info:
                self.pkg_info[pkg] = info
            else:
                self.pkg_info.pop(pkg, None)
            self.refresh_cards()

        self.bg(lambda: self.adb.package_info(pkg), done)

    def after_action(self):
        self._versions_due = 0
        self._pids_due = 0
        self._wake.set()

    def _install_work(self, path: str, dg: bool, uninstall_first: bool = False, keep_data: bool = False,
                      test_only: bool = False):
        """Executado numa thread. Devolve (info, resultado)."""
        model = self.dev_info.get("name", "")
        plan = None
        try:
            if bundle.is_bundle(path):
                plan = bundle.plan_install(path, self.dev_info.get("abilist"))
                info = plan.info
            else:
                info = read_apk(path)
        except (ApkError, Exception) as ex:
            return None, ex
        try:
            if uninstall_first:  # só depois de o APK/pacote ter sido lido com sucesso (acima)
                self.adb.uninstall(info.package, keep_data=keep_data)
            if plan:
                res = self.adb.install_multiple(plan.apks, dg, test_only)
            else:
                res = self.adb.install(path, dg, test_only)
            if res.ok:
                # One receipt per successful Android install, including batches
                # and reinstalls. OBB copies are a separate operation.
                try:
                    history.record(info, model)
                except Exception:
                    log.warning("Could not store installation history")
                    self.post(lambda: self.toast(T("hist.write"), "warn", 8))
                if plan:
                    for local, remote in plan.obbs:
                        self.adb.shell("mkdir", "-p", remote.rsplit("/", 1)[0], timeout=10)
                        self.adb.push(local, remote)
        finally:
            if plan:
                plan.cleanup()
        return info, res

    def install_many(self, files: list[str]):
        """Entrada do utilizador (botão da linha, arrastar e largar, escolher ficheiros): primeiro verifica o que já está no
        telemóvel (uma só verificação para todos os ficheiros) e só depois instala."""
        if not self.need_device():
            return
        files = [f for f in files if f]
        if not files:
            return
        dg = bool(self.dg_var.get()) if hasattr(self, "dg_var") else self.cfg.allow_downgrade
        target = self.adb.serial
        abil = self.dev_info.get("abilist")
        self.activity_start("check", T("inst.checking"))

        def work():
            return installcheck.inspect(files, abil, lambda pkg: self.adb.package_info(pkg))

        def done(items):
            self.activity_end("check")
            if not self.device_ready or target != self.adb.serial:
                self.toast(T("msg.switching"), "warn")
                return
            if isinstance(items, Exception):
                self.result(False, str(items)[:140])
                self.dialog(T("dlg.error"), str(items))
                return
            self.install_decide(items, dg)

        self.bg(work, done)

    # -- decisão: já instalada / actualizar / downgrade ----------------------------------------
    def inst_line(self, it) -> str:
        n = it.title
        if it.kind == "new":
            return T("inst.l_new", name=n, v=it.apk_ver)
        if it.kind == "same":
            return T("inst.l_same", name=n, v=it.inst_ver)
        if it.kind == "upgrade":
            return T("inst.l_up", name=n, old=it.inst_ver, new=it.apk_ver)
        if it.kind == "downgrade":
            return T("inst.l_down", name=n, old=it.inst_ver, new=it.apk_ver)
        return T("inst.l_err", name=it.name, why=(it.error or "?").splitlines()[0][:100])

    def ask_single_install(self, it, dg: bool):
        """Devolve None (cancelar) ou (downgrade, desinstalar_primeiro)."""
        if it.kind == "new":
            return (dg, False)
        if it.kind == "upgrade":
            r = self.dialog(T("inst.t_up"), T("inst.m_up", name=it.title, old=it.inst_ver, new=it.apk_ver),
                            [("go", T("inst.b_install"), "primary"), ("no", T("btn.cancel"), "ghost")])
            return (dg, False) if r == "go" else None
        if it.kind == "same":
            r = self.dialog(T("inst.t_same"), T("inst.m_same", name=it.title, v=it.inst_ver),
                            [("re", T("inst.b_reinstall"), "primary"), ("un", T("inst.b_uninstall_install"), "danger"),
                             ("no", T("btn.cancel"), "ghost")], stack=True)
            return {"re": (dg, False), "un": (dg, True)}.get(r)
        r = self.dialog(T("inst.t_down"), T("inst.m_down", name=it.title, old=it.inst_ver, new=it.apk_ver),
                        [("dg", T("inst.b_downgrade"), "primary"), ("un", T("inst.b_uninstall_install"), "danger"),
                         ("no", T("btn.cancel"), "ghost")], stack=True)
        return {"dg": (True, False), "un": (dg, True)}.get(r)

    def install_decide(self, items, dg: bool):
        bad = [i for i in items if i.kind == "error"]
        good = [i for i in items if i.kind != "error"]
        if not good:
            self.result(False, T("msg.install_failed_short", name=bad[0].name, why=bad[0].error.splitlines()[0][:100] if bad else "?"))
            self.dialog(T("dlg.error"), T("dlg.bad_apk", err="\n".join("%s: %s" % (i.name, i.error) for i in bad)))
            return
        if len(items) == 1:
            it = items[0]
            ch = self.ask_single_install(it, dg)
            if ch is None:
                self.toast(T("inst.cancelled"), "info", 3)
                return
            return self.install_apk(it.path, downgrade=ch[0], uninstall_first=ch[1])
        # vários ficheiros: um único resumo
        entries = [(i.path, dg or i.kind == "downgrade", False) for i in good]
        if installcheck.needs_prompt(items) or bad:
            lines = [self.inst_line(i) for i in items]
            n_same = sum(1 for i in good if i.kind == "same")
            n_down = sum(1 for i in good if i.kind == "downgrade")
            msg = T("inst.batch_m", n=len(items)) + "\n\n" + "\n".join(lines)
            if n_down:
                msg += "\n\n" + T("inst.batch_down", n=n_down)
            btns = [("all", T("inst.b_all"), "primary")]
            if n_same:
                btns.append(("skip", T("inst.b_skip_same", n=n_same), "secondary"))
            btns.append(("no", T("btn.cancel"), "ghost"))
            r = self.dialog(T("inst.t_batch"), msg, btns, stack=True, width=640)
            if r == "no":
                self.toast(T("inst.cancelled"), "info", 3)
                return
            if r == "skip":
                entries = [(i.path, dg or i.kind == "downgrade", False) for i in good if i.kind != "same"]
                if not entries:
                    return
        self._install_batch(entries, [i for i in items if i.kind == "error"])

    def _install_batch(self, entries: list, pre_errors: list | None = None):
        """entries = [(caminho, downgrade, desinstalar_primeiro)], instalados um a seguir ao outro (thread) e um só resumo."""
        pre_errors = pre_errors or []
        if len(entries) == 1 and not pre_errors:
            path, dgf, un = entries[0]
            return self.install_apk(path, downgrade=dgf, uninstall_first=un)
        self.toast(T("msg.batch_start", n=len(entries)), "info", 8)
        self.busy["__batch"] = "x"
        self.activity_start("batch", T("msg.batch_start", n=len(entries)))

        def work():
            out = []
            for i, (f, dgf, un) in enumerate(entries, 1):
                self.post(lambda i=i, f=f: self.activity_start("batch", T("msg.batch_prog", i=i, n=len(entries), name=Path(f).name)))
                info, res = self._install_work(f, dgf, uninstall_first=un)
                out.append((f, info, res, un))
            return out

        def done(results):
            self.busy.pop("__batch", None)
            self.activity_end("batch")
            if isinstance(results, Exception):
                self.result(False, str(results)[:140])
                self.dialog(T("dlg.error"), str(results))
                return
            lines, okc, incompat = [], 0, []
            for it in pre_errors:
                lines.append("✗ %s — %s" % (it.name, (it.error or "?").splitlines()[0][:100]))
            for f, info, res, un in results:
                name = Path(f).name
                if info is None:
                    lines.append("✗ %s — %s" % (name, res))
                elif getattr(res, "ok", False):
                    okc += 1
                    lines.append("✓ %s — %s %s" % (name, info.label or info.package, info.version_name))
                    if not self.cfg.find(info.package):
                        self.add_entry(cfgmod.AppEntry(info.label or info.package.split(".")[-1].title(), info.package, f))
                else:
                    code = getattr(res, "code", "") or "?"
                    if code == "INSTALL_FAILED_UPDATE_INCOMPATIBLE" and not un:
                        incompat.append((f, info))
                    lines.append("✗ %s — %s" % (name, install_error_text(code).split(".")[0] or code))
            self.after_action()
            for f, info, res, un in results:
                if info is not None and getattr(res, "ok", False):
                    self.refresh_pkg(info.package)
            total = len(results) + len(pre_errors)
            self.result(okc == total, T("msg.batch_done", ok=okc, n=total))
            self.dialog(T("dlg.batch_title"), T("msg.batch_done", ok=okc, n=total) + "\n\n" + "\n".join(lines))
            if incompat:  # assinatura diferente: uma única pergunta para todas
                names = "\n".join("• " + (i.label or i.package if i else Path(f).name) for f, i in incompat)
                r = self.dialog(T("inst.t_sig"), T("inst.m_sig_batch", n=len(incompat)) + "\n\n" + names,
                                [("yes", T("btn.uninstall_install"), "danger"), ("no", T("btn.cancel"), "ghost")])
                if r == "yes":
                    self._install_batch([(f, True if self.cfg.allow_downgrade else False, True) for f, i in incompat])

        self.bg(work, done)

    def install_apk(self, path: str, then=None, downgrade=None, uninstall_first: bool = False, test_only: bool = False):
        then = then or (lambda: None)
        if not self.need_device():
            return then()
        dg = bool(self.dg_var.get()) if downgrade is None and hasattr(self, "dg_var") else bool(downgrade)
        pkg_hint = next((e.package for e in self.cfg.apps if e.apk == path), "")
        akey = "inst:" + path
        self.activity_start(akey, T("msg.installing_file", name=Path(path).name))
        self.toast(T("busy.installing"), "info", 20)
        if pkg_hint:
            self.set_busy(pkg_hint, T("busy.installing"))

        def done(out):
            self.activity_end(akey)
            if pkg_hint:
                self.set_busy(pkg_hint)
            info, res = out if isinstance(out, tuple) else (None, out)
            if info is None or isinstance(res, Exception):
                self.result(False, T("msg.install_failed_short", name=Path(path).name, why=str(res).strip().splitlines()[-1][:120] if str(res).strip() else "?"))
                self.dialog(T("dlg.error"), T("dlg.bad_apk", err=str(res)))
                return then()
            e = self.cfg.find(info.package)
            if e is None:
                e = cfgmod.AppEntry(info.label or info.package.split(".")[-1].title(), info.package, path)
                self.add_entry(e)
            elif e.apk != path and not bundle.is_bundle(path):
                e.apk = path
                self.save_cfg()
            if not bundle.is_bundle(path):
                self.apk_info[info.package] = info
            if res.ok:
                self.result(True, T("msg.installed", name=e.name, v=getattr(info, "version_text", info.version_name)))
                self.refresh_pkg(info.package)
                self.after_action()
                self.select_app(info.package)
                return then()
            self.install_failed(info, path, res, dg, then)

        self.bg(lambda: self._install_work(path, dg, uninstall_first, test_only=test_only), done)

    def install_failed(self, info, path, res, dg, then):
        code = res.code
        if code in ("INSTALL_FAILED_UPDATE_INCOMPATIBLE", "INSTALL_FAILED_VERSION_DOWNGRADE", "INSTALL_FAILED_TEST_ONLY"):
            self.result(False, T("msg.install_failed_short", name=info.label or info.package, why=(install_error_text(code).split(".")[0] or code)))
        if code == "INSTALL_FAILED_UPDATE_INCOMPATIBLE":
            ans = self.dialog(T("dlg.install_failed"), install_error_text(code) + "\n\n" + T("dlg.reinstall_q"),
                              [("yes", T("btn.uninstall_install"), "danger"), ("no", T("btn.cancel"), "ghost")])
            if ans == "yes":
                return self.install_apk(path, then=then, downgrade=dg, uninstall_first=True)
        elif code == "INSTALL_FAILED_VERSION_DOWNGRADE" and not dg:
            ans = self.dialog(T("dlg.install_failed"), install_error_text(code) + "\n\n" + T("dlg.downgrade_q"),
                              [("yes", T("btn.install_downgrade"), "primary"), ("no", T("btn.cancel"), "ghost")])
            if ans == "yes":
                return self.install_apk(path, then=then, downgrade=True)
        elif code == "INSTALL_FAILED_TEST_ONLY":
            ans = self.dialog(T("dlg.install_failed"), T("dlg.test_only_q"),
                              [("yes", T("btn.install_test"), "primary"), ("no", T("btn.cancel"), "ghost")])
            if ans == "yes":
                return self.install_apk(path, then=then, downgrade=dg, test_only=True)
        else:
            msg = install_error_text(code) or T("err.generic", raw=res.raw[-400:] or "-")
            self.result(False, T("msg.install_failed_short", name=info.label or info.package, why=(install_error_text(code).split(".")[0] or code or "?")))
            kind = parsers.classify_adb_error(res.raw or "")
            if kind in ("no_device", "offline", "unauthorized"):
                msg = T("msg.device_lost_during") + "\n\n" + msg
            self.dialog(T("dlg.install_failed"), msg + "\n\n(" + (code or "?") + ")")
        then()

    # ------------------------------------------------------------------ acções rápidas
    def run_action(self, e, busy_key, work, ok_key, fail_key):
        if not self.need_device():
            return
        self.set_busy(e.package, T(busy_key))

        def done(res):
            self.set_busy(e.package)
            ok, text = res if isinstance(res, tuple) else (False, str(res))
            if ok:
                self.result(True, T(ok_key, name=e.name))
            else:
                why = (text.strip().splitlines() or ["?"])[-1][:100]
                self.result(False, T(fail_key, name=e.name).rstrip(".") + ": " + why)
                self.dialog(T("dlg.error"), T(fail_key, name=e.name) + "\n\n" + text[-300:])
            self.refresh_pkg(e.package)
            self.after_action()

        self.bg(work, done)

    def open_app(self, e):
        self.select_app(e.package)
        self.run_action(e, "busy.opening", lambda: self.adb.launch(e.package), "msg.opened", "msg.open_failed")

    def stop_app(self, e):
        self.run_action(e, "busy.stopping", lambda: (self.adb.force_stop(e.package), ""), "msg.stopped", "msg.stop_failed")

    def clear_app(self, e):
        if self.dialog(T("dlg.clear_title"), T("dlg.clear_msg", name=e.name),
                       [("yes", T("btn.clear_data"), "danger"), ("no", T("btn.cancel"), "ghost")]) != "yes":
            return
        self.run_action(e, "busy.clearing", lambda: self.adb.clear_data(e.package), "msg.cleared", "msg.clear_failed")

    def clear_cache(self, e):
        self.run_action(e, "busy.clearing", lambda: self.adb.clear_cache(e.package), "msg.cache_cleared", "msg.cache_failed")

    def uninstall_app(self, e, keep: bool = False):
        if not keep and self.dialog(T("dlg.uninstall_title"), T("dlg.uninstall_msg", name=e.name),
                                    [("yes", T("btn.uninstall"), "danger"), ("no", T("btn.cancel"), "ghost")]) != "yes":
            return
        self.run_action(e, "busy.uninstalling", lambda: self.adb.uninstall(e.package, keep_data=keep),
                        "msg.uninstalled_keep" if keep else "msg.uninstalled", "msg.uninstall_failed")

    def reinstall_app(self, e):
        if not e.apk or not Path(e.apk).exists():
            self.toast(T("msg.need_apk"), "warn")
            return self.choose_apk_for(e)
        if not self.need_device():
            return

        def work():
            # o APK é validado antes de desinstalar: um ficheiro estragado já não deixa a app removida
            return self._install_work(e.apk, True, uninstall_first=True, keep_data=True)

        def done(out):
            self.set_busy(e.package)
            info, res = out if isinstance(out, tuple) else (None, out)
            if info is not None and getattr(res, "ok", False):
                self.result(True, T("msg.reinstalled", name=e.name))
                self.refresh_pkg(e.package)
            else:
                self.result(False, T("msg.reinstall_failed", err=str(getattr(res, "raw", res))[-80:]))
                self.dialog(T("dlg.error"), T("msg.reinstall_failed", err=str(getattr(res, "raw", res))[-300:]))
            self.after_action()

        self.set_busy(e.package, T("busy.installing"))
        self.bg(work, done)

    # ------------------------------------------------------------------ menu «⋯ Mais»
    def app_menu(self, e: cfgmod.AppEntry, widget):
        self.select_app(e.package)
        d = self.device_ready
        inst = e.package in self.pkg_info and self.pkg_info.get(e.package) is not None
        on = d and inst
        items = [
            dict(header=e.name),
            dict(text=T("hist.title"), icon="list", command=lambda: self.open_history(e.package)),
            dict(text=T("more.info"), icon="info", command=lambda: self.app_info(e), enabled=on),
            dict(text=T("more.perms"), icon="shield", command=lambda: self.app_permissions(e), enabled=on),
            dict(sep=True),
            dict(text=T("more.force_stop"), icon="stop", command=lambda: self.stop_app(e), enabled=on),
            dict(text=T("more.clear_cache"), icon="refresh", command=lambda: self.clear_cache(e), enabled=on),
            dict(text=T("more.clear_data"), icon="trash", command=lambda: self.clear_app(e), enabled=on),
            dict(text=T("more.settings"), icon="settings", command=lambda: self.app_settings(e), enabled=on),
            dict(sep=True),
            dict(text=T("more.deeplink"), icon="link", command=lambda: self.app_intent(e), enabled=on),
            dict(text=T("more.activity"), icon="bolt", command=lambda: self.app_activity(e), enabled=on),
            dict(text=T("more.locale"), icon="globe", command=lambda: self.app_locale(e), enabled=on),
            dict(text=T("more.net_off"), icon="signal", command=lambda: self.app_network(e, False), enabled=on),
            dict(text=T("more.net_on"), icon="wifi", command=lambda: self.app_network(e, True), enabled=on),
            dict(sep=True),
            dict(text=T("more.export_apk"), icon="download", command=lambda: self.app_export_apk(e), enabled=on),
            dict(text=T("more.backup"), icon="box", command=lambda: self.app_backup(e), enabled=on),
            dict(text=T("more.restore"), icon="upload", command=lambda: self.app_restore(e), enabled=on),
            dict(text=T("more.memory"), icon="pulse", command=lambda: self.app_memory(e), enabled=on),
            dict(sep=True),
            dict(text=T("more.report_txt"), icon="file", command=lambda: self.export_status_txt(e)),
            dict(text=T("more.report_png"), icon="image", command=lambda: self.export_errors_png(e)),
            dict(text=T("more.bundle"), icon="box", command=lambda: self.export_bundle(e), enabled=d),
            dict(text=T("more.open_folder"), icon="folder", command=lambda: self.open_folder(paths.app_dir(e.name))),
            dict(sep=True),
            dict(text=T("more.reinstall"), icon="install", command=lambda: self.reinstall_app(e), enabled=d),
            dict(text=T("more.uninstall_keep"), icon="trash", command=lambda: self.uninstall_app(e, True), enabled=on),
            dict(text=T("more.uninstall"), icon="trash", kind="danger", command=lambda: self.uninstall_app(e), enabled=on),
            dict(sep=True),
            dict(text=T("more.unfav") if e.fav else T("more.fav"), icon="star_fill" if e.fav else "star",
                 command=lambda: self.toggle_fav(e)),
            dict(text=T("btn.choose_apk"), icon="file", command=lambda: self.choose_apk_for(e)),
            dict(text=T("btn.remove"), icon="x", kind="danger", command=lambda: self.remove_app(e)),
        ]
        m = popup_below(widget, items, 250, align="right")
        self._menus.append(m)

    # ------------------------------------------------------------------ diálogos por app
    def saved_dialog(self, title_key: str, path):
        path = Path(path)
        ans = self.dialog(T(title_key), T("msg.saved_to", path=str(path)),
                          [("open", T("btn.open_folder"), "primary"), ("ok", T("btn.ok"), "ghost")])
        if ans == "open":
            self.open_folder(path.parent if path.is_file() else path)

    def app_info(self, e):
        self.toast(T("msg.loading"), "info", 15)

        def work():
            det = self.adb.package_details(e.package)
            sizes = [self.adb.remote_size(p) or 0 for p in self.adb.apk_paths(e.package)]
            return det, sum(sizes), self.adb.app_memory(e.package)

        def done(res):
            self.toast("")
            if isinstance(res, Exception) or not res[0]:
                self.dialog(T("dlg.error"), T("msg.info_failed"))
                return
            d, size, pss = res
            ai = self.apk_info.get(e.package)
            lines = [
                (T("info.name"), e.name), (T("info.package"), e.package),
                (T("info.version"), "%s (%d)" % (d.version_name, d.version_code)),
                (T("info.sdk"), "min %s · target %s" % (d.min_sdk, d.target_sdk)),
                (T("info.size"), parsers.human_bytes(size) if size else "?"),
                (T("info.first"), d.first_install or "?"), (T("info.last"), d.last_update or "?"),
                (T("info.installer"), d.installer or "—"), (T("info.abi"), d.abi or "?"),
                (T("info.debug"), T("info.yes") if d.debuggable else T("info.no")),
                (T("info.running"), T("info.yes") if self.is_running(e.package) else T("info.no")),
                (T("info.memory"), parsers.human_bytes(pss) if pss else "?"),
                (T("info.perms"), "%d (%d %s)" % (len(d.requested), sum(1 for v in d.runtime.values() if v), T("info.granted"))),
                (T("info.activities"), ", ".join(a.split(".")[-1] for a in d.activities[:6]) or "—"),
                (T("info.path"), d.code_path),
            ]
            if ai:
                lines.append((T("info.apk"), "%s (%d)" % (ai.version_name, ai.version_code)))
            text = "\n".join("%-16s %s" % (k + ":", v) for k, v in lines)
            dialogs.show_text(self, T("more.info") + " · " + e.name, text, T("btn.close"), T("btn.copy"), width=680, height=340)

        self.bg(work, done)

    def app_permissions(self, e):
        self.toast(T("msg.loading"), "info", 15)

        def done(det):
            self.toast("")
            if isinstance(det, Exception) or not det:
                self.dialog(T("dlg.error"), T("msg.info_failed"))
                return
            dlg = dialogs.Dialog(self, T("more.perms") + " · " + e.name, 600)
            label(dlg.body, T("perm.hint"), 12, color=th.MUTED, wraplength=550, justify="left").pack(fill="x", pady=(0, 8))
            sc = ctk.CTkScrollableFrame(dlg.body, fg_color=th.SURFACE, corner_radius=10, height=360)
            sc.pack(fill="both", expand=True)
            vars_: dict[str, tk.BooleanVar] = {}
            for perm, granted in sorted(det.runtime.items()):
                v = tk.BooleanVar(value=granted)
                vars_[perm] = v
                row = ctk.CTkFrame(sc, fg_color="transparent", corner_radius=0)
                row.pack(fill="x", pady=2, padx=6)

                def toggle(p=perm, var=v):
                    want = var.get()
                    self.bg(lambda: self.adb.grant(e.package, p, want),
                            lambda r: self._perm_done(var, want, r, p))

                switch(row, perm.replace("android.permission.", ""), v, command=toggle).pack(anchor="w")
            other = [p for p in det.requested if p not in det.runtime]
            if other:
                label(sc, T("perm.other"), 11, "bold", th.FAINT).pack(fill="x", padx=10, pady=(10, 2))
                label(sc, "\n".join(p.replace("android.permission.", "") for p in other), 11, color=th.MUTED,
                      justify="left", wraplength=520).pack(fill="x", padx=10)
            if not det.runtime:
                label(sc, T("perm.none"), 12, color=th.MUTED).pack(padx=10, pady=10)
            dlg.button(T("btn.close"), None, "primary")
            dlg.run()

        self.bg(lambda: self.adb.package_details(e.package), done)

    def _perm_done(self, var, want, res, perm):
        ok, text = res if isinstance(res, tuple) else (False, str(res))
        if ok:
            self.toast(T("msg.perm_ok", perm=perm.split(".")[-1], state=T("perm.granted") if want else T("perm.revoked")), "ok", 3)
        else:
            var.set(not want)
            self.dialog(T("dlg.error"), T("msg.perm_fail") + "\n\n" + text[-250:])

    def app_settings(self, e):
        self.bg(lambda: self.adb.open_app_settings(e.package), lambda r: self.toast(
            T("msg.settings_opened") if (isinstance(r, tuple) and r[0]) else T("msg.settings_fail"), "info", 3))

    def app_intent(self, e):
        res = dialogs.form(self, T("more.deeplink"), [
            dict(key="uri", label=T("intent.uri"), value="", placeholder="https://exemplo.com/pagina  ou  meuapp://rota"),
            dict(key="action", label=T("intent.action"), value="android.intent.action.VIEW"),
            dict(key="restrict", label=T("intent.restrict"), kind="switch", value=True),
        ], T("btn.open"), T("btn.cancel"), intro=T("intent.intro"))
        if not res or not res["uri"]:
            return
        self.bg(lambda: self.adb.start_activity(e.package, action=res["action"], uri=res["uri"], restrict_to_app=res["restrict"]),
                lambda r: self._start_done(r))

    def app_activity(self, e):
        def load():
            det = self.adb.package_details(e.package)
            acts = list(det.activities) if det else []
            ai = self.apk_info.get(e.package)
            for a in (ai.activities if ai else []):
                if a not in acts:
                    acts.append(a)
            return acts

        def done(acts):
            if isinstance(acts, Exception):
                acts = []
            fields = [dict(key="activity", label=T("act.pick"), kind="choice", choices=acts, value=acts[0])] if acts else \
                [dict(key="activity", label=T("act.type"), value="", placeholder=".MainActivity")]
            res = dialogs.form(self, T("more.activity"), fields, T("btn.open"), T("btn.cancel"), intro=T("act.intro"))
            if res and res["activity"]:
                self.bg(lambda: self.adb.start_activity(e.package, activity=res["activity"]), self._start_done)

        self.bg(load, done)

    def _start_done(self, r):
        ok, text = r if isinstance(r, tuple) else (False, str(r))
        if ok:
            self.toast(T("msg.intent_ok"), "ok", 4)
        else:
            self.dialog(T("dlg.error"), T("msg.intent_fail") + "\n\n" + text[-400:])

    def app_locale(self, e):
        res = dialogs.form(self, T("more.locale"), [
            dict(key="loc", label=T("loc.pick"), kind="choice", choices=LOCALES, value="(sistema)"),
            dict(key="other", label=T("loc.other"), value="", placeholder="pt-MZ"),
        ], T("btn.ok"), T("btn.cancel"), intro=T("loc.intro"))
        if not res:
            return
        loc = res["other"] or ("" if res["loc"] == "(sistema)" else res["loc"])
        self.bg(lambda: self.adb.set_app_locale(e.package, loc), lambda r: self._simple_result(r, "msg.locale_ok", "msg.locale_fail"))

    def app_network(self, e, enabled: bool):
        self.bg(lambda: self.adb.set_app_network(e.package, enabled),
                lambda r: self._simple_result(r, "msg.net_on" if enabled else "msg.net_off", "msg.net_fail"))

    def _simple_result(self, r, ok_key, fail_key):
        ok, text = r if isinstance(r, tuple) else (bool(r) and not isinstance(r, Exception), str(r))
        if ok:
            self.toast(T(ok_key), "ok", 4)
        else:
            self.dialog(T("dlg.error"), T(fail_key) + ("\n\n" + text[-300:] if text and text != "True" else ""))

    def app_export_apk(self, e):
        self.toast(T("msg.exporting"), "info", 30)

        def done(res):
            self.toast("")
            if isinstance(res, Exception):
                self.dialog(T("dlg.error"), T("msg.export_fail", err=str(getattr(res, "detail", res))[-300:]))
            else:
                self.saved_dialog("dlg.apk_exported", res[0])

        self.bg(lambda: self.adb.export_apks(e.package, e.name), done)

    def app_backup(self, e):
        if self.dialog(T("more.backup"), T("backup.note"), [("go", T("btn.ok"), "primary"), ("no", T("btn.cancel"), "ghost")]) != "go":
            return
        self.toast(T("msg.backing_up"), "info", 60)

        def done(res):
            self.toast("")
            if isinstance(res, Exception):
                self.dialog(T("dlg.error"), T("msg.backup_fail") + "\n\n" + str(getattr(res, "detail", res))[-300:])
            else:
                self.saved_dialog("dlg.backup_saved", res)

        self.bg(lambda: self.adb.backup_data(e.package, e.name), done)

    def app_restore(self, e):
        p = filedialog.askopenfilename(parent=self, title=T("more.restore"), filetypes=[("TAR", "*.tar")],
                                       initialdir=str(paths.app_dir(e.name)) if paths.app_dir(e.name).exists() else None)
        if not p:
            return
        if self.dialog(T("more.restore"), T("restore.confirm", name=e.name),
                       [("go", T("btn.ok"), "danger"), ("no", T("btn.cancel"), "ghost")]) != "go":
            return
        self.bg(lambda: self.adb.restore_data(e.package, p), lambda r: self._simple_result(r, "msg.restore_ok", "msg.restore_fail"))

    def app_memory(self, e):
        def done(r):
            if isinstance(r, Exception) or not r:
                self.toast(T("msg.mem_unknown"), "warn")
            else:
                self.toast(T("msg.mem_app", name=e.name, v=parsers.human_bytes(r)), "info", 8)

        self.bg(lambda: self.adb.app_memory(e.package), done)
