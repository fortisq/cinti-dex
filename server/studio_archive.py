"""The archive: put a game away as one zip file, look at what is there, bring it back, delete a file for good.

A game leaves the Studio only when its file is written, read back from the disk completely and found right. Until then
nothing of it is touched, whatever happens. A note in the folder of all games says how far a job has come, so that the next
start of DEX (``recover``) cleans up what was half done, or finishes what was already checked.

What goes and what is refused is decided by ``studio_remove``; how the file looks is in ``studio_archive_file.py``.

    python studio_archive.py --list
    python studio_archive.py --archive starfall
    python studio_archive.py --bring-back "Starfall-2026-12-23.zip" [--name "Starfall 2"]
    python studio_archive.py --check "Starfall-2026-12-23.zip"
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import hmac
import io
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import stat
import sys
import threading
import time
import uuid
import zipfile
import zlib
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import quote

import autobuild_worker as worker
import closed_files
import config
import safe_write
import studio_archive_file as parcel
import studio_remove
from dex_util import utcnow
from studio_archive_file import ROWS, Damaged, NotOurs, Pace, Stopped
from studio_remove import CHAT_ID, Place, Trouble, _long, _same, here

API = "/api/studio-archive"
NOTE = re.compile(r"^\.archive-([0-9a-f]{8})\.json$")
LONGEST_NAME = 80               # of a game that comes back under a new name
MARGIN = 1 << 30                # stays free on the disk, whatever is packed or brought back
TAKE_OUT_TRIES, TAKE_OUT_WAIT = 4, 3.0      # somebody may just be reading a file of it
WATCH_SECONDS = 20.0            # how often it looks whether somebody began to work on the game
COVER_SIZE = (640, 360)
NAMED_IN = (".json", ".jsonl", ".toml", ".cfg", ".ini", ".md", ".html", "/build.rs")     # files in which DEX writes down names and places
KEEP_JOBS = 20
LOCKS = re.compile(r"^chats/[^/]+/(\.lock|autobuild/door\.lock)$")      # empty, and made again whenever they are needed
MEANS = "After bringing it back, the first change to the game takes longer, because DEX has to make these files again."
FINISHED = " The finished game itself is in the file."
IN_STUDIO = "The game is still in Your games, exactly as it was."
IN_ARCHIVE = "Nothing was changed, and the file is still in the archive."
TROUBLE = "Something went wrong inside DEX."
_SECRET = secrets.token_bytes(16)
_log = logging.getLogger("dex.studio_archive")

# What cargo puts beside the finished program. Everything else there is from the game itself, because it runs in that folder:
# saved games, settings, pictures. "assets" and "game.data" are what DEX puts there with every build.
CARGO = re.compile(r"^(deps|build|examples|incremental|native|assets|game(-\d+)?\.data|\.fingerprint|\.cargo-.*|.*\.(d|pdb|rlib|rmeta|exe|dll|lib|exp|ilk|a|so|dylib|wasm))$", re.IGNORECASE)
# Names that a person gives a folder too. It is Unity's only with one of these in it ...
UNITY_LIBRARY = {"artifactdb", "artifacts", "assetdatabase3", "bee", "metadata", "packagecache", "packagemanager", "scriptassemblies", "shadercache",
                 "sourceassetdb", "statecache"}
# ... or without anything that a person makes.
BY_HAND = {ending for ending in config.EXTENSION_MAP if ending not in (".txt", ".md", ".zip", ".mat")}
# What an engine makes again by itself: the place, what has to stand beside it so that it can, and what it is.
MADE_AGAIN = (("Bevy/target", ("Bevy/Cargo.toml", "Bevy/src"), "what the compiler made"),
              ("Godot/.godot", ("Godot/project.godot",), "what Godot made of the pictures and models"),
              ("Godot/.import", ("Godot/project.godot",), "what Godot made of the pictures and models"),
              ("Library", ("ProjectSettings/ProjectVersion.txt", "Assets"), "what Unity made of the pictures and models"),
              ("Temp", ("ProjectSettings/ProjectVersion.txt", "Assets"), "what Unity needed for a moment"),
              ("obj", ("ProjectSettings/ProjectVersion.txt", "Assets"), "what the compiler made"),
              ("Unreal/Intermediate", ("Unreal/Source", "Unreal/Config"), "what the compiler made"),
              ("Unreal/DerivedDataCache", ("Unreal/Source", "Unreal/Config"), "what Unreal made of the pictures and models"))


class Missing(Trouble):
    """There is no such file in the archive, or no such job."""


class Changed(Trouble):
    """The file is not the one that was shown; ``shown`` is how it is now."""

    def __init__(self, shown: dict):
        super().__init__("This file changed in the meantime, so nothing was deleted yet. Please look at it again.")
        self.shown = shown


def root() -> Path:
    return Path(config.ARCHIVE_ROOT)


# ---------------------------------------------------------------------------
# Jobs: one after the other, in the background
# ---------------------------------------------------------------------------

class Job:
    """One piece of work that takes minutes. ``public`` is what the page sees of it."""

    def __init__(self, kind: str, name: str, work: Callable[["Job"], dict], place: Place, *, item: tuple[str, str] | None = None,
                 file: str | None = None):
        self.id, self.kind, self.name, self.work, self.place = uuid.uuid4().hex, kind, name, work, place
        self.item, self.file, self.at = item, file, utcnow()        # item: ("game" or "chat", id)
        self.state, self.percent, self.now, self.why = "waiting", 0, "Waiting for its turn", ""
        self.result: dict | None = None
        self.left = ""      # what a job that failed could not put right again
        self.stop_asked, self.can_stop = False, True
        self.told: Callable[[str], None] = lambda _text: None

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "name": self.name, "file": self.file, "at": self.at, "state": self.state,
                "game": self.item[1] if self.item and self.item[0] == "game" else None,
                "chat": self.item[1] if self.item and self.item[0] == "chat" else None,
                "percent": self.percent, "now": self.now, "why": self.why, "can_stop": self.can_stop and self.open,
                "result": self.result}

    @property
    def open(self) -> bool:
        return self.state in ("waiting", "working")

    def say(self, now: str, percent: int | None = None) -> None:
        if percent is not None:
            self.percent = percent
        if now != self.now:
            self.now = now
            self.told(now)

    def pace(self, total: int, phase: list[str], watch: Callable[[], None] = lambda: None) -> Pace:
        """``phase`` holds the words for what it does now; whoever works changes them."""
        def tell(done: int) -> None:
            percent = min(99, 100 * done // max(1, total))
            self.say(f"{phase[0]}, {percent} %", percent)

        def stopped() -> bool:
            watch()
            return self.stop_asked
        return Pace(tell, stopped)


_guard = threading.Lock()
_jobs: list[Job] = []
_thread: threading.Thread | None = None


def jobs() -> list[dict]:
    with _guard:
        return [job.public() for job in _jobs]


def job(job_id: str) -> dict:
    return _job(job_id).public()


def _job(job_id: str) -> Job:
    with _guard:
        for item in _jobs:
            if item.id == job_id:
                return item
    raise Missing("DEX was started again in the meantime. Open the list again to see how things are.")


def stop(job_id: str) -> dict:
    """Ask it to stop. A game that is packed and checked is on its way out already and can't be stopped any more."""
    item = _job(job_id)
    stands = _how_it_stands(item) if item.state == "waiting" else ""
    with _guard:
        if item.open and item.can_stop:
            item.stop_asked = True
            if item.state == "waiting":
                item.why, item.now, item.state = stands, "Stopped", "stopped"
            else:
                item.now = "Stopping"
    return item.public()


def _start(new: Job) -> dict:
    global _thread

    with _guard:
        for item in _jobs:      # a second click; the file of an archive job gets its name on the way
            if item.open and item.kind == new.kind and (item.item == new.item if new.item else (item.file, item.name) == (new.file, new.name)):
                return item.public()
            if item.open and new.file and item.file == new.file:
                raise Trouble("DEX is just working with this file. Try again when that is done.")
        _jobs.append(new)
        for old in [item for item in _jobs if not item.open][:-KEEP_JOBS]:
            _jobs.remove(old)
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_work_off, name="studio-archive", daemon=True)
            _thread.start()
    return new.public()


def _work_off() -> None:
    global _thread

    while True:
        with _guard:
            following = next((item for item in _jobs if item.state == "waiting"), None)
            if following is None:
                _thread = None
                return
            following.state, following.now = "working", "Getting ready"
        run(following)


def wait(timeout: float = 60.0) -> bool:
    """Until every job has ended (tests and tools)."""
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        with _guard:
            if not any(item.open for item in _jobs):
                return True
        time.sleep(0.02)
    return False


def _lock(place: Place) -> worker.FileLock:
    """One job at a time on this PC, for everybody who uses the same data."""
    return worker.FileLock(place.db.parent / "archive.lock")


def run(work: Job) -> Job:
    """Do this job now, in this thread. Never raises; how it went stands in it."""
    alone, held = _lock(work.place), False
    work.state = "working"
    state, why = "failed", ""
    try:
        while not (held := alone.acquire(timeout=1.0)):
            work.say("Waiting until DEX is done with another one")
            if work.stop_asked:
                raise Stopped("Stopped.")
        _clean_up(work.place)
        work.result = work.work(work)
        state = "done"
    except Stopped:
        state = "stopped"
    except Exception as exc:  # noqa: BLE001 - details belong in the server log, not on the page
        if not isinstance(exc, Trouble):
            _log.exception("%s of %s failed", work.kind, work.name)
        why = _in_words(exc)
    finally:
        if held:
            alone.release()
    if state != "done" and work.kind != "check":
        why = f"{why} {_how_it_stands(work)}".strip()
    work.why, work.can_stop = why, False
    work.say({"done": "Done", "stopped": "Stopped"}.get(state, "That didn't work"), 100 if state == "done" else None)
    work.state = state      # last, because whoever waits for the end reads the rest then
    return work


def _how_it_stands(work: Job) -> str:
    if work.left or work.kind == "check":
        return work.left
    if work.kind == "bring-back":
        return IN_ARCHIVE if (root() / str(work.file)).is_file() else "Nothing was changed in DEX, but the file is not in the archive any more."
    try:
        return IN_STUDIO if _still_there(work.place, *work.item) else "Open the list again to see how things are."
    except (Trouble, sqlite3.Error, OSError):
        return "Open the list again to see how things are."


def _in_words(exc: Exception) -> str:
    return str(exc) if isinstance(exc, Trouble) else _outside_trouble(exc) if isinstance(exc, (OSError, sqlite3.Error)) else TROUBLE


def _outside_trouble(exc: OSError | sqlite3.Error) -> str:
    if isinstance(exc, sqlite3.Error):
        _log.warning("the database did not answer: %s", exc)
        return "DEX's list of games did not answer. Try again in a moment."
    if exc.errno == 28 or getattr(exc, "winerror", 0) in (39, 112):
        return "The disk is full."
    _log.warning("the disk gave an error: %s", exc)
    path = str(exc.filename or "")
    name = "the archive file" if path.lower().endswith(".zip.part") else os.path.basename(path) or "a file"
    if isinstance(exc, PermissionError):
        return f"Windows does not let DEX open or write {name}. Close every program that may have it open, then try again."
    if isinstance(exc, FileNotFoundError):
        return f"A file is gone that was there a moment ago: {name}. Try again."
    return f"The disk did not do what it should with {name}. Check that it is connected, then try again."


# ---------------------------------------------------------------------------
# Notes: how far a job has come
# ---------------------------------------------------------------------------

def _notes(place: Place) -> list[dict]:
    try:
        names = sorted(name for name in os.listdir(place.projects) if NOTE.match(name))
    except OSError:
        return []
    notes = [{**(worker.read(place.projects / name) or {}), "id": NOTE.match(name).group(1)} for name in names]
    return [note for note in notes if note.get("step") and _same(note.get("db") or "", place.db)]


def _write_note(place: Place, note: dict) -> None:
    path = place.projects / f".archive-{note['id']}.json"
    fresh = path.with_name(path.name + ".new")
    safe_write.text(fresh, json.dumps(note, ensure_ascii=False, indent=1) + "\n")
    os.replace(fresh, path)


def _drop_note(place: Place, note: dict) -> None:
    """One that can't be deleted now is found by the next job or the next start, and says nothing wrong until then."""
    try:
        studio_remove._patiently((place.projects / f".archive-{note['id']}.json").unlink)
    except OSError:
        _log.warning("the note %s of %s could not be deleted yet", note["id"], note.get("name"))


def recover(place: Place | None = None) -> list[dict]:
    """After a start of DEX: finish what was checked already, clean up the rest. Never raises."""
    try:
        place = place or here()
        if not any(name.startswith(".archive-") for name in os.listdir(place.projects)):
            return []
        alone = _lock(place)
        if not alone.acquire():
            return []       # another program of DEX is just working on it
        try:
            return _clean_up(place)
        finally:
            alone.release()
    except Exception:  # noqa: BLE001 - DEX has to start anyway
        _log.exception("half-done archive jobs could not be cleaned up")
        return []


def _clean_up(place: Place) -> list[dict]:
    """With the lock held, so whoever wrote these notes is gone."""
    for scrap in place.projects.glob(".archive-*.json.new"):    # DEX broke off while it wrote a note
        with contextlib.suppress(OSError):
            scrap.unlink()
    ended = []
    for note in _notes(place):
        packing = note.get("kind") == "archive"
        done = Job("archive" if packing else "bring-back", str(note.get("name")), lambda _job: {}, place,
                   item=(str(note.get("of")), str(note.get("key"))) if packing else None, file=note.get("file"))
        done.state, done.now, done.can_stop = "working", "Getting ready", False
        with _guard:
            _jobs.append(done)      # it can take minutes, so the page sees it from the beginning
        try:
            done.result = _finish_archive(place, note, done) if packing else _finish_bring_back(place, note, done)
            state, why = "done", ""
        except Stopped:
            state, why = "stopped", f"DEX was started again while it worked on this. {_how_it_stands(done)}"
        except Exception as exc:  # noqa: BLE001 - one bad note must not cost the others
            _log.warning("half-done %s of %s: %s", done.kind, done.name, exc)
            state, why = "failed", f"DEX was started again while it worked on this. {_in_words(exc)} {_how_it_stands(done)}"
        done.why = why.strip()
        done.say({"done": "Done", "stopped": "Stopped"}.get(state, "That didn't work"), 100 if state == "done" else None)
        done.state = state
        ended.append(done)
    if studio_remove._notes(place.projects) and not any(done.state == "failed" for done in ended):
        # Something could not be deleted to the end earlier. As long as it is there its name is not free.
        with contextlib.suppress(Trouble):
            studio_remove.remove((), (), place)
    return [item.public() for item in ended]


# ---------------------------------------------------------------------------
# What belongs to a game
# ---------------------------------------------------------------------------

def _plan(place: Place, kind: str, key: str) -> tuple[dict, dict]:
    """What Delete would take out of the Studio, by the same rules. That is what gets packed."""
    plan = studio_remove.look([key] if kind == "game" else [], [key] if kind == "chat" else [], place)
    item = plan["items"][0]
    if item["refused"]:
        raise Trouble(item["refused"])
    if kind == "chat":
        with studio_remove._Seen(place) as seen:
            game = seen.projects.get((seen.chats.get(key) or {}).get("project_id"))
        if game:
            raise Trouble(f'This chat belongs to the game "{game["name"]}". Archive the game, and its chat goes with it.')
    return plan, item


def _rows(place: Place, item: dict) -> bytes:
    """Its rows of every table. Those that stay in DEX (what it cost, its templates) are there to read, and are not put back."""
    def plain(row: sqlite3.Row) -> dict:
        return {key: {"$bytes": base64.b64encode(row[key]).decode()} if isinstance(row[key], bytes) else row[key] for key in row.keys()}

    tables: dict[str, list] = {}
    stays: dict[str, list] = {}
    if item["kind"] == "game":
        with studio_remove._Seen(place) as seen:
            known = item["id"] in seen.projects     # rows of a game that is gone have nothing to go back to
            for table in sorted(seen.tables):
                column = "id" if table == "game_projects" else "project_id"
                if column not in seen.tables[table]:
                    continue
                rows = [plain(row) for row in seen.rows(table, f'SELECT * FROM "{table}" WHERE "{column}" = ? ORDER BY rowid', item["id"])]
                if rows:
                    (stays if table in studio_remove.KEEP or not known else tables)[table] = rows
    return json.dumps({"tables": tables, "stays": stays}, ensure_ascii=False, indent=1).encode("utf-8")


def _own(folder: Path, path: Path) -> bool:
    """Does this lie in the folder of the game itself, and not behind a link? What is behind one is not packed."""
    while path != folder:
        try:
            if studio_remove._is_link(os.lstat(_long(path))):
                return False
        except OSError:
            return False
        path = path.parent
    return True


def _packed_versions(folder: Path) -> list[Path]:
    """The zip files that could hold the finished game, newest first."""
    found = [path for pattern in ("autobuild/files/game.zip", "releases/*/*.zip", "releases/*/*/*.zip", "Builds/*.zip", "*/Builds/*.zip")
             for path in folder.glob(pattern) if path.is_file() and _own(folder, path)]
    return sorted(found, key=lambda path: path.stat().st_mtime, reverse=True)


_came_out: dict[tuple, bool] = {}


def _comes_out(path: Path, program: Path | None = None) -> bool:
    """Does a program come out of this zip file whole? With ``program``: this very one, to the last byte."""
    def mark(file: Path) -> tuple:
        info = file.stat()
        return file.name, info.st_size, info.st_mtime_ns
    asked = mark(path), program and mark(program)
    if asked not in _came_out:
        _came_out[asked] = False
        with contextlib.suppress(OSError, zipfile.BadZipFile, zlib.error, ValueError, EOFError, RuntimeError), zipfile.ZipFile(path) as archive:
            entries = [info for info in archive.infolist() if (info.filename.lower().endswith((".exe", ".x86_64", ".pck", "index.html")) if program is None else
                                                               info.file_size == program.stat().st_size)]
            checksum = _checksum(program) if program and entries else None
            for info in entries:
                if program is None or info.CRC == checksum:
                    with archive.open(info) as handle:      # reading it to the end compares its checksum
                        while handle.read(parcel.PIECE):
                            pass
                    _came_out[asked] = True
                    break
    return _came_out[asked]


def _checksum(path: Path) -> int:
    checksum = 0
    with open(_long(path), "rb") as handle:
        while piece := handle.read(parcel.PIECE):
            checksum = zlib.crc32(piece, checksum)
    return checksum


def _programs(folder: Path) -> list[Path]:
    """The finished programs in what the compiler made."""
    target = folder / "Bevy/target"
    if not _own(folder, target):
        return []
    status = worker.read(folder / "bevy-adapter.json") or {}
    build = (status.get("builds") or {}).get("windows") or status.get("last_build") or {}
    said = str(build.get("executable_path") or "").replace("\\", "/")
    for named in (target / said.rpartition("/Bevy/target/")[2], target / "release" / said.rpartition("/")[2]):
        if said and ".." not in named.parts and named.suffix.lower() == ".exe" and named.is_file():
            return [named]
    homes = (target / "release", *sorted(target.glob("*/release")), target / "debug")
    return next((found for home in homes if (found := sorted(home.glob("*.exe")))), [])


def _stays_in_target(folder: Path) -> tuple[list[Path], list[Path]]:
    """(what has to be packed of the folder of the compiler, the finished game in all of it).

    The program stays when no zip file has the very same one and is as new, with what it needs beside it. And what the game
    itself wrote always stays.
    """
    target, programs, packed = folder / "Bevy/target", _programs(folder), _packed_versions(folder)
    whole = [path for path in packed if programs and path.stat().st_mtime >= programs[0].stat().st_mtime
             and all(_comes_out(path, program) for program in programs)][:1]
    finished = whole or [path for path in packed if _comes_out(path)][:1]
    keep: list[Path] = []
    if programs and not whole:
        beside = programs[0].parent
        keep = [*programs, *sorted(beside.glob("*.dll")), *closed_files.names(beside), *([beside / "assets"] if (beside / "assets").is_dir() else [])]
        finished += programs[:1]
    if _own(folder, target):
        for home in (*target.glob("release"), *target.glob("debug"), *target.glob("*/release"), *target.glob("*/debug")):
            if home.is_dir() and _own(folder, home):
                keep += [path for path in home.iterdir() if not CARGO.match(path.name)]
    return keep, finished


def _is_made_again(folder: Path, at: str, beside: tuple[str, ...]) -> bool:
    place = folder / at
    if not place.is_dir() or not _own(folder, place) or not all((folder / name).exists() for name in beside):
        return False
    if at == "Library":
        return any(name.lower() in UNITY_LIBRARY for name in os.listdir(place))
    return at not in ("Temp", "obj") or not any(os.path.splitext(name)[1].lower() in BY_HAND for _place, _folders, names in os.walk(_long(place)) for name in names)


def _belongs(place: Place, item: dict) -> dict:
    """Every file that goes into the archive, what is left out, and the links that are only named."""
    found: dict[str, list] = {"files": [], "links": [], "folders": [], "left_out": [], "finished": []}
    if item["folder"]:
        folder = Path(item["folder"])
        out = {at: what for at, beside, what in MADE_AGAIN if _is_made_again(folder, at, beside)}
        keep, finished = _stays_in_target(folder)
        found["finished"] = [path.relative_to(folder).as_posix() for path in finished]
        kept = [f"game/{path.relative_to(folder).as_posix()}".lower() for path in keep]
        left = [f"game/{at}".lower() for at in out]

        def skip(at: str) -> bool:
            at = at.lower()
            return any(_at_or_below(at, top) for top in left) and not any(_at_or_below(at, one) or _at_or_below(one, at) for one in kept)
        _add(found, parcel.scan(folder, "game", skip))
        for at, what in out.items():
            size = studio_remove._measure(folder / at)
            stays = [parcel.state(file.path)[0] for file in found["files"] if _at_or_below(file.at.lower(), f"game/{at}".lower())]
            if size["files"] > len(stays):
                found["left_out"].append({"at": at, "what": what, "bytes": max(0, size["bytes"] - sum(stays)), "files": size["files"] - len(stays)})
    for chat in item["chats"]:
        name = chat["id"]
        found["files"].append(parcel.Found(f"chats/{name}.json", _long(place.chats / f"{name}.json")))
        if (place.chats / name).is_dir():
            if studio_remove._is_link(os.lstat(place.chats / name)):
                found["links"].append({"at": f"chats/{name}", "to": os.path.realpath(place.chats / name)})
            else:
                _add(found, parcel.scan(place.chats / name, f"chats/{name}", lambda at: bool(LOCKS.match(at))))
    return found


def _add(found: dict, more: dict) -> None:
    for key, items in more.items():
        found[key] += items


def _at_or_below(at: str, top: str) -> bool:
    return at == top or at.startswith(top + "/")


def _left_out_means(found: dict) -> str:
    return (MEANS + (FINISHED if found["finished"] else "")) if found["left_out"] else ""


def _about(place: Place, item: dict, found: dict) -> dict:
    row = {}
    if item["kind"] == "game":
        with studio_remove._Seen(place) as seen:
            row = seen.projects.get(item["id"]) or {}
    first = (worker.read(place.chats / f"{item['chats'][0]['id']}.json") or {}) if item["chats"] else {}
    return {"schema": parcel.SCHEMA, "kind": item["kind"], "id": item["id"], "name": item["name"], "engine": str(row.get("engine") or ""),
            "made_at": row.get("created_at") or first.get("created_at"),
            "changed_at": row.get("updated_at") or first.get("used_at") or first.get("updated_at"),
            "archived_at": utcnow(), "dex": config.DEX_VERSION,
            "size_before": item["bytes"], "files_before": item["files"],
            "folder": os.path.basename(item["folder"]) if item["folder"] else None,
            "places": {"folder": str(row.get("directory") or ""), "db": str(place.db), "projects": str(place.projects), "chats": str(place.chats)},
            "chats": [chat["id"] for chat in item["chats"]], "messages": sum(chat["messages"] for chat in item["chats"]),
            "rows": item["rows"], "notes": item["notes"],
            "left_out": found["left_out"], "left_out_means": _left_out_means(found), "finished": found["finished"],
            "links": found["links"], "folders": found["folders"], "cover": _cover(place, item)}


def _cover(place: Place, item: dict) -> dict | None:
    """One small picture: the fly-through, else the game while it was played, else what was drawn in the chat."""
    from PIL import Image

    folder = Path(item["folder"]) if item["folder"] else None
    tried: list[Path] = []
    for pattern in ("autobuild/files/poster-flythrough.*", "autobuild/files/shot-*.png", "autobuild/files/poster-*.*", "screenshots/*.*") if folder else ():
        tried += sorted(folder.glob(pattern), reverse=True)
    for chat in item["chats"]:
        tried += sorted((place.chats / chat["id"]).glob("pictures/*.*"))
    for path in [path for path in tried if path.suffix.lower() in studio_remove.PICTURES][:5]:
        with contextlib.suppress(OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            with Image.open(path) as picture:
                picture.draft("RGB", COVER_SIZE)
                small = picture.convert("RGB")
            small.thumbnail(COVER_SIZE)
            out = io.BytesIO()
            small.save(out, "JPEG", quality=82)
            return {"type": "image/jpeg", "data": base64.b64encode(out.getvalue()).decode()}
    return None


def look(kind: str, key: str, place: Place | None = None) -> dict:
    """What archiving would do with this game or chat, for the question before it. Changes nothing."""
    place = place or here()
    try:
        _all, item = _plan(place, kind, key)
    except Trouble as exc:
        return {"kind": kind, "id": key, "refused": str(exc)}
    found = _belongs(place, item)
    needs = sum(parcel.state(file.path)[0] for file in found["files"])
    free = _free(root())
    return {"kind": kind, "id": key, "refused": "", "name": item["name"], "bytes": item["bytes"], "files": item["files"],
            "holds": item["lost"], "packs": needs, "left_out": found["left_out"], "left_out_means": _left_out_means(found),
            "links": found["links"], "notes": item["notes"], "folder": str(root()), "free": free,
            "fits": free >= needs + MARGIN, "missing": max(0, needs + MARGIN - free), "keeps": MARGIN,
            "own_files": bool(item["folder"])}      # False: its folder is gone or lies elsewhere, and only its records go in


# ---------------------------------------------------------------------------
# Archiving
# ---------------------------------------------------------------------------

def archive(kind: str, key: str, place: Place | None = None) -> dict:
    """Have it packed in the background; the answer is the job."""
    return _start(archive_job(kind, key, place))


def archive_job(kind: str, key: str, place: Place | None = None) -> Job:
    place = place or here()
    with studio_remove._Seen(place) as seen:
        chats = [seen.chats.get(key)] if kind == "chat" else list(seen.chats_of(key).values())
        known = key in seen.projects or bool(chats) and (kind == "game" or key in seen.chats)
        name = (seen.projects.get(key) or {}).get("name") if kind == "game" else None
        if not known:
            raise Missing(f"DEX doesn't know this {kind}. Maybe it is gone already.")
        name = str(name or studio_remove._name_of(chats[0]))
    return Job("archive", name, _archive, place, item=(kind, key))


def _archive(work: Job) -> dict:
    place, (kind, key) = work.place, work.item
    work.say("Looking at its files", 0)
    _everything, item = _plan(place, kind, key)
    folder, into = item["folder"], root()
    if folder and (_same(into, folder) or studio_remove._inside(os.path.realpath(into), folder)):
        raise Trouble(f"The archive folder lies inside this game: {into}")
    held = studio_remove._held_open(folder) if folder else ""
    if held:
        raise Trouble(f"A program still has {held} open. Close it, then try again.")
    found = _belongs(place, item)
    parcel.check_names([ROWS, *(file.at for file in found["files"]), *(folder["at"] for folder in found["folders"])])
    needs = sum(parcel.state(file.path)[0] for file in found["files"])
    _room(into, needs, "the archive")
    try:
        into.mkdir(parents=True, exist_ok=True)
        final, token = _free_name(into, item["name"], key), secrets.token_hex(4)
        # The token is in the name of the unfinished file, so that it can't be the one of another DEX with the same archive folder.
        note = {"id": token, "at": utcnow(), "kind": "archive", "step": "packing", "of": kind, "key": key, "name": item["name"],
                "db": str(place.db), "file": final.name, "part": str(into / f"{final.stem}.{token}.zip.part"), "final": str(final)}
        _write_note(place, note)
    except OSError as exc:
        _log.warning("the archive folder: %s", exc)
        raise Trouble(f"DEX can't write into the archive folder {into}. Check that the disk is connected and that DEX may write there.") from exc
    work.file, part, phase = final.name, Path(note["part"]), ["Packing"]
    try:
        pace = work.pace(2 * needs, phase, _watcher(place, item))
        about = parcel.write(part, _about(place, item, found), found["files"], lambda: _rows(place, item), pace)
        phase[0] = "Checking the file"
        if parcel.check(part, pace)["files"] != about["files"]:
            raise Damaged("The file is not what was written.")
        with _guard:        # from here on it can't be stopped any more
            if work.stop_asked:
                raise Stopped("Stopped.")
            work.can_stop = False
        note.update(step="checked", bytes=os.path.getsize(part))
        _write_note(place, note)
    except Exception:
        _take_away(place, note)
        raise
    return _take_out(place, note, work)


def _watcher(place: Place, item: dict) -> Callable[[], None]:
    """Somebody may begin to build it or to write in its chat meanwhile. Then packing on is of no use, and only in the way."""
    def state(name: str) -> Any:
        try:
            return parcel.state(place.chats / f"{name}.json")
        except FileNotFoundError:
            raise Trouble("It was taken away while it was packed.") from None

    chats = {chat["id"]: state(chat["id"]) for chat in item["chats"]}
    last = [time.monotonic()]

    def watch() -> None:
        if time.monotonic() - last[0] < WATCH_SECONDS:
            return
        for name, before in chats.items():
            if state(name) != before:
                raise Trouble("Something was written in its chat while it was packed, so I stopped.")
        with studio_remove._Seen(place) as seen:
            why = seen.at_work(item["id"] if item["kind"] == "game" else None, {name: seen.chats.get(name) for name in chats})
        if why:
            raise Trouble(why)
        last[0] = time.monotonic()
    return watch


def _free_name(folder: Path, name: str, key: str) -> Path:
    plain = re.sub(r"\s+", " ", re.sub(r"[^\w -]+", " ", name)).strip(" -_")[:60].strip() or key
    day = time.strftime("%Y-%m-%d")
    for number in range(1, 1000):
        path = folder / (f"{plain}-{day}" + (f"-{number}" if number > 1 else "") + ".zip")
        if not os.path.lexists(path) and not os.path.lexists(str(path) + ".part"):
            return path
    raise Trouble(f"There are too many files of this name in {folder}.")


def _free(folder: Path) -> int:
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return 0


def _room(folder: Path, needs: int, for_what: str) -> None:
    free = _free(folder)
    if free < needs + MARGIN:
        size = studio_remove._size
        raise Trouble(f"There is not enough room on the disk for {for_what}. It takes up to {size(needs)}, {size(MARGIN)} should stay free, "
                      f"and only {size(free)} are free in {folder}.")


def _still_there(place: Place, kind: str, key: str) -> bool:
    """Is it still in the Studio as it always was?"""
    games, chats = studio_remove.going(place.projects)
    if kind == "chat":
        return key not in chats and (place.chats / f"{key}.json").is_file()
    with studio_remove._Seen(place) as seen:
        row = seen.projects.get(key)
        return key not in games and (row is not None or bool(seen.chats_of(key)))


def _packed_file(note: dict) -> Path | None:
    """What this job wrote, wherever it lies now. A file that somebody else put under the same name is not it."""
    part, final = Path(note["part"]), Path(note["final"])
    if os.path.lexists(part):
        return part
    with contextlib.suppress(OSError):
        if note["step"] != "packing" and final.stat().st_size == note["bytes"]:
            return final
    return None


def _give_name(place: Place, note: dict, work: Job) -> Path:
    """From .zip.part to .zip. When another file has that name by now, it gets the next free one."""
    part, final = Path(note["part"]), Path(note["final"])
    if os.path.lexists(part):
        if os.path.lexists(final):
            final = _free_name(final.parent, note["name"], note["key"])
            note.update(final=str(final), file=final.name)
            _write_note(place, note)
            work.file = final.name
        studio_remove._patiently(lambda: os.rename(part, final))
    return final


def _take_away(place: Place, note: dict) -> None:
    """The archive file that is not needed, and the note. Only called while the game is still in the Studio."""
    path = _packed_file(note)
    if path:
        studio_remove._patiently(path.unlink)
    _drop_note(place, note)


def _what_changed(place: Place, about: dict, item: dict, aside: Path | None = None) -> str:
    """Compare the game with what was packed. "" when it is the same to the last file. ``aside``: where its folder is now."""
    if [chat["id"] for chat in item["chats"]] != about["chats"]:
        return "There is another chat for it now."
    if (os.path.basename(item["folder"]) if item["folder"] else None) != about["folder"]:
        return "Its folder is another one now."
    item = {**item, "folder": str(aside)} if aside else item
    was = {file["at"]: (file["bytes"], file["changed"]) for file in about["files"] if file["at"] != ROWS}
    now: dict[str, Any] = {}
    for file in _belongs(place, item)["files"]:
        try:
            now[file.at] = parcel.state(file.path)
        except FileNotFoundError:
            now[file.at] = None
    other = next((at for at in sorted({*was, *now}) if was.get(at) != now.get(at)), None)
    if other:
        return f"{parcel._plain(other)} changed while it was packed."
    rows = next(file["sha256"] for file in about["files"] if file["at"] == ROWS)
    return "" if hashlib.sha256(_rows(place, item)).hexdigest() == rows else "DEX changed something about it while it was packed."


def _take_out(place: Place, note: dict, work: Job) -> dict:
    """The file is checked. Give it its name and take the game out of the Studio, if it is still what was packed."""
    kind, key = note["of"], note["key"]
    work.can_stop = False
    work.say("Taking it out of Your games", 99)
    with parcel.opened(_packed_file(note) or Path(note["final"])) as (_zip, about):
        pass
    why = ""
    for attempt in range(TAKE_OUT_TRIES):
        if attempt:
            time.sleep(TAKE_OUT_WAIT)
        try:
            plan, item = _plan(place, kind, key)
            why = _what_changed(place, about, item)
            if why:
                break
            _give_name(place, note, work)

            def still(aside: Path | None) -> str:
                """Once more, now that nobody can write into it: a change of the last moment would be gone for good."""
                try:
                    return _what_changed(place, about, item, aside)
                except (Trouble, OSError, sqlite3.Error) as exc:
                    return _in_words(exc)
            done = studio_remove.remove([key] if kind == "game" else [], [key] if kind == "chat" else [], place, confirm=plan["confirm"], still=still)
        except (Trouble, OSError, sqlite3.Error) as exc:
            why = _in_words(exc)
            continue
        ended = [entry for entry in done["items"] if entry["id"] == key][-1]
        if ended["state"] != "kept":
            return _archived(place, note, about, ended["why"], work)
        why = ended["why"]
    if not _still_there(place, kind, key):      # it is out already, or half out: then this file is all there is
        return _archived(place, note, about, why, work)
    _take_away(place, note)
    raise Trouble(why)


def _archived(place: Place, note: dict, about: dict, left: str, work: Job) -> dict:
    final = _give_name(place, note, work)
    _drop_note(place, note)
    size = final.stat().st_size
    return {"file": final.name, "folder": str(final.parent), "bytes": size, "size_before": about["size_before"],
            "left_out": about["left_out"], "left_out_means": about["left_out_means"], "links": len(about["links"]), "left": left}


def _finish_archive(place: Place, note: dict, work: Job) -> dict:
    """DEX ended in the middle of it."""
    path = _packed_file(note)
    if note["step"] == "packing":
        _take_away(place, note)
        raise Stopped()
    # Nobody knows how long ago that was. As long as nothing is deleted yet, all of it is looked at again.
    studio_remove.take_back(note["of"], note["key"], place)
    there = _still_there(place, note["of"], note["key"])
    if not path or path.stat().st_size != note["bytes"]:
        if there:
            _take_away(place, note)
            raise Trouble("The packed file is gone.")
        _drop_note(place, note)
        raise Trouble(f"The packed file is not there: {note['final']}")
    if there:
        # It was right before the break. A power cut can still leave zeros behind, and the game is not touched yet.
        try:
            with parcel.opened(path) as (_zip, about):
                total = sum(int(item["bytes"]) for item in about["files"])
            parcel.check(path, work.pace(total, ["Checking the file"]))
        except Trouble:
            _take_away(place, note)
            raise
        return _take_out(place, note, work)
    with parcel.opened(path) as (_zip, about):
        pass
    _give_name(place, note, work)
    left = ""
    try:        # goes on where taking it out was broken off, and only then the note goes
        done = studio_remove.remove((), (), place)
        left = next((entry["why"] for entry in done["items"] if entry["state"] != "removed" and entry["name"] == note["name"]), "")
    except Trouble as exc:
        left = str(exc)
    return _archived(place, note, about, left, work)


# ---------------------------------------------------------------------------
# The list
# ---------------------------------------------------------------------------

_known: dict[str, tuple[tuple, dict]] = {}


def _facts(path: Path) -> dict:
    """about.json without the long list of files. It is read once and remembered as long as the file stays the same."""
    info = os.stat(path, follow_symlinks=False)
    mark = (info.st_size, info.st_mtime_ns)
    known = _known.get(str(path))
    if not known or known[0] != mark:
        with parcel.opened(path) as (_zip, about):
            known = _known[str(path)] = (mark, {key: value for key, value in about.items() if key != "files"})
    return known[1]


def _entry(path: Path, facts: dict) -> dict:
    return {"file": path.name, "kind": facts["kind"], "id": facts["id"], "name": facts["name"], "engine": facts.get("engine") or "",
            "archived_at": facts["archived_at"], "changed_at": facts.get("changed_at"), "bytes": path.stat().st_size,
            "size_before": facts.get("size_before") or 0, "chats": len(facts["chats"]), "messages": facts.get("messages") or 0,
            "cover": f"{API}/files/{quote(path.name, safe='')}/cover" if facts.get("cover") else None, "left_out_means": facts.get("left_out_means") or "",
            "own_files": bool(facts.get("folder"))}


def listing() -> dict:
    """Everything in the archive folder. What is damaged or not from DEX is named, and left alone."""
    folder, files, others = root(), [], []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        names = []
    going_on = {os.path.basename(str(note.get("part"))) for note in _notes(here())}
    for name in names:
        path = folder / name
        if name in going_on or name.lower() in ("desktop.ini", "thumbs.db"):
            continue
        try:
            if not name.lower().endswith(".zip"):
                raise NotOurs("An archive job was not finished." if name.endswith(".zip.part") else "DEX did not make this file.")
            files.append(_entry(path, _facts(path)))
        except (Trouble, OSError) as exc:
            with contextlib.suppress(OSError):
                others.append({"file": name, "bytes": path.lstat().st_size, "why": str(exc) if isinstance(exc, Trouble) else _outside_trouble(exc)})
    files.sort(key=lambda item: item["archived_at"], reverse=True)
    return {"folder": str(folder), "free": _free(folder), "bytes": sum(item["bytes"] for item in files), "files": files, "others": others}


def _file(name: str) -> Path:
    """The path of a file in the archive folder. Nothing else can be named."""
    name = str(name or "")
    path = root() / name
    if not parcel.safe(name) or "/" in name or not name.lower().endswith(".zip") or not os.path.lexists(path):
        raise Missing("I can't find that file in the archive any more. Open the list again.")
    return path


def details(name: str, place: Place | None = None) -> dict:
    """One file, with what was left out and whether its name is free in DEX."""
    path = _file(name)
    facts = _facts(path)
    return {**_entry(path, facts), "left_out": facts.get("left_out") or [], "links": facts.get("links") or [], "notes": facts.get("notes") or [],
            "rows": facts.get("rows") or {}, "made_at": facts.get("made_at"), "dex": facts.get("dex"), "taken": _taken(place or here(), facts)}


def cover(name: str) -> bytes:
    picture = _facts(_file(name)).get("cover")
    if not picture:
        raise Missing("There is no picture of this one.")
    return base64.b64decode(picture["data"])


def check(name: str, place: Place | None = None) -> dict:
    """Read a file completely, in the background, and compare every checksum."""
    return _start(check_job(name, place))


def check_job(name: str, place: Place | None = None) -> Job:
    path = _file(name)
    return Job("check", _facts(path)["name"], _check, place or here(), file=path.name)


def _check(work: Job) -> dict:
    path = _file(work.file)
    with parcel.opened(path) as (_zip, about):
        total = sum(int(item["bytes"]) for item in about["files"])
    about = parcel.check(path, work.pace(total, ["Checking the file"]))
    return {"file": path.name, "files": len(about["files"]), "bytes": total}


# ---------------------------------------------------------------------------
# Deleting a file for good
# ---------------------------------------------------------------------------

def shown(name: str) -> dict:
    """What would be deleted. ``confirm`` stands for exactly this file as it is now."""
    path = _file(name)
    facts, info = _facts(path), path.stat()
    exactly = json.dumps([str(path), info.st_size, info.st_mtime_ns, facts["id"], facts["archived_at"]])
    return {**_entry(path, facts), "confirm": hmac.new(_SECRET, exactly.encode(), hashlib.sha256).hexdigest()}


def delete(name: str, confirm: str) -> dict:
    path = _file(name)
    with _guard:
        if any(item.open and item.file == path.name for item in _jobs):
            raise Trouble("DEX is just working with this file. Try again when that is done.")
        now = shown(name)
        if not hmac.compare_digest(confirm.encode(), now["confirm"].encode()):
            raise Changed(now)
        _unlink(path)
    _known.pop(str(path), None)
    return {"file": path.name, "name": now["name"], "bytes": now["bytes"]}


def _unlink(path: Path) -> None:
    try:
        if os.name == "nt":
            os.chmod(path, stat.S_IWRITE)
        studio_remove._patiently(path.unlink)
    except OSError as exc:
        raise Trouble(f"{path.name} could not be deleted, because a program has it open. Close it, then try again."
                      if isinstance(exc, PermissionError) else _outside_trouble(exc)) from exc


# ---------------------------------------------------------------------------
# Bringing back
# ---------------------------------------------------------------------------

def bring_back(name: str, new_name: str | None = None, then_delete: bool = False, place: Place | None = None) -> dict:
    """Bring it back in the background. When its place is taken and there is no new name, nothing begins and ``taken`` says why."""
    place = place or here()
    work = bring_back_job(name, new_name, then_delete, place)
    about = _facts(_file(name))
    games, chats = studio_remove.going(place.projects)
    leaving = about["id"] in games or bool({*about["chats"]} & chats)       # the job finishes that first
    taken = None if new_name or leaving else _taken(place, about)
    return {"taken": taken, "job": None if taken else _start(work)}


def bring_back_job(name: str, new_name: str | None = None, then_delete: bool = False, place: Place | None = None) -> Job:
    path = _file(name)
    facts = _facts(path)
    new_name = re.sub(r"\s+", " ", new_name or "").strip()
    if len(new_name) > LONGEST_NAME or new_name and not re.search(r"\w", new_name):
        raise Trouble(f"Please give it a name with letters in it, of {LONGEST_NAME} characters at most.")
    if new_name and new_name.casefold() in _names(place or here()):
        raise Trouble(f'There is a game called "{new_name}" already. Please choose another name.')
    return Job("bring-back", new_name or facts["name"], lambda work: _bring_back(work, new_name, then_delete), place or here(), file=path.name)


def _as_before(old: Any, now: Path) -> str:
    """How a place is written from now on: as before when it is the same one, for Windows knows
    a folder by several names (C:\\Users\\ADMINI~1 is C:\\Users\\Somebody)."""
    old = str(old or "")
    return old if old and studio_remove._same(os.path.realpath(old), os.path.realpath(now)) else str(now)


def _names(place: Place) -> dict[str, str]:
    with studio_remove._Seen(place) as seen:
        return {str(row["name"]).casefold(): project_id for project_id, row in seen.projects.items()}


def _taken(place: Place, about: dict) -> dict | None:
    """Who has its name, its folder or its chats now, and a name that is free."""
    names = _names(place)
    with studio_remove._Seen(place) as seen:
        row, chats = seen.projects.get(about["id"]) if about["kind"] == "game" else None, set(seen.chats)
        games, going = studio_remove.going(place.projects)
    why = ""
    if row and row.get("created_at") == about.get("made_at"):
        why = "This game is in Your games already."
    elif row or about["kind"] == "game" and about["name"].casefold() in names:
        why = f'There is another game called "{(row or about)["name"]}" in Your games now.'
    elif about["id"] in games or {*about["chats"]} & going:
        why = "DEX is not done yet with taking the old one out of Your games. Maybe a program still has a file of it open."
    elif about.get("folder") and os.path.lexists(place.projects / about["folder"]):
        why = "Another game has its folder now."
    elif {*about["chats"]} & chats or any(os.path.lexists(place.chats / chat) for chat in about["chats"]):
        why = "Its chat is in Your games already."
    if not why:
        return None
    base = re.sub(r" \d+$", "", about["name"]) or about["name"]
    free = (f"{base[:LONGEST_NAME - len(str(number)) - 1].rstrip()} {number}" for number in range(2, 10_000))
    return {"why": why, "suggestion": next(name for name in free if name.casefold() not in names)}


class _Anew:
    """Says a game, its chats and its folders anew, wherever they are named: in rows, chats and files of the game."""

    KEYS = "(?:project_id|projectId|source_project_id)"

    def __init__(self, game: tuple[str, str], words: dict[str, str], folders: list[tuple[str, str]]):
        self.game, self.words, self.rules = game, words, []
        for old, new in sorted(folders, key=lambda pair: -len(pair[0])):
            parts = [part for part in re.split(r"[\\/]+", old) if part]
            if len(parts) > 1 and not _same(old, new):
                pattern = r"([\\/]+)".join([f"(?:{re.escape(part)}|{re.escape(json.dumps(part)[1:-1])})" for part in parts][:2])
                pattern += "".join(rf"[\\/]+(?:{re.escape(part)}|{re.escape(json.dumps(part)[1:-1])})" for part in parts[2:])
                self.rules.append((re.compile(rf"(?<![\w.-]){pattern}(?![\w.-])", re.IGNORECASE), self._folder(new)))
        self.names = [(re.compile(rf"(?<![\w-]){re.escape(old)}(?![\w-])"), lambda _found, new=new: new) for old, new in words.items()]
        self.rules += self.names
        old, new = game
        if old != new:
            for before, after in ((r'(?:^|[\\/"\'\s])projects[\\/]+', r"(?![\w.-])"), (rf'"{self.KEYS}"\s*:\s*"', '(?=")'),
                                  (r'"type"\s*:\s*"blueprint"\s*,\s*"id"\s*:\s*"', '(?=")'), (r"(?<![\w-])(?:REL|RPT)-", r"(?=-\d)"),
                                  (r"\bDEX_GAME_ID=", r"(?![\w-])")):     # the folder of the player goes by it (game_face.py)
                self.rules.append((re.compile(f"({before}){re.escape(old)}{after}"), lambda found: found.group(1) + new))

    @staticmethod
    def _folder(new: str) -> Callable[[re.Match], str]:
        """With the strokes it had: "/", one "\\", or as many as there are in a text inside of a text."""
        return lambda found: (new.replace("\\", "/") if "/" in found.group(1) else new.replace("\\", found.group(1)))

    @property
    def nothing(self) -> bool:
        return not self.rules

    def text(self, value: str) -> str:
        return self._written(value, self.rules)

    def name(self, value: str) -> str:
        """Of a file or a folder: DEX finds an audit by the file that is called like it."""
        return self._written(value, self.names)

    @staticmethod
    def _written(value: str, rules: list) -> str:
        for pattern, write in rules:
            value = pattern.sub(write, value)
        return value


def _bring_back(work: Job, new_name: str, then_delete: bool) -> dict:
    place, path = work.place, _file(work.file)
    work.say("Looking at the file", 0)
    with parcel.opened(path) as (archive_zip, about):
        needs = sum(item["bytes"] for item, _info in parcel.contents(archive_zip, about))
    taken = None if new_name else _taken(place, about)
    if taken:
        raise Trouble(taken["why"])
    _room(place.projects, needs, "this game")
    rows = parcel.rows_of(path)
    token = secrets.token_hex(4)
    aside, aside_chats = place.projects / f".archive-{token}", place.chats / f".archive-{token}"
    note = {"id": token, "at": utcnow(), "kind": "bring-back", "step": "unpacking", "name": new_name or about["name"], "db": str(place.db),
            "file": path.name, "from": str(path), "aside": [str(aside), str(aside_chats)], "game": None, "moves": [], "then_delete": then_delete,
            "notes": []}
    _write_note(place, note)
    try:
        aside.mkdir()
        aside_chats.mkdir()
        phase = ["Unpacking"]
        pace = work.pace(2 * needs, phase)
        done = parcel.unpack(path, {"game": str(aside), "chats": str(aside_chats)}.get, pace, keep=then_delete)
        phase[0] = "Checking the files"
        parcel.compare(done, pace)
        _put_in(work, note, about, rows, new_name, done, aside, aside_chats)
    except Exception:
        work.left = _undo(place, note)
        raise
    return _brought_back(place, note, about)


def _put_in(work: Job, note: dict, about: dict, rows: dict, new_name: str, done: list, aside: Path, aside_chats: Path) -> None:
    """Rows, chats and folders together: the rows count only when everything lies in its place."""
    import blueprint
    import database
    import guided_create

    place, notes = work.place, []
    game = about["id"]
    if about["kind"] == "game" and not blueprint.PROJECT_ID_RE.fullmatch(game):
        raise Damaged("This file is damaged: the name of the game in it can't be.")
    database.init_game_tables(place.db)
    if new_name and about["kind"] == "game":
        game = blueprint.BlueprintStore(place.projects, place.db)._unique_project_id(blueprint._slugify(new_name))
    chats = {chat: guided_create._new_session_id() if new_name and any(
        os.path.lexists(place.chats / name) for name in (chat, f"{chat}.json")) else chat for chat in about["chats"]}
    home = place.projects / (game if game != about["id"] else about["folder"] or game)
    old = about.get("places") or {}
    written = _as_before(old.get("folder"), home)
    with contextlib.closing(database.get_conn(place.db)) as conn:
        wanted = _wanted(conn, rows, about, notes)
        words = {old_id: new for old_id, new in {**chats, **_own_ids(conn, wanted, about["id"], game)}.items() if old_id != new}
        anew = _Anew((about["id"], game), words, [
            *([(str(old.get("folder") or ""), written)] if about["folder"] else []),
            *((str(old.get(key) or ""), _as_before(old.get(key), now))
              for key, now in (("db", place.db), ("projects", place.projects), ("chats", place.chats)))])
        if not anew.nothing:
            _rewrite(done, anew, wanted, work, keep=note["then_delete"])
            _rename_inside(aside, anew)
        for chat in about["chats"]:
            _rename_chat(aside_chats / f"{chat}.json", new_name)
        work.say("Putting it into Your games", 99)
        moves = [(aside, home)] if about["folder"] else []
        moves += [(aside_chats / chat, place.chats / new) for chat, new in chats.items() if (aside_chats / chat).is_dir()]
        moves += [(aside_chats / f"{chat}.json", place.chats / f"{new}.json") for chat, new in chats.items()]
        for _from, to in moves:
            if os.path.lexists(to):
                raise Trouble(f"{to} is in use now.")
        with _guard:
            if work.stop_asked:
                raise Stopped("Stopped.")
            work.can_stop = False
        note.update(step="placing", game=game if wanted.get("game_projects") else None, moves=[[str(a), str(b)] for a, b in moves], notes=notes,
                    result={"game": game if about["kind"] == "game" else None, "chats": list(chats.values()), "name": new_name or about["name"]})
        _write_note(work.place, note)
        conn.execute("PRAGMA busy_timeout=20000")
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            for table, entries in sorted(wanted.items(), key=lambda pair: pair[0] != "game_projects"):
                for entry in entries:
                    values = {key: anew.text(value) if isinstance(value, str) else value for key, value in entry.items()}
                    values["id" if table == "game_projects" else "project_id"] = game
                    if table == "game_projects":
                        values["name"] = new_name or values["name"]
                        values["directory"] = written if about["folder"] else values["directory"]
                    names = ", ".join(f'"{key}"' for key in values)
                    conn.execute(f'INSERT INTO "{table}" ({names}) VALUES ({", ".join("?" * len(values))})', list(values.values()))
            for start, to in moves:
                studio_remove._patiently(lambda start=start, to=to: os.rename(_long(start), _long(to)))


def _wanted(conn: sqlite3.Connection, rows: dict, about: dict, notes: list[str]) -> dict[str, list[dict]]:
    """The rows as they can go into this database. Only rows of this game, only into tables that know games."""
    tables = {row[0]: [column[1] for column in conn.execute(f'PRAGMA table_info("{row[0]}")')]
              for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
    allowed = {"game_projects", *studio_remove._its_tables({table: set(columns) for table, columns in tables.items()})}
    wanted: dict[str, list[dict]] = {}
    lost = 0
    for table, entries in (rows.get("tables") or {}).items():
        key = "id" if table == "game_projects" else "project_id"
        if about["kind"] != "game" or table in tables and table not in allowed or any(entry.get(key) != about["id"] for entry in entries):
            raise Damaged("I won't unpack this file: it wants to change things that don't belong to this game.")
        if table not in tables:
            lost += len(entries)
            continue
        keys = [column for column in conn.execute(f'PRAGMA table_info("{table}")') if column[5]]
        own = [column[1] for column in keys if column[2].upper() == "INTEGER"]
        own = own if len(keys) == 1 else []      # a number that the database gives by itself
        lost += sum(any(value is not None and name not in tables[table] for name, value in entry.items()) for entry in entries)
        wanted[table] = [{name: base64.b64decode(value["$bytes"]) if isinstance(value, dict) else value
                          for name, value in entry.items() if name in tables[table] and name not in own} for entry in entries]
    if len(wanted.get("game_projects") or []) != bool(wanted):
        raise Damaged("This file is damaged: the rows in it don't belong to one game.")
    if lost:
        notes.append(f"{studio_remove._count(lost, 'old note', 'old notes')} of films or builds could not be taken over completely, because "
                     "this DEX doesn't keep such notes.")
    return wanted


def _own_ids(conn: sqlite3.Connection, wanted: dict[str, list[dict]], old: str, game: str) -> dict[str, str]:
    """Rows with a name of their own that another row has now, because this game is in DEX a second time. And those whose
    name has the id of the game in it: DEX would give the same name to a row of the next game with that id."""
    new = {}
    for table, entries in wanted.items():
        keys = [column[1] for column in conn.execute(f'PRAGMA table_info("{table}")') if column[5]]
        if table == "game_projects" or len(keys) != 1 or keys[0] == "project_id":
            continue
        for entry in entries:
            value = entry.get(keys[0])
            if not isinstance(value, str):
                continue
            other = re.sub(rf"(?<![A-Za-z0-9]){re.escape(old)}(?![A-Za-z0-9])", lambda _found: game, value)
            if conn.execute(f'SELECT 1 FROM "{table}" WHERE "{keys[0]}" = ?', (other,)).fetchone():
                other = f"{other}-{secrets.token_hex(3)}"
            if other != value:
                new[value] = other
    return new


def _rewrite(done: list[tuple[dict, str]], anew: _Anew, wanted: dict[str, list[dict]], work: Job, *, keep: bool) -> None:
    """The files in which DEX itself writes down names and places. Only those that name an old one are touched. ``keep`` as in
    ``unpack``: wait for the disk after every file, because the archive file goes afterwards."""
    import blueprint

    files = [(item, target) for item, target in done if item["at"].lower().endswith(NAMED_IN) and item["bytes"] <= 64 << 20]
    files.sort(key=lambda pair: not pair[0]["at"].startswith("game/revisions/"))    # these have a checksum, which others name
    work.say("Writing the new names", 99)
    pace = Pace(stopped=lambda: work.stop_asked)
    for item, target in files:
        pace.piece(item["bytes"])
        try:
            with open(target, encoding="utf-8", newline="") as handle:
                before = handle.read()
        except (OSError, UnicodeDecodeError):
            continue
        after = anew.text(before)
        if after == before:
            continue
        if item["at"].startswith("game/revisions/"):
            with contextlib.suppress(ValueError):
                old, new = (blueprint._canonical_hash(json.loads(text)) for text in (before, after))
                for row in wanted.get("blueprint_revisions") or []:
                    if row.get("sha256") == old:
                        anew.rules.append((re.compile(old), lambda _found, new=new: new))
        os.chmod(target, stat.S_IWRITE)
        with open(target, "w", encoding="utf-8", newline="") as handle:
            handle.write(after)
            if keep:
                handle.flush()
                os.fsync(handle.fileno())
        parcel.set_date(target, item["changed"])
        if item.get("read_only"):
            os.chmod(target, stat.S_IREAD)


def _rename_inside(folder: Path, anew: _Anew) -> None:
    """Files and folders of the game that are called like something that has another name now."""
    if not anew.names:
        return
    for place, folders, files in os.walk(_long(folder), topdown=False):
        other = [(name, new) for name in [*folders, *files] if (new := anew.name(name)) != name]
        if other:
            changed = os.stat(place).st_mtime_ns
            for name, new in other:
                os.rename(place + os.sep + name, place + os.sep + new)
            parcel.set_date(place, changed)


def _rename_chat(path: Path, new_name: str) -> None:
    """The chat carries the name of its game too."""
    session = worker.read(path) if new_name else None
    if not session:
        return
    for owner in ((session.get("template") or {}).get("idea"), session.get("draft")):
        if isinstance(owner, dict) and owner.get("name"):
            owner["name"] = new_name
    changed = path.stat().st_mtime_ns
    safe_write.text(path, json.dumps(session, indent=2) + "\n")
    parcel.set_date(str(path), changed)


def _brought_back(place: Place, note: dict, about: dict) -> dict:
    """It is in the Studio again. What is left is tidying up."""
    notes = [*(note.get("notes") or []), *([about["left_out_means"]] if about.get("left_out_means") else [])]
    if about.get("links"):
        notes.append(f"{studio_remove._count(len(about['links']), 'link', 'links')} to other places could not be brought back: "
                     + ", ".join(f"{link['at']} to {link['to']}" for link in about["links"][:5]))
    deleted = False
    for folder in note["aside"]:
        studio_remove._delete(Path(folder)) if os.path.lexists(folder) else None
    if note["then_delete"] and (note.get("notes") or about.get("links")):
        notes.append("The file stays in the archive, because not everything in it could be brought back.")
    elif note["then_delete"]:
        try:
            _unlink(Path(note.get("from") or root() / note["file"]))
            deleted = True
        except Trouble as exc:
            notes.append(str(exc))
    _drop_note(place, note)
    return {**note["result"], "notes": notes, "file": note["file"], "file_deleted": deleted}


def _undo(place: Place, note: dict) -> str:
    """Take away what lies in place already, and what was unpacked. The archive file still has all of it; when it has not,
    nothing is deleted. Returns what is to be said when something had to stay."""
    try:
        for start, to in reversed(note["moves"]):
            if os.path.lexists(to) and not os.path.lexists(start) and os.path.isdir(os.path.dirname(start)):
                studio_remove._patiently(lambda start=start, to=to: os.rename(_long(to), _long(start)))
    except OSError:
        _log.exception("%s could not be taken back; the next start of DEX tries again", note["name"])
        return "The file is still in the archive. A part of the game lies in the folder of all games already, and DEX puts that right with the next start."
    there = [folder for folder in note["aside"] if os.path.lexists(folder)]
    if there and not Path(note.get("from") or root() / note["file"]).is_file():
        return f"The file is not in the archive any more, so I keep what was unpacked from it: {' and '.join(there)}"
    if not [thing for folder in there for thing in studio_remove._delete(Path(folder))]:
        _drop_note(place, note)
    return ""


def _finish_bring_back(place: Place, note: dict, work: Job) -> dict:
    """DEX ended in the middle of it. It is in the Studio when its row is there; for a chat alone, when the chat lies in place."""
    placed = note["step"] == "placing" and all(os.path.lexists(to) and not os.path.lexists(start) for start, to in note["moves"])
    if placed and note["game"]:
        with studio_remove._Seen(place) as seen:
            placed = note["game"] in seen.projects
    if not placed:
        work.left = _undo(place, note)
        raise Stopped()
    try:
        about = _facts(root() / note["file"])
    except (Trouble, OSError):
        about, note["then_delete"] = {}, False
    return _brought_back(place, note, about)


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------

def _print_list() -> None:
    found, size = listing(), studio_remove._size
    print(f"\n{studio_remove._count(len(found['files']), 'game', 'games')} in the archive, {size(found['bytes'])}")
    for item in found["files"]:
        print(f"  {item['archived_at'][:10]}  {size(item['bytes']):>9} (was {size(item['size_before'])})  {item['name']}\n{'':<14}{item['file']}")
    for item in found["others"]:
        print(f"  left alone: {item['file']} ({item['why']})")


def _options(argv: Iterable[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="The archive of the DEX Studio: games put away as zip files.")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--list", action="store_true", help="everything in the archive")
    what.add_argument("--archive", metavar="ID", help="put a game (starfall) or a chat without a game (GDL-...) into the archive")
    what.add_argument("--bring-back", metavar="FILE", help="bring it back into the Studio; the file stays")
    what.add_argument("--check", metavar="FILE", help="read a file completely and compare every checksum")
    parser.add_argument("--name", help="with --bring-back: under this new name")
    parser.add_argument("--db", help="the database; else DEX_DB_PATH or the usual one")
    parser.add_argument("--projects", help="the folder of all games; else DEX_PROJECTS_ROOT or the usual one")
    parser.add_argument("--chats", help="the folder of all chats; else the usual one, db/guided")
    parser.add_argument("--folder", help="the archive folder; else DEX_ARCHIVE_ROOT or the usual one")
    return parser.parse_args(list(argv))


def main(argv: Iterable[str]) -> int:
    options = _options(argv)
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(errors="replace")
    try:
        place = studio_remove._place_from(options)
        usual = place == Place(config.DB_DIR / "dex.db", config.DEX_DIR / "projects", config.DB_DIR / "guided")
        if not usual and not options.folder and not os.environ.get("DEX_ARCHIVE_ROOT"):
            raise Trouble("This is not the usual DEX, so name its archive folder too: --folder")
        config.ARCHIVE_ROOT = Path(options.folder).absolute() if options.folder else root()
        print(f"Database: {place.db}\nGames:    {place.projects}\nArchive:  {root()}")
        if options.list:
            _print_list()
            return 0
        import guided_create
        import studio_chat

        studio_chat.configure(guided_create.GuidedStore(place.chats))
        if options.archive:
            work = archive_job("chat" if CHAT_ID.match(options.archive) else "game", options.archive, place)
        elif options.check:
            work = check_job(Path(options.check).name, place)
        else:
            work = bring_back_job(Path(options.bring_back).name, options.name, False, place)
        work.told = lambda text: print(text, flush=True)
        run(work)
    except Trouble as exc:
        print(f"{exc}", file=sys.stderr)
        return 2
    if work.state != "done":
        print(work.why, file=sys.stderr)
        return 1
    for line in (work.result.get("file"), work.result.get("name"), work.result.get("left_out_means"), work.result.get("left"),
                 *(work.result.get("notes") or [])):
        if line:
            print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
