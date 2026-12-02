"""Guia de primeira ligação e assistente de ligação sem fios (v0.2.5): janelas por passos no estilo do APKit.

`StepWindow` = janela não bloqueante (a interface continua a actualizar-se) com passos numerados, ícone, barra de progresso
e botões Voltar / Seguinte / Fechar. `GuideMixin` liga-a à aplicação: detecta o telemóvel no USB (mesmo sem depuração),
reage ao estado do adb (por autorizar...) e fecha-se sozinha quando o estado muda."""
from __future__ import annotations

import logging
import threading
import time
import tkinter as tk
from typing import Callable

import customtkinter as ctk

from . import guide, icons, wireless
from . import theme as th
from .i18n import T
from .widgets import btn, entry, label, option, switch

log = logging.getLogger("apkit")


class StepWindow(ctk.CTkToplevel):
    """Janela por passos. `steps` = lista de dict(title, icon, build(body, win), ready() -> bool opcional, on_enter())."""

    def __init__(self, app, title: str, steps: list[dict], width: int = 600, on_close: Callable | None = None,
                 check: tuple[str, tk.BooleanVar] | None = None):
        super().__init__(app)
        self.app = app
        self.steps = steps
        self.index = -1
        self.width = width
        self._on_close = on_close
        self.alive = True
        self.title(title)
        self.configure(fg_color=th.BG)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=26, pady=(20, 0))
        self.pill = ctk.CTkLabel(top, text="", font=("", 12, "bold"), text_color=th.accent(), fg_color=th.pick(th.RAISED),
                                 corner_radius=10, padx=10, pady=2)
        self.pill.pack(side="left")
        self.bar = ctk.CTkProgressBar(self, height=6, corner_radius=3, fg_color=th.pick(th.RAISED), progress_color=th.accent())
        self.bar.pack(fill="x", padx=26, pady=(10, 0))
        self.bar.set(0)
        self.ring = ctk.CTkFrame(self, width=76, height=76, corner_radius=38, fg_color=th.pick(th.RAISED))
        self.ring.pack(pady=(18, 0))
        self.ring.pack_propagate(False)
        self.ico = ctk.CTkLabel(self.ring, text="")
        self.ico.place(relx=0.5, rely=0.5, anchor="center")
        self.head = label(self, "", 20, "bold", anchor="center")
        self.head.pack(fill="x", padx=26, pady=(12, 4))
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=30, pady=(0, 6))
        self.foot = ctk.CTkFrame(self, fg_color="transparent")
        self.foot.pack(fill="x", padx=26, pady=(8, 18))
        self.next_btn = btn(self.foot, T("gd.next"), self.next, "primary", "check", height=36)
        self.next_btn.pack(side="right", padx=(8, 0))
        self.back_btn = btn(self.foot, T("gd.back"), self.back, "secondary", height=36)
        self.back_btn.pack(side="right", padx=(8, 0))
        self.close_btn = btn(self.foot, T("btn.close"), self.close, "ghost", height=36)
        self.close_btn.pack(side="left")
        self.check_var = None
        if check:
            self.check_var = check[1]
            switch(self.foot, check[0], check[1]).pack(side="left", padx=(14, 0))
        self.geometry("%dx%d" % (self._lw(), 560))
        self.show(0)
        self.place_center()
        self.transient(app.winfo_toplevel())
        self.after(60, self._focus)

    def _lw(self) -> int:
        sc = self._get_window_scaling() or 1.0
        return min(self.width, int(self.winfo_screenwidth() / sc) - 24)

    def _focus(self):
        try:
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass

    def place_center(self):
        self.update_idletasks()
        sc = self._get_window_scaling() or 1.0
        h = min(int(self.winfo_reqheight() / sc) + 4, int(self.winfo_screenheight() / sc * 0.92))
        w = self._lw()
        try:
            p = self.app.winfo_toplevel()
            x = p.winfo_rootx() + max((p.winfo_width() - int(w * sc)) // 2, 0)
            y = p.winfo_rooty() + max((p.winfo_height() - int(h * sc)) // 3, 0)
        except tk.TclError:
            x, y = 120, 80
        x = max(0, min(x, self.winfo_screenwidth() - int(w * sc)))
        y = max(0, min(y, self.winfo_screenheight() - int(h * sc) - 40))
        self.geometry("%dx%d+%d+%d" % (w, h, x, y))

    # -- navegação ------------------------------------------------------------
    def show(self, i: int):
        if not self.alive or not (0 <= i < len(self.steps)):
            return
        self.index = i
        st = self.steps[i]
        for w in self.body.winfo_children():
            w.destroy()
        n = len(self.steps)
        self.pill.configure(text=T("gd.step_of", i=i + 1, n=n))
        self.bar.set((i + 1) / n)
        self.ico.configure(image=icons.icon(st.get("icon", "phone"), st.get("icon_color", "accent"), 38))
        self.head.configure(text=st["title"])
        st["build"](self.body, self)
        last = i == n - 1
        self.next_btn.configure(text=st.get("next_text") or (T("gd.finish") if last else T("gd.next")))
        self.back_btn.configure(state="normal" if i > 0 else "disabled")
        self.refresh_buttons()
        if st.get("on_enter"):
            st["on_enter"](self)
        self.place_center()

    def refresh_buttons(self):
        if not self.alive:
            return
        st = self.steps[self.index]
        ready = st.get("ready")
        self.next_btn.configure(state="normal" if (ready is None or ready()) else "disabled")

    def next(self):
        if self.index >= len(self.steps) - 1:
            self.close()
        else:
            self.show(self.index + 1)

    def back(self):
        if self.index > 0:
            self.show(self.index - 1)

    def close(self):
        if not self.alive:
            return
        self.alive = False
        cb, self._on_close = self._on_close, None
        if cb:
            try:
                cb(self)
            except Exception:
                log.exception("guia: fechar")
        try:
            self.destroy()
        except tk.TclError:
            pass


# -- peças reutilizáveis ---------------------------------------------------------------------
def numbered(parent, items, width=520, start=1):
    """Lista numerada: círculo com o número + texto."""
    for n, text in enumerate(items, start):
        r = ctk.CTkFrame(parent, fg_color="transparent")
        r.pack(fill="x", pady=3)
        c = ctk.CTkLabel(r, text=str(n), width=26, height=26, corner_radius=13, fg_color=th.accent(), text_color=th.on_accent(),
                         font=("", 12, "bold"))
        c.pack(side="left", anchor="n", padx=(0, 10))
        label(r, text, 13, wraplength=width - 50, justify="left").pack(side="left", fill="x", expand=True)


def status_line(parent, text, kind="muted"):
    col = {"ok": th.OK, "warn": th.WARN, "err": th.ERR}.get(kind, th.MUTED)
    r = ctk.CTkFrame(parent, fg_color=th.pick(th.RAISED), corner_radius=10)
    r.pack(fill="x", pady=(8, 2))
    lb = label(r, "  " + text, 13, color=col, anchor="w", justify="left", wraplength=500)
    lb.pack(fill="x", padx=12, pady=8)
    return lb


def problem_text(problem: str) -> str:
    return {"no_wifi": T("wl.p_no_wifi"), "other_network": T("wl.p_other_network"), "tcpip": T("wl.p_tcpip"),
            "connect": T("wl.p_connect"), "verify": T("wl.p_verify")}.get(problem, T("wl.p_generic"))


def result_rows(parent, steps):
    for s in steps:
        r = ctk.CTkFrame(parent, fg_color="transparent")
        r.pack(fill="x", pady=2)
        ctk.CTkLabel(r, text="", image=icons.icon("check" if s.ok else "x", "ok" if s.ok else "err", 16)).pack(side="left", padx=(0, 8))
        label(r, s.text, 13, wraplength=480, justify="left").pack(side="left", fill="x", expand=True)


class GuideMixin:
    """Estado do guia e do assistente sem fios."""

    GUIDE_PROBE_SEC = 6.0

    def guide_init(self):
        self._guide = None
        self._wiz = None
        self._guide_state = "none"
        self._guide_last_modal = ""
        self._usb_phones: list = []
        self._usb_probe_t = 0.0
        self._usb_probe_busy = False
        self._guide_boot = time.time()
        self._guide_started = False
        self._wl_busy = False
        self._prepare_done: dict = {}
        self._guide_probe = guide.probe_usb  # (os testes trocam por um falso)

    # -- chamado de 1 em 1 s ----------------------------------------------------------------
    def guide_tick(self):
        if self._stop.is_set():
            return
        try:
            devices = list(getattr(self, "devices", []) or [])
            enabled = not self.cfg.guide_hide
            if enabled and not self._usb_probe_busy and not any(d.ready for d in devices) and \
                    time.time() - self._usb_probe_t > self.GUIDE_PROBE_SEC:
                self._probe_usb_async()
            phones = [] if any(d.ready for d in devices) else self._usb_phones
            st = guide.guide_state(devices, phones, getattr(self, "adb_error", "") or "")
            prev, self._guide_state = self._guide_state, st
            g = self._guide
            if g is not None and g.alive:
                g.event_state(st)
                return
            if not enabled or self.state() == "iconic" or getattr(self, "_splash", None):
                return
            if not self._guide_started and not self.cfg.guide_done and time.time() - self._guide_boot > 1.8:
                self._guide_started = True
                self.guide_open(0, auto=True)
                return
            step = guide.modal_for(st)
            if step and st != prev:
                self.guide_open({"debug": 1, "authorize": 2}[step], auto=True, mini=True)
        except Exception:
            log.exception("guide_tick")

    def _probe_usb_async(self):
        self._usb_probe_busy = True

        def run():
            try:
                res = self._guide_probe()
            except Exception:
                res = []
            self._usb_phones = res
            self._usb_probe_t = time.time()
            self._usb_probe_busy = False

        threading.Thread(target=run, daemon=True).start()

    # -- o guia ------------------------------------------------------------------------------
    def guide_open(self, step: int = 0, auto: bool = False, mini: bool = False):
        if self._guide is not None and self._guide.alive:
            self._guide.show(step)
            self._guide._focus()
            return self._guide
        keep = tk.BooleanVar(value=self.cfg.guide_hide)
        g = GuideWindow(self, keep, mini=mini)
        g.show(step)
        self._guide = g
        return g

    def guide_closed(self, g: "GuideWindow"):
        self.cfg.guide_hide = bool(g.check_var.get()) if g.check_var is not None else self.cfg.guide_hide
        if g.reached_end or g.index >= 3:
            self.cfg.guide_done = True
        self.save_cfg()
        self._guide = None

    # -- assistente sem fios ---------------------------------------------------------------
    def wireless_open(self, step: int = 0):
        if self._wiz is not None and self._wiz.alive:
            self._wiz.show(step)
            self._wiz._focus()
            return
        self._wiz = WirelessWizard(self)
        self._wiz.show(step)

    def usb_serial(self) -> str:
        for d in getattr(self, "devices", []) or []:
            if d.ready and ":" not in d.serial:
                return d.serial
        return ""

    def remember_wifi(self, o):
        self.cfg.wifi_last = {"ip": o.ip, "port": o.port, "name": self.dev_info.get("name", "") if getattr(self, "dev_info", None) else "",
                              "serial": self.usb_serial()}
        self.save_cfg()

    def wireless_reconnect(self):
        """Volta a ligar ao último telemóvel sem fios (IP e porta guardados)."""
        last = dict(self.cfg.wifi_last)
        pc = wireless.local_ips()

        def done(o):
            if isinstance(o, Exception):
                self.toast(str(o), "err", 8)
                return
            self.toast(o.steps[-1].text if o.steps else T("wl.fail"), "ok" if o.ok else "err", 8)
            self._wake.set()

        self.bg(lambda: wireless.reconnect(self.adb, last, pc_ips=pc), done)

    def wireless_off(self):
        last, usb = dict(self.cfg.wifi_last), self.usb_serial()

        def done(o):
            self.toast(T("wl.off_done"), "ok", 5)
            self._wake.set()

        self.bg(lambda: wireless.disconnect(self.adb, last, usb), done)

    def open_dev_options(self):
        """Abre a página «Opções de programador» no telemóvel (útil para a depuração sem fios)."""
        if not self.device_ready:
            self.toast(T("msg.need_phone"), "warn")
            return
        self.bg(lambda: self.adb.run("shell", "am", "start", "-a", "android.settings.APPLICATION_DEVELOPMENT_SETTINGS", timeout=10),
                lambda r: self.toast(T("gd.devopts_opened") if getattr(r, "ok", False) else T("gd.devopts_fail"), "info", 5))


class GuideWindow(StepWindow):
    def __init__(self, app, keep: tk.BooleanVar, mini: bool = False):
        self.mini = mini
        self.reached_end = False
        self.brand = tk.StringVar(value=guide.BRAND_NAMES["generic"])
        self.prepare_rows: list = []
        steps = [
            dict(title=T("gd.s1_t"), icon="phone", build=self._b_plug, ready=lambda: True),
            dict(title=T("gd.s2_t"), icon="settings", build=self._b_debug, ready=lambda: self.app._guide_state in ("unauthorized", "ready", "offline")),
            dict(title=T("gd.s3_t"), icon="shield", build=self._b_auth, ready=lambda: self.app._guide_state == "ready"),
            dict(title=T("gd.s4_t"), icon="check", build=self._b_prepare, ready=lambda: self.app._prepare_done.get("all", False),
                 on_enter=self._start_prepare),
            dict(title=T("gd.s5_t"), icon="wifi", build=self._b_wifi, next_text=T("gd.next")),
            dict(title=T("gd.s6_t"), icon="check", icon_color="ok", build=self._b_done, next_text=T("gd.finish"), on_enter=self._reached),
        ]
        super().__init__(app, T("gd.title"), steps, 600, on_close=app.guide_closed, check=(T("gd.never"), keep))
        self.refresh_job = None

    def _reached(self, *_):
        self.reached_end = True

    # -- passo 1: cabo
    def _b_plug(self, body, win):
        label(body, T("gd.s1_d"), 13, color=th.MUTED, wraplength=520, justify="left").pack(fill="x")
        numbered(body, [T("gd.s1_a"), T("gd.s1_b"), T("gd.s1_c")])
        self._live = status_line(body, T("gd.waiting"))
        self._paint_live()

    def _paint_live(self):
        lb = getattr(self, "_live", None)
        if lb is None or not lb.winfo_exists():
            return
        st = self.app._guide_state
        phones = self.app._usb_phones
        txt, kind = {
            "none": (T("gd.waiting"), "muted"),
            "usb_no_debug": (T("gd.found_nodebug", name=(phones[0].label if phones else "")), "warn"),
            "unauthorized": (T("gd.found_unauth"), "warn"),
            "offline": (T("gd.found_unauth"), "warn"),
            "ready": (T("gd.found_ready"), "ok"),
        }.get(st, ("", "muted"))
        lb.configure(text="  " + txt, text_color={"ok": th.OK, "warn": th.WARN}.get(kind, th.MUTED))

    # -- passo 2: depuração USB (guia por marca)
    def _b_debug(self, body, win):
        phones = self.app._usb_phones
        if phones:
            self.brand.set(guide.BRAND_NAMES[phones[0].brand])
        else:
            self.brand.set(guide.BRAND_NAMES.get(guide.brand_from_text(self.app.dev_info.get("brand", "") if getattr(self.app, "dev_info", None) else ""), guide.BRAND_NAMES["generic"]))
        label(body, T("gd.s2_d"), 13, color=th.MUTED, wraplength=520, justify="left").pack(fill="x")
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x", pady=(10, 4))
        label(r, T("gd.brand"), 12, color=th.MUTED).pack(side="left", padx=(0, 8))
        self.steps_box = ctk.CTkFrame(body, fg_color="transparent")
        option(r, [guide.BRAND_NAMES[k] for k in guide.BRAND_ORDER], self.brand, width=330, command=lambda v: self._paint_brand()).pack(side="left")
        self.steps_box.pack(fill="x", pady=(2, 0))
        self._paint_brand()
        status_line(body, T("gd.s2_wait"))

    def _paint_brand(self):
        if not hasattr(self, "steps_box") or not self.steps_box.winfo_exists():
            return
        for w in self.steps_box.winfo_children():
            w.destroy()
        key = next((k for k, v in guide.BRAND_NAMES.items() if v == self.brand.get()), "generic")
        numbered(self.steps_box, guide.GUIDE_STEPS[key])
        label(self.steps_box, T("gd.universal", path=guide.UNIVERSAL_PATH), 11, color=th.FAINT, wraplength=520, justify="left").pack(fill="x", pady=(6, 0))
        self.place_center()

    # -- passo 3: autorizar
    def _b_auth(self, body, win):
        label(body, T("gd.s3_d"), 14, wraplength=520, justify="left").pack(fill="x", pady=(0, 6))
        numbered(body, [T("gd.s3_a"), T("gd.s3_b"), T("gd.s3_c")])
        label(body, T("gd.s3_hint"), 12, color=th.FAINT, wraplength=520, justify="left").pack(fill="x", pady=(6, 0))
        self._live = status_line(body, T("gd.s3_wait"))
        self._paint_live2()

    def _paint_live2(self):
        lb = getattr(self, "_live", None)
        if lb is None or not lb.winfo_exists():
            return
        if self.app._guide_state == "ready":
            lb.configure(text="  " + T("gd.found_ready"), text_color=th.OK)

    # -- passo 4: preparar (automático)
    def _b_prepare(self, body, win):
        label(body, T("gd.s4_d"), 13, color=th.MUTED, wraplength=520, justify="left").pack(fill="x")
        self.prep_box = ctk.CTkFrame(body, fg_color="transparent")
        self.prep_box.pack(fill="x", pady=(8, 0))
        self.prep_labels = {}
        for key, text in (("model", T("gd.p_model")), ("awake", T("gd.p_awake"))):
            r = ctk.CTkFrame(self.prep_box, fg_color="transparent")
            r.pack(fill="x", pady=3)
            ic = ctk.CTkLabel(r, text="", image=icons.icon("refresh", "muted", 16))
            ic.pack(side="left", padx=(0, 8))
            lb = label(r, text, 13, wraplength=480, justify="left")
            lb.pack(side="left")
            self.prep_labels[key] = (ic, lb, text)
        btn(body, T("gd.open_devopts"), self.app.open_dev_options, "secondary", "settings", height=34).pack(anchor="w", pady=(12, 0))
        label(body, T("gd.devopts_hint"), 11, color=th.FAINT, wraplength=520, justify="left").pack(fill="x", pady=(4, 0))

    def _start_prepare(self, win):
        app = self.app
        if app._prepare_done.get("all"):
            self._paint_prepare()
            return
        app._prepare_done = {}

        def work():
            res = {}
            info = dict(getattr(app, "dev_info", {}) or {})
            res["model"] = (info.get("name") or "Android") + (" · Android " + info["android"] if info.get("android") else "")
            r = app.adb.run("shell", "svc", "power", "stayon", "usb", timeout=10)  # ecrã ligado enquanto o cabo está ligado
            res["awake"] = r.ok
            return res

        def done(res):
            if isinstance(res, Exception):
                res = {"model": "Android", "awake": False}
            app._prepare_done = dict(res, all=True)
            if self.alive:
                self._paint_prepare()
                self.refresh_buttons()

        app.bg(work, done)

    def _paint_prepare(self):
        d = self.app._prepare_done
        if not hasattr(self, "prep_labels"):
            return
        for key, (ic, lb, base) in self.prep_labels.items():
            if not lb.winfo_exists():
                continue
            if key == "model" and d.get("model"):
                lb.configure(text=d["model"])
                ic.configure(image=icons.icon("check", "ok", 16))
            elif key == "awake" and "awake" in d:
                ic.configure(image=icons.icon("check" if d["awake"] else "alert", "ok" if d["awake"] else "warn", 16))
                lb.configure(text=base if d["awake"] else T("gd.p_awake_fail"))

    # -- passo 5: sem fios (opcional)
    def _b_wifi(self, body, win):
        label(body, T("gd.s5_d"), 13, color=th.MUTED, wraplength=520, justify="left").pack(fill="x")
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=(10, 0))
        btn(row, T("gd.wifi_go"), lambda: self.app.wireless_open(1), "primary", "wifi", height=38).pack(side="left")
        btn(row, T("gd.wifi_skip"), self.next, "secondary", height=38).pack(side="left", padx=8)
        last = self.app.cfg.wifi_last
        if last.get("ip"):
            status_line(body, T("gd.wifi_saved", ip=last["ip"], port=last.get("port", 5555)), "ok")

    # -- passo 6: pronto
    def _b_done(self, body, win):
        last = self.app.cfg.wifi_last
        wifi = bool(last.get("ip"))
        label(body, T("gd.s6_d_wifi") if wifi else T("gd.s6_d"), 14, wraplength=520, justify="left").pack(fill="x")
        if wifi:
            row = ctk.CTkFrame(body, fg_color="transparent")
            row.pack(fill="x", pady=(10, 0))
            btn(row, T("gd.reconnect"), lambda: self.app.wireless_reconnect(), "primary", "wifi", height=36).pack(side="left")
            status_line(body, T("gd.wifi_saved", ip=last["ip"], port=last.get("port", 5555)), "ok")
        label(body, T("gd.s6_tip"), 12, color=th.FAINT, wraplength=520, justify="left").pack(fill="x", pady=(10, 0))

    # -- eventos
    def event_state(self, st: str):
        """Estado do telemóvel mudou: avança sozinho e actualiza as mensagens; na versão «mini» fecha ao ficar pronto."""
        if not self.alive:
            return
        i = self.index
        if st == "ready" and self.mini and i <= 2:
            self.show(3)
            return
        target = {"usb_no_debug": 1, "unauthorized": 2, "offline": 2, "ready": 3}.get(st)
        if target is not None and i < target and i <= 2:
            self.show(target)
            return
        self._paint_live()
        self._paint_live2()
        self.refresh_buttons()


class WirelessWizard(StepWindow):
    """Ligação sem fios em 3 passos (com cabo) + emparelhamento Android 11+ (sem cabo)."""

    def __init__(self, app):
        self.outcome = None
        self.running = False
        steps = [
            dict(title=T("wl.s1_t"), icon="phone", build=self._b_cable, ready=lambda: bool(self.app.usb_serial()) or bool(self.outcome and self.outcome.ok)),
            dict(title=T("wl.s2_t"), icon="wifi", build=self._b_connect, ready=lambda: bool(self.outcome and self.outcome.ok), next_text=T("gd.next")),
            dict(title=T("wl.s3_t"), icon="check", icon_color="ok", build=self._b_done, next_text=T("gd.finish")),
        ]
        super().__init__(app, T("wl.title"), steps, 600)

    # 1
    def _b_cable(self, body, win):
        label(body, T("wl.s1_d"), 13, color=th.MUTED, wraplength=520, justify="left").pack(fill="x")
        numbered(body, [T("wl.s1_a"), T("wl.s1_b")])
        ok = bool(self.app.usb_serial())
        status_line(body, T("wl.cable_ok") if ok else T("wl.cable_wait"), "ok" if ok else "warn")
        last = self.app.cfg.wifi_last
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=(10, 0))
        if last.get("ip"):
            btn(row, T("wl.reconnect_to", ip=last["ip"]), self.app.wireless_reconnect, "primary", "wifi", height=36).pack(side="left")
        btn(row, T("wl.pair_open"), lambda: PairWizard(self.app), "secondary", "link", height=36).pack(side="left", padx=(0 if not last.get("ip") else 8, 0))
        btn(row, T("wl.manual"), self.app.wireless_dialog, "ghost", height=36).pack(side="left", padx=8)

    # 2
    def _b_connect(self, body, win):
        label(body, T("wl.s2_d"), 13, color=th.MUTED, wraplength=520, justify="left").pack(fill="x")
        self.go_btn = btn(body, T("wl.go"), self.run_setup, "primary", "wifi", height=40)
        self.go_btn.pack(anchor="w", pady=(10, 4))
        self.res_box = ctk.CTkFrame(body, fg_color="transparent")
        self.res_box.pack(fill="x", pady=(4, 0))
        if self.outcome:
            self._paint_outcome()

    def run_setup(self):
        if self.running:
            return
        self.running = True
        self.go_btn.configure(state="disabled", text=T("wl.working"))
        for w in self.res_box.winfo_children():
            w.destroy()
        app = self.app
        pc = wireless.local_ips()

        def work():
            return wireless.setup_cable(app.adb, pc_ips=pc)

        def done(o):
            self.running = False
            if isinstance(o, Exception):
                o = wireless.Outcome(False, steps=[wireless.Step("tcpip", False, str(o))], problem="tcpip")
            self.outcome = o
            if o.ok:
                app.remember_wifi(o)
            if self.alive:
                self.go_btn.configure(state="normal", text=T("wl.retry") if not o.ok else T("wl.go"))
                self._paint_outcome()
                self.refresh_buttons()
                app._wake.set()

        app.bg(work, done)

    def _paint_outcome(self):
        if not hasattr(self, "res_box") or not self.res_box.winfo_exists():
            return
        for w in self.res_box.winfo_children():
            w.destroy()
        o = self.outcome
        result_rows(self.res_box, o.steps)
        if not o.ok and o.problem:
            status_line(self.res_box, problem_text(o.problem), "err")

    # 3
    def _b_done(self, body, win):
        o = self.outcome
        ok = bool(o and o.ok)
        label(body, T("wl.s3_d") if ok else T("wl.s3_not"), 14, wraplength=520, justify="left").pack(fill="x")
        if ok:
            status_line(body, T("gd.wifi_saved", ip=o.ip, port=o.port), "ok")
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=(10, 0))
        btn(row, T("gd.reconnect"), self.app.wireless_reconnect, "secondary", "wifi", height=36).pack(side="left")
        btn(row, T("wl.off"), self.app.wireless_off, "secondary", "x", height=36).pack(side="left", padx=8)


class PairWizard(StepWindow):
    """Android 11+ sem cabo: emparelhar com o código de 6 dígitos (porta de ligação por mDNS)."""

    def __init__(self, app):
        self.outcome = None
        self.hp = tk.StringVar()
        self.code = tk.StringVar()
        self.found = tk.StringVar(value="")
        steps = [
            dict(title=T("pr.s1_t"), icon="settings", build=self._b_intro),
            dict(title=T("pr.s2_t"), icon="link" if False else "wifi", build=self._b_form, next_text=T("pr.do"), ready=lambda: True),
            dict(title=T("pr.s3_t"), icon="check", icon_color="ok", build=self._b_result, next_text=T("gd.finish")),
        ]
        super().__init__(app, T("pr.title"), steps, 600)
        self.next_btn.configure(command=self._next)

    def _next(self):
        if self.index == 1:
            self.run_pair()
        else:
            self.next()

    def _b_intro(self, body, win):
        label(body, T("pr.s1_d"), 13, color=th.MUTED, wraplength=520, justify="left").pack(fill="x")
        numbered(body, [T("pr.s1_a"), T("pr.s1_b"), T("pr.s1_c")])
        btn(body, T("gd.open_devopts"), self.app.open_dev_options, "secondary", "settings", height=34).pack(anchor="w", pady=(10, 0))

    def _b_form(self, body, win):
        label(body, T("pr.s2_d"), 13, color=th.MUTED, wraplength=520, justify="left").pack(fill="x")
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x", pady=(10, 0))
        btn(r, T("pr.search"), self.search, "secondary", "search", height=34).pack(side="left")
        self.search_lb = label(r, "", 12, color=th.MUTED)
        self.search_lb.pack(side="left", padx=10)
        label(body, T("pr.addr"), 12, color=th.MUTED).pack(fill="x", pady=(10, 2))
        entry(body, textvariable=self.hp, placeholder_text="192.168.1.20:37215").pack(fill="x")
        label(body, T("pr.code"), 12, color=th.MUTED).pack(fill="x", pady=(8, 2))
        entry(body, textvariable=self.code, placeholder_text="123456", width=160).pack(anchor="w")
        self.err_lb = label(body, "", 12, color=th.ERR, wraplength=520, justify="left")
        self.err_lb.pack(fill="x", pady=(6, 0))

    def search(self):
        self.search_lb.configure(text=T("pr.searching"), text_color=th.MUTED)

        def done(svcs):
            if not self.alive:
                return
            svcs = [] if isinstance(svcs, Exception) else svcs
            pr = [s for s in svcs if s.kind == "pairing"]
            if pr:
                self.hp.set(pr[0].hostport)
                self.search_lb.configure(text=T("pr.found", hp=pr[0].hostport), text_color=th.OK)
            else:
                self.search_lb.configure(text=T("pr.none"), text_color=th.WARN)

        self.app.bg(lambda: wireless.discover(self.app.adb), done)

    def run_pair(self):
        hp, code = self.hp.get().strip(), self.code.get().strip()
        from . import parsers

        if not parsers.valid_hostport(hp) or not (code.isdigit() and len(code) == 6):
            self.err_lb.configure(text=T("pr.bad"))
            return
        self.err_lb.configure(text="")
        self.next_btn.configure(state="disabled", text=T("wl.working"))
        pc = wireless.local_ips()

        def done(o):
            if isinstance(o, Exception):
                o = wireless.Outcome(False, steps=[wireless.Step("pair", False, str(o))])
            self.outcome = o
            if o.ok:
                self.app.remember_wifi(o)
                self.app._wake.set()
            if self.alive:
                self.show(2)

        self.app.bg(lambda: wireless.pair_and_connect(self.app.adb, hp, code, pc_ips=pc), done)

    def _b_result(self, body, win):
        o = self.outcome
        if o is None:
            return
        label(body, T("pr.s3_ok") if o.ok else T("pr.s3_fail"), 14, wraplength=520, justify="left").pack(fill="x", pady=(0, 6))
        result_rows(body, o.steps)
        if not o.ok:
            btn(body, T("gd.back"), self.back, "secondary", height=34).pack(anchor="w", pady=(10, 0))
