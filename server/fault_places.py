"""Where a fault of a finished game can be repaired: in the file of its screen, in the choice of its models or of its sounds, or in its code.

DEX draws the screen of a game from Bevy/assets/hud/hud.json: the names beside numbers and bars, the list of the keys, the rows of
every menu, places and widths. No code can change any of that, and an AI that writes code and is sent there loses the round: that is what
happened to all three rounds of the first card game. So every fault says where it goes before anybody works on it:

    settle(problems, spec, before) "in" for each problem of a review: the places where it can be put right, the first one first
    of(problem)                    these places; ["code"] for a fault that does not say it
    next_place(problem, ways)      where it goes now, after what was tried already
    share_out(problems, ways)      (those for the file of the screen, the others), each with what was tried before
    tried_text(ways)               what the next helper has to know about the tries before

Facts decide where there are facts: the kind of a counted fault, words that stand in hud.json, a row that belongs to a menu. For the rest
counts what the reviewer said ("where"), and a model that he misses is a matter of the models whatever else his sentence speaks of.
"The screen first" costs little: what the file cannot do goes to the code in the same round.
"""

from __future__ import annotations

import re
from typing import Callable, Iterable

SCREEN, MODELS, SOUNDS, CODE = "screen", "models", "sounds", "code"
PLACES = (SCREEN, MODELS, SOUNDS, CODE)

# What was counted or met while playing says it by its kind. The first place is tried first; what is not here is work for the code.
_BY_KIND = {"fixed words": (SCREEN,), "text": (SCREEN, CODE), "dead menu button": (SCREEN, CODE), "plain shapes": (MODELS, CODE)}

# "The button Rules does nothing": the row is there, only nothing comes of it, and that is the code's.
_DOES_NOTHING = re.compile(
    r"\b(?:does|do|did|has|have|had|shows?|changes?) nothing\b|\bnothing (?:happens?|changes?|comes)\b|\bno effect\b|\bnever (?:changes?|opens?|moves?|starts?|fills?)\b"
    r"|\b(?:does|do|did)(?: not|n't) (?:react|work|open|start|lead|respond|change|do anything|listen|count)\b|\b(?:always|still) (?:says?|shows?|reads?) (?:0|the same number)\b"
    r"|\bwrong (?:number|value|count|score|time)\b", re.I)
_KEYS_PAGE = re.compile(r"\b(?:pages?|lists?|screens?|menus?|overview) (?:with|of|for|about) (?:all |the |your )*(?:keys|controls)\b|\b(?:keys|controls|key) (?:page|list|screen|menu|overview)\b", re.I)
_A_PAGE = r"(?:menus?|title (?:screen|page)|start (?:screen|page)|pause (?:screen|page)|settings page|page)"
_MENU = re.compile(rf"\b{_A_PAGE}\b", re.I)
# A row that is not there: "does not let you choose", "has no", "is missing".
_NO_ROW = (r"(?:\b(?:does|do|did|can|could)(?: not|n't) (?:let|offer|have|show|give|list|contain|allow|choose|pick|set|find)\b|\bcannot (?:choose|pick|set|find|be (?:chosen|set|picked))\b"
           r"|\b(?:has|have|is|are|there(?:'s| is| are)|with|offers?|shows?) no\b|\bmiss(?:ing|es)\b|\blacks?\b|\bwithout\b|\bnowhere\b)")
_LACKS = re.compile(_NO_ROW, re.I)
# It is the page that lacks it: "The pause menu has no way back", "There is no button in the start menu", and not "There is no stove, and the start page shows a wall".
_PAGE_LACKS = re.compile(rf"\b{_A_PAGE}\b[^.,;:!?]{{0,44}}?{_NO_ROW}|{_NO_ROW}[^.,;:!?]{{0,60}}?\b(?:in|on|from|of|to) (?:the |a |that )?(?:\w+ )?{_A_PAGE}\b", re.I)
_NO_WORDS = re.compile(r"\b(?:sounds?|music|noises?|clicks?|silent|musik|ton|kl(?:a|ä)ng\w*)\b", re.I)          # nothing of that stands in the file of the screen
# The name itself is wrong, whatever else is.
_NO_SENSE = re.compile(r"\b(?:senseless|meaningless|left ?over\w*|misspell\w*|misspelt|typos?|placeholder|nobody understands|(?:makes?|made|has|have) no sense|(?:means?|says?) nothing to"
                       r"|in (?:german|english)|wrong(?:ly)? (?:names?|words?|labels?|called|named))\b", re.I)
_QUOTED = re.compile(r"[\"\u201c\u201d\u201e]([^\"\u201c\u201d\u201e]{2,80})[\"\u201c\u201d\u201e]")


def _plain(text: object) -> str:
    return " ".join(str(text).lower().split()).rstrip(".")


def words_of(spec: dict) -> dict[str, set[str]]:
    """The words that only the file of the screen says, in small letters: {"play": names, "keys": the list of the keys, "menus": rows and titles}."""
    play = [entry for widget in spec.get("play") or [] for entry in [widget, *(widget.get("items") or [])] if isinstance(entry, dict)]
    pages = [page for page in (spec.get("screens") or {}).values() if isinstance(page, dict)]
    rows = [*pages, *(item for page in pages for item in page.get("items") or [] if isinstance(item, dict))]
    rows += [option for item in rows for option in item.get("options") or [] if isinstance(option, dict)]

    def said(entries: Iterable[dict], keys: tuple[str, ...]) -> set[str]:
        return {_plain(entry[key]) for entry in entries for key in keys if isinstance(entry.get(key), str) and entry[key].strip()}
    return {"play": said(play, ("name", "title")), "menus": said(rows, ("title", "name", "text", "line")),
            "keys": {_plain(word) for row in spec.get("controls") or [] if isinstance(row, list) for word in row[1:]}}


def quoted(text: str) -> list[str]:
    return [_plain(found) for found in _QUOTED.findall(str(text or ""))]


def _by_words(problem: dict, spec: dict) -> tuple[str, ...]:
    """The places the words of a fault prove; () when they prove nothing."""
    what, own, said = str(problem.get("what") or ""), words_of(spec), problem.get("where")
    quotes = set(quoted(what))
    if _DOES_NOTHING.search(what):
        # A row may promise what the game never had, and a dead number may have a senseless name too: then the designer looks at the plan first.
        also = said == SCREEN or _KEYS_PAGE.search(what) or quotes & (own["play"] | own["menus"] | own["keys"]) and _NO_SENSE.search(what)
        return (SCREEN, CODE) if also else (CODE,)
    if _KEYS_PAGE.search(what) or quotes & (own["keys"] - own["menus"]):
        return (SCREEN,)
    if quotes & own["play"] and (said != CODE or _NO_SENSE.search(what)):
        return (SCREEN, CODE)               # the name stands in the file; the value beside it comes from the code
    return ()


def settle(problems: Iterable[dict], spec: dict | None, before: Iterable[dict] = (), things: Callable[[str], bool] = lambda _what: False) -> None:
    """Writes "in" into every problem. ``spec``: hud.json of the game, None for a game whose code draws its own screen. ``before``: the
    problems of the version before, for one that comes back without a word on its place. ``things(what)``: does this sentence complain of a
    thing or a person in the world? It is asked where no reviewer said a place, as in every test from before he was asked for it."""
    was = {str(item.get("kind") or item.get("what")): item["in"] for item in before if item.get("in")}
    for item in problems:
        if isinstance(item.get("in"), list) and item["in"]:
            continue
        kind, said, what = str(item.get("kind") or ""), item.get("where"), str(item.get("what") or "")
        if kind or item.get("by") or item.get("bad") == 3:          # counted, or nobody can play it: that is never a word on the screen
            places = _BY_KIND.get(kind, (CODE,))
        elif item.get("craft") == "sound" or said == SOUNDS:        # DEX looks at the recordings first: it knows which one plays for which wish (sound_mend)
            places = (SOUNDS, CODE)
        elif said == MODELS:                                        # no word about a page takes the shelf away from it
            places = (MODELS, CODE)
        else:
            places = _by_words(item, spec) if spec else ()
            if not places and said not in PLACES:
                places = tuple(was.get(what, ())) or ((MODELS, CODE) if things(what) else ())
            if not places and spec and _PAGE_LACKS.search(what) and not _NO_WORDS.search(what):
                places = (SCREEN, CODE)               # the row is made there, and only code can do what it says
            places = places or {SCREEN: (SCREEN, CODE)}.get(said, (CODE,))
        item["in"] = [place for place in places if spec or place != SCREEN] or [CODE]


def of(problem: dict) -> list[str]:
    if isinstance(problem.get("in"), list) and problem["in"]:
        return [place for place in problem["in"] if place in PLACES] or [CODE]
    return [SCREEN] if problem.get("no_code") else [CODE]


def next_place(problem: dict, ways: Iterable[dict] = (), *, screen: bool) -> str:
    """Where this fault goes now: first where it belongs. When it is still there afterwards it goes the other way, if there is one, and what
    only the code was asked for goes to the screen too when it is about the screen. ``screen``: DEX draws the screen of this game."""
    places, tried = [place for place in of(problem) if screen or place != SCREEN] or [CODE], [way.get("in") for way in ways]
    if places == [CODE] and screen and problem.get("craft") in ("hud", "first_minute") and not (problem.get("by") or problem.get("kind")):
        places.append(SCREEN)
    if places == [MODELS]:
        places.append(CODE)
    return min(places, key=lambda place: (tried.count(place), places.index(place)))


def share_out(problems: Iterable[dict], ways: dict[str, list[dict]], key: Callable[[dict], str], *, screen: bool) -> tuple[list[dict], list[dict]]:
    """(for the file of the screen, for the others). ``ways``: {key of a fault: what was tried}; whoever repairs it reads that."""
    on_screen, others = [], []
    for item in problems:
        tried = ways.get(key(item)) or ()
        place = next_place(item, tried, screen=screen)
        item = {**item, "at": place, **({"tried": tried_text(tried)} if tried else {})}
        (on_screen if place == SCREEN else others).append(item)
    return on_screen, others


def used_up(problem: dict, ways: Iterable[dict], *, screen: bool) -> bool:
    """There is only one way, the file of the screen, and it was gone twice: one more round would do the same again."""
    return bool(screen and of(problem) == [SCREEN] and [way.get("in") for way in ways].count(SCREEN) >= 2)


def tried_text(ways: Iterable[dict]) -> str:
    """For the next helper: what was done about it, and that it did not help."""
    lines = []
    for way in ways:
        where = {SCREEN: "in the file of the screen", MODELS: "in the choice of the models", SOUNDS: "in the choice of the sounds"}.get(way.get("in"), "in the code")
        lines.append(f"{where}: {' '.join(str(way.get('did') or 'something was changed').split())[:300]}")
    return ("TRIED BEFORE, and it is still there, so do not do the same again. " + " Then ".join(lines)) if lines else ""
