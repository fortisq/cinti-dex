"""The file that is passed on: one folder with a readable name, the program, its files and a page that says how to play.

    pack(source, target, ..)    turns the zip of an engine's adapter into the one for the player
    called(path)                under which name it is saved: "Example Game 3.zip"; "" for a file that was packed before
    try_out(path, place)        unpacks it into a folder with a difficult name and starts it there, with nothing of DEX around it
    block(..), alone(..)        the lines about it in the report, and the sentence while bought work lies open in it

The models, pictures and sounds of a Bevy game lie in one closed file (closed_files.py). A package that promises this and still has
one of them lying openly in it, under whatever name, is refused: OpenWork.

A game from before has them in the open. Beside its files lies assets/parts.txt, a list of them with their sizes and, in a line of its own below each, the sum
of a few places in it: the program (program.rs) reads it when it starts, and says what to do when somebody unpacked only half, or
when a power cut has left files with nothing in them. An older program knows the sizes only and passes over the sums. The program
itself is copied to the last byte: the archive finds out by that whether it still has the finished game.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

import closed_files
import game_face
import game_log
import packaging

PARTS = "assets/parts.txt"
PAGE = "HOW TO PLAY.txt"
# Spaces, umlauts, Chinese letters and signs that a command line would trip over: what people really call their folders.
DIFFICULT = "Größe & Käse (试玩) 100% neu"
NEEDS = "Windows 10 or 11 (64 bit) and a graphics card that knows DirectX 12 or Vulkan"
START_SECONDS = 240
LOG = ("Did the game stop by itself? What happened stands in log.txt, without your name: press the Windows key and R, type "
       "%APPDATA%\\cinti-dex games, press Enter and open the folder of the game.")


# How program.rs looks into a file: at so many places of so many bytes; a small file is read whole.
SPOTS, SPOT = 8, 64


class _Sum:
    """Hears a file of this size piece by piece and has the sum of its places at the end (FNV-1a, 64 bits)."""

    def __init__(self, size: int):
        whole = size <= SPOTS * SPOT
        self.wanted = [(0, size)] if whole else [((size - SPOT) * spot // (SPOTS - 1), SPOT) for spot in range(SPOTS)]
        self.found = [bytearray() for _ in self.wanted]
        self.at = 0

    def hear(self, piece: bytes) -> None:
        for (start, many), found in zip(self.wanted, self.found):
            found += piece[max(0, start + len(found) - self.at):max(0, start + many - self.at)] if len(found) < many else b""
        self.at += len(piece)

    def said(self) -> str:
        total = 0xCBF29CE484222325
        for byte in b"".join(self.found):
            total = (total ^ byte) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
        return f"{total:016x}"


def _programs(names: list[str]) -> list[str]:
    return [name for name in names if name.lower().endswith(".exe") and "/" not in name]


class OpenWork(RuntimeError):
    """Somebody could take the works out of this package. It is not handed out."""


def pack(source: str | Path, target: str | Path, *, name: str, version: int | str, exe: str = "", page: str = "", closed: bool = False) -> dict:
    """`exe`: how the adapter called the program. Its neighbours of the same name (Godot's .pck) are renamed with it. `closed`: the
    adapter says that everything lies in the closed file; the package is looked through for that, by contents and not by names."""
    folder, called_now = game_face.folder_name(name, version), game_face.program_name(name)
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as new:
        rows = [row for row in old.infolist() if not row.is_dir()]
        programs = _programs([row.filename for row in rows])
        exe = exe if exe in programs else next(iter(programs), "")
        stem, fresh = exe[:-4], called_now[:-4]

        def renamed(path: str) -> str:
            first, slash, rest = path.partition("/")
            beside = stem and (first.startswith(stem + ".") or first == stem + "_Data") and not closed_files.is_one(first)
            return (fresh + first[len(stem):] if beside else first) + slash + rest
        parts, whole, lies_open = [], 0, []
        if page:
            new.writestr(f"{folder}/{PAGE}", page.encode("utf-8-sig"))
        for row in sorted(rows, key=lambda row: (row.filename != exe, row.filename.count("/") > 0, row.filename)):
            if row.filename in (PAGE, PARTS):
                continue
            kept = zipfile.ZipInfo(f"{folder}/{renamed(row.filename)}", row.date_time)
            kept.compress_type, kept.external_attr = packaging.how(row.filename), row.external_attr
            total, look = _Sum(row.file_size), closed_files.Look(row.filename)
            with old.open(row) as read, new.open(kept, "w", force_zip64=row.file_size > 1 << 30) as write:
                while piece := read.read(1 << 20):
                    write.write(piece)
                    total.hear(piece)
                    look.hear(piece)
            whole += row.file_size
            lies_open += [f"{row.filename} ({look.kind})"] if look.kind else []
            if row.filename.startswith("assets/"):
                parts += [f"{row.file_size} {row.filename[len('assets/'):]}", f"={total.said()}"]
        if parts:
            new.writestr(f"{folder}/{PARTS}", "\n".join(parts) + "\n")
    if closed and (lies_open or closed_files.FILE not in [row.filename for row in rows]):
        Path(target).unlink(missing_ok=True)
        raise OpenWork("models, pictures or sounds lie openly in the package: " + (", ".join(lies_open[:5]) or "the closed file is not in it"))
    return {"file": folder + ".zip", "folder": folder, "program": called_now if exe else "", "version": str(version),
            "bytes": Path(target).stat().st_size, "unpacked": whole, "closed": closed, "open": lies_open[:20]}


def called(path: str | Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            tops = {name.split("/", 1)[0] for name in archive.namelist()}
            inside = all("/" in name for name in archive.namelist())
    except (OSError, zipfile.BadZipFile):
        return ""
    return tops.pop() + ".zip" if inside and len(tops) == 1 else ""


# ---------------------------------------------------------------------------
# Does it start where nothing of this computer is around it?
# ---------------------------------------------------------------------------

def bare_environment(home: Path, more: dict[str, str] | None = None) -> dict[str, str]:
    """What a fresh account on a PC without any developer's tools has, and not a word more."""
    windows = os.environ.get("SystemRoot") or "C:\\Windows"
    drive = os.environ.get("SystemDrive") or "C:"
    out = {"SystemRoot": windows, "windir": windows, "SystemDrive": drive, "ComSpec": windows + "\\System32\\cmd.exe", "OS": "Windows_NT",
           "PATH": f"{windows}\\System32;{windows}", "ProgramData": os.environ.get("ProgramData") or drive + "\\ProgramData",
           "ProgramFiles": os.environ.get("ProgramFiles") or drive + "\\Program Files"}
    for key, place in {"USERPROFILE": "", "APPDATA": "AppData/Roaming", "LOCALAPPDATA": "AppData/Local", "TEMP": "AppData/Local/Temp",
                       "TMP": "AppData/Local/Temp"}.items():
        (home / place).mkdir(parents=True, exist_ok=True)
        out[key] = str(home / place)
    return {**out, **(more or {})}


def _asked(url: str) -> dict:
    with contextlib.suppress(OSError, ValueError, urllib.error.URLError):
        with urllib.request.urlopen(url, timeout=5) as answer:
            found = json.loads(answer.read(4_000_000))
            return found if isinstance(found, dict) else {}
    return {}


def start(program: Path, home: Path, *, seconds: float = START_SECONDS, more: dict[str, str] | None = None,
          look: Callable[[str, subprocess.Popen], Any] | None = None, stop: Callable[[], bool] | None = None, **how: Any) -> dict:
    """Starts a program of ours as a test does, silent and in a window, until it says that it is ready, and closes it again.

    `look(url, process)` may do something with the running game first. {"ready", "facts", "code", "printed", "seconds"}.
    """
    from live_test import free_port

    port, printed, began = free_port(), home / "printed.txt", time.monotonic()
    home.mkdir(parents=True, exist_ok=True)
    url, out = f"http://127.0.0.1:{port}", {"ready": False, "facts": {}, "code": None}
    with printed.open("wb") as output:
        try:
            game = subprocess.Popen([str(program)], cwd=how.pop("cwd", str(program.parent)), stdin=subprocess.DEVNULL, stdout=output,
                                    stderr=subprocess.STDOUT,
                                    env=bare_environment(home, {"DEX_BRIDGE_PORT": str(port), **game_log.folder(home / "log"), **(more or {})}), **how)
        except OSError as exc:
            return {**out, "printed": str(exc), "seconds": 0.0}
        try:
            while game.poll() is None and time.monotonic() - began < seconds and not (stop and stop()):
                state = _asked(url + "/state")
                if state.get("ready") or state.get("loaded"):       # "loaded": a Godot game in which nobody walks about
                    out.update(ready=True, facts=_asked(url + "/program"))
                    if look:
                        out["looked"] = look(url, game)
                    break
                time.sleep(0.5)
            out["code"] = game.poll()
        finally:
            if game.poll() is None:
                game.kill()
            game.wait(timeout=60)
    out["printed"] = printed.read_text(encoding="utf-8", errors="replace")[-3000:]
    out["log"] = game_log.matters(home / "log")
    out["seconds"] = round(time.monotonic() - began, 1)
    return out


def try_out(path: str | Path, place: str | Path, *, keep: str | Path | None = None, assets: str | Path | None = None, **more: Any) -> dict:
    """{"proven": True} when the game out of this file started in a folder it does not know. There it is played to a win and an ending, left
    and opened again (packed_test.py): "looked" says what came of it. Leaves nothing behind but the photos, when ``keep`` names a folder for them.
    ``assets``: the open files of the project, for beside the unpacked program there are none."""
    import packed_test

    place = Path(place)
    room = place / DIFFICULT
    try:
        room.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path) as archive:
            archive.extractall(room)
        program = next(iter(sorted(room.glob("*/*.exe"))), None)
        if program is None:
            return {"proven": False, "why": "there is no program in the file"}
        home = place / "home"
        # Where the game keeps its things for a player: a test that did not say so would keep them in memory only.
        mine = {"DEX_WINDOW": "window", "DEX_SAVE_DIR": str(home / "AppData" / "Roaming" / "cinti-dex games"), "DEX_PICTURE_DIR": str(keep or place / "pictures")}
        play = packed_test.Tried(Path(assets or program.parent / "assets"), Path(keep or place / "pictures"), more.get("stop"))
        ran = start(program, home, **{"more": mine, "look": play.first, **more})
        play.ended(ran)
        if ran["ready"] and play.found["handed"] and "look" not in more:
            play.ended(start(program, home, **{"more": mine, "look": play.again, **more}))
        reads_open = ran["ready"] and closed_files.holds(path) and not (ran["facts"].get("files") or {}).get("closed")
        why = "it did not read its closed file" if reads_open else "" if ran["ready"] else (f"it ended by itself (code {ran['code']})" if ran["code"] is not None else "it did not get ready in time")
        return {"proven": ran["ready"] and not why, "why": why, "facts": ran["facts"], "seconds": ran["seconds"], "printed": "" if ran["ready"] else ran["printed"],
                "looked": play.told()}
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        return {"proven": False, "why": f"{type(exc).__name__}: {exc}"}
    finally:
        shutil.rmtree(place, ignore_errors=True)


# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------

def size(count: int | float) -> str:
    return f"{max(1, round(count / 1e6))} MB" if count < 1e9 else f"{count / 1e9:.1f} GB"


def start_lines(name: str, version: int | str, *, full_screen: bool = True, log: bool = False) -> list[str]:
    """How to start it, for HOW TO PLAY.txt. `full_screen`: False for a program from before, which opens in a window. `log`: the
    program writes down what happens (journal.rs)."""
    return ["1. Unpack the whole zip file first: right-click it and choose Extract All.",
            f'2. Open the folder "{game_face.folder_name(name, version)}" and double-click "{game_face.program_name(name)}".',
            "Windows may warn you because the game is new: choose More info, then Run anyway.",
            *(["The game fills the whole screen. F11 makes it a window, and F11 again fills the screen."] if full_screen else []),
            f"You need {NEEDS}. Nothing has to be installed.",
            *([LOG] if log else [])]


def alone(bought: list[str] | None, packed: dict | None = None) -> str:
    """While work that was paid for lies in the file as plain files: its sellers allow a game, and not handing out their files."""
    return ("This file is for you alone, not yet for friends: models and pictures that were bought lie open in it."
            if bought and not (packed or {}).get("closed") else "")


def block(packed: dict, checked: dict, tried: dict, bought: list[str] | None = None) -> list[str]:
    """The lines about the file in the report. `checked`: what game_face.look_at read out of the program."""
    import packed_test

    if not packed:
        return []
    lines = [f"Version {packed['version']}, saved as \"{packed['file']}\": {size(packed['bytes'])}, unpacked {size(packed['unpacked'])}."]
    trouble = game_face.trouble(checked)
    if checked and not checked.get("problem"):
        lines.append(f"It needs {NEEDS}." + ("" if trouble else " Nothing has to be installed."))
    else:
        lines.append("What it needs from a PC was not checked.")
    lines += trouble
    if tried.get("proven"):
        lines.append(" ".join(["Proven: I unpacked it into a new folder, with nothing of DEX around it, and the game started there.",
                               *packed_test.lines(tried), "Nobody has tried it on another PC yet."]))
    else:
        lines.append("Not proven: nobody has seen it start from a freshly unpacked folder" + (f"; {tried['why']}" if tried.get("why") else "") + ".")
    if packed.get("closed"):
        lines.append("All models, pictures and sounds lie closed in it and open only in the game, so you may give it to friends."
                     if bought else "All models, pictures and sounds lie closed in it and open only in the game.")
    return [*lines, *filter(None, [alone(bought, packed)])]

