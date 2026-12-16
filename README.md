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
| `dlc` | optional: the title's known add-on packs (Marketplace content) for the launcher's Content page: `contentId` (the package's content ID, 40 upper-case hex digits, also its file name on the console), `name`, and `requiresTitleUpdate: true` for a pack that only works on a title update the port does not run (the launcher refuses it). Any other Marketplace package of the title can still be added |
| `features` | optional: the launcher features the title's **current release** supports, so the launcher offers and passes an option only to games whose build has it (greyed out, "not available for this game yet", otherwise). Each needs a minimum Any360 version: `fpsOverlay` (frame counter) 0.1.568, `fsr` (FSR 1 upscaling) 0.1.797, `gameLanguage` (the console's language) 0.1.854, `content` (add-on packs from the Content page) 0.1.855. Update the list with each release; absent means every feature |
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

### Linux

The same four archives exist for Linux (`-linux-x64.zip`, `-linux-x64-standalone.zip`): built on Ubuntu 20.04
(glibc 2.31, clang-20) against Any360 main, packaged where they were built so the archives keep Unix permissions.
`<exe>.sh` (the catalog's Linux executable) starts the port with the GCC 13 C++ runtime in `lib/` only when the
system's own is older. Needs a Vulkan 1.3 driver and an X11 or Wayland desktop; the Linux launcher needs WebKitGTK
4.1 (Ubuntu 22.04 or newer, SteamOS 3). Experimental: the ports start and run on WSL, but their frames have not been
looked at on a real Linux GPU yet.

```bash
# in the Linux build machine, beside the builds (packaging/<id>.json "linux" lists the files)
python3 tools/package_build.py tdu <build folder> v2026.11.16 --os linux --cxx-runtime <folder with libstdc++.so.6, libgcc_s.so.1>
python3 tools/package_standalone.py tdu v2026.11.16 --os linux --launcher <Any360Launcher>/app/publish/Standalone-linux
```

