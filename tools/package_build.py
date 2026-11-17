#!/usr/bin/env python3
"""Packages a port's local build as the release archive the catalog points at.

    python tools/package_build.py <id> <build folder> <tag> [--os windows|linux] [--crt <MSVC CRT folder>]
                                  [--cxx-runtime <folder>] [--out dist]

Writes dist/<RepoName>-<tag>-<os>-x64.zip: one top folder <RepoName>-<tag>
holding the files packaging/<id>.json lists for that system ("files" for
Windows, "linux" for Linux; paths relative to the build folder, a trailing "/"
takes a whole folder) and a README. No game file ever goes in: the player
activates the port with their own disc (Any360Launcher, Magasin).

Windows: the Visual C++ runtime DLLs the executables import (--crt), so a PC
without the redistributable runs it.

Linux: Unix permissions are kept in the archive (binaries executable). The
port is built on Ubuntu 20.04 (glibc 2.31) with GCC 13's C++ runtime, which
older systems lack: --cxx-runtime gives libstdc++.so.6 and libgcc_s.so.1, put
in lib/, and <exe>.sh (the catalog's Linux executable) starts the port with
them only when the system's own runtime is older (a newer system copy must
win: the graphics drivers may need it).

Prints every file with its size, and checks the archive's name matches the
catalog's asset pattern for the title.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import stat
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRT_DLLS = ('msvcp140.dll', 'msvcp140_atomic_wait.dll', 'vcruntime140.dll', 'vcruntime140_1.dll')
CXX_RUNTIME = ('libstdc++.so.6', 'libgcc_s.so.1')

README = """{title} - Any360 port, {tag} ({os})
==============================================

A recompiled port of {title} running on Any360 (https://github.com/GaetanVigner/Any360).
It does NOT include the game: activate it with your own disc.

Install and play with Any360 Launcher: Magasin > {title} > Telecharger, then
"Activer avec le disque" and choose your disc image (.iso). The launcher checks
the disc (default.xex), copies the game files and starts the port.
{extra}
Source: https://github.com/{repo}
"""

LINUX_README = """
Linux: 64-bit x86 with glibc 2.31 or newer, a Vulkan 1.3 driver (Mesa RADV on a Steam Deck and most AMD
and Intel PCs) and an X11 or Wayland desktop. Experimental: not yet checked on real Linux hardware.
"""

# The Linux start script: AppRun's rule from CrackdownRewrite's AppImage.
LAUNCH_SCRIPT = """#!/bin/sh
# Starts {exe}. The C++ runtime in lib/ is used only when the system's is older than the one the port needs
# (GLIBCXX_3.4.32, GCC 13): a newer system copy must win, the graphics drivers may need it.
HERE="$(dirname "$(readlink -f "$0")")"
SYS_CXX="$( (ldconfig -p || /sbin/ldconfig -p) 2>/dev/null | awk '/libstdc\\+\\+\\.so\\.6 .*x86-64/ {{print $NF; exit}}')"
if [ -z "$SYS_CXX" ]; then
  for lib in /usr/lib/x86_64-linux-gnu/libstdc++.so.6 /usr/lib64/libstdc++.so.6 /usr/lib/libstdc++.so.6; do
    [ -e "$lib" ] && SYS_CXX="$lib" && break
  done
fi
if [ -z "$SYS_CXX" ] || ! grep -q GLIBCXX_3.4.32 "$SYS_CXX" 2>/dev/null; then
  export LD_LIBRARY_PATH="$HERE/lib${{LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}}"
fi
exec "$HERE/{exe}" "$@"
"""


def collect(build: Path, spec: list[str]) -> list[tuple[Path, str]]:
    files = []
    for entry in spec:
        source = build / entry.rstrip('/')
        if entry.endswith('/'):
            if not source.is_dir():
                raise SystemExit(f'missing folder: {source}')
            files += [(p, p.relative_to(build).as_posix()) for p in sorted(source.rglob('*')) if p.is_file()]
        else:
            if not source.is_file():
                raise SystemExit(f'missing file: {source}')
            files.append((source, entry))
    return files


def unix_entry(name: str, executable: bool) -> zipfile.ZipInfo:
    """An archive entry with Unix permissions (made on Unix, so extractors apply them)."""
    info = zipfile.ZipInfo(name)
    info.create_system = 3
    info.external_attr = ((0o755 if executable else 0o644) | stat.S_IFREG) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def is_executable(path: Path, relative: str) -> bool:
    if relative.endswith(('.so', '.sh')) or '.so.' in relative:
        return True
    with open(path, 'rb') as f:
        return f.read(4) == b'\x7fELF'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('id')
    parser.add_argument('build', type=Path)
    parser.add_argument('tag')
    parser.add_argument('--os', choices=('windows', 'linux'), default='windows')
    parser.add_argument('--crt', type=Path, help='Windows: folder with the MSVC CRT DLLs (VC/Redist/MSVC/<version>/x64/Microsoft.VC*.CRT)')
    parser.add_argument('--cxx-runtime', type=Path, help='Linux: folder with the build machine\'s libstdc++.so.6 and libgcc_s.so.1')
    parser.add_argument('--out', type=Path, default=ROOT / 'dist')
    parser.add_argument('--catalog', type=Path, default=ROOT / 'catalog.json')
    args = parser.parse_args(argv)

    title = next((t for t in json.loads(args.catalog.read_text(encoding='utf-8'))['titles'] if t['id'] == args.id), None)
    if title is None:
        raise SystemExit(f'{args.id} is not in the catalog')
    repo_name = title['repo'].split('/')[1]
    name = f'{repo_name}-{args.tag}-{args.os}-x64.zip'
    pattern = next((a['name'] for a in title['assets'] if a['os'] == args.os), None)
    if pattern is None:
        raise SystemExit(f'{args.id} has no {args.os} asset in the catalog')
    if not fnmatch.fnmatch(name.lower(), pattern.lower()):
        raise SystemExit(f'{name} does not match the catalog asset pattern {pattern}')

    packaging = json.loads((ROOT / 'packaging' / f'{args.id}.json').read_text(encoding='utf-8'))
    spec = packaging['files' if args.os == 'windows' else 'linux']
    files = collect(args.build, spec)
    generated: list[tuple[str, bytes, bool]] = []
    if args.os == 'windows' and args.crt:
        for dll in CRT_DLLS:
            if not (args.crt / dll).is_file():
                raise SystemExit(f'missing CRT DLL: {args.crt / dll}')
            files.append((args.crt / dll, dll))
    if args.os == 'linux':
        script = next(e['path'] for e in title['executable'] if e['os'] == 'linux')
        exe = script[:-3] if script.endswith('.sh') else None
        if not exe or not any(relative == exe for _, relative in files):
            raise SystemExit(f'the catalog\'s Linux executable must be <exe>.sh beside a packaged <exe> (found {script})')
        if not args.cxx_runtime:
            raise SystemExit('--cxx-runtime is required for Linux (GCC 13\'s C++ runtime for older systems)')
        for lib in CXX_RUNTIME:
            if not (args.cxx_runtime / lib).is_file():
                raise SystemExit(f'missing C++ runtime library: {args.cxx_runtime / lib}')
            files.append((args.cxx_runtime / lib, f'lib/{lib}'))
        generated.append((script, LAUNCH_SCRIPT.format(exe=exe).encode(), True))

    readme = README.format(title=title['title'], tag=args.tag, repo=title['repo'], os=args.os,
                           extra=LINUX_README if args.os == 'linux' else '')
    generated.append(('README.txt', readme.encode(), False))

    args.out.mkdir(parents=True, exist_ok=True)
    top = f'{repo_name}-{args.tag}'
    with zipfile.ZipFile(args.out / name, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for source, relative in files:
            if args.os == 'linux':
                zf.writestr(unix_entry(f'{top}/{relative}', is_executable(source, relative)), source.read_bytes())
            else:
                zf.write(source, f'{top}/{relative}')
            print(f'  {relative:50s} {source.stat().st_size:>12,}')
        for relative, data, executable in generated:
            if args.os == 'linux':
                zf.writestr(unix_entry(f'{top}/{relative}', executable), data)
            else:
                zf.writestr(f'{top}/{relative}', data)
    print(f'{args.out / name}: {len(files) + len(generated)} files, {(args.out / name).stat().st_size:,} bytes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
