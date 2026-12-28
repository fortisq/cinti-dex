"""Pictures of the play: in the middle of what a press sets going, while others have their turn, when something changes
by itself, and all along a round.

The test player used to photograph the start, the menus and a fight or a goal. In a card game that was nothing but the start: two
people lay bent over their table for a whole round, and nobody who judged the game ever saw it. Now the running game is asked for
many pictures while it is played. Nobody waits for them, so they cost the test no time; the few that differ most from each other
and from the start are kept, each with what was really going on, as the log of the test knows it.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

import part_picture
from round_facts import change_words, drawn_page, is_clock, is_page, kind_of_fact, number, said, some, stem, stems

AFTER_PRESS = (0.35, 1.5, 3.2)      # seconds after a press: a card flies, a hand reaches out, somebody answers
ALL_ALONG = (8, 20, 35, 55, 80, 110, 150, 200, 260)     # seconds of a round
BY_ITSELF = 2.5                     # nothing pressed for so long: what changes now does so by itself
APART = 1.0                         # seconds between two of them
LATE = 1.5                          # one that is due longer than this shows something else by now
ON_A_MAP = 26                       # asked for on one map; each is a file of about a megabyte until the test is over
KEPT = 8                            # so many stay in all
SAME = 2.0                          # two pictures that differ by less than this (of 255) are one
AT_ONCE = 8                         # presses on one map of which a picture is taken the moment the game has handled them
GONE = 2.0                          # seconds of one colour that are no fade to black any more
NOTHING = "the whole picture is one colour"
WHY_BLANK = ("Find out what covers the view: something huge right in front of the camera, a camera that looks away, lies in the ground or "
             "inside of a thing, a full-screen node, a light or a fog that drowns everything. The world has to stay in view all through the play.")
_SIDE = (64, 36)
_TURN = some("turn doing action step whose")
_PAGE, _OPEN = some("rules help book page menu shop inventory journal letter"), some("open shown visible")     # "rules_open", not "gate_open"


def kind_of_press(name: str) -> tuple[str, str]:
    """"play_card:7" and "play_card:9" are one thing a player can do, "choose:swap" and "choose:take" are two."""
    base, _, rest = name.removeprefix("hud:").partition(":")
    return re.sub(r"[\d=.,-]+", "", base).strip("_ "), re.sub(r"[\d=.,-]+", "", rest).strip("_ ")


class Snaps:
    """Asks for the pictures while the player plays. ``camera`` needs ``ask(label)``, which waits for nothing."""

    def __init__(self, camera: Any) -> None:
        self.camera, self.ask = camera, getattr(camera, "ask", None)
        self.began = 0.0                    # when the round of now began
        self.gone: list[dict] = []          # after the test: what was seen of one colour, and
        self.unseen: str = ""               # why some of the play was not seen at all
        self.taken: list[dict] = []         # {"map", "path", "at", "since", "round", "why"}
        self.due: list[tuple[float, str]] = []
        self.done: dict[tuple, int] = {}
        self.heard = 0                      # so many of the actions in the log were looked at
        self.looked = self.last = 0.0
        self.round: Any = None
        self.along: list[int] = []
        self.next_bodies = 0.0
        self.kept: list[dict] | None = None

    def look(self, player: Any, record: dict, since: float) -> None:
        """Once in every turn of the player, while a round is played."""
        if not self.ask:
            return
        now, log, name = player.now(), player.log, record["map"]
        self.began = now - since
        if self.round is not record:
            self.round, self.due, self.along, self.looked = record, [], list(ALL_ALONG), now
        begun = self.heard
        self.heard = len(log.acts)
        if drawn_page(player.state) not in (None, "play"):      # a page lies over the game
            self.due.clear()
            return
        for act in log.acts[begun:]:
            entry = act["entry"]
            if act["round"] != entry.get("round") or entry.get("applied") is False or entry.get("taken") is False or act["at"] < now - 6:
                continue
            base, rest = kind_of_press(act["name"])
            if self._first((name, "press", base, rest)) and self._first((name, "press", base), 4):
                self.due += [(act["at"] + (entry.get("waited") or 0.0) + later, "press") for later in AFTER_PRESS]
        pressed = log.acts[-1]["at"] + (log.acts[-1]["entry"].get("waited") or 0.0) if log.acts else -99.0
        if now - pressed > BY_ITSELF:
            told = [key for key in log.busy(max(self.looked, pressed + BY_ITSELF), now) if self._tells(log, key, now)]
            # Whose turn it is, a word on the board, somebody's number: each kind twice, now and a moment later.
            if any(self._first((name, "itself", re.sub(r"\d+", "", key.rpartition("/")[2])), 2) for key in told):
                self.due += [(now, "itself"), (now + 1.2, "itself")]
        if self.along and since >= self.along[0]:
            self.along = [at for at in self.along if at > since]
            self.due.append((now, "along"))
        if now >= self.next_bodies:         # the host itself says when somebody lies over a table (bodies.rs): that is the moment to look
            self.next_bodies = now + 3.0
            found = player.door.census() if hasattr(player.door, "census") else None
            rows = ((found or {}).get("bodies") or {}).get("wrong") or []
            if any(row.get("now") and self._first((name, "body", row.get("what"), row.get("role")), 2) for row in rows if isinstance(row, dict)):
                self.due.append((now, "body"))
        self.looked = now
        ready = [why for at, why in self.due if at <= now and now - at < LATE]
        self.due = [item for item in self.due if item[0] > now]
        if ready and (now - self.last >= APART * 0.45) and sum(one["map"] == name for one in self.taken) < ON_A_MAP:
            page = any(value is True and (is_page(key) or bool(_PAGE & stems(key)) and bool(_OPEN & stems(key))) for key, value in log.now.items())
            self._take(name, now, since, len(player.rounds), "body" if "body" in ready else ready[0], page)

    def at_once(self, player: Any) -> None:
        """The very moment after a press of a new kind: a flash that turns everything white is over before the next look."""
        act = player.log.acts[-1] if player.log.acts else None
        if not self.ask or self.round is None or not self.round.get("open") or not act or act["entry"].get("taken") is False or act["entry"].get("late") \
                or drawn_page(player.state) not in (None, "play"):
            return
        name = self.round["map"]
        if self._first((name, "at once", *kind_of_press(act["name"]))) and self._first((name, "at once"), AT_ONCE):
            now = player.now()
            self._take(name, now, now - self.began, len(player.rounds), "at once")

    def _first(self, what: tuple, most: int = 1) -> bool:
        self.done[what] = self.done.get(what, 0) + 1
        return self.done[what] <= most

    @staticmethod
    def _tells(log: Any, key: str, now: float) -> bool:
        """A change somebody would tell of: a word, a yes or no, a whole number. Not where everybody walks."""
        value = log.now.get(key)
        return not is_clock(key) and not is_page(key) and log.often.get(kind_of_fact(key), 0) < 40 and (
            isinstance(value, (str, bool)) or number(value) and float(value).is_integer())

    def _take(self, name: str, now: float, since: float, number_of_round: int, why: str, page: bool = False) -> None:
        self.last = now
        try:
            path = self.ask(f"{name}-play")
        except Exception:  # noqa: BLE001 - a missing picture never ends a test
            path = None
        if path:
            self.taken.append({"map": name, "path": str(path), "at": now, "since": since, "round": number_of_round, "why": why, "page": page,
                               "own": bool(getattr(self.camera, "by_itself", False))})

    # -- after the test -------------------------------------------------------------
    def chosen(self, known: list[dict], log: Any, most: int = KEPT) -> list[dict]:
        """``known`` (the start, the menus, the end of a round) and the best of the play behind it. The files of the others go."""
        if self.kept is None:
            starts = {item["map"]: item["path"] for item in known if item.get("moment") == "start"}
            self.gone, self.unseen = blanks(self.taken, log), unseen(self.taken)
            self.kept = [{"map": one["map"], "moment": "play", "path": one["path"], "at": round(one["at"], 1), "says": says(one, log),
                          **({"body": True} if one["why"] == "body" else {})} for one in choose(self.taken, starts, most, key=lambda one: _press(one, log))]
            for one in self.gone[:2]:       # the examiner sees with his own eyes that there is nothing to be seen
                self.kept[2:2] = [{"map": one["map"], "moment": "play", "path": one["path"], "at": one["at"], "blank": True,
                                   "says": f"{one['says']}: {NOTHING}, {one['colour']}"}]
            self.kept = self.kept[:most]
            stay = {one["path"] for one in self.kept}
            for one in self.taken:
                if one["path"] not in stay:
                    Path(one["path"]).unlink(missing_ok=True)
        return [*known, *self.kept]


def blanks(taken: list[dict], log: Any) -> list[dict]:
    """Where the running game showed nothing but one colour while it was played, the longest first: {"map", "colour", "seconds", "pictures",
    "of", "press", "path", "at", "says"}. Only what the game itself has photographed counts: a window may give a white sheet to another
    program and look well to everybody else. A game that always is a few things on one colour is right to look like that."""
    out, taken = [], _of_full_size(taken)       # a game whose window was put away gives one black dot, and that says nothing about it
    for name in dict.fromkeys(one["map"] for one in taken if one.get("own")):
        here, usual, run = [], [], []
        for one in taken:
            if one["map"] == name and one.get("own") and not one.get("page") and (small := part_picture._small(Path(one["path"]))):
                share = part_picture.share(small)
                here.append((one, share > 0.85, share > part_picture.BARE))
                usual += [share] if share <= 0.85 else []
        if min(usual, default=0.0) > 0.6 or not usual and not (len(here) > 2 and all(bare for _one, _blank, bare in here)):
            continue
        for one, blank, _bare in [*here, ({}, False, False)]:
            if run and (not blank or one["round"] != run[-1]["round"]):     # dark at the end of a round and at the start of the next is no covered view
                middle = run[len(run) // 2]
                out.append({"map": name, "colour": part_picture.colour(Path(middle["path"])), "seconds": round(run[-1]["at"] - run[0]["at"], 1), "pictures": len(run),
                            "of": len(here), "all": sum(empty for _one, empty, _bare in here), "press": _press(middle, log), "path": middle["path"],
                            "at": round(middle["at"], 1), "says": says(middle, log)})
                run = []
            if blank:
                run.append(one)
    return sorted(out, key=lambda one: -one["seconds"])


def faults(gone: list[dict]) -> list[dict]:
    """One for every map on which the picture was gone. What lasted only for a moment may be meant, and the examiner hears of it."""
    out = []
    for name in dict.fromkeys(one["map"] for one in gone):
        here = [one for one in gone if one["map"] == name]
        long, worst = [one for one in here if one["seconds"] >= GONE], here[0]
        press = next((one["press"] for one in here if one["press"]), "")
        after = f" after \"{press}\"" if press else ""
        told = {"craft": "look", "kind": "blank picture", "map": name}
        counted = (f"{worst['all']} of the {worst['of']} pictures the running game took of itself on {name} were one colour ({worst['colour']}), "
                   f"the longest stretch {worst['seconds']:.0f} s{after}. ")
        if long or worst["all"] >= 4 and 2 * worst["all"] >= worst["of"]:
            out.append({**told, "what": f"On {name} the whole picture turns {worst['colour']}{after}, and nothing of the game is to be seen.",
                        "fix": counted + WHY_BLANK, "bad": 3 if 2 * worst["all"] >= worst["of"] else 2})
        else:
            out.append({**told, "what": f"On {name} the whole picture is {worst['colour']} for a moment{after}.", "bad": 1, "hint": True,
                        "fix": counted + "A flash of the whole screen hurts the eyes: let light come from the place where it happens."})
    return out


def unseen(taken: list[dict]) -> str:
    """Why nobody saw a part of the play, "" when all is well: the window of the game was put away, or pulled as small as a stamp."""
    full = _of_full_size(taken)
    lost = [one for one in taken if one not in full]
    late = [one for one in lost if one["at"] >= max((other["at"] for other in taken if other not in lost), default=0.0)]
    if len(late) < 3:
        return ""
    small = any(_size(one["path"])[0] > 16 for one in late)
    return (f"From {late[0]['since']:.0f} s into round {late[0]['round']} on {late[0]['map']} on nobody saw the play: "
            + ("the window of the game was made very small" if small else "the game gave no pictures any more, as when its window is put away"))


def _of_full_size(taken: list[dict]) -> list[dict]:
    """Without those from a time when the window was as small as a stamp, or put away."""
    wide = max((_size(one["path"])[0] for one in taken), default=0)
    return [one for one in taken if _size(one["path"])[0] >= max(0.5 * wide, part_picture.STAMP)]     # all of them may be from such a time


def _size(path: str) -> tuple[int, int]:
    try:
        from PIL import Image
        with Image.open(path) as picture:
            return picture.size
    except (OSError, ValueError, SyntaxError):
        return (0, 0)


def choose(taken: list[dict], starts: dict[str, str], most: int, key: Any = lambda one: "") -> list[dict]:
    """The few that differ most, the maps in turn. What is still being written, white or empty is none; but when a game shows nothing else
    than a few small things on one colour, those are its pictures."""
    maps: dict[str, list[dict]] = {}
    dark: dict[str, list[dict]] = {}
    for one in _of_full_size(taken):
        small, grey = _small(one["path"]), part_picture._small(Path(one["path"]))
        if small and grey and not part_picture._empty(grey):
            maps.setdefault(one["map"], []).append({**one, "small": small})
        elif small and grey and one.get("own") and part_picture.share(grey) <= part_picture.BARE:
            dark.setdefault(one["map"], []).append({**one, "small": small})
    maps = {**dark, **maps}
    rows = [_apart(found, _small(starts[name]) if name in starts else None, most, key) for name, found in maps.items()]
    out = [row[turn] for turn in range(max(map(len, rows), default=0)) for row in rows if turn < len(row)][:most]
    return [{name: value for name, value in one.items() if name != "small"} for one in out]


def _apart(found: list[dict], start: list[float] | None, most: int, key: Any) -> list[dict]:
    """One after the other, always the one that is least like all before it. A press nobody has seen yet counts more, and so does a
    moment at which the game itself said that somebody lies or stands wrong. A page of the game's own over the play comes last."""
    seen, out, presses = [start] if start else [], [], set()
    left = list(found)
    while left and len(out) < most:
        def worth(one: dict) -> float:
            far = min((_unlike(one["small"], other) for other in seen), default=30.0)
            return far * (1.0 if key(one) not in presses else 0.6) * (0.2 if one.get("page") else 1.0) + (1000.0 if one["why"] == "body" and not any(o["why"] == "body" for o in out) else 0.0)
        best = max(left, key=worth)
        left.remove(best)
        if seen and best["why"] != "body" and min(_unlike(best["small"], other) for other in seen) < SAME:
            break
        out.append(best)
        seen.append(best["small"])
        presses.add(key(best))
    return out


def _small(path: str) -> list[float] | None:
    """The picture at the size of a stamp. The same scene under a dark page of the rules is no other scene, so light and contrast of
    the whole count little."""
    try:
        from PIL import Image
        with Image.open(path) as picture:
            found = picture.convert("RGB").resize(_SIDE).tobytes()
    except (OSError, ValueError, SyntaxError):
        return None
    middle = sum(found) / len(found)
    spread = max(12.0, (sum((value - middle) ** 2 for value in found) / len(found)) ** 0.5)
    return [(value - middle) * 45 / spread + middle * 0.2 for value in found]


def _unlike(one: list[float], other: list[float]) -> float:
    """Somebody who bends over a table changes a small part of the picture, and the sky never does: what differs much counts much."""
    return (sum((a - b) ** 2 for a, b in zip(one, other)) / len(one)) ** 0.5


def _last_press(one: dict, log: Any) -> dict | None:
    return next((act for act in reversed(log.acts) if act["at"] <= one["at"] - 0.05 and act["entry"].get("applied") is not False
                 and act["entry"].get("taken") is not False), None)


def _press(one: dict, log: Any) -> str:
    act = _last_press(one, log)
    return act["name"] if act and one["at"] - act["at"] < 5.0 else ""


def says(one: dict, log: Any) -> str:
    """What was going on, by the log alone: "31 s into round 2, 1.4 s after the press "swap" (swap the joker), which changed: ..."."""
    begin = f"the play, {one['since']:.0f} s into round {one['round']}" + _turn(one, log)
    act = _last_press(one, log)
    gone = one["at"] - act["at"] if act else 99.0
    if act and gone < 5.0:
        changed = [str(item) for item in act["entry"].get("changed") or []][:3]
        about = f" ({act['about']})" if act["about"] != act["name"] else ""
        return f"{begin}, {gone:.1f} s after the press \"{act['name']}\"{about[:120]}" + (
            f", which changed: {'; '.join(changed)}" if changed else "")
    just = _changes(one, log)
    return f"{begin}, nothing was pressed for {'a while' if gone > 30 else f'{gone:.0f} s'}" + (
        f"; just then the game itself changed: {'; '.join(just)}" if just else "")


def _turn(one: dict, log: Any) -> str:
    """Whose turn it is, and what is being done, when the game says it in a word."""
    found = []
    for key in sorted(log.series, key=lambda key: (key.count("/"), len(key))):
        value = log.value(key, one["at"])
        if "/" not in key and _TURN & stems(key) and not is_page(key) and isinstance(value, str) and 0 < len(value) < 60:
            found.append(f"{said(key)}: {value}")
    return f" ({'; '.join(found[:2])})" if found else ""


def _changes(one: dict, log: Any) -> list[str]:
    out = []
    for key in sorted(log.busy(one["at"] - 1.6, one["at"] + 0.2), key=lambda key: (key.count("/"), len(key))):
        old, new = log.value(key, one["at"] - 1.6), log.value(key, one["at"] + 0.2)
        if old != new and not is_clock(key) and not is_page(key) and (
                isinstance(new, (str, bool)) or number(new) and float(new).is_integer()):
            out.append(change_words(key, old, new))
    return out[:3]


# ---------------------------------------------------------------------------
# Many pages of the menus on one sheet
# ---------------------------------------------------------------------------

def sheet(pages: Iterable[tuple[Path, str]], target: Path) -> Path | None:
    """The pages that DEX has drawn and measured, two in a row on one picture, each with its name above it."""
    from PIL import Image, ImageDraw
    shown = []
    for path, name in pages:
        try:
            with Image.open(path) as picture:
                shown.append((picture.convert("RGB").resize((508, max(1, round(508 * picture.height / picture.width)))), name))
        except (OSError, ValueError, SyntaxError):
            continue
    if not shown:
        return None
    high = max(picture.height for picture, _ in shown) + 20
    out = Image.new("RGB", (1024, high * -(-len(shown) // 2)), (24, 24, 28))
    pen = ImageDraw.Draw(out)
    for number_, (picture, name) in enumerate(shown):
        left, top = 2 + 512 * (number_ % 2), high * (number_ // 2)
        pen.text((left + 4, top + 4), said(name)[:60], fill=(240, 240, 240))
        out.paste(picture, (left, top + 18))
    target.parent.mkdir(parents=True, exist_ok=True)
    out.save(target)
    return target


# ---------------------------------------------------------------------------
# What the examiner gets to see
# ---------------------------------------------------------------------------

MENUS = 2                           # pages the game has drawn by its own code, each on a picture of its own
_TELLING = {"fight": "in the middle of a fight", "goal": "at the goal", "start": "the start of a round", "won": "after winning",
            "lost": "after losing", "late": "late in the round"}


def for_the_examiner(shots: list[dict], menus: list[dict], room: int, folder: Path, drawn: bool = False) -> list[tuple[Path, str]]:
    """The pictures of a test in the order in which they are judged, each with true words: the play first and most, all maps in turn.

    ``shots``: ``quality.pictures`` with whole paths. ``drawn``: DEX draws the menus of this game, and has measured them when it
    designed them, so they share one sheet, without those on which a button is dead. [] when nobody photographed the play: then the older choice has to do."""
    if not any(item["what"] == "play" for item in shots):
        return []
    opened = {str(row.get("page")): str(row.get("opened_by")) for row in menus if row.get("what") in ("page", "pause") and row.get("picture")}
    bad = {str(row.get("page")) for row in menus if row.get("what") == "button" or row.get("deaf") or row.get("what") == "page" and row.get("back_by", "") is None}
    pages = [item for item in shots if item["map"] == "menu" and item.get("page")]
    together = [item for item in pages if drawn and item["page"] not in bad]
    alone = [item for item in pages if item not in together and item["page"] in opened]
    menu: list[tuple[Path, str]] = []
    if together and (made := sheet([(item["path"], item["page"]) for item in together[:6]], folder / "menus.png")):
        menu.append((made, "a sheet with menus that DEX has drawn and measured: " + ", ".join(f"the page \"{item['page']}\"" for item in together[:6])))
    menu += [(item["path"], f"the page \"{item['page']}\" of the menus, just opened with \"{opened[item['page']]}\"") for item in alone[:MENUS]]
    rows = []
    for name in dict.fromkeys(item["map"] for item in shots if item["map"] != "menu"):
        here = [item for item in shots if item["map"] == name]
        play = [(item["path"], f"{name}, {item.get('says') or 'the play'}") for item in here if item["what"] == "play"]
        other = [(item["path"], f"{name}, {_TELLING.get(item['what'], item['what'])}") for item in sorted(
            here, key=lambda item: ("won", "lost", "start", "fight", "goal", "late").index(item["what"]) if item["what"] in _TELLING else 9)
            if item["what"] != "play"]
        # Two of the play for each other one: how a round begins and ends belongs to it.
        rows.append([one for turn in range(max(len(play), len(other) * 2)) for one in (*play[2 * turn:2 * turn + 2], *other[turn:turn + 1])])
    out = [row[turn] for turn in range(max(map(len, rows), default=0)) for row in rows if turn < len(row)][:max(1, room - len(menu))]
    first = min(len(out), max(3, len(rows)))        # an AI that takes fewer pictures still sees the menus
    return [*out[:first], *menu, *out[first:]][:room]


def shows_play(label: str) -> bool:
    """Does a picture with this label show the game being played? One without a word was filmed in a round."""
    return shows_game(label) and not label.startswith("the start of the game") and NOTHING not in label


def shows_game(label: str) -> bool:
    """No menu. The first picture of a game may show its world or only its title: enough to say how it looks, nothing of how it plays."""
    return not label.startswith(("the page \"", "a menu", "a sheet with menus")) and "main menu" not in label


_MENU_WORDS = re.compile(r"\b(menus?|pages?|settings?|options?|pause[ds]?|title|start screen|credits|buttons?|rules|tutorial|volume|language)\b", re.I)


# What a still picture taken before anybody has pressed anything cannot show.
_DOING = re.compile(r"\b(?:works?|working|play(?:s|ed|ing)?|react\w*|respon\w*|mov(?:e|es|ed|ing)|shoot\w*|fir(?:es|ing)|fight\w*|attack\w*|driv(?:e|es|ing)|fl(?:y|ies|ying)"
                    r"|w[io]n(?:s|ning)?|los(?:e|es|ing)|tak(?:e|es|ing)|turn(?:s|ing)|press\w*|click\w*|jump\w*|steer\w*|control\w*|lets?|you can|feels?|smooth\w*|runs?|running"
                    r"|by (?:it|them)sel(?:f|ves)|hit\w*|collect\w*|pick\w*|swap\w*|draw(?:s|ing)?|answer\w*|follow\w*|chang\w*|when|after|always|every time)\b", re.I)
_EMPTY_WORDS = {"work", "well", "very", "good", "play", "player", "game", "round", "press", "effect", "after", "your", "they", "have", "each", "when"}


def proven(praise: Any, labels: list[str], facts: str) -> tuple[str, bool]:
    """(the sentence, whether it rests on something). What happens in the play is proven by a picture of the play or by a counted
    fact that speaks of the same thing. A menu shows nothing of it, and the first second of a round only how it looks: that people "play
    cards at a fine table" was once praised on a picture of the start.

    ``praise``: {"what", "by"} or, from an AI that keeps to no form, only the sentence."""
    what = str((praise.get("what") if isinstance(praise, dict) else praise) or "").strip()
    by = str(praise.get("by") or "") if isinstance(praise, dict) else ""
    numbers = [int(one) for found in re.finditer(r"\bpictures?\s*#?((?:\d+(?:\s*(?:,|and|&|to|-)\s*)?)+)", by, re.I) for one in re.findall(r"\d+", found[1])]
    shown = [labels[one - 1] for one in numbers if 1 <= one <= len(labels) and NOTHING not in labels[one - 1]]
    of_menus, of_doing = bool(_MENU_WORDS.search(what)), bool(_DOING.search(what))
    if any(of_menus or shows_play(label) and not (of_doing and "the start of a round" in label) for label in shown):
        return what, True
    about = _content(what)
    if not isinstance(praise, dict) or not by:       # it does not say by what: believed when the test itself tells of the same, or
        played = [label for label in labels if shows_play(label) and "the start of a round" not in label]
        return what, of_menus or "" in played or bool(played) and any(      # when nobody wrote down what its pictures show
            len(about & _content(line)) >= min(2, len(about)) for line in (*played, *facts.splitlines()))
    said_words, there = _telling(by), _telling(facts)
    return what, len(said_words) >= 2 and len(said_words & there) >= 0.6 * len(said_words) and bool(about & _content(by))


def _content(text: str) -> set[str]:
    """What a sentence speaks of, each word in one form."""
    return {stem(word) for word in _telling(text.replace("_", " "))} - _EMPTY_WORDS


def _telling(text: str) -> set[str]:
    return {word for word in re.findall(r"[^\W_]+", text.lower()) if len(word) > 3 or word.isdigit()} - {
        "facts", "fact", "picture", "pictures", "shows", "shown", "that", "this", "with", "from", "says", "test", "game", "proves", "were"}
