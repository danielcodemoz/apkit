"""Aba «Dispositivo»: informação, gráficos ao vivo, interruptores rápidos, testes, terminal, macros e Wi-Fi."""
from __future__ import annotations

import collections
import logging
import threading
import tkinter as tk
from pathlib import Path

import customtkinter as ctk

from . import dialogs, examples, exports, icons, macros, parsers, paths, widgets
from . import theme as th
from .i18n import T
from .widgets import F, Flow, PageHeader, Sparkline, btn, card, chip, entry, label, option, popup_below, separator, switch, tip

log = logging.getLogger("apkit")

FONT_SCALES = ["0.85", "1.0", "1.15", "1.3", "1.5", "2.0"]
DENSITY_PCT = ["80%", "90%", "100%", "115%", "130%", "150%"]


class DeviceMixin:
    def init_device(self):
        self.hist = {k: collections.deque(maxlen=60) for k in ("cpu", "ram", "bat")}
        self._prev_cpu = None
        self.quick: dict = {}
        self._quick_due = 0.0
        self.term_hist: list[str] = []
        self.term_pos = 0
        self.macro_steps: list = []
        self.macro_stop = threading.Event()
        self.touch_rec = None

    # ------------------------------------------------------------------ página
    def build_page_device(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        hd = PageHeader(f, T("dev.title"), "")
        hd.grid(row=0, column=0, sticky="ew", padx=th.PAD, pady=(18, 8))
        self.dev_sub = hd.sub
        self.dev_pick_btn = hd.add(btn(hd.actions, T("dev.switch"), self.pick_device_menu, "secondary", "phone", height=th.H_MD))
        hd.add(btn(hd.actions, T("dev.wireless"), self.wireless_open, "secondary", "wifi", height=th.H_MD))
        hd.add(btn(hd.actions, T("dev.bundle"), lambda: self.export_bundle(self.selected_entry()), "secondary", "box", height=th.H_MD))

        sc = ctk.CTkScrollableFrame(f, fg_color="transparent", corner_radius=0)
        sc.grid(row=1, column=0, sticky="nsew", padx=(th.PAD - 6, th.PAD - 14), pady=(0, 8))
        sc.columnconfigure((0, 1), weight=1, uniform="c")
        self.dev_scroll = sc

        self.info_vals = {}
        self.live_bars = {}
        self.spark = {}
        self.defer_build(f, [lambda: self._build_device_info(sc), lambda: self._build_live(sc),
                             lambda: self._build_device_mid(sc), lambda: self._build_device_tail(sc)])
        self.register_drop(f)
        self.render_device()

    def _build_device_info(self, sc):
        # --- informação
        c1, b1 = self._section(sc, T("dev.info"), "device")
        c1.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        self.info_grid = ctk.CTkFrame(b1, fg_color="transparent", corner_radius=0)
        self.info_grid.pack(fill="x")
        self.info_vals: dict[str, ctk.CTkLabel] = {}
        keys = [("model", "dev.model"), ("android", "dev.android"), ("abi", "dev.abi"), ("screen", "dev.screen"),
                ("patch", "dev.patch"), ("serial", "dev.serial")]
        self.info_grid.columnconfigure(1, weight=1)
        for i, (k, tk_) in enumerate(keys):
            label(self.info_grid, T(tk_), 12, color=th.MUTED).grid(row=i, column=0, sticky="w", pady=2)
            v = label(self.info_grid, "—", 13, wraplength=170, justify="left")
            v.grid(row=i, column=1, sticky="w", padx=14, pady=2)
            self.info_vals[k] = v

        self.render_device()
        self.register_drop(c1)

    def _build_live(self, sc):
        # --- estado ao vivo
        c2, b2 = self._section(sc, T("dev.live"), "pulse")
        c2.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)
        self.live_bars: dict[str, tuple] = {}
        for k, key, ic in (("bat", "dev.battery", "power"), ("sto", "dev.storage", "folder"), ("ram", "dev.ram", "pulse")):
            row = ctk.CTkFrame(b2, fg_color="transparent", corner_radius=0)
            row.pack(fill="x", pady=4)
            row.columnconfigure(1, weight=1)
            label(row, T(key), 12, color=th.MUTED, width=80).grid(row=0, column=0, sticky="w")
            bar = ctk.CTkProgressBar(row, height=8, corner_radius=4, fg_color=th.RAISED, progress_color=th.accent())
            bar.grid(row=0, column=1, sticky="ew", padx=10)
            bar.set(0)
            txt = label(row, "—", 12, anchor="e")
            txt.grid(row=0, column=2, sticky="e")
            row.columnconfigure(2, minsize=150)  # estável, mas cresce se o texto for maior (nunca corta)
            self.live_bars[k] = (bar, txt)
        gr = ctk.CTkFrame(b2, fg_color="transparent", corner_radius=0)
        gr.pack(fill="x", pady=(8, 0))
        gr.columnconfigure((0, 1, 2), weight=1, uniform="g")
        self.spark: dict[str, Sparkline] = {}
        for i, (k, key) in enumerate((("cpu", "dev.cpu"), ("ram", "dev.ram"), ("bat", "dev.battery"))):
            cell = ctk.CTkFrame(gr, fg_color="transparent", corner_radius=0)
            cell.grid(row=0, column=i, sticky="ew", padx=3)
            label(cell, T(key), 11, color=th.FAINT).pack(anchor="w")
            sp = Sparkline(cell, width=120, height=56)
            sp.pack(fill="x")
            for v in self.hist[k]:
                sp.values.append(v)
            sp.redraw()
            self.spark[k] = sp
        btn(b2, T("dev.snapshot"), self.cpu_snapshot, "ghost", "pulse", height=28, size=12).pack(anchor="w", pady=(8, 0))

        self.render_device()
        self.register_drop(c2)

    def _build_device_mid(self, sc):
        """Interruptores rápidos e testes/predefinições (construídos logo a seguir ao resto: ver App.defer_build)."""
        # --- interruptores rápidos
        c3, b3 = self._section(sc, T("dev.quick"), "bolt")
        c3.grid(row=1, column=0, sticky="nsew", padx=6, pady=6)
        self.qvars: dict[str, tk.BooleanVar] = {}
        self.qsw: dict[str, ctk.CTkSwitch] = {}
        for k, key in (("wifi", "q.wifi"), ("data", "q.data"), ("airplane", "q.airplane"), ("dark", "q.dark"),
                       ("touches", "q.touches"), ("awake", "q.awake"), ("autorotate", "q.rotate")):
            v = tk.BooleanVar(value=bool(self.quick.get(k)))
            self.qvars[k] = v
            sw = switch(b3, T(key), v, command=lambda k=k: self.on_quick(k))
            sw.pack(anchor="w", pady=5)
            self.qsw[k] = sw
        label(b3, T("q.orientation"), 12, color=th.MUTED).pack(anchor="w", pady=(8, 2))
        rot = Flow(b3)
        rot.pack(fill="x")
        for txt, mode in (("0°", "0"), ("90°", "1"), ("180°", "2"), ("270°", "3")):
            rot.add(btn(rot, txt, lambda m=mode: self.bg(lambda: self.adb.set_rotation(m), lambda r: self.toast(T("msg.done"), "ok", 2)),
                        "secondary", height=28, size=12, width=50))

        # --- testes / predefinições
        c4, b4 = self._section(sc, T("dev.tests"), "palette")
        c4.grid(row=1, column=1, sticky="nsew", padx=6, pady=6)
        r1 = ctk.CTkFrame(b4, fg_color="transparent", corner_radius=0)
        r1.pack(fill="x", pady=4)
        label(r1, T("tests.font"), 12, color=th.MUTED, width=120).pack(side="left")
        self.font_var = tk.StringVar(value="1.0")
        option(r1, FONT_SCALES, self.font_var, command=self.on_font_scale, width=100).pack(side="left")
        r2 = ctk.CTkFrame(b4, fg_color="transparent", corner_radius=0)
        r2.pack(fill="x", pady=4)
        label(r2, T("tests.density"), 12, color=th.MUTED, width=120).pack(side="left")
        self.dens_var = tk.StringVar(value="100%")
        option(r2, DENSITY_PCT, self.dens_var, command=self.on_density, width=100).pack(side="left")
        label(b4, T("tests.presets"), 12, "bold", th.FAINT).pack(anchor="w", pady=(10, 4))
        pr = Flow(b4)
        pr.pack(fill="x")
        for i, (key, ic) in enumerate((("preset.default", "undo"), ("preset.access", "eye"), ("preset.small", "phone"),
                                       ("preset.dark_big", "moon"), ("preset.mobile", "signal"), ("preset.offline", "plane"))):
            b = btn(pr, T(key), lambda k=key: self.apply_preset(k), "secondary", ic, height=30, size=12)
            pr.add(b)
        label(b4, T("tests.net_note"), 11, color=th.FAINT, wraplength=380, justify="left").pack(anchor="w", pady=(8, 0))
        for c in (c3, c4):
            self.register_drop(c)

    def _build_device_tail(self, sc):
        """Ligação, macros e terminal: abaixo da dobra; construídos logo a seguir ao resto (ver App.defer_build)."""
        # --- abrir link
        c5, b5 = self._section(sc, T("dev.link"), "link")
        c5.grid(row=2, column=0, sticky="nsew", padx=6, pady=6)
        row = ctk.CTkFrame(b5, fg_color="transparent", corner_radius=0)
        row.pack(fill="x")
        self.link_entry = entry(row, placeholder_text="https://… ou meuapp://rota")
        self.link_entry.pack(side="left", fill="x", expand=True)
        self.link_entry.bind("<Return>", lambda e: self.open_link())
        btn(row, T("btn.open"), self.open_link, "primary", "external", height=34).pack(side="left", padx=(8, 0))
        row2 = ctk.CTkFrame(b5, fg_color="transparent", corner_radius=0)
        row2.pack(fill="x", pady=(8, 0))
        self.paste_entry = entry(row2, placeholder_text=T("dev.paste_ph"))
        self.paste_entry.pack(side="left", fill="x", expand=True)
        self.paste_entry.bind("<Return>", lambda e: self.paste_text())
        btn(row2, T("dev.paste"), self.paste_text, "secondary", "copy", height=34).pack(side="left", padx=(8, 0))

        # --- macros
        c6, b6 = self._section(sc, T("dev.macros"), "cursor")
        c6.grid(row=2, column=1, sticky="nsew", padx=6, pady=6)
        label(b6, T("macro.intro"), 12, color=th.MUTED, wraplength=400, justify="left").pack(anchor="w", pady=(0, 8))
        btn(b6, T("macro.open"), self.macros_dialog, "secondary", "list", height=34).pack(anchor="w")

        # --- terminal
        c7, b7 = self._section(sc, T("dev.terminal"), "terminal")
        c7.grid(row=3, column=0, columnspan=2, sticky="nsew", padx=6, pady=6)
        self.term_out = ctk.CTkTextbox(b7, height=180, font=th.mono(12), fg_color=th.LOG_BG, border_width=1,
                                       border_color=th.BORDER, text_color=th.TEXT, corner_radius=8, wrap="word")
        self.term_out.pack(fill="x")
        self.term_out.insert("end", T("term.hello") + "\n")
        self.term_out.configure(state="disabled")
        tr = ctk.CTkFrame(b7, fg_color="transparent", corner_radius=0)
        tr.pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(tr, text="$", font=th.mono(14), text_color=th.accent()).pack(side="left", padx=(2, 6))
        self.term_in = entry(tr, placeholder_text=T("term.ph"))
        self.term_in.pack(side="left", fill="x", expand=True)
        self.term_in.bind("<Return>", lambda e: self.term_run())
        self.term_in.bind("<Up>", lambda e: self.term_nav(-1))
        self.term_in.bind("<Down>", lambda e: self.term_nav(1))
        self.term_ex_btn = btn(tr, T("ex.button"), self.term_examples, "secondary", "list", height=th.H_MD)
        self.term_ex_btn.pack(side="left", padx=(8, 0))
        btn(tr, T("term.run"), self.term_run, "primary", "play", height=th.H_MD).pack(side="left", padx=(8, 0))
        trash = btn(tr, "", self.term_clear, "tool", "trash", height=th.H_MD)
        trash.pack(side="left", padx=(6, 0))
        tip(trash, T("term.clear"))
        label(b7, T("ex.term_hint"), 12, color=th.FAINT, wraplength=420, justify="left").pack(anchor="w", pady=(6, 0))
        for c in (c5, c6, c7):
            self.register_drop(c)

    def _section(self, parent, title, ic):
        c = card(parent)
        head = ctk.CTkFrame(c, fg_color="transparent", corner_radius=0)
        head.pack(fill="x", padx=16, pady=(14, 8))
        ctk.CTkLabel(head, text="", image=icons.icon(ic, "accent", 18)).pack(side="left")
        label(head, title, 15, "bold").pack(side="left", padx=8)
        body = ctk.CTkFrame(c, fg_color="transparent", corner_radius=0)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        return c, body

    def shutdown_device(self):
        """Ao fechar: pára macros, gravação de toques e a gravação de vídeo (senão o scrcpy/getevent/screenrecord ficam órfãos)."""
        self.macro_stop.set()
        tr, self.touch_rec = self.touch_rec, None
        rec = getattr(self, "rec", None)

        def work():
            for fn in (tr.stop if tr else None, rec.abort if rec else None):
                if fn:
                    try:
                        fn()
                    except Exception:
                        log.exception("shutdown")

        if tr or rec:
            t = threading.Thread(target=work, daemon=True)
            t.start()
            t.join(8)

    def device_enter(self):
        self._live_due = 0
        self._quick_due = 0
        self._wake.set()
        self.refresh_quick()

    # ------------------------------------------------------------------ mostrar dados
    def render_device(self):
        if "device" not in self.pages or not hasattr(self, "info_vals"):
            return
        i = self.dev_info
        col, title, hint = self.status_summary()
        self.dev_sub.configure(text=title + " · " + hint)
        self.dev_pick_btn.configure(state="normal" if len([d for d in self.devices if d.ready]) > 1 else "disabled")
        if not self.info_vals:
            return
        vals = {
            "model": "%s (%s)" % (i.get("name", "—"), i.get("model", "?")) if i else "—",
            "android": "Android %s · API %s" % (i.get("android", "?"), i.get("sdk", "?")) if i else "—",
            "abi": i.get("abi", "—") if i else "—",
            "screen": "%s · %s dpi" % (i.get("size", "?"), i.get("density", "?")) if i else "—",
            "patch": i.get("patch", "—") if i else "—",
            "serial": i.get("serial", "—") if i else "—",
        }
        for k, v in vals.items():
            self.info_vals[k].configure(text=v)
        if not self.live_bars:
            return
        lv = self.live
        if "level" in lv:
            bar, txt = self.live_bars["bat"]
            bar.set(lv["level"] / 100)
            st = {"charging": T("bat.charging"), "full": T("bat.full")}.get(lv.get("status", ""), "")
            txt.configure(text="%d%% %s%s" % (lv["level"], st, " · %.0f°C" % lv["temp_c"] if "temp_c" in lv else ""))
        stg = lv.get("storage")
        if stg:
            bar, txt = self.live_bars["sto"]
            bar.set(stg["used"] / max(stg["total"], 1))
            txt.configure(text=T("dev.free", free=parsers.human_bytes(stg["avail"]), total=parsers.human_bytes(stg["total"])))
        if self.mem:
            bar, txt = self.live_bars["ram"]
            bar.set(self.mem["used"] / max(self.mem["total"], 1))
            txt.configure(text="%s / %s" % (parsers.human_bytes(self.mem["used"]), parsers.human_bytes(self.mem["total"])))

    def on_live_sample(self, live, mem):
        if live is None:
            return
        cpu = parsers.cpu_percent(self._prev_cpu, live.get("cpu_stat"))
        if live.get("cpu_stat"):
            self._prev_cpu = live["cpu_stat"]
        if cpu is not None:
            self.hist["cpu"].append(cpu)
        if mem:
            self.hist["ram"].append(100.0 * mem["used"] / max(mem["total"], 1))
        if "level" in live:
            self.hist["bat"].append(float(live["level"]))
        if hasattr(self, "spark") and "device" in self.pages:
            for k, sp in self.spark.items():
                try:
                    sp.values = list(self.hist[k])
                    sp.redraw()
                except tk.TclError:
                    pass

    # ------------------------------------------------------------------ interruptores rápidos
    def refresh_quick(self):
        if not self.device_ready:
            return

        serial = self.adb.serial
        def done(q):
            if serial != self.adb.serial or isinstance(q, Exception) or not q:
                return
            self.quick = q
            if hasattr(self, "qvars"):
                for k, v in self.qvars.items():
                    if q.get(k) is not None:
                        v.set(bool(q[k]))
                try:
                    self.font_var.set(self._closest_font(q.get("font_scale", 1.0)))
                except Exception:
                    pass

        self.bg(self.adb.quick_state, done)

    @staticmethod
    def _closest_font(v: float) -> str:
        return min(FONT_SCALES, key=lambda s: abs(float(s) - v))

    def on_quick(self, key: str):
        if not self.need_device():
            self.qvars[key].set(not self.qvars[key].get())
            return
        on = bool(self.qvars[key].get())
        a = self.adb
        ops = {
            "wifi": lambda: a.toggle_wifi(on), "data": lambda: a.toggle_data(on),
            "airplane": lambda: a.toggle_airplane(on)[0],
            "dark": lambda: a.set_dark_mode("yes" if on else "no"), "touches": lambda: a.set_show_touches(on),
            "awake": lambda: a.set_stay_awake(on),
            "autorotate": lambda: a.set_rotation("auto") if on else a.set_rotation("0"),
        }

        def done(r):
            if r is True:
                self.toast(T("msg.done"), "ok", 2)
            else:
                self.qvars[key].set(not on)
                self.dialog(T("dlg.error"), T("msg.quick_fail", what=T("q." + ("rotate" if key == "autorotate" else key))))

        self.bg(ops[key], done)

    def on_font_scale(self, value):
        self.bg(lambda: self.adb.set_font_scale(value), lambda r: self.toast(T("msg.done") if r is True else T("msg.quick_fail", what=T("tests.font")), "ok" if r is True else "err", 3))

    def on_density(self, value):
        pct = int(value.rstrip("%")) / 100
        phys = self.dev_info.get("density") or 0
        if not phys:
            self.toast(T("msg.need_phone"), "err")
            return
        dpi = None if pct == 1 else int(phys * pct)
        self.bg(lambda: self.adb.set_density(dpi), lambda r: self.toast(T("msg.done") if r is True else T("msg.quick_fail", what=T("tests.density")), "ok" if r is True else "err", 3))

    def apply_preset(self, key: str):
        if not self.need_device():
            return
        phys = self.dev_info.get("density") or 0
        a = self.adb

        def work():
            fails = []

            def step(ok, name):
                if not ok:
                    fails.append(name)

            if key == "preset.default":
                step(a.set_font_scale("1.0"), "font")
                step(a.set_density(None), "density")
                step(a.set_dark_mode("auto"), "dark")
                step(a.toggle_wifi(True), "wifi")
                step(a.toggle_data(True), "data")
                step(a.toggle_airplane(False)[0], "airplane")
                step(a.set_rotation("auto"), "rotation")
            elif key == "preset.access":
                step(a.set_font_scale("1.5"), "font")
                step(a.set_density(int(phys * 0.9)) if phys else True, "density")
            elif key == "preset.small":
                step(a.set_density(int(phys * 1.3)) if phys else True, "density")
                step(a.set_font_scale("0.85"), "font")
            elif key == "preset.dark_big":
                step(a.set_dark_mode("yes"), "dark")
                step(a.set_font_scale("1.3"), "font")
            elif key == "preset.mobile":
                step(a.toggle_wifi(False), "wifi")
                step(a.toggle_data(True), "data")
            elif key == "preset.offline":
                step(a.toggle_airplane(True)[0], "airplane")
            return fails

        def done(fails):
            self.refresh_quick()
            if isinstance(fails, Exception) or fails:
                self.dialog(T("dlg.error"), T("msg.preset_partial", what=", ".join(fails) if not isinstance(fails, Exception) else str(fails)))
            else:
                self.toast(T("msg.preset_ok", name=T(key)), "ok", 4)

        self.bg(work, done)

    # ------------------------------------------------------------------ ligações
    def open_link(self):
        self.flush_deferred()
        uri = self.link_entry.get().strip()
        if not uri or not self.need_device():
            return
        self.bg(lambda: self.adb.start_activity("", action="android.intent.action.VIEW", uri=uri, restrict_to_app=False), self._start_done)

    def paste_text(self):
        self.flush_deferred()
        txt = self.paste_entry.get()
        if not txt or not self.need_device():
            return
        if not txt.isascii():
            self.toast(T("msg.paste_ascii"), "warn", 6)
        self.bg(lambda: self.adb.text(txt), lambda r: self.toast(T("msg.pasted") if r is True else T("msg.quick_fail", what=T("dev.paste")), "ok" if r is True else "err", 3))

    def pick_device_menu(self):
        ready = [d for d in self.devices if d.ready]
        items = [dict(header=T("dev.switch"))]
        for d in ready:
            items.append(dict(text="%s  ·  %s" % (d.model or "Android", d.serial), icon="phone",
                              check=(self.device is not None and d.serial == self.device.serial),
                              command=lambda s=d.serial: self.set_serial(s)))
        m = popup_below(self.dev_pick_btn, items, 320, align="right")
        self._menus.append(m)

    def set_serial(self, serial: str):
        if self.device_ready and self.device and self.device.serial != serial:
            self._on_poll(None, self.devices, "", None, None, None, None, None)
        self.sel_serial = serial
        self.dev_info = {}
        self.adb.set_serial(serial)
        self._wake.set()
        self.toast(T("msg.switching"), "info", 3)

    def wireless_dialog(self):
        d = dialogs.Dialog(self, T("wl.title"), 560)
        label(d.body, T("wl.intro"), 12, color=th.MUTED, wraplength=510, justify="left").pack(fill="x", pady=(0, 6))
        label(d.body, T("wl.pair"), 13, "bold").pack(anchor="w", pady=(8, 2))
        r = ctk.CTkFrame(d.body, fg_color="transparent", corner_radius=0)
        r.pack(fill="x")
        hp = entry(r, placeholder_text="192.168.1.20:37215", width=230)
        hp.pack(side="left")
        code = entry(r, placeholder_text="123456", width=110)
        code.pack(side="left", padx=8)

        def do_pair():
            h, c = hp.get().strip(), code.get().strip()
            if not parsers.valid_hostport(h) or not c:
                self.dialog(T("dlg.error"), T("wl.bad"))
                return
            self.bg(lambda: self.adb.pair(h, c), lambda r: self._wl_result(r))

        btn(r, T("wl.do_pair"), do_pair, "secondary", "link", height=34).pack(side="left")
        label(d.body, T("wl.connect"), 13, "bold").pack(anchor="w", pady=(14, 2))
        r2 = ctk.CTkFrame(d.body, fg_color="transparent", corner_radius=0)
        r2.pack(fill="x")
        hp2 = entry(r2, placeholder_text="192.168.1.20:5555", width=230)
        hp2.pack(side="left")

        def do_connect():
            h = hp2.get().strip()
            if not parsers.valid_hostport(h):
                self.dialog(T("dlg.error"), T("wl.bad"))
                return
            self.bg(lambda: self.adb.connect(h), lambda r: self._wl_result(r, True))

        btn(r2, T("wl.do_connect"), do_connect, "primary", "wifi", height=34).pack(side="left", padx=8)
        btn(r2, T("wl.disconnect"), lambda: self.bg(self.adb.disconnect, lambda r: self._wl_result(r, True)), "secondary", "x", height=34).pack(side="left")
        d.button(T("btn.close"), None, "primary")
        d.run()

    def _wl_result(self, r, refresh=False):
        ok, text = r if isinstance(r, tuple) else (False, str(r))
        self.toast((T("wl.ok") if ok else T("wl.fail")) + " " + text[-120:], "ok" if ok else "err", 8)
        if refresh:
            self._wake.set()

    def cpu_snapshot(self):
        if not self.need_device():
            return

        def done(txt):
            if isinstance(txt, Exception):
                txt = str(txt)
            mem = self.mem
            head = ""
            if mem:
                head = "RAM: %s / %s\n" % (parsers.human_bytes(mem["used"]), parsers.human_bytes(mem["total"]))
            if self.live.get("level") is not None:
                head += "Bateria: %d%%\n" % self.live["level"]
            dialogs.show_text(self, T("dev.snapshot"), head + "\n" + (txt or "—"), T("btn.close"), T("btn.copy"), width=720, height=340)

        self.bg(lambda: self.adb.cpu_snapshot(), done)

    # ------------------------------------------------------------------ terminal
    def term_write(self, text: str):
        self.flush_deferred()
        self.term_out.configure(state="normal")
        self.term_out.insert("end", text.rstrip("\n") + "\n")
        n = int(float(self.term_out.index("end-1c").split(".")[0]))
        if n > 2000:  # o terminal não pode crescer para sempre
            self.term_out.delete("1.0", "%d.0" % (n - 1500))
        self.term_out.see("end")
        self.term_out.configure(state="disabled")

    def term_clear(self):
        self.flush_deferred()
        self.term_out.configure(state="normal")
        self.term_out.delete("1.0", "end")
        self.term_out.configure(state="disabled")

    def term_nav(self, d: int):
        self.flush_deferred()
        if not self.term_hist:
            return
        self.term_pos = max(0, min(len(self.term_hist), self.term_pos + d))
        self.term_in.delete(0, "end")
        if self.term_pos < len(self.term_hist):
            self.term_in.insert(0, self.term_hist[self.term_pos])

    def term_examples(self):
        self.flush_deferred()
        """Painel «Exemplos»: clicar num comando mete-o na linha do terminal (não corre sozinho; carregas em Executar)."""
        items = [(c, examples.lang_desc((c, p, e))) for c, p, e in examples.TERMINAL]

        def pick(cmd):
            self.term_in.delete(0, "end")
            self.term_in.insert(0, cmd)
            self.term_in.focus_set()
            self.term_in.icursor("end")

        widgets.ExamplesPanel(self.term_ex_btn, T("ex.term_title"), items, pick, 560, T("ex.term_sub"))

    def term_run(self):
        self.flush_deferred()
        cmd = self.term_in.get().strip()
        if not cmd:
            return
        if not self.need_device():
            return
        self.term_hist.append(cmd)
        del self.term_hist[:-200]
        self.term_pos = len(self.term_hist)
        self.term_in.delete(0, "end")
        self.term_write("$ " + cmd)
        if cmd in ("clear", "cls"):
            self.term_clear()
            return

        def done(res):
            if isinstance(res, Exception):
                self.term_write(str(res))
                return
            rc, text = res
            self.term_write((text or "").rstrip() + ("\n[exit %d]" % rc if rc else ""))

        self.bg(lambda: self.adb.run_command(cmd, timeout=40), done)

    # ------------------------------------------------------------------ macros
    def macro_dir(self) -> Path:
        d = paths.appdata() / "macros"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def macros_dialog(self):
        d = dialogs.Dialog(self, T("macro.title"), 660)
        hr = ctk.CTkFrame(d.body, fg_color="transparent", corner_radius=0)
        hr.pack(fill="x", pady=(0, 6))
        ex_btn = btn(hr, T("ex.button"), None, "secondary", "list", height=th.H_MD)
        ex_btn.pack(side="right", padx=(10, 0))
        label(hr, T("macro.help"), 12, color=th.MUTED, wraplength=470, justify="left").pack(side="left", fill="x", expand=True)
        box = ctk.CTkTextbox(d.body, height=260, font=th.mono(12), fg_color=th.LOG_BG, border_width=1,
                             border_color=th.BORDER, text_color=th.TEXT, corner_radius=8)
        box.pack(fill="both", expand=True)
        box.insert("1.0", macros.format_macro(self.macro_steps) or "# tap 360 800\n# wait 1\n# key back\n")
        status = label(d.body, "", 12, color=th.MUTED)
        status.pack(anchor="w", pady=(6, 0))

        def add_example(text):
            """Um passo clicado entra numa linha nova no fim; o «exemplo completo» substitui o conteúdo."""
            if text == "@full":
                box.delete("1.0", "end")
                box.insert("1.0", examples.MACRO_FULL)
            else:
                cur = box.get("1.0", "end-1c")
                box.insert("end", ("" if not cur or cur.endswith("\n") else "\n") + text + "\n")
            box.see("end")
            status.configure(text=T("ex.added"))

        def show_examples():
            items = [("@full", T("ex.macro_full_d"), T("ex.macro_full"))] + [(c, examples.lang_desc((c, p, e))) for c, p, e in examples.MACRO]
            widgets.ExamplesPanel(ex_btn, T("ex.macro_title"), items, add_example, 560, T("ex.macro_sub"))

        ex_btn.configure(command=show_examples)

        def steps():
            s, errs = macros.parse_macro(box.get("1.0", "end"))
            if errs:
                self.dialog(T("dlg.error"), T("macro.bad") + "\n" + "\n".join(errs[:6]))
                return None
            self.macro_steps = s
            return s

        def run():
            s = steps()
            if not s or not self.need_device():
                return
            self.macro_stop.clear()
            status.configure(text=T("macro.running"))

            def done(res):
                ok, msg = res if isinstance(res, tuple) else (False, str(res))
                try:
                    status.configure(text=T("macro.done") if ok else T("macro.failed", err=msg))
                except tk.TclError:
                    pass

            self.bg(lambda: macros.run_macro(self.adb, s, self.macro_stop), done)

        def rec_toggle():
            if self.touch_rec is None:
                if not self.need_device():
                    return
                wh = self.dev_info.get("wh") or (1080, 2400)
                self.touch_rec = macros.TouchRecorder(self.adb, tuple(wh))
                self.touch_rec.start()
                status.configure(text=T("macro.recording"))
                rec_btn.configure(text=T("macro.stop_rec"))
            else:
                tr, self.touch_rec = self.touch_rec, None
                new = tr.stop()
                box.delete("1.0", "end")
                box.insert("1.0", macros.format_macro(new))
                status.configure(text=T("macro.recorded", n=len(new)))
                rec_btn.configure(text=T("macro.record"))

        def save():
            s = steps()
            if s is None:
                return
            p = self.macro_dir() / ("macro_%s.txt" % paths.stamp())
            p.write_text(macros.format_macro(s), encoding="utf-8")
            status.configure(text=T("macro.saved", path=str(p)))

        def load():
            from tkinter import filedialog

            p = filedialog.askopenfilename(parent=d, title=T("macro.load"), initialdir=str(self.macro_dir()), filetypes=[("TXT", "*.txt")])
            if p:
                box.delete("1.0", "end")
                box.insert("1.0", Path(p).read_text(encoding="utf-8-sig"))  # o Bloco de Notas grava com BOM

        def on_close():  # botão Fechar, Esc ou X: parar a macro e a gravação de toques (o getevent ficava a correr)
            self.macro_stop.set()
            tr, self.touch_rec = self.touch_rec, None
            if tr:
                got = tr.stop()
                if got:
                    self.macro_steps = got

        d.on_close = on_close
        d.button(T("btn.close"), None, "primary")
        d.button(T("macro.stop"), None, "secondary", "stop", command=self.macro_stop.set, keep=True)
        d.button(T("macro.run"), None, "secondary", "play", command=run, keep=True)
        rec_btn = d.button(T("macro.record"), None, "secondary", "record", command=rec_toggle, keep=True)
        d.button(T("macro.load"), None, "secondary", "folder", command=load, keep=True)
        d.button(T("macro.save"), None, "secondary", "file", command=save, keep=True)
        d.run()
