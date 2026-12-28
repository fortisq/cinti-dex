"""Finished models of one look: people, trees, houses and things under G:/GameReady.

Every set there is a folder with .glb files that carry their own pictures, and an index.json
that says what each one is, how it looks (realistic, low_poly or any) and under which licence.
`stock` says in a few words what there is, for the talk about the game. `dress` takes the models
the cast finder chose and puts finished ones of the chosen look in their place, so that a realistic
game has no low-poly tree in it. What nobody has made in this look yet is told, never hidden.
"""

from __future__ import annotations

import json
import re
import zlib
from collections import Counter
from functools import lru_cache
from pathlib import Path

import cast_data
import cast_finder
import cast_flat
import cast_languages
import cast_people
import cast_places
import cast_suit
import cast_who
import cast_wish
import cast_world
import config
from cast_words import names, phrase, words

SCHEMA = "cinti-dex.game-ready/1"
KINDS = {"character": "people", "building": "buildings", "vehicle": "vehicles", "nature": "nature", "prop": "things"}
ENOUGH = 20                 # so many realistic models, with people or vehicles and buildings among them, make a game
NOT_THIS_LOOK = "There is no realistic {name} yet: this one comes from the simpler library and looks different from the rest."
OTHER_SIDE = "The realistic {name} comes only in the paint of the other side: this one is from the simpler library, so that nobody mixes them up."
STANDS_IN = "DEX has no realistic {name} for this game; {model} stands in for it."
BY_THE_WAY = 0.9            # what is only spoken of beside the name plays a part, but nobody puts it into a world unasked
MANY = 12                   # models in a set, from here on their common words are those of the set
WIDE = 20.0                 # metres: narrower things make no horizon
_WILD = {"forest", "jungle", "snow", "desert", "beach", "sea", "river", "swamp", "volcano", "mountain", "meadow"}
_NATIONS = {"german", "russian", "british", "english", "american", "french", "italian", "japanese", "chinese", "polish", "roman", "ukrainian"}
_FAR = re.compile(r" (backdrop|background|horizon|skyline|treeline|mountain|cliff|ridge|hill|mesa) ")
# The look itself comes first; what suits every look plays only what the first one has not. For the mix the painted plants were made.
_LOOKS = {"realistic": ("realistic", "any"), "mixed": ("any", "low_poly"), "low_poly": ("low_poly", "any")}


@lru_cache(maxsize=64)
def _set(index: str, changed: float) -> tuple[dict, ...]:
    """The models of one set; a set that cannot be read has none."""
    folder = Path(index).parent
    try:
        sheet = json.loads(Path(index).read_text(encoding="utf-8-sig"))
        rows = sheet["models"] if sheet.get("schema") == SCHEMA else []
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ()
    out = []
    for row in rows if isinstance(rows, list) else []:
        if not _is_whole(row):
            continue
        out.append({**row, "set": folder.name, "title": str(sheet.get("title") or folder.name),
                    "licence": sheet["licence"] if isinstance(sheet.get("licence"), (dict, str)) else {}, "credits": _listed(sheet.get("credits")),
                    "themes": _listed(row.get("themes")), "group": row["group"] if isinstance(row.get("group"), str) else "",
                    "said": phrase(f"{row['name']}, {' '.join(_listed(row.get('words')))}"), "high": float(row["size"][1])})
    # A word that every model of a set has says nothing about one of them: "desert" on a wheelie bin.
    shared = set.intersection(*(set(row["said"].split()) for row in out)) if len(out) >= MANY else set()
    return tuple({**row, "said": f" {' '.join(word for word in row['said'].split() if word not in shared)} "} for row in out)


def _is_whole(row: object) -> bool:
    """Whether a line of a sheet says what is needed; one that does not is as if it were not there."""
    if not isinstance(row, dict) or not all(isinstance(row.get(key), str) and row[key].strip() for key in ("name", "file", "kind", "look")):
        return False
    size = row.get("size")
    return (row["kind"] in KINDS and row["file"].endswith(".glb") and isinstance(size, list) and len(size) == 3
            and all(isinstance(side, (int, float)) and 0 <= side < 1000 for side in size) and size[1] > 0)


def _listed(value: object) -> list[str]:
    """What should be a list of words, whatever somebody wrote into the sheet."""
    return [value] if isinstance(value, str) else [str(each) for each in value if each] if isinstance(value, list) else []


def _key(row: dict) -> tuple[str, str]:
    """Two sets may both have a "tree.glb"."""
    return row["set"], row["file"]


def models(look: str = "") -> list[dict]:
    """Everything that is finished, or only what goes with a look."""
    root, out = Path(config.GAME_READY_ROOT), []
    for index in sorted(root.glob("*/index.json")) if root.is_dir() else []:
        out += _set(str(index), index.stat().st_mtime)
    return [row for row in out if row.get("look") in _LOOKS[look]] if look else out


def stock() -> dict[str, str]:
    """What there is in the realistic look, kind by kind, in words a planner can use; {} when it is not enough for a game."""
    found = models("realistic")
    kinds = Counter(row["kind"] for row in found if row["look"] == "realistic")
    if sum(kinds.values()) < ENOUGH or not kinds["building"] or not (kinds["character"] or kinds["vehicle"]):
        return {}
    out = {}
    found = [row for row in found if not cast_suit.model_of(row).part]          # nobody plans with the wall of a shack
    for kind, name in KINDS.items():
        rows = [row for row in found if row["kind"] == kind and row["look"] == "realistic"] or [row for row in found if row["kind"] == kind]
        called = Counter(re.sub(r"[\s\d]+$", "", str(row.get("group") or row["name"])).strip().lower() for row in rows)
        if rows:
            out[name] = ", ".join(word for word, _ in called.most_common(24))
    return out


def _luck(*parts: object) -> float:
    """The same small number for the same game every time, so that two games do not get the same tree."""
    return zlib.crc32("|".join(map(str, parts)).encode()) / 2 ** 32


class _Wardrobe:
    """The finished models of one look for one game, and what is worn already."""

    def __init__(self, look: str, template: dict, themes: tuple[str, ...], assets: list[dict], items: dict[str, dict]):
        self.rows = [(row, cast_suit.model_of(row)) for row in models(look)]
        self._can: dict[cast_suit.Wish, list] = {}       # what could be such a thing at all: the same question comes for every map
        self.looks, self.themes, self.used, self.groups = _LOOKS[look], themes, set(), set()
        self.called: dict[str, cast_suit.Name] = {}      # role -> the name its first look was found by
        self.game, self.items = str((template.get("idea") or {}).get("name") or ""), items
        self._read_maps(template, assets)
        self.paints: dict[str, str] = {}             # role -> the paint of its side
        self.others: dict[str, set[str]] = {}        # role -> the paints of the other side for the same thing
        self._share_paints(assets)

    # -- the maps ------------------------------------------------------------

    def _read_maps(self, template: dict, assets: list[dict]) -> None:
        setting = cast_finder.setting_of(template, maps=False)
        cast = " . ".join(f"{item.get('name')} {item.get('about')} {item.get('look')}" for item in self.items.values())
        self.time = cast_suit.time_of(f"{setting} . {cast}", self.themes)
        grounds = {name: str(asset["x-ground"]) for asset in assets if asset.get("x-ground") for name in _maps_of(asset) or [""]}
        rows = [row for row in (template.get("world") or {}).get("maps") or [] if isinstance(row, dict) and row.get("name")]
        self.maps = {each.name: each for each in cast_world._maps(template, self.themes)}
        self.climates = {str(row["name"]): cast_suit.climate_of(row, setting, grounds.get(str(row["name"])) or grounds.get("", "")) for row in rows}
        self.climate = cast_suit.climate_of({}, setting, grounds.get("", ""))        # of a game that names no maps

    def place_of(self, asset: dict) -> cast_suit.Place:
        on = [name for name in _maps_of(asset) if name in self.maps] or list(self.maps)
        return cast_suit.Place(tuple(self.climates.get(name, self.climate) for name in on) or (self.climate,), self.themes,
                               frozenset(kind for name in on for kind in self.maps[name].places), self.time)

    # -- the paint of an army ------------------------------------------------

    def _share_paints(self, assets: list[dict]) -> None:
        """Two sides of a war never wear the same paint: whoever is asked for in one gets it, the others take what fits the map."""
        sides = []
        for asset in assets:
            needed = self.items.get(str(asset.get("x-role")))
            if asset.get("type") == "model" and needed and asset.get("x-kind") in ("vehicle", "character"):
                wish = cast_suit.wish_for(asset, needed)
                worn = {_key(row): model.paint for row, model, _ in self._able(wish) if model.paint}
                if worn:
                    sides.append(((not wish.paint, wish.kind == "character"), wish.enemy, str(asset["x-role"]), wish.paint, worn, self.place_of(asset)))
        for _, enemy, role, asked, worn, place in sorted(sides, key=lambda side: side[:3]):
            own = [self.paints[other] for _, foe, other, _, _, _ in sides if foe == enemy and other in self.paints]
            across = {other: self.paints[other] for _, foe, other, _, _, _ in sides if foe != enemy and other in self.paints}
            same = {self.paints[other] for _, foe, other, _, theirs, _ in sides if foe != enemy and other in self.paints and set(theirs) & set(worn)}
            free = [paint for paint in (asked, *own, *cast_suit.first_paints(place.climates)) if paint in worn.values() and paint not in same]
            self.paints[role] = next((paint for paint in free if paint == asked or paint not in across.values()), free[0] if free else "")
        for _, enemy, role, _, worn, _ in sides:
            self.others[role] = {self.paints[other] for _, foe, other, _, theirs, _ in sides if foe != enemy and set(theirs) & set(worn)} - {""}

    # -- choosing ------------------------------------------------------------

    def _able(self, wish: cast_suit.Wish) -> list[tuple[dict, cast_suit.Model, tuple]]:
        asked = wish._replace(high=0.0, look=frozenset())          # neither says what a thing is
        if asked not in self._can:
            self._can[asked] = [(row, model, found) for row, model in self.rows if (found := cast_suit.plays(model, asked))]
        return self._can[asked]

    def best(self, asset: dict, wish: cast_suit.Wish, *, again: bool = True, among: set | None = None) -> tuple[dict, cast_suit.Name] | None:
        found = self._best(asset, wish, again, among)
        if found or not wish.broken or wish.kind != "building" or any(model.broken and model.kind == "building" for _, model in self.rows):
            return found
        return self._best(asset, wish._replace(broken=False), again, among)          # nobody has made a ruin: a whole house, then

    def _best(self, asset: dict, wish: cast_suit.Wish, again: bool, among: set | None) -> tuple[dict, cast_suit.Name] | None:
        """The best model for a role, and the name that led to it. The look that was chosen comes
        first; one that suits every look plays only what nobody else can play."""
        role, place = str(asset.get("x-looks-of") or asset.get("x-role") or ""), self.place_of(asset)
        paint = self.paints.get(role) or next(iter(cast_suit.first_paints(place.climates)))
        for look in self.looks:
            fits = [(found, row) for row, model, can in self._able(wish) if row["look"] == look and (among is None or can[0] < BY_THE_WAY and _key(row) in among)
                    and (found := cast_suit.fits(model, wish, place, self.others.get(role, ()), paint, can))
                    and (again or found[1] == self.called.get(role, found[1]))]          # a further look is the same thing
            if fits:
                free = [(score + self._fresh(row), row["file"], row, name) for (score, name), row in fits if again or _key(row) not in self.used]
                if not free:
                    return None
                _, _, row, name = max(free, key=lambda each: each[:2])
                if role:
                    self.called.setdefault(role, name)
                return self._take(row), name
        return None

    def _fresh(self, row: dict) -> float:
        """What nobody has yet is better, and a wood of several kinds of trees."""
        return 0.2 * _luck(self.game, row["file"]) - 1.3 * (_key(row) in self.used) - 0.3 * (row["kind"] == "nature" and row.get("group") in self.groups)

    def worn_by_the_other_side(self, asset: dict, wish: cast_suit.Wish) -> bool:
        """Whether there is such a model, but only in the paint of the other army."""
        others = self.others.get(str(asset.get("x-role")), ())
        found = [cast_suit.fits(model, wish, self.place_of(asset), found=can) for _, model, can in self._able(wish)] if others else []
        return any(each and not each[1].near for each in found)

    def passer_by(self, asset: dict, wish: cast_suit.Wish) -> dict | None:
        """Somebody in such clothes for a person nobody has made: a robber "in a dark jacket" is a man in a jacket."""
        anybody = wish._replace(names=cast_suit.wish_named("civilian").names)
        found = [(score[0] + self._fresh(row), row["file"], row) for row, model in self.rows
                 if row["look"] == self.looks[0] and row["kind"] == "character" and cast_suit.dressed_like(model, wish)
                 and (score := cast_suit.fits(model, anybody, self.place_of(asset)))]
        return self._take(max(found, key=lambda each: each[:2])[2]) if found else None

    def horizon(self, asset: dict) -> dict | None:
        """Something wide for the ring far away. The host sets nine to forty-four pieces side by side: single trees there are a row of posts."""
        place = self.place_of(asset)
        found = [(here + self._fresh(row), row["file"], row) for row, model in self.rows
                 if row["look"] == self.looks[0] and _key(row) not in self.used and max(row["size"][0], row["size"][2]) >= WIDE
                 and asset.get("x-kind") == row["kind"] and _FAR.search(row["said"]) and (here := cast_suit.belongs(model, place) or 0.0) > 0.0]
        return self._take(max(found, key=lambda each: each[:2])[2]) if found else None

    def of_the_place(self, asset: dict, there: set[str]) -> tuple[dict, str] | None:
        """Something nobody uses yet that stands in such a world, and what it is called. The tables of the cast finder know what belongs
        to a port or a village; whatever else the sets have stays out, or a workbench stands in the street. ``there``: what the map has."""
        on = [self.maps[name] for name in _maps_of(asset) if name in self.maps] or list(self.maps.values())
        era = self.time if self.time in ("past", "future") else "modern"
        wishes = [name for each in on for kind in each.places for name in cast_world._things_of(kind, era)]
        inside = bool(on) and all(each.around for each in on)
        wild = bool(on) and all(each.places and set(each.places) <= _WILD for each in on)         # no market stall in the wood
        if not inside:
            for theme in self.themes[:2] or ("wilderness",):
                more = names(cast_data.THEMES[theme].scenery) + names(cast_places.FILL.get(theme, cast_places.FILL["nature"]))
                wishes += [name for name in more if not wild or cast_suit.wish_named(name).kind == "nature"]
        grim = cast_suit.is_grim(self.themes)
        place = self.place_of(asset)
        belongs = {_key(row) for row, model in self.rows if not model.part and not cast_suit.is_weapon(model) and (grim or not model.broken)
                   and (cast_suit.belongs(model, place) or 0.0) >= (0.0 if model.kind == "nature" else 0.3)}
        house = asset.get("x-kind") == "building"
        bare = {key: value for key, value in asset.items() if key in ("x-map", "x-maps")}
        for name in sorted(dict.fromkeys(wishes), key=lambda name: house and cast_suit.wish_named(name).kind != "building"):
            wish = cast_suit.wish_named(name)
            if cast_suit.thing(wish) in there or cast_suit.kind_of_same(wish, there) and not (grim and cast_suit.DEAD in cast_suit.thing(wish)):
                continue
            if wish.kind in cast_suit.THINGS | {"vehicle"} and (wish.kind != "vehicle" or wish.broken):
                found = self.best(bare, wish, again=False, among=belongs)
                if found:
                    return found[0], name if wish.broken else cast_suit.thing(wish)
        return None

    def _take(self, row: dict) -> dict:
        self.used.add(_key(row))
        self.groups.add(row.get("group"))
        return row


def _called(needed: dict, role: str, asset: dict) -> str:
    """The name inside a sentence: "Your cottage" is a cottage, "Engineer Okoro" and "Little Mia" keep their names."""
    name = re.sub(r"^(?:your|my|our|the|an?) ", "", str(needed.get("name") or role).strip(), flags=re.I)
    if asset.get("x-animal"):                           # "small raccoon, grey fur" is a raccoon
        return str(asset["x-animal"])
    if name.lower() in ("", "you", "me", "yourself"):
        name = re.sub(r"[-_\d]+", " ", role).strip() or "player"
    if asset.get("x-kind") != "character" or asset.get("x-animal"):
        return name.lower()
    first, *rest = name.split()
    if " ".join(rest).islower() or not rest and cast_people.in_name(name):       # "Old beggar" says what somebody is, "Amira" does not
        return name if first.lower() in _NATIONS else name.lower()
    noun, sure = cast_finder._find_noun(phrase(name))
    sure = sure and noun.kind == "character"
    ends = [name.lower().rfind(says.strip()) + len(says.strip()) for says in noun.says if says.strip() in name.lower()] if sure else []
    return name[:max(ends)].lower() + name[max(ends):] if ends else name.lower() if sure else name


def _other_than_asked(needed: dict, asset: dict, wish: cast_suit.Wish, room: _Wardrobe, row: dict, by: cast_suit.Name) -> dict:
    """The note when somebody else plays the part, a tank of today that of 1944, or nothing."""
    if by.old and "stands in" in str(asset.get("x-note") or ""):
        return _stand_in(asset, row)
    of_today = room.themes[:1] == ("world war",) and row["kind"] in ("character", "vehicle") and "world war" not in row["themes"]
    if by.near or of_today or wish.kind == "character" and wish.age == "old" != cast_suit.model_of(row).age:
        return {"x-note": STANDS_IN.format(name=_called(needed, str(asset["x-role"]), asset), model=row["name"])}
    return {}


def _not_found_yet(items: list[dict], assets: list[dict], room: _Wardrobe) -> list[dict]:
    """Things of the game for which the library had nothing, and a finished set has: a milk churn."""
    have, out = {str(asset.get("x-role")) for asset in assets if asset.get("type") == "model"}, []
    for item in items:
        role = cast_finder._role(item)
        own = {word for word in words(str(item.get("name") or "")) if not word.isdigit()} - {"your", "my", "our", "the", "a", "an", "old"}
        if role in have or not own or cast_finder.animal_of(item):
            continue
        rows = [(model.long, row["file"], row) for row, model in room.rows if row["look"] == room.looks[0] and model.kind in cast_suit.THINGS | {"vehicle"}
                and not model.part and own <= model.name and cast_suit.called(row["name"]) in own and cast_suit.belongs(model, room.place_of({})) is not None]
        if rows:
            row = room._take(min(rows, key=lambda each: each[:2])[2])
            entry = cast_finder._entry(f"AST-{role}", row["name"], "model", "", row["file"], "bevy")
            out.append(_wear({**entry, "x-role": role, "x-kind": row["kind"]}, row))
    return out


def fetcher(template: dict, assets: list[dict]):
    """For cast_fetch: a function (names of one thing, its place) that yields the best finished model for each name; none that is only like it."""
    template = cast_languages.in_english(template)
    items = {cast_finder._role(item): item for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict)}
    themes = cast_finder._choose_packs(cast_finder.setting_of(template), list(items.values())).themes
    room = _Wardrobe("realistic", template, tuple(themes), assets, items)
    room.used |= {_key(row) for row, _ in room.rows if any((asset.get("dex") or {}).get("member_path") == row["file"] for asset in assets if asset.get("x-ready"))}

    def look_for(names: list[str], place: str):
        bare = {"x-map": place} if place in room.maps else {}
        for name in names:
            wish = cast_suit.wish_named(name)
            found = room.best(bare, wish, again=False) if wish.names and wish.kind != "character" else None
            if found and not found[1].near:
                yield found[0]
    return look_for


def entry(row: dict, role: str) -> dict:
    """The blueprint entry of a finished model that plays this role."""
    return _wear({**cast_finder._entry(f"AST-{role}", row["name"], "model", "", row["file"], "bevy"), "x-role": role, "x-kind": row["kind"]}, row)


def _maps_of(asset: dict) -> list[str]:
    return list(asset.get("x-maps") or [asset["x-map"]] if asset.get("x-map") else [])


def _wear(asset: dict, row: dict) -> dict:
    """The entry of a role with a finished model in it. Paint, clips and gear of the old one do not fit it."""
    things = row["kind"] in cast_suit.THINGS and asset.get("x-kind") in cast_suit.THINGS
    kept = {key: value for key, value in asset.items()
            if key in ("id", "type", "source", "engine_import", "status", "placeholder", "milestone_id")
            or key in ("x-role", "x-kind", "x-use", "x-map", "x-maps", "x-looks-of", "x-moves", "x-armed", "x-line", "x-asked", "x-size")}
    return {**kept, "name": row["name"], "x-kind": row["kind"] if things else asset.get("x-kind"),
            "dex": {"pack_id": f"{Path(config.GAME_READY_ROOT).as_posix()}/{row['set']}", "member_path": row["file"]},
            "licence_id": licence_of(row)["id"], "x-ready": row["set"],
            "x-height": round(cast_flat.high(tuple(asset["x-size"]), (row["size"][0], row["size"][2], row["size"][1]), row["high"]) if asset.get("x-size") else row["high"], 2),
            "x-animated": bool(row.get("animated"))}


def _stand_in(asset: dict, row: dict) -> dict:
    """The note that something else plays this role, kept for the new model. What it said of the old one's paint and movements is over."""
    old = str(asset.get("name") or asset["x-role"])
    kept = " ".join(part for part in re.split(r"(?<=\.) ", str(asset.get("x-note") or "")) if not part.startswith(old))
    return {"x-note": kept.replace(old, row["name"])} if kept else {}


def licence_of(row: dict) -> dict:
    paper = row["licence"] if isinstance(row["licence"], dict) else {"name": str(row["licence"])}
    name = str(paper.get("name") or paper.get("id") or "Own library")
    return {"id": "LIC-" + re.sub(r"[^a-z0-9]+", "-", str(paper.get("id") or name).lower()).strip("-"), "name": name}


def _role_from(name: str, taken: set[str]) -> str:
    plain = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "thing"
    role, number = plain, 1
    while role in taken:
        number += 1
        role = f"{plain}-{number}"
    taken.add(role)
    return role


def dress(template: dict, assets: list[dict], themes: tuple[str, ...] | list[str] = ()) -> list[dict]:
    """The same roles with finished models of the look the person chose.

    Realistic: every model is swapped. A thing of the world that nobody has made in this look is left out and another
    one that belongs there takes its place; somebody the game needs keeps the simple model and says so. Mixed and low
    poly: only plants are swapped, everything else is that look already. What plays which part: cast_suit.
    """
    look = str((template.get("look") or {}).get("detail") or "low_poly")
    items = {cast_finder._role(item): item for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict)}
    if look == "realistic" and not stock():
        look = "low_poly"                               # not enough for a game yet: the whole game is simple, as the talk says it
        assets = [{**asset, "x-other-look": True} if asset.get("type") == "model" and asset.get("x-role") in items else asset
                  for asset in assets] if items else assets
    if not models(look):
        return assets
    room = _Wardrobe(look, template, tuple(themes), assets, items)
    real = look == "realistic"
    out, dropped, bare = [], [], set()                  # bare: roles that need no clips from the library any more
    worn = {}                                           # role -> what plays it
    simple = set()                                      # roles that keep their simple model: no second look of another make
    for asset in assets:
        if asset.get("type") != "model" or not real and (asset.get("x-kind") != "nature" or asset.get("x-use")):
            out.append(asset)
            continue
        role, first = str(asset["x-role"]), str(asset.get("x-looks-of") or "")
        if asset.get("x-use") == "backdrop":
            row = room.horizon(asset)
            if row:
                out.append(_wear(asset, row))
            elif asset.get("x-kind") == "building":
                out.append(asset)                       # houses in the haze still say "city"; without them it lies in the open country
            continue                                    # no hills and no wood: the host has hills of its own and sets the trees of this game on them
        needed = items.get(role) or items.get(first)
        if needed and asset.get("x-line"):              # "Rosa, Finn and Mara": each of them is somebody of their own
            needed, first = {**needed, **asset["x-line"]}, ""
        wish = cast_suit.wish_for(asset, needed)
        found = None if asset.get("x-animal") or first in simple else room.best(asset, wish, again=not first)
        twin = worn.get(cast_wish.same_as(needed, items.values())) if needed and real else None
        found = twin or found                           # "the same tank as your helper tanks"
        note, small = {}, {}
        if not found and real and needed and wish.age == "child" and wish.kind == "character" and not asset.get("x-animal"):
            wish = wish._replace(age="young")           # nobody has made a child in this look: a young one of a child's size
            found = room.best(asset, wish, again=not first) or room.best(asset, wish._replace(age=""), again=not first)
            small = {"x-height": cast_who.CHILD_HEIGHT, "x-differs": ["age"], "x-seen": "a young one"} if found else {}
        if found:
            note = _other_than_asked(needed, asset, wish, room, *found) if needed else {}
        elif wish.kind == "character" and not asset.get("x-animal") and first not in simple:
            row = room.passer_by(asset, wish) if needed else None
            row = None if row and first and _key(row)[1] in {each.get("dex", {}).get("member_path") for each in out} else row
            found = (row, None) if row else None
            note = {"x-note": STANDS_IN.format(name=_called(needed, role, asset), model=row["name"])} if row and not cast_suit.everyday(wish) else {}
        if found:
            out.append({**_wear(asset, found[0]), **note, **small})
            worn.setdefault(role, found)
            if found[0].get("animated"):
                bare.add(role)
        elif not real:
            out.append(asset)
        elif needed and not first:
            simple.add(role)
            note = (OTHER_SIDE if room.worn_by_the_other_side(asset, wish) else NOT_THIS_LOOK).format(name=_called(needed, role, asset))
            out.append({**asset, "x-note": " ".join(filter(None, (asset.get("x-note"), note))), "x-other-look": True})
        elif not needed:
            dropped.append(asset)
    if real:
        at = max((number + 1 for number, asset in enumerate(out) if asset.get("type") == "model"), default=0)
        out[at:at] = _not_found_yet([item for item in items.values() if item.get("name")], assets, room)
        out = _refill(out, dropped, room)
    return _tidy(out, bare)


def _refill(assets: list[dict], dropped: list[dict], room: _Wardrobe) -> list[dict]:
    """For each thing that is left out something else of this world, on the same map. Life and horizon are not refilled."""
    taken = {str(asset.get("x-role")) for asset in assets}
    for asset in dropped:
        if asset.get("x-use"):
            continue
        on = set(_maps_of(asset))
        there = {cast_suit.thing(cast_suit.wish_named(re.sub(r"[-\d]+", " ", str(each.get("x-looks-of") or each["x-role"])))) for each in assets
                 if each.get("type") == "model" and (not on or not _maps_of(each) or on & set(_maps_of(each)))}
        found = room.of_the_place(asset, there)
        if found:
            role = _role_from(found[1], taken)
            fresh = {key: value for key, value in asset.items() if key != "x-looks-of"}
            assets.append(_wear({**fresh, "id": f"AST-{role}", "x-role": role}, found[0]))
    return assets


def _tidy(assets: list[dict], bare: set[str]) -> list[dict]:
    """Without the paint and the movements that nobody uses any more, models first as before."""
    there = {str(asset.get("x-role")) for asset in assets if asset.get("type") == "model"}
    painted = {asset.get("x-atlas") for asset in assets if asset.get("type") == "model"}

    def in_use(asset: dict) -> bool:
        role = str(asset.get("x-role") or "")
        if asset.get("type") == "animation" and "_" in role:
            owner = role.rsplit("_", 1)[0]
            return owner in there and owner not in bare
        return not (asset.get("type") == "texture" and role == "atlas") or asset["id"] in painted

    return sorted(filter(in_use, assets), key=lambda asset: asset.get("type") != "model")


def credits(assets: list[dict]) -> str:
    """Who made the finished models in a game, one line for each, or "" when there are none."""
    used = {str(asset.get("x-ready")) for asset in assets if asset.get("x-ready")}
    lines = {}
    for row in models():
        if row["set"] in used:
            said = row["credits"] if isinstance(row["credits"], list) else [row["credits"]]
            lines.setdefault(row["set"], f"{row['title']}: {licence_of(row)['name']}" + "".join(f"\n  {line}" for line in said))
    return "\n".join(lines.values())

