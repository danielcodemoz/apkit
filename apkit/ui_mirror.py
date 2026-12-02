"""Coluna fixa do ecrã espelhado (scrcpy embebido), barra de botões, menu de contexto, captura e gravação."""
from __future__ import annotations

import io
import logging
import time
import tkinter as tk
from pathlib import Path

import customtkinter as ctk
from PIL import Image

from . import clip, dialogs, embed, icons, parsers, paths, tools
from . import theme as th
from .adbclient import AdbError, Recorder, RecorderError, ScrcpyRecorder
from .i18n import T, get_lang
from .mirror import MirrorSession
from .widgets import F, PopupMenu, btn, label, tip

log = logging.getLogger("apkit")
MIRROR_W = 372


class MirrorMixin:
    SCRCPY_KEYS = [
        ("Alt+F", "scs.full"), ("Alt+R", "scs.rotate"), ("Alt+O / Alt+Shift+O", "scs.screen"),
        ("Alt+B / Alt+H / Alt+S", "scs.nav"), ("Alt+↑ / Alt+↓", "scs.vol"), ("Alt+P", "scs.power"),
        ("Alt+N", "scs.notif"), ("Alt+C / Alt+V", "scs.clip"), ("Ctrl+clique", "scs.pinch"),
        ("Roda do rato", "scs.wheel"), ("Botão do meio", "scs.middle"),
    ]

    def init_mirror(self):
        self.msession: MirrorSession | None = None
        self.m_state = "idle"
        self.m_error = ""
        self.orient = 0
        self.rec = None
        self.rec_busy = False
        self.last_video: Path | None = None
        self._thumb = None
        self._fs_win = None
        self.touches_on = False
        self._rc_prev = False
        self._fast_started = False
        self._box = (0, 0)

    # ------------------------------------------------------------------ construção
    def build_mirror_column(self, parent):
        self.mcol = ctk.CTkFrame(parent, width=MIRROR_W, fg_color=th.SURFACE, corner_radius=0)
        self.mcol.grid_propagate(False)
        self.mcol.rowconfigure(1, weight=1)
        self.mcol.columnconfigure(0, weight=1)
        self.msep = ctk.CTkFrame(parent, width=1, fg_color=th.BORDER, corner_radius=0)
        head = ctk.CTkFrame(self.mcol, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 4))
        head.columnconfigure(0, weight=1)
        label(head, T("mir.title"), 15, "bold").grid(row=0, column=0, sticky="w")
        hide = btn(head, T("btn.hide"), self.toggle_mirror_panel, "ghost", "eye_off", height=28, size=12)
        hide.grid(row=0, column=1, sticky="e")
        self.m_sub = label(head, "", 12, color=th.MUTED)
        self.m_sub.grid(row=1, column=0, columnspan=2, sticky="w")

        self.mir_area = ctk.CTkFrame(self.mcol, fg_color="transparent")
        self.mir_area.grid(row=1, column=0, sticky="nsew", padx=10, pady=6)
        self.bezel = ctk.CTkFrame(self.mir_area, fg_color=th.MIRROR_BG, border_color=th.BORDER, border_width=2, corner_radius=22)
        self.host = tk.Frame(self.bezel, bg=th.pick(th.MIRROR_BG), highlightthickness=0, bd=0)
        self.mir_ph = tk.Label(self.host, text="", bg=th.pick(th.MIRROR_BG), fg=th.pick(th.MUTED), justify="center",
                               font=(th.FONT or "TkDefaultFont", 11), wraplength=220)
        self.mir_ph.place(relx=0.5, rely=0.5, anchor="center")
        self.mir_retry = btn(self.host, T("mir.retry"), self.start_mirror, "secondary", "refresh", height=30, size=12)
        self.mir_area.bind("<Configure>", lambda e: self.layout_mirror())
        for w in (self.host, self.mir_ph):
            w.bind("<Button-3>", lambda e: self.mirror_context(e.x_root, e.y_root))

        tb = ctk.CTkFrame(self.mcol, fg_color="transparent")
        tb.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 2))
        self.tool_btns: dict[str, ctk.CTkButton] = {}

        def add(row, key, ic, cmd, tp, kind="tool"):
            b = btn(row, "", cmd, kind, ic, height=36)
            b.pack(side="left", padx=3)
            tip(b, tp)
            self.tool_btns[key] = b
            return b

        r1 = ctk.CTkFrame(tb, fg_color="transparent")
        r1.pack(pady=3)
        add(r1, "back", "back", lambda: self.press("back"), T("tool.back"))
        add(r1, "home", "home", lambda: self.press("home"), T("tool.home"))
        add(r1, "recents", "recents", lambda: self.press("recents"), T("tool.recents"))
        ctk.CTkFrame(r1, width=10, height=1, fg_color="transparent").pack(side="left")
        add(r1, "vol_down", "volume_down", lambda: self.press("vol_down"), T("tool.vol_down"))
        add(r1, "vol_up", "volume_up", lambda: self.press("vol_up"), T("tool.vol_up"))
        add(r1, "power", "power", lambda: self.press("power"), T("tool.power"))
        r2 = ctk.CTkFrame(tb, fg_color="transparent")
        r2.pack(pady=3)
        add(r2, "rotate", "rotate", self.rotate_screen, T("tool.rotate"))
        add(r2, "screen", "screen_off", self.toggle_screen, T("tool.screen"))
        add(r2, "notif", "alert", self.notifications, T("tool.notif"))
        ctk.CTkFrame(r2, width=10, height=1, fg_color="transparent").pack(side="left")
        add(r2, "shot", "camera", self.take_screenshot, T("btn.screenshot"))
        self.rec_btn = add(r2, "rec", "record", self.toggle_record, T("btn.rec_start"))
        add(r2, "full", "fullscreen", self.toggle_fullscreen, T("tool.fullscreen"))
        add(r2, "more", "more", lambda: self.mirror_context_at(self.tool_btns["more"]), T("tool.more"))

        self.m_foot = ctk.CTkFrame(self.mcol, fg_color="transparent")
        self.m_foot.grid(row=3, column=0, sticky="ew", padx=16, pady=(2, 12))
        self.thumb_lbl = ctk.CTkLabel(self.m_foot, text="", width=1)
        self.thumb_lbl.pack(side="left")
        self.rec_lbl = label(self.m_foot, "", 12, color=th.MUTED)
        self.rec_lbl.pack(side="left", padx=6)
        btn(self.m_foot, T("btn.open_folder"), lambda: self.open_folder(paths.app_dir(self.out_label())), "ghost", "folder",
            height=28, size=12).pack(side="right")
        self.register_drop(self.mcol)
        self.apply_mirror_visibility(initial=True)
        if not self._fast_started:
            self._fast_started = True
            self.after(100, self.mirror_fast)
        if self._thumb is not None:
            self.thumb_lbl.configure(image=self._thumb)

    # ------------------------------------------------------------------ visibilidade
    def apply_mirror_visibility(self, initial: bool = False):
        if self.cfg.mirror_visible:
            self.msep.grid(row=0, column=1, sticky="ns")
            self.mcol.grid(row=0, column=2, sticky="ns")
            self.body.columnconfigure(2, weight=0)
        else:
            self.mcol.grid_forget()
            self.msep.grid_forget()
        if hasattr(self, "mirror_btn"):
            on = self.cfg.mirror_visible
            self.mirror_btn.configure(text=T("btn.mirror_hide") if on else T("btn.mirror_show"),
                                      image=icons.icon("eye_off" if on else "eye", "text", 17))

    def toggle_mirror_panel(self):
        self.cfg.mirror_visible = not self.cfg.mirror_visible
        self.save_cfg()
        self.apply_mirror_visibility()
        if self.cfg.mirror_visible:
            self.after(100, self.maybe_auto_mirror)
        else:
            self.stop_mirror()
        self.render_mirror_state()

    def mirror_wanted(self) -> bool:
        return bool(self.cfg.mirror_visible and self.device_ready)

    def mirror_alive(self) -> bool:
        return bool(self.msession and self.msession.alive)

    def maybe_auto_mirror(self):
        if self.cfg.mirror_visible and self.cfg.mirror_auto_open and self.device_ready and not self.mirror_alive():
            self.start_mirror()

    def on_device_connected(self):
        self.files_loaded_once = False
        self.maybe_auto_mirror()
        self.refresh_quick()
        self.render_mirror_state()

    def on_device_lost(self):
        self.stop_mirror()
        if self.rec and not self.rec_busy:
            self.finish_record(lost=True)
        self.toast(T("msg.device_lost"), "warn", 8)
        self.render_mirror_state()

    # ------------------------------------------------------------------ arrancar/parar
    def start_mirror(self):
        if self.mirror_alive():
            return
        if not self.device_ready:
            self.m_state, self.m_error = "idle", ""
            self.render_mirror_state()
            return
        if not tools.find_tool("scrcpy", refresh=True):
            self.m_state = "missing"
            self.render_mirror_state()
            return
        if not self.cfg.mirror_visible:
            self.cfg.mirror_visible = True
            self.apply_mirror_visibility()
        self.layout_mirror()
        self.update_idletasks()
        s = MirrorSession(self.device.serial, self.adb.path, self.host, dict(vars(self.cfg)))
        try:
            s.start()
        except Exception as ex:
            log.exception("mirror start")
            self.m_state, self.m_error = "failed", str(ex)
            self.render_mirror_state()
            return
        self.msession = s
        self.m_state, self.m_error = "starting", ""
        self.render_mirror_state()

    def stop_mirror(self):
        s, self.msession = self.msession, None
        if s:
            s.stop()
        if self.m_state in ("starting", "embedded", "floating"):
            self.m_state = "idle"
        self.render_mirror_state()

    def restart_mirror(self):
        self.stop_mirror()
        self.after(300, self.start_mirror)

    def shutdown_mirror(self):
        if self.msession:
            self.msession.stop()
        if self.rec:
            try:
                self.rec.abort()
            except Exception:
                pass

    # ------------------------------------------------------------------ ciclo rápido (60 ms)
    def mirror_fast(self):
        try:
            s = self.msession
            if s:
                st = s.poll()
                if st != self.m_state and st in ("embedded", "floating", "exited"):
                    if st == "exited":
                        self.on_mirror_exit(s)
                    else:
                        self.m_state = st
                        self.layout_mirror()
                        self.render_mirror_state()
                elif st == "embedded":
                    pass
            self.poll_right_click()
        except Exception:
            log.exception("mirror_fast")
        if not self._stop.is_set():
            self.after(60, self.mirror_fast)

    def mirror_tick(self):
        pass

    def on_mirror_exit(self, s: MirrorSession):
        self.msession = None
        early = time.time() - s.t0 < 10
        if s.returncode not in (0, -15, None) and early:
            self.m_state, self.m_error = "failed", s.tail() or "—"
        else:
            self.m_state, self.m_error = "idle", ""
        self.render_mirror_state()

    def on_orientation(self, o):
        if o is not None and o != self.orient:
            self.orient = o
            self.layout_mirror()

    def device_wh(self) -> tuple[int, int]:
        wh = self.dev_info.get("wh") or (1080, 2400)
        w, h = wh
        if self.orient in (1, 3):
            w, h = h, w
        return int(w), int(h)

    def layout_mirror(self):
        """Mantém a proporção do telemóvel dentro da coluna e ajusta a janela do scrcpy."""
        if not hasattr(self, "mir_area") or not self.mir_area.winfo_exists():
            return
        aw, ah = self.mir_area.winfo_width(), self.mir_area.winfo_height()
        if aw < 50 or ah < 50:
            return
        pad = 10
        dw, dh = self.device_wh()
        w, h = parsers.fit_aspect(aw - 2 * pad - 4, ah - 2 * pad - 4, dw, dh)
        W, H = w + 2 * pad, h + 2 * pad
        self.bezel.configure(width=W, height=H)
        self.bezel.place(x=(aw - W) // 2, y=max((ah - H) // 2, 0))
        self.host.place(x=pad, y=pad, width=w, height=h)
        self._box = (w, h)
        if self.msession:
            self.msession.fit(w, h)

    # ------------------------------------------------------------------ estado
    def render_mirror_state(self):
        if not hasattr(self, "m_sub") or not self.m_sub.winfo_exists():
            return
        col, title, hint = self.status_summary()
        self.m_sub.configure(text=title)
        st = self.m_state
        txt, retry = "", False
        if not self.device_ready:
            txt = T("mir.no_phone")
        elif st == "missing":
            txt = T("msg.scrcpy_missing")
        elif st == "failed":
            txt, retry = T("mir.failed", out=(self.m_error or "-")[-260:]), True
        elif st == "starting":
            txt = T("mir.starting")
        elif st == "floating":
            txt = T("mir.floating") if embed.IS_WIN else T("mir.linux")
            retry = embed.IS_WIN
        elif st == "embedded":
            txt = ""
        else:
            txt = T("mir.idle")
            retry = True
        self.mir_ph.configure(text=txt)
        if txt:
            self.mir_ph.place(relx=0.5, rely=0.42, anchor="center")
        else:
            self.mir_ph.place_forget()
        if retry and self.device_ready:
            self.mir_retry.place(relx=0.5, rely=0.62, anchor="center")
        else:
            self.mir_retry.place_forget()
        en = "normal" if self.device_ready else "disabled"
        for k, b in self.tool_btns.items():
            if k != "more":
                b.configure(state=en)
        self.render_rec()

    # ------------------------------------------------------------------ teclas e atalhos do telemóvel
    def press(self, key: str):
        if not self.need_device():
            return
        self.bg(lambda: self.adb.key(key), None)

    def notifications(self):
        if self.need_device():
            self.bg(lambda: self.adb.statusbar("expand-notifications"), None)

    def quick_settings(self):
        if self.need_device():
            self.bg(lambda: self.adb.statusbar("expand-settings"), None)

    def rotate_screen(self):
        if not self.need_device():
            return
        nxt = (self.orient + 1) % 4
        self.bg(lambda: self.adb.set_rotation(str(nxt)), lambda r: (setattr(self, "orient", nxt), self.layout_mirror()))

    def toggle_screen(self):
        if not self.need_device():
            return

        def work():
            on = self.adb.screen_on()
            return self.adb.set_screen(not on if on is not None else False)

        self.bg(work, None)

    def toggle_touches(self):
        self.touches_on = not self.touches_on
        self.bg(lambda: self.adb.set_show_touches(self.touches_on), None)
        self.toast(T("msg.touches_on" if self.touches_on else "msg.touches_off"), "info", 2)

    # ------------------------------------------------------------------ ecrã inteiro
    def toggle_fullscreen(self):
        if self._fs_win is not None:
            return self.exit_fullscreen()
        s = self.msession
        if not (s and s.state == "embedded"):
            self.toast(T("msg.fs_unavailable"), "warn", 4)
            return
        w = tk.Toplevel(self)
        w.configure(bg="black")
        w.attributes("-fullscreen", True)
        w.bind("<Escape>", lambda e: self.exit_fullscreen())
        w.bind("<F11>", lambda e: self.exit_fullscreen())
        fr = tk.Frame(w, bg="black")
        fr.pack(fill="both", expand=True)
        tk.Label(w, text=T("mir.fs_hint"), bg="black", fg="#888", font=(th.FONT or "TkDefaultFont", 10)).place(x=12, y=8)
        w.update()
        self._fs_win = (w, fr)
        s.rehost(fr)
        fr.bind("<Configure>", lambda e: s.fit(e.width, e.height))
        w.protocol("WM_DELETE_WINDOW", self.exit_fullscreen)

    def exit_fullscreen(self):
        fs, self._fs_win = self._fs_win, None
        if not fs:
            return
        w, fr = fs
        if self.msession:
            self.msession.rehost(self.host)
            self.layout_mirror()
        try:
            w.destroy()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ botão direito
    def poll_right_click(self):
        s = self.msession
        if not (s and s.state == "embedded" and self.cfg.right_click == "menu" and s.win.ok):
            self._rc_prev = False
            return
        down = s.win.right_button_down()
        if down and not self._rc_prev:
            x, y = s.win.cursor_pos()
            if s.win.window_at(x, y) == s.hwnd:
                self.mirror_context(x, y)
        self._rc_prev = down

    def device_point_at(self, x_root: int, y_root: int) -> tuple[int, int] | None:
        try:
            hx, hy = self.host.winfo_rootx(), self.host.winfo_rooty()
            w, h = self.host.winfo_width(), self.host.winfo_height()
        except tk.TclError:
            return None
        if not (hx <= x_root < hx + w and hy <= y_root < hy + h):
            return None
        dw, dh = self.device_wh()
        return parsers.device_point(x_root - hx, y_root - hy, w, h, dw, dh)

    def mirror_context_at(self, widget):
        widget.update_idletasks()
        self.mirror_context(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height() + 4, use_point=False)

    def mirror_context(self, x: int, y: int, use_point: bool = True):
        pt = self.device_point_at(x, y) if use_point else None
        d = self.device_ready
        rec_on = self.rec is not None
        items = [
            dict(header=T("ctx.nav") + ("  ·  %d, %d" % pt if pt else "")),
            dict(text=T("tool.back"), icon="back", command=lambda: self.press("back"), enabled=d),
            dict(text=T("tool.home"), icon="home", command=lambda: self.press("home"), enabled=d),
            dict(text=T("tool.recents"), icon="recents", command=lambda: self.press("recents"), enabled=d),
            dict(sep=True),
            dict(text=T("btn.screenshot"), icon="camera", command=self.take_screenshot, enabled=d),
            dict(text=T("btn.rec_stop_short") if rec_on else T("btn.rec_start"), icon="stop" if rec_on else "record",
                 command=self.toggle_record, enabled=d),
            dict(text=T("ctx.copy_screen"), icon="copy", command=self.copy_screen, enabled=d),
            dict(sep=True),
            dict(text=T("tool.rotate"), icon="rotate", command=self.rotate_screen, enabled=d),
            dict(text=T("tool.screen"), icon="screen_off", command=self.toggle_screen, enabled=d),
            dict(text=T("ctx.lock"), icon="power", command=lambda: self.press("sleep"), enabled=d),
            dict(text=T("tool.notif"), icon="alert", command=self.notifications, enabled=d),
            dict(text=T("ctx.quick"), icon="settings", command=self.quick_settings, enabled=d),
            dict(sep=True),
            dict(text=T("ctx.paste"), icon="copy", command=self.paste_dialog, enabled=d),
            dict(text=T("ctx.link"), icon="link", command=self.link_dialog, enabled=d),
            dict(sep=True),
            dict(text=T("ctx.inspect"), icon="search", command=lambda: self.inspect_at(pt), enabled=d and pt is not None),
            dict(text=T("ctx.color"), icon="palette", command=lambda: self.pick_color(pt), enabled=d and pt is not None),
            dict(text=T("ctx.coords"), icon="cursor", command=lambda: self.copy_coords(pt), enabled=pt is not None),
            dict(sep=True),
            dict(text=T("ctx.touches"), icon="touch", check=self.touches_on, command=self.toggle_touches, enabled=d),
            dict(text=T("tool.vol_up"), icon="volume_up", command=lambda: self.press("vol_up"), enabled=d),
            dict(text=T("tool.vol_down"), icon="volume_down", command=lambda: self.press("vol_down"), enabled=d),
            dict(text=T("ctx.on_top"), icon="pin", check=self.cfg.always_on_top, command=self.toggle_on_top),
            dict(text=T("tool.fullscreen"), icon="fullscreen", command=self.toggle_fullscreen),
        ]
        m = PopupMenu(self, items, 270)
        self._menus.append(m)
        m.show(x, y)

    def copy_coords(self, pt):
        if pt:
            self.clipboard_clear()
            self.clipboard_append("%d, %d" % pt)
            self.toast(T("msg.copied_coords", x=pt[0], y=pt[1]), "ok", 3)

    def pick_color(self, pt):
        if not pt:
            return

        def work():
            im = Image.open(io.BytesIO(self.adb.screencap_bytes())).convert("RGB")
            dw, dh = self.device_wh()
            x = min(int(pt[0] / max(dw, 1) * im.width), im.width - 1)
            y = min(int(pt[1] / max(dh, 1) * im.height), im.height - 1)
            return "#%02X%02X%02X" % im.getpixel((x, y))

        def done(c):
            if isinstance(c, Exception):
                self.dialog(T("dlg.error"), T("msg.color_fail", err=str(getattr(c, "detail", c))[-200:]))
                return
            self.clipboard_clear()
            self.clipboard_append(c)
            self.toast(T("msg.color_copied", c=c, x=pt[0], y=pt[1]), "ok", 8)

        self.bg(work, done)

    def inspect_at(self, pt):
        if not pt:
            return
        self.toast(T("msg.inspecting"), "info", 20)

        def done(nodes):
            self.toast("")
            if isinstance(nodes, Exception):
                self.dialog(T("dlg.error"), T("msg.inspect_fail") + "\n\n" + str(getattr(nodes, "detail", nodes))[-250:])
                return
            hit = [n for n in nodes if n.bounds[0] <= pt[0] < n.bounds[2] and n.bounds[1] <= pt[1] < n.bounds[3]]
            best = parsers.node_at(nodes, *pt)
            if not best:
                self.dialog(T("dlg.error"), T("msg.inspect_none"))
                return
            hit.sort(key=lambda n: n.depth)
            lines = [T("insp.at", x=pt[0], y=pt[1]), "", T("insp.element")]
            for k, v in (("class", best.cls), ("resource-id", best.rid or "—"), ("text", best.text or "—"),
                         ("content-desc", best.desc or "—"), ("package", best.package), ("bounds", str(best.bounds)),
                         ("clickable", str(best.clickable))):
                lines.append("  %-13s %s" % (k, v))
            lines += ["", T("insp.chain")]
            for n in hit:
                lines.append("  %s%s%s" % ("  " * min(n.depth, 8), n.short_class, ("  #" + n.rid.split("/")[-1]) if n.rid else ""))
            dialogs.show_text(self, T("ctx.inspect"), "\n".join(lines), T("btn.close"), T("btn.copy"), width=720, height=360)

        self.bg(self.adb.ui_dump, done)

    def copy_screen(self):
        if not self.need_device():
            return

        def done(data):
            if isinstance(data, Exception):
                self.dialog(T("dlg.error"), T("msg.shot_failed", err=str(getattr(data, "detail", data))[-200:]))
                return
            im = Image.open(io.BytesIO(data))
            if clip.copy_image(im):
                self.toast(T("msg.screen_copied"), "ok", 4)
            else:  # fora do Windows: guarda a captura e copia o caminho
                tmp = paths.tmp_dir() / "screen.png"
                im.save(tmp)
                self.clipboard_clear()
                self.clipboard_append(str(tmp))
                self.toast(T("msg.screen_copied_path", path=str(tmp)), "info", 6)

        self.bg(self.adb.screencap_bytes, done)

    def paste_dialog(self):
        res = dialogs.form(self, T("ctx.paste"), [dict(key="t", label=T("paste.label"), kind="multiline", value="", height=110)],
                           T("btn.ok"), T("btn.cancel"), intro=T("paste.intro"))
        if not res or not res["t"]:
            return
        text = res["t"]
        if not text.isascii():
            self.toast(T("msg.paste_ascii"), "warn", 6)

        def work():
            ok = True
            for i, line in enumerate(text.split("\n")):
                if i:
                    ok = self.adb.key("enter") and ok
                if line:
                    ok = self.adb.text(line) and ok
            return ok

        self.bg(work, lambda r: self.toast(T("msg.pasted") if r is True else T("msg.quick_fail", what=T("ctx.paste")), "ok" if r is True else "err", 3))

    def link_dialog(self):
        res = dialogs.form(self, T("ctx.link"), [dict(key="u", label=T("intent.uri"), value="", placeholder="https://…")],
                           T("btn.open"), T("btn.cancel"))
        if res and res["u"]:
            self.bg(lambda: self.adb.start_activity("", action="android.intent.action.VIEW", uri=res["u"], restrict_to_app=False),
                    self._start_done)

    # ------------------------------------------------------------------ captura
    def take_screenshot(self):
        if not self.need_device():
            return
        label_ = self.out_label()
        self.toast(T("msg.shot_taking"), "info", 15)
        self.tool_btns["shot"].configure(state="disabled")

        def done(res):
            self.tool_btns["shot"].configure(state="normal")
            if isinstance(res, Exception):
                self.dialog(T("dlg.error"), T("msg.shot_failed", err=str(getattr(res, "detail", res))[:300]))
                return
            self.toast(T("msg.shot_saved", name=res.name), "ok", 10)
            self.set_thumb(res)

        self.bg(lambda: self.adb.screenshot(label_), done)

    def set_thumb(self, path: Path):
        try:
            im = Image.open(path)
            im.thumbnail((56, 56))
            im.load()
            self._thumb = ctk.CTkImage(light_image=im, dark_image=im, size=im.size)
            self.thumb_lbl.configure(image=self._thumb)
            self.rec_lbl.configure(text=path.name[:26])
        except Exception:
            log.exception("thumb")

    # ------------------------------------------------------------------ gravação
    def toggle_record(self):
        if self.rec_busy:
            return
        if self.rec:
            return self.finish_record()
        if not self.need_device():
            return
        label_ = self.out_label()
        method = self.cfg.record_method
        self.rec_busy = True
        self.render_rec()
        wh = self.dev_info.get("wh")

        def work():
            first: RecorderError | None = None
            if method in ("auto", "screenrecord"):
                r = Recorder(self.adb, label_, wh)
                try:
                    r.start()
                    return r, ""
                except RecorderError as e:
                    first = e
                    r.abort()
                    if method == "screenrecord" or e.code in ("device", "storage", "secure"):
                        raise
            r2 = ScrcpyRecorder(self.adb, label_)
            try:
                r2.start()
                return r2, T("msg.rec_fallback") if first else ""
            except RecorderError as e2:
                raise first or e2

        def done(res):
            self.rec_busy = False
            if isinstance(res, Exception):
                self.render_rec()
                msg = res.message(get_lang()) if isinstance(res, RecorderError) else str(res)
                self.dialog(T("dlg.rec_failed"), msg + "\n\n" + T("rec.tips"))
                return
            self.rec, note = res
            if note:
                self.toast(note, "info", 8)
            self.render_rec()

        self.bg(work, done)

    def record_tick(self):
        rec = self.rec
        if rec and not self.rec_busy:
            try:
                rec.tick()
            except Exception:
                pass
            if not rec.running and time.time() - rec.started > 3 and not getattr(rec, "stopping", False):
                self.finish_record()
            else:
                self.render_rec()

    def finish_record(self, lost: bool = False):
        rec = self.rec
        if not rec or self.rec_busy:
            return
        self.rec_busy = True
        self.render_rec()

        def done(res):
            self.rec_busy = False
            self.rec = None
            self.render_rec()
            if isinstance(res, Exception):
                msg = res.message(get_lang()) if isinstance(res, RecorderError) else str(res)
                self.dialog(T("dlg.rec_failed"), msg + "\n\n" + T("rec.tips"))
                return
            self.last_video = res[-1]
            extra = ("\n" + "\n".join(p.name for p in res)) if len(res) > 1 else ""
            self.saved_dialog("dlg.video_saved", res[-1])
            if extra:
                self.toast(T("msg.rec_parts", n=len(res)), "info", 8)

        self.bg(rec.finish, done)

    def render_rec(self):
        if not hasattr(self, "rec_btn") or not self.rec_btn.winfo_exists():
            return
        if self.rec_busy:
            self.rec_btn.configure(state="disabled", fg_color=th.WARN, image=icons.icon("record", "white", 18))
        elif self.rec:
            s = int(self.rec.elapsed)
            self.rec_btn.configure(state="normal", fg_color=th.ERR, hover_color=th.ERR, image=icons.icon("stop", "white", 18))
            self.rec_lbl.configure(text="● %02d:%02d" % (s // 60, s % 60), text_color=th.ERR)
        else:
            self.rec_btn.configure(state="normal" if self.device_ready else "disabled", fg_color=th.SURFACE2,
                                   hover_color=th.RAISED, image=icons.icon("record", "err", 18))
            if self.rec_lbl.cget("text").startswith("●"):
                self.rec_lbl.configure(text="", text_color=th.MUTED)
