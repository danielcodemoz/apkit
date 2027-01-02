import os
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from apkit import history
from apkit.ui_apps import AppsMixin
from apkit.ui_mirror import MirrorMixin


class InstallHistory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {"APKIT_APPDATA": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.app = AppsMixin()
        self.app.dev_info = {"name": "OPPO A40"}
        self.app.adb = Mock()
        self.item = NS(package="mz.uniconta.app", label="Xitique", version_name="1.0", version_code=1)

    def test_install_reinstall_failed_and_erase(self):
        with patch("apkit.ui_apps.read_apk", return_value=self.item):
            self.app.adb.install.return_value.ok = False
            self.app._install_work("qa.apk", False)
            self.assertEqual(history.recent(), [])
            self.app.adb.install.return_value.ok = True
            self.app._install_work("qa.apk", False)
            self.item.version_name, self.item.version_code = "1.1.0", 2
            self.app._install_work("qa.apk", False)
            self.app._install_work("qa.apk", False)
        rows = history.recent()
        self.assertEqual([r["version"] for r in rows], ["1.1.0", "1.1.0", "1.0"])
        self.assertEqual(rows[0]["model"], "OPPO A40")
        self.assertEqual(rows[0]["code"], "2")
        history.forget([rows[0]["id"]])
        self.assertEqual(len(history.recent()), 2)
        history.record(self.item, "Another")
        history.forget(r["id"] for r in rows)
        self.assertEqual([r["model"] for r in history.recent()], ["Another"])
        self.app.adb.uninstall.assert_not_called()

    def test_split_package(self):
        self.app.adb.install_multiple.return_value.ok = True
        plan = NS(info=self.item, apks=["base.apk","split.apk"], obbs=[], cleanup=Mock())
        with patch("apkit.ui_apps.bundle.plan_install", return_value=plan):
            self.app._install_work("qa.apks", False)
        plan.cleanup.assert_called_once()
        self.assertEqual(len(history.recent()), 1)


class Panel(unittest.TestCase):
    def test_only_live_session_resumes(self):
        class PanelStub(MirrorMixin):
            pass
        a = PanelStub()
        a.cfg = NS(mirror_visible=True)
        a._panel_job, a._resume_panel, a._retry_job = None, False, None
        a.device_ready = True
        a._stop = NS(is_set=lambda:False)
        a.save_cfg = a.render_mirror_state = a.apply_mirror_visibility = Mock()
        a._set_col_w = a._soon_layout = Mock()
        a.col_target_w = lambda:409
        a.embedded_mode = lambda:True
        a.after = Mock(return_value="tick")
        a.after_cancel = Mock()
        a.mirror_alive = Mock(return_value=True)
        a.stop_mirror = lambda:setattr(a.mirror_alive, "return_value", False)
        a.start_mirror = Mock()
        for _ in range(4):
            a.toggle_mirror_panel()
        a._restore_panel()
        a.start_mirror.assert_called_once()
        a.toggle_mirror_panel()
        a.toggle_mirror_panel()
        a._restore_panel()
        a.start_mirror.assert_called_once()


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "Tk display")
class PanelGeometry(unittest.TestCase):
    def test_grid_preserves_width(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        body = tk.Frame(root)
        col = tk.Frame(body, width=715)
        tk.Frame(col, width=537).grid()
        col.grid_propagate(False)
        view = NS(body=body, cfg=NS(mirror_visible=True), mcol=col, msep=tk.Frame(body))
        for _ in range(10):
            for visible in (False, True):
                view.cfg.mirror_visible = visible
                MirrorMixin.apply_mirror_visibility(view)
                root.update_idletasks()
            self.assertFalse(col.grid_propagate())
            self.assertEqual(col.winfo_reqwidth(), 715)
