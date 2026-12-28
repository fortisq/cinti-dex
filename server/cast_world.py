"""What stands around the cast: scenery, the things of every map, grounds, the horizon, background life.

`cast_finder.assets_for` calls `around`. It reads the maps of the template: "River Port" is a
port and gets cranes and containers, a concrete ground and an industrial horizon; the tables are
in cast_places. Every thing in the answer is a candidate like those of `cast_finder.pick` with a
"role" and, under "more", the keys its blueprint entry gets:

    x-map, x-maps   the map (maps) it was found for; missing = fits everywhere
    x-use           "life" for passers-by and animals, "backdrop" for the ring at the horizon
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Iterable, NamedTuple

import cast_animals as animals
import cast_colour
import cast_data as data
import cast_files
import cast_finder as finder
import cast_languages
import cast_people
import cast_places as places
import config
import table_game
from cast_words import names, phrase, phrases, words

_SAYS = {name: phrases(place.says) for name, place in places.PLACES.items()}
_GROUND_WORDS = [(ground, phrases(says)) for ground, says in places.GROUND_WORDS]
_RUINED = re.compile(r" (ruin|ruined|shelled|destroyed|bombed|abandoned|collapsed|devastated|rubble|wrecked|burned|burnt|war torn) ")
_BATTLE = {"modern war", "world war", "zombie"}
_INDOORS = places.INDOORS
_INSIDE, _OUTSIDE = phrases(places.INSIDE_WORDS), phrases(places.OUTSIDE_WORDS)
_WITHIN = phrases("inside, indoors, indoor, interior")
_WATER = re.compile(r" (underwater|undersea|diving|diver|ocean floor|coral|reef|aquarium|deep sea) ")
_SEA_FLOOR = re.compile(r" (underwater|under water|undersea|sea floor|ocean floor|seabed|sea bed|bottom of the sea) ")
_IN_THE_AIR = re.compile(r" (balcony|porch|veranda|patio|deck of a ship|\w*garten|terrasse|park|strand|balkon|hof|innenhof|wiese|draußen|im freien) ")
_A_ROOM = re.compile(r" (rooms?|house|flat|apartment|home|cottage|hut|cabin|pub|inn|bar|lounge|club|parlou?r|attic|study) ")
_DINOSAURS = re.compile(r" (dinosaur|dino|jurassic|prehistoric|cretaceous) ")


def surround_of(row: dict, kinds: tuple[str, ...]) -> str:
    """What is around a map: "" open land, "indoors" (also under the earth) or "under water"."""
    text = _field(row, "name", "about")
    if kinds[:1] == ("under water",):
        return "under water"
    if not _INDOORS.intersection(kinds[:2]):
        return ""
    inside = sum(word in text for word in _INSIDE) + bool(places.ALWAYS_INDOORS.intersection(kinds[:2]))
    outside = sum(word in text for word in _OUTSIDE)
    if kinds[0] in _INDOORS:
        return "indoors" if inside > outside else ""
    # "A ballroom inside a castle", "dark tunnels" of a mine. A village with a tavern and a library stays a village.
    return "indoors" if inside > 1 and not outside and (kinds[0] == "mine" or any(word in text for word in _WITHIN)) else ""


def _at_the_table(row: dict, kinds: tuple[str, ...]) -> str:
    """The same for a game at a table: one sits in a room, unless it is the terrace, the park or the beach."""
    if found := surround_of(row, kinds):
        return found
    text = _field(row, "name", "about")          # only where the table stands: the garden behind the window of the layout grew bushes in the living room
    if any(word in text for word in _INSIDE) or _A_ROOM.search(text):
        return "indoors"
    kinds = _places_of({"name": row.get("name"), "about": row.get("about")}, ()) if kinds else ()
    return "" if _IN_THE_AIR.search(text) or any(word in text for word in _OUTSIDE if word != " square ") or kinds and not _INDOORS.intersection(kinds) else "indoors"


def surrounds(template: dict) -> dict[str, str]:
    """The maps of a template that do not lie under the open sky: name -> "indoors" or "under water"."""
    template = cast_languages.in_english(template or {})
    rows = [row for row in (template.get("world") or {}).get("maps") or [] if isinstance(row, dict) and row.get("name")]
    themes = finder._choose_packs(finder.setting_of(template), finder.cast_of(template)).themes
    around = _at_the_table if table_game.builds(template) else surround_of
    found = {str(row["name"]): around(row, _places_of(row, themes)) for row in rows}
    return {name: around for name, around in found.items() if around}


class World(NamedTuple):
    things: list[dict]           # candidates with "role" and "more"
    grounds: list[dict]          # texture entries, the main one last


class _Map(NamedTuple):
    name: str
    text: str                    # everything written about it, in words
    places: tuple[str, ...]      # the kind of place it is, best first
    around: str = ""             # "indoors", "under water" or "" for open land


_NO_SEA = re.compile(r" (ambulance|loading|parking|repair|truck|bus|delivery) bay(?= )")


def _field(row: dict, *keys: str) -> str:
    return _NO_SEA.sub(r" \1 yard", phrase(" . ".join(str(row.get(key) or "") for key in keys)))


def _places_of(row: dict, themes: tuple[str, ...]) -> tuple[str, ...]:
    """At most two kinds of place, by what the map is called and what is written about it."""
    hits: Counter = Counter()
    # "Farm village round a yard, a wood behind": it is what comes first, not what lies around it.
    about = _field(row, "about")
    first = min(((about.find(each), name) for name, says in _SAYS.items() for each in says if each in about), default=None)
    if first:
        hits[first[1]] += 2
    # "River Port" is a port: the last word of a name is what it is.
    name = _field(row, "name", "called")
    last = max(((name.rfind(each), len(each), kind) for kind, says in _SAYS.items() for each in says if each in name), default=None)
    if last:
        hits[last[2]] += 3
    for text, weight in ((name, 4), (_field(row, "about"), 2), (_field(row, "layout", "objective"), 1),
                         (_field(row, "weather"), 1)):
        for kind, says in _SAYS.items():
            if weight == 1 and not hits[kind] and kind in places.WEATHER_PLACES and text != _field(row, "layout", "objective"):
                continue                 # light snow over a port does not make it a glacier
            hits[kind] += weight * min(sum(1 for each in set(says) if each in text), 2) * (2 if kind in places.WEATHER_PLACES else 1)
    order = [kind for kind, number in hits.most_common() if number]
    best = [kind for kind in order if hits[kind] * 2 >= hits[order[0]]][:2]
    # "Sunken City: ruins on the sea floor" has fish and no traffic, whatever stands there.
    if "under water" in best and _SEA_FLOOR.search(_field(row, "name", "about")):
        best.sort(key=lambda kind: kind != "under water")
    if "western" in themes[:1]:             # a town there is one of saloons, not of market stalls
        best = ["frontier" if name in ("town", "city", "village") else name for name in best]
    if _BATTLE & set(themes) or _RUINED.search(_field(row, "name", "about", "layout")):
        best = ["ruined town" if name in ("town", "city", "village") and _RUINED.search(_field(row, "name", "about", "layout"))
                else name for name in best]
    return tuple(dict.fromkeys(best))


def _maps(template: dict, themes: tuple[str, ...]) -> list[_Map]:
    rows = [row for row in (template.get("world") or {}).get("maps") or [] if isinstance(row, dict) and row.get("name")]
    out, around = [], _at_the_table if table_game.builds(template) else surround_of
    for row in rows:
        kinds = _places_of(row, themes)
        inside = around(row, kinds)
        if around is _at_the_table and inside == "indoors" and not _INDOORS.intersection(kinds):
            kinds = ("rooms",)
        out.append(_Map(str(row["name"]), _field(row, "name", "called", "about", "layout", "objective"), kinds, inside))
    return out


def _era(choice: finder.Choice) -> str:
    return choice.era if choice.era in ("past", "future") else "modern"


def _things_of(place: str, era: str) -> list[str]:
    return names(getattr(places.PLACES[place], era))


def _named_in(text: str, kinds: tuple[str, ...], but: Iterable[str]) -> list[str]:
    """The things of these kinds a text names, in its order."""
    found = []
    for noun in finder.NOUNS:
        at = [text.find(says) for says in noun.says if says in text and says not in but] if noun.kind in kinds else []
        if at:
            found.append((min(at), noun.says[0].strip()))
    return [name for _, name in sorted(found)]


# What may stand under a roof or on the sea floor: everything the tables put into such places.
_INNER = {around: {thing for place in kinds for era in ("modern", "past", "future") for thing in names(getattr(places.PLACES[place], era))}
          for around, kinds in (("indoors", places.INDOORS), ("under water", ("under water",)))}


def _wishes(each: _Map, era: str) -> list[str]:
    """What a map needs: what its kind of place has and what its own text names, mixed."""
    said = _named_in(each.text, ("building", "prop", "nature"), finder._NOT_SCENERY)
    if each.around:                      # no house, no tree and no street light in a crypt or on the sea floor
        said = [name for name in said if name in _INNER[each.around]]
    said = said[:4]
    first = _things_of(each.places[0], era) if each.places else []
    second = _things_of(each.places[1], era) if len(each.places) > 1 else []
    out = first[:2] + said[:1] + second[:1] + first[2:3] + said[1:2] + second[1:2] + first[3:] + said[2:] + second[2:]
    return list(dict.fromkeys(out))


# ---------------------------------------------------------------------------
# Grounds
# ---------------------------------------------------------------------------


def _picture(ground: str) -> tuple[str, str] | None:
    """Pack and picture of a ground, or None when it cannot be found on the drive."""
    if ground in data.GROUNDS:
        _, pack_id, member = data.GROUNDS[ground]
        pack = cast_files.open_pack(pack_id)
        return None if pack and member not in pack.members else (pack_id, member)
    name, end = places.GROUNDS[ground]
    folder = Path(config.USB_ROOT) / "Synty" / f"POLYGON - {name}"
    for path in sorted(folder.glob("*ource*.zip")) if folder.is_dir() else ():
        pack_id = path.relative_to(config.USB_ROOT).as_posix()
        pack = cast_files.open_pack(pack_id)
        member = next((each for each in pack.members if each.endswith(end)), None) if pack else None
        if member:
            return pack_id, member
    return None


def _ground_of(each: _Map, row: dict, era: str, usual: str) -> str:
    """The name of a map's ground: snow and sand by their words, else what the place has."""
    text = _field(row, "name", "about", "weather")
    for ground, says in _GROUND_WORDS:
        if any(word in text for word in says) and not _INDOORS.intersection(each.places[:1]):
            return ground
    for name in each.places[:1]:
        place = places.PLACES[name]
        ground = {"past": place.past_ground, "future": place.future_ground}.get(era) or place.ground
        if ground:
            # The dry grass of a battlefield is grass too, only not a lawn.
            return usual if ground in ("grass", "forest floor") and usual in ("dry grass", "red sand", "desert") else ground
    return usual


def _grounds(maps: list[_Map], rows: list[dict], usual: str, era: str, engine: str) -> list[dict]:
    wanted: dict[str, list[str]] = {}
    for each, row in zip(maps, rows):
        wanted.setdefault(_ground_of(each, row, era, usual), []).append(each.name)
    if not wanted:
        wanted[usual] = []
    out = []
    for ground, on in wanted.items():
        found = _picture(ground) or (_picture(usual) if not out else None)
        if found is None:
            continue
        role = f"ground-{finder._slug(ground)}" if out else "ground"
        entry = finder._texture_asset(*found, engine, role)
        out.append({**entry, "name": f"{ground.capitalize()} ground", "x-ground": ground, "x-brightness": places.LIGHT[ground],
                    **_on(on)})
    return out[1:] + out[:1]


def _on(maps: list[str]) -> dict:
    return {} if not maps else {"x-map": maps[0]} if len(maps) == 1 else {"x-map": maps[0], "x-maps": maps}


# ---------------------------------------------------------------------------
# Horizon
# ---------------------------------------------------------------------------


def _backdrop_of(each: _Map | None, choice: finder.Choice) -> str:
    era = _era(choice)
    if each and each.around:
        return "none"
    name = next((found for place in (each.places if each else ()) if (found := places.PLACES[place].backdrop)), None)
    if name is None:
        name = places.THEME_BACKDROP.get(choice.themes[0] if choice.themes else "wilderness", "hills")
    if name == "snow" and era == "future":
        return name
    cosy = era == "modern" and places.COSY_THEMES.intersection(choice.themes[:1])
    return places.BACKDROP_IN.get("cosy" if cosy else era, {}).get(name, name)


def _backdrops(maps: list[_Map], choice: finder.Choice) -> list[dict]:
    wanted: dict[tuple, tuple[str, list[str]]] = {}
    for each in maps or [None]:
        name = _backdrop_of(each, choice)
        wanted.setdefault(places.BACKDROPS[name], (name, []))[1].extend([each.name] if each else [])
    most = 3 if len(wanted) == 1 else 2
    out: list[dict] = []
    for number, (pieces, (name, on)) in enumerate(wanted.items()):
        first = None
        for piece in pieces[:most if number < 2 else 1]:
            if Path(config.USB_ROOT).exists() and not cast_files.there(piece.pack_id, piece.member):
                continue
            role = f"backdrop-{len(out) + 1}" if out else "backdrop"
            # A ring for every map needs no name of a map.
            more = {"x-use": "backdrop", **(_on(on) if len(wanted) > 1 else {})}
            out.append({
                "name": f"{name.capitalize()} at the horizon", "pack_id": piece.pack_id, "member_path": piece.member,
                "pack_name": f"POLYGON {cast_files.pack_name(piece.pack_id)}", "score": 1.0, "thumb_url": None,
                "kind": "building" if "/SM_Bld" in piece.member else "nature", "texture": piece.texture, "height": piece.height,
                "role": role, "more": more, **({"looks_of": first} if first else {})})
            first = first or role
    return out


# ---------------------------------------------------------------------------
# Background life
# ---------------------------------------------------------------------------


def _living(template: dict, maps: list[_Map], choice: finder.Choice) -> tuple[list[str], bool]:
    """Who could be about, best first, and whether the template says so itself."""
    world = template.get("world") or {}
    own: list[str] = []
    for line in world.get("life") or []:
        own += [animals.name(named.animal) for named in animals.in_text(line) if named.animal][:2]
        own += _named_in(phrase(line), ("character", "vehicle"), finder._WEAK)[:1]
    everything = phrase(" . ".join([finder.setting_of(template), *(each.text for each in maps),
                                    *(str(item.get("name") or "") for item in finder.cast_of(template))]))
    usual = names(places.THEME_LIFE.get(choice.themes[0] if choice.themes else "wilderness", ""))
    grim = {"horror", "zombie"}.intersection(choice.themes[:1])      # nobody nurses anybody in the old hospital
    by_place = [[name for name in names(places.PLACE_LIFE[place]) if not grim or name in animals.BY_NAME]
                for each in maps for place in each.places if place in places.PLACE_LIFE and choice.era != "future"]
    if _DINOSAURS.search(everything):
        usual = names(places.PLACE_LIFE["dinosaur"])
        by_place = []
    if maps and all(each.around for each in maps):
        usual = [name for name in usual if _maps_for(name, maps)]
    if any(place in places.PLACE_LIFE for each in maps if each.around for place in each.places[:1]) and all(each.around for each in maps):
        # The ward has its nurses before it has a passer-by.
        usual, by_place = [name for some in by_place for name in some] + usual, []
    # People first, then an animal of each kind of place, then the rest.
    guesses = usual[:2] + [name for some in by_place for name in some[:1]] + usual[2:] + [name for some in by_place for name in some[1:]]
    own = [name for name in own if name not in places.NOT_LIFE and (
        _WATER.search(everything) or name not in animals.BY_NAME or animals.BY_NAME[name].moves != "swim")]
    if not _WATER.search(everything):
        guesses = [name for name in guesses if name not in animals.BY_NAME or animals.BY_NAME[name].moves != "swim"]
    if cast_people.no_people(template):
        own, guesses = ([name for name in some if name in animals.BY_NAME] for some in (own, guesses))
    if table_game.builds(template):          # no strangers walk about behind those who play in the living room
        guesses = []
    return list(dict.fromkeys(own + guesses)), bool(own)


_UNDER_THE_EARTH = {"cave", "tunnels", "dungeon"}


def _maps_for(name: str, maps: list[_Map]) -> list[str]:
    """The maps somebody of the background life belongs on: no villager in the crypt, no fish in the wood."""
    animal = animals.BY_NAME.get(name)
    vehicle = animal is None and finder._want({"name": name}).kind == "vehicle"
    out = []
    for each in maps:
        at_home = any(name in names(places.PLACE_LIFE.get(place, "")) for place in each.places)
        swims = animal is not None and animal.moves == "swim"
        if each.around == "under water":
            fits = swims
        elif swims or vehicle and each.around:
            fits = at_home
        elif each.around and _UNDER_THE_EARTH.intersection(each.places[:1]):
            fits = at_home or name in names(places.THEME_LIFE["dungeon"])
        else:                            # a room is for people, a dog and a cat
            fits = not each.around or at_home or animal is None or name in ("dog", "stray dog", "sheepdog", "cat", "stray cat", "rat")
        if fits:
            out.append(each.name)
    return out


def _life(template: dict, maps: list[_Map], shelf: finder.Shelf) -> list[dict]:
    who, own = _living(template, maps, shelf.choice)
    count = places.LIFE_COUNT[own]
    out: list[dict] = []
    again: list[dict] = []               # second looks, when there is room
    kinds = 0
    for name in who:
        if kinds >= count:
            break
        said = animals.in_name(name)
        role = finder._role({"role": name})
        on = _maps_for(name, maps)
        if role in shelf.roles or (maps and not on):
            continue
        looks = _animal_looks(said, shelf) if said else _people_looks(name, shelf)
        for number, candidate in enumerate(looks):
            full = f"{role}-{number + 1}" if number else role
            shelf.roles.add(full)
            (again if number else out).append({**candidate, "role": full, "more": {"x-use": "life", **(_on(on) if len(on) < len(maps) else {})},
                                               **({"looks_of": role} if number else {})})
        kinds += bool(looks)
    # Twins among people are seen first.
    again.sort(key=lambda each: bool(each.get("animal")))
    return out + again[:places.LIFE_MODELS - len(out)]


def _animal_looks(said: animals.Named, shelf: finder.Shelf) -> list[dict]:
    if said.animal is None:
        return []
    looks = [each for each in finder._animal_candidates(said.animal)
             if not shelf.used.has(each["pack_id"], each["member_path"], each["look"])]
    if len(looks) < len(said.animal.bodies):
        return []                        # the cast has this animal already
    for each in looks[:2]:
        shelf.used.add(each["pack_id"], each["member_path"], each["look"])
    return looks[:2]


def _people_looks(name: str, shelf: finder.Shelf) -> list[dict]:
    """Different passers-by of a kind, men and women, so that a street is not full of twins. What the
    packs do not have in people comes from the other colours they are painted in."""
    out: list[dict] = []
    best = woman = None
    person = finder._want({"name": name}).kind == "character"
    for _ in range(places.PEOPLE_LOOKS if person else 2 if name in finder._LOOKS else 1):
        found = shelf.one(name, best_score=best, whole=False, woman=woman)
        if found is None:
            break
        score, model, want = found
        facts = cast_files.read_facts(model.pack_id, model.member)
        if want.kind == "character" and not (facts and cast_files.can_move(facts)):
            break                        # somebody who can only stand there is no life
        best = score if best is None else best
        woman = not model.words & data.WOMAN_WORDS if want.kind == "character" else None
        shelf.used.add(model.pack_id, model.member)
        out.append(finder._candidate(score, model, want))
    if out and out[0]["kind"] == "character":
        for each in list(out)[:places.PEOPLE_LOOKS - len(out)]:
            facts = cast_files.read_facts(each["pack_id"], each["member_path"])
            other = cast_colour.other_pictures(each["pack_id"], facts.texture) if facts and facts.texture else []
            if other:
                out.append({**each, "texture": other[len(out) % len(other)]})
    return out


# ---------------------------------------------------------------------------
# Everything together
# ---------------------------------------------------------------------------


def _for_maps(maps: list[_Map], shelf: finder.Shelf) -> list[dict]:
    """Four to six things for every map; what two maps need is found once and names both."""
    era = _era(shelf.choice)
    count = 6 if len(maps) <= 2 else 5 if len(maps) == 3 else 4
    found: dict[str, dict] = {}          # role -> candidate
    for each in maps:
        shared = 0
        wishes = []
        for wish in _wishes(each, era):
            role = finder._role({"role": wish})
            if role in found and shared < 2:
                shared += 1
                for thing in found.values():
                    if role in (thing["role"], thing.get("looks_of")):
                        thing["on"].append(each.name)
            elif role not in shelf.roles:
                wishes.append(wish)
        for thing in shelf.take(wishes, count - shared, shared_role=False):
            found[thing["role"]] = {**thing, "on": [each.name]}
    return [{**{key: value for key, value in thing.items() if key != "on"}, "more": _on(list(dict.fromkeys(thing["on"])))}
            for thing in found.values()]


def around(template: dict, cast: Iterable[dict | None], engine: str, *, count: int | None = None, conn=None) -> World:
    """Everything a game needs besides its cast. `count` = pieces of common scenery, None = by the size of the game."""
    items = finder.cast_of(template)
    rows = [row for row in (template.get("world") or {}).get("maps") or [] if isinstance(row, dict) and row.get("name")]
    setting = finder.setting_of(template)
    if not finder._choose_packs(setting, items).themes:
        setting = ". ".join([setting, *(str(row.get(key) or "") for row in rows for key in ("name", "about"))])
    cast = [each for each in cast if each]
    shelf = finder.Shelf(setting, items, cast, conn)
    looks = {each["role"] for each in cast if each.get("looks_of")}
    shelf.roles |= looks
    maps = _maps(template, shelf.choice.themes)

    life = _life(template, maps, shelf)
    backdrops = _backdrops(maps, shelf.choice)
    # What every map can use is found first; then each map gets what only it has.
    per_map = len(maps) * (6 if len(maps) <= 2 else 5 if len(maps) == 3 else 4)
    if count is None:
        count = min(max(places.MOST_THINGS - per_map - len(life) - len(backdrops) - len(looks), 9), places.FEWEST_THINGS)
    theme = shelf.choice.themes[0] if shelf.choice.themes else "nature"
    # The containers of the port do not belong into the forest.
    wishes = finder._wishes(finder.setting_of(template, maps=len(rows) < 2) or setting, shelf.choice) + names(places.FILL.get(theme, places.FILL["nature"]))
    if maps and all(each.around for each in maps):       # nobody needs pines in a game that never leaves the crypt
        wishes = [thing for each in maps for thing in _wishes(each, _era(shelf.choice))]
        wishes += [thing for each in maps for place in each.places for thing in _things_of(place, _era(shelf.choice))]
    common = shelf.take(wishes, count)
    own = _for_maps(maps, shelf)
    grounds = _grounds(maps, rows, finder._ground_name(setting, shelf.choice), _era(shelf.choice), engine)
    return World(common + own + backdrops + life, grounds)
