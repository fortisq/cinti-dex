"""Remove games and chats for good: say what would go, and do it.

``look`` only reads. ``remove`` keeps an order in which a break at any point leaves nothing half visible: first a note in the
folder of all games (from then on no list shows the game), then the game's folder is renamed there, then its rows go in one
transaction, then its chats, and last the renamed folder is deleted and the note with it. Whoever calls ``remove`` next
finishes what an earlier call could not.

What was paid stays in the books (``spend_ledger``), and so do templates.

    python studio_remove.py --list
    python studio_remove.py --look starfall GDL-20261204-184135-1bbd3f
    python studio_remove.py --remove starfall GDL-20261204-184135-1bbd3f --yes
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

import autobuild_worker as worker
import config
import safe_write
from dex_util import utcnow

KEEP = ("spend_ledger", "templates", "template_versions")   # of a removed game too
CHAT_ID = re.compile(r"^GDL-[A-Za-z0-9._-]*[A-Za-z0-9_-]\Z")     # Windows drops a dot at the end, and that is another chat
NOTE = re.compile(r"^\.removing-([0-9a-f]{8})\.json\Z")
PICTURES = (".png", ".jpg", ".jpeg", ".webp")
SHAPE = {"messages": list, "pictures": list, "brought": list, "template": dict, "draft": dict, "run": dict, "working": dict,
         "screen": dict, "project_id": str}     # of a chat; one very old or damaged chat must not block all others
LIST_SECONDS = 40.0         # for all the sizes of a list together
RENAME_SECONDS = 3.0        # somebody may just be reading a file of it
PATIENCE_SECONDS = 4.0      # the same while it is deleted, for one folder
BACK_SECONDS = 60.0         # for giving a folder its name back, when the game stays after all
_SECRET = secrets.token_bytes(16)   # nobody can work out a "yes" without having been shown the question


class Trouble(RuntimeError):
    """It cannot be done now; the text is for the person."""


class Changed(Trouble):
    """What would go is not what was shown any more; ``plan`` is how it is now."""

    def __init__(self, plan: dict):
        super().__init__("Something in it changed in the meantime, so nothing was deleted yet. Please look at it again.")
        self.plan = plan


@dataclass(frozen=True)
class Place:
    """Which DEX: its database, the folder of all games, the folder of all chats."""
    db: Path
    projects: Path
    chats: Path


def here() -> Place:
    import studio_chat

    return Place(Path(config.DB_PATH), Path(config.PROJECTS_ROOT), Path(studio_chat.get_store().root))


# ---------------------------------------------------------------------------
# Folders and links
# ---------------------------------------------------------------------------

def _long(path: str | Path) -> str:
    """Windows reads names of more than 260 characters only in this form; a cargo or Unity folder has them."""
    path = os.path.abspath(path)
    if os.name != "nt" or path.startswith("\\\\?\\"):
        return path
    return "\\\\?\\UNC\\" + path[2:] if path.startswith("\\\\") else "\\\\?\\" + path


def _short(path: str) -> str:
    return path.replace("\\\\?\\UNC\\", "\\\\", 1).replace("\\\\?\\", "", 1)


def _is_link(info: os.stat_result) -> bool:
    """A symbolic link, a junction or a mounted disk: everything that only stands for another place."""
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_reparse_tag", 0) & 0x20000000)


def _same(one: str | Path, other: str | Path) -> bool:
    return os.path.normcase(one) == os.path.normcase(other)


def _inside(path: str | Path, folder: str | Path) -> bool:
    """Strictly inside, for two real paths."""
    return os.path.normcase(path).startswith(os.path.normcase(folder).rstrip("\\/") + os.sep)


def _real(said: Any) -> str:
    """The real path of a folder as a row names it, "" when it names none."""
    said = _short(str(said or "").strip())
    return os.path.realpath(said) if said and "\0" not in said else ""


def _same_place(one: str | Path, other: str | Path) -> bool:
    """The same folder, also when one is written with the network name of this PC or another drive letter."""
    if _same(one, other):
        return True
    if _same(os.path.splitdrive(one)[0], os.path.splitdrive(other)[0]):
        return False
    try:
        return os.path.samefile(_long(one), _long(other))
    except (OSError, ValueError):
        return False


def _holds(folder: str | Path, path: str | Path) -> bool:
    """``path`` lies in ``folder``, however the two are written."""
    return bool(path) and (_inside(path, folder) or any(_same_place(parent, folder) for parent in Path(path).parents))


def _measure(folder: str | Path, until: float | None = None) -> dict:
    """Size, files and films of a folder. Links count for nothing. ``whole`` is False when time ran out."""
    size = {"bytes": 0, "files": 0, "films": 0, "packed": 0, "whole": True}
    start = _long(folder)
    waiting = [start]
    while waiting:
        if until is not None and time.monotonic() >= until:
            size["whole"] = False
            break
        try:
            with os.scandir(waiting.pop()) as entries:
                for entry in entries:
                    info = entry.stat(follow_symlinks=False)
                    if _is_link(info):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        waiting.append(entry.path)
                        continue
                    size["files"] += 1
                    size["bytes"] += info.st_size
                    if entry.name.endswith((".mp4", ".zip")):
                        parts = os.path.relpath(entry.path, start).split(os.sep)
                        size["films"] += (parts[:2] == ["autobuild", "files"] and entry.name.endswith(".mp4")
                                          or parts[0] == "cinematics" and parts[2:] == ["final.mp4"])
                        size["packed"] += parts == ["autobuild", "files", "game.zip"]
        except OSError:
            size["whole"] = False
    return size


def _held_open(folder: str) -> str:
    """The first file in it that a program has open, "" when none is found in a few seconds."""
    until, waiting = time.monotonic() + 5.0, [_long(folder)]
    while waiting and time.monotonic() < until:
        try:
            with os.scandir(waiting.pop()) as entries:
                for entry in entries:
                    info = entry.stat(follow_symlinks=False)
                    if _is_link(info):
                        continue
                    try:
                        os.rename(entry.path, entry.path)   # changes nothing, and is refused for what is open
                    except OSError as exc:
                        if getattr(exc, "winerror", 0) == 32:
                            return os.path.relpath(entry.path, _long(folder))
                    if stat.S_ISDIR(info.st_mode):
                        waiting.append(entry.path)
        except OSError:
            continue
    return ""


def _delete(folder: Path) -> list[tuple[str, OSError]]:
    """Delete a folder with all that is in it, links as links. Returns what would not go."""
    left: list[tuple[str, OSError]] = []
    patience = time.monotonic() + PATIENCE_SECONDS

    def again(action: Any, name: str, error: OSError) -> None:
        if isinstance(error, FileNotFoundError) or left and action is os.rmdir:
            return      # gone anyway, or only there because of what is left in it
        while action in (os.unlink, os.rmdir):
            try:
                if os.name == "nt":     # files in .git and cargo folders are read-only; of a link this is the link itself
                    os.chmod(name, stat.S_IWRITE, **({"follow_symlinks": False} if os.chmod in os.supports_follow_symlinks else {}))
                return action(name)
            except FileNotFoundError:
                return
            except OSError as exc:
                error = exc
            if action is os.rmdir:      # somebody put one more file into it: an open page of that chat does
                shutil.rmtree(name, ignore_errors=True)
                if not os.path.lexists(name):
                    return
            if time.monotonic() > patience:
                break
            time.sleep(0.2)
        left.append((name, error))

    if os.path.lexists(folder) and _is_link(os.lstat(folder)):
        again(os.unlink, _long(folder), OSError())      # what it stands for is not ours
    else:
        shutil.rmtree(_long(folder), onexc=again)
    return left


# ---------------------------------------------------------------------------
# Notes: what is on its way out
# ---------------------------------------------------------------------------

def _notes(projects: str | Path) -> list[dict]:
    """Every removal that was begun and is not finished."""
    try:
        names = [name for name in os.listdir(projects) if NOTE.match(name)]
    except OSError:
        return []
    notes = []
    for name in sorted(names):
        note = worker.read(Path(projects) / name)
        if not note or not isinstance(note.get("chats"), list) or not all(CHAT_ID.match(str(chat)) for chat in note["chats"]):
            note = {"name": name, "chats": [], "step": "unreadable", "why": f"DEX can't read its note {name}, so it leaves this alone."}
        notes.append({**note, "id": NOTE.match(name).group(1)})
    return notes


def going(projects: str | Path | None = None) -> tuple[set[str], set[str]]:
    """Games and chats that are being removed right now, or were when DEX broke off. No list shows them."""
    marked = [note for note in _notes(projects or config.PROJECTS_ROOT) if note.get("step") == "marked"]
    return ({note["project"] for note in marked if note.get("project")}, {chat for note in marked for chat in note["chats"]})


def unfinished(place: Place | None = None) -> list[dict]:
    """What an earlier removal could not finish, for the page and the command line."""
    place, notes = place or here(), _notes((place or here()).projects)
    busy = worker.FileLock(place.db.parent / "remove.lock")
    if notes and busy.path.exists():
        if not busy.acquire():
            return []       # somebody is at it right now
        busy.release()
    return [{"name": note.get("name"), "at": note.get("at"), "why": note.get("why") or "DEX broke off while it was deleting this.",
             "folder": str(_aside(place, note)) if os.path.lexists(_aside(place, note)) else None}
            for note in notes]


def _aside(place: Place, note: dict) -> Path:
    return place.projects / f".removing-{note['id']}"


def _write_note(place: Place, note: dict) -> None:
    path = place.projects / f".removing-{note['id']}.json"
    fresh = path.with_name(path.name + ".new")
    safe_write.text(fresh, json.dumps(note, ensure_ascii=False, indent=1) + "\n")
    os.replace(fresh, path)


def _drop_note(place: Place, note: dict) -> None:
    (place.projects / f".removing-{note['id']}.json").unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Looking: what is there, what would go, what is refused
# ---------------------------------------------------------------------------

def _count(number: int, one: str, many: str) -> str:
    return f"{number:,} {one if number == 1 else many}"


def _name_of(chat: dict | None) -> str:
    import studio_chat

    try:
        return "A chat that can't be read" if chat is None else studio_chat.chat_name(chat) or "An empty chat"
    except (AttributeError, TypeError):     # very old, or damaged
        return "A chat without a name"


def _plain(chat: dict | None) -> dict | None:
    """A chat without what the code of today could not read."""
    return chat and {key: [part for part in value if isinstance(part, dict)] if isinstance(value, list) else value
                     for key, value in chat.items() if isinstance(value, SHAPE.get(key, object))}


class _Seen:
    """One reading of the database and the chats. Never writes, and makes no database where there is none."""

    def __init__(self, place: Place):
        self.place = place
        if not place.db.is_file():
            raise Trouble(f"There is no database at {place.db}.")
        self.conn = sqlite3.connect(place.db.resolve().as_uri() + "?mode=ro", uri=True, timeout=20)
        self.conn.row_factory = sqlite3.Row
        self.tables = {row[0]: {column[1] for column in self.conn.execute(f'PRAGMA table_info("{row[0]}")')}
                       for row in self.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.projects = {row["id"]: {"name": row["id"], **row} for row in sorted(
            self.rows("game_projects", "SELECT * FROM game_projects"), key=lambda row: str(row.get("updated_at") or ""), reverse=True)}
        self.going = going(place.projects)
        self.chats = {path.stem: _plain(worker.read(path)) for path in sorted(place.chats.glob("GDL-*.json")) if CHAT_ID.match(path.stem)}

    def __enter__(self) -> "_Seen":
        return self

    def __exit__(self, *_error: Any) -> None:
        self.conn.close()

    def rows(self, table: str, query: str, *values: Any) -> list[dict]:
        """An old database may lack the table, or a column of it: ask for ``*`` and take what is there."""
        return [dict(row) for row in self.conn.execute(query, values)] if table in self.tables else []

    def its_rows(self, project_id: str) -> dict[str, int]:
        """Per table, how many rows belong to this game and go with it."""
        found = {table: self.conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE project_id = ?', (project_id,)).fetchone()[0]
                 for table in _its_tables(self.tables)}
        return {table: number for table, number in found.items() if number}

    def chats_of(self, project_id: str) -> dict[str, dict]:
        return {name: chat for name, chat in self.chats.items() if chat and chat.get("project_id") == project_id}

    def inner_first(self, project_ids: Iterable[str]) -> list[str]:
        """A game that lies inside the folder of another one has to go before that one."""
        def depth(project_id: str) -> int:
            return -len(_real(self.projects.get(project_id, {}).get("directory")))
        return sorted(dict.fromkeys(map(str, project_ids)), key=depth)

    # -- its folder ----------------------------------------------------------
    def folder(self, project_id: str, others: dict[str, dict]) -> tuple[str | None, str, str]:
        """(the folder that may be deleted, what is to be said about it, why the game has to stay)."""
        said = str(self.projects[project_id].get("directory") or "").strip()
        real, root = _real(said), os.path.realpath(self.place.projects)
        if not real or not os.path.isabs(_short(said)):
            return None, "DEX doesn't know its folder, so I delete no files.", ""
        said = os.path.normpath(_short(said))
        try:
            link = _is_link(os.lstat(_long(said)))
        except OSError as exc:
            # 123: no folder can have such a name.
            if _inside(real, root) and not (isinstance(exc, (FileNotFoundError, NotADirectoryError)) or getattr(exc, "winerror", 0) == 123):
                return None, "", f"DEX can't look into its folder now: {said} ({exc.strerror or exc}). Try again later."
            link = None
        if link:
            return None, f"{said} is only a link to {real}. I leave both alone.", ""
        if _same(real, root):
            return None, f"Its folder is the one of all games, {real}. I leave it alone.", ""
        if not _inside(real, root):
            return None, (f"Its folder can't be found: {said}" if link is None else
                          f"Its folder {real} lies outside the games of DEX. I leave it alone."), ""
        if link is None or not os.path.isdir(_long(real)):
            return None, f"Its folder is gone already: {said}", ""
        for other_id, other in others.items():
            theirs = "" if other_id == project_id else _real(other.get("directory"))
            if theirs and _same_place(theirs, real):
                return None, f'The folder stays, because the game "{other["name"]}" uses it too: {real}', ""
            if _holds(real, theirs):
                return None, "", f'The game "{other["name"]}" lies inside its folder. Remove that one first.'
            if theirs and _inside(theirs, root) and _inside(real, theirs):
                return None, f'The folder stays, because it is a part of the game "{other["name"]}": {real}', ""
        for own in (self.place.db, self.place.chats, config.DEX_DIR, config.TEMPLATES_ROOT, config.ASSETS_ROOT, config.SYSTEMS_ROOT):
            if _same_place(own := os.path.realpath(own), real) or _holds(real, own):
                return None, "", f"DEX keeps files of its own in this folder: {own}"
        return real, "", ""

    # -- why it has to stay --------------------------------------------------
    def at_work(self, project_id: str | None, chats: dict[str, dict | None]) -> str:
        """Why nobody may touch it now, "" when nothing works on it."""
        import studio_chat

        for name, chat in chats.items():
            folder, chat = self.place.chats / name / "autobuild", chat or {}
            record = worker.read(folder / "run.json") or {}
            status = (record.get("run") or chat.get("run") or {}).get("status")
            if (worker.alive(record.get("worker")) or status in worker.GOING or chat.get("order") or (folder / "next.json").exists()
                    or chat.get("stage") == "building" and status not in ("stopped", "failed", "done")):
                return "DEX is building this game, or goes on with it by itself. Open its chat and press Stop first."
            if studio_chat.is_at_work({**chat, "id": name}):
                return "DEX is just writing or drawing in its chat. Try again in a moment."
        if project_id is None:
            return ""
        for table, states in (("cinematic_jobs", ("queued", "running")), ("harness_queue_jobs", ("queued", "leased"))):
            if any(row.get("status") in states for row in self.rows(table, f"SELECT * FROM {table} WHERE project_id = ?", project_id)):
                return "A film or a build of this game is still waiting or running. Let it finish or cancel it first."
        project = Path(_real(self.projects.get(project_id, {}).get("directory")) or self.place.projects / project_id)
        built_in = str((worker.read(project / "autobuild" / "run.json") or {}).get("session_id") or "")
        if CHAT_ID.match(built_in) and worker.alive((worker.read(self.place.chats / built_in / "autobuild" / "run.json") or {}).get("worker")):
            return "DEX is building this game."
        if any(_still_locked(lock) for lock in project.glob("harness/runs/*/.worker.lock")):
            return "A build is still working in this game's folder. Let it finish first."
        return ""

    def needed_by(self, project_id: str, goes: str | None) -> str:
        """The template that would be of no use without this game, "" when there is none. A template holds a list of files that
        are copied out of the game it was made from whenever a new game starts from it."""
        folder = Path(_real(self.projects[project_id].get("directory")) or os.sep)
        for row in self.rows("template_versions", "SELECT * FROM template_versions"):
            if row.get("status") == "deprecated":
                continue
            needs = any(goes and _holds(goes, _real(row.get(key))) for key in ("manifest_path", "kit_path"))
            template = worker.read(Path(row["manifest_path"])) or {} if row.get("manifest_path") else {}
            files = template.get("x-asset-payload") or {}
            source = files.get("source_project_id") or (template.get("provenance") or {}).get("project_id")
            for item in (files.get("files") or []) if source == project_id and not needs else []:
                name = str((item or {}).get("path") or "").replace("\\", "/").lstrip("/")
                if name and (folder / name).is_file() and not any((Path(root) / name).is_file() for root in (config.USB_ROOT, config.ASSETS_ROOT)):
                    needs = True
                    break
            if needs:
                named = self.rows("templates", "SELECT name FROM templates WHERE id = ?", row["template_id"])
                return str(named[0]["name"] if named else row["template_id"])
        return ""

    # -- one game, one chat ----------------------------------------------------
    def game(self, project_id: str, others: dict[str, dict]) -> dict:
        row, chats = self.projects.get(project_id), self.chats_of(project_id)
        item = {"kind": "game", "id": project_id, "name": str((row or {}).get("name") or next(map(_name_of, chats.values()), project_id)),
                "folder": None, "bytes": 0, "files": 0, "whole": True, "versions": 0, "films": 0, "pictures": 0, "documents": 0,
                "rows": {}, "chats": [self.facts(name, chat) for name, chat in chats.items()], "notes": [], "refused": ""}
        if project_id in self.going[0]:
            return {**item, "refused": "It is being deleted already."}
        if row is None and not chats:
            return {**item, "refused": "DEX doesn't know this game. Maybe it is deleted already."}
        item["refused"] = self.at_work(project_id, chats)
        if row is None:
            item["notes"].append("The game itself is gone already. Only its chat is left.")
        elif not item["refused"]:
            item["folder"], note, item["refused"] = self.folder(project_id, others)
            item["notes"] += [note] if note else []
            template = "" if item["refused"] else self.needed_by(project_id, item["folder"])
            if template:
                item["refused"] = (f'New games from the template "{template}" take files out of this game, so it has to stay '
                                   "as long as that template is in use.")
        if item["refused"]:
            return {**item, "folder": None, "notes": []}
        item["rows"] = {**({"game_projects": 1} if row else {}), **self.its_rows(project_id)}
        if item["folder"]:
            size = _measure(item["folder"])
            item.update({key: size[key] for key in ("bytes", "files", "films", "whole")})
            item["versions"] = size["packed"] + sum(1 for row in self.rows(
                "releases", "SELECT * FROM releases WHERE project_id = ?", project_id) if row.get("status") != "draft")
        made = self.rows("generated_assets", "SELECT * FROM generated_assets WHERE project_id = ?", project_id)
        item["pictures"] = sum(1 for row in made if "." + str(row.get("ext")).lower().lstrip(".") in PICTURES) if item["folder"] else 0
        shared = sum(1 for row in made if row.get("status") == "approved" and row.get("catalog_path"))
        if shared:
            item["notes"].append(f"{_count(shared, 'thing', 'things')} DEX made for it {'is' if shared == 1 else 'are'} in your asset "
                                 f"library too, and {'stays' if shared == 1 else 'stay'} there.")
        if self.rows("spend_ledger", "SELECT 1 FROM spend_ledger WHERE project_id = ? LIMIT 1", project_id):
            item["notes"].append("What it cost stays in the list of money spent.")
        return self._sum(item)

    def chat(self, chat_id: str) -> dict:
        item = {"kind": "chat", "id": chat_id, "name": chat_id, "folder": None, "bytes": 0, "files": 0, "whole": True, "versions": 0,
                "films": 0, "pictures": 0, "documents": 0, "rows": {}, "chats": [], "notes": [], "refused": ""}
        if chat_id in self.going[1]:
            return {**item, "refused": "It is being deleted already."}
        if chat_id not in self.chats:
            return {**item, "refused": "DEX doesn't know this chat. Maybe it is deleted already."}
        chat = self.chats[chat_id]
        item.update(name=_name_of(chat), chats=[self.facts(chat_id, chat)], refused=self.at_work(None, {chat_id: chat}))
        if not item["refused"] and (chat or {}).get("project_id") in self.projects:
            item["notes"].append("The game itself stays in DEX, without its chat.")
        return self._sum(item)

    def facts(self, name: str, chat: dict | None) -> dict:
        size, chat = _measure(self.place.chats / name), chat or {}
        try:
            size["bytes"] += (self.place.chats / f"{name}.json").stat().st_size
        except OSError:
            pass
        return {"id": name, "messages": len(chat.get("messages") or []), "updated_at": chat.get("used_at") or chat.get("updated_at"),
                "pictures": sum(1 for picture in chat.get("pictures") or [] if picture.get("status") == "ready"),
                "documents": sum(1 for file in chat.get("brought") or [] if file.get("kind") == "text"),
                "bytes": size["bytes"], "files": size["files"] + 1}

    @staticmethod
    def _sum(item: dict) -> dict:
        for key in ("bytes", "files", "pictures", "documents"):
            item[key] += sum(chat[key] for chat in item["chats"])
        said = sum(chat["messages"] for chat in item["chats"])
        item["lost"] = [text for number, text in (
            (item["versions"], _count(item["versions"], "finished version", "finished versions")),
            (item["films"], _count(item["films"], "film", "films")),
            (item["pictures"], _count(item["pictures"], "picture", "pictures")),
            (item["documents"], _count(item["documents"], "document of yours", "documents of yours")),
            (len(item["chats"]), ("the chat" if len(item["chats"]) == 1 else f"{len(item['chats'])} chats")
             + f" with {_count(said, 'message', 'messages')}")) if number]
        return item


def _its_tables(tables: dict[str, set[str]]) -> list[str]:
    return [table for table, columns in tables.items() if "project_id" in columns and table not in KEEP]


def _still_locked(lock: Path) -> bool:
    """The file says who works there: "...:<number of the process>". One that is gone does not count."""
    try:
        number = lock.read_text(encoding="utf-8", errors="replace").rpartition(":")[2].strip()
    except OSError:
        return lock.exists()
    return not number.isdigit() or worker.process_started(int(number)) is not None


def look(project_ids: Iterable[str] = (), chat_ids: Iterable[str] = (), place: Place | None = None) -> dict:
    """Exactly what ``remove`` would do now with these games and chats. Changes nothing.

    The chats of a game always go with it. ``confirm`` stands for everything that is listed: whoever hands it to
    ``remove`` has seen this answer, and when one file more is there by then, he is asked again.
    """
    place = place or here()
    project_ids, chat_ids = list(project_ids), list(chat_ids)
    with _Seen(place) if project_ids or chat_ids else contextlib.nullcontext() as seen:
        items, others = [], dict(seen.projects) if seen else {}
        for project_id in seen.inner_first(project_ids) if seen else []:
            items.append(seen.game(project_id, others))
            if not items[-1]["refused"]:
                others.pop(project_id, None)
        covered = {chat["id"] for item in items for chat in item["chats"]}
        items += [seen.chat(name) for name in dict.fromkeys(map(str, chat_ids)) if name not in covered]
    shown = json.dumps([[str(value) for value in (place.db, place.projects, place.chats)], items], sort_keys=True)
    return {"items": items, "bytes": sum(item["bytes"] for item in items if not item["refused"]),
            "confirm": hmac.new(_SECRET, shown.encode(), hashlib.sha256).hexdigest()}


# ---------------------------------------------------------------------------
# Removing
# ---------------------------------------------------------------------------

def remove(project_ids: Iterable[str] = (), chat_ids: Iterable[str] = (), place: Place | None = None, *,
           confirm: str | None = None, report: list | None = None, still: Callable[[Path | None], str] | None = None) -> dict:
    """Remove them, and finish what earlier calls left behind. ``report`` is filled while it works.

    ``still`` is asked last, when the folder has its new name, nobody can write into it any more, and nothing is deleted yet.
    It gets that folder, or None when there is none, and says why the game has to stay after all, or "".

    Every entry of the answer has a ``state``: "removed"; "partly" when something is still on the disk; "kept" when nothing
    was touched. ``why`` says the reason in plain words.
    """
    import studio_chat

    place = place or here()
    if not _same(os.path.realpath(studio_chat.get_store().root), os.path.realpath(place.chats)):
        raise Trouble(f"The chats of this DEX lie in {studio_chat.get_store().root}, not in {place.chats}.")
    report = [] if report is None else report
    alone = worker.FileLock(place.db.parent / "remove.lock")
    if not alone.acquire(timeout=5.0):
        raise Trouble("DEX is still deleting something else. Try again when that is done.")
    try:
        for scrap in place.projects.glob(".removing-*.json.new"):   # DEX broke off while it wrote a note: nothing was begun
            with contextlib.suppress(OSError):
                scrap.unlink()
        plan = look(project_ids, chat_ids, place)
        if confirm is not None and not hmac.compare_digest(confirm, plan["confirm"]):
            raise Changed(plan)
        work = []
        for note in _notes(place.projects):
            work.append((note, None, {"kind": note.get("kind"), "id": note.get("project") or note["id"], "name": note.get("name")}))
        for item in plan["items"]:
            work.append((None, item, {key: item[key] for key in ("kind", "id", "name")}))
        for _note, _item, entry in work:
            entry.update(state="waiting", why="", freed=0)
            report.append(entry)
        for note, item, entry in work:
            entry["state"] = "now"
            entry.update(_one(place, note, item, still))
    finally:
        alone.release()
    return {"items": report, "bytes": sum(entry["freed"] for entry in report)}


def take_back(kind: str, key: str, place: Place) -> bool:
    """For the archive: when DEX broke off before anything of it was deleted, the folder gets its name back and the note goes.
    Its rows go before everything else, and all at once, so they tell. False when there is nothing to take back."""
    alone = worker.FileLock(place.db.parent / "remove.lock")
    if not alone.acquire(timeout=5.0):
        raise Trouble("DEX is still deleting something else. Try again when that is done.")
    try:
        for note in _notes(place.projects):
            if note.get("step") != "marked" or note.get("kind") != kind or key != (note.get("project") or next(iter(note["chats"]), None)) \
                    or not _same(_real(note.get("db")), os.path.realpath(place.db)):
                continue
            with _Seen(place) as seen:
                whole = note["project"] in seen.projects if note.get("project") else all((place.chats / f"{chat}.json").is_file() for chat in note["chats"])
            if whole:
                if note.get("folder"):
                    _give_back(_aside(place, note), note["folder"])
                _drop_note(place, note)
                return True
        return False
    finally:
        alone.release()


def _one(place: Place, note: dict | None, item: dict | None, still: Callable[[Path | None], str] | None = None) -> dict:
    """One removal from the note to the end. Never raises: one that goes wrong must not cost the others."""
    if item and item["refused"]:
        return {"state": "kept", "why": item["refused"]}
    if item:
        note = {"id": secrets.token_hex(4), "at": utcnow(), "step": "marked", "kind": item["kind"], "name": item["name"],
                "project": item["id"] if item["kind"] == "game" else None, "chats": [chat["id"] for chat in item["chats"]],
                "folder": item["folder"], "bytes": item["bytes"], "db": str(place.db), "chat_folder": str(place.chats)}
    if note.get("step") == "unreadable":
        return {"state": "partly", "why": note["why"]}
    if any(not _same(_real(note.get(key)), os.path.realpath(path)) for key, path in (("db", place.db), ("chat_folder", place.chats))):
        return {"state": "partly", "why": f"It belongs to another database: {note.get('db')}"}
    if item:
        try:
            _write_note(place, note)
        except OSError as exc:
            return {"state": "kept", "why": f"Nothing was deleted: DEX can't write into {place.projects} ({exc.strerror or exc})."}
    try:
        stays = _take_out(place, note, fresh=item is not None, still=still) if note.get("step") == "marked" else ""
        if stays:
            _drop_note(place, note)
            return {"state": "kept", "why": stays}
        left = [thing for chat in note["chats"] for thing in _delete(place.chats / chat)] + _delete(_aside(place, note))
        if not left:
            _drop_note(place, note)
            return {"state": "removed", "freed": int(note.get("bytes") or 0)}
        why = _what_is_left(place, note, left)
    except Exception as exc:  # noqa: BLE001 - said in the answer, and the note is there for the next call
        why = f"It could not be finished: {str(exc) or type(exc).__name__}"
    note["why"] = why
    with contextlib.suppress(OSError):
        _write_note(place, note)
    still = sum(_measure(folder)["bytes"] for folder in [_aside(place, note), *(place.chats / chat for chat in note["chats"])]
                if os.path.lexists(folder))
    return {"state": "partly", "why": why, "freed": max(0, int(note.get("bytes") or 0) - still) if note["step"] == "files" else 0}


def _what_is_left(place: Place, note: dict, left: list[tuple[str, OSError]]) -> str:
    name, error = _short(left[0][0]), left[0][1]
    where = next((folder for folder in (_aside(place, note), place.chats) if _inside(name, folder)), place.projects)
    name, code = os.path.relpath(name, where), getattr(error, "winerror", 0)
    return (f"Not everything is gone. {_count(len(left), 'file is', 'files are')} left in {where}. "
            + (f"A program still has {name} open. Close it, then try again." if code == 32 else
               f"Windows does not let DEX delete {name}. Close the game and every window that shows it, then try again." if code == 5 else
               f"{name} could not be deleted ({error.strerror or error})."))


_NO_ANSWER = "The database did not answer, so nothing was deleted ({}). Try again in a moment."


class _Writing(Exception):
    """Somebody is writing in one of the chats and does not come to an end."""


@contextlib.contextmanager
def _held(place: Place, chat_ids: list[str]) -> Iterator[None]:
    """Nobody writes in these chats or gives an order to build meanwhile, from any process of DEX."""
    import studio_chat

    with contextlib.ExitStack() as stack:
        try:
            for name in sorted(chat_ids):
                if (place.chats / name / "autobuild").is_dir():
                    stack.enter_context(worker.door(place.chats / name / "autobuild", wait=5.0))
                with contextlib.suppress(KeyError):     # this one is gone already
                    stack.enter_context(studio_chat.lock(name))
        except TimeoutError:
            raise _Writing from None
        yield


def _take_out(place: Place, note: dict, *, fresh: bool, still: Callable[[Path | None], str] | None = None) -> str:
    """Everything that makes it visible: its folder's name, its rows, its chats. Returns why it stays, when nothing was touched."""
    project_id, aside = note.get("project"), _aside(place, note)
    try:
        with _held(place, note["chats"]):
            try:
                with _Seen(place) as seen:
                    # An earlier call may have come further than its note says.
                    begun = not fresh and (os.path.lexists(aside) or bool(project_id) and project_id not in seen.projects)
                    stays = "" if begun else _put_aside(seen, note, aside)
            except sqlite3.Error as exc:
                if not fresh:
                    raise
                stays = _NO_ANSWER.format(exc)
            if stays:
                return stays
            if fresh and still:
                stays = still(aside if os.path.lexists(aside) else None)
                if stays:
                    _give_back(aside, note["folder"])
                    return stays
            if project_id:
                try:
                    _forget(place, project_id)
                except sqlite3.Error as exc:
                    if os.path.lexists(aside):
                        _patiently(lambda: os.rename(_long(aside), _long(note["folder"])))
                    if os.path.lexists(aside):
                        raise       # the note has to stay, or nobody would find the folder again
                    return _NO_ANSWER.format(exc)
            for name in note["chats"]:
                _patiently((place.chats / f"{name}.json").unlink)
            # From here on only files are left, and the name is free for a new game.
            note["step"] = "files"
            _write_note(place, note)
            return ""
    except _Writing:
        if os.path.lexists(aside):
            raise RuntimeError("DEX is just writing in its chat.") from None
        return "DEX is just writing in its chat. Try again in a moment."


def _put_aside(seen: _Seen, note: dict, aside: Path) -> str:
    """Ask everything once more, now that nobody else can change it, and rename the folder."""
    project_id = note.get("project")
    stays = seen.at_work(project_id, {name: seen.chats[name] for name in note["chats"] if name in seen.chats})
    if stays or not note.get("folder"):
        return stays
    folder, _said, stays = seen.folder(project_id, seen.projects) if project_id in seen.projects else (None, "", "")
    if stays:
        return stays
    if folder != note["folder"]:
        return "Its folder changed in the meantime. Look at it again."
    return _rename(folder, aside)


def _patiently(action: Any) -> None:
    until = time.monotonic() + RENAME_SECONDS
    while True:
        try:
            return action()
        except FileNotFoundError:
            return None
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(0.1)


def _give_back(aside: Path, folder: str) -> None:
    """The game stays after all, so its folder needs its name again. Much depends on that, so this takes its time."""
    until = time.monotonic() + BACK_SECONDS
    while os.path.lexists(aside):
        try:
            os.rename(_long(aside), _long(folder))
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(0.1)


def _rename(folder: str, aside: Path) -> str:
    """Windows renames no folder in which a file is open. That is a good thing: then nothing is touched at all."""
    try:
        _patiently(lambda: os.rename(_long(folder), _long(aside)))
        return ""
    except OSError as exc:
        name = _held_open(folder)
        return (f"Nothing was deleted, because a program still has {name} open. Close it, then try again." if name else
                "Nothing was deleted, because a program is using its folder. Close the game and every window that shows this "
                f"folder, then try again. ({exc.strerror or exc})")


def _forget(place: Place, project_id: str) -> None:
    """All rows of this game in one transaction, and only of this one."""
    import database

    conn = database.get_conn(place.db)
    try:
        conn.execute("PRAGMA busy_timeout=20000")
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            tables = {row[0]: {column[1] for column in conn.execute(f'PRAGMA table_info("{row[0]}")')}
                      for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            for table in _its_tables(tables):
                conn.execute(f'DELETE FROM "{table}" WHERE project_id = ?', (project_id,))
            if "game_projects" in tables:
                conn.execute("DELETE FROM game_projects WHERE id = ?", (project_id,))
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------

def overview(place: Place, seconds: float = LIST_SECONDS) -> dict:
    """All games and all chats without one, with size, date and number of messages. The sizes share the time there is."""
    until = time.monotonic() + seconds
    with _Seen(place) as seen:
        gone_games, gone_chats = going(place.projects)
        projects = {name: row for name, row in seen.projects.items() if name not in gone_games}
        games, taken = [], set(gone_chats)
        for number, (project_id, row) in enumerate(projects.items()):
            chats = {name: chat for name, chat in seen.chats_of(project_id).items() if name not in gone_chats}
            taken |= set(chats)
            folder, note, _stays = seen.folder(project_id, projects)
            real = folder or (_real(row["directory"]) if _stays else None)
            now = time.monotonic()
            size = _measure(real, now + max(0.0, until - now) / (len(projects) - number)) if real else None
            games.append({"id": project_id, "name": row["name"], "date": row.get("updated_at") or "-", "folder": real, "note": note,
                          "size": size, "chats": sorted(chats), "messages": sum(len(chat.get("messages") or []) for chat in chats.values())})
        chats = [{**seen.facts(name, chat), "name": _name_of(chat), "project_id": (chat or {}).get("project_id")}
                 for name, chat in seen.chats.items() if name not in taken]
    return {"games": games, "chats": chats}


def _size(number: int) -> str:
    for unit in ("bytes", "KB", "MB"):
        if number < 1000:
            return f"{number:.0f} {unit}"
        number /= 1000
    return f"{number:.1f} GB"


def _place_from(options: argparse.Namespace) -> Place:
    usual = Place(config.DB_DIR / "dex.db", config.DEX_DIR / "projects", config.DB_DIR / "guided")
    named = {"--db": options.db or os.environ.get("DEX_DB_PATH"), "--projects": options.projects or os.environ.get("DEX_PROJECTS_ROOT"),
             "--chats": options.chats}
    place = Place(*(Path(value or default).absolute() for value, default in zip(named.values(), (usual.db, usual.projects, usual.chats))))
    if place != usual and not all(named.values()):
        # A database from here with the chats from there: that would remove the wrong ones.
        raise Trouble("This is not the usual DEX, so name all three places. Missing: "
                      + ", ".join(name for name, value in named.items() if not value))
    for path, there in ((place.db, place.db.is_file()), (place.projects, place.projects.is_dir()), (place.chats, place.chats.is_dir())):
        if not there:
            raise Trouble(f"There is nothing at {path}.")
    return place


def _print_overview(place: Place, seconds: float) -> None:
    found = overview(place, seconds)
    print(f"\n{_count(len(found['games']), 'game', 'games')}")
    for game in found["games"]:
        size = game["size"]
        text = "-" if size is None else ("" if size["whole"] else "over ") + _size(size["bytes"])
        print(f"  {game['id']:<34} {text:>12}  {str(game['date'])[:16].replace('T', ' ')}  {game['messages']:>4} messages  {game['name']}")
        for line in [game["note"], *game["chats"]]:
            if line:
                print(f"  {'':<34} {line}")
    print(f"\n{_count(len(found['chats']), 'chat', 'chats')} without a game")
    for chat in found["chats"]:
        print(f"  {chat['id']:<34} {_size(chat['bytes']):>12}  {str(chat['updated_at'])[:16].replace('T', ' ')}  "
              f"{chat['messages']:>4} messages  {chat['name']}")


def _print_plan(plan: dict) -> None:
    for item in plan["items"]:
        print(f"\n{item['kind']} {item['id']}: {item['name']}")
        if item["refused"]:
            print(f"  STAYS: {item['refused']}")
            continue
        print(f"  {_size(item['bytes'])} in {_count(item['files'], 'file', 'files')}" + ("" if item["whole"] else ", or more: a part could not be read"))
        print(f"  folder: {item['folder'] or 'none is deleted'}")
        print("  lost for good: " + (", ".join(item["lost"]) or "its entry in the list"))
        for chat in item["chats"]:
            print(f"  chat {chat['id']}")
        if item["rows"]:
            print("  rows: " + ", ".join(f"{table} {number}" for table, number in item["rows"].items()))
        for note in item["notes"]:
            print(f"  {note}")
    print(f"\nAltogether {_size(plan['bytes'])}.")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Show and remove games and chats of the DEX Studio.")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--list", action="store_true", help="all games and chats with size, date and number of messages")
    what.add_argument("--look", nargs="+", metavar="ID", help="what would go with these games (starfall) and chats (GDL-...)")
    what.add_argument("--remove", nargs="*", metavar="ID", help="remove them; without an ID only finish what was begun")
    parser.add_argument("--yes", action="store_true", help="really do it; without this nothing is changed")
    parser.add_argument("--db", help="the database; else DEX_DB_PATH or the usual one")
    parser.add_argument("--projects", help="the folder of all games; else DEX_PROJECTS_ROOT or the usual one")
    parser.add_argument("--chats", help="the folder of all chats; else the usual one, db/guided")
    parser.add_argument("--seconds", type=float, default=LIST_SECONDS, help="how long --list may measure sizes")
    options = parser.parse_args(argv)
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(errors="replace")
    try:
        place = _place_from(options)
        print(f"Database: {place.db}\nGames:    {place.projects}\nChats:    {place.chats}")
        for note in unfinished(place):
            print(f"Not finished: {note['name']} ({note['why']})\n  To finish it: --remove --yes")
        if options.list:
            _print_overview(place, options.seconds)
            return 0
        names = options.look or options.remove
        games, chats = [name for name in names if not CHAT_ID.match(name)], [name for name in names if CHAT_ID.match(name)]
        plan = look(games, chats, place)
        _print_plan(plan)
        if options.look or not options.yes:
            print("Nothing was changed." + ("" if options.look else " Add --yes to remove it for good."))
            return 0
        import guided_create
        import studio_chat

        studio_chat.configure(guided_create.GuidedStore(place.chats))
        done = remove(games, chats, place, confirm=plan["confirm"])
    except Trouble as exc:
        print(f"{exc}", file=sys.stderr)
        return 2
    print()
    for item in done["items"]:
        print(f"{item['state'].upper():<8} {item['name']} {item['why']}".rstrip())
    print(f"{_size(done['bytes'])} freed.")
    return 0 if all(item["state"] == "removed" for item in done["items"]) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
