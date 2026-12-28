"""Does a finished model play a part of a game, and does it belong on that map? For cast_real.

A name is taken apart first: "Burnt-out battle tank, sand paint" is a tank, it is a wreck, and it is
sand. The same is done with what the game asks for ("Destroyed tank", "Tree Pine 1 Snow"). Then what a
thing *is* decides: a water tank is no control tower, however tall. Words that merely stand beside it
only choose between things that are right already. After that comes the place: season and climate of the
map, the kind of game and its time, and for people sex and age.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Iterable, NamedTuple

import cast_data as data
import cast_finder as finder
import cast_wish
import cast_places as places
from cast_words import phrase, phrases, words

THINGS = {"prop", "building", "nature"}      # one pack calls a bridge a building, the next one nature
_BROKEN = data.BROKEN_WORDS | {"ruined", "shelled", "bombed", "burned", "collapsed", "crashed"}
_SURELY_BROKEN = {"wreck", "wrecked", "destroyed", "ruined"}
DEAD = "dead"
_NO_NAME = {" box ", " wood "}           # the box of an air conditioner is no crate, and a beam of wood is no wood
_PIPES = {"pipe", "rail"}         # a bent one is no road barrier, whatever else is said of it
_DEAD_WOOD = {"dead", "burnt"}           # a dead tree is a kind of tree and nothing broken
_OTHER_BOXES = {"fuse", "power", "electric", "junction", "post", "letter", "mail", "phone", "telephone", "switch", "gear", "ammunition", "ammo", "signal", "bird", "flower", "planter"}
_VAGUE = {"player", "you", "hero", "heroine", "enemy", "friend", "ally", "npc", "target", "hostile", "main"}
_WEAPONS = {"weapon", "gun", "rifle", "pistol", "sword", "grenade", "ammunition belt"}
_MODERN = re.compile(r" (aerial|antenna|television|electric|electricity|solar|satellite|tire|tyre|air conditioner|camper|car|oil drum|wheelie|"
                     r"corrugated|jersey|concrete) ")


class Climate(NamedTuple):
    map_says: tuple[str, ...]            # words about a map
    model_says: tuple[str, ...]          # words about a model
    suits: dict                          # how well a model of each climate suits such a map; missing = not at all


# The climate of a model that says nothing is "": it suits every map. "bare" and "evergreen" are plants
# of the whole cold half of the year, "warm" and "light" are clothes.
_CLIMATES = {
    "snow": Climate(phrases("snow, snowy, winter, wintry, wintery, frozen, frost, frosty, icy, ice, arctic, blizzard, glacier, tundra, polar"),
                    phrases("snow, snowy, frost, frosted, hoarfrost, rime, icy, frozen"),
                    {"snow": 1.5, "bare": 0.2, "evergreen": 0.1, "warm": 0.3, "": 0.0, "light": -0.8, "autumn": -0.8, "summer": -0.9}),
    "autumn": Climate(phrases("autumn, october, november, fall leaf, in the fall"), phrases("autumn, october, november"),
                      {"autumn": 1.2, "bare": 0.2, "evergreen": 0.2, "warm": 0.2, "": 0.0, "light": -0.3, "summer": -0.4}),
    "desert": Climate(phrases("desert, dune, canyon, oasis, badlands, wadi, sahara, arid, mesa"),
                      phrases("desert, dry, cactus, sandstone, red rock, arab, oasis"),
                      {"desert": 1.0, "tropical": 0.5, "light": 0.1, "": 0.0, "bare": -0.2, "warm": -0.1, "evergreen": -0.6, "summer": -0.7,
                       "autumn": -0.9}),
    "tropical": Climate(phrases("tropical, jungle, rainforest, lagoon, caribbean, south sea"), phrases("tropical, jungle, beach"),
                        {"tropical": 1.0, "light": 0.2, "summer": 0.0, "": 0.0, "desert": -0.4, "warm": -0.2, "evergreen": -0.7, "bare": -0.9}),
    "rain": Climate(phrases("rain, rainy, drizzle, storm, wet"), (),
                    {"": 0.0, "bare": -0.6, "summer": 0.1, "evergreen": 0.1, "warm": 0.1, "autumn": -1.0, "light": -0.2, "desert": -0.8}),
    "": Climate((), (), {"summer": 0.2, "": 0.0, "evergreen": 0.0, "warm": 0.0, "light": 0.0, "bare": -0.6, "autumn": -1.0, "desert": -0.5,
                         "tropical": -0.9}),
}
_ALSO = {"bare": phrases("winter, bare, leafless"), "summer": phrases("summer, spring, leafy"), "evergreen": phrases("evergreen, conifer")}
_CLOTHES = {"warm": phrases("jacket, sweater, coat, shawl, overall, coverall"), "light": phrases("t shirt, shorts, swimsuit")}
_GROUNDS = {"snow": "snow", "ice": "snow", "desert": "desert", "red sand": "desert", "cracked dirt": "desert", "jungle": "tropical"}
_ALL_CLIMATE = {word.strip() for climate in _CLIMATES.values() for word in climate.map_says + climate.model_says if " " not in word.strip()}
# "A dust storm" is no rain, "before the winter" no snow, and to storm a hill no weather.
_NO_WEATHER = re.compile(r" (?:(?:dust|sand|solar|fire|brain) ?storm|storm (?:the|a|an|into)|ice cream|(?:before|until) (?:the )?winter|"
                         r"winter (?:is |be )?(?:near|coming|close|approaching))(?= )")
_SHORE = re.compile(r" (?:beach|island|isle|coast|bay) ")
_WARM = re.compile(r" (?:palm|warm|hot|sunny|coconut|coral|holiday|pirate|paradise|humid) ")       # else a beach may lie in Normandy
HEAP = 1.6                               # metres: rubble lies low, what stands higher is a ruin
_BATTLE = {"modern war", "world war"}
_STONE = phrases("rock, stone, boulder, cliff, crystal, log, stump, wood")
_TREES = frozenset("oak birch pine spruce palm olive ash aspen conifer".split())       # an oak is an oak and no small conifer
_OUT = -1.6                              # one map of several on which it has no place at all
_STRANGE = -0.9                          # so little suited nothing comes in

# What the sets call the worlds that the cast finder knows by another name.
_THEME_ALSO = {"modern war": "battlefield", "world war": "battlefield", "zombie": "wasteland, horror", "horror": "cemetery, swamp", "farm": "village, countryside",
               "city": "park", "crime": "city", "wilderness": "forest, mountain, countryside", "fantasy": "village, forest", "pirate": "beach, tropical",
               "western": "desert", "egypt": "desert", "meadow": "park, garden", "graveyard": "cemetery", "ruined town": "battlefield"}
# These words of a theme do not say that a game plays in the old days.
_ANY_TIME = set(phrases("village, peasant, tavern, quest, rpg, spell, magic, underground, bandit, sheriff, outlaw, cannon, dragon"))

_PAINTS = {"green": phrases("green, olive, woodland, forest camouflage"), "sand": phrases("sand, tan, desert, beige, khaki, sandy"),
           "white": phrases("white, winter, snow, arctic")}
_ARMY = re.compile(r" (military|army|camouflage|soldier|infantry|panzer) ")
_FIRST_PAINT = {"snow": ("white", "green", "sand"), "desert": ("sand", "green", "white")}          # else green, then sand

_CHILD = re.compile(r" (kid|child|children|boy|girl|baby|toddler|schoolboy|schoolgirl|son|daughter|teenager) ")
_OLD = re.compile(r" (elderly|elder|grand(?:father|mother|ma|pa)|granny|pensioner|old (?:\w+ )?(?:man|woman|lady|couple|people|folk)) ")
_NAMED_OLD = re.compile(r"^ (?:the )?old (?!friend|west|town)")
_YOUNG = re.compile(r" (young|youth) ")


class Model(NamedTuple):
    """What the index says about a finished model, taken apart."""
    kind: str
    said: str                            # everything
    name: frozenset[str]                 # the words that say what it is
    noun: finder.Noun | None             # ... as the cast finder knows it
    grouped: bool                        # only the group it stands in says so
    part: bool                           # a piece of a house or a pipe: nothing that stands in a world on its own
    broken: bool
    climates: frozenset[str]
    themes: frozenset[str]
    paint: str                           # of an army: green, sand or white
    woman: bool | None
    age: str                             # child, old, young or ""
    long: float                          # its longest side in metres
    high: float


_PART = re.compile(r"\b(?:strand|frame|piece) of ", re.I)
_OF = re.compile(r"^.*\b(?:piece|strand|patch|frame|pair|heap|pile|row|stack) of (?:an? |the )?", re.I)
_HEAD = re.compile(r"[,(:;]| (?:with|without|on|in|under|over|for|at|from|full) ", re.I)


def model_of(row: dict) -> Model:
    return _model(str(row.get("name") or ""), str(row.get("group") or ""), row["said"], str(row.get("file") or ""), row["kind"],
                  tuple(map(str, row.get("themes") or ())))._replace(long=max(map(float, row["size"])), high=float(row["size"][1]))


@lru_cache(maxsize=4096)
def _model(name: str, group: str, said: str, file: str, kind: str, themes: tuple[str, ...]) -> Model:
    head = phrase(_OF.sub("", _HEAD.split(name)[0]))
    called = set(words(f"{name} {group}"))
    broken = kind not in ("character", "nature") and bool(called & _BROKEN or _SURELY_BROKEN & set(said.split()))
    text = said + phrase(" ".join(themes)).lstrip()
    if kind == "character":
        climates = {climate for climate, says in _CLOTHES.items() if any(word in said for word in says)}
    elif kind in ("nature", "building"):
        climates = {climate for climate, about in _CLIMATES.items() if any(word in text for word in about.model_says)}
        climates |= {climate for climate, says in _ALSO.items() if any(word in text for word in says)}
        if "snow" in climates:
            climates = {"snow"}
        elif broken and kind == "building" or "autumn" in climates:      # rubble is rubble, and dry leaves are no desert
            climates -= {"desert"}
    else:
        climates = {"snow"} if any(word in phrase(name) for word in _CLIMATES["snow"].model_says) and not _ARMY.search(said) else set()
    if kind == "nature" and not climates and not any(says in said for says in _STONE):
        climates = {"summer"}            # what is green and says no more
    paint = (_paint(phrase(name)) or _paint(said)) if kind in ("vehicle", "character") and _ARMY.search(said) and not broken else ""
    people = phrase(f"{name} {file.rsplit('.', 1)[0]}") + said.lstrip()
    part = "module" in words(group) or bool(_PART.search(name)) and not broken
    noun = _ends_with(_bare(head), kind)     # "Pallet with cardboard boxes" of the group "crate" is a pallet
    by_group = None if noun or part else _ends_with(_bare(phrase(group)), kind)
    name_words = words(head) if noun or part else words(head) + words(group)
    return Model(kind, said, frozenset(name_words), noun or by_group, bool(by_group), part, broken,
                 frozenset(climates), frozenset(themes), paint, _sex(people) if kind == "character" else None,
                 _age(people) if kind == "character" else "", 0.0, 0.0)


def called(name: str) -> str:
    """The one word that says what it is: "Round white water tank, 3.3 m" is a tank and no water."""
    return next((word for word in reversed(words(_HEAD.split(name)[0])) if not word.isdigit()), "")


def _bare(text: str) -> str:
    """The thing without its state, its season and its paint: "Tree Pine 1 Snow" is a pine."""
    gone = _BROKEN - _DEAD_WOOD if " tree " in text else _BROKEN
    if " tree " in text and _DEAD_WOOD & set(text.split()):
        return " dead tree "                 # "Tree Dead 2"
    kept = [word for word in text.split() if word not in gone and word not in _ALL_CLIMATE and not word.isdigit()]
    return f" {' '.join(kept)} " if kept else text


def _allies(kind: str) -> set[str]:
    return THINGS if kind in THINGS else {kind}


def _ends_with(text: str, kind: str) -> finder.Noun | None:
    """What a name calls the thing: a cart wheel is no cart."""
    found = [(len(says), noun) for noun in finder.NOUNS if noun.kind in _allies(kind) for says in noun.says
             if text.endswith(says) and says not in _NO_NAME]
    return max(found, key=lambda pair: pair[0])[1] if found else None


def _paint(text: str) -> str:
    found = [(text.find(word), paint) for paint, says in _PAINTS.items() for word in says if word in text]
    return min(found)[1] if found else ""


def _sex(text: str) -> bool | None:
    """True for a woman, False for a man, None when nobody says it."""
    said = text.split()
    if any(word in data.WOMAN_WORDS or word.endswith("woman") for word in said):
        return True
    men = any(word in data.MAN_WORDS or word.endswith("man") and word not in ("human", "german", "roman") for word in said)
    return False if men else None


def _age(text: str) -> str:
    return "child" if _CHILD.search(text) else "old" if _OLD.search(text) else "young" if _YOUNG.search(text) else ""


# ---------------------------------------------------------------------------
# What the game asks for
# ---------------------------------------------------------------------------


class Name(NamedTuple):
    """One way to say what is wanted."""
    own: tuple[str, ...]                 # the words themselves
    noun: finder.Noun | None
    said: str                            # the word of the noun that was used: " boss "
    sure: bool = True                    # a "boss" need not be an officer: then only this word counts, not the others of the noun
    old: bool = False                    # only the model it had before is called so
    near: bool = False                   # somebody of the same calling: a soldier for a sniper


class Wish(NamedTuple):
    names: tuple[Name, ...]              # best first
    kind: str
    broken: bool = False
    climate: str = ""                    # it asks for one itself: a snowy tree
    paint: str = ""
    enemy: bool = False
    woman: bool | None = None
    surely: bool = False                 # the game says so; else only the model it had before was one
    age: str = ""
    look: frozenset[str] = frozenset()   # further words, they only choose between things that are right
    high: float = 0.0
    look_of: bool = False                # a further look of another role
    scenery: bool = False                # nobody in the game asks for it by name
    being: frozenset[str] = frozenset()  # it is a monster, a ghost: nobody in a sweater plays that


def _name(text: str, kind: str, *, old: bool = False) -> Name | None:
    said = phrase(text)
    bare = _bare(said)
    noun, sure = finder._find_noun(bare)
    if not sure:
        noun, sure = finder._find_noun(said)
        bare = said if sure else bare        # "Ice sheet": here the ice is the thing and no season
        if sure and _BROKEN & set(noun.says[0].split()):     # "Wreck" alone: that of a car
            noun = finder._find_noun(_bare(noun.says[0]))[0] or noun
    own = tuple(word for word in bare.split() if not word.isdigit())
    own = () if set(own) <= _VAGUE else own
    says = max((word for word in noun.says if word in said), key=len, default="") if noun else ""
    return Name(own, noun, says, bool(sure or noun is None or noun.kind != "character"), old) if own or noun else None


def _noun_called(thing: str, kind: str | None) -> finder.Noun | None:
    return next((noun for noun in finder.NOUNS if noun.says[0].strip() == thing and kind in (None, noun.kind)), None)


def wish_for(asset: dict, needed: dict | None) -> Wish:
    """What a role of the game asks for. ``needed``: its line in the template, None for scenery."""
    kind, old = str(asset.get("x-kind") or "prop"), str(asset.get("name") or "")
    plain = re.sub(r"[-\d]+", " ", str(asset.get("x-role") or ""))
    about = {"high": float(asset.get("x-height") or 0), "look_of": bool(asset.get("x-looks-of")), "kind": kind}
    if needed is None:
        names = [_name(plain, kind), _name(old, kind)]
        text = phrase(f"{plain} {old}")
        return Wish(tuple(filter(None, names)), broken=_is_broken(text), climate=_own_climate(text), woman=_sex(phrase(old)),
                    surely=True, age=_age(phrase(old)), scenery=True, being=_being(phrase(plain)), **about)
    want = finder._want(needed)
    called, look = str(needed.get("name") or plain), str(needed.get("look") or "")
    guessed = "stands in" in str(asset.get("x-note") or "")       # the finder knew no better than that itself, and it stays a guess
    first = _name(called, kind)
    names = [first]
    if not first or not first.noun or not _sure(called, kind):
        noun = _noun_called(want.thing, want.kind)
        names += [Name((), noun, "", old=guessed)] if noun else []
        names += [_name(plain, kind)]
    if guessed or not _sure(called, kind):       # else the name of the old model leads astray: a "Truck Tank" is no tank
        names.append(_name(old, kind, old=True))
    title = phrase(f"{called} {plain}")
    woman = finder._woman(title, phrase(look), phrase(str(needed.get("about") or "")))
    who = cast_wish.person(needed) if kind == "character" else None       # "older woman in dark clothes", "Mara's younger brother"
    age = "old" if _NAMED_OLD.search(phrase(called)) else _age(title) or _age(phrase(look)) or (who.age.replace("grown", "") if who else "")
    woman = who.woman if who and who.woman is not None and not finder._find_noun(title)[1] else woman
    if age == "old" and kind == "character":         # an old trader is an old man before he is a trader
        names.append(_name("man", kind))
    broken = _is_broken(title) and not (kind == "vehicle" and _MENDED.search(phrase(str(needed.get("about") or ""))))
    return Wish(tuple(dict.fromkeys(filter(None, names))), broken=broken, being=_being(title), climate=_own_climate(title) or (_own_climate(phrase(look)) if kind == "nature" else ""),
                paint=_paint(phrase(look)) or _paint(title), enemy=bool(data.ENEMY.search(title) or _ENEMY_ABOUT.search(phrase(str(needed.get("about") or "")))),
                woman=_sex(phrase(old)) if woman is None else woman, surely=woman is not None, age=age,
                look=frozenset(word for word in (title + phrase(look)).split() if len(word) > 3 or word in _TREES), **about)


_ENEMY_ABOUT = re.compile(r"^ (?:the |an? )?(?:enemy|hostile|opposing) | (?:leader|boss|chief|commander|general) of the (?:enemy|insurgent|rebel) ")
_MENDED = re.compile(r" (?:repair|repaired|fix|mend|(?:not|never|won t|will not) start) ")       # who mends a car wants no burnt-out wreck


def _sure(called: str, kind: str) -> bool:
    """Whether its own name says what it is. Captain Reed is no reed."""
    noun, sure = finder._find_noun(phrase(called))
    return sure and (kind != "character" or noun.kind == "character")


def _own_climate(text: str) -> str:
    return next((name for name, about in _CLIMATES.items() if any(word in text for word in about.model_says)
                 and name in ("snow", "autumn")), "")


@lru_cache(maxsize=1024)
def wish_named(name: str, high: float = 0.0) -> Wish:
    """The wish of a table: "fence", "ruined house"."""
    noun = finder._want({"name": name})
    return Wish(tuple(filter(None, [_name(name, noun.kind or "prop")])), noun.kind or "prop", broken=_is_broken(phrase(name)), high=high, scenery=True)


def _is_broken(text: str) -> bool:
    return bool(set(text.split()) & (_BROKEN - _DEAD_WOOD if " tree " in text else _BROKEN))


# ---------------------------------------------------------------------------
# Where it stands
# ---------------------------------------------------------------------------


class Place(NamedTuple):
    climates: tuple[str, ...]            # one for each map it is for
    themes: tuple[str, ...]              # of the game, best first
    kinds: frozenset[str] = frozenset()  # the kinds of place these maps are
    time: str = ""                       # past, modern, future, or "" when nobody can tell


def climate_of(row: dict, world: str = "", ground: str = "") -> str:
    """Season and climate of a map, by its name, what is said of it, the whole world and its ground."""
    fields = [_NO_WEATHER.sub("", phrase(str(row.get(key) or ""))) for key in ("name", "about", "weather", "layout")] + [_NO_WEATHER.sub("", phrase(world))]
    warm = any(_WARM.search(text) for text in fields)
    for text in fields:
        found = [(min(text.find(word) for word in about.map_says if word in text), name) for name, about in _CLIMATES.items()
                 if name not in ("", "rain") and any(word in text for word in about.map_says)]
        if found:
            return min(found)[1]
        if warm and _SHORE.search(text):
            return "tropical"
        if text is not fields[-1] and any(word in text for word in _CLIMATES["rain"].map_says):
            return "rain"
    return _GROUNDS.get(ground, "")


def time_of(text: str, themes: Iterable[str]) -> str:
    """The time a game plays in. "A small village" is fantasy to the cast finder, but no word about the Middle Ages."""
    said = phrase(text)
    for theme in themes:
        era = data.THEMES[theme].era if theme in data.THEMES else "any"
        if era not in ("any", "childhood") and (era != "past" or any(word in said for word in finder._THEME_SAYS[theme] if word not in _ANY_TIME)):
            return era
    return ""


def belongs(model: Model, place: Place, climate: str = "") -> float | None:
    """How well a model goes with these maps and this kind of game; None when it has no place there."""
    if place.time == "future" and model.kind in ("prop", "building") and " wooden " in model.said:
        return None                      # no vegetable crate on Mars
    if place.time in ("past", "future") and model.kind != "nature":
        times = {data.THEMES[theme].era for theme in model.themes if theme in data.THEMES}
        strict = place.time == "past" or model.kind != "prop"
        if strict and times and not times & {place.time, "any"} or place.time == "past" and _MODERN.search(model.said) and model.kind != "character":
            return None
    values = []
    for each in (climate,) if climate else place.climates or ("",):
        suits = _CLIMATES[each].suits
        best = max if each not in ("", "rain") else min            # where nobody names a season it is a green one
        values.append(best((suits.get(name, _OUT) for name in model.climates), default=0.0 if model.kind != "nature" else suits[""] - 0.1 * bool(each)))
    value = sum(values) / len(values)
    if min(values) <= _OUT < value:
        value = min(value, -0.3)         # a bush in hoarfrost for three maps of which one is a rainy street: only if there is no other
    if value <= _OUT + 0.4 or value <= -0.4 and model.kind == "building" and not (place.themes[:1] and place.themes[0] in _BATTLE & model.themes):
        return None                      # flat mud houses in a city by the sea; but a modern war may well be in such a town
    first = _worlds(place.themes[:1]) | place.kinds
    much = 0.5 if model.kind == "nature" else 1.0          # a tree grows in many worlds
    if model.themes & first:
        value += 0.6 * much
    elif model.themes & _worlds(place.themes[1:]):
        value += 0.3 * much if value > -0.5 else -0.3
    elif model.themes and place.themes:
        value -= 0.4 * much
    return None if value <= _STRANGE and model.kind in THINGS else value


def is_grim(themes: tuple[str, ...]) -> bool:
    """Whether broken things may lie about in such a game."""
    return bool(themes) and themes[0] in places.GRIM_THEMES


def _rustic(model: Model, place: Place) -> bool:
    """A palisade from the farm in front of a city hospital."""
    return (model.kind == "prop" and place.time == "modern" and place.themes[:1] in (("city",), ("crime",)) and bool(model.themes)
            and not model.themes & (_worlds(place.themes[:2]) | place.kinds))


def _worlds(names: Iterable[str]) -> set[str]:
    return {each for name in names for each in (name, *(_THEME_ALSO.get(name) or name).split(", "))}


# ---------------------------------------------------------------------------
# Together
# ---------------------------------------------------------------------------


def is_weapon(model: Model) -> bool:
    return bool(_WEAPONS & (model.name | set(model.said.split())))


def plays(model: Model, wish: Wish) -> tuple[float, Name] | None:
    """What it costs that this model is not quite the thing, and the name it was found by; None when it is another thing."""
    if not (model.kind in _allies(wish.kind) or model.broken and wish.broken and {model.kind, wish.kind} <= THINGS | {"vehicle"}):
        return None
    if model.broken != wish.broken and "vehicle" in (model.kind, wish.kind) or model.broken != wish.broken and "building" in (model.kind, wish.kind):
        return None                      # a wreck plays only a wreck, and a ruin is no home
    if model.part and wish.scenery:
        return None                      # one wall of a shack is no shack, and no wall in a field
    for place, name in enumerate(wish.names):
        if model.part and name.noun and name.noun.kind == "building":
            continue
        cost = _cost(model, name, wish.broken, by_the_way=place == 0)
        if cost is not None:
            return cost + 0.25 * place, name
    for name in wish.names if model.kind == "character" and " soldier " in model.said and not wish.being else ():
        if name.sure and name.noun and name.noun.finds[len(name.noun.finds) - name.noun.stand_ins:][:1] == (("soldier",),):
            return 1.5, name._replace(near=True)
    return None


@lru_cache(maxsize=1024)
def _names_of(noun: finder.Noun) -> frozenset[tuple[str, ...]]:
    return frozenset(tuple(says.split()) for says in noun.says)


@lru_cache(maxsize=1024)
def _parts_of(noun: finder.Noun) -> tuple[str, ...]:
    """What somebody of this calling is called. "Boss" alone makes no officer of a businessman."""
    real = noun.finds[:len(noun.finds) - noun.stand_ins]
    return (noun.says[0], *(says for says in (phrase(" ".join(group)) for group in real) if says not in finder._WEAK))


def _cost(model: Model, name: Name, broken: bool, *, by_the_way: bool = True) -> float | None:
    """``by_the_way``: what the index says beside the name counts too, for a thing whose name tells nothing."""
    if "box" in name.own and (model.name & _OTHER_BOXES).difference(name.own):
        return None                      # a fuse box is no small box
    if name.own and model.name.issuperset(name.own):
        return 0.0
    noun = name.noun
    if noun is None:
        return 0.5 if name.own and model.noun is None and all(f" {word} " in model.said for word in name.own) else None
    if model.kind == "character":
        # Everything the index says of somebody is a part this person can play.
        asked = (name.said, *(_parts_of(noun) if name.sure else ()))
        at = next((number for number, says in enumerate(asked) if says and says in model.said), None)
        return None if noun.kind != "character" or at is None else min(0.2 * at, 1.0) + 0.1 * (model.noun is not noun)
    if model.noun is noun:
        return 0.3 * model.grouped
    real = noun.finds[:len(noun.finds) - noun.stand_ins]
    called = _names_of(model.noun) if model.noun else ()
    for number, group in enumerate(real):
        if group in called or model.noun is None and model.name.issuperset(group):
            return 0.1 + 0.05 * number + 0.3 * model.grouped
    if model.noun and model.kind == "nature" and not _names_of(noun).isdisjoint(model.noun.finds):
        return 0.5 if _BROKEN & set(model.noun.says[0].split()) else 0.1             # a pine is a tree, and so is a dead one
    if by_the_way and model.noun is None and not model.name & _PIPES or broken and _BROKEN & set(noun.says[0].split()):
        # Of all the words of the index only the one that was asked for, or the plain name of the thing.
        if not model.part and noun.kind == model.kind or broken and model.broken:
            if any(says and says in model.said and says not in finder._NOT_SCENERY and says not in _NO_NAME for says in (name.said, noun.says[0])):
                return 0.1 if model.kind == "nature" else 0.9
    return None


def _made_of(said: Iterable[str]) -> set[str]:
    return {finder._MADE_OF.get(word, "metal" if word == "steel" else word) for word in said} & data.MADE_OF


def _right_size(model: Model, wish: Wish, noun: finder.Noun | None) -> bool:
    """One brick is no heap of rubble, a rock arch no stone and a garden wall no ruined house."""
    least, most, *height = finder._SIZES.get(noun.says[0].strip() if noun else "", (0.0, 1000.0))
    if not 0.85 * least <= model.long <= 1.6 * most or model.high < 0.6 * (height or [0.0])[0]:
        return False
    if noun and noun.says[0] == " rubble " and model.high > HEAP:
        return False
    if noun and noun.kind == "nature" and not any(says in model.said for says in _STONE):
        return True                      # a plant is as tall as it grows
    if not noun and not wish.scenery:
        return True                      # a carpet is a carpet, rolled up or not
    return not wish.high or model.high * 3 >= wish.high and model.high <= wish.high * 4


def fits(model: Model, wish: Wish, place: Place, forbidden: Iterable[str] = (), paint: str = "", found: tuple[float, Name] | None = None,
         ) -> tuple[float, Name] | None:
    """How good a model is in this role, and by which name it was found; None when it must not play it. ``found``: what `plays` said."""
    found = found or plays(model, wish)
    if found is None or found[1].near and not (_BATTLE | {"zombie"}) & set(place.themes):
        return None
    if " police " in model.said and place.themes[:1] and place.themes[0] in _BATTLE and "police" not in wish.look:
        return None                      # the officer of an army is no policeman
    score = 3.0 - found[0]
    here = belongs(model, place, wish.climate)
    if here is None or wish.scenery and (_rustic(model, place) or model.broken and not wish.broken and not is_grim(place.themes)):
        return None
    score += here
    if model.kind == "character":
        side = _person(model, wish)
        if side is None:
            return None
        score += side
    elif not _right_size(model, wish, found[1].noun):
        return None
    elif wish.high and not (model.kind == "nature" and wish.look & _TREES & set(model.said.split())):
        score -= min(1.6, 0.4 * (max(model.high, wish.high) / max(min(model.high, wish.high), 0.05) - 1.0))
    score -= 0.2 * (model.broken != wish.broken)
    # "snow-tree", of old "Tree Pine 1 Snow": a tree, better still a pine.
    score += model.kind == "nature" and bool(model.noun) and model.noun is not wish.names[0].noun and any(name.noun is model.noun for name in wish.names[1:])
    if model.kind == "nature" and wish.look & _TREES:
        score += 1.2 if wish.look & _TREES & set(model.said.split()) else -0.5
    made_of = _made_of(wish.look)
    its = _made_of(model.said.split()) | ({"metal"} if " oil drum " in model.said else set())
    if made_of and its and not made_of & its:
        if wish.look_of:
            return None
        score -= 1.4                     # a wooden barrel is no oil drum, whatever the place
    if is_weapon(model) and model.kind == "prop" and not _WEAPONS & {word for name in wish.names for word in (*name.own, *name.said.split())}:
        return None
    if model.paint:
        if model.paint in forbidden or wish.look_of and paint and model.paint != paint:
            return None
        score -= 0.8 * (model.paint != paint)
    return score + min(0.4, 0.1 * len(wish.look & set(model.said.split()))), found[1]


def thing(wish: Wish) -> str:
    """The plain name of what is wanted, the same for a hut and a cottage."""
    noun = wish.names[0].noun if wish.names else None
    return f"{'ruined ' if wish.broken else ''}{noun.says[0].strip()}" if noun else " ".join(wish.names[0].own) if wish.names else ""


def _person(model: Model, wish: Wish) -> float | None:
    """Whoever has a sex and an age keeps both, and a monster is played by a monster."""
    value = 0.0
    if wish.being and not wish.being & set(model.said.split()):
        return None
    if wish.woman is not None and model.woman is not wish.woman:
        if model.woman is not None and wish.surely:
            return None
        value -= 0.4
    if " orange " in model.said and "orange" not in wish.look:
        value -= 0.4                     # the vest of a road worker is loud: a carpenter wears it only if there is no other
    if (wish.age == "child") != (model.age == "child"):
        return None
    if wish.age != model.age and wish.age:
        if model.age or wish.look_of:
            return None
        value -= 2.0                     # more than any world counts: an old man from the city before a young one from the war
    return value - 0.5 * (model.age == "old" and not wish.age)


def kind_of_same(wish: Wish, there: set[str]) -> bool:
    """A pine where trees stand already is nothing new."""
    noun = wish.names[0].noun if wish.names else None
    return bool(noun) and noun.kind == "nature" and any(" ".join(group) in there for group in noun.finds)


_BEINGS = (data.MONSTER_WORDS | {word for says in finder._BEINGS for word in says.split()} | {"monster", "beast", "creature", "vampire", "mummy"}
           ) - {"kid", "baby", "bare", "dead", "murder", "pleasure", "topless", "underwear", "giant"}


def _being(text: str) -> frozenset[str]:
    return frozenset(_BEINGS & set(text.split()))


def dressed_like(model: Model, wish: Wish) -> bool:
    """Whether somebody nobody has made may be played by this passer-by: a robber "in a dark jacket", but never a zombie."""
    clothes = wish.look & set(model.said.split()) - data.WOMAN_WORDS - data.MAN_WORDS - {"young", "with"}
    return not wish.being and (bool(clothes) or everyday(wish)) and " civilian " in model.said


def everyday(wish: Wish) -> bool:
    """A dealer "in plain dark everyday clothes": a passer-by is just what was asked for."""
    return bool({"clothes", "clothe"} & wish.look) and bool(wish.look & {"everyday", "ordinary", "casual", "normal", "civilian", "plain"})


def first_paints(climates: Iterable[str]) -> tuple[str, ...]:
    """The paints of an army, the one that fits these maps first."""
    all_of = set(climates)
    return _FIRST_PAINT.get(all_of.pop() if len(all_of) == 1 else "", ("green", "sand", "white"))
