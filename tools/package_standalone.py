#!/usr/bin/env python3
"""Packages a port with its own minimal launcher: the standalone archive of a release.

    python tools/package_standalone.py <id> <tag> --launcher <publish/Standalone> [--os windows|linux]
                                       [--build <zip>] [--out dist]

Writes dist/<RepoName>-<tag>-<os>-x64-standalone.zip, one top folder:

    <Title>.exe (Linux: <Title>)    Any360 Launcher, Standalone edition (one game), for that system
    Any360Launcher.Standalone.dll   (.so on Linux)  wwwroot/  Window.json (titled after the game)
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
(<RepoName>-*-<os>-x64.zip), which the launcher's store downloads, never
matches it. On Linux the archive keeps Unix permissions (the launcher, the
port's binaries and start script executable); the Linux launcher needs
WebKitGTK 4.1 (Ubuntu 22.04 or newer, SteamOS 3).
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import stat
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exe_icon  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# The published Standalone edition per system: its shell and its NativeAOT library.
LAUNCHER = {
    'windows': ('any360launcher-standalone.exe', 'Any360Launcher.Standalone.dll'),
    'linux': ('any360launcher-standalone', 'Any360Launcher.Standalone.so'),
}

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


def manifest(title: dict, tag: str, os: str = 'windows') -> dict:
    exe = next(e['path'] for e in title['executable'] if e['os'] == os)
    arguments = title.get('arguments') or []
    if any('{build}' in a for a in arguments):
        raise SystemExit('{build} in arguments: the launcher resolves only {game}, {userData} and {folder}')
    result = {
        'id': title['id'],
        'title': title['title'],
        'repo': title['repo'],
        'version': tag,
        'titleId': title.get('titleId'),
        'executable': {os: 'build/' + exe.replace('\\', '/')},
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
    if title.get('dlc'):
        result['dlc'] = title['dlc']  # the known add-on packs, for the launcher's Content module
    return {k: v for k, v in result.items() if v is not None}


def build_entries(build_zip: Path) -> list[tuple[str, bytes, bool]]:
    """The release archive's files, without its top folder: (path, content, executable by its Unix permissions)."""
    with zipfile.ZipFile(build_zip) as zf:
        infos = [i for i in zf.infolist() if not i.filename.endswith('/')]
        tops = {i.filename.split('/', 1)[0] for i in infos}
        strip = len(next(iter(tops))) + 1 if len(tops) == 1 and all('/' in i.filename for i in infos) else 0
        return [(i.filename[strip:], zf.read(i), bool((i.external_attr >> 16) & 0o111)) for i in infos
                if i.filename[strip:] and i.filename[strip:] != 'README.txt']


def unix_entry(name: str, executable: bool) -> zipfile.ZipInfo:
    """An archive entry with Unix permissions (made on Unix, so extractors apply them)."""
    info = zipfile.ZipInfo(name)
    info.create_system = 3
    info.external_attr = ((0o755 if executable else 0o644) | stat.S_IFREG) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('id')
    parser.add_argument('tag')
    parser.add_argument('--launcher', type=Path, required=True, help='the Standalone edition, published for --os (app/publish/Standalone)')
    parser.add_argument('--os', choices=tuple(LAUNCHER), default='windows')
    parser.add_argument('--build', type=Path, help='the release archive of the port (default dist/<RepoName>-<tag>-<os>-x64.zip)')
    parser.add_argument('--out', type=Path, default=ROOT / 'dist')
    parser.add_argument('--catalog', type=Path, default=ROOT / 'catalog.json')
    args = parser.parse_args(argv)

    title = next((t for t in json.loads(args.catalog.read_text(encoding='utf-8'))['titles'] if t['id'] == args.id), None)
    if title is None:
        raise SystemExit(f'{args.id} is not in the catalog')
    repo_name = title['repo'].split('/')[1]
    store_pattern = next((a['name'] for a in title['assets'] if a['os'] == args.os), None)
    if store_pattern is None:
        raise SystemExit(f'{args.id} has no {args.os} build in the catalog')
    build = args.build or args.out / f'{repo_name}-{args.tag}-{args.os}-x64.zip'
    if not build.is_file():
        raise SystemExit(f'missing release archive: {build}')
    shell, library = LAUNCHER[args.os]
    for name in (shell, library, 'Window.json'):
        if not (args.launcher / name).is_file():
            raise SystemExit(f'missing launcher file: {args.launcher / name}')
    if not (args.launcher / 'wwwroot' / 'index.html').is_file():
        raise SystemExit(f'missing launcher web files: {args.launcher / "wwwroot"}')

    name = f'{repo_name}-{args.tag}-{args.os}-x64-standalone.zip'
    if fnmatch.fnmatch(name.lower(), store_pattern.lower()):
        raise SystemExit(f'{name} matches the store pattern {store_pattern}: the store would download it')

    exe = file_name(title['title']) + ('.exe' if args.os == 'windows' else '')
    bundle = f'games/{args.id}'
    window = json.loads((args.launcher / 'Window.json').read_text(encoding='utf-8'))
    window['title'] = title['title']
    port = build_entries(build)
    port_exe = manifest(title, args.tag, args.os)['executable'][args.os][len('build/'):]
    game_exe = next((data for n, data, _ in port if n == port_exe), None)
    if game_exe is None:
        raise SystemExit(f'{build.name} has no {port_exe}')
    launcher = (args.launcher / shell).read_bytes()
    if args.os == 'windows':  # the exe the player clicks shows the game's icon (docs/RELEASE.md in Any360)
        try:
            launcher = exe_icon.with_icon_of(game_exe, launcher)
        except ValueError:
            raise SystemExit(f'{port_exe} in {build.name} has no icon: build the port on an Any360 that embeds it')
    files: list[tuple[str, bytes, bool]] = [
        (exe, launcher, True),
        (library, (args.launcher / library).read_bytes(), True),
        ('Window.json', json.dumps(window, indent=2).encode(), False),
    ]
    files += [(p.relative_to(args.launcher).as_posix(), p.read_bytes(), False)
              for p in sorted((args.launcher / 'wwwroot').rglob('*')) if p.is_file()]
    game = manifest(title, args.tag, args.os)
    files.append((f'{bundle}/any360.game.json', json.dumps(game, indent=2, ensure_ascii=False).encode(), False))
    for kind in ('cover', 'hero'):
        art = ROOT / title[kind] if title.get(kind) and not title[kind].startswith('https://') else None
        if art is None or not art.is_file():
            raise SystemExit(f'missing {kind} art for {args.id}')
        files.append((f'{bundle}/art/{kind}{art.suffix}', art.read_bytes(), False))
    files += [(f'{bundle}/build/{n}', data, executable) for n, data, executable in port]
    files.append((f'{bundle}/build/.any360-release.json', json.dumps({'tag': args.tag, 'asset': build.name}).encode(), False))
    files.append(('README.txt', README.format(title=title['title'], tag=args.tag, repo=title['repo'], exe=exe, id=args.id).encode(), False))

    args.out.mkdir(parents=True, exist_ok=True)
    top = f'{repo_name}-{args.tag}'
    target = args.out / name
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for relative, data, executable in files:
            if args.os == 'linux':
                zf.writestr(unix_entry(f'{top}/{relative}', executable), data)
            else:
                zf.writestr(f'{top}/{relative}', data)
    print(f'{target}: {len(files)} files, {target.stat().st_size:,} bytes ({exe}, {len(port)} port files)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
