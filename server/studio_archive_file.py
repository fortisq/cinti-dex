"""One archived game is one zip file. This part writes, reads, checks and unpacks it; what belongs to a game and what happens
to it in DEX is in ``studio_archive.py``.

    about.json            the first entry, stored as it is: what is in the file, with a sha256 for each of the others
    game/...              the folder of the game
    chats/GDL-....json    its chats, and chats/GDL-.../... their folders
    rows.json             its rows of the database

The disk is a slow one and DEX itself runs from it, so everything goes in small pieces with a short rest after each.
Whatever a file says about itself is checked before it is believed: names, sizes, checksums.
"""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import io
import json
import logging
import os
import re
import stat
import struct
import time
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator

from studio_remove import CHAT_ID, Trouble, _is_link, _long, _short

SCHEMA = "cinti-dex.archived-game/1"
SCHEMAS = re.compile(r"^cinti-dex\.archived-game/(\d+)$")
ABOUT, ROWS = "about.json", "rows.json"
PIECE = 1 << 20
REST = 0.35                     # how long it rests after a piece, as a part of the time the piece took
SHORTEST_REST, LONGEST_REST = 0.01, 0.25
FLUSH_BYTES = 64 << 20          # so that Windows does not collect gigabytes and then block the disk with them
TRIES, WAIT_SECONDS = 4, 1.0    # for a file that somebody is just writing
SPARE = 1 << 16                 # about.json is written last but stands first, so its place is kept free
MOST_FILES = 1_000_000
MOST_ABOUT = 512 << 20
MOST_ROWS = 256 << 20
BOMB_BYTES, BOMB_TIMES = 1 << 30, 300   # more than this out of so little is no game
LATEST = 4_000_000_000          # a zip knows no later dates; about.json has the real one
DATES = range(-(10 ** 21), 10 ** 21)      # in nanoseconds, more than Windows can write down: its last year is 30828
PACKED = {".zip", ".7z", ".gz", ".rar", ".br", ".zst", ".xz", ".bz2", ".unitypackage", ".png", ".jpg", ".jpeg", ".webp", ".gif",
          ".ktx2", ".mp4", ".webm", ".mov", ".mkv", ".mp3", ".ogg", ".opus", ".m4a", ".aac", ".flac", ".pdf", ".docx"}
_NOT_IN_A_NAME = re.compile(r'[\x00-\x1f<>:"|?*\\]')
_NO_FOLDER = re.compile(r"\.(removing|archive)-|(con|prn|aux|nul|com\d|lpt\d)(\.|\Z)|.*[. ]\Z", re.IGNORECASE)
_BROKEN = (zipfile.BadZipFile, zlib.error, struct.error, EOFError, LookupError, RuntimeError, ValueError, OSError)


class Stopped(Trouble):
    """The person pressed Stop."""


class NotOurs(Trouble):
    """DEX did not make this file."""


class Damaged(Trouble):
    """DEX made it, and it can't be read to the end any more."""


class Pace:
    """Counts what is done, rests after every piece, and ends the work when somebody wants that."""

    def __init__(self, tell: Callable[[int], None] = lambda _done: None, stopped: Callable[[], bool] = lambda: False):
        self.done, self._tell, self._stopped = 0, tell, stopped
        self._since, self._owed = time.perf_counter(), 0.0

    def piece(self, size: int) -> None:
        self.look()
        self.done += size
        self._tell(self.done)
        self._owed += (time.perf_counter() - self._since) * REST
        if self._owed >= SHORTEST_REST:     # Windows can't sleep for less, and small files would take hours
            time.sleep(min(LONGEST_REST, self._owed))
            self._owed = 0.0
        self._since = time.perf_counter()

    def look(self) -> None:
        if self._stopped():
            raise Stopped("Stopped.")


@dataclass(frozen=True)
class Found:
    """A file that belongs in the archive: its name there, and where it lies now."""
    at: str
    path: str


# ---------------------------------------------------------------------------
# What is there
# ---------------------------------------------------------------------------

def scan(folder: str | Path, at: str, skip: Callable[[str], bool] = lambda _at: False) -> dict:
    """Every file and folder below ``folder``, named ``at``/... . Links are named and never followed. Raises when something
    can't be read. The folders are there for the empty ones, and for their dates."""
    files, links, folders, waiting = [], [], [], [(_long(folder), at)]
    while waiting:
        place, name = waiting.pop()
        folders.append({"at": name, "changed": os.stat(place).st_mtime_ns})
        for entry in sorted(os.scandir(place), key=lambda item: item.name):
            inside = f"{name}/{entry.name}"
            if skip(inside):
                continue
            info = entry.stat(follow_symlinks=False)
            if _is_link(info):
                try:
                    to = _short(os.readlink(entry.path))
                except OSError:
                    to = "?"
                links.append({"at": inside, "to": to})
            elif stat.S_ISDIR(info.st_mode):
                waiting.append((entry.path, inside))
            else:
                files.append(Found(inside, entry.path))
    return {"files": sorted(files, key=lambda item: item.at), "links": links, "folders": sorted(folders, key=lambda item: item["at"])}


def state(path: str) -> tuple[int, int]:
    """Size and time of change of a file, from the file itself: what the folder says about it can be old."""
    info = os.stat(path, follow_symlinks=False)
    return info.st_size, info.st_mtime_ns


def safe(at: Any) -> bool:
    """May a file of an archive have this name? Nothing may ever lead out of the folder it is unpacked to."""
    return (isinstance(at, str) and 0 < len(at) < 8000 and not _NOT_IN_A_NAME.search(at)
            and all(part not in ("", ".", "..") for part in at.split("/")))


def check_names(names: list[str]) -> None:
    """Said before anything is packed: what could not be unpacked again must not go in."""
    if len(names) > MOST_FILES:
        raise Trouble(f"It has more than {MOST_FILES:,} files. That is too many for one archive file.")
    seen: dict[str, str] = {}
    for name in names:
        try:
            name.encode("utf-8")
        except UnicodeEncodeError:
            raise Trouble(f"One of its files has a name that can't be written down: {ascii(name)}") from None
        if not safe(name):
            raise Trouble(f"One of its files has a name that Windows can't take back: {name}")
        if seen.setdefault(name.lower(), name) != name:
            raise Trouble(f"Two of its files differ only in capital letters, which can't be brought back: {name}")


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def _about_text(about: dict, files: list[dict]) -> bytes:
    """Readable for a person too, with one line for each file at the end."""
    head = json.dumps(about, ensure_ascii=False, indent=1)
    lines = ",\n".join(json.dumps(item, ensure_ascii=False) for item in files)
    return f'{head[:-2]},\n "files": [\n{lines}\n]}}\n'.encode("utf-8")


def _record(at: str, size: int, changed: int, checksum: str, read_only: bool = False) -> dict:
    return {"at": at, "bytes": size, "sha256": checksum, "changed": changed, **({"read_only": True} if read_only else {})}


class _Writer:
    def __init__(self, raw: io.BufferedWriter, pace: Pace):
        self.raw, self.pace, self.flushed = raw, pace, 0
        self.archive = zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED, allowZip64=True)

    def info(self, at: str, changed: float) -> zipfile.ZipInfo:
        info = zipfile.ZipInfo(at, max(time.localtime(min(max(changed, 0), LATEST))[:6], (1980, 1, 1, 0, 0, 0)))
        info.compress_type = zipfile.ZIP_STORED if os.path.splitext(at)[1].lower() in PACKED or at == ABOUT else zipfile.ZIP_DEFLATED
        info._compresslevel = 1     # light work; the disk is the slow part
        return info

    def bytes(self, at: str, data: bytes) -> dict:
        self.archive.writestr(self.info(at, time.time()), data)
        return _record(at, len(data), time.time_ns(), hashlib.sha256(data).hexdigest())

    def file(self, item: Found) -> dict:
        """One file. When it changes meanwhile, or somebody holds it, that try is taken back and it is read once more."""
        why = ""
        for attempt in range(TRIES):
            if attempt:
                self.pace.look()
                time.sleep(WAIT_SECONDS)
            start, before = self.archive.start_dir, self.pace.done
            try:
                record = self._once(item)
                if record:
                    return record
                why = f"{_plain(item.at)} is being changed all the time"
            except FileNotFoundError:
                raise Trouble(f"{_plain(item.at)} was taken away while it was packed.") from None
            except PermissionError:
                why = f"a program has {_plain(item.at)} open and lets nobody read it. Close that program"
            self._take_back(start)
            self.pace.done = before
        raise Trouble(f"I can't pack it, because {why}.")

    def _once(self, item: Found) -> dict | None:
        with open(item.path, "rb", buffering=0) as source:
            info = os.fstat(source.fileno())
            entry = self.info(item.at, info.st_mtime)
            entry.file_size = info.st_size
            checksum, size = hashlib.sha256(), 0
            with self.archive.open(entry, "w", force_zip64=info.st_size > zipfile.ZIP64_LIMIT // 2) as target:
                while size <= info.st_size:     # one that grows faster than it is read would never end
                    piece = source.read(PIECE)
                    if not piece:
                        break
                    checksum.update(piece)
                    target.write(piece)
                    size += len(piece)
                    self._flush()
                    self.pace.piece(len(piece))
            after = os.fstat(source.fileno())
        same = size == info.st_size == after.st_size and info.st_mtime_ns == after.st_mtime_ns
        if not same or state(item.path) != (info.st_size, info.st_mtime_ns):
            return None
        return _record(item.at, size, info.st_mtime_ns, checksum.hexdigest(), not info.st_mode & stat.S_IWRITE)

    def _flush(self) -> None:
        if self.raw.tell() - self.flushed > FLUSH_BYTES:
            self.raw.flush()
            os.fsync(self.raw.fileno())
            self.flushed = self.raw.tell()

    def _take_back(self, start: int) -> None:
        """Forget the last entry; the next one is written over it."""
        while self.archive.filelist and self.archive.filelist[-1].header_offset >= start:
            self.archive.NameToInfo.pop(self.archive.filelist.pop().filename, None)
        self.archive.start_dir = self.flushed = start
        self.raw.seek(start)
        self.raw.truncate()

    def put_first(self, data: bytes) -> None:
        """Write about.json into the place that was kept for it. The entry has exactly the length it had when it was empty."""
        files, end = self.archive.filelist, self.archive.start_dir
        blank = files.pop(0)
        self.archive.NameToInfo.pop(ABOUT)
        self.archive.start_dir = 0
        self.archive.writestr(self.info(ABOUT, time.time()), data.ljust(blank.file_size))
        files.insert(0, files.pop())
        self.archive.start_dir = end


def write(path: Path, about: dict, found: list[Found], rows: Callable[[], bytes], pace: Pace) -> dict:
    """Write a new archive file. Returns ``about`` with the checksums. ``rows`` is asked at the very end."""
    blank = [_record(item.at, 10 ** 13, time.time_ns(), "0" * 64, True) for item in found]
    room = len(_about_text(about, blank)) + SPARE
    with open(_long(path), "xb") as raw:
        writer = _Writer(raw, pace)
        try:
            writer.bytes(ABOUT, b" " * room)
            files = [writer.file(item) for item in found]
            files.append(writer.bytes(ROWS, rows()))
            text = _about_text(about, files)
            if len(text) > room:
                raise Trouble("Too much changed in it while it was packed.")
            writer.put_first(text)
        finally:
            writer.archive.close()
        raw.flush()
        os.fsync(raw.fileno())
    return {**about, "files": files}


def _plain(at: str) -> str:
    """The name of a file as the person knows it."""
    return at.partition("/")[2] or at


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def opened(path: Path) -> Iterator[tuple[zipfile.ZipFile, dict]]:
    """The archive and its about.json, both looked at closely. Raises NotOurs, Damaged or Trouble (made by a newer DEX)."""
    if _is_link(os.lstat(_long(path))) or not os.path.isfile(_long(path)):
        raise NotOurs("This is only a link or a folder, no archive file of DEX.")
    with open(_long(path), "rb") as raw:
        with _readable():
            start = raw.read(30 + len(ABOUT))
            raw.seek(0)
            ours = start[:4] == b"PK\x03\x04" and start[30:] == ABOUT.encode()
            if not ours and start.strip(b"\0"):
                raise NotOurs("DEX did not make this file.")
            if not ours:
                raise Damaged("This file is empty. It was probably damaged when the computer went off.")
            archive = zipfile.ZipFile(raw)
            about = _about(archive)
        with archive:
            yield archive, about


@contextlib.contextmanager
def _readable() -> Iterator[None]:
    """What goes wrong in here is the fault of the archive file."""
    try:
        yield
    except Trouble:
        raise
    except _BROKEN as exc:
        logging.getLogger(__name__).warning("a damaged archive file: %s", str(exc) or type(exc).__name__)
        raise Damaged("This file is damaged and can't be read to the end.") from exc


def _about(archive: zipfile.ZipFile) -> dict:
    first = archive.infolist()[0]
    if first.filename != ABOUT or first.header_offset or first.compress_type != zipfile.ZIP_STORED or first.file_size > MOST_ABOUT:
        raise NotOurs("DEX did not make this file.")
    about = json.loads(archive.read(first))
    schema = SCHEMAS.match(str(about.get("schema") if isinstance(about, dict) else ""))
    if not schema:
        raise NotOurs("DEX did not make this file.")
    if int(schema.group(1)) > int(SCHEMAS.match(SCHEMA).group(1)):
        raise Trouble("A newer DEX made this file, and this one can't read it yet. Update DEX first.")
    chats = about.get("chats")
    if (about.get("kind") not in ("game", "chat") or not isinstance(about.get("files"), list) or not isinstance(chats, list)
            or not all(isinstance(about.get(key), str) for key in ("id", "name", "archived_at"))
            or not all(isinstance(chat, str) and CHAT_ID.match(chat) for chat in chats)
            or about.get("folder") is not None and (not safe(about["folder"]) or "/" in about["folder"] or _NO_FOLDER.match(about["folder"]))
            or not all(isinstance(link, dict) and isinstance(link.get("at"), str) and isinstance(link.get("to"), str) for link in about.get("links") or [])
            or not all(about.get(key) is None or isinstance(about[key], kind) for key, kind in (("places", dict), ("cover", dict), ("rows", dict), ("notes", list),
                                                                                ("left_out", list), ("left_out_means", str), ("folders", list)))):
        raise Damaged("This file is damaged: its first page does not make sense.")
    return about


def contents(archive: zipfile.ZipFile, about: dict) -> list[tuple[dict, zipfile.ZipInfo]]:
    """Every file with what about.json says of it. The two have to agree, and every name has to be a harmless one."""
    entries = {}
    for info in archive.infolist()[1:]:
        if info.filename.lower() in entries:
            raise Damaged(f"This file is damaged: {info.filename} is in it twice.")
        entries[info.filename.lower()] = info
    chats = {part for chat in about["chats"] for part in (f"chats/{chat}.json", f"chats/{chat}/")}
    both, total = [], 0
    for item in about["files"]:
        at, size = (item.get("at"), item.get("bytes")) if isinstance(item, dict) else (None, None)
        info = entries.pop(at.lower(), None) if safe(at) else None
        known = info is not None and (at in chats or at == ROWS or at.startswith("game/") or
                                      any(chat.endswith("/") and at.startswith(chat) for chat in chats))
        if not known or info.filename != at:
            raise Damaged(f"I won't unpack this file: {ascii(at)} doesn't belong in it.")
        if info.file_size != size or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) \
                or at == ROWS and size > MOST_ROWS or not isinstance(item.get("changed"), int) or item["changed"] not in DATES:
            raise Damaged(f"This file is damaged: {at} is not what it should be.")
        total += size
        both.append((item, info))
    if entries or len(both) > MOST_FILES or len(about.get("folders") or []) > MOST_FILES:
        raise Damaged(f"I won't unpack this file: {next(iter(entries), 'something')} doesn't belong in it.")
    for item in about.get("folders") or []:
        at, changed = (item.get("at"), item.get("changed")) if isinstance(item, dict) else (None, None)
        if not (safe(at) and f"{at}/".startswith(("game/", *(f"chats/{chat}/" for chat in about["chats"]))) and isinstance(changed, int) and changed in DATES):
            raise Damaged(f"I won't unpack this file: the folder {ascii(at)} doesn't belong in it.")
    if total > BOMB_BYTES and total > BOMB_TIMES * max(1, sum(info.compress_size for _item, info in both)):
        raise Damaged("I won't unpack this file: far more would come out of it than a game can have.")
    return both


def read_entry(archive: zipfile.ZipFile, item: dict, info: zipfile.ZipInfo, pace: Pace, target: Any = None) -> None:
    """Read one file to its end, write it to ``target`` if there is one, and compare size and checksum."""
    checksum, size = hashlib.sha256(), 0
    with _readable():
        source = archive.open(info)
    with source:
        while size <= item["bytes"]:
            with _readable():
                piece = source.read(PIECE)
            if not piece:
                break
            size += len(piece)
            checksum.update(piece)
            if target and size <= item["bytes"]:
                target.write(piece)
            pace.piece(len(piece))
    if size != item["bytes"] or checksum.hexdigest() != item.get("sha256"):
        raise Damaged(f"This file is damaged: {_plain(item['at'])} is not what was packed.")


def check(path: Path, pace: Pace) -> dict:
    """Read the whole file from the disk and compare every checksum. Returns about.json."""
    from_the_disk(path)
    with opened(path) as (archive, about):
        for item, info in contents(archive, about):
            pace.look()
            read_entry(archive, item, info, pace)
        return about


def rows_of(path: Path) -> dict:
    with opened(path) as (archive, about):
        for item, info in contents(archive, about):
            if item["at"] == ROWS:
                data = io.BytesIO()
                read_entry(archive, item, info, Pace(), data)
                return json.loads(data.getvalue())
    raise Damaged("This file is damaged: the rows of the database are missing.")


def unpack(path: Path, folder_for: Callable[[str], str | None], pace: Pace, *, keep: bool) -> list[tuple[dict, str]]:
    """Unpack it. ``folder_for`` gives the folder and is asked with the first part of a name. ``keep``: wait for the disk after
    every file, because the archive file goes afterwards. Returns what about.json says of each file, and where it is."""
    done, folders = [], []

    # Put together by hand: Windows would read names like "nul" as something else.
    def place_for(at: str) -> str | None:
        first, _slash, rest = at.partition("/")
        folder = folder_for(first)
        return folder and _long(folder) + (os.sep + rest.replace("/", os.sep) if rest else "")

    with opened(path) as (archive, about):
        for item, info in contents(archive, about):
            pace.look()
            target = place_for(item["at"])
            if target is None:
                continue
            os.makedirs(target.rpartition(os.sep)[0], exist_ok=True)
            with open(target, "xb") as handle:
                read_entry(archive, item, info, pace, handle)
                if keep:
                    handle.flush()
                    os.fsync(handle.fileno())
            set_date(target, item["changed"])
            if item.get("read_only"):
                os.chmod(target, stat.S_IREAD)
            done.append((item, target))
        for item in about.get("folders") or []:
            target = place_for(item["at"])
            if target:
                os.makedirs(target, exist_ok=True)
                folders.append((target, item["changed"]))
        for target, changed in folders:     # at the end, because everything that is put into a folder changes its date
            set_date(target, changed)
    return done


def set_date(target: str, changed: int) -> None:
    """An impossible date is no reason to keep a game in its file."""
    with contextlib.suppress(OSError, OverflowError, ValueError):
        os.utime(target, ns=(changed, changed))


def compare(done: list[tuple[dict, str]], pace: Pace) -> None:
    """Read back what was unpacked."""
    for item, target in done:
        pace.look()
        if item["bytes"] > PIECE:
            from_the_disk(target)
        checksum = hashlib.sha256()
        with open(target, "rb", buffering=0) as source:
            while True:
                piece = source.read(PIECE)
                if not piece:
                    break
                checksum.update(piece)
                pace.piece(len(piece))
        if checksum.hexdigest() != item["sha256"]:
            raise Trouble(f"The disk did not keep {_plain(item['at'])} as it was written. Nothing was changed; the archive file is fine.")


def from_the_disk(path: str | Path) -> None:
    """Make Windows forget what it has of this file in memory, so that a check reads what is really on the disk.

    Opening it once without the memory of Windows does that. Where it does not work the check reads from memory.
    """
    if os.name != "nt":
        return
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                   wintypes.DWORD, wintypes.HANDLE)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    name = str(path) if str(path).startswith("\\\\?\\") else _long(path)
    handle = kernel.CreateFileW(name, 0x80000000, 7, None, 3, 0x20000000, None)   # read, shared with all, no buffering
    if handle and handle != wintypes.HANDLE(-1).value:
        kernel.CloseHandle(handle)
