# Any360 Catalog

The list of games ported with [Any360](https://github.com/GaetanVigner/Any360), as
[Any360 Launcher](https://github.com/GaetanVigner/Any360Launcher)'s **Magasin** shows them.
The launcher reads [`catalog.json`](catalog.json) from this repository; installing a game
from it takes two steps:

1. **Download** — the latest GitHub release of the port's repository, the archive named
   by `assets` for the player's system.
2. **Activate with the disc** — the player picks their own disc image (`.iso`) or the folder
   of its extracted files. The launcher checks the disc's `default.xex` against `disc`
   (size and SHA-256: the build the port was made from), copies every file but the
   `excluded` ones, reads the game's name, icon and achievements from the XEX, and the game
   is in the library.

No game file is here or in the releases. A port runs only with the player's own copy.
The covers and banners under `art/` are the games' box art (their publishers'), shown by
the launcher's store.

## An entry

| Field | |
|---|---|
| `id` | short id, lowercase (`crackdown`); the game's folder in Any360's bundles |
| `title`, `description` | shown in the Magasin |
| `titleId` | the Xbox 360 title id, 8 hex digits |
| `repo` | `owner/name` of the port; its releases carry the builds |
| `disc` | `xexSha256` and `xexSize` of the supported `default.xex`; `excluded` path prefixes never copied (`$SystemUpdate/`) |
| `assets` | per OS, the release archive's name pattern (`*` = the version), a `.zip` |
| `executable` | per OS, the program inside the archive |
| `arguments` | passed to it; `{game}` the disc files, `{userData}` its saves and settings, `{build}` the archive's folder |
| `options` | launcher options the port understands (`fpsLimit` → `--crackdown_frame_rate={value}`) |
| `saves` | the save folder for the launcher's snapshots and sync, or `null` |
| `cover`, `hero` | the store's and library's artwork: `art/<id>/cover.jpg` (600×900) and `art/<id>/hero.jpg` (1920×620) in this repository — made by Any360's `tools/title_art.py` — or https URLs |

## Adding a port, publishing a build

```bash
node tools/validate.mjs                    # the rules the launcher applies
node --test tools/validate.test.mjs

# A release archive from a local build (files listed in packaging/<id>.json, plus the
# Visual C++ runtime so a PC without the redistributable runs it):
python tools/package_build.py crackdown <build folder> v2026.11.16 --crt <VC/Redist/MSVC/<ver>/x64/Microsoft.VC145.CRT>
gh release create v2026.11.16 dist/CrackdownRewrite-v2026.11.16-windows-x64.zip -R GaetanVigner/CrackdownRewrite
```

`dist/` is not committed. A port's own CI can produce the same archive; the name must
match the entry's `assets` pattern.

### The standalone archive (the port with its own launcher)

Each release also carries `<RepoName>-<tag>-windows-x64-standalone.zip`: Any360 Launcher's
Standalone edition reduced to that one game. Unpack anywhere, start `<Title>.exe`,
"Activer avec le disque…", Jouer. The manifest is made from this catalog's entry (disc
check, arguments, options), the art from `art/<id>/`, the port from the release archive.

```bash
# Any360Launcher: dotnet publish app/editions/Standalone -c Release -r win-x64 -o app/publish/Standalone
#                 + cargo build of its shell (app/run-edition.ps1 -Edition Standalone does both)
python tools/package_standalone.py crackdown v2026.11.16 --launcher <Any360Launcher>/app/publish/Standalone
gh release upload v2026.11.16 dist/CrackdownRewrite-v2026.11.16-windows-x64-standalone.zip -R GaetanVigner/CrackdownRewrite
python -m unittest discover -s tools -p "test_*.py"
```

Its name ends in `-standalone.zip` so the store's pattern never picks it.
