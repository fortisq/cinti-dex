"""Is a system from the shelf really used, and what does a game write itself although the shelf has it?

systems_shelf puts systems into a game and takes them out of it. That one lies in the project and compiles says nothing: a
game was once told "this was ready from earlier work" while its writer wrote 795 lines of the same by hand. Here everything
is counted in the code and in the running test, nobody is asked:

    called(system, language)      -> its short name for people: "finding the way for people and vehicles"
    facts(engine, root, code, names) -> for each: is it used, and if not, what is missing, in words for the writer
    let_go(...)                   -> the code without the lines that only announce a system nobody calls
    said(log), idle(...)          -> what the systems counted in the running test, and which did nothing there
    own_code(engine, code, ...)   -> files of the game that do by hand what the shelf does, with their lengths
    planner_part, two_ways        -> the plan chooses: a small repair without the shelf, or the exchange. Never both
    exchange_text(job)            -> what the writer is told about an exchange
    order(job), missing, without  -> for the writer's tries (coder.py): what must be used, what has to go
    general(engine, code)         -> files another game could use, though nobody named a system for them
    as_kit(...)                   -> such a file becomes a kit_ file without an AI, when it knows nothing of the game
    lines(...)                    -> how many lines nobody had to write

Nothing here asks an AI or starts a program.
"""

from __future__ import annotations

import collections
import functools
import json
import re
from pathlib import Path
from typing import Any, Iterable, NamedTuple

import systems_shelf
from coder_failures import strip_code

THIN = 3                # a file that stays under its old name has at most a third of its lines
SMALL_LAYER, BIG_LAYER = 60, 250        # but never less than so many, or more
SIGNS = 3               # so many different signs, and a file does the thing itself and not only calls it
WORTH = 60              # lines of code below which nothing is worth a place on the shelf
WORTH_A_JOB = 120       # and below which no AI is asked to move it there
NUMBERS = 10            # so many public numbers, and a file is this game's own list (its places, prices, speeds), not a system
LAYER = "src/game/{}_names.rs"
MOVED, MOVED_LINES = 0.4, 25        # so much of an old file found again in others, and it has only got another name


class Work(NamedTuple):
    """One thing games do again and again."""
    english: str
    german: str
    names: str                      # how a system for it is called on the shelf or in a plan
    signs: tuple[str, ...] = ()     # how hand-written code for it looks, each a different part of the work
    faults: str = ""                # what a player speaks of when it does not work. For the ways see `_held_up`
    about: str = ""                 # how the first line of a file for it speaks


WORK = {
    "ways": Work(
        "finding the way for people and vehicles", "den Weg finden für Leute und Fahrzeuge",
        r"ways?|way_?finding|path(?:s|ing|_?find\w*|_?plan\w*)?|nav(?:igation|_?mesh|_?grid)?|steer(?:ing)?|routes?|routing|movement|crowds?",
        (r"\bBinaryHeap\b|\bcame_from\b|\ba_?star\b|\bopen_set\b|\bdijkstra\b",
         r"\bfn\s+\w*(?:route|find_path|find_way|path_to|way_to|next_waypoint)\w*|\bwaypoints?\b",
         r"\b(?:nearest_open|nearest_free|free_spot|walkable|passable|region_near|is_open|is_blocked|blocked)\s*\(|\bneighbou?rs?\b",
         r"\bfn\s+\w*(?:steer|avoid|separat|squeez|apart|make_room|shove|unstick|sidestep|swerve)\w*",
         r"\bstuck\b|\bheld_up\b|\bHeldUp\b|\bjam(?:med)?\b",
         r"\bfn\s+\w*(?:drive|arrive|walk|roll|move_units|move_towards|follow_path|follow_route)\w*"),
        about=r"\b(?:planning ways|finding (?:the|a|their) way|find(?:s|ing)? (?:its|their) way|where \w+(?: and \w+)? can go|held up|path ?finding|bridges?|crossings?|driving from|going round|make way)\b"),
    "squads": Work(
        "groups that follow orders", "Gruppen, die Befehlen folgen", r"squads?|formations?|orders?|squad_\w+|group_\w+|selection",
        (r"\bfn\s+\w*(?:formation|places|places_for|slots?|squad_middle)\w*", r"\b(?:struct|enum)\s+\w*(?:Squad|Order|Formation|Selected|Selection)\w*",
         r"\bfn\s+\w*(?:select|command|give_order|obey|send_to|attack)\w*", r"\bfn\s+\w*(?:regroup|rally|retreat|fall_back|pull_back)\w*"),
        r"orders?|squads?|groups?|befehle?|gruppen?|trupps?", r"\b(?:select(?:s|ing)?|orders?|commands?|formations?)\b"),
    "capture": Work(
        "places a side can take", "Orte, die eine Seite einnehmen kann", r"(?:place_)?captur\w*|control_points?|hold_\w+|zones?|capture_zones?",
        (r"\bfn\s+\w*captur\w*", r"\b(?:taken|held|contested|owner|control|hold)\b\s*:", r"\b(?:struct|enum)\s+\w*(?:Capture|Outpost|ControlPoint|Flagpole|Zone)s?\b",
         r"\bfn\s+\w*(?:contest|take_over|hold|own|secured)\w*"),
        r"captur\w*|take (?:a|the) place|zones?|einnehm\w*|zonen?", r"\b(?:capture|control|zones?|owner|who holds)\b"),
    "missiles": Work(
        "missiles that find their target", "Raketen, die ihr Ziel finden", r"(?:homing_)?(?:missiles?|rockets?|projectiles?)|ballist\w*",
        (r"\bfn\s+\w*(?:homing|seek|seek_target|lead_target|intercept|bend|turn_to)\w*", r"\b(?:struct|enum)\s+\w*(?:Missile|Rocket|Projectile|Shell)\w*",
         r"\bfn\s+\w*(?:launch|fire_missile|explode|detonate|burst)\w*", r"\b(?:fuse|fuel|warhead|blast_radius)\b"),
        r"missiles?|rockets?|raketen?", r"\b(?:missiles?|rockets?|projectiles?)\b"),
    "flying": Work(
        "flying", "Fliegen", r"fly(?:ing)?|flight|aircraft|(?:air)?planes?|helicopters?|drones?",
        (r"\b(?:lift|thrust|drag|stall)\b\s*[:=]", r"\bfn\s+\w*(?:take_off|land_at|glide|bank|hover|fly|steer)\w*", r"\b(?:struct|enum)\s+\w*(?:Flight|Aircraft|Helicopter|Drone|Plane)\w*",
         r"\b(?:altitude|airspeed|climb_rate|climb|tilt)\b", r"\b(?:pitch|yaw|roll)(?:_rate)?\b"),
        r"fl(?:y|ies|ying)|land(?:s|ing)|flieg\w*|landen", r"\b(?:flight|flying|flies|aircraft|helicopters?|takes? off)\b"),
    "riding": Work(
        "vehicles that carry others", "Fahrzeuge, die andere mitnehmen", r"carriers?|transports?|passengers?|riding|boarding",
        (r"\b(?:struct|enum)\s+\w*(?:Carrier|Passenger|Seat|Transport)s?\b", r"\bfn\s+\w*(?:board|enter|get_in|climb_in|seats?)\w*", r"\bfn\s+\w*(?:step_out|get_out|leave_car|spill|unload|alight)\w*",
         r"\b(?:inside|riding|seats?|passengers?)\s*:"),
        r"carriers?|passengers?|transport\w*", r"\b(?:carriers?|passengers?|ride|rides|get in|get out|on board)\b"),
    "waves": Work(
        "opponents who come in waves", "Gegner, die in Wellen kommen", r"waves?|(?:enemy_|attack_)waves?(?:_spawner)?|spawners?|reinforcements?",
        (r"\b(?:struct|enum)\s+\w*Waves?\b", r"\bfn\s+\w*(?:next_wave|spawn_wave|start_wave|wave_over)\w*", r"\bwave\s*:\s*(?:u|i|f)\d+", r"\b(?:between_waves|wave_timer|left_in_wave)\b"),
        r"waves?|wellen?", r"\b(?:waves? of|in waves|next wave|reinforcements)\b"),
    "bag": Work(
        "a bag for things", "eine Tasche für Gegenstände", r"inventor(?:y|ies)|bags?|backpacks?|items?",
        (r"\b(?:struct|enum)\s+\w*(?:Inventory|Bag|Backpack|ItemStack)\w*", r"\bfn\s+\w*(?:add_item|remove_item|take_item|drop_item|stack)\w*", r"\bslots?\s*:", r"\bfn\s+\w*(?:has_item|count_of|has_room)\w*"),
        r"inventory|bag|items?|tasche|gegenst(?:and|ände)", r"\b(?:inventory|bag|backpack|carries with)\b"),
    "talks": Work(
        "conversations with people", "Gespräche mit Leuten", r"dialog(?:ue)?s?|talks?|conversations?",
        (r"\b(?:struct|enum)\s+\w*(?:Dialog|Conversation|Talk)\w*", r"\bfn\s+\w*(?:next_line|choose_answer|start_talk|speak)\w*", r"\b(?:answers|choices|replies)\s*:", r"\bspeaker\b"),
        r"talk\w*|conversations?|gespräche?", r"\b(?:conversations?|dialogues?|talks? with)\b"),
    "quests": Work(
        "tasks and rewards", "Aufgaben und Belohnungen", r"quests?|tasks?|errands?",
        (r"\b(?:struct|enum)\s+\w*(?:Quest|Objective|Errand)\w*", r"\bfn\s+\w*(?:start_quest|finish_quest|quest_done|advance)\w*", r"\brewards?\b", r"\b(?:objectives?|steps_done)\s*:"),
        r"quests?|tasks?|aufgaben?", r"\b(?:quests?|errands?|rewards?)\b"),
    "money": Work("buying and selling", "Kaufen und Verkaufen", r"money|shops?|trade|trading|market|econom(?:y|ics)",
                  (r"\b(?:struct|enum)\s+\w*(?:Shop|Wallet|Market|Price)\w*", r"\bfn\s+\w*(?:buy|sell|can_afford|pay)\w*", r"\bprices?\s*:", r"\b(?:coins|gold|money)\s*:"),
                  r"shops?|prices?|money|coins?|läden|preise?|geld|münzen", r"\b(?:shops?|buy(?:s|ing)?|sell(?:s|ing)?|prices)\b"),
    "sea": Work("the sea", "das Meer", r"oceans?|sea|water(?:_?(?:surface|waves|level))?|waves_of_water",
                (r"\bfn\s+\w*(?:gerstner|swell|foam|tide|wave_height|water_height|surf)\w*", r"\b(?:struct|enum)\s+\w*(?:Ocean|Sea|Water)(?:Surface|Material|Plugin|Waves?)?\b",
                 r"\b(?:wave_height|wave_length|water_level|sea_level|swell|foam)\b", r"\bfn\s+\w*(?:float|buoy|bob|shore|depth_at)\w*"),
                about=r"\b(?:sea|ocean|open water|waves on the water|surf)\b"),
    "sky": Work("sky and weather", "Himmel und Wetter", r"sky|weather|clouds?|day_?(?:and_?)?night|rain|snow_?fall",
                (r"\b(?:struct|enum)\s+\w*(?:Weather|Sky|Cloud|Rain|Snow|DayTime|TimeOfDay|Daylight)\w*", r"\bfn\s+\w*(?:sunrise|sunset|sun_at|rain|snow_?fall|thunder|lightning|cloud|weather|next_day)\w*",
                 r"\b(?:sun_angle|time_of_day|hour|cloud_cover|wind_speed|raindrops?|snowflakes?)\b", r"\b(?:AmbientLight|DirectionalLight|DistanceFog|Atmosphere)\b"),
                about=r"\b(?:sky|weather|clouds?|rain|snowfall|day and night|sunrise|sunset)\b"),
    "forest": Work("forests and plants", "Wälder und Pflanzen", r"forests?|trees?|plants?|vegetation|grass|meadows?",
                   (r"\b(?:struct|enum)\s+\w*(?:Tree|Forest|Grass|Plant|Bush|Leaf|Leaves)\w*", r"\bfn\s+\w*(?:tree|forest|grass|plant|bush|leaves|branch|sway)\w*",
                    r"\b(?:trunk|branches|leaves|canopy|sway|blades)\b", r"\bfn\s+\w*(?:scatter|sow|grow)\w*"),
                   about=r"\b(?:forests?|trees|plants|grass|bushes|meadow)\b"),
    "cards": Work("playing cards", "Spielkarten", r"cards?|(?:card_)?decks?|card_\w+",
                  (r"\b(?:struct|enum)\s+\w*(?:Card|Deck|Suit|Pile)s?\b", r"\bfn\s+\w*(?:shuffle|deal|draw_card|discard)\w*", r"\bfn\s+\w*(?:flip|turn_over|fan|lay|slot_place)\w*", r"\b(?:face_up|discard_pile|draw_pile|suit)\b"),
                  about=r"\b(?:playing cards|the \w+ cards|cards on the table|shuffle|dealing|deck of cards)\b"),
    "card_bot": Work("a computer player for card games", "ein Computergegner für Kartenspiele", r"hidden_card_bot|card_(?:bot|player|opponent)",
                     (r"\b(?:struct|enum)\s+\w*(?:Bot|Opponent|Brain|Guess|Belief)\w*", r"\bfn\s+\w*(?:choose_card|pick_card|decide|best_card|guess|bluff)\w*", r"\b(?:believes?|suspects?|knows|seen_cards|remembers)\b",
                      r"\bfn\s+\w*(?:score_move|worth|likely|chance_of)\w*"),
                     about=r"\b(?:computer (?:player|opponent)s?|what \w+(?: and \w+)? (?:may know|knows?|decides?)|opponents? decide)\b"),
    "hands": Work("hands that reach for things", "Hände, die nach Dingen greifen", r"reaching_hands|hands?",
                  (r"\bfn\s+\w*(?:reach|grab|grasp|rest_hands?|hand_to)\w*", r"\b(?:struct|enum)\s+\w*(?:Hand|Arm|Reach|Grip)s?\b", r"\b(?:elbow|wrist|shoulder|upper_arm|forearm)\b", r"\bfn\s+\w*(?:two_bone|ik|bend_arm|solve_arm)\w*"),
                  about=r"\b(?:the hands? of|hands that|arms? reach)\b"),
    "turns": Work("whose turn it is", "wer an der Reihe ist", r"turns?|turn_order",
                  (r"\b(?:struct|enum)\s+\w*(?:Turn|TurnOrder|Seat)s?\b", r"\bfn\s+\w*(?:next_turn|end_turn|next_player|whose_turn|pass_turn|next_seat)\w*", r"\b(?:current_player|active_player|turn)\s*:", r"\b(?:round_over|moves_left|may_move)\b"),
                  about=r"\b(?:whose turn|turns of|turn order|takes? turns)\b"),
    "driving": Work("driving", "Fahren", r"driving|cars?|(?:car|vehicle)_(?:physics|handling|driving)",
                    (r"\b(?:throttle|brake|handbrake|steering_angle|wheel_base|gear)\b", r"\bfn\s+\w*(?:accelerate|brake|drift|skid|shift_gear|turn_wheels|suspension)\w*",
                     r"\b(?:struct|enum)\s+\w*(?:Car|Wheel|Engine|Gearbox|Vehicle)s?\b", r"\b(?:grip|traction|rpm|suspension|slip)\b"),
                    about=r"\b(?:the car|cars|driving a|steering wheel|engine and brakes)\b"),
}


# ---------------------------------------------------------------------------
# Names for people
# ---------------------------------------------------------------------------

# A camera path is no way for people, and a menu order no order: what such a name begins with says that it is something else.
_ELSEWHERE = re.compile(r"(?:camera|light|sound|music|menu|radio|hud|ui|text|film|picture|screen|button)_")


def work_of(name: str) -> str | None:
    """The thing of `WORK` a system does, by its name. The last word of a name says what it is: a water tank is no water."""
    name = name.removeprefix("kit_")
    if name in WORK:
        return name
    return next((key for key, work in WORK.items() if re.fullmatch(rf"(?:{work.names})", name)), None) or (
        None if _ELSEWHERE.match(name) else next((key for key, work in WORK.items() if re.search(rf"_(?:{work.names})$", name)), None))


def called(item: dict | str, language: str = "en") -> str:
    """The short name of a system for whoever is no programmer. A package brings its own; for older ones it is known here, and
    otherwise it is its name in plain letters (`told` does not say such a one, see `nameless`)."""
    item = {"name": item} if isinstance(item, str) else item
    own = item.get("called") if isinstance(item.get("called"), dict) else {}
    if own.get(language):
        return str(own[language])
    work = WORK.get(work_of(str(item.get("name") or "")) or "")
    if work:
        return work.german if language == "de" else work.english
    plain = str(item.get("name") or "").replace("_", " ").strip()
    return str(own.get("en") or plain) if language != "de" else f"„{own.get('en') or plain}“"


def nameless(item: dict | str) -> bool:
    """Nobody has given it a name for people, and what it is called in the code says nothing to them: "frames", "thrift"."""
    item = {"name": item} if isinstance(item, str) else item
    own = item.get("called") if isinstance(item.get("called"), dict) else {}
    return not own.get("en") and not work_of(str(item.get("name") or ""))


# ---------------------------------------------------------------------------
# Is it used?
# ---------------------------------------------------------------------------

_USE = re.compile(r"\b(pub(?:\s*\([^)]*\))?\s+)?use\s+([^;]+);")
_EXTERN = re.compile(r"\b(pub(?:\s*\([^)]*\))?\s+)?extern\s+crate\s+(\w+)(?:\s+as\s+(\w+))?\s*;")
_PUB = re.compile(r"\bpub\s+(?:const\s+|async\s+|unsafe\s+)*(?:fn|struct|enum|trait|type|const|static)\s+(\w+)")
_NUMBER = re.compile(r"(?m)^\s*pub(?:\s*\([^)]*\))?\s+(?:const|static)\s+\w+\s*:")
_OUTWARD = ("crate", "super", "self", "game")


class Offer(NamedTuple):
    """What a package or a kit_ file has for the code of a game."""
    plugins: frozenset[str]
    names: frozenset[str]
    cores: frozenset[str] = frozenset()     # crates inside it that work without its plugin: `dex_ways::ways_core`


class Taken(NamedTuple):
    """What the code of a game writes down of a package or kit_ file, outside of its `use` lines."""
    paths: frozenset[tuple[str, ...]]       # ("Ways",), ("ways_core", "Kind")

    @property
    def names(self) -> set[str]:
        return {word for path in self.paths for word in path}


@functools.lru_cache(maxsize=1024)
def _bare(text: str) -> str:
    return strip_code("bevy", text)


def _outside(code: str) -> str:
    """The text with everything between braces left out: what a file has at its top."""
    out, depth, last = [], 0, 0
    for brace in re.finditer(r"[{}]", code):
        if not depth:
            out.append(code[last:brace.start()])
        depth, last = max(0, depth + (1 if brace[0] == "{" else -1)), brace.end()
    return " ".join([*out, code[last:] if not depth else ""])


def _offered(texts: Iterable[str]) -> Offer:
    """Only what one can name from outside counts: `WaysPlugin::square` is a function of the plugin and nothing a game does with the ways."""
    plugins, names, cores = set(), set(), set()
    for text in texts:
        code = _bare(text)
        plugins |= set(re.findall(r"\bimpl(?:<[^>]*>)?\s+Plugin\s+for\s+(\w+)", code)) | (
            {"plugin"} if re.search(r"\bpub\s+fn\s+plugin\s*\(", code) else set())
        names |= set(_PUB.findall(_outside(code)))
        for public, line in _USE.findall(code):
            for steps, name in _tree(line) if public else ():
                names |= {name} - {"*"}
                if len(steps) == 1 and steps[0] not in _OUTWARD:
                    cores.add(name)
    return Offer(frozenset(plugins), frozenset(names - plugins - cores), frozenset(cores))


def _package(root: Path, name: str) -> tuple[str, Path] | None:
    """The crate a package gives the game, and its folder."""
    crate = next((crate for crate, package in systems_shelf._crates(root).items() if package == name), None)
    if not crate:
        return None
    try:
        sheet = json.loads((root / systems_shelf.PACKAGES / name / "dex-system.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return crate, root / systems_shelf.PACKAGES / name / (sheet.get("crate_path") or ".")


def _parts(text: str) -> list[str]:
    """Split at the commas that stand in no bracket."""
    out, depth, last = [], 0, 0
    for sign in re.finditer(r"[,(){}\[\]]", text):
        if sign[0] == ",":
            if not depth:
                out.append(text[last:sign.start()])
                last = sign.end()
        else:
            depth += 1 if sign[0] in "({[" else -1
    return [part for part in (*out, text[last:]) if part.strip()]


def _tree(text: str, before: tuple[str, ...] = ()) -> list[tuple[tuple[str, ...], str]]:
    """A `use` line, taken apart: `a::{b as c, d::{self, *}}` is [(("a", "b"), "c"), (("a", "d"), "d"), (("a", "d", "*"), "*")]."""
    out = []
    for part in _parts(text):
        head, brace, inner = part.partition("{")
        steps = tuple(step for step in re.split(r"\s*::\s*", head.strip()) if step)
        if brace:
            out += _tree(inner.rpartition("}")[0], (*before, *steps))
        elif steps and (last := re.fullmatch(r"(\w+|\*)(?:\s+as\s+(\w+))?", steps[-1])):
            whole = (*before, *steps[:-1]) if last[1] == "self" and (before or steps[:-1]) else (*before, *steps[:-1], last[1])
            out.append((whole, last[2] or whole[-1]))
    return out


def _lives(code: dict[str, str]) -> dict[str, str]:
    """The game without its tests and without functions nobody calls (stripped code in, stripped code out): what stands only there
    does nothing for the player."""
    out = {}
    for path, text in code.items():
        while (test := re.search(r"#\s*\[\s*(?:cfg\s*\(\s*test\s*\)|test)\s*\]", text)):
            opens, ends = text.find("{", test.end()), text.find(";", test.end())
            end = ends + 1 if ends >= 0 and (opens < 0 or ends < opens) else systems_shelf._closing(text, opens) if opens >= 0 else len(text)
            text = text[:test.start()] + text[end:]
        out[path] = text
    for _again in range(3):
        words = collections.Counter(re.findall(r"\w+", " ".join(out.values())))
        found = False
        for path, text in out.items():
            depth, last, cut = 0, 0, []
            for item in re.finditer(r"[{}]|((?:#\s*\[[^\]]*\]\s*)*)(\bpub(?:\s*\([^)]*\))?\s+)?\bfn\s+(\w+)", text):
                if item[0] in ("{", "}"):
                    depth += 1 if item[0] == "{" else -1
                elif not depth and words[item[3]] == 1 and item[3] not in ("main", "plugin") and item.start() >= last \
                        and (not item[2] or "dead_code" in item[1]) and (opens := text.find("{", item.end())) >= 0:
                    last = systems_shelf._closing(text, opens)
                    cut.append((item.start(), last))
            for start, end in reversed(cut):
                text, found = text[:start] + text[end:], True
            out[path] = text
        if not found:
            break
    return out


def _taken(bare: dict[str, str], start: str, offer: Offer | None = None, *, but: str = "") -> dict[str, Taken]:
    """What each file of the game writes down of `start` (a crate, or `kit_x`), under whatever name: `use dex_ways as w`, names that a
    shared file hands on, all of them by `*`. ``offer``: its names, for the files that brought in everything."""
    files = {path: text for path, text in bare.items() if path != but}
    homes = {"game" if path == "src/game.rs" else Path(path).stem: path for path in files}
    top = homes.get("game", "")
    lines = {path: [(bool(public), *each) for public, line in _USE.findall(text) for each in _tree(line)]
             + [(bool(public), (crate,), name or crate) for public, crate, name in _EXTERN.findall(text)] for path, text in files.items()}
    have: dict[str, dict[str, tuple[str, ...]]] = {path: {} for path in files}
    gives: dict[str, dict[str, tuple[str, ...]]] = {path: {} for path in files}
    all_have, all_give = set(), set()
    for _again in range(4):         # a shared file may take it from another shared one
        for path, rows in lines.items():
            for public, whole, name in rows:
                steps = list(whole)
                while steps and steps[0] in _OUTWARD:
                    steps.pop(0)
                if not steps:
                    continue
                first, there = steps[0], homes.get(steps[0], "")
                news: dict[str, tuple[str, ...]] = {}
                everything = False
                if first == start:
                    everything, news = steps[-1] == "*", {} if steps[-1] == "*" else {name: tuple(steps[1:])}
                elif first == "*":
                    if len(whole) > 1 and path != top:      # `use super::*`: what game.rs has
                        news, everything = dict(have.get(top, {})), top in all_have
                elif there and there != path and len(steps) > 1:
                    if steps[1] == "*":
                        news, everything = dict(gives[there]), there in all_give
                    elif steps[1] in gives[there]:
                        news = {name: (*gives[there][steps[1]], *steps[2:])}
                    elif there in all_give and offer and steps[1] in offer.names | offer.plugins | offer.cores:
                        news = {name: tuple(steps[1:])}
                elif first in have[path] or len(whole) > len(steps) and first in have.get(top, {}):
                    news = {name: (*(have[path].get(first) or have.get(top, {}).get(first) or ()), *steps[1:])}
                everything = everything or any(value and value[-1] == "*" for value in news.values())
                news = {key: value for key, value in news.items() if not value or value[-1] != "*"}
                have[path].update(news)
                all_have |= {path} if everything else set()
                if public:
                    gives[path].update(news)
                    all_give |= {path} if everything else set()
    out = {}
    for path, text in files.items():
        body = _EXTERN.sub(";", _USE.sub(";", text))
        words = set(re.findall(r"(?<!\w\.)\b\w+", body))
        found = {tuple(re.findall(r"\w+", rest)) for rest in re.findall(rf"\b{re.escape(start)}\b((?:\s*::\s*\w+)+)", body)}
        for name, value in have[path].items():
            if value and name in words:
                found.add(value)
            elif not value and name != start and name in words:
                found |= {tuple(re.findall(r"\w+", rest)) for rest in re.findall(rf"\b{re.escape(name)}\b((?:\s*::\s*\w+)+)", body)}
        for stem, other in homes.items():
            if gives[other] and stem in words:
                found |= {gives[other][each] for each in re.findall(rf"\b{stem}\s*::\s*(\w+)", body) if gives[other].get(each)}
        if path in all_have and offer:
            own = set(re.findall(r"\b(?:fn|struct|enum|trait|type|const|static)\s+(\w+)", text))
            found |= {(name,) for name in (offer.names | offer.plugins | offer.cores) - own - {"plugin"} if name in words}
        out[path] = Taken(frozenset(each for each in found if each))
    return out


def _touched(bare: dict[str, str], start: str, offer: Offer, *, but: str = "") -> Taken:
    """The same for the whole game."""
    return Taken(frozenset(path for taken in _taken(bare, start, offer, but=but).values() for path in taken.paths))


def facts(engine: str, root: Path, code: dict[str, str], names: Iterable[str]) -> dict[str, dict]:
    """{name: {"there", "used", "missing", "mentioned"}} for systems that are in the project. ``mentioned``: the code would not build without it."""
    out = {}
    for name in dict.fromkeys(names):
        path = systems_shelf.path_of(engine, name)
        package = _package(root, name) if engine == "bevy" else None
        if package:
            out[name] = _package_facts(package, code, name)
        elif path in code:
            out[name] = _kit_facts(engine, code, name, path)
        else:
            out[name] = {"there": False, "used": False, "mentioned": False, "missing": ""}
    return out


def _package_facts(package: tuple[str, Path], code: dict[str, str], name: str) -> dict:
    crate, folder = package
    offer = _offered(path.read_text(encoding="utf-8", errors="replace") for path in sorted((folder / "src").rglob("*.rs")))
    bare = {path: _bare(text) for path, text in code.items()}
    taken = _touched(_lives(bare), crate, offer)
    touched = taken.names
    core_only = bool(taken.paths) and all(path[0] in offer.cores for path in taken.paths)      # its rules, without its plugin
    entry = not offer.plugins or bool(touched & offer.plugins) or core_only
    called_ones = sorted({word for path in taken.paths for word in path[path[0] in offer.cores:]} if core_only else touched & offer.names)
    missing = []
    if not touched:
        missing.append(f"The package `{crate}` is in the project, finished and tested, and no line of the game uses it")
    else:
        if not entry:
            missing.append(f"the plugin of `{crate}` ({', '.join(sorted(offer.plugins - {'plugin'})) or 'plugin'}) is not added to the app, so nothing of it runs")
        if not called_ones and offer.names:
            missing.append(f"`{crate}` is added, but the game never gives it anything to do: none of its types and functions is called")
    return {"there": True, "used": not missing, "mentioned": any(re.search(rf"\b{re.escape(crate)}\b", text) for text in bare.values()),
            "missing": "; ".join(missing), "calls": called_ones[:12]}


def _kit_facts(engine: str, code: dict[str, str], name: str, path: str) -> dict:
    module = f"kit_{name}"
    if engine != "bevy":
        users = [other for other, text in code.items() if other != path and re.search(rf"\b{module}\.gd\b", text)]
        return {"there": True, "used": bool(users), "mentioned": bool(users), "calls": [],
                "missing": "" if users else f"{path} is in the project, finished and tested, and no script loads it"}
    bare = {other: _bare(text) for other, text in code.items()}
    declared = any(re.search(rf"\bmod\s+{module}\s*;", text) for text in bare.values())
    offer = _offered([code[path]])
    touched = _touched(_lives(bare), module, offer, but=path).names
    missing = []
    if not declared:
        missing.append(f"{path} is in the project, finished and tested, but src/game.rs has no `mod {module};`")
    elif not touched:
        missing.append(f"{path} is declared, but no other file uses anything from it")
    elif "plugin" in offer.plugins and "plugin" not in touched:
        missing.append(f"`{module}::plugin` is not added to the app, so nothing of it runs")
    return {"there": True, "used": not missing, "mentioned": declared or bool(touched), "missing": "; ".join(missing), "calls": sorted(touched)[:12]}


def let_go(engine: str, root: Path, code: dict[str, str], name: str) -> dict[str, str] | None:
    """The code without the lines that only announce a system nobody calls: its `mod`, its `use` and its plugin. None when
    more than that hangs on it; then it stays, and nobody claims it. A compile has the last word."""
    package = _package(root, name) if engine == "bevy" else None
    own = systems_shelf.path_of(engine, name)
    word = package[0] if package else f"kit_{name}"
    if engine != "bevy" or not (package or own in code):
        return None
    offer = _offered([path.read_text(encoding="utf-8", errors="replace") for path in sorted((package[1] / "src").rglob("*.rs"))] if package else [code[own]])
    out = {path: text for path, text in code.items() if package or path != own}
    for path, text in out.items():
        if not re.search(rf"\b{word}\b", _bare(text)):
            continue
        brought, aliases = set(), {word}
        for _public, line in _USE.findall(_bare(text)):
            for steps, each in _tree(line):
                steps = steps[next((at for at, step in enumerate(steps) if step not in _OUTWARD), len(steps)):]
                if steps[:1] == (word,):
                    (brought if len(steps) > 1 else aliases).add(each)
                    offer = offer._replace(plugins=offer.plugins | {each}) if steps[-1] in offer.plugins else offer
        aliases |= {each or crate for _public, crate, each in _EXTERN.findall(_bare(text)) if crate == word}
        text = re.sub(rf"(?m)^[ \t]*(?:pub(?:\([^)]*\))?\s+)?use\s+(?:super::|crate::game::|::)?{word}\b[^;]*;[ \t]*\n", "", text)
        text = re.sub(rf"(?m)^[ \t]*(?:pub\s+)?(?:mod\s+{word}|extern\s+crate\s+{word}\b[^;]*)\s*;[^\n]*\n", "", text)
        all_of_it = "*" in brought
        plugin = re.compile(rf"\s*(?:&?\s*(?:super\s*::\s*|crate\s*::\s*(?:game\s*::\s*)?|::\s*)?(?:{'|'.join(map(re.escape, aliases))})\s*::\s*(?:{'|'.join(map(re.escape, offer.plugins)) or 'plugin'})"
                            + rf"|(?:{'|'.join(map(re.escape, (offer.plugins if all_of_it else offer.plugins & brought) - {'plugin'})) or chr(92) + 'b' + chr(92) + 'B'}))\b")
        text = _without_plugin(text, plugin)
        bare = _bare(text)
        if any(re.search(rf"\b{re.escape(each)}\b", bare) for each in (aliases | brought) - {"*"}) or all_of_it and any(
                re.search(rf"\b{re.escape(each)}\b", bare) for each in offer.plugins - {"plugin"}):
            return None
        out[path] = text
    return out


def _without_plugin(text: str, plugin: re.Pattern) -> str:
    """`add_plugins` without this one, however it is made: `WaysPlugin::square(160.0).height(ground)` too, alone or in a list."""
    at = 0
    while (call := re.compile(r"\.\s*add_plugins\s*\(").search(text, at)):
        at = call.end()
        end = _bracket(text, call.end() - 1)
        inner = text[call.end():end - 1]
        listed = re.fullmatch(r"(\s*\()(.*)(\)\s*,?\s*)", inner, re.S)
        if listed and _bracket(inner, len(listed[1]) - 1) != len(listed[1]) + len(listed[2]) + 1:
            listed = None
        parts = _parts(listed[2]) if listed else [inner]
        left = [part for part in parts if not plugin.match(part)]
        if len(left) == len(parts):
            continue
        if left:
            tail = re.search(r"\s*$", listed[2])[0]
            comma = "," if listed[2].rstrip().endswith(",") else ""
            text = text[:call.end()] + listed[1] + ",".join(left).rstrip() + comma + tail + listed[3] + text[end - 1:]
            continue
        line = re.compile(r"(?m)^[ \t]*\w+\s*$").search(text, text.rfind("\n", 0, call.start()) + 1, call.start())
        rest = re.compile(r"\s*;[ \t]*\n?").match(text, end)
        if line and rest:           # `app.add_plugins(X);` stood alone
            text = text[:line.start()] + text[rest.end():]
        else:
            text = text[:len(text[:call.start()].rstrip())] + text[end:]
        at = min(at, call.start())
    return text


def _bracket(text: str, start: int) -> int:
    """The place after the round bracket that closes the one at `start`."""
    depth = 0
    for sign in re.compile(r"[()]").finditer(text, start):
        depth += 1 if sign[0] == "(" else -1
        if not depth:
            return sign.end()
    return len(text)


# What a system counted while the game ran. A package writes such a line into the log during a test:
#     DEX_USED ways movers=14 sent=9 arrived=7
_SAID = re.compile(r"\bDEX_USED\s+([a-z][a-z0-9_]*)((?:\s+[a-z_]+=\d+)+)")


def said(log: str | Path) -> dict[str, dict[str, int]]:
    """The last such line of each system, from the log of a game that was tested."""
    if isinstance(log, Path):
        try:
            log = log.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return {}
    return {name: {key: int(value) for key, value in re.findall(r"([a-z_]+)=(\d+)", rest)} for name, rest in _SAID.findall(log)}


def counting(engine: str, root: Path, names: Iterable[str]) -> list[str]:
    """Those that write such a line. When a round was played and theirs is not in the log, their plugin did not run at all."""
    out = []
    for name in names:
        package = _package(root, name) if engine == "bevy" else None
        paths = sorted((package[1] / "src").rglob("*.rs")) if package else [root / systems_shelf.path_of(engine, name)]
        if any(re.search(rf"\bDEX_USED {re.escape(name)}\b", path.read_text(encoding="utf-8", errors="replace")) for path in paths if path.is_file()):
            out.append(name)
    return out


def idle(counted: dict[str, dict[str, int]], names: Iterable[str], silent: Iterable[str] = ()) -> list[str]:
    """Those that had nothing to do in a round that was played. One that counts nothing is not judged, except when it says of itself
    that it counts (``silent``, see `counting`): then no line means that it did not even run."""
    quiet = set(silent)
    return [name for name in names if (counted.get(name) and not any(counted[name].values())) or name in quiet and name not in counted]


def idle_words(names: list[str]) -> str:
    return (f"The game was played, and {', '.join(names)} from the shelf had nothing to do in it: the log says 0 for everything it counts, or nothing at all. It may be in the "
            "app, but nobody in the game hangs on it. Give it what this job is about; its card says how, and what the game did for this before goes.")


# ---------------------------------------------------------------------------
# What the game does itself although the shelf has it
# ---------------------------------------------------------------------------

def _signs(text: str, work: Work) -> int:
    return sum(bool(re.search(sign, text)) for sign in work.signs)


def _hints(engine: str, path: str, text: str, work: Work) -> int:
    """What the name of the file and its first line say. Beside one sign in the code that is as good as two more."""
    first = re.split(r"(?<=[.;])\s", " ".join(systems_shelf.head(engine, text)[:2]), maxsplit=1)[0]
    return bool(re.fullmatch(work.names, Path(path).stem)) + bool(work.about and re.search(rf"(?i){work.about}", first))


def _made_here(text: str, work: Work) -> list[str]:
    """The functions of a file that do the thing, for whoever has to find them."""
    return [name for name in dict.fromkeys(re.findall(r"\bfn\s+(\w+)", text)) if any(re.search(sign, f"fn {name}(") for sign in work.signs)]


# -- how somebody says that it does not work ------------------------------------------

# Who goes on the ground, and what else can be the subject of the same words: "the music stops", "the loading bar stands still".
_GOES = (r"tanks?|units?|soldiers?|squads?|troops?|infantry|convoys?|carriers?|vehicles?|cars?|trucks?|lorr(?:y|ies)|buses|people|persons?|villagers?|civilians?|enem(?:y|ies)|opponents?|"
         r"guards?|workers?|farmers?|customers?|guests?|visitors?|children|kids?|men|women|zombies?|monsters?|creatures?|animals?|cows?|sheep|dogs?|horses?|robots?|bots?|npcs?|characters?|figures?|"
         r"everybody|everyone|nobody|somebody|panzer\w*|einheit(?:en)?|soldat(?:en)?|trupps?|truppen?|infanterie|konvois?|transporter|fahrzeuge?n?|autos?|wagen|lkws?|lastwagen|busse|leute|"
         r"personen|menschen|bewohner|dorfbewohner|zivilisten|gegner|feinde?|wachen|arbeiter|bauern|kunden|gäste|besucher|kinder|männer|frauen|monster|tiere?|kühe|schafe|hunde?|pferde?|"
         r"roboter|figuren|alle|keiner|niemand")
_OTHER = (r"score|points?|bars?|loading|progress|music|sounds?|songs?|voices?|clock|timer|time|counter|numbers?|crates?|boxes|supplies|supply|picture|camera|screen|menu|buttons?|text|film|trailer|water|"
          r"wind|rain|clouds?|sun|cards?|doors?|flags?|drones?|planes?|helicopters?|missiles?|rockets?|birds?|bullets?|shells?|money|level|map|game|punkte?|balken|musik|töne?|lied|stimmen?|uhr|"
          r"zeit|zähler|zahl(?:en)?|kisten?|bild|kamera|bildschirm|menü|knöpfe?|knopf|wasser|regen|wolken|sonne|karten?|türen?|fahnen?|flaggen?|drohnen?|flugzeuge?|hubschrauber|raketen?|vögel|geld|spiel")
_WALLS = r"(?:walls?|houses?|buildings?|rocks?|trees?|fences?|each other|one another|häuser\w*|haus|wände?|wand|mauern?|gebäude|felsen|bäume?|zäune?)"
_NOT = r"(?:\b(?:not|never|cannot|cant|dont|doesnt|wont|hardly|rarely|no\ longer|fail(?:s|ed)?\ to)|n't)"
_HELD_UP = re.compile(rf"""(?ix)
    \bstuck\b | \bjammed\b | \btraffic\ jams?\b
  | \b(?:stand|stands|standing|stood|sit|sits)\ (?:\w+\ )?(?:still|around|there|idle|in\ (?:the|each|one)\ (?:way|other|spot|place))\b
  | \b(?:stop|stops|stopped|stopping|halt|halts)\ (?:moving|on\ the\ way|on\ their\ way|half|halfway|in\ the\ middle|in\ front|before|at|for\ no|all|too|every)\b
  | {_NOT}\ (?:\w+\ ){{0,2}}?(?:arriv\w+ | reach\w* | get\ (?:\w+\ )?(?:there|through|to|past|anywhere|around|round|over) | come\ through
        | (?:move|moving|budge)(?!\ (?:\w+\ )?(?:fast|slow|smooth|quick))\w* | (?:go|drive|walk)(?!\ (?:up|down|on|off|out|fast|slow|away|in)\b)(?:\ (?:where|to|there|through|anywhere)\b)
        | finds?\ (?:\w+\ ){{0,2}}(?:way|path|route))
  | \bdoes?\ not\ (?:move|arrive)\b | \blos(?:e|es|t)\ (?:their|its|the)\ way\b | \bget(?:s|ting)?\ lost\b
  | \bpush\w*\ (?:into\ )?(?:each\ other|one\ another) | \b(?:in|into|inside|through|over)\ each\ other\b | \bblock\w*\ (?:each\ other|one\ another|the\ (?:way|road|bridge|street))
  | \b(?:drive|drives|driving|drove|walk|walks|walking|go|goes|going|run|runs|running|move|moves|roll|rolls|pass|passes)\ (?:right\ |straight\ )?through\ (?:\w+\ )?{_WALLS}
  | \b(?:drive|drives|driving|walk|walks|walking|run|runs|running|bump|bumps|crash|crashes)\ (?:right\ |straight\ )?(?:into|against)\ (?:\w+\ )?(?:walls?|each\ other|rocks?|trees?|fences?)
  | \b(?:in|round\ in)\ circles?\b | \bback\ and\ forth\b
  | \b(?:bleib\w*|blieb\w*)\b[^,]{{0,50}}\b(?:stehen|hängen|stecken|liegen)\b | \b(?:stehen|hängen|stecken)\ (?:\w+\ ){{0,2}}?bleiben\b
  | \b(?:steck|häng)(?:t|en|e)\b[^,]{{0,40}}\b(?:fest|an|in|vor|auf|am|im)\b | \bfest(?:stecken|hängen|gefahren)\b
  | \b(?:steh(?:t|en))\b[^,]{{0,40}}\b(?:herum|rum|still|nur\ da|einfach\ da|im\ weg|im\ stau)\b
  | \b(?:komm(?:t|en)|fahr(?:en)?|fährt|lauf(?:en)?|läuft|geh(?:t|en)|beweg(?:t|en)|find(?:et|en)|erreich(?:t|en))\b[^,]{{0,40}}\b(?:nicht|nie|niemals|kein\w*|kaum)\b
        (?:[^,]{{0,30}}\b(?:an|weiter|los|durch|hin|voran|vorwärts|weg|ziel|vom\ fleck|ankommen|rüber|vorbei|dorthin)\b | \ *$)
  | \b(?:den|ihren|keinen)\ weg\b[^,]{{0,15}}\b(?:nicht|nie|finde[nt]?)\b | \bkomm(?:t|en)\ (?:\w+\ )?(?:nie|nicht)\ an\b | \b(?:nicht|nie)\ (?:an(?:ge)?kommen|ans\ ziel)\b
  | \b(?:fahr\w*|fährt|lauf\w*|läuft|geh(?:t|en)|roll\w*)\b[^,]{{0,30}}\b(?:durch|gegen)\ (?:\w+\ )?{_WALLS}\b | \b(?:ineinander|im\ kreis|hin\ und\ her)\b
  | \bschieb\w*\ (?:sich|einander)\b | \bblockier\w*\b | \bverlaufen\ sich\b | \bim\ stau\b""")
# "The guards should stand still at the gate" is a wish and no fault.
_WANTED = re.compile(r"(?i)\b(?:should|shall|must|let|make|want|have|sollen?|sollten|müssen|lass)\b(?:(?!\b(?:not|never|nicht|nie|kein\w*|n't|stop)\b)[^,.]){0,40}$")
_THEY = re.compile(r"(?i)\b(?:they|them|it|he|she|some|others|all|most|sie|er|es|manche|einige|andere)\b")
_WRONG = re.compile(r"(?i)\b(?:not|never|nothing|nobody|cannot|can't|wrong|broken|bugs?|buggy|fails?|failed|missing|no longer|without effect|ignor\w*|useless|too (?:few|many|early|late|weak|strong|easy|hard)|"
                    r"nicht|nie|niemals|nichts|niemand|kein\w*|falsch\w*|kaputt\w*|fehlt|fehlen|zu (?:früh|spät|viele|wenige?|leicht|schwer))\b|n't\b")


def _sentences(words: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?;])\s+|\n+", words.replace("\N{RIGHT SINGLE QUOTATION MARK}", "'")) if part.strip()]


def _held_up(words: str) -> bool:
    """Somebody who goes on the ground does not get along: read sentence by sentence, for "the score stands still" is said in the same words."""
    who = re.compile(rf"(?i)\b(?:(?P<goes>{_GOES})|(?P<other>{_OTHER}))\b")
    earlier = False         # the sentence before spoke of one who goes: "My tanks are at the bridge. They just stand there."
    for sentence in _sentences(words):
        found = list(who.finditer(sentence))
        for trouble in _HELD_UP.finditer(sentence):
            if _WANTED.search(sentence[:trouble.start()]):
                continue
            before = [each for each in found if each.start() < trouble.start() and not re.search(rf"(?i)\b(?:{_OTHER}) of (?:the |my |your |our )?$", sentence[:each.start()])]
            # Who is it about? The nearest one named before it, but not in "the sound of the tanks". Else the first one after it.
            about = before[-1] if before else next((each for each in found if each.start() >= trouble.start()), None)
            pronoun = _THEY.search(sentence[about.end() if about and before else 0:trouble.start()])
            if about and about["goes"] or (not about or pronoun and not (about and about["other"])) and earlier and (pronoun or not about):
                return True
        earlier = any(each["goes"] for each in found) or earlier and not found
    return False


def _speaks_of(key: str, words: str, *, sure: bool = False) -> bool:
    """These words say that something is wrong with this very thing. ``sure``: they are a fault anyway, so naming it is enough."""
    work = WORK.get(key)
    if key == "ways":
        return _held_up(words)
    return bool(work and work.faults) and any(
        re.search(rf"(?i)\b(?:{work.faults})\b", sentence) and (sure or _WRONG.search(sentence)) for sentence in _sentences(words))


def same_complaint(wish: str, fault: str) -> bool:
    """The owner's wish says that a thing is wrong, and this fault says it of the same thing."""
    return any(_speaks_of(key, wish) and _speaks_of(key, fault, sure=True) for key in WORK)


def ill(names: Iterable[str], faults: Iterable[str]) -> list[str]:
    """Systems with an open fault in the very thing they are for: "units stop on the way" and way finding. The next game must not get
    one as finished and tested."""
    text = "\n".join(faults)
    return [name for name in names if (key := work_of(name)) and _speaks_of(key, text, sure=True)]


def does_it(engine: str, code: dict[str, str], key: str, *, starts: Iterable[str] = ()) -> list[dict]:
    """The files of the game that do this thing by hand, the longest first: [{"path", "lines", "does"}]. With them go those that only
    serve them: who may cross the bridge now, who steps aside. ``starts``: what a file writes that has the thing from the shelf; it
    only hangs the game on it, unless it searches ways of its own."""
    work = WORK.get(key)
    if engine != "bevy" or not work or not work.signs:
        return []
    bare = {path: _bare(text) for path, text in code.items() if path != "src/game.rs" and not systems_shelf.name_of(engine, path)}
    signs = {path: _signs(text, work) for path, text in bare.items()}
    hangs = re.compile(rf"\b(?:{'|'.join(map(re.escape, starts)) or chr(92) + 'b' + chr(92) + 'B'})\b")

    def by_hand(path: str) -> bool:
        return not hangs.search(bare[path]) or bool(re.search(work.signs[0], bare[path]))

    def sure(path: str) -> bool:        # the signs of the ways are its own; "climb" or "owner" stands in many files, so there the file has to say it too
        hints = _hints(engine, path, code[path], work) if signs[path] >= SIGNS - 1 else 0
        return signs[path] >= SIGNS and (key == "ways" or hints > 0) or signs[path] == SIGNS - 1 and hints == 2

    found = [path for path in bare if sure(path) and by_hand(path)]
    if not found:
        return []
    beside = {path: set(systems_shelf._beside(text)) for path, text in bare.items()}
    for _again in range(3):
        stems = {Path(path).stem for path in found}
        more = [path for path in bare if path not in found and signs[path] and by_hand(path) and beside[path] & stems
                and any(Path(path).stem in beside[other] for other in found) and _hints(engine, path, code[path], work._replace(names=r"\b\B"))]
        if not more:
            break
        found += more
    return sorted(({"path": path, "lines": code[path].count("\n"), "does": _made_here(bare[path], work)[:5]} for path in found), key=lambda item: -item["lines"])


def own_code(engine: str, root: Path, code: dict[str, str], offered: Iterable[dict], *, words: str = "", earlier: str = "") -> list[dict]:
    """For every system of the shelf that this game does by hand: which files, whether the shelf's one is used there already,
    and whether the rule asks for the exchange. ``words``: what is wrong or wished now; ``earlier``: what repairs were for before. Only what
    is said now sets the rule: a game once repaired for its tanks may still wish for a brighter sky."""
    out = []
    for item in offered:
        key = work_of(item["name"])
        used = bool(key) and facts(engine, root, code, [item["name"]])[item["name"]]["used"]
        files = does_it(engine, code, key, starts=[str(item.get("crate") or f"kit_{item['name']}")] if used else ()) if key else []
        if not files:
            continue
        fault = _speaks_of(key, words)
        out.append({"system": item["name"], "called": called(item), "crate": item.get("crate"), "files": files, "used": used, "fault": fault,
                    "before": _speaks_of(key, earlier), "rule": "exchange" if fault else "", "keeps": kept_names(code, [file["path"] for file in files])})
    return out


def kept_names(code: dict[str, str], goes: list[str], most: int = 14) -> list[str]:
    """What other files of the game use from the ones that go, the most used first: "nav::Nav.open (12 files)". Those names must
    go on working, or the whole game has to be written again."""
    bare = {path: _bare(text) for path, text in code.items()}
    found: dict[str, int] = {}
    for path in goes:
        module, text = Path(path).stem, bare.get(path, "")
        types = frozenset(name for name in _PUB.findall(text) if name[0].isupper())
        methods: set[tuple[str, str]] = set()
        for owner, start in ((match[1], match.end()) for match in re.finditer(r"\bimpl(?:<[^>]*>)?\s+(\w+)\s*\{", text)):
            for name in re.findall(r"\bpub(?:\s*\([^)]*\))?\s+(?:const\s+)?fn\s+(\w+)", text[start:systems_shelf._closing(text, start - 1)]):
                methods.add((name, owner))
        for other, taken in _taken(bare, module, Offer(frozenset(), types), but=path).items():
            if other in goes:
                continue
            names = {name for name in taken.names if re.search(rf"\b{name}\b", text)}
            for name in names:
                found[f"{module}::{name}"] = found.get(f"{module}::{name}", 0) + 1
            for name, owner in methods:
                if owner in names and re.search(rf"\.\s*{name}\s*\(", bare[other]):
                    found[f"{module}::{owner}.{name}"] = found.get(f"{module}::{owner}.{name}", 0) + 1
    rows = sorted(found.items(), key=lambda item: (-item[1], item[0]))
    return [f"{name} ({number} file{'s' if number > 1 else ''})" for name, number in rows[:most]]


# -- the plan --------------------------------------------------------------------

_TWO_WAYS = """\
WHAT THE GAME DOES BY HAND ALTHOUGH THE SHELF HAS IT (counted in its code)
{rows}
Whenever a job touches one of these, it takes ONE of two ways and says which in one more field of the job, "own_code":
- "repair": a small repair of the game's own files. Then the shelf stays out: its name is not in "systems" and not in the \
instructions, and no new file does the same again.
- "exchange": the one from the shelf takes over and the old files go. "systems" names it, and the job has one more field \
"exchange": {{"system": "...", "goes": [files of the list above that go], "same": [what must stay exactly as it is, with numbers: \
speeds, orders, facts and actions for the tester], "seen": [how one sees in the running game that it is done]}}. DEX adds by itself \
which names the rest of the code goes on using. Leave the inner workings to the shelf: say in the instructions what the player \
gets, never how a way is found. An exchange brings no new rules: who gets which place, in what order and how near to the goal, who \
waits and who stops for a fight stay as the game has them; write them into "same". A new rule comes only where the owner's own words \
ask for it, and then as a job of its own after the exchange.
The exchange is the rule when the fault lies in what the shelf's system is there for, or when the same thing would be written a \
second time; all the more when a repair of it was tried before. "repair" is right for something small in a place you can name; then the job \
says in "why" what and where. The exchange is a job of its own: nothing else in it. Never both in one job."""


def planner_part(own: list[dict]) -> str:
    """What the plan of a change is told; "" when the game does nothing by hand that the shelf has."""
    rows = []
    for item in own:
        files = ", ".join(f"{file['path']} {file['lines']} lines" + (f" ({', '.join(file['does'][:3])})" if file["does"] else "") for file in item["files"][:6])
        why = [words for words, true in (("the fault of this change is what it is there for", item["fault"]), ("a repair of it was tried before", item["before"])) if true]
        rows.append(f"- {item['system']}, {item['called']}: {files}. " + ("The one from the shelf is used in this game too, and these still do the same beside it."
                                                                          if item["used"] else "The one from the shelf is not used in this game.")
                    + (f" Here {' and '.join(why)}" + (", so the rule says: exchange." if item["rule"] else ".") if why else ""))
    return _TWO_WAYS.format(rows="\n".join(rows)) if rows else ""


def choice(item: dict) -> dict:
    """What a job of the plan says about it, as it stands in the answer: {} when it says nothing."""
    said = item.get("own_code")
    raw = next((part for part in (item.get("exchange"), said) if isinstance(part, dict)), {})       # some put it all into one field
    way = str((said.get("way") if isinstance(said, dict) else said) or "").strip().lower()
    if way not in ("repair", "exchange") and not raw:
        return {}

    def lines(key: str) -> list[str]:
        value = raw.get(key)
        value = [value] if isinstance(value, str) else value if isinstance(value, list) else []
        return [re.sub(r"\s+", " ", str(line)).strip()[:300] for line in value if str(line).strip()][:8]

    return {"way": way if way in ("repair", "exchange") else "exchange", "why": str(item.get("why") or "")[:300],
            **({"system": str(raw.get("system") or ""), "goes": lines("goes"), "same": lines("same"), "seen": lines("seen")} if way != "repair" else {})}


def _names_it(job: dict, name: str) -> bool:
    return name in {line.partition(":")[0].strip() for line in job.get("systems") or []}


def two_ways(jobs: list[dict], own: list[dict], *, strict: bool) -> list[dict]:
    """Every job that touches such a thing goes one clean way. ``strict``: a plan that does not is sent back once with the
    reason (ValueError); after that DEX decides by the rule."""
    for item in own:
        name = item["system"]
        there = {file["path"] for file in item["files"]}
        taken = next((job for job in jobs if (job.get("choice") or {}).get("way") == "exchange" and (job["choice"].get("system") in ("", name) or _names_it(job, name))), None)
        for number, job in enumerate(jobs, 1):
            way = (job.get("choice") or {}).get("way")
            if strict and way == "repair" and _names_it(job, name):
                raise ValueError(f'job {number}: "own_code" says repair, but "systems" names {name}. A repair of the game\'s own files leaves the shelf out; '
                                 "an exchange takes it and lets the old files go. Choose one")
            if strict and not way and _names_it(job, name) and not taken and (item["rule"] or not item["used"]):
                raise ValueError(f'job {number} names {name} from the shelf, and the game does the same by hand in {", ".join(sorted(there))}. Say in "own_code" whether '
                                 'the shelf takes over ("exchange", with the files that go) or the own code is repaired without it ("repair")')
        if strict and item["rule"] and not taken and not any((job.get("choice") or {}).get("way") == "repair" and len(job["choice"]["why"]) > 20 for job in jobs):
            raise ValueError(f'{item["called"]}: the rule says exchange here. Make one job that takes {name} from the shelf ("own_code": "exchange"), or choose "repair" '
                             'and say in "why" which small thing in which place is wrong')
        if not taken:       # it says nothing usable: the rule decides, and what is named without an exchange goes out of the plan
            taken = next((job for job in jobs if _names_it(job, name) and (job.get("choice") or {}).get("way") != "repair"), None) if item["rule"] or not item["used"] else None
        if not taken and item["used"]:
            continue            # it is in the game, and a job may use more of it
        for job in jobs:
            if taken and job is not taken and _names_it(job, name) and jobs.index(job) > jobs.index(taken):
                continue        # by then the game has it
            if job is not taken and _names_it(job, name):
                job["systems"] = [line for line in job["systems"] if line.partition(":")[0].strip() != name]
                job["instructions"] = without_shelf(job["instructions"], name, str(item.get("crate") or name))
        if taken:
            said_so = taken.get("choice") or {}
            goes = [path for path in sorted(there) if any(path in line for line in said_so.get("goes") or [])] or sorted(there)
            taken["exchange"] = {"system": name, "called": item["called"], "crate": item.get("crate") or f"kit_{name}",
                                 "goes": {file["path"]: file["lines"] for file in item["files"] if file["path"] in goes},
                                 "same": said_so.get("same") or [], "seen": said_so.get("seen") or [], "keeps": item["keeps"]}
            if not _names_it(taken, name):
                taken["systems"] = [*(taken.get("systems") or []), name]
    for job in jobs:
        job.pop("choice", None)
    return jobs


def without_shelf(text: str, name: str, crate: str) -> str:
    """Instructions for a repair of the own code, without the sentences that send the writer to the shelf."""
    named = re.compile(rf"(?i)\bfrom the shelf\b|\bshelf (?:package|system)\b|\b{re.escape(crate)}\b|(?:package|system) `?{re.escape(name)}\b")
    return "".join(part for part in re.findall(r"(?s).+?(?:(?<=[.!?])\s+|$)", text) if not named.search(part)).strip() or text


def exchange_text(job: dict) -> str:
    """The part of the job that says what comes, what goes and what stays. It stands before the instructions and counts more."""
    plan = job.get("exchange")
    if not plan:
        return ""
    goes, layer = plan["goes"], LAYER.format(plan["system"])
    rows = [f"THE EXCHANGE. This counts more than anything below. `{plan['crate']}` from the shelf takes over {plan['called']}, and the game's own code for it goes. "
            "Its card says how, under \"A game that already has its own\". Repair nothing in the old code and write nothing of this kind yourself.",
            "These files go: " + ", ".join(f"{path} ({lines} lines)" for path, lines in goes.items()) + ". Take their `mod` lines out of src/game.rs; DEX then deletes them.",
            f"Do not touch the many files that use them. Put the names they need into ONE thin new file, {layer} (at most {_thin(goes)} lines of code), that only "
            f"passes on to `{plan['crate']}`. DEX counts: old code under a new name, or the old beside the new, is no exchange and comes back. In src/game.rs " + " ".join(f"`use {Path(layer).stem} as {Path(path).stem};`" for path in list(goes)[:4])
            + ". Then `super::" + Path(next(iter(goes), "old.rs")).stem + "::..` goes on working everywhere."]
    if plan.get("keeps"):
        rows.append("Used by the rest of the code, so these names and their parameters stay: " + ", ".join(plan["keeps"]) + ". What nobody uses is left out.")
    rows.append("Stays the same: " + "; ".join([*(plan.get("same") or []), "speeds, orders, who gets which place and how near to the goal, and every fact and action for the tester"]) + ".")
    rows.append("It is done when " + "; ".join([*(plan.get("seen") or []), "the plugin is added, everybody who moves is sent by it, and the old files are gone"]) + ".")
    return "\n".join(rows)


# ---------------------------------------------------------------------------
# For the tries of the writer (coder.py)
# ---------------------------------------------------------------------------

def order(job: dict, ready: Iterable[str]) -> dict:
    """What a job has to use and what has to go, as coder.run takes it; {} for a job without any of it."""
    ready = set(ready)
    use = [name for line in job.get("systems") or [] if (name := line.partition(":")[0].strip()) in ready]
    plan = job.get("exchange") or {}
    return {key: value for key, value in (("use", use), ("goes", dict(plan.get("goes") or {}))) if value}


def no_exchange(job: dict) -> None:
    """The exchange did not work, and everything is as before: the second, smaller try repairs the own code without the shelf."""
    plan = job.pop("exchange", None)
    if plan:
        job["systems"] = [line for line in job.get("systems") or [] if line.partition(":")[0].strip() != plan["system"]]
        job["instructions"] = (f"The game's own code for {plan['called']} stays: {', '.join(plan['goes'])}. Repair what is wrong in it, take nothing from the shelf for it, "
                               "and write no second code of this kind.\n\n" + without_shelf(job["instructions"], plan["system"], plan["crate"]))


def _thin(goes: dict[str, int]) -> int:
    """So many lines of code the thin file may have that keeps the old names."""
    return max(SMALL_LAYER, min(BIG_LAYER, sum(goes.values()) // THIN))


def _known_lines(text: str) -> collections.Counter:
    """The lines of a file one would recognise again, without its comments and its `use` lines."""
    return collections.Counter(line for row in _bare(text).splitlines() if len(re.sub(r"\W", "", line := row.strip())) >= 8 and not re.match(r"(?:pub )?use ", line))


def _lives_on(draft: dict[str, str], before: dict[str, str], goes: Iterable[str]) -> list[str]:
    """Old files that did not go but were given another name: a good part of their lines stands in files where it did not stand before."""
    new = {path: _known_lines(text) - _known_lines(before.get(path, "")) for path, text in draft.items() if path not in goes}
    rows = []
    for old in goes:
        lines = _known_lines(before.get(old, ""))
        found = {path: sum((has & lines).values()) for path, has in new.items()}
        if old not in draft and sum(found.values()) >= max(MOVED_LINES, sum(lines.values()) * MOVED):
            where = [path for path, number in sorted(found.items(), key=lambda item: -item[1]) if number][:3]
            rows.append(f"- {old} is gone, but {sum(found.values())} of its lines live on in {', '.join(where)}. That is the old code under another name, not the exchange: "
                        "leave them out, and let the one from the shelf do it")
    return rows


def missing(engine: str, root: Path, draft: dict[str, str], order: dict, *, before: dict[str, str] | None = None, again: bool = False) -> str:
    """What this try left undone, in words the writer can act on; "" when everything from the shelf is used and the old code gone.

    ``before``: the code before this job. ``again``: he has heard it once. Then only that comes back without which an exchange is none:
    the old files and the old code go, and the system does the work. For an ordinary job once is enough; its game is not lost by it."""
    goes, before = order.get("goes") or {}, before or {}
    names = order.get("use") or []
    found = facts(engine, root, draft, names)
    rows, small = [], []
    for name, fact in found.items():
        if not fact["there"]:
            continue
        by_hand = does_it(engine, draft, work_of(name) or "", starts=_starts(engine, root, [name]))
        if not fact["used"]:
            (rows if goes else small).append(f"- {name}: {fact['missing']}." + (
                " The game does the same thing by hand in " + ", ".join(f"{file['path']} ({', '.join(file['does'][:3]) or 'all of it'})" for file in by_hand[:4])
                + ": that code goes, and the system does it." if by_hand else " Call it where this job needs it; its card says how."))
        elif by_hand := [file for file in by_hand if file["path"] not in goes]:
            new = [file["path"] for file in by_hand if file["path"] not in before]
            (rows if goes and new else small).append(
                f"- {name} is used, and beside it {', '.join(file['path'] for file in by_hand[:4])} still {'do' if len(by_hand) > 1 else 'does'} the same by hand "
                f"({', '.join(by_hand[0]['does'][:3]) or 'all of it'}). Two that move the same things work against each other: whoever the system has is left to it alone")
    crates = "|".join(re.escape(name) for name in _starts(engine, root, names)) or r"\b\B"
    for path, lines in goes.items():
        text = draft.get(path)
        if text is None or _count(text) <= max(SMALL_LAYER, lines // THIN) and re.search(rf"\b(?:{crates})\b", _bare(text)):
            continue
        rows.append(f"- {path} is still there with {text.count(chr(10))} lines. It goes: take `mod {Path(path).stem};` out of src/game.rs, and let the thin file have the names others use")
    if goes:
        rows += _lives_on(draft, before, goes)
        for name in names:
            layer = LAYER.format(name)
            count = _count(draft.get(layer, ""))
            if count > _thin(goes):
                # The more went, the more there may be to hand over: when the orders, the arriving and the wrecks of a battle went too, 540 lines were right.
                (rows if count > max(_thin(goes) * 3 // 2, sum(goes.values()) // 2) else small).append(
                    f"- {layer} has {count} lines of code; {_thin(goes)} are the most. It only passes on: what the shelf's system does itself (finding a way, a free place, making room) is asked there")
    if again:
        small = []
    if not rows and not small:
        return ""
    unused = any(fact["there"] and not fact["used"] for fact in found.values())
    return ("This part is not finished: what is ready on the shelf has to do this work, and it alone.\n" + "\n".join([*rows, *small])
            + ("\nIf it stays unused, it is taken out of the game again and the work was done twice." if unused else ""))


def _starts(engine: str, root: Path, names: Iterable[str]) -> list[str]:
    crates = {package: crate for crate, package in systems_shelf._crates(root).items()}
    return [crates.get(name, f"kit_{name}") for name in names]


def without(engine: str, draft: dict[str, str], goes: Iterable[str]) -> dict[str, str]:
    """The draft without the old files that src/game.rs no longer declares. A writer can only send files, never delete one."""
    if engine != "bevy" or "src/game.rs" not in draft:
        return draft
    top = _bare(draft["src/game.rs"])
    gone = {path for path in goes if not re.search(rf"\bmod\s+{re.escape(Path(path).stem)}\s*;", top)}
    return {path: text for path, text in draft.items() if path not in gone}


# ---------------------------------------------------------------------------
# The other direction: what this game wrote and another one could use
# ---------------------------------------------------------------------------

def general(engine: str, code: dict[str, str], *, on_the_shelf: Iterable[str] = ()) -> list[dict]:
    """Files that are no kit_ file and still worth a place on the shelf: [{"path", "lines", "what", "work", "free"}].

    ``free``: it knows nothing of this game, so it can go there as it is. The others do a thing games do again and again
    (``work``, see WORK) for which the shelf has nothing yet, but hang on the rest of the game. The name of a file and its first line
    count beside its code: somebody who writes "missiles in the air: they climb to the drone" need not write `fn homing` too.
    """
    if engine != "bevy":
        return []
    there, out = {work_of(name) for name in on_the_shelf}, []
    for path, text in sorted(code.items()):
        if path == "src/game.rs" or systems_shelf.name_of(engine, path):
            continue
        bare = _bare(text)
        lines = _count(text)
        if lines < WORTH or not _PUB.search(bare) or len(_NUMBER.findall(bare)) >= NUMBERS:
            continue
        tied = {part for part in systems_shelf._beside(bare) if not part.startswith("kit_") and not (part == "*" and "mod tests" in bare)} | (
            {"game"} & set(systems_shelf._beside(bare, "crate")))
        named = systems_shelf.problems(engine, "src/game/kit_try.rs", text)
        own_words = len(re.findall(r'"[^"\n]{3,}"', re.sub(r"//[^\n]*", "", text)))
        free = not tied and not any("another game has no" in line for line in named) and own_words * 20 <= lines
        like = {key: (_signs(bare, item), _hints(engine, path, text, item)) for key, item in WORK.items() if item.signs and key not in there}
        # Three signs in the code, or fewer when the name of the file or its first line says it as well.
        work = max((key for key, (signs, hints) in like.items() if signs >= SIGNS or signs and hints and signs + hints >= SIGNS),
                   key=lambda key: (sum(like[key]) + like[key][1]), default=None)
        if free or work and lines >= WORTH_A_JOB:
            head = (systems_shelf.head(engine, text) or [""])[0]
            out.append({"path": path, "lines": lines, "what": re.sub(r"\s+", " ", head)[:200] or (WORK[work].english if work else Path(path).stem.replace("_", " ")),
                        "work": work, "free": free})
    return sorted(out, key=lambda item: (not item["free"], -item["lines"]))


def as_kit(code: dict[str, str], path: str) -> tuple[str, dict[str, str]] | None:
    """A file that knows nothing of its game becomes `kit_<name>.rs`: (its name, the whole code), without an AI. The rest of the
    game goes on using the old name. None when it cannot be done in this simple way."""
    stem, text = Path(path).stem, code[path]
    name = stem if re.fullmatch(r"[a-z][a-z0-9_]{1,36}", stem) else ""
    new, top = f"src/game/kit_{name}.rs", code.get("src/game.rs", "")
    line = re.compile(rf"(?m)^([ \t]*)(pub(?:\s*\([^)]*\))?\s+)?mod\s+{re.escape(stem)}\s*;")
    if not name or new in code or len(line.findall(top)) != 1:
        return None
    lines = systems_shelf.head("bevy", text)
    what = lines[0] if lines and len(lines[0]) >= 15 else ""
    if not what:
        return None         # nobody knows what it does, and DEX does not guess
    if not any(re.match(r"use\b", row, re.I) for row in lines[1:]):
        offers = [f"`{item}`" for item in dict.fromkeys(_PUB.findall(_bare(text)))]
        rest = text.replace("\r\n", "\n").split("\n")
        end = next((number for number, row in enumerate(rest) if not row.strip().startswith("//!")), len(rest))
        rest.insert(end, ("//! Use: add `plugin` to the app, then " if "`plugin`" in offers else "//! Use: ")
                    + ", ".join(item for item in offers[:8] if item != "`plugin`") + "; what each one does stands above it.")
        text = "\n".join(rest)
    if systems_shelf.problems("bevy", new, text):
        return None
    seen = line.search(top)
    out = {other: value for other, value in code.items() if other != path}
    out[new] = text
    out["src/game.rs"] = top[:seen.start()] + f"{seen[1]}{seen[2] or ''}mod kit_{name};\n{seen[1]}{seen[2] or ''}use kit_{name} as {stem};" + top[seen.end():]
    return name, out


def kit_job(item: dict) -> str:
    """The order to move a thing that hangs on this game into a file of its own. It asks for two files and nothing new."""
    work, name = WORK[item["work"]], item["work"]
    return (f"JOB: Keep {work.english} for later games\nThe game works. Nothing about it changes: the player sees no difference. {item['path']} does a thing other games need "
            f"too: {work.english}. Move the general part of it into src/game/kit_{name}.rs, which knows nothing about this game: it imports only from `bevy`, `crate::{{..}}` and "
            "other kit_ files, and gets everything else through its own components, resources, messages and parameters. Its first lines are `//! What it does` and `//! Use: ...`. "
            f"{item['path']} keeps its names for the rest of the code and only passes on. Send just the files that change. Same speeds, same rules, same facts and actions for the tester.")


# ---------------------------------------------------------------------------
# Numbers for the report
# ---------------------------------------------------------------------------

def _count(text: str) -> int:
    """Lines of code: no comments, no empty lines, no tests."""
    bare = _bare(text)
    if (tests := re.search(r"#\[cfg\(test\)\]\s*(?:pub\s+)?mod\s+\w+\s*\{", bare)):
        bare = bare[:tests.start()]
    return sum(bool(line.strip()) for line in bare.splitlines())


def lines(engine: str, root: Path, code: dict[str, str], names: Iterable[str]) -> dict[str, int]:
    """{name: lines of code nobody had to write} for systems that are in the project."""
    out = {}
    for name in names:
        path, folder = systems_shelf.path_of(engine, name), root / systems_shelf.PACKAGES / name
        if path in code:
            out[name] = _count(code[path]) if engine == "bevy" else sum(bool(line.strip()) for line in code[path].splitlines())
        elif folder.is_dir():
            out[name] = sum(_count(file.read_text(encoding="utf-8", errors="replace")) for file in folder.rglob("*.rs")
                            if not {"tests", "examples", "benches", "target"} & set(file.relative_to(folder).parts))
    return out


def told(rows: Iterable[dict[str, Any]], limit: int = 6) -> str:
    """[{"called", "lines"}] in words: "finding the way for people and vehicles (5,210 lines)". What has no name for people ("nameless")
    comes last and together: "3 smaller pieces (410 lines)"."""
    rows = list(rows)
    items = [f"{row['called']} ({row['lines']:,} line{'s' if row['lines'] != 1 else ''})" if row.get("lines") else str(row["called"]) for row in rows if not row.get("nameless")]
    small = [row for row in rows if row.get("nameless")]
    more = max(0, len(items) - limit)
    items = items[:limit] + [f"{more} more"] * bool(more)
    if small:
        lines = sum(row.get("lines") or 0 for row in small)
        items.append(f"{len(small) if len(small) > 1 else 'a'} smaller piece{'s' if len(small) > 1 else ''}" + (f" ({lines:,} line{'s' if lines != 1 else ''})" if lines else ""))
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else "".join(items)
