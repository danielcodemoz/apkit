"""Janela principal do APKit (customtkinter)."""
from __future__ import annotations

import collections
import logging
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image

from . import __version__, config as cfgmod, dialogs, icon, parsers, paths, tools
from . import theme as th
from .adbclient import Adb, LogStream, Recorder
from .axml import ApkError, ApkInfo, read_apk
from .i18n import T, set_lang, get_lang, help_items, install_error_text
from .parsers import Device, PkgInfo

log = logging.getLogger("apkit")

try:  # arrastar e largar ficheiros
    from tkinterdnd2 import DND_FILES, TkinterDnD

    HAS_DND = True
except Exception:  # pragma: no cover - biblioteca em falta
    HAS_DND = False

if HAS_DND:

    class _Root(ctk.CTk, TkinterDnD.DnDWrapper):  # type: ignore[misc]
        pass
else:

    class _Root(ctk.CTk):  # type: ignore[no-redef]
        pass


PKG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)+$")
MAX_VIEW_LINES = 2500
MAX_REPORT_LINES = 20000


def F(size: int = 14, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=th.FONT, size=size, weight=weight)


def open_path(p) -> None:
    p = str(p)
    try:
        if os.name == "nt":
            os.startfile(p)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        log.exception("open_path")


def btn(parent, text, command, style="primary", width=110, height=38, size=14):
    styles = {
        "primary": dict(fg_color=th.TEAL, hover_color=th.TEAL_HOVER, text_color="white"),
        "accent": dict(fg_color=th.YELLOW, hover_color=th.YELLOW_HOVER, text_color="#1F2937"),
        "ghost": dict(fg_color=th.TEAL_SOFT, hover_color=th.BORDER, text_color=th.TEXT),
        "danger": dict(fg_color=th.RED, hover_color=th.RED_HOVER, text_color="white"),
        "dangersoft": dict(fg_color="#3B1F25", hover_color=th.RED, text_color="#FCA5A5"),
    }[style]
    return ctk.CTkButton(parent, text=text, command=command, width=width, height=height, corner_radius=12,
                         font=F(size, "bold"), text_color_disabled="#5E7F79", **styles)


# ===========================================================================
# Cartão de uma app
# ===========================================================================
class AppCard(ctk.CTkFrame):
    def __init__(self, master, app: "App", entry: cfgmod.AppEntry):
        super().__init__(master, fg_color=th.CARD, corner_radius=18, border_width=2, border_color=th.CARD)
        self.app = app
        self.entry = entry
        self.columnconfigure(0, weight=1)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 0))
        top.columnconfigure(0, weight=1)
        self.name_lbl = ctk.CTkLabel(top, text=entry.name, font=F(19, "bold"), text_color=th.TEXT, anchor="w")
        self.name_lbl.grid(row=0, column=0, sticky="w")
        self.badge = ctk.CTkLabel(top, text="", font=F(12, "bold"), corner_radius=10, fg_color=th.TEAL_SOFT,
                                  text_color=th.TEXT, height=26)
        self.badge.grid(row=0, column=1, padx=(8, 4))
        self.rm = ctk.CTkButton(top, text="✕", width=30, height=28, corner_radius=8, fg_color="transparent",
                                hover_color=th.RED, text_color=th.MUTED, font=F(14, "bold"),
                                command=lambda: app.remove_app(entry))
        self.rm.grid(row=0, column=2)

        self.pkg_lbl = ctk.CTkLabel(self, text=entry.package, font=F(12), text_color=th.MUTED, anchor="w")
        self.pkg_lbl.grid(row=1, column=0, sticky="w", padx=16)

        info = ctk.CTkFrame(self, fg_color="transparent")
        info.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 2))
        info.columnconfigure(0, weight=1)
        self.phone_lbl = ctk.CTkLabel(info, text="", font=F(14), text_color=th.TEXT, anchor="w")
        self.phone_lbl.grid(row=0, column=0, sticky="w")
        self.apk_lbl = ctk.CTkLabel(info, text="", font=F(14), text_color=th.TEXT, anchor="w")
        self.apk_lbl.grid(row=1, column=0, sticky="w")
        self.pick = btn(info, "", lambda: app.choose_apk_for(entry), "ghost", width=120, height=30, size=12)
        self.pick.grid(row=1, column=1, sticky="e")

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=3, column=0, sticky="w", padx=16, pady=(8, 14))
        self.b_install = btn(row, "", lambda: app.install_entry(entry), "primary", width=104)
        self.b_open = btn(row, "", lambda: app.open_app(entry), "accent", width=92)
        self.b_stop = btn(row, "", lambda: app.stop_app(entry), "ghost", width=92)
        self.b_clear = btn(row, "", lambda: app.clear_app(entry), "ghost", width=124)
        self.b_remove = btn(row, "", lambda: app.uninstall_app(entry), "dangersoft", width=118)
        for b in (self.b_install, self.b_open, self.b_stop, self.b_clear, self.b_remove):
            b.pack(side="left", padx=(0, 8))

        for w in (self, top, self.name_lbl, self.pkg_lbl, info, self.phone_lbl, self.apk_lbl):
            w.bind("<Button-1>", lambda _e: app.select_app(entry.package))
        self.refresh()

    def refresh(self):
        a = self.app
        e = self.entry
        pkg = a.pkg_info.get(e.package)
        apk = a.apk_info.get(e.package)
        ready = a.device_ready
        busy = a.busy.get(e.package, "")
        self.name_lbl.configure(text=e.name)
        self.pkg_lbl.configure(text=e.package)
        self.configure(border_color=th.YELLOW if a.cfg.selected == e.package else th.CARD)

        if not ready:
            phone = T("card.phone_unknown")
        elif pkg:
            phone = T("card.phone_ver", v=pkg.version_name, c=pkg.version_code)
        else:
            phone = T("card.not_installed")
        self.phone_lbl.configure(text=phone)

        if apk:
            extra = (" · " + ", ".join(apk.abis)) if apk.abis else ""
            self.apk_lbl.configure(text=T("card.apk_ver", v=apk.version_name or "?", c=apk.version_code) + extra)
        elif e.apk and not os.path.isfile(e.apk):
            self.apk_lbl.configure(text=T("card.apk_missing"))
        elif e.apk:
            self.apk_lbl.configure(text=T("card.apk_unreadable"))
        else:
            self.apk_lbl.configure(text=T("card.apk_none"))

        if busy:
            txt, col = busy, th.AMBER
        elif not ready:
            txt, col = T("badge.offline"), th.TEAL_SOFT
        elif not pkg:
            txt, col = T("badge.not_installed"), th.TEAL_SOFT
        elif apk and apk.version_code > pkg.version_code:
            txt, col = T("badge.update"), th.AMBER
        elif apk and apk.version_code == pkg.version_code:
            txt, col = T("badge.same"), th.GREEN
        elif apk and apk.version_code < pkg.version_code:
            txt, col = T("badge.newer_on_phone"), th.AMBER
        else:
            txt, col = T("badge.installed"), th.GREEN
        self.badge.configure(text="  %s  " % txt, fg_color=col)

        self.pick.configure(text=T("btn.choose_apk"))
        self.b_install.configure(text=T("btn.install"))
        self.b_open.configure(text=T("btn.open"))
        self.b_stop.configure(text=T("btn.stop"))
        self.b_clear.configure(text=T("btn.clear_data"))
        self.b_remove.configure(text=T("btn.uninstall"))

        can_apk = bool(e.apk and os.path.isfile(e.apk))
        free = not busy
        inst_ok = ready and bool(pkg) and free
        self._set_enabled(self.b_install, ready and can_apk and free, th.TEAL, "white")
        self._set_enabled(self.b_open, inst_ok, th.YELLOW, "#1F2937")
        self._set_enabled(self.b_stop, inst_ok, th.TEAL_SOFT, th.TEXT)
        self._set_enabled(self.b_clear, inst_ok, th.TEAL_SOFT, th.TEXT)
        self._set_enabled(self.b_remove, inst_ok, "#3B1F25", "#FCA5A5")

    @staticmethod
    def _set_enabled(b, enabled: bool, fg: str, text_color: str):
        if enabled:
            b.configure(state="normal", fg_color=fg, text_color=text_color)
        else:
            b.configure(state="disabled", fg_color="#14272A", text_color_disabled="#4F6F69")


# ===========================================================================
# Janela principal
# ===========================================================================
class App(_Root):
    def __init__(self):
        super().__init__()
        self.cfg = cfgmod.load_config()
        set_lang(self.cfg.lang)
        self.adb = Adb()
        self._ui_q: queue.Queue = queue.Queue()
        self._log_q: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._wake = threading.Event()

        # estado do telemóvel
        self.device: Device | None = None
        self.adb_error = ""
        self.dev_info: dict = {}
        self.device_ready = False
        self.pkg_info: dict = {}
        self.apk_info: dict = {}
        self.busy: dict[str, str] = {}
        self._versions_due = 0.0

        # logcat
        self.logstream: LogStream | None = None
        self.pids: set[int] = set()
        self.log_lines: list[str] = []
        self.pending: list[tuple[str, str]] = []  # (tipo, texto) enquanto em pausa
        self.paused = False
        self.counts = {"crash": 0, "error": 0, "warn": 0}
        self._recent_fatal: dict[int, str] = {}
        self._view_lines = 0

        # espelho / gravação
        self.mirror_proc: subprocess.Popen | None = None
        self.mirror_started = 0.0
        self.mirror_out: collections.deque = collections.deque(maxlen=40)
        self.recorder: Recorder | None = None
        self._rec_finishing = False
        self._thumb = None
        self._drop_queue: list[str] = []
        self._i18n: list[tuple] = []
        self._toast_job = None
        self.cards: dict[str, AppCard] = {}
        self._status_sig = None
        self._ndev = 0
        self._dnd = False
        self._log_gone = False
        self._log_started = 0.0

        self._setup_window()
        self._build()
        self._load_apk_infos()
        self.select_app(self.cfg.selected or (self.cfg.apps[0].package if self.cfg.apps else ""), save=False)
        self._apply_lang()
        self._setup_dnd()

        threading.Thread(target=self._monitor_loop, daemon=True).start()
        threading.Thread(target=self._pid_loop, daemon=True).start()
        self.after(50, self._pump)
        self.after(500, self._tick)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------ janela
    def _setup_window(self):
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.title("APKit")
        self.configure(fg_color=th.BG)
        w = min(1260, max(1000, self.winfo_screenwidth() - 40))
        h = min(800, max(620, self.winfo_screenheight() - 100))
        self.geometry("%dx%d+%d+%d" % (w, h, max((self.winfo_screenwidth() - w) // 2, 0), 10))
        self.minsize(1000, 600)
        try:
            ico = icon.save_ico(paths.appdata() / "apkit.ico")
            from PIL import ImageTk

            self._icon_ph = ImageTk.PhotoImage(icon.make_icon(64))
            self.iconphoto(True, self._icon_ph)
            if os.name == "nt":
                self.after(250, lambda: self.iconbitmap(str(ico)))
        except Exception:
            log.exception("icon")

    # ------------------------------------------------------------------ helpers
    def post(self, fn):
        self._ui_q.put(fn)

    def bg(self, fn, done=None):
        def run():
            try:
                res = fn()
            except Exception as e:  # nunca deixar uma thread morrer em silêncio
                log.exception("bg")
                res = e
            if done:
                self.post(lambda: done(res))

        threading.Thread(target=run, daemon=True).start()

    def reg(self, widget, key, attr="text", **fmt):
        self._i18n.append((widget, key, attr, fmt))
        return widget

    def toast(self, text: str, kind: str = "info", seconds: float = 6.0):
        col = {"info": th.TEXT, "ok": "#86EFAC", "err": th.ERR_TEXT, "warn": th.WARN_TEXT}[kind]
        self.msg.configure(text=text, text_color=col)
        if self._toast_job:
            self.after_cancel(self._toast_job)
        self._toast_job = self.after(int(seconds * 1000), lambda: self.msg.configure(text=""))

    def dialog(self, title, msg, buttons=None):
        return dialogs.ask(self, title, msg, buttons or [("ok", T("btn.ok"), "primary")])

    # ------------------------------------------------------------------ construção
    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        # ---- barra de estado
        self.bar = ctk.CTkFrame(self, fg_color=th.RED, corner_radius=20, height=84)
        self.bar.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        self.bar.columnconfigure(1, weight=1)
        self.dot = ctk.CTkLabel(self.bar, text="●", font=F(30), text_color="white", width=48)
        self.dot.grid(row=0, column=0, rowspan=2, padx=(18, 4), pady=12)
        self.status_title = ctk.CTkLabel(self.bar, text="", font=F(22, "bold"), text_color="white", anchor="w")
        self.status_title.grid(row=0, column=1, sticky="sw", pady=(12, 0))
        self.status_hint = ctk.CTkLabel(self.bar, text="", font=F(13), text_color="#F1F5F9", anchor="w",
                                        justify="left", wraplength=560)
        self.status_hint.grid(row=1, column=1, sticky="nw", pady=(0, 12))
        right = ctk.CTkFrame(self.bar, fg_color="transparent")
        right.grid(row=0, column=2, rowspan=2, padx=16)
        self.mirror_btn = btn(right, "", self.toggle_mirror, "accent", width=150, height=44, size=15)
        self.mirror_btn.pack(side="left", padx=(0, 10))
        self.lang_seg = ctk.CTkSegmentedButton(right, values=["PT", "EN"], command=self._on_lang, height=36,
                                               font=F(13, "bold"), selected_color=th.TEAL,
                                               selected_hover_color=th.TEAL_HOVER, unselected_color="#0B1716",
                                               unselected_hover_color=th.BORDER, text_color="white",
                                               fg_color="#0B1716")
        self.lang_seg.pack(side="left", padx=(0, 10))
        self.help_btn = btn(right, "", self.show_help, "ghost", width=90, height=44, size=14)
        self.help_btn.pack(side="left")

        # ---- opções do espelho
        opt = ctk.CTkFrame(self, fg_color="transparent")
        opt.grid(row=1, column=0, sticky="ew", padx=24)
        self.reg(ctk.CTkLabel(opt, text="", font=F(13, "bold"), text_color=th.MUTED), "mirror.options").pack(
            side="left", padx=(0, 14))
        self.mv_small = tk.BooleanVar(value=self.cfg.mirror_small)
        self.mv_awake = tk.BooleanVar(value=self.cfg.mirror_awake)
        self.mv_off = tk.BooleanVar(value=self.cfg.mirror_screen_off)
        for var, key in ((self.mv_small, "mirror.small"), (self.mv_awake, "mirror.awake"), (self.mv_off, "mirror.off")):
            cb = ctk.CTkCheckBox(opt, text="", variable=var, font=F(13), text_color=th.TEXT, fg_color=th.TEAL,
                                 hover_color=th.TEAL_HOVER, border_color=th.MUTED, checkbox_width=20,
                                 checkbox_height=20, command=self._save_opts)
            self.reg(cb, key).pack(side="left", padx=(0, 18))

        # ---- zona principal
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=2, column=0, sticky="nsew", padx=18, pady=(6, 4))
        main.columnconfigure(0, weight=11, uniform="c")
        main.columnconfigure(1, weight=8, uniform="c")
        main.rowconfigure(0, weight=1)
        self._build_left(main)
        self._build_right(main)
        self._build_bottom()

    def _build_left(self, main):
        left = ctk.CTkFrame(main, fg_color=th.SURFACE, corner_radius=22)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(2, weight=1)
        head = ctk.CTkFrame(left, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        head.columnconfigure(0, weight=1)
        self.reg(ctk.CTkLabel(head, text="", font=F(20, "bold"), text_color=th.TEXT, anchor="w"), "apps.title").grid(
            row=0, column=0, sticky="w")
        self.reg(btn(head, "", self.add_app, "ghost", width=130, height=34, size=13), "btn.add_app").grid(
            row=0, column=1, padx=4)
        self.reg(btn(head, "", self.pick_apks, "primary", width=140, height=34, size=13), "btn.pick_apk").grid(
            row=0, column=2, padx=4)
        self.reg(btn(head, "", self.refresh_now, "ghost", width=100, height=34, size=13), "btn.refresh").grid(
            row=0, column=3, padx=(4, 0))

        self.drop = ctk.CTkFrame(left, fg_color="#0F2420", corner_radius=14, border_width=2, border_color=th.TEAL)
        self.drop.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        self.drop.columnconfigure(0, weight=1)
        self.drop_lbl = ctk.CTkLabel(self.drop, text="", font=F(14, "bold"), text_color=th.YELLOW)
        self.drop_lbl.grid(row=0, column=0, pady=(10, 0))
        self.reg(self.drop_lbl, "drop.hint")
        self.drop_sub = ctk.CTkLabel(self.drop, text="", font=F(12), text_color=th.MUTED)
        self.drop_sub.grid(row=1, column=0, pady=(0, 6))
        self.reg(self.drop_sub, "drop.sub")
        self.dg_var = tk.BooleanVar(value=self.cfg.allow_downgrade)
        self.dg = ctk.CTkCheckBox(self.drop, text="", variable=self.dg_var, font=F(13), text_color=th.TEXT,
                                  fg_color=th.TEAL, hover_color=th.TEAL_HOVER, border_color=th.MUTED,
                                  checkbox_width=20, checkbox_height=20, command=self._save_opts)
        self.reg(self.dg, "opt.downgrade").grid(row=2, column=0, pady=(0, 10))

        self.cards_frame = ctk.CTkScrollableFrame(left, fg_color="transparent", corner_radius=0)
        self.cards_frame.grid(row=2, column=0, sticky="nsew", padx=6, pady=(0, 10))
        self.cards_frame.columnconfigure(0, weight=1)

    def _build_right(self, main):
        right = ctk.CTkFrame(main, fg_color=th.SURFACE, corner_radius=22)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        self.tab_seg = ctk.CTkSegmentedButton(right, values=["Erros", "Lista"], command=self._on_tab, height=38,
                                              font=F(14, "bold"), selected_color=th.TEAL,
                                              selected_hover_color=th.TEAL_HOVER, unselected_color=th.CARD,
                                              unselected_hover_color=th.BORDER, fg_color=th.CARD)
        self.tab_seg.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        self.tab_idx = 0

        # --- erros
        self.err_frame = ctk.CTkFrame(right, fg_color="transparent")
        self.err_frame.grid(row=1, column=0, sticky="nsew")
        self.err_frame.columnconfigure(0, weight=1)
        self.err_frame.rowconfigure(1, weight=1)
        eh = ctk.CTkFrame(self.err_frame, fg_color="transparent")
        eh.grid(row=0, column=0, sticky="ew", padx=16)
        eh.columnconfigure(0, weight=1)
        self.err_title = ctk.CTkLabel(eh, text="", font=F(16, "bold"), text_color=th.TEXT, anchor="w")
        self.err_title.grid(row=0, column=0, sticky="w")
        self.err_counts = ctk.CTkLabel(eh, text="", font=F(13, "bold"), text_color=th.MUTED, anchor="e")
        self.err_counts.grid(row=0, column=1, sticky="e")
        box_wrap = ctk.CTkFrame(self.err_frame, fg_color="#08110F", corner_radius=14)
        box_wrap.grid(row=1, column=0, sticky="nsew", padx=16, pady=8)
        box_wrap.columnconfigure(0, weight=1)
        box_wrap.rowconfigure(0, weight=1)
        mono = ctk.CTkFont(family="Consolas" if os.name == "nt" else "DejaVu Sans Mono", size=12)
        self.log_box = ctk.CTkTextbox(box_wrap, fg_color="#08110F", text_color="#D1E7E3", font=mono, wrap="word",
                                      corner_radius=14, activate_scrollbars=True)
        self.log_box.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
        tb = self.log_box._textbox
        tb.tag_config("crash", background=th.CRASH_BG, foreground="#FFFFFF")
        tb.tag_config("error", foreground=th.ERR_TEXT)
        tb.tag_config("warn", foreground=th.WARN_TEXT)
        tb.tag_config("sys", foreground=th.MUTED)
        self.log_box.configure(state="disabled")
        self.empty_lbl = ctk.CTkLabel(box_wrap, text="", font=F(14), text_color=th.MUTED, justify="center",
                                      fg_color="#08110F")
        self.empty_lbl.place(relx=0.5, rely=0.5, anchor="center")
        eb = ctk.CTkFrame(self.err_frame, fg_color="transparent")
        eb.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 14))
        self.reg(btn(eb, "", self.clear_log, "ghost", width=96, height=36, size=13), "btn.clear").pack(side="left")
        self.pause_btn = btn(eb, "", self.toggle_pause, "ghost", width=110, height=36, size=13)
        self.pause_btn.pack(side="left", padx=8)
        self.reg(btn(eb, "", self.save_report, "accent", width=150, height=36, size=13), "btn.save_report").pack(
            side="left")
        self.warn_var = tk.BooleanVar(value=self.cfg.include_warnings)
        self.reg(ctk.CTkCheckBox(eb, text="", variable=self.warn_var, font=F(13), text_color=th.TEXT,
                                 fg_color=th.TEAL, hover_color=th.TEAL_HOVER, border_color=th.MUTED,
                                 checkbox_width=20, checkbox_height=20, command=self._save_opts),
                 "opt.warnings").pack(side="right")

        # --- lista de verificação
        self.chk_frame = ctk.CTkFrame(right, fg_color="transparent")
        self.chk_frame.columnconfigure(0, weight=1)
        self.chk_frame.rowconfigure(2, weight=1)
        self.chk_title = ctk.CTkLabel(self.chk_frame, text="", font=F(16, "bold"), text_color=th.TEXT, anchor="w")
        self.chk_title.grid(row=0, column=0, sticky="ew", padx=16)
        pb = ctk.CTkFrame(self.chk_frame, fg_color="transparent")
        pb.grid(row=1, column=0, sticky="ew", padx=16, pady=(6, 6))
        pb.columnconfigure(0, weight=1)
        self.chk_prog = ctk.CTkProgressBar(pb, height=12, corner_radius=6, progress_color=th.YELLOW,
                                           fg_color=th.CARD)
        self.chk_prog.grid(row=0, column=0, sticky="ew")
        self.chk_count = ctk.CTkLabel(pb, text="", font=F(13, "bold"), text_color=th.YELLOW)
        self.chk_count.grid(row=0, column=1, padx=(10, 0))
        self.chk_list = ctk.CTkScrollableFrame(self.chk_frame, fg_color=th.CARD, corner_radius=14)
        self.chk_list.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 8))
        add = ctk.CTkFrame(self.chk_frame, fg_color="transparent")
        add.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 14))
        add.columnconfigure(0, weight=1)
        self.chk_entry = ctk.CTkEntry(add, height=36, corner_radius=10, font=F(13), fg_color=th.CARD,
                                      border_color=th.BORDER)
        self.chk_entry.grid(row=0, column=0, sticky="ew")
        self.chk_entry.bind("<Return>", lambda _e: self.add_check_item())
        self.reg(btn(add, "", self.add_check_item, "ghost", width=110, height=36, size=13), "btn.add_item").grid(
            row=0, column=1, padx=(8, 0))
        self.chk_vars: dict[str, tk.BooleanVar] = {}
        self.chk_data = {"done": {}, "custom": []}
        self.chk_key = ("", "")

    def _build_bottom(self):
        bot = ctk.CTkFrame(self, fg_color=th.SURFACE, corner_radius=20, height=88)
        bot.grid(row=3, column=0, sticky="ew", padx=18, pady=(4, 16))
        bot.columnconfigure(4, weight=1)
        self.shot_btn = btn(bot, "", self.take_screenshot, "primary", width=190, height=48, size=15)
        self.shot_btn.grid(row=0, column=0, padx=(16, 8), pady=14)
        self.rec_btn = btn(bot, "", self.toggle_record, "primary", width=210, height=48, size=15)
        self.rec_btn.grid(row=0, column=1, padx=8)
        self.reg(btn(bot, "", lambda: open_path(paths.capturas()), "ghost", width=130, height=36, size=12),
                 "btn.open_shots").grid(row=0, column=2, padx=(8, 4))
        self.reg(btn(bot, "", lambda: open_path(paths.videos()), "ghost", width=120, height=36, size=12),
                 "btn.open_videos").grid(row=0, column=3, padx=4)
        self.msg = ctk.CTkLabel(bot, text="", font=F(13, "bold"), text_color=th.TEXT, anchor="w", justify="left",
                                wraplength=420)
        self.msg.grid(row=0, column=4, sticky="ew", padx=14)
        self.thumb = ctk.CTkLabel(bot, text="", width=120, height=60, fg_color="transparent")
        self.thumb.grid(row=0, column=5, padx=(0, 16), pady=8)
        self.thumb.bind("<Button-1>", lambda _e: open_path(paths.capturas()))

    # ------------------------------------------------------------------ idioma
    def _on_lang(self, value: str):
        self.cfg.lang = value.lower()
        set_lang(self.cfg.lang)
        cfgmod.save_config(self.cfg)
        self._apply_lang()

    def _apply_lang(self):
        self.lang_seg.set(get_lang().upper())
        for w, key, attr, fmt in self._i18n:
            try:
                w.configure(**{attr: T(key, **fmt)})
            except Exception:
                pass
        self.help_btn.configure(text=T("btn.help"))
        vals = [T("tab.errors"), T("tab.checklist")]
        self.tab_seg.configure(values=vals)
        self.tab_seg.set(vals[self.tab_idx])
        self.pause_btn.configure(text=T("btn.resume") if self.paused else T("btn.pause"))
        self._render_status()
        self._render_rec()
        self._render_cards()
        self._render_err_title()
        self._render_checklist(force=True)

    def _save_opts(self):
        c = self.cfg
        c.mirror_small, c.mirror_awake, c.mirror_screen_off = self.mv_small.get(), self.mv_awake.get(), self.mv_off.get()
        c.allow_downgrade = bool(self.dg_var.get())
        c.include_warnings = self.warn_var.get()
        cfgmod.save_config(c)

    # ------------------------------------------------------------------ arrastar e largar
    def _setup_dnd(self):
        self._dnd = False
        if not HAS_DND:
            return
        try:
            self.TkdndVersion = TkinterDnD._require(self)
            self._dnd = True
            self._dnd_register(self)
        except Exception:
            log.exception("dnd")
            self._dnd = False

    def _dnd_register(self, w):
        if not self._dnd:
            return
        name = type(w).__name__
        if not any(s in name for s in ("Textbox", "Entry", "Segmented", "Button", "CheckBox")):
            try:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass
        for c in w.winfo_children():
            self._dnd_register(c)

    def _on_drop(self, event):
        try:
            files = list(self.tk.splitlist(event.data))
        except Exception:
            files = [event.data]
        self.handle_files(files)
        return getattr(event, "action", None)

    def handle_files(self, files: list[str]):
        apks = [f for f in files if f.lower().endswith(".apk")]
        if not apks:
            self.toast(T("drop.not_apk"), "warn")
            return
        self._drop_queue.extend(apks)
        if "__drop" not in self.busy:
            self._next_drop()

    def _next_drop(self):
        if not self._drop_queue:
            self.busy.pop("__drop", None)
            return
        self.busy["__drop"] = "x"
        self.install_apk(self._drop_queue.pop(0), then=self._next_drop)

    # ------------------------------------------------------------------ cartões
    def _render_cards(self):
        for w in self.cards_frame.winfo_children():
            w.destroy()
        self.cards.clear()
        if not self.cfg.apps:
            ctk.CTkLabel(self.cards_frame, text=T("apps.empty"), font=F(14), text_color=th.MUTED).grid(
                row=0, column=0, pady=30)
        for i, e in enumerate(self.cfg.apps):
            c = AppCard(self.cards_frame, self, e)
            c.grid(row=i, column=0, sticky="ew", padx=6, pady=6)
            self.cards[e.package] = c
        self._dnd_register(self.cards_frame)

    def _refresh_cards(self):
        for c in self.cards.values():
            c.refresh()

    def _load_apk_infos(self):
        for e in self.cfg.apps:
            self._load_apk_info(e)

    def _load_apk_info(self, e: cfgmod.AppEntry):
        info = None
        if e.apk and os.path.isfile(e.apk):
            try:
                info = read_apk(e.apk)
            except ApkError:
                info = None
        self.apk_info[e.package] = info

    def select_app(self, package: str, save: bool = True):
        if not package:
            return
        changed = package != self.cfg.selected
        self.cfg.selected = package
        if save:
            cfgmod.save_config(self.cfg)
        if changed:
            self._clear_log_data()
            self.pids = set()
            self._wake.set()
        self._refresh_cards()
        self._render_err_title()
        self._render_checklist()

    def selected_entry(self):
        return self.cfg.find(self.cfg.selected)

    # ------------------------------------------------------------------ gestão da lista
    def _initial_dir(self):
        return str(paths.apk_teste()) if paths.apk_teste().exists() else None

    def add_app(self):
        def browse(entries):
            p = filedialog.askopenfilename(parent=self, title=T("dlg.pick_apk"), filetypes=[("APK", "*.apk")],
                                           initialdir=self._initial_dir())
            if not p:
                return
            entries["apk"].delete(0, "end")
            entries["apk"].insert(0, p)
            try:
                info = read_apk(p)
                entries["package"].delete(0, "end")
                entries["package"].insert(0, info.package)
                if not entries["name"].get().strip():
                    entries["name"].insert(0, info.label or info.package.split(".")[-1].title())
            except ApkError:
                pass

        res = dialogs.form(
            self, T("dlg.add_app"),
            [("name", T("field.name"), ""), ("package", T("field.package"), ""), ("apk", T("field.apk"), "")],
            T("btn.add"), T("btn.cancel"), browse=browse, browse_text=T("btn.browse"))
        if not res:
            return
        if not PKG_RE.match(res["package"]):
            self.dialog(T("dlg.error"), T("dlg.bad_package"))
            return
        if self.cfg.find(res["package"]):
            self.dialog(T("dlg.error"), T("dlg.dup_package"))
            return
        self._add_entry(cfgmod.AppEntry(res["name"] or res["package"].split(".")[-1], res["package"], res["apk"]))

    def _add_entry(self, e: cfgmod.AppEntry):
        self.cfg.apps.append(e)
        cfgmod.save_config(self.cfg)
        self._load_apk_info(e)
        self._render_cards()
        self.select_app(e.package)
        self._versions_due = 0
        self._wake.set()

    def remove_app(self, e: cfgmod.AppEntry):
        if self.dialog(T("dlg.remove_title"), T("dlg.remove_msg", name=e.name),
                       [("yes", T("btn.remove"), "danger"), ("no", T("btn.cancel"), "ghost")]) != "yes":
            return
        self.cfg.apps = [a for a in self.cfg.apps if a.package != e.package]
        if self.cfg.selected == e.package:
            self.cfg.selected = self.cfg.apps[0].package if self.cfg.apps else ""
            self._clear_log_data()
        cfgmod.save_config(self.cfg)
        self._render_cards()
        self._render_err_title()
        self._render_checklist()

    def choose_apk_for(self, e: cfgmod.AppEntry):
        p = filedialog.askopenfilename(parent=self, title=T("dlg.pick_apk"), filetypes=[("APK", "*.apk")],
                                       initialdir=self._initial_dir())
        if not p:
            return
        try:
            info = read_apk(p)
        except ApkError as ex:
            self.dialog(T("dlg.error"), T("dlg.bad_apk", err=str(ex)))
            return
        if info.package != e.package:
            self.dialog(T("dlg.error"), T("dlg.wrong_pkg", got=info.package, want=e.package))
            return
        e.apk = p
        self.apk_info[e.package] = info
        cfgmod.save_config(self.cfg)
        self._refresh_cards()

    def pick_apks(self):
        ps = filedialog.askopenfilenames(parent=self, title=T("dlg.pick_apk"), filetypes=[("APK", "*.apk")],
                                         initialdir=self._initial_dir())
        if ps:
            self.handle_files(list(ps))

    def refresh_now(self):
        self.toast(T("msg.refreshing"), "info", 2)
        for e in self.cfg.apps:
            self._load_apk_info(e)
        self._versions_due = 0
        self._wake.set()

    # ------------------------------------------------------------------ monitor do telemóvel
    def _monitor_loop(self):
        while not self._stop.is_set():
            try:
                self._poll_once()
            except Exception:
                log.exception("monitor")
            self._wake.wait(2.0)
            self._wake.clear()

    def _poll_once(self):
        devices, err = self.adb.devices()
        dev = parsers.pick_device(devices)
        info = None
        self.adb.serial = dev.serial if dev else None
        if dev and dev.ready and not (self.dev_info.get("serial") == dev.serial and self.dev_info.get("name")):
            info = self.adb.device_info(dev.model)
            info["serial"] = dev.serial
        versions = None
        now = time.time()
        if dev and dev.ready and now >= self._versions_due:
            self._versions_due = now + 10
            versions = {e.package: self.adb.package_info(e.package) for e in list(self.cfg.apps)}
        self.post(lambda: self._on_poll(dev, len(devices), err, info, versions))

    def _on_poll(self, dev, ndev, err, info, versions):
        self.device, self.adb_error, self._ndev = dev, err, ndev
        self.device_ready = bool(dev and dev.ready)
        if info:
            self.dev_info = info
        if versions is not None:
            self.pkg_info.update(versions)
        sig = (err, dev.serial if dev else "", dev.state if dev else "", self.dev_info.get("name"), ndev)
        if sig != self._status_sig or versions is not None:
            self._render_status()
            self._refresh_cards()
            self._render_checklist()
        self._ensure_logcat()

    def _pid_loop(self):
        while not self._stop.is_set():
            e = self.selected_entry()
            if e and self.device_ready:
                try:
                    p = self.adb.pids(e.package)
                    if p:
                        self.pids.update(p)
                except Exception:
                    pass
            self._stop.wait(1.2)

    # ------------------------------------------------------------------ barra de estado
    def _render_status(self):
        d, err = self.device, self.adb_error
        self._status_sig = (err, d.serial if d else "", d.state if d else "", self.dev_info.get("name"), self._ndev)
        if err == "missing":
            col, title, hint = th.RED, T("st.adb_missing"), T("st.adb_missing_hint")
        elif err == "timeout":
            col, title, hint = th.AMBER, T("st.adb_timeout"), T("st.adb_timeout_hint")
        elif not d:
            col, title, hint = th.RED, T("st.none"), T("st.none_hint")
        elif d.state == "unauthorized":
            col, title, hint = th.AMBER, T("st.unauthorized"), T("st.unauthorized_hint")
        elif d.state == "offline":
            col, title, hint = th.AMBER, T("st.offline"), T("st.offline_hint")
        elif not d.ready:
            col, title, hint = th.AMBER, T("st.other", state=d.state), T("st.other_hint")
        else:
            name = self.dev_info.get("name") or d.model or "Android"
            col, title = th.GREEN, T("st.connected", name=name)
            bits = []
            if self.dev_info.get("android"):
                bits.append("Android %s" % self.dev_info["android"])
            if self.dev_info.get("abi"):
                bits.append(self.dev_info["abi"])
            bits.append(d.serial)
            hint = " · ".join(bits)
        self.bar.configure(fg_color=col)
        self.status_title.configure(text=title)
        self.status_hint.configure(text=hint)
        self._render_mirror_btn()

    def _render_mirror_btn(self):
        running = bool(self.mirror_proc and self.mirror_proc.poll() is None)
        self.mirror_btn.configure(text=T("btn.mirror_close") if running else T("btn.mirror"))

    # ------------------------------------------------------------------ espelho (scrcpy)
    def toggle_mirror(self):
        if self.mirror_proc and self.mirror_proc.poll() is None:
            self.mirror_proc.terminate()
            return
        if not self.device_ready:
            self.dialog(T("st.none"), T("msg.need_phone"))
            return
        scr = tools.find_tool("scrcpy", refresh=True)
        if not scr:
            self.dialog(T("dlg.error"), T("msg.scrcpy_missing"))
            return
        cmd = [scr, "-s", self.device.serial, "--window-title", "APKit - " + (self.dev_info.get("name") or "Android")]
        if self.mv_small.get():
            cmd += ["--max-size", "1024"]
        if self.mv_awake.get():
            cmd += ["--stay-awake"]
        if self.mv_off.get():
            cmd += ["--turn-screen-off"]
        env = {"ADB": self.adb.path} if self.adb.path else None
        try:
            self.mirror_out.clear()
            self.mirror_proc = tools.popen(cmd, env=env)
            self.mirror_started = time.time()
            threading.Thread(target=self._drain_mirror, args=(self.mirror_proc,), daemon=True).start()
        except Exception as ex:
            self.dialog(T("dlg.error"), str(ex))
        self._render_mirror_btn()

    def _drain_mirror(self, proc):
        try:
            for raw in iter(proc.stdout.readline, b""):
                self.mirror_out.append(raw.decode("utf-8", "replace").rstrip())
        except Exception:
            pass

    def _check_mirror(self):
        p = self.mirror_proc
        if p and p.poll() is not None:
            self.mirror_proc = None
            if p.returncode not in (0, -15) and time.time() - self.mirror_started < 8:
                tail = "\n".join(list(self.mirror_out)[-8:])
                self.dialog(T("dlg.mirror_failed"), T("msg.mirror_failed", out=tail or "-"))
            self._render_mirror_btn()

    # ------------------------------------------------------------------ acções nas apps
    def _need_device(self) -> bool:
        if not self.device_ready:
            self.toast(T("msg.need_phone"), "err")
            return False
        return True

    def _set_busy(self, pkg: str, text: str = ""):
        if text:
            self.busy[pkg] = text
        else:
            self.busy.pop(pkg, None)
        self._refresh_cards()

    def _after_action(self):
        self._versions_due = 0
        self._wake.set()

    def install_entry(self, e: cfgmod.AppEntry):
        if e.apk:
            self.install_apk(e.apk)

    def install_apk(self, path: str, then=None, downgrade=None, uninstall_first: bool = False):
        """Instala um .apk (lê o pacote do próprio ficheiro)."""
        then = then or (lambda: None)
        if not self._need_device():
            return then()
        try:
            info = read_apk(path)
        except ApkError as ex:
            self.dialog(T("dlg.error"), T("dlg.bad_apk", err=str(ex)))
            return then()
        e = self.cfg.find(info.package)
        if e is None:
            e = cfgmod.AppEntry(info.label or info.package.split(".")[-1].title(), info.package, path)
            self._add_entry(e)
        elif e.apk != path:
            e.apk = path
            cfgmod.save_config(self.cfg)
        self.apk_info[info.package] = info
        dg = bool(self.dg_var.get()) if downgrade is None else downgrade
        self._set_busy(info.package, T("busy.installing"))

        def work():
            if uninstall_first:
                self.adb.uninstall(info.package)
            return self.adb.install(path, dg)

        def done(res):
            self._set_busy(info.package)
            if isinstance(res, Exception):
                self.dialog(T("dlg.error"), str(res))
                return then()
            if res.ok:
                self.toast(T("msg.installed", name=e.name, v=info.version_text), "ok")
                self._after_action()
                self.select_app(info.package)
                return then()
            self._install_failed(info, path, res, dg, then)

        self.bg(work, done)

    def _install_failed(self, info, path, res, dg, then):
        code = res.code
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
        else:
            msg = install_error_text(code)
            if not msg:
                msg = T("err.generic", raw=res.raw[-400:] or "-")
            self.dialog(T("dlg.install_failed"), msg + "\n\n(" + (code or "?") + ")")
        then()

    def _run_action(self, e, busy_key, work, ok_key, fail_key):
        if not self._need_device():
            return
        self._set_busy(e.package, T(busy_key))

        def done(res):
            self._set_busy(e.package)
            ok, text = res if isinstance(res, tuple) else (False, str(res))
            if ok:
                self.toast(T(ok_key, name=e.name), "ok")
            else:
                self.dialog(T("dlg.error"), T(fail_key, name=e.name) + "\n\n" + text[-300:])
            self._after_action()

        self.bg(work, done)

    def open_app(self, e):
        self.select_app(e.package)
        self._run_action(e, "busy.opening", lambda: self.adb.launch(e.package), "msg.opened", "msg.open_failed")

    def stop_app(self, e):
        self._run_action(e, "busy.stopping", lambda: (self.adb.force_stop(e.package), ""), "msg.stopped",
                         "msg.stop_failed")

    def clear_app(self, e):
        if self.dialog(T("dlg.clear_title"), T("dlg.clear_msg", name=e.name),
                       [("yes", T("btn.clear_data"), "danger"), ("no", T("btn.cancel"), "ghost")]) != "yes":
            return
        self._run_action(e, "busy.clearing", lambda: self.adb.clear_data(e.package), "msg.cleared", "msg.clear_failed")

    def uninstall_app(self, e):
        if self.dialog(T("dlg.uninstall_title"), T("dlg.uninstall_msg", name=e.name),
                       [("yes", T("btn.uninstall"), "danger"), ("no", T("btn.cancel"), "ghost")]) != "yes":
            return
        self._run_action(e, "busy.uninstalling", lambda: self.adb.uninstall(e.package), "msg.uninstalled",
                         "msg.uninstall_failed")

    # ------------------------------------------------------------------ logcat
    def _ensure_logcat(self):
        s = self.logstream
        if self.device_ready:
            if s is None or not s.alive or s.serial != self.adb.serial:
                if s:
                    s.stop()
                if time.time() - self._log_started < 3:  # não reiniciar em ciclo apertado
                    return
                self._log_started = time.time()
                self.logstream = LogStream(self.adb, self._log_q)
        elif s:
            s.stop()
            self.logstream = None

    def _render_err_title(self):
        e = self.selected_entry()
        self.err_title.configure(text=T("log.title", name=e.name) if e else T("log.title_all"))
        self.err_counts.configure(
            text=T("log.counts", c=self.counts["crash"], e=self.counts["error"]),
            text_color=th.ERR_TEXT if self.counts["crash"] else th.MUTED)
        if self._view_lines or self.pending:
            self.empty_lbl.place_forget()
        else:
            self.empty_lbl.configure(text=T("log.empty") if self.device_ready else T("log.no_phone"))
            self.empty_lbl.place(relx=0.5, rely=0.5, anchor="center")

    def _drain_log(self) -> bool:
        e = self.selected_entry()
        pkg = e.package if e else ""
        added = False
        for _ in range(400):
            try:
                stream, line = self._log_q.get_nowait()
            except queue.Empty:
                break
            if stream is not self.logstream:
                continue
            if line is None:  # logcat terminou: telemóvel desligado?
                self.logstream = None
                self._wake.set()
                if not self._log_gone:
                    self._log_gone = True
                    self._append_view("sys", "— " + T("log.disconnected"))
                    added = True
                continue
            self._log_gone = False
            ll = parsers.parse_logcat_line(line)
            if not ll:
                continue
            if pkg and ll.level == "E":  # aprender o pid do app a partir de "Process: pacote, PID: 123"
                m = re.search(r"Process:\s*%s.*PID:\s*(\d+)" % re.escape(pkg), ll.msg)
                if m:
                    pid = int(m.group(1))
                    self.pids.add(pid)
                    hdr = self._recent_fatal.pop(pid, None)
                    if hdr:
                        self._accept("crash", hdr)
            if ll.level == "E" and "FATAL EXCEPTION" in ll.msg:
                self._recent_fatal[ll.pid] = ll.raw
                if len(self._recent_fatal) > 20:
                    self._recent_fatal.pop(next(iter(self._recent_fatal)))
            kind = parsers.classify_log_line(ll, self.pids, pkg, self.warn_var.get())
            if kind:
                self._accept(kind, ll.raw)
                added = True
        return added

    def _accept(self, kind: str, raw: str):
        self.log_lines.append(raw)
        if len(self.log_lines) > MAX_REPORT_LINES:
            del self.log_lines[:2000]
        if kind == "crash" and "FATAL EXCEPTION" in raw:
            self.counts["crash"] += 1
        elif kind == "error":
            self.counts["error"] += 1
        elif kind == "warn":
            self.counts["warn"] += 1
        ll = parsers.parse_logcat_line(raw)
        text = "%s  %s: %s" % (ll.time[:8], ll.tag, ll.msg) if ll else raw
        if self.paused:
            self.pending.append((kind, text))
        else:
            self._append_view(kind, text)

    def _append_view(self, kind: str, text: str):
        tb = self.log_box._textbox
        at_end = self.log_box.yview()[1] > 0.97
        self.log_box.configure(state="normal")
        if kind == "crash" and self._view_lines and "FATAL EXCEPTION" in text:
            tb.insert("end", "\n")
        tb.insert("end", text + "\n", kind)
        self._view_lines += 1
        if self._view_lines > MAX_VIEW_LINES:
            tb.delete("1.0", "501.0")
            self._view_lines -= 500
        self.log_box.configure(state="disabled")
        if at_end:
            tb.see("end")

    def _clear_log_data(self):
        self.log_lines.clear()
        self.pending.clear()
        self.counts = {"crash": 0, "error": 0, "warn": 0}
        self._recent_fatal.clear()
        self._view_lines = 0
        try:
            self.log_box.configure(state="normal")
            self.log_box._textbox.delete("1.0", "end")
            self.log_box.configure(state="disabled")
        except Exception:
            pass

    def clear_log(self):
        self._clear_log_data()
        self._render_err_title()

    def toggle_pause(self):
        self.paused = not self.paused
        if not self.paused:
            for kind, text in self.pending:
                self._append_view(kind, text)
            self.pending.clear()
        self.pause_btn.configure(text=T("btn.resume") if self.paused else T("btn.pause"))

    def save_report(self):
        e = self.selected_entry()
        pkg = e.package if e else ""
        inst = self.pkg_info.get(pkg)
        apk = self.apk_info.get(pkg)
        text = parsers.build_report(
            version=__version__,
            device=self.dev_info.get("name", ""),
            android=self.dev_info.get("android", ""),
            serial=self.device.serial if self.device else "",
            app_name=e.name if e else "",
            package=pkg,
            installed_version="%s (%s)" % (inst.version_name, inst.version_code) if inst else "",
            apk_version="%s (%s)" % (apk.version_name, apk.version_code) if apk else "",
            lines=list(self.log_lines),
        )
        name = "relatorio_%s_%s.txt" % (parsers.safe_filename(pkg or "todas"), datetime.now().strftime("%Y%m%d_%H%M%S"))
        dest = paths.relatorios() / name
        try:
            dest.write_text(text, encoding="utf-8")
        except OSError as ex:
            self.dialog(T("dlg.error"), str(ex))
            return
        ans = self.dialog(T("dlg.report_saved"), T("msg.report_saved", path=str(dest)),
                          [("open", T("btn.open_folder"), "primary"), ("ok", T("btn.ok"), "ghost")])
        if ans == "open":
            open_path(paths.relatorios())

    # ------------------------------------------------------------------ captura e vídeo
    def take_screenshot(self):
        if not self._need_device():
            return
        e = self.selected_entry()
        self.shot_btn.configure(state="disabled")
        self.toast(T("msg.shot_taking"), "info", 15)

        def done(res):
            self.shot_btn.configure(state="normal")
            if isinstance(res, Exception):
                self.dialog(T("dlg.error"), T("msg.shot_failed", err=str(res)[:300]))
                return
            self.toast(T("msg.shot_saved", name=res.name), "ok", 10)
            self._set_thumb(res)

        self.bg(lambda: self.adb.screenshot(e.name if e else ""), done)

    def _set_thumb(self, path: Path):
        try:
            im = Image.open(path)
            im.thumbnail((120, 60))
            im.load()
            self._thumb = ctk.CTkImage(light_image=im, dark_image=im, size=im.size)
            self.thumb.configure(image=self._thumb)
        except Exception:
            log.exception("thumb")

    def toggle_record(self):
        if self._rec_finishing:
            return
        if self.recorder:
            return self._finish_record()
        if not self._need_device():
            return
        e = self.selected_entry()
        rec = Recorder(self.adb, e.name if e else "")
        try:
            rec.start()
        except Exception as ex:
            self.dialog(T("dlg.error"), str(ex))
            return
        self.recorder = rec
        self._render_rec()

    def _finish_record(self):
        rec = self.recorder
        if not rec or self._rec_finishing:
            return
        self._rec_finishing = True
        self._render_rec()

        def done(res):
            self._rec_finishing = False
            self.recorder = None
            self._render_rec()
            if isinstance(res, Exception):
                self.dialog(T("dlg.error"), T("msg.rec_failed", err=str(res)[:300]))
                return
            ans = self.dialog(T("dlg.video_saved"), T("msg.rec_saved", path=str(res)),
                              [("open", T("btn.open_folder"), "primary"), ("ok", T("btn.ok"), "ghost")])
            if ans == "open":
                open_path(paths.videos())

        self.bg(rec.finish, done)

    def _render_rec(self):
        rec = self.recorder
        self.shot_btn.configure(text=T("btn.screenshot"))
        if self._rec_finishing:
            self.rec_btn.configure(text=T("btn.rec_saving"), state="disabled", fg_color=th.AMBER)
        elif rec:
            s = int(rec.elapsed)
            self.rec_btn.configure(text=T("btn.rec_stop", t="%02d:%02d" % (s // 60, s % 60)), state="normal",
                                   fg_color=th.RED, hover_color=th.RED_HOVER)
        else:
            self.rec_btn.configure(text=T("btn.rec_start"), state="normal", fg_color=th.TEAL,
                                   hover_color=th.TEAL_HOVER)

    # ------------------------------------------------------------------ lista de verificação
    def _on_tab(self, value: str):
        self.tab_idx = 0 if value == T("tab.errors") else 1
        if self.tab_idx == 0:
            self.chk_frame.grid_forget()
            self.err_frame.grid(row=1, column=0, sticky="nsew")
        else:
            self.err_frame.grid_forget()
            self.chk_frame.grid(row=1, column=0, sticky="nsew")
            self._render_checklist(force=True)

    def _check_version(self, pkg: str) -> str:
        inst = self.pkg_info.get(pkg)
        if inst:
            return inst.version_name or str(inst.version_code)
        apk = self.apk_info.get(pkg)
        return (apk.version_name if apk else "") or ""

    def _render_checklist(self, force: bool = False):
        e = self.selected_entry()
        if not e:
            self.chk_title.configure(text=T("chk.none"))
            for w in self.chk_list.winfo_children():
                w.destroy()
            self.chk_key = ("", "")
            return
        ver = self._check_version(e.package)
        key = (e.package, ver)
        if key == self.chk_key and not force:
            return
        if key != self.chk_key:
            self.chk_data = cfgmod.load_checklist(e.package, ver)
        self.chk_key = key
        self.chk_title.configure(text=T("chk.title", name=e.name, v=ver or T("chk.no_version")))
        for w in self.chk_list.winfo_children():
            w.destroy()
        self.chk_vars = {}
        items = [(i, T("chk." + i), False) for i in cfgmod.DEFAULT_CHECK_IDS]
        items += [(c["id"], c["text"], True) for c in self.chk_data["custom"]]
        done_custom = {c["id"]: c["done"] for c in self.chk_data["custom"]}
        for iid, text, custom in items:
            row = ctk.CTkFrame(self.chk_list, fg_color="transparent")
            row.pack(fill="x", pady=3)
            row.columnconfigure(0, weight=1)
            done = done_custom.get(iid, False) if custom else self.chk_data["done"].get(iid, False)
            var = tk.BooleanVar(value=bool(done))
            self.chk_vars[iid] = var
            cb = ctk.CTkCheckBox(row, text=text, variable=var, font=F(14), text_color=th.TEXT, fg_color=th.YELLOW,
                                 hover_color=th.YELLOW_HOVER, checkmark_color="#1F2937", border_color=th.MUTED,
                                 checkbox_width=24, checkbox_height=24, corner_radius=8,
                                 command=lambda i=iid: self._on_check(i))
            cb.grid(row=0, column=0, sticky="w", padx=6, pady=4)
            if custom:
                ctk.CTkButton(row, text="✕", width=28, height=26, fg_color="transparent", hover_color=th.RED,
                              text_color=th.MUTED, command=lambda i=iid: self._del_check(i)).grid(row=0, column=1)
        self._update_progress()

    def _update_progress(self):
        total = len(self.chk_vars)
        n = sum(1 for v in self.chk_vars.values() if v.get())
        self.chk_prog.set(n / total if total else 0)
        self.chk_count.configure(text="%d/%d" % (n, total))

    def _on_check(self, iid: str):
        v = self.chk_vars[iid].get()
        if iid in cfgmod.DEFAULT_CHECK_IDS:
            self.chk_data["done"][iid] = v
        else:
            for c in self.chk_data["custom"]:
                if c["id"] == iid:
                    c["done"] = v
        pkg, ver = self.chk_key
        cfgmod.save_checklist(pkg, ver, self.chk_data)
        self._update_progress()

    def add_check_item(self):
        text = self.chk_entry.get().strip()
        pkg, ver = self.chk_key
        if not text or not pkg:
            return
        self.chk_data["custom"].append({"id": "c%d" % int(time.time() * 1000), "text": text, "done": False})
        cfgmod.save_checklist(pkg, ver, self.chk_data)
        self.chk_entry.delete(0, "end")
        self._render_checklist(force=True)

    def _del_check(self, iid: str):
        pkg, ver = self.chk_key
        self.chk_data["custom"] = [c for c in self.chk_data["custom"] if c["id"] != iid]
        cfgmod.save_checklist(pkg, ver, self.chk_data)
        self._render_checklist(force=True)

    # ------------------------------------------------------------------ ajuda
    def show_help(self):
        dialogs.help_window(self, T("help.title"), help_items(), T("btn.close"))

    # ------------------------------------------------------------------ ciclo
    def _pump(self):
        try:
            for _ in range(60):
                fn = self._ui_q.get_nowait()
                try:
                    fn()
                except Exception:
                    log.exception("ui callback")
        except queue.Empty:
            pass
        try:
            if self._drain_log():
                self._render_err_title()
        except Exception:
            log.exception("log")
        if not self._stop.is_set():
            self.after(80, self._pump)

    def _tick(self):
        self._check_mirror()
        rec = self.recorder
        if rec and not self._rec_finishing:
            if not rec.running and time.time() - rec.started > 2:
                self._finish_record()  # chegou ao limite de 3 minutos (ou parou sozinho)
            else:
                self._render_rec()
        if not self._stop.is_set():
            self.after(500, self._tick)

    def _on_close(self):
        self._stop.set()
        self._wake.set()
        try:
            if self.logstream:
                self.logstream.stop()
            if self.recorder:
                self.recorder.abort()
            if self.mirror_proc and self.mirror_proc.poll() is None:
                self.mirror_proc.terminate()
        except Exception:
            pass
        self._save_opts()
        self.destroy()


def setup_logging():
    try:
        logging.basicConfig(filename=str(paths.log_file()), level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    except Exception:
        pass


def main():
    setup_logging()
    log.info("APKit %s starting", __version__)
    app = App()
    app.mainloop()
