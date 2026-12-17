"""Copies a Windows executable's icon into another one: the game's icon onto the standalone's micro-launcher.

    python tools/exe_icon.py <exe with the icon> <exe to change>

The first icon group (RT_GROUP_ICON) of the source and its images (RT_ICON) replace every icon group and image of
the target, as one icon group with images 1..n: the icon Explorer, the taskbar and the window class show. The group
keeps the target's own group id (Any360 Launcher's is 32512, IDI_APPLICATION, the one its window class loads), or 1
when it has none. Windows only (the resource update API); a Linux executable carries no icon, and the module imports
anywhere so that packaging for Linux does not need it.
"""
from __future__ import annotations

import ctypes
import os
import struct
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

RT_ICON = 3
RT_GROUP_ICON = 14
LOAD_AS_DATA = 0x00000002 | 0x00000020  # LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE


def _api():
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.LoadLibraryExW.restype = wintypes.HMODULE
    k.LoadLibraryExW.argtypes = (wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD)
    k.FreeLibrary.argtypes = (wintypes.HMODULE,)
    k.FindResourceExW.restype = wintypes.HANDLE
    k.FindResourceExW.argtypes = (wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD)
    k.LoadResource.restype = wintypes.HANDLE
    k.LoadResource.argtypes = (wintypes.HMODULE, wintypes.HANDLE)
    k.SizeofResource.restype = wintypes.DWORD
    k.SizeofResource.argtypes = (wintypes.HMODULE, wintypes.HANDLE)
    k.LockResource.restype = ctypes.c_void_p
    k.LockResource.argtypes = (wintypes.HANDLE,)
    k.BeginUpdateResourceW.restype = wintypes.HANDLE
    k.BeginUpdateResourceW.argtypes = (wintypes.LPCWSTR, wintypes.BOOL)
    k.UpdateResourceW.restype = wintypes.BOOL
    k.UpdateResourceW.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p,
                                  wintypes.DWORD)
    k.EndUpdateResourceW.restype = wintypes.BOOL
    k.EndUpdateResourceW.argtypes = (wintypes.HANDLE, wintypes.BOOL)
    return k


def _name(ptr):
    """An integer resource id, or the string a name pointer points at."""
    return ptr if ptr is not None and ptr <= 0xFFFF else ctypes.wstring_at(ptr)


def _arg(name):
    """A resource name for the API: an integer id as a pointer value, a string as a buffer (kept alive by the caller)."""
    return ctypes.c_void_p(name) if isinstance(name, int) else ctypes.create_unicode_buffer(name)


def _entries(k, module, rtype):
    """[(name, language)] of one resource type."""
    names_cb = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    langs_cb = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD,
                                  ctypes.c_void_p)
    names, out = [], []
    enum_names = ctypes.windll.kernel32.EnumResourceNamesW
    enum_names.argtypes = (wintypes.HMODULE, ctypes.c_void_p, names_cb, ctypes.c_void_p)
    enum_names(module, ctypes.c_void_p(rtype), names_cb(lambda m, t, n, p: names.append(_name(n)) or True), None)
    enum_langs = ctypes.windll.kernel32.EnumResourceLanguagesW
    enum_langs.argtypes = (wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, langs_cb, ctypes.c_void_p)
    for name in names:
        arg = _arg(name)
        enum_langs(module, ctypes.c_void_p(rtype), arg, langs_cb(lambda m, t, n, lang, p: out.append((name, lang)) or True), None)
    return out


def _read(k, module, rtype, name, lang):
    arg = _arg(name)
    found = k.FindResourceExW(module, ctypes.c_void_p(rtype), arg, lang)
    if not found:
        raise OSError(f'resource {rtype}/{name} not found')
    size = k.SizeofResource(module, found)
    return ctypes.string_at(k.LockResource(k.LoadResource(module, found)), size)


def read_icon(exe: Path) -> tuple[bytes, list[bytes]] | None:
    """(group header and entries, the images in entry order) of the first icon group, or None when there is none."""
    k = _api()
    module = k.LoadLibraryExW(str(exe), None, LOAD_AS_DATA)
    if not module:
        raise OSError(f'{exe}: not a Windows executable ({ctypes.get_last_error()})')
    try:
        groups = _entries(k, module, RT_GROUP_ICON)
        if not groups:
            return None
        group = _read(k, module, RT_GROUP_ICON, *groups[0])
        reserved, kind, count = struct.unpack_from('<HHH', group)
        if kind != 1 or len(group) < 6 + 14 * count:
            raise ValueError(f'{exe}: icon group {groups[0][0]} is not an icon directory')
        icons = dict(_entries(k, module, RT_ICON))
        images = []
        for i in range(count):
            image_id = struct.unpack_from('<H', group, 6 + 14 * i + 12)[0]
            images.append(_read(k, module, RT_ICON, image_id, icons.get(image_id, groups[0][1])))
        return group, images
    finally:
        k.FreeLibrary(module)


def write_icon(exe: Path, group: bytes, images: list[bytes]) -> None:
    """Replaces every icon group and image of exe with this group (exe's first group id, else 1) and its images (1..n)."""
    k = _api()
    module = k.LoadLibraryExW(str(exe), None, LOAD_AS_DATA)
    if not module:
        raise OSError(f'{exe}: not a Windows executable ({ctypes.get_last_error()})')
    try:
        old = [(RT_GROUP_ICON, n, lang) for n, lang in _entries(k, module, RT_GROUP_ICON)]
        old += [(RT_ICON, n, lang) for n, lang in _entries(k, module, RT_ICON)]
    finally:
        k.FreeLibrary(module)
    lang = next((lang for t, _, lang in old if t == RT_GROUP_ICON), 0)
    group_id = next((n for t, n, _ in old if t == RT_GROUP_ICON), 1)
    header = bytearray(group[:6 + 14 * len(images)])
    for i in range(len(images)):
        struct.pack_into('<H', header, 6 + 14 * i + 12, i + 1)
    handle = k.BeginUpdateResourceW(str(exe), False)
    if not handle:
        raise OSError(f'{exe}: BeginUpdateResource failed ({ctypes.get_last_error()})')
    ok = True
    for rtype, name, old_lang in old:  # deleted: a second group would leave Explorer the choice
        ok &= bool(k.UpdateResourceW(handle, ctypes.c_void_p(rtype), _arg(name), old_lang, None, 0))
    for i, image in enumerate(images, 1):
        buf = ctypes.create_string_buffer(image, len(image))
        ok &= bool(k.UpdateResourceW(handle, ctypes.c_void_p(RT_ICON), ctypes.c_void_p(i), lang, buf, len(image)))
    buf = ctypes.create_string_buffer(bytes(header), len(header))
    ok &= bool(k.UpdateResourceW(handle, ctypes.c_void_p(RT_GROUP_ICON), _arg(group_id), lang, buf, len(header)))
    if not ok:
        k.EndUpdateResourceW(handle, True)
        raise OSError(f'{exe}: UpdateResource failed ({ctypes.get_last_error()})')
    if not k.EndUpdateResourceW(handle, False):
        raise OSError(f'{exe}: EndUpdateResource failed ({ctypes.get_last_error()})')


def with_icon_of(source: bytes, target: bytes) -> bytes:
    """target (an exe's bytes) with the icon of source (another exe's bytes); ValueError when source has none."""
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / 'source.exe', Path(tmp) / 'target.exe'
        src.write_bytes(source)
        dst.write_bytes(target)
        icon = read_icon(src)
        if icon is None:
            raise ValueError('the source executable has no icon')
        write_icon(dst, *icon)
        return dst.read_bytes()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2 or os.name != 'nt':
        print(__doc__.strip().split('\n\n')[1] if os.name == 'nt' else 'exe_icon: Windows only', file=sys.stderr)
        return 2
    source, target = Path(args[0]), Path(args[1])
    target.write_bytes(with_icon_of(source.read_bytes(), target.read_bytes()))
    print(f'{target}: icon of {source}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
