import tempfile
import unittest
from pathlib import Path
from PyQt5.QtCore import QSettings
from src.desktop_shortcut import offer_shortcut


class ShortcutChoiceTests(unittest.TestCase):
    def test_choice_survives_a_second_launch_without_recreating_deleted_link(self):
        for accept in (False, True):
            with self.subTest(accept=accept), tempfile.TemporaryDirectory() as tmp:
                link = Path(tmp)/'chosen.lnk'
                def preferences():
                    return QSettings(str(Path(tmp)/'settings.ini'), QSettings.IniFormat)
                offer_shortcut(preferences(), lambda: accept, link.touch)
                self.assertEqual(link.exists(), accept)
                link.unlink(missing_ok=True)
                offer_shortcut(preferences(), lambda: self.fail('重复询问'), link.touch)
                self.assertFalse(link.exists())

    def test_failed_creation_does_not_hide_the_next_opportunity(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefs = QSettings(str(Path(tmp)/'settings.ini'), QSettings.IniFormat)
            link = Path(tmp)/'missing'/'chosen.lnk'
            with self.assertRaises(OSError):
                offer_shortcut(prefs, lambda: True, link.touch)
            link.parent.mkdir()
            offer_shortcut(prefs, lambda: True, link.touch)
            self.assertTrue(link.exists())
