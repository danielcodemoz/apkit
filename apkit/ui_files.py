"""Aba «Ficheiros»: explorador do telemóvel com enviar/receber, nova pasta, apagar e largar ficheiros."""
from __future__ import annotations

import logging
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import customtkinter as ctk
from PIL import ImageTk

import time

from . import icons, parsers, paths, pushq
from . import theme as th
from .adbclient import AdbError
from .i18n import T
from .widgets import F, Flow, PageHeader, PopupMenu, autowrap, btn, entry, label, option, tip

log = logging.getLogger("apkit")

DESTS = [("/sdcard/Download", "places.download"), ("/sdcard/DCIM", "places.dcim"), ("/sdcard/Documents", "places.documents"),
         ("/sdcard/Pictures", "places.pictures"), ("/sdcard/Movies", "places.movies")]

PLACES = [("/sdcard", "places.root"), ("/sdcard/Download", "places.download"), ("/sdcard/DCIM", "places.dcim"),
          ("/sdcard/Pictures", "places.pictures"), ("/sdcard/Movies", "places.movies"),
          ("/sdcard/Documents", "places.documents"), ("/data/local/tmp", "places.tmp"), ("/", "places.fs")]


class FilesMixin:
    def init_files(self):
        self.fpath = "/sdcard"
        self._dir_generation = 0
        self._dir_pending = False
        self.fitems: dict[str, parsers.RemoteFile] = {}
        self._fphotos: dict = {}
        self.fhist: list[str] = []
        self.pq = pushq.PushQueue(self.adb)
        self._pq_job = None
        self._pq_pending: list[tuple[list[str], str]] = []
        self._pq_shown: list = []
        self._pq_gen = -1

    # ------------------------------------------------------------------ página
    def build_page_files(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(5, weight=1)
        hd = PageHeader(f, T("files.title"), T("files.subtitle"))
        hd.grid(row=0, column=0, sticky="ew", padx=th.PAD, pady=(18, 8))
        hd.add(btn(hd.actions, T("files.push"), self.files_push_pick, "primary", "upload", height=th.H_MD))
        hd.add(btn(hd.actions, T("files.pull"), self.files_pull, "secondary", "download", height=th.H_MD))
        hd.add(btn(hd.actions, T("files.mkdir"), self.files_mkdir, "secondary", "folder_open", height=th.H_MD))
        hd.add(btn(hd.actions, T("files.delete"), self.files_delete, "danger", "trash", height=th.H_MD))

        nav = ctk.CTkFrame(f, fg_color="transparent", corner_radius=0)
        nav.grid(row=1, column=0, sticky="ew", padx=th.PAD, pady=(0, 6))
        up = btn(nav, "", self.files_up, "tool", "back", height=th.H_MD)
        up.pack(side="left")
        tip(up, T("files.up"))
        rf = btn(nav, "", lambda: self.files_load(), "tool", "refresh", height=th.H_MD)
        rf.pack(side="left", padx=6)
        tip(rf, T("btn.refresh"))
        self.fpath_e = entry(nav)
        self.fpath_e.pack(side="left", fill="x", expand=True)
        self.fpath_e.bind("<Return>", lambda e: self.files_load(self.fpath_e.get().strip() or "/"))
        self.place_var = tk.StringVar(value=T("files.places"))
        option(nav, [T(k) for _, k in PLACES], self.place_var, command=self.on_place, width=160).pack(side="left", padx=(8, 0))
        btn(nav, T("files.open_pc"), lambda: self.open_folder(paths.app_dir("Ficheiros")), "ghost", "folder", height=th.H_MD).pack(side="left", padx=(6, 0))

        # zona de largar: ficheiros/pastas + destino rápido + botões (quebra em linhas se faltar largura)
        self.dropzone = ctk.CTkFrame(f, fg_color=th.SURFACE, border_width=1, border_color=th.BORDER, corner_radius=10)
        self.dropzone._dropzone = True
        self.dropzone.grid(row=2, column=0, sticky="ew", padx=th.PAD, pady=(0, 6))
        zf = Flow(self.dropzone, gap=th.GAP)
        zf.pack(fill="x", padx=12, pady=8)
        zf.add(ctk.CTkLabel(zf, text="", image=icons.icon("upload", "accent", th.ICON), width=th.ICON))
        zf.add(label(zf, T("push.drop_here"), 13, color=th.MUTED))
        self.dest_var = tk.StringVar(value=T("push.dest_cur"))
        zf.add(label(zf, T("push.dest"), 13, color=th.MUTED))
        zf.add(option(zf, [T("push.dest_cur")] + [T(k) for _, k in DESTS], self.dest_var, width=170))
        zf.add(btn(zf, T("push.files_btn"), self.files_push_pick, "secondary", "file", height=th.H_SM, size=12))
        zf.add(btn(zf, T("push.folder_btn"), self.files_push_folder, "secondary", "folder", height=th.H_SM, size=12))
        self.build_push_panel(f)

        self.fnote = label(f, "", 12, color=th.WARN, anchor="w")
        self.fnote.grid(row=4, column=0, sticky="ew", padx=th.PAD)

        box = ctk.CTkFrame(f, fg_color=th.SURFACE, border_width=1, border_color=th.BORDER, corner_radius=12)
        box._dropzone = True
        box.grid(row=5, column=0, sticky="nsew", padx=th.PAD, pady=(4, th.PAD))
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        self.style_tree()
        self.tree = ttk.Treeview(box, columns=("size", "date"), style="Apk.Treeview", selectmode="extended")
        self.tree.heading("#0", text=T("files.name"), anchor="w")
        self.tree.heading("size", text=T("files.size"), anchor="e")
        self.tree.heading("date", text=T("files.date"), anchor="w")
        sc = self.tk_scale()
        self.tree.column("#0", width=int(380 * sc), stretch=True)
        self.tree.column("size", width=int(120 * sc), anchor="e", stretch=False)
        self.tree.column("date", width=int(180 * sc), anchor="w", stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        sb = ctk.CTkScrollbar(box, command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 4))
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<Double-1>", self.files_dbl)
        self.tree.bind("<Return>", self.files_dbl)
        self.tree.bind("<BackSpace>", lambda e: self.files_up())
        self.tree.bind("<Button-3>", self.files_ctx)
        self._fphotos = {
            "dir": ImageTk.PhotoImage(icons.pil_icon("folder", "accent", int(self.FILE_ICON * sc))),
            "file": ImageTk.PhotoImage(icons.pil_icon("file", "muted", int(self.FILE_ICON * sc))),
        }
        self.register_drop(f)
        self.on_theme(self.files_retheme)
        self.files_load()

    def files_retheme(self):
        """Tema novo: estilo do Treeview, ícones das linhas e cores da fila de envios."""
        self.style_tree()
        for key, name, role in (("dir", "folder", "accent"), ("file", "file", "muted")):
            try:
                self._fphotos[key].paste(icons.pil_icon(name, role, int(self.FILE_ICON * self.tk_scale())))
            except Exception:
                pass
        try:
            self.pq_tree.tag_configure("ok", foreground=th.pick(th.OK))
            self.pq_tree.tag_configure("fail", foreground=th.pick(th.ERR))
            self.pq_tree.tag_configure("run", foreground=th.pick(th.accent()))
        except (AttributeError, tk.TclError):
            pass

    def tk_scale(self) -> float:
        try:
            return float(ctk.ScalingTracker.get_window_scaling(self))
        except Exception:
            return 1.0

    FILE_FONT, FILE_HEAD_FONT, FILE_ROW, FILE_ICON = 15, 14, 44, 26   # px lógicos: a lista de pastas tem de ler-se sem esforço

    def style_tree(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        sc = self.tk_scale()
        bg, fg = th.pick(th.SURFACE), th.pick(th.TEXT)
        fam = th.family()
        for name, fpx, hpx, row in (("Apk.Treeview", self.FILE_FONT, self.FILE_HEAD_FONT, self.FILE_ROW),
                                    ("Apk.Push.Treeview", 13, 13, 32)):
            st.configure(name, background=bg, fieldbackground=bg, foreground=fg, borderwidth=0, rowheight=int(row * sc),
                         font=(fam, -int(round(fpx * sc))), relief="flat")
            st.configure(name + ".Heading", background=th.pick(th.SURFACE2), foreground=th.pick(th.MUTED), relief="flat",
                         font=(fam, -int(round(hpx * sc)), "bold"), borderwidth=0, padding=(int(10 * sc), int(8 * sc)))
            st.map(name, background=[("selected", th.pick(th.accent_soft()))], foreground=[("selected", th.pick(th.TEXT))])
            st.map(name + ".Heading", background=[("active", th.pick(th.RAISED))])
            st.layout(name, [("Treeview.treearea", {"sticky": "nswe"})])

    def set_fnote(self, text: str = ""):
        """Linha de aviso por baixo do filtro: só ocupa espaço quando há algo a dizer."""
        self.fnote.configure(text=text)
        if text:
            self.fnote.grid()
        else:
            self.fnote.grid_remove()

    def files_enter(self):
        if self.device_ready and hasattr(self, "tree") and not self.fitems and not self._dir_pending:
            self.files_load()

    # ------------------------------------------------------------------ navegação
    def on_place(self, value):
        for p, k in PLACES:
            if T(k) == value:
                self.files_load(p)
        self.place_var.set(T("files.places"))

    def files_up(self):
        self.files_load(parsers.parent_remote(self.fpath))

    def invalidate_files(self):
        self._dir_generation += 1
        self._dir_pending = False
        self.fitems.clear()
        if hasattr(self, "tree") and self.tree.winfo_exists():
            self.tree.delete(*self.tree.get_children())
            self.set_fnote("")

    def files_load(self, path: str | None = None):
        self.invalidate_files()
        if path is not None:
            self.fpath = path if path.startswith("/") else "/" + path
        if not hasattr(self, "tree"):
            return
        self.fpath_e.delete(0, "end")
        self.fpath_e.insert(0, self.fpath)
        self.set_fnote("")
        if not self.device_ready:
            self.tree.delete(*self.tree.get_children())
            self.set_fnote(T("msg.need_phone"))
            return
        want, token, serial = self.fpath, self._dir_generation, self.adb.serial
        self._dir_pending = True
        self.set_fnote(T("msg.refreshing"))

        def current():
            return (token == self._dir_generation and self.device_ready and self.adb.serial == serial
                    and want == self.fpath and self.tree.winfo_exists())

        def done(res):
            if not current():
                return
            self._dir_pending = False
            if isinstance(res, AdbError):
                msg = {"ls_permission": T("files.err_perm"), "ls_missing": T("files.err_missing"),
                       "ls_notdir": T("files.err_notdir")}.get(res.code, T("files.err_other", err=res.detail[-120:]))
                self.set_fnote(msg)
                return
            if isinstance(res, Exception):
                self.set_fnote(str(res))
                return
            if not res:
                self.set_fnote(T("files.empty"))
                return
            self._dir_pending = True
            rows = iter(res)

            def paint():
                if not current():
                    return
                deadline = time.perf_counter() + .005
                for _ in range(80):
                    it = next(rows, None)
                    if it is None:
                        self._dir_pending = False
                        self.set_fnote("")
                        return
                    iid = self.tree.insert("", "end", text="  " + it.name, image=self._fphotos["dir" if it.is_dir else "file"],
                                           values=("" if it.is_dir else parsers.human_bytes(it.size), it.date))
                    self.fitems[iid] = it
                    if time.perf_counter() >= deadline:
                        break
                self.set_fnote(f"{len(self.fitems)} / {len(res)}")
                self.after(5, paint)
            paint()

        self.bg(lambda: self.adb.list_dir(want), done)

    def selected_files(self) -> list[parsers.RemoteFile]:
        return [self.fitems[i] for i in self.tree.selection() if i in self.fitems]

    def files_dbl(self, _e=None):
        sel = self.selected_files()
        if not sel:
            return
        it = sel[0]
        full = parsers.join_remote(self.fpath, it.name)
        if it.is_dir:
            self.files_load(full)
        elif it.link and self.need_device():
            # ligação simbólica (ex.: «sdcard -> /storage/self/primary»): se apontar para uma pasta, entra nela
            token = self._dir_generation
            def resolved(result):
                if token == self._dir_generation and self.selected_files() == sel and self.device_ready:
                    if result is True:
                        self.files_load(full)
                    elif result is False:
                        self.files_pull()
            self.bg(lambda: self.adb.is_dir(full), resolved)
        else:
            self.files_pull()

    def files_ctx(self, ev):
        iid = self.tree.identify_row(ev.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
        sel = self.selected_files()
        items = [
            dict(text=T("files.open"), icon="folder_open", command=self.files_dbl, enabled=bool(sel)),
            dict(text=T("files.pull"), icon="download", command=self.files_pull, enabled=bool(sel)),
            dict(text=T("files.copy_path"), icon="copy", enabled=bool(sel), command=lambda: (
                self.clipboard_clear(), self.clipboard_append(parsers.join_remote(self.fpath, sel[0].name)))),
            dict(sep=True),
            dict(text=T("files.push"), icon="upload", command=self.files_push_pick),
            dict(text=T("files.mkdir"), icon="folder_open", command=self.files_mkdir),
            dict(text=T("files.delete"), icon="trash", kind="danger", command=self.files_delete, enabled=bool(sel)),
        ]
        m = PopupMenu(self, items, 230)
        self._menus.append(m)
        m.show(ev.x_root, ev.y_root)

    # ------------------------------------------------------------------ operações
    def dest_dir(self) -> str:
        v = self.dest_var.get() if hasattr(self, "dest_var") else ""
        for p, k in DESTS:
            if T(k) == v:
                return p
        return self.fpath

    def files_push_pick(self):
        ps = filedialog.askopenfilenames(parent=self, title=T("files.push"))  # várias de uma vez
        if ps:
            self.push_files(list(ps), self.dest_dir())

    def files_push_folder(self):
        d = filedialog.askdirectory(parent=self, title=T("push.folder_btn"))
        if d:
            self.push_files([d], self.dest_dir())

    def files_drop(self, files: list[str]):
        self.push_files(files, self.dest_dir())

    def push_files(self, files: list[str], remote_dir: str | None = None):
        """Ficheiros e pastas -> fila de envio (em segundo plano; a interface nunca bloqueia)."""
        if not self.need_device():
            return
        remote_dir = remote_dir or self.dest_dir()
        files = [f for f in files if f and Path(f).exists()]
        if not files:
            self.toast(T("push.nothing"), "warn")
            return
        if self.pq.running:  # um envio de cada vez: o resto fica na fila
            self._pq_pending.append((files, remote_dir))
            self.toast(T("push.queued", n=len(files)), "info", 6)
            return
        self.activity_start("push", T("push.preparing"))

        def work():
            plan = pushq.plan_push(files, remote_dir)
            existing = self.adb.list_names(remote_dir) if plan.tops else set()
            return plan, existing

        def done(res):
            self.activity_end("push")
            if isinstance(res, Exception):
                self.result(False, str(res)[:140])
                return
            plan, existing = res
            conflicts = {n for n, _ in plan.tops if n in existing}
            if conflicts:
                names = ", ".join(sorted(conflicts)[:4]) + (" …" if len(conflicts) > 4 else "")
                ans = self.dialog(T("push.exists_title"), T("push.exists_msg", names=names, n=len(conflicts), dir=remote_dir),
                                  [("replace", T("push.replace"), "danger"), ("both", T("push.keep_both"), "primary"),
                                   ("skip", T("push.skip"), "secondary"), ("cancel", T("btn.cancel"), "ghost")])
                if ans == "cancel":
                    return self._pq_next()
                plan = pushq.apply_policy(plan, conflicts, ans, existing)
            if plan.skipped:
                self.toast(T("push.unreadable", n=len(plan.skipped)), "warn")
            if not any(j.status == "wait" for j in plan.jobs):
                self.toast(T("push.nothing"), "warn")
                return self._pq_next()
            self.pq_begin(plan)

        self.bg(work, done)

    def _pq_next(self):
        if self._pq_pending and not self.pq.running:
            files, d = self._pq_pending.pop(0)
            self.push_files(files, d)

    # -- painel de progresso ---------------------------------------------------
    def build_push_panel(self, f):
        self.pq_panel = ctk.CTkFrame(f, fg_color=th.SURFACE, border_width=1, border_color=th.BORDER, corner_radius=10)
        self.pq_panel.grid(row=3, column=0, sticky="ew", padx=th.PAD, pady=(0, 6))
        pp = self.pq_panel
        pp.columnconfigure(0, weight=1)
        self.pq_title = label(pp, "", 13, "bold", anchor="w")
        self.pq_title.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 4))
        self.pq_btn = btn(pp, T("btn.cancel"), self.pq_cancel, "danger", "x", height=th.H_SM, size=12)
        self.pq_btn.grid(row=0, column=1, padx=(6, 12), pady=(10, 4))
        self.pq_bar = ctk.CTkProgressBar(pp, height=8, progress_color=th.accent(), fg_color=th.RAISED)
        self.pq_bar.set(0)
        self.pq_bar.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=2)
        self.pq_stat = label(pp, "", 12, color=th.MUTED, anchor="w")
        self.pq_stat.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(2, 4))
        self.pq_tree = ttk.Treeview(pp, columns=("size", "st"), style="Apk.Push.Treeview", height=4, selectmode="none")
        self.pq_tree.heading("#0", text=T("files.name"), anchor="w")
        self.pq_tree.heading("size", text=T("files.size"), anchor="e")
        self.pq_tree.heading("st", text=T("push.state"), anchor="w")
        self.pq_tree.column("#0", width=260, stretch=True)
        self.pq_tree.column("size", width=90, anchor="e", stretch=False)
        self.pq_tree.column("st", width=200, anchor="w", stretch=False)
        self.pq_tree.grid(row=3, column=0, columnspan=2, sticky="ew", padx=(8, 8), pady=(0, 8))
        self.pq_tree.tag_configure("ok", foreground=th.pick(th.OK))
        self.pq_tree.tag_configure("fail", foreground=th.pick(th.ERR))
        self.pq_tree.tag_configure("run", foreground=th.pick(th.accent()))
        pp.grid_remove()

    def pq_begin(self, plan):
        if not self.pq.start(plan):
            return
        self._pq_shown = []
        self._pq_gen = self.pq.generation
        if hasattr(self, "pq_panel"):
            self.pq_tree.delete(*self.pq_tree.get_children())
            self.pq_panel.grid()
            self.pq_btn.configure(text=T("btn.cancel"), command=self.pq_cancel)
            for i, (name, size, st, txt) in enumerate(self.pq.rows()):
                self.pq_tree.insert("", "end", iid=str(i), text="  " + name, values=(parsers.human_bytes(size), txt))
                self._pq_shown.append(txt)
        self._pq_tick()

    def pq_cancel(self):
        self.pq.cancel()
        self.toast(T("push.cancelling"), "warn", 4)

    def pq_close(self):
        if hasattr(self, "pq_panel") and not self.pq.running:
            self.pq_panel.grid_remove()

    @staticmethod
    def _fmt_eta(sec: float | None) -> str:
        if sec is None:
            return "—"
        sec = int(sec)
        return "%d:%02d" % (sec // 60, sec % 60) if sec < 3600 else "%d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)

    def _pq_tick(self):
        self._pq_job = None
        s = self.pq.snapshot()
        has_ui = hasattr(self, "pq_panel")
        frac = (s["sent"] / s["total"]) if s["total"] else (1.0 if s["finished"] else 0.0)
        if s["running"]:
            head = T("push.progress", i=min(s["finished_n"] + 1, s["n"]), n=s["n"], a=parsers.human_bytes(s["sent"]),
                     b=parsers.human_bytes(s["total"]))
            stat = T("push.speed", sp=parsers.human_bytes(s["speed"]), eta=self._fmt_eta(s["eta"]), cur=s["current"])
            self._activities["push"] = (T("push.activity", i=min(s["finished_n"] + 1, s["n"]), n=s["n"], pct=int(frac * 100),
                                          sp=parsers.human_bytes(s["speed"])), self.pq.t0)
            self._ensure_spin()
            self.render_activity()
        else:
            head = T("push.done_head", ok=s["ok"], n=s["n"]) if not s["cancelled"] else T("push.cancelled_head", ok=s["ok"], n=s["n"])
            stat = T("push.done_stat", t=self._fmt_eta(s["elapsed"]), sp=parsers.human_bytes(s["sent"] / s["elapsed"] if s["elapsed"] else 0),
                     fail=s["failed"], skip=s["skipped"], dir=s["remote_dir"])
        if has_ui:
            self.pq_title.configure(text=head)
            self.pq_bar.set(min(1.0, frac))
            self.pq_stat.configure(text=stat)
            rows = self.pq.rows()
            cur_iid = None
            for i, (name, size, status, txt) in enumerate(rows):
                if i < len(self._pq_shown) and self._pq_shown[i] == txt:
                    continue
                try:
                    if i >= len(self._pq_shown):
                        self.pq_tree.insert("", "end", iid=str(i), text="  " + name, values=(parsers.human_bytes(size), txt))
                        self._pq_shown.append(txt)
                    else:
                        self.pq_tree.item(str(i), values=(parsers.human_bytes(size), txt))
                        self._pq_shown[i] = txt
                    self.pq_tree.item(str(i), tags=(status,))
                except tk.TclError:
                    pass
                if status == "run":
                    cur_iid = str(i)
            if cur_iid:
                try:
                    self.pq_tree.see(cur_iid)
                except tk.TclError:
                    pass
        if s["running"]:
            self._pq_job = self.after(250, self._pq_tick)
            return
        self._pq_finished(s)

    def _pq_finished(self, s):
        self.activity_end("push")
        if hasattr(self, "pq_panel"):
            self.pq_btn.configure(text=T("btn.close"), command=self.pq_close)
        d = s["remote_dir"]
        if s["cancelled"]:
            self.result(False, T("push.cancelled_head", ok=s["ok"], n=s["n"]))
        elif s["failed"]:
            self.result(False, T("push.fail_line", n=s["failed"], ok=s["ok"]))
            bad = [j for j in self.pq.results() if j.status == "fail"]
            self.dialog(T("dlg.error"), T("files.push_fail", n=len(bad)) + "\n\n" + "\n".join(
                "%s: %s" % (j.name, j.err) for j in bad[:8]) + ("\n…" if len(bad) > 8 else ""))
        else:
            self.result(True, T("push.ok_line", n=s["ok"], dir=d))
        if self.page == "files" and d.rstrip("/") == self.fpath.rstrip("/") or (self.page == "files" and d.startswith(self.fpath.rstrip("/") + "/")):
            self.files_load()
        self._pq_next()

    def files_pull(self):
        sel = self.selected_files()
        if not sel:
            self.toast(T("files.pick_first"), "warn")
            return
        if not self.need_device():
            return
        remotes = [parsers.join_remote(self.fpath, i.name) for i in sel]
        self.toast(T("files.pulling", n=len(remotes)), "info", 120)

        def work():
            out, errs = [], []
            for r in remotes:
                try:
                    out.append(self.adb.pull_remote(r))
                except AdbError as e:
                    errs.append("%s: %s" % (r, e.detail.strip()[-120:]))
            return out, errs

        def done(res):
            self.toast("")
            if isinstance(res, Exception):
                self.dialog(T("dlg.error"), str(res))
                return
            out, errs = res
            if errs:
                self.dialog(T("dlg.error"), T("files.pull_fail") + "\n\n" + "\n".join(errs[:5]))
            if out:
                self.saved_dialog("dlg.files_saved", out[-1])

        self.bg(work, done)

    def files_mkdir(self):
        from . import dialogs

        res = dialogs.form(self, T("files.mkdir"), [dict(key="n", label=T("files.folder_name"), value="")],
                           T("btn.ok"), T("btn.cancel"))
        if not res or not res["n"]:
            return
        name = res["n"].replace("/", "_")
        self.bg(lambda: self.adb.mkdir(parsers.join_remote(self.fpath, name)),
                lambda r: (self.files_load() if (isinstance(r, tuple) and r[0]) else self.dialog(T("dlg.error"), T("files.mkdir_fail"))))

    def files_delete(self):
        sel = self.selected_files()
        if not sel:
            self.toast(T("files.pick_first"), "warn")
            return
        names = ", ".join(i.name for i in sel[:4]) + (" …" if len(sel) > 4 else "")
        if self.dialog(T("files.delete"), T("files.delete_q", names=names, n=len(sel)),
                       [("yes", T("files.delete"), "danger"), ("no", T("btn.cancel"), "ghost")]) != "yes":
            return

        def work():
            bad = []
            for i in sel:
                ok, text = self.adb.remove(parsers.join_remote(self.fpath, i.name), recursive=i.is_dir)
                if not ok:
                    bad.append("%s: %s" % (i.name, text.strip()[-100:]))
            return bad

        def done(bad):
            if isinstance(bad, Exception):
                self.dialog(T("dlg.error"), str(bad))
            elif bad:
                self.dialog(T("dlg.error"), T("files.delete_fail") + "\n\n" + "\n".join(bad[:5]))
            self.files_load()

        self.bg(work, done)
