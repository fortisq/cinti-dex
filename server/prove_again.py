"""A fault that would cost a round of good work shows twice before it does.

On 26 December a round of polishing was thrown away for "After a pause the game does not go on". The game was fine: the tester had left
a book open. One measurement of one moment is not enough to throw away an hour of work. So when a new fault is the only thing that
speaks against a new version (quality.worse), that one thing is tried again, short, in a fresh start of the same game, and when it shows
again also in the version from before. Only what shows again, and is not in the version from before either, takes the work back.

    suspects(before, after)     the new, serious faults that a test of the running game has counted
    without(review, items)      the same review as if they had not been found
    keep(exe) / drop(place)     the version from before, laid aside while the new one is on trial
    look(...)                   one fresh start, only for these things: {the fault: shows again, does not, or None: could not be tried}
    settle(...)                 all of it, never longer than its budget

The second look has to be able to see the fault. So it goes as far into a round as the test was when it met it (``deep``: seconds, ``deals``: deals,
days or chapters), and it counts for as long as the count needs before it says anything (``needed``). What it could not reach stays open.

A crash is no matter of chance and is never tried again: the game itself wrote down why it fell over. What only a whole round
shows ("a round never ends"), or comes later than DEEP_MOST, is not tried again; then nobody can say more than the one test did, and it
counts as before. What comes and goes by chance (``RARE``) and does not come a second time does not cost the work, but it stays on the list.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import time
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable, Iterable

import build_agents as agents
import census
import quality

BUDGET = 120.0              # both starts together, with everything around them; a fault deep in a round gets the time to get there twice
LEAST = 40.0                # nobody starts a game for less than this
PLAYED = 45.0               # one start plays for so long at most
DEEP_MOST = 240.0           # a fault that comes later than this in a round is not tried once more
EARLY = 12.0                # what comes before this comes at once
RARE = ("stuck", "stands still", "freeze", "speed")     # these come and go: a way that was free once is not free for ever
BODY, BODIES = "body: ", 60.0                           # so do bodies: somebody bends only when it is his turn (bodies.py). They are watched for longer
PAUSES = 3                  # so often is the pause opened in one start, until it was seen how it ends
BESIDE = "version-before"   # the folder beside "release" for the version from before
_MENUS = ("pause", "no way back", "dead button", "dead setting")
CHECK = "check "            # a promise of the plan, by its number
_AT_ONCE = ("no start", "not ready", "too quick")
_IN_A_ROUND = ("every game: pause", "every game: question", "every game: restart", "every game: menu")


def suspects(before: dict, after: dict) -> list[dict]:
    """New serious faults of the kind that a tester meets while playing. What only an AI says is not one of them. A promise that was
    seen before and that the test now found broken, a key that does nothing any more, is one too: {"kind": "check 1.2", "row": "1.2"}."""
    known = {agents.same(item) for item in before.get("problems") or []}
    found = [item for item in after.get("problems") or [] if item.get("bad", 1) >= 2 and agents.same(item) not in known
             and any(place and place[0] in ("playing", "counting", "a whole round") for place in item.get("by") or [])]
    was = {row["id"]: row for row in before.get("rows") or []}
    return found + [{"kind": f"{CHECK}{row['id']}", "row": row["id"], "what": f"{row['promised']}: {row.get('why') or 'that did not work'}", "bad": 2, "by": [["playing", ""]]}
                    for row in after.get("rows") or [] if row["kind"] == "check" and row["state"] == quality.NO and row.get("seen") is False
                    and was.get(row["id"], {}).get("state") == quality.YES]


def without(review: dict, items: Iterable[dict], before: dict | None = None) -> dict:
    """The review as it would be without these faults: a grade that was held down only by one of them goes back to what was given, and what
    is in the list of promises for it stands there as in the version from ``before``."""
    items = list(items)
    out, gone = deepcopy(review), {agents.same(item) for item in items}
    was, clean = {row["id"]: row for row in (before or {}).get("rows") or []}, {str(item.get("row") or f"std.{agents.same(item).partition(': ')[2]}") for item in items}
    out["rows"] = [{**was.get(row["id"], {**row, "state": quality.OPEN, "seen": None, "broken": ""})} if row["id"] in clean and row["state"] == quality.NO else row
                   for row in out.get("rows") or []]
    words = {str(item.get("what") or "") for item in items}
    out["problems"] = [item for item in out.get("problems") or [] if agents.same(item) not in gone]
    for grade in (out.get("grades") or {}).values():
        given = grade.pop("given", None)
        if given and str(grade.get("because") or "") in words:
            grade.update(given)
            grade.pop("listed", None)
            if "measured" not in given:
                grade.pop("measured", None)
    return out


# ---------------------------------------------------------------------------
# The version from before
# ---------------------------------------------------------------------------

def keep(exe: str | Path) -> Path | None:
    """The finished program and all that lies beside it for the player, in a folder of its own. The large files are the same ones on the
    disk: a new version writes new ones and does not touch them. None when this disk cannot do that."""
    exe = Path(exe)
    place = exe.parent.parent / BESIDE
    drop(place)
    try:
        place.mkdir(parents=True)
        shutil.copyfile(exe, place / exe.name)          # the linker may write into the old file, so this one is copied
        for path in exe.parent.glob("game*.data"):
            os.link(path, place / path.name)
        if (exe.parent / "assets").is_dir():
            shutil.copytree(exe.parent / "assets", place / "assets", copy_function=os.link)
        for path in exe.parent.glob("*.dll"):
            os.link(path, place / path.name)
    except OSError:
        drop(place)
        return None
    return place / exe.name


def drop(place: str | Path | None) -> None:
    """Only ever a folder that ``keep`` has made."""
    if not place:
        return
    folder = Path(place) if Path(place).name == BESIDE else Path(place).parent
    if folder.name == BESIDE:
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------------------
# One fresh start
# ---------------------------------------------------------------------------

def deep(item: dict) -> float:
    """So far into its round the test was when it met this."""
    return float(item.get("deep") or 0.0)


def _is_counted(item: dict) -> bool:
    return [place[0] for place in item.get("by") or []][:1] == ["counting"]


def needed(item: dict) -> float:
    """For so many seconds a map has to be watched before the count says anything about this (census.LIMITS)."""
    kind = agents.same(item)
    return (2 * census.LIMITS["silent"][0] if kind == "sound" else BODIES if kind.startswith(BODY) else census.LIMITS["watched_seconds"][0]) + 3.0


def seconds_for(items: Iterable[dict]) -> float:
    """So long one start may play."""
    items = list(items)
    return PLAYED + max([0.0, *(1.3 * deep(item) for item in items if deep(item) > EARLY), *(needed(item) - 20.0 for item in items if _is_counted(item))])


class _Enough(Exception):
    """Somebody pressed Stop, or the time is up."""


class _Heard:
    """The door of a game for hands that know no Stop and no end: every knock asks first whether to go on."""

    def __init__(self, door: Any, enough: Callable[[], bool]) -> None:
        self._door, self._enough = door, enough

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._door, name)
        if not callable(found):
            return found

        def asked(*args: Any, **more: Any) -> Any:
            if self._enough():
                raise _Enough
            return found(*args, **more)
        return asked


class _Limited:
    """The started game with such a door."""

    def __init__(self, game: Any, enough: Callable[[], bool]) -> None:
        self._game, self.door = game, _Heard(game.door, enough)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._game, name)


def _maps(items: Iterable[dict]) -> list[str]:
    return list(dict.fromkeys(str(place[1]) for item in items for place in item.get("by") or [] if len(place) > 1 and place[1]))


def _found_again(found: Iterable[dict], items: list[dict], tried: Callable[[str], bool]) -> dict[str, bool | None]:
    there = {agents.same(item) for item in found}
    return {agents.same(item): True if agents.same(item) in there else False if tried(agents.same(item)) else None for item in items}


def play(player: Any, items: list[dict], count: Callable[[dict], Iterable[dict]] | None = None) -> dict[str, bool | None]:
    """The test player looks for these faults alone. ``player``: a round_player.Player for a game that has just been started."""
    import round_player

    kinds, tried = {agents.same(item) for item in items}, set()
    rows, begins = [], False
    with contextlib.suppress(round_player.Stopped):
        begins = player.get_ready()
        player.wait(0.5)        # where the game stands now: one that begins in the middle of a round is not begun again
        for name in (_maps(items) or [None])[:2] if begins else ():
            name = name if player.jump and name in player.map_names() else None
            begun = player.enter(name, again=player.moment != "play")
            if player.state:
                tried.add("not ready")
            if not begun:
                player._no_round(name or "the game", "it was started once more, and again no round began")
                break
            tried.add("no start")
            counted = [item for item in items if _is_counted(item)]
            if counted:
                seen, most = None, max(map(needed, counted))
                for _ in range(3):          # a round may be over sooner than that, and the count goes on in the next one
                    player.round(max(10.0, min(most, player.left() - 5.0)), "goal")
                    seen = player.door.census()
                    if not seen or quality._number(seen.get("seconds")) >= most - 3.0 or player.left() < 15 or player.moment != "play" and not player.enter(name, again=True):
                        break
                if seen:
                    rows += list(count(seen) if count else ())
                    tried |= {agents.same(item) for item in counted if quality._number(seen.get("seconds")) >= needed(item) - 3.0}
                if player.moment != "play" and not player.enter(name, again=True):
                    break
            checks = [item["row"] for item in items if item.get("row")]
            if checks and player.keys:
                player._try_controls()
            goes = [item for item in items if agents.same(item) in ("stands still", "freeze", "stuck", "too quick")]
            if checks or goes:
                far = max(map(deep, goes), default=0.0)
                record = player.round(max(10.0, min(PLAYED - 10.0 + 1.2 * far, player.left() - 5.0)), "goal")
                if record["seconds"] >= 20 or record["result"] in round_player.ENDED:
                    tried.add("too quick")
                if record["result"] in round_player.ENDED or record["seconds"] >= far + 20:
                    tried |= {"stands still", "freeze", "stuck"} & kinds
            pause = next((item for item in items if agents.same(item) == "pause"), {})
            there = deep(pause) <= EARLY or _play_as_far(player, name, pause)
            for _ in range(PAUSES if "pause" in kinds else 0):
                if player.moment != "play" and not player.enter(name, again=True):
                    break
                player.pause_at = 0.0
                player._try_pause()
                row = player._pause_row()
                if "goes_on" in row or row and not row.get("works") and not row.get("back_by"):
                    tried |= {"pause"} if there else set()
                    break
                if row:
                    player.menus.remove(row)        # nobody could tell from this one
                player.wait(3.0)
            if kinds & set(_MENUS[1:]):
                player._tour()
                tried |= {"no way back", "dead button", "dead setting"} if any(row["what"] == "page" for row in player.menus) else set()
    if not player.state or not begins:
        rows.append({"kind": "not ready", "what": ""})
    result = player.result()
    for item in items:
        answer = ((result.get("proof") or {}).get(item.get("row")) or {}).get("result")
        if answer in ("yes", "no"):
            tried.add(agents.same(item))
            rows += [item] if answer == "no" else []
    return _found_again([*result["faults"], *rows], items, lambda kind: kind in tried)


def _play_as_far(player: Any, name: str | None, item: dict) -> bool:
    """A pause that works in the first deal may not work in the third. True when the round is as far as it was in the test, and runs."""
    begun, deals = player.now(), 0
    for _ in range(4):
        rest = deep(item) - (player.now() - begun)
        record = player.round(max(15.0, min(rest, player.left() - 25.0)), "goal")
        deals += len(record.get("parts") or [])
        if player.moment != "play" or player.left() < 40 or player.now() - begun >= 0.9 * deep(item) and deals >= int(item.get("deals") or 0):
            break
    if player.moment != "play":
        player.enter(name, again=True)
        return False
    return player.now() - begun >= 0.8 * deep(item) and deals >= int(item.get("deals") or 0)


def in_a_round(game: Any, items: list[dict], assets: Path | None, enough: Callable[[], bool] | None = None) -> dict[str, bool | None]:
    """What every game has: the pause and the ways out of a round, by the same hands that found it wrong (standard_test.py)."""
    import level_test
    import standard_test

    game = _Limited(game, enough) if enough else game
    walk = level_test.Walk(game.door)
    look = standard_test.Look(standard_test.pages_of(assets) if assets else None).on(walk, game)
    with contextlib.suppress(_Enough):
        if walk.ready() is not None and (walk.begin() or walk.inside(seconds=10.0)):
            look.in_a_round()
    told = look.told()
    return _found_again(standard_test.faults(told), items, lambda kind: kind.partition(": ")[2] in (told.get("seen") or {}))


def look(exe: Path, engine: str, env: dict, folder: Path, items: list[dict], *, template: dict | None = None, assets: Path | None = None,
         count: Callable[[dict], Iterable[dict]] | None = None, seconds: float = PLAYED, cancel: Callable[[], bool] | None = None,
         start: Callable[..., Any] | None = None) -> dict[str, bool | None]:
    """Start this program once and look only for these faults."""
    import level_test
    import round_player

    kept = Path(folder) / "again"
    shutil.rmtree(kept, ignore_errors=True)
    kept.mkdir(parents=True)
    out: dict[str, bool | None] = {agents.same(item): None for item in items}
    standard = [item for item in items if agents.same(item) in _IN_A_ROUND]
    others = [item for item in items if item not in standard and not agents.same(item).startswith("every game: ")]
    if not standard and not others:
        return out
    def begin() -> Any:
        make = start or level_test.Started
        try:
            return make(Path(exe), engine, env, kept / "own", kept / "pictures")
        except (OSError, RuntimeError):     # one start that failed is chance too
            return make(Path(exe), engine, env, kept / "own-2", kept / "pictures")

    try:
        with contextlib.closing(begin()) as game:
            begun = time.monotonic()
            until = begun + seconds
            if others:
                player = round_player.Player(game.door, template=template, seconds=seconds, cancel=cancel, alive=lambda: game.game.poll() is None,
                                             keys=game.hands, picture=None)
                out.update(play(player, others, count))
            if standard and until - time.monotonic() > 15 or standard and not others:
                out.update(in_a_round(game, standard, assets, lambda: bool(cancel and cancel()) or time.monotonic() > max(until, begun + LEAST)))
    finally:
        shutil.rmtree(kept, ignore_errors=True)
    return out


# ---------------------------------------------------------------------------
# What comes of it
# ---------------------------------------------------------------------------

def can_be_tried(item: dict) -> bool:
    kind = agents.same(item)
    if item.get("later") or deep(item) > DEEP_MOST:
        return False            # it came only in a round after the first one, and a fresh start has only that one; or it takes too long to get there
    return bool(item.get("row")) or kind in (*_MENUS, *_AT_ONCE, *_IN_A_ROUND, "stands still", "freeze", "stuck") or _is_counted(item)


def settle(items: list[dict], now: Callable[[list[dict], float], dict], before: Callable[[list[dict], float], dict] | None,
           clock: Callable[[], float] = time.monotonic) -> dict[str, str]:
    """{the fault: "again" | "gone" | "rare" | "old too" | "open"}. ``now`` and ``before`` start the new version and the one from before for some
    seconds and look for some faults; ``before`` is None when that version is not at hand.

    "gone": it did not show a second time. "rare": the same, but it is one of those that come and go. "old too": the version from before has it
    as well. "open": nobody could try it once more."""
    out, first = {agents.same(item): "open" for item in items}, [item for item in items if can_be_tried(item)]
    if not first:
        return out
    end = clock() + max(BUDGET, 2 * seconds_for(first) + 30.0)
    for kind, shows in now(first, seconds_for(first)).items():
        out[kind] = "again" if shows else "open" if shows is None else "rare" if kind in RARE or kind.startswith(BODY) else "gone"
    again = [item for item in first if out[agents.same(item)] == "again"]
    if again and before is not None and end - clock() >= seconds_for(again) - PLAYED + LEAST:
        for kind, shows in before(again, min(seconds_for(again), end - clock() - 10.0)).items():
            if shows:
                out[kind] = "old too"
    return out


def short(what: str) -> str:
    """A fault inside of a sentence: without its full stop, and what stands in brackets."""
    return re.sub(r"\s*\([^)]*\)", "", str(what)).strip().rstrip(".")


def words(items: list[dict], came: dict[str, str], *, stays: bool, tested_before: bool, german: bool = False) -> str:
    """What the owner reads: what really happened, and nothing that nobody has seen."""
    def those(*states: str) -> list[str]:
        return [short(item["what"]) for item in items if came.get(agents.same(item)) in states]

    out, gone, rare, old, again, unclear = [], those("gone"), those("rare"), those("old too"), those("again"), those("open")
    said = _GERMAN if german else _ENGLISH
    if again and not stays:
        out.append(said["again both" if tested_before else "again"].format("; ".join(again[:2])))
    elif unclear and not stays:
        out.append(said["open"].format("; ".join(unclear[:2])))
    elif gone and stays:
        out.append(said["gone"].format("; ".join(gone[:2])))
    if rare and stays:
        out.append(said["rare"].format("; ".join(rare[:2])))
    if old and stays:
        out.append(said["old too"].format("; ".join(old[:2])))
    return " ".join(out)


_ENGLISH = {
    "gone": "The test said once: \"{}\". I started the game again and tried just that, and it was fine. So the new version stays.",
    "rare": "This happened once in the test: \"{}\". I played it again just as far, and it did not come back. The new version stays, and it is on my list.",
    "old too": "\"{}\" was already so in the version from before. It is on my list.",
    "again": "Something new went wrong, twice in a row: \"{}\". So I took the new version back. You keep the version from before.",
    "again both": "Something new went wrong, twice in a row: \"{}\". The version from before does not have it, so I took the new one back and you keep that one.",
    "open": "Something new went wrong in the test: \"{}\". I could not try it a second time in a few moments, so I took the new version back to be safe. "
            "You keep the version from before.",
}
_GERMAN = {
    "gone": "Der Test meldete einmal: \"{}\". Ich habe das Spiel neu gestartet und nur das noch einmal probiert, und es war in Ordnung. Die neue Fassung bleibt.",
    "rare": "Das ist im Test einmal passiert: \"{}\". Ich habe noch einmal genauso weit gespielt, und es kam nicht wieder. Die neue Fassung bleibt, und es steht auf meiner Liste.",
    "old too": "\"{}\" war schon in der Fassung davor so. Es steht auf meiner Liste.",
    "again": "Etwas Neues ging zweimal hintereinander schief: \"{}\". Darum habe ich die neue Fassung zurückgenommen. Du behältst die Fassung davor.",
    "again both": "Etwas Neues ging zweimal hintereinander schief: \"{}\". Die Fassung davor hat das nicht. Darum habe ich die neue zurückgenommen, und du behältst die davor.",
    "open": "Im Test ging etwas Neues schief: \"{}\". So schnell konnte ich es nicht noch einmal probieren und habe die neue Fassung vorsichtshalber "
            "zurückgenommen. Du behältst die Fassung davor.",
}
