#!/usr/bin/env python3
"""Packages a port's local build as the release archive the catalog points at.

    python tools/package_build.py <id> <build folder> <tag> [--crt <MSVC CRT folder>] [--out dist]

Writes dist/<RepoName>-<tag>-windows-x64.zip: one top folder <RepoName>-<tag>
holding the files listed in packaging/<id>.json (paths relative to the build
folder; a trailing "/" takes a whole folder), the Visual C++ runtime DLLs the
executables import (from --crt, so a PC without the redistributable runs it),
and a README. No game file ever goes in: the player activates the port with
their own disc (Any360Launcher, Magasin).

Prints every file with its size, and checks the archive's name matches the
catalog's asset pattern for the title.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRT_DLLS = ('msvcp140.dll', 'msvcp140_atomic_wait.dll', 'vcruntime140.dll', 'vcruntime140_1.dll')

README = """{title} - Any360 port, {tag}
==============================================

A recompiled port of {title} running on Any360 (https://github.com/GaetanVigner/Any360).
It does NOT include the game: activate it with your own disc.

Install and play with Any360 Launcher: Magasin > {title} > Telecharger, then
"Activer avec le disque" and choose your disc image (.iso). The launcher checks
the disc (default.xex), copies the game files and starts the port.

Source: https://github.com/{repo}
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('id')
    parser.add_argument('build', type=Path)
    parser.add_argument('tag')
    parser.add_argument('--crt', type=Path, help='folder with the MSVC CRT DLLs (VC/Redist/MSVC/<version>/x64/Microsoft.VC*.CRT)')
    parser.add_argument('--out', type=Path, default=ROOT / 'dist')
    parser.add_argument('--catalog', type=Path, default=ROOT / 'catalog.json')
    args = parser.parse_args(argv)

    title = next((t for t in json.loads(args.catalog.read_text(encoding='utf-8'))['titles'] if t['id'] == args.id), None)
    if title is None:
        raise SystemExit(f'{args.id} is not in the catalog')
    repo_name = title['repo'].split('/')[1]
    name = f'{repo_name}-{args.tag}-windows-x64.zip'
    pattern = next(a['name'] for a in title['assets'] if a['os'] == 'windows')
    if not fnmatch.fnmatch(name.lower(), pattern.lower()):
        raise SystemExit(f'{name} does not match the catalog asset pattern {pattern}')

    spec = json.loads((ROOT / 'packaging' / f'{args.id}.json').read_text(encoding='utf-8'))['files']
    files = collect(args.build, spec)
    if args.crt:
        for dll in CRT_DLLS:
            if not (args.crt / dll).is_file():
                raise SystemExit(f'missing CRT DLL: {args.crt / dll}')
            files.append((args.crt / dll, dll))

    args.out.mkdir(parents=True, exist_ok=True)
    top = f'{repo_name}-{args.tag}'
    with zipfile.ZipFile(args.out / name, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for source, relative in files:
            zf.write(source, f'{top}/{relative}')
            print(f'  {relative:50s} {source.stat().st_size:>12,}')
        zf.writestr(f'{top}/README.txt', README.format(title=title['title'], tag=args.tag, repo=title['repo']))
    print(f'{args.out / name}: {len(files) + 1} files, {(args.out / name).stat().st_size:,} bytes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
