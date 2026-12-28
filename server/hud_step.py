"""The screen of a game on its way from the chat into the finished game.

Part 1 (the chat) draws the screen while the person still talks about the game, changes it when they
wish for something, and keeps it. Part 2 (the build) puts it into the game and checks that the game fills it.

What the chat keeps, inside the chat's own folder (``studio_chat.folder(session_id)``):

    screen/current.json          {"version": 3, "taken": "2026-12-23T..." or null}
    screen/v3/hud.json           the approved screen (HUD_API.md, "dex-hud/1"); its look is spec["theme"]
    screen/v3/about.json         {"version", "by": "plan" | "ai" | "build", "done", "open", "untried", "plan", "lines", "wishes", "at", "pictures"}
    screen/v3/play.jpg           the picture while playing, 1920 x 1080 (absent when it could not be drawn)
    screen/v3/main_menu.jpg ...  the menus, by the names in spec["screens"]

A version folder is complete before current.json names it, so a reader never sees half of one. The art itself
is not kept here: ``hud_art.install(spec["theme"], spec, folder)`` writes it wherever it is needed.

The wishes in the person's own words stand in the template, ``template["screen"]["wishes"]``: all that were done, and the
ones nobody could do yet (``open`` in about.json names those; ``untried`` are the ones among them that no AI has seen, because
none answered: they are tried again with the next picture and once more by the build). A wish that takes back an earlier one
takes its place there. So the build has them also when there is no hud.json.

For the build:

    hud_step.stored(chat_folder)                  -> the approved screen or None (reads only)
    hud_step.take(chat_folder, template)          -> the screen the game gets, always: the approved one, brought up to
                                                     date with the template, or a freshly planned one with the wishes in it.
                                                     From then on the chat does not change it any more.
    hud_step.put(chat_folder, template, spec, by="build", done=[..], pictures={"play": path})
                                                     after a change of a finished game: the chat shows the same
    hud_step.by_words(spec, wish, template)       -> (spec, done, left): a wish done without any AI

Neither of the first two raises. ``stored`` and ``take`` return {"spec", "theme", "version", "by", "wishes", "open", "untried", "done",
"taken", "file": Path of hud.json, "picture": Path or None, "menus": {name: Path}, ...}
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable, Iterable

import bevy_world
import first_steps
import game_saves
import host_flow
import hud_answers
import hud_designer
import hud_guard
import hud_info
import hud_plan
import safe_write
import table_game
from dex_util import utcnow

# ---------------------------------------------------------------------------
# Part 1: what the chat keeps
# ---------------------------------------------------------------------------

FOLDER = "screen"
MOST_MENUS = 5              # pictures of menus beside the one of the play screen
MENUS_OF = 3                # so many versions keep the pictures of their menus; of older ones the play screen is enough
SMALL = "-small"            # play-small.jpg: what the chat shows until somebody taps it
PLAIN_ART = "The drive with my art isn't connected, so the frames and signs are plain ones for now."
NO_PICTURE = "I can't draw a picture of your game's screen on this PC right now. The build works from what is written here."

_ONE_DRAWING = threading.Lock()         # one drawing program is enough for the graphics card
_CHATS: dict[str, threading.Lock] = {}  # one round of changes at a time for each chat; an AI that thinks keeps no other chat waiting


def _one_round(chat_folder: str | Path) -> threading.Lock:
    return _CHATS.setdefault(os.path.normcase(os.path.abspath(chat_folder)), threading.Lock())


def render_many(*args: Any, **more: Any) -> list[dict]:
    """hud_preview.render_many, one after the other."""
    import hud_preview
    with _ONE_DRAWING:
        return hud_preview.render_many(*args, **more)


def render(*args: Any, **more: Any) -> dict:
    """hud_preview.render, one after the other. hud_designer finds ``render_many`` beside it."""
    import hud_preview
    with _ONE_DRAWING:
        return hud_preview.render(*args, **more)


def place(chat_folder: str | Path) -> Path:
    return Path(chat_folder) / FOLDER


def _patiently(action: Callable[[], Any]) -> Any:
    """Windows refuses to open or replace a file that somebody else uses at this very moment."""
    for attempt in range(40):
        try:
            return action()
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.025)


def _read(path: Path) -> dict:
    try:
        value = json.loads(_patiently(lambda: path.read_text(encoding="utf-8")))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    beside = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.new")
    safe_write.text(beside, json.dumps(value, ensure_ascii=False, indent=1))
    _patiently(lambda: os.replace(beside, path))


@contextlib.contextmanager
def _alone(root: Path, seconds: float = 10.0):
    """One writer at a time, also between the chat and a build in its own process."""
    root.mkdir(parents=True, exist_ok=True)
    gate, end = root / ".writing", time.monotonic() + seconds
    while True:
        try:
            os.close(os.open(gate, os.O_CREAT | os.O_EXCL))
            break
        except (FileExistsError, PermissionError):
            with contextlib.suppress(OSError):
                if time.time() - gate.stat().st_mtime > seconds:    # its writer is gone
                    gate.unlink()
            if time.monotonic() > end:
                break                                               # better written twice than never
            time.sleep(0.01)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            gate.unlink()


def wishes(template: dict) -> list[str]:
    """What the person said about the screen, in their own words, oldest first."""
    rows = (template.get("screen") or {}).get("wishes") or []
    return [str(row) for row in rows if str(row).strip()]


def _plan(template: dict) -> dict:
    """The plan of this template the way it comes back out of a file, without the things the template says are not there."""
    spec, away = hud_plan.plan(template), "\n".join(_not_there(template))
    return json.loads(json.dumps(by_words(spec, away, template)[0] if away else spec, ensure_ascii=False))


def _not_there(template: dict) -> list[str]:
    """ "No clock on screen while playing" among the lines about the screen."""
    found = [hud_plan.NOT_THERE.match(str(line)) for line in (template.get("screen") or {}).get("hud") or []]
    return [match[0].strip() for match in found if match]


def _lines(template: dict) -> dict:
    return {key: list((template.get("screen") or {}).get(key) or []) for key in ("hud", "menus")}


def stored(chat_folder: str | Path, version: int | None = None) -> dict | None:
    """The screen the chat has now, or None. Reads only and never raises."""
    root = place(chat_folder)
    now = _read(root / "current.json")
    try:
        number = int(version or now.get("version") or 0)
    except (TypeError, ValueError):
        number = 0
    if not number:
        return None
    home = root / f"v{number}"
    spec, about = _read(home / "hud.json"), _read(home / "about.json")
    if not isinstance(spec.get("play"), list) or not isinstance(spec.get("screens"), dict):
        return None
    pictures = {name: home / str(file) for name, file in (about.get("pictures") or {}).items()
                if (home / str(file)).is_file() and not name.endswith(SMALL)}
    return {"spec": spec, "theme": spec.get("theme"), "version": number, "by": about.get("by") or "plan",
            "wishes": about.get("wishes") or [], "open": about.get("open") or [], "done": about.get("done") or [],
            "untried": [wish for wish in about.get("untried") or [] if wish in (about.get("open") or [])], "back_to": about.get("back_to"),
            "plan": about.get("plan") or {}, "lines": about.get("lines") or {}, "taken": now.get("taken"),
            "backdrop": about.get("backdrop"), "file": home / "hud.json", "picture": pictures.pop("play", None), "menus": pictures}


def put(chat_folder: str | Path, template: dict, spec: dict, *, by: str = "plan", done: list[str] = (), open: list[str] = (),
        untried: list[str] = (), pictures: dict[str, str | Path] | None = None, backdrop: str | None = None, taken: bool | None = None,
        unless_taken: bool = False, back_to: int | None = None) -> dict | None:
    """Keep this screen as the newest one. ``pictures``: {"play": path, "main_menu": path}. With ``unless_taken`` nothing is
    kept and None comes back when a build has the screen already. ``back_to``: it is that earlier version again."""
    root, planned = place(chat_folder), _plan(template)
    with _alone(root):
        now = _read(root / "current.json")
        if unless_taken and now.get("taken"):
            return None
        numbers = [int(old.name[1:]) for old in root.glob("v*") if old.name[1:].isdigit()]
        number = max([int(now.get("version") or 0), *numbers]) + 1
        home = root / f"v{number}"
        _write(home / "hud.json", spec)
        _write(home / "about.json", {
            "version": number, "by": by, "done": list(done), "open": list(open), "untried": list(untried), "wishes": wishes(template),
            "plan": planned, "lines": _lines(template), "pictures": _keep_pictures(home, pictures or {}), "backdrop": backdrop,
            "back_to": back_to, "at": utcnow()})
        _write(root / "current.json", {"version": number, "taken": now.get("taken") if taken is None else utcnow() if taken else None})
        _forget_menus(root, number)
    return stored(chat_folder, number)


def keep(project_dir: str | Path, chat_folder: str | Path) -> dict | None:
    """The screen in the game and the one of its chat, for the day a new version is taken back. None: this game draws its own."""
    spec = of_the_game(_bevy(project_dir))
    return None if spec is None else {"spec": spec, "version": (stored(chat_folder) or {}).get("version")}


def put_back(project_dir: str | Path, chat_folder: str | Path, template: dict, kept: dict | None) -> bool:
    """Both as they were (``keep``), so that the game and its chat never tell different things. True when the game had another screen."""
    if not isinstance(kept, dict) or not isinstance(kept.get("spec"), dict):
        return False
    root, home, version = _bevy(project_dir), place(chat_folder), kept.get("version")
    other = of_the_game(root) != kept["spec"]
    if other:
        install(root, kept["spec"])
        _write(root / IN_THE_GAME / "hud.json", kept["spec"])       # to the letter
        bevy_world.steps_anew(root, template)
    if version and stored(chat_folder, version):
        with _alone(home):
            now = _read(home / "current.json")
            later = [old for old in home.glob("v*") if old.name[1:].isdigit() and int(old.name[1:]) > version]
            if later and all(_read(old / "about.json").get("by") == "build" for old in later):      # never what the owner asked for
                _write(home / "current.json", {**now, "version": version})
                for old in later:           # or "as it was before" would find a version that nobody wanted
                    shutil.rmtree(old, ignore_errors=True)
    return other


def _forget_menus(root: Path, newest: int) -> None:
    """A long talk makes many versions: the menus of the old ones are not worth their room."""
    for old in root.glob("v*"):
        if old.name[1:].isdigit() and int(old.name[1:]) <= newest - MENUS_OF:
            for picture in old.glob("*.jpg"):
                if picture.stem not in ("play", f"play{SMALL}"):
                    with contextlib.suppress(OSError):
                        picture.unlink()


def add_pictures(chat_folder: str | Path, version: int, pictures: dict[str, str | Path]) -> list[str]:
    """More pictures of a version that is there already. Returns the names of all it has."""
    home = place(chat_folder) / f"v{int(version)}"
    about = _read(home / "about.json")
    about["pictures"] = {**(about.get("pictures") or {}), **_keep_pictures(home, pictures)}
    _write(home / "about.json", about)
    return [name for name in about["pictures"] if not name.endswith(SMALL)]


def _keep_pictures(home: Path, pictures: dict[str, str | Path]) -> dict[str, str]:
    from PIL import Image
    names = {}
    for name, path in pictures.items():
        with contextlib.suppress(OSError):
            with Image.open(path) as image:
                image = image.convert("RGB")
                image.save(home / f"{name}.jpg", format="JPEG", quality=92)
                names[name] = f"{name}.jpg"
                if name == "play" and image.width > 1200:
                    image.resize((1152, round(1152 * image.height / image.width)), Image.LANCZOS).save(home / f"{name}{SMALL}.jpg", format="JPEG", quality=86)
                    names[name + SMALL] = f"{name}{SMALL}.jpg"
    return names


def _still_open(have: dict | None, template: dict, worked: dict, tried_again: list[str] = ()) -> dict[str, list[str]]:
    """{"open": the wishes nobody could do, whole and as they stand in the template, "untried": those of them no AI has seen}.
    What can never be done is not waiting for anybody."""
    there, away = wishes(template), worked["untried"]
    old = {key: [line for line in (have or {}).get(key) or [] if line in there and line not in tried_again] for key in ("open", "untried")}
    return {"open": list(dict.fromkeys([*old["open"], *worked["failed"], *away])), "untried": list(dict.fromkeys([*old["untried"], *away]))}


def _up_to_date(chat_folder: str | Path, template: dict, version: int, waiting: dict[str, list[str]]) -> None:
    """The template changed and the screen did not have to: remember which template this screen answers."""
    home = place(chat_folder) / f"v{int(version)}"
    about = _read(home / "about.json")
    if about:
        about.update(wishes=wishes(template), plan=_plan(template), lines=_lines(template), **waiting)
        _write(home / "about.json", about)


def take(chat_folder: str | Path, template: dict) -> dict:
    """What the game gets: the approved screen, or a fresh one with the wishes in it. Never raises, always an answer."""
    try:
        root = place(chat_folder)
        have = stored(chat_folder)
        spec, done, left = renewed(have, template)
        failed = [wish for wish in (have or {}).get("open") or [] if wish not in have["untried"]]
        untried = [wish for wish in left if wish not in failed]     # also one from the moment of the approval, which nobody has drawn
        if have and spec == have["spec"]:
            with _alone(root):
                now, about = _read(root / "current.json"), _read(have["file"].with_name("about.json"))
                _write(have["file"].with_name("about.json"), {**about, "done": done or have["done"], "open": left, "untried": untried,
                                                              "wishes": wishes(template)})
                _write(root / "current.json", {**now, "taken": now.get("taken") or utcnow()})
            return stored(chat_folder) or have
        pictures = {} if have is None or _seen(spec) != _seen(have["spec"]) else {"play": have["picture"], **have["menus"]}
        return put(chat_folder, template, spec, by="build", done=done, open=left, untried=untried, taken=True,
                   pictures={name: path for name, path in pictures.items() if path}, backdrop=(have or {}).get("backdrop"))
    except Exception:  # noqa: BLE001 - a full disk or a broken file: the game still gets its screen
        spec = _plan(template)
        return {"spec": spec, "theme": spec.get("theme"), "version": 0, "by": "build", "wishes": wishes(template), "open": wishes(template),
                "untried": [], "back_to": None, "done": [], "plan": spec, "lines": {}, "taken": utcnow(), "backdrop": None, "file": None, "picture": None, "menus": {}}


# ---------------------------------------------------------------------------
# A wish by its words, without any AI
# ---------------------------------------------------------------------------

_LOOKS_LIKE = re.compile(r"\b(?:look|looks|style|theme|feel|more like|less like|kind of)\b", re.I)
_CLOCK = re.compile(r"\b(?:clock|timer|countdown|time)\b", re.I)
# "No time limit" is a rule of the game, not something to read on the screen.
_A_RULE = re.compile(r"\btime (?:limit|pressure)s?\b|\bdeadlines?\b", re.I)
_GET = re.compile(r"\b(?:bring|get|put|give|show|add|want|need|have|see|display|where(?:'s| is| are))\b", re.I)
_BACK = re.compile(r"\b(?:back|again|as (?:it|they) (?:was|were)|like before)\b", re.I)
_UNDO = re.compile(
    r"\bundo\b|\brevert\b|\bgo back\b|\b(?:put|bring|change|turn|take|set|make|have) (?:it|that|this|them|everything|all(?: of it)?)(?: all)?\s+"
    r"(?:back|(?:like|as|how|the way) (?:it|that|they) (?:was|were))\b|\b(?:as|how|like|the way) (?:it|that|they|everything) (?:was|were|looked)\b"
    r"|\bthe (?:one|version|screen|picture) before(?=\s*(?:[.,!]|$|was|were|that|this|please|it\b))|\b(?:previous|earlier|old) (?:one|version|screen|picture)\b|\bbetter before\b|\blike before\b", re.I)


def by_words(spec: dict, wish: str, template: dict | None = None, *, an_ai_can_try: bool = False,
             older: list[dict] = ()) -> tuple[dict, list[str], list[str]]:
    """A wish done by reading its words: (spec, what was done in plain sentences, the parts nobody could do that way).
    With ``an_ai_can_try`` "it has that look already" is no answer yet: somebody with taste may do more.
    ``older``: the screens before this one, newest first, for "bring the map back"."""
    now, done, left = hud_designer._read_wish(spec, wish, template)
    open_parts = []
    for part in left:
        after, said = _without_the_clock(now, part) or _back_again(now, part, template, older) or _another_look(now, part) \
            or hud_info.wish(now, part, template or {}) or _there_already(now, part) or (now, "")
        if said and not (an_ai_can_try and after is now and _LOOKS_LIKE.search(part)):
            now = after
            done.append(said)
        else:
            open_parts.append(part)
    return now, done, open_parts


def is_about(chat_folder: str | Path, text: str, template: dict) -> bool:
    """Is this sentence a wish about the screen and nothing else, as far as its words say? For a talk without an AI: whatever is
    taken here never reaches the game itself."""
    have = stored(chat_folder)
    if have is None or len(text) > 300 or text.rstrip().endswith("?") or _A_RULE.search(text):
        return False
    if re.search(r"\b(?:on|of|from|to|in)\s+(?:the\s+|my\s+|a\s+)?(?:corner of\s+(?:the\s+|my\s+)?)?screen\b", text, re.I):
        return True
    if _means_the_game(text, template):
        return False
    if _is_undo(have["spec"], text):
        return have["version"] > 1
    _spec, done, left = by_words(have["spec"], text, template, older=_older(chat_folder, have))
    return bool(done or left) and all(_nothing_there(have["spec"], part) for part in left)


_ON_THE_SCREEN = re.compile(r"\b(?:screen|selected|bars?|plate|picture|portrait|sign|icon|number|counter|letters|text|health|corner|radar|mini-?map)\b", re.I)


def _means_the_game(text: str, template: dict) -> bool:
    """ "Make the tanks bigger", "make the map of the desert bigger": somebody or a place of the game, not what is drawn over it."""
    if re.search(r"\b(?:first|second|third|fourth|last|next|every|each|new|other|whole) (?:map|level)\b|\bmaps?\s+(?:of|with|where|that|called)\b|\bmaps\b", text, re.I):
        return True
    places = " ".join(str(row.get("name") or "") for row in ((template.get("world") or {}).get("maps") or []))
    said = {word.rstrip("s") for word in hud_plan.telling(text)}
    if said & {word.rstrip("s") for word in hud_plan.telling(places) if word not in ("map", "small", "drone")}:
        return True
    cast = " ".join(f"{row.get('name') or ''} {str(row.get('role') or '').replace('-', ' ')}" for row in ((template.get("cast") or {}).get("items") or []))
    return bool(said & {word.rstrip("s") for word in hud_plan.telling(cast)}) and not _ON_THE_SCREEN.search(text)


def _is_undo(spec: dict, line: str) -> bool:
    """ "Undo that", "put it back how it was": the version before, unless one thing is named."""
    return bool(_UNDO.search(line)) and hud_designer._wished(spec, line)[0] is None and not re.search(
        r"\b(?:the|my) (?!one\b|last\b|old\b|previous\b|way\b|screen\b|picture\b|version\b|change\b|earlier\b)\w+ back\b", line, re.I)


def _older(chat_folder: str | Path, have: dict | None) -> list[dict]:
    """The screens before this one, newest first."""
    rows = [stored(chat_folder, number) for number in range((have or {}).get("version") or 0, 0, -1)][1:] if have else []
    return [row["spec"] for row in rows if row]


def _version_before(chat_folder: str | Path, have: dict) -> dict | None:
    """What stood there before the last change. A second "undo" goes one further back."""
    for number in range(int(have.get("back_to") or have["version"]) - 1, 0, -1):
        old = stored(chat_folder, number)
        if old and _seen(old["spec"]) != _seen(have["spec"]) and _same_game(old, have["plan"]):
            return old
    return None


def _undone(old: dict, have: dict, template: dict) -> tuple[dict, dict, list[str], list[str]]:
    """The version before, with what the template has learned since: (spec, change of the lines, wishes to forget, wishes that count again)."""
    lines = {"gone": [], "changed": {}, "back": []}
    for key in ("hud", "menus"):
        was, now = old["lines"].get(key) or [], have["lines"].get(key) or []
        lines["gone"] += [line for line in now if line not in was]
        lines["back"] += [[key, number, line] for number, line in enumerate(was) if line not in now]
    before = {**template, "screen": {**(template.get("screen") or {}), **with_lines(template, lines)}}
    spec = _merged(old["plan"], _plan(before), old["spec"])
    spec = hud_designer.clean(spec, before=old["spec"]) if spec != old["spec"] else spec
    return spec, lines, [wish for wish in have["wishes"] if wish not in old["wishes"]], [wish for wish in old["wishes"] if wish not in wishes(template)]


def _back_again(spec: dict, part: str, template: dict | None, older: list[dict]) -> tuple[dict, str] | None:
    """ "Bring the map back", "show a map": what stood there before, or what a game like this usually has, when it is not there now."""
    if template is None or not (_GET.search(part) or _BACK.search(part)) or hud_designer._AWAY.search(part) or hud_designer._NOT.search(part) \
            or _LOOKS_LIKE.search(part) or len(part.split()) > 9:
        return None
    place, rest = hud_plan._where(part)
    if not place and (to := hud_designer._TO_PLACE.search(part)):
        place, rest = (to[1] or to[2]).lower(), part[:to.start()]
    sources = [*older, hud_plan.plan(template)]
    clocks = [widget["sample"]["clock"] for source in sources for widget in source["play"]
              if widget["type"] == "objectives" and (widget.get("sample") or {}).get("clock")] if _CLOCK.search(rest) else []
    goal = next((widget for widget in spec["play"] if widget["type"] == "objectives"), None)
    if clocks and goal and not (goal.get("sample") or {}).get("clock"):
        return hud_designer._apply(spec, {"set": {goal["id"]: {"sample": {"clock": clocks[0]}}}}), "The clock is back, beside your goal."
    here = hud_designer._wished(spec, rest)[0]
    if here is not None and not _BACK.search(part):
        return None
    for number, source in enumerate(sources):
        widget, item = hud_designer._wished(source, rest)
        if widget is None or widget["type"] in ("message", "log", "boss"):
            continue
        gone = item or widget
        if gone["id"] in hud_designer._all_ids(spec):
            if here is None or not _UNDO.search(part):
                continue
            now = hud_designer._find(spec, gone["id"])          # "put the map back where it was"
            fields = {key: gone.get(key) for key in ("anchor", "size", "width", "row", "big") if gone.get(key) != now.get(key)}
            if not fields:
                continue
            return hud_designer._apply(spec, {"set": {gone["id"]: fields}}), f"Put the {hud_designer._called_here(widget, item, part)} back how it was."
        stands = {"left": "bottom-left", "right": "bottom-right", "center": "top"}.get(place, place) or widget["anchor"]
        group = next((row for row in spec["play"] if item and row["type"] == widget["type"] and (row["id"] == widget["id"] or not place)
                      and len(row.get("items") or []) < 4), None)
        if group is not None:
            change, stands = {"set": {group["id"]: {"items": [*(group.get("items") or []), deepcopy(item)]}}}, group["anchor"]
        else:
            new = {**deepcopy(widget), "anchor": stands}
            new = {**new, "items": [deepcopy(item)]} if item and widget["type"] != "vital" else new
            change = {"add": [new]}
        after = hud_designer._apply(spec, change)
        if gone["id"] in hud_designer._all_ids(after):
            called, where = hud_designer._called_here(widget, item, part), stands.replace("-", " ")
            return after, f"The {called} is back, at the {where}." if number < len(older) else f"Added the {called} at the {where}."
    return (spec, f"The {hud_designer._called_here(here, None, part)} is on your screen already.") if here is not None and re.search(r"\bback\b", part, re.I) else None


def _without_the_clock(spec: dict, part: str) -> tuple[dict, str] | None:
    """The clock is no widget of its own: it stands in the plate with the goals."""
    if not (hud_designer._AWAY.search(part) and _CLOCK.search(part)) or _A_RULE.search(part):
        return None
    for widget in spec["play"]:
        if widget["type"] == "objectives" and (widget.get("sample") or {}).get("clock"):
            return hud_designer._apply(spec, {"set": {widget["id"]: {"sample": {"clock": None}}}}), "Took away the clock."
    return None


def _another_look(spec: dict, part: str) -> tuple[dict, str] | None:
    """ "More like a war game": the look whose words fit best."""
    if not _LOOKS_LIKE.search(part) or hud_designer._AWAY.search(part) or re.search(r"\bless like\b", part, re.I):
        return None
    import hud_art
    # "War" alone says enough here; in a template it is one word among many.
    points = hud_art._scores({"idea": {"one_line": re.sub(r"\bwars?\b", "war military", part, flags=re.I)}})
    best = max(points, key=lambda key: points[key])
    if points[best] < 2:
        return None
    look = hud_plan._looks().get(best)
    if not look or not look.get("available", True):
        return None
    if best == spec["theme"]:
        return spec, "The screen already has the look I would choose for that."
    return hud_designer._apply(spec, {"theme": best}), "Gave the screen another look."


def _there_already(spec: dict, part: str) -> tuple[dict, str] | None:
    """ "Move the map to the left" where it stands on the left: said, instead of "I couldn't do that"."""
    place, rest = hud_plan._where(part)
    if not place and (to := hud_designer._TO_PLACE.search(part)):
        place, rest = (to[1] or to[2]).lower(), part[:to.start()]
    if place not in ("left", "right", "top", "bottom") or not re.search(r"\b(?:move|put|place|shift)\b", part, re.I):
        return None
    widget, item = hud_designer._wished(spec, rest)
    if widget is None or place not in widget["anchor"].split("-"):
        return None
    called = str((item or {}).get("name") or hud_designer._name(widget).split(' "')[0][4:]).lower()
    where = f"on the {place}" if place in ("left", "right") else f"at the {place}"
    return spec, f"The {called} is {where} already."


def _nothing_there(spec: dict, part: str) -> str:
    """ "No clock" where there is no clock: said, instead of "I couldn't do that"."""
    if not hud_designer._AWAY.search(part):
        return ""
    known = [words for _name, words in hud_designer._WISH_NAMES] + [row[0] for row in hud_plan._NUMBERS.values() if row[0]] + ["clock|timer"]
    named = next((found for words in known if (found := re.search(rf"\b(?:{words})\b", part, re.I))), None)
    if named and hud_designer._wished(spec, named[0])[0] is not None:
        return ""                       # it is there, so this sentence means something else
    return f"There is no {named[0].lower()} on your screen, so there was nothing to take away." if named else ""


# ---------------------------------------------------------------------------
# A changed template: only what it touches is new
# ---------------------------------------------------------------------------

_GONE = object()
# How something stands and looks was chosen for this screen, by a wish or a designer; the words come from the template.
_LAYOUT = frozenset("anchor size width row column shape style bar tone hidden big lines slots low layout primary shows see_through columns theme".split())


def _merged(base: Any, theirs: Any, ours: Any, key: str = "") -> Any:
    """``ours`` with everything that differs between ``base`` and ``theirs``, the plans of the old and the new template."""
    if theirs == base or theirs == ours or ours is _GONE and base is not _GONE:
        return ours             # also: what a wish took away stays away
    if ours == base:
        return theirs
    if isinstance(theirs, dict) and isinstance(ours, dict):
        base = base if isinstance(base, dict) else {}
        out = {}
        for name in [*ours, *(name for name in theirs if name not in ours)]:
            value = _merged(base.get(name, _GONE), theirs.get(name, _GONE), ours.get(name, _GONE), name)
            if value is not _GONE:
                out[name] = value
        return out
    if isinstance(theirs, list) and isinstance(ours, list) and theirs + ours \
            and all(isinstance(row, dict) and row.get("id") for row in theirs + ours):
        rows = _merged({row["id"]: row for row in base if isinstance(row, dict) and row.get("id")} if isinstance(base, list) else {},
                       {row["id"]: row for row in theirs}, {row["id"]: row for row in ours})
        names = [row["id"] for row in ours if row["id"] in rows]
        order = [row["id"] for row in theirs]
        for name in (name for name in order if name in rows and name not in names):
            before = next((old for old in reversed(order[:order.index(name)]) if old in names), None)
            names.insert(names.index(before) + 1 if before else 0, name)
        return [rows[name] for name in names]
    return ours if key in _LAYOUT and ours is not _GONE else theirs


def renewed(have: dict | None, template: dict, *, with_wish: bool = False) -> tuple[dict, list[str], list[str]]:
    """The stored screen after a change of the template, with the wishes that are not in it yet: (spec, done, still open).

    ``with_wish``: the lines about the screen were changed together with a wish that is done separately, so they do not count twice.
    """
    planned, known = _plan(template), []
    if have and _same_game(have, planned):
        theirs = _plan(_as_it_was(have, template)) if with_wish and have["lines"] else planned
        ours = have["spec"]
        if ours.get("theme") != have["plan"].get("theme"):      # the look was chosen for this screen
            theirs = {**theirs, "theme": have["plan"]["theme"], "colors": have["plan"]["colors"]}
        spec = hud_info.follow(_merged(have["plan"], theirs, ours), have["plan"], theirs, template)
        spec = table_game.settled(spec, template, whole=not have["wishes"])        # also a screen from a designer who did not know the table yet
        spec = hud_designer.clean(spec, before=ours) if spec != ours else ours
        spec = spec if with_wish else _after_the_lines(spec, have, template, planned)
        known = have["wishes"]
    else:
        spec, have = planned, None
    done, left = [], []
    for wish in wishes(template) if not with_wish else []:
        if have and wish in have["open"]:
            left.append(wish)                   # tried before; the half of it that worked must not be done twice
        elif wish not in known:
            spec, did, could_not = by_words(spec, wish, template)
            done += did
            left += [wish] if could_not else []
    return spec, done, left


def _as_it_was(have: dict, template: dict) -> dict:
    """The template with those lines about the screen that this version of it was made from."""
    return {**template, "screen": {**(template.get("screen") or {}), **have["lines"]}}


_SEEN_NOW_AND_THEN = ("marks", "message", "prompt", "dialog", "log", "boss")


def _things(spec: dict, line: str) -> list[tuple[dict, dict, dict | None]]:
    """What on the screen answers a line of the template: [(what it asks for, widget, the number or bar in it)]."""
    kinds = {"bar": "vital", "number": "counters"}
    out = []
    for want in hud_plan._read_line(line):
        sort, value = kinds.get(want["kind"], want["kind"]), want["value"]
        if sort in _SEEN_NOW_AND_THEN:
            continue
        rows = [widget for widget in spec["play"] if widget["type"] == sort]
        if want["kind"] not in kinds:
            out += [(want, rows[0], None)] if rows else []
            continue
        words = {word.rstrip("s") for word in hud_plan.telling(want["words"])} - {"bar", "counter", "number", "meter"}
        words |= {value} if value else set()

        def fits(entry: dict) -> bool:
            said = f"{entry.get('id')} {entry.get('title') or ''} {entry.get('name') or ''}".lower().replace("_", " ")
            return bool(words & {word.rstrip("s") for word in re.findall(r"[a-z]+", said)})
        found = next(((widget, item) for widget in rows for item in widget.get("items") or [] if fits(item)), None) \
            or next(((widget, None) for widget in rows if widget["type"] == "vital" and fits(widget)), None)
        out += [(want, *found)] if found else []
    return out


def _after_the_lines(spec: dict, have: dict, template: dict, planned: dict) -> dict:
    """What the template says about the screen now counts: a thing whose line is gone goes too, also when a game of this kind
    usually has it; and one that a new line asks for comes, also when a wish took it away before."""
    was, now = have["lines"].get("hud") or [], _lines(template)["hud"]
    gone, new = [line for line in was if line not in now], [line for line in now if line not in was]
    for line in gone:
        still = [want for other in now for want in hud_plan._read_line(other)]
        said = {word.rstrip("s") for other in now for word in hud_plan.telling(other)}
        for want, widget, item in _things(spec, line):
            own = {word.rstrip("s") for word in hud_plan.telling(want["words"])}
            if own and own <= said or any(want["kind"] == other["kind"] and (want["kind"] not in ("bar", "number") or want["value"] and want["value"] == other["value"])
                                 for other in still):
                continue
            after = hud_designer._apply(spec, {"remove": [(item or widget)["id"]]})
            spec = after if after["play"] else spec
    for line in new:
        for _want, widget, item in _things(planned, line):
            wanted = item or widget
            if wanted["id"] in hud_designer._all_ids(spec) or any(found[0]["words"] == _want["words"] for found in _things(spec, line)):
                continue
            home = next((row for row in spec["play"] if item and row["id"] == widget["id"]), None)
            spec = hud_designer._apply(spec, {"set": {home["id"]: {"items": [*(home.get("items") or []), deepcopy(item)]}}} if home else
                                       {"add": [{**deepcopy(widget), **({"items": [deepcopy(item)]} if item and widget["type"] != "vital" else {})}]})
    return spec


def _same_game(have: dict, planned: dict) -> bool:
    """Is it still the same kind of game? If not, the screen is planned from the beginning. A plan by words with nothing on the play screen
    is a plan like any other: the design made from it stays (a German story lost its whole screen here)."""
    return bool(have["plan"]) and have["plan"].get("kind") == planned.get("kind")


def _seen(spec: dict) -> dict:
    """What a person would notice, without the map drawn in it as an example."""
    out = {key: value for key, value in deepcopy(spec).items() if key not in ("marks", "icons", "kind", "schema", "placed")}
    for widget in out["play"]:
        if widget.get("type") == "minimap":
            widget.pop("sample", None)
    for screen in out["screens"].values():
        for item in screen.get("items") or []:
            item.pop("map", None)
    return out


_PLACE_NAMES = {"top": "top middle", "bottom": "bottom middle"}


def outdated_lines(template: dict, before: dict, after: dict) -> dict:
    """What a wish has made untrue among the lines of the template about the screen: {"gone": [lines], "changed": {old: new},
    "instead": [a line for a template that has none left]}, {} for nothing. ``with_lines`` puts it into the template of that moment."""
    was = {row["line"] for row in hud_plan.not_shown(template, before)}
    gone = [row["line"] for row in hud_plan.not_shown(template, after) if row["line"] not in was]
    changed = {}
    for line in (template.get("screen") or {}).get("hud") or []:
        text = line
        for _want, widget, _item in _things(before, line) if line not in gone else ():
            now = next((row for row in after["play"] if row["id"] == widget["id"]), None)
            if now is not None and now["anchor"] != widget["anchor"]:
                text = _at_its_place(text, widget["anchor"], now["anchor"])
        if text != line:
            changed[line] = text
    return {"gone": gone, "changed": changed, "instead": hud_designer.in_words(after)[:2]} if gone or changed else {}


def _at_its_place(line: str, old: str, new: str) -> str:
    """ "Health in the top left" -> "Health in the top right". A line that names no place, or a true one, stays."""
    for anchor, pattern in hud_plan._PLACE:
        if anchor != old and anchor not in old.split("-") or anchor in new.split("-") and "-" not in anchor and anchor not in ("top", "bottom") or anchor == new:
            continue
        found = pattern.search(line)
        if not found:
            continue
        said = found[0]
        lead = re.match(r"\s*(?:(?:in|at|on|along|across)\s+(?:the\s+)?)?", said, re.I)[0]
        name = _PLACE_NAMES.get(new, new.replace("-", " "))
        lead = re.sub(r"\b(?:on|along|across)\b", "at", lead, flags=re.I)
        return line[:found.start()] + lead + (name.capitalize() if not lead.strip() and said[:1].isupper() else name) + line[found.end():]
    return line


def with_lines(template: dict, change: dict) -> dict:
    """The lines about the screen as they stand in this template, with a change from ``make`` in them: {"hud": [...], "menus": [...]}.
    A line that came meanwhile stays."""
    out = _lines(template)
    if not change:
        return out
    gone, changed = set(change.get("gone") or []), change.get("changed") or {}
    for key, rows in out.items():
        out[key] = [changed.get(line, line) for line in rows if line not in gone]
    for key, number, line in change.get("back") or []:
        if line not in out[key]:
            out[key].insert(number, line)
    if not out["hud"]:                          # they took away the last thing they had named
        out["hud"] = list(change.get("instead") or [])
    return out


# ---------------------------------------------------------------------------
# Drawing it
# ---------------------------------------------------------------------------

def can_draw() -> bool:
    """Is there a program that draws the picture, or something to build it with? Quick; builds nothing. DEX_DRAW=off says no (tests)."""
    if os.environ.get("DEX_DRAW", "").strip().lower() == "off":
        return False
    try:
        import bevy_adapter
        import hud_preview
        return hud_preview.ready() or bool(bevy_adapter.BevyAdapter().cargo_path)
    except Exception:  # noqa: BLE001 - whatever is wrong there, a talk about a game goes on
        return False


def first_time() -> bool:
    """The drawing program has to be built before the first picture, which takes minutes."""
    try:
        import hud_preview
        return not hud_preview.ready()
    except Exception:  # noqa: BLE001
        return False


def art_is_there(theme: str) -> bool:
    """Is the art of this look on this computer? Without it a screen gets plain frames."""
    import hud_art
    look = next((row for row in hud_art.themes() if row["id"] == theme), None)
    return look is None or bool(look["available"])


def make(chat_folder: str | Path, template: dict, *, wish: str = "", ask: Callable | None = None, look: Callable | None = None,
         rounds: int = 1, backdrop: str | Path | None = None, on_play: Callable[[dict], Any] | None = None,
         log: Callable[[str], None] = lambda _text: None, anew: bool = False) -> dict:
    """Plan or change the screen of this chat, draw it and keep it. Takes seconds to minutes; an AI, the engine or the art that
    fails only makes the result poorer.

    ``wish`` = what the person wants different now; it need not stand in the template yet. ``ask`` and ``look`` as in
    hud_designer.design. ``on_play(result)`` is called when the play screen is there and the menus are still being drawn.
    ``anew``: no AI has designed the screen there is, so it is made from the start.

    {"version": the newest one, "changed": is it another one than before, "done": [sentences], "not_done": [parts of the wish that
     were tried and did not work], "untried": [parts nobody could try, because no AI answered], "cannot": [why, from the AI],
     "code": [what of it only the code of the game can do: it is no loss, and the wish stays for the build],
     "lines": what changed in the lines of the template, for ``with_lines``, "forget": [wishes that no longer count],
     "remember": [wishes that count again], "again": the template has more to show, call it once more without a wish,
     "late": a wish from before worked now, "remarks": [sentences about letters, long names or missing art], "pictures": [names],
     "note": a sentence when there is no picture, "taken": a build has the screen already, "by"}
    """
    with _one_round(chat_folder), _at_work(chat_folder):
        have = stored(chat_folder)
        if have and have["taken"]:
            return _draw_taken(chat_folder, have, backdrop, log, wish)
        drawing, behind = can_draw(), str(backdrop) if backdrop and Path(backdrop).is_file() else None
        new_game = have is None or anew or not _same_game(have, _plan(template))
        asked = [line for line in wish.split("\n") if line.strip()]
        waiting = [line for line in have["untried"] if line in wishes(template) and line not in asked] if have and ask and not new_game else []
        undo = [line for line in asked if have and not new_game and _is_undo(have["spec"], line)]
        rest = [line for line in asked if line not in undo] + waiting
        start, done, left = renewed(have, template, with_wish=bool(rest or undo))
        lines, forget, remember, back_to = {}, [], [], None
        if undo:
            old = _version_before(chat_folder, have)
            if old:
                start, lines, forget, remember = _undone(old, have, _as_it_was(have, template))
                done, back_to = ["Put it back how it was before."], old["version"]
            else:
                done = ["This is the first one, there is nothing before it."]
            forget = [*forget, *undo]
        left = [line for line in left if line not in rest]
        same_picture = have is not None and (have["picture"] is not None or not drawing) and have["backdrop"] == behind
        worked = {"done": done, "failed": [], "untried": [], "parts": {}, "cannot": [], "code": []}
        if not new_game and not rest and not (undo and back_to) and same_picture and _seen(start) == _seen(have["spec"]):
            template = _without_wishes(template, forget, remember)
            worked["untried"] = [line for line in left if line not in have["open"]]
            _up_to_date(chat_folder, template if not undo else _as_it_was(have, template), have["version"], _still_open(have, template, worked))
            return _result(have, changed=False, worked=worked, forget=forget)
        with tempfile.TemporaryDirectory(prefix="dex-screen-", ignore_cleanup_errors=True) as folder:
            by = (have or {}).get("by") or "plan"
            work = _Work(Path(folder), template, behind, drawing, log, [have["spec"], *_older(chat_folder, have)] if have and not new_game else [])
            if new_game:
                made = work.design(None, "", ask, look, rounds)
                by, known = made["report"]["by"], wishes(template)
                if have:                        # another kind of game: what they said about the old screen counts where its words still mean something
                    forget = [line for line in known if line not in asked and not _still_means(made["spec"], line)]
                    known = [line for line in known if line not in forget]
                away = "\n".join(_not_there(template))
                away = [away] if away and by_words(made["spec"], away, template)[1] else []
                rest = [*away, *known, *(line for line in asked if line not in known)]
            before = made["spec"] if new_game else start
            if rest:
                made, worked = work.wish(before, rest, ask)
                worked["done"] = done + worked["done"]
                by = "ai" if made["report"]["by"] == "ai" else by
            elif not new_game:
                made = work.design(start, "", None, None, 0, hud_designer._smaller(start, _plan(template)))
                worked["untried"] = [line for line in left if line not in have["open"]]
            spec = made["spec"]
            result = {"late": bool(waiting) and not asked and bool(worked["done"]), "again": bool(have and not new_game and (rest or undo)
                      and _lines(template) != {**_lines(template), **have["lines"]}), "remarks": _remarks(made["report"]["problems"], spec)}
            if have and not new_game:
                forget = [*forget, *_made_up_for(have["spec"], spec, template, asked)]
            if not new_game and rest and not back_to and same_picture and _seen(spec) == _seen(have["spec"]):
                _up_to_date(chat_folder, _as_it_was(have, template), have["version"], _still_open(have, template, worked, rest))
                return _result(have, changed=False, worked=worked, forget=forget, remember=remember, **result)
            if rest:
                more = outdated_lines({**template, "screen": {**(template.get("screen") or {}), **with_lines(template, lines)}}, before, spec)
                lines = {**more, "back": lines.get("back") or [], "gone": [*(lines.get("gone") or []), *more["gone"]]} if more else lines
            # The lines that came together with a wish are looked at in the next round, on their own.
            told = _without_wishes(template if new_game or not (rest or undo) else _as_it_was(have, template), forget, remember)
            told = {**told, "screen": {**(told.get("screen") or {}), **with_lines(told, lines)}}
            shown = {name: made["report"]["pictures"][key] for name, key in (("play", "play"), ("main_menu", "menu"))
                     if made["report"]["pictures"][key] and Path(made["report"]["pictures"][key]).stem == name}
            now = put(chat_folder, told, spec, by=by, done=worked["done"], pictures=shown, backdrop=behind, unless_taken=True, back_to=back_to,
                      **_still_open(None if new_game else have, template, worked, rest))
            if now is None:                     # a build was faster: the chat shows what that one took
                return _draw_taken(chat_folder, stored(chat_folder), backdrop, log, wish)
            result = _result(now, changed=True, worked=worked, lines=lines, forget=forget, remember=remember, **result)
            if now["picture"]:
                if on_play:
                    on_play(result)
                result["pictures"] = work.menus(spec, chat_folder, now["version"], result["pictures"])
            return result


def _without_wishes(template: dict, forget: list[str], remember: list[str] = ()) -> dict:
    rows = [line for line in [*remember, *wishes(template)] if line not in forget]
    return {**template, "screen": {**(template.get("screen") or {}), "wishes": list(dict.fromkeys(rows))}}


def _made_up_for(before: dict, after: dict, template: dict, new: list[str]) -> list[str]:
    """Earlier wishes that no longer count: "make the map bigger" after "make the map smaller", "no map" once there is a map again."""
    there, was = set(hud_designer._all_ids(after)), set(hud_designer._all_ids(before))
    mine: dict = {(name, "there"): name in there for name in there ^ was}
    for line in new:
        mine |= hud_designer.touches(before, line, template) | hud_designer.touches(after, line, template)
    out = []
    for line in wishes(template):
        if line in new:
            continue
        now = hud_designer.touches(after, line, template)
        if hud_designer._covers(mine, now or hud_designer.touches(before, line, template)) \
                or now and all(aspect == "there" and value is False and name in there for (name, aspect), value in now.items()):
            out.append(line)
    return out


def _still_means(spec: dict, wish: str) -> bool:
    """After the change to another kind of game: is there still something on the screen that this wish names?"""
    widget, item = hud_designer._wished(spec, wish)
    if widget is None:
        return False
    said = {word.rstrip("s") for word in hud_plan.telling(wish) if word not in hud_designer._WISH_VERBS}
    kinds = {"minimap": "map radar minimap", "objectives": "goal objective mission", "abilities": "ability slot", "hotbar": "tool bag item", "reticle": "crosshair sight"}
    called = " ".join([kinds.get(widget["type"], ""), *hud_plan._in_the_picture(item or {key: widget.get(key) for key in ("id", "title")})]).lower()
    return bool(said & {word.rstrip("s") for word in re.findall(r"[a-z]+", called)})


def _remarks(problems: list[dict], spec: dict) -> list[str]:
    """What the drawing showed about their own words: letters that the font does not have, and names that are too long."""
    out = []
    if any(row["kind"] == "missing letters" for row in problems):
        out.append("Some letters of your language are missing in the picture: the lettering of this look doesn't have them. "
                   "The game would look the same, so names in plain Latin letters are safer.")
    names = {str(screen.get("title") or "") for name, screen in spec["screens"].items() if name == "main_menu"} | {
        str(row.get("name") or "") for widget in spec["play"] if widget["type"] == "objectives" for row in (widget.get("sample") or {}).get("rows") or []}
    long = [row["kind"][5:] for row in problems if row["kind"].startswith("cut: ") and row["kind"][5:] in names]
    if long:
        out.append(f'"{long[0]}" is too long for its place and gets cut off. A shorter name would fit.')
    return out


def _result(have: dict, *, changed: bool, worked: dict, lines: dict | None = None, forget: list = (), remember: list = (),
            late: bool = False, again: bool = False, remarks: list = ()) -> dict:
    names = (["play"] if have["picture"] else []) + list(have["menus"])

    def said(rows: list[str]) -> list[str]:
        return list(dict.fromkeys(part for line in rows for part in worked["parts"].get(line) or [line]))
    remarks = [*remarks, *([] if art_is_there(str(have["theme"] or "")) else [PLAIN_ART])]
    return {"version": have["version"], "changed": changed, "done": list(dict.fromkeys(worked["done"])), "not_done": said(worked["failed"]),
            "untried": said(worked["untried"]), "cannot": list(worked["cannot"]), "code": list(worked["code"]), "lines": lines or {}, "forget": list(dict.fromkeys(forget)),
            "remember": list(remember), "late": late, "again": again, "remarks": remarks, "pictures": names,
            "note": "" if have["picture"] else NO_PICTURE, "taken": bool(have["taken"]), "by": have["by"]}


def _draw_taken(chat_folder: str | Path, have: dict, backdrop: str | Path | None, log: Callable, wish: str = "") -> dict:
    """The build has its screen already: nothing changes any more, but it can still be shown. A wish from the very last moment is
    in it when the build could do it (see ``prepare``)."""
    asked = [line for line in wish.split("\n") if line.strip()]
    worked = {"done": have["done"] if have["by"] == "build" and any(line in have["wishes"] and line not in have["open"] for line in asked) else [],
              "failed": [line for line in have["open"] if line not in have["untried"]], "untried": have["untried"], "parts": {}, "cannot": [], "code": []}
    if have["picture"] is None and can_draw():
        with tempfile.TemporaryDirectory(prefix="dex-screen-", ignore_cleanup_errors=True) as folder:
            behind = str(backdrop) if backdrop and Path(backdrop).is_file() else None
            work = _Work(Path(folder), {}, behind, True, log)
            work.menus(have["spec"], chat_folder, have["version"], [], ["play", *menu_names(have["spec"])])
        have = stored(chat_folder, have["version"]) or have
        return _result(have, changed=have["picture"] is not None, worked=worked)
    return _result(have, changed=False, worked=worked)


def menu_names(spec: dict) -> list[str]:
    """The menus worth showing, in the order a player meets them."""
    names = [name for name in spec["screens"] if name not in ("pause", "settings", "defeat") and not re.search(r"_[2-9]$", name)]      # one sheet of the rules shows how the others look
    rank = {"main_menu": 0, "map_select": 1, "victory": 9}
    return sorted(names, key=lambda name: rank.get(name, 5))[:MOST_MENUS]


def menu_title(name: str) -> str:
    usual = {"play": "While playing", "main_menu": "The main menu", "map_select": "Choosing a map", "victory": "The end of a round",
             "loadout": "Before you start"}
    return usual.get(name) or name.replace("_", " ").capitalize()


def _has_a_place(spec: dict, line: str, work: list[str]) -> bool:
    """Can the code of the game do this with what is on the screen? With a short message always, with a thing that is there and only comes
    and goes, and with what the AI names by its id ("map: hide it while the bag is open"). In doubt it cannot."""
    if hud_answers.only_a_line(line) or hud_designer._FOR_A_WHILE.search(line) and _still_means(spec, line):
        return True
    there = set(hud_designer._all_ids(spec))
    return any(row.split(":")[0].strip(" \"'`") in there for row in work if ":" in row)


def _said_no(line: str, cannot: list[str]) -> bool:
    """Has the AI said of this wish that it cannot be? Then that is what the owner reads."""
    return bool(set(hud_plan.telling(line)) & set(hud_plan.telling(" ".join(cannot))) - hud_designer._WISH_VERBS)


class _Work:
    """One round of drawing in a folder that is thrown away afterwards."""

    def __init__(self, folder: Path, template: dict, backdrop: str | None, drawing: bool, log: Callable, older: list[dict] = ()):
        self.folder, self.template, self.backdrop, self.drawing, self.log, self.count = folder, template, backdrop, drawing, log, 0
        self.older = list(older)

    def design(self, start: dict | None, wish: str, ask: Callable | None, look: Callable | None, rounds: int, keep: set[str] = frozenset(),
               *, ready: tuple | None = None, draw: bool = True) -> dict:
        self.count += 1
        began = time.monotonic()
        made = hud_designer.design(self.template, ask, wish=wish, start=start, look=look, rounds=rounds, backdrop=self.backdrop, ready=ready,
                                   render=render if self.drawing and draw else None, work_dir=self.folder / str(self.count), keep=keep)
        report = made["report"]
        self.log(f"screen: {report['by']}, {report['calls']} call(s), {time.monotonic() - began:.0f}s, wish {wish!r}, done {report['done']}, "
                 f"trouble {report['trouble']}, still wrong {[row['what'] for row in report['problems']][:6]}")
        return made

    def wish(self, start: dict, asked: list[str], ask: Callable | None) -> tuple[dict, dict]:
        """(what design returned, {"done": [sentences], "failed": [lines], "untried": [lines], "parts": {line: what is open of it}, "cannot", "code"}).

        What the words say is done first, and an AI gets only the rest: so nothing gets lost in a long list."""
        ready, done, parts = start, [], {}
        larger = hud_designer._smaller(start, _plan(self.template))     # by an earlier wish: it does not shrink again when others need room
        for line in hud_designer.that_count(start, "\n".join(asked), self.template):
            ready, said, left = by_words(ready, line, self.template, an_ai_can_try=bool(ask), older=self.older)
            done += said
            nothing = {part: _nothing_there(start, part) for part in left if not ask or len(part.split()) < 5}
            done += [text for text in nothing.values() if text]
            left = [part for part in left if not nothing.get(part)]
            if left:
                parts[line] = left if said else [" ".join(line.split())]
        if ask and parts and not done:          # nothing for the words: straight to the AI
            made = {"spec": start, "report": {"done": [], "by": "plan"}}
        else:
            made = self.design(start, "\n".join(asked), None, None, 0, larger, ready=(ready, done, []), draw=not (ask and parts))
        out = {"done": made["report"]["done"], "failed": [], "untried": list(parts), "parts": parts, "cannot": [], "code": []}
        if done and not out["done"]:            # it was tried and measured, and it made the screen worse
            out["untried"] = asked
            parts.update({line: [" ".join(line.split())] for line in asked})
            if ask is None:
                return made, {**out, "failed": asked, "untried": []}
        if ask is None or not out["untried"]:
            return made, out
        kept, open_lines, by_ai, without = larger | hud_designer._smaller(made["spec"], start), out["untried"], False, []
        for _again in range(2):                 # once more for what the AI left out of a long list
            texts = {line: line if parts[line] == [" ".join(line.split())] else
                     f'{"; ".join(parts[line])} (the whole sentence was: "{" ".join(line.split())}"; the rest of it is done)' for line in open_lines}
            made = self.design(made["spec"], "\n".join(texts.values()), ask, None, 0, kept, ready=(made["spec"], [], list(texts.values())))
            report = made["report"]
            if report["away"]:
                return made, {**out, "failed": without, "untried": open_lines}
            cannot, work = report.get("cannot") or [], report.get("code") or []
            out["done"], out["cannot"], out["code"] = out["done"] + report["done"], out["cannot"] + cannot, out["code"] + work
            by_ai = by_ai or report["by"] == "ai"
            tried = report["by"] == "ai" or bool(cannot or work)
            if work:                            # work for the code needs a place on the screen, or nobody will ever see it
                marks = report.get("marks") or {}
                homeless = [line for line in open_lines if texts[line] not in report["missed"] and (not report["done"] or marks.get(texts[line]) == "code")
                            and marks.get(texts[line]) != "cannot" and not _has_a_place(made["spec"], "; ".join(parts[line]), work) and not _said_no(line, cannot)]
                without += homeless
                open_lines = [line for line in open_lines if line not in homeless]
            open_lines = [line for line in open_lines if not tried or texts[line] in report["missed"]]
            if not open_lines or not tried:
                break
        made["report"]["by"] = "ai" if by_ai else made["report"]["by"]
        return made, {**out, "failed": [*without, *open_lines], "untried": []}

    def menus(self, spec: dict, chat_folder: str | Path, version: int, have: list[str], names: list[str] | None = None) -> list[str]:
        """The pictures that are not there yet. A picture that fails is left out."""
        import hud_art
        wanted = [name for name in (names or menu_names(spec)) if name not in have]
        if not wanted or not self.drawing:
            return have
        here = self.folder / "menus"
        try:
            hud_art.install(spec["theme"], spec, here / "assets")
            render_many(spec, here / "assets", [
                {"screen": name, "size": (1920, 1080), "backdrop": self.backdrop, "png": here / f"{name}.png"} for name in wanted])
            return add_pictures(chat_folder, version, {name: here / f"{name}.png" for name in wanted})
        except Exception as exc:  # noqa: BLE001 - the play screen is there, that is what counts
            self.log(f"screen: the pictures of {wanted} failed: {type(exc).__name__}: {str(exc)[:600]}")
            return have


# ---------------------------------------------------------------------------
# Part 2: the build (BUILD)
# ---------------------------------------------------------------------------
#
# Every text here is made from the hud.json of the game itself, so it is right for every job, repair and later change:
#
#     prepare(...)       before the first job: the approved screen goes into <project>/Bevy/assets/hud
#     for_architect(...) for_coder(...) for_reviewer(...)     what each helper has to know about it
#     drawn_by_hand(...) code that paints a screen of its own next to it is sent back
#     faults(...)        what the game never fills and which buttons do nothing, with the exact calls
#     change(...)        "make the map bigger" on a finished game: done in the file, without a job for the coder
#
# A game without assets/hud/hud.json has a screen of its own: nothing here touches it, and its coder never hears of the kit.

IN_THE_GAME = "assets/hud"              # below the folder of the Bevy project
_NEVER_CHECKED = ("message", "prompt", "reticle")       # they come and go, or work without a call
_NEVER_TOLD = ("dialog", "log")          # empty for a long time in a good game, so a running game does not report them (hud.rs.tmpl, `empty`)
_DONE_BY_THE_HOST = ("quit", "exit", "quit_game", "exit_game", "quit_to_desktop", "full_screen",
                     "music_volume", "sound_volume", "effects_volume", "voice_volume", "master_volume", "volume")


def _bevy(project_dir: str | Path) -> Path:
    return Path(project_dir) / "Bevy"


def of_the_game(root: str | Path) -> dict | None:
    """hud.json of a Bevy project, or None for a game with a screen of its own. ``root`` = the folder with Cargo.toml."""
    spec = _read(Path(root) / IN_THE_GAME / "hud.json")
    return spec if isinstance(spec.get("play"), list) and isinstance(spec.get("screens"), dict) else None


def install(root: str | Path, spec: dict) -> None:
    """The screen with its art. hud.json comes last: a game never has a screen without its signs."""
    import hud_art
    folder, theme = Path(root) / IN_THE_GAME, str(spec.get("theme") or "")
    folder.mkdir(parents=True, exist_ok=True)
    if art_is_there(theme) or _read(folder / "theme.json").get("theme") != theme:      # never plain frames over the right ones
        hud_art.install(theme, spec, folder)
    _write(folder / "hud.json", spec)


# A build never begins with a bare plan. So long it may take to design the screen first, and so long it waits for the chat that is at it.
SECONDS_TO_DESIGN = 720
SECONDS_TO_WAIT = 420
_SECONDS_AT_WORK = 1500                 # a mark older than this was left by a program that is gone


@contextlib.contextmanager
def _at_work(chat_folder: str | Path):
    """Says so in the chat's folder while the screen is being made: the build is a program of its own and waits for the end."""
    mark = place(chat_folder) / f"at-work-{uuid.uuid4().hex[:8]}"
    with contextlib.suppress(OSError):
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.write_text(utcnow(), encoding="utf-8")
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            mark.unlink()


def being_made(chat_folder: str | Path) -> bool:
    """Is somebody designing the screen of this chat right now?"""
    for mark in place(chat_folder).glob("at-work-*"):
        with contextlib.suppress(OSError):
            if time.time() - mark.stat().st_mtime < _SECONDS_AT_WORK:
                return True
    return False


def _designed(chat_folder: str | Path, template: dict, ask: Callable, look: Callable | None, log: Callable, going_on: Callable[[], Any],
              backdrop: str | Path | None) -> bool:
    """An AI makes the screen before the build takes it, as the talk would have done: measured, drawn and looked at. False when the
    screen there is was designed already. An AI that does not answer leaves the plan."""
    have, end = stored(chat_folder), time.monotonic() + SECONDS_TO_WAIT
    if have is None or have["by"] == "plan":
        while being_made(chat_folder) and time.monotonic() < end:       # approved while the chat was still at it
            going_on()
            time.sleep(2)
        have = stored(chat_folder)
    if have and (have["by"] != "plan" or have["taken"]):
        return False
    end = time.monotonic() + SECONDS_TO_DESIGN

    def in_time(answer: Callable) -> Callable:
        def one(*args: Any) -> str:
            if time.monotonic() > end:
                raise TimeoutError("no time left for the screen")
            return answer(*args)
        return one
    behind = (have or {}).get("backdrop") or backdrop
    make(chat_folder, template, ask=in_time(ask), look=in_time(look) if look else None, rounds=1 if look else 0, backdrop=behind, log=log, anew=True)
    going_on()
    return True


def prepare(project_dir: str | Path, engine: str, chat_folder: str | Path, template: dict, *, old_game: bool = False,
            ask: Callable | None = None, look: Callable | None = None, log: Callable[[str], None] = lambda _text: None,
            going_on: Callable[[], Any] = lambda: None, backdrop: str | Path | None = None) -> dict:
    """Once at the start of a build. ``old_game``: there is code from an earlier build already. ``ask``: an AI that designs the screen
    when nobody has yet, and tries once more what the chat could not try, because no AI answered or the approval came first. ``look``: the
    same AI, shown a picture. ``going_on`` raises when the build has to stop: then nothing is taken, and the next start does it all.

    {"kit": the game gets this screen, "open": [wishes nobody could do, that the chat has not told yet],
     "done": [sentences about wishes that worked only now], "plain": the art of the approved look is missing on this computer,
     "other": the owner saw a picture of this screen, and it looks different now, "bare": he wrote what he wants to see while playing, and
     nothing of it is on the screen}
    """
    root = _bevy(project_dir)
    if engine == "bevy" and old_game and not of_the_game(root):
        return {"kit": False, "open": [], "done": [], "plain": False, "other": False, "bare": False}
    before, here = stored(chat_folder), False
    if engine == "bevy" and ask and not old_game:
        try:
            here = _designed(chat_folder, template, ask, look, log, going_on, backdrop)
        except Exception as exc:  # noqa: BLE001 - the plan by words is there and says nothing wrong
            going_on()
            log(f"screen: it could not be designed before the build: {type(exc).__name__}: {exc}")
    chat = (before if here else stored(chat_folder)) or {}          # what did not work only now, nobody has said yet
    told = [wish for wish in chat.get("open") or [] if wish not in chat["untried"]]
    screen, done = take(chat_folder, template), []
    if engine == "bevy" and ask and screen["untried"]:
        try:
            screen, done = _tried_late(chat_folder, template, screen, ask, log)
        except Exception as exc:  # noqa: BLE001 - the approved screen is there, that is what counts
            log(f"screen: the late wishes failed: {type(exc).__name__}: {exc}")
    if engine == "bevy" and of_the_game(root) != screen["spec"]:
        install(root, screen["spec"])
        bevy_world.steps_anew(root, template)
    return {"kit": engine == "bevy", "open": [wish for wish in screen["open"] if wish not in told], "done": done,
            "plain": engine == "bevy" and not art_is_there(str(screen["theme"] or "")),
            "other": bool(engine == "bevy" and before and (before["by"] == "plan" or not _same_game(before, screen["plan"])) and before["picture"]
                          and _seen(before["spec"]) != _seen(screen["spec"])),
            "bare": engine == "bevy" and not screen["spec"]["play"] and bool(hud_plan.not_shown(template, screen["spec"]))}


def _tried_late(chat_folder: str | Path, template: dict, screen: dict, ask: Callable, log: Callable) -> tuple[dict, list[str]]:
    late = screen["untried"]
    with tempfile.TemporaryDirectory(prefix="dex-screen-", ignore_cleanup_errors=True) as folder:
        behind = screen["backdrop"] if screen["backdrop"] and Path(screen["backdrop"]).is_file() else None
        work = _Work(Path(folder), template, behind, can_draw(), log, _older(chat_folder, screen))
        made, worked = work.wish(screen["spec"], late, ask)
        still = [wish for wish in screen["open"] if wish not in late] + worked["failed"] + worked["untried"]
        if _seen(made["spec"]) == _seen(screen["spec"]):
            with _alone(place(chat_folder)):
                about = screen["file"].with_name("about.json") if screen["file"] else None
                if about:
                    _write(about, {**_read(about), "open": still, "untried": worked["untried"]})
            return {**screen, "open": still}, []
        shown = made["report"]["pictures"].get("play")
        now = put(chat_folder, template, made["spec"], by="build", done=worked["done"], open=still, untried=worked["untried"], taken=True,
                  pictures={"play": shown} if shown else {}, backdrop=behind)
        if now["picture"]:
            work.menus(made["spec"], chat_folder, now["version"], ["play"])
    return stored(chat_folder) or now, worked["done"]


def mend(project_dir: str | Path, template: dict) -> list[str]:
    """The names on the screen of a game that mean nothing to a player ("One short line"), taken off. Only DEX can do that: they stand in
    hud.json and no code of the game changes them. For a game from before the plan knew better; a good one stays as it is."""
    root = _bevy(project_dir)
    spec = of_the_game(root)
    if spec is None:
        return []
    code = {path.name: path.read_text(encoding="utf-8", errors="replace") for path in (root / "src/game").glob("*.rs")}
    clean, gone = hud_guard.tidy(spec, template, _words_in(code)[0])
    if gone:
        _write(root / IN_THE_GAME / "hud.json", clean)
    return gone


def _wished(project_dir: str | Path, chat_folder: str | Path) -> tuple[dict | None, Path | None, bool]:
    """(the screen to compare with, its picture, does DEX draw it in this game)"""
    kit, approved = of_the_game(_bevy(project_dir)), stored(chat_folder)
    if kit is None:
        return (approved["spec"], approved["picture"], False) if approved else (None, None, False)
    same = approved and _seen(approved["spec"]) == _seen(kit)
    return kit, approved["picture"] if same else None, True


def picture(project_dir: str | Path, chat_folder: str | Path) -> Path | None:
    """The approved picture of the screen, as long as it still shows what the game has."""
    return _wished(project_dir, chat_folder)[1]


# -- what the helpers are told -----------------------------------------------

def _items(spec: dict) -> list[tuple[str, dict]]:
    return [(name, item) for name, screen in spec["screens"].items() for item in screen.get("items") or [] if item.get("id")]


def _name(entry: dict) -> str:
    said = entry.get("name") or entry.get("title") or entry.get("text") or ""
    kinds = {"objectives": "Your goal", "minimap": "The map", "unit": "The selected unit", "hotbar": "What you carry"}
    return str(kinds.get(entry.get("type") or "") or said or str(entry.get("id") or "").replace("_", " ").capitalize())


def _filled_by_code(spec: dict) -> list[dict]:
    """Everything on the play screen that stays empty when no code calls it."""
    out = []
    for widget in spec["play"]:
        if widget["type"] in _NEVER_CHECKED:
            continue
        if widget["type"] not in ("abilities", "counters"):
            out.append(widget)
        out += widget.get("items") or []
    return [entry for entry in out if entry.get("id")]


def for_architect(project_dir: str | Path, *, change: bool = False) -> str:
    """For the plan of the work: what is there already, by id, and what is left to do for it."""
    spec = of_the_game(_bevy(project_dir))
    if spec is None:
        return ""
    code = {path.name: path.read_text(encoding="utf-8", errors="replace") for path in sorted((_bevy(project_dir) / "src").glob("game/**/*.rs"))}
    host, guided = _done_by_the_host(_bevy(project_dir), spec, code), host_flow.guides(_bevy(project_dir), code)
    lines = ["THE SCREEN OF THE GAME IS FINISHED", "DEX draws what is on the screen and every menu by itself, from a file the owner has approved. "
             "No job designs, draws or lays out a screen, and no job writes a list of keys. The coder's work is only to send the true "
             "values and to carry out the buttons, by these ids:",
             "While playing: " + "; ".join(f'{entry["id"]} ({_name(entry)})' for entry in _filled_by_code(spec)) + "."]
    for name, screen in spec["screens"].items():
        items = [f'{item["id"]}' + (f' ({item["type"]})' if item["type"] != "button" else "") for item in screen.get("items") or []
                 if item["type"] != "text" and item["id"] not in host]
        if (items or not guided) and name not in hud_info.all_of(spec):
            lines.append(f'Menu "{name}": ' + (", ".join(items) or "nothing to do") + ".")
    if guided:
        lines.insert(2, "DEX also turns the pages: title, pause, settings, credits, restart, back, the levels and what opens them, best results, the result, the question before a round is lost, the first steps of a new player. It "
                        "clears each round away and builds the next one with the game's own new_round. No job writes a phase, a pause or a menu for that.")
    text = "\n".join(lines)[:2600]
    if change:
        return f"{text}\n\n{_MORE_SCREEN}"
    first = "hands the rounds over with play_rounds and new_round," if guided else "opens the main menu, starts the game from it,"
    return (f"{text}\nEvery job names the ids it fills or carries out, next to the feature they belong to. The first job {first} "
            "fills the goal and the map. Together the jobs leave no id out: what nobody fills is "
            "missing on the screen, and a button nobody carries out is broken.")


_MORE_SCREEN = """SOMETHING NEW ON THE SCREEN
The coder cannot add anything to the screen or to a menu. When the change needs a new number, bar, button, menu or shop that is \
not among the ids above, say so in one more key of your JSON object, in one plain sentence: "screen": "a shop menu with three \
upgrades and their prices, opened by a button in the pause menu". DEX makes it before the coder starts and gives the coder the \
new ids. When nothing new is needed, leave the key out. A short message that comes when something happens and goes by itself (a warning, \
a report over the radio) needs nothing new: the coder has a call for it."""


def for_coder(root: str | Path, code: dict[str, str]) -> str:
    """The part of the coder's prompt about the screen: every id with its call, and what the code does not do yet."""
    spec = of_the_game(root)
    if spec is None:
        return ""
    guided = host_flow.done(root, spec, code) if host_flow.guides(root, code) else None
    lines = [hud_designer.code_brief(table_game.slim(root, spec), _done_by_the_host(root, spec), guided)]
    keys = "; ".join(f"{row[0]}: {row[1]}" for row in spec.get("controls") or [] if isinstance(row, list) and len(row) > 1)
    if keys:
        lines.append(f"- every key on that list has to work: {keys[:500]}")
    mine = {entry["id"] for entry in [*_filled_by_code(spec), *(item for _name, item in _items(spec))]}
    host = [name for name in _done_by_the_host(root) if name in mine]
    if host and not guided:                    # else the brief says already that the settings are DEX's
        lines.append(f"- DEX does {', '.join(host)} itself: no code for these")
    lines += [*first_steps.brief(root), *filter(None, [host_flow.ending(root), hud_info.for_coder(spec)])] if guided else []
    lines += filter(None, [table_game.for_coder(root, spec)])
    pages = {*hud_info.ids(spec), *hud_info.all_of(spec)}
    missing = [name for name in unnamed(root, spec, code) if name not in pages]
    if missing:
        closed = [name for name in missing if name in spec["screens"]]
        lines += ["", "NOT IN YOUR CODE YET. Every job adds what belongs to it, the last one leaves nothing here:",
                  "- ids: " + (", ".join(name for name in missing if name not in closed) or "none")[:900],
                  "- menus that nothing opens: " + (", ".join(closed) or "none")]
        lines += ["- " + text for text in _hand_over(code, spec)] if guided and not table_game.there(root) else []
    never = _never_told(root, spec, code)
    if code and (never["closed"] or never["set"]):
        lines += [] if missing else ["", "NOT IN YOUR CODE YET:"]
        lines += [f"- {row}" for row in _tell_them(never)]
    return "\n".join(lines)


def for_reviewer(project_dir: str | Path, chat_folder: str | Path, *, shown: bool, code: dict[str, str] | None = None) -> str:
    """How to compare the real game with the screen the owner approved. ``shown``: its picture is sent along."""
    spec, _picture, kit = _wished(project_dir, chat_folder)
    if spec is None:
        return ""
    lines = ["THE SCREEN OF THE GAME, as the owner approved it. This counts more than the lines about the screen in the template.",
             *(f"- {line}" for line in hud_designer.in_words(spec))]
    if shown:
        lines.append("Its picture is among the pictures. The world behind it, the numbers, the names and the map in it are only examples. "
                     "Compare it with the game: are the same things there, in the same places, in the same look? "
                     "And does the game show its own real numbers, the ones the facts of the test give, and not the examples?")
    lines.append("Something from this list that is missing while it applies, that stands somewhere else, or that shows a wrong or senseless "
                 "number or words that mean nothing to a player is a problem, bad 2. Things that come and go (a selected unit, a boss, a warning) may be absent when there is "
                 "nothing to show. Two things on top of each other or cut words are a problem too. What the facts of the test already "
                 "list as wrong is not listed a second time.")
    if kit:
        lines.append("DEX draws this screen itself from a file. The file holds the names beside numbers and bars, the list of the keys, the rows and "
                     "choices of every menu, and all places and widths: a problem with those is \"where\": \"screen\", and its fix says what has to stand "
                     "there. The value beside a name, the moment when something shows and what a button does come from the code: such a fix or lift says "
                     "which value or which button is wrong and what it has to be, and never asks the developer to draw, move, rename or restyle anything.")
        if code and host_flow.guides(_bevy(project_dir), code):
            lines.append("The page with the settings is DEX's own and works. It has a slider for \"Voices\" when people or animals can be heard: that is no problem.")
    else:
        lines.append("The developer draws the screen of this game by hand, so it will not look exactly like that. Judge whether everything is "
                     "there, readable and in its place.")
    return "\n".join(lines)


# -- what is wrong, found without anybody's opinion -------------------------

_RUST_TEXT = re.compile(r"""//[^\n]*|/\*.*?\*/|r(#*)"(?P<raw>.*?)"\1|"(?P<plain>(?:\\.|[^"\\])*)"|'(?:\\.|[^'\\])'""", re.S)
_PART_OF = re.compile(r"(?:starts_with|ends_with|strip_prefix|strip_suffix|split_once|contains|trim_start_matches|trim_end_matches)\s*\(\s*$")


def _words_in(code: dict[str, str]) -> tuple[set[str], list[str], list[re.Pattern]]:
    """The texts of the game code: whole ones, those that only a part of an id is compared with, and patterns like "map_{}"."""
    whole, parts, patterns = set(), [], []
    for name, text in code.items():
        for found in _RUST_TEXT.finditer(text):
            said = found["raw"] if found["raw"] is not None else found["plain"]
            if not said or len(said) > 200 or not name.endswith(".rs"):
                continue
            whole.update((said, said.split("=")[0]))
            if _PART_OF.search(text[max(0, found.start() - 40):found.start()]):
                parts.append(said)
            elif re.fullmatch(r"[a-z0-9_=]*\{[^{}]*\}[a-z0-9_={}:]*", said) and re.search(r"[a-z]{2}", re.sub(r"\{[^{}]*\}", "", said)):
                patterns.append(re.compile(re.sub(r"\\\{.*?\\\}", ".+", re.escape(said.split("=")[0]))))
    return whole, [part for part in parts if len(part) > 2], patterns


def _done_by_the_host(root: str | Path, spec: dict | None = None, code: dict[str, str] | None = None) -> list[str]:
    """The buttons the host of this game carries out itself. A game that was made earlier may have an older host. With ``spec`` and
    ``code`` also those of the pages, when the game has handed them over."""
    text = ""
    for name in ("hud", "hud_draw", "sound"):
        with contextlib.suppress(OSError):
            text += re.split(r"#\[cfg\(test\)\]\s*mod ", (Path(root) / "src" / f"{name}.rs").read_text(encoding="utf-8"))[0]
    found = [name for name in _DONE_BY_THE_HOST if f'"{name}"' in text] + table_game.filled(root, spec)
    return found + sorted(host_flow.done(root, spec, code or {})[0] - set(found)) if spec else found


def _hand_over(code: dict[str, str], spec: dict) -> list[str]:
    """What a game still has to say to a host that turns its pages, as exact calls."""
    text, out = "\n".join(part for name, part in code.items() if name.endswith(".rs")), []
    if not re.search(r"\bplay_rounds\s*\(", text):
        out.append("nobody hands the rounds over: play_rounds(app, new_round) once in a plugin's build, and new_round builds one round from nothing")
    for pages, call in ((("victory", "won"), "won"), (("defeat", "lost", "game_over"), "lost")):
        if any(name in spec["screens"] for name in pages) and not re.search(rf"\.{call}\s*\(", text):
            out.append(f'nothing says that a round was {call}: flow.{call}("a few words why") with mut flow: ResMut<DexFlow>')
    return out


def _about_the_screen(code: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """The files that talk to the screen, and those of them that can open a menu. "scan" in the file with the sounds fills no slot."""
    ours = {name: text for name, text in code.items() if name.endswith(".rs") and re.search(r"\bhud::|\bHud(?:Click|Map)?\b|\bhud\.\w+\(", text)}
    opening = {name: text for name, text in ours.items() if re.search(r"\.screen\s*\(", text)}
    by_name = any(re.search(r"""\.screen\s*\(\s*[^\s"r)]""", text) for text in opening.values())      # hud.screen(next): the name stands elsewhere
    return ours, ours if by_name else opening


def unnamed(root: str | Path, spec: dict, code: dict[str, str]) -> list[str]:
    """The ids and menus of the screen that no line of the game code fills, carries out or opens, in the order of the file."""
    ours, opening = _about_the_screen(code)
    known, opened_by, anywhere = _words_in(ours), _words_in(opening), _words_in(code)[0]
    host, pages = _done_by_the_host(root, spec, code), host_flow.done(root, spec, code)[1]

    def there(name: str, words: tuple = known) -> bool:
        whole, parts, patterns = words
        return name in host or name in whole or any(part in name for part in parts) or any(row.fullmatch(name) for row in patterns) \
            or words is known and "_" in name and name in anywhere      # a list of ids may stand beside the rules
    names = [entry["id"] for entry in _filled_by_code(spec) if not there(entry["id"])]
    for name, screen in spec["screens"].items():
        opened = there(name, opened_by) or (there(f"open_{name}") and any(item.get("id") == f"open_{name}" for _screen, item in _items(spec)))
        names += [] if opened or name in pages else [name]
        names += [item["id"] for item in screen.get("items") or [] if item.get("id") and item["type"] != "text" and not there(item["id"])]
    return list(dict.fromkeys(names))


def _never_told(root: str | Path, spec: dict, code: dict[str, str]) -> dict[str, list[tuple[str, dict]]]:
    """What a menu goes on showing as in the example, because no code says how it is: {"closed": cards that stay locked for ever,
    "set": sliders, switches and choices}, each with the name of its menu."""
    from coder_failures import strip_code
    text = "\n".join(strip_code("bevy", part) for part in _about_the_screen(code)[0].values())
    host, rows = _done_by_the_host(root), [(name, item) for name, item in _items(spec) if item.get("id")]
    says = bool(re.search(r"\.(?:choose|chosen)\s*\(", text))
    levels = host_flow.done(root, spec, code)[0]        # which levels are open the host knows
    return {"closed": [(name, item) for name, item in rows if item["type"] == "card" and item.get("locked") and item["id"] not in levels
                       and not re.search(r"\.lock\s*\(", text)],
            "set": [(name, item) for name, item in rows if item["type"] in ("slider", "toggle", "choice") and item["id"] not in host and not says]}


_BY_HAND = (("Text::new(..)", r"\bText::new\s*\("), ("Text2d", r"\bText2d\b"), ("ImageNode", r"\bImageNode\b"),
            ("BackgroundColor(..)", r"\bBackgroundColor\s*\("), ("bevy::ui_widgets", r"\bui_widgets\b"), ("egui", r"\begui\b"),
            ("Node { .. }", r"\bNode\s*\{[^{}]*\b(?:width|height|position_type|flex_direction|justify_content|align_items|padding)\s*:"))


def drawn_by_hand(root: str | Path, code: dict[str, str]) -> list[str]:
    """One sentence for the coder for every file that draws a screen of its own although DEX draws it."""
    if of_the_game(root) is None:
        return []
    from coder_failures import strip_code
    out = []
    for path, text in code.items():
        plain = strip_code("bevy", text)
        found = [name for name, mark in _BY_HAND if re.search(mark, plain)]
        if found:
            out.append(f"{path} draws on the screen itself ({', '.join(found)}). DEX draws the whole screen and every menu from "
                       "assets/hud/hud.json. Take all interface nodes out and send the values instead: hud.value, hud.text, hud.rows, "
                       "hud.map with the ids of the screen, hud.mark for a name over a place, hud.unit_bar over a unit, hud.say for "
                       "news, hud.screen(\"victory\") for a menu.")
    return out


def _never_filled(told: Any) -> list[str]:
    """What the running game reported as empty (hud.rs, `empty`): the list, or the state it stands in, also a flattened one."""
    if isinstance(told, (list, tuple)):
        return [str(name) for name in told]
    if not isinstance(told, dict):
        return []
    if isinstance(told.get("hud"), dict):
        return [str(name) for name in told["hud"].get("empty") or []]
    return [str(value) for key, value in told.items() if re.fullmatch(r"hud\.empty\[\d+\]", str(key))]


def _calls(spec: dict, names: list[str]) -> list[str]:
    """The lines of the brief about these ids, with the exact calls."""
    out, block, head = [], [], ""
    lines = hud_designer.code_brief(spec).splitlines()
    for line in [*lines, "- end"]:
        if line.startswith("- slots, "):
            head = line[2:]
        slot = re.match(r'    "(\w+)" = ', line)
        if slot and slot[1] in names:
            out += [text for text in (head, line.strip()) if text and text not in out]
        if line.startswith("- ") or not line.startswith("    "):
            if block:
                out.append("\n".join(block))
            named = re.match(r"- (\w+) \(|- (\w+): hud\.show", line)
            block = [line[2:]] if named and (named[1] or named[2]) in names else []
        elif block:
            block.append(line)
    return out


def _button_does(spec: dict, name: str, item: dict) -> str:
    """'open_shop "Shop" -> hud.screen("shop")'"""
    key, sort = item["id"], item["type"]
    leads = next((other for other in (key.removeprefix("open_"), hud_plan.slug(_name(item))) if other in spec["screens"]), "")
    if leads and leads != name:
        does = f'hud.screen("{leads}")' + (", the round is over" if leads == "main_menu" else "")
    elif item.get("back") or key.endswith("_back"):
        does = "hud.close() or the menu before"
    elif sort in ("slider", "toggle"):
        does = "takes effect at once"
    elif sort in ("card", "choice"):
        does = "chosen or bought, and the game changes"
    else:
        does = ""
    return f'{key} "{_name(item)}"' + (f" -> {does}" if does else "")


def _listed(names: list[str], most: int = 5) -> str:
    names = list(dict.fromkeys(names))
    more = len(names) - most
    return ", ".join(names[:most]) + (f" and {more} more" if more > 0 else "")


def _tell_them(never: dict) -> list[str]:
    """The exact calls for what ``_never_told`` found."""
    out = []
    if never["closed"]:
        (name, first), ids = never["closed"][0], [item["id"] for _name_, item in never["closed"]]
        out.append(f'nothing calls hud.lock: {", ".join(ids[:6])} stay closed for ever. Every frame while "{name}" is open: '
                   f'hud.lock("{first["id"]}", closed) with what is true now, and hud.note("{first["id"]}", ...) for its small line')
    if never["set"]:
        ids = [item["id"] for _name_, item in never["set"]]
        out.append(f'nothing calls hud.choose or hud.chosen: {", ".join(ids[:8])} show an example and not what is set. At the start and '
                   f'whenever it changes: hud.choose("{ids[0]}", value), "0.70" for a slider, "on" or "off" for a switch, the name of the option for a choice')
    return out


def faults(root: str | Path, code: dict[str, str], empty: Any = None, *, works: Iterable[str] = (), told: bool = False, words: Iterable[str] = ()) -> list[dict]:
    """What the player would see empty and which buttons do nothing, as problems for the repair:
    {"what", "fix", "bad", "by", "kind", "ids"}.

    ``code`` = the game code by file, ``empty`` = the ids the running game reported, or the whole state (GET /state).
    ``by`` is a list of places where somebody looked, as for every fault of a test (autobuild, "measured"). ``kind`` stays the
    same whatever the sentence says, and ``ids`` are the parts it speaks of: more of them than before is a new fault.

    Reading the code only shows that no line names an id; a running game knows better. ``works`` = the buttons and menus that did
    something when they were pressed, ``words`` = everything that stood on the screen while it was played, ``told`` = the game was played, so what it does not report as empty is filled, except
    for what it never reports.
    """
    spec = of_the_game(root)
    if spec is None:
        return []
    reported, works = _never_filled(empty), set(works)
    filled = {entry["id"] for entry in _filled_by_code(spec)
              if not entry.get("hidden") and entry.get("type") not in _NEVER_TOLD} - set(reported) if told else set()
    missing = [name for name in unnamed(root, spec, code) if name not in works and name not in filled]
    played = [entry for entry in _filled_by_code(spec) if entry["id"] in missing or entry["id"] in reported]
    out = []
    own = {" ".join(text.lower().split()) for _entry, _field, text in hud_guard.names(spec)}
    examples = list(dict.fromkeys([*hud_guard.examples_sent(spec, code), *(text for text in words if hud_guard.is_example(text) and " ".join(text.lower().split()) not in own)]))
    if examples:
        out.append({"what": f"Words from the example of the screen stand in the real game: {_listed(examples)}.",
                    "fix": "These texts were only the example for you, not words for the player: " + ", ".join(json.dumps(text, ensure_ascii=False) for text in examples[:8])
                           + ". Send the true value of this moment instead, worked out from the state of the game, and nothing at all when there is nothing to say.",
                    "bad": 2, "by": [["screen"]], "kind": "examples on the screen", "ids": [f"example: {text[:40]}" for text in examples[:8]]})
    unsaid = _hand_over(code, spec) if code and host_flow.guides(root, code) and not table_game.there(root) else []
    if unsaid:
        out.append({"what": "The game does not say how a round begins or how it ends, so its pages lead nowhere.",
                    "fix": "DEX turns the pages of this game and needs three things from its code. Missing: " + "; ".join(unsaid) + ".",
                    "bad": 3, "by": [["screen"]], "kind": "the way through the game", "ids": ["main_menu"]})
    steps = first_steps.unsaid(root, code) if code and host_flow.guides(root, code) else []
    if steps:
        out.append({"what": f"These hints for a new player never go away, even when he has done them: {_listed([step['text'] for step in steps], 3)}.",
                    "fix": "DEX shows the first steps of a new player and needs one call from the code where each of these happens, every time it "
                           "happens (`use crate::did;`, a plain function): " + "; ".join(f'did("{step["name"]}"): {step["text"]}' for step in steps) + ".",
                    "bad": 2, "by": [["screen"]], "kind": "first steps", "ids": [f"first step: {step['name']}" for step in steps]})
    if code and host_flow.guides(root, code) and not unsaid and host_flow.ends_unsaid(root, code):
        out.append({"what": "The game never says that the whole of it is through, so nobody sees its ending.",
                    "fix": "The template has an ending, and only the code knows when it is reached. Say it there, once: "
                           'flow.the_end("what became of everyone, in one sentence") with mut flow: ResMut<DexFlow>, instead of flow.won.',
                    "bad": 2, "by": [["screen"]], "kind": "the ending", "ids": ["the ending"]})
    out += game_saves.faults(root, spec, code) if not unsaid else []
    if played:
        ids = [entry["id"] for entry in played]
        late = [name for name in ids if name not in missing]
        fix = [f"The screen is empty where these ids belong, because the code never fills them: {', '.join(ids)}. "
               "Send the true numbers of the game every frame while it is played:", *_calls(spec, ids)]
        if late:        # first: who only gets the front of this text still reads it
            fix.insert(0, f"The code names {', '.join(late)}, but in the test the call was never reached: move it out of the condition "
                          "or the phase that keeps it from running.")
        out.append({"what": f"These parts of the screen stay empty while you play: {_listed([_name(entry) for entry in played])}.",
                    "fix": "\n".join(fix), "bad": 2, "by": [["screen"]], "kind": "empty on the screen", "ids": ids})
    menus = [(name, item) for name, item in _items(spec) if item["type"] != "text"
             and (item["id"] in missing or item["type"] == "stat" and item["id"] in reported)]
    closed, told_ids = [name for name in spec["screens"] if name in missing], hud_info.ids(spec)
    if menus or closed:
        fix = []
        for name in spec["screens"]:
            here = [item for screen, item in menus if screen == name]
            stats = [item["id"] for item in here if item["type"] == "stat"]
            rows = [_button_does(spec, name, item) for item in here if item["type"] != "stat" and item["id"] not in told_ids]
            fix += [f'In "{name}": {"; ".join(rows)}'] if rows else []
            fix += [f'Before hud.screen("{name}"): hud.text(id, ...), the true numbers for {", ".join(stats)}'] if stats else []
        if any(item["id"] in told_ids for _name_, item in menus):
            fix.append(f"open_X, pause_X, X_back of {hud_info.by_hand(spec)}.")
            closed = [name for name in closed if name not in hud_info.all_of(spec)]
        if fix:
            fix.insert(0, "No code acts on these ids. Read `for click in clicks.read()` with `mut clicks: MessageReader<HudClick>` in one "
                          "system, compare click.id, carry out each button:")
        if closed:
            fix.append(f'Nothing opens {", ".join(closed)}: call hud.screen(name) at the right moment.')
        dead = [_name(item) for name, item in menus if item["type"] != "stat" and name not in hud_info.all_of(spec)]
        blank = [_name(item) for _name_, item in menus if item["type"] == "stat"]
        said = [f"These buttons in the menus do nothing: {_listed(dead)}." if dead else "",
                f"These numbers in the menus stay empty: {_listed(blank)}." if blank else "",
                f"This menu never opens: {_listed([menu_title(name) for name in closed])}." if closed and not (dead or blank) else ""]
        out.append({"what": " ".join(text for text in said if text), "fix": "\n".join(fix), "bad": 2, "by": [["screen"]], "kind": "menus",
                    "ids": list(dict.fromkeys([*(item["id"] for _name_, item in menus), *closed]))})
    never = _never_told(root, spec, code) if code else {"closed": [], "set": []}
    if never["closed"]:
        out.append({"what": f"These stay closed even after you have earned them: {_listed([_name(item) for _menu, item in never['closed']])}.",
                    "fix": _tell_them({**never, "set": []})[0], "bad": 2, "by": [["screen"]], "kind": "closed for ever",
                    "ids": [item["id"] for _menu, item in never["closed"]]})
    if never["set"]:
        out.append({"what": f"The menus don't show what is really set: {_listed([_name(item) for _menu, item in never['set']])}.",
                    "fix": _tell_them({**never, "closed": []})[0], "bad": 1, "by": [["screen"]], "kind": "not what is set",
                    "ids": [item["id"] for _menu, item in never["set"]]})
    return out


def unsaid_lines(root: str | Path, code: dict[str, str], lines: Iterable[str]) -> list[str]:
    """Those of these short messages that no code of the game ever says. Other words for the same thing count as said."""
    spec = of_the_game(root)
    there = {row["text"] for row in hud_answers.new_lines({}, spec or {})}
    def stems(text: str) -> set[str]:
        return {word.replace("'", "").rstrip("s")[:6] for word in hud_plan.telling(text.replace("’", "'"))}
    texts = {text.replace("\\", "") for text in _words_in(code)[0]}
    said = [stems(text) for text in texts if " " in text]           # one word alone may be an id
    return [line for line in lines if line in there and line not in texts and (wanted := stems(line)) and not any(2 * len(wanted & words) >= len(wanted) for words in said)]


def own_words(project_dir: str | Path) -> set[str] | None:
    """The words that DEX itself puts on the screen of this game, in small letters: the names in hud.json. No code of the game can
    move or shorten them. What stands there only as an example (``sample``, ``marks``) comes from the code. None: the game draws its own."""
    spec = of_the_game(_bevy(project_dir))
    if spec is None:
        return None
    # The code sends the title of these itself (hud.title).
    fixed = [entry for widget in spec["play"] for entry in ([widget] if widget["type"] == "vital" else []) + (widget.get("items") or [])]
    fixed += [*spec["screens"].values(), *(item for screen in spec["screens"].values() for item in screen.get("items") or [])]
    fixed += [option if isinstance(option, dict) else {"name": option} for item in fixed for option in item.get("options") or []]
    said = [entry.get(key) for entry in fixed for key in ("title", "name", "text", "line")]
    said += [word for row in spec.get("controls") or [] if isinstance(row, list) for word in row]
    return {" ".join(word.lower().split()) for word in said if isinstance(word, str) and word.strip()}


# -- a change of a finished game ---------------------------------------------

def change(project_dir: str | Path, chat_folder: str | Path, template: dict, wish: str, *, about: str = "",
           ask: Callable | None = None, log: Callable[[str], None] = lambda _text: None) -> dict | None:
    """A wish about the screen of a finished game, done in its file. None = this is work for the coder.

    ``about``: "screen" or "game" when the chat knows what the sentence means, "" when it does not. ``ask`` as in
    hud_designer.design; it is only asked when the wish is surely about the screen and its words alone are not enough.
    {"done": [plain sentences], "left": [parts nobody could do here, so the owner will not see them], "new": [ids that code has to fill now],
     "code": [what the code of the game has to do for it: no loss, and nothing for the owner to read], "changed": bool,
     "lines": [the short messages that are new: the code has to say them]}
    """
    root = _bevy(project_dir)
    old = of_the_game(root)
    if old is None or about == "game" or not wish.strip():
        return None
    _spec, done, left = by_words(old, wish, template)
    if about != "screen" and (left or not done):
        return None
    with _one_round(project_dir), tempfile.TemporaryDirectory(prefix="dex-screen-", ignore_cleanup_errors=True) as folder:
        before = [row["spec"] for row in (stored(chat_folder, number) for number in range((stored(chat_folder) or {"version": 0})["version"], 0, -1)) if row]
        lines = [line for line in wish.split("\n") if line.strip()]
        made, worked = _Work(Path(folder), template, None, can_draw(), log, before).wish(old, lines, ask if about == "screen" else None)
        spec, done, cannot, work = made["spec"], worked["done"], worked["cannot"], worked["code"]
        left = [part for line in [*worked["failed"], *worked["untried"]] for part in worked["parts"].get(line) or [line]]
        if _seen(spec) == _seen(hud_designer.clean(old, before=old, most=40)):       # "the map on the left", and there it is
            if work and not (done and left) or done and not (left or cannot):
                return {"done": done, "left": [*left, *cannot], "new": [], "code": work if not left else [], "changed": False, "lines": []}
            return None
        if not done:
            return None
        install(root, spec)
        bevy_world.steps_anew(root, template)
        shown = made["report"]["pictures"].get("play")
        put(chat_folder, template, spec, by="build", done=done, open=left, untried=[], taken=True, pictures={"play": shown} if shown else {})
    known = set(hud_designer._all_ids(old))
    # A short message has one place with all others: no new id tells the coder of it, so its call does.
    lines = hud_answers.new_lines(old, spec)
    calls = [f'once, when it happens: hud.say_as({json.dumps(row["text"], ensure_ascii=False)}, "{row.get("tone") or "warn"}"); it goes away by itself after 4 seconds' for row in lines]
    return {"done": done, "left": [*left, *cannot], "changed": True, "code": [*calls, *work], "lines": [row["text"] for row in lines],
            "new": [name for name in dict.fromkeys(hud_designer._all_ids(spec)) if name not in known]}


def new_things(root: str | Path, names: list[str], code: list[str] = ()) -> str:
    """The job for the coder when a changed screen has something on it that no code knows yet. ``code``: what else only he can do for it."""
    spec = of_the_game(root) or {"play": [], "screens": {}}
    menus = [f'- in the menu "{name}": ' + (f'hud.text("{item["id"]}", ...) before it opens' if item["type"] == "stat"
                                            else "click.id == " + _button_does(spec, name, item))
             for name, item in _items(spec) if item["id"] in names and item["type"] != "text"]
    return "\n".join(["The screen of the game has something new on it. DEX has drawn it already. Make it work, with these calls, "
                      "and leave everything else as it is:", *_calls(spec, names), *menus, *(f"- {row}" for row in code)])
