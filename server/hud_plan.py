"""The screen of a game from its template alone, without any AI.

`plan(template)` returns a complete hud.json (schema "dex-hud/1", see HUD_API.md):
the lines the owner approved under "What you see on screen", read word by word;
what a game of this kind cannot do without; real names, keys, places and colours
of this game; and every menu. It is the starting point for the AI in
hud_designer and what is used when no AI answers, so it has to be good by itself.
"""

from __future__ import annotations

import colorsys
import functools
import re
from copy import deepcopy
from typing import Any, Iterable

import game_kinds
import game_levels
import endings
import first_steps
import game_template
import hud_answers
import hud_guard
import hud_info
import hud_kinds
import hud_pages
import hud_rules
import hud_settings
import hud_wishes
import page_words
import standards
import table_game

SCHEMA = "dex-hud/1"
ANCHORS = ("top-left", "top", "top-right", "left", "center", "right", "bottom-left", "bottom", "bottom-right")
COLOURS = {"panel": "#11171d", "line": "#5a6a7a", "text": "#d0d4d8", "muted": "#9aa5b0", "accent": "#5b93ee",
           "good": "#58d68d", "warn": "#f0803c", "bad": "#f2685a"}

# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------

_ARTICLES = {"the", "a", "an", "your", "their", "its", "his", "her", "my", "our", "this", "that"}
_STOPS = {"in", "on", "at", "with", "for", "from", "across", "before", "after", "while", "until", "till", "using", "by", "through",
          "without", "when", "which", "who", "then", "around", "behind", "against", "over", "under", "between", "into",
          "onto", "towards", "toward", "during", "within", "to", "and", "or", "so", "as", "of", "if", "where", "near", "along", "via", "per",
          "like", "is", "are"}
_WEAK_END = {"both", "all", "every", "each", "any", "more", "slightly", "other", "selected", "current", "slowly", "very"} | _STOPS
_NUMBER = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "both": 2, "twelve": 12, "a dozen": 12}
_COUNT_WORD = {2: "both", 3: "all three", 4: "all four", 5: "all five", 6: "all six"}
_LIST_END = re.compile(r"\s*(?:,(?!\d{3}\b)\s*(?:and\s+|or\s+)?|;\s*|\s+and\s+|\s+or\s+|\s*/\s*|\s*&\s*)\s*", re.I)


def short(text: str, words: int = hud_rules.MOST_WORDS, *, least: int = 2) -> str:
    """The first few telling words: "Fly drone in four directions" -> "Fly drone"."""
    text = re.sub(r"\([^)]*\)", " ", str(text or ""))
    text = re.split(r"[.;:,\u2013\u2014!?]|\s[-/]\s", text.strip(), maxsplit=1)[0]

    def take(articles: bool) -> tuple[list[str], bool]:
        out: list[str] = []
        for word in text.split():
            plain = word.lower().strip("'\"")
            if plain in _ARTICLES and (not articles or not out):
                continue
            telling = sum(1 for w in out if w.lower() not in _ARTICLES)
            if plain in _STOPS and (telling >= least or not out):
                if out:
                    break
                continue
            if len(out) == words:
                return out, True
            out.append(word.strip("\"'"))
        return out, False
    out, too_long = take(True)
    if too_long:
        out, _ = take(False)
    while len(out) > 1 and out[-1].lower() in _WEAK_END | _ARTICLES:
        out.pop()
    return " ".join(out)


def sentence(text: str) -> str:
    """First letter large, the rest as it is."""
    text = text.strip()
    return text[:1].upper() + text[1:]


def clip(text: str, letters: int) -> str:
    """At most so many letters, whole words, without a loose word at the end and without dots."""
    text = " ".join(str(text or "").split())
    if len(text) > letters:
        first = re.split(r"(?<=[.!?])\s", text)[0]
        text = first if len(first) <= letters else text
    if len(text) > letters:
        text = re.split(r"[,;:]\s", text)[0] if len(re.split(r"[,;:]\s", text)[0]) <= letters else text
    if len(text) > letters:                       # "A sleepy village split by a shallow stream" -> "A sleepy village"
        words = text[:letters + 1].rsplit(" ", 1)[0].split()
        ends = [n for n in range(2, len(words)) if words[n].lower() in _STOPS]
        first = next((n for n in range(4, len(words)) if words[n].lower() in ("who", "that", "which", "where", "when", "while", "because")), None)
        words = words[:first or ends[-1]] if first or ends else words
        while len(words) > 2 and (words[-1].lower().strip(",;:") in _WEAK_END | _ARTICLES or re.fullmatch(
                r"\w+ed|split|cut|built|lost|full|made|set|has|have|will|can", words[-1], re.I)):
            words.pop()
        text = " ".join(words)
    return text.rstrip(" ,;:.-")


def slug(text: str) -> str:
    plain = re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:28].strip("_")
    return plain if plain and not plain[0].isdigit() else f"n{plain}" if plain else "item"


def split_list(text: str) -> list[str]:
    """ "scan, flare, jam and boost" -> four names."""
    return [part.strip(" .\"'") for part in _LIST_END.split(text) if part.strip(" .\"'")]


def _number(text: str) -> int | None:
    text = text.strip().lower()
    return int(text) if text.isdigit() else _NUMBER.get(text)


def _amount(text: str, things: str, usual: int) -> int:
    """How many of these things the text names: "best of 3 laps" -> 3."""
    found = re.search(rf"\b(\d+|{'|'.join(_NUMBER)})\s+(?:\w+\s+)?(?:{things})\b", text, re.I)
    value = _number(found[1]) if found else None
    return value if value and 1 < value <= 999 else usual


# ---------------------------------------------------------------------------
# Which kind of game
# ---------------------------------------------------------------------------

_KIND_WORDS: dict[str, tuple[tuple[int, str], ...]] = {
    "rts": ((6, r"rts|real[- ]time strategy"), (3, r"strategy"), (2, r"select\w*|units?"), (2, r"army|armies|troops|squads?"),
            (2, r"build(?:ing)? (?:a )?bases?|barracks"), (1, r"tanks?|infantry|soldiers"), (1, r"orders?|command\w*"),
            (2, r"company of heroes|starcraft|command & conquer|age of empires|world in conflict")),
    "tower_defence": ((9, r"tower[- ]defen[cs]e"), (4, r"towers?"), (2, r"waves?"), (1, r"path|road|lane"), (3, r"bloons|kingdom rush")),
    "shooter": ((6, r"shooter|fps"), (3, r"ammo|ammunition|reload\w*"), (2, r"guns?|rifle|weapons?|bullets?"), (2, r"shoot\w*|aim\w*"),
                (3, r"doom|quake|halo|counter-?strike|call of duty")),
    "horror": ((7, r"horror"), (3, r"flashlight|torch battery"), (2, r"haunted|scary|frightening|terror|dread"), (3, r"sanity"),
               (2, r"hid(?:e|ing) from"), (1, r"dark|monster"), (3, r"amnesia|resident evil|silent hill|outlast")),
    "stealth": ((5, r"stealth"), (3, r"sneak\w*"), (2, r"quiet\w*|silent\w*|noise|crouch"), (1, r"guards?|caught|spotted"),
                (3, r"metal gear|thief|hitman|splinter cell")),
    "racing": ((4, r"rac(?:e|es|ing|er|ers)"), (4, r"laps?"), (4, r"karts?"), (3, r"drift\w*|overtak\w*|finish line"), (1, r"track|circuit"),
               (3, r"mario kart|forza|gran turismo|need for speed|wipeout")),
    "puzzle": ((6, r"puzzles?"), (2, r"tiles?|grid|board"), (2, r"match\w*|swap\w*|slide|push"), (2, r"moves"), (1, r"solve\w*|levels?"),
               (3, r"tetris|sokoban|candy crush|bejeweled|portal|2048")),
    "farm": ((5, r"farm\w*"), (4, r"crops?|harvest\w*"), (3, r"seeds?|plant(?:s|ing)?|watering"), (2, r"cows?|chickens?|barn|animals"),
             (1, r"market|garden\w*"), (3, r"stardew|harvest moon")),
    "rpg": ((6, r"rpg|role[- ]play\w*"), (3, r"mana|spells?|magic"), (3, r"level(?:s|ling)? up|experience|xp"), (2, r"quests?"),
            (2, r"dungeons?|loot"), (1, r"swords?|hero|knight|wizard|dragon"), (3, r"diablo|skyrim|final fantasy|dark souls|witcher|zelda")),
    "survival": ((5, r"survival"), (4, r"craft\w*"), (4, r"hunger|hungry|thirst\w*"), (2, r"shelter|campfire|gather\w*|scaveng\w*"),
                 (3, r"minecraft|don't starve|valheim|rust|the forest")),
    "platformer": ((6, r"platformer|jump and run"), (2, r"jump\w*|double jump"), (1, r"spikes|ledges?|platforms?"),
                   (3, r"celeste|super mario|sonic|hollow knight")),
    "flight": ((4, r"dogfights?|flight sim\w*|cockpit"), (3, r"spaceships?|starfighters?|aircraft|fighter jets?|biplanes?"), (2, r"pilot\w*"),
               (1, r"altitude|throttle|afterburner")),
}
_KIND_VIEW = {"rts": ("rts", 4), "first_person": ("shooter", 1), "side_scroller": ("platformer", 3)}


def points(loud: str, rest: str = "", perspective: str = "") -> dict[str, float]:
    """How much the words of a game point to each kind of screen. ``loud``: what it calls itself."""
    found = {}
    for name, words in _KIND_WORDS.items():
        found[name] = 0.0
        for weight, pattern in words:
            if re.search(rf"\b(?:{pattern})\b", loud, re.I):
                found[name] += weight * 1.5
            elif re.search(rf"\b(?:{pattern})\b", rest, re.I):
                found[name] += weight
    view, bonus = _KIND_VIEW.get(perspective, ("", 0))
    if view:
        found[view] += bonus
    return found


def _points(t: dict) -> dict[str, float]:
    idea, play = t["idea"], t["play"]
    return points(" ".join([idea["name"], idea["one_line"], *idea["feels_like"], *(f["name"] for f in t["features"]["items"])]),
                  " ".join([idea["pitch"], *play["loop"], play["win"], play["lose"], *(c["does"] for c in play["controls"]),
                            *t["screen"]["hud"], t["look"]["style"], t["look"]["mood"]]), t["tech"]["perspective"])


def by_words(template: dict) -> str:
    """The kind of screen its words point to, "adventure" when they say too little."""
    found = _points(game_template.apply_patch(template, {}))
    best = max(found, key=lambda name: found[name])
    return best if found[best] >= 4 else "adventure"


def kind(template: dict) -> str:
    """rts, tower_defence, shooter, horror, stealth, racing, puzzle, farm, rpg, survival, platformer, flight or adventure, and those of
    hud_kinds. Which kind of game it is says standards.kind_of; here only its fitting screen is chosen."""
    t = game_template.apply_patch(template, {})
    screen = by_words(t)
    main = standards.kind(standards.kind_of(t, screen))
    if main["screen"][0] in hud_kinds.NEEDS:
        return main["screen"][0]
    if screen in main["screen"] or not game_kinds.told(t):
        return screen
    found = _points(t)
    best = max((name for name in main["screen"] if name in found), key=lambda name: found[name])
    return "adventure" if found[best] < 4 and main["id"] in ("battle", "roleplay") else best


# ---------------------------------------------------------------------------
# What a line can ask for
# ---------------------------------------------------------------------------
# id: (words, title, icons to try, sample part, sample text, tone)
_BARS: dict[str, tuple] = {
    "health": (r"health|healthbar|hit ?points?|hp|life ?bar|life|hull|hearts?|broken|damaged|wounded|how (?:bad|badly)|condition of|"
               r"(?:ship|car|kart|tank|vehicle|drone|plane) (?:damage|condition)", "Health", ("health", "heart"), .82, "82", "accent"),
    "shield": (r"shields?|armou?r", "Armour", ("shield", "armor"), .6, "60", "text"),
    "mana": (r"mana|magic", "Mana", ("mana", "magic"), .55, "55", "accent"),
    "stamina": (r"stamina|endurance|strength|sprint meter|how tired", "Stamina", ("stamina", "run", "boot"), .7, "70", "text"),
    "energy": (r"energy|power level", "Energy", ("energy", "lightning"), .64, "64", "accent"),
    "hunger": (r"hunger|hungry|food level|satiety", "Hunger", ("food", "meat"), .58, "58", "text"),
    "thirst": (r"thirst|thirsty|water level|hydration", "Thirst", ("water", "drop"), .44, "44", "text"),
    "warmth": (r"warmth|temperature|cold", "Warmth", ("fire", "temperature"), .7, "70", "text"),
    "air": (r"oxygen|air|breath", "Air", ("oxygen", "lungs"), .66, "66", "accent"),
    "fuel": (r"fuel|petrol|gas tank", "Fuel", ("fuel",), .52, "52", "text"),
    "light": (r"battery|flashlight|lantern|torch|lamp", "Light", ("flashlight", "battery"), .46, "46", "text"),
    "sanity": (r"sanity|fear|nerves|courage", "Nerves", ("sanity", "brain"), .62, "62", "text"),
    "noise": (r"noise|sound meter|loudness|visibility|detection|suspicion", "Noise", ("noise", "sound"), .3, "", "warn"),
    "boost": (r"boost|nitro|turbo", "Boost", ("boost", "speed"), .7, "", "accent"),
    "signal": (r"signal|connection", "Signal", ("signal", "radio"), .75, "", "text"),
    "experience": (r"experience|xp", "Experience", ("experience", "star"), .35, "", "muted"),
    "heat": (r"heat|overheat\w*", "Heat", ("fire",), .4, "", "warn"),
    "progress": (r"progress(?: bar)?|completion", "Progress", ("flag",), .4, "40 %", "accent"),
}
# id: (words, title, icons to try, sample text)
_NUMBERS: dict[str, tuple] = {
    "ammo": (r"ammo|ammunition|bullets?|magazine|rounds left", "Ammo", ("ammo", "bullet"), "24 / 90"),
    "money": (r"money|cash|gold|coins?|credits?|wallet|funds|currency|gems?|dollars", "Money", ("coin", "money"), "1 250"),
    "supplies": (r"supplies|supply", "Supplies", ("supplies", "crate"), "340"),
    "resources": (r"resources?|materials?|stockpile", "Resources", ("crate", "wood"), "340"),
    "place": (r"(?:race )?position|place|rank|standing", "Place", ("trophy",), "3 / 8"),
    "lap": (r"laps?", "Lap", ("lap", "flag"), "2 / 3"),
    "speed": (r"speed(?:ometer)?|km/?h|mph|how fast", "km/h", ("speedometer", "speed"), "184"),
    "waves": (r"waves?|round number|rounds?", "Wave", ("wave", "enemy"), "3 / 10"),
    "score": (r"score|points|high ?score", "Score", ("star", "score"), "4 200"),
    "combo": (r"combo|multiplier|streak", "Combo", ("combo", "star"), "x3"),
    "kills": (r"kills?|enemies (?:are )?(?:left|remaining)|enemy count", "Enemies", ("skull", "enemy"), "12"),
    "lives": (r"lives|life counter|tries", "Lives", ("heart", "health"), "3"),
    "moves": (r"moves?|steps", "Moves", ("moves", "arrow"), "18"),
    "level": (r"level(?: number)?|stage", "Level", ("level", "flag"), "4"),
    "day": (r"day|date|calendar|season", "Day", ("calendar", "sun"), "12"),
    "clock": (r"time of day|clock|hour", "Time", ("clock", "time"), "14:20"),
    "night": (r"nights?(?! vision)", "Night", ("moon", "calendar"), "3 / 10"),
    "time": (r"time (?:left|remaining|over)(?: (?:in|of|for|until) (?:the |this )?(?:day|night|round|match|level|race|game|morning))?|"
             r"timer|time|countdown|stopwatch|minutes", "Time", ("clock", "time"), "04:12"),
    "height": (r"height|altitude|depth|how (?:high|deep)", "Height", ("height", "arrow"), "80 m"),
    "people": (r"population|villagers|crew|squad size|unit count", "People", ("person", "people"), "12 / 20"),
    "stars": (r"stars?", "Stars", ("star",), ""),
    "wind": (r"wind(?: (?:speed|direction|strength))?", "Wind", ("wind",), "NE 12"),
    "compass": (r"compass|heading|bearing", "Compass", ("compass",), "NW"),
    "keys": (r"keys", "Keys", ("key",), "1 / 3"),
}
# Whole widgets, the first that fits a piece of a line wins.
_WHOLE: tuple[tuple[str, str], ...] = (
    ("boss", r"boss\b"),
    ("unit", r"selected|selection|portrait|order queue|unit (?:info|card|panel|details)|chosen (?:unit|troops)"),
    ("minimap", r"mini-? ?map|small map|radar|overview map|map of|track map|map\b"),
    ("objectives", r"objectives?|goals?|missions?|quests?|tasks?|capture|zones?|to-?do|checklist|ordered|orders?\b"
                   r"|what to do|next step"),
    ("log", r"kill ?feed|chat|combat log|radio (?:text|messages|log)|event log|log\b"),
    ("dialog", r"dialog\w*|conversation|speech|subtitles?|talk box"),
    ("reticle", r"cross-?hairs?|reticle|aiming (?:dot|point)|sight\b"),
    ("message", r"warnings?|alerts?|notifications?|messages?|announcements?|pop-?ups?|lock-?on"),
    ("prompt", r"prompts?|interact\w*|press \w+ to"),
    ("hotbar", r"inventory|hot-?bar|quick ?bar|tool ?(?:bar|belt|row)|tools?\b|item (?:slots?|bar)|belt|backpack|bag\b|carried|carrying|"
               r"item in hand|held item|(?:i|you|we|she|he) (?:hold|carry|holds|carries)\b|in (?:my|your|his|her|the) hands?\b|seeds?\b"),
    ("abilities", r"abilit\w+|skills?|spells?|gadgets?|powers?\b|cool-?downs?|counter-?measures?|weapons? (?:slots?|bar|icons?|wheel)|"
                  r"tower (?:buttons?|menu|bar|icons?|choice|shop)|towers?\b|build (?:menu|bar|buttons?)|helpers?|boosters?|actions?"),
)
_IN_THE_WORLD = re.compile(r"\bon (?:the )?ground\b|\bin the world\b|\bcircle on\b|\baround (?:the |each |a )?(?:unit|drone|player|tank)s?\b", re.I)
_MARKS = re.compile(r"\bnext to (?:the |each |a |every )?\w+|\bmarkers?\b|\bwaypoints?\b|\bmarks?\b|\b(?:above|over) (?:the |each |a |their |every )?"
                    r"(?:dogs?|units?|heads?|enem\w+|villagers?|npcs?|characters?|players?|tanks?|people|house|door)s?\b", re.I)
_KEYS_LINE = re.compile(r"\b(?:controls|key (?:list|hints?|bindings?)|how to play|help text|buttons? help)\b", re.I)

_PLACES_IN_LINE = (        # German places are read too: "Oben links", "unten in der Mitte"
    ("top-left", r"(?:top|upper)[ -]?(?:hand )?left(?: corner)?|(?:ganz )?oben,? links|links oben"),
    ("top-right", r"(?:top|upper)[ -]?(?:hand )?right(?: corner)?|(?:ganz )?oben,? rechts|rechts oben"),
    ("bottom-left", r"(?:bottom|lower)[ -]?(?:hand )?left(?: corner)?|(?:ganz )?unten,? links|links unten"),
    ("bottom-right", r"(?:bottom|lower)[ -]?(?:hand )?right(?: corner)?|(?:ganz )?unten,? rechts|rechts unten"),
    ("top", r"(?:at |in |on )?(?:the )?(?:top|upper)(?: (?:in |of |at )?(?:the )?)?[ -]?(?:cent(?:er|re)|middle)|"
            r"(?:cent(?:er|re)|middle) (?:of the )?top|(?:at|along|across|on) (?:the )?top(?: of the screen| edge)?|top edge|^top\b|"
            r"oben (?:in der )?mitte?|mitte oben|(?:ganz |am )?oben(?: am rand)?"),
    ("bottom", r"(?:at |in |on )?(?:the )?(?:bottom|lower)(?: (?:in |of |at )?(?:the )?)?[ -]?(?:cent(?:er|re)|middle)|"
               r"(?:cent(?:er|re)|middle) (?:of the )?bottom|(?:at|along|across|on) (?:the )?bottom(?: of the screen| edge)?|bottom edge|^bottom\b|"
               r"unten (?:in der )?mitte?|mitte unten|(?:ganz |am )?unten(?: am rand)?"),
    ("left", r"(?:on |at |along )(?:the )?left(?: (?:side|edge))?|left (?:side|edge)|am linken (?:bild)?rand|^links\b"),
    ("right", r"(?:on |at |along )(?:the )?right(?: (?:side|edge))?|right (?:side|edge)|am rechten (?:bild)?rand|^rechts\b"),
    ("center", r"(?:in |at )(?:the )?(?:cent(?:er|re)|middle)(?: of the screen)?|screen cent(?:er|re)|^cent(?:er|re)\b|^middle\b(?! ages)|"
               r"(?:mitten im bild|(?:in der |^)mitte(?: des bild(?:es|schirms))?)"),
)
_PLACE = tuple((anchor, re.compile(rf"\b(?:in the |at the |on the |in |at )?(?:{pattern})\b" if not pattern.startswith("(?:at |in")
                                   else rf"(?:{pattern})\b", re.I)) for anchor, pattern in _PLACES_IN_LINE)


def _where(text: str) -> tuple[str, str]:
    """The place a line names, and the line without it."""
    for anchor, pattern in _PLACE:
        found = pattern.search(text)
        if found:
            return anchor, (text[:found.start()] + " " + text[found.end():]).strip(" :,-\u2013")
    return "", text


def _pieces(line: str) -> list[tuple[str, str, str]]:
    """(place, words, what stood in brackets) for every separate thing of one line."""
    named = re.match(r"([^:]{4,60}):\s*(\S.*)$", line)
    if named and re.search(r"\b(?:abilit\w+|skills?|spells?|gadgets?|powers?|helpers?|boosters?|tools?|inventory|hot-?bar)\b", named[1], re.I) \
            and len(split_list(named[2])) > 1:                # "Abilities bottom center: scan, boost" is one row, "boost" no bar of its own
        place, words = _where(named[1])
        return [(place, words.strip(), named[2])]
    parts = re.split(r"[;,]|\band\b", line)
    if sum(1 for part in parts if _where(part)[0]) > 1:      # "health bottom left, ammo bottom right"
        out, waiting = [], []
        for part in parts:
            place, words = _where(part)
            if place:
                for text in [*waiting, words]:
                    if text.strip():
                        out.append((place, text.strip(), ""))
                waiting = []
            else:
                waiting.append(part)
        return out + [("", text.strip(), "") for text in waiting if text.strip()]
    inside = " ".join(re.findall(r"\(([^)]*)\)", line))
    place, words = _where(re.sub(r"\([^)]*\)", " ", line))
    words = re.sub(r"\s+", " ", words)
    head = re.split(r"\b(?:with|showing|that|when|which|while|for each|expands?|drains?|like a|as a|of the)\b|\s[\u2013\ufffd-]\s", words)[0]
    head = head if re.search(r"\w{3}", head) else words
    pieces = [piece for piece in re.split(r"\s*(?:[,;/+&]|\band\b|\bplus\b)\s*", head) if re.search(r"\w{2}", piece)]
    return [(place, piece.strip(), inside) for piece in pieces] or [(place, words, inside)]


def _value_in(text: str, table: dict[str, tuple]) -> str:
    """The value whose word stands last: in "drone health" it is the health."""
    hits = [(found.end(), found.end() - found.start(), -order, name) for order, (name, row) in enumerate(table.items())
            for found in re.finditer(rf"\b(?:{row[0]})\b", text, re.I)]
    return max(hits)[3] if hits else ""


# "nice looking", "as little as possible", "the usual bars": how it should look, no thing to show.
_STYLE = {"usual", "normal", "standard", "nice", "good", "great", "best", "looking", "look", "looks", "little", "possible", "simple", "clean", "small", "big",
          "large", "tiny", "modern", "minimal", "minimalistic", "pretty", "cool", "beautiful", "cute", "funny", "bar", "bars", "hud", "ui", "screen",
          "everything", "anything", "something", "things", "thing", "stuff", "important", "nothing", "else", "much", "many", "few", "same", "clear",
          "easy", "read", "readable", "letters", "text", "texts", "icon", "icons", "picture", "pictures", "colour", "colours", "color", "colors",
          "colourful", "colorful", "style", "design", "not", "too", "only", "just", "no", "please", "maybe", "some", "info", "information",
          "need", "needed", "needs", "want", "should", "would", "can", "could", "see", "show", "shown", "shows", "have", "has", "what", "which",
          "who", "how", "always", "never", "i", "you", "we", "me", "it", "there", "be", "do", "does", "say", "says", "idea", "surprise", "game", "games",
          "gta", "old", "new", "tiny", "less", "light", "dark", "transparent", "visible", "must", "will", "etc", "also", "get", "gets", "out", "way"}
# A line says when it is over: "angry guests, 5 is over".
_LIMIT = re.compile(rf"\s*[,(]?\s*\b(\d+|{'|'.join(_NUMBER)})\s+(?:is|are|means?|and|=)\s+(?:it(?:'?s| is)\s+)?(?:over|game over|the end|lost|too many|"
                    r"(?:you |i )?(?:lose|die))\b\)?", re.I)
_LOADED = re.compile(r"\b(?:(?:if|when|whether|that|which)\s+)?(?:they\s+are\s+|it\s+is\s+|is\s+|are\s+)?(?:re-?load(?:ed|ing|s)?|loaded|ready(?: again)?)\b", re.I)


def telling(text: str) -> list[str]:
    """The words of a line that name something: "as little as possible" has none."""
    return [word for word in re.findall(r"[a-z][a-z'-]*", re.sub(r"\blike (?:in|on|at)\b.*", "", str(text).lower()))
            if word not in _STYLE | _STOPS | _ARTICLES and len(word) > 1]


def _own_words(words: str) -> str:
    """What the owner calls it: "how many zombies are left" -> "zombies left", "how much rum I have" -> "rum"."""
    asked = re.match(r"\s*how (?:many|much)\s+(?:of (?:the|my) )?(.+?)(?:\s+(?:is|are|do|does|did|i|we|you|there|that|have|has|can|could|need|still|it)\b(.*))?$", words, re.I)
    if asked:
        rest = asked[2] or ""
        name = short(re.sub(r"\s+(?:left|remaining)\b", "", asked[1], flags=re.I), 2, least=1)
        return f"{name} left" if re.search(r"\b(?:left|remain\w*|still)\b", rest + " " + asked[1], re.I) else name
    kept = [word for word in re.sub(r"\blike (?:in|on|at)\b.*", "", words).split() if word.lower().strip(".,'\"") not in _STYLE]
    return short(" ".join(kept), 3, least=2)


def _loaded(line: str) -> list[dict]:
    """ "cannons left and right and if they are loaded" -> a row that shows for each whether it is ready."""
    place, rest = _where(re.sub(r"\([^)]*\)", " ", _LOADED.sub(" ", line, count=1)))
    sides = re.search(r"\bleft\s*(?:and|/|&|,|\+)\s*(?:the\s+)?right\b", rest, re.I)
    rest = re.sub(r"\bleft\s*(?:and|/|&|,|\+)\s*(?:the\s+)?right\b", " ", rest, flags=re.I)
    names = [name for part in split_list(re.sub(r"\b(?:if|when|whether|that|which|they|it|is|are|how|long|until|till)\b", " ", rest, flags=re.I))
             if (name := short(" ".join(telling(part)), 2, least=1))]
    if not names or _value_in(rest, _NUMBERS) == "ammo":
        return []
    names = [f"{side} {names[0]}" for side in ("Left", "Right")] if sides else names[:4]
    return [{"kind": "abilities", "place": place, "words": ", ".join(names), "inside": ", ".join(names), "value": "loaded"}]


# "No clock while playing" asks for nothing; in "No clock, only the score" the score is asked for.
NOT_THERE = re.compile(r"^\s*(?:no|without|never)\b(?!\s*\d).*?(?=$|[,.;:]|\b(?:except|only|but|just)\b)", re.I)


def _read_line(line: str, only_words: bool = False) -> list[dict]:
    """What one line asks for: [{"kind", "place", "value", "words", "inside"}]. Sentences are read by hud_wishes, which hands on what
    it cannot place (kind "open"); here are the short lines, word by word."""
    line = NOT_THERE.sub("", line)
    if (told := hud_wishes.read(line)) is not None:
        return told
    if _KEYS_LINE.search(line):
        return []                      # the keys always wait behind H
    if _LOADED.search(line) and (row := _loaded(line)):
        return row
    limit = _LIMIT.search(line)
    if limit:                          # the number belongs to what stands before it
        return [{**want, "most": _number(limit[1]) or 0} for want in _read_line(line[:limit.start()] + line[limit.end():])]
    if _MARKS.search(line) and not re.search(r"map\b|\bradar\b", line, re.I):
        return [{"kind": "marks", "place": "", "words": line, "inside": "", "value": ""}]
    out: list[dict] = []
    if re.search(r"\bcross-?hair|\breticle", line, re.I):
        out.append({"kind": "reticle", "place": "center", "words": line, "inside": "", "value": ""})
    for place, words, inside in _pieces(line):
        want = {"kind": "", "place": place, "words": words, "inside": inside, "value": ""}
        if re.fullmatch(r"\s*(?:left|right|top|bottom|middle|cent(?:er|re))\s*", words, re.I):
            continue                   # a place that was left over
        if _IN_THE_WORLD.search(words) or (out and out[0]["kind"] == "reticle" and re.search(r"cross-?hair|reticle", words, re.I)
                                           and not re.search(r"meter|bar|noise|sound", words, re.I)):
            continue
        button = re.search(r"\bbuttons? (?:to|for) (?:(?:start|open|begin|call|make|use)\w* )?(?:the )?(.+)", words, re.I)
        if button:
            out.append({**want, "kind": "abilities", "words": button[1], "inside": button[1], "value": "button"})
            continue
        bar, number = _value_in(words, _BARS), _value_in(words, _NUMBERS)
        if number == "kills" and re.search(r"how many", words, re.I):
            number = ""                # "how many zombies are left": the owner's word is better than ours
        found = min(((match.start(), order, name) for order, (name, pattern) in enumerate(_WHOLE)
                     if (match := re.search(rf"\b(?:{pattern})", words, re.I))), default=None)
        many = re.search(r"\bhow (?:many|much)\b", words, re.I)
        meter = re.search(r"\b(?:bar|meter|gauge|indicator|level)\b", words, re.I)
        counter = re.search(r"\b(?:counter|count|number|left|collected|found|remaining|delivered|total)\b", words, re.I)
        if found and not (found[2] in ("hotbar", "reticle", "abilities") and (bar and meter or number and counter)):
            want["kind"] = found[2]
            if found[2] == "abilities" and re.search(r"\btowers?\b", words, re.I) and counter and not re.search("icon|button", words):
                want.update(kind="number", value="", words=words)
        elif bar and not (counter and not meter and bar not in ("health",)):
            want.update(kind="bar", value=bar)
        elif number:
            want.update(kind="number", value=number)
        elif many and telling(_own_words(words)):
            want.update(kind="number", words=_own_words(words), exact=True)
        elif counter or meter:
            name = short(re.sub(r"\b(?:counter|count|number|left|collected|found|remaining|delivered|total|bar|meter|gauge|indicator|"
                                r"level|icon|of|screen|display)\b", " ", words, flags=re.I), 2, least=1)
            if not name:
                continue
            want.update(kind="bar" if meter and not counter else "number", words=name)
        elif feeling := re.search(r"^how (\w{3,})\b", words, re.I):      # "how angry the boss is"
            want.update(kind="bar", words=sentence(feeling[1].lower()))
        elif re.search(r"^(?:which|what|who)\b", words, re.I):
            want["kind"] = "objectives"       # "Which gates are closed", "What the neighbours want"
        elif telling(words) and len(name := _own_words(words)) > 2:
            want.update(kind="number", words=name, exact=True, guess=True)      # not one of ours, but the owner wants to see it
        else:
            continue
        out.append(want)
    if any(want["kind"] == "message" for want in out):
        out = [want for want in out if not want.get("guess")]       # "a red ring and a warning when ...": the ring is part of the warning
    for want in out:
        want["line"] = line
    return out


# What a game of this kind cannot do without. Written like the lines of a template, so one reader reads both.
# (always needed, words that must be in the template or "", line)
_NEEDS: dict[str, tuple[tuple[bool, str, str], ...]] = {
    "rts": ((True, "", "Top right: goals"), (True, "", "Bottom left: minimap"), (True, "", "Bottom center: selected unit"),
            (False, r"suppl(?:y|ies)|resources?|gold|credits|ore|wood|money", "Top left: supplies"),
            (False, r"abilit\w+|spells?|powers?|special", "Bottom right: abilities")),
    "tower_defence": ((True, "", "Top left: lives, gold and wave"), (True, "", "Bottom center: tower buttons")),
    "shooter": ((True, "", "Bottom left: health bar"), (True, r"ammo|reload|gun|rifle|weapon|shoot\w*|bullet", "Bottom right: ammo"),
                (True, "", "Crosshair"), (False, "", "Top left: goal"), (False, r"score|points", "Top right: score"),
                (False, r"armou?r|shield", "Bottom left: armour")),
    "horror": ((False, r"flashlight|battery|lantern|torch|lamp", "Bottom right: battery meter"),
               (False, r"health|hurt|wound\w*|dies?", "Bottom left: health bar"), (False, r"sanity|fear", "Bottom left: sanity meter"),
               (False, "", "Top left: goal")),
    "stealth": ((True, "", "Bottom center: noise meter"), (False, "", "Top left: goal"), (False, r"gadgets?|tools?", "Bottom right: gadgets")),
    "racing": ((True, "", "Top left: position and lap"), (True, "", "Bottom right: speed"), (False, "", "Top center: time"),
               (False, "", "Bottom left: track map"), (False, r"boost|nitro|turbo", "Bottom right: boost meter")),
    "puzzle": ((False, r"moves|steps", "Top left: moves"), (False, "", "Top center: goal"), (False, r"score|points", "Top right: score"), (False, r"stars", "Top right: stars"),
               (False, r"hints?|undo|hammer|booster", "Bottom center: helpers")),
    "farm": ((True, "", "Bottom center: tools"), (False, r"days?|seasons?|mornings?|nights?", "Top right: day and clock"),
             (True, r"sell\w*|gold|coins?|money|market|buy\w*|earn\w*", "Top right: money"),
             (False, r"stamina|energy|tired|strength", "Bottom right: energy bar"), (False, r"quests?|orders?|tasks?|deliver", "Top left: tasks")),
    "rpg": ((True, "", "Top left: health bar"), (False, r"mana|magic|spells?", "Top left: mana bar"),
            (False, "", "Top right: quest"), (False, r"spells?|abilit\w+|skills?|magic", "Bottom center: spells"),
            (False, r"boss", "Boss bar"), (False, r"gold|coins?", "Top left: gold")),
    "survival": ((True, "", "Bottom left: health bar"), (True, r"hungry|hunger|food|eat", "Bottom left: hunger meter"),
                 (True, r"thirst\w*|drink", "Bottom left: thirst meter"), (True, "", "Bottom center: inventory"),
                 (False, r"days?|nights?", "Top right: day and clock"), (False, r"cold|warmth|freez\w*", "Bottom left: warmth meter")),
    "platformer": ((True, "", "Top left: lives"), (False, r"collect\w*", "Top right: things collected"),
                   (False, r"coins?|gems?", "Top right: coins"), (False, r"boss", "Boss bar")),
    "flight": ((True, "", "Bottom left: health bar"), (True, "", "Bottom right: speed"), (True, "", "Crosshair"), (False, "", "Top left: goal"),
               (False, r"missiles?|ammo|guns?", "Bottom right: ammo"), (False, r"altitude|height|clouds?", "Bottom right: height")),
    "adventure": ((True, "", "Top left: goal"), (False, r"health|hurt|damage|dies?|fight", "Bottom left: health bar"),
                  (False, r"inventory|items?|carry|collect\w*", "Bottom center: inventory")),
    **hud_kinds.NEEDS,
}
_ENOUGH = 4                       # an owner who named this many things has said what matters
# Where things usually are, best first, when nobody asked for a place or the place is taken.
_USUAL = {
    "bar": ("bottom-left", "top-left", "bottom-right", "top-right"), "number": ("top-right", "top-left", "top", "bottom-right"),
    "objectives": ("top-right", "top-left", "top"), "minimap": ("bottom-left", "top-right", "bottom-right", "top-left"),
    "abilities": ("bottom-right", "bottom", "bottom-left"), "hotbar": ("bottom",), "unit": ("bottom", "bottom-left"),
    "boss": ("top",), "log": ("bottom-left", "top-left"), "dialog": ("bottom",), "message": ("top",), "prompt": ("bottom",), "reticle": ("center",),
}


# ---------------------------------------------------------------------------
# Names out of the template
# ---------------------------------------------------------------------------

_ENEMY = re.compile(r"\b(?:enem\w+|hostile|foes?|monsters?|zombies?|invaders?|villains?|raiders?|bandits?|aliens?|creeps?|demons?|ghosts?|"
                    r"undead|beasts?|predators?|skeletons?|goblins?|orcs?|trolls?|wolf|wolves|vampires?|mummy|mummies|witch(?:es)?|dragons?|pirates?|boss(?:es)?|"
                    r"hunts? you|attacks? you)\b", re.I)
_THING = re.compile(r"\b(?:missile|zone|drop|post|base|building|truck|crate|tower|house|barn|tree|rock|wall|gate|door|camp|depot|bridge|"
                    r"item|bullet|coin|chest|flag|well|shop|market|castle)\b", re.I)
_YOU = re.compile(r"\b(?:player|hero|you|yourself|player's)\b", re.I)
_FIGHTERS = re.compile(r"\b(?:tank|infantry|soldier|troop|squad|archer|knight|worker|unit|ship|marine|rifle|cavalry|spear|swords?m[ae]n|"
                       r"trooper|robot|mech|villager)s?\b", re.I)


def _hostile(about: str) -> bool:
    """Does what is said about somebody make them an enemy: "fast zombie", "hunts you when you are wanted"; not "keeps zombies away"."""
    if re.search(r"\b(?:hunts?|attacks?|chases?|kills?|eats?|fights?|shoots? at) (?:you|me|the player)\b", about, re.I):
        return True
    head = re.split(r"\b(?:that|who|which|when|from|against|with|before|after|if|and|for)\b|[,.;]", about.strip(), maxsplit=1)[0].split()
    return bool(head) and bool(_ENEMY.fullmatch(head[-1])) and not re.search(r"\b(?:no|not|never)\b", about, re.I) \
        and (len(head) == 1 or not re.fullmatch(r"\w+[^s\W]s", head[0]))


class _Game:
    """The template with the few questions that every part of the plan asks."""

    def __init__(self, template: dict, theme: str):
        self.t = game_template.apply_patch(template, {})
        if self.t["play"]["first_steps"]:                  # the host shows them (first_steps.rs.tmpl)
            self.t["screen"]["hud"] = [line for line in self.t["screen"]["hud"] if not first_steps.asks_for_them(line)]
        self.theme, self.kind = theme, kind(template)
        # An owner who described the screen in sentences has said what belongs there: nothing that such games usually have is added.
        self.told = sum(hud_wishes.read(line) is not None for line in self.t["screen"]["hud"]) >= _ENOUGH
        idea, play = self.t["idea"], self.t["play"]
        self.controls = [(row["press"], row["does"]) for row in play["controls"]]
        self.maps = self.t["world"]["maps"]
        self.cast = self.t["cast"]["items"]
        self.text = " . ".join([
            idea["one_line"], idea["pitch"], *play["loop"], play["win"], play["lose"], *(does for _press, does in self.controls),
            *(f"{f['name']}. {f['about']} " + ". ".join(f["done_when"]) for f in self.t["features"]["items"]),
            *(f"{m['about']} {m['objective']} {m['layout']}" for m in self.maps), *self.t["screen"]["hud"],
            *(f"{c['name']}. {c['about']} {c['behaviour']}" for c in self.cast)])
        self.not_here = [words for _line, words in game_template.left_out(self.t)]
        self.you = next((c for c in self.cast if _YOU.search(f"{c['role']} {c['name']}") and not _ENEMY.search(c["role"])), None) \
            or next((c for c in self.cast if re.search(r"\b(?:player's|you)\b", c["about"], re.I) and not _ENEMY.search(c["about"])), None)
        self.enemies = [c for c in self.cast if _ENEMY.search(f"{c['role'].replace('-', ' ')} {c['name']}")
                        or c is not self.you and _hostile(c["about"])]
        self.friends = [c for c in self.cast if c is not self.you and c not in self.enemies
                        and not _THING.search(f"{c['role'].replace('-', ' ')} {c['name']}")]

    def says(self, pattern: str) -> bool:
        return bool(re.search(rf"\b(?:{pattern})\b", self.text, re.I))

    def leaves_out(self, words: str) -> bool:
        """Does "Not in this version" name it?"""
        about = set(game_template.key_words(words))
        return any(about & set(excluded) for excluded in self.not_here)

    def known(self, *names: str) -> str:
        """The first of these words that the art has a picture for, or ""."""
        look_up = _art_icon()
        for name in dict.fromkeys(" ".join(re.findall(r"[a-z0-9]+", str(name).lower())) for name in names):
            try:
                if name and (look_up is None or look_up(self.theme, name)):
                    return name
            except Exception:           # art is never a reason to have no plan
                return name
        return ""

    def icon(self, *names: str) -> str:
        """The same, but always a name that can be drawn."""
        return self.known(*names) or self.known("star", "flag") or "star"


def _art_icon():
    try:
        import hud_art
        return hud_art.icon
    except ImportError:
        return None


def pick_theme(template: dict) -> str:
    try:
        import hud_art
        return str(hud_art.pick(template))
    except Exception:
        return "neutral"


@functools.lru_cache(maxsize=1)
def _looks() -> dict[str, dict]:
    """The looks that ART has, by id: {"id", "name", "about", "colors", ...}."""
    try:
        import hud_art
        return {look["id"]: look for look in hud_art.themes()}
    except Exception:
        return {}


def _names_in(text: str) -> list[str]:
    """ "town hall and supply depot" -> ["Town Hall", "Supply Depot"]: names of places, at most three words."""
    names = []
    for part in split_list(text):
        part = re.sub(r"^(?:the |a )?(?:row|group|pile|cluster|ring|pair|line|edge|middle|end)s? of (?:the )?(?=\w)", "", part, flags=re.I)      # "the row of stone tombs"
        name = " ".join(word for word in short(part, 3, least=1).split() if word.lower() not in _ARTICLES)
        words = name.split()
        if words and words[-1].lower() in ("district", "blocks", "area", "zone", "section", "quarter", "region") and len(words) > 1:
            words.pop()
        if words and words[0].lower() in ("both", "all", "every", "each", "last", "final") and len(words) > 1:
            words.pop(0)
        if words and re.match(r"[^\W\d]", words[0]) and not re.fullmatch(r"(?:it|them|everything|there|rest|you|player|more|less|least|than|chips|points)", words[0], re.I):
            names.append(" ".join(word if word[1:] != word[1:].lower() else word.capitalize() for word in words))
    return list(dict.fromkeys(names))


_TAKE = r"secur\w*|captur\w*|tak(?:e|ing)|hold(?:ing)?|conquer\w*|defend\w*|control\w*|liberate|occupy|seize"
_DO = (r"close|shut|secure|capture|take|hold|conquer|defend|destroy|find|collect|reach|return|steal|bring|deliver|survive|escape|win|clear|kill|"
       r"defeat|rescue|protect|build|grow|harvest|plant|sell|cook|serve|open|light|repair|fix|solve|push|match|finish|get|make|catch|"
       r"earn|feed|explore|talk|discover|gather|craft|snatch|unlock|save|activate|reclaim|cross|climb|raise|complete|free|beat")


_WAYS_TO_GO = ((r"\b(?:north|south)?-?west", -1, 0), (r"\b(?:north|south)?-?east", 1, 0), (r"\bnorth", 0, -1), (r"\bsouth", 0, 1))
# Where such a place lies on the small map: (west to east, north to south) -> x, y.
_LIES = {(0, 0): (.50, .56), (-1, 0): (.16, .50), (1, 0): (.82, .54), (0, -1): (.50, .18), (0, 1): (.50, .88),
         (-1, -1): (.24, .22), (1, -1): (.78, .22), (-1, 1): (.24, .82), (1, 1): (.78, .80)}


def _way(name: str, layout: str) -> tuple[int, int] | None:
    """Where a place lies by its name or by what the layout says about it: "West Industrial", "hangars in the east"."""
    parts = [part for part in re.split(r"[.;,:]", layout) if name and all(word in part.lower() for word in name.lower().split())]
    for text in (name, *parts):
        found = [(x, y) for pattern, x, y in _WAYS_TO_GO if re.search(pattern, text, re.I)]
        if found:
            return max(-1, min(1, sum(x for x, _y in found))), max(-1, min(1, sum(y for _x, y in found)))
        if re.search(r"\b(?:central|cent(?:er|re)|middle)\b", text, re.I):
            return 0, 0
    return None


def _lay_out(rows: list[dict], layout: str) -> list[dict]:
    """The same rows with their way from the middle ("way", None if nobody said it) and which one is being taken now ("now")."""
    ways: list[tuple[int, int] | None] = []
    for row in rows:
        way = _way(row["name"], layout) if row["place"] else None
        ways.append(way if way not in ways else None)
    if rows and rows[0].get("take"):
        first = ways.index((0, 0)) if (0, 0) in ways else 0
    else:                                 # one after the other: of three, the first is done
        first = 1 if len(rows) > 2 else 0
    return [{**row, "way": way, "now": number == first, "done": number < first and not row.get("take")}
            for number, (row, way) in enumerate(zip(rows, ways))]


def goals(game: _Game, place: dict | None = None) -> tuple[str, list[dict]]:
    """The headline of the goal and its rows, from the first (or this) map: places to take, or things to do one after the other."""
    place = place or (game.maps[0] if game.maps else {"objective": "", "layout": "", "name": ""})
    title, rows = _goal_rows(game, place)
    return title, _lay_out(rows, place["layout"])


def _goal_rows(game: _Game, place: dict) -> tuple[str, list[dict]]:
    aim = place["objective"] or game.t["play"]["win"] or (game.t["play"]["loop"] or [""])[-1]
    verb = re.match(rf"\s*({_DO})\b", aim, re.I)
    verb_word = sentence(verb[1].lower()) if verb else ""
    if verb and not re.search(rf"\b(?:{_TAKE})\b", aim, re.I):       # "Close the north gate, the crane gate and the tunnel gate"
        parts = split_list(re.split(r"[.;]|\bthen\b", aim[verb.end():])[0])
        if len(parts) > 2 and not any(re.match(rf"(?:{_DO})\b", part, re.I) for part in parts) and len(names := _names_in(", ".join(parts))) > 2:
            names = names[:6]
            return f"{verb_word} {_COUNT_WORD[len(names)]}", [{"name": name, "place": True, "take": False} for name in names[:hud_rules.MOST_ROWS]]
    if re.search(rf"\b(?:{_TAKE})\b", aim, re.I):
        listed = re.search(r"\b(?:hot ?spots?|zones?|places|points|areas|goals?|objectives?|targets?|bases|flags)\s*:\s*([^.]+)",
                           place["layout"], re.I)
        names = _names_in(listed[1]) if listed else []
        if len(names) < 2:
            rest = aim[verb.end():] if verb else ""
            names = _names_in(re.split(rf"\.|;|\bthen\b|\band (?:{_DO})\b", rest, flags=re.I)[0])
            names = names if len(names) > 1 else []
        if 1 < len(names) <= 6:
            names = names[:hud_rules.MOST_ROWS + 1]
            title = f"{verb_word if verb_word in ('Secure', 'Capture', 'Take', 'Hold', 'Defend', 'Conquer') else 'Take'} {_COUNT_WORD[len(names)]}"
            return title, [{"name": name, "place": True, "take": True} for name in names[:hud_rules.MOST_ROWS]]
    steps = []
    for part in re.split(rf"[.;]\s*|,?\s*\bthen\b\s*|,\s*(?=(?:and )?(?:{_DO})\b)|\band\s+(?=(?:{_DO})\b)", aim, flags=re.I):
        step = short(re.sub(r"^\s*and\s+", "", part))
        if re.fullmatch(r"\w+ (?:it|them|there)", step, re.I):        # "... and hold it for 60 seconds"
            continue
        if len(step.split()) > 1 or (step and not steps):
            steps.append({"name": sentence(step), "place": False, "amount": _goal_amount(part)})
    words = " ".join(game.t["screen"]["hud"]).lower()
    title = next((said.capitalize() for said in ("quest", "mission", "tasks", "orders", "objective") if said.rstrip("s") in words), "")
    title = {"Objective": "Goal"}.get(title, title) or ("Quest" if game.kind == "rpg" else "To do" if game.kind == "farm" else "Goal")
    return title, steps[:3] or [{"name": sentence(short(game.t["idea"]["one_line"])) or "Look around", "place": False, "amount": 0}]


def _goal_amount(text: str) -> int:
    found = re.search(rf"\b(\d+|{'|'.join(_NUMBER)})\s+(?!seconds?|minutes?|metres?|meters?|hours?|times?)\w+", text, re.I)
    value = _number(found[1]) if found else None
    return value if value and 1 < value <= 100 else 0


def _unit(game: _Game) -> dict:
    """The unit whose picture stands in the "selected" plate."""
    own = [c for c in game.friends if _FIGHTERS.search(f"{c['role'].replace('-', ' ')} {c['name']}")] or game.friends
    first = own[0] if own else {"name": "Your unit", "role": "unit", "count": 3}
    _title, rows = goals(game)
    goal = next((row["name"] for row in sorted(rows, key=lambda row: not row["now"]) if row["place"]), "")
    does = " ".join([*(text for _press, text in game.controls), *game.t["play"]["loop"]]).lower()
    orders = [word for word, pattern in (("Attack", r"attack"), ("Move", r"move|send"), ("Build", r"build"), ("Gather", r"gather|harvest"),
                                         ("Guard", r"guard|defend"), ("Hold", r"hold")) if re.search(rf"\b(?:{pattern})", does)] or ["Move"]
    follow = f"Hold {goal}" if goal and len(goal.split()) < 4 else next((o for o in orders[1:]), "")
    return {"title": clip(first["name"], 26), "role": first["role"], "count": min(first["count"], 9),
            "orders": [orders[0], *([follow] if follow and follow != orders[0] else [])]}


def _icon_words(*texts: str) -> list[str]:
    """Words to look an icon up by: the whole name, then its last word, then the others."""
    out = []
    for text in texts:
        words = re.findall(r"[a-z]+", re.sub(r"\bflies\b", "bug", str(text).lower().replace("-", " ")))      # what frogs catch, not what birds do
        words = [word for word in words if word not in _ARTICLES | {"main", "heavy", "light", "small", "big", "enemy", "player", "friendly"}]
        out += [" ".join(words), *reversed(words)] if words else []
    return out


_LISTED = r"(?:{words})\w*\s*(?::|\(|such as|like)\s*(?:e\.g\.\s*)?([^.);:]+)"


def _keys_of(press: str) -> list[str]:
    """ "1-4" -> 1 2 3 4, "Q / E" -> Q E, "Left Shift" -> Shift."""
    span = re.fullmatch(r"\s*(\d)\s*(?:-|\u2013|to|\.\.+)\s*(\d)\s*", press)
    if span and int(span[1]) < int(span[2]):
        return [str(n) for n in range(int(span[1]), int(span[2]) + 1)]
    return [key for part in split_list(press) if (key := _key(part))]


def _key(press: str) -> str:
    """How a key is written on its small plate; a mouse move or a long text is no plate."""
    text = re.sub(r"\b(?:key|button|bar|the|press|hold|left|right)\b", " ", press, flags=re.I) if not re.search(
        r"click|mouse", press, re.I) else press
    text = " ".join(text.split())
    if re.fullmatch(r"space", text, re.I) or re.search(r"space ?bar", press, re.I):
        return "Space"
    return text.upper() if len(text) == 1 else text.capitalize() if 1 < len(text) <= 5 and text.isalnum() else ""


def _mouse(press: str) -> list[str]:
    """ "Left click" -> LMB: hud_paint draws a mouse for it."""
    found = re.search(r"\b(left|right|middle)\b.*\b(?:click|mouse|button)|\bmouse.*\b(left|right|wheel)\b", press, re.I)
    return [{"left": "LMB", "right": "RMB"}.get((found[1] or found[2]).lower(), "Wheel")] if found else []


_SHORTER = {"reinforcement": "Backup", "reinforcements": "Backup", "countermeasure": "Flares", "countermeasures": "Flares", "invisibility": "Hide",
            "flashlight": "Light", "teleportation": "Teleport", "regeneration": "Heal", "acceleration": "Boost"}


def _slot_name(text: str) -> str:
    """What fits under a slot: at most two words and about thirteen letters."""
    name = short(text, 2, least=1)
    words = [_SHORTER.get(word.lower(), word) for word in name.split() if word.lower() not in _ARTICLES]
    if len(" ".join(words)) > 13 and len(words) > 1:
        words = [min((word for word in words if len(word) > 2), key=lambda word: (len(word) > 11, -words.index(word)))]
    return " ".join(words)


def _slots(game: _Game, want: dict) -> list[dict]:
    """Abilities, spells, gadgets or towers: name, key and price from wherever the template tells them."""
    if "slots" in want:
        return hud_wishes.slots(want, game)
    words, names, source = want["words"].lower(), [], ""
    towers = "tower" in words or game.kind == "tower_defence" and "helper" not in words
    if want["inside"] and not re.search(r"\b(?:shows?|picture|needed|when)\b", want["inside"], re.I):
        names, source = split_list(want["inside"]), "the line"
    if want["value"] in ("button", "loaded"):
        towers = False
    if not names and towers:
        names = [re.sub(r"\s*\btower\b\s*", " ", c["name"], flags=re.I).strip() or c["name"] for c in game.cast
                 if re.search(r"\b(?:tower|turret|cannon|trap)\b", f"{c['role'].replace('-', ' ')} {c['name']}", re.I) and c not in game.enemies]
    if not names:
        kinds = r"tower|turret" if towers else r"abilit|spell|gadget|skill|power|counter-?measure|weapon|booster|helper|hint|magic"
        for text in [*(does for _press, does in game.controls), game.text]:
            listed = re.search(_LISTED.format(words=kinds), text, re.I)
            if listed and 1 < len(split_list(listed[1])) <= 8:
                names, source = split_list(listed[1]), "controls"
                break
    if not names:      # "Reinforcement cooldown": the word before says which one
        own = short(re.sub(r"\b(?:cool-?downs?|icons?|buttons?|slots?|bar|abilit\w+|skills?|spells?|gadgets?|powers?|menu|row|timers?)\b", " ",
                           want["words"], flags=re.I), 2, least=1)
        names = [own] if own and not re.fullmatch(r"(?:helper|booster|tower|spell|magic|action|gadget|weapon|counter-?measure|special)s?", own, re.I) else []
    if not names:      # keys that do something of their own
        for press, does in game.controls:
            if _keys_of(press) and not re.search(r"\b(?:move|walk|drive|steer|fly|run|jump|look|turn|pause|menu|select|camera|zoom|interact|"
                                                 r"pick up|open|accelerate|brake|rotate|shoot|fire|aim|reload|sprint|crouch|talk|start|restart|again|"
                                                 r"choose|push|steer|accelerate|use)\b", does, re.I):
                names.append(short(does, 2, least=1))
    out, used = [], set()
    for name in names[:6]:
        plain = _slot_name(name)
        if not plain or slug(plain) in used:
            continue
        used.add(slug(plain))
        out.append({"id": slug(plain), "icon": game.icon(*_icon_words(plain), *_icon_words(want["words"]), "star"), "name": sentence(plain)})
    row = None if want["value"] == "button" else next(((press, does) for press, does in game.controls if len(_keys_of(press)) >= max(2, len(out))
                and (re.search(r"abilit|spell|gadget|skill|power|weapon|tower|build|slot|item|tool", does, re.I)
                     or any(item["name"].lower() in does.lower() for item in out))), None)
    keys = _keys_of(row[0]) if row else []
    for number, item in enumerate(out):
        if keys:
            item["key"] = keys[number] if number < len(keys) else ""
        else:
            about = set(game_template.key_words(item["name"]))
            item["key"] = next((key[0] for press, does in game.controls if about and about <= set(game_template.key_words(does))
                                and (key := _keys_of(press) or _mouse(press))), "")
    if not any(item["key"] for item in out) and out and want["value"] != "loaded":      # one key uses the chosen one: it belongs to the first
        for press, does in game.controls:
            if re.search(r"abilit|spell|gadget|skill|power", does, re.I) and _keys_of(press):
                out[0]["key"] = _keys_of(press)[0]
                break
    seen: set[str] = set()
    for number, item in enumerate(out):
        if item["key"] in seen or not item["key"]:
            item.pop("key")
        else:
            seen.add(item["key"])
        item["sample"] = [{"state": "ready"}, {"state": "ready"}, {"state": "waiting", "left": 9, "total": 14}, {"state": "ready"}][number % 4]
        if towers and source != "the line":
            item["sample"] = {"state": "locked" if number == 3 else "ready"}
            item["name"] = f"{item['name']} {50 + 40 * number}"          # what it costs belongs to its name
    if want["value"] == "loaded":
        for number, item in enumerate(out):
            item["sample"] = {"state": "waiting", "left": 3, "total": 8} if number % 2 else {"state": "ready"}
    elif len(out) > 1 and not towers:
        out[0]["sample"] = {"state": "active", "left": 5, "total": 8}
    return out


_ITEMS = (  # words in the template, icon, how many the sample shows (0 = one thing, no number)
    (r"watering can|water(?:s|ing)? (?:the )?(?:crops|plants|field)", "watering can", 0), (r"hoe", "hoe", 0), (r"pickaxe|mine ore|mining", "pickaxe", 0),
    (r"axe|chop\w*", "axe", 0), (r"shovel|dig(?:s|ging)?", "shovel", 0), (r"scythe|sickle", "scythe", 0), (r"fishing(?: rod)?", "fishing rod", 0),
    (r"swords?", "sword", 0), (r"bows?|arrows?", "bow", 0), (r"spears?", "spear", 0), (r"torch(?:es)?", "torch", 3), (r"flashlight", "flashlight", 0),
    (r"noodles?|soups?|bowls?|ramen", "soup", 0), (r"seeds?|plant(?:s|ing)?", "seeds", 12), (r"wood|logs?|timber", "wood", 24), (r"stones?|rocks?", "stone", 16), (r"potions?", "potion", 3),
    (r"bandages?|med-?kits?|first aid", "bandage", 2), (r"eggs?", "egg", 2), (r"wheat|grain|corn", "wheat", 18), (r"carrots?|vegetables?|crops?", "carrot", 9),
    (r"milk", "milk", 4), (r"bread", "bread", 2), (r"berries|fruits?|apples?", "apple", 5), (r"fish", "fish", 3), (r"meat", "meat", 2), (r"ropes?", "rope", 1),
    (r"keys?", "key", 1), (r"batter(?:y|ies)", "battery", 2), (r"grenades?", "grenade", 3), (r"letters?|notes?", "letter", 1),
)
_ITEMS = tuple(row for row in _ITEMS if row[1] != "fishing rod" or standards.possible("water"))     # no rod where there is no water
_GOOD_FOR = {
    "watering can": "Water makes the crops grow", "hoe": "Makes the ground ready for seeds", "pickaxe": "Breaks stone and ore", "axe": "Turns trees into wood",
    "shovel": "Digs where the ground is soft", "scythe": "Cuts a whole row at once", "fishing rod": "Catches fish at the water", "sword": "Strikes whoever stands close",
    "bow": "Hits from far away", "spear": "Keeps an enemy at a distance", "torch": "Light where it is dark", "flashlight": "Light where it is dark",
    "seeds": "Plant them and water them", "wood": "For building and for the fire", "stone": "For building", "potion": "Gives back some health",
    "bandage": "Closes a wound", "egg": "Sell it or cook with it", "wheat": "Sell it or bake bread", "carrot": "Sell it or eat it", "milk": "Sell it or drink it",
    "bread": "Makes you full", "apple": "Makes you a little less hungry", "fish": "Better when it is cooked", "meat": "Better when it is cooked",
    "soup": "Bring it while it is hot", "rope": "Holds things together", "key": "Opens a door somewhere", "battery": "Keeps a light burning", "grenade": "Clears a room", "letter": "Somebody wrote this",
}


def _thing(icon: str, count: int = 0) -> dict:
    """One thing for a bag or a tool row."""
    return {"icon": icon, "count": count, "name": sentence(icon), **({"line": _GOOD_FOR[icon]} if icon in _GOOD_FOR else {})}


_TOOLS = {"watering can", "hoe", "pickaxe", "axe", "shovel", "scythe", "fishing rod", "sword", "bow", "spear", "torch", "flashlight"}


def _hotbar(game: _Game, want: dict) -> tuple[int, dict, list[str]]:
    """(how many slots, sample, other things that can be carried)"""
    if "count" in want:
        return hud_wishes.places(want, game)
    one = re.search(r"\b(?:carried|carrying|held|holds?|in (?:\w+ )?hands?)\b", want["words"], re.I) and not re.search(r"\bitems\b", want["words"], re.I)
    said = re.search(rf"\b(\d+|{'|'.join(_NUMBER)})[ -](?:slots?|items?|places)\b", f"{want['words']} {want['inside']}", re.I)
    listed = split_list(want["inside"]) if want["inside"] and len(split_list(want["inside"])) > 1 else []
    have = [(game.icon(*_icon_words(name)), 0) for name in listed]
    have += [(icon, count) for pattern, icon, count in _ITEMS if game.says(pattern) and icon not in [i for i, _c in have]]
    if game.kind == "farm" and sum(icon in _TOOLS for icon, _count in have) < 3:      # what every farm works with
        have += [(icon, 0) for icon in ("watering can", "hoe", "axe") if icon not in [i for i, _c in have]]
    if not listed:
        have.sort(key=lambda row: row[0] not in _TOOLS)                               # tools first, then what lies in the bag
    if one:
        loose = [icon for icon, _count in have if icon not in _TOOLS] or [icon for icon, _count in have] or [game.icon("bag", "crate")]
        return 1, {"items": [{"icon": loose[0], "count": 0, "name": sentence(loose[0])}], "selected": 0}, loose[1:8]
    keys = max([len(_keys_of(press)) for press, does in game.controls if re.search(r"\b(?:tools?|items?|slots?)\b", does, re.I)] or [0])
    slots = min(10, max(3, _number(said[1]) or 8)) if said else min(keys, 10) if keys > 2 else max(6, min(8, len(have) + 2))
    shown = have[:max(3, slots - 2)] or [(game.icon("bag", "crate"), 0)]
    return slots, {"items": [{"icon": icon, "count": count, "name": sentence(icon)} for icon, count in shown], "selected": 0}, \
        [i for i, _c in have[len(shown):16]]


# ---------------------------------------------------------------------------
# The map in the sample: something that looks like this game's ground
# ---------------------------------------------------------------------------

_SPOTS = ((.50, .56), (.16, .50), (.82, .54), (.34, .20), (.72, .22), (.26, .82))
_GROUND = ("roads", "blocks", "land", "water")
# A counter, a kitchen: such a place has no map. Its card shows its picture.
_INDOORS = re.compile(r"\b(?:stalls?|counters?|kitchens?|restaurants?|caf[e\u00e9]s?|diners?|bakery|bedrooms?|living rooms?|offices?|table ?tops?)\b", re.I)


def _spots(rows: list[dict]) -> list[tuple[float, float]]:
    """A place on the map for every goal: where its name says it is, the others where there is room."""
    said = [_LIES.get(row.get("way") or (), None) for row in rows]
    free = [spot for spot in _SPOTS if all(abs(spot[0] - x) + abs(spot[1] - y) > .2 for x, y in filter(None, said))]
    return [spot or (free.pop(0) if free else _SPOTS[number % len(_SPOTS)]) for number, spot in enumerate(said)]


def _map_card(game: _Game, number: int) -> dict:
    """The picture on the card of a map: its ground and the places to win, no units. The same ground twice is turned round."""
    place = game.maps[number]
    if game.kind in ("racing", "puzzle"):
        drawn = _map_sample(game, [], place, number)
        return {key: drawn[key] for key in ("roads", "blocks", "rings", "dots")}
    if _INDOORS.search(f"{place['about']} {place['layout']}"):
        return {}
    rows = [row for row in goals(game, place)[1] if row["place"]]
    named = len(rows) > 1 and any(row["way"] for row in rows)
    drawn = _map_sample(game, rows if len(rows) > 1 else [{"place": True}] * 3, place)
    drawn["rings"] = [[*ring[:3], "warn"] for ring in drawn["rings"]]       # nobody has taken anything there yet
    alike = sum(all(other.get(key) == drawn.get(key) for key in _GROUND) for other in (_map_sample(game, [], other) for other in game.maps[:number]))
    turns = ((0, 0), (1, 0), (0, 1), (1, 1))[alike % 4]

    def turned(row: list) -> list:
        out = list(row)
        for place, axis in enumerate((0, 1, 0, 1)[:2 if len(row) < 4 or len(row) < 5 and isinstance(row[-1], str) else 4]):
            if turns[axis]:
                out[place] = round(1 - row[place], 3)
        return out
    ends = [part for row in drawn["roads"] for part in row[:4]]
    if ends and 0 < min(ends) and max(ends) < 1:             # rooms end inside the map: made as wide as the card, so that they fill it
        def flat(row: list) -> list:
            return [round(.5 + (part - .5) * .5, 3) if axis in ((1,) if isinstance(row[-1], str) else (1, 3)) else
                    round(part * .6, 3) if axis == 4 else part for axis, part in enumerate(row)]
        drawn = {key: [flat(row) for row in drawn[key]] for key in ("roads", "blocks", "rings")}
    if any(abs(ring[1] - .5) > .19 for ring in drawn["rings"]):     # a card shows only the middle of the height
        drawn["rings"] = [[ring[0], round(.5 + (ring[1] - .5) * .5, 3), *ring[2:]] for ring in drawn["rings"]]
    blocks = [turned(row) for row in drawn["blocks"]]
    return {"roads": [turned(row) for row in drawn["roads"]], "rings": [row if named else turned(row) for row in drawn["rings"]],
            "blocks": [[min(a, c), min(b, d), max(a, c), max(b, d)] for a, b, c, d in blocks],
            **{key: [turned(row) for row in drawn[key]] for key in ("land", "water") if drawn.get(key)}, **({"sea": True} if drawn.get("sea") else {})}


# Land in the sea: x, y and half its width.
_ISLANDS = [[.17, .48, .085], [.10, .56, .05], [.82, .55, .10], [.90, .47, .055], [.35, .19, .07], [.72, .21, .085], [.79, .14, .05], [.26, .82, .075],
            [.50, .55, .06], [.62, .88, .05], [.90, .84, .04], [.06, .18, .035]]


def _afloat(game: _Game, about: str) -> bool:
    """Does this game happen on the water between islands?"""
    return bool(re.search(r"\b(?:seas?|oceans?|islands?|isles?|archipelago|caribbean|lagoon|bay)\b", about)
                and re.search(r"\b(?:sail\w*|boats?|ships?|rafts?|submarines?|fleet|navy|naval)\b", " ".join(
                    [game.t["idea"]["one_line"], game.t["idea"]["pitch"], *game.t["play"]["loop"], *(does for _press, does in game.controls)]), re.I)
                and not re.search(r"\bspace\s?ships?|\bstarships?|\bshipwreck", game.text, re.I))


def _map_sample(game: _Game, rows: list[dict], place: dict | None = None, number: int = 0) -> dict:
    here = [place] if place else game.maps[:1]
    about = " ".join(f"{m['name']} {m['about']} {m['layout']}" for m in here).lower()
    about += "" if place else " " + game.t["world"]["setting"].lower()
    sample: dict[str, Any] = {"roads": [], "blocks": [], "rings": [], "dots": [], "me": [.5, .7, 0]}
    if place and game.kind == "racing":                      # three tracks for three cards, each one closed
        loop = (((.10, .40), (.24, .30), (.76, .30), (.90, .40), (.90, .56), (.78, .68), (.62, .68), (.62, .48), (.42, .48), (.42, .68), (.22, .68), (.10, .56), (.10, .40)),
                ((.08, .60), (.18, .32), (.34, .30), (.42, .50), (.56, .52), (.62, .30), (.84, .28), (.93, .46), (.80, .56), (.86, .70), (.60, .74), (.08, .60)),
                ((.08, .34), (.50, .30), (.92, .42), (.86, .66), (.66, .70), (.62, .50), (.44, .48), (.38, .68), (.14, .70), (.08, .34)))[number % 3]
        return {**sample, "roads": [[*a, *b, .045] for a, b in zip(loop, loop[1:])], "dots": [[*loop[1], "accent"]], "me": None}
    if place and game.kind == "puzzle":                      # a board with marks and what has to be pushed there
        tiles = [(x, y) for y in range(3) for x in range(7) if (x, y) not in (((0, 0), (6, 2)), ((3, 0), (0, 2), (6, 0)), ((2, 1), (4, 1), (0, 0)))[number % 3]]
        sample["blocks"] = [[round(.08 + x * .12, 3), round(.32 + y * .12, 3), round(.19 + x * .12, 3), round(.43 + y * .12, 3)] for x, y in tiles]
        ends = ((5, 0), (5, 1), (1, 2), (3, 2))[:2 + 2 * (number % 2)]
        sample["rings"] = [[round(.135 + x * .12, 3), round(.375 + y * .12, 3), .035, "good"] for x, y in ends]
        pushed = ((2, 1), (3, 1), (1, 1), (5, 2))[:len(ends)]
        sample["dots"] = [[round(.135 + x * .12, 3), round(.375 + y * .12, 3), "warn"] for x, y in pushed]
        return {**sample, "me": None}
    if game.kind == "racing":
        loop = ((.20, .28), (.44, .14), (.74, .20), (.86, .44), (.66, .56), (.74, .82), (.42, .88), (.30, .62), (.14, .52), (.20, .28))
        sample["roads"] = [[*a, *b, .055] for a, b in zip(loop, loop[1:])]
        sample["dots"] = [[.60, .165, "text"], [.80, .32, "text"], [.76, .50, "text"], [.24, .57, "text"]]
        return {**sample, "me": [.58, .85, 285]}
    afloat = _afloat(game, about)
    if afloat:
        sample.update(sea=True, land=_ISLANDS)
    elif re.search(r"\b(?:airfield|airport|air ?base|runway)s?\b", about):
        sample["roads"] = [[.10, .24, .90, .24, .12], [.10, .62, .90, .62, .07], [.22, .24, .22, .62, .05], [.78, .24, .78, .62, .05],
                           [.50, .62, .50, 1, .05]]
        sample["blocks"] = [[.30, .72, .42, .86], [.58, .72, .70, .86], [.76, .72, .88, .86], [.34, .36, .44, .48], [.56, .36, .66, .48]]
    elif re.search(r"\b(?:dungeon|mansion|house|corridor|rooms?|hospital|school|castle|(?<!gas )(?<!petrol )(?<!fuel )station|bunker|cave|temple|tomb|crypt|deck|ship)s?\b", about):
        sample["blocks"] = [[.08, .10, .40, .36], [.52, .08, .92, .30], [.10, .52, .34, .90], [.48, .44, .72, .66], [.58, .78, .92, .94]]
        sample["roads"] = [[.40, .23, .52, .23, .05], [.24, .36, .24, .52, .05], [.62, .30, .62, .44, .05], [.34, .62, .48, .62, .05],
                           [.64, .66, .64, .78, .05]]
    elif re.search(r"\b(?:river|valley|canal|stream|creek|bridges?)\b", about):
        sample["water"] = [[0, .44, .30, .56, .15], [.30, .56, .62, .44, .15], [.62, .44, 1, .54, .15]]
        sample["roads"] = [[.30, 0, .345, .50, .045], [.345, .50, .28, 1, .045], [.74, 0, .72, .48, .045], [.72, .48, .78, 1, .045]]
        sample["blocks"] = [[.46, .70, .60, .84], [.82, .10, .94, .22], [.06, .72, .18, .86], [.46, .14, .60, .26]]
        over = {(-1, 0): (.335, .53), (1, 0): (.72, .48)}                    # west and east of a river are its bridges
        rows = [{**row, "spot": over.get(row.get("way"))} if re.search("bridge", row.get("name", ""), re.I) else row for row in rows]
    elif re.search(r"\b(?:islands?|isles?)\b", about):
        sample.update(sea=True, land=[[.50, .52, .34], [.34, .40, .20], [.68, .64, .19], [.64, .34, .17]])
        sample["roads"] = [[.22, .62, .42, .54, .04], [.42, .54, .62, .34, .04], [.42, .54, .58, .80, .04]]
        sample["blocks"] = [[.28, .32, .38, .42], [.62, .52, .74, .62]]
    elif re.search(r"\b(?:coast|harbou?r|port|docks?|beach|shore|seaside|pier|lake)s?\b", about):
        sample["water"] = [[0, .06, .40, .10, .26], [.40, .10, 1, .05, .26]]
        sample["roads"] = [[0, .38, 1, .34, .06], [.30, .36, .30, 1, .05], [.66, .35, .66, 1, .05], [.30, .72, .66, .72, .05], [.50, .36, .50, .10, .05]]
        sample["blocks"] = [[.08, .48, .22, .62], [.38, .44, .58, .62], [.74, .46, .92, .60], [.40, .80, .58, .92], [.76, .74, .90, .90]]
    elif re.search(r"\b(?:highways?|gas station|petrol station|motorways?|country roads?)\b", about):
        sample["roads"] = [[0, .74, 1, .66, .10], [.50, .70, .50, .46, .06]]
        sample["blocks"] = [[.34, .30, .56, .46], [.64, .34, .78, .46], [.40, .53, .44, .57], [.50, .53, .54, .57]]
    elif game.kind == "tower_defence":
        sample["roads"] = [[0, .28, .42, .28, .07], [.42, .28, .42, .64, .07], [.42, .64, .76, .64, .07], [.76, .64, .76, .22, .07], [.76, .22, 1, .22, .07]]
        sample["blocks"] = [[.14, .44, .26, .56], [.54, .36, .66, .48], [.52, .78, .64, .90]]
    elif re.search(r"\b(?:forest|wood|field|meadow|farm|village|jungle|desert|hills?|mountain)s?\b", about):
        sample["roads"] = [[0, .64, .38, .56, .05], [.38, .56, .66, .30, .05], [.66, .30, 1, .24, .05], [.38, .56, .58, 1, .05]]
        sample["blocks"] = [[.12, .20, .30, .36], [.70, .56, .88, .74], [.44, .12, .54, .20]]
    elif game.kind == "rts" or re.search(r"\b(?:city|cities|towns?|streets?|districts?|downtown|suburbs?|battle\w*|blocks?)\b", about):
        sample["roads"] = [[.31, 0, .31, 1, .07], [.51, 0, .51, 1, .07], [.70, 0, .70, 1, .07], [0, .30, 1, .30, .07], [0, .60, 1, .60, .07],
                           [0, .84, 1, .84, .07]]
    else:                                                    # nothing is known about it: open ground, not somebody's streets
        sample["blocks"] = [[.16, .18, .34, .32], [.62, .20, .80, .38], [.22, .66, .36, .80], [.68, .68, .84, .80]]
    places = [row for row in rows if row["place"]] or rows[:1]
    for number, (row, spot) in enumerate(zip(places, _spots(places))):
        now = row.get("now", number == 0)                    # the same colours as in the list of goals
        tone = ("good" if now else "bad" if game.enemies else "warn") if row.get("take") else "accent" if now else "good" if row.get("done") else "warn"
        sample["rings"].append([*(row.get("spot") or spot), .075, tone])
    if game.friends and game.kind in ("rts", "tower_defence"):
        sample["dots"] += [[.49, .62, "good"], [.52, .68, "good"], [.46, .59, "good"], [.53, .76, "good"], [.49, .82, "good"]]
    if game.enemies:
        sample["dots"] += [[.63, .40, "bad"], [.36, .62, "bad"], [.66, .73, "bad"]] if afloat else \
            [[.55, .53, "bad"], [.20, .46, "bad"], [.79, .60, "bad"], [.74, .44, "bad"]]
    return sample


# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------

def _rgb(colour: str) -> tuple[float, float, float]:
    digits = str(colour).lstrip("#")
    return tuple(int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4))      # type: ignore[return-value]


def _hex(rgb: Iterable[float]) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, part)) * 255):02x}" for part in rgb)


def brightness(colour: str) -> float:
    """Relative luminance, 0 black to 1 white."""
    r, g, b = (part / 12.92 if part <= .04045 else ((part + .055) / 1.055) ** 2.4 for part in _rgb(colour))
    return .2126 * r + .7152 * g + .0722 * b


def contrast(one: str, other: str) -> float:
    a, b = sorted((brightness(one), brightness(other)), reverse=True)
    return (a + .05) / (b + .05)


def blend(front: str, back: str, solid: float) -> str:
    return _hex(f * solid + b * (1 - solid) for f, b in zip(_rgb(front), _rgb(back)))


# A plate is not quite solid. Measured against a middling bright world behind it.
WORLD = "#808080"
PLATE = .86


def readable(colour: str, panel: str, wanted: float = hud_rules.LEAST_CONTRAST + .1) -> str:
    """The same colour, just light (or on a light plate dark) enough to be read on the plate."""
    ground = blend(panel, WORLD, PLATE)
    hue, light, full = colorsys.rgb_to_hls(*_rgb(colour))
    step = .01 if brightness(ground) < .3 else -.01
    while contrast(_hex(colorsys.hls_to_rgb(hue, light, full)), ground) < wanted and 0 < light + step < 1:
        light += step
    return _hex(colorsys.hls_to_rgb(hue, light, full))


def _hue_gap(one: float, other: float) -> float:
    return min(abs(one - other), 360 - abs(one - other))


# These looks have plain white frames that take any colour, so their plates take the quiet colour of the game.
# The others are painted, or have a family of colours of their own: the game gives them only its accent.
_TAKES_COLOUR = ("", "neutral", "military-combat")


def colours(template: dict, theme: str = "") -> dict[str, str]:
    """The colours of the look, with the game's own ones where they fit, moved just far enough to be read and told apart."""
    base = {**COLOURS, **_looks().get(theme, {}).get("colors", {})}
    palette = []
    for row in game_template.apply_patch(template, {})["look"]["palette"]:
        hue, light, full = colorsys.rgb_to_hls(*_rgb(row["hex"]))
        palette.append((row["hex"], hue * 360, light, full, full * (1 - abs(2 * light - 1))))     # the last one: how colourful
    if not palette:
        return {name: base[name] for name in COLOURS}
    strong = [c for c in palette if c[4] > .22]

    def own(low: float, high: float, usual: str, least: float) -> str:
        """The strongest palette colour between two hues, made vivid enough to mean something."""
        fits = [c for c in strong if c[4] > .30 and (low <= c[1] <= high if low <= high else c[1] >= low or c[1] <= high)]
        if not fits:
            return usual
        best = max(fits, key=lambda c: c[4])
        return _hex(colorsys.hls_to_rgb(best[1] / 360, max(.50, min(best[2], .60)), max(best[3], least)))

    def turn(colour: str, low: float, high: float) -> str:
        """Orange stays away from red, so that "look here" and "danger" are two things."""
        hue, light, full = colorsys.rgb_to_hls(*_rgb(colour))
        around = hue * 360 if hue < .75 else hue * 360 - 360
        return _hex(colorsys.hls_to_rgb((max(low, min(high, around)) % 360) / 360, light, full))
    out = dict(base)
    if theme in _TAKES_COLOUR:
        # Plates and their edges are one calm family: the quietest middle colour of the game, rather cool than brown.
        tint = min(palette, key=lambda c: abs(c[2] - .42) + c[4] + (.15 if 15 < c[1] < 75 and c[4] > .04 else 0))
        out["panel"] = _hex(colorsys.hls_to_rgb(tint[1] / 360, .088, min(tint[3], .26)))
        out["line"] = _hex(colorsys.hls_to_rgb(tint[1] / 360, max(.40, min(.48, tint[2])), min(tint[3], .16)))
        lightest = max(palette, key=lambda c: c[2])
        text = lightest[0] if lightest[2] > .78 and lightest[4] < .14 else _hex(colorsys.hls_to_rgb(
            (lightest if lightest[2] > .7 else tint)[1] / 360, .89, .28 if lightest[2] > .7 else min(tint[3], .12)))
        out["text"] = readable(text, out["panel"], 7.5)
        out["muted"] = readable(blend(out["text"], out["panel"], .62), out["panel"], 4.9)
        out["good"] = own(85, 165, base["good"], .55)
        out["warn"] = turn(own(16, 50, base["warn"], .84), 25, 45)
        out["bad"] = turn(own(340, 14, base["bad"], .84), -6, 4)
    dark = brightness(out["panel"]) < .3
    if out["good"] == base["good"] and any(165 <= c[1] <= 205 for c in strong):
        out["good"] = "#93d658"               # the game itself is turquoise: its "good" is a yellower green
    signal = [colorsys.rgb_to_hls(*_rgb(out[name]))[0] * 360 for name in ("good", "warn", "bad")]
    free = [c for c in strong if all(_hue_gap(c[1], hue) > gap for hue, gap in zip(signal, (50, 26, 26)))]
    if free:
        best = max(free, key=lambda c: c[4])
        out["accent"] = _hex(colorsys.hls_to_rgb(best[1] / 360, max(best[2], .55) if dark else min(best[2], .45), max(best[3], .45)))
    for name in ("good", "warn", "bad", "accent"):
        out[name] = readable(out[name], out["panel"])
    return {name: out[name] for name in COLOURS}


# ---------------------------------------------------------------------------
# Widgets
# ---------------------------------------------------------------------------

_BESIDE = ("top-left", "top-right", "bottom-left", "bottom-right", "top", "bottom")


class _Ids:
    """Every id once, with a readable name when it is taken."""

    def __init__(self) -> None:
        self.taken: set[str] = set()

    def new(self, *names: str) -> str:
        names = tuple(slug(name) for name in names if name) or ("item",)
        for name in names:
            if name not in self.taken:
                break
        else:
            number = 2
            while f"{names[-1]}_{number}" in self.taken:
                number += 1
            name = f"{names[-1]}_{number}"
        self.taken.add(name)
        return name


_CALLS = re.compile(r"^\s*(?:call(?: in| for)?|send(?: in| out)?|launch|deploy|bring in|request|summon|drop|throw)\s+(.+)", re.I)
_BEFORE_THE_THING = re.compile(r"^(?:(?:in|out|an?|the|your|my|new|some|one|another)\s+)+", re.I)
_NO_THING = set("selected unit units them it him her item items thing things what whatever down off out back or and to everyone everybody message letter "
                "switch lever elevator lift".split())


def _called(game: _Game, have: list[str]) -> list[dict]:
    """What a key calls or sends: help, a supply drop, a strike. How long it still takes and how many are left has to be seen too.
    ``have``: the names of the slots that are there already."""
    known = {word.rstrip("s") for name in have for word in game_template.key_words(name)}
    out: list[dict] = []
    for press, does in game.controls:
        found, keys = _CALLS.match(does), _keys_of(press)
        if not found or not keys or len(keys) > 1 or len(out) == 3:
            continue
        thing = re.split(r"\s+(?:or|and|at|to|on|when|if|with|near|from|for|under|behind|by|in|into|over|against|while|that|you)\b|[,;(]",
                         _BEFORE_THE_THING.sub("", found[1]), maxsplit=1, flags=re.I)[0]
        if not thing.split() or thing.split()[0].lower() in _NO_THING:
            continue
        name = _slot_name(re.sub(r"\bre-?inforcement drone\b", "backup drone", thing, flags=re.I))
        words = {word.rstrip("s") for word in game_template.key_words(name)}
        if not name or not words or words & known or game.leaves_out(name):
            continue
        known |= words
        out.append({"id": slug(name), "icon": game.icon(*_icon_words(thing), *_icon_words(name), "star"), "name": sentence(name), "key": keys[0],
                    "sample": {"state": "waiting", "left": 12, "total": 20} if len(out) == 1 else {"state": "ready"}})
    return out


def _wants(game: _Game) -> list[dict]:
    """Everything the screen has to show, the owner's lines first, then what the kind of game needs."""
    wants: list[dict] = []

    def add(new: list[dict], asked: bool) -> None:
        for want in new:
            twin = None if want["kind"] in ("open", "marks") or any(want.get(key) for key in ("made", "slots", "count", "say")) else next((w for w in wants if w["kind"] == want["kind"] and (
                want["kind"] not in ("bar", "number", "abilities", "hotbar") or w["value"] == want["value"] and (
                    want["value"] and want["value"] != "button" or want["kind"] not in ("bar", "number") or w["words"].lower() == want["words"].lower()))), None)
            if twin is None:
                wants.append({**want, "asked": asked})
            elif asked:
                twin["place"] = twin["place"] or want["place"]
            elif want.get("wish"):
                twin.setdefault("wish", want["wish"])

    for line in game.t["screen"]["hud"]:
        add(hud_kinds.at_a_table(_read_line(line), game.kind), True)
    said = sum(1 for want in wants if want["kind"] != "marks")
    for always, only_with, line in _NEEDS[game.kind] if not game.told else ():
        if (always or said < _ENOUGH) and (not only_with or game.says(only_with)):
            new = [want for want in _read_line(line) if not game.leaves_out(want["words"])]
            for want in new:
                want["wish"], want["place"] = want["place"], ""
            if any(w["kind"] == "objectives" for w in wants) and any(w["kind"] == "log" for w in new):
                continue
            add(new, False)
    return wants


def _subject(game: _Game, words: str) -> dict | None:
    """Whose health? "Drone health" -> the cast member called drone."""
    about = [word for word in game_template.key_words(words) if not re.fullmatch(_BARS["health"][0], word)]
    for item in ([game.you] if game.you else []) + game.cast:
        names = set(game_template.key_words(f"{item['role'].replace('-', ' ')} {item['name']}"))
        if names & set(about):
            return item
    return None


def _bar(game: _Game, want: dict, ids: _Ids) -> dict:
    """One bar with its title, icon and sample."""
    if "made" in want:
        return hud_wishes.bar(want["made"], game, ids)
    pattern, title, icons, part, text, tone = _BARS.get(want["value"]) or ("", sentence(want["words"]), (), .7, "", "accent")
    icon = game.icon(*icons, *_icon_words(want["words"]), "star") if pattern else game.known(*_icon_words(want["words"]))
    name = want["value"] or want["words"]
    said = re.search(r"\b(hull|life|shield|armou?r|breath|oxygen|battery|lantern|torch|strength|nitro|turbo|fear|courage|magic|visibility|suspicion)s?\b",
                     want["words"], re.I)
    if said and pattern:
        title = name = sentence(said[1].lower())
        if title in ("Battery", "Shield", "Lantern", "Torch", "Oxygen", "Hull"):
            icon = game.icon(*(("spaceship", "plane", "ship") if title == "Hull" else (title,)), *icons)
    if want["value"] == "health":
        whose = _subject(game, want["words"])
        extra = re.sub(rf"\b(?:{pattern}|bar|meter|player|your|hero|character|points|how|is|are|am|i|damage|condition)\b", " ", want["words"], flags=re.I)
        if whose and not said:
            role = whose["role"].replace("-", " ")
            same = [word for word in short(extra, 2, least=1).lower().split() if word in role.lower() or word in whose["name"].lower()]
            title = sentence(" ".join(same)) if same else clip(whose["name"], 16)
            also = ("sailing ship",) if re.search("ship", title, re.I) and game.says(r"pirates?|sails?|sailing") else ()
            icon, name = game.icon(*also, *_icon_words(title), *_icon_words(whose["name"], role), *icons), title
        elif not said and (own := short(extra, 1, least=1)) and own.lower() not in _WEAK_END:      # base health, castle health
            title, name = sentence(own), own
            icon = game.icon(own, *icons)
    if own := want.get("title"):           # "your wing strength as a second bar"
        title = own if len(own.split()) > 1 or hud_wishes.is_german(want.get("line") or "") else title
    if many := hud_wishes.in_parts(want.get("line") or ""):       # "as 10 small planks, one goes out with each hit": 7 of 10, not 70
        icon, part, text = game.known(*_icon_words(many[1])) or icon, round(round(part * many[0]) / many[0], 2), f"{round(part * many[0])} / {many[0]}"
    return {"id": ids.new(name), "title": title, **({"icon": icon} if icon else {}), "tone": tone,
            "sample": {"value": part, **({"text": text} if text else {})}}


_MONEY = re.compile(r"\b(gold|coins?|credits(?! roll)|gems|dollars|cash)\b", re.I)


def _figure(game: _Game, want: dict, ids: _Ids) -> dict:
    """One number with its icon and, where the icon alone is not enough, its name; in a German line the owner's own word."""
    item = _any_figure(game, want, ids)
    if want.get("title") and "name" in item and hud_wishes.is_german(want.get("line") or ""):
        item["name"] = want["title"]
    return item


def _any_figure(game: _Game, want: dict, ids: _Ids) -> dict:
    value, words = want["value"], want["words"]
    if "made" in want:
        return hud_wishes.figure(want["made"], game, ids)
    most = want.get("most") or 0
    if want.get("exact"):                 # the owner's own word: "rum", "angry guests, 5 is over", "how many zombies are left"
        own = words.strip().lower()
        picture = game.known(hud_kinds.ICONS.get(own, ""), *_icon_words(re.sub(r"\bleft\b", " ", words, flags=re.I)))
        return {"id": ids.new(words), "name": clip(sentence(words), 22), **({"icon": picture} if picture else {}),
                "sample": {"text": f"{max(1, most * 2 // 5)} / {most}" if most else hud_kinds.SAMPLES.get(own, "12"), "tone": "text"}}
    if value not in _NUMBERS:
        if words.lower() in ("things", "items", "thing", "item"):
            found = re.search(r"\bcollect\w*\s+(?:all\s+|the\s+|every\s+|\d+\s+|as many\s+)*([a-z]{3,12})\b", game.text, re.I)
            words = found[1].lower() if found else "stars"
        name = sentence(words)
        amount = _amount(game.text, rf"(?:\w+ )?{re.escape(short(words, 1, least=1).lower().rstrip('s'))}s?", 0)
        both = amount or re.search(r"/|needed|total|of", want["inside"], re.I)
        many = name if name.endswith("s") else name + "s"
        return {"id": ids.new(many), "name": many, "icon": game.icon(*_icon_words(words), "star"),
                "sample": {"text": f"{max(1, (amount or 5) * 2 // 5)} / {amount or 5}" if both else "7", "tone": "text"}}
    _pattern, name, icons, sample = _NUMBERS[value]
    if value == "money":
        said = _MONEY.search(words) or _MONEY.search(game.text)
        word = said[1].lower() if said else "money"
        name = {"coin": "Coins", "coins": "Coins", "gold": "Gold", "credits": "Credits", "gems": "Gems", "cash": "Money"}.get(word, "Money")
        icons = ("gem", "coin") if word == "gems" else icons
    elif value == "lap":
        laps = _amount(game.text, r"laps?", 3)
        sample = f"{min(2, laps)} / {laps}"
    elif value == "place":
        racers = _amount(game.text, r"racers?|karts?|cars?|drivers?|opponents?|rivals?|players?|ships?|riders?", 7)
        sample = f"3 / {racers + 1 if game.says(r'opponents?|rivals?') else max(racers, 4)}"
    elif value == "waves":
        waves = _amount(game.text, r"waves?", 10)
        sample = f"{max(1, waves // 3)} / {waves}"
    elif value == "lives":
        sample = str(_amount(game.text, r"lives", 18 if game.kind == "tower_defence" else 3))
    elif value == "day":
        days = _amount(game.text, r"days", 0)
        sample, name = (f"{max(1, days // 3)} / {days}", "Days") if days else ("Day 3", "")
    elif value == "level":
        sample = "2"
        icons = ("stairs", "flag") if game.kind in ("puzzle", "platformer") else icons      # a place there, not experience
    elif value == "night":
        nights = most or _amount(game.text, r"nights?", 0)
        sample = f"{max(1, nights // 3)} / {nights}" if nights else "3"
    elif value == "people":
        said = re.search(r"\b(population|villagers|crew|squad|unit)\b", words, re.I)
        name = {"squad": "Squad", "unit": "Units"}.get(said[1].lower(), sentence(said[1].lower())) if said else name
    elif value == "stars":                # stars are counted by looking at them
        stars = min(6, most or _amount(game.text, r"stars?", 3))
        name = "Wanted" if re.search(r"\bwanted\b", words, re.I) else name
        return {"id": ids.new("wanted" if name == "Wanted" else "stars"), "name": name, "icon": game.icon("star"),
                "sample": {"pips": max(1, stars * 2 // 5), "pips_max": stars, "tone": "text"}}
    elif value == "speed":
        sample = sample if game.kind in ("racing", "flight") else "12"
        name = "mph" if re.search(r"\bmph\b", words, re.I) else "km/h" if game.kind == "racing" or "km" in words.lower() else "Speed"
    if most and value not in ("night", "stars", "time", "clock"):
        sample = f"{max(1, most * 2 // 5)} / {most}"
    item = {"id": ids.new(value if value != "waves" else "wave", name), "name": name, "icon": game.icon(*icons), "sample": {"text": sample, "tone": "text"}}
    if name in ("Time", "") or value in ("ammo", "money", "lives") and item["icon"] in ("ammo", "bullet", "coin", "gem", "heart"):
        item.pop("name")                  # a clock and "14:20", a coin and "1 250" need no word
    if value == "ammo" and game.kind in ("shooter", "flight") or value == "speed" and game.kind == "racing":
        item["big"] = True                # what this game is about is its largest number
    return item


def _resources(game: _Game) -> list[str]:
    """ "Resources" in a game that says which: wood, stone, gold."""
    named = [word for word in ("gold", "wood", "stone", "food", "ore", "iron", "crystal", "gas", "oil", "metal", "scrap", "energy")
             if game.says(word + "s?")]
    return named[:3]


def _widgets(game: _Game, ids: _Ids) -> list[dict]:
    """The wants, grouped into plates and put in their places."""
    wants = _wants(game)
    headline, rows = goals(game)
    timed = game.says(r"time limit|countdown|timer|(?:hold|held|within|for|under|in) (?:\w+ ){0,4}(?:\d+|thirty|sixty|ninety) (?:seconds|minutes)")
    out: list[dict] = []
    taken: dict[str, str] = {}                       # place -> what stands there

    def settle(want: dict, sort: str) -> str:
        """The place that was asked for, or the usual one that is still free."""
        asked = want.get("place", "")
        if asked in ("left", "right") or asked == "center" and sort not in ("reticle", "message"):
            asked = {"left": "top-left", "right": "top-right", "center": "bottom" if sort in ("hotbar", "unit", "abilities", "bar") else "top"}[asked]
        if not asked:
            tries = [place for place in (want.get("wish", ""), *_USUAL[sort]) if place]
            asked = next((place for place in tries if place not in taken or taken[place] == sort and sort in ("bar", "number")), None) \
                or next((place for place in _BESIDE if place not in taken), tries[0])
        taken.setdefault(asked, sort)
        return asked

    # What was asked for stands where it was asked; everything else looks for room around it.
    for want in sorted(wants, key=lambda w: (not w.get("place"), not w["asked"])):
        if want["kind"] and want["kind"] not in ("marks", "open"):
            want["settled"] = settle(want, want["kind"])
    clock_in_goal = loaded = False
    by_guest = next((want for want in wants if want["kind"] == "objectives" and re.search(r"\btimers?|\btime|\bclock|\bcountdown", want.get("line", ""), re.I)
                     and re.search(r"\b(?:each|every|per|guests?|customers?|patients?|orders?)\b", want.get("line", ""), re.I)), None)
    for want in wants:
        sort, place, there = want["kind"], want.get("settled", ""), len(out)
        if sort == "bar":
            made = _bar(game, want, ids)
            if sum(w["type"] == "vital" and w["anchor"] == place for w in out) > 2:      # a corner holds three bars, not a wall of them
                place = next((corner for corner in _BESIDE if not any(w["anchor"] == corner for w in out)), place)
            old = next((w for w in out if w["type"] == "vital" and w["anchor"] == place), None)
            if old is not None:                      # one bar leads its corner; the others are smaller, quieter and without a number
                if old["tone"] == made["tone"] == "accent":
                    old["tone"] = "good"
            if game.kind == "rpg" and want["value"] in ("health", "stamina"):      # red, blue and green: nobody has to learn that
                made["tone"] = "bad" if want["value"] == "health" else "good"
            out.append({"id": made["id"], "type": "vital", "anchor": place, **{k: made[k] for k in ("title", "icon", "tone", "sample") if k in made},
                        "first": want["value"] == "health"})
        elif sort == "number":
            value = want["value"]
            beside = next((w for w in out if w["type"] == "vital" and w["anchor"] == place), None)      # the leading bar of that corner
            if value == "time" and not by_guest and any(w["kind"] == "objectives" and w.get("settled") == place or not want["asked"] and w["kind"] == "objectives"
                                       for w in wants):
                clock_in_goal = True
                continue
            if value == "ammo" and any(w["kind"] == "unit" for w in wants):
                loaded = True             # shots of the chosen unit belong to the plate of that unit
                continue
            if beside and (value in ("lives", "height") or re.search(r"back-?up|reserve|spare", want["words"], re.I)):
                if value == "height":
                    beside["note"] = beside["sample"]["note"] = "80 m high"
                else:
                    note = "Lives" if value == "lives" else short(want["words"], 3, least=1)
                    note = re.sub(r"\s*\b(?:count(?:er)?|number)\b", "", note).strip()
                    note = sentence(note if note.endswith("s") else note + "s")
                    beside["note"] = note
                    beside["sample"].update(pips=1 if value != "lives" else 2, pips_max=3 if value == "lives" else 2, note=note)
                continue
            alone = bool((want.get("made") or {}).get("wide"))             # a line of text has its own plate
            old = None if alone else next((w for w in out if w["type"] == "counters" and w["anchor"] == place and len(w["items"]) < 4
                                           and not w["items"][0].get("wide") and bool(w.get("hidden")) == bool(want.get("only"))), None)
            if old is None:
                old = {"id": ids.new("words" if alone else "numbers", f"numbers_{place}"), "type": "counters", "anchor": place, "items": []}
                out.append(old)
            kinds = [{**want, "value": "", "words": word, "inside": ""} for word in _resources(game)] if value == "resources" else []
            for one in kinds or [want]:
                made = _figure(game, one, ids)
                if kinds:
                    made.update(name=sentence(one["words"]), sample={"text": {0: "340", 1: "120", 2: "85"}[kinds.index(one)], "tone": "text"})
                old["items"].append(made)
        elif sort == "objectives":
            out.append(_orders(game, ids, place) if want is by_guest else hud_wishes.errands(want, game, ids, place)
                       or _objectives(game, ids, place, headline, rows, timed))
        elif sort == "minimap":
            out.append({"id": ids.new("map"), "type": "minimap", "anchor": place, "size": 212 if place in ("top", "bottom") else 220,
                        "sample": _map_sample(game, rows)})
        elif sort == "unit":
            unit = _unit(game)
            out.append({"id": ids.new("selected"), "type": "unit", "anchor": place, "sample": {
                "title": unit["title"], "icon": game.icon(*_icon_words(unit["title"], unit["role"]), "soldier"), "tone": "good", "value": .71,
                "note": f"{unit['count']} selected" if unit["count"] > 1 else "Selected", "orders": unit["orders"]}})
        elif sort == "abilities":
            slots = _slots(game, want)
            for slot in slots:
                slot["id"] = ids.new(slot["id"], f"use_{slot['id']}")
            if slots:
                old = next((w for w in out if w["type"] == "abilities" and w["anchor"] == place and bool(w.get("hidden")) == bool(want.get("only"))), None)
                if old is None:
                    towers = game.kind == "tower_defence"
                    out.append({"id": ids.new("towers" if towers else "abilities", f"slots_{place}"), "type": "abilities", "anchor": place, "items": slots})
                else:
                    old["items"] = (old["items"] + slots)[:6]
        elif sort == "hotbar":
            if want.get("people") and (counted := hud_wishes.taken(want, game, ids, place)):
                out.append(counted)
                continue
            slots, sample, more = _hotbar(game, want)
            old = next((w for w in out if w["type"] == "hotbar"), None) if "count" not in want else None
            if old is None:
                out.append({"id": ids.new(want["id"]) if want.get("id") else ids.new("carried" if slots == 1 or "count" in want and not want.get("chosen") else "tools" if game.kind == "farm" else "items"), "type": "hotbar",
                            "anchor": place, "slots": slots, "sample": sample, "more": more})
        elif sort == "reticle":
            out.append({"id": ids.new("sight"), "type": "reticle", "anchor": "center", "style": "cross" if game.kind in ("shooter", "flight") else "dot",
                        "sample": {"tone": "text"}})
        elif sort == "boss":
            foe = next((c["name"] for c in game.cast if re.search(r"\bboss\b", f"{c['role']} {c['name']} {c['about']}", re.I)), "")
            out.append({"id": ids.new("boss"), "type": "boss", "anchor": place if place in ("top", "bottom") else "top", "hidden": True,
                        "title": clip(want.get("title") or re.sub(r"\s*\bboss\b\s*", " ", foe, flags=re.I).strip() or "Boss", 24), "sample": {"value": .6}})
        elif sort == "message":
            old = next((w for w in out if w["type"] == "message"), None)
            line = hud_wishes.news(want, game)
            if old is not None:             # one place for all of them: "Go!" and "Wrong way" are two lines of it
                if line and len(old["sample"]["lines"]) < 2:
                    old["sample"]["lines"].append(line)
                continue
            line = line or _warning(want["words"], next((text for text in game.t["screen"]["hud"] if want["words"] and want["words"][:12].lower() in text.lower()), ""), game)
            out.append({"id": ids.new("news"), "type": "message", "anchor": place if want.get("place") or place in ("bottom", "center") else "top", "lines": 2,
                        "sample": {"lines": [line]}})
        elif sort == "log" and "lines" in want:
            out.append(hud_wishes.last_ones(want, game, ids, place))
        elif sort == "log":
            out.append({"id": ids.new("log"), "type": "log", "anchor": place, "lines": 3, "sample": {"lines": [
                {"who": clip((game.friends or game.cast or [{"name": "Base"}])[0]["name"], 14), "text": "On the way"}]}})
        elif sort == "prompt" and "keys" in want:
            hud_wishes.keys_now(want, place, game, ids, out)
        elif sort == "dialog" and hud_wishes.read(want["line"]) is not None:
            if not any(w["type"] == "dialog" for w in out):
                out.append(hud_wishes.talk(game, ids, want["words"]))
        # other prompts and talks come from game code when they are needed: no plate waits for them
        for widget in out[there:] if want.get("only") else ():
            widget["hidden"] = True               # there only now and then: the game shows it when it is time
    row = next((w for w in out if w["type"] == "abilities"), None)
    calls = [] if game.told else _called(game, [item["name"] for w in out if w["type"] == "abilities" for item in w["items"]])
    for slot in calls[:6 - len(row["items"]) if row else 3]:
        slot = {**slot, "id": ids.new(slot["id"], f"call_{slot['id']}")}
        if row is None:
            row = {"id": ids.new("calls"), "type": "abilities", "anchor": settle({"place": ""}, "abilities"), "items": []}
            out.append(row)
        elif slot["key"] in [item.get("key") for item in row["items"]]:
            slot.pop("key")
        if len(row["items"]) > 3 and len(slot["name"]) > 9:     # the longest name says how wide the whole row is: "Backup drone" -> "Backup"
            slot["name"] = max(slot["name"].split()[:2], key=lambda word: (len(word) > 3, slot["name"].startswith(word)))
        row["items"].append(slot)
    for widget in out:
        if loaded and widget["type"] == "unit":
            widget["sample"].update(text="24 / 90", text_icon=game.icon("ammo", "bullet"))
    for place in {w["anchor"] for w in out if w["type"] == "vital"}:
        lead, *others = sorted((w for w in out if w["type"] == "vital" and w["anchor"] == place), key=lambda w: not w.pop("first"))
        if others and len(others) <= 3:
            # Health with armour, mana and strength is one question: one plate, one loud bar and thin ones under it.
            lead["items"] = [{k: small[k] for k in ("id", "title", "icon", "tone", "sample") if k in small} for small in others]
            lead["sample"].setdefault("text", str(round(100 * lead["sample"]["value"])))
            for small in lead["items"]:
                small["sample"] = {"value": small["sample"]["value"]}
                if small["tone"] == lead["tone"]:
                    small["tone"] = "text"
            if len(others) == 3:
                lead["width"] = VITAL + 36
            out[:] = [w for w in out if w not in others]
            continue
        # Wide enough for their names beside the picture; two of them are as wide as the one above.
        narrow = max([(VITAL - GAP) // 2] + [round(min(270, 132 + 14.5 * len(w["title"]))) for w in others])
        if others and narrow * 2 + GAP > VITAL:
            lead["width"] = narrow * 2 + GAP
        for number, small in enumerate(others):
            small["width"] = narrow
            if number % 2:
                small["row"] = True
    # A long row of numbers in a corner would push what stands in the middle of that edge: then they stand under each other.
    for edge in ("top", "bottom"):
        middle = max([box(w)[0] for w in out if w["anchor"] == edge] or [0])
        for widget in out:
            if middle and widget["type"] == "counters" and widget["anchor"].startswith(f"{edge}-") and len(widget["items"]) > 2 \
                    and box(widget)[0] > (1920 - middle) / 2 - MARGIN[0] - 2 * GAP:
                widget["column"] = True
    if (timed and not game.told or clock_in_goal) and not by_guest:       # who describes the screen himself says when a clock is on it
        for widget in out:
            if widget["type"] == "objectives" and not any(item["id"] in ("time", "clock") for w in out for item in w.get("items", [])):
                widget["sample"]["clock"] = "04:12"
    return out


def _warning(words: str, line: str, game: _Game) -> dict:
    if game.kind in hud_kinds.NEWS and (not line or not words):        # nobody asked for a warning: it says whose turn it is
        text, tone, icons = hud_kinds.NEWS[game.kind]
        return {"text": text, "tone": tone, "icon": game.icon(*icons, "star")}
    cause = re.split(r"\b(?:when|if|as soon as|that)\b", line, maxsplit=1, flags=re.I)
    text = cause[1] if len(cause) > 1 else words
    if re.search(r"lock(?:s|ing|ed)?[- ]?on", text, re.I):
        return {"text": "Locked on", "tone": "bad", "icon": game.icon("missile", "warning")}
    if re.search(r"\blow\b", text, re.I) and (value := _value_in(text, _BARS)):
        return {"text": f"Low {_BARS[value][1].lower()}", "tone": "bad", "icon": game.icon(*_BARS[value][2], "warning")}
    if game.kind == "tower_defence" or re.search(r"\bwaves?\b", text, re.I):
        return {"text": "Next wave", "tone": "warn", "icon": game.icon("enemy", "warning")}
    text = sentence(short(text, 3, least=2)) if len(cause) > 1 else ("Enemy near" if game.enemies else "Look here")
    return {"text": text, "tone": "warn", "icon": game.icon("warning")}


def _orders(game: _Game, ids: _Ids, place: str) -> dict:
    """What guests wait for: a picture of the order, who wants it, and how long they still wait."""
    who = next((c["name"] for c in game.cast if re.search(r"\b(?:guest|customer|client|patient|visitor|passenger|buyer)s?\b", f"{c['role']} {c['name']}", re.I)), "Guest")
    who = clip(re.sub(r"(?<=[a-z]{3})s$", "", short(who, 1, least=1)) or "Guest", 14)
    things = [icon for pattern, icon, _count in _ITEMS if icon not in _TOOLS and game.says(pattern) and game.known(icon)] or [game.icon("food", "crate")]
    left = (("0:24", .8, "good"), ("0:15", .5, "warn"), ("0:06", .2, "bad"))
    rows = [{"icon": things[number % len(things)], "name": f"{who} {number + 1}", "state": time, "value": part, "tone": tone}
            for number, (time, part, tone) in enumerate(left)]
    return {"id": ids.new("orders"), "type": "objectives", "anchor": place, "title": "Orders", "width": 340, "sample": {"rows": rows}}


def _objectives(game: _Game, ids: _Ids, place: str, headline: str, rows: list[dict], timed: bool) -> dict:
    shown = []
    for number, row in enumerate(rows):
        if row["place"] and row["take"]:
            enemy = bool(game.enemies)
            shown.append({"icon": game.icon("flag"), "name": clip(row["name"], 20),
                          **({"state": "Capturing", "tone": "good", "value": .64} if row["now"] else
                             {"state": "Enemy" if enemy else "Open", "tone": "bad" if enemy else "muted", "value": 1.0 if enemy else 0.0})})
        elif row.get("amount"):
            have = max(1, row["amount"] * 2 // 5)
            shown.append({"icon": game.icon("target", "flag"), "name": clip(row["name"], 26), "state": f"{have} / {row['amount']}",
                          "tone": "accent", "value": round(have / row["amount"], 2)})
        elif row["done"]:
            shown.append({"icon": game.icon("check", "flag"), "name": clip(row["name"], 26), "state": "Done", "tone": "good"})
        else:
            shown.append({"icon": game.icon("target", "flag"), "name": clip(row["name"], 26), "tone": "accent" if row["now"] else "muted"})
    # No wider than its longest line needs, but with room for the names of other maps.
    need = max(108 + 11.2 * len(row["name"]) + (12 + 12.5 * len(row["state"]) if row.get("state") else 0) for row in shown) if shown else 0
    return {"id": ids.new("goal"), "type": "objectives", "anchor": place, "title": headline,
            "width": round(max(340, 56 + 12.5 * (len(headline) + 6), min(460, need)) / 4) * 4, "sample": {"rows": shown}}


# ---------------------------------------------------------------------------
# How large things become (design pixels). hud_designer.check() measures the real picture;
# this is for deciding before there is one.
# ---------------------------------------------------------------------------

MARGIN = (36, 32)         # from the edge of the screen
GAP = 14                  # between two plates in one corner
PAD = (46, 34)            # what a plate adds around its contents, across and down
_WIDE_FRAMES = {"military-combat": (48, 52), "dark-fantasy": (54, 44), "dark-fantasy-menus": (54, 48)}
VITAL, GOAL, UNIT = 384, 388, 560      # usual widths


def _letters(text: Any, each: float) -> float:
    return len(str(text or "")) * each


def box(widget: dict, pad: tuple[int, int] = PAD) -> tuple[int, int]:
    """Width and height of a widget, as hud_paint.rs measures it (letters by their usual width)."""
    sort, sample = widget.get("type"), widget.get("sample") or {}
    items = [item for item in widget.get("items") or [] if isinstance(item, dict)]
    if sort == "vital":
        second = widget.get("note") or sample.get("note") or sample.get("pips_max")
        return widget.get("width") or VITAL, pad[1] + 46 + (34 if items else 0) + (32 if second else 0)
    if sort == "objectives":
        rows = sample.get("rows") or [{}]
        return widget.get("width") or GOAL, pad[1] + 28 + sum(50 if "value" in row else 38 for row in rows)
    if sort == "minimap":
        return (widget.get("size") or 216) + 28, (widget.get("size") or 216) + 28
    if sort == "unit":
        return widget.get("width") or UNIT, pad[1] + 50 + (32 if sample.get("orders") else 0)
    if sort == "abilities":
        step = max(104, min(156, max([_letters(item.get("name"), 8.6) for item in items] or [0]) + 16))
        return round(step * max(1, len(items))), 132
    if sort == "counters":
        wide, high = [100], [40]
        for item in items:
            have, _, most = str((item.get("sample") or {}).get("text", "000")).partition(" / ")
            big = bool(item.get("big"))
            if (item.get("sample") or {}).get("pips_max"):           # so many pictures
                have, most = "0" * round(1.8 * min(6, item["sample"]["pips_max"])), ""
            wide.append((52 if big else 40) + max(28, _letters(have, 26 if big else 14)) + (14 + _letters(most, 14 if big else 11) if most else 0)
                        + (10 + _letters(item["name"], 9.6) if item.get("name") else 0))
            high.append(58 if big else 40)
        wide, high = wide[1:] or wide, high[1:] or high
        if widget.get("column"):
            return round(max(wide)) + pad[0], pad[1] - 16 + sum(high)
        return round(sum(wide)) + pad[0] + 34 * (len(wide) - 1), pad[1] - 12 + max(high)
    if sort == "hotbar":
        named = any(isinstance(item, dict) and item.get("name") for item in sample.get("items") or [])
        return (widget.get("slots") or 8) * 80 - 8, 78 + (32 if named else 0)
    if sort == "boss":
        return widget.get("width") or 760, 70
    if sort == "message":
        lines = sample.get("lines") or [{"text": "Look here"}]
        return round(max(_letters(line.get("text"), 11.5) for line in lines)) + 100, 50 * len(lines)
    if sort == "log":
        return widget.get("width") or 480, pad[1] + 28 * len(sample.get("lines") or [1])
    if sort == "dialog":
        return widget.get("width") or 900, 190
    if sort == "prompt":
        return 280, 48
    return 48, 48


def places(spec: dict, size: tuple[int, int] = (1920, 1080)) -> list[dict]:
    """Where every widget of `play` will stand, in real pixels: [{"id","type","anchor","rect","plate"}]."""
    scale = min(size[0] / 1920, size[1] / 1080)
    wide, high = size[0] / scale, size[1] / scale
    pad = _WIDE_FRAMES.get(spec.get("theme") or "", PAD)
    rows: dict[str, list[list[tuple[dict, int, int]]]] = {}
    out = []

    def put(widget: dict, x: float, y: float, w: float, h: float) -> None:
        out.append({"id": widget["id"], "type": widget["type"], "anchor": widget.get("anchor") or "top",
                    "rect": [round(v * scale, 1) for v in (x, y, w, h)],
                    "plate": widget["type"] not in ("reticle", "abilities", "controls", "message", "prompt")})
    for widget in sorted(spec.get("play") or [], key=lambda w: w["type"] in ("message", "prompt", "dialog")):
        w, h = box(widget, pad)
        if widget["type"] == "reticle":
            put(widget, (wide - w) / 2, (high - h) / 2, w, h)
            continue
        group = rows.setdefault(widget.get("anchor") or "top", [])
        if widget.get("row") and group:
            group[-1].append((widget, w, h))
        else:
            group.append([(widget, w, h)])
    for anchor, group in rows.items():
        total = sum(max(h for _widget, _w, h in row) + GAP for row in group) - GAP
        y = MARGIN[1] if anchor.startswith("top") else high - MARGIN[1] if anchor.startswith("bottom") else (high - total) / 2
        if anchor == "bottom-left" and spec.get("controls"):
            y -= 26 + GAP
        for row in group:
            tall, width = max(h for _widget, _w, h in row), sum(w + GAP for _widget, w, _h in row) - GAP
            top = y - tall if anchor.startswith("bottom") else y
            x = MARGIN[0] if anchor.endswith("left") else wide - MARGIN[0] if anchor.endswith("right") else (wide - width) / 2
            for widget, w, h in row:
                put(widget, x - w if anchor.endswith("right") else x, top + (tall - h if anchor.startswith("bottom") else 0), w, h)
                x += -(w + GAP) if anchor.endswith("right") else w + GAP
            y = top - GAP if anchor.startswith("bottom") else y + tall + GAP
    if spec.get("controls"):
        put({"id": "controls", "type": "controls", "anchor": "bottom-left"}, MARGIN[0], high - MARGIN[1] - 26, 120, 26)
    return out


# ---------------------------------------------------------------------------
# Menus
# ---------------------------------------------------------------------------

_SCREENS = (
    ("pause", r"pause\w*|break (?:page|menu|screen|with \w+)|break"), ("settings", r"(?:^|\b(?:the|game)\s)(?:settings|options)\b"),
    ("map_select", r"(?:map|level|mission|track|stage|world|island|campaign|battlefield|deck|area|zone|region|chapter|planet|sector|floor|dungeon)s?(?: \w+)? "
                   r"(?:select\w*|choice|screen|list)|(?:choose|pick|select) (?:a |the |your )?(?:map|level|track|mission|deck|area|chapter|planet|stage|world|island|place|city)"
                   r"|campaign map|level map"),
    ("loadout", r"load-?out|equipment|garage|hangar|stable|wardrobe|choose (?:your )?(?:gear|weapons?|car|kart|hero|class|character)|(?:character|car|hero|class|vehicle) select\w*"),
    ("defeat", r"defeat|game ?over|lose screen|you (?:died|lose)|after losing|after you (?:lose|lost)"),
    ("victory", r"victory|win(?:ning)? (?:screen|page)|you win|after winning|(?:finish|closing|ending|end|final) (?:screen|page)|schluss(?:bild|seite)|endbild|siegbild|last page|results?|(?:level|day|night) (?:complete|done|over)|summary|score screen|"
                r"(?:end of|after) (?:the |a |each |every )?(?:day|night|week|round|match|level|race|shift|battle|game)|^(?:the )?end$"),
    ("upgrades", r"upgrades?"), ("shop", r"shop|store|market"), ("inventory", r"inventory|bag|backpack"), ("crafting", r"craft\w*|recipes?"),
    ("journal", r"journal|diary|quest log|map notes"), ("credits", r"credits"),
    ("main_menu", r"main menu|start(?:ing)? (?:screen|menu|page)|title(?: screen)?|home screen|startbild|startseite|titelbild|hauptmenü|^(?:the )?(?:menus?|start)$"),
)
_PERIOD = r"day|night|week|round|shift|case|episode"
_PICK_ONE = re.compile(rf"\b(?:choose|pick|select) (?:a |the |your )?({_PERIOD})\b|\b({_PERIOD})s? select\w*", re.I)
_TRADE = re.compile(r"\b(?:buy|sell|sells|trade|trader|merchant|vendor|repair|shop|store|market)\w*\b", re.I)
_HELP = re.compile(r"\b(?:controls|help|how to play|keys)\b", re.I)


def _menu(game: _Game, line: str) -> dict:
    """What one line under "Menus" asks for: {"names", "sort", "head", "tail", "count", "thing"}. "sort" is "" when no screen can be made of it."""
    head, _, tail = re.sub(r"\([^)]*\)", " ", line).partition(":")
    if not tail:
        head, _, tail = head.partition(" with ")
    head, tail = " ".join(head.split()), tail.strip()
    row: dict[str, Any] = {"names": [], "sort": "", "head": head, "tail": tail, "count": 0, "thing": ""}
    one = _PICK_ONE.search(head)
    if one:
        thing = (one[1] or one[2]).lower()
        return {**row, "names": [f"choose_{thing}"], "sort": "period", "thing": thing, "count": min(12, _amount(f"{line} . {game.text}", rf"{thing}s?", 6))}
    if re.match(r"\s*before (?:a|the|each|every) \w+$", head, re.I) and re.match(r"\s*(?:choose|pick|select)\b.{0,30}\b(?:courses?|tracks?|maps?|levels?|battles?|places?)\b", tail, re.I):
        return {**row, "names": ["map_select"], "sort": "map_select"}
    row["names"] = [name for name, pattern in _SCREENS if re.search(pattern if pattern.startswith("(?:^") else rf"\b(?:{pattern})\b", head, re.I)]
    if row["names"]:
        return {**row, "sort": row["names"][0]}
    if re.match(r"\s*(?:the |die )?(?:rules|(?:spiel)?regeln)\b", head, re.I) and hud_pages.rules(game.t):
        return {**row, "names": ["rules"], "sort": "rules"}
    own = slug(short(re.split(r"\b(?:where|when|which|that)\b", re.sub(r"\b(?:screen|menu|page)\b", " ", head, flags=re.I))[0], 2, least=1))
    row["names"] = [own]
    pieces = re.match(r"\s*(?:all |the |my |your )*(?!coin|chip|point)([a-z]{3,})s\s*(?:$|[.,])", tail, re.I)       # not "coins earned"
    count = _amount(game.text, rf"{pieces[1]}s?", 0) if pieces else 0
    if _HELP.search(head):
        return {**row, "sort": "help"}
    if count:                               # "Treasure map with the pieces", and the goal says there are four
        return {**row, "sort": "collection", "thing": pieces[1].lower(), "count": min(count, 12)}
    return {**row, "sort": "shop" if _TRADE.search(f"{head} {tail}") or hud_pages.goods(tail) else ""}
_SCREEN_TITLE = {"map_select": "Choose a map", "loadout": "Loadout", "settings": "Settings", "upgrades": "Upgrades", "shop": "Shop",
                 "inventory": "Bag", "crafting": "Craft", "journal": "Journal", "credits": "Credits"}
_OPENS = {"map_select": "Maps", "loadout": "Loadout", "settings": "Settings", "upgrades": "Upgrades", "shop": "Shop", "inventory": "Bag",
          "crafting": "Craft", "journal": "Journal", "credits": "Credits"}
_MAPS_ARE = {"racing": "Tracks", "puzzle": "Levels", "platformer": "Levels", **hud_kinds.PLACES_ARE}
_WON = {"racing": "Finish", "puzzle": "Solved", "farm": "Well done", "adventure": "Well done", "horror": "You made it", "stealth": "You made it", **hud_kinds.WON}
_LOST_STATS = {
    "tower_defence": (("waves", "Waves", "6 / 10", "enemy"),), "racing": (("place", "Place", "5 / 8", "trophy"), ("time", "Time", "03:05", "clock")),
    "puzzle": (("moves", "Moves", "30", "arrow"),),
}
_LOST = {"rts": "Defeat", "tower_defence": "Defeat", "racing": "Not this time", "puzzle": "Out of moves", "stealth": "Caught", **hud_kinds.LOST}
_STATS = {
    "rts": (("time", "Time", "04:12", "clock"), ("lost", "Units lost", "2", "skull")),
    "tower_defence": (("waves", "Waves", "10 / 10", "enemy"), ("left", "Lives left", "14", "heart")),
    "shooter": (("time", "Time", "04:12", "clock"), ("kills", "Enemies", "31", "skull")),
    "racing": (("place", "Place", "1 / 8", "trophy"), ("time", "Time", "02:48", "clock")),
    "puzzle": (("moves", "Moves", "18", "arrow"), ("score", "Score", "4 200", "star")),
    "farm": (("days", "Days", "28", "calendar"), ("money", "Earned", "1 250", "coin")),
    "survival": (("days", "Days", "10", "calendar"), ("time", "Time", "04:12", "clock")),
    **hud_kinds.STATS,
}


def _second_stat(game: _Game, play: list[dict]) -> tuple:
    """What this game counts, for the end of a round: its own counter, or the enemies where they are fought."""
    counted = [item for widget in play if widget["type"] == "counters" for item in widget["items"]]
    money = next((item for item in counted if item["id"] == "money"), None)
    if money and (word := _MONEY.search(" ".join(game.t["screen"]["hud"]))):
        return (("money", sentence(word[0].lower()), money["sample"]["text"], money.get("icon") or ""),)
    for item in counted if not endings.in_german(game.t) else ():        # what is cut out of a German line is seldom a name
        value = str((item.get("sample") or {}).get("value") or (item.get("sample") or {}).get("text") or "")
        name = item.get("name") or ""
        icon = item.get("icon") or ""           # not every counter has a picture: "Food" that no kit knows
        if name and value and not re.search(r"time|zeit|^(?:oben|unten|links|rechts|mitte|mit|in|im|am)\b|day|night|hour|lives|speed|ammo|missile|wind|compass|crew|left\b", name, re.I) and icon not in ("clock", "time", "heart", "ammo"):
            return ((slug(name), name, value, icon),)
    return (("kills", "Enemies", "31", "skull"),) if game.enemies and game.kind in ("rpg", "survival", "flight", "adventure") else ()


def _screens(game: _Game, play: list[dict], ids: _Ids) -> dict[str, dict]:
    """Every menu the template names, and the ones no game can do without."""
    lines: dict[str, list[str]] = {}
    heads: dict[str, str] = {}
    titles: dict[str, str] = {}
    asked: dict[str, dict] = {}
    for line in game.t["screen"]["menus"]:
        row = _menu(game, line)
        head, tail, found, name = row["head"], row["tail"], row["names"], row["names"][0]
        if not row["sort"]:
            continue                       # a screen with nothing but "Back" helps nobody; not_shown() tells that it is missing
        asked.setdefault(name, row)
        if name_only := re.fullmatch(r"\s*(garage|hangar|stable|wardrobe)\s*", head, re.I):
            titles["loadout"] = sentence(name_only[1].lower())
        if name == "victory" and re.match(r"end of\b", head, re.I):
            titles[name] = sentence(head)
        lines.setdefault(name, []).extend(hud_pages.buttons(split_list(re.split(r"(?<=[a-zäöüß])\.\s+(?=[A-ZÄÖÜ])", tail)[0])) if name in ("main_menu", "pause") and "utton" not in tail.partition(".")[2]
                                          else split_list(tail))
        heads.setdefault(name, tail or head)
        for other in found[1:]:                          # "Victory and defeat screens"
            if {name, other} <= {"victory", "defeat"}:
                lines.setdefault(other, [])
    for text in lines.get("main_menu", []):               # "race, garage, settings": the garage is a screen too
        for name, pattern in _SCREENS:
            if name in ("loadout", "map_select", "upgrades", "shop", "credits", "inventory") and re.search(rf"^(?:{pattern})\b", text.strip(), re.I):
                lines.setdefault(name, [])
                titles.setdefault(name, sentence(short(text, 2, least=1)))
        if re.fullmatch(r"\s*(?:the |die )?(?:rules|(?:spiel)?regeln)\s*", text, re.I) and hud_pages.rules(game.t):
            lines.setdefault("rules", [])
    # Where one chooses the day, the days are the levels, unless there are places to choose from too.
    named, period = game_levels.named(game.t), any(asked[name]["sort"] == "period" for name in asked)
    several = bool(game_levels.of(game.t)) if game_levels.one_long_state(game.t) else len(game.maps) > 1 or named and not period
    if several:
        lines.setdefault("map_select", [])
    thing = game_kinds.of(game.t)["one_level"] if named else ""
    no_losing = not game_kinds.loses(game.t)
    if no_losing:
        lines.pop("defeat", None)
    for name in ("main_menu", "pause", "settings", "victory", *(() if no_losing else ("defeat",))):
        lines.setdefault(name, [])
    middle = [name for name in lines if name not in ("main_menu", "pause", "victory", "defeat", "settings")]
    endless = endings.endless(game.t)
    if endless and "victory" not in asked:        # nobody can win it, so there is no page for it
        lines.pop("victory", None)
    named_credits = "credits" in middle    # then the title page has a button for them; else they stand small on the page of settings
    middle += [] if named_credits else ["credits"]
    out: dict[str, dict] = {}

    def button(screen: str, name: str, text: str, icon: str = "", **more: Any) -> dict:
        return {"id": ids.new(name, f"{screen}_{name}"), "type": "button", "text": text, **({"icon": known} if (known := game.known(icon)) else {}), **more}

    def named(name: str) -> list[str]:
        return ["How to play" if re.match(r"how to play\b", text, re.I) else sentence(short(text, 3, least=1)) for text in lines.get(name, []) if text and 0 < len(text.split()) <= 4]

    def own(name: str) -> tuple[list[str], set[str]]:
        """The buttons they want on this page that the host does not have, and what the others are to the host."""
        does = {text: the_host_does(text) or the_host_does(sentence(short(text, 3, least=1))) for text in lines.get(name, [])}
        return [text for text in named(name) if not the_host_does(text) and text not in {sentence(short(said, 3, least=1)) for said, deed in does.items() if deed}], set(does.values())

    idea, trailer = game.t["idea"], game.t["trailer"]
    # -- main menu
    reserved = (r"^(?:continue|load|settings|options|quit|exit|maps?|choose|load-?out|credits|upgrades?|shop|level|track|garage|hangar|stable|wardrobe|"
                r"help|controls|bag|inventory|save)\b")
    begin = next((n for n in named("main_menu") if re.match(r"start|play|new game", n, re.I)), "") or next(
        (n for n in named("main_menu")[:1] if not re.search(reserved, n, re.I)), "Start")
    items = [button("main", "start", begin, "play", primary=True)]
    items += [button("main", f"open_{name}", titles.get(name) or name == "map_select" and (sentence(game_kinds.many(thing)) if thing else _MAPS_ARE.get(game.kind)) or _OPENS.get(name) or sentence(name.replace("_", " ")), {"map_select": "map", "loadout": "backpack", "upgrades": "upgrade", "shop": "shop", "credits": "book",
                                                                                         "inventory": "bag"}.get(name, ""))
              for name in middle if name in ("map_select", "loadout", "upgrades", "shop", "rules", *(("credits",) if named_credits else ()))][:3]
    items[1:1] = [button("main", f"open_{name}", sentence(asked[name]["thing"]) + "s", "calendar") for name in middle if asked.get(name, {}).get("sort") == "period"]
    wanted, known_to_the_host = own("main_menu")
    for name in wanted:
        if name != begin and not ("rules" in lines and re.match(r"rules|(?:spiel)?regeln", name, re.I)) and not re.search(reserved, name, re.I) and not re.match(r"start|play|new game", name, re.I) and len(items) < 6:
            items.append(button("main", slug(name), name))
    if "keys" in known_to_the_host:
        items.append(button("main", "open_controls", "Keys", "question"))
    if strength := next((found for line in game.t["screen"]["menus"] if _menu(game, line)["names"][0] == "main_menu" and (found := hud_pages.choice(line))), None):
        items.append({"id": ids.new("strength"), "type": "choice", "text": strength[0], "options": [{"name": name} for name in strength[1]], "value": strength[1][len(strength[1]) // 2]})
    items += [button("main", "open_settings", "Settings", "settings"), button("main", "quit", "Quit", "exit")]
    # The host shows it only to who has something to go on with, first and marked then (carry_on.rs.tmpl). "under" is the example for the
    # drawn page; without one this game never has anything to go on with, as far as the plan knows.
    asked_for = any(re.match(r"continue|go on|load( game)?$", text, re.I) for text in lines["main_menu"])
    goes_on = _goes_on(game, asked_for)
    items.insert(0, button("main", "continue", "Continue", "play", **goes_on))
    said = "" if re.search(r"coming soon|wish-?list|play now|out now|\b20\d\d\b", trailer["end_line"], re.I) else trailer["end_line"]
    said = "" if said.strip(" .!").lower() == idea["name"].lower() else said
    if not said and re.search(r"\b(?:game|shooter|rpg|rts|platformer|simulat\w+|strategy|role ?play\w*|tower defen[cs]e|racing|puzzle)\b", idea["one_line"], re.I):
        # What kind of game it is belongs into a shop. On the first screen stands what one is there to do.
        pitch = [text.strip() for text in re.split(r"(?<=[.!?])\s+", idea["pitch"]) if text.strip()]
        said = next((clip(re.split(r"[,;:]", text)[0], 64) for text in pitch
                     if not re.search(r"\b(?:game|shooter|rpg|rts|platformer|high-fidelity|isometric)\b", text, re.I)), "")
    out["main_menu"] = {"title": idea["name"] or "New game", "line": clip(said or idea["one_line"], 64), "layout": "left", "items": items}
    # -- the ones in between
    for name in middle:
        out[name] = _middle_screen(game, name, heads.get(name, ""), play, ids, button, asked.get(name))
        if name == "loadout" and titles.get(name):
            out[name]["title"] = titles[name]
    # -- pause
    items = [button("pause", "resume", "Resume", "play", primary=True, back=True)]
    wanted, known_to_the_host = own("pause")
    if game.kind not in ("farm", "adventure", "rpg", "survival", *hud_kinds.GOES_ON) or "restart" in known_to_the_host:
        items.append(button("pause", "restart", "Restart", "restart"))
    # A long game saves by itself, and at once with this button. In a game in rounds there would be nothing behind it.
    if "save" in known_to_the_host and "under" in goes_on and goes_on["under"] not in [_short_name(row["name"]) for row in game_levels.of(game.t)]:
        items.append(button("pause", "save_game", "Save", "save"))
    for text in wanted:
        if len(items) < 4:
            items.append(button("pause", slug(text), text, {"help": "question"}.get(text.lower(), "")))
    if "keys" in known_to_the_host:
        items.append(button("pause", "pause_controls", "Keys", "question"))
    items += [button("pause", "pause_settings", "Settings", "settings"), button("pause", "to_main_menu", "Main menu", "home")]
    out["pause"] = {"title": "Paused", "layout": "center", "items": items}
    # -- the end of a round
    stats = _STATS.get(game.kind) or (("time", "Time", "04:12", "clock"), *_second_stat(game, play))
    for name, title, tone in (("victory", _WON.get(game.kind, "Victory"), "good"), ("defeat", _LOST.get(game.kind, "Game over"), "bad")):
        if name not in lines:
            continue
        aim = game.t["play"]["lose"]
        if several and game.kind == "story" and name == "victory":     # "The end" is what the last one says, and that is a page of its own
            title = f"{sentence(thing or 'chapter')} done"
        title = titles.get(name, title)
        items = [{"id": ids.new(f"{name}_{key}"), "type": "stat", "text": text, "value": value, **({"icon": known} if (known := game.known(icon)) else {})}
                 for key, text, value, icon in _own_stats(game, lines[name]) or (_LOST_STATS.get(game.kind, stats) if name == "defeat" else stats)]
        after = next((sentence(short(text, 2, least=2)) for text in lines[name] if re.fullmatch(r"\s*(?:the )?next \w+\s*", text, re.I)), "")
        if name == "victory" and several:
            items.append(button(name, "next_map", after or f"Next {thing}" if thing else "Next race" if game.kind == "racing" else "Next day" if "choose_day" in middle else "Next map", "arrow", primary=True))
            items.append(button(name, "play_again", "Play again", "restart"))
        else:
            if on := name == "victory" and endings.goes_on(game.t):
                items.append(button(name, "play_on", "Keep playing", "play", primary=True))
            items.append(button(name, "play_again" if name == "victory" else "try_again", "Play again" if name == "victory" else "Try again", "restart",
                                **({} if on else {"primary": True})))
        items.append(button(name, f"{name}_to_menu", "Main menu", "home", back=True))
        first = game.maps[0]["name"] if game.maps else idea["name"]
        # The same line stands there after every map, as long as no game code says it better.
        won_line = ("The whole map is yours" if several else f"{first} is yours") if game.kind in ("rts", "tower_defence") else "" if several else first
        won_line = "" if game.kind in hud_kinds.NO_LINE else won_line
        line = won_line if name == "victory" else _why_lost(aim)
        won = {"racing": "flag", "puzzle": "star", "farm": "star", "horror": "exit", "stealth": "exit", **hud_kinds.WON_ICON}.get(game.kind, "trophy")
        sign = game.icon(won, "trophy", "star") if name == "victory" else game.icon(hud_kinds.LOST_ICON.get(game.kind) or ("clock" if game.kind in ("racing", "puzzle") else "skull"), "warning")
        out[name] = {"title": title, "tone": tone, "icon": sign, "line": line, "layout": "result", "items": items}
    # -- settings: the host makes this page itself (hud_settings.rs.tmpl); what stands here gives it the words
    out["settings"] = {"title": "Settings", "layout": "center", "items": [
        {"id": ids.new("music_volume"), "type": "slider", "text": "Music", "value": .6},
        {"id": ids.new("sound_volume"), "type": "slider", "text": "Sounds", "value": .8},
        {"id": ids.new("full_screen"), "type": "toggle", "text": "Full screen", "value": False},
        button("settings", "settings_back", "Back", back=True)]}
    order = ["main_menu", *middle, "settings", "pause", "victory", "defeat"]
    return {name: out[name] for name in order if name in out}


def _why_lost(aim: str) -> str:
    """Why a round is lost, in the owner's words, when one part of the sentence is a whole thought: "Three people have frozen before you got them".
    Else nothing: the title says it, and the game says the true reason."""
    part = re.split(r"[,;.]|\bwith\b|\bwhile\b|\b(?:and|or) (?=(?:you|your|the|all|a|an|no)\b)", aim, flags=re.I)[0]
    part = re.sub(r"\s+in the same way\b.*|^.*?\b(?:is|are) lost (?:when|if|once)\s+", "", " ".join(part.split()), flags=re.I)
    said = clip(part, 48)
    if len(said.split()) < 3 or re.match(r"(?:who|whoever|what|whatever|in|at|on|beim?|im|am|auf|wer)\b", said, re.I):
        return ""
    return sentence(re.sub(r"^\s*(?:you )?get\s+", "", said, flags=re.I))


# What the host does anyway, whatever the owner calls it (flow.rs.tmpl, DEEDS): a second button for it would lead nowhere.
_THE_HOST_DOES = tuple((deed, re.compile(rf"(?:{words})", re.I)) for deed, words in (
    ("save", r"(?:quick ?|auto ?)?sav(?:e|ing)(?: (?:the |my |your )?(?:game|progress|now|slots?|and (?:quit|leave|exit|go)\b.*))?|save ?(?:games?|slots?)|load(?: (?:(?:a|the|my|your) )?(?:saved )?game)?"
             r"|(?:spiel(?:stand)? )?(?:speichern|laden)(?: und .*)?"),
    ("resume", r"(?:go|carry|play|keep)(?: on)?(?: with .*)?|keep playing|continue(?: the game)?|resume.*|back to (?:the )?(?:game|round)|weiter\w*|fortsetzen|zurück zum spiel"),
    ("restart", r"restart.*|(?:re)?(?:start|begin|try)(?: [\w,]+){0,4} (?:again|over|anew)(?: .*)?|start again.*|retry|neu ?(?:start|beginn)\w*|noch einmal"),
    ("keys", r"(?:(?:see|show|all|the|list of|my) )*(?:keys|controls|key list)|(?:alle )?tasten|steuerung"),
    ("settings", r"settings.*|options|einstellungen.*|(?:(?:change|the|game|mouse|text) )*(?:sounds?|music|volume|loudness|louder|quieter|picture|brightness|full ?screen|mouse speed|text size)"
                 r"(?: (?:volume|speed|size|quality|louder|quieter|on|off|or))*|sharper\b.*|(?:mouse )?speed|size of the text|lautstärke|ton|musik|geräusche"),
    ("quit", r"quit.*|exit.*|leave(?: .*)?|close (?:the )?game|(?:spiel )?beenden|(?:spiel )?verlassen"),
    ("menu", r"main(?: menu| page)?|(?:back|return)(?: to .*)?|title.*|start (?:screen|page)|zum? (?:hauptmenü|startbild|titel)\w*"),
    ("best", r"(?:your |the )?best (?:results?|times?|scores?).*|(?:your )?fewest .*|(?:your )?highest .*|\d.*"),
))


def the_host_does(text: str) -> str:
    """ "resume", "restart", "keys", "settings", "quit", "menu" or "best" when these words mean something every game has already; "" otherwise."""
    said = re.sub(r"^(?:a |the |and |or |with )+", "", " ".join(str(text or "").split()).strip(" .\"'"), flags=re.I)
    return next((deed for deed, words in _THE_HOST_DOES if words.fullmatch(said)), "")


def _goes_on(game: _Game, asked_for: bool) -> dict:
    """What stands under "Continue" for a player who comes back: the second level, or the day of a game that goes on for weeks."""
    long = game_levels.keeps_a_state(game.t)
    if levels := game_levels.of(game.t):
        place = _short_name(levels[1]["name"])
        return {"under": place if not long else f"{place}, 40 min" if game.kind == "story" else f"{place}, day 5"}
    if game_kinds.told(game.t) and not long:
        return {}                       # rounds without levels: each one begins new
    if long or game.kind in hud_kinds.GOES_ON or game.kind in ("farm", "survival"):
        return {"under": "Day 5"}       # whatever its words sound like: nights in a haunted wood are kept as well as days on a farm
    return {"under": clip(game.maps[0]["name"], 24) if game.maps else ""} if asked_for or game.kind in ("adventure", "rpg") else {}


# "Who won, that it is a draw, the reason in one sentence, your name in the ranking": words the game says, and no number of a round.
_NOT_A_NUMBER = re.compile(r"^(?:has|have|is|hat|haben|ist|sind|steht|wer|dass|who|that|whether|or|won|lost|you|the (?:name|reason)|your (?:name|place|partner)|it is|a draw)\b|\b(?:sentence|picture|play again|try again)\b", re.I)


def _own_stats(game: _Game, wanted: list[str]) -> list[tuple]:
    """The numbers the owner wants to see at the end: "stars and coins", "how many nights I survived"."""
    out, people = [], {name.lower() for one in game.cast for name in (one["name"], *one["name"].split())}
    for number, text in enumerate(wanted):         # "and the buttons Play on and Start again": from there on they are no numbers
        if "button" in " ".join(wanted[:number]).lower():
            break
        text = re.split(r"[.;]?\s*\b(?:and |with )?(?:the )?buttons?\b", text, flags=re.I)[0]
        if best := re.fullmatch(r"\s*(?:the |your )?best (lap|time|score|result)", text, re.I):
            out.append((f"best_{best[1].lower()}", f"Best {best[1].lower()}", {"lap": "0:39.5", "time": "03:48"}.get(best[1].lower(), "1 240"), "trophy"))
            continue
        if re.fullmatch(r"\s*(?:your |the )?place", text, re.I) and game.kind == "racing":
            out.append(("place", "Place", "1 / 6", "trophy"))
            continue
        if re.match(r"\s*(?:the )?next\b", text, re.I) or _NOT_A_NUMBER.search(text) or the_host_does(text) or text.lower() in people or number and re.fullmatch(r"[A-Z][a-z]+", text):
            continue
        want = next((want for want in _read_line(text) if want["kind"] == "number"), None)
        if want is None:
            continue
        made = _figure(game, want, _Ids())
        if want["value"] == "waves" and re.search(r"\brounds?\b", text, re.I):
            made |= {"id": "rounds", "name": "Rounds"}
        sample = made["sample"]
        value = f"{sample['pips']} / {sample['pips_max']}" if "pips" in sample else sample["text"]
        if re.search(r"how many|survived|total", text, re.I):
            value = value.partition(" / ")[0]
        name = made.get("name") or _NUMBERS.get(want["value"], ("", sentence(want["words"])))[1]
        name = f"{name}s" if name in ("Night", "Day", "Wave", "Lap") else name
        name = re.sub(r"^(?:der|die|das|den|dein\w*) (\w)", lambda found: found[1].upper(), name, flags=re.I)
        if any(name == other[1] for other in out):
            continue
        out.append((made["id"], name if want["value"] != "money" else sentence((_MONEY.search(text) or ["money"])[0].lower()), value, made.get("icon", "")))
    return out[:4]


# "Traders buy the goods you find", "an animal you buy stands in its pen", "selling and buying changes your coins", "your first purchase".
_NOT_FOR_SALE = re.compile(r"\b(?:(?:traders?|merchants?|neighbou?rs?|villagers?|customers?|people|they|who|\w+ing (?:and|or)|first|your|the|every|each)|(?:an?|the|every|each|what) (?:\w+ )?you)\s*$", re.I)
_GOODS = {"gun": "Stronger than the one you have", "ammo": "More shots before you run dry", "board": "Closes a window again", "sail": "Faster with the same wind",
          "cannon": "Hits harder", "armour": "You can take more hits", "armor": "You can take more hits", "food": "Makes you full", "seed": "Plant them and water them",
          "weapon": "Stronger than the one you have", "bullet": "More shots before you run dry", "medkit": "Gives back some health", "trap": "Stops whoever steps on it"}


def _price(name: str) -> str:
    """An example price: what one buys often costs little, what one buys once costs much."""
    plain = name.lower()
    return next((price for price, words in {"50": r"ammo|bullet|board|repair|food|seed|bandage|milk|bread|egg|arrow|potion|medkit|bait|torch",
                                            "400": r"gun|weapon|cannon|sword|armou?r|sail|ship|car|tank|tractor|barn"}.items() if re.search(words, plain)), "120")


def _goods(game: _Game, line: str = "") -> list[tuple[str, str, str]]:
    """What can be bought by the owner's own words: (name, picture or "", a line about it). Never who one fights."""
    texts = [*(f"{f['about']}. {'. '.join(f['done_when'])}" for f in game.t["features"]["items"]), *game.t["play"]["loop"],
             *(does for _press, does in game.controls), game.t["idea"]["pitch"]]
    best: list[str] = []
    for text in texts:
        names = []
        for found in re.finditer(r"\b(?:buy|buying|purchase)\s+(?:(?:and|or)\s+\w+\s+)?([^.;:]+)", text, re.I):
            if _NOT_FOR_SALE.search(text[:found.start()]):
                continue
            listed = re.split(r"\b(?:with|for|in|at|from|between|before|after|when|so|that|until|to|and (?:board|close|repair|make)\b.*)\b", found[1], flags=re.I)[0]
            for part in split_list(listed):
                name = short(re.sub(r"^\s*\d+\b|\b(?:better|new|more|bigger|stronger|some|others?|things?|stuff|items?|tools?|animals?|upgrades?)\b", " ", part, flags=re.I),
                             2, least=1)
                if name and not re.match(rf"(?:{_DO}|board|use|go)\b", name, re.I) and not _ENEMY.search(name):
                    names.append(sentence(name.lower()))
        best = names if len(names) > len(best) else best
    own = line + " " + " ".join(f"{f['name']} {f['about']}" for f in game.t["features"]["items"] if set(game_template.key_words(f["name"])) & set(game_template.key_words(line)))
    out = [("Repair", game.known("repair", "wrench"), "Makes it whole again")] if re.search(r"\brepairs?\b", own, re.I) else []
    for name in dict.fromkeys(best):
        about = next((text for word, text in _GOODS.items() if re.match(rf"{word}s?$", name.split()[-1], re.I)), "")
        out.append((name, game.known(*_icon_words(name)), about))
    return out[:4]


def _middle_screen(game: _Game, name: str, about: str, play: list[dict], ids: _Ids, button, asked: dict | None = None) -> dict:
    """Maps, loadout, upgrades, shop and whatever else the template names between two rounds."""
    title = _SCREEN_TITLE.get(name) or sentence(name.replace("_", " "))
    head = " ".join(re.sub(r"\b(?:screen|menu|page)\b", " ", (asked or {}).get("head") or "", flags=re.I).split())
    if name not in _SCREEN_TITLE and 0 < len(head.split()) <= 3 and slug(head).startswith(name):
        title = sentence(head)                  # "Trader's stall", "How to play": as the owner says it
    sort = (asked or {}).get("sort") or name
    slots = [item for widget in play if widget["type"] == "abilities" for item in widget["items"]]
    items: list[dict] = []
    line, more = "", {}
    if name == "map_select" and (levels := game_levels.of(game.t) or [{"name": place["name"], "map": place["name"], "about": place["about"], "goal": place["objective"]}
                                                                      for place in game.maps]):
        thing = game_kinds.of(game.t)["one_level"] if game_levels.named(game.t) else ""
        title = {"racing": "Choose a track", "puzzle": "Choose a level", "platformer": "Choose a level", **hud_kinds.CHOOSE}.get(game.kind, "Choose a map")
        title = f"Choose a {thing}" if thing else title
        items, more = _level_cards(game, levels, ids), {"layout": LEVELS}
        items.append(button(name, "play_map", "Play", "play", primary=True))
    elif wares := hud_pages.goods((asked or {}).get("tail") or ""):        # "engine and tyres with price and three steps, your money"
        most, money = hud_pages.steps(asked["tail"]), next((item for widget in play if widget["type"] == "counters" for item in widget["items"] if item["id"] == "money"), None)
        coin = (money or {}).get("icon") or game.icon("coin", "money", "star")
        if not money and re.search(r"\b(?:your|dein\w*) (?:money|coins?|gold|geld)\b", asked["tail"], re.I):
            items = [{"id": ids.new(f"{name}_money"), "type": "stat", "text": "Your money", "value": "1 250", "icon": coin}]
        about_it = {part.strip()[:1].upper() + part.strip()[1:]: game.known(*_icon_words(part)) for part in wares}
        items += [{"id": ids.new(f"{name}_{slug(text)}"), "type": "card", "title": text, **({"icon": icon} if icon else {}),
                   "line": f"Step 1 of {most}" if most else "", "price": _price(text), "price_icon": coin} for text, icon in about_it.items()]
        more = {"shows": ["money"]} if money else {}
    elif name == "loadout" and slots:
        line = "Choose how your abilities work"
        items = [{"id": ids.new(f"{slot['id']}_kind"), "type": "choice", "text": slot["name"], "icon": slot["icon"],
                  "options": (three := _ways(slot["name"])), "value": three[0]["name"]} for slot in slots[:4]]
    elif name == "loadout":
        what = short(re.sub(r"^\s*your\s+", "", game.you["name"] if game.you else ""), 2, least=1)
        items = [{"id": ids.new("loadout_kind"), "type": "choice", "text": clip(what, 16) or "Kind", "options": ["Light", "Balanced", "Heavy"],
                  "value": "Balanced"},
                 {"id": ids.new("loadout_colour"), "type": "choice", "text": "Colour", "options": ["Blue", "Red", "White"], "value": "Blue"}]
    elif name == "inventory":
        # What lies in the bag is there already when the game has a row of tools.
        have = [dict(item) for widget in play if widget["type"] == "hotbar" for item in widget["sample"]["items"]]
        have = [_thing(item["icon"], item.get("count") or 0) for item in have]
        have += [_thing(icon, count) for pattern, icon, count in _ITEMS if game.says(pattern) and icon not in [item["icon"] for item in have]]
        have += [_thing(icon, count) for icon, count in (("key", 1), ("letter", 1), ("bread", 2)) if len(have) < 4 and icon not in [i["icon"] for i in have]
                 and game.known(icon)]
        items = [{"id": ids.new("bag_slots"), "type": "slots", "columns": 10, "slots": 40, "sample": {"items": have[:20], "selected": 0}}]
    elif sort == "period":
        thing, count = asked["thing"], asked["count"]
        starred = re.search(r"\bstars?\b", " ".join(game.t["screen"]["menus"]) + game.text, re.I)
        title = f"Choose the {thing}"
        more = {} if len(game.maps) > 1 else {"layout": LEVELS}
        for number in range(count):        # two are behind you, the third is next, the rest still waits
            done = number < 2
            items.append({"id": ids.new(f"{thing}_{number + 1}"), "type": "card", "title": f"{sentence(thing)} {number + 1}",
                          "line": (f"{3 - number} of 3 stars" if starred else "Done") if done else "Next" if number == 2 else f"After {thing} {number}",
                          "icon": game.icon("star" if done and starred else "check" if done else "calendar", "flag"),
                          **({"selected": True} if number == 2 else {"locked": True} if number > 2 else {})})
        items.append(button(name, f"play_{thing}", "Play", "play", primary=True))
    elif sort == "collection":
        thing, count = asked["thing"], asked["count"]
        for number in range(count):
            items.append({"id": ids.new(f"{thing}_{number + 1}"), "type": "card", "title": f"{sentence(thing)} {number + 1}", "line": "Found" if number == 0 else "Not found yet",
                          "icon": game.icon(*_icon_words(name.replace("_", " ")), *_icon_words(thing), "star"), **({"locked": True} if number else {"selected": True})})
    elif sort == "rules":
        items = [{"id": ids.new(f"rule_{number + 1}"), "type": "text", "text": text} for number, text in enumerate(hud_pages.rules(game.t))]
    elif sort == "help":
        items = [{"id": ids.new(f"help_{number + 1}"), "type": "text", "text": f"{key}: {what}"} for number, (key, what) in enumerate(_controls(game)[:8])] or [
            {"id": ids.new("help_1"), "type": "text", "text": idea_line(game)}]
    elif sort == "shop" and (goods := _goods(game, about if name == "shop" else f"{asked['head']} {asked['tail']}")) and len(goods) > 1:
        money = next((item for widget in play if widget["type"] == "counters" for item in widget["items"] if item["id"] == "money"), None)
        items = [{"id": ids.new(f"{name}_{slug(text)}"), "type": "card", "title": text, **({"icon": icon} if icon else {}), "line": what,
                  "price": _price(text), "price_icon": money["icon"] if money and money.get("icon") else game.icon("coin", "money", "star")}
                 for n, (text, icon, what) in enumerate(goods)]
        if money:
            more["shows"] = ["money"]
    elif sort in ("upgrades", "shop", "crafting"):
        things = [(slot["name"], slot["icon"]) for slot in slots[:3]]
        if sort in ("shop", "crafting") or not things:
            things = [(sentence(icon), game.icon(icon)) for pattern, icon, _count in _ITEMS if game.says(pattern)][:4] or things
        if sort == "shop" and game.kind == "farm":
            things = [(sentence(icon), game.icon(icon)) for icon in ("seeds", "watering can", "hoe", "axe")]      # not what grows there anyway
        army = game.friends[:3] if game.kind in ("rts", "tower_defence") else []       # only there can one buy whom one meets
        things = things or [(clip(c["name"], 20), game.icon(*_icon_words(c["name"]), "star")) for c in army] or [("Stronger", "star"), ("Faster", "speed")]
        money = next((item for widget in play if widget["type"] == "counters" for item in widget["items"] if item["id"] == "money"), None)
        price = {"price_icon": money["icon"] if money else game.icon("coin", "money", "star")}
        items = [{"id": ids.new(f"{name}_{slug(text)}"), "type": "card", "title": text, "icon": icon,
                  "line": _GOOD_FOR.get(text.lower()) or ("Level 1" if name == "upgrades" else "Ready to make" if name == "crafting" else ""),
                  **({} if name == "crafting" else {"price": _price(text), **price})}
                 for n, (text, icon) in enumerate(things)]
        if money and name != "crafting":
            more["shows"] = ["money"]
    elif sort == "credits":                # who made what is written there when the game is packed (game_credits.py)
        items = [{"id": ids.new("credits_text"), "type": "text", "text": f"The names of everybody whose work is in {game.t['idea']['name'] or 'this game'}"}]
    else:
        said = clip(sentence(about) or idea_line(game), 60)
        items = [{"id": ids.new(f"{name}_text"), "type": "text", "text": said if said.lower() != title.lower() else idea_line(game)}]
    items.append(button(name, f"{name}_back", "Back", back=True))
    return {"title": title, **({"line": line} if line else {}), "layout": "center", **more, "items": items}


LEVELS = "levels"           # the layout of the page the host fills from its list (hud_levels.rs)
_MOST_CARDS = 12           # of thirty levels these stand in hud.json; the game itself shows all of them


def level_words(level: dict) -> dict:
    """What the page of levels has room for, of what the plan says about one. The game reads all of it (src/places.rs), and its host shortens it for its
    page in the same way (hud_levels.rs.tmpl, `short`)."""
    said = level["about"] or level["goal"]
    first = re.split(r"[,;.]", said)[0]
    return {"about": sentence(clip(first if len(first.split()) > 1 else said, 44)), "goal": sentence(clip(level["goal"], 90)),
            "news": sentence(clip(level.get("new") or "", 60)), "light": sentence(clip(level.get("light") or "", 40))}


def _short_name(name: str) -> str:
    """At most 24 letters of it, and never without its number: of ten alike that is what tells them apart."""
    number = re.search(r" \d+$", name)
    whole, end = (name[:number.start()], number[0]) if number else (name, "")
    said = clip(whole, 24 - len(end))
    if said != whole and hud_guard.nonsense(said):          # "Abschnitte der" 1: then its end says which one it is, "Altstadt 1"
        words = whole.split()
        while len(words) > 1 and (len(" ".join(words)) > 24 - len(end) or words[0].lower() in ("der", "die", "das", "dem", "den", "des", "the") or hud_guard.nonsense(" ".join(words))):
            words.pop(0)
        said = sentence(clip(" ".join(words), 24 - len(end)))
    return said + end


def _level_cards(game: _Game, levels: list[dict], ids: _Ids) -> list[dict]:
    """The page as somebody sees it who plays for the first time. In the game the host fills it from the list of levels (levels.rs)."""
    free, places = game_levels.free(game.t), [place["name"] for place in game.maps]
    pictures = {name: _map_card(game, number) for number, name in enumerate(places)} if game_levels.on_several_places(levels) else {}
    cards = []
    for number, level in enumerate(levels[:_MOST_CARDS]):
        words = level_words(level)
        about = words.pop("about")
        if number and not free:            # what it takes to open it says more than what it looks like
            about = game_levels.closed_line(game.t, _short_name(levels[number - 1]["name"]))
        card = {"id": ids.new(f"map_{number + 1}"), "type": "card", "title": _short_name(level["name"]), "line": about}
        if pictures:
            card["icon"] = game.icon(*[word for word in _icon_words(level["map"]) if word in _MAP_WORDS], "map")
            card |= ({"map": pictures[level["map"]]} if pictures.get(level["map"]) else {}) | ({"place": level["map"]} if level["map"] != level["name"] else {})
        if number == 0:
            card |= {"selected": True, "next": True} | {key: value for key, value in words.items() if value}
        elif not free:
            card["locked"] = True
        cards.append(card)
    if len(levels) > len(cards):
        cards[-1]["more"] = len(levels) - len(cards)
    return cards


_WAYS = (       # words in the name of an ability, and three ways to have it
    (r"scan|radar|reveal|sonar|spy|sense|look", (("Balanced", "Sees a little, ready soon"), ("Wide", "Sees further, waits longer"), ("Quick", "Sees less, ready sooner"))),
    (r"heal|repair|cure|mend|bandage", (("Steady", "Heals a little for a while"), ("Burst", "Heals at once, waits longer"), ("Together", "Heals friends close by too"))),
    (r"boost|speed|sprint|dash|nitro|turbo|jump|jetpack", (("Steady", "A little faster for longer"), ("Sprint", "Much faster, soon over"), ("Often", "Short, ready sooner"))),
    (r"flares?|smoke|decoy|shield|armou?r|hide|cloak", (("Single", "One, ready again soon"), ("Double", "Two at once, waits longer"), ("Long", "Lasts longer, waits longer"))),
    (r"jam|hack|stun|freez\w*|frost|ice|slow|emp|ring", (("Balanced", "Reach and time in between"), ("Far", "Reaches further, is over sooner"), ("Long", "Lasts longer, reaches less"))),
    (r"fire\w*|bolt|rocket|missile|strike|bomb|grenade|shot|arrow|laser|plasma|cannon|lightning",
     (("Balanced", "Hits well, ready soon"), ("Heavy", "Hits harder, waits longer"), ("Rapid", "Hits softer, ready sooner"))),
)


def _ways(ability: str) -> list[dict]:
    """Three ways to have an ability that say something about this ability."""
    three = next((rows for words, rows in _WAYS if re.search(rf"\b(?:{words})\b", ability, re.I)),
                 (("Standard", "A bit of everything"), ("Stronger", "Does more, waits longer"), ("Faster", "Does less, ready sooner")))
    return [{"name": name, "line": line} for name, line in three]


def idea_line(game: _Game) -> str:
    return game.t["idea"]["one_line"] or game.t["idea"]["name"] or "Soon"


_MAP_WORDS = {"city", "town", "village", "river", "forest", "desert", "airfield", "airport", "harbour", "port", "island", "mountain", "castle", "dungeon",
              "bridge", "house", "farm", "beach", "ice", "snow", "volcano", "cave", "space", "factory", "temple", "nest", "lantern", "market", "station"}


# ---------------------------------------------------------------------------
# The whole thing
# ---------------------------------------------------------------------------

def _controls(game: _Game) -> list[list[str]]:
    out = []
    for press, does in game.controls:
        text = re.sub(r"\bW\s*,?\s*A\s*,?\s*S\s*,?\s*D\b", "WASD", press)
        text = re.split(r"\s+or\s+|\s*/\s*(?=[A-Za-z]{2})|\(", text)[0]
        click = re.match(r"\s*((?:left|right|middle|double)[ -]click(?: and drag| drag)?|mouse \w+|scroll \w+)", text, re.I)
        key = sentence((click[1] if click else " ".join(text.replace(",", " ").split()[:3])).strip())
        what = sentence(short(does))
        if key and what:
            out.append([clip(key, 18), what])
    return out[:10]


def _marks(game: _Game, wants_marks: bool, rows: list[dict]) -> list[dict]:
    """Two or three names over places in the world, so that the picture shows how they look."""
    spots = {0: (.526, .435, "48 m"), -1: (.292, .365, "71 m"), 1: (.655, .335, "93 m")}      # in the middle, to the west, to the east
    named = sorted((row for row in rows if row["place"]), key=lambda row: not row["now"])
    if named and (wants_marks or game.kind in ("rts", "shooter", "flight", "adventure", "stealth", "survival")):
        out = []
        for row in named[:2]:
            side = row["way"][0] if row["way"] and row["way"][0] in spots else next(iter(spots))
            x, y, far = spots.pop(side)
            out.append({"at": [x, y], "icon": game.icon("flag"), "name": clip(row["name"], 18), "note": far,
                        "tone": "good" if row["now"] and row["take"] else "accent" if row["now"] or not row["take"] else "bad" if game.enemies else "accent"})
        return out
    if wants_marks:
        who = (game.friends or game.enemies or [None])[0]
        return [{"at": [.60, .40], "icon": game.icon("talk", "question", "star") if who in game.friends else game.icon("target"),
                 "tone": "accent" if who in game.friends or not who else "bad",
                 **({"name": clip(re.sub(r"s$", "", who["name"]) if who["count"] > 1 else who["name"], 18)} if who else {})}]
    return []


def _more_icons(game: _Game, spec: dict) -> list[str]:
    """Pictures the game will ask for while it runs: who else is there, and what every game says now and then."""
    names = [icon for c in game.cast[:12] if (icon := game.known(*_icon_words(c["role"], c["name"])))]
    names += [game.icon(name) for name in ("warning", "check", "flag", "skull")]
    for widget in spec["play"]:
        names += widget.pop("more", [])
    return list(dict.fromkeys(names))[:24]


def always_there(play: list[dict]) -> list[dict]:
    """What a player has to take in all the time: not what comes and goes. Eight wishes with a talk and a message among them are six things."""
    return [w for w in play if not w.get("hidden") and w.get("type") not in ("message", "prompt", "dialog", "boss", "reticle")]


def _fit(play: list[dict], controls: list, asked: set[str], theme: str) -> list[dict]:
    """At most seven widgets on at most the allowed part of the picture; what nobody asked for goes first."""
    def cover() -> float:
        boxes = places({"play": play, "controls": controls, "theme": theme})
        slots = sum(88 * 100 * len(w["items"]) for w in play if w["type"] == "abilities")      # between them one sees the world
        return (slots + sum(b["rect"][2] * b["rect"][3] for b in boxes
                            if b["type"] not in ("reticle", "controls", "message", "prompt", "dialog", "boss", "abilities"))) / (1920 * 1080)
    leave = ("log", "message", "prompt", "dialog", "minimap", "abilities", "counters", "hotbar", "unit", "boss", "reticle", "objectives", "vital")
    while len(there := always_there(play)) > hud_rules.MOST_WIDGETS:
        play.remove(min(there, key=lambda w: (w["id"] in asked, leave.index(w["type"]))))
    steps = 0
    while cover() > hud_rules.MOST_COVER - .002 and steps < 16:
        steps += 1
        small = next((w for w in play if w["type"] == "minimap" and w["size"] > 168), None)
        goal = next((w for w in play if w["type"] == "objectives" and len(w["sample"]["rows"]) > 3), None)
        unit = next((w for w in play if w["type"] == "unit" and w.get("width", UNIT) > 480), None)
        if unit and unit.get("width", UNIT) > 520:
            unit["width"] = 520
        elif small and small["size"] > 196:
            small["size"] -= 8
        elif unit:                        # a map that is too small tells nothing: the others make room first
            unit["width"] = 480
        elif small:
            small["size"] -= 8
        elif goal:
            goal["sample"]["rows"].pop()
        else:
            extra = [w for w in play if w["id"] not in asked]
            if not extra or len(play) < 4:
                break
            play.remove(min(extra, key=lambda w: leave.index(w["type"])))
    return play


_DRAWN_AS = {"minimap": {"minimap"}, "objectives": {"objectives"}, "unit": {"unit"}, "abilities": {"abilities", "hotbar"}, "hotbar": {"hotbar", "abilities"},
             "reticle": {"reticle"}, "boss": {"boss"}}
_COUNTING = {"bar", "meter", "gauge", "counter", "count", "number", "left", "right", "total", "indicator", "level", "remaining", "current", "timer"}


def _in_the_picture(value: Any, key: str = "") -> Iterable[str]:
    """Every word that a part of the screen says, is called or is drawn with."""
    if isinstance(value, dict):
        for name, part in value.items():
            yield from _in_the_picture(part, str(name))
    elif isinstance(value, list):
        for part in value:
            yield from _in_the_picture(part, key)
    elif isinstance(value, str) and key in ("id", "title", "name", "icon", "note", "text", "state", "text_icon", "type"):
        yield value.replace("_", " ")


_SCENERY = re.compile(r"\b(?:your|the|dein\w*) \w+ (?:in|at|on|by|im|am) (?:(?:the|a) )?\w+\b", re.I)     # "your ship in the harbour" behind the title is the world


def not_shown(template: dict, spec: dict) -> list[dict]:
    """The lines of the owner that this HUD does not answer: [{"line", "what", "where": "screen" | "menus", "sure"}]. "sure" is False when
    nobody could say by the words alone what kind of thing is meant: an AI decides that.

    Messages, talks, key hints and names over places come from the game while it runs, so they are never missing here."""
    game = _Game(template, str(spec.get("theme") or "neutral"))
    play = [w for w in spec.get("play") or [] if isinstance(w, dict)]
    there, types = " . ".join(_in_the_picture(play)).lower(), {w.get("type") for w in play}
    parts = [entry for widget in play for entry in [widget, *(widget.get("items") or [])] if isinstance(entry, dict)]
    ids, signs = {entry.get("id") for entry in parts}, {entry.get("icon") for entry in parts if entry.get("icon")}
    clocked = "clock" in str([list(w.get("sample") or {}) for w in play]) or bool(re.search(r"\d:\d\d", there))

    def named(words: str, most: bool) -> bool:
        about = [word for word in telling(words) if word not in _COUNTING]
        hits = [word for word in about if re.search(rf"\b{re.escape((word[:-1] if word.endswith('s') else word)[:7])}", there)]
        return bool(hits) and (not most or 2 * len(hits) > len(about))
    asked = {want["id"] for line in game.t["screen"]["hud"] for want in _read_line(line) if want["kind"] == "hotbar" and want.get("id")}
    rows_left = sum(w.get("type") == "hotbar" and w.get("id") not in asked for w in play)
    out, placed = [], spec.get("placed") if isinstance(spec.get("placed"), dict) else {}
    for line in game.t["screen"]["hud"]:
        if table_game.answers(line, ids):
            continue
        missing, sure = [], False
        for want in _read_line(line):
            kind, value = want["kind"], want["value"]
            if kind == "log" and "lines" in want and line not in placed and not any(want["lines"] <= (w.get("lines") or 0) for w in play if w.get("type") == "log"):
                missing.append(want["words"].strip())
                sure = True
            if kind in ("marks", "message", "prompt", "dialog", "log"):
                continue
            if kind == "open":
                if line not in placed and not named(want["words"], True):        # who designed the screen said what answers it, and it is there
                    missing.append(want["words"].strip())
                continue
            if "made" in want:
                shown = named(want["made"].get("title") or want["made"].get("name") or want["made"]["id"], True) or want["made"].get("wide") and "counters" in types \
                    or want["made"]["id"] in ids or want["made"].get("icon") in signs         # it has another name now
            elif "slots" in want:
                shown = any(slot["name"] and named(slot["name"], True) for slot in want["slots"]) or "abilities" in types
            elif kind in ("bar", "number"):
                pattern = (_BARS.get(value) or _NUMBERS.get(value) or ("",))[0]
                shown = bool(pattern and re.search(rf"\b(?:{pattern})\b", there, re.I)) or named(want["words"], value != "health") \
                    or value in ("time", "clock") and clocked or value == "height" and re.search(r"\bhigh\b", there) or value == "resources" and any(word in there for word in _resources(game))
            elif kind == "hotbar" and want.get("id"):           # a row of its own ("the figures you have taken"): another row is not this one
                shown = line in placed or want["id"] in ids or bool(rows_left)
                rows_left -= bool(rows_left) and want["id"] not in ids
            else:
                shown = bool(types & _DRAWN_AS.get(kind, set())) or named(want["words"], True)
            if not shown:
                missing.append(want["words"].strip())
                sure = True
        if missing:
            out.append({"line": line, "what": ", ".join(missing), "where": "screen", "sure": sure})
    screens = {str(name): screen for name, screen in (spec.get("screens") or {}).items() if isinstance(screen, dict)}
    called = " . ".join(f"{name} {screen.get('title') or ''}".replace("_", " ") for name, screen in screens.items()).lower()
    for line in game.t["screen"]["menus"]:
        if re.search(r"\b(?:texte?|texts?|words?|wörter|menus?|menüs?)\b.*\b(?:deutsch|german|englisch|english)\b", line, re.I) and ":" not in line:
            continue                             # in which language it speaks is no page
        row = _menu(game, line)
        about = [word for word in telling(row["head"]) if word not in ("menu", "page", "list")]
        mine = [screens[name] for name in row["names"] if name in screens] or [screen for name, screen in screens.items() if any(
            re.search(rf"\b{re.escape(word[:7].rstrip('s'))}", f"{name} {screen.get('title') or ''}".replace("_", " ").lower()) for word in about)]
        if not about and not row["sort"] or mine:
            asked, does = _SCENERY.sub("", row["tail"]) if row["sort"] == "main_menu" else row["tail"] or line.partition(":")[2], (lambda words: the_host_does(words).replace("best", "")) if row["sort"] == "victory" else the_host_does
            # "Before a round against the computer: easy, middle or strong" is no page called "Round won": whichever page has all of it answers the line.
            if mine and (lacks := hud_pages.missing(asked, mine, list(screens.values()), does)) and (row["sort"] or all(hud_pages.missing(asked, [one], list(screens.values()), does) for one in screens.values())):
                out.append({"line": line, "what": ", ".join(lacks), "where": "menus", "sure": True, "page": True})
            continue
        out.append({"line": line, "what": row["head"], "where": "menus", "sure": True})
    return out


def open_wishes(template: dict, spec: dict | None = None) -> list[str]:
    """The wishes about the screen that nobody could place for certain, in the owner's words, with where or when if they say it: for the
    AI that designs the screen. With ``spec`` without those that are on it by now."""
    left = {row["line"] for row in not_shown(template, spec)} if spec else None
    game = _Game(template, str((spec or {}).get("theme") or "neutral"))
    out = []
    for line in game.t["screen"]["hud"]:
        wants = [want["words"] for want in _read_line(line) if want["kind"] == "open"]
        if wants and (left is None or line in left):
            out.append(line if len(wants) > 1 or len(line) < 200 or ":" not in line else f"{line.split(':')[0]}: {wants[0]}")
    return out


def longest(spec: dict, template: dict) -> dict | None:
    """The same screen with the longest names this game will send while it runs: the goals of every map, every unit, an order with a
    place in it. The samples only show the first map. None: this template knows no longer ones."""
    game = _Game(template, str(spec.get("theme") or ""))
    found = [goals(game, place) for place in game.maps[:12]] or [goals(game)]
    rows = {row["name"]: row["place"] for _title, listed in found for row in listed}
    by_length = sorted(rows, key=len, reverse=True)
    places = [name for name in by_length if rows[name]]
    units = [clip(c["name"], 26) for c in ([game.you] if game.you else []) + game.friends if _FIGHTERS.search(f"{c['role'].replace('-', ' ')} {c['name']}")]
    known = set(telling(" ".join(by_length)))
    out = deepcopy(spec)
    for widget in out.get("play") or []:
        sample = widget.get("sample")
        if not isinstance(sample, dict):
            continue
        if widget["type"] == "objectives":
            shown = [row for row in sample.get("rows") or [] if isinstance(row, dict)]
            if not known & set(telling(" ".join(str(row.get("name") or "") for row in shown))):
                continue                    # a list of something else: what guests have ordered
            for row, name in zip(shown, by_length):
                row["name"] = max(str(row.get("name") or ""), clip(name, 32), key=len)
            verb = next((title.split()[0] for title, listed in found if listed and listed[0].get("take")), "")
            widget["title"] = max([str(widget.get("title") or ""), *(title for title, _listed in found),
                                   *([f"{verb} {places[0]}"] if verb and places else [])], key=len)
        elif widget["type"] == "unit":
            sample["title"] = max([str(sample.get("title") or ""), *units], key=len)
            if places and sample.get("orders"):
                sample["orders"] = [f"Hold {places[0]}", f"Move to {places[-1]}"]
        elif widget["type"] == "message" and places and sample.get("lines"):
            sample["lines"] = [{**sample["lines"][0], "text": f"{places[0]} is under attack"}]
    return out if out != spec else None


def _settings(game: _Game) -> dict[str, bool]:
    """What the page of settings, which the host makes, has to know about this game."""
    look, camera = game.t["look"], f"{game.t['play']['camera']} . {game.t['tech']['perspective']}"
    said = " . ".join([game.text, look["style"], look["mood"], *(f"{row['question']} {row['answer']}" for row in game.t["choices"]["items"])])
    return {"view": hud_settings.view_turns(camera, game.controls),
            "blood": hud_settings.wants_blood(said) and not any(map(hud_settings.speaks_of_blood, game.t["limits"]["items"]))}


def plan(template: dict, *, theme: str | None = None) -> dict:
    """A complete, good hud.json for this game. No AI, no network, the same answer every time."""
    game = _Game(template, theme or pick_theme(template))
    ids = _Ids()
    for name in ("controls", "main_menu", "pause", "victory", "defeat", "settings", "map_select", "loadout", "back"):
        ids.taken.add(name)               # names of screens and of the host stay free
    play = _widgets(game, ids)
    asked = {place for line in game.t["screen"]["hud"] for want in _read_line(line) for place in [want["kind"]]}
    kinds = {"vital": "bar", "counters": "number", "objectives": "objectives", "minimap": "minimap"}
    controls = _controls(game)
    play = _fit(play, controls, {w["id"] for w in play if kinds.get(w["type"], w["type"]) in asked}, game.theme)
    order = {anchor: number for number, anchor in enumerate(("top-left", "top", "top-right", "center", "bottom-left", "bottom", "bottom-right"))}
    rank = ("vital", "objectives", "minimap", "unit", "abilities", "hotbar", "boss", "counters", "message", "log")
    play.sort(key=lambda w: (order.get(w["anchor"], 9), .5 if any(item.get("wide") for item in w.get("items") or [])     # a short line stands above a tall list
                             else rank.index(w["type"]) if w["type"] in rank else 9))
    _headline, rows = goals(game)
    told = [want for line in game.t["screen"]["hud"] for want in _read_line(line) if want["kind"] == "marks"]
    wants_marks = any("edge" not in want for want in told)
    spec = {"schema": SCHEMA, "kind": game.kind, "theme": game.theme, "colors": colours(template, game.theme), "icons": [], "play": play,
            "marks": (_marks(game, wants_marks, rows) + hud_wishes.signs(told, game))[:4], "controls": controls, "screens": _screens(game, play, ids),
            "settings": _settings(game)}
    spec["icons"] = _more_icons(game, spec)
    blue = readable("#5b93ee", spec["colors"]["panel"])
    for bar in (bar for widget in play for bar in (widget, *(widget.get("items") or []))):
        # Magic, water and air are blue wherever people have played, whatever the accent of the look is.
        if bar["id"] in ("mana", "thirst", "air", "oxygen") and not 195 < colorsys.rgb_to_hls(*_rgb(spec["colors"]["accent"]))[0] * 360 < 260:
            bar["tone"] = blue
    spec, _nonsense = hud_guard.tidy(hud_answers.machines(spec, game.t), game.t)           # better one thing less than one that nobody understands
    return hud_info.add(table_game.screen(page_words.speak_german(spec) if endings.in_german(game.t) else spec, game.t), game.t)
