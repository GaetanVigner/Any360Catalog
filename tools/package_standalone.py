#!/usr/bin/env python3
"""Packages a port with its own minimal launcher: the standalone archive of a release.

    python tools/package_standalone.py <id> <tag> --launcher <publish/Standalone> [--build <zip>] [--out dist]

Writes dist/<RepoName>-<tag>-windows-x64-standalone.zip, one top folder:

    <Title>.exe                     Any360 Launcher, Standalone edition (one game)
    Any360Launcher.Standalone.dll   wwwroot/  Window.json (titled after the game)
    games/<id>/any360.game.json     the manifest, made from the catalog entry
    games/<id>/art/                 cover.jpg, hero.jpg from this repository
    games/<id>/build/               the port: the content of its release archive
    README.txt

games/<id> is a title bundle (Any360 docs/TITLE_BUNDLE.md) with relative
paths: the launcher resolves {game} and {userData} at launch, so the folder
can be unpacked and moved anywhere. On first start the game is "needs-disc":
"Activer avec le disque" checks the player's disc against the catalog's
default.xex and copies the game files into games/<id>/game. Nothing of the game
is in the archive.

The name ends in -standalone.zip so the catalog's asset pattern
(<RepoName>-*-windows-x64.zip), which the launcher's store downloads, never
matches it.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER_EXE = 'any360launcher-standalone.exe'
LAUNCHER_FILES = (LAUNCHER_EXE, 'Any360Launcher.Standalone.dll', 'Window.json')

README = """{title} - Any360 port, {tag}
==============================================

A recompiled port of {title} running on Any360 (https://github.com/GaetanVigner/Any360),
with its own launcher. It does NOT include the game: activate it with your own disc.

1. Unpack this folder anywhere and start "{exe}".
2. Click "Activer avec le disque..." and choose your disc image (.iso) or its
   extracted folder. The launcher checks the disc (default.xex), then copies
   the game files into games/{id}/game (once).
3. Jouer.

Game settings: the gear button. Saves and settings of the port: games/{id}/user_data.
The port alone (no launcher): games/{id}/build.

Source: https://github.com/{repo}
"""


def file_name(title: str) -> str:
    """A title as a Windows file name: no reserved characters, no trailing dots or spaces."""
    return re.sub(r'\s+', ' ', re.sub(r'[<>:"/\\|?*]', ' ', title)).strip(' .')


def relative_to_bundle(value: str) -> str:
    """A catalog path with placeholders, relative to the title bundle."""
    return value.replace('{game}', 'game').replace('{userData}', 'user_data').replace('{build}', 'build')


def manifest(title: dict, tag: str) -> dict:
    exe = next(e['path'] for e in title['executable'] if e['os'] == 'windows')
    arguments = title.get('arguments') or []
    if any('{build}' in a for a in arguments):
        raise SystemExit('{build} in arguments: the launcher resolves only {game}, {userData} and {folder}')
    result = {
        'id': title['id'],
        'title': title['title'],
        'repo': title['repo'],
        'version': tag,
        'titleId': title.get('titleId'),
        'executable': {'windows': 'build/' + exe.replace('\\', '/')},
        'arguments': arguments,
        'options': title.get('options') or [],
        'userData': 'user_data',
        'disc': {**title['disc'], 'folder': 'game'},
        'achievementsTotal': 0,
        'cover': 'art/cover.jpg',
        'hero': 'art/hero.jpg',
    }
    if title.get('saves'):
        result['saves'] = relative_to_bundle(title['saves'])
    return {k: v for k, v in result.items() if v is not None}


def build_entries(build_zip: Path) -> list[tuple[str, bytes]]:
    """The release archive's files, without its top folder."""
    with zipfile.ZipFile(build_zip) as zf:
        names = [n for n in zf.namelist() if not n.endswith('/')]
        tops = {n.split('/', 1)[0] for n in names}
        strip = len(next(iter(tops))) + 1 if len(tops) == 1 and all('/' in n for n in names) else 0
        return [(n[strip:], zf.read(n)) for n in names if n[strip:] and n[strip:] != 'README.txt']


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('id')
    parser.add_argument('tag')
    parser.add_argument('--launcher', type=Path, required=True, help='the Standalone edition, published (app/publish/Standalone)')
    parser.add_argument('--build', type=Path, help='the release archive of the port (default dist/<RepoName>-<tag>-windows-x64.zip)')
    parser.add_argument('--out', type=Path, default=ROOT / 'dist')
    parser.add_argument('--catalog', type=Path, default=ROOT / 'catalog.json')
    args = parser.parse_args(argv)

    title = next((t for t in json.loads(args.catalog.read_text(encoding='utf-8'))['titles'] if t['id'] == args.id), None)
    if title is None:
        raise SystemExit(f'{args.id} is not in the catalog')
    repo_name = title['repo'].split('/')[1]
    build = args.build or args.out / f'{repo_name}-{args.tag}-windows-x64.zip'
    if not build.is_file():
        raise SystemExit(f'missing release archive: {build}')
    for name in LAUNCHER_FILES:
        if not (args.launcher / name).is_file():
            raise SystemExit(f'missing launcher file: {args.launcher / name}')
    if not (args.launcher / 'wwwroot' / 'index.html').is_file():
        raise SystemExit(f'missing launcher web files: {args.launcher / "wwwroot"}')

    name = f'{repo_name}-{args.tag}-windows-x64-standalone.zip'
    store_pattern = next(a['name'] for a in title['assets'] if a['os'] == 'windows')
    if fnmatch.fnmatch(name.lower(), store_pattern.lower()):
        raise SystemExit(f'{name} matches the store pattern {store_pattern}: the store would download it')

    exe = file_name(title['title']) + '.exe'
    bundle = f'games/{args.id}'
    window = json.loads((args.launcher / 'Window.json').read_text(encoding='utf-8'))
    window['title'] = title['title']
    files: list[tuple[str, bytes]] = [
        (exe, (args.launcher / LAUNCHER_EXE).read_bytes()),
        ('Any360Launcher.Standalone.dll', (args.launcher / 'Any360Launcher.Standalone.dll').read_bytes()),
        ('Window.json', json.dumps(window, indent=2).encode()),
    ]
    files += [(p.relative_to(args.launcher).as_posix(), p.read_bytes()) for p in sorted((args.launcher / 'wwwroot').rglob('*')) if p.is_file()]
    files.append((f'{bundle}/any360.game.json', json.dumps(manifest(title, args.tag), indent=2, ensure_ascii=False).encode()))
    for kind in ('cover', 'hero'):
        art = ROOT / title[kind] if title.get(kind) and not title[kind].startswith('https://') else None
        if art is None or not art.is_file():
            raise SystemExit(f'missing {kind} art for {args.id}')
        files.append((f'{bundle}/art/{kind}{art.suffix}', art.read_bytes()))
    port = build_entries(build)
    port_exe = manifest(title, args.tag)['executable']['windows'][len('build/'):]
    if not any(n == port_exe for n, _ in port):
        raise SystemExit(f'{build.name} has no {port_exe}')
    files += [(f'{bundle}/build/{n}', data) for n, data in port]
    files.append((f'{bundle}/build/.any360-release.json', json.dumps({'tag': args.tag, 'asset': build.name}).encode()))
    files.append(('README.txt', README.format(title=title['title'], tag=args.tag, repo=title['repo'], exe=exe, id=args.id).encode()))

    args.out.mkdir(parents=True, exist_ok=True)
    top = f'{repo_name}-{args.tag}'
    target = args.out / name
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for relative, data in files:
            zf.writestr(f'{top}/{relative}', data)
    print(f'{target}: {len(files)} files, {target.stat().st_size:,} bytes ({exe}, {len(port)} port files)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
