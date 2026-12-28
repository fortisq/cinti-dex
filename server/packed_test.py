"""The file that the player gets, tried as he would: unpacked into a folder with spaces and foreign letters in its name, started from there on
an account that knows nothing of DEX, played to a win and an ending, left by its own button, and opened again. Once, as the last step of a build.

What was proven in the game before it was packed (standard_test.py, ending_test.py) is gone through here once more in its short form, because
this is the program somebody will really play: other folders, other rights, no tools beside it. ``first`` and ``again`` are the two starts;
game_package.try_out calls them with the running program. A game that keeps the way through its pages to itself is only started and closed.

The round is ended as won by the test. That it can be won is another matter (winning.py), and ``lines`` never says otherwise.
"""

from __future__ import annotations

import contextlib
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

import ending_test
import level_test
import standard_test


class Here:
    """A program that somebody else has started, with a door, a window and hands: what level_test.Started has."""

    def __init__(self, url: str, process: subprocess.Popen, pictures: Path) -> None:
        import live_windows
        import round_player

        self.game, self.windows = process, live_windows
        window = live_windows.wait_for_window(process.pid, timeout=20)
        self.hwnd = window[0] if window else None
        self.door = round_player.Door(url)
        self.picture = round_player.Camera(self.door, pictures, self.hwnd)
        self.hands = round_player.Keys(self.hwnd) if self.hwnd else None
        self.ended: dict[str, Any] = {}

    def over(self, seconds: float) -> bool:
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.game.wait(timeout=seconds)
        return self.game.poll() is not None

    def cross(self) -> None:
        if self.hwnd is None or self.over(0):
            return
        self.ended = {"by": "itself" if level_test.by_the_cross(self) else "the test"}


class Stopped(Exception):
    """Somebody pressed stop."""


class Tried:
    """Both starts of the packed game and what came of them. That the test itself breaks off never says anything against the game."""

    def __init__(self, assets: Path, pictures: Path, stop: Callable[[], bool] | None = None) -> None:
        self.stop = stop
        pictures.mkdir(parents=True, exist_ok=True)
        self.pictures, self.look = pictures, standard_test.Look(standard_test.pages_of(assets))
        self.found: dict[str, Any] = {"handed": False, "won": None, "ending": {}, "levels": None, "steps": [], "stopped": ""}
        self.rows: list[tuple] = []

    def first(self, url: str, process: subprocess.Popen) -> None:
        self._start(self._first, url, process)

    def again(self, url: str, process: subprocess.Popen) -> None:
        self._start(self._again, url, process)

    def _start(self, part: Callable[[Any], None], url: str, process: subprocess.Popen) -> None:
        try:
            part(Here(url, process, self.pictures))
        except Stopped:
            self.found["stopped"] = "somebody pressed stop"
        except Exception as error:  # noqa: BLE001 - the game has started, and that is what the file has to prove
            self.found["stopped"] = f"{type(error).__name__}: {error}"

    def ended(self, ran: dict) -> None:
        """What the program had printed when it was over."""
        self.look.closed({"by": "", "fell": standard_test.last_words(str(ran.get("printed") or ""), ran.get("code"))})

    def _sleep(self, seconds: float) -> None:
        if self.stop and self.stop():
            raise Stopped
        time.sleep(seconds)

    def _walk(self, game: Any) -> level_test.Walk:
        walk = level_test.Walk(game.door, picture=game.picture, sleep=self._sleep)
        self.found["steps"] = walk.steps = [*self.found["steps"]]
        return walk

    def _first(self, game: Any) -> None:
        walk = self._walk(game)
        if not standard_test.handed_over(game.door.state()):
            game.cross()
            self.look.on(walk, game).closed(game.ended)
            return
        self.found["handed"] = True
        levels = walk.ready()
        self.look.on(walk, game).title()
        if walk.begin():
            # A list that lay beside the game before it was packed is missing in here, and then the first round may be an empty one.
            if (state := walk.inside()) and state.get("solvable") is False:
                self.found["no_way"] = str(state.get("level") or "the first round")
            self.look.in_a_round(on=False)
        end = self.found["ending"] = ending_test.through(walk, len(levels), can_lose=False)
        self.found["won"] = end.get("won")
        self.look.ended(end)
        state = walk.until(lambda state: state.get("phase") == "title", 1.0)
        self.rows = level_test._stands(level_test.told(state)) if state else []
        self.look.goodbye(erase=False)
        if not game.over(0):
            game.cross()
            self.look.closed(game.ended)

    def _again(self, game: Any) -> None:
        walk = self._walk(game)
        rows = level_test._stands(walk.ready())
        if self.found["handed"]:
            self.look.on(walk, game).again()
            if self.rows:
                self.found["levels"] = rows == self.rows
                walk.steps.append(f"opened again: {sum(row[2] for row in rows)} of {len(rows)} levels done")
            walk.photo("packed_again", "the packed game, opened again")
        game.cross()
        self.look.on(walk, game).closed(game.ended)

    def told(self) -> dict:
        """{"handed", "won", "ending", "levels", "steps", "standards", "faults"}"""
        return {**self.found, "standards": self.look.told(), "faults": self.faults()}

    def faults(self) -> list[dict]:
        out = [*standard_test.faults(self.look.told()), *ending_test.faults(self.found["ending"])]
        if name := self.found.get("no_way"):
            out.append({"what": f"In the packed game {name} cannot be solved.", "bad": 3, "craft": "play", "kind": "the packed game", "map": "",
                        "fix": "The game itself said so in its state (\"solvable\": false) when the round had just begun. Does it read a file that is not in \"assets\", or something of "
                               "this PC? A packed game has only what lies in there."})
        if self.found["levels"] is False:
            out.append({"what": "What you have reached is gone when you open the game again.", "bad": 3, "craft": "play", "kind": "levels forgotten", "map": "",
                        "fix": "In the packed game every level was won, the game was left and opened again, and the levels stood there otherwise than before. DEX keeps "
                               "them; the game must not call forget on names that begin with \"level: \"."})
        return out


def lines(tried: dict | None) -> list[str]:
    """What the owner reads about it. Only what was seen."""
    found = (tried or {}).get("looked") or {}
    if not found.get("handed"):
        return []
    seen, end = (found.get("standards") or {}).get("seen") or {}, found.get("ending") or {}
    first = ["changed the settings"] * ("settings" in seen) + ["ended a round as won"] * bool(found.get("won")) + [
        "went through the ending to its thanks"] * (ending_test.seen(end) is True) + ["left it by its own button"] * ("quit" in seen)
    kept = ["the settings"] * ("kept" in seen) + ["the levels"] * (found.get("levels") is True)
    said = [f"In the packed game I {_and(first)}."] if first else []
    return said + ([f"Then I opened it again: {_and(kept)} were as I had left them."] if kept else [])


def _and(parts: list[str]) -> str:
    return " and ".join(filter(None, [", ".join(parts[:-1]), parts[-1]]))
