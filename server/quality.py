"""Is the game what was asked for, and is it any good?

``ledger`` puts every promise of the game template next to what really happened to it:
was it handed over (a model or sound file found, a job that covers it), is it used (in the
code of the game, or counted in the running game) and was it seen (a proof of the test
player, a count, a picture). It is computed, no AI guesses here. What cannot be decided
is "not checked" and never turns into a yes.

``weakest`` turns low grades and broken promises into work for the coder, ``worse`` and
``lifted`` compare two versions, ``asked`` is the short table the owner reads.

A row: {"id", "kind", "name", "promised", "handed", "used", "seen": True | False | None,
"state": "yes" | "partly" | "no" | "not checked",
"broken": "" | "handed" | "used" | "seen" | "test", "by": evidence, "why": plain words}

``broken`` names the step that failed: "handed" = nothing was found for it, DEX has to look
again or say so; "used" = it was there and the game does not have it; "seen" = it is in the
code, and the test shows that it does not work; "test" = nobody has looked yet.

``tried``: the test did just this and what was promised did not show; ``earlier`` and ``ago``: seen in an earlier
version, and how many versions ago.

What the test hands over may be incomplete (no census, no proof, no rounds): every reader
here takes that as "nobody knows". No state, no files, no network.
"""

from __future__ import annotations

import contextlib
import json
import re
from typing import Any, Callable, Iterable

import bodies
import build_agents as agents
import craft_words
import cast_people
import ending_test
import endings
import first_steps
import game_kinds
import game_saves
import host_does
import level_test
import quiet_play
import save_test
import sound_finder
import standard_test
import winning
from game_template import key_words
from round_facts import place_key, stem, stems

YES, PARTLY, NO, OPEN = "yes", "partly", "no", "not checked"
LOW = 3                 # a grade under this is worth another round
SILENT_SECONDS = 30     # this long without a single sound is a silent game
PLAYED_SECONDS = 5      # a map that was there for less has not been played
ALIKE = 0.92            # two maps with this share of the same things in the same numbers are one map

# One word for things that have several names, so that a promise is found in the code.
_SAME = [group.split() for group in (
    "victory won win winning", "defeat lost lose losing over", "quit exit leave", "restart again retry",
    "setting option", "resume continue back unpause", "start begin", "health hp life", "minimap map",
    "infantry squad soldier troop", "enemy foe hostile", "reinforcement backup", "supply crate",
    "objective goal zone", "ability power skill", "explosion explode blast", "portrait icon",
    "cooldown ready wait", "score point", "choose select pick choice")]
_ALSO: dict[str, set[str]] = {}
for _group in _SAME:
    for _word in _group:
        _ALSO.setdefault(_word, set()).update(set(_group) - {_word})

_WHERE = frozenset(
    "top left right bottom center centre middle corner screen side edge small large big show shown display "
    "marker current each every while like line".split())
_SOUND_WORDS = frozenset(
    "sound effect loud quiet constant distant far away near close soft heavy light low high rising fast slow "
    "short long when unit order overhead calm deep faint pitch echo each every your real tense".split())
# What makes the sound. A shot is no engine, whoever it belongs to: a sound fits a wish only when one of these fits.
_HEARD = [frozenset(stem(word) for word in group.split()) for group in (
    "engine motor rotor idle exhaust propeller turbine drive", "track tread chain", "tyre tire skid screech drift brake",
    "shot shoot fire firing gunfire gunshot gun cannon crack bullet rifle pistol", "artillery mortar shelling howitzer bombardment",
    "launch whoosh", "explosion explode blast boom detonation burst", "hit impact ricochet clang",
    "voice shout talk chatter speech radio scream cry announcer", "cheer applause crowd", "step footstep walk stomp", "gallop hoof",
    "alarm siren warning beep tone lock alert", "horn honk", "bell chime ding", "door gate hinge", "click button switch select",
    "coin money cash register", "pickup collect", "rain drizzle", "thunder lightning", "wind breeze gust", "wave sea surf ocean shore",
    "splash", "bird crow gull seagull pigeon chirp caw", "dog bark howl growl", "neigh whinny", "cat meow", "crackle bonfire campfire",
    "static noise interference", "parachute flutter flap", "glass shatter", "reload magazine", "sword blade slash", "arrow bow", "jump land",
    "hammer saw build construction", "heartbeat heart breath breathing", "engine-start")]
_AMBIENT = [group for group in _HEARD if group & {"rain", "thunder", "wind", "wave", "crackle", "splash", "bird", "dog", "cat", "cheer"}]
_VAGUE = frozenset(stem(word) for word in "rumble hum buzz roar noise loop drone ambience background".split())


# ---------------------------------------------------------------------------
# Reading the record of a test
# ---------------------------------------------------------------------------

def _dicts(value: Any) -> list[dict]:
    if isinstance(value, dict):
        # {"Ruined City": {...}} is a list with the name of the map outside
        value = ([value] if any(key in value for key in ("schema", "map", "models", "path", "result"))
                 else [{**item, "map": item.get("map") or key} for key, item in value.items() if isinstance(item, dict)])
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _number(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def rounds(record: dict | None) -> list[dict]:
    return _dicts((record or {}).get("rounds"))


def censuses(record: dict | None) -> list[dict]:
    """The count of what was in the running game, one per map.

    A map that was played twice was counted twice: the longer look counts, with what only the shorter one saw.
    """
    record, best = record or {}, {}
    for whole in _dicts(record.get("censuses")) + _dicts(record.get("census")):
        for one in [*_dicts(whole.get("earlier")), whole]:
            one = {key: value for key, value in one.items() if key != "earlier"}
            known = best.setdefault(str(one.get("map") or ""), one)
            if known is one:
                continue
            long, short = (one, known) if _number(one.get("seconds")) > _number(known.get("seconds")) else (known, one)
            both = dict(long)
            for key in ("seen_models", "seen_roles"):
                if isinstance(short.get(key), list) and isinstance(long.get(key), list):
                    both[key] = [*long[key], *(name for name in short[key] if name not in long[key])]
            for key in ("effects", "sounds"):
                if isinstance(short.get(key), dict) and isinstance(long.get(key), dict):
                    both[key] = {**short[key], **long[key]}
            if short.get("saved") is True:
                both["saved"] = True
            if seen := bodies.both(long.get("bodies"), short.get("bodies")):
                both["bodies"] = seen
            best[str(one.get("map") or "")] = both
    return list(best.values())


def _one_order(fixes: list[str]) -> str:
    """What was found on each map, and after it the advice all of them share, once."""
    lines = [re.split(r"(?<=[.!?])\s+", text) for text in fixes]
    shared = [line for line in dict.fromkeys(lines[0]) if sum(line in other for other in lines) > 1]
    return " ".join([*dict.fromkeys(line for one in lines for line in one if line not in shared), *shared])


def grouped(faults: Iterable[dict]) -> list[dict]:
    """The same fault on several maps, or met while playing and while counting, is one piece of work.

    ``by`` lists where it was found: [["playing" or "counting", map]].
    """
    groups: dict[str, list[dict]] = {}
    for fault in faults:
        groups.setdefault(agents.same(fault), []).append(fault)
    out = []
    for found in groups.values():
        found = sorted(found, key=lambda item: -item.get("bad", 1))
        places = [name for name in dict.fromkeys(str(item.get("map") or "") for item in found) if name]
        named = [name for name in places if name not in found[0]["what"]]
        also = " and ".join([", ".join(named[:-1]), named[-1]] if len(named) > 1 else named)
        crafts = [item["craft"] for item in found if item.get("craft") and item["craft"] != "play"]
        whom = list(dict.fromkeys(name for item in found for name in item.get("ids") or ()))
        same = all(set(item.get("ids") or ()) == set(whom) for item in found)      # on another map it is somebody else: that is said, too
        what = found[0]["what"] + (f" The same goes for {also}." if also and len(places) > 1 else "") if same else \
            " ".join(list(dict.fromkeys(item["what"] for item in found))[:3])
        out.append({**found[0], "what": what, **({"ids": whom} if whom else {}),
                    "fix": _one_order([agents._text(item.get("fix"), 700) for item in found]),
                    "craft": (crafts or [found[0].get("craft")])[0],
                    "by": [list(place) for place in dict.fromkeys(tuple(item["by"]) for item in found if item.get("by"))]})
    return sorted(out, key=lambda item: -item.get("bad", 1))


def _things(census: dict | None) -> dict[str, float]:
    """What stands on a map and how often."""
    return {str(item.get("role") or item.get("name")): _number(item.get("count"))
            for item in _dicts((census or {}).get("models")) if _number(item.get("count")) > 0}


def _alike(one: dict | None, other: dict | None) -> bool | None:
    """Do the same things stand there in the same numbers? None when too little was counted to tell."""
    a, b = _things(one), _things(other)
    if min(sum(a.values()), sum(b.values())) < 8 or min(len(a), len(b)) < 2:
        return None
    names = {*a, *b}
    return sum(min(a.get(name, 0), b.get(name, 0)) for name in names) >= ALIKE * sum(
        max(a.get(name, 0), b.get(name, 0)) for name in names)


def same_maps(record: dict | None) -> dict[str, tuple[str, bool]]:
    """Maps that nothing tells from one played before them: {map: (the one before, is it proven?)}.

    A game can start every map by its name and show the same one each time. So the names in the state, the task,
    the places and what was counted have to differ somewhere.
    """
    shown: dict[str, dict] = {}
    for item in rounds(record):
        name = str(item.get("map") or "")
        if name and not item.get("failed") and isinstance(item.get("shows"), dict):
            shown.setdefault(name, item["shows"])
    counted = {place_key(str(item.get("map") or "")): item for item in censuses(record)}
    out: dict[str, tuple[str, bool]] = {}
    for number, (name, shows) in enumerate(shown.items()):
        for other, before in list(shown.items())[:number]:
            if place_key(name) == place_key(other) or other in out:
                continue
            if any(shows.get(key) != before.get(key) for key in ("task", "places")):
                continue
            alike = _alike(counted.get(place_key(name)), counted.get(place_key(other)))
            named = shows.get("map") and shows.get("map") != before.get("map")
            if alike or alike is None and not named:
                out[name] = (other, bool(alike))
                break
    return out


def map_faults(record: dict | None) -> list[dict]:
    """Two promised maps that are one and the same: work for the coder."""
    return [{"what": f"{other} and {name} look like one and the same map.", "bad": 2, "craft": "maps", "kind": "same map",
             "map": name, "by": ["playing", name],
             "fix": f"The tester started {other} and {name} by their names and found the same things in the same numbers, the "
                    "same task and the same places. `new_round` has to build `flow.map()`; a `start_map(world, name)` of the game's own "
                    "has to use the name it gets: look it up in the list "
                    "of maps and build that one, with its own layout, ground, buildings, places and task."}
            for name, (other, proven) in same_maps(record).items() if proven]


def pictures(record: dict | None) -> list[dict]:
    """Pictures of the test: {"path", "map", "what"}; ``what`` is the moment, such as "fight". One of a page of the menus also has
    the name of the "page"."""
    return [{"path": str(item["path"]), "map": str(item.get("map") or ""),
             "what": str(item.get("what") or item.get("moment") or ""), **{key: str(item[key]) for key in ("page", "says") if item.get(key)}, **({"blank": True} if item.get("blank") else {})}
            for item in _dicts((record or {}).get("pictures")) if item.get("path")]


def map_names(record: dict | None) -> list[str]:
    """The maps the game itself offered to the test player."""
    value = (record or {}).get("maps")
    value = value.get("all") if isinstance(value, dict) else value
    names = [item.get("name") if isinstance(item, dict) else item for item in value] if isinstance(value, list) else []
    return list(dict.fromkeys(str(name) for name in names if name))


def film_maps(record: dict | None) -> list[str]:
    """The maps a film can begin on: only a game that starts them by their name has some."""
    record = record or {}
    maps = record.get("maps") if isinstance(record.get("maps"), dict) else {}
    by_name = maps.get("by_name")
    if by_name is None:   # an older record does not say it, but the test player has done it
        by_name = any(str(item.get("choice") or "").startswith("start_map:") for item in _dicts(record.get("actions")))
    return map_names(record) if by_name else []


def _answer(said: Any) -> bool | None:
    if isinstance(said, bool):
        return said
    return {"yes": True, "no": False}.get(said.strip().lower()) if isinstance(said, str) else None


def proofs(record: dict | None) -> dict[str, tuple[bool | None, str]]:
    """What the test player proved: id -> (True, False or None for "not seen", by what)."""
    given, out = (record or {}).get("proof"), {}
    for key, value in (given.items() if isinstance(given, dict) else ()):
        by, said = "", value
        if isinstance(value, dict):
            by = str(value.get("by") or "")
            said = next((value[name] for name in ("result", "seen", "state", "proof", "answer")
                         if name in value), None)
            if said is None:   # {"yes": ..., "by": ...}
                said = next((name for name in ("yes", "no", "not seen") if value.get(name)), None)
        elif isinstance(value, (list, tuple)) and value:
            said, by = value[0], str(value[1]) if len(value) > 1 else ""
        out[str(key)] = (_answer(said), re.sub(r"\s+", " ", by).strip()[:200])
    return out


def _counts(census: dict, key: str) -> dict[str, float] | None:
    """{"name": how often}, or None when nobody counted."""
    value = census.get(key)
    if isinstance(value, dict):
        return {str(name): _number(count) for name, count in value.items()}
    if isinstance(value, list):
        out: dict[str, float] = {}
        for item in value:
            name = item.get("name") if isinstance(item, dict) else item
            count = _number(item.get("count", 1)) if isinstance(item, dict) else 1.0
            if name:
                out[str(name)] = out.get(str(name), 0.0) + count
        return out
    return None


def _quoted(names: Iterable[str]) -> str:
    return " and ".join(f'"{name}"' for name in names)


def _bare_name(name: Any) -> str:
    """"ruined-house-2" is another look of "ruined-house"."""
    return re.sub(r"[-_ ]\d+$", "", str(name or "").strip().lower())


def _all_counts(found: list[dict], key: str) -> dict[str, float] | None:
    given = [counts for item in found if (counts := _counts(item, key)) is not None]
    if not given:
        return None
    out: dict[str, float] = {}
    for counts in given:
        for name, count in counts.items():
            out[_bare_name(name)] = out.get(_bare_name(name), 0.0) + count
    return out


def _final_values(record: dict | None) -> list[tuple[str, str]]:
    """The words in the last state the game reported: (name, text)."""
    record = record or {}
    out: list[tuple[str, str]] = []

    def walk(name: str, value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                walk(str(key), item)
        elif isinstance(value, str):
            out.append((name.lower(), value))
    for player in ("jev", "bridge"):
        part = record.get(player)
        if isinstance(part, dict):
            walk("", part.get("final"))
    return out


def _same_name(one: Any, other: Any) -> bool:
    a, b = (re.sub(r"[\W_]+", " ", str(text or "")).strip().lower() for text in (one, other))
    return bool(a) and a == b


# ---------------------------------------------------------------------------
# Reading the code of the game
# ---------------------------------------------------------------------------

_RUST = re.compile(r'r#+"(?P<raw>.*?)"#+|"(?P<text>(?:\\.|[^"\\])*)"|\'(?:\\.|[^\'\\\n])\''
                   r"|//[^\n]*|/\*.*?\*/", re.S)
_SCRIPT = re.compile(r'"""(?P<raw>.*?)"""|"(?P<text>(?:\\.|[^"\\\n])*)"|\'(?P<other>(?:\\.|[^\'\\\n])*)\''
                     r"|#[^\n]*", re.S)


class _Code:
    """What the game code speaks of. Comments do not count: they often just copy the template."""

    def __init__(self, files: dict[str, str] | None):
        strings: list[str] = []
        bare = []

        def keep(match: re.Match) -> str:
            said = next((value for value in match.groupdict().values() if value is not None), None)
            if said is not None:
                strings.append(said)
            return " "
        for name, text in (files or {}).items():
            pattern = _SCRIPT if str(name).endswith((".gd", ".py")) else _RUST
            bare.append(pattern.sub(keep, str(text or "")))
        self.script = any(str(name).endswith(".gd") for name in files or {})
        # The names under which the game remembers something; an empty set for a name put together while it runs.
        self.kept = [stems(name or "") for text in (files or {}).values()
                     for name in re.findall(r"\bremember\s*\(\s*(?:\"([^\"]*)\")?", str(text or ""))]
        self.bare = "\n".join(bare)
        self.strings = {item.strip().lower() for item in strings}
        whole = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|_", " ", self.bare + "\n" + "\n".join(strings))
        self.words = set(key_words(whole))
        self.whole = set(_split(whole))
        self.stems = {word[:5] for word in self.words if len(word) >= 5}
        self.known = bool(self.words)

    def has(self, word: str) -> bool:
        return word in self.words or (len(word) >= 5 and word[:5] in self.stems) \
            or any(other in self.words for other in _ALSO.get(word, ()))

    def speaks_of(self, text: str, drop: Iterable[str] = ()) -> bool | None:
        """True: at least half of the words of a promise are in the code; False: not one of them."""
        words = [word for word in dict.fromkeys(key_words(text)) if word not in drop]
        if not self.known or not words:
            return None
        share = sum(map(self.has, words)) / len(words)
        return True if share >= 0.5 else None if share else False

    def missing_parts(self, line: str, drop: Iterable[str]) -> tuple[int, list[str]]:
        """A promise that lists things: how many there are, and those the code never speaks of."""
        line = re.sub(r"^[^:,(]{0,40}:", "", line)     # "Main menu:", "Top left:"
        parts = [part.strip(" .") for part in re.split(r"[,;()/]|\band\b|\bwith\b|\bor\b", line)]
        parts = [part for part in parts if [word for word in key_words(part) if word not in drop]]
        return len(parts), [part for part in parts if self.speaks_of(part, drop) is False]

    def names(self, name: str) -> bool:
        """The very name stands in the code as a text, also as one of several looks or put together: "enemy-{kind}"."""
        name = str(name or "").strip().lower()[:120]

        def filled(text: str) -> bool:
            parts = re.split(r"(?:\{[^{}]*\})+", text[:200])      # a run of blanks is one blank, and four are plenty
            return 1 < len(parts) < 6 and len("".join(parts)) > 2 \
                and bool(re.fullmatch(".+".join(map(re.escape, parts)), name))
        return bool(name) and (name in self.strings or any(
            text.startswith(name) and re.fullmatch(r"[-_ ]\d+", text[len(name):]) or "{" in text and filled(text)
            for text in self.strings))


# "W A S D or arrow keys" -> two ways to do it, each with its keys.
_NAMED_KEYS = {
    "space": "Space", "spacebar": "Space", "enter": "Enter", "return": "Enter", "esc": "Escape",
    "escape": "Escape", "tab": "Tab", "shift": "Shift", "ctrl": "Control", "control": "Control",
    "alt": "Alt", "backspace": "Backspace", "del": "Delete", "delete": "Delete"}


def _keys(press: Any) -> list[list[str]]:
    ways = []
    for way in re.split(r"\bor\b", str(press or "")):
        keys: list[str] = []
        low = way.lower()
        if re.search(r"\bw\W*a\W*s\W*d\b", low):
            keys += ["W", "A", "S", "D"]
            way = re.sub(r"\bw\W*a\W*s\W*d\b", " ", way, flags=re.I)
        if "arrow" in low:
            keys += ["Up", "Down", "Left", "Right"]
        if re.search(r"\b(wheel|scroll\w*)\b", low):
            keys.append("wheel")
        elif re.search(r"\bright[- ](mouse|click|button)", low):
            keys.append("right mouse")
        elif re.search(r"\bmiddle[- ](mouse|click|button)", low):
            keys.append("middle mouse")
        elif re.search(r"\b(click|left[- ]mouse)", low):
            keys.append("left mouse")
        elif re.search(r"\bmouse\b", low):
            keys.append("mouse")
        for first, last in re.findall(r"\b(\d)\s*(?:-|to|\u2013)\s*(\d)\b", way):
            keys += [str(number) for number in range(int(first), int(last) + 1)]
        keys += re.findall(r"\bF\d{1,2}\b", way) + re.findall(r"\b\d\b", way)
        keys += re.findall(r"\b[A-Z]\b", way)
        keys += [_NAMED_KEYS[word] for word in re.findall(r"[a-z]+", low) if word in _NAMED_KEYS]
        if keys:
            ways.append(list(dict.fromkeys(keys)))
    return ways


_MOUSE = {
    "wheel": r"AccumulatedMouseScroll|MouseWheel|MOUSE_BUTTON_WHEEL",
    "mouse": r"AccumulatedMouseMotion|MouseMotion|CursorMoved|cursor_position|get_mouse_position",
    "left mouse": r"MouseButton::Left|MOUSE_BUTTON_LEFT",
    "right mouse": r"MouseButton::Right|MOUSE_BUTTON_RIGHT",
    "middle mouse": r"MouseButton::Middle|MOUSE_BUTTON_MIDDLE"}


def _key_pattern(key: str) -> str:
    """How the two engines call a key in code."""
    if key in _MOUSE:
        return _MOUSE[key]
    if key.isdigit():
        return rf"\b(?:Digit|Numpad){key}\b|\bKEY_(?:KP_)?{key}\b"
    if key in ("Up", "Down", "Left", "Right"):
        return rf"\bArrow{key}\b|\bKEY_{key.upper()}\b"
    if len(key) == 1:
        return rf"\bKey{key}\b|\bKEY_{key}\b"
    godot = {"Control": "CTRL"}.get(key, key.upper())
    return rf"\bKeyCode::{key}(?:Left|Right)?\b|\bKEY_{godot}\b"


# ---------------------------------------------------------------------------
# The ledger
# ---------------------------------------------------------------------------

def _state(row: dict) -> dict:
    """Decide a row from what is known. Only something seen makes a "yes"."""
    handed, used, seen, half = row["handed"], row["used"], row["seen"], row.pop("half", "")
    if seen is False or used is False:
        state = NO
        guilty = "seen" if seen is False and used else "handed" if handed is False else \
            "used" if used is False else "seen"
    elif half:
        state, guilty = PARTLY, "handed" if handed is False else "used"
    elif seen:
        state, guilty = YES, ""
    else:
        state, guilty = OPEN, "test"
    row.update(state=state, broken=guilty)
    return row


class _Ledger:
    def __init__(self, template: dict, assets: list[dict], jobs: list[dict], code: dict[str, str],
                 record: dict | None):
        self.template = template if isinstance(template, dict) else {}
        self.assets = [item for item in assets or [] if isinstance(item, dict)]
        self.jobs = [item for item in jobs or [] if isinstance(item, dict)]
        # DEX draws the screen from this file (hud_step). It names every map, unit and menu whether the game has them or not,
        # so it proves nothing: only the code of the game does.
        self.drawn, self.hud_json = "hud.json" in (code or {}), None
        self.code = _Code({name: text for name, text in (code or {}).items() if name != "hud.json"})
        with contextlib.suppress(ValueError):
            self.hud_json = json.loads((code or {}).get("hud.json") or "null")
        # What the host does by itself is nowhere in the code of the game, and still there.
        self.host = host_does.Host(self.code.bare, self.hud_json, engine="" if self.code.script else "bevy")
        self.record = record if isinstance(record, dict) else {}
        self.counted, self.proof = censuses(self.record), proofs(self.record)
        self.rows: list[dict] = []

    def section(self, key: str) -> dict:
        value = self.template.get(key)
        return value if isinstance(value, dict) else {}

    def add(self, row_id: str, kind: str, name: str, promised: str, *, handed: bool | None = None,
            used: bool | None = None, seen: bool | None = None, by: str = "", why: str = "",
            half: str = "", tried: bool = False) -> None:
        """One promise. A proof of the test player beats what the words in the code say."""
        proven, words = self.proof.get(row_id, (None, ""))
        given = (self.record.get("proof") or {}).get(row_id) if self.proof else None
        tried = tried or isinstance(given, dict) and given.get("tried") is True
        if proven:
            used, seen, by, why = True, True, words, ""
        elif proven is False:
            seen, by, why = False, words, "it did not work in the test"
        self.rows.append(_state({
            "id": row_id, "kind": kind, "name": name, "promised": promised, "handed": handed, "used": used,
            "seen": seen, "by": by or words, "why": half or why, "half": half}))
        if tried and self.rows[-1]["state"] == OPEN:
            self.rows[-1]["tried"] = True

    def build(self) -> list[dict]:
        for part in (self.features, self.cast, self.things, self.maps, self.ending, self.controls, self.screen, self.sounds,
                     self.effects, self.first_steps, self.saving, self.life, self.standards):
            part()
        return self.rows

    # -- what the player does --------------------------------------------------
    def features(self) -> None:
        for item in agents.checks(self.template, limit=99):
            jobs = [job for job in self.jobs if item["feature"] in (job.get("covers") or [])]
            used, why = self.code.speaks_of(item["check"]), ""
            if jobs and not any(job.get("state") == "done" for job in jobs):
                used, why = False, "that part could not be written"
            elif used is False and self.host.does(item["check"]):
                used = None
            elif used is False:
                why = "there is nothing of it in the game"
            self.add(item["id"], "check", item["feature"], item["check"],
                     handed=True if jobs else None, used=used, why=why)

    def cast(self) -> None:
        looks: dict[str, set[str]] = {}
        for asset in self.assets:
            if asset.get("type") == "model" and asset.get("x-role"):
                role = _bare_name(asset.get("x-looks-of") or asset["x-role"])
                looks.setdefault(role, {role}).add(_bare_name(asset["x-role"]))
        there: list[tuple[set[str], float]] = []    # all names of one thing, and how many stood there
        for census in self.counted:
            for item in _dicts(census.get("models")):
                if "count" in item and not _number(item["count"]):
                    continue
                there.append(({_bare_name(item.get(key)) for key in ("name", "role", "look_of")}, _number(item.get("count"))))
            for key in ("seen_models", "seen_roles"):
                names = census.get(key)
                there += [({_bare_name(name)}, 0.0) for name in (names if isinstance(names, list) else ())]
        # A model is put into the game by its name. Where the code does that for others, a name it never says is unused.
        by_name = any(self.code.names(look) for every in looks.values() for look in every)
        for number, item in enumerate(agents._items(self.template, "cast"), 1):
            role = _bare_name(item.get("role"))
            if not role or cast_people.unseen(item):       # nobody looks for a figure the plan says is not to be seen
                continue
            name, handed = str(item.get("name") or role), role in looks
            every = looks.get(role, {role})
            found = [count for names, count in there if names & every]
            count = max(found, default=0)
            named = bool(found) or any(map(self.code.names, every))
            used = named or self.code.speaks_of(re.sub(r"[-_]", " ", role))
            half = why = ""
            if used is False:
                why = "it was never put into the game" if handed else "nothing was found or built for it"
            elif not handed:
                # Nobody knows what the coder made of it, or whether he did. Only a count or a picture tells.
                why = "no ready model was found, and the test did not see it"
            elif by_name and not named:
                half = "a ready model was found, but the game does not use it"
            self.add(f"cast.{number}", "cast", name, f"{name}: {item.get('about') or item.get('look') or ''}",
                     handed=handed, used=used, seen=True if found else None, why=why, half=half,
                     by=f"counted {count:g} in the running game" if count else
                     "it was in the picture of the running game" if found else "")

    def things(self) -> None:
        """What the plan names in a place and DEX fetched for it (cast_fetch): it stands there, or the model was brought in for nothing."""
        fetched = [asset for asset in self.assets if asset.get("type") == "model" and asset.get("x-fetched") and asset.get("x-role")]
        cast = {_bare_name(item.get("role")) for item in agents._items(self.template, "cast")}
        for asset in fetched:
            role = _bare_name(asset["x-role"])
            if role in cast:
                continue
            count = max((_number(item.get("count")) for census in self.counted for item in _dicts(census.get("models"))
                         if role in {_bare_name(item.get(key)) for key in ("name", "role", "look_of")}), default=0)
            used = bool(count) or self.code.names(role)
            name = str(asset.get("x-called") or asset["x-role"])
            self.add(f"thing.{role}", "cast", name, ": ".join(filter(None, [name, str(asset.get("x-where") or "")])), handed=True, used=used,
                     seen=True if count else None, why="" if used else "its model is there, but the game does not use it",
                     by=f"counted {count:g} in the running game" if count else "")

    # -- where it happens ------------------------------------------------------
    def _started(self, name: str) -> str:
        """By what we know that this map was really there in the test."""
        played = [_number(item.get("seconds")) for item in [*rounds(self.record), *self.counted]
                  if _same_name(item.get("map"), name) and not item.get("failed")]
        if max(played, default=0) >= PLAYED_SECONDS:
            return f"it was played for {max(played):.0f} seconds"
        for key, text in _final_values(self.record):
            if re.search(r"map|level|battlefield|world|place|mission", key) and _same_name(text, name):
                return "the test was played there"
        return ""

    def map_names(self) -> list[dict]:
        value = self.section("world").get("maps")
        return [item for item in value if isinstance(item, dict) and item.get("name")] \
            if isinstance(value, list) else []

    def maps(self) -> None:
        offered = map_names(self.record)
        refused = [item.get("map") for item in rounds(self.record) if item.get("failed")]
        told = " ".join(f"{job.get('title')} {job.get('instructions')}" for job in self.jobs).lower()
        twins = same_maps(self.record)
        names = [str(item["name"]) for item in self.map_names()]
        for number, item in enumerate(self.map_names(), 1):
            name = str(item["name"])
            by = self._started(name)
            stuck = not by and any(_same_name(one, name) for one in refused)
            listed = any(_same_name(one, name) for one in offered)
            opened = not by and not stuck and any(_same_name(one.get("map"), name) for one in [
                *rounds(self.record), *self.counted, *pictures(self.record)])
            used, why, half = True if stuck or opened or by or listed or self.code.names(name) else self.code.speaks_of(name), "", ""
            # The words that only this map has: "Harbour Road" is not there because of a "Coast Road".
            own = stems(name) - frozenset().union(*(stems(one) for one in names if one != name))
            others = [one for one in offered if not any(_same_name(one, known) for known in names)]
            unwritten = [job for job in self.jobs if name.lower() in str(job.get("title")).lower()]
            if opened:
                why = "it was opened, but nobody has played there"
            elif not by and not stuck and offered and not listed and not any((own or stems(name)) & stems(one) for one in others) \
                    and len(offered) < len(names):
                used, why = False, "there is no such map in the game"
            elif not by and not stuck and not listed and unwritten and not any(job.get("state") == "done" for job in unwritten):
                used, why = False, "that part could not be written"
            twin, proven = next((found for one, found in twins.items() if by and _same_name(one, name)), ("", False))
            if proven:
                half = f"it looks like the same map as {twin}"
            elif twin:
                by, why = "", f"the test could not tell it from {twin}"
            self.add(f"map.{number}", "map", name, f"{name}: {item.get('objective') or item.get('about') or ''}",
                     handed=True if name.lower() in told else None, used=used, half=half,
                     seen=True if by else False if stuck else None, by=by,
                     why="" if by else "it did not start in the test" if stuck else why or (
                         "there is no such map in the game" if used is False else "the test never got there"))

    def ending(self) -> None:
        play, played = self.section("play"), rounds(self.record)
        can_win, can_lose = self.code.speaks_of("victory"), self.code.speaks_of("defeat")
        if self.host.rounds and re.search(r"\.over\s*\(", self.code.bare):      # a day is over, points are counted: the host shows that page too
            can_win, can_lose = can_win or None, can_lose or None
        places = [str(item["name"]) for item in self.map_names()] or [""]
        for number, name in enumerate(places if play.get("win") else (), 1):
            here = [item for item in played if not item.get("failed") and (
                not name or _same_name(item.get("map"), name))]
            # A page that the test called up is no win (winning.py): only a round that was played to one is.
            how = winning.how(self.record, here)
            if how == winning.SHOWN and not self._a_key_works():
                how, by_the_game = "", True         # its own right moves have won, and nobody has seen that a player can do them
            else:
                by_the_game = False
            won, never = bool(how), not how and bool(here) and any(winning.never({"rounds": [item for item in here if item.get("map") == one]}, "") for one in {item.get("map") for item in here})
            tries = winning.telling(here, quiet_play.is_quiet(self.template))
            self.add(f"win.{number}", "win", f"Winning {name}".strip(), str(play["win"]), tried=bool(tries),
                     used=True if won else can_win, seen=True if won else False if never else None,
                     by=winning.BY.get(how, "") + self._not_won_yet(name, here) if won else "",
                     why="" if won else winning.ONLY_SHOWN if by_the_game else "the test has proven that it cannot be won as it is" if never else "the game never says that you won" if can_win is False else
                     "a round came to its end, but the game does not say who has won"
                     if any(str(item.get("result")) == "over" for item in here) else
                     winning.open_words(self.record, here) or "nobody has played it to the end yet")
        # One after the other: only a game whose levels the host keeps was tried for it (level_test.py).
        tried = self.record.get("levels") if isinstance(self.record.get("levels"), dict) else {}
        if int(tried.get("count") or 0) > 1:
            names, wrong = [str(name) for name in tried.get("won") or []], tried.get("stopped")
            self.add("levels", "level", "One level after the other", f"{tried['count']} levels, and winning one opens the next", used=True,
                     seen=False if wrong else True if names else None,
                     by=f"the test ended {' and '.join(names[:2])} with a win, and the next one was open" if names and not wrong else "",
                     why="after a win the next one did not open or did not begin" if wrong else "" if names else "nobody has tried it yet")
        # The ending of the whole game, which the host shows and a test has gone through (ending_test.py).
        end = tried.get("ending") if isinstance(tried.get("ending"), dict) else {}
        promised = str(game_kinds.part(self.template).get("ending") or "").strip()
        if promised or end.get("comes") in ("won", "said"):
            there = ending_test.seen(end)
            by_the_game = bool(re.search(r"\.the_end\s*\(", self.code.bare))
            by_itself = end.get("comes") == "won" or by_the_game
            others = bool(promised) and not by_the_game and not endings.told_by_the_owner(self.template)
            self.add("ending", "win", "How the whole game ends", promised or "One last look, what became of everyone, and thank you for playing",
                     used=True if there else by_itself if end else None, seen=there,
                     by="the test ended the last round as won, went through the ending and back to the title" + self._not_won_yet("", played, last=True) if there else "",
                     half="its last page speaks in the words of DEX, not in yours" if there and others else "",
                     why="" if there else "after the last level the ending did not come" if there is False else
                     "the game never says that the whole of it is over" if end and not by_itself else "nobody has seen it yet")
        if play.get("lose"):
            lost = any(str(item.get("result")) == "lost" for item in played)
            self.add("lose", "win", "Losing", str(play["lose"]), used=True if lost else can_lose,
                     seen=True if lost else None, by="the test player lost a round" if lost else "",
                     why="" if lost else "the game never says that you lost" if can_lose is False else
                     "the test player never lost" if played else
                     "nobody has played it to the end yet")

    def _a_key_works(self) -> bool:
        """Whether a key or a button of the player was seen to do something, or nobody tried one."""
        tried = [item for item in _dicts(self.record.get("controls")) if item.get("worked") is not None]
        return not tried or any(item["worked"] for item in tried)

    def _not_won_yet(self, name: str, here: list[dict], last: bool = False) -> str:
        """Of the levels the host keeps: which ones nobody has won, neither by playing nor with the moves the game says are right."""
        tried = self.record.get("levels") if isinstance(self.record.get("levels"), dict) else {}
        names, shown = [str(one) for one in tried.get("names") or []], tried.get("shown") or {}
        if name or len(names) < 2:
            return ""
        won = {str(item.get("map")) for item in here if item.get("result") == "won"} | {one for one, why in shown.items() if not why}
        left = [one for one in (names[-1:] if last else names) if not any(_same_name(one, other) for other in won)]
        return f"; nobody has won {', '.join(left[:3])}{' and others' if len(left) > 3 else ''} by playing yet" if left else ""

    def standards(self) -> None:
        """What every game has from DEX, tried by its buttons (standard_test.py). A game that keeps its way to itself has no such rows."""
        for item in standard_test.rows(self.record.get("standards")):
            self.add(item["id"], "standard", item["name"], item["name"], used=True, seen=item["seen"], by=item["by"], why=item["why"])

    # -- keys and screen ---------------------------------------------------------
    def controls(self) -> None:
        controls = self.section("play").get("controls")
        tried = {str(item.get("press")): item for item in _dicts(self.record.get("controls"))}
        for number, item in enumerate(controls if isinstance(controls, list) else [], 1):
            if not isinstance(item, dict) or not item.get("press"):
                continue
            ways, used, half, why = _keys(item["press"]), None, "", "the test could not show that it works"
            if ways and self.code.known:
                does = str(item.get("does") or "")
                gone = [[key for key in way if not re.search(_key_pattern(key), self.code.bare) and not self.host.hears(key, does)]
                        for way in ways]
                nothing = all(len(missing) == len(way) for missing, way in zip(gone, ways))
                # A Godot game may use the named actions of the engine, so silence proves nothing there.
                used = None if nothing and self.code.script else not nothing
                if used is False:
                    why = "the game does not listen to this key"
                elif any(all(self.host.hears(key, does) for key in way) for way in ways):
                    why = "this key works by itself in every game, and nobody pressed it in the test"
                elif used and all(gone):
                    half = "the game does not listen to " + ", ".join(min(gone, key=len))
            test = tried.get(str(item["press"]), {})
            worked = test.get("worked") is True
            self.add(f"control.{number}", "control", str(item["press"]), f"{item['press']}: {item.get('does') or ''}",
                     used=True if worked else used, seen=True if worked else None, by=agents._text(test.get("by"), 200),
                     why="" if worked else why, half="" if worked else half)

    def screen(self) -> None:
        for key, kind in (("hud", "hud"), ("menus", "menu")):
            for number, line in enumerate(agents._texts(self.section("screen").get(key), 12, 300), 1):
                drop = _WHERE if kind == "hud" else _WHERE | {"menu"}
                count, missing = self.code.missing_parts(line, drop)
                used, half, why = self.code.speaks_of(line, drop), "", ""
                if self.code.known and count and len(missing) == count:
                    used, why = False, "it is not in the game"
                elif missing:
                    half = "still missing: " + ", ".join(missing)
                if self.drawn:      # the owner has approved it as it is, so a word that is not in there proves nothing
                    used, why, half = used or None, "", ""
                self.add(f"{kind}.{number}", kind, line, line, used=used, why=why, half=half)

    # -- what you hear -------------------------------------------------------------
    def _plays(self, wish: str, name: str) -> bool:
        """Something plays the sound of this name for this wish: the host at its moment, or the code of the game."""
        by_moment = any(item.get("x-when") and _bare_name(item.get("x-role")) == _bare_name(name) for item in self.assets)
        return by_moment or self.code.names(name) or self.host.plays(wish, {_bare_name(name)}, self.code.names)

    def sounds(self) -> None:
        sound = self.section("sound")
        files = [item for item in self.assets if item.get("type") in ("audio", "music", "sound")]
        songs = [item for item in files if item.get("type") == "music" or item.get("x-sound") == "music"
                 or re.search(r"\b(music|theme|song)\b", str(item.get("x-role") or "").replace("-", " "))]
        heard = _all_counts(self.counted, "sounds")
        listened = sum(_number(item.get("seconds")) for item in self.counted if "sounds" in item)
        silent = heard is not None and not sum(heard.values()) and listened >= SILENT_SECONDS

        def row(row_id: str, kind: str, name: str, line: str, found: list[dict], unsure: bool = False) -> None:
            roles = {_bare_name(item.get("x-role") or item.get("name")) for item in found}
            played = sum((heard or {}).get(role, 0) for role in roles)
            named = any(item.get("x-when") for item in found) or any(map(self.code.names, roles)) or (
                kind == "music" and bool(re.search(r"\b(play_music|enter_map)\s*\(", self.code.bare))) \
                or self.host.plays(line, roles, self.code.names)
            used: bool | None = True if named else False if self.code.known else None
            seen, by, why = None, "", ""
            if not found:
                used, why = False, "no fitting sound was found" if files else "the game has no sound at all"
            elif played and unsure:
                used, why = True, "a sound of that kind was played, but it may not be the right one"
            elif played:
                used, seen, by = True, True, f"played {played:g} times in the test"
            elif used is False:
                why = "it was found, but the game never plays it"
            elif silent:
                seen, why = False, "the game stayed silent all through the test"
            else:
                why = "it did not come up in the test" if heard is not None else "nobody has listened yet"
            self.add(row_id, kind, name, line, handed=bool(found), used=used, seen=seen, by=by, why=why)

        def followed(row_id: str, line: str, way: dict) -> None:
            """A wish that sound_finder has followed to its recordings: nothing is guessed here from names that look alike."""
            names = {one["name"]: _bare_name(one["name"]) for one in way["sounds"]}
            played = {name: (heard or {}).get(bare, 0) for name, bare in names.items()}
            never = [name for name in names if not played[name] and not self._plays(line, name)]
            main = next((one for one in way["sounds"] if one["name"] not in never), way["sounds"][0])
            count, lacks = sum(played.values()), way["gap"] and "not all of it: " + way["gap"][:1].lower() + way["gap"][1:].rstrip(".")
            used = None if not self.code.known and not count else len(never) < len(names)
            seen, by, why = None, "", ""
            if used is False:
                why = f'{_quoted(never)} {"is" if len(never) == 1 else "are"} in the game, and the game never plays {"it" if len(never) == 1 else "them"}'
            elif count:
                seen, by = True, f'the recording "{main["name"]}" ({main["made_of"][:120]}) played {count:g} times in the test'
            elif silent:
                seen, why = False, "the game stayed silent all through the test"
            else:
                why = "it did not come up in the test" if heard is not None else "nobody has listened yet"
            wrong = f"{'it plays' if count else 'it is in the game'}, but {main['differs'] or lacks}" if main["differs"] or lacks else ""
            wrong += "; there is a better recording now" if way["better"] else ""
            quiet = f"{_quoted(never)} of it is never played" if never and self.code.known else ""
            # A recording that is not quite right is no work for the code: only the shelf can have a better one.
            self.add(row_id, "sound", line, line, handed=True if quiet or used is False else not wrong, used=used, seen=seen, by=by, why=why,
                     half="" if used is False else "; ".join(filter(None, (wrong, quiet))))

        if agents._text(sound.get("music")):
            row("music", "music", "Music", agents._text(sound["music"], 300), songs)
        try:
            ways = {" ".join(way["wish"].split())[:300]: way for way in sound_finder.trace(self.template, self.assets)}
        except Exception:  # noqa: BLE001  the list of promises never fails because of a sound
            ways = {}
        for number, line in enumerate(agents._texts(sound.get("effects"), 16, 300), 1):
            way = ways.get(line)
            if way and way["sounds"]:
                followed(f"sound.{number}", line, way)
                continue
            scores = [(0 if item in songs else _sounds_like(line, " ".join(
                str(item.get(key) or "") for key in ("x-role", "x-also", "x-who", "name"))), item) for item in files]
            if way:             # nobody recorded it, so no recording of the shelf counts: a tank engine is no rotor
                scores = [(score, item) for score, item in scores if not item.get("x-recipe")]
            best = max((score for score, _item in scores), default=0)
            if way and way["better"] and not best and any(item.get("x-recipe") for item in files):      # a repair brings it (sound_mend)
                self.add(f"sound.{number}", "sound", line, line, handed=True, used=False, why="it is not in the game, and there is a recording for it now")
                continue
            row(f"sound.{number}", "sound", line, line, [item for score, item in scores if best and score == best], best == 1)

    # -- the rest --------------------------------------------------------------------
    def effects(self) -> None:
        """Weather, smoke and the like that the template speaks of, one row for each kind."""
        world = self.section("world")
        told = [world.get("setting"), self.section("play").get("camera")]
        told += [item.get(key) for item in self.map_names() for key in ("about", "layout", "weather")]
        told += [item.get(key) for item in agents._items(self.template, "cast") for key in ("about", "behaviour")]
        told += [item["check"] for item in agents.checks(self.template, limit=99)]
        lines = [" ".join(part.split()) for text in told for part in re.split(r"(?<=[.!?;])\s", str(text or ""))]
        counts = _all_counts(self.counted, "effects")
        for number, (name, promised, known, perhaps) in enumerate(_EFFECTS, 1):
            line = next((text for text in lines if re.search(promised, text, re.I)), "")
            if not line:
                continue
            count = sum(value for key, value in (counts or {}).items()
                        if any(re.fullmatch(known, word) for word in _split(_SHOTS_FIRED.sub(" ", key))))
            # The host brings the weather of a map by itself; the code of the game need not name it.
            by_host = name in _WEATHER and re.search(r"\bspawn_map\s*\(", self.code.bare)
            either = f"{known}|{perhaps}" if perhaps else known
            maybe = by_host or any(re.fullmatch(either, word) for key in counts or {} for word in _split(key))
            used = True if count or maybe else any(re.fullmatch(either, word) for word in self.code.whole) \
                if self.code.known else None
            self.add(f"effect.{number}", "effect", name, f"{name}: {line[:260]}", used=used, seen=True if count else None,
                     by=f"counted {count:g} times in the running game" if count else "",
                     why="there is none in the game" if used is False else "")

    def first_steps(self) -> None:
        steps = self.section("play").get("first_steps")
        # A game that hands its rounds over gets them from the host, which also sees most of them done (first_steps.rs).
        shown = first_steps.of(self.template, self.hud_json) if re.search(r"\bplay_rounds\s*\(", self.code.bare) else []
        done, pressed = level_test.taught(self.record), [item for item in _dicts(self.record.get("controls")) if item.get("worked") is False]
        for number, item in enumerate(steps if isinstance(steps, list) else [], 1):
            text = agents._text(item.get("do") if isinstance(item, dict) else item, 200)
            if not text:
                continue
            step = shown[number - 1] if number <= len(shown) else None
            if step is None:
                used, seen = self.code.speaks_of(text), None
            else:
                used = step["seen"] != "game" or step["name"] in self.code.strings
                seen = True if step["name"] in done else None
            # The host counts a key that was pressed. Whether anything came of it the test player has looked at himself.
            idle = bool(seen) and step["seen"] in ("move", "key", "strike") and any(set(first_steps.keys(item.get("press"))) & set(step["keys"]) - {"+", "-"} for item in pressed)
            seen = None if idle else seen
            self.add(f"first.{number}", "first", text, text, used=used, seen=seen, by="it was done in the test, and the hint went away" if seen else "",
                     why="its key was pressed, and the test could not see that anything happened" if idle else "" if used is not False else "the game never says that it was done, so the hint stays" if step else "there is nothing of it in the game")

    def saving(self) -> None:
        told = {key: self.template.get(key) for key in ("idea", "play", "features", "screen")}
        found = [line for line in _all_texts(told) if _KEEPS.search(line)]
        if says := game_saves.line(self.template):          # the talk has promised it for every long game
            self._long(says)
            return
        limits = " ".join(agents._texts(self.section("limits").get("items"), 20, 300))
        if not found or re.search(r"\bno\b[^.]*\b(sav\w+|persist\w*|unlock\w*)\b", limits, re.I):
            return
        saved = [item["saved"] for item in self.counted if isinstance(item.get("saved"), bool)]
        won = any(str(item.get("result")) == "won" for item in rounds(self.record))
        used = bool(re.search(r"\b(remember|recall)\s*\(|\bConfigFile\b|\bFileAccess\b", self.code.bare)) \
            if self.code.known else None
        used = True if self.host.keeps() else used
        # How loud it was and that you know the keys is no progress.
        kept = self.code.kept
        settings = bool(kept) and not self.host.keeps() and all(kept_words and kept_words <= _SETTINGS for kept_words in kept)
        # That something was written down proves nothing about finding it again: nobody closed the game and opened it.
        # Only a test that has closed the game and opened it again knows whether it is found again (level_test.py).
        again = level_test.kept(self.record)
        self.add("saving", "saving", "Your progress is kept", found[0][:300],
                 used=True if again is not None else False if settings else True if any(saved) else used,
                 seen=again if again is not None else False if saved and won and not any(saved) else None,
                 by="after closing the game and opening it again the levels were as before" if again else "",
                 why="" if again else "after closing the game it was gone" if again is False else
                 "the game keeps your settings, but not your progress" if settings else
                 "the game forgets everything when you close it" if used is False else
                 "nothing was kept after winning" if saved and won and not any(saved) else
                 "the game writes something down, but nobody has closed it and looked again" if any(saved) else "")

    def _long(self, says: str) -> None:
        """A long game: played, closed hard, opened again and compared (save_test.py)."""
        found = self.record.get("saves") or {}
        seen, missing = save_test.kept(self.record), [*(found.get("gone") or []), *(found.get("differs") or []), *(found.get("left") or []), *(found.get("lacks") or []),
                                                    *(f"{name} is there twice" for name in found.get("twice") or [])]
        seen = False if seen and missing else seen
        used = game_saves.said({"game.rs": self.code.bare}) if self.code.known else None
        self.add("saving", "saving", "The whole game is there again", says, used=True if seen is not None else used, seen=seen,
                 by="it was closed in the middle and opened again, and everything was as before" if seen else "",
                 why="" if seen else f"after closing it something was not as before: {', '.join(missing[:4])}" if missing else
                 "after closing it there was nothing to go on with" if seen is False else
                 "the game does not say that it is one long state, so nothing of it is saved" if used is False else
                 "it was closed and opened again, but the test had changed nothing in it before" if found.get("idle") else "")

    def life(self) -> None:
        animals = max([_number(item.get("animals")) for item in self.counted if "animals" in item], default=0)
        there: dict[str, float] = {}
        for census in self.counted:
            for item in _dicts(census.get("models")):
                for word in set(_split(" ".join(str(item.get(key) or "") for key in ("name", "role", "look_of")))):
                    there[word] = max(there.get(word, 0), _number(item.get("count")))
        for number, line in enumerate(agents._texts(self.section("world").get("life"), 6, 300), 1):
            words = {_BEASTS[word] for word in _split(line) if word in _BEASTS}
            count = {beast: sum(value for word, value in there.items() if _BEASTS.get(word) == beast) for beast in words}
            if "animal" in count:
                count["animal"] = animals
            met = [beast for beast in sorted(words) if count[beast]]
            used = True if met or re.search(r"\bspawn_life\s*\(", self.code.bare) else self.code.speaks_of(line)
            half = "only a part of it was seen: " + ", ".join(met) if met and len(met) < len(words) else ""
            self.add(f"life.{number}", "life", line, line, used=used, seen=True if met else None, half=half,
                     by="counted " + ", ".join(f"{beast} {count[beast]:g} times" for beast in met) if met else "",
                     why="nothing of it is in the game" if used is False else
                     "there are animals, but the test could not tell whether these are among them" if words and animals else "")


_KEEPS = re.compile(
    r"\bsave (?:game|file|slot|point)s?\b|\bauto-?save|\bsaves? (?:your|the|all) (?:progress|game)"
    r"|\bsaved (?:game|progress)|\bkeeps? your\b|\bhigh ?scores?\b|\bbest (?:time|score|result)s?\b"
    r"|\b(?:progress|unlocks?|scores?|records?|upgrades?) (?:is|are|stays?|gets?) (?:kept|saved|remembered)"
    r"|\bbetween sessions\b", re.I)

_BEASTS = {name: group.split()[0] for group in (
    "birds bird crow crows raven gull gulls seagull seagulls pigeon pigeons sparrow sparrows eagle hawk vulture vultures",
    "dogs dog hound hounds", "cats cat", "deer stag", "rats rat mouse mice", "sheep", "cows cow cattle bull", "horses horse",
    "chickens chicken hen hens rooster", "fish fishes shark sharks dolphin dolphins", "wolves wolf", "foxes fox", "rabbits rabbit",
    "pigs pig boar", "goats goat", "bears bear", "ducks duck", "animal animals wildlife") for name in group.split()}
_SETTINGS = stems("volume music sound sounds loudness mute learned learnt tutorial hint hints help intro seen shown settings setting "
                  "options option quality graphics fullscreen window language keys controls sensitivity brightness first start skip")
# A gun that fires is no fire.
_SHOTS_FIRED = re.compile(r"(?:gun|cannon|tank|missile|rifle|rocket|shot|enemy)[-_ ]?fire", re.I)


def _split(text: str) -> list[str]:
    """Whole words: "terrain-dust" has no rain in it, and a "mistral" no mist."""
    return re.findall(r"[^\W\d_]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(text)).lower())


def _sounds_like(wish: str, sound: str) -> int:
    """Is this the sound that was promised? 2 yes, 1 perhaps, 0 no."""
    # "Radio chatter when units engage" is about the chatter.
    wish = re.split(r"\b(?:when|while|whenever|as|if|after|during|until|that)\b", wish, maxsplit=1)[0] or wish
    said = [stem(word) for word in _split(wish) if len(word) > 2 and word not in _SOUND_WORDS]
    wanted, has = {word for word in said if word not in _SMALL}, {stem(word) for word in _split(sound)}
    kinds = [group for group in _HEARD if group & wanted]
    named = frozenset().union(*kinds) & wanted
    others = wanted - named - _VAGUE
    if kinds:
        fits = [group for group in kinds if group & has]
        if not fits:
            return 0
        sure = not others or bool(others & has) or len(named & has) > 1 or any(group in _AMBIENT for group in fits)
        return 2 if sure else 1
    if not wanted & has:
        return 0
    return 2 if len(wanted & has) * 3 >= len(wanted) * 2 else 1


_WEATHER = ("Rain", "Snow in the air", "Fog", "Dust", "Lightning")
_SMALL = stems("the and with for from its his her your their made some more into onto over under off out") | {"the", "and"}

# name for the owner, how a template promises it, the whole words by which code or the count of the running game call
# it, and words that may mean it: they keep "there is none" from being said and prove nothing
_EFFECTS = (
    ("Rain", r"\brain(?:s|y|ing|fall)?\b", r"rain(?:s|y|ing|fall|drops?)?", ""),
    # "snow" alone is also what a wheel throws up.
    ("Snow in the air", r"\bsnow(?:fall|storm|flakes|s|ing)\b|\b(?:falling|light|heavy|blowing) snow\b|\bblizzard\b"
     r"|\bsnow (?:is |keeps )?fall(?:s|ing)\b", r"snow(?:ing|fall|storm|flakes?)|blizzard", "snowy?"),
    ("Fog", r"\b(?:fog|foggy|mist|misty|haze)\b", r"fog\w*|mists?|misty|haze", ""),
    ("Dust", r"\b(?:dust|sandstorm)\w*\b", r"dust\w*|sandstorms?", "sand"),
    ("Smoke", r"\bsmok(?:e|es|ing|y)\b", r"\w*smok(?:e|es|ing|y)", ""),
    ("Explosions", r"\bexplo(?:de|des|sion|sions|ding)\b|\bblow(?:s|n)? up\b", r"explo\w*|blasts?", "burst|boom|shockwave"),
    ("Flames", r"\b(?:burning|flames?|on fire|fires burn|bonfire|campfire)\b", r"flam(?:e|es|ing)|burn(?:s|ing)?|fires?|\w+fires?",
     ""),
    ("Sparks and flashes", r"\bsparks?\b|\bmuzzle\b", r"sparks?|muzzle\w*|flash(?:es)?", ""),
    ("Lightning", r"\blightning\b|\bthunder\w*\b", r"lightning|thunder\w*", ""),
    ("Splashing water", r"\bsplash\w*\b|\bwaves\b", r"splash\w*|spray|foam|surf", "waves?|water"),
)


def _all_texts(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from _all_texts(item)
    elif isinstance(value, str):
        yield value


Named = _Code       # which names the code of a game says, for whoever asks from outside


def plays(assets: list[dict], code: dict[str, str]) -> Callable[[str, str], bool]:
    """(wish, name of a sound) -> something in this game plays it for that wish. The list of promises and the repair ask the same."""
    return _Ledger({}, assets, [], code, None)._plays


def ledger(template: dict, assets: list[dict], jobs: list[dict], code: dict[str, str],
           record: dict | None) -> list[dict]:
    """Every promise of the template and what became of it.

    ``code`` is {file name: text}, ``record`` the record of the test, both may be empty. "hud.json" among the files says
    that DEX draws the screen; what stands in it is no code of the game.
    """
    return _Ledger(template, assets, jobs, code, record).build()


# What a picture can show. A sound, a key or a win needs another proof.
_BY_EYE = ("check", "cast", "map", "hud", "menu", "effect", "life", "first")


def mark_seen(rows: list[dict], marks: Any, shown: int) -> list[dict]:
    """Add what the reviewer saw in the pictures.

    It only fills in what nobody could decide by counting, and it has to name the picture.
    A thing that is missing in a picture counts only where it always stands on the screen.
    """
    said = {str(item.get("id") or "").strip(): item for item in marks if isinstance(item, dict)} \
        if isinstance(marks, list) else {}
    out = []
    for row in rows:
        row, mark = dict(row), said.get(row["id"])
        if mark and row["seen"] is None and row["used"] is not False and row["kind"] in _BY_EYE:
            by = agents._text(mark.get("by"), 200)
            numbers = [int(number) for number in re.findall(r"\bpictures?\s*#?(\d{1,2})\b", by, re.I)]
            answer = str(mark.get("seen") or "").strip().lower()
            if any(1 <= number <= shown for number in numbers):
                if answer in ("yes", "partly"):
                    half = row["why"] if row["state"] == PARTLY else "" if answer == "yes" else \
                        agents.plain(mark.get("why"), "only a part of it is there", 120)
                    row = _state({**row, "used": True, "seen": True, "by": by, "why": half, "half": half})
                elif answer == "no" and row["kind"] == "hud":
                    row = _state({**row, "seen": False, "by": by, "why": "it is not on the screen"})
        out.append(row)
    return out


def carried(rows: list[dict], before: list[dict] | None) -> list[dict]:
    """A short test after a repair or a small change does not get everywhere. What the test before it has seen
    stays seen for this one version, and the row says so ("earlier"). After that, or when this test did the very
    thing and it did not show, nobody knows any more. What was broken does not turn into a yes."""
    was = {(row["id"], row["promised"]): row for row in before or []}
    out = []
    for row in rows:
        old = was.get((row["id"], row["promised"])) or {}
        ago = int(_number(old.get("ago"))) + 1 if old.get("state") == YES or old.get("ago") else 0
        if ago and row["state"] == OPEN:
            if row.get("tried"):
                row = {**row, "why": "it was seen in an earlier version, but not in this one"}
            elif ago == 1:
                row = {**row, "used": True, "seen": True, "state": YES, "broken": "", "by": old["by"], "why": "",
                       "earlier": True, "ago": 1}
            else:
                row = {**row, "ago": ago, "why": f"it was seen {ago} versions ago, and nobody has looked again"}
        out.append(row)
    return out


def in_the_packed(rows: list[dict], found: dict | None) -> list[dict]:
    """The rows of what every game has, after the file that the player gets was gone through as well: its word is the last one."""
    said = {row["id"]: row for row in _Ledger({}, [], [], {}, {"standards": found}).build() if row["kind"] == "standard" and row["state"] != OPEN}
    said = {name: {**row, "by": row["by"] and f"{row['by']} (in the packed game)"} for name, row in said.items()}
    there = {row["id"] for row in rows}
    return [said.get(row["id"], row) for row in rows] + [row for name, row in said.items() if name not in there]


def doubts(before: dict, after: dict) -> list[dict]:
    """What the version before was proven to do and this one did not show although the test tried it. One more look
    decides. Losing on one map proves nothing as long as another round was won."""
    was = {row["id"]: row for row in before.get("rows") or [] if row["state"] == YES}
    rows = after.get("rows") or []
    never = not any(row["id"].startswith("win.") and row["seen"] and not row.get("earlier") for row in rows)
    return [row for row in rows if row["id"] in was and row["state"] == OPEN and row.get("tried")
            and (row["kind"] == "check" or row["id"].startswith("win.") and never)]


def seen_again(rows: list[dict], again: list[dict]) -> list[dict]:
    """A second look at the same version: what it has seen counts."""
    better = {row["id"]: row for row in again if row["state"] == YES}
    return [better.get(row["id"], row) if row["state"] == OPEN else row for row in rows]


def broken(rows: list[dict] | None, *steps: str) -> list[dict]:
    """The promises that broke at one of these steps; without a step: at any but the test."""
    return [row for row in rows or [] if row.get("broken") in (steps or ("handed", "used", "seen"))]


def ledger_text(rows: list[dict] | None, limit: int = 12000) -> str:
    """The ledger as the reviewer reads it."""
    words = {YES: "in the game", PARTLY: "partly in the game", NO: "NOT in the game", OPEN: "open"}
    lines = []
    for row in rows or []:
        if row["kind"] == "standard":       # proven or not by its buttons; a picture adds nothing to it
            continue
        line = f"{row['id']} {agents._text(row['promised'], 150)} -> {words[row['state']]}"
        if row["state"] == OPEN and row["used"]:
            line += ", there is code for it"
        why = row["by"] if row["state"] == YES else row["why"]
        lines.append(line + (f" ({why})" if why else ""))
    return agents._fit(["\n".join(lines)], limit) if lines else ""


# ---------------------------------------------------------------------------
# Grades
# ---------------------------------------------------------------------------

_BY_PICTURE = ("look", "variety", "effects", "hud")
BY_PICTURE = (*_BY_PICTURE, "life", "maps", "first_minute")     # what two pictures side by side can show


def settle(grades: dict | None, rows: list[dict] | None, faults: Iterable[dict] = (), *,
           saw_pictures: bool = True) -> dict:
    """The reviewer's grades held against what was measured. Nobody grades better than the facts:

    - a game without sound gets a 1 for sound, and sounds nobody counted get no grade at all
    - without pictures there is no grade for what only a picture shows
    - a fault that was counted or met while playing (bad 2 or 3) keeps its subject at 2 or less
    - maps nobody has seen keep the maps at 2 or less
    - a grade over 3 without a reason is a 3
    """
    out = {key: dict(grade) for key, grade in (grades or {}).items() if key in agents.SUBJECTS}
    if not out:
        return {}

    def hold(key: str, most: int, because: str) -> None:
        if key in out and out[key]["grade"] > most:
            # What was given before stays beside it: a fault that does not show a second time gives it back (prove_again.py).
            out[key].setdefault("given", {name: out[key][name] for name in ("grade", "because", "measured") if name in out[key]})
            out[key].update(grade=most, because=because, measured=True)

    for key in () if saw_pictures else _BY_PICTURE:
        out.pop(key, None)
    for grade in out.values():
        if grade["grade"] > 3 and not grade.get("because"):
            grade["grade"] = 3
    sounds = [row for row in rows or [] if row["kind"] in ("sound", "music")]
    if sounds and all(row["state"] == NO for row in sounds):
        out["sound"] = {"grade": 1, "because": sounds[0]["why"], "measured": True, "lift":
                        "Give the main action, the hits and the place itself a sound of their own."}
    elif not any(row["seen"] is not None for row in sounds):
        out.pop("sound", None)
    for fault in faults or ():
        if fault.get("bad", 1) >= 2:
            craft = str(fault.get("craft") or "")
            craft = {"play": "fun"}.get(craft, craft)
            hold(craft, 2, str(fault.get("what") or ""))
            if craft in out:
                out[craft]["listed"] = True     # the owner reads the fault itself
    unseen = [row["name"] for row in rows or [] if row["kind"] == "map" and not row["seen"]]
    if unseen:
        hold("maps", 2, "Nobody has seen " + " and ".join(unseen[:4]) + ".")
    return out


_FIRST = ("fun", "hud")


def _low(grades: dict | None, first: tuple = _FIRST) -> list[tuple[int, str]]:
    # At the same grade, what he does and what he reads on the screen come before how it looks.
    order = [*first, *(key for key in agents.SUBJECTS if key not in first)]
    return sorted(((grade["grade"], key) for key, grade in (grades or {}).items()
                   if key in agents.SUBJECTS and grade["grade"] < LOW),
                  key=lambda item: (item[0], order.index(item[1])))


def weakest(grades: dict | None, rows: list[dict] | None, *, drawn: bool = False, template: dict | None = None) -> list[dict]:
    """What to work on next, as jobs for the coder: what is missing, the worst grades, what is half there, the rest.

    Only what the coder can change. A sound file nobody found is not his work, and what
    nobody has checked is not broken. The same ``what`` means the same weak side again.
    ``template``: in the words of this kind of game (craft_words.py). ``drawn``: DEX draws the screen of this game. What the code has to do for it is known by its ids and comes as a
    problem for the repair (hud_step.faults). A missing part of it is nothing the coder could add.
    """
    groups: dict[str, list[dict]] = {}
    for row in broken(rows, "used", "seen"):
        if drawn and row["kind"] in ("hud", "menu") or row["kind"] == "standard":      # its fault is a job already (standard_test.faults)
            continue
        groups.setdefault(row["kind"] if row["state"] == NO else "", []).append(row)
    out = []
    for kind, found in groups.items():
        lines = [f"   - {row['promised'][:220]} [{row['why'] or 'missing'}{'; ' + row['by'] if row['by'] else ''}]"
                 for row in found[:8]]
        out.append({"what": _missing(kind, found), "kind": f"missing {kind}" if kind else "half there",
                    "bad": 2 if kind else 1, "craft": _GROUPS[kind or found[0]["kind"]][3],
                    "fix": ("The template promises this and the game does not have it. Build it for real" if kind else
                            "The template promises this and only a part of it is there. Finish it")
                    + ", so that the player notices it:\n" + "\n".join(lines)})
    for value, key in _low(grades, ("fun",) if drawn else _FIRST):
        subject, grade = craft_words.subject(key, agents.SUBJECTS[key], template), (grades or {})[key]
        if key == "sound" and grade.get("measured"):
            continue            # no sound files: writing code does not help
        out.append({"what": subject["weak"], "bad": 2 if value <= 1 else 1, "craft": key,
                    "fix": f"{subject['title']}: {value} of 5. {grade.get('because') or 'It is weak.'}\n"
                           f"   The one change that helps most: {grade.get('lift') or subject['anchors'][3]}\n"
                           f"   Aim for this: {agents.DRAWN_SCREEN + '.' if drawn and key == 'hud' else subject['anchors'][4]}"})
    return sorted(out, key=lambda item: -item["bad"])


def weak_words(grades: dict | None, problems: Iterable[dict] = (), most: int = 3, *, template: dict | None = None, german: bool = False) -> list[str]:
    """The weakest sides of the game in words, for the owner. Never a number, and nothing a listed problem says already."""
    told = {item.get("craft") for item in problems or ()}
    low = [key for _value, key in _low(grades) if key not in told and not grades[key].get("listed")]
    words = craft_words.subjects(agents.SUBJECTS, template)
    lines = [grades[key].get("say") or words[key]["weak"] for key in low[:most]]
    rest = [words[key]["short"] for key in low[most:]]
    lines += ["Also still weak: " + ", ".join(rest) + "."] if rest else []
    return [craft_words.german(line) for line in lines] if german else lines


# ---------------------------------------------------------------------------
# Two versions of the game
# ---------------------------------------------------------------------------

def _serious(review: dict) -> dict[str, tuple[int, str]]:
    return {agents.same(item): (item["bad"], item["what"]) for item in review.get("problems") or []
            if item.get("bad", 1) >= 2}


def worse(before: dict, after: dict) -> str:
    """Why the new version must not stay, or "". Both are reviews with "rows" and "grades"."""
    if after.get("crashed") and not before.get("crashed"):
        return "it closes by itself"
    if before.get("starts") and not after.get("starts"):
        return "it does not start"
    if before.get("by_ai") and not after.get("by_ai"):
        return "nobody could look at it"
    # A reviewer sees something else each time he looks at the very same pictures. So what only he says has to be
    # very bad, or two more things than before while no grade went up. What was counted is a proof, unless nobody
    # had counted there before.
    looked = before.get("measured")
    after = {**after, "problems": [item for item in after.get("problems") or [] if looked is None or not item.get("by")
                                   or any(place in looked for place in item["by"])]}
    old, now = _serious(before), _serious(after)
    known = {agents.same(item): agents.parts(item) for item in before.get("problems") or []}
    counted = {agents.same(item) for item in after["problems"] if item.get("by")}
    # The same fault in more places than before is a new one: four more parts of the screen are empty now.
    grown = {agents.same(item) for item in after["problems"] if len(agents.parts(item)) > len(known.get(agents.same(item), ()))
             and agents.parts(item) - known.get(agents.same(item), set())}
    new = sorted((-now[key][0], key not in counted, now[key][1]) for key in now if key not in known or key in grown)
    # What this test did not look at has not gone: no test looks at the films, and a remark about one of them must not make up for a new fault.
    places, again = {agents.same(item): item.get("by") or [] for item in before.get("problems") or []}, after.get("measured")
    more = len(new) - sum(again is None or all(place in again for place in places.get(key, ())) for key in set(old) - set(now))
    if new and (new[0][0] <= -3 or more > 0 and not all(seen for _bad, seen, _what in new)
                or more > 1 and not _higher(before, after)):
        return "it has a new problem: " + new[0][2]
    was = {row["id"]: row for row in before.get("rows") or []}
    for row in after.get("rows") or []:
        if row["state"] == NO and was.get(row["id"], {}).get("state") == YES:
            return f"this was there before: {row['name']}"
    lost = doubts(before, after)
    if lost:
        return "nobody could win it any more" if lost[0]["kind"] == "win" else \
            f"this worked before and did not show any more: {lost[0]['promised'][:120]}"
    old = before.get("grades") or {}
    for key, grade in (after.get("grades") or {}).items():
        if key in old and grade["grade"] <= old[key]["grade"] - 2:
            return f"{agents.SUBJECTS[key]['title'].lower()} got much worse"
    side = list((after.get("compared") or {}).values())
    if side.count("worse") > side.count("better"):
        return "next to the version before it looks worse"
    if _gain(before, after) <= -2 and "better" not in side:
        return "more of it got worse than better"
    return ""


def one_opinion(why: str, before: dict, after: dict) -> bool:
    """Is that only what one start, one answer or one look of an AI said? Then it is looked at once more before it costs anything. What a measurement
    found has its own second look (prove_again.py), and what the game wrote down when it fell over is a proof."""
    if not why or after.get("crashed"):
        return False
    if not after.get("starts") or before.get("by_ai") and not after.get("by_ai") or why.endswith("got much worse") or why in _BY_EYE_ALONE:
        return True
    said = [item for item in after.get("problems") or [] if why == "it has a new problem: " + str(item.get("what"))]
    return bool(said) and not any(item.get("by") for item in said)


_BY_EYE_ALONE = ("next to the version before it looks worse", "more of it got worse than better")


def _gain(before: dict, after: dict) -> int:
    """All grades both versions have, added up: how much more the new one gets."""
    old = before.get("grades") or {}
    return sum(grade["grade"] - old[key]["grade"] for key, grade in (after.get("grades") or {}).items() if key in old)


def _higher(before: dict, after: dict) -> bool:
    return _gain(before, after) > 0 or "better" in (after.get("compared") or {}).values()


def lifted(before: dict, after: dict) -> bool:
    """Did the round help: a better grade, or a broken promise or a problem less?"""
    return _higher(before, after) or len(broken(after.get("rows"))) < len(broken(before.get("rows"))) \
        or len(_serious(after)) < len(_serious(before))


# ---------------------------------------------------------------------------
# What the owner reads
# ---------------------------------------------------------------------------

# kind -> (what is said before the names of what is missing, line of the table, its place in the table, subject)
_GROUPS = {
    "map": ("Missing maps", "", 1, "maps"),
    "check": ("Missing", "", 2, "fun"),
    "cast": ("Missing", "The units and things in it", 3, "variety"),
    "win": ("Not in the game", "Winning and losing", 4, "fun"),
    "control": ("Keys that do nothing", "Keys and mouse", 5, "fun"),
    "hud": ("Missing on the screen", "What the screen tells you", 6, "hud"),
    "menu": ("Missing in the menus", "The menus", 7, "hud"),
    "sound": ("Sounds you do not hear", "The sounds", 8, "sound"),
    "music": ("Missing", "Music while you play", 9, "sound"),
    "effect": ("Missing", "Weather and effects", 10, "effects"),
    "life": ("Missing", "Life around you", 11, "life"),
    "first": ("Missing in the first minute", "The first minute", 12, "first_minute"),
    "saving": ("Not in the game", "Your progress is kept", 13, "fun"),
    "level": ("Not right yet", "One level after the other", 14, "maps"),
    "standard": ("Not right yet", "What every game has", 15, "fun"),
}


def _short(text: Any, limit: int = 64) -> str:
    """The front of a line, cut where a thought ends and not in the middle of one."""
    line = re.sub(r"^[A-Z][^:,(]{0,30}: ", "", agents.plain(text, "", 400)).rstrip(" .")      # "Top left: the speed"
    if len(line) <= limit:
        return line
    ends = [match.start() for match in re.finditer(r"[,;:(]|\s-\s|\b(?:and|with|when|while|so that|until|which)\b", line[:limit + 1])]
    if ends and ends[-1] >= 12:
        return line[:ends[-1]].rstrip(" ,;:(-")
    return line[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."


def called(row: dict) -> str:
    """How the owner knows a promise: a detail by its own words, a key with what it does."""
    if row["kind"] == "control":
        does = _short(str(row.get("promised") or "").partition(": ")[2], 40)
        name = agents.plain(row["name"], "", 40)
        return f"{name} ({does[:1].lower() + does[1:]})" if does and name else name
    return _short(row.get("promised") if row["kind"] in ("check", "first") else row["name"])


def _names(rows: list[dict], most: int = 3) -> str:
    names = [name for name in dict.fromkeys(map(called, rows)) if name]
    return "; ".join(names[:most] + [f"{len(names) - most} more"] * (len(names) > most))


def _missing(kind: str, rows: list[dict]) -> str:
    """"Missing on the screen: the speed display." What was tried and failed is told apart from what is not there."""
    if not kind:
        return f"Only half there: {_names(rows)}."
    gone = [row for row in rows if row.get("used") is False]
    failed = [row for row in rows if row.get("used") is not False]
    said = [f"{_GROUPS[kind][0]}: {_names(gone)}."] if gone else []
    if failed:
        said.append(f"{'Keys that do nothing' if kind == 'control' else 'Does not work'}: {_names(failed)}.")
    return " ".join(said)


def _together(rows: list[dict]) -> tuple[str, str]:
    """Several promises as one line: the state and a few plain words."""
    count = {state: sum(row["state"] == state for row in rows) for state in (YES, PARTLY, NO, OPEN)}
    total, reasons = len(rows), {row["why"] for row in rows}
    bad = [row for state in (NO, PARTLY) for row in rows if row["state"] == state]
    if rows[0]["kind"] in ("check", "control") and count[NO]:
        gone, half = [row for row in bad if row["state"] == NO], [row for row in bad if row["state"] == PARTLY]
        return NO if count[NO] == total else PARTLY, _missing(rows[0]["kind"], gone) + (
            f" Not finished: {_names(half, 2)}." if half else "")
    if total == 1 and not rows[0].get("earlier"):
        return rows[0]["state"], rows[0]["why"]
    if count[NO] == total:
        return NO, rows[0]["why"] if len(reasons) == 1 else f"none of the {total}"
    if count[NO] or count[PARTLY]:
        return PARTLY, f"{len(bad)} of {total} missing or not finished: {_names(bad)}"
    if count[YES] == total:
        return YES, "seen in the test before the last change" if any(row.get("earlier") for row in rows) else ""
    if rows[0]["kind"] == "win" and count[YES] and not any(row["state"] == YES and row["id"] != "lose" for row in rows):
        told = _why_not_won(rows)
        return OPEN, "you can lose, but nobody has won it in the test" + (f": {told}" if told else "")
    if rows[0]["kind"] == "win" and count[OPEN] == total and (told := _why_not_won(rows)):
        return OPEN, told
    if rows[0]["kind"] == "standard" and count[YES]:
        return YES, f"{count[YES]} of {total} tried in the test. Not checked: {_names([row for row in rows if row['state'] == OPEN], 4)}"
    if count[YES]:   # nothing failed, and what nobody could see is said as well
        return YES, f"{count[YES]} of {total} details seen, {count[OPEN]} not checked"
    return OPEN, rows[0]["why"] if len(reasons) == 1 and rows[0]["why"] else "the test could not show it"


def _why_not_won(rows: list[dict]) -> str:
    """The one reason why no win was seen, or "" when every map has another one."""
    told = {row["why"] for row in rows if row["id"].startswith("win.") and row["why"]}
    return told.pop() if len(told) == 1 else ""


def asked(rows: list[dict] | None, most: int = 24) -> list[dict]:
    """"What you asked for", one short line each: {"what", "state", "why"}."""
    lines: list[tuple[str, list[dict]]] = []
    for kind, (_start, title, _place, _subject) in sorted(_GROUPS.items(), key=lambda item: item[1][2]):
        found = [row for row in rows or [] if row["kind"] == kind]
        if kind == "map":
            lines += [(f"The map {row['name']}", [row]) for row in found]
        elif kind == "check":
            lines += [(name, [row for row in found if row["name"] == name])
                      for name in dict.fromkeys(row["name"] for row in found)]
        elif found:
            lines.append((title, found))
    out = []
    for name, found in lines[:most]:
        state, why = _together(found)
        why = agents.plain(why, "", 240)
        out.append({"what": agents.plain(name, "One of the things you asked for", 90), "state": state,
                    "why": why[:1].upper() + why[1:]})
    return out
