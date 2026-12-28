"""Reads and dresses a finished Windows program, without any tool of Microsoft's.

    needs(path)             -> the files the program asks Windows for when it starts: ["KERNEL32.dll", ...]
    foreign(names)          -> those of them that do not belong to Windows 10, so another PC may lack them
    own_places(path, here)  -> folders of this very computer that stand in the program as places to read from
    forget_user(path, home) -> takes the name of whoever built it out of the program, in its place
    said(path)              -> name, version and description as Windows shows them under Properties
    pictures(path)          -> the sizes of its icon: [16, 20, 24, ...]
    resource_file(...)      -> bytes of a .res file with icon, name, version and manifest; the linker puts it into the program

The format is Microsoft's PE/COFF, read with `struct` alone. Nothing here starts the program.
"""

from __future__ import annotations

import mmap
import re
import struct
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator

ICON, GROUP, VERSION, MANIFEST = 3, 14, 16, 24
NEUTRAL, ENGLISH, GERMAN = 0, 0x0409, 0x0407

# Files that every Windows 10 brings itself. Not on the list, on purpose: vcruntime140 and msvcp140 (Microsoft's runtime, which
# has to be installed), vulkan-1 (comes with the driver of the graphics card), xinput1_3, d3dx9 and other parts of the old DirectX.
_WINDOWS = frozenset("""
    advapi32 authz avicap32 avifil32 avrt bcrypt bcryptprimitives cabinet cfgmgr32 clbcatq coloradapterclient combase comctl32 comdlg32
    coremessaging credui crypt32 cryptbase cryptsp cryptui d2d1 d3d10 d3d10_1 d3d10core d3d11 d3d12 d3d9 d3dcompiler_47 d3dscache dbgcore dbghelp
    dcomp ddraw devobj dhcpcsvc dinput dinput8 directmanipulation dnsapi dsound dwmapi dwrite dxcore dxgi dxva2 evr fwpuclnt gdi32 gdi32full
    gdiplus glu32 hid imagehlp imm32 iphlpapi kernel32 kernelbase ksuser magnification mf mfcore mfplat mfreadwrite mmdevapi mpr mscoree msacm32
    msasn1 msctf msimg32 msvcp_win msvcrt mswsock ncrypt netapi32 netutils newdev normaliz ntdll ole32 oleacc oleaut32 opengl32 pdh powrprof
    profapi propsys psapi rasapi32 rpcrt4 rstrtmgr sechost secur32 sensapi setupapi shcore shell32 shlwapi sspicli synchronization ucrtbase
    uiautomationcore urlmon user32 userenv usp10 uxtheme version virtdisk wevtapi win32u windowscodecs winhttp wininet winmm winnsi winscard
    winspool wintrust wintypes wlanapi wldap32 ws2_32 wsock32 wtsapi32 xinput1_4 xinput9_1_0 xmllite""".split())
_SETS = re.compile(r"(?:api|ext)-ms-(?:win|onecore|onecoreuap)-[a-z0-9-]+$")      # Windows' own names for parts of itself
# What the compiler notes down for its messages: the line of source code where something went wrong. Nobody opens these.
_NOTES = re.compile(r"[\\/]\.cargo[\\/]|[\\/]\.rustup[\\/]|[\\/]rustc[\\/]|\.rs\b|\.pdb\b", re.I)


class ProgramError(ValueError):
    """This is no Windows program, or a broken one."""


class _Program:
    def __init__(self, data: bytes | mmap.mmap):
        self.data = data
        try:
            start = self._u32(60)
            if data[:2] != b"MZ" or data[start:start + 4] != b"PE\0\0":
                raise ProgramError("this is no Windows program")
            sections, length = self._u16(start + 6), self._u16(start + 20)
            head = start + 24
            wide = self._u16(head) == 0x20B
            self.tables = head + (112 if wide else 96)
            self.many = self._u32(self.tables - 4)
            self.sections = [struct.unpack_from("<IIII", data, head + length + 40 * number + 8) for number in range(sections)]
        except (struct.error, IndexError) as exc:
            raise ProgramError("the program is cut off") from exc

    def _u16(self, at: int) -> int:
        return struct.unpack_from("<H", self.data, at)[0]

    def _u32(self, at: int) -> int:
        return struct.unpack_from("<I", self.data, at)[0]

    def at(self, address: int) -> int:
        """Where in the file something lies that has this address in memory."""
        for size, begin, stored, place in self.sections:
            if begin <= address < begin + max(size, stored):
                return address - begin + place
        raise ProgramError("the program points outside of itself")

    def table(self, number: int) -> int:
        """The address of one of the tables at its head, 0 when there is none."""
        return self._u32(self.tables + 8 * number) if number < self.many else 0

    def text(self, address: int) -> str:
        place = self.at(address)
        return self.data[place:self.data.find(b"\0", place, place + 512)].decode("ascii", "replace")

    def imports(self) -> list[str]:
        out: dict[str, None] = {}
        # Asked for at the start (1), and only when it is used for the first time (13).
        for number, size, name in ((1, 20, 12), (13, 32, 4)):
            if table := self.table(number):
                place = self.at(table)
                while address := self._u32(place + name):
                    out[self.text(address)] = None
                    place += size
        return sorted(out, key=str.lower)

    def resources(self) -> dict[tuple[int, int], bytes]:
        """{(kind, number): bytes}. Names instead of numbers count as 0."""
        if not (table := self.table(2)):
            return {}
        root, out = self.at(table), {}

        def rows(place: int) -> Iterator[tuple[int, int]]:
            for number in range(self._u16(place + 12) + self._u16(place + 14)):
                yield struct.unpack_from("<II", self.data, place + 16 + 8 * number)
        for kind, below in rows(root):
            for number, deeper in rows(root + (below & 0x7FFFFFFF)):
                for _language, leaf in rows(root + (deeper & 0x7FFFFFFF)):
                    address, size = struct.unpack_from("<II", self.data, root + leaf)
                    place = self.at(address)
                    out[0 if kind >> 31 else kind, 0 if number >> 31 else number] = bytes(self.data[place:place + size])
        return out


@contextmanager
def _file(path: str | Path) -> Iterator[mmap.mmap]:
    """A program is 100 MB: only what is asked for is read."""
    with open(path, "rb") as handle:
        try:
            view = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError as exc:
            raise ProgramError("the file is empty") from exc
        with view:
            yield view


@contextmanager
def _open(path: str | Path) -> Iterator[_Program]:
    with _file(path) as view:
        try:
            yield _Program(view)
        except (struct.error, IndexError, UnicodeDecodeError) as exc:
            raise ProgramError("the program cannot be read") from exc


def needs(path: str | Path) -> list[str]:
    with _open(path) as program:
        return program.imports()


def foreign(names: Iterable[str]) -> list[str]:
    def known(name: str) -> bool:
        stem = re.sub(r"\.(?:dll|drv)$", "", name.lower())
        return stem in _WINDOWS or bool(_SETS.match(stem))
    return [name for name in names if not known(name)]


def own_places(path: str | Path, here: Iterable[str | Path] = ()) -> list[str]:
    """Places on a drive that stand in the program and could be read from there: another PC does not have them.

    `here`: folders of which every mention counts, like that of the project. Of the rest only what begins like the folder of a
    user counts, because "C:/Windows" is everywhere and shader code is full of things that look like a drive.
    """
    asked: dict[bytes, int] = {}        # what to look for, and how many letters stand before it: "C" before ":/Users/"
    for place in [*map(str, here), "C:/Users/"]:
        plain = place.replace("\\", "/")
        if re.match(r"[A-Za-z]:/.", plain):
            asked |= {plain[1:].replace("/", slash).encode("utf-8"): 1 for slash in ("/", "\\", "\\\\")}
    out: dict[str, None] = {}
    with _file(path) as view:
        for needle, before in asked.items():
            at = view.find(needle)
            while at >= 0:
                line = re.match(rb"[^\x00-\x1f\"'<>|]*", view[max(0, at - before):at + 200]).group().decode("utf-8", "replace")
                if line[:1].isalpha() and not _NOTES.search(line):
                    out[line[:120]] = None
                at = view.find(needle, at + len(needle))
    return list(out)[:20]


def forget_user(path: str | Path, home: str | Path | None = None) -> int:
    """The compiler notes for each of its messages in which file of whose folder it arose: thousands of times "C:\\Users\\" and the
    name with which the maker of the game signs in. Nobody who gets the game needs to know that. Every one gets as many plain
    letters, everywhere the same, so nothing in the program moves and places in it that are compared still match. How often it
    stood there; 0 when the program cannot be written now, or the name says nothing."""
    home = str(home or Path.home()).replace("\\", "/").rstrip("/")
    before, _, name = home.rpartition("/")
    if not re.fullmatch(r"[A-Za-z]:(/[^/]+)+", home) or name.lower() in ("public", "default"):
        return 0
    letters, count = name.encode("utf-8"), 0
    try:
        with open(path, "r+b") as file, mmap.mmap(file.fileno(), 0) as view:
            for slash in ("/", "\\", "\\\\"):
                start = (before + "/").replace("/", slash).encode("utf-8")
                for found in list(re.finditer(re.escape(start + letters) + rb"(?=[\\/])", view, re.I)):
                    view[found.start() + len(start):found.end()] = b"x" * len(letters)
                    count += 1
    except (OSError, ValueError):
        return count
    return count


# ---------------------------------------------------------------------------
# What Windows shows of the file
# ---------------------------------------------------------------------------

def _dword(data: bytes) -> bytes:
    return data + b"\0" * (-len(data) % 4)


def _node(key: str, value: bytes = b"", *children: bytes, text: bool = False, count: int | None = None) -> bytes:
    """One block of a VERSIONINFO: length, length of the value, kind, name, value, what is in it."""
    head = _dword(b"\0" * 6 + key.encode("utf-16-le") + b"\0\0")[6:]
    body = head + value
    for child in children:
        body = _dword(b"\0" * 6 + body)[6:] + child
    length = len(value) // 2 if text else len(value)
    return struct.pack("<HHH", 6 + len(body), length if count is None else count, int(text)) + body


def version_block(number: int, words: dict[str, str], language: int = NEUTRAL) -> bytes:
    """`words`: ProductName, FileDescription, ... as Windows calls them. Empty ones are left out."""
    low, high = 0, (min(max(number, 0), 0xFFFF) << 16)
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x10000, high, low, high, low, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    rows = [_node(key, value.encode("utf-16-le") + b"\0\0", text=True) for key, value in words.items() if value]
    table = _node(f"{language:04x}04b0", b"", *rows, text=True, count=0)
    return _node("VS_VERSION_INFO", fixed, _node("StringFileInfo", b"", table, text=True, count=0),
                 _node("VarFileInfo", b"", _node("Translation", struct.pack("<HH", language, 0x04B0)), text=True, count=0))


# No question whether it may run as administrator, sharp letters on a scaled screen, long paths, the buttons of today.
_MANIFEST = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
    <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
  </requestedPrivileges></security></trustInfo>
  <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application>
    <supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/>
  </application></compatibility>
  <application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
    <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true/pm</dpiAware>
    <dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2, PerMonitor</dpiAwareness>
    <longPathAware xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">true</longPathAware>
  </windowsSettings></application>
  <dependency><dependentAssembly>
    <assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0" processorArchitecture="*"
      publicKeyToken="6595b64144ccf1df" language="*"/>
  </dependentAssembly></dependency>
</assembly>
"""


def _entry(kind: int, number: int, data: bytes, language: int = NEUTRAL) -> bytes:
    head = struct.pack("<HHHHIHHII", 0xFFFF, kind, 0xFFFF, number, 0, 0x1030 if kind != ICON else 0x1010, language, 0, 0)
    return struct.pack("<II", len(data), 8 + len(head)) + head + _dword(data)


def resource_file(icons: dict[int, bytes], number: int, words: dict[str, str], language: int = NEUTRAL) -> bytes:
    """A .res file. `icons`: {side in pixels: the picture as an .ico file keeps it (see game_face)}."""
    out = [struct.pack("<IIHHHHIHHII", 0, 32, 0xFFFF, 0, 0xFFFF, 0, 0, 0, 0, 0, 0)]
    group = struct.pack("<HHH", 0, 1, len(icons))
    for place, (side, data) in enumerate(sorted(icons.items()), 1):
        out.append(_entry(ICON, place, data))
        group += struct.pack("<BBBBHHIH", side % 256, side % 256, 0, 0, 1, 32, len(data), place)
    if icons:
        out.append(_entry(GROUP, 1, group))
    out.append(_entry(VERSION, 1, version_block(number, words, language), language))
    out.append(_entry(MANIFEST, 1, _MANIFEST.encode("utf-8")))
    return b"".join(out)


def _words(block: bytes) -> dict[str, str]:
    """The names and texts in a VERSIONINFO."""
    out: dict[str, str] = {}

    def read(place: int, end: int) -> int:
        length, value, kind = struct.unpack_from("<HHH", block, place)
        stop = place + 6
        while block[stop:stop + 2] not in (b"\0\0", b""):
            stop += 2
        key, inside, end = block[place + 6:stop].decode("utf-16-le"), (stop + 5) & ~3, min(end, place + length)
        if kind == 1 and value:
            out[key] = block[inside:inside + 2 * value].decode("utf-16-le").rstrip("\0")
        else:
            inside = (inside + value + 3) & ~3
            while inside + 6 <= end and struct.unpack_from("<H", block, inside)[0]:
                inside = (read(inside, end) + 3) & ~3
        return place + length
    read(0, len(block))
    return out


def said(path: str | Path) -> dict[str, str]:
    """{"ProductName": ..., "ProductVersion": ...}; {} for a program that says nothing about itself."""
    with _open(path) as program:
        block = program.resources().get((VERSION, 1))
        return _words(block) if block else {}


def pictures(path: str | Path) -> list[int]:
    with _open(path) as program:
        group = next((data for (kind, _number), data in sorted(program.resources().items()) if kind == GROUP), b"\0" * 6)
        return sorted(group[6 + 14 * number] or 256 for number in range(struct.unpack_from("<H", group, 4)[0]))
