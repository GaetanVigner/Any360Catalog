"""Tests of exe_icon.py (Windows):  python -m unittest discover -s tools -p "test_*.py" """
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exe_icon  # noqa: E402

# Two executables of the system, one with an icon (Git for Windows' git-bash.exe) and one without (its bash.exe).
GIT = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Git'
WITH_ICON, WITHOUT_ICON = GIT / 'git-bash.exe', GIT / 'usr' / 'bin' / 'bash.exe'


@unittest.skipUnless(os.name == 'nt' and WITH_ICON.is_file() and WITHOUT_ICON.is_file(), 'Windows with Git for Windows')
class ExeIconTests(unittest.TestCase):
    def test_the_icon_is_copied_and_replaces_the_target_own(self):
        source = WITH_ICON.read_bytes()
        icon = exe_icon.read_icon(WITH_ICON)
        once = exe_icon.with_icon_of(source, WITHOUT_ICON.read_bytes())  # a target without an icon gains one
        twice = exe_icon.with_icon_of(source, once)  # a target with an icon has it replaced, not doubled
        for data in (once, twice):
            path = Path(self.tmp) / 'out.exe'
            path.write_bytes(data)
            group, images = exe_icon.read_icon(path)
            self.assertEqual(images, icon[1])
            module = exe_icon._api().LoadLibraryExW(str(path), None, exe_icon.LOAD_AS_DATA)
            try:
                self.assertEqual([n for n, _ in exe_icon._entries(exe_icon._api(), module, exe_icon.RT_GROUP_ICON)], [1])  # bash.exe had none
            finally:
                exe_icon._api().FreeLibrary(module)

    def test_a_source_without_icon_is_refused(self):
        with self.assertRaises(ValueError):
            exe_icon.with_icon_of(WITHOUT_ICON.read_bytes(), WITHOUT_ICON.read_bytes())

    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix='exe-icon-test-')


if __name__ == '__main__':
    unittest.main()
