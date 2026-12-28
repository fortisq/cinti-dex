"""A button in a menu that does nothing: pressed in the running game, and nothing a player could notice has come of it.

cardgame had a button "Rules" that only its own code answered. The code painted the rules into the world, under the menu that was open, and told
the tester "rules open" and that another number of keys was allowed now. So what the game says about itself, numbers too, proves nothing here.
A press has worked when another page is open, when the round, a setting or a word on the page is another one, or when the picture of the menu
has changed: a number that counts for the player stands there. Only when all of that stayed, twice, is the button named. No word of
the game is needed for it.

Behind a title people breathe, look about and drink tea. So the page is watched for some seconds before the first press, what moves there by
itself is left out, and what has changed has to stay changed. An answer may come late: the test waits for it.

    candidates(root, spec)      -> [{"page", "id", "text", "way"}]: the buttons that only the code of this game answers. The others are DEX's (host_flow)
    unanswered(root, spec)      -> the buttons on pages the test does not get to (a victory, the end of a deal) that nothing in the code answers
    check(start, out, wanted)   -> {"works": {id: why}, "dead": [...], "open": {id: why}}, in a start of its own that changes nobody's progress
    faults(found)               -> the work for the repair, once for each button

Good games are not blamed: what cannot be told, because the picture moves by itself or the button was locked, is "open" and no fault.
"""

from __future__ import annotations

import contextlib
import re
import shutil
from pathlib import Path
from typing import Any, Callable

import host_flow
import round_facts
import standard_test

KIND = "dead menu button"
MOST = 8                            # buttons in one test; a game has two or three of them
SMALL = (320, 180)                  # a picture is compared at this size: a word of a button is still forty points there
SAME = 16                           # a point is the same when none of its colours went further than this
LEAST = 12                          # so many points have to be others before the picture is another one
CALM = 0.28                         # so much of the picture has to stand still: a title whose view sways a little keeps about 0.45
BETWEEN, AFTER = 0.4, 0.8
WATCHED = 9                         # pictures of a page before the first press: somebody breathes in and out in that time, and turns his head
LOOKS = 7                           # looks after a press, the first one after AFTER: with BETWEEN that is a good three seconds
FLASH = 400                         # so many points for a moment are perhaps an answer: then nobody is blamed
AROUND = 6                          # points around what moves that may move next
TURNS = 3                           # a page can be restless at the wrong moment: nothing seen twice in so many presses is nothing
WAITS = 12                          # looks until the picture of a page has come to rest: the curtain of the start is still going up
_AWAY = re.compile(r"\b(?:web ?(?:site|page)|homepage|discord|steam|youtube|reddit|patreon|twitter|browser|online|internet|e-?mail|link)\b|https?:|www\.", re.I)
_OF_SOUND = re.compile(r"\b(?:sounds?|music|voices?|speech|songs?|tunes?|radio|ton|töne|musik|stimmen?|lied(?:er)?|mute\w*|stumm|leiser?|lauter?|listen|anhören)\b", re.I)
_PRICED = ("card", "slots")
_OUTSIDE = re.compile(r"\bCommand\s*::\s*new|\bwebbrowser\b|\bopen::that|\bShellExecute|\brundll32\b", re.I)


# ---------------------------------------------------------------------------
# Which buttons
# ---------------------------------------------------------------------------

def _code(root: str | Path) -> str:
    """What this game has of its own, the finished systems of the shelf included: without the files of the host and without comments."""
    root, out = Path(root), []
    for path in [root / "src/game.rs", *sorted((root / "src/game").rglob("*.rs")), *sorted((root / "systems").rglob("*.rs"))]:
        if "tests" not in path.parts and path.is_file():
            out.append(re.sub(r"(?m)^\s*//.*$", "", path.read_text(encoding="utf-8", errors="replace")))
    return "\n".join(out)


def _ways(pages: Any, screens: dict) -> dict[str, list[tuple[str, str]]]:
    """Every page one gets to by the buttons DEX answers itself -> the presses that lead there, [(page, button)], from the start page or the pause."""
    ways: dict[str, list[tuple[str, str]]] = {page: [] for page in ("main_menu", "pause") if page in screens}
    line = list(ways)
    for page in line:
        for item in pages.items(page, "button"):
            to = pages.deed(page, item).removeprefix("Open ") if pages.deed(page, item).startswith("Open ") else ""
            if to in screens and to not in ways:
                ways[to] = [*ways[page], (page, str(item["id"]))]
                line.append(to)
    return ways


def _own(pages: Any, page: str, item: dict, away: bool) -> str:
    """The word on a button that only the code of the game answers, "" for every other one."""
    text = " ".join(str(item.get("text") or "").split())
    if item.get("type") != "button" or not item.get("id") or item.get("locked") or item.get("price") or item["id"] in pages.settings or pages.deed(page, item) or away and _AWAY.search(text):
        return ""
    return text or str(item["id"]).replace("_", " ")


def candidates(root: str | Path, spec: dict | None) -> list[dict]:
    """On the start page, in the pause, and on every page one gets to from there. A page that sells is left out: there a button may rightly do
    nothing, because there is nothing to sell or no money. One that leads out of the game changes nothing in it, and is not pressed; but where
    no line of the code leads out, "Open in the browser" is a button like all others."""
    screens = (spec or {}).get("screens") or {}
    pages = host_flow.Pages(root, spec) if screens else None
    if not pages or not pages.deeds or "main_menu" not in screens:
        return []
    code = _code(root)
    away = not code or bool(_OUTSIDE.search(code))
    out = []
    for page, way in _ways(pages, screens).items():
        items = screens[page].get("items") or []
        if way and (page == "controls" or screens[page].get("layout") == "levels" or any(item.get("price") or item.get("type") in _PRICED for item in items)):
            continue
        for item in items:
            text = _own(pages, page, item, away)
            if text and not (way and re.search(r"\d", text)):
                out.append({"page": page, "id": str(item["id"]), "text": text, "way": way})
    return out[:MOST]


def unanswered(root: str | Path, spec: dict | None) -> list[dict]:
    """The buttons on pages no button leads to, a victory or the end of a deal, that nothing in the code answers. Nobody presses them here, so
    only what is certain is said: no text in the code of the game has anything of the name of the button in it."""
    screens = (spec or {}).get("screens") or {}
    pages = host_flow.Pages(root, spec) if screens else None
    code = _code(root)
    if not pages or not pages.deeds or "main_menu" not in screens or not code.strip():
        return []
    said = {part.strip("_- ") for text in re.findall(r'"((?:[^"\\]|\\.)*)"', code) for part in re.split(r"\{[^}]*\}", text)}
    said = {part for part in said if len(part) > 2}
    away, reached, out = bool(_OUTSIDE.search(code)), _ways(pages, screens), []
    for page, screen in screens.items():
        if page in reached or screen.get("layout") == "levels":
            continue
        for item in screen.get("items") or []:
            name, text = str(item.get("id") or ""), _own(pages, page, item, away)
            if text and not any(part in name or name in part for part in said):
                out.append({"page": page, "id": name, "text": text, "unanswered": True})
    return out[:MOST]


# ---------------------------------------------------------------------------
# What is to be seen
# ---------------------------------------------------------------------------

def _points(path: Any) -> Any:
    """The small picture as numbers, None when there is none."""
    import numpy
    from PIL import Image
    try:
        with Image.open(path) as picture:
            return numpy.asarray(picture.convert("RGB").resize(SMALL, Image.Resampling.BOX), dtype=numpy.int16)
    except (OSError, ValueError, SyntaxError, AttributeError, TypeError):
        return None


def differs(before: list, after: list) -> int | None:
    """How many points are others in every picture ``after``, of those that stood still in all of ``before``. None: too much moves by itself."""
    import numpy
    if len(before) < 2 or not after or any(one is None for one in [*before, *after]):
        return None
    stack = numpy.stack(before)
    low, high = stack.min(axis=0), stack.max(axis=0)
    still = ((high - low) <= SAME // 2).all(axis=2)
    # What moves takes the points around it along: a flag is never twice in the same place.
    moving = ~still
    grown = moving.copy()
    for step in range(1, AROUND + 1):
        grown[step:] |= moving[:-step]
        grown[:-step] |= moving[step:]
    wide = grown.copy()
    for step in range(1, AROUND + 1):
        wide[:, step:] |= grown[:, :-step]
        wide[:, :-step] |= grown[:, step:]
    still = ~wide
    if still.mean() < CALM:
        return None
    other = still.copy()
    for one in after:
        other &= ((one < low - SAME) | (one > high + SAME)).any(axis=2)
    return int(other.sum())


def _facts(state: dict) -> dict[str, Any]:
    """What a player could notice: the page, the round, the settings and the words on the page; and what the game only "said"."""
    hud = state.get("hud") if isinstance(state.get("hud"), dict) else {}
    flat = {key: value for key, value in round_facts.flat(state).items() if key.split("/")[0] not in ("hud", "pointer", "settings", "round_things", "phase", "round", "level", "level_number", "allowed", "allowed_count", "actions")
            and not round_facts.stems(key) & standard_test.REAL_TIME}
    return {"page": str(hud.get("screen") or ""), "phase": state.get("phase"), "round": (state.get("round"), state.get("level")), "settings": dict(state.get("settings") or {}),
            "words": hud.get("shows") or {}, "said": flat}


_SAYS = {"page": "another page came", "phase": "the round began or stopped", "round": "another round began", "settings": "a setting changed", "words": "the words on the page changed"}


def _changed(before: list[dict], after: dict) -> str:
    """Why the press has worked, by what the game tells, "" when nothing of it is another. What changed by itself before does not count."""
    for key, words in _SAYS.items():
        if all(one[key] == before[-1][key] for one in before) and after[key] != before[-1][key]:
            return words
    return ""


def _said(before: list[dict], after: dict) -> list[str]:
    """What the game says of itself has changed, although nobody can see it."""
    calm = {name: value for name, value in before[-1]["said"].items() if all(one["said"].get(name) == value for one in before)}
    return [f"{name.replace('/', ' ').replace('_', ' ')} is {value} now" for name, value in after["said"].items() if name in calm and calm[name] != value or name not in before[-1]["said"] and value][:3]


# ---------------------------------------------------------------------------
# Trying them
# ---------------------------------------------------------------------------

class Trial:
    """One start of the game: goes to each page and presses. ``walk``: level_test.Walk, ``game``: level_test.Started."""

    def __init__(self, walk: Any, game: Any) -> None:
        self.walk, self.game, self.home = walk, game, ""
        self.look = standard_test.Look().on(walk, game)
        self.taken: list[Any] = []
        self.calm: tuple[str, list[dict], list[Any]] | None = None       # how a page looks and what it says while nobody presses

    def state(self) -> dict:
        return self.walk.door.state() or {}

    def page(self) -> str:
        return str((self.state().get("hud") or {}).get("screen") or "")

    def photo(self, name: str) -> Any:
        """The points of a picture. The files are only for the comparison: one of each button stays for whoever repairs it."""
        path = self.walk.shoot(name)
        points = _points(path) if path else None
        if path:
            self.taken.append(path)
        return points

    def _press_to(self, name: str | None, wanted: Callable[[str], bool]) -> bool:
        return name is not None and self.look._go(name, lambda now: wanted(str((now.get("hud") or {}).get("screen") or ""))) is not None

    def to(self, page: str, way: list | None = None) -> bool:
        """To this page, from wherever the last press has led. ``way``: the buttons that lead there. The pause comes last, so nobody has to come back out of a round."""
        steps = dict(way or [])
        paused = "pause" in steps or page == "pause"
        for _ in range(5 + 2 * len(steps)):
            state, here = self.state(), self.page()
            phase = state.get("phase")
            if here == page:
                return True
            if here in steps and phase == ("paused" if paused else "title") and f"hud:{steps[here]}" in (state.get("actions") or {}):
                went = self._press_to(f"hud:{steps[here]}", lambda now, here=here: now != here)
            elif phase == "paused" or phase == "title" and here != self.home:         # a page behind the one that is wanted, or beside it
                went = self._press_to(standard_test.button(state, standard_test.BACK), lambda now, here=here: now != here)
            elif phase == "title" and paused:
                went = self.walk.begin()
            elif phase == "playing" and paused:
                went = self.look._pause() is not None
            elif phase == "title":
                went = self._press_to(next((name for name in state.get("actions") or {} if name == f"hud:{page}" or name.startswith("hud:") and name.endswith(f"_{page}")), None),
                                      lambda now: now == page)
            else:
                went = False
            if not went:
                return False
        return self.page() == page

    def _seen(self, name: str, number: int) -> tuple[list[dict], list[Any]]:
        facts, pictures = [], []
        for turn in range(number):
            if turn:
                self.walk.settle(BETWEEN)
            facts.append(_facts(self.state()))
            pictures.append(self.photo(f"{name}_{turn}"))
        return facts, pictures

    def rest(self) -> None:
        """Wait until the page stands there: the curtain of the start goes up, a page glides in."""
        last = None
        for turn in range(WAITS):
            now = self.photo(f"rest_{turn}")
            if now is None or last is not None and differs([last, now], [now]) is not None:
                return
            last = now
            self.walk.settle(BETWEEN)

    def _sounds(self) -> dict[str, float]:
        found = getattr(self.walk.door, "sounds", lambda: None)() or {}
        return {standard_test._name_of(item): round(standard_test._loud(item), 2) for item in found.get("now") or [] if isinstance(item, dict)}

    def watch(self, page: str) -> tuple[list[dict], list[Any]]:
        """How this page is while nobody presses, for some seconds: once for all its buttons, and anew after one that has changed something."""
        if self.calm is None or self.calm[0] != page:
            for _ in range(TURNS):               # a title that is still fading in moves everywhere: it is watched once more
                self.rest()
                facts, pictures = self._seen(f"calm_{page}", WATCHED)
                self.calm = (page, facts, pictures)
                if differs(pictures, pictures[-1:]) is not None:
                    break
        return self.calm[1], self.calm[2]

    def press(self, item: dict, turn: int) -> tuple[str, str, list[str]]:
        """("works" | "nothing" | "open", why, what the game said all the same)."""
        name = f"button_{item['id']}_{turn}"
        watched, pictures = self.watch(item["page"])
        now, picture = self._seen(name, 1)
        # Between two presses the page itself may have become another one: then it is watched again.
        if (gone := differs(pictures, picture)) is None or gone >= LEAST or _changed(watched, now[0]):
            self.calm = None
            watched, pictures = self.watch(item["page"])
        before, pictures = [*watched, *now] if self.calm[1] is watched and not _changed(watched, now[0]) else watched, [*pictures, *picture] if gone is not None and gone < LEAST else pictures
        heard = self._sounds()
        if not self.walk.door.act(f"hud:{item['id']}"):
            return "open", "the game did not take the press", []
        shown, state = [], None
        for look in range(LOOKS):
            self.walk.settle(BETWEEN if look else AFTER)
            if self.walk.short:
                return "open", standard_test.TOO_BUSY, []
            if (state := self.walk.door.state()) is None:
                return "open", "the game was gone", []
            if why := _changed(before, _facts(state)):
                self.calm = None
                return "works", why, []
            if not look and _OF_SOUND.search(item["text"]):
                now_heard = self._sounds()
                if set(now_heard) != set(heard) or any(abs(now_heard[key] - heard[key]) > 0.3 * max(heard[key], 0.02) for key in now_heard):
                    return "works", "something else is to be heard", []
            if look % 2 == 0:
                shown.append(self.photo(f"{name}_after_{look}"))
        points = differs(pictures, shown)
        if points is None:
            return "open", "the picture moves too much by itself to tell", []
        if points >= LEAST:
            # Somebody has turned his head and turns it back; what the button has done stays.
            if (points := differs(pictures, [*shown, *self._seen(name + "_stays", 1 + LOOKS)[1]])) is not None and points >= LEAST:
                self.calm = None
                return "works", "the picture of the menu changed", []
        if max(differs(pictures, [one]) or 0 for one in shown) >= FLASH:
            return "open", "something moved in the picture for a moment, so the test could not tell", []
        return "nothing", "", _said(before, _facts(state))

    def try_one(self, item: dict) -> tuple[str, str, list[str]]:
        said: list[str] = []
        nothing, last = 0, ("open", "", [])
        for turn in range(1, TURNS + 1):
            if not self.to(item["page"], item.get("way")):
                return "open", "the test did not get to its page", []
            there = self.state().get("actions") or {}
            if f"hud:{item['id']}" not in there:
                return "open", "it was not to be pressed", []
            what, why, now = last = self.press(item, turn)
            said = said or now
            if what == "works" or self.state().get("phase") is None:
                return what, why, []
            nothing += what == "nothing"
            if nothing == 2:
                return "nothing", "", said
        return last if last[0] == "open" else ("open", "the picture moves by itself, so the test could not tell", [])


def check(start: Callable[[Path], Any], out: Path, wanted: list[dict], *, cancel: Callable[[], bool] | None = None) -> dict:
    """``start`` as for level_test.check. The pause comes last: no way leads back from a round without a question."""
    import level_test

    found: dict[str, Any] = {"works": {}, "dead": [], "open": {}}
    folder = Path(out) / "kept-buttons"
    try:
        with contextlib.closing(start(folder)) as game:
            walk = level_test.Walk(game.door, picture=game.picture)
            walk.ready()
            trial = Trial(walk, game)
            trial.home = trial.page()
            if not standard_test.handed_over(game.door.state()) or trial.home != "main_menu":
                return {**found, "open": {item["id"]: "this game turns its pages itself" for item in wanted}}
            for item in sorted(wanted, key=lambda item: (item["page"] == "pause" or bool(item.get("way")) and item["way"][0][0] == "pause", item["page"])):
                if cancel and cancel():
                    break
                what, why, said = trial.try_one(item)
                walk.steps.append(f"button {item['id']} on {item['page']}: {what}{', ' + why if why else ''}")
                if what == "nothing":
                    found["dead"].append({**{key: item[key] for key in ("page", "id", "text")}, "said": said, **({"picture": str(trial.taken[-1])} if trial.taken else {})})
                elif what == "works":
                    found["works"][item["id"]] = why
                else:
                    found["open"][item["id"]] = why
                keep = {row.get("picture") for row in found["dead"]}
                for path in trial.taken:                    # a dozen pictures of one menu tell nobody anything
                    if str(path) not in keep:
                        Path(path).unlink(missing_ok=True)
                trial.taken = []
            found["steps"] = walk.steps
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return found


def wanted(assets: Path) -> list[dict]:
    """The buttons to press in the game whose open files lie here; [] when nothing can be read, for then nobody is blamed."""
    import hud_step
    try:
        return candidates(assets.parent, hud_step.of_the_game(assets.parent))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def silent(assets: Path) -> list[dict]:
    """What `unanswered` says of the game whose open files lie here."""
    import hud_step
    try:
        return unanswered(assets.parent, hud_step.of_the_game(assets.parent))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def left(wanted: list[dict], known: dict | None) -> list[dict]:
    """The buttons an earlier test of this build has not seen working."""
    works = (known or {}).get("works") or {}
    return [item for item in wanted if item["id"] not in works]


# ---------------------------------------------------------------------------
# What is wrong
# ---------------------------------------------------------------------------

_ENDS = {"victory": "After a victory", "won": "After a victory", "defeat": "After a defeat", "lost": "After a defeat", "round_end": "After a round"}
_WHERE = {"main_menu": "On the start page", "pause": "In the pause"}


def faults(found: dict | None) -> list[dict]:
    """One for each dead button. "button" is the word on it: a page of information is made for "Rules" without an AI (hud_info.mend)."""
    out = []
    for item in (found or {}).get("dead") or []:
        if item.get("unanswered"):
            page = _ENDS.get(item["page"]) or f"On the page \"{item['page'].replace('_', ' ')}\""
            out.append({"what": f"{page} the button \"{item['text']}\" does nothing.", "button": item["text"], "ids": [item["id"]], "bad": 2, "craft": "play", "kind": KIND, "map": "",
                        "fix": f"No line of the code answers \"{item['id']}\" on \"{item['page']}\", and DEX knows no such button either. Either read HudClick with this id and do what the "
                               "button says, so that one sees it on this page, or name it after the page it opens, which DEX then does by itself. A button that has nothing to do goes away."})
            continue
        said = f" The game said {' and '.join(item['said'])}, but nobody can see that." if item.get("said") else ""
        where = _WHERE.get(item["page"], f"On the page \"{item['page'].replace('_', ' ')}\"")
        out.append({"what": f"{where} the button \"{item['text']}\" does nothing you can see.", "button": item["text"], "ids": [item["id"]], "bad": 2, "craft": "play", "kind": KIND, "map": "",
                    "fix": f"The tester pressed \"{item['id']}\" on \"{item['page']}\" twice. No other page came, no round, setting or word on it changed, and the picture of the menu stayed the same.{said} "
                           "What the game paints into the world lies under an open menu. A text to read is a page of the screen file, which DEX opens and closes by itself; a page the game fills "
                           "opens with hud.screen(name); a choice shows on its own row what is chosen now. A button that has nothing to do goes away.",
                    **({"picture": item["picture"]} if item.get("picture") else {})})
    return out


def once(others: list[dict], mine: list[dict]) -> list[dict]:
    """The faults of the test player (round_player.py) without those that name only buttons which are among ``mine``: these say more."""
    ids = {name for item in mine for name in item["ids"]}

    def twin(item: Any) -> bool:
        pressed = re.findall(r'"(?:hud:)?([\w-]+)" on "', str(item.get("fix") or "")) if isinstance(item, dict) and item.get("kind") == "dead button" else []
        return bool(pressed) and set(pressed) <= ids
    return [item for item in others if not twin(item)]
