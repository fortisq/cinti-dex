"""The gate between the talk and the yes: nothing is open, nothing is forgotten, nothing fights with itself.

The owner approves once. So before that DEX looks at the finished template itself: it puts right what it
can put right alone (``repair``), and what only a person can decide becomes one question with a proposal
(``points``), answered with a button or in words (``means``), and carried out here (``settle``). No AI is
needed for any of it, so there is a way on also when the AI fails or the plan is used up. ``studio_chat``
keeps the state and says when; nothing here reads or writes a file.
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterable

import game_kinds
import game_template
import standards
import taken_out
from short_answers import LEAVES_ALL, LEAVES_IT, yes_or_no       # studio_chat takes the first two from here

FULL_ENGINES = ("bevy", "godot")        # with these the whole game can be written, tested and filmed
MOST_FORGOTTEN = 3
ROOM = 8.3                              # what one build holds, in jobs: a game with seven usual features in three places goes in whole
FIRST_CHAPTER = 7.0                     # a first chapter leaves room for what goes wrong, and takes away no more than it has to


# ---------------------------------------------------------------------------
# What DEX puts right by itself
# ---------------------------------------------------------------------------

_KEYS = ((r"move|movement|walk|run", ("W A S D", "Arrow keys")), (r"look|aim|camera", ("Mouse", "Mouse wheel")),
         (r"attack|fire|shoot|select|action|command|use", ("Left click", "Right click")), (r"interact", ("E", "F")), (r"menu|pause", ("Esc",)), (r"jump", ("Space",)))
_SPARE = ("E", "Q", "R", "F", "C", "X", "V", "Tab", "Space", "1", "2", "3")
_COUNT = {1: "one", 2: "two", 3: "three"}
_ONE_PLACE = re.compile(r"(map|level|battlefield|mission|island|world)s\b", re.I)


def _names(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def _refused(said: str) -> str:
    """The parts of the talk in which they say what they do not want."""
    return "\n".join(match[0] for match in standards.NOT.finditer(said.replace("\u2019", "'")))


def _patch(template: dict, patch: dict) -> dict:
    return game_template.apply_patch(template, patch)


def _with_real_keys(t: dict) -> dict:
    controls, taken = [dict(item) for item in t["play"]["controls"]], set()
    for item in controls:
        if item["press"].strip().lower() not in game_template.NO_KEYS:
            taken.add(item["press"].lower())
    changed = False
    for item in controls:
        word = item["press"].strip().lower()
        if word in game_template.NO_KEYS:
            fits = next((keys for words, keys in _KEYS if re.fullmatch(words, word)), ())
            item["press"] = next((key for key in (*fits, *_SPARE) if key.lower() not in taken), "")
            taken.add(item["press"].lower())
            changed = True
    if changed:
        t = _patch(t, {"play": {"controls": [item for item in controls if item["press"]]}})
    keys = set().union(*(_names(item["press"]) for item in t["play"]["controls"]))
    steps = [dict(item) for item in t["play"]["first_steps"]]
    for step in steps:
        if keys and step["press"] and not keys & _names(step["press"]):
            words = set(game_template.key_words(step["do"]))
            step["press"] = next((item["press"] for item in t["play"]["controls"] if words & set(game_template.key_words(item["does"]))), "")
            changed = True
    return _patch(t, {"play": {"first_steps": steps}}) if changed else t


def _with_the_right_maps(t: dict, said: str) -> tuple[dict, list[dict]]:
    """At most as many maps as one build has room for, and every line speaks of as many as there are."""
    maps, rows = t["world"]["maps"], []
    if len(maps) > game_template.MOST_MAPS:
        theirs = [item for item in maps if item["name"].lower() in said.lower()]
        keep = [*theirs, *(item for item in maps if item not in theirs)][:game_template.MOST_MAPS]
        keep = [item for item in maps if item in keep]
        rows.append({"asked": f"{len(maps)} places", "now": f"This version has {_COUNT[len(keep)]}: {', '.join(item['name'] for item in keep[:-1])} and {keep[-1]['name']}."})
        t = _patch(t, {"world": {"maps": keep}})
        maps = t["world"]["maps"]
    if not maps:
        return t, rows
    number = len(maps)
    chooses, another, counts = game_template.map_words(t)

    def right(line: str) -> str:
        if number == 1:
            line = another.sub("next round", line)

        def count(match: re.Match) -> str:
            old = game_template.NUMBERS.get(match[1].lower()) or int(re.sub(r"\D", "", match[1]) or number)
            if old == number:
                return match[0]
            new = _COUNT[number].capitalize() if match[1][0].isupper() else _COUNT[number]
            text = new + match[0][len(match[1]):]
            return _ONE_PLACE.sub(r"\1", text) if number == 1 else text if text.lower().endswith("s") else text + "s"

        return line if game_template.says_number(line, number) else counts.sub(count, line)

    play, trailer = t["play"], t["trailer"]
    menus = [right(line) for line in t["screen"]["menus"] if number > 1 or not chooses.search(line)]
    patch = {"play": {"loop": [right(line) for line in play["loop"]] if number == 1 else play["loop"], "win": right(play["win"]) if number == 1 else play["win"],
                      "lose": right(play["lose"]) if number == 1 else play["lose"]},
             "screen": {"menus": menus}, "limits": {"items": [line if game_template.says_no(line) else right(line) for line in t["limits"]["items"]]},
             "trailer": {"moments": [right(line) for line in trailer["moments"]], "flythrough": right(trailer["flythrough"])},
             "choices": {"items": [item if item["by"] == "you" else {**item, "answer": right(item["answer"])} for item in t["choices"]["items"]]}}
    return _patch(t, patch), rows


def _without_wrong_limits(t: dict, said: str) -> dict:
    """What is in the game is not in "Not in this version", unless they said that they do not want it."""
    refused = set(game_template.key_words(_refused(said)))
    keep = [line for line in t["limits"]["items"] if not game_template.in_the_game(t, line)
            or any(set(words) <= refused for text, words in game_template.left_out(t) if text == line)]
    if keep == t["limits"]["items"]:
        return t
    return _patch(t, {"limits": {"items": keep or ["No playing with other people, neither over the internet nor at one PC"]}})


_MOVES_WITH = re.compile(r"\bw[ ,/]*a[ ,/]*s[ ,/]*d\b|\barrows?\b|\bpfeil|\bleft stick\b", re.I)
_GOES = {"swimming": r"\bswim(s|ming)?\b", "sailing": r"\b(?:sail|row)(s|ing)?\b"}    # how somebody gets about; without water they still have to
_HOW_THEY_GO = {None: "move", "s": "moves"}


def _still_goes(key: str, line: str) -> str:
    """"Swim through the reef" becomes "Move through the reef": who loses the water keeps the way to move."""
    def instead(match: re.Match) -> str:
        word = _HOW_THEY_GO.get(match[1] and match[1].lower(), "moving")
        return word.capitalize() if match[0][0].isupper() else word

    return re.sub(_GOES[key], instead, line, flags=re.I) if key in _GOES else line


def _what_is_left(key: str, line: str) -> str:
    """A line without the parts that promise what nobody can build: "Walk and jump" is "Walk"."""
    parts = [part.strip() for part in re.split(r",|\band\b|\bor\b|\bund\b|\boder\b", line) if part.strip()]
    left = ", ".join(part for part in parts if not standards.breaks(key, part))
    return left[:1].upper() + left[1:]


def _take_out(t: dict, row: dict) -> dict:
    """One promise nobody can keep leaves the template, as long as enough of the game is left."""
    key = row["key"]
    if row["part"] == "menus":
        lines = []
        for line in t["screen"]["menus"]:
            if line == row["line"]:
                head, _, rest = line.partition(":")
                parts = [part for part in re.split(r",\s*", rest) if part and not standards.breaks(key, part)] if rest else []
                line = f"{head}: {', '.join(part.strip() for part in parts)}" if parts else ""
            lines.append(line)
        return _patch(t, {"screen": {"menus": [line for line in lines if line]}})
    if row["part"] == "controls":
        controls = []
        for item in t["play"]["controls"]:
            does = item["does"]
            if does == row["line"]:
                does = _still_goes(key, does)
                does = does if not standards.breaks(key, does) else _what_is_left(key, does) or ("Move" if _MOVES_WITH.search(item["press"]) else "")
            controls += [{**item, "does": does}] if does else []
        if len(controls) < 3 and not any(item["press"].lower() == "esc" for item in controls):
            controls.append({"press": "Esc", "does": "Pauses the game"})
        steps = [{**item, "do": _still_goes(key, item["do"])} for item in t["play"]["first_steps"]]
        steps = [item for item in steps if not standards.breaks(key, item["do"])]
        return _patch(t, {"play": {"controls": controls, "first_steps": steps}}) if len(controls) >= 3 else t
    features = []
    for item in t["features"]["items"]:
        if item["name"] == row["name"]:
            if len(game_template.key_words(item["name"])) < 2 or standards.breaks(key, _still_goes(key, item["name"])):
                continue
            item = {**item, "name": _still_goes(key, item["name"]), "about": _still_goes(key, item["about"]), "done_when": [_still_goes(key, line) for line in item["done_when"]]}
        features.append(item)
    return _patch(t, {"features": {"items": features}}) if len(features) >= 3 else t


def repair(template: dict, said: str = "", offered: Iterable[str] | None = None) -> tuple[dict, list[dict]]:
    """Put right what needs no question: (the template, what the person has to hear about it as {asked, now})."""
    t, rows = game_template.apply_patch(template, {}), []
    engine = t["tech"]["engine"]
    if engine and engine not in FULL_ENGINES:
        name = "Unity" if engine == "unity" else "Unreal" if engine == "unreal" else "another tool"
        t = _patch(t, {"tech": {"engine": "bevy", "engine_why": "Only with it the whole game can be written, played by the test and filmed."}})
        rows.append({"asked": f"Made with {name}", "now": "Made with Bevy, because only there I can write, test and film the whole game."})
    if kind := game_kinds.told(t):
        t = _patch(t, game_kinds.with_defaults(t))
        rows += game_kinds.rows(kind, offered)
    for row in standards.promised(t, offered):
        t = _take_out(t, row)
        rows.append({key: standards.wish(row["key"])[key] for key in ("asked", "now")})
    t = _with_real_keys(t)
    t, more = _with_the_right_maps(t, said)
    t = _without_wrong_limits(t, said)
    if game_template.wrong_view(t, said):
        t = _patch(t, {"tech": {"perspective": "isometric"}, "play": {"camera": "The camera looks down on the game from above at an angle, about 20 metres high, and follows what you do."}})
    return t, list({row["asked"]: row for row in [*rows, *more]}.values())


# ---------------------------------------------------------------------------
# Wishes that got lost
# ---------------------------------------------------------------------------

def _there(template: dict, smaller: Iterable[dict]) -> set[str]:
    parts = {key: value for key, value in template.items() if key in ("idea", "play", "world", "cast", "features", "screen", "look", "sound", "tech")}
    return set(game_template.key_words(json.dumps([parts, [[row["asked"], row["now"]] for row in smaller]], ensure_ascii=False)))


def is_there(wish: str, template: dict, smaller: Iterable[dict] = ()) -> bool:
    """Whether most of what a wish speaks of is somewhere in the game or in the list of what got smaller."""
    words = set(game_template.key_words(wish))
    return not words or len(words & _there(template, smaller)) * 2 > len(words)


def forgotten(check: Any, template: dict, smaller: Iterable[dict] = ()) -> list[str]:
    """What the last reading calls missing and did not put in either: their wishes, in their own words."""
    rows = check.get("wishes") if isinstance(check, dict) else None
    out = []
    for item in rows if isinstance(rows, list) else ():
        asked, found = (str(item.get(key) or "").strip(" .\"'") for key in ("asked", "found")) if isinstance(item, dict) else ("", "")
        if asked and re.match(r"\W*(?:missing|nowhere|not (?:there|in|found))\b", found, re.I) and not is_there(asked, template, smaller):
            out.append(asked[:120])
    return list(dict.fromkeys(out))[:MOST_FORGOTTEN]


# ---------------------------------------------------------------------------
# Does it fit into one build
# ---------------------------------------------------------------------------

_HEAVY = frozenset({"orders", "driving", "flying", "building", "resources", "crafting", "farming", "bag", "money", "gear", "levelling", "quests", "talks", "story",
                    "memory", "companion", "people_day", "hiding", "race", "turns", "board", "cards", "bets", "thinking_opponent", "puzzle_levels", "minds"})


def _size(feature: dict) -> float:
    """One feature in jobs. Four checks are usual; one with a long text and ten of them is two features."""
    return (0.55 if feature["must"] else 0.2) + 0.08 * max(0, len(feature["done_when"]) - 4) + 0.0005 * max(0, len(feature["about"]) - 700)


def weigh(template: dict, unfound: int = 0, offered: Iterable[str] | None = None) -> float:
    """How many jobs this game is, roughly: its first map with all it stands on, every other map, the features, the large
    systems somebody has to write, the models somebody has to look for, and winning, losing and the menus."""
    t = game_template.apply_patch(template, {})
    features, maps = t["features"]["items"], t["world"]["maps"]
    work = standards.stock(t, offered).get("job", [])
    return round(1.6 + 0.4 * max(0, len(maps) - 1) + sum(map(_size, features)) + 0.2 * len(_HEAVY.intersection(work)) + 0.1 * unfound, 2)


def is_too_big(template: dict, unfound: int = 0, offered: Iterable[str] | None = None) -> bool:
    return weigh(template, unfound, offered) > ROOM


def _stems(text: str) -> set[str]:
    """The beginnings of the words, so that "trading" is "trade" and "butterflies" are "butterfly"."""
    return {word[:5] for word in game_template.key_words(text)}


def _worth(t: dict, said: str) -> dict[str, tuple[bool, int]]:
    """For every feature whether the person ever spoke of it, and how much the game is about it."""
    kind, sort = t.get("kind") or {}, standards.kind_of(t)
    goal = _stems(f"{t['idea']['name']} {t['idea']['one_line']} {t['play']['win']} {kind.get('ending') or ''}")
    decided = [words for item in t["choices"]["items"] if item["by"] == "you" and (words := _stems(item["answer"]))]
    told, out = _stems(said), {}
    for item in t["features"]["items"]:
        name, whole = _stems(item["name"]), _stems(f"{item['name']} {item['about']}")
        in_words = len(name & told)
        picked = sum(2 if words & name else 1 if len(words & whole) * 2 > len(words) else 0 for words in decided)
        out[item["name"]] = (bool(in_words or picked), 2 * in_words + picked + 2 * len(name & goal) + 6 * standards.is_at_the_heart(sort, item["name"]))
    return out


def first_chapter(template: dict, said: str = "", unfound: int = 0, offered: Iterable[str] | None = None) -> tuple[dict, list[str]]:
    """(the same game with fewer features, the names of those that come later). It stays a whole game: what DEX thought of
    goes first, what the person asked for last, what the game is about never when anything else is left. Three always stay."""
    t, later = game_template.apply_patch(template, {}), []
    worth = _worth(t, said)
    while weigh(t, unfound, offered) > FIRST_CHAPTER and len(t["features"]["items"]) > 3:
        _index, item = min(enumerate(t["features"]["items"]), key=lambda pair: (pair[1]["must"], *worth[pair[1]["name"]], -pair[0]))
        later.append(item["name"])
        t = _patch(t, {"features": {"items": [other for other in t["features"]["items"] if other is not item]}})
    return t, later


# ---------------------------------------------------------------------------
# What only the person can decide
# ---------------------------------------------------------------------------

def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _quoted(names: list[str]) -> str:
    return _listed([f'"{name}"' for name in names])


def _point(key: str, text: str, ask: str, yes: str, no: str, **data: Any) -> dict:
    return {"key": key, "text": text, "ask": ask, "yes": yes, "no": no, "data": data}


def no_jumping(opening: str, **data: Any) -> dict:
    """The question for a jump and run. The talk asks it at once: everything else hangs on it."""
    return _point("jumping", f"{opening}: nobody can jump in my games yet, and yours is about jumping. I'd build it as a game "
                  "about running and dodging in the same places.", "Shall I do it like that?", "Yes, running and dodging", "No, another kind of game", **data)


def too_much(template: dict, said: str = "", unfound: int = 0, offered: Iterable[str] | None = None, **data: Any) -> dict | None:
    """The question of the first chapter. ``own``: only ideas of DEX itself would have to wait, so nobody has to be asked."""
    if not is_too_big(template, unfound, offered):
        return None
    t = game_template.apply_patch(template, {})
    small, later = first_chapter(t, said, unfound, offered)
    if not later:
        return None
    stays, worth = len(small["features"]["items"]), _worth(t, said)
    names = _quoted(later if len(later) <= 5 else later[:4]) + ("" if len(later) <= 5 else f" and {len(later) - 4} more")
    return _point("size", f"This is more than I can build well in one go. I'd build a complete first chapter now, with the {stays} most important parts. "
                  f"{names} would come after that.", "Shall I start with that first chapter?", "Yes, the first chapter", "No, all of it at once",
                  later=later, own=not any(worth[name][0] for name in later), **data)


def points(template: dict, *, said: str = "", smaller: Iterable[dict] = (), forgotten: Iterable[str] = (), reading: str = "", heroes: Iterable[dict] = (),
           unfound: int = 0, settled: Iterable[str] = (), offered: Iterable[str] | None = None, still: Iterable[dict] = (),
           kept: Iterable[str] = ()) -> list[dict]:
    """The questions that are left, the most important one first: [{key, text, ask, yes, no, data}].

    ``yes`` is DEX's own proposal. ``reading`` says why the last read-through failed, ``heroes`` who has no model,
    [{role, name, got}], ``still`` who is there although DEX said they are out (taken_out.find), ``kept`` whom the person
    wants in the game, and ``settled`` holds the keys that were answered before.
    """
    t, out, settled, still, kept = game_template.apply_patch(template, {}), [], set(settled), list(still), set(kept)
    if reading:
        out.append(_point("reading", f"I could not read everything through one last time. {reading}", "Shall I show you your game now anyway?",
                          "Yes, show me my game", "Read it again first"))
    if "jumping" not in settled and not standards.is_told("jumping", smaller) and standards.is_heart("jumping", t) and not standards.possible("jump", "bevy", offered):
        out.append(no_jumping("One thing before you read it"))
    for hero in heroes:
        key = f"hero:{hero['role']}"            # who it is, whatever a sentence calls them
        if key in settled or f"hero:{hero['name'].lower()}" in settled:
            continue
        name, got = hero["name"], hero.get("got") or ""
        out.append(_point(key, f"I looked for {name} and don't have a model of that. " + (f"The nearest I have is this: {got}." if got else
                          "I have nothing that comes close, so I'd build the game around somebody else from the cast."),
                          "Shall I take that?" if got else "Shall I choose somebody I have?", "Yes, take that" if got else "Yes, you choose", "No, something else",
                          role=hero["role"], name=name, got=got))
    if "size" not in settled and (size := too_much(t, said, unfound, offered)):
        out.append(size)
    lost = [wish for wish in forgotten if f"forgotten:{wish}" not in settled and not is_there(wish, t, smaller)]
    if lost:
        out.append(_point("forgotten", f"{'One wish' if len(lost) == 1 else 'Some wishes'} of yours did not find a place in the game yet: {_quoted(lost)}. I'd leave "
                          f"{'it' if len(lost) == 1 else 'them'} for the next version.", "Is that all right?", "Yes, next version", "No, it has to be in" if len(lost) == 1
                          else "No, they have to be in", wishes=lost))
    for line in t["limits"]["items"]:
        here = [name for name in dict.fromkeys([*game_template.in_the_game(t, line), *(row["name"] for row in still if row["line"] == line and row["part"] != "world")])
                if name not in kept and not taken_out.only_a_use(t, line, name)]
        if here and f"clash:{line}" not in settled:
            out.append(_point(f"clash:{line}", f"Two things do not fit together: this version leaves out {_plain_thing(line)}, but {_quoted(here[:2])} {'is' if len(here) == 1 else 'are'} in the game.",
                              f"Shall I take {'it' if len(here) == 1 else 'them'} out?", "Yes, take it out", "No, keep it", line=line, here=here))
    here = list(dict.fromkeys(row["name"] for row in still if row["where"] != "limits" and row["part"] != "world" and f"still:{row['name']}" not in settled and row["name"] not in kept))
    if here:
        out.append(_point("still", f"I told you that {_quoted(here[:3])} {'is' if len(here) == 1 else 'are'} out, but the plan of your game still has {'it' if len(here) == 1 else 'them'}.",
                          f"Shall I take {'it' if len(here) == 1 else 'them'} out?", "Yes, take it out", "No, keep it", here=here[:3]))
    rest = [line for line in game_template.conflicts(t, said) if not any(line.startswith(f'limits says "{limit}"') for limit in t["limits"]["items"])]
    key = f"rest:{'|'.join(rest)}"
    if rest and key not in settled:
        out.append(_point(key, "Two lines in the plan of your game still do not fit together. I'd go by what is in the list of places and in the list of features, "
                          "because the game is built from those.", "Is that all right?", "Yes, go by that", "Look at it once more", lines=rest))
    return out


def _plain_thing(line: str) -> str:
    """"No hidden things yet. The story shows it." speaks of hidden things."""
    first = re.split(r"[.:;](?=\s|$)", line.strip(), maxsplit=1)[0]
    return re.sub(r"\s+yet$", "", re.sub(r"^\s*(?:no|not|without|kein\w*|ohne)\s+", "", first, flags=re.I), flags=re.I)


def means(text: str, point: dict, you_pick: str = "") -> bool | None:
    """What an answer to a point says: yes, no, or None when it says something else and the AI should hear it."""
    text = text.strip().replace("\u2019", "'")
    if text.lower() in (point["yes"].lower(), you_pick.lower()):
        return True
    if text.lower() == point["no"].lower():
        return False
    meant = yes_or_no(text)
    return True if meant is None and LEAVES_IT.fullmatch(text) else meant


def settle(point: dict, yes: bool, template: dict, said: str = "", unfound: int = 0,
           offered: Iterable[str] | None = None) -> tuple[dict, list[dict], str]:
    """Carry out an answer: (the template, rows for what got smaller, what the AI has to do now or "")."""
    t, data = game_template.apply_patch(template, {}), point["data"]
    kind = point["key"].split(":")[0]
    if kind == "jumping":
        if not yes:
            return t, [], ("They do not want a jump-and-run without jumping. Offer them three quite different games with the same hero and the same places in which "
                           "nobody has to jump, as your one question.")
        row = standards.wish("jumping")
        return t, [{"asked": row["asked"], "now": "One runs and dodges instead, nobody jumps in this version."}], (
            "They agree. Build it around running and dodging in the same places: nobody jumps, and whatever they said about jumping becomes something one runs around, "
            "ducks under or gets away from. Say in one sentence what the player does now, and go on with the talk.") if data.get("early") else ""
    if kind == "hero":
        asked = data["name"].strip('"')
        asked = asked[:1].upper() + asked[1:]
        if not yes:
            return t, [], (f"They do not want the nearest model for {data['name']}. Ask who else could be in that place, and offer three that suit the game and are "
                           "common: people, animals, vehicles or creatures.")
        if data["got"]:
            return t, [{"asked": asked, "now": f"It is played by the nearest model I have: {data['got']}."}], ""
        return t, [{"asked": asked, "now": "I choose somebody else who fits, because there is no model of it."}], (
            f"There is no model of {data['name']} (\"{data['role']}\"), and they leave it to you: choose somebody who suits the game and is common, change the cast and "
            "everything that hangs on it, say who it is in one sentence, and finish.")
    if kind == "size":
        early = "They were asked in the middle of the talk. " if data.get("early") else ""
        if not yes:
            return t, [{"asked": "Everything at once", "now": "It is a lot for one go. What does not get finished is named at the end and can be built after that."}], (
                early + "They want all of it at once. Do not ask about that again, add nothing large any more, and go on with the talk." if early else "")
        for name in data["later"]:              # exactly what the question said, also when the game changed a little meanwhile
            t = _patch(t, {"features": {"items": [item for item in t["features"]["items"] if item["name"] != name]}})
        return t, [{"asked": name, "now": "It comes after this first chapter."} for name in data["later"]], (
            early + f"They agree to a first chapter: {_quoted(data['later'])} come after it. Take everything out of the template that only these need, do not put them back, "
            "and go on with the talk." if early else "")
    if kind == "forgotten":
        if yes:
            return t, [{"asked": wish[:1].upper() + wish[1:], "now": "It is not in this version yet."} for wish in data["wishes"]], ""
        return t, [], f"This has to be in the game: {_quoted(data['wishes'])}. Put it into the template now, into every part it touches, say how it works in one sentence, and finish."
    if kind in ("clash", "still"):
        if not yes:
            return _patch(t, {"limits": {"items": [line for line in t["limits"]["items"] if line != data.get("line")]
                                         or ["No playing with other people, neither over the internet nor at one PC"]}}), [], ""
        t = taken_out.without(t, data["here"])
        gone = {name.lower() for name in data["here"]}
        return _patch(t, {
            "features": {"items": [item for item in t["features"]["items"] if item["name"].lower() not in gone]},
            "cast": {"items": [item for item in t["cast"]["items"] if item["name"].lower() not in gone]},
            "play": {"controls": [item for item in t["play"]["controls"] if item["does"].lower() not in gone]},
            "screen": {"menus": [line for line in t["screen"]["menus"] if line.lower() not in gone], "hud": [line for line in t["screen"]["hud"] if line.lower() not in gone]}}), [], ""
    return t, [], ""
