"""Tests of package_build.py:  python -m unittest discover -s tools -p "test_*.py" """
from __future__ import annotations

import contextlib
import io
import json
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package_build as pb  # noqa: E402


class PackageBuildTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix='package-build-test-'))
        self.title = {
            'id': 'demo', 'title': 'Demo', 'repo': 'Someone/DemoRewrite',
            'assets': [{'os': 'windows', 'name': 'DemoRewrite-*-windows-x64.zip'},
                       {'os': 'linux', 'name': 'DemoRewrite-*-linux-x64.zip'}],
            'executable': [{'os': 'windows', 'path': 'demo.exe'}, {'os': 'linux', 'path': 'demo.sh'}],
        }
        self.catalog = self.dir / 'catalog.json'
        self.catalog.write_text(json.dumps({'version': 1, 'titles': [self.title]}))
        (self.dir / 'packaging').mkdir()
        (self.dir / 'packaging' / 'demo.json').write_text(json.dumps(
            {'files': ['demo.exe', 'rexruntime.dll'], 'linux': ['demo', 'librexruntime.so', 'glyphs/']}))
        build = self.dir / 'build'
        (build / 'glyphs').mkdir(parents=True)
        (build / 'demo.exe').write_bytes(b'MZ')
        (build / 'rexruntime.dll').write_bytes(b'MZ')
        (build / 'demo').write_bytes(b'\x7fELF' + b'\0' * 12)
        (build / 'librexruntime.so').write_bytes(b'\x7fELF')
        (build / 'glyphs' / 'a.png').write_bytes(b'png')
        cxx = self.dir / 'cxx'
        cxx.mkdir()
        for lib in pb.CXX_RUNTIME:
            (cxx / lib).write_bytes(b'\x7fELF')
        self.build, self.cxx, self.out = build, cxx, self.dir / 'dist'
        self.root = pb.ROOT
        pb.ROOT = self.dir

    def tearDown(self):
        pb.ROOT = self.root

    def run_tool(self, *extra: str) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return pb.main(['demo', str(self.build), 'v1', '--out', str(self.out), '--catalog', str(self.catalog), *extra])

    def test_linux_archive_keeps_permissions_and_brings_its_cxx_runtime(self):
        self.assertEqual(0, self.run_tool('--os', 'linux', '--cxx-runtime', str(self.cxx)))
        with zipfile.ZipFile(self.out / 'DemoRewrite-v1-linux-x64.zip') as zf:
            infos = {i.filename.split('/', 1)[1]: i for i in zf.infolist()}
            mode = lambda name: (infos[name].external_attr >> 16) & 0o777
            self.assertEqual(set(infos), {'demo', 'librexruntime.so', 'glyphs/a.png', 'lib/libstdc++.so.6', 'lib/libgcc_s.so.1',
                                          'demo.sh', 'README.txt'})
            self.assertEqual((0o755, 0o755, 0o755, 0o644, 0o644),
                             (mode('demo'), mode('demo.sh'), mode('lib/libstdc++.so.6'), mode('glyphs/a.png'), mode('README.txt')))
            self.assertTrue(all(i.create_system == 3 for i in infos.values()))
            script = zf.read('DemoRewrite-v1/demo.sh').decode()
            self.assertTrue(script.startswith('#!/bin/sh'))
            self.assertIn('exec "$HERE/demo" "$@"', script)
            self.assertIn('GLIBCXX_3.4.32', script)
            self.assertIn('$HERE/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}', script)
            self.assertIn('Vulkan 1.3', zf.read('DemoRewrite-v1/README.txt').decode())

    def test_windows_archive_is_unchanged(self):
        self.assertEqual(0, self.run_tool())
        with zipfile.ZipFile(self.out / 'DemoRewrite-v1-windows-x64.zip') as zf:
            self.assertEqual({'demo.exe', 'rexruntime.dll', 'README.txt'}, {n.split('/', 1)[1] for n in zf.namelist()})

    def test_linux_needs_its_runtime_and_a_script_beside_the_binary(self):
        with self.assertRaises(SystemExit) as error:
            self.run_tool('--os', 'linux')
        self.assertIn('--cxx-runtime', str(error.exception))
        self.title['executable'][1]['path'] = 'demo'
        self.catalog.write_text(json.dumps({'version': 1, 'titles': [self.title]}))
        with self.assertRaises(SystemExit) as error:
            self.run_tool('--os', 'linux', '--cxx-runtime', str(self.cxx))
        self.assertIn('<exe>.sh', str(error.exception))

    def test_a_system_the_catalog_does_not_list_is_refused(self):
        self.title['assets'] = self.title['assets'][:1]
        self.catalog.write_text(json.dumps({'version': 1, 'titles': [self.title]}))
        with self.assertRaises(SystemExit) as error:
            self.run_tool('--os', 'linux', '--cxx-runtime', str(self.cxx))
        self.assertIn('no linux asset', str(error.exception))

    def test_executable_detection(self):
        self.assertTrue(pb.is_executable(self.build / 'demo', 'demo'))
        self.assertTrue(pb.is_executable(self.build / 'glyphs' / 'a.png', 'libx.so.1'))
        self.assertFalse(pb.is_executable(self.build / 'glyphs' / 'a.png', 'glyphs/a.png'))
        self.assertEqual(stat.S_IFREG, (pb.unix_entry('x', True).external_attr >> 16) & stat.S_IFMT(0o170000))


if __name__ == '__main__':
    unittest.main()
