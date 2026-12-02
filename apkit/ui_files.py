"""Aba «Ficheiros»: explorador do telemóvel com enviar/receber, nova pasta, apagar e largar ficheiros."""
from __future__ import annotations

import logging
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import customtkinter as ctk
from PIL import ImageTk

from . import icons, parsers, paths
from . import theme as th
from .adbclient import AdbError
from .i18n import T
from .widgets import F, PopupMenu, autowrap, btn, entry, label, option, tip

log = logging.getLogger("apkit")

PLACES = [("/sdcard", "places.root"), ("/sdcard/Download", "places.download"), ("/sdcard/DCIM", "places.dcim"),
          ("/sdcard/Pictures", "places.pictures"), ("/sdcard/Movies", "places.movies"),
          ("/sdcard/Documents", "places.documents"), ("/data/local/tmp", "places.tmp"), ("/", "places.fs")]


class FilesMixin:
    def init_files(self):
        self.fpath = "/sdcard"
        self.fitems: dict[str, parsers.RemoteFile] = {}
        self._fphotos: dict = {}
        self.fhist: list[str] = []

    # ------------------------------------------------------------------ página
    def build_page_files(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)
        head = ctk.CTkFrame(f, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=th.PAD, pady=(18, 6))
        head.columnconfigure(0, weight=1)
        t = ctk.CTkFrame(head, fg_color="transparent")
        t.grid(row=0, column=0, sticky="w")
        label(t, T("files.title"), 24, "bold").pack(anchor="w")
        sub = label(t, T("files.subtitle"), 13, color=th.MUTED)
        sub.pack(anchor="w")
        bt = ctk.CTkFrame(head, fg_color="transparent")
        bt.grid(row=0, column=1, sticky="e")
        autowrap(sub, head, bt)
        btn(bt, T("files.push"), self.files_push_pick, "primary", "upload", height=36).pack(side="left", padx=3)
        btn(bt, T("files.pull"), self.files_pull, "secondary", "download", height=36).pack(side="left", padx=3)
        btn(bt, T("files.mkdir"), self.files_mkdir, "secondary", "folder_open", height=36).pack(side="left", padx=3)
        btn(bt, T("files.delete"), self.files_delete, "danger", "trash", height=36).pack(side="left", padx=3)

        nav = ctk.CTkFrame(f, fg_color="transparent")
        nav.grid(row=1, column=0, sticky="ew", padx=th.PAD, pady=(0, 6))
        up = btn(nav, "", self.files_up, "tool", "back", height=34)
        up.pack(side="left")
        tip(up, T("files.up"))
        rf = btn(nav, "", lambda: self.files_load(), "tool", "refresh", height=34)
        rf.pack(side="left", padx=6)
        tip(rf, T("btn.refresh"))
        self.fpath_e = entry(nav)
        self.fpath_e.pack(side="left", fill="x", expand=True)
        self.fpath_e.bind("<Return>", lambda e: self.files_load(self.fpath_e.get().strip() or "/"))
        self.place_var = tk.StringVar(value=T("files.places"))
        option(nav, [T(k) for _, k in PLACES], self.place_var, command=self.on_place, width=160).pack(side="left", padx=(8, 0))
        btn(nav, T("files.open_pc"), lambda: self.open_folder(paths.app_dir("Ficheiros")), "ghost", "folder", height=34).pack(side="left", padx=(6, 0))

        self.fnote = label(f, "", 12, color=th.WARN, anchor="w")
        self.fnote.grid(row=2, column=0, sticky="ew", padx=th.PAD)

        box = ctk.CTkFrame(f, fg_color=th.SURFACE, border_width=1, border_color=th.BORDER, corner_radius=12)
        box.grid(row=3, column=0, sticky="nsew", padx=th.PAD, pady=(4, th.PAD))
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        self.style_tree()
        self.tree = ttk.Treeview(box, columns=("size", "date"), style="Apk.Treeview", selectmode="extended")
        self.tree.heading("#0", text=T("files.name"), anchor="w")
        self.tree.heading("size", text=T("files.size"), anchor="e")
        self.tree.heading("date", text=T("files.date"), anchor="w")
        self.tree.column("#0", width=380, stretch=True)
        self.tree.column("size", width=100, anchor="e", stretch=False)
        self.tree.column("date", width=150, anchor="w", stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        sb = ctk.CTkScrollbar(box, command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 4))
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<Double-1>", self.files_dbl)
        self.tree.bind("<Return>", self.files_dbl)
        self.tree.bind("<BackSpace>", lambda e: self.files_up())
        self.tree.bind("<Button-3>", self.files_ctx)
        self._fphotos = {
            "dir": ImageTk.PhotoImage(icons.pil_icon("folder", "accent", 18)),
            "file": ImageTk.PhotoImage(icons.pil_icon("file", "muted", 18)),
        }
        self.register_drop(f)
        self.files_load()

    def style_tree(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        bg, fg = th.pick(th.SURFACE), th.pick(th.TEXT)
        st.configure("Apk.Treeview", background=bg, fieldbackground=bg, foreground=fg, borderwidth=0, rowheight=30,
                     font=(th.FONT or "TkDefaultFont", 11), relief="flat")
        st.configure("Apk.Treeview.Heading", background=th.pick(th.SURFACE2), foreground=th.pick(th.MUTED), relief="flat",
                     font=(th.FONT or "TkDefaultFont", 10, "bold"), borderwidth=0, padding=(8, 6))
        st.map("Apk.Treeview", background=[("selected", th.pick(th.accent_soft()))], foreground=[("selected", th.pick(th.TEXT))])
        st.map("Apk.Treeview.Heading", background=[("active", th.pick(th.RAISED))])
        st.layout("Apk.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    def files_enter(self):
        if self.device_ready and hasattr(self, "tree") and not self.fitems:
            self.files_load()

    # ------------------------------------------------------------------ navegação
    def on_place(self, value):
        for p, k in PLACES:
            if T(k) == value:
                self.files_load(p)
        self.place_var.set(T("files.places"))

    def files_up(self):
        self.files_load(parsers.parent_remote(self.fpath))

    def files_load(self, path: str | None = None):
        if path is not None:
            self.fpath = path if path.startswith("/") else "/" + path
        if not hasattr(self, "tree"):
            return
        self.fpath_e.delete(0, "end")
        self.fpath_e.insert(0, self.fpath)
        self.fnote.configure(text="")
        if not self.device_ready:
            self.tree.delete(*self.tree.get_children())
            self.fnote.configure(text=T("msg.need_phone"))
            return
        want = self.fpath

        def done(res):
            if want != self.fpath:
                return
            self.tree.delete(*self.tree.get_children())
            self.fitems = {}
            if isinstance(res, AdbError):
                msg = {"ls_permission": T("files.err_perm"), "ls_missing": T("files.err_missing"),
                       "ls_notdir": T("files.err_notdir")}.get(res.code, T("files.err_other", err=res.detail[-120:]))
                self.fnote.configure(text=msg)
                return
            if isinstance(res, Exception):
                self.fnote.configure(text=str(res))
                return
            for it in res:
                iid = self.tree.insert("", "end", text="  " + it.name, image=self._fphotos["dir" if it.is_dir else "file"],
                                       values=("" if it.is_dir else parsers.human_bytes(it.size), it.date))
                self.fitems[iid] = it
            if not res:
                self.fnote.configure(text=T("files.empty"))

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
            self.bg(lambda: self.adb.is_dir(full), lambda r: self.files_load(full) if r is True else self.files_pull())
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
    def files_push_pick(self):
        ps = filedialog.askopenfilenames(parent=self, title=T("files.push"))
        if ps:
            self.push_files(list(ps), self.fpath)

    def files_drop(self, files: list[str]):
        self.push_files(files, self.fpath)

    def push_files(self, files: list[str], remote_dir: str):
        if not self.need_device():
            return
        files = [f for f in files if Path(f).exists()]
        if not files:
            return
        self.toast(T("files.pushing", n=len(files), dir=remote_dir), "info", 60)

        def work():
            res = []
            for f in files:
                ok, text = self.adb.push_to(f, remote_dir)
                res.append((Path(f).name, ok, text))
            return res

        def done(res):
            self.toast("")
            if isinstance(res, Exception):
                self.dialog(T("dlg.error"), str(res))
                return
            bad = [r for r in res if not r[1]]
            if bad:
                self.dialog(T("dlg.error"), T("files.push_fail", n=len(bad)) + "\n\n" + "\n".join(
                    "%s: %s" % (n, t.strip().splitlines()[-1] if t.strip() else "?") for n, _, t in bad[:5]))
            else:
                self.toast(T("files.pushed", n=len(res), dir=remote_dir), "ok", 6)
            if self.page == "files" and remote_dir.rstrip("/") == self.fpath.rstrip("/"):
                self.files_load()

        self.bg(work, done)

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
