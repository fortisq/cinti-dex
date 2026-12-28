"""The standard list: what a game needs, what there is of it today, and what nobody may promise.

``game_systems.json`` is the list (docs/GAME_SYSTEMS.md explains it). This module reads it once and
answers for the talk, for the plan of the build and for the test:

    kind_of(template)            -> which of the 14 kinds of games this is (their recipes: game_kinds)
    needed(template)             -> every system this game stands on, the ones it is built on first
    who(system)                  -> who brings it: "there", "call", "shelf", "job", "dex" or "no"
    plan_part(template)          -> what the plan of the build is told about it
    cover(jobs, template)        -> what the plan forgot becomes work of one of its jobs
    limits()                     -> what cannot be built today, for whoever plans or talks
    wishes(text)                 -> which things of that kind somebody wished for, with the nearest there is
    promised(template)           -> where a template promises such a thing after all

What a system on the shelf brings is there from that moment on: a line about water goes silent when
the shelf has the water. Nothing here asks an AI, opens a model or writes a file.
"""

from __future__ import annotations

import functools
import itertools
import re
import time
from typing import Any, Iterable, NamedTuple

import cast_lacks
import config
import game_kinds
import game_saves
import game_template
import table_game
import template_life

LIST = game_kinds.LIST
# A job can write a system in plain game code; these reach into the host program or need a whole library.
_NOT_BY_A_JOB = frozenset({"jump", "water", "rooms", "boarding", "physics_bodies", "same_pc"})


def load() -> dict:
    return game_kinds.book()


@functools.lru_cache(maxsize=1)
def systems() -> dict[str, dict]:
    return {item["id"]: item for item in load()["systems"]}


def shelf(engine: str = "bevy") -> frozenset[str]:
    """The names of the finished systems a new game can take today. Looked up anew every few seconds."""
    try:
        return _shelf(engine, str(config.SYSTEMS_ROOT), int(time.monotonic() // 5))
    except Exception:  # noqa: BLE001 - without the shelf a game is written the long way. Never kept: a look while DEX is still starting made it empty for five seconds
        return frozenset()


@functools.lru_cache(maxsize=8)
def _shelf(engine: str, _root: str, _moment: int) -> frozenset[str]:
    import systems_shelf
    version = ""
    if engine == "bevy":
        from bevy_adapter import DEFAULT_BEVY_VERSION as version
    return frozenset(item["name"] for item in systems_shelf.offer(engine, version))


def _engine(template: dict) -> str:
    return str(((template or {}).get("tech") or {}).get("engine") or "bevy")


# ---------------------------------------------------------------------------
# What kind of game it is
# ---------------------------------------------------------------------------

CLEAR = 6               # points in hud_plan.points: a word that says it alone, or several that point there
_BY_TEST_KIND = {"side": "platform", "race": "race", "board": "puzzle", "story": "story", "builder": "builder"}


def _loud(template: dict) -> str:
    """What a game calls itself: a poker table in one of the maps does not make it a casino."""
    idea = template["idea"]
    return " \n".join([idea["name"], idea["one_line"], *idea["feels_like"], *(item["name"] for item in template["features"]["items"])])


def kind_of(template: dict, screen: str = "") -> str:
    """The one answer for the talk, the plan, the screen and the judge: what the template says it is, or else what it calls itself
    (``words`` of the list), or else the nearest by its words, its view and what the test takes it for. ``screen``: hud_plan.by_words, when known."""
    t = game_template.apply_patch(template, {})
    if told := game_kinds.told(t):
        return told["id"]
    loud, test_kind = _loud(t), t["tech"].get("kind") or ""
    acts = _acts(t)
    if (named := game_kinds.sure(loud)) and not (acts and not game_kinds.has_places(kind(named))):
        return named
    if not screen:
        import hud_plan

        screen = hud_plan.by_words(t)
    found = _of_screen(screen)
    if acts and not game_kinds.has_places(kind(found)) and found != "puzzle":       # somebody sneaks through this casino
        return "battle" if template_life.is_fight(t) else "roleplay"
    if found in ("roleplay", "puzzle") and test_kind in _BY_TEST_KIND:     # the screen's word for "nothing special"
        return _BY_TEST_KIND[test_kind]
    if screen == "adventure" and found == "roleplay" and template_life.is_fight(t):
        return "battle"
    return found


def _acts(t: dict) -> bool:
    """Whether the player goes about, sneaks, drives or shoots by himself. At a table he does not."""
    does = "\n".join([*(item["does"] for item in t["play"]["controls"]), *t["play"]["loop"]])
    return bool(re.search(r"\b(?:walk|run|sneak|crouch|sprint|steer|drive|fly|shoot|aim|attack|hide|climb|dodge|swim)\b", does, re.I))


def _of_screen(screen: str) -> str:
    return next((kind["id"] for kind in load()["kinds"] if screen in kind["screen"]), "roleplay")


def kinds_in_words(text: str) -> list[str]:
    """Every kind somebody's own words clearly speak of, the clearest first."""
    import hud_plan

    points = hud_plan.points(text)
    clear = [_of_screen(screen) for screen in sorted(points, key=lambda name: -points[name]) if points[screen] >= CLEAR]
    return list(dict.fromkeys(filter(None, [game_kinds.sure(text), *clear])))


def kind(name: str) -> dict:
    return game_kinds.get(name)


# ---------------------------------------------------------------------------
# What this game stands on
# ---------------------------------------------------------------------------

# A system that is content and not ground is needed when the game speaks of it, whatever its kind usually has.
_SPOKEN_OF = {
    "driving": r"driv\w+|cars?|trucks?|tanks?|karts?|vehicles?", "flying": r"fl(?:y|ies|ying|ight)|drones?|planes?|helicopters?|wings?|glid\w+",
    "health": r"health|hearts?|wound\w*|heal\w*|damage|hit points?|die[sd]?|surviv\w+|lives",
    "weapons": r"weapons?|shoot\w*|guns?|rifles?|swords?|bows?|arrows?|cannons?|missiles?|rockets?|attack\w*|fight\w*|bombs?",
    "abilities": r"abilit\w+|spells?|magic|powers?|cooldown|special attack|call(?:s|ing)? in",
    "lasting": r"burn\w*|poison\w*|slow(?:s|ed) down|freez\w+|stun\w*", "gear": r"armou?r|equip\w*|helmets?|upgrades?",
    "minds": r"enem\w+|guards?|opponents?|monsters?|hunters?|zombies?|patrol\w*|rivals?|bandits?|wolves|soldiers?",
    "hiding": r"hid(?:e|es|ing)|sneak\w*|stealth\w*|unseen|unnoticed", "companion": r"companions?|pets?|sidekick|comes along|beside you",
    "people_day": r"go(?:es)? home|at night the villagers|daily (?:life|routine)|open(?:s)? (?:the|their|his|her) shops?",
    "round_beats": r"waves?|rounds?", "orders": r"orders?|command\w*|squads?|send (?:them|your)", "breaks": r"explo\w+|destroy\w*|shatter\w*|barrels?",
    "bag": r"bags?|inventory|backpack|carr(?:y|ies|ying)|collect\w*|items?", "money": r"money|coins?|gold|buy\w*|sell\w*|shops?|market|prices?|trade\w*",
    "quests": r"quests?|tasks?|missions?|errands?", "talks": r"talk\w*|conversations?|dialog\w*|speaks?|ask(?:s|ing)? (?:the|a|people)",
    "story": r"stor(?:y|ies)|chapters?|endings?|decisions?|decide", "memory": r"remember\w*|friendships?|reputation|trust",
    "levelling": r"levels? up|experience|skills?|gets? stronger", "crafting": r"craft\w*|cook\w*|recipes?|brew\w*|forge\w*",
    "building": r"build(?:s|ing)? (?:a|an|the|your|houses?|walls?|towers?|bases?)|place(?:s)? (?:buildings?|towers?|walls?)",
    "resources": r"resources?|wood|stone|ore|workers?|mine[sd]?|harvest\w*", "farming": r"farm\w*|crops?|plant(?:s|ing)?|seeds?|harvest\w*",
    "turns": r"turns?\b(?! (?:on|off|left|right|around|into))", "board": r"board|chess|checkers|draughts", "cards": r"cards?|deck",
    "card_hand": r"hands? of cards|cards? in (?:your|the) hand|your cards?", "dice": r"dice|dies? roll", "bets": r"bets?|stakes?|chips|wager\w*",
    "thinking_opponent": r"opponent|against the computer|computer player", "puzzle_levels": r"puzzles?|riddles?", "race": r"rac(?:e|es|ing)|laps?",
    "jump": r"jump\w*|platforms?", "doors": r"doors?|gates?|levers?|switch(?:es)?", "use_things": r"pick\w* (?:\w+ ){0,2}up|levers?|open(?:s|ing)? (?:the |a )?(?:doors?|gates?|chests?|box\w*)|interact\w*",
    "day_night": r"day and night|nights?|dawn|dusk|sunset", "game_speed": r"speed up time|fast[- ]forward|pause time",
    "explain": r"tooltips?|explain\w*", "records": r"best (?:time|result|score)s?|high ?scores?|records?|ranking",
    "own_figure": r"choose your|pick your|your own (?:hero|figure|car|character)", "own_name": r"your name|name your",
    "walker": r"on foot|walk\w*|sneak\w*|run(?:s|ning)?", # Only what happens out there: a village by the sea and a river on a battlefield keep their ground.
    "water": r"sail(?:s|ing|ed)?(?! through (?:the )?(?:air|sky|space))|(?:at|on the|across the|over the|open|high) (?:seas?|ocean)|naval|"
             r"(?:pirate|sailing|cargo|war|battle|cruise)[- ]?ships?|(?:steer|drive|row|captain|own|my|your|a|the)\w* (?:\w+ )?(?:boats?|rafts?|yachts?|submarines?)",  "rooms": r"rooms?|indoors?|dungeons?|crypts?|cellars?",
    "heights": r"hills?|mountains?|stairs|cliffs?|bridges?",
}
# How the text of a job speaks of a piece that no game names by itself.
_IN_A_JOB = {
    "game_flow": r"restart\w*|play again|back to the (?:main )?menu", "numbers": r"in one (?:list|table|place|file)|constants?",
    "levels": r"next (?:map|level|battle|chapter|track)|unlock\w*|opens the next", "turns": r"rules?|legal|allowed moves?|whose turn", "first_steps": r"first steps?|one at a time|new player",
    "safe_colours": r"without red and green|colou?r[- ]?blind", "ways": r"go(?:es)? round|path|way round|around (?:houses|obstacles)", "solid": r"solid|collid\w*|walk through",
    "view_above": r"camera", "view_behind": r"camera", "view_side": r"camera", "walker": r"walk\w*", "place_builder": r"lay(?:s|ed)? out|layout",
}
# Without these a game of that kind is none, also when nobody says the word.
_HEART = {
    "strategy": ("orders", "minds", "weapons", "health"), "battle": ("minds", "weapons", "health"), "platform": ("jump", "walker"), "race": ("driving", "race"),
    "board": ("turns", "board", "thinking_opponent", "view_table"), "cards": ("turns", "cards", "card_hand", "thinking_opponent", "view_table"),
    "casino": ("cards", "card_hand", "bets", "view_table"), "puzzle": ("puzzle_levels",), "story": ("story", "talks"),
    "farm": ("farming", "money", "bag"), "roleplay": ("walker",), "online_world": ("walker",), "builder": ("building", "money", "resources"), "survival": ("health", "minds", "walker"),
}
_VIEWS = {"isometric": "view_above", "top_down": "view_above", "rts": "view_above", "third_person": "view_behind",
          "side_scroller": "view_side", "first_person": "view_eyes"}
_ALL_VIEWS = frozenset({"view_above", "view_behind", "view_side", "view_eyes", "view_table"})


def _texts(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _texts(item)


def every() -> list[str]:
    """What every game has, whatever its kind. What DEX does itself around a game (packing, films) is not in it."""
    return [name for name, item in systems().items() if item["class"] == "universal" and item["form"] != "step"]


def _speaks_of(system: str, game: str) -> bool:
    return bool(re.search(rf"\b(?:{_SPOKEN_OF[system]})\b", game, re.I))


def is_at_the_heart(kind: str, name: str) -> bool:
    """Whether a feature of this name is what a game of that kind is about: the field on a farm, the driving in a race."""
    return any(system in _SPOKEN_OF and _speaks_of(system, name) for system in _HEART.get(kind, ()))


def _game(t: dict) -> str:
    """What the game is about. Not the birds in the background and not how the camera follows."""
    play = {key: value for key, value in t["play"].items() if key != "camera"}
    own = [value for key, value in game_kinds.part(t).items() if key in ("rules", "levels", "prices", "difficulty")]
    return "\n".join(_texts([t["idea"], play, t["world"]["setting"], t["world"]["maps"], *(t[key] for key in ("cast", "features", "screen")), own]))


def needed(template: dict, without: Iterable[str] = ()) -> list[str]:
    """Everything this game stands on, each after what it is built on. For what is in ``without`` nothing else is needed."""
    t = game_template.apply_patch(template, {})
    name, game, both = kind_of(t), _game(t), game_kinds.other(t)
    names = {name, kind(name).get("like", name), "all"}
    steps, heart = set(kind(name)["steps"]), _HEART.get(name, ())
    view = "view_table" if "view_table" in heart else _VIEWS.get(t["tech"]["perspective"], "view_behind" if name == "roleplay" else "view_above")
    wanted = [*every(), *heart, view]
    if {"story", "ending"} & game_kinds.part(t).keys():
        wanted.append("story")
    for key, item in systems().items():
        if item["form"] == "step" or key in _ALL_VIEWS:
            continue
        if not names & set(item["kinds"]):      # of the second kind of a mixed idea it has what is spoken of, and nothing else
            if both and both["id"] in item["kinds"] and key in _SPOKEN_OF and _speaks_of(key, game):
                wanted.append(key)
            continue
        if _speaks_of(key, game) if key in _SPOKEN_OF else item["bundle"] in steps:
            wanted.append(key)
    out: dict[str, None] = {}

    def add(key: str, above: tuple = ()) -> None:
        if key in out or key in above:
            return
        for base in systems()[key]["needs"] if key not in without else ():
            if systems()[base]["form"] != "step" and base not in _ALL_VIEWS:
                add(base, (*above, key))
        out[key] = None

    for key in wanted:
        add(key)
    return list(out)


def who(system: str, engine: str = "bevy", offered: Iterable[str] | None = None) -> str:
    """Who brings a system to a new game today.

    "there": the host does it by itself. "call": it is finished, and the game has to use it. "shelf": it is
    taken from the shelf. "job": the plan gives it to a job. "dex": no part of a game but DEX's own work.
    "no": nobody can, so nobody may promise it.
    """
    item = systems()[system]
    offered = table_game.fitting("", shelf(engine)) if offered is None else offered     # nobody said what kind of game it is
    if item.get("package") and engine == "bevy":                                        # it lies in that package or nowhere
        item = {**item, "state": {**item["state"], engine: "missing"}}
    if system in offered or item.get("package") in offered:
        return "shelf"
    state = item["state"].get(engine, "missing")
    if item["form"] == "package" and state == "ready, must be used":      # it lies on the shelf or nowhere: nothing of it is in the host
        return "job"
    if state == "in every game" or state == "built, not live" and item["form"] != "step":
        return "there"
    if state == "ready, must be used":
        return "call"
    if item["form"] == "step":
        return "no" if item["bundle"] == "later" else "dex"
    if state == "only told":
        return "job"
    return "job" if item["form"] in ("file", "package") and system not in _NOT_BY_A_JOB and engine in ("bevy", "godot") else "no"


def possible(system: str, engine: str = "bevy", offered: Iterable[str] | None = None) -> bool:
    return who(system, engine, offered) != "no"


def stock(template: dict, offered: Iterable[str] | None = None) -> dict[str, list[str]]:
    """The systems of this game by who brings them: {"there": [...], "call": [...], ...}.

    A bag under a shop is no work for anybody when the game never speaks of a bag: such a base is left out.
    """
    t = game_template.apply_patch(template, {})
    engine, out, game, heart = _engine(t), {}, _game(t), _HEART.get(kind_of(t), ())
    offered = table_game.of_the_shelf(t, shelf(engine) if offered is None else offered)
    for system in needed(t, [key for key in systems() if not possible(key, engine, offered)]):
        by = who(system, engine, offered)
        if by != "job" or system not in _SPOKEN_OF or system in heart or _speaks_of(system, game):
            out.setdefault(by, []).append(system)
    return out


# ---------------------------------------------------------------------------
# The plan of the build
# ---------------------------------------------------------------------------

# What a plan likes to count on although it is not there, and what to do instead. cast_lacks.LIMITS has the rest.
_INSTEAD = {
    "save_game": "no saving in the middle of a round and no button for it; the memory keeps what was opened and the best results",
    "same_pc": "the computer plays every other side",
    "gamepad": "mouse and keyboard only", "change_keys": "fixed keys", "own_name": "nobody types a name",
    "own_figure": "one figure that fits, none to choose",
    "view_eyes": "the camera stands close behind the player", "view_table": "a still camera close above the table",
    "card_hand": "the player's cards lie face up on the table before the camera and are clicked there",
    "doors": "what blocks the way sinks or is taken away once it is opened",
}
_ALWAYS_TOLD = ("save_game", "same_pc", "gamepad", "change_keys")
MOST_WORK = 20          # lines in the order to the planner
_FIRST = ("game_flow", "numbers", "first_steps", "walker", "driving", "flying", "camera_look", "place_builder", "solid", "ways", "turns",
          "board", "cards", "view_above", "view_behind", "view_side")


def plan_part(template: dict, offered: Iterable[str] | None = None) -> str:
    """What the plan has to cover, and what it must not count on."""
    offered = table_game.of_the_shelf(template, shelf(_engine(template)) if offered is None else offered)
    names, found, table = systems(), stock(template, offered), table_game.builds(template, offered)
    work = found.get("job", [])[:MOST_WORK]
    lines = [game_kinds.plan_part(template, offered), *([table_game.plan_part(template)] if table else []), "", "WHAT THIS GAME STANDS ON, whatever its template says about it"]
    if found.get("shelf"):
        lines.append(f"Finished, on the shelf, so take them: {', '.join(_taken(found['shelf']))}.")
    if work:
        lines.append('Nobody brings these, so each one belongs to one of your jobs. Say which beside "jobs": "standard": '
                     f'{{"{work[0]}": 1}}, the name and the number of the job. What you leave out goes to the first or the last job.')
        lines += [f"- {name}: {game_kinds.in_its_words(name, names[name]['what'], template)}" for name in work]
    if found.get("call"):
        lines.append("Finished in the host, a job only has to use it: " + "; ".join(
            game_kinds.in_its_words(name, names[name]["name"].lower(), template) for name in found["call"] if not (table and name == "dice")) + ".")
    engine = _engine(template)
    gone = [name for name in _INSTEAD if name in found.get("no", ()) or name in _ALWAYS_TOLD and not possible(name, engine, offered)]
    if table:                           # the package keeps a round that was left
        lines.append("The table keeps a round that was left, and the host the best results: no job writes saving, loading or a menu for it.")
    elif possible("save_game", engine, offered):
        if game_saves.long(kind_of(template)):
            lines.append("DEX saves this whole game by itself and brings all of it back: no job writes saving, loading or a menu for it.")
        else:                           # a battle, a race, a table: one round is short, and nothing of it is kept
            gone.insert(0, "save_game")
    if gone:
        lines.append("Not there yet, so plan it like this: " + "; ".join(_INSTEAD[name] for name in gone) + ".")
    return "\n".join(lines)


def _taken(names: Iterable[str]) -> list[str]:
    """What is taken from the shelf for these systems: one package may be the answer to eight of them."""
    return list(dict.fromkeys(systems()[name].get("package") or name for name in names))


def cover(jobs: list[dict], template: dict, said: Any = None, *, room: int = 3200) -> list[dict]:
    """Every system this game stands on belongs to a job: job["standard"]. ``said`` is what the plan answered,
    {"system": number}. What it forgot is given to the first job when others are built on it, and else to the last.
    What is finished on the shelf and suits the game is taken from there, whether the plan thought of it or not."""
    if not jobs:
        return jobs
    said, found = said if isinstance(said, dict) else {}, stock(template)
    for system in _taken(found.get("shelf", [])):
        if not any(system == line.partition(":")[0].strip() for job in jobs for line in job.get("systems") or []):
            jobs[0].setdefault("systems", []).append(system)
    for job in jobs:
        job["standard"] = []
    forgotten: dict[int, list[str]] = {}
    for system in found.get("job", []):
        number = said.get(system)
        named = next((index for index, job in enumerate(jobs) if system in (line.partition(":")[0].strip() for line in job.get("systems") or [])), None)
        if named is None and isinstance(number, int) and not isinstance(number, bool) and 1 <= number <= len(jobs):
            named = number - 1
        if named is None and (words := _IN_A_JOB.get(system) or _SPOKEN_OF.get(system)):
            named = next((index for index, job in enumerate(jobs) if re.search(rf"\b(?:{words})\b", job["instructions"], re.I)), None)
        if named is None:
            named = 0 if system in _FIRST else len(jobs) - 1
            if system not in _SPOKEN_OF:        # what the game itself speaks of stands in its features already
                forgotten.setdefault(named, []).append(system)
        jobs[named]["standard"].append(system)
    for index, names in forgotten.items():
        text = jobs[index]["instructions"]
        line = "Also part of this job, simple and complete: "
        for name in names:
            first = re.split(r"(?<=[a-z])\. ", game_kinds.in_its_words(name, systems()[name]["what"], template))[0].rstrip(".")
            more = f"{systems()[name]['name'].lower()} ({first[:1].lower()}{first[1:]}); "
            if len(text) + len(line) + len(more) + 2 <= room:
                line += more
        if not line.endswith(": "):
            jobs[index]["instructions"] = f"{text}\n{line.rstrip('; ')}."
    return game_kinds.cover(jobs, template, room=room)


# ---------------------------------------------------------------------------
# What cannot be built
# ---------------------------------------------------------------------------

# Which systems take a line of cast_lacks.LIMITS away, in its order. A line with none stays.
_LIFTED_BY = (("heights",), ("water",), ("rooms",), (), ("jump", "boarding", "heights"))
# What comes instead of such a line once the system is there: for the plan and for the talk.
_INSTEAD_OF_IT = {
    "water": ("There is the open sea, with waves, a shore, boats and things that float (the package ocean), and nothing else that is wet: no river, lake, pond or waterfall. "
              "Nobody swims. A level at sea has no map of the host, whose ground would cover the sea: its job shapes the islands and the sea bed.",
              "the only water is the open sea with its waves, boats and shores (no rivers or lakes), and nobody swims"),
}
# The same for the talk, and what only a talk can promise.
_CANNOT = (
    (("heights",), "the ground is flat (no slopes, stairs or floors above each other)"),
    (("water",), "no water to swim, sail or fish in"),
    (("rooms",), "no rooms with doors and ceilings (a crypt or a ward is one dark open floor with walls around it)"),
    (("jump",), "nobody jumps"),
    (("boarding",), "nobody climbs, rides, gets into a car or sits; a car, a plane or an animal can be the player itself"),
    (("view_eyes",), "the game is not seen through the player's own eyes (from above, from close behind or from the side instead)"),
    (("friends_online", "same_pc"), "nobody plays with or against other people, not over the internet and not at one PC (the computer plays the others)"),
    (("free_talk",), "people in the game say lines that were written before, one cannot talk with them about anything one likes"),
    (("voices",), "nobody speaks aloud, one reads"),
    ((), "a round of a battle, a race or a table game is not saved in the middle, only what was opened and the best results are remembered; "
         "a long game (a farm, a journey, a story, a town) saves itself"),
    ((), "models are taken from a library and never cut open or bent"),
)


def _lifted(by: tuple[str, ...], offered: Iterable[str]) -> bool:
    return bool(by) and all(possible(system, "bevy", offered) for system in by)


def limits(offered: Iterable[str] | None = None) -> list[str]:
    """What nobody may plan today, in the words of the plan."""
    offered = shelf() if offered is None else offered
    return [line for line, by in itertools.zip_longest(cast_lacks.LIMITS, _LIFTED_BY, fillvalue=()) if line and not _lifted(by, offered)] + _instead(offered, 0)


def _instead(offered: Iterable[str], which: int) -> list[str]:
    return [lines[which] for system, lines in _INSTEAD_OF_IT.items() if possible(system, "bevy", offered)]


def cannot(offered: Iterable[str] | None = None) -> str:
    """The same in one sentence for the talk."""
    offered = shelf() if offered is None else offered
    return "; ".join([text for by, text in _CANNOT if not _lifted(by, offered)] + _instead(offered, 1)) + "."


# ---------------------------------------------------------------------------
# Wishes nobody can fill today
# ---------------------------------------------------------------------------

class Wish(NamedTuple):
    key: str
    lifts: tuple[str, ...]      # it can be filled as soon as these are there
    words: str                  # how somebody says it
    asked: str                  # its name in the list of what got smaller; "... is not possible yet" can follow it
    now: str                    # the nearest thing there is today
    firm: str = ""              # how a template promises it: in a feature, a control or a menu


_WHO = (r"(?:friends?|buddy|buddies|mates?|brothers?|sisters?|sons?|daughters?|kids?|wife|husband|girlfriend|boyfriend|dad|mum|mom|family|"
        r"cousins?|colleagues?|classmates?)")
_WER = r"(?:freund\w*|kumpels?|bruder|schwester|sohn|tochter|kindern?|frau|mann|familie|kollegen)"
_DEVICE = (r"(?:i?phones?|smart ?phones?|mobiles?|tablets?|i ?pads?|android|mac(?:book)?s?|nintendo(?: switch)?|switch|x ?box|play ?station|ps ?[45]|"
           r"steam ?deck|linux|chromebooks?|consoles?|browsers?|handy|konsole)")
_OTHERS = "Playing with other people"
_SEVERAL = r"(?:[2-9]|1\d|two|three|four|five|six|eight|ten|several|multiple)"
# "my wife" sits beside the PC; "his sister" and "my old friend the dragon" are in the game.
_MINE = rf"(?:my |our |some |a (?:real )?)?(?:(?!(?:his|her|their|its) )\w+ )?{_WHO}\b(?!'s? \w| (?:the|called|named|who (?:is|was) (?:a|an|the)|from the (?:village|town|castle|past))\b)"
_HERO_IS = r"\b(?:i am|i'm|you are|you're|i play|you play|playing|as|about) an? (?:\w+ ){0,2}"
# "Jump to hyperspace", "a tank jumps the gun" and "jump to the next drone" are no jumping. "Jump to the next roof" is.
_NO_JUMP = (r"(?![- ](?:scares?|out|in\b|into|at|ship|start|cuts?|drives?|gates?|points?|engines?|forward in time|through time|for joy|the (?:gun|queue|shark)|"
            r"to (?!(?:\w+ ){0,3}(?:roofs?|rooftops?|platforms?|ledges?|branch(?:es)?|side|clouds?|stones?|rocks?|islands?|balcon(?:y|ies)|walls?)\b)))")
_JUMP = rf"(?<!hyperspace )(?<!space )(?<!warp )(?<!light )(?<!time )(?<!quantum )\bjump(?:s|ing)?\b{_NO_JUMP}"
WISHES = (
    Wish("online_world", ("online_world",),
         r"\bmmo\w*|\bmassively\b|\bonline (?:world|rpg|game world)s?\b|\b(?:hundreds|thousands|millions|lots|tons) of (?:other |real |online )?players\b|"
         r"\b(?:hunderte|tausende|viele)n? (?:andere |echte )?spielern?\b|\bonline[- ]?welt\b",
         "An online world with many players", "You get the same world for you alone, full of other adventurers the computer plays."),
    Wish("friends", ("friends_online",),
         r"\bmulti[- ]?player\b|\bco[- ]?op(?:erative(?:ly)?)?\b|\bpvp\b|\blan[- ]party\b|\bover the internet\b|"
         r"\b(?:play|played|playing|playable|game|mode|join|joined|fight|race|compete|battle|build|explore|trade)\b[^.!?\n]{0,40}\bonline\b|"
         r"\bonline (?:multi\w*|mode|play\w*|with|against|co|pvp|game|battles?|match\w*|rac\w+)\b|"
         rf"\b(?:play\w*|join\w*|compet\w+|fight|battle|race|team(?:s|ing)? up)\b[^.!?\n]{{0,30}}\b(?:with|against|versus|vs\.?) {_MINE}|"
         rf"\b(?:my|our|the) (?:\w+ )?{_WHO}\b[^.!?\n]{{0,20}}\b(?:can|could|should|to) (?:also |all )?(?:play|join|compete)\b|\b(?:friends|kids|family)\b[^.!?\n]{{0,20}}\b(?:can|could|should) (?:also |all )?(?:play|join|compete)\b|"
         rf"\bmy (?:\w+ )?{_WHO} and (?:i|me)\b|\b(?:for |by )?(?:me and|me (?:against|versus|vs\.?)|i (?:against|versus|vs\.?)|challenge) my (?:\w+ )?{_WHO}\b|\bmy {_WHO}\b[^.!?\n]{{0,15}}\bagainst each other\b|"
         rf"\b(?:1 ?v ?1|2 ?v ?2|one on one|duel\w*|match\w*)\b[^.!?\n]{{0,25}}\b(?:with|against|versus|vs\.?) {_MINE}|"
         r"\b(?:versus|vs\.?|1 ?v ?1|2 ?v ?2|party) (?:mode|game)\b|\b(?:1 ?v ?1|duel|fight|match)\b[^.!?\n]{0,25}\b(?:real|actual) (?:person|people|human|opponents?|players?)\b|\bbattle royale (?:with|for|against) \d+\b|"
         rf"\b(?:game|play\w*) for {_SEVERAL}(?: people| persons| of us)?\b(?! (?:hours?|minutes?|days?|rounds?|euros?|dollars?|year\w*))|\bleader ?board (?:with|against|of|for) (?:other |real |all )?(?:players|people)\b[^.!?\n]{{0,20}}\bworld\b|"
         rf"\b(?:can|could) (?:my |our )?(?:\w+ )?{_WHO} (?:also |all )?(?:play|join)\b|"
         r"\b(?:with|against|between|and) (?:(?:other|real|actual|human|more|several|many|multiple) (?:human |real )?players|(?:other |many |several )?(?:real|actual) (?:people|humans)|"
         r"other people(?! (?:in|from|of|on|at) (?:the|a|an|my|his|her|your|town|village)\b))\b|"
         rf"\b{_SEVERAL}-players?\b|(?:^|[.,;:!?\n]\s*|\b(?:for|with|up to|to|as) ){_SEVERAL} players?\b|\b{_SEVERAL} players? (?:can|could|play\w*|each|together|against|online|game|mode|co|match)\b|"
         r"\breal people\b[^.!?\n]{0,20}\bplay\w*|"
         r"\bplay (?:it )?together\b|\bplayers (?:can |could |should )?(?:trade|fight|meet|chat|team up|compete) (?:with|against) each other\b|"
         rf"\b(?:mit|gegen) (?:meine[nmr]? |einem |einer |anderen )?(?:\w+ )?{_WER}\b[^.!?\n]{{0,20}}\bspielen\b|\bmehrspieler\w*|"
         r"\bonline (?:spielen|zocken)\b|\b(?:gegen|mit) andere[nr]? (?:spieler\w*|leute\w*|menschen)\b|\bzu (?:zweit|dritt|viert) spielen\b|\bzusammen spielen\b",
         _OTHERS, "You play alone, and the computer plays the others.",
         # "Bring the generator online" and "Hotel lobby" are parts of a game for one.
         r"\bmulti[- ]?player\b|\bco[- ]?op\b|\bpvp\b|\b(?:play\w*|join\w*|go|match\w*|fight|battle|race|trade|compete|ranked) online\b|"
         r"\bonline (?:play\w*|mode|multi\w*|match\w*|games?|battles?|co|lobby|rank\w*|leader\w*|with|against|friends?)\b|(?:^|[:,]\s*)(?:online|lobby)\s*(?=$|,)|"
         r"\binvite (?:a |your )?friends?\b|\b(?:game|match|waiting|player|friends?|join(?: the| a)?|open(?: the| a)?|create(?: a)?|host(?: a)?) lobby\b"),
    Wish("same_pc", ("same_pc",),
         r"\bsplit[- ]?screen\b|\bcouch (?:co[- ]?op|play)\b|\bhot[- ]?seat\b|\bat (?:one|the same) (?:pc|computer|screen|keyboard)\b|\bon (?:one|the same) (?:pc|computer|screen|keyboard)\b|"
         r"\ban einem (?:pc|computer|bildschirm)\b", "Playing with two people at one PC", "You play alone, and the computer plays the others.",
         # "Switch between two players of your team" and "Two players: you and the computer" are games for one.
         r"\bsplit[- ]?screen\b|\bhot[- ]?seat\b|\b(?:two|2)[- ]players? (?:mode|games?|match\w*|battles?|co|at|on|with)\b|\b(?:for|as) (?:two|2) players\b|(?:^|[:,]\s*)(?:two|2)[- ]players?\s*(?=$|,)|"
         r"\b(?:second player|player (?:two|2)) (?:joins?|uses?|plays? with|with|moves?|presses|controls|has the)\b"),
    Wish("fishing", ("water",), r"\bfishing\b(?! (?:village|town|hut|port))|\bto fish\b|\bcatch(?:es|ing)? (?:\w+ )?fish\b|\bgo fish\b(?=[^.!?]*\b(?:lake|river|sea|rod)\b)|\bangeln\b",
         "Fishing", "There is no water in this version, so nobody fishes; other things are found and collected on land.",
         r"\bfishing\b|\bcast(?:s|ing)? (?:the |your )?(?:line|rod)\b"),
    Wish("sailing", ("water",),
         r"\bhigh seas\b|\bnaval (?:battles?|war\w*|combat|games?)\b|"
         r"\bsail(?:s|ing|ed)?\b(?! through (?:the )?(?:air|sky|space))|\b(?:pirate|sailing|cargo|war|cruise|battle)[- ]?ships?\b|"
         r"\b(?:steer|drive|row|captain|board|build|own|my|a|the)\b(?: \w+)? (?:boats?|submarines?|rafts?|canoes?|kayaks?|yachts?)\b|\bsubmarines?\b|"
         r"\bsegeln\b|\bsegelschiff\w*|\bu-?boot\w*|\bpiratenschiff\w*",
         "Sailing", "There is no water in this version: it happens on dry land.",
         r"\bsail(?:s|ing)?\b(?! through)|\brow(?:s|ing)? (?:the |your |a )?boat\b"),
    Wish("swimming", ("water", "jump"),      # the movements of people come together
         r"\bswim(?:s|ming)?\b(?! (?:through|in) (?:the )?(?:air|sky|space|light))|\b(?:scuba|deep[- ]sea|snorkel\w*)(?: div\w+)?\b|\bdiv(?:e|es|ing) (?:under|in the sea|in the ocean|for treasure)\b|\bunder ?water\b|\bsurf(?:s|ing)\b(?! the (?:web|net|internet))|"
         rf"\bunder the sea\b|\bin the ocean\b|{_HERO_IS}(?:fish|shark|dolphin|whale|octopus|mermaid|sea turtle|squid)\b|"
         r"\bschwimm\w*|\bunter ?wasser\b|\btauchen\b",
         "Swimming and diving", "Nobody swims or dives in this version: one goes on foot, or steers something.",
         r"\bswim(?:s|ming)?\b(?! (?:through|in) (?:the )?(?:air|sky|space|light))|\bdive(?:s)? (?:under|into the water)\b"),
    Wish("jumping", ("jump",),
         rf"{_JUMP}|\bleap(?:s|ing)?\b (?:from|over|across|between|onto)\b|\bhop(?:s|ping)? (?:from|over|across|between|onto)\b|\bsuper mario\b(?! (?:kart|party))|"
         r"\bplatformers?\b|\bjump[- ]?(?:and|'?n'?|&)[- ]?runs?\b|\bdouble[- ]jump\w*|"
         r"\bhüpf\w*|\bspring(?:en|e|t|st)\b(?! (?:\w+ ){0,3}an(?:[.,!?]|$))",
         "Jumping", "Nobody jumps in this version: one runs and finds the way on flat ground.",
         _JUMP),
    Wish("indoors", ("rooms",),
         r"\bindoors?\b|\binside (?:a|an|the|my|our|your|his|her|their|this|old|abandoned|haunted)(?: \w+){0,2} (?:house|castle|mansion|building|school|hospital|hotel|prison|"
         r"tower|palace|apartment|ship|station|museum|laborator\w+|lab)\b|\broom (?:by|to|after) room\b|\bescape rooms?\b|\bmany rooms\b|\bfrom room to room\b|\bdrinnen\b|\bzimmer für zimmer\b",
         "Going from room to room", "It happens on one open floor with walls around it, without separate rooms and doors."),
    Wish("heights", ("heights", "jump"),
         r"\b(?:rock|mountain|wall)[- ]climb\w*|\bclimb(?:s|ing)?\b(?! (?:the )?(?:ranks?|ladder of|leader ?boards?|league|charts?|rankings?|higher|and dive))|\bup(?:stairs| the stairs)\b|"
         r"\bseveral floors\b|\bmultiple floors\b|\bklettern\b|\bparkour\b",
         "Climbing", "The ground is flat in this version, and nobody climbs.",
         r"\bclimb(?:s|ing)? (?:up |onto |over )?(?:the |a |an )?(?:walls?|ladders?|mountains?|towers?|trees?|rocks?|cliffs?|stairs)\b"),
    Wish("riding", ("boarding",),
         r"\brid(?:e|es|ing) (?:on )?(?:a |an |the |my |your |his |her |their |on |wild |giant |big )*(?:horses?|dragons?|pon(?:y|ies)|dinosaurs?|unicorns?|camels?|wol(?:f|ves)|"
         r"elephants?|animals?|ostrich\w*|griffins?|bears?|broom\w*)\b|\bhorse(?:back)? riding\b|\bon horseback\b|\bmounts\b|\bget (?:in|into|out of) (?:the |a |any |my )?(?:cars?|tanks?|"
         r"vehicles?|trucks?|planes?|helicopters?)\b|\breiten\b|\bon (?:his|her|my|your|a) horse\b|\b(?:cowboys?|cowgirls?|knights?) (?:who |that )?rid(?:e|es|ing)\b|\bsteal(?:s|ing)? (?:a |any |some )cars?\b",
         "Riding or getting in", "Nobody rides or gets in yet: one goes on foot, or is the car or the animal from the start.",
         r"\brid(?:e|es|ing) (?:the |a |your )?(?:horses?|dragons?|pon(?:y|ies)|animals?)\b|\bmount(?:s)? (?:the |a |your )?(?:horse|dragon)\b"),
    Wish("free_talk", ("free_talk",),
         r"\btalk (?:freely|(?:(?:to|with) (?:\w+ ){1,3})?about (?:anything|everything|whatever))\b|\b(?:say|type|ask|tell) (?:them |him |her |people )?(?:anything|whatever|what ?ever) (?:i|you|we|one)?\b|\bchat[- ]?gpt\b|"
         r"\b(?:real|free|open) conversations? with\b|\bai (?:npcs?|characters?|villagers?|people)\b|\b(?:npcs?|characters?|villagers?|people) (?:with|that use|powered by) (?:real )?ai\b|\bfrei (?:reden|sprechen)\b",
         "Talking with people about anything you like", "People answer with many lines that were written for them, not with words made up on the spot."),
    Wish("voices", ("voices",),
         r"\bvoice[- ]?(?:act\w*|overs?)\b|\bspoken (?:dialog\w*|words|lines|text|voices?)\b|\breal voices\b|\b(?:speak|talk)(?:s|ing)? (?:(?:to|with) (?:me|you|each other) )?(?:aloud|out loud)\b|\bnarrat(?:or|ed|ion)\b|\bvertont\w*|\bsprachausgabe\b",
         "Hearing people speak", "What they say stands on the screen as text."),
    Wish("big_world", ("big_world",),
         r"\bopen[- ]world\b|\b(?:huge|endless|infinite|gigantic|giant|massive|enormous) (?:open )?(?:world|map|land)s?\b|\b(?:whole|entire) (?:country|continent|planet|galaxy)\b(?! (?:is|was|has|had|at|hates?|loves?|fears?|believes?|lives?|sleeps?)\b)|\boffene welt\b|\b(?:riesige|endlose) (?:welt|karte)\b",
         "One huge open world", "You get up to three places, each with its own goal."),
    Wish("view_eyes", ("view_eyes",),
         r"\blike (?:call of duty|counter[- ]?strike|overwatch|doom|half[- ]?life|valorant)\b|\bfirst[- ]person\b|\bfps\b(?! (?:counter|limit))|\bego[- ]?(?:shooter|perspektive|sicht)\b|\bthrough (?:my|your|his|her|their|the hero'?s) (?:own )?eyes\b|\baus den augen\b",
         "Seeing through your own eyes", "You see yourself from close behind for now."),
    Wish("hidden_map", ("hidden_map",), r"\bfog of war\b|\bnebel des krieges\b", "Hiding parts of the map", "The whole map is in sight from the start.", r"\bfog of war\b"),
    Wish("real_money", (),              # never, whatever lies on the shelf
         r"\b(?:for|with|against|about|win|earn|pay\w*|bet|stake|um|mit|gegen|gewinn\w*) (?:real|actual|echte[smn]?|richtige[smn]?) (?:money|cash|euros?|dollars?|geld)\b|\breal[- ]money\b|\becht(?:es|em) geld\b|"
         r"\bcash(?:ing)?[- ]?outs?\b|\bpay ?outs? (?:in|to) (?:euros?|dollars?|paypal|bitcoin|a bank|the bank account)\b|\bcrypto\w* (?:casino|bets?|gambling)\b",
         "Playing for real money", "It is all play money: new chips are free, and nothing can be bought or paid out.", r"\breal[- ]money\b|\bcash[- ]?out\b|\b(?:buy|purchase) (?:more )?chips\b(?! (?:from|with your|for your))|\becht(?:es|em) geld\b"),
    Wish("save_game", (),               # a long game does it by itself (wishes), and a game in rounds never will
         r"\bsave (?:anywhere|any ?time|any time|my (?:game|progress)|the game|games?)\b|\bsave ?(?:points?|slots?|states?)\b|\bquick ?save\b|\bspielst[aä]nde?\b|\bspeichern\b",
         "Saving in the middle of a round", "It remembers what you opened and your best results, but not the middle of a round.",
         r"\bsave (?:the |your )?(?:game|and (?:quit|leave|exit))\b|\bload (?:the |a |your )?(?:saved )?game\b|\bsave ?slots?\b"),
    Wish("gamepad", ("gamepad",), r"\bgame ?pads?\b|\bjoy ?sticks?\b|\b(?:xbox |playstation |ps[45] |with (?:a |my |the )?|use (?:a |my )?)controllers?\b",
         "Playing with a controller", "It is played with mouse and keyboard."),
    Wish("other_devices", ("other_devices",),
         rf"\b(?:on|for|to) (?:my |a |an |the |his |her |our |your |their |any )?(?:old |new )?{_DEVICE}\b|\b(?:auf|für|am) (?:meinem |meinen |dem |das |der |einem )?{_DEVICE}\b|"
         r"\b(?:phone|mobile|browser|console) (?:game|version)\b|\bhandy ?spiel\b",
         "Playing on another device", "It runs on a Windows PC, with mouse and keyboard."),
)
_BY_KEY = {wish.key: wish for wish in WISHES}
_OWN_NAMES = frozenset(wish.asked for wish in WISHES)
_TOGETHER = ("online_world", "friends", "same_pc")
NOT = re.compile(r"\b(?:an? |the )?(?:\w+ ){1,2}(?:is|are) (?:not|n't) (?:needed|necessary|important|wanted)\b|\b(?:isn'?t|aren'?t) (?:needed|necessary)\b|"
                 r"\b(?:no|not|without|never|nobody|none|don'?t|dont|doesn'?t|isn'?t|won'?t|can'?t|cannot|hate|instead of|leave out|skip|forget|rather than|"
                 r"kein\w*|ohne|nicht|nie|niemand)\b(?! (?:only|just|nur|alone|wait))[^.,;!?\n]*", re.I)


def wish(key: str) -> dict:
    return _BY_KEY[key]._asdict()


def breaks(key: str, text: str) -> bool:
    """Whether a line of a template promises this one."""
    return bool(re.search(_BY_KEY[key].firm or _BY_KEY[key].words, NOT.sub(" ", text), re.I))


def refused(key: str, text: str) -> bool:
    """Whether somebody says that they do not want it, or no longer."""
    return any(re.search(_BY_KEY[key].words, match[0], re.I) for match in NOT.finditer(str(text or "").replace("\u2019", "'")))


def open_wishes(offered: Iterable[str] | None = None) -> list[Wish]:
    """The rows of the table that nobody can fill today."""
    offered = table_game.fitting("", shelf()) if offered is None else offered
    return [wish for wish in WISHES if not _lifted(wish.lifts, offered)]


def wishes(text: str, offered: Iterable[str] | None = None, *, kind: str = "") -> list[dict]:
    """What somebody wished for that cannot be built today: [{key, asked, now}], in the order of the table.

    A careful search for how people say it. "No multiplayer" is no wish, and a list of what is not wanted neither.
    ``kind`` = which kind of game it is, when that is known; else the text itself may say it.
    """
    text = NOT.sub(" ", str(text or "").replace("\u2019", "'"))
    kind = kind or next(iter(kinds_in_words(text)), "")
    offered, table = table_game.fitting(kind, offered, text), table_game.offers(kind, offered)
    out = [{"key": wish.key, "asked": wish.asked, "now": wish.now} for wish in open_wishes(offered) if re.search(wish.words, text, re.I)]
    if any(row["key"] == "save_game" for row in out) and any(map(game_saves.long, [kind] if kind else kinds_in_words(text)[:1])):
        out = [row for row in out if row["key"] != "save_game"]
    if any(row["key"] == "online_world" for row in out):    # one answer to one wish
        out = [row for row in out if row["key"] not in ("friends", "same_pc")]
    elif any(row["key"] == "same_pc" for row in out):
        out = [row for row in out if row["key"] != "friends"]
    if table:               # two of them can take turns at one PC, and a round that was left goes on
        out = [row for row in out if row["key"] != "friends" or not re.search(_BY_KEY["same_pc"].words, text, re.I)]
        out = [{**row, "asked": table_game.FRIENDS[0], "now": table_game.FRIENDS[1]} if row["key"] == "friends" else row for row in out if row["key"] != "save_game"]
    return out


def is_told(key: str, rows: Iterable[dict]) -> bool:
    """Whether the list of what got smaller speaks of it already, in whatever words."""
    wish = _BY_KEY[key]
    group = _TOGETHER if key in _TOGETHER else (key,)
    names = {_BY_KEY[name].asked.lower() for name in group}
    words = "|".join(_BY_KEY[name].words for name in group)
    return any(row["asked"].lower() in names or re.search(words, row["asked"], re.I) or row["now"] == wish.now for row in rows)


def each_once(rows: list[dict]) -> list[dict]:
    """The list without DEX's own line for a wish the AI wrote down in the person's words: "Jumping" beside "Springen"."""
    out = list(rows)
    for wish in WISHES:
        group = _TOGETHER if wish.key in _TOGETHER else (wish.key,)
        words = "|".join(_BY_KEY[name].words for name in group)
        mine = [row for row in out if row["asked"] == wish.asked]
        if mine and any(row not in mine and row["asked"] not in _OWN_NAMES and re.search(words, row["asked"], re.I) for row in out):
            out = [row for row in out if row not in mine]
    return out


_ALONE = r"\b(?:alone|by yourself|one player|single|for one|offline|computer (?:plays?|steers?|runs?)|(?:played|steered) by the computer|against the computer|other people|allein\w*|computer)\b"


# How a reply speaks of it without its name: "There are no stairs, so your view glides to a room beside the hall."
_WATER = r"\b(?:no|without|dry) (?:\w+ )?(?:water|sea|land)\b|\b(?:kein|ohne) wasser\b|\bwasser gibt es\b"
_SAID_WITH = {
    "heights": r"\b(?:stairs?|upstairs|one floor|flat|slopes?|hills?|climb\w*|treppen?\w*|flach\w*|hügel\w*|kletter\w*)\b", "indoors": r"\b(?:rooms?|doors?|one (?:open )?(?:hall|floor)|räume\w*|raum|zimmer|türen?)\b",
    "swimming": _WATER, "sailing": _WATER, "fishing": _WATER, "voices": r"\b(?:as text|(?:you|they) read|liest|lesen|sprechblase\w*)\b", "view_eyes": r"\b(?:from (?:close )?behind|von hinten|hinter dir)\b",
    "riding": r"\b(?:on foot|zu fuß|rides?|reite\w*|gets? in|einsteig\w*)\b", "save_game": r"\b(?:sav(?:e|es|ing)|speicher\w*)\b"}


def is_said(key: str, text: str) -> bool:
    """Whether a reply speaks of it at all, so that nobody has to say it twice."""
    if key in _TOGETHER:
        return bool(re.search(_ALONE, text, re.I))
    if re.search(_SAID_WITH.get(key, r"(?!)"), text, re.I):
        return True
    words = set(game_template.key_words(_BY_KEY[key].asked)) - {"playing", "going", "people", "seeing", "part"}
    return bool(re.search(_BY_KEY[key].words, text, re.I)) or bool(words & set(game_template.key_words(text)))


def honest(rows: list[dict]) -> str:
    """The sentence DEX adds when the AI did not say it."""
    if len(rows) > 2:
        names = [row["asked"][:1].lower() + row["asked"][1:] for row in rows]
        return f"Not possible yet: {', '.join(names[:-1])} and {names[-1]}. Before you say yes you see what you get instead."
    return " ".join(f"{row['asked']} is {'never part of my games' if row['asked'] == _BY_KEY['real_money'].asked else 'not possible yet'}. {row['now']}" for row in rows)


def promised(template: dict, offered: Iterable[str] | None = None) -> list[dict]:
    """Where a template promises something nobody can build: [{key, part, name, line}].

    Only firm places count: a feature, a control or a menu. A story may speak of the sea.
    """
    t = game_template.apply_patch(template, {})
    places = [("features", item["name"], item["name"]) for item in t["features"]["items"]]
    places += [("controls", item["press"], item["does"]) for item in t["play"]["controls"]]
    places += [("menus", line, line) for line in t["screen"]["menus"]]
    out, offered = [], table_game.of_the_shelf(t, shelf() if offered is None else offered)
    for wish in open_wishes(offered):
        if wish.key == "save_game" and game_saves.long(kind_of(t)):
            continue
        for part, name, line in places if wish.firm else ():
            if re.search(wish.firm, NOT.sub(" ", line), re.I):
                out.append({"key": wish.key, "part": part, "name": name, "line": line})
    return out


def is_heart(key: str, template: dict) -> bool:
    """A wish without which this is another game: then DEX does not decide it alone."""
    return key == "jumping" and kind_of(template) == "platform"
