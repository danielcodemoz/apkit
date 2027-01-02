"""Installation history browser. All UI work stays on Tk's thread."""
from datetime import datetime
from tkinter import ttk
import customtkinter as ctk

from . import dialogs, history, theme as th
from .widgets import label, entry, btn, tip
from .i18n import T


class HistoryDialog(dialogs.Dialog):
    def __init__(self, app, package=""):
        super().__init__(app, T("hist.title"), width=790)
        self.rows = []
        self.busy = False
        self.job = None
        self.on_close = self.cancel_filter
        self.package = package
        label(self.body, T("hist.note"), color=th.MUTED).pack(fill="x")
        bar = ctk.CTkFrame(self.body, fg_color="transparent")
        bar.pack(fill="x", pady=(10, 8))
        self.reload_btn = btn(bar, "", self.reload, "tool", "refresh")
        self.reload_btn.pack(side="right", padx=(8, 0))
        tip(self.reload_btn, T("btn.refresh"))
        self.query = entry(bar, placeholder_text=T("hist.filter"))
        self.query.pack(side="left", fill="x", expand=True)
        self.query.bind("<KeyRelease>", self.filter_later, add="+")
        if package:
            self.query.insert(0, package)
        app.style_tree()
        box = ctk.CTkFrame(self.body, fg_color=th.SURFACE)
        box.pack(fill="both", expand=True)
        sc = app.tk_scale()
        fields = ("app", "version", "code", "device", "date")
        self.table = ttk.Treeview(box, columns=fields, show="headings", style="Apk.Push.Treeview",
                                  height=max(3, min(9, int((app.logical_screen()[1]-345)/32))), selectmode="browse")
        for name, width in zip(fields, (184, 120, 90, 146, 166)):
            self.table.heading(name, text=T("hist." + name), anchor="w")
            self.table.column(name, width=int(width*sc), minwidth=int(48*sc))
        scroll = ctk.CTkScrollbar(box, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.select)
        self.detail = label(self.body, "", 12, color=th.MUTED, wraplength=680, justify="left", height=40)
        self.detail.pack(fill="x", pady=(4, 0))
        self.status = label(self.body, "", 13, "bold")
        self.status.pack(fill="x")
        self.button(T("btn.close"), kind="secondary")
        self.remove = self.button(T("hist.remove"), kind="secondary", icon="trash", keep=True,
                                  command=lambda: self.erase("one"))
        self.by_app = self.button(T("hist.package"), kind="secondary", keep=True, command=lambda: self.erase("app"))
        self.clear = self.button(T("hist.clear"), kind="danger", keep=True, command=lambda: self.erase("all"))
        self.reload()

    def cancel_filter(self):
        if self.job is not None:
            self.after_cancel(self.job)
            self.job = None

    def filter_later(self, _event):
        self.cancel_filter()
        self.job = self.after(120, self.render)

    def reload(self, ids=()):
        if self.busy:
            return
        self.busy = True
        self.cancel_filter()
        self.select()
        self.reload_btn.configure(state="disabled")

        def work():
            if ids:
                history.forget(ids)
            return history.recent()

        def done(result):
            if not self.winfo_exists():
                return
            self.busy = False
            self.reload_btn.configure(state="normal")
            self.rows = [] if isinstance(result, Exception) else result
            self.render()
            if isinstance(result, Exception):
                self.status.configure(text=T("hist.error"))
        self.parent.bg(work, done)

    def render(self):
        self.cancel_filter()
        q = self.query.get().strip().casefold()
        rows = [r for r in self.rows if not q or q in " ".join(str(v) for v in tuple(r)[1:]).casefold()]
        self.table.delete(*self.table.get_children())
        self.visible = {str(r["id"]): r for r in rows}
        for key, row in self.visible.items():
            stamp = datetime.fromisoformat(row["stamp"]).strftime("%d/%m/%Y %H:%M:%S")
            self.table.insert("", "end", iid=key, values=(row["label"], row["version"] or "—",
                              row["code"] or "—", row["model"] or "—", stamp))
        if rows:
            self.table.selection_set(str(rows[0]["id"]))
            msg = T("hist.count", n=len(rows), apps=len({r["package"] for r in rows}),
                    versions=len({(r["package"],r["version"],r["code"]) for r in rows}))
        else:
            msg = T("hist.empty" if self.rows else "hist.none")
        self.status.configure(text=msg)
        self.select()

    def selected(self):
        keys = self.table.selection()
        return self.visible.get(keys[0]) if keys else None

    def select(self, _event=None):
        row = self.selected()
        self.detail.configure(text="   ·   ".join([row["package"], row["version"] or "—", row["code"] or "—"]) if row else "")
        for button in (self.remove, self.by_app):
            button.configure(state="normal" if row and not self.busy else "disabled")
        self.clear.configure(state="normal" if self.rows and not self.busy else "disabled")

    def erase(self, scope):
        row = self.selected()
        if self.busy or (scope != "all" and not row):
            return
        if scope == "all":
            targets, desc = self.rows, T("hist.clear")
        elif scope == "app":
            targets, desc = [r for r in self.rows if r["package"] == row["package"]], row["package"]
        else:
            targets, desc = [row], f"{row['package']}  {row['version']}  ({row['code']})"
        if not targets:
            return
        answer = dialogs.ask(self, T("hist.title"), desc + "\n\n" + T("hist.ask", n=len(targets)),
                             [("yes", T("hist.yes"), "danger"), ("no", T("btn.cancel"), "secondary")])
        self.grab_set()
        if answer == "yes":
            self.reload(tuple(r["id"] for r in targets))
