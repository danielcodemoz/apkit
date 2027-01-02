"""Responsiveness checks without connecting a phone or opening a window."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from apkit.ui_apps import AppsMixin
from apkit.ui_files import FilesMixin
from apkit.lagmeter import LagMeter


class Tests(unittest.TestCase):
    def test_directory_batches_and_navigation(self):
        class Browser(FilesMixin):
            pass
        a = Browser()
        a.fitems, a._dir_generation, a._dir_pending = {}, 0, False
        a.device_ready = True
        a.adb = NS(serial="dev1")
        a.tree, a.fpath_e, a.set_fnote = Mock(), Mock(), Mock()
        a.tree.get_children.return_value = []
        a.tree.insert.side_effect = iter(range(500))
        a._fphotos = {"file": 1}
        replies, frames = [], []
        a.bg = lambda _, cb: replies.append(cb)
        a.after = lambda _, cb: frames.append(cb)
        rows = [NS(name=str(i), is_dir=False, size=123, date="") for i in range(200)]
        a.files_load("/first")
        a.files_load("/first")
        replies[0](rows)
        self.assertFalse(a.fitems)
        replies[1](rows)
        self.assertTrue(0 < len(a.fitems) <= 80)
        a.files_load("/second")
        frames.pop(0)()
        self.assertFalse(a.fitems)
        replies[2](rows)
        while frames:
            frames.pop(0)()
        self.assertEqual(list(a.fitems.values()), rows)
        self.assertFalse(a._dir_pending)
        a.files_load("/second")
        a.adb.serial = "dev2"
        replies[3](rows)
        self.assertFalse(a.fitems)

    def test_card_identity(self):
        class Apps(AppsMixin):
            pass
        a = Apps()
        a.pages, a.cards, a.register_drop = {"apps": True}, {}, Mock()
        a.cards_frame = Mock()
        a.cards_frame.winfo_children.return_value = []
        x, y = NS(package="one", fav=False), NS(package="two", fav=False)
        a.cfg = NS(apps=[x, y])
        with patch("apkit.ui_apps.AppCard", side_effect=lambda parent, app, e: Mock(master=parent, entry=e)) as make:
            a.render_cards()
            card = a.cards["two"]
            y.fav = True
            a.render_cards()
            self.assertIs(card, a.cards["two"])
            self.assertEqual(card._card_row, 0)
            a.cfg.apps.remove(y)
            a.render_cards()
            card.destroy.assert_called_once()
            self.assertEqual(make.call_count, 2)
            self.assertEqual(a.register_drop.call_count, 2)

    def test_no_stale_apk(self):
        e = NS(package="com.test", apk="a.apk")
        a = NS(apk_info={}, cfg=NS(find=lambda _: e), bg=Mock(), refresh_cards=Mock())
        AppsMixin.load_apk_info(a, e)
        e.apk = "b.apk"
        a.bg.call_args.args[1](object())
        self.assertFalse(a.apk_info)
        a.refresh_cards.assert_not_called()

    def test_adaptive_delay(self):
        times = iter([1, 1.012, 1.112])
        lag = LagMeter(clock=lambda: next(times))
        lag.sample(True)
        self.assertAlmostEqual(lag.sample(True, expected=.012), 0)
        self.assertAlmostEqual(lag.sample(True, expected=.05), .05)
