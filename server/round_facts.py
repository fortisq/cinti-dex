"""What a game says about itself, read without knowing the game.

The test player (round_player.py) only has GET /state and the names of the actions. This module turns
a state into flat facts, tells which moment it is (menu, playing, won, lost), how far the goal is, and
keeps a log of every change, so that round_proof.py can look up what was really seen.
"""

from __future__ import annotations

import bisect
import re
from functools import lru_cache
from typing import Any

CLOCKS = {"time", "elapsed", "tick", "frame", "clock", "uptime", "fps", "timer", "cooldown", "timestamp"}
_STOP = set("the a an of to in on at and or is are be with by for from it its when while if no not that this "
            "your you can has have as into than then there they their them will does do must may after before so "
            "own up".split())
_SAME = {
    "died": "die", "dies": "die", "dead": "die", "death": "die", "dying": "die", "lost": "lose", "loss": "lose",
    "defeat": "lose", "defeated": "lose", "won": "win", "wins": "win", "winning": "win", "victory": "win",
    "destruction": "destroy", "ammunition": "ammo", "hp": "health", "foe": "enemy", "foes": "enemy",
    "hostile": "enemy", "hostiles": "enemy", "opponent": "enemy", "opponents": "enemy", "enemies": "enemy",
    "metres": "distance", "meters": "distance", "metre": "distance", "meter": "distance", "dist": "distance",
    "backups": "backup", "men": "man", "lives": "life", "bodies": "body", "driven": "drive", "sent": "send",
    "reinforcement": "backup", "reinforcements": "backup", "shot": "shoot", "shots": "shoot", "flown": "fly", "flies": "fly", "held": "hold", "taken": "take",
}


OF_THE_HOST = frozenset({"phase", "round", "round_things", "pointer", "result", "hud", "continue", "levels", "level", "level_number", "map", "settings"})


def facts(state: Any) -> dict[str, Any]:
    """What the game itself says about its world, without the clocks and without what the host adds."""
    return {key: value for key, value in flat(state).items() if key.split("/")[0] not in OF_THE_HOST and not is_clock(key)}


@lru_cache(maxsize=None)
def stem(word: str) -> str:
    """One form for "secures", "secured" and "securing"; rough, but the same for state, action and check."""
    word = word.lower()
    word = _SAME.get(word, word)
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 4 and re.search(r"(ss|sh|ch|x|z)es$", word):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not re.search(r"(ss|us|is)$", word):
        word = word[:-1]
    for tail in ("ing", "ed"):
        if len(word) > len(tail) + 2 and word.endswith(tail) and re.search("[aeiouy]", word[:-len(tail)]):
            word = word[:-len(tail)]
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "ls":
                word = word[:-1]
            break
    return word[:-1] if len(word) > 3 and word.endswith("e") else word


@lru_cache(maxsize=8192)
def words(text: str) -> tuple[str, ...]:
    """The words of a sentence, a key or a name such as `zones_secured` or `GameOver`."""
    parts: list[str] = []
    for run in re.findall(r"[^\W\d_]+|\d+", str(text)):
        parts += re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", run) if run.isascii() and run.isalpha() else [run]
    return tuple(part.lower() for part in parts)     # a name in Russian or Japanese is a name too


@lru_cache(maxsize=8192)
def stems(text: str) -> frozenset[str]:
    return frozenset(stem(word) for word in words(text) if word not in _STOP)


def some(text: str) -> frozenset[str]:
    return frozenset(stem(word) for word in text.split())


OWN = some("my mine our player friendly ally hero")
FOE = some("enemy boss monster zombie alien invader raider bandit villain rival attacker guard")
HEALTH = some("health hp life armor armour shield hull hitpoint integrity")
SUPPLY = some("ammo fuel energy stamina mana oxygen water food battery")
THREAT = some("missile rocket torpedo incoming threat danger alarm fire burning poison bleeding leak lock drowning flood")
DONE = some("secured captured completed collected reached rescued delivered solved opened unlocked cleared "
            "conquered found repaired built finished planted harvested scored passed home saved")
FAR = some("distance")
FOE_ARMS = some("launcher turret trap")
GAIN = some("score points kill coin gold money lap checkpoint wave star gem collected delivered rescued combo")
# "card_size_percent": 100 is a setting and no goal that is reached.
SETTING = some("size volume brightness sensitivity zoom opacity scale contrast gamma width height speed loudness chance strength difficulty quality")
REST_OF = some("left remaining remain missing needed")
_WHOLE = some("total needed required target max maximum full goal all")
# Numbers that say nothing about winning: clocks, settings, things that only go round in circles.
_NOISE = some("cooldown second time fps volume speed angle heading rotation position x y z width height call "
              "ability setting loadout minimap drawn zoom camera seed price cost range radius weather")
_PLACE = some("near nearby inside marked seen visible spotted dot range way sight close around tracking")


NUMBERS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve".split(), range(13)))
NUMBERS.update(fifteen=15, twenty=20, thirty=30, forty=40, fortyfive=45, fifty=50, sixty=60, ninety=90, hundred=100)


def asked_for(text: str) -> dict[str, int]:
    """How many of what the objective wants: "Roll five hay bales home" -> {"hay": 5, "bal": 5, "hom": 5}."""
    out: dict[str, int] = {}
    said_words = words(text)
    for place, word in enumerate(said_words):
        count = int(word) if word.isdigit() else NUMBERS.get(word, 0)
        for near in said_words[place + 1:place + 4] if count > 1 else ():
            if near in _STOP or near in NUMBERS or near.isdigit() or is_clock(near):
                break
            out.setdefault(stem(near), count)
    return out


def number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def flat(state: Any, depth: int = 5) -> dict[str, Any]:
    """{"tanks/Tank 1/health": 80, "tanks/count": 4, "drone_position": (0.0, 5.0)}. List entries go by their name.

    A screen that DEX draws tells what is written on it ("hud", by hud.rs). Those are pictures of the same numbers with a
    clock and messages among them, so only which menu is open is a fact of the game."""
    out: dict[str, Any] = {}

    def walk(value: Any, key: str, left: int) -> None:
        if isinstance(value, dict):
            for name, item in value.items() if left else ():
                # "first_steps" come and go with the clock, whatever the player does (first_steps.rs). "ending" is about the whole game,
                # "saves" about what lies on the disk (long.rs).
                if key or name not in ("actions", "ready", "also_possible", "first_steps", "ending", "saves"):
                    walk(item, f"{key}/{name}" if key else str(name), left - 1)
        elif isinstance(value, (list, tuple)):
            if len(value) in (2, 3) and all(number(item) for item in value):
                out[key] = tuple(round(float(item), 1) for item in value)
                return
            out[key + "/count"] = len(value)
            if value and all(isinstance(item, dict) for item in value):
                for index, item in enumerate(value[:40], 1):
                    # A number of its own ("No 7") stays with it; its place in the list does not (`nameless`).
                    name = item.get("name") or item.get("id") or index
                    walk(item, f"{key}/{f'No {name}' if name is not index and str(name).isdigit() else name}", left - 1)
            elif value:
                out[key] = tuple(str(item) for item in value[:40])
        elif value is None or isinstance(value, (str, int, float, bool)):
            out[key] = value

    state = state if isinstance(state, dict) else {}
    screen = state.get("hud")
    if isinstance(screen, dict) and isinstance(screen.get("shows"), dict):
        state = {**state, "hud": {"screen": screen.get("screen")}}
    walk(state, "", depth)
    return out


def is_clock(key: str) -> bool:
    leaf = words(key.rsplit("/", 1)[-1])
    return bool(CLOCKS.intersection(leaf) or CLOCKS.intersection(words(key)) & {"cooldown"}
                or (leaf and leaf[-1] in ("seconds", "sec", "ms")))


def runs_up(key: str) -> bool:
    """A clock that never rests while the game goes on; a cooldown or a countdown stops by itself."""
    leaf = set(words(key.rsplit("/", 1)[-1]))
    return bool(key == "seconds" or leaf & {"time", "elapsed", "tick", "frame", "frames", "ticks", "clock", "uptime"}
                or "seconds" in leaf and leaf & {"round", "game", "played", "total", "running"}) \
        and not leaf & {"left", "remaining", "until", "cooldown", "countdown", "best", "limit", "max", "record", "fps"}


_PAGES = some("menu page screen window panel")
_PHASE = some("phase paused scene")
_OPEN = some("open current active name shown showing visible now hud ui game round main")


def _names_a_page(key: str, kinds: frozenset[str]) -> bool:
    """"screen", "open_menu" and "is_paused", but not "menu_music", "screen_shake" or "day_phase"."""
    return bool(stems(key) & kinds) and stems(key) <= kinds | _OPEN | _PHASE


def is_page(key: str) -> bool:
    """Which page of the menus is open, or whether the game is paused. That changes only because somebody did it."""
    return key == "hud/screen" or "/" not in key and _names_a_page(key, _PAGES | _PHASE)


def names_page(key: str) -> bool:
    """Only which page is open, not whether the game is paused or which phase it is in: a wave or a night begins by itself."""
    return key == "hud/screen" or "/" not in key and _names_a_page(key, _PAGES)


def drawn_page(state: Any) -> str | None:
    """The menu that is open on a screen that DEX draws ("play" while none is); None for a game that draws its own."""
    drawn = state.get("hud") if isinstance(state, dict) else None
    return " ".join(words(str(drawn.get("screen") or "play"))) if isinstance(drawn, dict) and isinstance(drawn.get("shows"), dict) else None


def page_of(state: Any) -> str | None:
    """The page of the menus that is open, by the name the game gives it ("play" while none is); None when it does not
    say. A screen that DEX draws always says it."""
    state = state if isinstance(state, dict) else {}
    found = [drawn_page(state)] + [value for key, value in state.items() if key != "hud" and _names_a_page(str(key), _PAGES)]
    return next((" ".join(words(value)) for value in found if isinstance(value, str) and words(value)), None)


def nameless(key: str) -> tuple[str, str] | None:
    """The group and the fact of somebody without a name: "launchers/2/health" -> ("launchers", "health"). He is only
    known by his place in a list, and that changes when the one before him dies or the list is sorted anew."""
    parts = key.split("/")
    place = next((index for index, part in enumerate(parts) if index and part.isdigit()), None)
    return ("/".join(parts[:place]), "/".join(parts[place + 1:])) if place else None


def said(key: str) -> str:
    """A key as words: "zones/Central Plaza/control_percent" -> "Central Plaza control percent"."""
    parts = [part for part in key.split("/") if part != "count"]
    named = 3 if len(parts) > 2 and re.fullmatch(r"(No )?\d+", parts[-2]) else 2   # "launchers 1 health", not "1 health"
    return " ".join(parts[-named:]).replace("_", " ")


# -- which moment is it -------------------------------------------------------

_PHASES = ("phase", "game_phase", "round_state", "outcome", "result", "game_state", "state", "status", "screen",
           "mode", "stage", "scene", "hud_screen")
ENDED = ("won", "lost", "draw", "over")     # "over": the round has ended, and the game does not say for whom
# A round has ended only when the text says nothing else: "2 cars finished" and "win 3 rounds" are news, not an end.
_NEUTRAL = r"(?:the|a|this|you|your|player|is|has|have|are|was|been|it|round|game|match|battle|race|fight|run|all)"
_TASK = r"(?:level|mission|stage|map|quest|objective|goal|area|zone|chapter)"
_ENDS = tuple((name, re.compile(rf"(?:(?:{_NEUTRAL}|{_TASK}) )*(?:{said})(?: (?:{_NEUTRAL}|{_TASK}))*")) for name, said in (
    ("lost", "lost|lose|loses|defeat|defeated|fail|failed|failure|dead|died|destroyed|busted|killed|eliminated"),
    ("won", rf"won|win|wins|winner|victory|victorious|success|succeeded|accomplished|escaped|survived|"
            rf"{_TASK} (?:is |was )?(?:completed?|cleared?|accomplished|won)"),
    ("draw", "stalemate|tie|tied|drawn"),
    ("over", "over|gameover|ended|end|finished|finish|completed?|cleared?|done")))
_RESULTS = ("result", "outcome", "round_result", "game_result", "match_result")
_WINNERS = ("winner", "won_by", "victor", "winning_side", "winner_name")
_SIDES = ("player_side", "player_color", "player_colour", "your_side", "your_color", "my_side", "my_color", "you_play",
          "player_team", "player_name", "you_are", "i_am")
_ME = set("player you your my our me human us we friendly friendlies ally allies hero self 1 one the side team".split())
_THEM = set("enemy enemies opponent opponents ai cpu computer rival rivals foe foes boss monster monsters bot bots "
            "invaders attackers aliens zombies".split())
_NOBODY = set("none nobody null undecided no open pending unknown".split())
_MOMENTS = (
    ("pause", re.compile(r"\bpaused?\b")),
    ("menu", re.compile(r"\b(menu|title|select|lobby|briefing|intro|loadout|settings|options|credits|splash|"
                        r"not started|waiting to start|start screen|loading)\b")),
    ("play", re.compile(r"\b(play|plays|playing|running|run|battle|fight|fighting|in game|ingame|active|round|"
                        r"mission|racing|combat|night|day|exploring|alive|started|going on)\b")),
)
_FLAGS = (("pause", ("paused", "is_paused")),
          ("lost", ("lost", "defeat", "defeated", "player_dead", "has_lost", "game_lost")),
          ("won", ("won", "victory", "win", "has_won", "level_complete", "game_won")),
          ("over", ("game_over", "round_over", "finished", "is_over")))


def place_key(name: Any) -> frozenset[str]:
    """Two names of the same map give the same key, in every alphabet."""
    return stems(str(name)) or frozenset({str(name).strip().lower()})


def holds(key: str, group: frozenset[str]) -> bool:
    """`key` is somebody's health or ammunition, not the way to a place that is called "Fuel Store"."""
    return bool(stems(key.rsplit("/", 1)[-1]) & group) and not stems(key) & (FAR | _PLACE)


def _whose(who: tuple[str, ...], state: dict) -> str | None:
    """Somebody has won. Was it the player? "over" when nobody can tell ("black" in a game that names no colours)."""
    named = set(who)
    if not named or named <= _NOBODY:
        return None
    if named <= {"draw", "tie", "both"}:
        return "draw"
    mine = {word for key in _SIDES if isinstance(state.get(key), str) for word in words(state[key])}
    if mine:
        return "won" if named & mine or named <= _ME else "lost"
    return "won" if named <= _ME else "lost" if named & _THEM and not named & (_ME - {"the", "side", "team"}) else "over"


def _ending(text: str, state: dict, plain: bool = False) -> str | None:
    """How the round ended, when this text says that it has: `plain` for a field that is only about the result."""
    if plain and text == "draw" or re.search(r"\b(a draw|draw game|game drawn)\b", text):
        return "draw"
    who = re.fullmatch(r"(.+?) (?:has |have )?(?:wins?|won|victory|victorious)(?: the)?(?: (?:round|game|match|battle|race))?", text)
    if who and not re.fullmatch(rf"(?:(?:{_NEUTRAL}|{_TASK}) ?)+", who[1]) and len(who[1].split()) < 4:
        return _whose(tuple(who[1].split()), state)
    return next((name for name, pattern in _ENDS if pattern.fullmatch(text)), None)


def _nobody_left(state: dict) -> bool:
    """The player's own health or lives are at zero."""
    player = state.get("player") if isinstance(state.get("player"), dict) else {}
    facts = [player.get(key) for key in ("health", "hp", "lives")] + [
        state.get(key) for key in ("health", "hp", "lives", "player_health", "player_hp")]
    facts = [value for value in facts if number(value)]
    return player.get("dead") is True or player.get("alive") is False or bool(facts) and min(facts) <= 0


def moment(state: Any) -> str | None:
    """menu, play, pause, or how the round ended (ENDED), as the game itself says it; None when it does not say.

    "won" and "lost" are only said when the game says it of the player. "Finished", "completed" and "game over" alone
    are "over": the round has ended, and nobody may read a victory into it.
    """
    if not isinstance(state, dict):
        return None
    texts = {key: " ".join(words(state[key])) for key in (*_RESULTS, *_PHASES) if isinstance(state.get(key), str)}
    page = drawn_page(state) or "play"
    if any(state.get(flag) is True for flag in _FLAGS[0][1]) or any(
            _MOMENTS[0][1].search(texts[key]) for key in _PHASES if key in texts) \
            or re.fullmatch(r"(the )?(paused?|pausing)( (menu|screen|page|game))?|are you sure", page):      # the question of flow.rs
        return "pause"
    if state.get("phase") == "ending" and page == "the end":        # the ending of the whole game, which the host shows (ending.rs)
        return "menu"
    ends = [name for name, flags in _FLAGS[1:] if any(state.get(flag) is True for flag in flags)]
    ends += [end for key, text in texts.items() for end in [_ending(text, state, key in _RESULTS)] if end]
    going = next((name for text in (texts[key] for key in _PHASES if key in texts) if not _ending(text, state)
                  for name, pattern in _MOMENTS[1:] if pattern.search(text)), None)
    if ends or going is None:
        winner = next((end for key in _WINNERS if isinstance(state.get(key), (str, bool)) and state[key] is not True
                       for end in [_whose(words(state[key]), state)] if end), None)
        if winner and (winner != "over" or not ends):
            return winner
    for name in ("lost", "won", "draw"):
        if name in ends:
            return name
    if ends:
        return "lost" if _nobody_left(state) else "over"
    # A screen that DEX draws always knows which menu is open, also when the game goes on calling itself "Playing", or
    # calls it by a word nobody here knows ("Titelbild"). A market or a bag that opens while playing is no such menu.
    if page != "play" and going in (None, "play"):
        shown = _ending(page, state, True) or ("menu" if _MOMENTS[1][1].search(page) else None)
        if shown:
            return shown
    if going:
        return going
    player = state.get("player")
    if isinstance(player, dict) and player.get("dead") is True:
        return "lost"
    return None


def map_of(state: Any) -> str | None:
    """The name of the map that is being played."""
    for key in ("map", "level", "battlefield", "mission", "stage", "area", "track", "map_name", "level_name", "world"):
        value = state.get(key) if isinstance(state, dict) else None
        if isinstance(value, dict):
            value = value.get("name")
        if isinstance(value, bool) or value in (None, ""):
            continue
        if isinstance(value, (str, int)):
            return str(value) if isinstance(value, str) else f"{key.split('_')[0]} {value}"
    return None


def reason_of(state: Any) -> str:
    """What the game gives as the reason why a round ended."""
    found = [str(value) for key, value in (state.items() if isinstance(state, dict) else ())
             if isinstance(value, str) and re.search(r"reason|cause|killed_by|message|result_text", str(key)) and value]
    return found[0][:120] if found else ""


# -- how far is the goal ------------------------------------------------------

def _share(key: str, value: float, now: dict[str, Any], wholes: set[str]) -> float | None:
    """3 of 5: the number next to its whole ("zones_secured" and "zones_total"), which goes into `wholes`."""
    head, _, leaf = key.rpartition("/")
    mine = stems(leaf)
    if mine & _WHOLE:
        return None
    for other, whole in now.items():
        if other == key or not number(whole) or whole <= 0 or other.rpartition("/")[0] != head:
            continue
        theirs = stems(other.rpartition("/")[2])
        if theirs & _WHOLE and (theirs - _WHOLE) & mine and value <= whole * 1.001:
            wholes.add(other)
            return value / whole
    return None


def standing(now: dict[str, Any], first: dict[str, Any], wish: frozenset[str] = frozenset(),
             asked: dict[str, int] | None = None) -> dict[str, float | None]:
    """How the round stands, each from 0 to 1: `goal` reached, `foe` beaten, `own` side alive, `near` the goal.

    `first` holds the largest value of every number in this round, `wish` the words of the objective,
    `asked` how many of what it wants.
    """
    goal: list[tuple[float, float]] = []
    foe: list[float] = []
    own: list[float] = []
    near: list[float] = []
    wholes: set[str] = set()
    left: dict[str, tuple[float, float]] = {}
    for key, value in now.items():
        if isinstance(value, bool):
            if "/" in key and stems(key.rsplit("/", 1)[-1]) & DONE:
                goal.append((float(value), 1.0))
            continue
        if not number(value) or is_clock(key):
            continue
        leaf, every = stems(key.rsplit("/", 1)[-1]), stems(key)
        top = max(float(first.get(key) or 0), float(value))
        if leaf & _NOISE:
            continue
        share = _share(key, float(value), now, wholes)
        if (share is None and "/" not in key and leaf & (DONE | GAIN) and not leaf & (_WHOLE | REST_OF)
                and leaf & (asked or {}).keys()):
            share = min(1.0, value / max(asked[word] for word in leaf & asked.keys()))
        if top <= 0 and share is None:
            continue
        top = top or 1.0
        if leaf & FAR:
            if not every & (THREAT | FOE_ARMS):
                near.append(1 - min(1.0, float(value) / top))
            continue
        is_foe, is_own = bool(every & FOE), bool(every & OWN)
        if leaf & HEALTH:
            if not every & FOE_ARMS:
                (foe.append(1 - value / top) if is_foe else own.append(value / top))
            continue
        if leaf & SUPPLY:
            continue
        if is_foe and not is_own:
            # "enemies near you" comes and goes; only what is left of them counts.
            if not every & _PLACE and not leaf & GAIN and ("/" not in key or key.endswith("/count")):
                foe.append(1 - value / top)
            continue
        if is_own:
            if leaf & (REST_OF | {"count"}) or "/" not in key:
                own.append(value / top)
            continue
        weight = 1.0 + (1.0 if every & wish else 0.0)
        if share is not None:
            goal.append((share, 3 * weight))
        elif leaf & some("percent progress fraction control completion") and not leaf & SETTING:
            goal.append((min(1.0, value / (100 if top > 1.001 else 1)), weight))
        elif leaf & some("backup spare reserve"):
            own.append(value / top)
        elif leaf & REST_OF:
            if "/" in key:
                own.append(value / top)
            else:
                left[key] = (1 - value / top, 0.5 * weight)
        elif leaf & GAIN and value > 0:
            goal.append((value / (value + 10.0), 0.5))
    goal += [part for key, part in left.items() if key not in wholes]   # "gold_needed" may be the whole of "gold"
    heavy = sum(weight for _, weight in goal)
    return {"goal": sum(part * weight for part, weight in goal) / heavy if heavy else None,
            "foe": sum(foe) / len(foe) if foe else None,
            "own": sum(own) / len(own) if own else None,
            "near": max(near) if near else None}


def points(stand: dict[str, float | None]) -> float:
    """One number that rises when a round goes well."""
    parts = [(stand[name], weight) for name, weight in (("goal", 0.6), ("foe", 0.3), ("near", 0.1))
             if stand.get(name) is not None]
    heavy = sum(weight for _, weight in parts)
    return (sum(value * weight for value, weight in parts) / heavy if heavy else 0.0) + 0.1 * (stand.get("own") or 0.0)


def progress(stand: dict[str, float | None]) -> float | None:
    for name in ("goal", "foe", "near"):
        if stand.get(name) is not None:
            return round(min(1.0, max(0.0, stand[name])), 2)
    return None


# -- everything that was seen -------------------------------------------------

class Log:
    """Every change of every fact with its time, every action, every round."""

    def __init__(self) -> None:
        self.now: dict[str, Any] = {}
        self.at = 0.0
        self.series: dict[str, list[tuple[float, Any]]] = {}
        self.acts: list[dict] = []      # {"at","name","about","round","own": {key: (old, new)}}
        self.rounds: list[dict] = []    # {"map","from","to","result","reason"}
        self.frozen_since = 0.0         # nothing but clocks has changed since then
        self.often: dict[str, int] = {}     # how often each kind of fact ("tanks/health") has changed
        self.clocks: dict[str, tuple[int, float]] = {}   # clocks that count up: how often they did, and when last
        self.excused = -1.0             # until then it stood still because of the tester himself (left_open.py)

    def see(self, at: float, facts: dict[str, Any]) -> None:
        moved = False
        for key, value in facts.items():
            line = self.series.get(key)
            if line is None:
                self.series[key] = [(at, value)]
                moved = True
            elif line[-1][1] != value:
                line.append((at, value))
                kind = kind_of_fact(key)
                self.often[kind] = self.often.get(kind, 0) + 1
                moved = moved or not is_clock(key)
                if runs_up(key) and number(value) and number(line[-2][1]) and value > line[-2][1]:
                    self.clocks[key] = (self.clocks.get(key, (0, 0.0))[0] + 1, at)
        for key in self.now.keys() - facts.keys():
            if self.series[key][-1][1] is not None:
                self.series[key].append((at, None))
                moved = True
        if moved:
            self.frozen_since = at
        self.now, self.at = facts, at

    def excuse(self, at: float) -> None:
        """Until now something was open that the tester had opened. That the game waited for him says nothing against it."""
        self.excused = max(self.excused, at)
        self.frozen_since = max(self.frozen_since, at)

    def clock_stands(self, seconds: float) -> bool:
        """A clock of the game ran before and has not moved for so long: the game itself has stopped."""
        ran = [at for key, (times, at) in self.clocks.items() if times >= 3 and number(self.now.get(key))]
        return bool(ran) and self.at - max(*ran, self.excused) >= seconds

    def clock_ran(self, start: float, end: float) -> float | None:
        """For how much of this time a clock of the game ran, 0 to 1. None when it has none, or when the time is too short to tell."""
        if end - start < 10:
            return None
        found = []
        for key, (times, _at) in self.clocks.items():
            old, new = self.value(key, start), self.value(key, end)
            if times >= 3 and number(old) and number(new) and new >= old:
                found.append((new - old) / (end - start))
        return max(found, default=None)

    def value(self, key: str, at: float) -> Any:
        """What the fact was at that time."""
        line = self.series.get(key) or []
        place = bisect.bisect_right(line, at, key=lambda item: item[0])
        return line[place - 1][1] if place else None

    def between(self, key: str, start: float, end: float) -> list[tuple[float, Any]]:
        line = self.series.get(key) or []
        return line[bisect.bisect_right(line, start, key=lambda item: item[0]):
                    bisect.bisect_right(line, end, key=lambda item: item[0])]

    def busy(self, start: float, end: float) -> set[str]:
        """The facts that changed in that time."""
        return {key for key, line in self.series.items()
                if line[-1][0] > start and self.between(key, start, end)}

    def _group(self, key: str, at: float) -> list:
        """This fact of everybody without a name in the same list, at that time."""
        group, leaf = nameless(key) or ("", "")
        return [value for other in self.series if other.startswith(group + "/") and nameless(other) == (group, leaf)
                for value in [self.value(other, at)] if value is not None]

    def _only_moved_up(self, key: str, at: float, end: float) -> bool:
        """Nobody changed: somebody else has taken this place in a list of things without names. True as well when more
        than one of them changed, because then nobody can say who is who."""
        if nameless(key) is None:
            return False
        before, after = self._group(key, at), self._group(key, end)
        for value in list(before):
            if value in after:
                before.remove(value)
                after.remove(value)
        old, new = self.value(key, at), self.value(key, end)
        return not (before == [old] and after == [new])

    def flickers(self, at: float, end: float, gone: bool = False) -> dict[str, tuple[Any, Any]]:
        """What was different at any moment after `at`, even when it is as before again. ``gone``: also what is not there any more, a card
        that was taken back at a table; in a battle things vanish all the time."""
        out = {}
        for key in self.busy(at, end):
            if self._only_moved_up(key, at, end):
                continue
            old, new = self.value(key, at), next((new for _, new in self.between(key, at, end)
                                                  if new != self.value(key, at)), None)
            if not is_clock(key) and (new is not None or gone) and not (number(old) and number(new) and abs(old - new) < 0.05):
                out[key] = (old, new)
        return out

    def _pressed_twice(self, key: str, at: float, before: float) -> bool:
        """Somebody buys seeds, and buys seeds again: the number did not move by itself the first time. Every change just before
        came while the game was handling an action that names this fact, and the action at `at` names it too."""
        named = [(act["at"], act["at"] + (act["entry"].get("waited") or 0.0) + 0.3) for act in self.acts
                 if at - before - 5.0 < act["at"] <= at and "waited" in act["entry"]
                 and stems(key.rpartition("/")[2]) & (stems(act["name"]) | stems(act["about"]))]
        return bool(named) and named[-1][0] == at and all(
            any(start <= when <= stop for start, stop in named[:-1]) for when, _ in self.between(key, at - before, at))

    def caused(self, at: float, end: float, before: float = 2.0) -> dict[str, tuple[Any, Any]]:
        """What changed after `at` and was not already changing by itself just before.

        In a battle some health changes all the time. Such a fact only counts when clearly more of
        its kind change now than usual. The open page of a menu never changes by itself, however often
        somebody turns the pages.
        """
        out = {}
        moved = self.busy(at, end)
        kinds: dict[str, int] = {}
        for key in moved:
            kinds[kind_of_fact(key)] = kinds.get(kind_of_fact(key), 0) + 1
        restless = {key for key in self.busy(at - before, at) if not self._pressed_twice(key, at, before)}
        for key in moved:
            usual = self.often.get(kind_of_fact(key), 0) * (end - at) / max(self.at, 20.0)
            if not is_page(key) and (key in restless or usual > 0.35 and kinds[kind_of_fact(key)] < 3 * usual + 1):
                continue
            if is_clock(key) or self._only_moved_up(key, at, end):
                continue
            old, new = self.value(key, at), self.value(key, end)
            if old == new or (number(old) and number(new) and abs(old - new) < 0.05):
                continue
            out[key] = (old, new)
        return out


@lru_cache(maxsize=None)
def kind_of_fact(key: str) -> str:
    """"tanks/Tank 1/health" and "tanks/Tank 2/health" are of one kind."""
    parts = key.split("/")
    return f"{parts[0]}/{parts[-1]}" if len(parts) > 2 else key


def told(value: Any) -> str:
    """A value as a person would write it down."""
    if isinstance(value, float):
        return f"{value:.1f}".rstrip("0").rstrip(".")
    if isinstance(value, tuple):
        return "(" + ", ".join(told(item) for item in value[:4]) + ")"
    if value is None or isinstance(value, bool):
        return {None: "nothing", True: "yes", False: "no"}[value]
    return str(value)[:60]


def change_words(key: str, old: Any, new: Any) -> str:
    if isinstance(old, tuple) and isinstance(new, tuple) and told(old) == told(new) and len(old) != len(new):
        return f"{said(key)}: {len(old)} -> {len(new)}"         # only the first four of a list are told, and those are the same
    return f"{said(key)}: {told(old)} -> {told(new)}"
