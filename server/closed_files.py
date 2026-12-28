"""The one closed file of a finished game: every model, picture, sound, letter and list of it, readable for the game alone.

    write(assets, folder, key)  packs a folder "assets" into folder/game.data (game-2.data .. when it gets too large)
    fresh(assets, folder, bevy) the same with the key of the game, and nothing at all when the closed file is of these very files
    Closed(folder, key)         opens one again: .names, .read(name), .trouble() - for the tests and for the last look at a package
    key_of(bevy_dir)            the key of this game; it is made once, lies in face/files.json and goes into the program
    open_work(package)          what lies openly in a finished package: found by contents, not by names

What it is: a lock against players, against the shops' "no way to take the files out" and against every ordinary tool. What it
is not: a safe. The program can open the file, so the key is in the program, and somebody who takes the program apart finds it.
No game on a PC can do better (docs/LICENSING.md).

The file: a sentence for whoever looks into it, eight random bytes, where the list lies; then the pieces, then the list. Files
are cut into pieces of 256 KB. A piece is made smaller when that is worth it (zlib), then enciphered (with the stream that SHAKE128
makes of the key, the random bytes and the place of the piece, so every piece opens by itself). The list has names, sizes and a
checksum of every piece and is closed in the same way. closed.rs.tmpl is the other half of this and has to change with it.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import secrets
import struct
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

FILE = "game.data"
SETTINGS = "face/files.json"            # the key of the game, and of which files the closed one was made; never leaves the PC
SAYS = b"This file belongs to a game and opens only inside it.\r\n"
MARK, FORM = b"DEXFILES", 1
HEAD = struct.Struct("<56s8sII8sQII")    # what it says, mark, form, number of the file, salt; the list: place, bytes, checksum
PIECE = 256 << 10
LANE = PIECE // 4                       # four parts of a piece open side by side: that is what makes it quick in the game
LARGEST = 1_900_000_000                 # of one file: a stick with an old file system and the zip of Windows both take that
WORTH = 0.92                            # a piece that stays larger than this share is kept as it is: sounds and photographs are small already
WORKERS = 8
LOOK = 1 << 15
PAPER = re.compile(r"(?i)(licen[cs]e|copying|copyright|credits|notice|attribution|^OFL)[^/]*\.(txt|md|pdf|html?)$|^(LICEN[CS]E|COPYING|NOTICE)$")


# ---------------------------------------------------------------------------
# The cipher
# ---------------------------------------------------------------------------

def cipher(key: bytes, salt: bytes, part: int, place: int, data: bytes) -> bytes:
    """Closes and opens: the same twice gives the same again. No two pieces of a game begin at the same `place` of the same file."""
    out = bytearray(len(data))
    for lane, first in enumerate(range(0, len(data), LANE)):
        some = np.frombuffer(data, np.uint8, min(LANE, len(data) - first), first)
        stream = hashlib.shake_128(key + salt + struct.pack("<IQI", part, place, lane)).digest(len(some))
        np.bitwise_xor(some, np.frombuffer(stream, np.uint8), out=np.frombuffer(out, np.uint8, len(some), first))
    return bytes(out)


# ---------------------------------------------------------------------------
# The key
# ---------------------------------------------------------------------------

def _settings(bevy_dir: Path) -> dict:
    with contextlib.suppress(OSError, ValueError):
        found = json.loads((bevy_dir / SETTINGS).read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    return {}


def _keep(bevy_dir: Path, settings: dict) -> None:
    import safe_write

    (bevy_dir / SETTINGS).parent.mkdir(parents=True, exist_ok=True)
    safe_write.text(bevy_dir / SETTINGS, json.dumps(settings, indent=1) + "\n")


def key_of(bevy_dir: str | Path) -> bytes:
    """Made by chance once for every game, so that the key of one opens no other."""
    bevy_dir = Path(bevy_dir)
    settings = _settings(bevy_dir)
    if not re.fullmatch(r"[0-9a-f]{64}", str(settings.get("key"))):
        settings = {"key": secrets.token_hex(32)}
        _keep(bevy_dir, settings)
    return bytes.fromhex(settings["key"])


def papers(assets: str | Path) -> list[tuple[str, Path, bool]]:
    """The licences and names that came with the works stay readable for everybody: (name in the package, file, False)."""
    assets = Path(assets)
    return [("licences/" + path.relative_to(assets).as_posix(), path, False) for path in sorted(assets.rglob("*"))
            if path.is_file() and PAPER.search(path.name)]


def closes(bevy_dir: str | Path) -> bool:
    """False: the host of this game is from before and knows only open files. It is closed when its host files are written anew."""
    return (Path(bevy_dir) / "src/closed.rs").is_file()


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def names(folder: str | Path) -> list[Path]:
    """The files of a closed one in this folder, the first one first."""
    folder = Path(folder)
    more = sorted((path for path in folder.glob("game-*.data") if re.fullmatch(r"game-\d+\.data", path.name)),
                  key=lambda path: int(path.stem[5:]))
    return [folder / FILE, *more] if (folder / FILE).is_file() else []


def is_one(name: str) -> bool:
    """A closed file goes by its own name: the program looks for no other."""
    return bool(re.fullmatch(r"game(-\d+)?\.data", name))


def _press(row: tuple[Path, int, int]) -> bytes:
    path, start, many = row
    with path.open("rb") as handle:
        handle.seek(start)
        data = handle.read(many)
    if len(data) != many:
        raise OSError(f"{path.name} changed while it was packed")
    # A look at its beginning says whether a piece gets smaller at all: that saves most of the time.
    if many > LOOK and len(zlib.compress(data[:LOOK], 1)) > 0.97 * LOOK:
        return data
    small = zlib.compress(data, 6)
    return small if len(small) < WORTH * many else data


def write(assets: str | Path, folder: str | Path, key: bytes, swap: dict[Path, Path] | None = None, *, largest: int = LARGEST) -> dict:
    """`swap`: files that go in with the contents of another one. {"files", "bytes", "size", "parts": [names], "seconds"}."""
    assets, folder, began = Path(assets), Path(folder), time.monotonic()
    folder.mkdir(parents=True, exist_ok=True)
    sources = {path.relative_to(assets).as_posix(): Path((swap or {}).get(path, path)) for path in sorted(assets.rglob("*")) if path.is_file()}
    listed: dict[str, list] = {name: [path.stat().st_size, []] for name, path in sources.items()}
    work = [(name, start, min(PIECE, size - start)) for name, (size, _pieces) in listed.items() for start in range(0, size, PIECE)]
    salt, parts, ends = secrets.token_bytes(8), [], []

    def begin() -> None:
        parts.append((folder / f"{_called(len(parts))}.new").open("wb"))
        ends.append(HEAD.size)

    def put(part: int, place: int, data: bytes) -> None:
        parts[part].seek(place)
        parts[part].write(data)

    def seal(row: tuple[int, int, bytes]) -> bytes:
        return cipher(key, salt, *row)
    try:
        begin()
        with ThreadPoolExecutor(WORKERS) as pool:
            for first in range(0, len(work), 8 * WORKERS):
                batch, rows = work[first:first + 8 * WORKERS], []
                for data in pool.map(_press, [(sources[name], start, many) for name, start, many in batch]):
                    if ends[-1] + len(data) > largest and ends[-1] > HEAD.size:
                        begin()
                    rows.append((len(parts) - 1, ends[-1], data))
                    ends[-1] += len(data)
                for (name, _start, _many), (part, place, data), sealed in zip(batch, rows, pool.map(seal, rows)):
                    put(part, place, sealed)
                    listed[name][1].append([part, place, len(data), zlib.crc32(sealed)])
        text = json.dumps({"lengths": ends[1:], "files": listed}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        place = ends[0]
        lines = cipher(key, salt, 0, place, zlib.compress(text, 6))
        put(0, place, lines)
        for number in range(len(parts)):
            of_the_list = (place, len(lines), zlib.crc32(lines)) if number == 0 else (0, 0, 0)
            put(number, 0, HEAD.pack(SAYS, MARK, FORM, number, salt, *of_the_list))
    except BaseException:
        for handle in parts:
            handle.close()
            Path(handle.name).unlink(missing_ok=True)
        raise
    for path in names(folder):
        path.unlink()
    for handle in parts:
        handle.close()
        os.replace(handle.name, handle.name[:-len(".new")])
    made = names(folder)
    return {"files": len(listed), "bytes": sum(size for size, _pieces in listed.values()), "size": sum(path.stat().st_size for path in made),
            "parts": [path.name for path in made], "seconds": round(time.monotonic() - began, 1)}


def _called(number: int) -> str:
    return FILE if number == 0 else f"game-{number + 1}.data"


def _stamps(assets: Path, swap: dict[Path, Path]) -> str:
    """Changes whenever a file does: names, sizes and times, not contents."""
    total = hashlib.sha256()
    for path in sorted(assets.rglob("*")):
        if path.is_file():
            state = path.stat()
            total.update(f"{path.relative_to(assets).as_posix()} {state.st_size} {state.st_mtime_ns}\n".encode())
            if path in swap:
                total.update(swap[path].read_bytes())
    return total.hexdigest()


def fresh(assets: str | Path, folder: str | Path, bevy_dir: str | Path, swap: dict[Path, Path] | None = None) -> dict:
    """The closed file of these assets in `folder`, written only when something has changed since the last time."""
    assets, folder, bevy_dir = Path(assets), Path(folder), Path(bevy_dir)
    key, stamps, there = key_of(bevy_dir), _stamps(assets, swap or {}), names(folder)
    made = _settings(bevy_dir).get("made")
    made = made.get(folder.name) if isinstance(made, dict) else None
    now = {"of": stamps, "sizes": {path.name: [path.stat().st_size, path.stat().st_mtime_ns] for path in there}}
    if there and isinstance(made, dict) and {name: made.get(name) for name in now} == now:
        return {**made["told"], "seconds": 0.0}
    told = write(assets, folder, key, swap)
    settings = _settings(bevy_dir)
    now["sizes"] = {path.name: [path.stat().st_size, path.stat().st_mtime_ns] for path in names(folder)}
    settings["made"] = {**(settings.get("made") if isinstance(settings.get("made"), dict) else {}), folder.name: {**now, "told": told}}
    _keep(bevy_dir, settings)
    return told


# ---------------------------------------------------------------------------
# Opening one again
# ---------------------------------------------------------------------------

class Damaged(ValueError):
    """The file was cut or changed, or this is not its key."""


class Closed:
    def __init__(self, folder: str | Path, key: bytes):
        self.folder, self.key = Path(folder), key
        try:
            with (self.folder / FILE).open("rb") as handle:
                _says, mark, form, _part, self.salt, place, many, checksum = HEAD.unpack(handle.read(HEAD.size))
                handle.seek(place)
                lines = handle.read(many)
            if mark != MARK or form != FORM or len(lines) != many or zlib.crc32(lines) != checksum:
                raise Damaged(f"{FILE} was cut or changed")
            found = json.loads(zlib.decompress(cipher(key, self.salt, 0, place, lines)))
        except (OSError, struct.error, zlib.error, ValueError) as exc:
            raise exc if isinstance(exc, Damaged) else Damaged(f"{FILE} cannot be opened: {exc}") from exc
        self.files: dict[str, list] = found["files"]
        self.lengths = [place + many, *found["lengths"]]

    @property
    def names(self) -> list[str]:
        return sorted(self.files)

    def read(self, name: str) -> bytes:
        size, pieces = self.files[name]
        out = b"".join(self._piece(row, min(PIECE, size - number * PIECE)) for number, row in enumerate(pieces))
        if len(out) != size:
            raise Damaged(f"{name} is not whole")
        return out

    def _piece(self, row: list[int], many: int) -> bytes:
        part, place, stored, checksum = row
        with (self.folder / _called(part)).open("rb") as handle:
            handle.seek(place)
            data = handle.read(stored)
        if zlib.crc32(data) != checksum or len(data) != stored:
            raise Damaged(f"{_called(part)} was cut or changed")
        data = cipher(self.key, self.salt, part, place, data)
        return data if stored == many else zlib.decompress(data)

    def trouble(self, contents: bool = True) -> str:
        """Why it is not whole, or "". Without `contents` only the lengths are compared."""
        for number, length in enumerate(self.lengths):
            path = self.folder / _called(number)
            if not path.is_file() or path.stat().st_size != length:
                return f"{path.name} was cut or is missing"
        try:
            for name in self.files if contents else ():
                self.read(name)
        except (OSError, Damaged, zlib.error) as exc:
            return str(exc)
        return ""


# ---------------------------------------------------------------------------
# What lies open
# ---------------------------------------------------------------------------

# How a model, a picture, a sound or the packed files of another engine begin. The names say nothing: a file can be called anything.
_BEGINS = (
    ("a model", (b"glTF", b"Kaydara FBX Binary", b"; FBX", b"BLENDER", b"ply\n", b"ply\r\n")),
    ("a picture", (b"\x89PNG", b"\xff\xd8\xff", b"DDS ", b"\xabKTX", b"GIF8", b"II*\0", b"MM\0*", b"\x76\x2f\x31\x01", b"8BPS\0", b"#?RADIANCE")),
    ("a sound", (b"OggS", b"fLaC", b"ID3\x02", b"ID3\x03", b"ID3\x04", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"MThd\0")),
    ("a pack of files", (b"PK\x03\x04", b"7z\xbc\xaf", b"Rar!", b"GDPC", b"UnityFS")),
)
_INSIDE = re.compile(rb"glTF[\x01\x02]\0\0\0|\x89PNG\r\n\x1a\n\0\0\0\rIHDR|\xff\xd8\xff[\xe0\xe1\xdb]..(?:JFIF|Exif)|OggS\0\x02|fLaC\0\0\0\x22|RIFF....(?:WAVE|WEBP)|"
                     rb"Kaydara FBX Binary", re.DOTALL)


def kind_of(head: bytes) -> str:
    """ "a model", "a picture", "a sound" or "a pack of files" from how a file begins, "" for anything else."""
    if head[:4] in (b"RIFF", b"FORM") and len(head) >= 12:
        return {b"WAVE": "a sound", b"AIFF": "a sound", b"AIFC": "a sound", b"WEBP": "a picture", b"AVI ": "a film"}.get(head[8:12], "")
    if head[:2] == b"BM" and head[6:10] == bytes(4):
        return "a picture"
    if head.startswith(b"solid ") and b"facet normal" in head:
        return "a model"
    if head.lstrip()[:1] == b"{" and re.search(rb'"(meshes|bufferViews|asset)"\s*:', head):
        return "a model"
    if re.search(rb"(?m)^(mtllib|usemtl|v -?\d+\.\d+ -?\d+\.\d+ -?\d+\.\d+)", head) and head.isascii():
        return "a model"
    return next((kind for kind, begins in _BEGINS if head.startswith(begins)), "")


def hidden_in(piece: bytes) -> str:
    """The same for the middle of a file: a model that was simply hung onto another file."""
    found = _INSIDE.search(piece)
    return kind_of(found.group().ljust(12, b"\0")) if found else ""


class Look:
    """Hears a file of a package piece by piece: .kind says what anybody could take out of it, "" while it is nothing of that."""

    def __init__(self, name: str):
        self.name, self.kind, self.before, self.at = name, "", b"", 0
        self.program = name.lower().endswith((".exe", ".dll", ".so"))     # a program shows pictures of its own, an icon for example

    def hear(self, piece: bytes) -> None:
        if not self.kind and piece:
            self.kind = (kind_of(piece) if self.at == 0 else "") or ("" if self.program else hidden_in(self.before + piece))
            self.before, self.at = piece[-64:], self.at + len(piece)


def open_work(path: str | Path) -> list[str]:
    """What lies openly in this zip file: ["textures/wall.dat (a picture)"]. The closed file itself is looked at as every other."""
    out = []
    with zipfile.ZipFile(path) as archive:
        for row in archive.infolist():
            look = Look(row.filename)
            with archive.open(row) as handle:
                while not look.kind and (piece := handle.read(1 << 20)):
                    look.hear(piece)
            if look.kind:
                out.append(f"{row.filename} ({look.kind})")
    return out


def holds(path: str | Path) -> bool:
    """This zip file has a closed file in it."""
    with zipfile.ZipFile(path) as archive:
        return any(name.rsplit("/", 1)[-1] == FILE for name in archive.namelist())
