"""The game template: one JSON document that the whole build reads.

The chat fills it in, the user approves it once, and from then on every build
agent works from it, so nobody has to ask a question while the game is made.
This module owns its shape, the rules for changing it (`apply_patch`), what is
still open (`missing`), how it reads for people (`view`, `to_markdown`) and for
agents (`brief`), and how it becomes the document the DEX builders need
(`to_blueprint`).
"""

from __future__ import annotations

import importlib.util
import math
import re
import unicodedata
from copy import deepcopy
from typing import Any, Callable

import engine_catalog
import game_kinds
import look_choice
import model_catalog
import template_life
from dex_util import utcnow

SCHEMA = "cinti-dex.game-template/1"
HAS_SOUND = importlib.util.find_spec("sound_finder") is not None  # who puts sounds into the games, once it is there

SECTIONS = [
    {"key": "idea", "title": "The idea", "required": True},
    {"key": "play", "title": "How you play", "required": True},
    {"key": "world", "title": "The world", "required": True},
    {"key": "cast", "title": "Who and what is in it", "required": True},
    {"key": "features", "title": "What it can do", "required": True},
    {"key": "screen", "title": "What you see on screen", "required": True},
    {"key": "look", "title": "The look", "required": True},
    {"key": "sound", "title": "Sound", "required": True},
    {"key": "trailer", "title": "Trailer and fly-through", "required": True},
    {"key": "limits", "title": "Not in this version", "required": True},
    {"key": "tech", "title": "How it's built", "required": True},
    {"key": "choices", "title": "Decisions", "required": False},
]

PICTURES_NEEDED = 3
MOST_CHOICES = 60           # lines under Decisions

# Stored value -> how it reads for people. The values are the blueprint's own.
PERSPECTIVES = {
    "first_person": "Seen through your own eyes",
    "third_person": "Seen from close behind",
    "isometric": "Seen from above at an angle",
    "top_down": "Seen straight from above",
    "side_scroller": "Seen from the side",
    "rts": "Seen from high above, like a strategy game",
    "mixed": "More than one point of view",
    "other": "Its own kind of view",
}
# How the test plays it: nobody moves on a chess board, and in a battle that is a fault. Which kind of game it is stands in
# the part "kind" (game_kinds, 14 of them), and each of those says with "template" which of these six it is.
KINDS = {
    "world": "A world with people or enemies in it",
    "side": "A world seen from the side",
    "race": "A race",
    "board": "A board, cards or a puzzle",
    "story": "A story to read and to decide",
    "builder": "The player builds something up",
}
PLAYERS = {
    "single": "One player",
    "local_coop": "Players together on one PC",
    "online_coop": "Players together online",
    "competitive": "Players against each other",
    "mmo": "Many players in one online world",
}
_PERSPECTIVE_WORDS = (
    ("first_person", {"first", "1st", "fps", "cockpit"}),
    ("third_person", {"third", "3rd", "behind", "shoulder"}),
    ("isometric", {"isometric", "iso", "angle"}),
    ("top_down", {"top", "topdown", "overhead", "above"}),
    ("side_scroller", {"side", "scroller", "sidescroller", "platformer"}),
    ("rts", {"rts", "strategy"}),
    ("mixed", {"mixed", "several", "both"}),
)
_KIND_WORDS = (
    ("side", {"side", "platformer", "sidescroller"}),
    ("race", {"race", "races", "racing", "racer"}),
    ("board", {"board", "card", "cards", "puzzle"}),
    ("story", {"story", "novel", "text"}),
    ("builder", {"builder", "building", "build", "tycoon", "management"}),
    ("world", {"world", "people", "enemies", "action", "battle"}),
)
_DETAIL_WORDS = (   # see look_choice
    ("mixed", {"mixed", "mix", "mid", "midpoly"}),
    ("low_poly", {"low", "lowpoly", "poly", "cartoon", "simple"}),
    ("realistic", {"realistic", "photorealistic", "real"}),
)
_PLAYER_WORDS = (
    ("single", {"single", "singleplayer", "solo"}),
    ("mmo", {"mmo", "mmorpg", "massive"}),
    ("competitive", {"competitive", "versus", "vs", "pvp", "1v1"}),
    ("local_coop", {"local", "couch", "split", "splitscreen"}),
    ("online_coop", {"online", "coop", "op", "multiplayer", "together"}),
    ("single", {"one", "1"}),
)


# ---------------------------------------------------------------------------
# Cleaning what the AI (or anybody) sends
# ---------------------------------------------------------------------------
# A cleaner takes any JSON value and returns the clean one, or None when it is
# unusable; None means "keep what is already there".

def _clip(text: str, limit: int, *, sentences: bool = False) -> str:
    """At most `limit` characters, cut at a word; with `sentences` after the last whole one, when most of the text is before it."""
    if len(text) <= limit:
        return text
    if sentences and (whole := re.match(r".*[.!?](?=\s)", text[:limit + 1], re.S)) and len(whole[0]) * 2 > limit:
        return whole[0]
    cut = text[:limit - 3]
    return (cut.rsplit(" ", 1)[0] or cut).rstrip(" ,.;:-") + "..."


def _text(limit: int) -> Callable[[Any], str | None]:
    def clean(value: Any) -> str | None:
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            return None
        return _clip(" ".join(str(value).split()), limit, sentences=True)
    return clean


def _many(count: int, clean_one: Callable[[Any], Any]) -> Callable[[Any], list | None]:
    """A list of at most `count` clean entries; unusable entries are left out."""
    def clean(value: Any) -> list | None:
        if isinstance(value, str):
            value = value.splitlines()
        elif isinstance(value, dict):
            value = [value]
        if not isinstance(value, (list, tuple)):
            return None
        out = [item for item in map(clean_one, value) if item]
        return out[:count] if out or not value else None
    return clean


def _texts(count: int, limit: int) -> Callable[[Any], list | None]:
    return _many(count, _text(limit))


def _row(first: str, second: str, fields: dict[str, tuple[Any, Callable]]):
    """One record. Plain text such as "Tank: slow and tough" fills two fields."""
    def clean(value: Any) -> dict | None:
        if isinstance(value, str):
            head, _, tail = re.sub(r"\s+[-\u2013]\s+", ": ", value, count=1).partition(": ")
            value = {first: head, second: tail}
        if not isinstance(value, dict):
            return None
        row = {}
        for key, (default, clean_field) in fields.items():
            raw = value.get(key)
            cleaned = None if raw is None else clean_field(raw)
            row[key] = deepcopy(default) if cleaned is None else cleaned
        return row if row[first] else None
    return clean


def _pick(words: tuple, fallback: str | None = None) -> Callable[[Any], str | None]:
    """The first value whose words appear in the text; "" clears the field."""
    def clean(value: Any) -> str | None:
        if not isinstance(value, str):
            return None
        found = set(re.findall(r"[a-z0-9]+", value.lower()))
        if not found:
            return ""
        return next((name for name, known in words if known & found), fallback)
    return clean


# What it takes to play like this, in server/game_systems.json. Until it is there everybody plays alone, whatever a template says.
_TOGETHER = {"local_coop": "same_pc", "online_coop": "friends_online", "competitive": "friends_online", "mmo": "online_world"}


def _players(value: Any) -> str | None:
    mode = _pick(_PLAYER_WORDS)(value)
    if mode not in _TOGETHER:
        return mode
    import standards                    # it reads templates itself

    return mode if standards.possible(_TOGETHER[mode]) else "single"


def _count(value: Any) -> int | None:
    match = re.search(r"\d+", str(value))
    return max(1, min(999, int(match.group()))) if match else None


def _yes(value: Any) -> bool:
    return str(value).strip().lower() not in ("false", "no", "0", "none", "")


def _hex(value: Any) -> str | None:
    digits = str(value).strip().lstrip("#").lower()
    if re.fullmatch(r"[0-9a-f]{3}", digits):
        digits = "".join(c * 2 for c in digits)
    return f"#{digits}" if re.fullmatch(r"[0-9a-f]{6}", digits) else None


def _who(value: Any) -> str:
    return "you" if str(value).strip().lower() in ("you", "user", "player") else "DEX"


def _asset(value: Any) -> dict | None:
    return deepcopy(value) if isinstance(value, dict) and value else None


def _role(text: str) -> str:
    # No underscore: the importers read "tank_walk" as the walk clip of "tank".
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:40].strip("-")


_CONTROL = _row("press", "does", {"press": ("", _text(60)), "does": ("", _text(200))})
_STEP = _row("do", "press", {"do": ("", _text(160)), "press": ("", _text(60)), "done": ("", _text(160))})
_MAP = _row("name", "about", {
    "name": ("", _text(80)), "about": ("", _text(800)), "english": ("", _text(200)),
    "objective": ("", _text(600)), "layout": ("", _text(2400)), "weather": ("", _text(300))})
_CAST = _row("name", "about", {
    "role": ("", _text(60)), "name": ("", _text(80)), "about": ("", _text(600)),
    "behaviour": ("", _text(1200)), **{key: ("", _text(300)) for key in template_life.REACTIONS},
    "look": ("", _text(500)), "count": (1, _count), "asset": (None, _asset), "english": ("", _text(120))})


def _in_short(row: dict | None) -> dict | None:
    """"english" only stands in templates that are written in another language."""
    if row and not row["english"]:
        del row["english"]
    return row


def _map_item(value: Any) -> dict | None:
    return _in_short(_MAP(value))
_FEATURE = _row("name", "about", {
    "name": ("", _text(100)), "about": ("", _text(1600)),
    "done_when": ([], _texts(8, 400)), "must": (True, _yes)})
_COLOUR = _row("hex", "name", {"name": ("", _text(40)), "hex": ("", _hex)})
_CHOICE = _row("question", "answer", {
    "question": ("", _text(240)), "answer": ("", _text(600)), "by": ("DEX", _who)})


def _cast_item(value: Any) -> dict | None:
    if isinstance(value, dict) and not value.get("name"):
        value = {**value, "name": str(value.get("role") or "").replace("-", " ").capitalize()}
    return _in_short(_CAST(value))


def _colour(value: Any) -> dict | None:
    row = _COLOUR({"hex": value} if isinstance(value, str) else value)
    if row and not row["name"]:
        row["name"] = row["hex"]
    return row


RULES_ROOM = 4000        # letters for one part of the rules: all moves of chess with their exceptions are about 1500
_RULE = _row("name", "moves", {"name": ("", _text(80)), **{key: ("", _text(RULES_ROOM)) for key in game_kinds.RULE_PARTS}})
# What a level may say beside its name and what happens in it; game_levels fills in the rest. Not there when nobody has said it.
_OF_A_LEVEL = {"map": _text(80), "goal": _text(200), "light": _text(120), "new": _text(160), "strength": _count}
_LEVEL_ROW = _row("name", "about", {"name": ("", _text(80)), "about": ("", _text(800)), "count": (1, _count), **{key: ("", clean) for key, clean in _OF_A_LEVEL.items()}})
_PRICE = _row("name", "price", {"name": ("", _text(80)), "price": ("", _text(160))})


def _rule(value: Any) -> dict | None:
    """The rules of one game. When there is only one, nobody repeats its name."""
    if isinstance(value, dict) and not value.get("name") and any(value.get(key) for key in game_kinds.RULE_PARTS):
        value = {**value, "name": "The game"}
    return _RULE(value)


def _level(value: Any) -> dict | None:
    """One level or a group of them. What nobody has said about it is not there."""
    row = _LEVEL_ROW(value)
    return row and {key: said for key, said in row.items() if said or key not in _OF_A_LEVEL}


def _price(value: Any) -> dict | None:
    row = _PRICE(value)
    return row if row and row["price"] else None


def _choice(value: Any) -> dict | None:
    row = _CHOICE(value)
    return row if row and row["answer"] else None


# section -> field -> (empty value, cleaner). This is the template's shape.
FIELDS: dict[str, dict[str, tuple[Any, Callable]]] = {
    "idea": {"name": ("", _text(80)), "one_line": ("", _text(240)),
             "pitch": ("", _text(1600)), "feels_like": ([], _texts(8, 120))},
    "play": {"loop": ([], _texts(12, 320)), "controls": ([], _many(24, _CONTROL)),
             "camera": ("", _text(800)), "win": ("", _text(600)), "lose": ("", _text(600)),
             "beats": ([], _texts(6, 400)), "first_steps": ([], _many(5, _STEP))},
    "world": {"setting": ("", _text(1000)), "maps": ([], _many(8, _map_item)), "life": ([], _texts(5, 300))},
    "cast": {"items": ([], _many(24, _cast_item))},
    "features": {"items": ([], _many(20, _FEATURE))},
    # wishes: what the person said about the picture of the screen, in their own words, for hud_step; not there when empty
    "screen": {"hud": ([], _texts(16, 300)), "menus": ([], _texts(12, 400)), "wishes": ([], _texts(24, 300))},
    "look": {"style": ("", _text(800)), "mood": ("", _text(500)), "light": ("", _text(500)),
             "palette": ([], _many(12, _colour)), "pictures": ([], _texts(24, 40)),
             "detail": ("", _pick(_DETAIL_WORDS))},      # which look they chose; not there when nobody has said it
    "sound": {"music": ("", _text(600)), "effects": ([], _texts(20, 200))},
    "trailer": {"hook": ("", _text(200)), "moments": ([], _texts(10, 400)),
                "end_line": ("", _text(200)), "flythrough": ("", _text(1200))},
    "limits": {"items": ([], _texts(20, 320))},
    "tech": {"engine": ("", _pick(tuple((name, {name}) for name in engine_catalog.ENGINES))),
             "engine_why": ("", _text(300)), "players": ("", _players),
             "perspective": ("", _pick(_PERSPECTIVE_WORDS, "other")),
             "kind": ("", _pick(_KIND_WORDS))},      # not there when nobody has said it, see _only_when_told
    "choices": {"items": ([], _many(MOST_CHOICES, _choice))},
    # What only this kind of game has, see game_kinds; the whole part is not there when nobody has said which kind it is.
    "kind": {"id": ("", game_kinds.clean), "also": ("", game_kinds.clean),
             "rules": ([], _many(6, _rule)), "levels": ([], _many(40, _level)), "story": ("", _text(4000)), "ending": ("", _text(2000)),
             "prices": ([], _many(24, _price)), "difficulty": ("", _text(1600))},
}


def new() -> dict:
    """An empty template."""
    return _complete({})


def _complete(template: dict | None) -> dict:
    """A clean copy in which every section and field exists, so readers need no checks."""
    source = template if isinstance(template, dict) else {}
    out: dict[str, Any] = {"schema": SCHEMA}
    for section, fields in FIELDS.items():
        values = source.get(section)
        values = values if isinstance(values, dict) else {}
        out[section] = {}
        for key, (empty, clean) in fields.items():
            raw = values.get(key)
            value = None if raw is None else clean(raw)
            out[section][key] = deepcopy(empty) if value is None else value
    _settle_cast(out["cast"]["items"], [])
    out["updated_at"] = source.get("updated_at") or utcnow()
    return _only_when_told(out)


def _only_when_told(template: dict) -> dict:
    """The fields that are only there when they hold something. So a template from before them stays the same, and so does
    the fingerprint by which a build knows what it was made from."""
    if not template["screen"].get("wishes"):
        template["screen"].pop("wishes", None)
    if not template["tech"].get("kind"):
        template["tech"].pop("kind", None)
    if not template["look"].get("detail"):
        template["look"].pop("detail", None)
    may = game_kinds.allowed(template)
    own = {key: value for key, value in template.pop("kind", {}).items() if value and (key in may or key not in game_kinds.PARTS)}
    if own:
        template["kind"] = own
        if told := game_kinds.told(template):       # one list of kinds: how the test plays it follows from that
            template["tech"]["kind"] = told["template"]
            if not game_kinds.can_be_lost(told) and not game_kinds.loses(template):
                template["play"]["lose"] = ""       # "Nobody loses here." is no way to lose
    return template


def filled(template: dict | None) -> dict:
    """The template as the build uses it: reactions, background life, weather, beats and first
    steps that nobody wrote down get a plain version made from the rest. See `template_life`."""
    return template_life.fill(_complete(template))


def thin(template: dict) -> list[dict]:
    """What makes a game feel alive and is not written down yet; never a reason to ask or to wait."""
    return template_life.thin(_complete(template))


def apply_patch(template: dict, patch: dict, *, keep_filled: bool = False) -> dict:
    """The template with the patch applied; the given template is not changed.

    patch = {section: {field: value}}. Fields that are not in the patch stay,
    lists replace the old list, and anything unknown or unusable is dropped.
    With keep_filled, an empty value never wipes something already decided: use
    it for patches written by a model, which tends to send every field back.
    """
    out = _complete(template)
    changed = False
    for section, values in (patch.items() if isinstance(patch, dict) else ()):
        fields = FIELDS.get(section)
        if fields is None:
            continue
        if "items" in fields and isinstance(values, (list, str)):
            values = {"items": values}
        if not isinstance(values, dict):
            continue
        for key, raw in values.items():
            if key not in fields or raw is None:
                continue
            old = out.setdefault(section, {}).get(key, fields[key][0])
            value = fields[key][1](raw)
            if value is None or (keep_filled and not value and old):
                continue
            if section == "cast":
                _settle_cast(value, old)
            if value != old:
                out[section][key] = value
                changed = True
    if changed:
        out["updated_at"] = utcnow()
    return _only_when_told(out)


def _settle_cast(items: list[dict], old: list[dict]) -> None:
    """Unique roles, and the model that was already found for a role stays with it."""
    assets = {item["role"]: item["asset"] for item in old}
    taken: set[str] = set()
    for item in items:
        base = _role(item["role"]) or _role(item["name"]) or "thing"
        role, number = base, 2
        while role in taken:
            role, number = f"{base[:36]}-{number}", number + 1
        taken.add(role)
        item["role"] = role
        item["asset"] = item["asset"] or deepcopy(assets.get(role))


# ---------------------------------------------------------------------------
# What is still open
# ---------------------------------------------------------------------------

def _liked(pictures: list[dict] | None) -> list[dict]:
    return [p for p in pictures or [] if isinstance(p, dict)
            and p.get("liked") is True and (p.get("status") or "ready") == "ready"]


def missing(template: dict, pictures: list[dict] | None, *,
            pictures_wanted: bool = True) -> list[dict]:
    """Everything that must still be decided before the build can run alone."""
    t = _complete(template)
    out: list[dict] = []

    def need(ok: Any, section: str, why: str) -> None:
        if not ok:
            out.append({"section": section, "why": why})

    def need_some(have: list, wanted: int, section: str, what: str) -> None:
        need(len(have) >= wanted, section,
             f"{what}: at least {wanted} needed, {len(have)} so far.")

    idea, play, look, trailer = t["idea"], t["play"], t["look"], t["trailer"]
    kind = game_kinds.told(t)               # None in a template from before that: then everything is asked as ever
    table = bool(kind) and not game_kinds.has_places(kind)
    need(idea["name"], "idea", "The game has no name yet.")
    need(idea["one_line"], "idea", "The game in one line is missing.")
    need(idea["pitch"], "idea", "The short description of the game is missing.")
    need_some(play["loop"], 3, "play", "The steps the player does over and over, in order")
    need_some(play["controls"], 3, "play", "What each key or button does")
    need(play["camera"], "play", "How the camera looks at the game is not decided.")
    need(play["win"], "play", "It is not decided whether there is a goal, or whether it goes on for ever."
         if kind and kind["id"] in ("builder", "survival", "casino") else "How the player wins is not decided.")
    need(play["lose"] or kind and not game_kinds.can_be_lost(kind), "play", "How the player loses is not decided.")
    maps = t["world"]["maps"]
    need(maps or table, "world", "There is no map or place yet.")
    need(not maps or table or any(m["objective"] for m in maps), "world",
         "No map says what the player has to do there.")
    out += game_kinds.missing(t)
    need_some(t["cast"]["items"], 1 if table else 2, "cast", "Who and what is in the game")
    features = t["features"]["items"]
    need_some(features, 3, "features", "Things the game can do")
    for feature in features:
        need(feature["done_when"], "features",
             f"\"{feature['name']}\" does not say how a tester can see that it works.")
    # Once there is a picture of the screen they may take things away again: "no battery" must not end in a question.
    need_some(t["screen"]["hud"], 1 if t["screen"].get("wishes") or table or kind and kind["id"] == "story" else 2, "screen", "What is shown on screen while playing")
    need(look["style"], "look", "The style of the pictures and models is not decided.")
    need_some(look["palette"], 3, "look", "The main colours")
    if pictures_wanted:
        need_some(_liked(pictures), PICTURES_NEEDED, "look", "Pictures the user likes")
    need(t["sound"]["music"], "sound", "The kind of music is not decided.")
    need(trailer["hook"], "trailer", "The opening line of the trailer is missing.")
    need_some(trailer["moments"], 3, "trailer", "Moments to show in the trailer")
    need(trailer["end_line"], "trailer", "The last line of the trailer is missing.")
    need(t["limits"]["items"], "limits", "Nothing says what is left out of this version.")
    need(t["tech"]["engine"], "tech", "The engine to build it with is not chosen.")
    return out


def is_ready(template: dict, pictures: list[dict] | None, *,
             pictures_wanted: bool = True) -> bool:
    return not missing(template, pictures, pictures_wanted=pictures_wanted)


# ---------------------------------------------------------------------------
# Parts that do not agree with each other
# ---------------------------------------------------------------------------

_SAYS_NOTHING = frozenset(
    "a an and any are at be by can do for from game has have in into is it its just more no none not of on only or "
    "other out over play player per person real so than that the their there this to up version view with without you "
    "your first launch system mode full support feature".split())
_NOT_HERE = re.compile(r"\s*(no|not|without|none|nothing|kein\w*|ohne|nicht)\b", re.I)
# "No second map", "no other rules": the first one is in the game. "No real money": play money may be.
_ONE_IS_HERE = re.compile(r"\b(?:other|others|another|second|third|fourth|fifth|sixth|further|additional|extra|more|next|else|new|real|true|genuine|"
                          r"andere\w*|zweite\w*|dritte\w*|vierte\w*|weitere\w*|mehr|neue\w*|echte\w*)\b", re.I)
_SAYS_WHY = re.compile(r"\s*(?:you|it|they|he|she|one|we|i|there|everything|everybody|everyone|only|instead|because|so|but|just|as|since|du|es|sie|er|man|nur|weil|alles|sondern|aber)\b", re.I)
_BUT_THIS = re.compile(r"\b(beyond|besides|except|other than|apart from|outside of|without|than|only|unless)\b.*", re.I | re.S)


def _map_words(place: str) -> tuple[re.Pattern, re.Pattern, re.Pattern]:
    """How a line speaks of (choosing a map, another map, a number of maps)."""
    return (re.compile(rf"\b{place}\b[^.]{{0,20}}\b(select\w*|choose|choice|list)\b|\b(select|choose|pick)\b[^.]{{0,25}}\b{place}\b", re.I),
            re.compile(rf"\b(next|other|another|second|remaining) (\w+ )?{place}\b|\bcampaign map\b", re.I),
            re.compile(rf"\b(one|single|two|three|four|five|[1-9])\b(?: \w+){{0,2}} {place}\b", re.I))


CHOOSES_A_MAP, ANOTHER_MAP, COUNTS_MAPS = _map_words(r"(?:maps?|levels?|battlefields?|missions?|islands?|worlds?)")
_ONLY_MAPS = _map_words(r"(?:maps?|battlefields?|islands?|worlds?)")
_FROM_ABOVE = re.compile(r"\blook(?:s|ing)? down\b|\b(?:see\w*|view\w*|look\w*|camera|play\w*)\b[^.!?\n]{0,30}\bfrom (?:high )?above\b"
                         r"|\btop[- ]down\b|\bbird'?s[- ]eye\b|\bisometric\b", re.I)
MOST_MAPS = 3           # what one build has room for
NO_KEYS = frozenset("move movement walk run look aim interact action special call attack fire shoot jump use select "
                     "command ability menu pause camera".split())
NUMBERS = {"one": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def map_words(template: dict) -> tuple[re.Pattern, re.Pattern, re.Pattern]:
    """CHOOSES_A_MAP, ANOTHER_MAP and COUNTS_MAPS for this game. Thirty puzzles are thirty levels and no thirty maps."""
    kind = game_kinds.told(template)
    data = bool(kind) and ("levels" in kind["must"] or bool(game_kinds.data_levels(template)))
    return _ONLY_MAPS if data else (CHOOSES_A_MAP, ANOTHER_MAP, COUNTS_MAPS)


def key_words(text: str) -> list[str]:
    """What a text is about, in one form, so that "Tanks" and "a tank" are the same."""
    words = []
    for word in re.findall(r"[^\W\d_]+", str(text or "").lower()):
        if word in _SAYS_NOTHING or len(word) < 3:
            continue
        for ending, instead in (("ies", "y"), ("sses", "ss"), ("s", "")):
            if word.endswith(ending) and not word.endswith("ss") and len(word) > len(ending) + 2:
                word = word[:-len(ending)] + instead
                break
        words.append(word)
    return words


def says_number(line: str, number: int) -> bool:
    """Whether the right number stands in a line, so "Three, two of them joined into one map" is no slip."""
    words = [word for word, value in NUMBERS.items() if value == number]
    return bool(re.search(rf"\b(?:{'|'.join([str(number), *words])})\b", line, re.I))


def says_no(line: str) -> bool:
    """Whether a line says what is not there: "No second map" is no slip in a game with one map."""
    return bool(_NOT_HERE.match(line))


def left_out(template: dict) -> list[tuple[str, list[str]]]:
    """Every thing that "Not in this version" excludes: (the whole line, its key words).

    Only what stands behind the "no" counts. "No walking around: the camera glides from game to game" says that there
    is no walking, and nothing about cameras and games.
    """
    out = []
    for line in _complete(template)["limits"]["items"]:
        for sentence in re.split(r"[.;:!?](?=\s|$)|\s-\s", line):
            if not _NOT_HERE.match(sentence):
                continue
            excluded = _BUT_THIS.sub("", _NOT_HERE.sub("", sentence, count=1))  # "No crafting beyond a stove": the stove is in
            for part in re.split(r",|\bor\b|\band\b|\boder\b|\bund\b", excluded):
                if _SAYS_WHY.match(part):
                    break
                part = _NOT_HERE.sub("", part, count=1)
                if not _ONE_IS_HERE.search(part) and (words := key_words(part)):
                    out.append((line, words))
    return out


def conflicts(template: dict, said: str = "") -> list[str]:
    """Places where two parts seem to say different things, in words for the AI.

    A simple search: it finds the usual slips, such as a menu to choose a map
    when there is only one, and it can be wrong. While one of these is left the
    yes waits: talk_gate puts it right or asks. ``said`` is what the person
    wrote, to compare the point of view with.
    """
    t = _complete(template)
    play, maps, trailer = t["play"], t["world"]["maps"], t["trailer"]
    out = []
    view_from = t["tech"]["perspective"]
    if above := wrong_view(t, said):
        out.append(f'The person said "{above}", but the perspective is "{view_from}" ({PERSPECTIVES[view_from]}). Make '
                   "perspective and camera what they asked for.")
    talk_of_maps = [("play", line) for line in [*play["loop"], play["win"], play["lose"]]]
    talk_of_maps += [("the menus", line) for line in t["screen"]["menus"]]
    talk_of_maps += [("the trailer", line) for line in [*trailer["moments"], trailer["flythrough"]]]
    talk_of_maps += [("limits", line) for line in t["limits"]["items"] if not says_no(line)]
    for item in play["controls"]:
        if item["press"].strip().lower() in NO_KEYS:
            out.append(f'controls: "{item["press"]}" is no key or mouse button ({item["does"]}).')
    keys = set(re.findall(r"\w+", " ".join(item["press"] for item in play["controls"]).lower()))
    for step in play["first_steps"] if keys else ():
        if step["press"] and not keys & set(re.findall(r"\w+", step["press"].lower())):
            out.append(f'first_steps: "{step["do"]}" uses "{step["press"]}", but no control has that key.')
    if len(maps) > MOST_MAPS:
        out.append(f'There are {len(maps)} maps: {", ".join(item["name"] for item in maps)}. Are some of them old ones that '
                   f'should be gone? There is room for {MOST_MAPS}.')
    talk_of_maps += [("a decision", item["answer"]) for item in t["choices"]["items"]]
    chooses, another, counts = map_words(t)
    for place, line in talk_of_maps if maps else ():
        if len(maps) == 1 and (chooses.search(line) or another.search(line)):
            out.append(f'There is only one map, but {place} says "{line}".')
        said = None if says_number(line, len(maps)) else counts.search(line)
        if said and place != "play" and len(maps) != (
                NUMBERS.get(said[1].lower()) or int(re.sub(r"\D", "", said[1]) or len(maps))):
            out.append(f'The number of maps is {len(maps)}, but {place} says "{line}".')
    for line, words in left_out(t):
        out += [f'limits says "{line}", but {place} has "{name}".' for place, name in _that_has(t, words)]
    import standards                    # it reads templates itself

    for row in standards.promised(t):
        out.append(f'{row["part"]}: nobody can build "{row["line"]}". {standards.wish(row["key"])["now"]}')
    return list(dict.fromkeys(out))[:12]


def wrong_view(t: dict, said: str = "") -> str:
    """The words with which they asked for a view from above, when the template has another one."""
    above = _FROM_ABOVE.search("\n".join([said, *(item["answer"] for item in t["choices"]["items"] if item["by"] == "you")]))
    return above[0] if above and t["tech"]["perspective"] in ("first_person", "third_person", "side_scroller") else ""


def _that_has(t: dict, words: list[str]) -> list[tuple[str, str]]:
    """(place, name) of everything in the game that is about these words."""
    here = [("a feature", item["name"]) for item in t["features"]["items"]]
    here += [("the cast", item["name"]) for item in t["cast"]["items"]]
    here += [("the controls", item["does"]) for item in t["play"]["controls"]]
    here += [("the menus", line) for line in t["screen"]["menus"]]
    here += [("the screen", line) for line in t["screen"]["hud"]]
    return [(place, name) for place, name in here
            if (found := set(key_words(name))) and (set(words) <= found or len(found) > 1 and found <= set(words))]


def in_the_game(t: dict, line: str) -> list[str]:
    """What is in the game although this line of "Not in this version" excludes it."""
    return list(dict.fromkeys(name for text, words in left_out(t) if text == line for _place, name in _that_has(t, words)))


# ---------------------------------------------------------------------------
# Reading it
# ---------------------------------------------------------------------------

def _join(*parts: str) -> str:
    """Sentences next to each other, each one closed."""
    return " ".join(p if p.endswith((".", "!", "?", ":")) else p + "." for p in parts if p)


def _labelled(label: str, value: str) -> list[str]:
    return [f"{label}: {value}"] if value else []


def _named(name: str, *parts: str) -> str:
    rest = _join(*parts)
    return f"{name}: {rest}" if rest else name


_ONLY_YES = re.compile(r"(?:confirmed|yes|ok(?:ay)?|agreed|done|true)[.!]?", re.I)


def _answered(choice: dict) -> str:
    question, answer = choice["question"], choice["answer"]
    if question.endswith("?"):
        return f"{question} {answer}"
    if _ONLY_YES.fullmatch(answer):  # the whole decision stands in the question
        return question
    return f"{question.rstrip(' .:')}: {answer}"


_REACTS = (("calm", "When calm"), ("notices", "Notices"), ("does", "Reacts"), ("gives_up", "Gives up"))


def _lines(t: dict, pictures: list[dict] | None, mode: str) -> dict[str, list[str]]:
    """Each section as readable lines.

    mode "view" is what the user reads in the chat, "doc" is the full text for
    people, and "ai" is the full text with the names the build agents work with.
    """
    full, ai = mode != "view", mode == "ai"
    idea, play, world, look = t["idea"], t["play"], t["world"], t["look"]
    sound, trailer, tech = t["sound"], t["trailer"], t["tech"]

    cast = []
    for item in t["cast"]["items"]:
        name = item["name"] + (f" ({item['count']})" if item["count"] > 1 else "")
        if ai:
            name = f"{item['role']} ({item['name']}, x{item['count']})"
        reacts = [f"{label}: {item[key]}" for key, label in _REACTS if item[key] and (full or key == "does")]
        line = _named(name, item["about"], item["behaviour"] if full else "", *reacts,
                      f"Looks like: {item['look']}" if item["look"] else "")
        if ai and item["asset"] and item["asset"].get("name"):
            line += f" Model: {item['asset']['name']}."
        cast.append(line)

    features = []
    for item in t["features"]["items"]:
        features.append(_named(item["name"] + ("" if item["must"] else " (if there is time)"),
                               item["about"]))
        if full:
            features += [f"  {'-' if ai else 'Works when:'} {check}" for check in item["done_when"]]

    maps = [_named(m["name"], m["about"],
                   f"Your goal: {m['objective']}" if m["objective"] else "",
                   f"Light and weather: {m['weather']}" if m["weather"] else "",
                   f"Layout: {m['layout']}" if full and m["layout"] else "")
            for m in world["maps"]]
    colours = ", ".join(f"{c['name']} {c['hex']}" if full else c["name"] for c in look["palette"])
    liked = ", ".join(str(p.get("title") or p.get("id") or "a picture") for p in _liked(pictures))
    engine = tech["engine"]
    return {
        "idea": [text for text in (idea["one_line"], idea["pitch"]) if text]
                + _labelled("Feels like", ", ".join(idea["feels_like"])),
        "play": [f"{n}. {step}" for n, step in enumerate(play["loop"], 1)]
                + [_named(c["press"], c["does"]) for c in play["controls"]]
                + _labelled("Camera", play["camera"]) + _labelled("You win", play["win"])
                + (_labelled("You lose", play["lose"]) or (["Nobody can lose this game."] if game_kinds.told(t) and play["win"] and not game_kinds.loses(t) else []))
                + [f"A round, part {n}: {beat}" for n, beat in enumerate(play["beats"], 1)]
                + [f"First minute, step {n}: " + step["do"] + (f" ({step['press']})" if step["press"] else "")
                   + (f". Gone when: {step['done']}" if full and step["done"] else "")
                   for n, step in enumerate(play["first_steps"], 1)],
        "world": ([world["setting"]] if world["setting"] else []) + maps
                 + [f"Lives there: {line}" for line in world["life"]],
        "cast": cast,
        "features": features,
        "screen": list(t["screen"]["hud"]) + [f"Menu: {m}" for m in t["screen"]["menus"]]
                  + _labelled("They asked for" if full else "You asked for", "; ".join(t["screen"].get("wishes") or [])),
        "look": _labelled("Kind of look", look_choice.WORDS.get(look.get("detail"), ""))
                + _labelled("Style", look["style"]) + _labelled("Mood", look["mood"])
                + _labelled("Light", look["light"]) + _labelled("Colours", colours)
                + _labelled("Pictures you like", liked),
        "sound": _labelled("Music", sound["music"]) + _labelled("Sounds", "; ".join(sound["effects"]))
                 if ai or HAS_SOUND else
                 _labelled("Music for the trailer", sound["music"])
                 + (["The game itself has no sound yet."] if sound["music"] or sound["effects"] else []),
        "trailer": _labelled("Opens with", trailer["hook"])
                   + [f"{n}. {m}" for n, m in enumerate(trailer["moments"], 1)]
                   + _labelled("Ends with", trailer["end_line"])
                   + _labelled("Fly-through", trailer["flythrough"]),
        "limits": list(t["limits"]["items"]),
        "tech": (_labelled("Made with", _join(engine_catalog.LABELS[engine], tech["engine_why"]) if ai else
                           f"{engine_catalog.LABELS[engine]}, a tool for making games")
                 if engine else [])
                + ([] if ai else ["Runs on: a Windows PC, with mouse and keyboard"] if engine else [])
                + [labels[tech[key]] for key, labels in
                   (("players", PLAYERS), ("perspective", PERSPECTIVES)) if tech[key]],
        "choices": [f"{'You' if c['by'] == 'you' else 'DEX'} decided: {_answered(c)}"
                    for c in t["choices"]["items"]],
        "kind": game_kinds.lines(t, full=full),
    }


def _sections(t: dict, lines: dict[str, list[str]]) -> list[dict]:
    """The parts in their order. Rules, chapters or prices stand behind how one plays, in games that have them."""
    if not lines["kind"]:
        return SECTIONS
    return [part for section in SECTIONS for part in (
        [section, {"key": "kind", "title": game_kinds.title(t), "required": True}] if section["key"] == "play" else [section])]


def view(template: dict, pictures: list[dict] | None, *,
         pictures_wanted: bool = True) -> list[dict]:
    """The sections as the user sees them while the talk goes on."""
    t = _complete(template)
    lines = _lines(t, pictures, "view")
    still_open = {m["section"] for m in missing(t, pictures, pictures_wanted=pictures_wanted)}
    out = []
    for section in _sections(t, lines):
        key = section["key"]
        entry = {**section, "done": bool(lines[key]) and key not in still_open,
                 "lines": lines[key]}
        if key == "look":
            entry["colours"] = t["look"]["palette"]
        out.append(entry)
    return out


def to_markdown(template: dict, pictures: list[dict] | None) -> str:
    """GAME_TEMPLATE.md: the whole template as a page for people."""
    t = _complete(template)
    lines = _lines(t, pictures, "doc")
    out = [f"# {t['idea']['name'] or 'Untitled game'}", ""]
    for section in _sections(t, lines):
        out += [f"## {section['title']}", ""]
        for line in lines[section["key"]] or ["Not decided yet."]:
            if re.match(r"\d+\. ", line):
                out.append(line)
            elif line.startswith("  "):
                out.append(f"  - {line.strip()}")
            else:
                out.append(f"- {line}")
        out.append("")
    return "\n".join(out)


# What `brief` gives up, in this order, when it does not fit: (sections, longest line).
_SHORTER = (
    ((), 0), (("choices",), 0), (("choices", "trailer"), 0), (("choices", "trailer"), 400),
    (("choices", "trailer", "sound"), 200), (("choices", "trailer", "sound"), 90),
    (("choices", "trailer", "sound"), 45),
)


BRIEF_ROOM = 32_000      # letters: the nine games talked through on 2026-12-24 need 18,000 to 29,000 without choices and trailer


def brief(template: dict, *, limit: int = BRIEF_ROOM) -> str:
    """The template as compact text for an AI agent, never longer than `limit`.

    A template that is too long loses what matters least for writing the game
    first; after that every line is shortened, the rules of the game least of all.
    The text says so when it was.
    """
    t = filled(template)
    lines = _lines(t, None, "ai")
    text = ""
    for left_out, longest in _SHORTER:
        parts = [f"GAME TEMPLATE: {t['idea']['name'] or 'no name yet'}"]
        if left_out:
            parts.append(f"(shortened; not shown: {', '.join(left_out)})")
        for section in _sections(t, lines):
            key = section["key"]
            if key not in left_out and lines[key]:
                parts.append(f"\n[{key}] {section['title']}"
                             + (" (a tester checks every - line)" if key == "features" else ""))
                room = longest * (8 if key == "kind" else 2 if key == "limits" else 1)
                parts += [_clip(line, room, sentences=True) if room else line for line in lines[key]]
        text = "\n".join(parts)
        if len(text) <= limit:
            return text
    return text[:limit].rsplit("\n", 1)[0]


# ---------------------------------------------------------------------------
# From the template to the document the builders need
# ---------------------------------------------------------------------------

MILESTONE = "M-01"
TEMPLATE_FILE = "GAME_TEMPLATE.md"
PLANNED_PICTURE = "docs/concepts/ART-001-target.png"
_RELEASE_CHECK = "No raw AI geometry, untextured primitives, or placeholders"

_ROLE_CAPABILITIES = {
    "planner": ["text", "reasoning"], "designer": ["text", "reasoning"],
    "vision_critic": ["vision", "text"], "coder": ["code", "text"],
    "image_generator": ["image"], "model_3d": ["model3d"], "audio": ["audio"],
}
_ROUTE_MODES = ("free_preview", "paid", "local", "subscription")

_OWNERSHIP = {
    "identity": "Studio Owner", "engine": "Technical Director", "game": "Game Designer",
    "art": "Art Director", "assets": "Technical Artist", "production": "Producer",
    "custom": "Studio Owner", "generated_assets": "Technical Artist",
    "releases": "Producer", "reports": "Producer",
}
_LICENCES = [
    {"id": "LIC-dex", "name": "DEX asset licence", "redistribution": True,
     "commercial_use": True, "attribution_required": True,
     "notes": "Recorded from the DEX catalog; confirm per asset before release."},
    {"id": "LIC-authored", "name": "Authored asset licence", "redistribution": True,
     "commercial_use": True, "attribution_required": False},
    {"id": "LIC-generated", "name": "Generated asset licence", "redistribution": True,
     "commercial_use": True, "attribution_required": False,
     "notes": "Confirm provider terms before release."},
]
_ASSET_KEYS = {"id", "name", "type", "source", "dex", "path", "licence_id", "engine_import",
               "status", "placeholder", "hash", "preview_path", "provenance"}

_GENRES = (
    ("strategy", r"strateg|\brts\b|\bcommand\b.*\b(tank|troop|unit|arm(y|ies))"),
    ("shooter", r"shooter|\bfps\b|gunfight"), ("racing", r"\brac(e|er|ing)\b"),
    ("puzzle", r"puzzle"), ("platformer", r"platform(er|ing)|jump and run"),
    ("role-playing", r"\brpg\b|role.?play"), ("survival", r"surviv"), ("horror", r"horror"),
    ("simulation", r"simulat|farming"), ("adventure", r"adventure|explor"),
    ("war", r"\bwar(fare)?\b|battlefield"),
)


def to_blueprint(template: dict, *, cast_assets: list[dict] | None, cap_usd: float,
                 routes: dict, picture: str | None = None, base: dict | None = None,
                 approved_by: str = "Studio Owner") -> dict:
    """The complete, valid DEX blueprint for this template.

    cast_assets  what cast_finder found (textures and clips included); None keeps
                 the assets `base` already has.
    cap_usd      the most this project may spend in total, including what it has
                 already spent; 0 switches paid work off.
    routes       provider_store.get_routes().
    picture      the main picture the user liked, as a path inside the project.
    base         the project's current blueprint: ids, history, finished assets
                 and releases carry over and the result is its next revision.

    Raises ValueError when the template has no name or no features.
    """
    clean = _complete(template)
    t = _scrub(filled(clean))
    base = base or {}
    if not t["idea"]["name"] or not t["features"]["items"]:
        raise ValueError("the template needs a name and at least one feature first")
    cap = float(cap_usd or 0)
    if not math.isfinite(cap) or cap < 0:
        raise ValueError("the spending limit must be zero or more")

    now = utcnow()
    engine = _engine(t, base)
    picture = str(picture).replace("\\", "/") if picture else None
    target_render = picture or PLANNED_PICTURE
    features, tests = _features_and_tests(t, base)
    feature_ids = [f["id"] for f in features]
    test_ids = [test["id"] for test in tests]
    levels = _levels(t, base, feature_ids, target_render)
    level_ids = [level["id"] for level in levels]
    generated = _generated(base, feature_ids)
    generated_ids = {g["id"] for g in generated}
    selected = _selected(cast_assets, base, engine["name"], generated_ids)
    _link_assets(features, levels, selected, generated_ids)
    decisions = _decisions(t, base, engine, now[:10])
    previous = base.get("revision")

    document = {
        "schema": "cinti-dex.game-blueprint/1",
        "revision": previous + 1 if previous else 1,
        "parent_revision": previous or None,
        "status": "draft",
        "created_at": base.get("created_at") or now,
        "updated_at": now,
        "approved_at": None,
        "approved_by": None,
        "ownership": {**_OWNERSHIP, **(base.get("ownership") or {})},
        "identity": _identity(t, base),
        "engine": engine,
        "game": _game(t, features, levels),
        "art": _art(t, feature_ids, level_ids, picture, approved_by, now),
        "assets": {
            "selected": selected,
            "generated": [gid for gid in _part(base, "assets").get("generated") or []
                          if gid in generated_ids],
            "gaps": _models_to_find(t, selected, features, level_ids[0]),
            "licences": _licences(base, selected),
        },
        "production": {
            "milestones": [{
                "id": MILESTONE,
                "name": f"{t['idea']['name']}: the whole game",
                "order": 1,
                "objective": t["play"]["win"] or t["idea"]["one_line"] or t["idea"]["name"],
                "status": "planned",
                "target_render": target_render,
                "definition_of_done": [f"{f['name']} works as described" for f in features]
                                      + ["The game starts, can be won and can be lost" if game_kinds.loses(clean) else "The game starts and can be played to its end",
                                         "The fly-through and the trailer show the real game"],
                "feature_ids": feature_ids,
                "acceptance_test_ids": test_ids,
                "report_path": f"reports/milestones/{MILESTONE}/REPORT.html",
            }],
            "budget": _budget(cap),
            "providers": {"roles": _provider_roles(routes, paid=cap > 0)},
            "risks": [{
                "id": "R-001", "title": "A model is not in the asset library",
                "likelihood": "medium", "impact": "medium",
                "mitigation": "Use the closest model from the same family and say so in the report.",
                "owner": "Technical Artist", "status": "open",
            }],
            "decisions": decisions,
            "tests": tests,
            "completeness": {"audit_id": None, "status": "not_run", "accepted_gap_ids": []},
        },
        "custom": _custom(t, base, decisions),
        "x-game-template": filled(clean),  # the importers read weather and life from here
    }
    if generated:
        document["generated_assets"] = generated
    for key in ("releases", "reports"):
        if base.get(key):
            document[key] = deepcopy(base[key])
    if base.get("template"):
        # Where the project came from. Being a template itself starts over.
        document["template"] = {**deepcopy(base["template"]), "status": "draft"}
    for key, value in base.items():
        if key.startswith("x-"):
            document.setdefault(key, deepcopy(value))
    return document


def _part(document: dict, *keys: str) -> dict:
    for key in keys:
        document = document.get(key) or {}
    return document


def _scrub(value: Any) -> Any:
    """Words a blueprint refuses as unfinished work, said in another way."""
    if isinstance(value, dict):
        return {key: _scrub(child) for key, child in value.items()}
    if isinstance(value, list):
        return [_scrub(child) for child in value]
    if isinstance(value, str):
        for word, plain in (("TODO", "to do"), ("TBD", "open"), ("FIXME", "to fix")):
            value = value.replace(word, plain)
        return re.sub(r"\?{3,}", "?", value)
    return value


def _same(text: Any) -> str:
    return " ".join(str(text or "").lower().split())


def _keep_ids(prefix: str, names: list[str], old: list[dict], field: str) -> list[str]:
    """Ids like F-001. What was there before keeps its id, and an id that was
    ever used for something else is not given out again."""
    known: dict[str, str] = {}
    for item in old:
        known.setdefault(_same(item.get(field)), item["id"])
    used, number, out = {item["id"] for item in old}, 1, []
    for name in names:
        found = known.pop(_same(name), None)
        while found is None:
            candidate, number = f"{prefix}{number:03d}", number + 1
            if candidate not in used:
                found = candidate
        out.append(found)
    return out


def _engine(t: dict, base: dict) -> dict:
    old = _part(base, "engine")
    name = t["tech"]["engine"] or old.get("name") or "bevy"
    if old.get("name") == name:
        return {**deepcopy(old), "server_stack": "none"}
    defaults, version = engine_catalog.DEFAULTS[name], engine_catalog.VERSIONS[name]
    return {
        "name": name, "version": version,
        "render_pipeline": defaults["render_pipeline"], "language": defaults["language"],
        "server_stack": "none",  # DEX builds games that run on the player's own PC
        "adapter_version": defaults["adapter_version"],
        "toolchain": {tool: pin or version for tool, pin in defaults["toolchain"].items()},
    }


def _identity(t: dict, base: dict) -> dict:
    idea, features = t["idea"], t["features"]["items"]
    main = [f for f in features if f["must"]] or features
    out = {
        "name": idea["name"],
        "studio": _part(base, "identity").get("studio") or "DEX Studio",
        "logline": idea["one_line"] or idea["pitch"] or idea["name"],
        "pitch": idea["pitch"] or idea["one_line"],
        "pillars": [{"id": f"P-{n:02d}", "title": f["name"], "description": f["about"] or f["name"]}
                    for n, f in enumerate(main[:3], 1)],
    }
    if idea["feels_like"]:
        out["x-feels-like"] = idea["feels_like"]
    return out


def _features_and_tests(t: dict, base: dict) -> tuple[list[dict], list[dict]]:
    """Every "works when" line becomes one test that its feature points to."""
    items, play = t["features"]["items"], t["play"]
    old_tests = {test["id"]: test for test in _part(base, "production").get("tests") or []}
    # Versions that were already published rest on this check, so it stays the same.
    release_check = next((test["expected"] for test in old_tests.values()
                          if test["type"] == "release_gate"), _RELEASE_CHECK)
    planned = [(f["name"], "play", check) for f in items
               for check in f["done_when"] or [f["about"] or f"{f['name']} works in the game"]]
    planned += [("Winning", "play", play["win"])] if play["win"] else []
    planned += [("Losing", "play", play["lose"])] if play["lose"] and game_kinds.loses(t) else []
    planned += [("The rules", "play", f"Every rule of {row['name']} is followed, and a move that is not allowed is not taken") for row in game_kinds.part(t).get("rules") or []]
    planned += [("The game starts", "build", "The packaged game starts and runs without errors"),
                ("Release gate", "release_gate", release_check)]
    test_ids = _keep_ids("T-", [expected for _, _, expected in planned],
                         list(old_tests.values()), "expected")
    tests = []
    for test_id, (name, kind, expected) in zip(test_ids, planned):
        old = old_tests.get(test_id) or {}
        tests.append({
            "id": test_id, "type": kind, "expected": expected,
            "name": _clip(f"{name}: {expected}", 120) if kind == "play" else name,
            "status": old.get("status") or "planned",
            **{key: old[key] for key in ("command", "evidence") if old.get(key)}})

    old_features = {f["id"]: f for f in _part(base, "game").get("features") or []}
    feature_ids = _keep_ids("F-", [f["name"] for f in items], list(old_features.values()), "name")
    features, start = [], 0
    for feature_id, item in zip(feature_ids, items):
        size = len(item["done_when"]) or 1
        about = item["about"] or item["name"]
        feature = {
            "id": feature_id, "name": item["name"], "description": about,
            "design_note": _join(about, *(f"It works when: {check}" for check in item["done_when"])),
            "owner": "Gameplay", "priority": "must" if item["must"] else "should",
            "status": "planned", "milestone_id": MILESTONE,
            "acceptance_test_ids": test_ids[start:start + size],
            "asset_ids": [], "reference_ids": ["REF-001"], "level_ids": [],
        }
        start += size
        old = old_features.get(feature_id) or {}
        if _same(old.get("description")) == _same(about):
            # Nothing about this feature changed: its design work still counts.
            kept = ["status", "notes", "design_skills", "design_brief_id",
                    "design_brief_revision", "design_brief_source"]
            if old.get("design_brief_id"):
                kept.append("design_note")
            feature.update({key: deepcopy(old[key]) for key in kept if key in old})
        features.append(feature)
    return features, tests


def _levels(t: dict, base: dict, feature_ids: list[str], target_render: str) -> list[dict]:
    idea, setting = t["idea"], t["world"]["setting"]
    maps = t["world"]["maps"] or [{"name": "Main map" if game_kinds.has_places(game_kinds.of(t)) else "The table", "about": setting or idea["one_line"],
                                   "objective": t["play"]["win"], "layout": ""}]
    old = {_same(level.get("name")): level["id"]
           for level in _part(base, "game", "world").get("levels") or []}
    levels, taken = [], set()
    for number, item in enumerate(maps, 1):
        level_id = old.get(_same(item["name"])) or f"LVL-{_role(item['name']) or number}"
        if level_id in taken:
            level_id = f"{level_id}-{number}"
        taken.add(level_id)
        text = f"{item['name']} {item['about']}".lower()
        kind = ("dungeon" if re.search(r"\b(dungeon|crypt|cave)", text) else
                "indoor" if re.search(r"\b(indoors?|interior)\b", text) else "outdoor")
        levels.append({
            "id": level_id, "name": item["name"], "kind": kind,
            "brief": _join(item["about"],
                           f"Objective: {item['objective']}" if item["objective"] else "",
                           f"Layout: {item['layout']}" if item["layout"] else "") or item["name"],
            "feature_ids": feature_ids, "asset_ids": [],
            "milestone_id": MILESTONE, "target_render": target_render,
        })
    return levels


def _generated(base: dict, feature_ids: list[str]) -> list[dict]:
    """Assets that were made for this project stay in it."""
    out = []
    for record in deepcopy(base.get("generated_assets") or []):
        if record.get("feature_id") not in feature_ids:
            record.pop("feature_id", None)
        if record.get("milestone_id"):
            record["milestone_id"] = MILESTONE
        out.append(record)
    return out


def _selected(cast_assets: list[dict] | None, base: dict, engine: str,
              generated_ids: set[str]) -> list[dict]:
    found = (_part(base, "assets").get("selected") or []) if cast_assets is None else cast_assets
    taken, out = set(generated_ids), []
    for asset in found:
        if not asset or asset["id"] in taken:
            continue
        taken.add(asset["id"])
        entry = {key: deepcopy(value) for key, value in asset.items()
                 if value is not None and (key in _ASSET_KEYS or key.startswith("x-"))}
        entry.setdefault("source", "dex" if entry.get("dex") else "authored")
        entry.setdefault("name", entry["id"])
        entry.setdefault("type", "model")
        entry.setdefault("licence_id", "LIC-dex" if entry["source"] == "dex" else "LIC-authored")
        entry.setdefault("engine_import", {
            "scale": 1, "units": "m", "forward": "+z", "up": "+y", "pivot": "base",
            "collision": "none", "lods": 0, "materials": 1, "texture_max": 2048,
            "compression": "none", "import_preset": f"{engine}-default"})
        entry.setdefault("status", "selected")
        entry.setdefault("placeholder", False)
        entry["milestone_id"] = MILESTONE
        out.append(entry)
    if not out and not generated_ids:
        # Until the models are found, the template itself is what the maps have.
        out.append({
            "id": "AST-game-template", "name": "Game template", "type": "data",
            "source": "authored", "path": TEMPLATE_FILE, "licence_id": "LIC-authored",
            "engine_import": {"scale": 1, "units": "m", "forward": "+z", "up": "+y",
                              "pivot": "origin"},
            "status": "selected", "placeholder": False, "milestone_id": MILESTONE,
        })
    return out


def _uses(feature: dict, role: str) -> bool:
    """Whether the feature talks about this kind of thing ("tank" for "enemy-tank")."""
    word = role.rsplit("-", 1)[-1]
    text = f"{feature['name']} {feature['design_note']}".lower()
    return bool(re.search(rf"\b{re.escape(word)}", text))


def _link_assets(features: list[dict], levels: list[dict], selected: list[dict],
                 generated_ids: set[str]) -> None:
    """Which feature and which map needs which asset."""
    models = [a for a in selected if a["type"] == "model"] or selected
    everything = [a["id"] for a in selected] + sorted(generated_ids)
    for feature in features:
        uses = [a["id"] for a in models if a.get("x-role") and _uses(feature, a["x-role"])]
        feature["asset_ids"] = uses or [a["id"] for a in models] or everything
        feature["level_ids"] = [level["id"] for level in levels]
    for asset in selected:
        asset["feature_ids"] = [f["id"] for f in features if asset["id"] in f["asset_ids"]]
    for level in levels:
        level["asset_ids"] = everything


def _models_to_find(t: dict, selected: list[dict], features: list[dict],
                    level_id: str) -> list[dict]:
    """Everyone in the cast that has no model yet."""
    have = {a.get("x-role") for a in selected if a["type"] == "model"}
    wanted = [item for item in t["cast"]["items"] if item["role"] not in have]
    return [{
        "id": f"GAP-{number:03d}",
        "description": _named(f"Model for {item['name']}", item["look"] or item["about"]),
        "feature_id": next((f["id"] for f in features if _uses(f, item["role"])),
                           features[0]["id"]),
        "level_id": level_id, "resolution": "search",
    } for number, item in enumerate(wanted, 1)]


def _licences(base: dict, selected: list[dict]) -> list[dict]:
    known = {item["id"]: item for item in _LICENCES}
    known.update({item["id"]: item for item in _part(base, "assets").get("licences") or []})
    for asset in selected:
        known.setdefault(asset["licence_id"], {
            "id": asset["licence_id"], "name": asset["licence_id"], "redistribution": False,
            "commercial_use": False, "attribution_required": True,
            "notes": "Terms are not recorded yet; check them before sharing the game."})
    return deepcopy(list(known.values()))


def _game(t: dict, features: list[dict], levels: list[dict]) -> dict:
    play, tech, screen, sound = t["play"], t["tech"], t["screen"], t["sound"]
    mode = tech["players"] or "single"
    most = {"single": 1, "local_coop": 2, "online_coop": 4, "competitive": 8, "mmo": 100}[mode]
    text = " ".join([t["idea"]["one_line"], t["idea"]["pitch"], *play["loop"]]).lower()
    ui = [{"id": f"UI-{number:02d}", "name": _clip(line, 60), "purpose": line,
           "milestone_id": MILESTONE}
          for number, line in enumerate([*screen["hud"], *screen["menus"]], 1)]
    return {
        "genres": [name for name, pattern in _GENRES if re.search(pattern, text)][:3] or ["action"],
        "perspective": tech["perspective"] or "other",
        "players": {"mode": mode, "scale": "1 player" if most == 1 else f"up to {most} players",
                    "min_players": 1, "max_players": most},
        "loops": [{"id": "L-01", "name": "Core loop", "core": True,
                   "description": "; then: ".join(play["loop"]) or features[0]["description"]}],
        "features": features,
        "content_matrix": (
            [{"area": level["name"], "content_type": "Map", "target_count": 1} for level in levels]
            + [{"area": "Cast", "content_type": item["name"], "target_count": item["count"],
                "notes": _join(item["behaviour"] or item["about"], item["does"], item["look"])}
               for item in t["cast"]["items"]]),
        "world": {"setting": t["world"]["setting"] or t["idea"]["one_line"] or t["idea"]["name"],
                  "tone": t["look"]["mood"], "biomes": [], "levels": levels},
        "economy": {"currencies": [], "sinks": [], "sources": [],
                    "progression": "Maps in this order: " + ", ".join(l["name"] for l in levels)},
        "ui": {"screens": ui[len(screen["hud"]):], "hud": ui[:len(screen["hud"])],
               "style_target_ref": "REF-001"},
        "audio": {"music": [sound["music"]] if sound["music"] else [],
                  "sfx": sound["effects"], "vo": [], "mix_notes": ""},
        "x-controls": play["controls"], "x-camera": play["camera"],
        "x-win": play["win"], "x-lose": play["lose"],
    }


def _art(t: dict, feature_ids: list[str], level_ids: list[str], picture: str | None,
         approved_by: str, now: str) -> dict:
    """The look. It is approved together with the template: the picture, or its words."""
    look = t["look"]
    return {
        "style": _join(look["style"], look["mood"],
                       f"Light: {look['light']}" if look["light"] else "") or "Clear and readable 3D.",
        "targets": [{
            "id": "ART-001", "name": f"{t['idea']['name']}: the look we aim for", "path": picture,
            "milestone_id": MILESTONE, "feature_ids": feature_ids, "level_ids": level_ids,
            "approved": True, "approved_by": approved_by, "approved_at": now,
            "rights_note": "A picture to aim for; never used as a texture or a model.",
            "comparison_mode": "side_by_side",
        }] if picture else [],
        "palette": look["palette"],
        "references": [{
            "id": "REF-001",
            "title": "The picture the user liked most" if picture
                     else "The look, described in the template",
            "path": picture or TEMPLATE_FILE,
            "kind": "concept" if picture else "style",
            "source": "Studio chat",
            "rights_note": "Style only; never used as a texture or a model.",
            "usage": "style_only", "used_for": "Art direction",
        }],
        "approved_concepts": [{"reference_id": "REF-001", "approved_by": approved_by,
                               "approved_at": now}],
    }


def _budget(cap: float) -> dict:
    caps = {"soft_cap": round(cap * 0.8, 2), "hard_cap": cap}
    return {
        "currency": "USD", "paid_jobs_enabled": cap > 0, "project": dict(caps),
        # The user gives one limit for everything, so each kind of work may use all of it.
        "categories": {name: dict(caps) for name in ("text", "image", "model3d", "audio", "code")},
        "alert_threshold_pct": 80, "ledger_path": "COSTS.md",
        "notes": "One limit for the whole project, approved together with the template.",
    }


def _provider_roles(routes: dict | None, *, paid: bool) -> dict:
    from providers import DEFAULT_ROUTES  # late: only the build needs the provider code

    def mode_of(route: dict) -> str:
        mode = model_catalog.billing_mode(route.get("provider"), route.get("mode"), route.get("model"))
        if mode not in _ROUTE_MODES:
            mode = "paid"
        # Without a budget no paid work runs, and a blueprint may not even name it.
        return "free_preview" if mode == "paid" and not paid else mode

    roles = {}
    for role, capabilities in _ROLE_CAPABILITIES.items():
        route = (routes or {}).get(role) or {}
        if not route.get("provider") or not route.get("model"):
            route = DEFAULT_ROUTES[role]
        roles[role] = {"provider": route["provider"], "model": route["model"],
                       "mode": mode_of(route), "approved": True, "capabilities": capabilities}
        fallback = [{"provider": other["provider"], "model": other["model"], "mode": mode_of(other)}
                    for other in route.get("fallback") or []
                    if other.get("provider") and other.get("model")]
        if fallback:
            roles[role]["fallback"] = fallback
    return roles


def _decisions(t: dict, base: dict, engine: dict, today: str) -> list[dict]:
    planned = [("Engine choice", engine_catalog.LABELS[engine["name"]],
                t["tech"]["engine_why"], "DEX")]
    planned += [(c["question"], c["answer"], "", "Studio Owner" if c["by"] == "you" else "DEX")
                for c in t["choices"]["items"]]
    old = {d["id"]: d for d in _part(base, "production").get("decisions") or []}
    ids = _keep_ids("DEC-", [title for title, _, _, _ in planned], list(old.values()), "title")
    out = []
    for decision_id, (title, answer, why, owner) in zip(ids, planned):
        before = old.get(decision_id) or {}
        unchanged = _same(before.get("decision")) == _same(answer)
        out.append({"id": decision_id, "title": title, "decision": answer,
                    **({"rationale": why} if why else {}), "status": "decided",
                    "date": before["date"] if unchanged else today, "owner": owner})
    return out + [deepcopy(d) for key, d in old.items() if key not in ids]


def _custom(t: dict, base: dict, decisions: list[dict]) -> dict:
    """The user's own decisions and what is left out, plus what the project had."""
    ids = {d["title"]: d["id"] for d in reversed(decisions)}
    wishes = [{"requirement": _answered(c), "captured_from": "Studio chat",
               "decision_id": ids[c["question"]], "status": "captured"}
              for c in t["choices"]["items"] if c["by"] == "you"]
    wishes += [{"requirement": f"Not in this version: {item}", "captured_from": "Studio chat",
                "status": "deferred"} for item in t["limits"]["items"]]
    old = _part(base, "custom")
    return {
        "tools": deepcopy(old.get("tools") or []),
        "user_requirements": wishes + [
            deepcopy(w) for w in old.get("user_requirements") or []
            if w.get("captured_from") != "Studio chat"],
        "pipeline_notes": deepcopy(old.get("pipeline_notes")) or [
            "Imported and generated models go through Blender before they enter the game.",
            "Reference pictures show the style only; they are never textures or models."],
    }
