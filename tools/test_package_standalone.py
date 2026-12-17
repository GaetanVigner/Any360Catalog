"""Tests of package_standalone.py:  python -m unittest discover -s tools -p "test_*.py" """
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package_standalone as ps  # noqa: E402


class PackageStandaloneTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix='standalone-test-'))
        art = self.dir / 'art' / 'demo'
        art.mkdir(parents=True)
        (art / 'cover.jpg').write_bytes(b'c')
        (art / 'hero.jpg').write_bytes(b'h')
        self.title = {
            'id': 'demo', 'title': 'Demo: The Game', 'titleId': '4D5307DC', 'repo': 'Someone/DemoRewrite',
            'disc': {'xexSha256': 'A' * 64, 'xexSize': 3, 'excluded': ['$SystemUpdate/']},
            'assets': [{'os': 'windows', 'name': 'DemoRewrite-*-windows-x64.zip'}],
            'executable': [{'os': 'windows', 'path': 'demo.exe'}],
            'arguments': ['--game_data_root={game}', '--user_data_root={userData}'],
            'options': [{'key': 'fpsLimit', 'argument': '--fps={value}'}],
            'saves': '{userData}/saves',
            'cover': 'art/demo/cover.jpg', 'hero': 'art/demo/hero.jpg',
        }
        self.catalog = self.dir / 'catalog.json'
        self.catalog.write_text(json.dumps({'version': 1, 'titles': [self.title]}))
        launcher = self.dir / 'launcher'
        (launcher / 'wwwroot').mkdir(parents=True)
        (launcher / 'wwwroot' / 'index.html').write_text('<html>')
        (launcher / ps.LAUNCHER['windows'][0]).write_bytes(b'MZ')
        (launcher / 'Any360Launcher.Standalone.dll').write_bytes(b'MZ')
        (launcher / 'Window.json').write_text(json.dumps({'title': 'Any360 Launcher', 'width': 1280}))
        (launcher / 'games').mkdir()
        (launcher / 'games' / 'dev.json').write_text('{"id":"dev"}')
        self.launcher = launcher
        self.out = self.dir / 'dist'
        self.out.mkdir()
        with zipfile.ZipFile(self.out / 'DemoRewrite-v1-windows-x64.zip', 'w') as zf:
            zf.writestr('DemoRewrite-v1/demo.exe', b'MZ')
            zf.writestr('DemoRewrite-v1/glyphs/a.png', b'p')
            zf.writestr('DemoRewrite-v1/README.txt', b'r')
        # The art lives next to the catalog: package from that folder.
        self.root = ps.ROOT
        ps.ROOT = self.dir
        # The icon step needs real executables and Windows (test_exe_icon.py): here it marks what it was given.
        self.icon_calls = []
        self.with_icon_of = ps.exe_icon.with_icon_of
        ps.exe_icon.with_icon_of = lambda game, launcher: self.icon_calls.append((game, launcher)) or launcher + b'+icon'

    def tearDown(self):
        ps.ROOT = self.root
        ps.exe_icon.with_icon_of = self.with_icon_of

    def test_the_windows_launcher_takes_the_game_exe_icon(self):
        self.assertEqual(0, self.run_tool())
        self.assertEqual(self.icon_calls, [(b'MZ', b'MZ')])  # the port's demo.exe onto the launcher
        with zipfile.ZipFile(self.out / 'DemoRewrite-v1-windows-x64-standalone.zip') as zf:
            self.assertEqual(zf.read('DemoRewrite-v1/Demo The Game.exe'), b'MZ+icon')

    def test_a_game_exe_without_icon_is_refused(self):
        def no_icon(game, launcher):
            raise ValueError('no icon')
        ps.exe_icon.with_icon_of = no_icon
        with self.assertRaises(SystemExit) as raised:
            self.run_tool()
        self.assertIn('has no icon', str(raised.exception))

    def run_tool(self, *extra: str) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return ps.main(['demo', 'v1', '--launcher', str(self.launcher), '--out', str(self.out), '--catalog', str(self.catalog), *extra])

    def test_the_archive_is_the_launcher_plus_a_portable_title_bundle(self):
        self.assertEqual(0, self.run_tool())
        with zipfile.ZipFile(self.out / 'DemoRewrite-v1-windows-x64-standalone.zip') as zf:
            names = set(zf.namelist())
            top = 'DemoRewrite-v1/'
            for expected in ('Demo The Game.exe', 'Any360Launcher.Standalone.dll', 'Window.json', 'wwwroot/index.html', 'README.txt',
                             'games/demo/any360.game.json', 'games/demo/art/cover.jpg', 'games/demo/art/hero.jpg',
                             'games/demo/build/demo.exe', 'games/demo/build/glyphs/a.png', 'games/demo/build/.any360-release.json'):
                self.assertIn(top + expected, names)
            # No dev manifest, no README of the port, nothing of the game.
            self.assertFalse(any('/games/dev.json' in n or '/build/README.txt' in n or '/game/' in n for n in names))
            self.assertEqual('Demo: The Game', json.loads(zf.read(top + 'Window.json'))['title'])
            m = json.loads(zf.read(top + 'games/demo/any360.game.json'))
        self.assertEqual({'windows': 'build/demo.exe'}, m['executable'])
        self.assertEqual(['--game_data_root={game}', '--user_data_root={userData}'], m['arguments'])
        self.assertEqual({'xexSha256': 'A' * 64, 'xexSize': 3, 'excluded': ['$SystemUpdate/'], 'folder': 'game'}, m['disc'])
        self.assertEqual(('user_data', 'user_data/saves', 'v1'), (m['userData'], m['saves'], m['version']))
        self.assertEqual(('art/cover.jpg', 'art/hero.jpg'), (m['cover'], m['hero']))

    def test_linux_archive_keeps_permissions_with_the_linux_launcher_and_port(self):
        self.title['assets'].append({'os': 'linux', 'name': 'DemoRewrite-*-linux-x64.zip'})
        self.title['executable'].append({'os': 'linux', 'path': 'demo.sh'})
        self.catalog.write_text(json.dumps({'version': 1, 'titles': [self.title]}))
        shell, library = ps.LAUNCHER['linux']
        (self.launcher / shell).write_bytes(b'ELF')
        (self.launcher / library).write_bytes(b'ELF')
        with zipfile.ZipFile(self.out / 'DemoRewrite-v1-linux-x64.zip', 'w') as zf:
            zf.writestr(ps.unix_entry('DemoRewrite-v1/demo.sh', True), b'#!/bin/sh')
            zf.writestr(ps.unix_entry('DemoRewrite-v1/demo', True), b'ELF')
            zf.writestr(ps.unix_entry('DemoRewrite-v1/glyphs/a.png', False), b'p')
        self.assertEqual(0, self.run_tool('--os', 'linux'))
        with zipfile.ZipFile(self.out / 'DemoRewrite-v1-linux-x64-standalone.zip') as zf:
            mode = {i.filename.split('/', 1)[1]: (i.external_attr >> 16) & 0o777 for i in zf.infolist()}
            m = json.loads(zf.read('DemoRewrite-v1/games/demo/any360.game.json'))
        self.assertEqual(0o755, mode['Demo The Game'])
        self.assertEqual(0o755, mode['Any360Launcher.Standalone.so'])
        self.assertEqual((0o755, 0o755, 0o644), (mode['games/demo/build/demo.sh'], mode['games/demo/build/demo'],
                                                 mode['games/demo/build/glyphs/a.png']))
        self.assertNotIn('Demo The Game.exe', mode)
        self.assertEqual({'linux': 'build/demo.sh'}, m['executable'])

    def test_a_system_without_a_build_in_the_catalog_is_refused(self):
        with self.assertRaises(SystemExit) as error:
            self.run_tool('--os', 'linux', '--build', str(self.out / 'DemoRewrite-v1-windows-x64.zip'))
        self.assertIn('no linux build', str(error.exception))

    def test_a_name_the_store_would_download_is_refused(self):
        self.title['assets'][0]['name'] = 'DemoRewrite-*.zip'
        self.catalog.write_text(json.dumps({'version': 1, 'titles': [self.title]}))
        with self.assertRaises(SystemExit) as error:
            self.run_tool()
        self.assertIn('store would download', str(error.exception))

    def test_missing_pieces_are_reported(self):
        (self.launcher / 'Any360Launcher.Standalone.dll').unlink()
        with self.assertRaises(SystemExit) as error:
            self.run_tool()
        self.assertIn('missing launcher file', str(error.exception))
        with self.assertRaises(SystemExit) as error:
            ps.main(['nope', 'v1', '--launcher', str(self.launcher), '--catalog', str(self.catalog)])
        self.assertIn('not in the catalog', str(error.exception))

    def test_known_add_on_packs_reach_the_manifest(self):
        self.assertNotIn('dlc', ps.manifest(self.title, 'v1'))
        self.title['dlc'] = [{'contentId': 'E' * 40, 'name': 'Pack', 'requiresTitleUpdate': True}]
        self.assertEqual(self.title['dlc'], ps.manifest(self.title, 'v1')['dlc'])

    def test_file_names_and_placeholders(self):
        self.assertEqual('Call of Duty Black Ops', ps.file_name('Call of Duty: Black Ops'))
        self.assertEqual('game/x', ps.relative_to_bundle('{game}/x'))
        self.title['arguments'] = ['--root={build}']
        with self.assertRaises(SystemExit):
            ps.manifest(self.title, 'v1')


if __name__ == '__main__':
    unittest.main()
