"""Janela principal do APKit: abas no topo + coluna fixa do ecrã espelhado à direita."""
from __future__ import annotations

import logging
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk

import customtkinter as ctk

from . import __version__, config as cfgmod, dialogs, icon, icons, parsers, paths, splash as splashmod, tools
from . import theme as th
from .adbclient import Adb
from .i18n import T, get_lang, set_lang
from .parsers import Device
from .lagmeter import LagMeter
from .ui_guide import GuideMixin
from .ui_apps import AppsMixin
from .ui_device import DeviceMixin
from .ui_errors import ErrorsMixin
from .ui_files import FilesMixin
from .ui_mirror import MirrorMixin
from .ui_settings import SettingsMixin
from .widgets import F, TabBar, btn, label, tip

log = logging.getLogger("apkit")

try:  # arrastar e largar ficheiros
    from tkinterdnd2 import DND_FILES, TkinterDnD

    HAS_DND = True
except Exception:  # pragma: no cover
    HAS_DND = False

if HAS_DND:

    class _Root(ctk.CTk, TkinterDnD.DnDWrapper):  # type: ignore[misc]
        pass
else:

    class _Root(ctk.CTk):  # type: ignore[no-redef]
        pass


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


TABS = [("device", "nav.device", "device"), ("apps", "nav.apps", "apps"), ("errors", "nav.errors", "alert"),
        ("files", "nav.files", "folder")]
MIN_W, MIN_H = 880, 560


_MEMO = {"on": False}


def _install_draw_memo():
    """Durante a troca de tema a geometria dos widgets não muda: poupa-se o recálculo das formas arredondadas
    (metade do custo de redesenhar) e só se repintam as cores."""
    from customtkinter.windows.widgets.core_rendering.draw_engine import DrawEngine

    if getattr(DrawEngine, "_apk_memo", False):
        return
    orig = DrawEngine.draw_rounded_rect_with_border

    def memo(self, *a, **kw):
        if _MEMO["on"] and not kw and getattr(self, "_apk_args", None) == a:
            return False
        r = orig(self, *a, **kw)
        self._apk_args = a if not kw else None
        return r

    DrawEngine.draw_rounded_rect_with_border = memo
    DrawEngine._apk_memo = True


_install_draw_memo()


class App(AppsMixin, DeviceMixin, ErrorsMixin, FilesMixin, GuideMixin, MirrorMixin, SettingsMixin, _Root):
    def __init__(self):
        super().__init__()
        self.withdraw()
        icon.install_ctk_patch()
        icons.refresh()  # imagens de um Tk anterior (testes/reinício na mesma sessão) deixam de existir: repintar do zero
        self.cfg = cfgmod.load_config()
        set_lang(self.cfg.lang)
        paths.set_storage_root(self.cfg.storage_dir)
        tools.set_prefer(self.cfg.tools_prefer)
        th.apply(self.cfg.theme, self.cfg.accent_for(self.cfg.theme))
        self.adb = Adb()
        self._ui_q: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self.title("APKit")
        self.configure(fg_color=th.BG)
        sw0, sh0 = self.logical_screen()
        self.minsize(min(MIN_W, sw0), min(MIN_H, sh0 - 40))
        self._set_icon()

        # estado do telemóvel
        self.devices: list[Device] = []
        self.device: Device | None = None
        self.sel_serial = ""
        self.adb_error = ""
        self.dev_info: dict = {}
        self.live: dict = {}
        self.mem: dict = {}
        self.device_ready = False
        self.pkg_info: dict = {}
        self.apk_info: dict = {}
        self.busy: dict[str, str] = {}
        self.lag = LagMeter()
        self._versions_due = 0.0
        self._live_due = 0.0
        self._pids_due = 0.0
        self._orient_due = 0.0
        self._status_sig = None
        self.page = ""
        self.pages: dict[str, ctk.CTkFrame] = {}
        self._toast_job = None
        self._building = False
        self._theme_gen, self._page_gen, self._theme_hooks = 0, {}, []
        self._alert_title = False
        self._prebuild: list[str] = []
        self._last_input = 0.0
        for ev in ("<Motion>", "<Key>", "<Button>", "<MouseWheel>"):
            self.bind_all(ev, self._note_input, add="+")

        self.init_apps()
        self.init_device()
        self.init_errors()
        self.init_files()
        self.init_mirror()
        self.guide_init()

        sp = splashmod.Splash(self, T("splash.tagline"), "v" + __version__)
        self._splash = sp
        self.update()
        self.after(20, self._startup)

    # ------------------------------------------------------------------ arranque
    def _splash_pump(self):
        """Durante o arranque deixa a animação do ecrã inicial andar entre os passos pesados da construção."""
        sp = getattr(self, "_splash", None)
        if sp is None or getattr(self, "_pumping", False):
            return
        self._pumping = True
        try:
            sp.update()
        except tk.TclError:
            pass
        finally:
            self._pumping = False

    def _note_input(self, _e=None):
        self._last_input = time.time()

    def _startup(self):
        try:
            self.build_ui()
            self.select_app(self.cfg.selected or (self.cfg.apps[0].package if self.cfg.apps else ""), save=False)
            self.load_apk_infos()
            self.setup_dnd()
            self.bind_shortcuts()
        except Exception:
            log.exception("startup")
        threading.Thread(target=self._monitor_loop, daemon=True).start()
        threading.Thread(target=self._warm_tools, daemon=True).start()
        self.after(50, self._pump)
        self.after(1000, self._tick)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._prebuild = [p for p in ("device", "errors", "files", "settings") if p not in self.pages]
        self._wait_splash()

    def _warm_tools(self):
        """Aquece em segundo plano o que a interface precisaria de ir buscar a um subprocesso/disco no 1.º clique (versão do
        scrcpy na abertura do ecrã e nas Definições, localização do adb/scrcpy)."""
        try:
            tools.find_tool("adb")
            if tools.find_tool("scrcpy"):
                tools.scrcpy_version()
        except Exception:
            log.exception("warm_tools")

    def ensure_page(self, pid: str):
        """Constrói a página uma só vez (fica em cache: mudar de separador depois disso só mostra/esconde)."""
        if pid not in self.pages:
            t0 = time.perf_counter()
            f = ctk.CTkFrame(self.main, fg_color=th.BG, corner_radius=0)
            self.pages[pid] = f
            f._align_page = True  # type: ignore[attr-defined]  # layout_check: blocos com a mesma margem
            getattr(self, "build_page_" + pid)(f)
            self._page_gen[pid] = self._theme_gen
            log.info("página %s construída em %.0f ms", pid, (time.perf_counter() - t0) * 1000)
        return self.pages[pid]

    # -- construção em fatias: as páginas pesadas (Definições ~1 s, Dispositivo ~1 s) constroem primeiro o que se vê e deixam o
    # resto para fatias de ~0,2–0,4 s, para a interface nunca ficar parada mais do que isso e o clique responder logo.
    def defer_build(self, frame, steps):
        q = getattr(self, "_deferred", None)
        if q is None:
            q = self._deferred = []
        q.extend((frame, fn) for fn in steps)
        if len(q) == len(steps):
            self.after(10, self._run_deferred)

    def _run_deferred(self):
        q = getattr(self, "_deferred", [])
        if self._stop.is_set():
            return
        if q:
            frame, fn = q.pop(0)
            try:
                if frame.winfo_exists():
                    fn()
            except Exception:
                log.exception("construção diferida")
        if q:
            self.after(10, self._run_deferred)

    def flush_deferred(self):
        """Termina já o que ficou por construir (testes, verificação de layout, e acções que precisam desses controlos)."""
        q = getattr(self, "_deferred", [])
        while q:
            frame, fn = q.pop(0)
            try:
                if frame.winfo_exists():
                    fn()
            except Exception:
                log.exception("construção diferida")

    def _recolor_page(self, pid, pg):
        pg.configure(fg_color=th.BG)
        _MEMO["on"] = True
        try:
            self._recolor(pg)
        finally:
            _MEMO["on"] = False
        self._page_gen[pid] = self._theme_gen

    def _wait_splash(self):
        """O ecrã inicial só fica o mínimo (splash.DURATION) e sai logo que a 1.ª página está pronta. Enquanto espera,
        constrói outras páginas só se sobrar tempo dentro desse mínimo; o resto é feito depois, com a janela já aberta."""
        sp = self._splash
        if sp and self._prebuild and sp.elapsed < splashmod.DURATION - 0.25:
            pid = self._prebuild.pop(0)
            try:
                self.ensure_page(pid)
            except Exception:
                log.exception("pré-construção de %s", pid)
            self.after(2, self._wait_splash)
            return
        if sp and sp.elapsed < splashmod.DURATION:
            self.after(15, self._wait_splash)
            return
        if sp:
            sp.finish()
        self._splash = None
        self.apply_window_state()
        self.deiconify()
        self.lift()
        self.focus_force()
        log.info("janela principal visível %.2f s depois do ecrã inicial", time.time() - sp.t0 if sp else 0)
        self.after(300, self.after_first_show)
        self.after(1200, self._idle_prebuild)

    def logical_screen(self) -> tuple[int, int]:
        """Tamanho do ecrã em píxeis lógicos (o CTk multiplica as geometrias pela escala do Windows)."""
        sc = self._get_window_scaling() or 1.0
        return int(self.winfo_screenwidth() / sc), int(self.winfo_screenheight() / sc)

    def fit_geometry(self, geo: str) -> str:
        """Garante que a janela cabe no ecrã e fica visível (monitor trocado, escala mudou, geometria antiga)."""
        import re

        sw, sh = self.logical_screen()
        sc = self._get_window_scaling() or 1.0
        m = re.match(r"^(\d+)x(\d+)(?:([+-]-?\d+)([+-]-?\d+))?$", geo.strip())
        if not m:
            return ""
        w, h = int(m.group(1)), int(m.group(2))
        w = max(MIN_W, min(w, sw - 20))
        h = max(MIN_H, min(h, sh - 60))
        x = int(m.group(3)) if m.group(3) else (self.winfo_screenwidth() - int(w * sc)) // 2
        y = int(m.group(4)) if m.group(4) else 20
        x = max(0, min(x, self.winfo_screenwidth() - int(w * sc)))
        y = max(0, min(y, self.winfo_screenheight() - int(h * sc) - 40))
        return "%dx%d+%d+%d" % (w, h, x, y)

    def apply_window_state(self):
        st = self.cfg.window_state
        sw, sh = self.logical_screen()
        w = min(1360, max(MIN_W, sw - 120))
        h = min(840, max(MIN_H, sh - 140))
        geo = "%dx%d" % (w, h)
        if st == "remember" and self.cfg.win_geometry:
            geo = self.cfg.win_geometry
        self.geometry(self.fit_geometry(geo) or self.fit_geometry("%dx%d" % (w, h)))
        zoom = st == "maximized" or (st == "remember" and self.cfg.win_zoomed)
        if zoom:
            self.after(60, self.maximize)
        if self.cfg.always_on_top:
            self.attributes("-topmost", True)

    def maximize(self):
        try:
            if os.name == "nt":
                self.state("zoomed")
            else:
                self.attributes("-zoomed", True)
        except tk.TclError:
            pass
        # sem gestor de janelas (ex.: Xvfb) o -zoomed não faz nada: ocupa o ecrã à mão
        self.after(250, self._ensure_big)

    def _ensure_big(self):
        try:
            if self.winfo_width() < self.winfo_screenwidth() * 0.9 and os.name != "nt" and not self.attributes("-zoomed"):
                self.geometry("%dx%d+0+0" % (self.logical_screen()[0], self.logical_screen()[1] - 40))
            elif self.winfo_width() < self.winfo_screenwidth() * 0.9 and os.name != "nt":
                self.geometry("%dx%d+0+0" % (self.logical_screen()[0], self.logical_screen()[1] - 40))
        except tk.TclError:
            pass

    def after_first_show(self):
        if self.cfg.update_check:
            self.check_updates(silent=True)
        self.maybe_auto_mirror()

    def _set_icon(self):
        try:
            from PIL import ImageTk

            icon.ico_path()  # escreve o .ico só se ainda não existir (antes era a cada arranque: ~1 s)
            # vários tamanhos: o Tk/Windows escolhe o mais próximo para a barra de tarefas, Alt+Tab e a barra de título
            self._icon_phs = [ImageTk.PhotoImage(icon.make_icon(s)) for s in (16, 32, 48, 128)]
            self.iconphoto(True, *self._icon_phs)
            if os.name == "nt":
                icon.apply_window_icon(self)  # já: o CTk só põe o ícone azul dele se ainda ninguém chamou iconbitmap
                self.after(120, lambda: icon.apply_window_icon(self))  # e outra vez depois de a janela existir e de o tema/barra de título mudarem
                self.after(700, lambda: icon.apply_window_icon(self))
        except Exception:
            log.exception("icon")

    def report_callback_exception(self, exc, val, tb):
        """Erros dentro de callbacks do Tk: vão para o apkit.log (o stderr não existe no .exe sem consola)."""
        log.error("excepção num callback da interface", exc_info=(exc, val, tb))

    # ------------------------------------------------------------------ utilitários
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

    def toast(self, text: str, kind: str = "info", seconds: float = 6.0):
        col = {"info": th.TEXT, "ok": th.OK, "err": th.ERR, "warn": th.WARN}[kind]
        if not hasattr(self, "msg"):
            return
        self.msg.configure(text=text, text_color=col)
        if self._toast_job:
            self.after_cancel(self._toast_job)
        self._toast_job = self.after(int(seconds * 1000), lambda: self.msg.configure(text=""))

    def dialog(self, title, msg, buttons=None, stack: bool = False, width: int = 520):
        return dialogs.ask(self, title, msg, buttons or [("ok", T("btn.ok"), "primary")], width=width, stack=stack)

    def need_device(self) -> bool:
        if not self.device_ready:
            self.toast(T("msg.need_phone"), "err")
            return False
        return True

    def open_folder(self, p):
        p = paths.Path(p) if not isinstance(p, paths.Path) else p
        target = p if p.exists() else (p.parent if p.parent.exists() else paths.storage_root())
        if not target.exists():
            self.toast(T("msg.folder_not_yet", path=str(p)), "warn")
            return
        open_path(target)

    def out_label(self) -> str:
        """Nome da pasta de saída: a app seleccionada, ou o telemóvel."""
        e = self.selected_entry()
        return e.name if e else (self.dev_info.get("name") or "Dispositivo")

    def save_cfg(self):
        cfgmod.save_config(self.cfg)

    # ------------------------------------------------------------------ construção da interface
    def build_ui(self, page: str | None = None):
        """(Re)constrói toda a interface com o tema/idioma actuais."""
        self._building = True
        try:
            self.close_popups()
            self._theme_hooks = []
            self._page_gen = {}
            for w in self.winfo_children():
                if w is getattr(self, "_splash", None):
                    continue
                if isinstance(w, (ctk.CTkToplevel,)) or w.winfo_class() == "Toplevel":
                    continue
                w.destroy()
            icons.refresh()
            self.configure(fg_color=th.BG)
            self.pages = {}
            self.columnconfigure(0, weight=1)
            self.rowconfigure(1, weight=1)
            self.tabbar = TabBar(self, [(t, T(k), ic) for t, k, ic in TABS], self.show_page)
            self.tabbar.grid(row=0, column=0, sticky="ew")
            self._build_tab_right()
            ctk.CTkFrame(self, height=1, fg_color=th.BORDER).grid(row=0, column=0, sticky="sew")
            self.body = ctk.CTkFrame(self, fg_color=th.BG, corner_radius=0)
            self.body.grid(row=1, column=0, sticky="nsew")
            self.body.rowconfigure(0, weight=1)
            self.body.columnconfigure(0, weight=1)
            self.main = ctk.CTkFrame(self.body, fg_color=th.BG, corner_radius=0)
            self.main.grid(row=0, column=0, sticky="nsew")
            self.main.rowconfigure(0, weight=1)
            self.main.columnconfigure(0, weight=1)
            self._splash_pump()
            self.build_mirror_column(self.body)
            self._splash_pump()
            bottom = ctk.CTkFrame(self, fg_color=th.BAR, corner_radius=0, height=30)
            bottom.grid(row=2, column=0, sticky="ew")
            bottom.grid_propagate(False)
            self.act_lbl = ctk.CTkLabel(bottom, text="", font=F(12), text_color=th.accent(), anchor="w")
            self.act_lbl.pack(side="left", padx=(16, 0))
            self.msg = ctk.CTkLabel(bottom, text="", font=F(12), text_color=th.TEXT, anchor="w")
            self.msg.pack(side="left", padx=16)
            ctk.CTkLabel(bottom, text="APKit %s" % __version__, font=F(11), text_color=th.FAINT).pack(side="right", padx=16)
            self.out_btn = btn(bottom, T("btn.open_out"), lambda: self.open_folder(paths.storage_root()), "ghost", "folder",
                               height=24, size=12)
            self.out_btn.pack(side="right", padx=4)
            self.setup_dnd()
            target = page or self.cfg.last_tab or "apps"
            if target not in ("device", "apps", "errors", "files", "settings"):
                target = "apps"
            self.page = ""
            self._splash_pump()
            self.show_page(target)
            self._splash_pump()
            self.render_all()
            if not getattr(self, "_splash", None):  # reconstrução (tema/idioma): refaz as outras páginas em segundo plano
                self._prebuild = [p for p in ("apps", "device", "errors", "files", "settings") if p not in self.pages]
                self.after(400, self._idle_prebuild)
        finally:
            self._building = False

    def _idle_prebuild(self):
        """Constrói as páginas que faltam, uma de cada vez, só quando o utilizador está parado (sem rato/teclado há ~1 s)."""
        if self._stop.is_set() or not self._prebuild:
            return
        idle = time.time() - getattr(self, "_last_input", 0.0)
        if idle < 1.0 or self.msession is not None:  # com o ecrã do telemóvel aberto não se constrói nada em segundo plano (engasga o vídeo)
            self.after(400 if self.msession is None else 2000, self._idle_prebuild)
            return
        try:
            self.ensure_page(self._prebuild.pop(0))
        except Exception:
            log.exception("pré-construção")
        if self._prebuild:
            self.after(500, self._idle_prebuild)

    def logical_width(self) -> int:
        return int(self.winfo_width() / (self._get_window_scaling() or 1.0))

    def adapt_topbar(self):
        """Barra de cima compacta quando a janela é estreita: separadores só com ícone e botões sem texto."""
        try:
            lw = self.logical_width()
            if lw <= 1:
                return
            level = 0 if lw >= 1180 else (1 if lw >= 1000 else 2)
            if level == getattr(self, "_tb_level", None):
                return
            self._tb_level = level
            self.tabbar.set_level(level)
            self.render_status()
            self.apply_mirror_visibility()
        except tk.TclError:
            pass

    def _build_tab_right(self):
        r = self.tabbar.right
        self.chip = ctk.CTkButton(r, text="", height=32, corner_radius=16, fg_color=th.SURFACE2, hover_color=th.RAISED,
                                  text_color=th.TEXT, border_width=1, border_color=th.BORDER, font=F(12),
                                  command=self.on_chip, image=icons.icon("phone", "muted", 15), compound="left")
        self.chip.pack(side="left", padx=(0, 8))
        self.mirror_btn = btn(r, T("btn.mirror_show"), self.toggle_mirror_panel, "secondary", "eye", height=32, size=12)
        self.mirror_btn.pack(side="left", padx=4)
        h = btn(r, "", self.show_help, "tool", "help", height=32)
        h.pack(side="left", padx=4)
        tip(h, T("tip.help"))
        self.gear = btn(r, "", lambda: self.show_page("settings"), "tool", "settings", height=32)
        self.gear.pack(side="left", padx=(4, 0))
        tip(self.gear, T("nav.settings"))

    def show_page(self, pid: str):
        if pid == self.page:
            return
        for f in self.pages.values():
            f.grid_forget()
        pg = self.ensure_page(pid)
        if self._page_gen.get(pid, 0) != self._theme_gen and pid in self.pages:  # página construída com outro tema
            self._recolor_page(pid, pg)
        pg.grid(row=0, column=0, sticky="nsew")
        self.page = pid
        if pid != "settings":
            self.cfg.last_tab = pid
        self.tabbar.select(pid if pid != "settings" else "", notify=False)
        self.gear.configure(fg_color=th.accent_soft() if pid == "settings" else th.SURFACE2)
        self.on_page_shown(pid)
        self.after(40, self.mirror_refresh)  # o ecrã incorporado repinta-se depois de a página mudar

    def on_page_shown(self, pid: str):
        self._wake.set()  # o nível do logcat depende do separador
        if pid == "apps":
            self._versions_due = 0.0
            self._wake.set()
        elif pid == "device":
            self._live_due = 0.0
            self._wake.set()
        if pid == "errors":
            self.render_log_header()
            if self._alert_title:
                self._alert_title = False
                self.title("APKit")
        elif pid == "files":
            self.files_enter()
        elif pid == "device":
            self.device_enter()

    def render_all(self):
        self.render_status()
        self.render_cards()
        self.render_device()
        self.render_mirror_state()
        self.render_log_header()

    # ------------------------------------------------------------------ troca de tema sem reconstruir
    def on_theme(self, fn):
        """Regista uma função que repinta widgets «nativos» (tk/ttk, imagens) quando o tema muda."""
        self._theme_hooks.append(fn)

    def retheme(self, name: str, accent: str = "") -> float:
        """Aplica um tema/acento NO MESMO SÍTIO: as cores dos widgets são objectos vivos (theme.Col), por isso basta
        alterá-los, repintar os ícones e mandar cada widget visível redesenhar-se, num único passo e sem reconstruir
        a interface. As páginas escondidas ficam «velhas» e repintam-se quando forem abertas. Devolve os ms gastos."""
        t0 = time.perf_counter()
        self.close_popups()
        _install_draw_memo()
        flip = th.base_mode() != th.THEMES[th.resolve(name)]["base"]
        th.apply(name, accent, set_mode=False)
        icons.refresh()
        self._theme_gen += 1
        try:
            self.configure(fg_color=th.BG)
            if flip:  # o customtkinter só precisa de saber da mudança claro/escuro para as cores que não definimos
                self._silent_mode(th.base_mode())
            cur = self.pages.get(self.page)
            skip = {id(f) for pid, f in self.pages.items() if pid != self.page}
            _MEMO["on"] = True
            try:
                self._recolor(self, skip)
            finally:
                _MEMO["on"] = False
            self._page_gen = {self.page: self._theme_gen}
            for fn in list(self._theme_hooks):
                try:
                    fn()
                except Exception:
                    log.exception("tema: repintar")
            del cur
        except tk.TclError:
            log.exception("tema")
        ms = (time.perf_counter() - t0) * 1000
        log.info("tema %s aplicado em %.0f ms", name, ms)
        return ms

    @staticmethod
    def _silent_mode(mode: str):
        """Muda o modo claro/escuro do customtkinter sem o deixar redesenhar os ~800 widgets (já os redesenhamos nós,
        só os visíveis). Os widgets só ficam a saber o novo índice; as janelas (barra de título) são avisadas a sério."""
        from customtkinter.windows.widgets.appearance_mode import AppearanceModeTracker as tr
        from customtkinter.windows.widgets.appearance_mode.appearance_mode_base_class import CTkAppearanceModeBaseClass as base

        cbs = list(tr.callback_list)
        tr.callback_list[:] = []
        try:
            ctk.set_appearance_mode(mode)
        finally:
            tr.callback_list[:] = cbs
        for cb in cbs:
            owner = getattr(cb, "__self__", None)
            try:
                if isinstance(owner, (tk.Tk, tk.Toplevel)):
                    cb(mode.capitalize())
                elif owner is not None:
                    base._set_appearance_mode(owner, mode)
            except Exception:
                pass

    _LEAF_REDRAW = ("CTkButton", "CTkLabel", "CTkEntry", "CTkSwitch", "CTkSegmentedButton", "CTkOptionMenu", "CTkComboBox",
                    "CTkTextbox", "CTkProgressBar", "CTkScrollbar", "CTkCheckBox", "CTkRadioButton", "CTkSlider")

    def _recolor(self, w, skip=frozenset()):
        for c in w.winfo_children():
            if id(c) in skip:
                continue
            fn = getattr(c, "retheme", None)
            cn = type(c).__name__
            if fn is not None:
                fn()
            elif cn == "CTkScrollableFrame":
                col = c._parent_frame.cget("fg_color")
                col = c._parent_frame.cget("bg_color") if col == "transparent" else col
                bgc = c._apply_appearance_mode(col)
                tk.Frame.configure(c, bg=bgc)
                c._parent_canvas.configure(bg=bgc)
                c._parent_frame._draw()
                c._scrollbar._draw()
                self._recolor(c, skip)
            elif isinstance(c, ctk.windows.widgets.core_widget_classes.CTkBaseClass):
                try:
                    if cn in ("CTkOptionMenu", "CTkComboBox"):
                        dm = c._dropdown_menu
                        dm.configure(fg_color=dm.cget("fg_color"), hover_color=dm.cget("hover_color"), text_color=dm.cget("text_color"))
                        c._draw()
                    else:
                        c._draw()
                except Exception:
                    log.exception("tema: %s", cn)
                if isinstance(c, (ctk.CTkFrame, ctk.CTkTabview, ctk.CTkToplevel)):
                    self._recolor(c, skip)
                continue
            if isinstance(c, (tk.Toplevel,)) or c.winfo_children():
                self._recolor(c, skip)

    def rebuild_ui(self, page: str | None = None):
        """Reconstrói a interface (mudança de tema/acento/idioma) sem perder o estado."""
        page = page or self.page or "apps"
        self.close_popups()
        self.build_ui(page)
        self.after(50, self.restore_log_view)

    def close_popups(self):
        for m in list(getattr(self, "_menus", [])):
            try:
                m.close()
            except Exception:
                pass

    # ------------------------------------------------------------------ atalhos de teclado
    SHORTCUTS = [
        ("Ctrl+1 … Ctrl+4", "sc.tabs"), ("Ctrl+,", "sc.settings"), ("F5", "sc.refresh"), ("Ctrl+M", "sc.mirror"),
        ("Ctrl+Shift+S", "sc.shot"), ("Ctrl+Shift+R", "sc.rec"), ("F11", "sc.full"),
        ("Ctrl+Shift+B / H / A", "sc.keys"), ("Ctrl+Shift+N", "sc.notif"), ("Ctrl+F", "sc.find"),
        ("Ctrl+L", "sc.clear"), ("Ctrl+T", "sc.top"), ("F1", "sc.help"),
    ]

    def bind_shortcuts(self):
        b = self.bind_all
        for i, t in enumerate(("device", "apps", "errors", "files"), 1):
            b("<Control-Key-%d>" % i, lambda e, t=t: self.show_page(t))
        b("<Control-comma>", lambda e: self.show_page("settings"))
        b("<F5>", lambda e: self.refresh_now())
        b("<Control-m>", lambda e: self.toggle_mirror_panel())
        b("<Control-Shift-S>", lambda e: self.take_screenshot())
        b("<Control-Shift-R>", lambda e: self.toggle_record())
        b("<F11>", lambda e: self.toggle_fullscreen())
        b("<Control-Shift-B>", lambda e: self.press("back"))
        b("<Control-Shift-H>", lambda e: self.press("home"))
        b("<Control-Shift-A>", lambda e: self.press("recents"))
        b("<Control-Shift-N>", lambda e: self.notifications())
        b("<Control-f>", lambda e: self.focus_log_search())
        b("<Control-l>", lambda e: self.clear_log())
        b("<Control-t>", lambda e: self.toggle_on_top())
        b("<F1>", lambda e: self.show_help())

    def show_help(self):
        from .i18n import help_items

        dialogs.help_window(self, T("help.title"), help_items(), T("btn.close"),
                            [(k, T(v)) for k, v in self.SHORTCUTS] + [(k, T(v)) for k, v in self.SCRCPY_KEYS],
                            T("help.shortcuts"))

    def toggle_on_top(self):
        self.cfg.always_on_top = not self.cfg.always_on_top
        self.attributes("-topmost", self.cfg.always_on_top)
        self.save_cfg()
        self.toast(T("msg.on_top_on" if self.cfg.always_on_top else "msg.on_top_off"), "info", 3)

    # ------------------------------------------------------------------ monitor do telemóvel
    # Regra: parado = quase 0 % de CPU. Só `adb devices` corre sempre (3 s; 10 s com a janela minimizada).
    # O resto só corre quando o separador que o mostra está aberto, e com ritmos lentos.
    POLL_SEC, POLL_SEC_HIDDEN = 3.0, 10.0
    VERSIONS_SEC, LIVE_SEC, PIDS_SEC, ORIENT_SEC = 30.0, 8.0, 15.0, 5.0

    def _poll_interval(self) -> float:
        # Corre na thread do monitor: NÃO pode chamar o Tk (self.state()) daqui; cada chamada cruzava para a thread da interface
        # e esperava por ela. O estado «minimizada» é lido no _tick (thread da interface) e guardado em _iconic.
        return self.POLL_SEC_HIDDEN if getattr(self, "_iconic", False) else self.POLL_SEC

    def _monitor_loop(self):
        while not self._stop.is_set():
            try:
                self._poll_once()
            except Exception:
                log.exception("monitor")
            self._wake.wait(self._poll_interval())
            self._wake.clear()

    def choose_device(self, devices: list[Device]) -> Device | None:
        for d in devices:
            if d.serial == self.sel_serial:
                return d
        return parsers.pick_device(devices)

    def _poll_once(self):
        devices, err = self.adb.devices()
        dev = self.choose_device(devices)
        info = live = mem = None
        orient = None
        self.adb.set_serial(dev.serial if dev else None)
        ready = bool(dev and dev.ready)
        if ready and not (self.dev_info.get("serial") == dev.serial and self.dev_info.get("name")):
            info = self.adb.device_info(dev.model)
            info["serial"] = dev.serial
        now = time.time()
        page = self.page
        if ready and page == "device" and now >= self._live_due:  # gráficos só com o separador visível
            self._live_due = now + (self.LIVE_SEC * 2 if self.msession is not None else self.LIVE_SEC)
            live = self.adb.live_status()
            mem = self.adb.meminfo()
        versions = None
        if ready and page == "apps" and now >= self._versions_due:
            self._versions_due = now + self.VERSIONS_SEC
            versions = {e.package: self.adb.package_info(e.package) for e in list(self.cfg.apps)}
        pids = None
        e = self.selected_entry()
        if ready and e and now >= self._pids_due:
            self._pids_due = now + self.PIDS_SEC
            pids = (e.package, self.adb.pids(e.package))
        if ready and self.mirror_embedded_active() and self.msession.aspect[0] == 0 and now >= self._orient_due:  # só sem a proporção do Win32
            self._orient_due = now + self.ORIENT_SEC
            orient = self.adb.orientation()
        self.post(lambda: self._on_poll(dev, devices, err, info, versions, live, mem, orient, pids))

    def _on_poll(self, dev, devices, err, info, versions, live, mem, orient, pids=None):
        was_ready = self.device_ready
        self.device, self.adb_error, self.devices = dev, err, devices
        self.device_ready = bool(dev and dev.ready)
        changed_status = False
        cards_changed_running = False
        if info:
            self.dev_info = info
            changed_status = True
        if pids:
            pkg, pset = pids
            if pset:
                self.pids.update(pset)
            if (pkg in self.running_pkgs) != bool(pset):
                (self.running_pkgs.add if pset else self.running_pkgs.discard)(pkg)
                cards_changed_running = True
        if live is not None:
            self.live = live
        if mem is not None:
            self.mem = mem
            self.on_live_sample(live, mem)
        cards_changed = cards_changed_running
        if versions is not None and versions != {k: self.pkg_info.get(k) for k in versions}:
            self.pkg_info.update(versions)
            cards_changed = True
        sig = (err, dev.serial if dev else "", dev.state if dev else "", self.dev_info.get("name"), len(devices))
        sig_changed = sig != self._status_sig
        self._status_sig = sig
        if sig_changed or changed_status:
            self.render_status()
            cards_changed = True
        if cards_changed:
            self.refresh_cards()
            self.render_checklist()
        if live is not None or mem is not None or sig_changed:
            self.render_device()
        self.ensure_logcat()
        self.on_orientation(orient)
        if self.device_ready and not was_ready:
            self._versions_due = 0.0
            self._pids_due = 0.0
            self.on_device_connected()
            self._wake.set()
        elif was_ready and not self.device_ready:
            self.on_device_lost()

    # ------------------------------------------------------------------ estado (cabeçalho)
    def status_summary(self):
        """(cor, título, dica) do estado do telemóvel."""
        d, err = self.device, self.adb_error
        if err == "missing":
            return th.ERR, T("st.adb_missing"), T("st.adb_missing_hint")
        if err == "timeout":
            return th.WARN, T("st.adb_timeout"), T("st.adb_timeout_hint")
        if not d:
            return th.ERR, T("st.none"), T("st.none_hint")
        if d.state == "unauthorized":
            return th.WARN, T("st.unauthorized"), T("st.unauthorized_hint")
        if d.state == "offline":
            return th.WARN, T("st.offline"), T("st.offline_hint")
        if not d.ready:
            return th.WARN, T("st.other", state=d.state), T("st.other_hint")
        name = self.dev_info.get("name") or d.model or "Android"
        bits = []
        if self.dev_info.get("android"):
            bits.append("Android " + self.dev_info["android"])
        if self.live.get("level") is not None:
            bits.append("%d%%" % self.live["level"])
        bits.append(d.serial)
        return th.OK, T("st.connected", name=name), " · ".join(bits)

    def render_status(self):
        if not hasattr(self, "chip") or not self.chip.winfo_exists():
            return
        col, title, hint = self.status_summary()
        n = len([x for x in self.devices if x.ready])
        extra = " (%d)" % n if n > 1 else ""
        lvl = getattr(self, "_tb_level", 0)
        short = title if lvl == 0 else (title[:16] + "…" if len(title) > 17 else title)
        self.chip.configure(text="" if lvl == 2 else "  " + short + extra, text_color=th.TEXT,
                            width=32 if lvl == 2 else 0)
        dot = {th.OK: "ok", th.WARN: "warn", th.ERR: "err"}.get(col, "muted")
        self.chip.configure(image=icons.icon("phone", dot, 15))
        self.render_mirror_state()

    def on_chip(self):
        self.show_page("device")

    # ------------------------------------------------------------------ ciclo
    def _pump(self):
        # Reagenda ANTES de correr os callbacks: um callback que abre um diálogo modal (wait_window) corre um
        # loop de eventos aninhado; se o reagendamento ficasse para o fim, a fila deixava de ser processada
        # enquanto o diálogo estivesse aberto (ex.: o interruptor de permissões nunca recebia o resultado).
        if not self._stop.is_set():
            self.after(100, self._pump)
        self.lag.sample(self.msession is not None, self.page)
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
            self.drain_log()
        except Exception:
            log.exception("log")

    def _tick(self):
        try:
            self._iconic = self.state() == "iconic"
            self.mirror_tick()
            self.record_tick()
            self.guide_tick()
        except Exception:
            log.exception("tick")
        if not self._stop.is_set():
            self.after(1000, self._tick)

    def refresh_now(self):
        self.toast(T("msg.refreshing"), "info", 2)
        for e in self.cfg.apps:
            self.load_apk_info(e)
        self._versions_due = 0
        self._live_due = 0
        self._wake.set()

    def _on_close(self):
        self._stop.set()
        self._wake.set()
        try:
            self.shutdown_device()
            self.shutdown_errors()
            self.shutdown_mirror()
            self.cfg.win_zoomed = (self.state() == "zoomed") if os.name == "nt" else bool(self.attributes("-zoomed"))
            if not self.cfg.win_zoomed:
                self.cfg.win_geometry = self.geometry()
        except Exception:
            pass
        self.save_cfg()
        self.destroy()


def setup_logging():
    """apkit.log com rotação (1 MB x 3: um erro repetido a cada 2 s enchia o disco) e excepções não tratadas registadas
    (no .exe sem consola o stderr não existe e os erros dos callbacks do Tk perdiam-se em silêncio)."""
    try:
        from logging.handlers import RotatingFileHandler

        root = logging.getLogger()
        if not any(isinstance(h, RotatingFileHandler) for h in root.handlers):
            h = RotatingFileHandler(str(paths.log_file()), maxBytes=1_000_000, backupCount=2, encoding="utf-8")
            h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            root.addHandler(h)
        root.setLevel(logging.INFO)
    except Exception:
        pass

    def hook(t, v, tb):
        log.error("excepção não tratada", exc_info=(t, v, tb))

    sys.excepthook = hook
    threading.excepthook = lambda a: hook(a.exc_type, a.exc_value, a.exc_traceback)


def main():
    setup_logging()
    log.info("APKit %s a arrancar", __version__)
    from . import embed

    icon.install_ctk_patch()
    icon.set_app_id()  # antes de qualquer janela: a barra de tarefas mostra o ícone do APKit, não o do Python
    embed.enable_mixed_dpi_hosting()  # antes de criar a janela: deixa-a hospedar o scrcpy (outro processo) com SetParent
    app = App()
    app.mainloop()
