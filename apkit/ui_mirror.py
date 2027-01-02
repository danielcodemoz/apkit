"""Coluna do ecrã do telemóvel: o scrcpy incorporado na coluna (por omissão; janela própria como opção e como
recuo automático), barra de botões, menu de contexto, captura e gravação."""
from __future__ import annotations

import io
import logging
import os
import time
import tkinter as tk
from pathlib import Path

import customtkinter as ctk
from PIL import Image

from . import clip, dialogs, embed, icons, parsers, paths, tools
from . import theme as th
from .adbclient import AdbError, Recorder, RecorderError, ScrcpyRecorder
from .i18n import T, get_lang
from .fullscreen import VK_ESCAPE, VK_F11, FullscreenController
from .mirror import MirrorSession
from .widgets import F, PopupMenu, btn, label, tip

log = logging.getLogger("apkit")
MIRROR_W_MAX = 372  # modo janela (a coluna só tem botões)
MIRROR_W_MIN = 262
EMB_W_MIN = 320   # modo incorporado: a coluna cresce até caber o telemóvel na altura toda
EMB_LEFT_MIN = 610   # px lógicos que a parte esquerda precisa para não cortar texto (medido com a matriz de layout)
EMB_TB_W = 96       # tira vertical de botões (2 colunas) ao lado do telemóvel
EMB_PCT_MAX = 0.55  # no máximo, 55 % da janela (arrastando o divisor)
EMB_AUTO_MAX = 0.45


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
        self.m_note = ""
        self.orient = 0
        self.rec = None
        self.rec_busy = False
        self.last_video: Path | None = None
        self._thumb = None
        self._fs_job = None
        self._fs_old = None
        self._lay_t = 0.0
        self.touches_on = False
        self._rc_prev = False
        self._loop_job = None
        self._col_w = EMB_W_MIN + 60 if self.embedded_mode() else MIRROR_W_MAX
        self._box = (0, 0)
        self._cfg_job = None
        self._panel_job = None
        self._resume_panel = False
        self._empty_on = True
        self._mirror_retries = 0  # repetições silenciosas da abertura (a 1.ª abertura falhava e a 2.ª funcionava)
        self._retry_job = None
        self._snap_img = None

    # ------------------------------------------------------------------ modos
    def embedded_mode(self) -> bool:
        return bool(self.cfg.mirror_mode == "embedded" and (embed.IS_WIN or os.environ.get("APKIT_EMBED_CAPTURE")))

    def mirror_embedded_active(self) -> bool:
        s = self.msession
        return bool(s and s.state == "embedded")

    # ------------------------------------------------------------------ construção
    def build_mirror_column(self, parent):
        self._cancel_panel_job()
        self.mcol = ctk.CTkFrame(parent, width=self._col_w, fg_color=th.SURFACE, corner_radius=0)
        self.mcol.grid_propagate(False)
        self.mcol.columnconfigure(0, weight=1)
        emb = self.embedded_mode()
        self.msep = ctk.CTkFrame(parent, width=7 if emb else 1, fg_color=th.BORDER, corner_radius=0)
        if emb:  # divisor arrastável: a largura da coluna guarda-se nas definições
            self.msep.configure(cursor="sb_h_double_arrow")
            self.msep.bind("<ButtonPress-1>", self._sash_down)
            self.msep.bind("<B1-Motion>", self._sash_move)
            self.msep.bind("<ButtonRelease-1>", self._sash_up)
            self.msep.bind("<Double-Button-1>", self._sash_reset)
        self.mcol.rowconfigure(2 if emb else 99, weight=1)
        head = ctk.CTkFrame(self.mcol, fg_color="transparent", corner_radius=0)
        head.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 0))
        head.columnconfigure(0, weight=1)
        title = label(head, T("mir.title"), 15, "bold")
        title.grid(row=0, column=0, sticky="w")
        hide = btn(head, T("btn.hide"), self.toggle_mirror_panel, "ghost", "eye_off", height=28, size=12)
        hide.grid(row=0, column=1, sticky="e")
        self.m_sub = label(head, "", 13, color=th.MUTED)
        self.m_sub.grid(row=1, column=0, sticky="ew")
        self.m_sub.configure(wraplength=self._col_w - 130, justify="left")
        self.close_btn = btn(head, T("btn.close"), self.toggle_mirror, "ghost", "x", height=th.H_SM, size=13)
        tip(self.close_btn, T("mir.close_btn"))
        self.close_btn.grid(row=1, column=1, sticky="e")
        self.close_btn.grid_remove()

        # estado + botão grande «Abrir ecrã»
        st = ctk.CTkFrame(self.mcol, fg_color=th.SURFACE2, corner_radius=12, border_width=1, border_color=th.BORDER)
        if not emb:  # incorporado: o estado vive no próprio telemóvel (estado vazio útil), sem cartão a roubar altura
            st.grid(row=1, column=0, sticky="ew", padx=14, pady=(8, 6))
        st.columnconfigure(0, weight=1)
        self.m_status = label(st, "", 13, "bold", anchor="w")
        self.m_status.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 2))
        self.m_status.configure(wraplength=self._col_w - 80, justify="left")
        self.m_detail = label(st, "", 12, color=th.MUTED, anchor="w")
        self.m_detail.grid(row=1, column=0, sticky="ew", padx=14)
        self.m_detail.configure(wraplength=self._col_w - 80, justify="left")
        self.open_btn = btn(st, T("mir.retry"), self.toggle_mirror, "primary", "phone", height=th.H_MD)
        self.open_btn.grid(row=2, column=0, sticky="ew", padx=14, pady=(10, 12))
        self.diag_btn = btn(st, T("diag.button"), self.export_diagnostic, "ghost", "bug", height=th.H_SM, size=12)
        self.diag_btn.grid(row=3, column=0, sticky="w", padx=10, pady=(0, 10))

        self.mbody = ctk.CTkFrame(self.mcol, fg_color="transparent", corner_radius=0)
        self.mbody.columnconfigure(0, weight=1)
        self.mbody.rowconfigure(0, weight=1)
        self.mir_area = ctk.CTkFrame(self.mbody, fg_color="transparent", corner_radius=0)
        self.bezel = ctk.CTkFrame(self.mir_area, fg_color=th.MIRROR_BG, border_color=th.BORDER, border_width=2, corner_radius=16)
        self.host = tk.Frame(self.bezel, bg=th.pick(th.MIRROR_BG), highlightthickness=0, bd=0)
        self.mir_ph = tk.Label(self.host, text="", bg=th.pick(th.MIRROR_BG), fg=th.pick(th.MUTED), justify="center",
                               font=(th.FONT or "TkDefaultFont", 11), wraplength=200)
        self.mir_ph.place(relx=0.5, rely=0.5, anchor="center")
        self.empty = None
        if emb:
            self.mbody.grid(row=2, column=0, sticky="nsew", padx=8, pady=(4, 0))
            self.mir_area.grid(row=0, column=0, sticky="nsew")
            self.mir_area.bind("<Configure>", lambda e: self._soon_layout())
            self._build_empty_state()
        self.m_hint = None
        if not emb:
            self.m_hint = label(self.mcol, T("mir.idle_hint"), 12, color=th.MUTED, justify="left")
            self.m_hint.configure(wraplength=self._col_w - 40)
            self.m_hint.grid(row=2, column=0, sticky="new", padx=16, pady=(6, 0))
        for w in (self.host, self.mir_ph):
            w.bind("<Button-3>", lambda e: self.mirror_context(e.x_root, e.y_root))
        self.on_theme(self.mirror_retheme)

        # barra de botões em grelha (não corta: 6 colunas fixas)
        tb = ctk.CTkFrame(self.mbody if emb else self.mcol, fg_color="transparent")
        tb._align_grid = True  # type: ignore[attr-defined]  # layout_check: botões iguais e equidistantes
        if emb:  # tira vertical (2 colunas x 7) ao lado do telemóvel: o ecrã usa a altura toda da coluna
            tb.grid(row=0, column=1, sticky="n", padx=(4, 0), pady=(2, 0))
        else:
            tb.grid(row=3, column=0, sticky="ew", padx=11, pady=(6, 2))
        self.tool_btns: dict[str, ctk.CTkButton] = {}
        specs = [
            ("back", "back", lambda: self.press("back"), T("tool.back")),
            ("home", "home", lambda: self.press("home"), T("tool.home")),
            ("recents", "recents", lambda: self.press("recents"), T("tool.recents")),
            ("vol_down", "volume_down", lambda: self.press("vol_down"), T("tool.vol_down")),
            ("vol_up", "volume_up", lambda: self.press("vol_up"), T("tool.vol_up")),
            ("power", "power", lambda: self.press("power"), T("tool.power")),
            ("rotate", "rotate", self.rotate_screen, T("tool.rotate")),
            ("screen", "screen_off", self.toggle_screen, T("tool.screen")),
            ("notif", "alert", self.notifications, T("tool.notif")),
            ("shot", "camera", self.take_screenshot, T("btn.screenshot")),
            ("rec", "record", self.toggle_record, T("btn.rec_start")),
            ("more", "more", lambda: self.mirror_context_at(self.tool_btns["more"]), T("tool.more")),
        ]
        if emb:  # 14 botões = 2 filas certas de 7 (sem botão sozinho na última fila)
            specs.insert(9, ("quick", "settings", self.quick_settings, T("tool.quick")))
            specs.insert(12, ("full", "fullscreen", self.toggle_fullscreen, T("tool.fullscreen")))
        cols = 2 if emb else 6
        for c in range(cols):
            tb.columnconfigure(c, weight=1, uniform="tb")
        for i, (key, ic, cmd, tp) in enumerate(specs):
            if emb:
                b = btn(tb, "", cmd, "tool", ic, height=38, width=40, icon_size=22)
            else:
                b = btn(tb, "", cmd, "tool", ic, height=th.H_LG, width=10, icon_size=22)
            b.grid(row=i // cols, column=i % cols, padx=2 if emb else 3, pady=2 if emb else 3, sticky="ew")
            tip(b, tp)
            self.tool_btns[key] = b
        self.rec_btn = self.tool_btns["rec"]

        self.m_foot = ctk.CTkFrame(self.mcol, fg_color="transparent", corner_radius=0)
        self.m_foot.grid(row=4, column=0, sticky="ew", padx=14, pady=(0, 8))
        self.m_foot.columnconfigure(1, weight=1)
        btn(self.m_foot, T("btn.open_folder"), lambda: self.open_folder(paths.app_dir(self.out_label())), "ghost", "folder",
            height=th.H_SM, size=12).grid(row=0, column=0, sticky="w")
        self.rec_lbl = label(self.m_foot, "", 12, color=th.MUTED)
        self.rec_lbl.grid(row=0, column=1, sticky="ew", padx=6)
        self.rec_lbl.configure(wraplength=130, justify="left")
        self.thumb_lbl = ctk.CTkLabel(self.m_foot, text="", width=1)
        self.thumb_lbl.grid(row=0, column=2, sticky="e")
        self.register_drop(self.mcol)
        self.apply_mirror_visibility(initial=True)
        if self._thumb is not None:
            self.thumb_lbl.configure(image=self._thumb)
        self.bind("<Configure>", self._on_root_configure, add="+")
        self.bind("<Configure>", self.on_root_moved, add="+")
        self.bind("<Map>", lambda e: e.widget is self and self.after(80, self.mirror_refresh), add="+")

    def _build_empty_state(self):
        """Dentro da moldura do telemóvel, enquanto o ecrã está fechado: estado vazio útil com o botão grande «Abrir ecrã»."""
        e = ctk.CTkFrame(self.bezel, fg_color=th.MIRROR_BG, corner_radius=14)
        self.empty = e
        e.grid_propagate(False)
        e.columnconfigure(0, weight=1)
        e.rowconfigure(0, weight=1)
        e.rowconfigure(9, weight=1)
        self.e_icon = ctk.CTkLabel(e, text="", image=icons.icon("phone", "muted", 44))
        self.e_icon.grid(row=1, column=0, pady=(0, 8))
        self.e_title = label(e, "", 16, "bold", justify="center")
        self.e_title.grid(row=2, column=0, padx=12)
        self.e_detail = label(e, "", 13, color=th.MUTED, justify="center")
        self.e_detail.grid(row=3, column=0, padx=12, pady=(4, 12))
        self.e_open = btn(e, T("mir.retry"), self.toggle_mirror, "primary", "phone", height=th.H_LG, size=15, icon_size=20)
        self.e_open.configure(width=40)  # estica até à largura da moldura (sticky ew); sem largura mínima própria
        self.e_open.grid(row=4, column=0, padx=16, sticky="ew")
        self.e_diag = btn(e, T("diag.button"), self.export_diagnostic, "ghost", "bug", height=th.H_SM, size=12)
        self.e_diag.grid(row=5, column=0, pady=(8, 0))
        self.e_diag.grid_remove()
        self.e_tips = label(e, T("mir.tips"), 13, color=th.FAINT, justify="left")
        self.e_tips.grid(row=6, column=0, padx=18, pady=(14, 0), sticky="w")
        for w in (e, self.e_icon, self.e_title, self.e_detail):
            w.bind("<Button-3>", lambda ev: self.mirror_context(ev.x_root, ev.y_root))

    _e_txt = ""
    _e_narrow = False

    def _e_short(self, txt: str) -> str:
        return txt.split()[0] if self._e_narrow and txt else txt

    def _empty_wrap(self, w: int, h: int):
        """Texto do estado vazio ajustado à largura do telemóvel; dicas só quando há altura."""
        if self.empty is None:
            return
        narrow = w < 170
        if narrow != self._e_narrow:
            self._e_narrow = narrow
            if self._e_txt:
                self.e_open.configure(text=self._e_short(self._e_txt))
        wrap = max(w - 40, 120)
        for lb in (self.e_title, self.e_detail, self.e_tips):
            lb.configure(wraplength=wrap)
        if h < 400:
            self.e_tips.grid_remove()
            self.e_icon.grid_remove()
        else:
            self.e_tips.grid()
            self.e_icon.grid()

    def mirror_retheme(self):
        try:
            self.host.configure(bg=th.pick(th.MIRROR_BG))
            self.mir_ph.configure(bg=th.pick(th.MIRROR_BG), fg=th.pick(th.MUTED))
            if hasattr(self, "cap_canvas"):
                self.cap_canvas.configure(bg=th.pick(th.MIRROR_BG))
        except tk.TclError:
            pass
        self.after(60, self.mirror_refresh)  # o tema repinta o anfitrião: o scrcpy repinta-se por cima

    def _on_root_configure(self, e):
        if e.widget is not self or not hasattr(self, "mcol"):
            return
        if self._cfg_job:
            self.after_cancel(self._cfg_job)
        self._cfg_job = self.after(100, self._finish_resize)

    def _finish_resize(self):
        self._cfg_job = None
        self.adapt_column()

    def col_target_w(self) -> int:
        """Largura (px lógicos) da coluna do ecrã. Incorporado: a escolhida pelo utilizador (divisor) ou, por omissão, a que
        deixa o telemóvel ocupar a altura toda (proporção real) + a tira de botões, entre 320 px e 45 % da janela.
        Modo janela: 30 % (262–372 px)."""
        lw = max(self.logical_width(), 1)
        if not self.embedded_mode():
            return max(MIRROR_W_MIN, min(MIRROR_W_MAX, int(lw * 0.30)))
        hi = max(MIRROR_W_MIN, min(int(lw * EMB_PCT_MAX), lw - EMB_LEFT_MIN))  # a coluna esquerda nunca fica sem espaço
        lo = min(EMB_W_MIN, hi)
        pct = int(getattr(self.cfg, "mirror_col_pct", 0) or 0)
        if pct:
            return max(lo, min(int(lw * pct / 100), hi))
        return max(lo, min(self.auto_col_w(), int(lw * EMB_AUTO_MAX), hi))

    def auto_col_w(self) -> int:
        """Largura que cabe ao telemóvel quando preenche a altura disponível da coluna."""
        sc = self.tk_scale()
        try:
            ah = int(self.mir_area.winfo_height() / sc)
        except (tk.TclError, AttributeError):
            ah = 0
        if ah < 120:  # ainda sem medida: estima pela altura da janela
            ah = max(int(self.winfo_height() / sc) - 190, 300)
        dw, dh = self.device_wh()
        phone_w = int(ah * dw / max(dh, 1))
        return phone_w + 2 * 4 + 6 + EMB_TB_W + 16

    def adapt_column(self):
        """A coluna respeita a largura da janela (ver `col_target_w`)."""
        try:
            self.adapt_topbar()
            self._set_col_w(self.col_target_w())
        except tk.TclError:
            pass

    def _set_col_w(self, w: int, force: bool = False):
        if (abs(w - self._col_w) < 6 and not force) or not self.mcol.winfo_exists():
            return
        self._col_w = w
        self.mcol.configure(width=w)
        sub_off = 130
        for lb, off in ((self.m_sub, sub_off), (self.m_status, 80), (self.m_detail, 80), (self.m_hint, 40)):
            if lb is not None:
                lb.configure(wraplength=w - off)
        if self.embedded_mode():
            self._soon_layout()

    # -- divisor arrastável ---------------------------------------------------------------
    def _sash_down(self, e):
        self._sash_drag = True

    def _sash_move(self, e):
        if not getattr(self, "_sash_drag", False):
            return
        sc = self.tk_scale()
        right = self.winfo_rootx() + self.winfo_width()
        w_log = int((right - e.x_root) / sc)
        lw = max(self.logical_width(), 1)
        hi = max(MIRROR_W_MIN, min(int(lw * EMB_PCT_MAX), lw - EMB_LEFT_MIN))
        w_log = min(hi, max(EMB_W_MIN, w_log))
        self.cfg.mirror_col_pct = max(25, min(65, int(round(w_log * 100 / lw))))
        self._set_col_w(w_log)

    def _sash_up(self, e):
        if getattr(self, "_sash_drag", False):
            self._sash_drag = False
            self.save_cfg()

    def _sash_reset(self, e):
        self.cfg.mirror_col_pct = 0
        self.save_cfg()
        self._set_col_w(self.col_target_w(), force=True)

    # ------------------------------------------------------------------ visibilidade
    def apply_mirror_visibility(self, initial: bool = False):
        if self.cfg.mirror_visible:
            self.msep.grid(row=0, column=1, sticky="ns")
            # grid_forget resets Tk's DONT_PROPAGATE flag. Without it the
            # requested width silently becomes the natural width of the controls.
            self.mcol.grid_propagate(False)
            self.mcol.grid(row=0, column=2, sticky="ns")
            self.body.columnconfigure(2, weight=0)
        else:
            self.mcol.grid_remove()
            self.msep.grid_remove()
        if hasattr(self, "mirror_btn"):
            on = self.cfg.mirror_visible
            self.mirror_btn.configure(text="" if getattr(self, "_tb_level", 0) >= 1 else (T("btn.mirror_hide") if on else T("btn.mirror_show")),
                                      width=34 if getattr(self, "_tb_level", 0) >= 1 else 0,
                                      image=icons.icon("eye_off" if on else "eye", "text", 17))

    def _cancel_panel_job(self):
        if self._panel_job is not None:
            self.after_cancel(self._panel_job)
            self._panel_job = None

    def _restore_panel(self):
        self._panel_job = None
        if not self.cfg.mirror_visible or self._stop.is_set():
            return
        # Re-evaluate after mapping, including a resize or DPI change while hidden.
        self._set_col_w(self.col_target_w(), force=True)
        if self.embedded_mode():
            self._soon_layout()
        resume, self._resume_panel = self._resume_panel, False
        if resume and self.device_ready and self.embedded_mode() and not self.mirror_alive():
            self.start_mirror()

    def toggle_mirror_panel(self):
        self._cancel_panel_job()
        self.cfg.mirror_visible = not self.cfg.mirror_visible
        self.save_cfg()
        if not self.cfg.mirror_visible and self.embedded_mode():
            resume = self._resume_panel or self.mirror_alive() or self._retry_job is not None
            self.stop_mirror()
            self._resume_panel = resume
        self.apply_mirror_visibility()
        if self.cfg.mirror_visible:
            self._set_col_w(self.col_target_w(), force=True)
            self._panel_job = self.after(120 if self._resume_panel else 16, self._restore_panel)
        self.render_mirror_state()

    def mirror_wanted(self) -> bool:
        return bool(self.cfg.mirror_visible and self.device_ready)

    def mirror_alive(self) -> bool:
        return bool(self.msession and self.msession.alive)

    def maybe_auto_mirror(self):
        if self.cfg.mirror_auto_open and self.embedded_mode() and self.cfg.mirror_visible and self.device_ready \
                and not self.mirror_alive():
            self.start_mirror()

    AUTO_OPEN_DELAY_MS = 1000  # dá tempo ao telemóvel/adb para assentarem antes de abrir o ecrã

    def on_device_connected(self):
        self.files_loaded_once = False
        self.after(self.AUTO_OPEN_DELAY_MS, self.maybe_auto_mirror)
        self.refresh_quick()
        self.render_mirror_state()

    def on_device_lost(self):
        self.running_pkgs.clear()
        self.stop_mirror()
        if self.rec and not self.rec_busy:
            self.finish_record(lost=True)
        self.toast(T("msg.device_lost"), "warn", 8)
        self.render_mirror_state()

    # ------------------------------------------------------------------ abrir/fechar
    def toggle_mirror(self):
        if self.mirror_alive() or self._retry_job is not None:
            self.stop_mirror()
        else:
            self._mirror_retries = 0
            self.start_mirror()

    def _cancel_retry(self):
        if self._retry_job is not None:
            try:
                self.after_cancel(self._retry_job)
            except Exception:
                pass
            self._retry_job = None

    def _retry_mirror(self):
        self._retry_job = None
        if self.msession is None and self.device_ready and self.cfg.mirror_visible:
            self.start_mirror(retry=True)
        elif self.msession is None:
            self.m_state = "idle"
            self.render_mirror_state()

    def start_mirror(self, retry: bool = False):
        if self.mirror_alive():
            return
        if not retry:
            self._cancel_retry()
            self._mirror_retries = 0
        if not self.device_ready:
            self.m_state, self.m_error = "idle", ""
            self.render_mirror_state()
            self.toast(T("msg.need_phone"), "err")
            return
        cached = tools.find_tool("scrcpy")  # a pesquisa em disco só se repete se o ficheiro em cache desapareceu
        if not cached or not os.path.isfile(cached):
            cached = tools.find_tool("scrcpy", refresh=True)
        if not cached:
            self.m_state = "missing"
            self.render_mirror_state()
            return
        emb = self.embedded_mode()
        if emb:
            self.layout_mirror()
            self.update_idletasks()
        title = "APKit - " + (self.dev_info.get("name") or "Android")
        s = MirrorSession(self.device.serial, self.adb.path, self.host if emb else None, dict(vars(self.cfg)),
                          mode="embedded" if emb else "window", log_path=paths.scrcpy_log_file(),
                          title=title if not emb else "", friendly_title=title)
        try:
            s.start()
        except Exception as ex:
            log.exception("mirror start")
            self.m_state, self.m_error = "failed", str(ex)
            self.render_mirror_state()
            return
        self.msession = s
        self.m_state, self.m_error, self.m_note = "starting", "", ""
        self.render_mirror_state()
        self._start_loop()

    def stop_mirror(self):
        self._cancel_panel_job()
        self._resume_panel = False
        c = getattr(self, "_fs_ctl", None)
        if c:
            c.abort()
        self._cancel_retry()
        self._mirror_retries = 0
        s, self.msession = self.msession, None
        if s:
            self.last_embed_diag = s.diagnostics()
            s.stop()
        if self.m_state in ("starting", "embedded", "window"):
            self.m_state = "idle"
        self.render_mirror_state()

    def restart_mirror(self):
        self.stop_mirror()
        self._panel_job = self.after(300, self._restart_if_ready)

    def _restart_if_ready(self):
        self._panel_job = None
        if self.device_ready and (not self.embedded_mode() or self.cfg.mirror_visible) and not self._stop.is_set():
            self.start_mirror()

    def shutdown_mirror(self):
        self._cancel_panel_job()
        self._cancel_retry()
        if self._loop_job:
            try:
                self.after_cancel(self._loop_job)
            except Exception:
                pass
            self._loop_job = None
        if self.msession:
            self.msession.stop()
        if self.rec:
            try:
                self.rec.abort()
            except Exception:
                pass

    # ------------------------------------------------------------------ ciclo (só enquanto há sessão)
    def _start_loop(self):
        if self._loop_job is None:
            self._loop_job = self.after(250, self.mirror_loop)

    def mirror_loop(self):
        self._loop_job = None
        s = self.msession
        if s is None or self._stop.is_set():
            return
        try:
            st = s.poll()
            if st == "exited":
                self.on_mirror_exit(s)
            else:
                if st != self.m_state:
                    self.m_state = st
                    if st in ("embedded", "window"):
                        self._mirror_retries = 0  # abriu: a próxima falha já é uma falha nova
                    if s.fell_back and self.embedded_mode():
                        self.m_note = T("mir.fell_back") + (" (%s)" % s.fallback_reason if s.fallback_reason else "")
                        self.toast(self.m_note, "warn", 8)
                    self.layout_mirror()
                    self.render_mirror_state()
                    if st == "embedded":
                        s.focus()
                if s.aspect_changed:
                    s.aspect_changed = False
                    self.adapt_column()  # a largura automática depende da proporção do telemóvel
                    self.layout_mirror()
                if s.state == "embedded":
                    if s.method == "capture":
                        self.draw_capture(s)
                    else:
                        vis = self.overlay_visible()
                        if vis != getattr(self, "_last_vis", True):
                            self._last_vis = vis
                            self._pause_note(not vis and s.hide_for_overlay() and self.state() != "iconic")
                            s.sync(vis)
                            if vis:
                                s.refresh()  # voltou a ver-se (diálogo fechado): repõe e repinta
                        else:
                            s.sync(vis)
                self.poll_input()
        except Exception:
            log.exception("mirror_loop")
        if self.msession is not None and not self._stop.is_set():
            stt = self.msession.state
            # a procurar a janela do scrcpy: depressa (a janela aparece de relance antes de ser incorporada)
            if stt == "starting" and self.embedded_mode():
                delay = 40
            elif stt == "embedded":
                # sobreposição / SetParent na janela principal: segue a coluna com 30 fps; capturas: 15 fps
                # SetParent no frame: nada para seguir (o Windows move a janela com o frame) -> ciclo lento, só vigia e atende o rato
                delay = 33 if self.msession.method in ("overlay", "setparent_root") else (66 if self.msession.method == "capture" else 120)
            else:
                delay = 300
            self._loop_job = self.after(delay, self.mirror_loop)

    def mirror_tick(self):
        pass

    MIRROR_RETRIES = 2  # repetições silenciosas antes de mostrar um erro
    MIRROR_RETRY_MS = 700

    @staticmethod
    def mirror_exit_is_failure(returncode, early: bool, user_stopped: bool) -> bool:
        """Falha a sério = o scrcpy saiu cedo com um código de erro sem o utilizador o ter fechado. Código 0 / fecho pelo
        utilizador / terminado pelo APKit (-15) nunca são um erro."""
        return bool(early and not user_stopped and returncode not in (0, -15, None))

    def mirror_failure_text(self, s: MirrorSession) -> str:
        """Texto do erro: só as linhas de erro do scrcpy; sem elas, uma frase clara (o registo cru não ajuda o utilizador)."""
        errs = s.error_lines()
        if errs:
            return "\n".join(errs[-6:])
        return T("mir.exit_nomsg", code=s.returncode, secs="%.1f" % s.exit_after)

    def on_mirror_exit(self, s: MirrorSession):
        self.last_embed_diag = s.diagnostics()
        self.msession = None
        early = time.time() - s.t0 < 15
        if self.fullscreen_active():  # terminou o scrcpy de ecrã inteiro (janela fechada / erro): volta ao ecrã normal
            self.m_state, self.m_error = "idle", ""
            self._fs_old = s
            self._fs().session_ended(self.mirror_exit_is_failure(s.returncode, early, s.user_stopped))
            self.render_mirror_state()
            return
        if not self.mirror_exit_is_failure(s.returncode, early, s.user_stopped):
            self.m_state, self.m_error = "idle", ""
            self._mirror_retries = 0
            self.render_mirror_state()
            return
        if self._mirror_retries < self.MIRROR_RETRIES and self.device_ready and self.cfg.mirror_visible:
            self._mirror_retries += 1
            log.warning("mirror: o scrcpy saiu cedo (código %s, %.1f s): repetição silenciosa %d/%d", s.returncode, s.exit_after,
                        self._mirror_retries, self.MIRROR_RETRIES)
            self.m_state, self.m_error = "starting", ""
            self.render_mirror_state()
            self._retry_job = self.after(self.MIRROR_RETRY_MS + 150 * self._mirror_retries, self._retry_mirror)
            return
        self._mirror_retries = 0
        self.m_state, self.m_error = "failed", self.mirror_failure_text(s)
        self.render_mirror_state()
        self.mirror_failed_dialog()

    def mirror_failed_dialog(self):
        r = self.dialog(T("dlg.mirror_failed"), T("msg.mirror_failed", out=self.m_error[-600:] or "-"),
                        [("diag", T("diag.button"), "secondary"), ("ok", T("btn.ok"), "primary")])
        if r == "diag":
            self.export_diagnostic()

    def on_orientation(self, o):
        if o is not None and o != self.orient:
            self.orient = o
            if self.embedded_mode() and not self.cfg.mirror_col_pct:
                self.adapt_column()
            self.layout_mirror()

    def device_wh(self) -> tuple[int, int]:
        sess = self.msession
        if sess and sess.method == "capture" and sess.capture and sess.capture.size[0] > 0:
            return sess.capture.size
        if sess and sess.state == "embedded" and sess.aspect[0] > 0:
            return sess.aspect  # a proporção que o scrcpy está mesmo a usar (já inclui a rotação)
        wh = self.dev_info.get("wh") or (1080, 2400)
        w, h = wh
        if self.orient in (1, 3):
            w, h = h, w
        return int(w), int(h)

    def overlay_visible(self) -> bool:
        """O ecrã deve estar à vista? Não quando o APKit está minimizado ou a coluna escondida. Nos métodos em que a janela do
        scrcpy é dona/irmã (sobreposição, SetParent na janela de topo) também não com um diálogo aberto (ficaria por cima
        dele); com SetParent no frame, a janela é filha da coluna e os diálogos tapam-na como a qualquer widget."""
        try:
            if self.state() == "iconic" or not self.winfo_viewable() or not self.host.winfo_viewable():
                return False
            s = self.msession
            if not (s and s.hide_for_overlay()):
                return True
            for w in self.winfo_children():
                if isinstance(w, tk.Toplevel) and w.winfo_viewable() and not w.overrideredirect():
                    return False
        except tk.TclError:
            return False
        return True

    def _pause_note(self, show: bool):
        """Enquanto um diálogo tapa o ecrã, a coluna diz porquê (em vez de ficar um rectângulo em branco)."""
        try:
            if show:
                if getattr(self, "mir_pause", None) is None:
                    self.mir_pause = tk.Label(self.host, text=T("mir.paused"), bg=th.pick(th.MIRROR_BG), fg=th.pick(th.MUTED),
                                              justify="center", font=(th.family(), -int(round(14 * self.tk_scale()))), wraplength=200)
                self.mir_pause.configure(bg=th.pick(th.MIRROR_BG), fg=th.pick(th.MUTED))
                self.mir_pause.place(relx=0.5, rely=0.5, anchor="center")
            elif getattr(self, "mir_pause", None) is not None:
                self.mir_pause.place_forget()
        except tk.TclError:
            pass

    def mirror_refresh(self, _e=None):
        """Mudança de página, tema, restauro da janela ou fecho de um diálogo: repõe e repinta o ecrã incorporado."""
        s = self.msession
        if s is None or s.state != "embedded":
            return
        try:
            s.refresh_visible(self.overlay_visible())
        except Exception:
            log.exception("mirror_refresh")

    def on_root_moved(self, e=None):
        """O APKit mexeu-se/redimensionou-se: a janela seguida acompanha já (sem esperar pelo ciclo)."""
        if e is not None and e.widget is not self:
            return
        s = self.msession
        if s and s.state == "embedded" and s.method in ("overlay", "setparent_root"):
            s.sync(self.overlay_visible())

    # -- método de emergência: capturas do adb num canvas ---------------------------------
    def draw_capture(self, s):
        cap = s.capture
        if cap is None:
            return
        if not hasattr(self, "cap_canvas") or not self.cap_canvas.winfo_exists():
            self.cap_canvas = tk.Canvas(self.host, bg="black", highlightthickness=0, cursor="hand2")
            self.cap_canvas.place(x=0, y=0, relwidth=1, relheight=1)
            self.cap_canvas.bind("<ButtonPress-1>", self._cap_down)
            self.cap_canvas.bind("<ButtonRelease-1>", self._cap_up)
            self._cap_img = None
        cap.target = (max(self.host.winfo_width(), 8), max(self.host.winfo_height(), 8))
        img = cap.take()
        if img is not None:
            from PIL import ImageTk

            self._cap_img = ImageTk.PhotoImage(img)
            self.cap_canvas.delete("all")
            self.cap_canvas.create_image(0, 0, image=self._cap_img, anchor="nw")
        if cap.error and cap.frames == 0:
            self.cap_canvas.delete("txt")
            self.cap_canvas.create_text(10, 10, anchor="nw", fill="#ffb347", width=max(self.host.winfo_width() - 20, 60),
                                        text=T("mir.cap_error", err=cap.error[-120:]), tags="txt")

    def _cap_down(self, e):
        self._cap_p0 = (e.x, e.y, time.time())

    def _cap_up(self, e):
        p0 = getattr(self, "_cap_p0", None)
        s = self.msession
        if not p0 or not s or not s.capture or not self.device_ready:
            return
        w, h = max(self.host.winfo_width(), 1), max(self.host.winfo_height(), 1)
        dw, dh = self.device_wh()
        a = parsers.device_point(p0[0], p0[1], w, h, dw, dh)
        b = parsers.device_point(e.x, e.y, w, h, dw, dh)
        if abs(e.x - p0[0]) + abs(e.y - p0[1]) < 8:
            self.bg(lambda: self.adb.tap(*a), None)
        else:
            ms = int(max(120, min(900, (time.time() - p0[2]) * 1000)))
            self.bg(lambda: self.adb.swipe(a[0], a[1], b[0], b[1], ms), None)

    def _soon_layout(self):
        """Redimensionar a janela dispara muitos <Configure>: o ecrã do telemóvel recalcula-se uma só vez por ciclo."""
        if getattr(self, "_lay_job", None) is None:
            # no máximo ~25 vezes por segundo (arrastar o divisor / redimensionar não deve fazer o scrcpy redesenhar a cada pixel)
            wait = max(0, int((self._lay_t + 0.04 - time.monotonic()) * 1000))
            self._lay_job = self.after(wait, self._do_layout) if wait > 4 else self.after_idle(self._do_layout)

    def _do_layout(self):
        self._lay_job = None
        self._lay_t = time.monotonic()
        self.layout_mirror()

    def layout_mirror(self):
        """(Só modo incorporado) mantém a proporção do telemóvel dentro da coluna."""
        if not self.cfg.mirror_visible or not self.embedded_mode() or not hasattr(self, "mir_area") or not self.mir_area.winfo_exists():
            return
        aw, ah = self.mir_area.winfo_width(), self.mir_area.winfo_height()
        if aw < 50 or ah < 50:
            return
        pad = 4
        dw, dh = self.device_wh()
        w, h = parsers.fit_aspect(aw - 2 * pad - 2, ah - 2 * pad - 2, dw, dh)
        W, H = w + 2 * pad, h + 2 * pad
        # os widgets CustomTkinter (bezel, estado vazio) recebem px lógicos; o tk.Frame «host» recebe px físicos
        sc = self.tk_scale()
        self.bezel.configure(width=W / sc, height=H / sc)
        self.bezel.place(x=(aw - W) / 2 / sc, y=max((ah - H) / 2, 0) / sc)
        self.host.place(x=pad, y=pad, width=w, height=h)
        self._box = (w, h)
        if self.empty is not None:
            self._empty_wrap(w / sc, h / sc)
            if self._empty_on:
                self.empty.configure(width=w / sc, height=h / sc)
                self.empty.place(x=pad / sc, y=pad / sc)
                self.empty.lift()
        if self.msession and not self.fullscreen_active():
            self.msession.fit(w, h)

    # ------------------------------------------------------------------ estado visível
    def render_mirror_state(self):
        if not hasattr(self, "m_sub") or not self.m_sub.winfo_exists():
            return
        col, title, hint = self.status_summary()
        self.m_sub.configure(text=title)
        st = self.m_state
        alive = self.mirror_alive()
        head, detail, color = "", "", th.TEXT
        if not self.device_ready:
            head, detail, color = T("mir.no_phone_h"), T("mir.no_phone"), th.WARN
        elif st == "missing":
            head, detail, color = T("mir.missing_h"), T("msg.scrcpy_missing"), th.ERR
        elif st == "failed":
            head, detail, color = T("mir.failed_h"), (self.m_error or "-")[-300:], th.ERR
        elif st == "starting":
            head, detail, color = T("mir.starting"), T("mir.starting_d"), th.WARN
        elif st == "window":
            head, detail, color = T("mir.open_window"), (self.m_note or T("mir.window_hint")), th.OK
        elif st == "embedded":
            head, detail, color = T("mir.embedded"), self.m_note, th.OK  # detalhe vazio: o ecrã ocupa o espaço
        else:
            head, detail = T("mir.closed"), T("mir.closed_d")
        if self.fullscreen_active():
            head, detail, color = T("mir.fs_on"), T("mir.fs_on_d"), th.OK
        self.m_status.configure(text=head, text_color=color)
        self.m_detail.configure(text=detail)
        if detail:  # ligado e incorporado: sem texto extra, o espaço é do telemóvel
            self.m_detail.grid()
        else:
            self.m_detail.grid_remove()
        self.open_btn.configure(text=T("mir.close_btn") if alive else T("mir.retry"),
                                state="normal" if (self.device_ready or alive) else "disabled")
        icons_name = "x" if alive else "phone"
        self.open_btn.configure(image=icons.icon(icons_name, "on_accent", 17))
        if self.m_hint is not None:
            if st in ("window", "embedded", "starting", "failed", "missing"):
                self.m_hint.grid_remove()
            else:
                self.m_hint.grid()
        if st == "failed" or st == "missing":
            self.diag_btn.grid()
        else:
            self.diag_btn.grid_remove()
        if self.embedded_mode() and hasattr(self, "mir_ph"):
            self.mir_ph.configure(text="" if st == "embedded" else (T("mir.starting") if st == "starting" else T("mir.idle")))
            if st == "embedded":
                self.mir_ph.place_forget()
            else:
                self.mir_ph.place(relx=0.5, rely=0.5, anchor="center")
        if self.empty is not None:
            show_empty = st != "embedded"
            if show_empty:
                self.e_title.configure(text=head, text_color=color)
                self.e_detail.configure(text=detail)
                if alive:
                    txt = T("mir.cancel_btn") if st == "starting" else T("mir.close_btn")
                else:
                    txt = T("mir.retry_again") if st in ("failed",) else T("mir.retry")
                self._e_txt = txt
                self.e_open.configure(text=self._e_short(txt), image=icons.icon("x" if alive else "phone", "on_accent", 20),
                                      state="normal" if (self.device_ready or alive) else "disabled")
                if st in ("failed", "missing"):
                    self.e_diag.grid()
                else:
                    self.e_diag.grid_remove()
            if show_empty != self._empty_on or show_empty:
                self._empty_on = show_empty
                if show_empty:
                    self.layout_mirror()
                else:
                    self.empty.place_forget()
            if st == "embedded":
                self.close_btn.grid()
            else:
                self.close_btn.grid_remove()
        en = "normal" if self.device_ready else "disabled"
        for k, b in self.tool_btns.items():
            if k not in ("more", "rec") and b.cget("state") != en:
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

    # ------------------------------------------------------------------ ecrã inteiro (nativo do scrcpy)
    def _fs(self) -> FullscreenController:
        if getattr(self, "_fs_ctl", None) is None:
            self._fs_ctl = FullscreenController(
                available=lambda: self.device_ready, stop_session=self._fs_stop_session, session_gone=self._fs_session_gone,
                launch=self._fs_launch, restore=self._fs_restore, monitor_rect=self._fs_monitor, make_pill=self._fs_make_pill,
                destroy_pill=self._fs_destroy_pill, notify=self._fs_notify, keys_down=self._fs_keys_down,
                lift_pill=self._fs_lift_pill)
        return self._fs_ctl

    def fullscreen_active(self) -> bool:
        c = getattr(self, "_fs_ctl", None)
        return bool(c and c.active)

    def _fs_monitor(self) -> tuple[int, int, int, int]:
        s = self.msession
        win = s.win if s else embed.Win32()
        try:
            root = win.root_of(self.host.winfo_id()) if win.ok else 0
            r = win.monitor_rect(root) if root else None
        except Exception:
            r = None
        if r and r[2] > 200 and r[3] > 200:
            return r
        self.update_idletasks()  # fora do Windows: o ecrã onde está a janela principal
        x0 = self.winfo_rootx()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        return (0 if x0 < sw else x0 - x0 % sw, 0, sw, sh)

    def _fs_stop_session(self):
        s, self.msession = self.msession, None
        self._fs_old = s
        self._cancel_retry()
        if s is not None:
            s.stop()
        if self.m_state in ("starting", "embedded", "window"):
            self.m_state = "idle"

    def _fs_session_gone(self) -> bool:
        s = getattr(self, "_fs_old", None)
        return s is None or s.proc is None or s.proc.poll() is not None

    def _fs_launch(self, rect) -> bool:
        """Abre o scrcpy em ecrã inteiro (janela própria) no monitor `rect`."""
        if not tools.find_tool("scrcpy", refresh=True):
            return False
        x, y = rect[0] + 40, rect[1] + 40
        opts = dict(vars(self.cfg), fullscreen=True, fs_x=x, fs_y=y)
        title = "APKit - " + (self.dev_info.get("name") or "Android")
        s = MirrorSession(self.device.serial, self.adb.path, None, opts, mode="window", log_path=paths.scrcpy_log_file(),
                          title=title, friendly_title=title)
        s.start()
        self.msession = s
        self.m_state, self.m_error, self.m_note = "starting", "", ""
        self.render_mirror_state()
        self._start_loop()
        self._fs_job = self.after(80, self._fs_tick)
        return True

    def _fs_restore(self):
        """Saiu do ecrã inteiro: o ecrã normal volta à coluna (espera um instante para o scrcpy anterior largar o telemóvel)."""
        def go():
            self.render_mirror_state()
            if self.device_ready and self.cfg.mirror_visible and not self.mirror_alive():
                self._mirror_retries = 0
                self.start_mirror()

        self.after(450, go)
        self.render_mirror_state()

    def _fs_make_pill(self, rect):
        """Botão discreto para sair, sempre por cima (é outra janela: o scrcpy em ecrã inteiro tapa tudo o que é do Tk)."""
        x, y, w, h = rect
        pill = tk.Toplevel(self)
        pill.withdraw()
        pill.overrideredirect(True)
        pill.attributes("-topmost", True)
        try:
            pill.attributes("-alpha", 0.55)
        except tk.TclError:
            pass
        pill.configure(bg=th.pick(th.RAISED))
        b = tk.Button(pill, text="✕  " + T("mir.fs_exit"), command=self.exit_fullscreen, bg=th.pick(th.RAISED),
                      fg=th.pick(th.TEXT), activebackground=th.pick(th.BORDER), activeforeground=th.pick(th.TEXT), bd=0,
                      padx=14, pady=7, font=(th.family(), -int(round(13 * self.tk_scale())), "bold"), cursor="hand2")
        b.pack()
        pill.bind("<Enter>", lambda e: pill.attributes("-alpha", 1.0))
        pill.bind("<Leave>", lambda e: pill.attributes("-alpha", 0.55))
        pill.update_idletasks()
        pw = pill.winfo_reqwidth()
        pill.geometry("+%d+%d" % (x + w - pw - 16, y + 14))
        pill.deiconify()
        pill.lift()
        pill.bind("<Escape>", lambda e: self.exit_fullscreen())
        pill.bind("<F11>", lambda e: self.exit_fullscreen())
        return pill

    def _fs_destroy_pill(self, pill):
        try:
            pill.destroy()
        except tk.TclError:
            pass

    def _fs_lift_pill(self, pill):
        try:
            pill.attributes("-topmost", True)
            pill.lift()
        except tk.TclError:
            pass

    def _fs_notify(self, kind: str):
        self.toast(T("msg.fs_unavailable") if kind == "unavailable" else T("msg.fs_failed"), "warn", 5)

    def _fs_keys_down(self) -> bool:
        win = embed.Win32()
        if not win.ok:
            return False
        return win.key_down(VK_ESCAPE) or win.key_down(VK_F11)

    def _fs_tick(self):
        self._fs_job = None
        c = getattr(self, "_fs_ctl", None)
        if c and c.active:
            c.poll()
            if c.active:
                self._fs_job = self.after(80, self._fs_tick)
            else:
                self.render_mirror_state()

    def toggle_fullscreen(self):
        c = self._fs()
        c.toggle()
        self.render_mirror_state()
        if c.active and self._fs_job is None:
            self._fs_job = self.after(80, self._fs_tick)

    def exit_fullscreen(self):
        c = getattr(self, "_fs_ctl", None)
        if c and c.exit():
            self.render_mirror_state()

    # ------------------------------------------------------------------ botão direito
    def poll_input(self):
        """Janela do scrcpy incorporada: o clique chega à janela de outro processo, não ao Tk. Aqui (a ~9 Hz, só chamadas
        baratas ao Win32) dá-se o foco do teclado ao ecrã quando se carrega nele e abre-se o menu do APKit no botão direito."""
        s = self.msession
        if not (s and s.state == "embedded" and s.win.ok and s.hwnd):
            self._rc_prev = False
            return
        w = s.win
        x, y = w.cursor_pos()
        over = w.window_at(x, y) == s.hwnd
        ld, lp = w.button_state(0x01)
        if over and (ld or lp) and not w.has_focus(s.hwnd):
            log.info("mirror: clique no ecrã incorporado: foco do teclado para hwnd=%#x", s.hwnd)
            w.focus(s.hwnd)
        if self.cfg.right_click == "menu":
            down, was = w.button_state(0x02)
            if over and (was or (down and not self._rc_prev)):
                self.mirror_context(x, y)
            self._rc_prev = down
        else:
            self._rc_prev = False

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

    def with_point(self, pt, fn):
        """Inspeccionar/cor/coordenadas precisam de um ponto: vem do clique (modo incorporado) ou pergunta-se (janela do scrcpy)."""
        if pt is None:
            w, h = self.device_wh()
            res = dialogs.form(self, T("ctx.pick_point"), [dict(key="x", label="X (0–%d)" % (w - 1), value=str(w // 2)),
                                                          dict(key="y", label="Y (0–%d)" % (h - 1), value=str(h // 2))],
                               T("btn.ok"), T("btn.cancel"), intro=T("ctx.pick_point_d"))
            try:
                pt = (max(0, min(int(res["x"]), w - 1)), max(0, min(int(res["y"]), h - 1))) if res else None
            except (ValueError, KeyError):
                pt = None
            if pt is None:
                return
        fn(pt)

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
            dict(text=T("ctx.inspect"), icon="search", command=lambda: self.with_point(pt, self.inspect_at), enabled=d),
            dict(text=T("ctx.color"), icon="palette", command=lambda: self.with_point(pt, self.pick_color), enabled=d),
            dict(text=T("ctx.coords"), icon="cursor", command=lambda: self.with_point(pt, self.copy_coords), enabled=d),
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
