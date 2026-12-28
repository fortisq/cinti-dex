"""Does a long game come back as it was left? Tried in the running game: play, pause, pull the plug, open it again, press Continue,
compare; then play on, close it by the cross, and look whether that was saved as well.

Only a game that saves itself is tried (game_saves.py): its state has "saves", which the host tells (bevy_templates/long.rs.tmpl).
Two things say whether something is missing. The host itself packs the state again as soon as it is back and names every value that is
another one ("differs"), and every type of the game that cannot be written down ("left"). And the facts of the game are compared as a
player would: what the coins, the day and the beds were before the plug was pulled, and what they are after "Continue". A number that is
nearer to the one of a new game than to the one that was left has been forgotten.

`check(..)` starts the program twice and gives {"tried", "kept", "gone", "left", "differs", "says", "ms", "steps", "pictures"}; `faults(found)`
says what of it is wrong, for the repair; `kept(record)` whether everything was found again. The game keeps its things in a folder of its own here.
"""

from __future__ import annotations

import contextlib
import json
import re
import shutil
import time
from pathlib import Path
from typing import Any, Callable

import first_steps
import level_test
import round_facts
import standard_test

PLAYS = 12.0            # seconds of play before the plug is pulled; the first steps by hand come on top
PLAYS_ON = 3.0
SAVED = 10.0            # a state of any size lies on the disk by then
SLOW = 50.0             # ms the picture may stand still for it; a player sees three pictures missing
PRESSES = 6             # so many different things of the game are done before the plug is pulled
# These end the round, leave it or belong to a tester alone (flow.rs.tmpl).
_NO_DEEDS = re.compile(r"(?i)hud:|.*_now$|next_right_move$|(?:un)?pause|resume|(?:re)?start|begin|again|quit|exit|leave|menu|give_?up|surrender|new_?(?:game|round)|save|load|continue|back|close")
facts = round_facts.facts


def _away(one: Any, other: Any) -> float:
    if round_facts.number(one) and round_facts.number(other):
        return abs(one - other)
    if isinstance(one, tuple) and isinstance(other, tuple) and len(one) == len(other) and all(map(round_facts.number, (*one, *other))):
        return sum(abs(a - b) for a, b in zip(one, other))
    return 0.0 if one == other else 1.0


def gone(new: dict, left: dict, back: dict) -> list[str]:
    """The facts that are as in a new game again although the player had changed them."""
    return [key for key, value in left.items() if key in new and _away(value, new[key]) > 0
            and (key not in back or _away(back[key], value) > _away(back[key], new[key]))]


def _heads(folder: Path) -> list[dict]:
    """The first lines of the saved states, the newest first."""
    out = []
    for path in sorted(Path(folder).rglob("saved/*.json"), reverse=True):
        with contextlib.suppress(OSError, ValueError), path.open(encoding="utf-8") as file:
            if isinstance(head := json.loads(file.readline()), dict) and "saved_game" in head:
                out.append(head)
    return out


def _saves(state: dict | None) -> dict:
    told = (state or {}).get("saves")
    return told if isinstance(told, dict) else {}


BUSY = "too busy"              # hardly a picture came, so nobody knows
IDLE = "nothing was done"      # and nobody knows either: a world nobody has touched comes back by itself


def do_something(walk: level_test.Walk, new: dict[str, Any]) -> list[str]:
    """Some of what the game offers, each once and what can be done twice again: what was done, once a fact of the game is another one than in a new game."""
    done: list[str] = []
    for _ in range(PRESSES):
        state = walk.door.state() or {}
        if state.get("phase") != "playing":
            break
        name = next((name for name in state.get("actions") or {} if name not in done and not _NO_DEEDS.match(name)), None)
        if name is None:
            break
        done.append(name)
        walk.door.act(name)
        walk.sleep(0.5)
    if standard_test.own_page(walk.door.state()):          # a market or a talk was opened by it
        walk.inside(seconds=4.0)
    return done if touched(new, facts(walk.door.state())) else []


def touched(new: dict[str, Any], now: dict[str, Any]) -> list[str]:
    return [key for key in {**new, **now} if key not in new or key not in now or _away(new[key], now[key]) > 0]


def _pause(walk: level_test.Walk) -> dict | None:
    walk.door.act("pause")
    return walk.until(lambda state: (state.get("hud") or {}).get("screen") == "pause", 4.0)


def check(start: Callable[[Path], Any], out: Path, *, plan: list[dict] | tuple = (), plays: float = PLAYS, cancel: Callable[[], bool] | None = None) -> dict:
    """``start(folder)`` as for level_test.check; what it gives has kill() too, which ends the program as a power cut would."""
    folder = Path(out) / "kept-long"
    found: dict[str, Any] = {"tried": False, "stopped": "", "kept": None, "gone": [], "left": [], "differs": [], "odd": [], "lacks": [], "twice": [], "changed": [], "says": None, "ms": None,
                             "at_the_end": None, "steps": [], "pictures": []}
    new: dict[str, Any] = {}
    left: dict[str, Any] = {}

    def first(walk: level_test.Walk, game: Any) -> str:
        walk.ready()
        if "saves" not in (walk.door.state() or {}):
            return "no long state"
        if walk.goes_on() is not None:
            return "goes on with nothing"
        if not walk.begin() or (state := walk.inside()) is None:
            return "no start"
        new.update(facts(state))
        hands = getattr(game, "hands", None)
        for step in plan if hands is not None else ():
            level_test.by_hand(hands, step)
        walk.sleep(plays / 2)
        if done := do_something(walk, new):
            walk.steps.append(f"did {', '.join(done)}")
        walk.sleep(plays / 2)
        state = _pause(walk)
        if state is None:
            return "no pause"            # a won round or a talk: nobody knows more then
        left.update(facts(state))
        state = walk.until(lambda state: _saves(state).get("last"), SAVED)
        if state is None:
            return "not saved"
        found["tried"] = True
        found["changed"] = touched(new, left)
        found["ms"], found["left"] = (_saves(state)["last"] or {}).get("ms"), list(_saves(state).get("left") or [])
        walk.photo("saved", "the pause of a long game, which was saved just now")
        return ""

    def again(walk: level_test.Walk) -> str:
        walk.ready()
        found["says"] = walk.goes_on()
        walk.photo("goes_on", "the title of somebody who comes back to a long game")
        if found["says"] is None:
            found["kept"] = False
            return "no way on"
        if walk.go_on() in ("nowhere", ""):
            return "nowhere"
        state = _pause(walk) or walk.door.state()
        found["gone"] = gone(new, left, facts(state))
        walk.photo("as_before", "the game as it was left")
        walk.press(walk.door.state() or {}, "resume")
        walk.until(lambda state: state.get("phase") == "playing", 4.0)
        walk.sleep(PLAYS_ON)
        # By now the systems of the game have seen everybody, and the host has looked once more.
        back = _saves(walk.door.state()).get("back") or _saves(state).get("back") or {}
        for name in ("differs", "odd", "lacks", "twice"):
            found[name] = list(back.get(name) or [])
        # A world that nobody has touched comes back by itself, and that proves nothing.
        found["kept"] = False if found["gone"] or found["differs"] or found["odd"] or found["twice"] else True if found["changed"] else None
        if found["kept"] is None:
            found["idle"] = IDLE
        walk.steps.append(f"\"Continue\" says {found['says']!r}; {back.get('found', 0)} things found again, {back.get('made', 0)} made anew; "
                          f"forgotten: {', '.join([*found['gone'], *found['differs']][:8]) or 'nothing'}")
        return ""

    try:
        with contextlib.closing(start(folder)) as game:
            walk = level_test.Walk(game.door, picture=lambda name: game.picture(f"long_{name}"))
            found["stopped"] = first(walk, game)
            if found["stopped"] and walk.too_busy(found["stopped"]):
                found["stopped"] = BUSY
            if found["tried"]:
                game.kill()
                walk.steps.append(f"played {plays:.0f} seconds, opened the pause, saved in {found['ms']} ms, pulled the plug")
            found["steps"] += walk.steps
            found["pictures"] += walk.pictures
        if found["tried"] and not (cancel and cancel()):
            before: list[dict] = []
            with contextlib.closing(start(folder)) as game:
                walk = level_test.Walk(game.door, picture=lambda name: game.picture(f"long_{name}"))
                found["stopped"] = again(walk)
                if found["stopped"] and walk.too_busy(found["stopped"]):
                    found.update(stopped=BUSY, kept=None)
                before = _heads(folder)             # with what the pause has saved; the seconds after it are what closing has to save
                found["steps"] += walk.steps
                found["pictures"] += walk.pictures
            after = _heads(folder)
            if not found["stopped"] and before and after:
                found["at_the_end"] = after[0].get("played", 0) > before[0].get("played", 0)
                found["steps"].append(f"closed by the cross: {'saved once more' if found['at_the_end'] else 'not saved'}")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return found


class Started(level_test.Started):
    def kill(self) -> None:
        """Without a word, as when the power goes."""
        self.game.kill()
        with contextlib.suppress(Exception):
            self.game.wait(timeout=8)


def run(exe: Path, engine: str, env: dict, out: Path, *, cancel: Callable[[], bool] | None = None, template: dict | None = None,
        assets: Path | None = None) -> dict:
    """``assets``: the open files of the project; beside the program they lie in one closed file (closed_files.py)."""
    plan = first_steps.of(template, first_steps.screen(Path(assets or Path(exe).parent / "assets")))
    return check(lambda folder: Started(Path(exe), engine, env, folder, Path(out) / "stills"), Path(out), plan=plan, cancel=cancel)


def kept(record: dict | None) -> bool | None:
    """Whether a long game was found again as it was left; None when nobody has looked."""
    return ((record or {}).get("saves") or {}).get("kept")


def _some(names: list[str], most: int = 6) -> str:
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def faults(found: dict | None) -> list[dict]:
    """What is wrong, for the repair. What was not tried is not claimed."""
    out: list[dict] = []

    def add(what: str, fix: str, bad: int) -> None:
        out.append({"what": what, "fix": fix, "bad": bad, "craft": "play", "kind": "the saved game", "map": ""})
    if not found:
        return out
    reflect = "DEX saves what is in the components and resources of the game, when `Reflect` stands in their derive and in that of every type inside them"
    if found.get("left"):
        add("Not all of the game is saved.", f"{reflect}. These cannot be written down: {_some(found['left'])}. Give them `Reflect`, or keep a number or an "
            "enum instead of what they hold. What is only worked out again each time is let go with `.forgets::<T>()` after `.saves(1)`.", 3)
    lost = list(dict.fromkeys([*found.get("gone", []), *found.get("differs", []), *found.get("odd", [])]))
    if lost:
        add(f"After closing and opening the game it is not as it was left: {_some([name.replace('/', ' ') for name in lost], 3)}.",
            f"The tester played, closed the game hard, opened it again and pressed Continue. Another value than before: {_some(lost)}. {reflect}. Is it kept in a "
            "`Local`, a `static` or a closure, or does something set it anew when a round begins? new_round builds the beginning, and nothing else may.", 3)
    if found.get("twice"):
        add("Something is there twice after opening the game again.", f"It was saved, and a system of the game made it once more: {_some(found['twice'])}. DEX puts right what "
            "`Added<..>` does in the first pictures. Whatever comes later has to look first whether it is there: `Query<Entity, (With<Guest>, Without<HasHat>)>`.", 3)
    if found.get("lacks"):
        add("What the player made in the game is not whole after opening it again.", f"DEX makes these things again, with every component of the game, but what a package or the "
            f"engine has put on them is not saved: {_some(found['lacks'])}. A system of the game gives it to everybody who has none, for a new thing as for one that is back: "
            "`Query<(Entity, &Cow), Without<Mover>>`.", 2)
    said = {
        "goes on with nothing": ("A new player is asked to go on with something he never began.", "On the first start the title had the button Continue. It is DEX's; "
                                 "flow.saved_at(..) is not called before the first round.", 2),
        "not saved": ("The game is not saved in the pause.", "The tester played, opened the pause and waited, and nothing was saved. `flow.saved_at(\"\")` says that there is "
                      "nothing to go on with: is it called while the game goes on?", 3),
        "no way on": ("After closing the game there is nothing to go on with.", "The tester played, closed the game hard and opened it again, and the title had no button "
                      "Continue. DEX puts it there; the game must not lock or hide the button \"continue\".", 3),
        "nowhere": ("The button Continue leads nowhere.", "It was pressed on the title and no round began. Nothing in the game may open or close pages in that moment.", 3),
    }.get(found.get("stopped") or "")
    if said:
        add(*said)
    if found.get("at_the_end") is False:
        add("What was played last is gone when the window is closed.", "DEX saves when the player leaves. Nothing in the game may end the program itself (std::process::exit).", 3)
    if (found.get("ms") or 0) > SLOW:
        add("The game stands still for a moment whenever it is saved.", f"Reading all of it took {found['ms']:.0f} ms. Whoever keeps thousands of things which `new_round` makes "
            "the same every time (grass, stones) gives them no component of the game.", 1)
    return out
