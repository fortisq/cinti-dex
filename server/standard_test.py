"""What every game has, tried in the running game by somebody who presses each button once: the settings and that they are still there
after closing, louder and quieter, the credits, the list of keys, the pause, the same round anew, back to the start page, the question
before a round is lost, "Erase my progress", and leaving the game by its own button and by the cross of the window.

It is no start of its own. It rides along in the starts of level_test.py, which opens the game, closes it and opens it again anyway:
first start: ``title()`` on the start page, then ``in_a_round()``; second start: ``again()``; third start, after the ending: ``goodbye()``.
A build plays its game after every repair. What was proven in it once is not gone through again (``still``); the packed file, which the
player gets, is gone through once more at the very end (packed_test.py).

Only a game that hands its way over to DEX is tried (its state has "ending", flow.rs.tmpl). Any other game says and shows what it did before.

Three things may come of each standard, and they are never mixed up: it was *seen*, it is *wrong* (what was pressed, what should have come,
what came, and a photo), or nobody could look (*open*, with the reason). ``faults`` makes jobs for the repair out of what is wrong,
``rows`` tells the list of promises (quality.py) about all of it. WHAT is the list of the standards itself.
"""

from __future__ import annotations

import json
import re
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, Callable

import round_facts

SETTINGS, CREDITS, KEYS = ("open_settings", "settings", "*_settings"), ("settings_credits", "open_credits", "credits", "*_credits"), (
    "settings_controls", "open_controls", "controls", "*_controls", "open_keys", "keys", "open_help", "help")
RESTART, MENU, BACK = ("restart", "*_restart", "again"), ("to_main_menu", "main_menu", "to_menu", "*_main_menu", "*_to_menu"), ("back", "close", "*_back")
REAL_TIME = round_facts.some("uptime fps timestamp frame clock")
STAY, GO, QUIT = ("ask_stay",), ("ask_go",), ("quit", "exit", "quit_game", "exit_game", "quit_to_desktop")
VOLUMES = ("all_volume", "sound_volume", "music_volume")
LOUD, QUIET = 1.0, 0.2
QUIETER, AS_LOUD = 0.6, 0.85      # so much of it is left at a fifth: heard to be quieter; and what is left when nothing listens
PAGE = 4.0
WORTH_ASKING = 10.5         # seconds in a round, as flow.rs has it
LEAVES = 8.0
FELL_OVER = 101             # the code of a program that fell over (guard.rs)

# name, what the owner reads in the list, whose standard it is (game_systems.json), what is wrong when it is wrong, what the developer can do.
WHAT: dict[str, tuple[str, str, str, str]] = {
    "settings": ("Settings", "settings_page", "A setting does not stay where the player puts it.",
                 "The page and its lines are DEX's. Nothing in the game may write to those lines, open or close pages, or put a page of its own there."),
    "kept": ("The settings are still there after closing the game", "settings_kept", "The settings are forgotten when you close the game.",
             "DEX keeps them beside what the game remembers. Nothing in the game may set DexVolume, DexCalm or the lines of the settings when it starts."),
    "volume": ("Louder and quieter", "volumes", "The volume in the settings changes nothing you hear.",
               "DEX plays every sound at the volume of the settings. Nothing in the game may write to DexVolume, and every sound is played with play_sound, "
               "play_at or a DexLoop, never with an AudioPlayer of its own."),
    "credits": ("Credits", "credits", "The credits cannot be reached.",
                "DEX makes the page \"credits\" and its button on the page of the settings. Nothing in the game may lock, hide or replace either."),
    "keys": ("The list of keys", "key_list", "The list of keys cannot be reached.",
             "DEX makes the page \"controls\" and its button. Nothing in the game may lock, hide or replace either."),
    "pause": ("Pause and go on", "pause", "The pause does not work.",
              "Escape and the test action \"pause\" open DEX's page, and \"Resume\" leads back into the same round. Nothing in the game may open or close pages."),
    "restart": ("The same round anew", "game_flow", "The button to begin the round anew does not do it.",
                "DEX clears the round away and calls new_round. It has to build the round from nothing, and nothing in the game may open or close pages."),
    "menu": ("Back to the start page", "game_flow", "From the pause no button leads to the start page.",
             "DEX opens \"main_menu\" by itself. Nothing in the game may open or close pages, or begin a round, while flow.playing() is false."),
    "question": ("A question before a round is lost", "ask_before_loss", "The question before a round is lost does not do what it says.",
                 "\"Keep playing\" leads back into the same round, the other button does what was asked. Both are DEX's; nothing in the game may answer to them."),
    "best": ("Your best result", "result_page", "", ""),
    "erase": ("Erase my progress", "remember", "Erasing the progress does not erase it.",
              "DEX lets go of everything the game remembered. A game that holds it in a resource as well reads it anew with recall(..) in new_round."),
    "cross": ("Closing the window", "window", "The window does not close.",
              "The cross ends the program; DEX asks once when a round would be lost. No system of the game may wait, loop for ever or write to AppExit."),
    "quit": ("Leaving by the button", "game_flow", "The button to leave the game does not end it.",
             "DEX ends the program after \"Quit\". Nothing in the game may answer to that button or keep the program busy."),
}
# The lines of the settings that are DEX's (hud_settings.rs.tmpl); what another one does only the game knows.
HOSTS_LINES = frozenset(("all_volume", "music_volume", "sound_volume", "surroundings_volume", "speech_volume", "full_screen", "picture_brightness", "picture_shaking",
                         "picture_flashes", "picture_blood", "view_speed", "view_upside_down"))
# The pages over a round that are DEX's, and how the button is called that leads on from one of the game's own.
HOSTS_PAGES = ("pause", "settings", "controls", "credits", "question", "play", "")
LEADS_ON = ("begin", "start", "go", "ok", "*_begin", "*_start", "*_go", "*_ok", "begin_*", "start_*", "continue", "next", "*_continue", "*_next", "close", "*_close", "back", "*_back", "*")
STANDS = 1.2                # seconds between two looks at a world that should stand still
NOBODY = "nobody has tried it yet"
TOO_BUSY = "the computer was too busy for the test to tell"
NOT_HERE = "this game has no such thing"         # and nobody misses it: no word about it to the owner
FULL_SCREEN = "the test never covers your screen, so nobody has tried it in this game; it is the same in every game"


def handed_over(state: Any) -> bool:
    """Only such a game has all of this from DEX."""
    return isinstance(state, dict) and isinstance(state.get("ending"), dict)


def button(state: dict | None, names: tuple[str, ...]) -> str | None:
    """The first button of the open page that is called like one of these."""
    there = [name for name in (state or {}).get("actions") or {} if name.startswith("hud:") and "=" not in name]
    return next((name for wanted in names for name in there if fnmatchcase(name.removeprefix("hud:"), wanted)), None)


def _page(state: dict | None) -> str:
    return str(((state or {}).get("hud") or {}).get("screen") or "")


def own_page(state: dict | None) -> str:
    """The page the game itself has opened over the round, an explanation with "Begin", a talk, a market; "" when there is none."""
    page = _page(state)
    return page if (state or {}).get("phase") == "paused" and page not in HOSTS_PAGES and not page.endswith("_settings") else ""


def stands_still(one: dict | None, two: dict | None, three: dict | None) -> list[str]:
    """What went on changing between three looks at a world that stands still. What only came to rest at first does not count, nor what counts real time."""
    facts = [{key: value for key, value in round_facts.flat(state).items() if key.split("/")[0] not in ("hud", "round_things", "pointer", "settings")
              and not round_facts.stems(key) & REAL_TIME} for state in (one, two, three)]
    return sorted(key for key in facts[0] if all(key in facts[place + 1] and facts[place][key] != facts[place + 1][key] for place in (0, 1)))


def _where(state: dict | None) -> str:
    """Where the game is, for whoever has to mend it."""
    if not state:
        return "the game did not answer any more"
    page = _page(state)
    return f"the page \"{page}\" was open" if page and page != "play" else "the round went on" if state.get("phase") == "playing" else f"the game said \"{state.get('phase')}\""


def _same(one: Any, other: Any) -> bool:
    numbers = all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in (one, other))
    return abs(one - other) < 0.02 if numbers else one == other


def _name_of(sound: dict) -> str:
    """"click-2" and "click-4" are two recordings of one sound."""
    return re.sub(r"-\d+$", "", str(sound.get("name") or ""))


def _loud(sound: dict) -> float:
    return max(float(sound.get("left") or 0), float(sound.get("right") or 0))


def last_words(printed: str, code: int | None) -> str:
    """Why a program fell over, by what it printed or by its number (guard.rs); "" when it did not."""
    if "panicked at" in printed:
        return " ".join(printed[printed.index("panicked at"):].partition("note: run with")[0].split())[:600]
    return f"it ended with the code {FELL_OVER}" if code == FELL_OVER else ""


def pages_of(assets: str | Path) -> set[str] | None:
    """The pages this game has by its hud.json, beside those that DEX adds to every game. ``assets``: the open files of the project; beside the
    program they lie in one closed file (closed_files.py). None when there is no such list, and then nobody says that a page is not missed."""
    try:
        spec = json.loads((Path(assets) / "hud" / "hud.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {name for name, wanted in (("credits", "credits" in (spec.get("screens") or {})), ("controls", spec.get("controls") or "controls" in (spec.get("screens") or {}))) if wanted}


class Look:
    """What was found out about one game, over all its starts."""

    def __init__(self, pages: set[str] | None = None) -> None:
        self.pages = pages                      # None: nobody knows which ones it has
        self.seen: dict[str, str] = {}
        self.wrong: list[dict] = []
        self.open: dict[str, str] = {}
        self.left: dict[str, Any] = {}          # the settings as the first start left them
        self.loud: dict[str, float] = {}        # how loud each sound of the start page is with everything turned up
        self.pictures: list[dict] = []
        self.walk: Any = None
        self.game: Any = None

    def on(self, walk: Any, game: Any) -> "Look":
        """The start that is being looked at now."""
        self.walk, self.game = walk, game
        return self

    def told(self) -> dict:
        wrong = {item["standard"] for item in self.wrong}
        return {"seen": {key: how for key, how in self.seen.items() if key not in wrong}, "wrong": self.wrong,
                "open": {key: why for key, why in self.open.items() if key not in wrong and key not in self.seen}, "pictures": self.pictures}

    # -- hands ---------------------------------------------------------------------
    def _state(self) -> dict:
        return self.walk.door.state() or {}

    def _go(self, name: str | None, wanted: Callable[[dict], Any], seconds: float = PAGE) -> dict | None:
        """Presses it and waits for what should come. An answer that got lost on a busy computer proves nothing: only what comes counts."""
        if not name:
            return None
        self.walk.door.act(name)
        return self.walk.until(wanted, seconds)

    def _fails(self, standard: str, pressed: str, expected: str, happened: str = "") -> None:
        """Something else came than should have. A game that is gone is a matter of its own and says nothing about a button, and neither
        does one that drew only a few pictures in all that time. One that drew none at all stood still, and that is wrong."""
        state = self.walk.door.state()
        if state is None or any(item["standard"] == standard for item in self.wrong):
            return
        if self.walk.too_busy(standard):
            self.open[standard] = TOO_BUSY
            return
        stands = self.walk.short == 0
        if stands:
            happened = "the whole game stood still"
        photo = None if stands else self.walk.shoot(f"wrong_{standard}")
        self.wrong.append({"standard": standard, "pressed": pressed, "expected": expected, "happened": happened or _where(state),
                           **({"picture": str(photo)} if photo else {})})
        self.walk.steps.append(f"{standard}: {self.wrong[-1]['happened']}")

    def _picture(self, name: str, what: str) -> None:
        before = len(self.walk.pictures)
        self.walk.photo(name, what)
        self.pictures += self.walk.pictures[before:]

    # -- the start page ------------------------------------------------------------
    def title(self) -> bool:
        """First start: every line of the settings, how loud it is, the credits and the keys. False when no way led back to the start page."""
        home = self._state()
        state = self._settings(home)
        if state is None:
            return _page(self._state()) == _page(home)
        self._lines(state)
        if self._leaf("credits", "credits", CREDITS) and self._leaf("keys", "controls", KEYS):
            self._home(_page(home))
        return _page(self._state()) == _page(home)

    def _settings(self, home: dict) -> dict | None:
        """Opens the page of the settings."""
        name = button(home, SETTINGS)
        if name is None:
            self.open["settings"] = "the start page has no button for them"
            return None
        state = self._go(name, lambda state: isinstance(state.get("settings"), dict))
        if state is None:
            self._fails("settings", name, "the page of the settings")
        return state

    def _home(self, page: str) -> None:
        name = button(self._state(), BACK)
        if name is None or self._go(name, lambda state: _page(state) == page) is None:
            self._fails("settings", name or "nothing, for there was no such button", f"back to the page \"{page}\"")

    def _groups(self, state: dict) -> list[str]:
        return [name for name in state.get("actions") or {} if name.startswith("hud:settings_groups=")] or [""]

    def _turn_to(self, group: str) -> dict:
        if group:
            self.walk.door.act(group)
            self.walk.settle(0.3)
        return self._state()

    def _lines(self, state: dict) -> None:
        """Every line is moved once and stays there, so that the next start can look whether it is as it was left."""
        moved, deaf, slow = [], [], False
        for group in self._groups(state):
            now = self._turn_to(group)
            lines = [name for name in now.get("actions") or {} if name.startswith("hud:") and "=" not in name
                     and name[4:] in (now.get("settings") or {}) and name[4:] != "full_screen"]
            if any(name[4:] in VOLUMES for name in lines):
                self._volume(next(name for volume in VOLUMES for name in lines if name[4:] == volume))
            for name in lines:
                (moved if self._move(name) else deaf).append(name[4:])
                slow |= name[4:] in deaf and self.walk.too_busy(name)
        self.left = dict(self._state().get("settings") or {})
        if slow:
            self.open["settings"] = TOO_BUSY
        elif deaf:
            self._fails("settings", ", ".join(f"hud:{name}" for name in deaf), "the line stands where it was put", "it stood where it had been before")
        elif moved:
            self.seen["settings"] = f"{len(moved)} lines were moved, and each stayed where it was put"
            if own := [str(name).replace("_", " ") for name in moved if name not in HOSTS_LINES]:
                self.seen["settings"] += f"; whether {', '.join(own[:4])} {'changes' if len(own) == 1 else 'change'} anything in the game was not looked at"

    def _move(self, name: str) -> bool:
        line = name[4:]
        was = (self._state().get("settings") or {}).get(line)
        to = (not was) if isinstance(was, bool) else 0.35 if was > 0.5 else 0.65
        self.walk.door.act(name if isinstance(was, bool) else f"{name}={to}")
        there = self.walk.until(lambda state: _same((state.get("settings") or {}).get(line), to), 2.0) is not None
        if there and line == "picture_brightness":          # the photos that follow show the game as bright as it was made
            self.walk.door.act(f"{name}={was}")
            self.walk.until(lambda state: _same((state.get("settings") or {}).get(line), was), 2.0)
        return there

    # -- how loud it is --------------------------------------------------------------
    def _volume(self, name: str) -> None:
        """The game says how loud each sound is that it plays now (sound.rs), so nobody needs loudspeakers for this."""
        loud, short = self._heard(name, LOUD), self.walk.short
        quiet = self._heard(name, QUIET)
        self.walk.short, self.loud = self.walk.short or short, loud
        both = [quiet[sound] / loud[sound] for sound in loud if sound in quiet and loud[sound] > 0.004]
        if not both:
            self.open["volume"] = "nothing was to be heard on the start page"
            return
        rest = sorted(both)[len(both) // 2]
        if rest < QUIETER:
            self.seen["volume"] = f"at a fifth of the volume {', '.join(sorted(set(loud) & set(quiet))[:3])} came {round(100 * rest)} percent as loud"
        elif rest > AS_LOUD:
            self._fails("volume", f"{name}={QUIET}", "everything becomes quieter", f"{', '.join(sorted(set(loud) & set(quiet))[:3])} stayed as loud as before")
        else:
            self.open["volume"] = "the test could not tell"

    def _heard(self, name: str, part: float) -> dict[str, float]:
        """How loud each sound is that is heard at this volume; the click of the slider is one of them."""
        sounds = getattr(self.walk.door, "sounds", lambda: None)
        last = max((float(item.get("at") or 0) for item in (sounds() or {}).get("last") or []), default=-1.0)
        self.walk.door.act(f"{name}={part}")
        self.walk.settle(0.5)
        first = max((float(item.get("at") or 0) for item in (sounds() or {}).get("last") or []), default=last)
        self.walk.door.act(f"{name}={part}")      # the first click may still have had the volume from before
        self.walk.settle(0.7)
        now, out = sounds() or {}, {}
        for item in [*(now.get("now") or []), *(item for item in now.get("last") or [] if float(item.get("at") or 0) > first)]:
            out[_name_of(item)] = max(out.get(_name_of(item), 0.0), _loud(item))
        return out

    # -- the credits and the keys -----------------------------------------------------
    def _leaf(self, standard: str, page: str, names: tuple[str, ...]) -> bool:
        """A page that is only read: opened by its button on the page of the settings, photographed and left again. False: no way leads on."""
        from_page, name = _page(self._state()), None
        for group in self._groups(self._state()):
            name = button(self._turn_to(group), names)
            if name:
                break
        if name is None:
            if self.pages is None:
                self.open[standard] = "the test did not find the list of its pages"
            elif page in self.pages:
                self._fails(standard, "every group of the settings", f"a button that opens the page \"{page}\"", "there was none")
            else:
                self.open[standard] = NOT_HERE
            return True
        for again in ("", ", for the second time"):              # one that opens only once is no page to look something up
            if self._go(name, lambda state: _page(state) == page) is None:
                self._fails(standard, name + again, f"the page \"{page}\"")
                return _page(self._state()) == from_page
            if not again:
                self._picture(standard, WHAT[standard][0].lower())
            back = button(self._state(), BACK)
            if back is None or self._go(back, lambda state: _page(state) == from_page) is None:
                self._fails(standard, (back or "nothing, for there was no way back") + again, f"back to the page \"{from_page}\"")
                return False
        self.seen[standard] = "the page was opened, read and left again, twice"
        return True

    # -- in a round ---------------------------------------------------------------------
    def _pause(self) -> dict | None:
        """The pause, by its key as a player opens it, else by its action."""
        hands = getattr(self.game, "hands", None)
        paused = lambda state: state.get("phase") == "paused"  # noqa: E731
        if own_page(self._state()):         # a book or a talk that lies over the round is not the pause: it is read and left first
            self.walk.inside(seconds=PAGE)
        if paused(state := self._state()):
            return state
        if hands is not None:
            hands.press("escape", 0.12)
            if state := self.walk.until(paused, 2.5):
                return state
        return self._go("pause", paused)

    def _what_moves(self) -> list[str]:
        """In the open pause: what goes on all the same, as the game itself tells it."""
        self.walk.settle(0.4)
        looks = [self._state()]
        for _ in range(2):
            self.walk.sleep(STANDS)
            looks.append(self._state())
        return [" ".join(key.split("/")) for key in stands_still(*looks)] if all(state.get("phase") == "paused" for state in looks) else []

    def _playing(self, seconds: float = 12.0, but: Any = None) -> dict | None:
        """In a round; ``but``: the number of the one before, when it has to be another one."""
        return self.walk.inside(lambda state: but is None or state.get("round") != but, seconds)

    def in_a_round(self, on: bool = True) -> bool:
        """The pause and its buttons, one after the other, and the question before a round is lost. It ends in a new round, which is True
        when it runs, or with ``on`` False on the start page."""
        state = self._playing() or {}
        if not state and not self._into_a_round():
            return False
        number = self._state().get("round")
        paused = self._pause()
        if paused is None:
            if self._state().get("phase") == "playing":             # else it was won or lost meanwhile, and nobody knows
                self._fails("pause", "Escape, and the test action \"pause\"", "the page of the pause")
            return self._into_a_round()
        moved = self._what_moves()
        back = button(paused, ("resume", "*resume", "continue"))
        if back is None or (state := self._go(back, lambda state: state.get("phase") == "playing")) is None:
            self._fails("pause", back or "nothing, for there was no such button", "the round goes on")
            return False
        if state.get("round") != number:
            self._fails("pause", back, "the same round goes on", "another round had begun")
        if moved:
            self._fails("pause", "Escape, and then nothing for some seconds", "everything stands still while the pause is open", f"{', '.join(moved[:4])} went on changing")
        self.seen["pause"] = "opened, everything stood still, and the same round went on"
        # DEX asks only when a round has lasted for a while.
        self.walk.sleep(max(0.0, WORTH_ASKING - (self.walk.clock() - self.walk.began)))
        self._leave_the_round("restart", RESTART, lambda state: (state.get("phase") == "playing" or own_page(state)) and state.get("round") != number, "a new round")
        if own_page(self._state()):
            self.walk.inside(seconds=PAGE)
        if "question" not in self.seen and not any(item["standard"] in ("question", "restart") for item in self.wrong):
            self.walk.sleep(WORTH_ASKING * 1.25)          # a game that stood still for a moment has not counted all of those seconds
        left = self._leave_the_round("menu", MENU, lambda state: state.get("phase") == "title", "the start page")
        self.open.setdefault("question", "nothing was asked when the round was left")
        if not on:
            return left
        return self._into_a_round()

    def _into_a_round(self) -> bool:
        """From wherever a button has led, back to playing, so that the rest of the test can go on."""
        for _ in range(4):
            state = self._state()
            if state.get("phase") == "playing":
                return True
            if state.get("phase") == "title":
                self.walk.begin()
            elif own_page(state):
                self.walk.inside(seconds=PAGE)
            else:
                self._go(button(state, {"question": GO, "paused": ("resume",)}.get(state.get("phase"), (*RESTART, "try_again", "play_again", "retry"))), lambda now, was=state.get("phase"): now.get("phase") != was)
            self._playing(PAGE)
        return False

    def _leave_the_round(self, standard: str, names: tuple[str, ...], there: Any, called: str) -> bool:
        """One button of the pause that ends the round. The first time DEX asks, the answer is "Keep playing"."""
        asked = "question" in self.seen or any(item["standard"] == "question" for item in self.wrong)
        for _ in range(2):
            paused = self._pause()
            name = button(paused, names)
            if paused is None or name is None:
                self.open.setdefault(standard, "the pause has no such button" if paused else NOBODY)
                if paused:
                    self._go(button(paused, ("resume",)), lambda state: state.get("phase") == "playing")
                return False
            number = paused.get("round")
            state = self._go(name, lambda state: state.get("phase") == "question" or there(state), 12.0)
            if state is None:
                self._fails(standard, name, called)
                return False
            if state.get("phase") != "question":
                break
            if not asked:
                asked = True
                self._picture("question", "the question before a round is lost")
                stay = button(state, STAY)
                back = self._go(stay, lambda state: state.get("phase") in ("playing", "paused"))
                if back is None:
                    self._fails("question", stay or "nothing, for there was no such button", "back into the round")
                    return False
                if back.get("round") != number:
                    self._fails("question", stay, "back into the same round", "another round had begun")
                    return False
                self.seen["question"] = "\"Keep playing\" led back into the same round"
                if back.get("phase") == "paused":
                    self._go(button(back, ("resume",)), lambda state: state.get("phase") == "playing")
                continue
            go = button(state, GO)
            if go is None or self._go(go, there, 12.0) is None:
                self._fails(standard, f"{name}, then {go or 'no other button'}", called)
                return False
            break
        self.seen[standard] = f"it led to {called}"
        return True

    # -- the second start -------------------------------------------------------------------
    def again(self) -> None:
        """The game was closed and opened again: is every setting as it was left, and is it as quiet as it was left?"""
        if not self.left:
            return
        home = self._state()
        self.walk.settle(0.5)
        here = {_name_of(item): _loud(item) for item in ((getattr(self.walk.door, "sounds", lambda: None)() or {}).get("now") or [])}
        part = min((here[name] / self.loud[name] for name in here if self.loud.get(name, 0.0) > 0.004), default=0.0)
        turned = "volume" in self.seen and self.left.get(VOLUMES[0], 1.0) < 0.7          # it counts for every sound there is
        state = self._settings(home)
        if state is None:
            return
        now = state.get("settings") or {}
        gone = [name for name, value in self.left.items() if name != "full_screen" and not _same(now.get(name), value)]
        if gone:
            self._fails("kept", "the cross of the window, and the game was opened again", ", ".join(f"{name} at {self.left[name]}" for name in gone[:4]),
                        ", ".join(f"{name} stood at {now.get(name)}" for name in gone[:4]))
        elif turned and part > AS_LOUD:
            self._fails("kept", "the cross of the window, and the game was opened again", f"everything as quiet as it was left, with {VOLUMES[0]} at {self.left[VOLUMES[0]]}",
                        f"the line stood there, and {', '.join(sorted(here)[:3])} came as loud as with everything turned up")
        else:
            self.seen["kept"] = f"closed and opened again, and all {len(self.left)} settings were as before"
        self._home(_page(home))

    # -- the end ----------------------------------------------------------------------------
    def goodbye(self, erase: bool = True) -> None:
        """Erase everything, and leave by the button of the start page. Both are clicked with a real mouse: no word of a tester does it."""
        state = self.walk.until(lambda state: state.get("phase") == "title", 1.0)
        if state is None:
            here = self._state()
            if here.get("phase") == "playing":          # "Keep playing" after the ending has led back into the round
                here = self._pause() or here
            if name := button(here, MENU):
                state = self._go(name, lambda state: state.get("phase") == "title")
        if state is None:
            self.open["quit"] = "the test did not end on the start page"
            return
        if erase:
            self._erase(state)
        home = self._state()
        name = next((name for name in QUIT if name in self._for_people(home)), None)
        if name is None:
            self.open["quit"] = "the start page does not say where its button is" if "for_people" not in (home.get("hud") or {}) else "the start page has no such button"
            return
        pictures = self.walk.watch()
        self._click(home, name)
        if not self.game.over(LEAVES) and self.walk.door.state() is not None and (go := button(self._state(), GO)):
            self.walk.door.act(go)
        while not (gone := self.game.over(LEAVES / 2)) and pictures.waits(LEAVES):
            pass
        if not gone and name in self._for_people(home := self._state()):      # the first click may have come while the page was still opening: a person clicks again
            self._click(home, name)
            gone = self.game.over(LEAVES)
        if gone:
            self.seen["quit"] = "it was clicked, and the program ended"
        else:
            self.walk.short = pictures.short(LEAVES)
            self._fails("quit", f"hud:{name}, with the mouse", "the program ends")

    @staticmethod
    def _for_people(state: dict) -> dict:
        told = (state.get("hud") or {}).get("for_people")
        return told if isinstance(told, dict) else {}

    def _click(self, state: dict, name: str) -> bool:
        """With the mouse, where the game says that the button is, in parts of a page of 16 to 9 (hud.rs)."""
        hands, place = getattr(self.game, "hands", None), self._for_people(state).get(name)
        if hands is None or not isinstance(place, list):
            return False
        width, height = hands.size()
        wide = min(width, height * 16 / 9)
        x, y = round(place[0] * wide), round(place[1] * wide * 9 / 16)
        hands.point(x, y)
        self.walk.settle(0.3)
        hands.click(x, y)
        return True

    def _erase(self, home: dict) -> None:
        """Only where something was reached, a level or a long game that waits, and in the folder of the test."""
        if not self._reached(home) or "for_people" not in (home.get("hud") or {}):
            self.open["erase"] = "nothing was kept that could be erased"
            return
        state = self._settings(home)
        for group in self._groups(state) if state else ():
            state = self._turn_to(group)
            if "erase_progress" in self._for_people(state):
                break
        else:
            self.open["erase"] = "the settings have no such button"
            if state:
                self._home(_page(home))
            return
        self._click(state, "erase_progress")
        asked = self.walk.until(lambda state: state.get("phase") == "question", PAGE)
        done = asked and self._go(button(asked, GO), lambda state: state.get("phase") != "question")
        if not done:
            self._fails("erase", "hud:erase_progress, with the mouse", "a question, and after it an empty start page")
        elif _page(self._state()) != _page(home):
            self._home(_page(home))
        left = self._reached(self._state())
        if done and left:
            self._fails("erase", "hud:erase_progress and hud:ask_go", "no level is done any more, and nothing waits to be continued", f"{', '.join(left[:3])} still stood there")
        elif done:
            self.seen["erase"] = "after the question everything reached was gone"

    @staticmethod
    def _reached(state: dict) -> list[str]:
        """The levels that are done, and the button that goes on with a game."""
        return [str(row.get("name")) for row in state.get("levels") or [] if isinstance(row, dict) and row.get("done")] + ["Continue"] * ("hud:continue" in (state.get("actions") or {}))

    def ended(self, found: dict | None) -> None:
        """What the check of the ending (ending_test.py) has seen beside it: the page of the result names a best result."""
        if best := next(filter(None, (found or {}).get("best") or []), ""):
            self.seen["best"] = f"the page after a win names it: {best}"

    def closed(self, how: dict | None) -> None:
        """``how``: what the start says about its end: {"by": "itself" | "the test" | "", "code", "fell"}."""
        if not how:
            return
        standard = "quit" if not how.get("by") and "quit" in self.seen else "cross"
        if any(item["standard"] == standard for item in self.wrong):
            return
        if how.get("fell"):
            last = "hud:quit, with the mouse" if standard == "quit" else "the cross of the window" if how.get("by") else "nothing yet"
            if last == "nothing yet" and self.walk and self.walk.steps:
                last = f"nothing that ends it; the last thing was \"{self.walk.steps[-1]}\""
            self.wrong.append({"standard": standard, "pressed": last, "expected": "the program ends when it is told to, and not before", "happened": f"it fell over: {how['fell'][:300]}"})
        elif how.get("by") == "itself":
            self.seen.setdefault("cross", "the window was closed, and the program ended")
        elif how.get("by") == "the test":
            self.wrong.append({"standard": "cross", "pressed": "the cross of the window, twice", "expected": "the program ends", "happened": f"it still ran {LEAVES:.0f} seconds later"})


# ---------------------------------------------------------------------------
# What comes of it
# ---------------------------------------------------------------------------

def still(known: dict | None) -> dict | None:
    """What an earlier test of this build has proven, when nothing of it was wrong: then nobody goes through it again."""
    if not isinstance(known, dict) or known.get("wrong") or not known.get("seen") or TOO_BUSY in (known.get("open") or {}).values():
        return None
    return {**known, "pictures": [], "earlier": True}


def agree(found: dict, menus: Any) -> list[dict]:
    """The test player (round_player.py) opens the pause too, in another moment of the round. When it saw the world go on there, the pause is wrong
    whatever was seen here. The fault for it, which nobody else reports."""
    row = next((row for row in menus or [] if isinstance(row, dict) and row.get("what") == "pause"), {})
    if not row.get("moved") or "pause" not in (found.get("seen") or {}):
        return []
    found["seen"].pop("pause")
    item = {"standard": "pause", "pressed": str(row.get("opened_by") or "pause"), "expected": "everything stands still while the pause is open",
            "happened": f"the test player saw {', '.join(row['moved'][:3])} go on changing"}
    found["wrong"] = [*(found.get("wrong") or []), item]
    return faults({"wrong": [item]})


def faults(found: dict | None) -> list[dict]:
    """What is wrong, for the repair: what was pressed, what should have come, what came, and the photo of it."""
    out = []
    for item in (found or {}).get("wrong") or [] if not (found or {}).get("earlier") else []:
        _name, _system, what, advice = WHAT[item["standard"]]
        photo = f" Photo: {Path(item['picture']).name}." if item.get("picture") else ""
        out.append({"what": what, "fix": f"Pressed: {item['pressed']}. Should have come: {item['expected']}. What came: {item['happened']}.{photo} {advice}",
                    "bad": 3 if item["standard"] in ("cross", "restart", "menu") else 2, "craft": "play", "kind": f"every game: {item['standard']}", "map": ""})
    return out


def rows(found: dict | None) -> list[dict]:
    """One row for each standard, for the list of promises: {"id", "name", "seen", "by", "why"}."""
    if not found or not isinstance(found.get("seen"), dict):
        return []
    seen, wrong, unclear = found["seen"], {item["standard"]: item for item in found.get("wrong") or []}, found.get("open") or {}
    out = []
    for key, (name, _system, what, _advice) in WHAT.items():
        why = what.rstrip(".") if key in wrong else "" if key in seen else unclear.get(key) or NOBODY
        if why == NOT_HERE or key == "best" and key not in seen:
            continue
        out.append({"id": f"std.{key}", "name": name, "seen": False if key in wrong else True if key in seen else None, "why": why,
                    "by": (seen.get(key) or "") + (", in an earlier test of this build" if found.get("earlier") and key in seen else "")})
    return [*out, {"id": "std.full_screen", "name": "The whole screen", "seen": None, "by": "", "why": FULL_SCREEN}]
