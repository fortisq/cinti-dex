"""Reads the census of a running game and says in plain words what its numbers prove.

The host counts while a game is tested or filmed (bevy_templates/census.rs.tmpl): GET /census, or
census.json beside the frames of a film. ``read`` fetches one, ``faults`` compares it with the limits
below. Every limit stands here with its reason. What was not measured is not claimed: a missing
number never makes a fault, and ``not_counted`` says which numbers are missing.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import bodies

SCHEMA = "cinti-dex.census/1"

# name: (limit, why just that much). "real" = counted in finished games, see tests/test_census.py.
LIMITS: dict[str, tuple[float, str]] = {
    "watched_seconds": (20, "Under 20 seconds a map has hardly begun, so nothing is said about it."),
    "same_house": (8, "Real: 16 of one house in a city looked copied; a village of three looks has up to 7 of each."),
    "same_house_share": (0.4, "A big city may have 8 of one house among many others; it is a fault when they are most of what stands."),
    "row_of_houses": (5, "Four equal houses in a row are a terrace; from five on the eye sees one house pasted again and again."),
    "bare": (0.5, "Real: six finished maps leave 4 to 34 % of the squares in the picture bare, three test lawns 54 to 77 %."),
    "bare_wide": (0.9, "Sea, sky, snow and desert are wide and empty by nature, so only a nearly naked one counts."),
    "bare_squares": (25, "Fewer than 25 squares of 10 metres are a yard of 50 by 50 metres, not a map."),
    "still": (0.6, "Some always sit or stand guard; when 6 of 10 never move, turn or do anything, the place looks frozen."),
    "still_least": (4, "Of one, two or three people nothing can be said."),
    "deaf_least": (5, "Fewer than five who heard something are too few to say that nobody reacts."),
    "silent": (30, "A pause between two tunes lasts 10 to 20 seconds; after half a minute players look for the fault in their speakers."),
    "silent_quiet": (90, "Horror and sneaking live from silence, but not for a minute and a half."),
    "only_music": (90, "Things move in the picture and for a minute and a half only music and wind are heard: their sounds are missing."),
    "jerky": (15, "Under 15 pictures a second every movement jerks. Real: 24 to 33 here, one big rainy town 16 to 26 from run to run."),
    "stutter": (8, "One picture in twenty takes longer than an eighth of a second: the game catches again and again. Real: 9 to 31."),
    "busy": (0.7, "A game alone uses a quarter to half of the computer; above 70 % something else ran and the speed says nothing."),
    "freeze": (3, "Real: once 27 seconds, and not again with the same game, so it is told but not blamed on the game."),
    "stuck_seconds": (8, "Waiting for a gate or a friend takes some seconds; after 8 nobody believes that it is on its way."),
    "stuck_metres": (5, "Less than 5 metres before the goal it stands in the crowd that has arrived."),
    "inside": (1, "A house in a house and a car in a car are seen at once, so one is enough."),
    "inside_kit_least": (3, "One or two pairs are an accident; only from three on it can be the plan of a building kit."),
    "inside_kit": (0.3, "When a third of all buildings touch each other they are the parts of a building kit and belong together."),
    "text": (1, "One line that nobody can read is one too many; it counts only when it lasts."),
    "plain": (0.04, "A box of one colour is noticed from a twenty-fifth of the picture's height on; smaller ones pass as clutter."),
    "plain_big": (0.12, "From an eighth of the picture on it is what everybody looks at."),
    "plain_many": (12, "A dozen of them are not an accident but the way the place is built."),
}

# Things that stand in rows in the real world too, or are parts of something bigger.
_ROWS = set("wall fence gate bridge tent barrack barracks hangar silo tank container greenhouse stall garage shed booth "
            "pillar column arch grave crypt tomb turret tower bunker block tile floor roof stair stairs door window "
            "corner module segment platform dock pier road rail track lamp post pole barrier sandbag pen coop hive "
            "windmill turbine beach hut cabin locker shelf cell cage pawn piece cube box brick".split())
_BOARD = re.compile(
    r"\b(chess|checkers|draughts|reversi|othello|backgammon|64 squares|board game|puzzle|match[- ]?(3|three)|jigsaw|tetris|"
    r"falling blocks|cards?|card game|deck[- ]?build\w*|poker|solitaire|sudoku|mahjong|domino(es)?|word game|quiz|pinball|"
    r"sokoban|minesweeper|tic[- ]tac[- ]toe)\b", re.I)
_STORY = re.compile(r"\b(visual novel|interactive (story|fiction|novel)|text adventure|(love )?story told|dating sim\w*|"
                    r"point[- ]and[- ]click)\b", re.I)
_BUILDER = re.compile(r"\b((city|town|base|colony|village|park|zoo)[- ]build\w*|tower[- ]defen[cs]e|build (towers|defen[cs]es)|"
                      r"build (up )?(a|the|your)( \w+)? (town|city|village|colony|factory|park|zoo|empire|kingdom|settlement)|"
                      r"tycoon|factory game|management game)\b", re.I)
_RACE = re.compile(r"\b(rac(e|es|er|ers|ing)|karts?|rally|drift\w*|grand prix|time trial)\b", re.I)
_SIDE = re.compile(r"\b(side[- ]?scroll\w*|platformer|jump and run)\b", re.I)
_FIGHT = re.compile(r"\b(battle\w*|war|warfare|fight\w*|combat|shoot\w*|shooter|enem(y|ies)|attack\w*|army|armies|soldiers?|troops|"
                    r"monsters?|zombies?|horde|raid\w*|survive waves)\b", re.I)
_SLOW = re.compile(r"\b(horror|haunted|scary|dread|stealth|sneak\w*|hide|hides|hiding|puzzles?|turn[- ]based|role[- ]playing|rpg|"
                   r"relax\w*|cozy|cosy|calm|peaceful|quiet|detective|investigat\w*)\b", re.I)
_VARIETY = re.compile(r"\b(vari\w+|different|distinct|no two|each (house|building|street|block)|mix(ed)? of|many kinds|all kinds|"
                      r"landmarks?)\b", re.I)
_CROWDS = re.compile(r"\b(crowd\w*|busy|bustling|lively|full of (life|people)|passers?-?by|pedestrians?|citizens|civilians|villagers|"
                     r"townspeople|market|troops|soldiers|army)\b", re.I)
_MINUTES = re.compile(r"\b(round|match|battle|game|mission|level|race|map)s?\b[^.]{0,50}\b(\d+|two|three|four|five|six|eight|ten|"
                      r"twelve|fifteen)\b[^.]{0,12}\bminutes?\b|\b(\d+|two|three|four|five|six|ten|fifteen)[- ]minutes?\b[^.]{0,30}"
                      r"\b(round|match|battle|game|mission|level|race)s?\b", re.I)
# What the host says is over a map that does not lie under the open sky (DexMap.around).
CLOSED = ("indoors", "under water")
SORTS = ("world", "side", "race", "board", "story", "builder")
_WIDE = re.compile(
    r"\b(outer space|space|stars|galaxy|asteroids?|ocean|open sea|sea|sail\w*|desert|dunes?|arctic|antarctic|ice field|frozen|snow\w*|"
    r"moon|mars|planet|sky|skies|flying|flight|plane|submarine|underwater|airfield|racing|race|"
    r"meadows?|prairie|steppe|football|soccer|golf|tennis|stadium|arena)\b", re.I)
_GUARDS = re.compile(r"\b(enem(y|ies)|guards?|sentr(y|ies)|patrol\w*|boss|monster|zombie|police|cop|thief|raider)\b", re.I)
_QUIET = re.compile(r"\b(horror|haunted|scary|stealth|sneak\w*|silent|silence|lonely|abandoned|meditat\w*)\b", re.I)
# The thing itself is a ball or a block: then one of them in the picture may be just what was asked for.
_SHAPES = re.compile(
    r"\b(marbles?(?![- ](statue|column|pillar|hall|palace|temple|floor|tomb|fountain|stair)s?\b)|spheres?(?! of)|"
    r"(?<!cannon[- ])(?<!crystal[- ])(?<!fire[- ])balls?|billiards?|snooker|pool[- ](hall|table|game|ball)s?|bowling|pinball|golf|"
    r"cubes?|voxels?|dice|domino(es)?|bricks|brick[- ](breaker|buster|game)s?)\b", re.I)
_NO_SOUND = re.compile(r"\b(no (sound|music|audio)s?|without (any )?(sound|music|audio)|silent game)\b", re.I)


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def _get(url: str, timeout: float) -> Any:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as reply:
            return json.loads(reply.read(4_000_000))
    except (OSError, ValueError, urllib.error.URLError):
        return None


def _sound(value: Any) -> dict | None:
    return value if isinstance(value, dict) and value.get("schema") == SCHEMA else None


def read(source: Any, timeout: float = 5.0) -> dict | None:
    """The census of a running game (address of its test door), of a film (folder or file) or as it is.

    None when there is none: an older game, a closed one, a damaged file.
    """
    if isinstance(source, dict):
        return _sound(source)
    text = str(source or "")
    if text.startswith(("http://", "https://")):
        address = text.rstrip("/")
        return _sound(_get(address if address.endswith("/census") else address + "/census", timeout))
    path = Path(text)
    if not text:
        return None
    try:
        return _sound(json.loads((path / "census.json" if path.is_dir() else path).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def by_map(census: Any) -> list[dict]:
    """One census for each map: the running one and those the game finished before, the longest of each."""
    census = read(census) if not isinstance(census, dict) else _sound(census)
    if census is None:
        return []
    best: dict[str, dict] = {}
    for one in [*_dicts(census.get("earlier")), census]:
        one = {key: value for key, value in one.items() if key != "earlier"}
        name = str(one.get("map") or "")
        if name not in best or _number(one.get("seconds"), 0) >= _number(best[name].get("seconds"), 0):
            best[name] = one
    return list(best.values())


def maps(url: str, timeout: float = 5.0) -> dict:
    """{"maps": [names], "can_start": bool, "now": name}; empty when the game does not tell."""
    found = _get(str(url).rstrip("/") + "/maps", timeout)
    found = found if isinstance(found, dict) else {}
    names = [str(name) for name in found.get("maps") or [] if name] if isinstance(found.get("maps"), list) else []
    return {"maps": names, "can_start": bool(names and found.get("can_start")), "now": str(found.get("now") or "")}


def start_map(url: str, name: str, timeout: float = 5.0) -> bool:
    """Asks the running game to begin a map. Only a game under test can do that."""
    request = urllib.request.Request(
        str(url).rstrip("/") + "/act", data=json.dumps({"action": f"start_map:{name}"}).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            answer = json.loads(reply.read(100_000))
    except (OSError, ValueError, urllib.error.URLError):
        return False
    return isinstance(answer, dict) and answer.get("ok") is True


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _dicts(value: Any) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _part(census: dict, key: str) -> dict:
    return census[key] if isinstance(census.get(key), dict) else {}


def _number(value: Any, missing: Any = None) -> Any:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else missing


def _limit(name: str) -> float:
    return LIMITS[name][0]


def _thing(model: dict) -> str:
    """"ruined-house-3" as "ruined house"."""
    name = str(model.get("look_of") or model.get("role") or model.get("name") or "thing")
    return re.sub(r"[-_ ]*\d*$", "", name).replace("-", " ").replace("_", " ").strip().lower() or "thing"


def _several(name: str) -> str:
    if name.endswith(("s", "sh", "ch", "x")):
        return name + "es"
    return name[:-1] + "ies" if re.search(r"[^aeiou]y$", name) else name + "s"


def _whole(value: float) -> str:
    return f"{value:.0f}"


def _stands_in_rows(model: dict) -> bool:
    words = re.findall(r"[a-z]+", f"{model.get('role') or ''} {model.get('name') or ''}".lower())
    return any(word in _ROWS or word.rstrip("s") in _ROWS for word in words)


def _texts(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(_texts(item) for item in value.values())
    if isinstance(value, list):
        return " ".join(map(_texts, value))
    return f"{value}." if isinstance(value, str) else ""


def _template(template: Any) -> dict:
    template = template if isinstance(template, dict) else {}
    return template["x-game-template"] if isinstance(template.get("x-game-template"), dict) else template


def sort_of_game(template: Any) -> str:
    """One of SORTS, or "" when nobody knows. The template says it (tech.kind); an older one is read for words that
    leave no doubt. "" is an answer too: such a game is not judged by the measures of another one."""
    template = _template(template)
    idea, tech = _part(template, "idea"), _part(template, "tech")
    if tech.get("kind") in SORTS:
        return tech["kind"]
    short = f"{idea.get('name') or ''}. {idea.get('one_line') or ''}"
    for sort, pattern in (("board", _BOARD), ("story", _STORY), ("builder", _BUILDER), ("race", _RACE), ("side", _SIDE)):
        if pattern.search(short):
            return sort
    if tech.get("perspective") == "side_scroller":
        return "side"
    loop = _texts(_part(template, "play").get("loop"))
    return "world" if tech.get("perspective") == "rts" or _FIGHT.search(f"{short} {idea.get('pitch') or ''} {loop}") else ""


def lively(template: Any) -> bool:
    """Something must be going on all the time: a battle or a race, not a puzzle, a journey or somebody who hides."""
    template = _template(template)
    idea, play = _part(template, "idea"), _part(template, "play")
    text = f"{idea.get('name')}. {idea.get('one_line')} {idea.get('pitch')} {_texts(play.get('loop'))}"
    sort = sort_of_game(template)
    return not _SLOW.search(text) and (sort == "race" or sort in ("world", "side") and bool(_FIGHT.search(text)))


def short_rounds(template: Any) -> bool:
    """The template itself promises rounds that last some minutes."""
    template = _template(template)
    return bool(_MINUTES.search(" ".join(_texts(_part(template, part)) for part in ("idea", "play", "world", "features"))))


def kind_of_game(template: Any, map_name: str = "") -> set[str]:
    """What of "board", "wide", "quiet", "no sound", "shapes", "unknown", "variety" and "crowds" fits, and the sort of game:
    such games may do what others may not."""
    template = _template(template)
    idea, world, sound = _part(template, "idea"), _part(template, "world"), _part(template, "sound")
    short = f"{idea.get('name') or ''}. {idea.get('one_line') or ''}"
    here = [item for item in _dicts(world.get("maps"))
            if map_name and _plain(item.get("name")) == _plain(map_name)]
    place = " ".join(f"{item.get('name')} {item.get('about')} {item.get('layout')}" for item in here)
    out = {sort_of_game(template) or "unknown"}
    if out & {"board", "story", "builder", "unknown"}:
        out.add("quiet")
    promised = " ".join(_texts(_part(template, part)) for part in ("idea", "world", "features", "look"))
    out |= {name for name, pattern in (("variety", _VARIETY), ("crowds", _CROWDS)) if pattern.search(promised)}
    if _WIDE.search(f"{short} {place or world.get('setting') or ''}"):
        out.add("wide")
    if _QUIET.search(f"{short} {idea.get('pitch') or ''}"):
        out.add("quiet")
    cast = [str(item.get(key) or "") for item in _dicts(_part(template, "cast").get("items")) for key in ("name", "role")]
    # Of the cast only the thing itself: a golf cart or a marble bust in a war is no reason to look away.
    if _SHAPES.search(short) or any(re.search(f"(?:{_SHAPES.pattern})$", name.strip(), re.I) for name in cast):
        out.add("shapes")
    if _NO_SOUND.search(f"{sound.get('music') or ''} {' '.join(map(str, sound.get('effects') or []))}"):
        out.add("no sound")
    return out


def _plain(name: Any) -> str:
    return re.sub(r"[\W_]+", "", str(name or "").lower())


# ---------------------------------------------------------------------------
# What the numbers prove
# ---------------------------------------------------------------------------

def faults(census: Any, template: Any = None, own_words: set[str] | None = None) -> list[dict]:
    """[{"what", "fix", "bad", "craft", "kind", "map"}], the worst first. ``what`` is for the owner, ``fix`` for the developer.

    With "hint": True it is no fault, only something to look at: nobody knows whether such a game may be like that.
    ``own_words``: DEX draws the screen of this game, and these words on it are its own (hud_step.own_words). The coder
    may not draw there, so his ``fix`` speaks only of what he sends. With "no_code": True he can do nothing about it.

    Judges one census, that is one map; ``by_map`` takes a long census apart. Empty when nothing is
    wrong and also when nothing was counted: ask ``not_counted`` for the difference.
    """
    census = read(census)
    if census is None:
        return []
    seconds = _number(census.get("seconds"), 0.0)
    name = str(census.get("map") or "")
    where = f" in {name}" if name else ""
    kinds = kind_of_game(template, name)
    if census.get("around") in CLOSED:
        # The host itself made this map a dark floor between walls, or the bottom of the sea. It is quieter and
        # barer than a street, and it is meant like that.
        kinds |= {"wide", "quiet", str(census["around"])}
    if _number(census.get("models_in_game")) == 0:
        kinds.add("shapes")     # there was nothing else to build it from
    out: list[dict] = []

    def told(kind: str) -> Any:
        """``kind`` stays the same on another map and in a later test, whatever the words say."""
        def fault(what: str, fix: str, bad: int, craft: str, **more: Any) -> None:
            row = {"what": what, "fix": fix, "bad": bad, "craft": craft, "kind": kind, "map": name, **more}
            if "unknown" in kinds and kind in ("repeats", "empty", "life", "plain shapes") or \
                    "shapes" in kinds and kind == "plain shapes":
                row.update(bad=1, hint=True)
            out.append(row)
        return fault

    _stuck(census, where, told("stuck"))
    for found in bodies.faults(bodies.named(census, template), where):
        told(found["kind"])(found["what"], found["fix"], 2, "movement", ids=found["ids"])
    if seconds >= _limit("watched_seconds"):
        if not kinds & {"board", "story"}:
            if "builder" not in kinds:      # there the player puts the houses down
                _repeats(census, where, kinds, told("repeats"))
                _life(census, where, kinds, told("life"))
            if not kinds & {"builder", "race", "side"}:
                _empty(census, where, kinds, told("empty"))
            _inside(census, where, told("inside"))
            _unpainted(census, where, told("plain shapes"))
        if "no sound" not in kinds:
            _sounds(census, where, kinds, told("sound"))
        _speed(census, where, told("speed"))
        _screen(census, where, told, own_words)
    return sorted(out, key=lambda item: -item["bad"])


def _repeats(census: dict, where: str, kinds: set[str], fault: Any) -> None:
    houses = [model for model in _dicts(census.get("models")) if model.get("kind") == "building"
              and not model.get("background") and _number(model.get("height"), 9.0) >= 2.5]
    every = sum(_number(model.get("count"), 0) for model in houses)
    for model in sorted(houses, key=lambda model: -_number(model.get("count"), 0))[:4]:
        count, row = _number(model.get("count"), 0), _number(model.get("row"), 0)
        much = count >= _limit("same_house") and count >= every * _limit("same_house_share")
        if _stands_in_rows(model) or not much and row < _limit("row_of_houses"):
            continue
        thing, looks = _thing(model), int(_number(model.get("looks"), 1))
        in_row = f", {_whole(row)} of them side by side with the same turn and size" if row >= 3 else ""
        fault(f"The same {thing} stands {_whole(count)} times{where}{', in one long row' if row >= _limit('row_of_houses') else ''}.", (
            f"The model \"{model.get('role') or model.get('name')}\" stands {_whole(count)} times{where}{in_row}; there are "
            f"{_whole(every)} buildings in all. Break it up: "
            + (f"use the other looks of \"{model.get('look_of')}\", there are {looks} (spawn_model with that role picks them by itself), "
               if looks > 1 else "mix in the other buildings of the cast, ")
            + "make groups of 2 to 4 with different turns, sizes from 0.9 to 1.15 and other things around each one, and give "
            "every block its own landmark. No more than 7 of one model on a map."),
            2 if (count >= 2 * _limit("same_house") or row >= 2 * _limit("row_of_houses")) and "variety" in kinds else 1,
            "variety")


def _empty(census: dict, where: str, kinds: set[str], fault: Any) -> None:
    bare, squares = _number(census.get("bare")), _number(census.get("ground_seen"), 0)
    most = _limit("bare_wide" if "wide" in kinds else "bare")
    if bare is None or squares < _limit("bare_squares") or bare < most:
        return
    fault(f"{'Most' if bare >= 0.6 else 'Half'} of the ground{where} is empty.",
          f"{bare * 100:.0f} % of the ground that was in the picture has nothing on it: no model, no road, nothing within "
          f"squares of 10 metres ({_whole(squares)} squares looked at). Fill it in groups, not evenly: "
          + ("pillars, inner walls, lamps, chests, what somebody left there. " if "indoors" in kinds else
             "rocks, plants, wrecks, what sank there. " if "under water" in kinds else
             "roads and paths, fences, trees and bushes, small things beside every building, traces of what happened there. ")
          + "Or bring the camera nearer and make the map smaller.", 2 if bare >= 0.9 and "wide" not in kinds else 1, "look")


def _life(census: dict, where: str, kinds: set[str], fault: Any) -> None:
    actors = _part(census, "actors")
    watched, still = _number(actors.get("watched"), 0), _number(actors.get("idle_still_share"))
    if still is not None and watched >= _limit("still_least") and still >= _limit("still"):
        who = ", ".join(f"{name} ({count}x)" for name, count in list(_part(actors, "still").items())[:6])
        fault("Nobody moves" + where + "." if still >= 0.95 else f"Most of the people and animals{where} only stand there.",
              f"{_whole(still * watched)} of {_whole(watched)} actors did not walk, turn, strike or do anything in "
              f"{_whole(_number(census.get('played'), 0))} seconds: {who or 'names were not told'}. Give each one something "
              "to do while waiting: a round between two or three places, work (DexAct::Work, or Dig at the ground), looking around, a talk with "
              "the next one, animals that graze and wander (spawn_life does that).",
              2 if still >= 0.8 and "crowds" in kinds and "race" not in kinds else 1, "life")
    heard, reacted = _number(actors.get("could_react"), 0), _number(actors.get("reacted"))
    if reacted == 0 and heard >= _limit("deaf_least"):
        fault(f"It gets loud{where} and nobody turns a head.",
              f"{_whole(heard)} actors stood within earshot of shots or bursts and none of them moved, turned or did "
              "anything in the 3 seconds after. Read DexLoud messages: guards turn and go to look, people duck or run, "
              "animals flee.", 1, "life")


def _one(thing: str) -> str:
    return f"{'an' if thing[:1] in 'aeiou' else 'a'} {thing}"


def _inside(census: dict, where: str, fault: Any) -> None:
    pairs = _part(census, "inside_each_other")
    count, shown = _number(pairs.get("count"), 0), _dicts(pairs.get("where"))
    shown = [pair for pair in shown if not _stands_in_rows({"role": f"{pair.get('one_role')} {pair.get('other_role')}"})]
    houses = sum(_number(model.get("count"), 0) for model in _dicts(census.get("models")) if model.get("kind") == "building")
    kit = any(pair.get("kind") == "building" for pair in shown) and count >= _limit("inside_kit_least") \
        and count >= houses * _limit("inside_kit")
    if shown and count >= _limit("inside") and not kit:
        # The same words every time, whichever of the two the game names first.
        shown = [pair if str(pair.get("one_role")) <= str(pair.get("other_role")) else
                 {**pair, "one_role": pair.get("other_role"), "other_role": pair.get("one_role"),
                  "at": pair.get("other_at") or pair.get("at"), "other_at": pair.get("at") if pair.get("other_at") else None}
                 for pair in shown]
        one = shown[0]
        first, second = _thing({"role": one.get("one_role")}), _thing({"role": one.get("other_role")})
        places = "; ".join(f"{pair.get('one_role')} and {pair.get('other_role')} at x, z = {pair.get('at')}"
                           + (f" and {pair['other_at']}" if pair.get("other_at") else "") for pair in shown[:6])
        fault(f"Two {_several(first)} stand inside each other{where}." if first == second else
              f"{_one(first).capitalize()} and {_one(second)} stand inside each other{where}.",
              f"Three quarters of the smaller one are inside the other: {places}. Keep the distance that model(role).width and "
              ".length ask for, or leave a place out when it is taken.", 2, "look")
    sunk = _number(census.get("sunk"), 0)
    if sunk:
        fault(f"{_whole(sunk)} {'figure is' if sunk == 1 else 'figures are'} stuck in the ground{where}.",
              f"{_whole(sunk)} characters stood more than a quarter of their height under the ground for some seconds. The "
              "ground of the host is flat at y = 0 and the feet of a model are at its own zero: set translation.y to 0.",
              2, "look")


def _unpainted(census: dict, where: str, fault: Any) -> None:
    """Boxes and balls of one colour that stand for things: a finished game has none, unless it is about them."""
    shapes = [one for one in _dicts(census.get("plain_shapes")) if _number(one.get("seen"), 0) >= _limit("plain")]
    if not shapes:
        return
    count = sum(int(_number(one.get("count"), 1)) for one in shapes)
    rows = "; ".join(f"{one.get('name') or 'a shape'} of {' x '.join(map(str, one.get('size') or []))} m, colour {one.get('colour')}, "
                     f"{_whole(_number(one.get('count'), 1))}x, one at x, z = {one.get('at')}" for one in shapes[:4])
    largest = f", the largest of {len(shapes)}" if len(shapes) > 4 else ""
    fault(f"{'One thing is only a plain shape' if count == 1 else 'Some things are only plain shapes'}{where}.",
          # The advice first: a long list may be cut at its end.
          "Put models of the list in the place of these shapes (another role, size or tint, or several together), or leave "
          "them out. A wall or floor only code can make, or a ball or cube the game is about, gets a picture: "
          '`base_color_texture: Some(assets.load("dex_road_stone.jpg"))`, also asphalt, dirt, snow. What is meant as light or as '
          f"a mark is `unlit` or see-through. Seen, lit and of one colour{largest}: {rows}.",
          2 if count >= _limit("plain_many") or _number(shapes[0].get("seen"), 0) >= _limit("plain_big") else 1, "look")


def _sounds(census: dict, where: str, kinds: set[str], fault: Any) -> None:
    silent, music_only = _number(census.get("silent_seconds")), _number(census.get("only_music_seconds"))
    seconds = _number(census.get("seconds"), 0.0)
    if silent is None:
        return
    most = _limit("silent_quiet" if "quiet" in kinds else "silent")
    heard = _part(census, "sounds")
    if _number(census.get("sounds_in_game")) == 0:
        fault("The game has no sound at all.", "The project has no sound files, so nothing can be played. This is no fault of "
              "the code: sounds have to be chosen and imported first.", 2, "sound")
    elif not heard and silent >= min(most, 2 * _limit("silent")):
        fault(f"Nothing is heard{where}.", f"Not one sound was loud enough to be heard in {_whole(seconds)} seconds. Start the "
              "surroundings with spawn_map or play_ambience, music with play_music, and check that DexVolume is not 0 and "
              "that the camera, which is the ear, is not too far away.", 2, "sound")
    elif silent >= most:
        fault(f"For {_whole(silent)} seconds nothing is heard{where}.",
              f"The longest stretch without any sound was {_whole(silent)} seconds (limit {_whole(most)}). Something quiet should "
              "always be there: play_ambience for the place, and music that comes back after a pause.", 1, "sound")
    elif music_only is not None and music_only >= _limit("only_music") and "quiet" not in kinds and _cast_moves(census):
        fault(f"Things happen{where}, but only music and wind are heard.",
              f"For {_whole(music_only)} seconds no sound came from anything that moved, although actors were moving. Steps and "
              "engines come from the host by itself when the models are characters and vehicles and near enough to the "
              "camera; add play_at for what the game does (doors, tools, orders, hits).", 1, "sound")


def _cast_moves(census: dict) -> bool:
    """Somebody of the game moves, not only passers-by and sheep far behind: those walk unheard."""
    actors = _part(census, "actors")
    return _number(actors.get("cast_moving_share", actors.get("moving_share")), 0) >= 0.1


def _speed(census: dict, where: str, fault: Any) -> None:
    fps, busy = _part(census, "fps"), _number(census.get("machine_busy"))
    mean, low = _number(fps.get("mean")), _number(fps.get("low"))
    if mean is None or low is None or (busy is not None and busy >= _limit("busy")):
        return
    if mean < _limit("jerky"):
        fault(f"On this computer the game runs slowly{where}: {_whole(mean)} pictures a second.",
              f"{mean:.0f} pictures a second on average, {low:.0f} in the slowest twentieth; {_whole(_number(census.get('things'), 0))} "
              f"models and {_whole(_number(census.get('shapes'), 0))} own shapes were in the world. Look for work done every "
              "frame that could be done twice a second (searching ways, comparing everybody with everybody, spawning and "
              "removing), for lights with shadows, and for things nobody sees.",
              2 if mean < _limit("jerky") * 0.6 else 1, "movement")
    elif low < _limit("stutter"):
        fault(f"The game stutters{where}.",
              f"{mean:.0f} pictures a second on average, but one in twenty takes longer than {1000 / max(low, 0.1):.0f} thousandths of "
              "a second. Something heavy happens at once: spread it over several frames.", 1, "movement")


def _stuck(census: dict, where: str, fault: Any) -> None:
    waiting = [one for one in _dicts(_part(census, "actors").get("stuck"))
               if not _GUARDS.search(str(one.get("who") or "")) and _number(one.get("seconds"), 0) >= _limit("stuck_seconds")
               and _number(one.get("metres"), 99.0) >= _limit("stuck_metres")]
    if not waiting:
        return
    worst = max(waiting, key=lambda one: _number(one.get("seconds"), 0))
    who, more = str(worst.get("who") or "somebody"), len(waiting) - 1
    line = "; ".join(f"{one.get('who')} at x, z = {one.get('at')} wants to go to {one.get('to') or 'its goal'}, "
                     f"{_whole(_number(one.get('metres'), 0))} m away, and stood still for {_whole(_number(one.get('seconds'), 0))} s"
                     for one in waiting[:6])
    also = f" and {more} more" if more else ""
    fault(f"{who}{also} should go somewhere{where} but {'stand' if more else 'stands'} still.",
          f"{line}. It has a goal and does not get nearer. Look for what blocks it: another unit parked in the way, a way that "
          "ends at a wall, a goal nobody can stand on. After 2 seconds without getting nearer search a new way around units "
          "too, let waiting friends step aside, and take the nearest free place when the goal is taken.", 2, "movement")


# All that code can do about words on a screen that DEX draws.
_SEND_LESS = ("DEX draws the screen and gives every text its place, so change only what your code sends: shorter words and numbers in "
              "hud.text, hud.title, hud.note, hud.rows and hud.say, hud.short(long, short) once for a name that has no room, fewer names "
              "of hud.mark close to each other, and "
              "hud.show(id, false) for what says nothing right now.")


def _screen(census: dict, where: str, told: Any, own_words: set[str] | None) -> None:
    """Words in each other's way and words that are cut. On a screen that DEX draws, only those the code sends are the coder's work."""
    hud = _part(census, "hud")
    pairs = [[str(text) for text in pair] for pair in hud.get("covered") or [] if isinstance(pair, list) and len(pair) == 2]
    for key, found, what, how, so, by_hand in (
            ("overlaps", pairs, "Some words on the screen lie on top of each other.", "pairs of texts cover each other",
             "lie on top of each other", "Put them into one box that arranges its children, or give each its own corner."),
            ("cut_text", [[str(text)] for text in hud.get("cut") or []], "Some words on the screen are cut off.",
             "texts run out of the window or of their " + ("box" if own_words is None else "plate"), "is cut off",
             "Give them room, let them wrap, or say it shorter. Test at 1280 x 720.")):
        count = _number(hud.get(key), 0)
        if count < _limit("text"):
            continue
        sent = {text for texts in found for text in texts if own_words is not None and not _is_own(text, own_words)}
        lines = [" and ".join(f"\"{_line(text)}\"" + (" (yours)" if text in sent else "") for text in texts)
                 for texts in found if not sent or sent & {*texts}][:5]
        listed = "; ".join(lines)
        # Which plate it is and how much has room: for whoever makes more room there, and for whoever says it shorter.
        rooms = [{"id": str(row.get("id") or ""), "text": str(row["text"]), "fits": int(_number(row.get("fits"), 0))}
                 for row in _dicts(hud.get("cut_in")) if row.get("text")][:8] if key == "cut_text" else []
        more = {"words": [row["text"] for row in rooms] or [text for texts in found for text in texts], "cut": rooms} if key == "cut_text" and found else {}
        if own_words is None:
            told("text")(what, f"{_whole(count)} {how}: {listed or 'which ones was not told'}. {by_hand}", 2, "hud")
        elif sent or not found:     # the advice first: a long list may be cut at its end
            told("text")(what, f"{_whole(count)} {how}. {_SEND_LESS}" + (f" Look at {listed}." if listed else "")
                         + "".join(f' In "{row["id"]}" {row["fits"]} letters have room, you send {len(row["text"])}.' for row in rooms[:3]
                                   if row["fits"] and not _is_own(row["text"], own_words)), 2, "hud", **more)
        else:
            told("fixed words")(f"On the screen{where}, {lines[0]} {so}.", f"{_whole(count)} {how}: {listed}. These words stand in the file of "
                                "the screen, so no code of the game can change them.", 2, "hud", no_code=True, **more)


def _is_own(text: Any, own_words: set[str]) -> bool:
    """The host writes some of them in capitals and ends one that is too long with three dots."""
    said = " ".join(str(text).lower().split())
    return said in own_words or len(said) > 5 and said.endswith("...") and any(word.startswith(said[:-3]) for word in own_words)


def _line(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()[:60]


def not_counted(census: Any) -> list[str]:
    """What this census cannot say, in plain words. For the report: this was not checked."""
    census = read(census)
    if census is None:
        return ["What stands in the world, who moves and what is heard could not be counted."]
    out = []
    if _number(census.get("seconds"), 0.0) < _limit("watched_seconds"):
        out.append("The map was looked at for too short a time to say much about it.")
    fps, busy = _part(census, "fps"), _number(census.get("machine_busy"))
    if _number(fps.get("mean")) is None:
        out.append("How fast the game runs was not measured.")
    elif busy is not None and busy >= _limit("busy"):
        out.append("How fast the game runs could not be judged: the computer was busy with something else.")
    if _number(fps.get("freeze"), 0) >= _limit("freeze"):
        out.append(f"The game stood still for {_whole(_number(fps.get('freeze')))} seconds once. Whether the game or the computer "
                   "was the reason is not known.")
    if _number(census.get("bare")) is None:
        out.append("How full the ground is could not be measured.")
    if not _number(_part(census, "actors").get("watched"), 0):
        out.append("Whether people and animals do something was not measured.")
    elif not _number(bodies.seen(census).get("watched"), 0):
        out.append("Whether everybody stands, sits and works as a body should was not looked at.")
    return out
