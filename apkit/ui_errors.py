"""Aba «Erros»: registo do logcat (filtros, pesquisa, copiar, exportar) e lista de verificação."""
from __future__ import annotations

import collections
import logging
import queue
import re
import time
import tkinter as tk

import customtkinter as ctk

from . import __version__, config as cfgmod, dialogs, exports, icons, parsers, paths
from . import theme as th
from .adbclient import LogStream
from .i18n import T
from .parsers import LEVEL_ORDER
from .widgets import F, Flow, PageHeader, PopupMenu, btn, chip, entry, label, option, popup_below, segmented, switch, tip

log = logging.getLogger("apkit")

LEVELS = ["crash", "error", "warn", "info"]


class ErrorsMixin:
    def init_errors(self):
        self._log_q: queue.Queue = queue.Queue(maxsize=5000)
        self.logstream: LogStream | None = None
        self.pids: set[int] = set()
        self.log_store: collections.deque = collections.deque(maxlen=self.cfg.log_max_lines)
        self.counts = {"crash": 0, "error": 0, "warn": 0}
        self._recent_fatal: dict[int, str] = {}
        # em pausa o registo continua a chegar: sem limite crescia sem fim (horas em pausa = centenas de MB)
        self.pending: collections.deque = collections.deque(maxlen=self.cfg.log_max_lines)
        self.noise_n = 0  # linhas de ruído do sistema guardadas (escondidas, a menos que «Mostrar ruído» esteja ligado)
        self.paused = False
        self._log_gone = False
        self._log_started = 0.0
        self._view_n = 0
        self.f_search = ""
        self.f_tag = ""
        self.err_view = "log"
        self.chk_key = ("", "")
        self.chk_data: dict = {"done": {}, "custom": []}
        self.chk_vars: dict = {}

    # ------------------------------------------------------------------ página
    def log_tags(self):
        try:
            tb = self.log_box._textbox
            tb.tag_config("crash", foreground=th.pick(th.ERR), background=th.pick(th.CRASH_BG))
            tb.tag_config("error", foreground=th.pick(th.ERR))
            tb.tag_config("warn", foreground=th.pick(th.WARN))
            tb.tag_config("info", foreground=th.pick(th.MUTED))
            tb.tag_config("sys", foreground=th.pick(th.FAINT))
        except (AttributeError, tk.TclError):
            pass

    def build_page_errors(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        hd = PageHeader(f, "", "")
        hd.grid(row=0, column=0, sticky="ew", padx=th.PAD, pady=(18, 8))
        self.err_title = hd.title_lbl
        self.err_counts = hd.sub
        self.view_seg = segmented(hd.actions, [T("tab.errors"), T("tab.checklist")], command=self.on_err_view)
        self.view_seg.set(T("tab.errors") if self.err_view == "log" else T("tab.checklist"))
        hd.add(self.view_seg)

        # barra de ferramentas do registo
        self.log_tools = Flow(f)
        self.log_tools.grid(row=1, column=0, sticky="ew", padx=th.PAD, pady=(0, 8))
        ft = self.log_tools
        self.search_e = entry(ft, placeholder_text=T("log.search"), width=200)
        self.search_e.bind("<KeyRelease>", lambda e: self.on_filter())
        ft.add(self.search_e)
        self.tag_e = entry(ft, placeholder_text=T("log.tag"), width=120)
        self.tag_e.bind("<KeyRelease>", lambda e: self.on_filter())
        ft.add(self.tag_e)
        self.level_var = tk.StringVar(value=T("lvl." + self.cfg.log_level))
        ft.add(option(ft, [T("lvl." + l) for l in LEVELS], self.level_var, command=self.on_level, width=140))
        self.noise_var = tk.BooleanVar(value=self.cfg.show_noise)
        self.noise_sw = switch(ft, T("log.show_noise"), self.noise_var, command=self.toggle_noise)
        tip(self.noise_sw, T("log.show_noise_tip"))
        ft.add(self.noise_sw)
        self.pause_btn = btn(ft, T("btn.pause"), self.toggle_pause, "secondary", "pause", height=34)
        ft.add(self.pause_btn)
        ft.add(btn(ft, T("btn.clear"), self.clear_log, "secondary", "trash", height=34))
        ft.add(btn(ft, T("btn.copy_all"), self.copy_log, "secondary", "copy", height=34))
        self.exp_btn = btn(ft, T("btn.export"), self.export_menu, "primary", "upload", height=34)
        ft.add(self.exp_btn)
        ft.add(btn(ft, T("btn.open_folder"), lambda: self.open_folder(paths.app_dir(self.out_label())), "ghost", "folder", height=34))

        # registo
        self.log_frame = ctk.CTkFrame(f, fg_color=th.LOG_BG, border_width=1, border_color=th.BORDER, corner_radius=12)
        self.log_frame.grid(row=2, column=0, sticky="nsew", padx=th.PAD, pady=(0, th.PAD))
        self.log_frame.rowconfigure(0, weight=1)
        self.log_frame.columnconfigure(0, weight=1)
        self.log_box = ctk.CTkTextbox(self.log_frame, font=th.mono(12), fg_color="transparent", text_color=th.TEXT,
                                      wrap="none", corner_radius=12, activate_scrollbars=True)
        self.log_box.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        tb = self.log_box._textbox
        self.log_tags()
        self.on_theme(self.log_tags)
        self.log_box.configure(state="disabled")
        tb.bind("<Button-3>", self.log_context)
        self.empty_lbl = label(self.log_frame, "", 14, color=th.FAINT, justify="center")
        self.build_checklist(f)
        self.restore_log_view()
        self.on_err_view(self.view_seg.get())
        self.register_drop(f)

    def restore_log_view(self):
        if "errors" not in self.pages or not hasattr(self, "log_box"):
            return
        try:
            self.log_box.winfo_exists()
        except Exception:
            return
        self.rerender_log()

    def on_err_view(self, value):
        self.err_view = "log" if value == T("tab.errors") else "chk"
        if self.err_view == "log":
            self.chk_frame.grid_forget()
            self.log_tools.grid(row=1, column=0, sticky="ew", padx=th.PAD, pady=(0, 8))
            self.log_frame.grid(row=2, column=0, sticky="nsew", padx=th.PAD, pady=(0, th.PAD))
        else:
            self.log_tools.grid_forget()
            self.log_frame.grid_forget()
            self.chk_frame.grid(row=2, column=0, sticky="nsew", padx=th.PAD, pady=(0, th.PAD))
            self.render_checklist(force=True)

    # ------------------------------------------------------------------ cabeçalho
    def render_log_header(self):
        if "errors" not in self.pages or not hasattr(self, "err_title"):
            return
        e = self.selected_entry()
        self.err_title.configure(text=T("log.title", name=e.name) if e else T("log.title_all"))
        self.err_counts.configure(text=T("log.counts", c=self.counts["crash"], e=self.counts["error"]) +
                                  "  ·  " + T("log.lines", n=len(self.log_store) - (0 if self.cfg.show_noise else self.noise_n)) +
                                  ("  ·  " + T("log.noise_hidden", n=self.noise_n) if self.noise_n and not self.cfg.show_noise else ""),
                                  text_color=th.ERR if self.counts["crash"] else th.MUTED)
        n = self.counts["crash"] + self.counts["error"]
        self.tabbar.set_badge("errors", str(n) if n else "")
        if self._view_n or self.pending:
            self.empty_lbl.place_forget()
        else:
            self.empty_lbl.configure(text=T("log.empty") if self.device_ready else T("log.no_phone"))
            self.empty_lbl.place(relx=0.5, rely=0.5, anchor="center")

    # ------------------------------------------------------------------ logcat
    def ensure_logcat(self):
        s = self.logstream
        want = "I" if (self.page == "errors" and self.selected_entry()) else "W"
        if self.device_ready:
            if s is None or not s.alive or s.serial != self.adb.serial or s.level != want:
                changed = bool(s and s.alive)  # só mudou o nível/telemóvel: recomeça já (sem janela em que se perdem linhas)
                if s:
                    s.stop()
                if not changed and time.time() - self._log_started < 3:
                    return  # fluxo morto: não reiniciar em ciclo apertado
                self._log_started = time.time()
                self.logstream = LogStream(self.adb, self._log_q, want)
        elif s:
            s.stop()
            self.logstream = None

    def drain_log(self):
        e = self.selected_entry()
        pkg = e.package if e else ""
        added = False
        min_level = "info" if pkg else "error"
        deadline = time.perf_counter() + .005
        for _ in range(400):
            if time.perf_counter() >= deadline:
                break
            try:
                stream, line = self._log_q.get_nowait()
            except queue.Empty:
                break
            if stream is not self.logstream:
                continue
            if line is None:
                self.logstream = None
                self._wake.set()
                if not self._log_gone:
                    self._log_gone = True
                    self.add_log("sys", "— " + T("log.disconnected"), "", "")
                    added = True
                continue
            self._log_gone = False
            ll = parsers.parse_logcat_line(line)
            if not ll:
                continue
            if pkg and ll.tag == "ActivityManager" and "Start proc" in ll.msg:
                m = re.search(r"Start proc (\d+):%s/" % re.escape(pkg), ll.msg)
                if m:  # processo novo da app: passa a contar sem consultar o telemóvel
                    self.pids.add(int(m.group(1)))
                    if pkg not in self.running_pkgs:
                        self.running_pkgs.add(pkg)
                        self.refresh_cards()
            if pkg and ll.level == "E":
                m = re.search(r"Process:\s*%s.*PID:\s*(\d+)" % re.escape(pkg), ll.msg)
                if m:
                    pid = int(m.group(1))
                    self.pids.add(pid)
                    hdr = self._recent_fatal.pop(pid, None)
                    if hdr:
                        self.accept_log("crash", hdr)
            if ll.level == "E" and "FATAL EXCEPTION" in ll.msg:
                self._recent_fatal[ll.pid] = ll.raw
                if len(self._recent_fatal) > 20:
                    self._recent_fatal.pop(next(iter(self._recent_fatal)))
            kind = parsers.classify_log_line(ll, self.pids, pkg, min_level=min_level)
            if kind:
                noise = parsers.is_system_noise(ll, self.pids, pkg)
                self.accept_log(kind, ll.raw, noise)
                added = True
        if added:
            self.render_log_header()

    def accept_log(self, kind: str, raw: str, noise: bool = False):
        ll = parsers.parse_logcat_line(raw)
        text = "%s  %s: %s" % (ll.time[:8], ll.tag, ll.msg) if ll else raw
        tag = ll.tag if ll else ""
        if noise:
            self.noise_n += 1
        if not noise or self.cfg.show_noise:  # os contadores reflectem o que está à vista
            self.count_line(kind, raw)
            if kind == "crash" and "FATAL EXCEPTION" in raw:
                self.alert(T("alert.crash", name=(self.selected_entry().name if self.selected_entry() else "")))
        self.add_log(kind, text, tag, raw, noise)

    def count_line(self, kind: str, raw: str):
        if kind == "crash" and "FATAL EXCEPTION" in raw:
            self.counts["crash"] += 1
        elif kind == "error":
            self.counts["error"] += 1
        elif kind == "warn":
            self.counts["warn"] += 1

    def add_log(self, kind: str, text: str, tag: str, raw: str, noise: bool = False):
        self.log_store.append((kind, text, tag, raw or text, noise))
        if self.paused:
            self.pending.append((kind, text, tag, noise))
        elif self.visible(kind, text, tag, noise):
            self.append_view(kind, text)

    def recount(self):
        """Contadores e nº de linhas de ruído a partir do que está guardado (depois de ligar/desligar o ruído, limpar...)."""
        self.counts = {"crash": 0, "error": 0, "warn": 0}
        self.noise_n = 0
        for kind, _t, _tag, raw, noise in self.log_store:
            if noise:
                self.noise_n += 1
            if not noise or self.cfg.show_noise:
                self.count_line(kind, raw)

    def toggle_noise(self):
        self.cfg.show_noise = bool(self.noise_var.get())
        self.save_cfg()
        self.recount()
        self.rerender_log()

    def visible(self, kind: str, text: str, tag: str, noise: bool = False) -> bool:
        if noise and not self.cfg.show_noise:
            return False
        if kind != "sys" and LEVEL_ORDER.get(kind, 3) > LEVEL_ORDER[self.cfg.log_level]:
            return False
        if self.f_search and self.f_search not in text.lower():
            return False
        if self.f_tag and self.f_tag not in tag.lower():
            return False
        return True

    def append_view(self, kind: str, text: str):
        if "errors" not in self.pages or not hasattr(self, "log_box"):
            return
        try:
            tb = self.log_box._textbox
            at_end = self.log_box.yview()[1] > 0.97
            self.log_box.configure(state="normal")
            if kind == "crash" and self._view_n and "FATAL EXCEPTION" in text:
                tb.insert("end", "\n")
            tb.insert("end", text + "\n", kind)
            self._view_n += 1
            cap = self.log_store.maxlen or 5000
            if self._view_n > cap:
                tb.delete("1.0", "501.0")
                self._view_n -= 500
            self.log_box.configure(state="disabled")
            if at_end:
                tb.see("end")
        except tk.TclError:
            pass

    def rerender_log(self):
        if "errors" not in self.pages or not hasattr(self, "log_box"):
            return
        tb = self.log_box._textbox
        self.log_box.configure(state="normal")
        tb.delete("1.0", "end")
        self._view_n = 0
        for kind, text, tag, _raw, noise in self.log_store:
            if self.visible(kind, text, tag, noise):
                if kind == "crash" and self._view_n and "FATAL EXCEPTION" in text:
                    tb.insert("end", "\n")
                tb.insert("end", text + "\n", kind)
                self._view_n += 1
        self.log_box.configure(state="disabled")
        tb.see("end")
        self.render_log_header()

    def on_filter(self):
        self.f_search = self.search_e.get().strip().lower()
        self.f_tag = self.tag_e.get().strip().lower()
        self.rerender_log()

    def on_level(self, value):
        for l in LEVELS:
            if T("lvl." + l) == value:
                self.cfg.log_level = l
        self.save_cfg()
        self.rerender_log()

    def focus_log_search(self):
        self.show_page("errors")
        self.on_err_view(T("tab.errors"))
        self.view_seg.set(T("tab.errors"))
        self.search_e.focus_set()

    def clear_log_data(self):
        self.log_store.clear()
        self.pending.clear()
        self.counts = {"crash": 0, "error": 0, "warn": 0}
        self.noise_n = 0
        self._recent_fatal.clear()
        self._view_n = 0
        try:
            self.log_box.configure(state="normal")
            self.log_box._textbox.delete("1.0", "end")
            self.log_box.configure(state="disabled")
        except Exception:
            pass

    def clear_log(self):
        self.clear_log_data()
        self.render_log_header()

    def on_selected_changed(self):
        self.pids.clear()
        self.clear_log_data()
        self.render_log_header()

    def toggle_pause(self):
        self.paused = not self.paused
        if not self.paused:
            for kind, text, tag, noise in self.pending:
                if self.visible(kind, text, tag, noise):
                    self.append_view(kind, text)
            self.pending.clear()
        self.pause_btn.configure(text=T("btn.resume") if self.paused else T("btn.pause"))
        icons_name = "play" if self.paused else "pause"
        self.pause_btn.configure(image=icons.icon(icons_name, "text", 17))

    def alert(self, text: str):
        if not self.cfg.alerts:
            return
        self.toast(text, "err", 10)
        try:
            self.bell()
        except tk.TclError:
            pass
        if self.page != "errors":
            self._alert_title = True
            self.title("⚠ APKit – " + text)

    # ------------------------------------------------------------------ copiar
    def visible_rows(self) -> list[tuple[str, str]]:
        return [(k, t) for k, t, tag, _r, nz in self.log_store if self.visible(k, t, tag, nz)]

    def copy_log(self):
        rows = self.visible_rows()
        self.clipboard_clear()
        self.clipboard_append("\n".join(t for _, t in rows))
        self.toast(T("msg.copied_n", n=len(rows)), "ok", 3)

    def log_context(self, ev):
        tb = self.log_box._textbox
        idx = tb.index("@%d,%d" % (ev.x, ev.y))
        line = tb.get(idx + " linestart", idx + " lineend")
        items = [dict(text=T("log.copy_line"), icon="copy", command=lambda: (self.clipboard_clear(), self.clipboard_append(line))),
                 dict(text=T("log.filter_tag"), icon="search", command=lambda: self.filter_from_line(line)),
                 dict(text=T("btn.copy_all"), icon="copy", command=self.copy_log)]
        m = PopupMenu(self, items, 240)
        self._menus.append(m)
        m.show(ev.x_root, ev.y_root)

    def filter_from_line(self, line: str):
        m = re.match(r"\d\d:\d\d:\d\d\s+([^:]+):", line)
        if m:
            self.tag_e.delete(0, "end")
            self.tag_e.insert(0, m.group(1).strip())
            self.on_filter()

    # ------------------------------------------------------------------ exportar
    def export_menu(self):
        e = self.selected_entry()
        items = [dict(text=T("exp.txt"), icon="file", command=lambda: self.export_errors_txt()),
                 dict(text=T("exp.txt_all"), icon="file", command=lambda: self.export_errors_txt(True)),
                 dict(text=T("exp.png_log"), icon="image", command=lambda: self.export_errors_png(e)),
                 dict(text=T("exp.png_win"), icon="camera", command=self.export_window_png),
                 dict(text=T("exp.status"), icon="info", command=lambda: self.export_status_txt(e), enabled=bool(e)),
                 dict(text=T("exp.bundle"), icon="box", command=lambda: self.export_bundle(e), enabled=self.device_ready)]
        self._menus.append(popup_below(self.exp_btn, items, 280))

    def _report_text(self, lines: list[str]) -> str:
        e = self.selected_entry()
        pkg = e.package if e else ""
        inst = self.pkg_info.get(pkg)
        apk = self.apk_info.get(pkg)
        return parsers.build_report(
            version=__version__, device=self.dev_info.get("name", ""), android=self.dev_info.get("android", ""),
            serial=self.device.serial if self.device else "", app_name=e.name if e else "", package=pkg,
            installed_version="%s (%s)" % (inst.version_name, inst.version_code) if inst else "",
            apk_version="%s (%s)" % (apk.version_name, apk.version_code) if apk else "", lines=lines)

    def export_errors_txt(self, everything: bool = False):
        """`everything`: inclui o ruído do sistema e ignora os filtros (o relatório completo)."""
        lines = [r for k, t, tag, r, nz in self.log_store if everything or self.visible(k, t, tag, nz)]
        try:
            p = exports.write_report(self._report_text(lines), self.out_label(), "erros")
        except OSError as ex:
            self.dialog(T("dlg.error"), str(ex))
            return
        self.saved_dialog("dlg.report_saved", p)

    def export_errors_png(self, entry=None):
        rows = self.visible_rows() or [("sys", T("log.empty").replace("\n", " "))]
        e = entry or self.selected_entry()
        title = T("log.title", name=e.name) if e else T("log.title_all")
        sub = "%s · %s · APKit %s" % (self.dev_info.get("name", "?"), time.strftime("%Y-%m-%d %H:%M:%S"), __version__)

        def done(p):
            if isinstance(p, Exception):
                self.dialog(T("dlg.error"), str(p))
            else:
                self.saved_dialog("dlg.png_saved", p)

        label_ = e.name if e else self.out_label()
        self.bg(lambda: exports.save_log_png(rows, title, sub, label_), done)

    def export_window_png(self):
        def go():
            try:
                p = exports.save_window_png(self, self.out_label())
            except Exception as ex:
                self.dialog(T("dlg.error"), T("msg.grab_fail", err=str(ex)))
                return
            self.saved_dialog("dlg.png_saved", p)

        self.after(150, go)

    def export_status_txt(self, e):
        if e is None:
            return
        pkg = e.package
        inst, apk = self.pkg_info.get(pkg), self.apk_info.get(pkg)
        # tudo o que vem da interface é lido aqui; o `dumpsys package` (até 25 s) corre fora da thread da interface
        ready, dev_info, serial = self.device_ready, dict(self.dev_info), self.device.serial if self.device else ""
        running, counts = self.is_running(pkg), dict(self.counts)
        tail = "\n".join(t for _, t in self.visible_rows()[-60:])
        self.toast(T("msg.loading"), "info", 30)

        def work():
            det = ""
            d = self.adb.package_details(pkg) if ready else None
            if d:
                det = "Permissões concedidas: %s\nTarget SDK: %s · Min SDK: %s\nInstalada: %s · Actualizada: %s" % (
                    ", ".join(k.split(".")[-1] for k, v in d.runtime.items() if v) or "-", d.target_sdk, d.min_sdk,
                    d.first_install, d.last_update)
            text = exports.app_status_text(
                app_name=e.name, package=pkg, device=dev_info.get("name", ""), android=dev_info.get("android", ""),
                serial=serial, installed="%s (%s)" % (inst.version_name, inst.version_code) if inst else "",
                apk_version="%s (%s)" % (apk.version_name, apk.version_code) if apk else "", running=running,
                counts=counts, details=det)
            text += "\n--- últimas linhas do registo ---\n" + tail + "\n"
            return exports.write_report(text, e.name, "estado")

        def done(p):
            self.toast("")
            if isinstance(p, Exception):
                self.dialog(T("dlg.error"), str(p))
            else:
                self.saved_dialog("dlg.report_saved", p)

        self.bg(work, done)

    def export_bundle(self, e):
        if not self.need_device():
            return
        name = e.name if e else self.out_label()
        pkg = e.package if e else ""
        rows = self.visible_rows()
        info = exports.device_summary(self.dev_info, self.live, self.mem)
        report = self._report_text([r for k, t, tag, r, nz in self.log_store])
        video = getattr(self, "last_video", None)
        self.toast(T("msg.bundling"), "info", 60)

        def done(res):
            self.toast("")
            if isinstance(res, Exception):
                self.dialog(T("dlg.error"), T("msg.bundle_fail", err=str(getattr(res, "detail", res))[-300:]))
                return
            p, warns = res
            self.saved_dialog("dlg.bundle_saved", p)
            if warns:
                self.toast(T("msg.bundle_warn", parts=", ".join(warns)), "warn", 8)

        self.bg(lambda: exports.bug_bundle(self.adb, app_name=name, package=pkg, report_text=report, rows=rows,
                                           device_text=info, video=video), done)

    def shutdown_errors(self):
        if self.logstream:
            self.logstream.stop()

    # ------------------------------------------------------------------ lista de verificação
    def build_checklist(self, f):
        self.chk_frame = ctk.CTkFrame(f, fg_color=th.SURFACE, border_width=1, border_color=th.BORDER, corner_radius=12)
        self.chk_frame.columnconfigure(0, weight=1)
        self.chk_frame.rowconfigure(2, weight=1)
        top = ctk.CTkFrame(self.chk_frame, fg_color="transparent", corner_radius=0)
        top.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        top.columnconfigure(0, weight=1)
        self.chk_title = label(top, "", 15, "bold")
        self.chk_title.grid(row=0, column=0, sticky="w")
        self.chk_count = label(top, "0/0", 13, color=th.MUTED)
        self.chk_count.grid(row=0, column=1, sticky="e")
        self.chk_prog = ctk.CTkProgressBar(self.chk_frame, height=6, corner_radius=3, fg_color=th.RAISED, progress_color=th.accent())
        self.chk_prog.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 6))
        self.chk_prog.set(0)
        self.chk_list = ctk.CTkScrollableFrame(self.chk_frame, fg_color="transparent")
        self.chk_list.grid(row=2, column=0, sticky="nsew", padx=10)
        add = ctk.CTkFrame(self.chk_frame, fg_color="transparent", corner_radius=0)
        add.grid(row=3, column=0, sticky="ew", padx=18, pady=(4, 14))
        self.chk_entry = entry(add, placeholder_text=T("chk.add_ph"))
        self.chk_entry.pack(side="left", fill="x", expand=True)
        self.chk_entry.bind("<Return>", lambda e: self.add_check_item())
        btn(add, T("btn.add_item"), self.add_check_item, "primary", "plus", height=34).pack(side="left", padx=(8, 0))

    def check_version(self, pkg: str) -> str:
        inst = self.pkg_info.get(pkg)
        if inst:
            return inst.version_name or str(inst.version_code)
        apk = self.apk_info.get(pkg)
        return (apk.version_name if apk else "") or ""

    def render_checklist(self, force: bool = False):
        if "errors" not in self.pages or not hasattr(self, "chk_list"):
            return
        e = self.selected_entry()
        if not e:
            self.chk_title.configure(text=T("chk.none"))
            for w in self.chk_list.winfo_children():
                w.destroy()
            self.chk_key = ("", "")
            return
        ver = self.check_version(e.package)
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
            row = ctk.CTkFrame(self.chk_list, fg_color="transparent", corner_radius=0)
            row.pack(fill="x", pady=2)
            row.columnconfigure(0, weight=1)
            done = done_custom.get(iid, False) if custom else self.chk_data["done"].get(iid, False)
            var = tk.BooleanVar(value=bool(done))
            self.chk_vars[iid] = var
            ctk.CTkCheckBox(row, text=text, variable=var, font=F(14), text_color=th.TEXT, fg_color=th.accent(),
                            hover_color=th.accent_hover(), checkmark_color=th.on_accent(), border_color=th.FAINT,
                            checkbox_width=22, checkbox_height=22, corner_radius=6,
                            command=lambda i=iid: self.on_check(i)).grid(row=0, column=0, sticky="w", padx=8, pady=4)
            if custom:
                b = btn(row, "", lambda i=iid: self.del_check(i), "ghost", "x", height=26)
                b.grid(row=0, column=1)
        self.update_progress()

    def update_progress(self):
        total = len(self.chk_vars)
        n = sum(1 for v in self.chk_vars.values() if v.get())
        self.chk_prog.set(n / total if total else 0)
        self.chk_count.configure(text="%d/%d" % (n, total))

    def on_check(self, iid: str):
        v = self.chk_vars[iid].get()
        if iid in cfgmod.DEFAULT_CHECK_IDS:
            self.chk_data["done"][iid] = v
        else:
            for c in self.chk_data["custom"]:
                if c["id"] == iid:
                    c["done"] = v
        pkg, ver = self.chk_key
        cfgmod.save_checklist(pkg, ver, self.chk_data)
        self.update_progress()

    def add_check_item(self):
        text = self.chk_entry.get().strip()
        pkg, ver = self.chk_key
        if not text or not pkg:
            return
        self.chk_data["custom"].append({"id": "c%d" % int(time.time() * 1000), "text": text, "done": False})
        cfgmod.save_checklist(pkg, ver, self.chk_data)
        self.chk_entry.delete(0, "end")
        self.render_checklist(force=True)

    def del_check(self, iid: str):
        pkg, ver = self.chk_key
        self.chk_data["custom"] = [c for c in self.chk_data["custom"] if c["id"] != iid]
        cfgmod.save_checklist(pkg, ver, self.chk_data)
        self.render_checklist(force=True)
