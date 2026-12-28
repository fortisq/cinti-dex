"""What a player finds again: one level after the other, "Continue" on the title, and the first steps of a new player.

Tried in the running game: do the first steps with real keys and see each one go, win a level, see the next one open, close the game,
open it again. Then "Continue" is there and leads where it says, the levels stand as before, and no step comes a second time.

The test player (round_player.py) plays a round to its end when it can, but nobody wins every level of every game in a few
minutes. So this check says "win_now": a word that only the door for testers takes. The game then ends the round as it
always does, with the page of the result, the next level and the best results (bevy_templates/flow.rs.tmpl), and nothing
of that is skipped. The game keeps its things in a folder of its own here, so no player's progress is touched.

How a round is lost and won and how the whole game ends is tried in a third start (ending_test.py). What every game has, the settings,
the pause, the credits, leaving it, rides along in all three (standard_test.py). A button that only the game answers is pressed in a start of its
own (dead_buttons.py), when there is one.

`check(..)` starts the program twice and gives {"count", "won", "kept", "steps", "pictures", "continue", "taught"}; `faults(found,
template)` says what of it is wrong, for the repair; `kept(record)` whether progress was seen again after closing.
"""

from __future__ import annotations

import contextlib
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

import dead_buttons
import ending_test
import first_steps
import game_kinds
import game_levels
import game_log
import round_facts
import standard_test
import winning

WIN = "win_now"
FELL = 101                    # how a game ends that has a fault: guard.rs keeps this number of Rust's own
READY_SECONDS = 90.0
STEP_SECONDS = 12.0           # a page or a round is there long before; a big map is loaded already
RIGHT_MOVES = 45.0            # so long the game may show its own way through one level
STOOD = 8.0                   # and so long its right moves may change nothing
SETTLE = 0.6                  # a page comes softly, and a picture of it half way is dark
FIRST_STEP = 9.0              # the first one comes after a moment in which one looks around
AWAKE = 10.0                  # pictures a second. A game that draws fewer, on a busy computer, gets more time for the same thing
LONGER = 30.0                 # but so many seconds more at the most
STILL = 15.0                  # and one that draws none at all for so long hangs, however busy the computer is
USUAL = 2                     # so many levels are won in the usual test: the second one shows that "Next" leads on


def told(state: Any) -> list[dict]:
    """The list of levels, as the host tells it on every page: name, open, done, best."""
    rows = state.get("levels") if isinstance(state, dict) else None
    return [row for row in rows if isinstance(row, dict) and "open" in row and "done" in row] if isinstance(rows, list) else []


_CROSSES = {"WASD": ["w", "a", "s", "d"], "Arrows": ["up", "left", "down", "right"]}


def by_hand(hands: Any, step: dict) -> bool:
    """Does what the signs of this step say, with real keys and the mouse, as somebody would who reads it. ``hands``: round_player.Keys."""
    signs = [sign for sign in step["keys"] if sign not in "+-"]
    width, height = hands.size()
    x, y = width // 2, int(height * 0.45)         # the world, no plate
    mouse = next((sign for sign in signs if sign in ("Left", "Right", "Middle", "Mouse", "Wheel")), "")
    names = [_CROSSES.get(sign, [sign.lower()])[0] for sign in signs if sign != "Drag" and sign != mouse]
    if mouse == "Wheel":
        hands.wheel(x, y, 3)
    elif "Drag" in signs:
        hands.drag(x, y, x + width // 3, y, mouse.lower() or "left")
    elif mouse == "Mouse":
        for part in range(13):
            hands.point(x + (part - 6) * width // 20, y)
            time.sleep(0.04)
    elif mouse:
        hands.click(x, y, right=mouse == "Right")
    elif "+" in step["keys"]:
        hands.together(names, 0.3)
    elif names and step["seen"] != "move" and signs[0] in _CROSSES:
        for name in _CROSSES[signs[0]]:           # at the edge of a board one way leads nowhere
            hands.press(name, 0.12)
    elif names:
        hands.press(names[0], 0.9 if step["seen"] == "move" else 0.12)
    return bool(signs)


class Pictures:
    """The pictures a game draws while somebody waits for it. On a busy computer seconds prove nothing: a healthy button is answered
    after some pictures, however long they take."""

    def __init__(self, door: Any, clock: Callable[[], float]) -> None:
        self.door, self.clock = door, clock
        self.first = self.last = self._drawn()
        self.began = self.at = clock()

    def _drawn(self) -> int | None:
        """bridge.rs counts them; None when a game does not, or is gone."""
        found = getattr(self.door, "handled", lambda: None)()
        frames = found.get("frames") if isinstance(found, dict) else None
        return frames if isinstance(frames, int) else None

    def short(self, seconds: float) -> int | None:
        """None when there were as many as an awake game draws in so many seconds, or nobody counts them. Else how few, and 0 when the
        game stands still: none at all came any more for a long while."""
        now = self._drawn() if self.first is not None else None
        if now is None:
            return None
        if now != self.last:
            self.last, self.at = now, self.clock()
        if now - self.first >= max(5, seconds * AWAKE):
            return None
        return 0 if self.clock() - self.at >= STILL else max(1, now - self.first)

    def waits(self, seconds: float) -> bool:
        """Whether it is worth waiting longer: these seconds always, and then only for a game that is slow and does not hang."""
        gone, short = self.clock() - self.began, self.short(seconds)
        return gone < seconds or bool(short) and gone < seconds + min(LONGER, seconds * 4 + 10)


_NO_WAY_IN = re.compile(r"settings|credits|help|rules|controls|keys|level|map|place|day|record|score")


class Walk:
    """One start of the game: from the title into a level, won, and on into the next one."""

    def __init__(self, door: Any, *, clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep,
                 picture: Callable[[str], str | None] | None = None) -> None:
        self.door, self.clock, self.sleep, self.shoot = door, clock, sleep, picture or (lambda _name: None)
        self.steps: list[str] = []
        self.own = False
        self.began = clock()                # when the round began that runs now
        self.rows: list[dict] = []          # how the levels stood when the last one was won
        self.shown: dict[str, str] = {}     # the levels in which the game showed its own right moves: "" when they won it, else what came
        self.pictures: list[dict] = []
        self.short: int | None = None       # so few pictures came in a wait that was made longer and was in vain all the same; None: enough

    def watch(self) -> Pictures:
        return Pictures(self.door, self.clock)

    def too_busy(self, what: str) -> bool:
        """Whether the last wait was in vain because hardly a picture came: then nobody knows whether something is wrong."""
        if self.short:
            self.steps.append(f"{what}: only {self.short} pictures came in that time, so nobody knows")
        return bool(self.short)

    def until(self, wanted: Callable[[dict], Any], seconds: float = STEP_SECONDS) -> dict | None:
        """The state as soon as it is as wanted, or None. A slow game gets longer: what counts are its pictures."""
        pictures, self.short = self.watch(), None
        while True:
            state, gone = self.door.state(), self.clock() - pictures.began
            if isinstance(state, dict) and wanted(state):
                if gone > seconds and (few := pictures.short(seconds)):
                    self.steps.append(f"the computer was busy: {few} pictures in {gone:.0f} seconds")
                return state
            if not pictures.waits(seconds):
                self.short = pictures.short(seconds)
                return None
            self.sleep(0.2)

    def settle(self, seconds: float) -> None:
        """So many seconds, or as long as a slow game needs for as many pictures."""
        pictures = self.watch()
        self.sleep(seconds)
        while pictures.waits(seconds):
            self.sleep(0.2)
        self.short = pictures.short(seconds)

    def inside(self, wanted: Callable[[dict], Any] = lambda _state: True, seconds: float = STEP_SECONDS) -> dict | None:
        """The state as soon as somebody plays and it is as wanted. A game may open a page of its own when a round begins, an explanation with
        "Begin" or a talk: a player reads it and goes on, and so does this."""
        for _ in range(6):
            state = self.until(lambda state: state.get("phase") == "playing" and wanted(state) or standard_test.own_page(state), seconds)
            page = standard_test.own_page(state)
            if not page:
                return state
            name = standard_test.button(state, standard_test.LEADS_ON)
            if not name or not self.door.act(name):
                break
            self.steps.append(f"the game opened its page \"{page}\", and {name} led on")
            self.until(lambda now, page=page, there=len(state.get("actions") or {}): standard_test.own_page(now) != page or len(now.get("actions") or {}) != there, 3.0)
        return None

    def end(self, word: str, *phases: str) -> dict | None:
        """The word of a tester that ends the round, and the state when it has. One that falls into the moment in which a round begins is
        lost, as every button then is; so it is said again as long as the round goes on, and that it was lost says nothing about the game."""
        for seconds in (3.0, 4.0, STEP_SECONDS):
            if standard_test.own_page(self.door.state()):
                self.inside(seconds=3.0)
            self.door.act(word)
            state = self.until(lambda state: state.get("phase") in phases, seconds)
            if state is not None or (self.door.state() or {}).get("phase") != "playing":
                break
        return state if state is not None else self.until(lambda state: state.get("phase") in phases, 5.0)

    def press(self, state: dict, start: str) -> str | None:
        """Presses the button of the open page whose name begins like this."""
        name = next((name for name in state.get("actions") or {} if name.startswith(f"hud:{start}")), None)
        return name if name and self.door.act(name) else None

    def photo(self, name: str, what: str) -> None:
        self.sleep(SETTLE)
        if path := self.shoot(name):
            self.pictures.append({"path": path, "map": "", "what": what})

    def ready(self) -> list[dict]:
        """The levels on the title, which tells them from its first moment; [] when the game has none or never got there."""
        return told(self.until(lambda state: state.get("ready") is not False and state.get("phase") == "title", READY_SECONDS))

    def begin(self) -> bool:
        """Into a round, by the button of the title."""
        state = self.until(lambda state: state.get("phase") == "title", 2.0)
        # Where a long game lies already, a new one is asked for first (long.rs).
        names = ("continue", "start", "play") if state and state.get("saves") else ("start", "play", "continue")
        self.began = self.clock()
        pressed = bool(state) and (any(self.press(state, name) for name in names) or self._behind_a_page(state))
        if pressed and self.until(lambda state: state.get("phase") in ("playing", "paused"), 3.0):
            self.settle(0.3)
            if standard_test.own_page(self.door.state()):
                self.inside()
        return pressed

    def _behind_a_page(self, state: dict) -> bool:
        """Where one says first how strong the others are, or which car it shall be, the button to begin stands on that page."""
        page = (state.get("hud") or {}).get("screen")
        for button in [name for name in state.get("actions") or {} if name.startswith("hud:open_") and not _NO_WAY_IN.search(name)]:
            if not self.door.act(button) or not (there := self.until(lambda now: (now.get("hud") or {}).get("screen") != page, 4.0)):
                continue
            if any(self.press(there, name) for name in ("start", "play")):
                return True
            other = (there.get("hud") or {}).get("screen")
            if (back := next((name for name in there.get("actions") or {} if name.endswith(("_back", "zurueck"))), None)) and self.door.act(back):
                self.until(lambda now, other=other: (now.get("hud") or {}).get("screen") != other, 4.0)
        return False

    def page(self, name: str) -> None:
        """The page of the levels, photographed and left again."""
        state = self.until(lambda state: state.get("phase") == "title", 2.0) or {}
        buttons = [name for name in state.get("actions") or {} if name.startswith("hud:open_") and not name.endswith(("settings", "credits", "help"))]
        for button in sorted(buttons, key=lambda name: not any(word in name for word in ("level", "map", "place", "day"))):
            before = (state.get("hud") or {}).get("screen")
            if not self.door.act(button) or not (there := self.until(lambda now: (now.get("hud") or {}).get("screen") != before, 4.0)):
                continue
            found = any(name.startswith("hud:play_") for name in there.get("actions") or {})
            if found:
                self.photo(name, "the levels")
            page = (there.get("hud") or {}).get("screen")
            back = next((name for name in there.get("actions") or {} if name.endswith(("_back", "zurueck"))), None)
            if back and self.door.act(back):
                self.until(lambda now, page=page: (now.get("hud") or {}).get("screen") != page, 4.0)
            if found:
                return

    def goes_on(self) -> str | None:
        """What stands under "Continue" on the open title; None when there is no such button."""
        state = self.until(lambda state: state.get("phase") == "title", 4.0) or {}
        said = state.get("continue") if isinstance(state.get("continue"), dict) else {}
        self.own = bool(said.get("own"))            # the game itself keeps where one goes on, and only it knows where that is
        return str(said.get("line") or "") if "hud:continue" in (state.get("actions") or {}) else None

    def go_on(self) -> str:
        """Presses "Continue": the name of the level it leads to, "" for a page, "nowhere" when nothing comes."""
        state = self.until(lambda state: state.get("phase") == "title", 2.0) or {}
        page = (state.get("hud") or {}).get("screen")
        if not self.press(state, "continue"):
            return "nowhere"
        there = self.until(lambda state: state.get("phase") == "playing" or standard_test.own_page(state)
                           or state.get("phase") == "title" and (state.get("hud") or {}).get("screen") != page)
        if standard_test.own_page(there):
            there = self.inside()
        return "nowhere" if there is None else str(there.get("level") or "a round") if there.get("phase") == "playing" else ""

    def learn(self, plan: list[dict], hands: Any) -> dict:
        """The first steps, done with real keys. {"of", "shown": the first one, "tried", "gone"}; the game itself says the others."""
        found: dict[str, Any] = {"of": len(plan), "shown": "", "tried": [], "gone": []}
        first = self.until(lambda state: (state.get("first_steps") or {}).get("shown"), FIRST_STEP)
        if first is None:
            return {**found, "of": 0} if self.too_busy("first steps") else found
        found["shown"] = str(first["first_steps"].get("text") or "")
        self.photo("first_step", "a first step of a new player")
        # The one that is asked for now comes first, as a player does it. What only the game sees may need more than its key (a tank
        # that is chosen, a door that is near): that it stays then proves nothing.
        for step in sorted(plan, key=lambda step: step["name"] != first["first_steps"].get("now")):
            # Small boards may be won or lost by it: what is clicked then is a button of that page, and no step.
            if hands is None or (self.door.state() or {}).get("phase") != "playing" or not by_hand(hands, step):
                continue
            mine = step["seen"] == "game"
            if not mine:
                found["tried"].append(step["name"])
            if self.until(lambda state, name=step["name"]: name in ((state.get("first_steps") or {}).get("done") or []), 2.0 if mine else 4.0):
                found["gone"].append(step["name"])
        self.steps.append(f"first steps done by hand: {', '.join(found['gone']) or 'none'}")
        ended = self.door.state() or {}
        if ended.get("phase") in ("lost", "over"):
            again = next((name for name in ended.get("actions") or {} if name.startswith("hud:") and any(word in name for word in ("again", "retry", "restart"))), None)
            if again and self.door.act(again):
                self.inside()
        return found

    def shows(self, state: dict) -> bool:
        """The game itself says how this level stands: that there is no way, or its next right move."""
        if state.get("solvable") is False:
            self.shown[str(state.get("level") or "")] = "the game says that it cannot be solved"
        return winning.RIGHT_MOVE in (state.get("actions") or {})

    def by_right_moves(self, name: str) -> dict | None:
        """The moves the game itself says are right, one after the other: the state when they have won, else None, and why in ``shown``."""
        began, last, stood = self.clock(), None, self.clock()
        while self.clock() - began < RIGHT_MOVES:
            state = self.door.state() or {}
            if state.get("phase") in ("won", "moment"):
                self.shown[name] = ""
                return self.until(lambda state: state.get("phase") == "won")
            if state.get("phase") != "playing" or winning.RIGHT_MOVE not in (state.get("actions") or {}):
                self.shown[name] = "the game offered no right move any more"
                return None
            now = round_facts.facts(state)
            if now != last:
                last, stood = now, self.clock()
            elif self.clock() - stood > STOOD:
                self.shown[name] = "its right moves changed nothing any more"
                return None
            self.door.act(winning.RIGHT_MOVE)
            self.sleep(0.25)
        self.steps.append(f"{name}: the right moves had not won it after {RIGHT_MOVES:.0f} seconds")
        return None

    def win(self, most: int) -> dict:
        """Wins up to so many levels in a row. {"won": names, "stopped": why it went no further or ""}"""
        won: list[str] = []
        while True:
            state = self.until(lambda state: state.get("phase") in ("playing", "won") or standard_test.own_page(state))       # the first steps may have won it
            if standard_test.own_page(state):
                state = self.inside()
            if state is None:
                return {"won": won, "stopped": "no round"}
            name, number = str(state.get("level") or ""), state.get("level_number")
            if state["phase"] == "playing":
                self.sleep(SETTLE)
                state = (self.by_right_moves(name) if self.shows(state) else None) or self.end(WIN, "won")
            if state is None:
                return {"won": won, "stopped": "not won", "at": name}
            self.rows = rows = told(state)
            here = next((row for row in rows if row["name"] == name), {})
            place = rows.index(here) if here else -1
            after = rows[place + 1] if 0 <= place < len(rows) - 1 else None
            self.steps.append(f"won {name}" + (f", {after['name']} is {'open' if after['open'] else 'closed'}" if after else ""))
            if not here.get("done"):
                return {"won": won, "stopped": "not noted", "at": name}
            won.append(name)
            if len(won) == 1:
                self.photo("level_won", "a level was won")
            if after is None:
                return {"won": won, "stopped": ""}
            if not after["open"]:
                return {"won": won, "stopped": "still closed", "at": after["name"], "after": name}
            if len(won) >= most:
                return {"won": won, "stopped": ""}
            if not self.press(state, "next"):
                return {"won": won, "stopped": "no next", "at": name}
            there = self.inside(lambda state: state.get("level_number") != number)
            if there is None or there.get("level") != after["name"]:
                return {"won": won, "stopped": "led elsewhere", "at": after["name"], "after": name}


def _stands(rows: list[dict]) -> list[tuple]:
    return [(row["name"], bool(row["open"]), bool(row["done"]), str(row.get("best") or "")) for row in rows]


def _next(rows: list[dict]) -> str:
    """The level that waits: the first one that is open and not done. "" when there is none."""
    return next((row["name"] for row in rows if row["open"] and not row["done"]), "")


def check(start: Callable[[Path], Any], out: Path, *, most: int = USUAL, cancel: Callable[[], bool] | None = None,
          plan: list[dict] | tuple = (), look: standard_test.Look | None = None) -> dict:
    """``start(folder)`` starts the game with this folder for what it keeps and gives something with door, picture and close().
    ``plan``: the first steps of a new player (first_steps.of). ``look``: who goes through what every game has, unless that is proven."""
    kept_in = Path(out) / "kept"
    found: dict[str, Any] = {"count": 0, "won": [], "stopped": "", "kept": None, "steps": [], "pictures": [], "continue": {}, "taught": {}}
    before: list[dict] = []
    for time_of in ("first", "again"):
        if cancel and cancel():
            break
        with contextlib.closing(start(kept_in)) as game:
            walk = Walk(game.door, picture=lambda name, time_of=time_of: game.picture(f"{name}_{time_of}"))
            rows = walk.ready()
            if look and not standard_test.handed_over(game.door.state()):
                look = None
            if look:
                look.on(walk, game)
            if time_of == "first":
                found["count"], found["open"], found["names"] = len(rows), [row["name"] for row in rows if row["open"]], [row["name"] for row in rows]
                levels = len(rows) > 1
                if not levels and not plan and not look:
                    break
                found["continue"]["new"] = walk.goes_on()
                free = look.title() if look else True      # a way that ends on some page is noted, and says nothing about the levels
                if levels and free:
                    walk.page("levels")
                if free and not walk.begin():
                    found["stopped"] = "no start"
                elif free and plan:
                    found["taught"] = walk.learn(plan, getattr(game, "hands", None))
                if look and free and not found["stopped"]:
                    free = look.in_a_round() or not look.wrong
                if levels and free and not found["stopped"]:
                    found.update(walk.win(most))
                    before, found["shown"] = walk.rows, walk.shown
            else:
                if look:
                    look.again()
                if found["won"]:
                    # Whoever has won one and closed the game finds everything as it was, and a button that leads on.
                    found["kept"] = bool(rows) and _stands(rows) == _stands(before)
                    walk.steps.append(f"opened again: {sum(bool(row['done']) for row in rows)} done, {sum(bool(row['open']) for row in rows)} open")
                    says = walk.goes_on()
                    walk.photo("continue", "the title of somebody who comes back")
                    walk.page("levels")
                    wanted = "" if walk.own else _next(rows)
                    found["continue"].update(says=says, wanted=wanted, led=walk.go_on() if says is not None else None)
                    if found["continue"]["led"] == "nowhere" and walk.too_busy("Continue"):
                        found["continue"]["wanted"] = ""
                    walk.steps.append(f"\"Continue\" says {says!r} and leads to {found['continue']['led']!r}")
                    inside = bool(found["continue"]["led"]) and found["continue"]["led"] != "nowhere"
                else:
                    inside = bool(found["taught"].get("gone")) and walk.begin()
                if inside and found["taught"].get("gone"):
                    again = walk.until(lambda state: (state.get("first_steps") or {}).get("shown"), FIRST_STEP / 2)
                    now = str(((again or {}).get("first_steps") or {}).get("now") or "")
                    found["taught"]["again"] = now in found["taught"]["gone"]
                    walk.steps.append(f"first steps after opening it again: {now or 'none'}")
            if time_of == "first" and found["stopped"] and walk.too_busy(found["stopped"]):
                found["stopped"] = ""
            found["steps"] += walk.steps
            found["pictures"] += walk.pictures
        if look:
            look.closed(getattr(game, "ended", None))
        if not found["won"] and not found["taught"].get("gone") and not look:
            break
    shutil.rmtree(kept_in, ignore_errors=True)
    return found


def by_the_cross(game: Any) -> bool:
    """Closes the window as a player does, again and again, because the game may ask once. False when the program goes on. A slow game gets longer."""
    pictures = Pictures(game.door, time.monotonic)
    while not game.over(0) and pictures.waits(standard_test.LEAVES):
        game.windows.post_close(game.hwnd)
        game.over(2)
    return game.over(0)


class Started:
    """The packed game with a door, a window of its own and its own folder. It never covers the desk and makes no sound."""

    def __init__(self, exe: Path, engine: str, env: dict, folder: Path, pictures: Path) -> None:
        import live_test
        import live_windows
        import round_player

        port = live_test.free_port()
        env = {**env, "DEX_WINDOW": "window", "DEX_BRIDGE_PORT": str(port), "DEX_SAVE_DIR": str(folder), "DEX_PICTURE_DIR": str(pictures),
               **game_log.folder(folder / "log")}
        self.log, self.fell = folder / "log", ""
        self.windows, self.ended = live_windows, {}
        self.printed = Path(folder).parent / f"printed-{port}.txt"
        self.game = live_test._launch(exe, engine, env, printed=self.printed)
        window = live_windows.wait_for_window(self.game.pid, timeout=READY_SECONDS)
        self.hwnd = window[0] if window else None
        self.door = round_player.Door(f"http://127.0.0.1:{port}")
        self.picture = round_player.Camera(self.door, pictures, self.hwnd)
        self.hands = round_player.Keys(self.hwnd) if self.hwnd else None

    def over(self, seconds: float) -> bool:
        """Whether the program has ended by itself, waited for so long at most."""
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.game.wait(timeout=seconds)
        return self.game.poll() is not None

    def close(self) -> None:
        """As a player closes it, by the cross of the window; it asks once when something would be lost. ``ended`` says how it went: by
        "itself", by "the test" because it did not listen, or before anybody closed it (""), and with which last words it fell over."""
        self.fell = (game_log.matters(self.log) or "It left no log.") if self.game.poll() == FELL else ""
        self.ended = {"by": "" if self.game.poll() is not None or self.hwnd is None else "itself"}
        if self.hwnd is not None:
            by_the_cross(self)
        if self.game.poll() is None:
            self.ended["by"] = "the test" if self.hwnd is not None else ""
            self.game.terminate()
            try:
                self.game.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.game.kill()
        with contextlib.suppress(OSError):
            self.ended.update(code=self.game.poll(), fell=standard_test.last_words(self.printed.read_text(encoding="utf-8", errors="replace"), self.game.poll()))
            self.printed.unlink()


def run(exe: Path, engine: str, env: dict, out: Path, *, most: int = USUAL, cancel: Callable[[], bool] | None = None,
        template: dict | None = None, known: dict | None = None, assets: Path | None = None) -> dict:
    """``known``: what an earlier test of this build has found out about what every game has (standard_test.still).
    ``assets``: the open files of the project; beside the program they lie in one closed file (closed_files.py)."""
    assets = Path(assets or Path(exe).parent / "assets")
    plan = first_steps.of(template, first_steps.screen(assets))
    started: list[Started] = []

    def start(folder: Path) -> Started:
        started.append(Started(Path(exe), engine, env, folder, Path(out) / "stills"))
        return started[-1]
    proven = standard_test.still(known)
    look = None if proven else standard_test.Look(standard_test.pages_of(assets))
    found = check(start, Path(out), most=most, cancel=cancel, plan=plan, look=look)
    if not (cancel and cancel()):
        found["ending"] = to_the_end(start, Path(out), template, look)
        found["shown"] = {**(found.get("shown") or {}), **(found["ending"].get("shown") or {})}
    wanted = dead_buttons.wanted(assets)
    if (new := dead_buttons.left(wanted, (known or {}).get("buttons"))) and not (cancel and cancel()):
        found["buttons"] = dead_buttons.check(start, Path(out), new, cancel=cancel)
    if silent := dead_buttons.silent(assets):
        found.setdefault("buttons", {"works": {}, "dead": [], "open": {}})["dead"] += silent
    if proven or look and (look.seen or look.wrong or look.open):
        found["standards"] = proven or look.told()
    found["fell"] = next((one.fell for one in started if one.fell), "")
    return found


def to_the_end(start: Callable[[Path], Any], out: Path, template: dict | None, look: standard_test.Look | None = None) -> dict:
    """One more start: a round is lost and won, the ending of the whole game is seen (ending_test.py), and the game is left by its own button."""
    folder = Path(out) / "kept-end"
    try:
        with contextlib.closing(start(folder)) as game:
            walk = Walk(game.door, picture=lambda name: game.picture(name))
            rows = walk.ready()
            found = ending_test.through(walk, len(rows), can_lose=game_kinds.loses(template or {}))
            if look and found:
                look.on(walk, game).goodbye()
                look.ended(found)
        if look and found:
            look.closed(getattr(game, "ended", None))
        return found
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def kept(record: dict | None) -> bool | None:
    """Whether what was reached was found again after the game had been closed; None when nobody has looked."""
    return ((record or {}).get("levels") or {}).get("kept")


def taught(record: dict | None) -> set[str]:
    """The first steps of a new player that were seen done, in the round that was played or by hand here."""
    record = record or {}
    played = (record.get("first_steps") or {}).get("done") or []
    return {*played, *(((record.get("levels") or {}).get("taught") or {}).get("gone") or [])}


def faults(found: dict | None, template: dict | None) -> list[dict]:
    """What is wrong, for the repair. What was not tried is not claimed."""
    out: list[dict] = []
    if not found:
        return out
    if found.get("fell"):           # then nothing else that was seen says anything about the game
        return [{"what": "The game closed by itself while the levels were tried.", "bad": 3, "craft": "play", "kind": "closed by itself", "map": "",
                 "fix": f"The tester went from the title into a round, won it and went on. Its log says at the end:\n{found['fell']}"}]
    planned, count = game_levels.of(template), int(found.get("count") or 0)
    out += standard_test.faults(found.get("standards")) + dead_buttons.faults(found.get("buttons"))

    def add(kind: str, what: str, fix: str, bad: int, place: str = "") -> None:
        out.append({"what": what, "fix": fix, "bad": bad, "craft": "play", "kind": kind, "map": place})
    if len(planned) > 1 and count < len(planned):
        add("levels missing", f"The plan has {len(planned)} levels, and the game has {count or 'none'}.",
            "The levels of the plan are in the game already as data; `play_rounds(..).levels(&[..])` takes their place, so it needs a line for each of "
            f"them: {', '.join(row['name'] for row in planned[:8])}{' and so on' if len(planned) > 8 else ''}.", 2)
    at, after = found.get("at") or "", found.get("after") or ""
    said = {
        "no start": ("The button to start does nothing.", "The tester pressed it on the title, and no round began. Something in the game keeps the page open."),
        "no round": ("After a win the next round never began.", "The page of the result closed and nobody was in a round. `new_round` must build one from nothing."),
        "not won": (f"Winning {at} does not bring the page that says so.", "The round was ended with flow.won, and the page of the result did not come. "
                    "Nothing in the game may open or close pages in that moment."),
        "not noted": (f"Winning {at} is not noted.", "flow.won was said, and the level is not done. Is the round begun with flow.begin(..) under another number?"),
        "still closed": (f"Winning {after} does not open {at}.", "DEX opens the next level after flow.won. Nothing in the game may lock its card."),
        "no next": (f"After {at} no button leads to the next level.", "The page of the result needs its button \"Next\"; nothing in the game may lock it."),
        "led elsewhere": (f"After {after} the button \"Next\" does not lead to {at}.", "new_round builds the level that `flow.level()` says. Nothing else may begin a round "
                          "in that moment."),
    }.get(found.get("stopped") or "")
    if said:
        add("next level", *said, 3 if found["stopped"] in ("no start", "no round") else 2, at)
    for name, why in (found.get("shown") or {}).items():
        if why:
            add("cannot be won", f"{name} cannot be won.", f"The tester did nothing but \"{winning.RIGHT_MOVE}\" in this level, and flow.won never came: {why}. Either the search in "
                "the game goes wrong, or the rules never say that it is won, or the level has no way to its end.", 3, name)
    if found.get("won") and found.get("kept") is False:
        add("levels forgotten", "What you have reached is gone when you open the game again.", "The tester won a level, closed the game and opened it again with the same "
            "folder: the levels stood there otherwise than before. DEX keeps them; the game must not call forget on names that begin with \"level: \".", 3)
    on = found.get("continue") or {}
    if on.get("new") is not None:
        add("continue", "A new player is asked to go on with something he never began.", "On the first start the title had the button Continue. It is DEX's: the "
            "game calls flow.saved_at(..) only when a round has something to go on with, never in new_round or before the first round.", 2)
    if "says" in on and not found.get("stopped"):
        if on["says"] is None and on["wanted"] and found.get("kept") is not False:
            add("continue", "After a win the title has no button to go on with.", "The tester won a level, closed the game and opened it again. DEX puts Continue on the "
                "title then; the game must not lock or hide the button \"continue\".", 2)
        elif on["says"] is not None and on["wanted"] and on["led"] != on["wanted"]:
            add("continue", f"The button Continue says {on['says'] or on['wanted']} and does not lead there.", "new_round builds the level that `flow.level()` says. Nothing "
                "else may begin a round in that moment, and flow.saved_at(..) is only for one long state of the game itself.", 2)
    steps = found.get("taught") or {}
    if steps.get("of") and not steps.get("shown") and not found.get("stopped"):
        add("first steps", "A new player is never shown how to begin.", "DEX shows the first steps while `flow.playing()` is true and nobody talks. In the first seconds of "
            "a round none came: is a page, a talk or a dark hud.cover open all the time?", 2)
    if steps.get("again"):
        add("first steps", "The first steps come again although they were done.", "DEX remembers them; the game must not call forget on the name \"first steps\".", 2)
    return out if said else out + ending_test.faults(found.get("ending"))
