import unittest
from pathlib import Path

from PySide6.QtCore import QCoreApplication

from app.desktop.global_shortcuts import _strings, parse_int_array, validate
from app.desktop.launcher import desktop_entry
from app.ui.shortcuts_dialog import duplicates


class ValidateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qapp = QCoreApplication.instance() or QCoreApplication([])

    def test_accepts_combinations_and_function_keys(self):
        for ok in ("Ctrl+Alt+Space", "Meta+Shift+R", "F8", "Ctrl++", ""):
            self.assertIsNone(validate(ok), ok)

    def test_rejects_plain_keys(self):
        for bad in ("Space", "A", "Shift+A", "Up"):
            self.assertIsNotNone(validate(bad), bad)

    def test_rejects_chords(self):
        self.assertIsNotNone(validate("Ctrl+K, Ctrl+C"))


class BusctlParsingTest(unittest.TestCase):
    def test_int_array(self):
        self.assertEqual(parse_int_array("ai 2 123 456"), [123, 456])
        self.assertEqual(parse_int_array("ai 0"), [])
        self.assertEqual(parse_int_array(""), [])

    def test_strings(self):
        out = 'a(ssssssaiai) 1 "_launch" "Dolphin" "org.kde.dolphin.desktop" "Dolphin" "default" "Default Context" 1 2 1 2'
        self.assertEqual(_strings(out)[:4], ["_launch", "Dolphin", "org.kde.dolphin.desktop", "Dolphin"])
        self.assertEqual(_strings(r'"con \"comillas\""'), ['con "comillas"'])


class DuplicatesTest(unittest.TestCase):
    def test_same_key_in_two_actions(self):
        self.assertEqual(set(duplicates({"up": "F8", "down": "F8", "toggle": "F9"})), {"up", "down"})


class LauncherTest(unittest.TestCase):
    def test_desktop_entry(self):
        entry = desktop_entry(Path('/home/yo/mis "cosas"/apuntador'))
        self.assertIn('Exec=bash "/home/yo/mis \\"cosas\\"/apuntador/run.sh"', entry)
        self.assertIn("Icon=apuntador", entry)
        self.assertIn("StartupWMClass=Teleprompter", entry)
        self.assertTrue(entry.startswith("[Desktop Entry]\n"))


if __name__ == "__main__":
    unittest.main()
