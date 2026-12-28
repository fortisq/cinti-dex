"""Choose the sounds of a game: by what each recording is, never by the nearest word.

    sounds_for(template, engine, assets=...) -> blueprint entries of type "audio"
    gaps(template, assets)                   -> sentences: what this game needs and nobody recorded
    credits(assets)                          -> the text of CREDITS.txt

The banks (sound_bank_war, sound_bank_life, sound_bank_small) say which recordings a sound is made of; sound_words
says what the words of a template mean. This module reads the game and joins the two; it opens no
file, asks no AI and costs nothing. What is not on the shelf stays silent and is named in `gaps`.
An entry carries, next to the usual fields:

    x-role    its name in the game: "cannon-1", "cannon-2" are versions of "cannon"
    x-recipe  the name of its recipe in a bank ("burst/heavy"), x-take which version of it
    x-sound   effect, voice, menu, loop, ambience or music
    x-when    the moment the host plays it by itself: step, attack, hit, hurt, fall, death,
              engine, call, weather; empty = only when the game asks for it
    x-who     the roles that make it, separated by spaces; empty = everybody it fits
    x-map     the maps it belongs to, separated by spaces; empty = all of them
    x-also    words the host finds it by when the game uses another name
    x-level   0..1, how loud against the others
    x-wish    the wishes of the plan it answers, in its own words

`trace` follows every wish from the plan to the recording and to the moment it plays, and says what is not as asked ("it is metal,
not wood"): the only judgment on that, for the build, the review and the repair.
"""

from __future__ import annotations

import re
from typing import Iterable

import cast_languages
import sound_bank_life as life
import sound_bank_small as small
import sound_bank_war as war
import sound_data as data
import sound_traits as traits
import sound_words as words
import table_game

LICENCE_ID = "LIC-dex"
RECIPES: dict[str, dict] = {**war.RECIPES, **life.RECIPES, **small.RECIPES}
GAPS: dict[str, str] = {**dict(war.GAPS), **dict(life.GAPS), **dict(small.GAPS), **words.MORE_GAPS}
MOST_NAMES, MOST_TAKES = 60, 6
MENUS = ("click", "confirm", "error", "open", "close", "success", "win", "lose")
# More words for a deed: a game that asks for "tank-shot" means the cannon.
_DEED_WORDS = {"attack": "attack attacks", "hit": "hit hits impact impacts", "hurt": "hurt", "death": "death dies dead killed destroyed",
               "fall": "fall falls", "step": "step steps footstep footsteps walk", "engine": "engine motor drive driving move moving",
               "call": "call calls voice"}
_SHOT_WORDS = "shot shots shoot shoots fire fires firing gun launch"
_SHOTS = ("cannon", "gun", "burst", "heavy-gun", "launch")
_THINGS = (r"\b(?:fuel|water|gas|oil|fish|storage)[ -]tanks?\b|\b(?:tank|anti-?tank|car|truck|train|bus|boat|ship|horse|dragon|monster|robot|"
           r"zombie|ghost|bird|giant|cat|dog|helicopter|air) (?:traps?|parks?|parts?|station|stop|houses?|nests?|eggs?|dens?|statues?|spawn\w*|"
           r"portals?|skulls?|graves?|gates?|towers?|depot|garage|hangars?|wheels?|mines?|vents?)\b")
_NO_ACTOR = (r"\b(?:pads?|box(?:es)?|slicks?|ramps?|gates?|signs?|zones?|lines?|cones?|barriers?|check ?points?|flags?|drops?|crates?|"
             r"finish|goal|areas?|fields?|walls?|fences?) \|")
_SAID_TO_BE = r"^\W*(?:an?|the|his|her|your|their|\w+'s|old|big|huge|heavy|small|fast|light|slow|armou?red|red|blue|green|black|white)\b[^.,;]*"
_HUNTERS = (r"\b(?:hunters?|slayers?|killers?|riders?|tamers?|trainers?|keepers?|drivers?|crew|commanders?|pilots?|captains?|mechanics?|"
            r"engineers?|sellers?|dealers?)\b")
_GHOST_CREW = r"\b(?:zombie|undead|infected|ghost|skeleton) (?:captains?|pilots?|commanders?|crew|engineers?|mechanics?|drivers?)\b"
_OWN_WEAPON = (r"\b(?:armed|fights?|fighting|attacks?|carr(?:y|ies)|wields?|shoots?|fires?|launch(?:es)?|swings?|throws?|casts?|holds?|equipped|"
               r"mounts?|with)\b[^.,;]*")
_A = r"^\W*(?:an?|the|one|another|his|her|your|their|\w+'s|old|big|huge|heavy|small|fast|light|slow|fat|tall|armou?red|undead|infected|rotting|hungry|" \
     r"mutated|living|walking|former|half|evil|wild|strong|weak|dead|red|blue|green|black|white)\b"
_ATTACKS = r"\b(?:attacks?|fights?|shoots?|bites?|hunts?|kills?|chases?|claws?|eats?|sprints?|jumps? at|leaps? at|pounces?|charges?|walks? to(?:wards?)?)\b"
_BEASTLY = r"\b(?:bites?|claws?|devour\w*|eats? (?:you|people|the player|everybody|humans?)|pounces?|(?:jumps?|leaps?) at|teeth|fangs|tentacles?)\b"
_AT_PLAYER = r"\b(?:attacks?|hunts?|chases?|follows?|fights?|kills?|bites?|helps?|at|against|towards?|to|for|near) the (?:player|hero\w*)\b"
_BLOWS_UP = r"\b(?:explodes?|blows? up|explosive|goes up in flames)\b"
_NOT = r"\b(?:no|not|never|without|neither|nor)\b[^.,;]*"
_SMALL_WORDS = frozenset("a an the of to on in at by with from for and or its his her your their made real when while made some more".split())
_OF_ANIMALS = {name for _, names in words.ANIMALS for name in re.sub("[!?]", "", names).split()} | {
    "hoof", "horse", "@animals", "screech", "zombie", "dragon", "goblin", "giant-attack", "beast-breath", "growl", "roar", "insects", "@reload"}
_MONSTROUS = {"giant-growl", "giant-attack", "growl", "roar", "zombie", "dragon", "goblin", "beast-breath", "screech"}
_HEAD = rf"{traits.MOMENT}|{traits.PLACE}|\bconstant\b"
_AND = r",|/|&|;|\band\b"


def _slug(text: object) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")


def _strings(value: object) -> list[str]:
    if isinstance(value, dict):
        return [text for part in value.values() for text in _strings(part)]
    if isinstance(value, list):
        return [text for part in value for text in _strings(part)]
    return [value] if isinstance(value, str) else []


def _plain(value: object) -> str:
    """The text without what the game is said NOT to have."""
    return re.sub(_NOT, " ", " . ".join(_strings(value)).lower().replace("_", " "))


def _told(about: str) -> str:
    """What somebody is said to be: "a slow zombie", but neither "shoots zombies" nor "a hunter who fears zombies"."""
    clauses = [re.sub(r"^\W*(?:one|some|many|a (?:horde|group|pack)) of ", "the ", clause) for clause in re.split(r"[.,;:()]", about)]
    return " , ".join(re.split(r"\b(?:who|that|which|with|without|from|for|against|near|in|of|to|and|on|at|by|like|as)\b", clause)[0]
                      for clause in clauses if re.match(_A, clause))


def _own_weapons(about: str) -> list[str]:
    """"shoots with a rifle", but not "is hit by rifles"; a launcher of flares is no weapon."""
    return re.findall(_OWN_WEAPON, re.sub(r"\b(?:flares?|smoke|countermeasures?|decoys?|chaff)(?: \w+)? launchers?\b", " ", about))


# ---------------------------------------------------------------------------
# The game in short
# ---------------------------------------------------------------------------

class _Game:
    """What the template says, asked once."""

    def __init__(self, template: dict, assets: Iterable[dict]):
        part = lambda key, *names: [(template.get(key) or {}).get(name) for name in names]      # noqa: E731
        self.template = template
        self.models = {_slug(asset.get("x-role")): asset for asset in assets
                       if asset.get("type") == "model" and asset.get("x-role")}
        self.grounds = [asset for asset in assets if asset.get("type") == "texture" and asset.get("x-ground")]
        self.cast = [item for item in part("cast", "items")[0] or [] if isinstance(item, dict)]
        self.kind = _plain([part("idea", "pitch", "one_line", "genre", "name"), part("world", "setting")])
        self.lines = [str(line) for line in part("play", "loop")[0] or []]
        self.lines += [str(row.get("does")) for row in part("play", "controls")[0] or [] if isinstance(row, dict)]
        self.lines += [line for item in part("features", "items")[0] or [] for line in _strings(item)]
        self.lines += [str(line) for line in part("play", "win", "lose") if line]
        named = _plain([[item.get("role"), item.get("name")] for item in self.cast])
        self.everything = re.sub(_THINGS, " ", " . ".join([self.kind, _plain(self.lines), _plain(self.cast)]))
        looks = f"{self.kind} . {_plain([part('look', 'style'), part('sound', 'music')])}"
        hits = {style: len(re.findall(pattern, looks)) for pattern, style in words.STYLES}
        self.styles = {style for style, count in hits.items() if count}
        if "retro" in self.styles:
            self.styles = {"retro"}
        self.style = max(hits, key=hits.get) if self.styles - {"retro"} else "retro" if self.styles else ""
        has = lambda pattern, text=self.everything: bool(re.search(pattern, text))              # noqa: E731
        carried = " . ".join(phrase for item in self.cast for phrase in _own_weapons(_plain([item.get("about"), item.get("behaviour")])))
        self.fight = has(words.FIGHT) or has(words.GUNS, re.sub(_THINGS, " ", f"{named} . {carried}".replace("-", " ")))
        self.race, self.sport = has(words.RACE, self.kind), has(words.SPORT, self.kind)
        self.guns = self.fight and has(words.GUNS)
        self.war = self.guns and has(words.WAR, f"{self.kind} . {_plain(self.cast)}") and not self.styles & {"fantasy", "retro"}
        self.west = has(words.WEST)
        self.old = self.style != "scifi" and (has(words.OLD) or has(words.OLD_KIND, self.kind) and not self.war
                                              or self.style == "fantasy" and "scifi" not in self.styles and not has(words.MODERN_TIMES))
        self.space = has(words.IN_SPACE, self.kind)
        self.empty = has(words.EMPTY_WORLD, self.kind)
        self.zombies = has(r"\b(zombies?|undead|infected|(?:walking|living) dead|outbreak)\b", self.kind)
        heroes = [_plain([item.get("role"), item.get("name"), item.get("about"), item.get("behaviour")]) for item in self.cast]
        first = [text for text in heroes[:1] if has(words.PEOPLE, text)]          # who is not called the player stands first in the cast
        heroes = [text for text in heroes if has(r"\b(player|hero\w*|main character)\b", re.sub(_AT_PLAYER, " ", text))] or first
        self.heroine = any(has(words.WOMEN, f"{text.partition(' . ')[0]} {_told(text)}") for text in heroes)
        self.carries = " . ".join(phrase for text in heroes for phrase in _own_weapons(text)) or carried
        if self.sport or self.race:
            self.styles |= {"sport"}

    def is_(self, kinds: str) -> bool:
        """One of these holds: "sport race", "fantasy", "not war"."""
        if kinds.startswith("not "):
            return not self.is_(kinds[4:])
        return any(getattr(self, kind, False) is True or kind in self.styles for kind in kinds.split())


# ---------------------------------------------------------------------------
# What was chosen
# ---------------------------------------------------------------------------

class _Choice:
    """The sounds chosen so far and what is missing. The important ones come first: there is a most."""

    def __init__(self, game: _Game):
        self.game = game
        self.brought: set[str] = set()            # a robot in a fantasy world sounds like a robot
        self.rows: list[dict] = []
        self.missing: dict[str, list[str]] = {}   # a gap, or a sentence -> the wishes it answers
        self.answers: dict[str, list[str]] = {}   # a wish -> the recipes that answer it, the most important one first
        self.wish, self.asked, self.want = "", "", traits.Wanted()          # what is looked for now, and what its words say about the sound itself

    def fit(self, name: str) -> str | None:
        """The recipe for this kind of game. A magic bow is no bow of a hunter in our time."""
        styles = self.game.styles
        if self.game.old and "retro" not in styles:
            if not (self.game.west and name in ("armour-hit", "ricochet", *words.OLD_GUNS)):      # it had trains and rifles
                name = words.IN_OLD_TIMES.get(name, words.OLD_GUNS.get(name, name))
            if name in words.MODERN - ({"ricochet"} if self.game.west else set()):
                return None                       # no drill on a pirate ship
        elif name == "whoosh" and self.game.style == "fantasy":
            name = "whoosh/plain"
        role = name.partition("/")[0]
        if "retro" in styles:
            if f"{role}/retro" in RECIPES:
                return f"{role}/retro"
            if role in words.BLIPS:
                return "click/retro"              # a small tap is a small beep there
            if RECIPES.get(name, {}).get("kind") not in ("loop", "voice"):
                return None                       # one real door among beeps is a mistake
        elif name == role and f"{role}/{self.game.style}" in RECIPES:
            return f"{role}/{self.game.style}"
        elif name == "win" and "sport" in styles:
            return "win/sport"
        recipe = RECIPES.get(name)
        return name if recipe and recipe.get("style", "") in {"", *styles, *self.brought} else None

    def add(self, name: str, when: str = "", who: str = "", place: str = "", **more) -> bool:
        """Several moments, roles and maps can share one sound. `more`: own (its name in the game), sound."""
        found = self.fit(name)
        if not found:
            return False
        if found == "old-gun":
            self.lacks("old-gun")
        loud = 1.0
        if self.wish:                             # a wooden click is no click of metal: is there one that fits the words better?
            found = traits.nearest(found, self.want, lambda other: self.fit(other) == other)
            loud = traits.level(found, self.asked)
            if found not in self.answers.setdefault(self.wish, []):
                self.answers[self.wish].append(found)
        known = next((row for row in self.rows if row["recipe"] == found), None)
        if known and not when and not more:
            if self.wish:                         # as loud as the loudest wish; what the game has anyway stays as it is
                known["level"] = max(known["level"], loud)
            return True
        if not when and RECIPES[found]["kind"] == "ambience" and found != "battle-far":
            more = {"sound": "loop"}              # a wish such as "waves on the beach": it comes from somewhere
        for row in self.rows:
            if row["recipe"] == found and row["more"] == more and (
                    not when or not row["when"] or when in row["when"] or row["who"] == [who]):
                break
        else:
            if len(self.rows) >= MOST_NAMES:
                return True                       # it exists; there is only no room for it
            row = {"recipe": found, "when": [], "who": [], "map": [], "everywhere": False, "more": more, "level": loud}
            self.rows.append(row)
        if not self.wish:
            row["level"] = 1.0
        for part, value in (("when", when), ("who", who), ("map", place)):
            if value and value not in row[part]:
                row[part].append(value)
        row["everywhere"] |= bool(when) and not place
        return True

    def lacks(self, gap: str, wish: str = "") -> None:
        wishes = self.missing.setdefault(gap, [])
        if wish and wish not in wishes:
            wishes.append(wish)

    def take(self, names: str, when: str = "", who: str = "", wish: str = "") -> bool:
        """The recipes and the gaps of a row of sound_words. True when the game now has a sound for it
        or says why not."""
        done = False
        for name in names.split():
            if name[0] == "~":                    # it plays, and `_differs` says for what it stands
                continue
            if name[0] not in "!?":
                done |= self.add(name, when, who)
            elif name[0] == "!" or not done:
                self.lacks(name[1:], self.wish if wish else "")
                done = True
        return done

    def met(self, when: str) -> bool:
        """The sounds of this moment (engine, step, call) that the cast already brought answer the wish too."""
        found = [row["recipe"] for row in self.rows if when in row["when"]]
        if when == "step":                        # one pair of feet, and not every ground of the game
            runs = bool(re.search(words.RUNS, traits.heard(self.asked)))
            found = [name for name in found if name.startswith("run-") == runs][:1] or found[:1]
        if found and self.wish:
            self.answers.setdefault(self.wish, []).extend(name for name in found if name not in self.answers[self.wish])
        return bool(found)

    def has(self, *names: str) -> bool:
        return any(row["recipe"].partition("/")[0] in names for row in self.rows)


# ---------------------------------------------------------------------------
# Who drives, shoots, growls and falls
# ---------------------------------------------------------------------------

def _whose(role: str, shown: str) -> str:
    """"ships computer | ship's computer | " -> "computer | computer | ": it is a computer and no ship."""
    for owner in re.findall(r"\b([a-z]+)['\u2019]s\b(?= )", shown):
        role = re.sub(rf"\b{owner}(?:s| s)?\b ?", "", role)
        shown = re.sub(rf"\b{owner}['\u2019]s\b ?", "", shown)
    return f"{role} | {shown} | "


def _monster(game: _Game, name: str, about: str, animal: str) -> tuple | None:
    """The sounds of a made-up creature. What it is said to be counts before its name: a runner can be a zombie."""
    told = _told(about)
    people = re.search(words.PEOPLE, told)
    if re.search(r"\bskeletons?\b", f"{name} {told}") and not re.search(r"\b(zombies?|infected)\b", told):
        name, told = "skeleton", "skeleton"       # "an undead skeleton with a sword" has no teeth to bite and no voice
    dead = re.search(r"\b(zombies?|undead|infected|(?:walking|living) dead|ghouls?)\b", told) or game.zombies and re.search(r"\bdead\b", told)
    if dead and not re.search(_HUNTERS, told) and re.search(_ATTACKS, about) or dead and not people and dead[0] != "dead":
        return words.ZOMBIE
    row = next((sounds for pattern, sounds in words.MONSTERS if re.search(pattern, animal or name)), None)
    if row or people:
        return row
    if re.search(r"\bwalkers?\b", name) and re.search(words.WALKING_MACHINE, told):
        return words.MECH
    if game.zombies and re.search(words.ZOMBIE_NAMES, name):
        return words.ZOMBIE
    if re.search(words.CRAWLER_NAMES, name) and re.search(r"\b(aliens?|monsters?|creatures?|horror)\b", game.kind):
        return words.BUG
    if animal or re.search(words.PEOPLE, name) or _is_animal(name):
        return None
    return next((sounds for pattern, sounds in words.MONSTERS if re.search(pattern, told)), None)


def _everybody(game: _Game) -> list[tuple[str, str, str, str, str]]:
    """(role, name, what is told of it, kind, animal) of the cast and of who else lives there. Nothing
    is told of those the template did not ask for, and nobody misses their voice."""
    out = []
    seen = set()
    for item in game.cast:
        role = _slug(item.get("role") or item.get("name"))
        seen.add(role)
        name = _whose(role.replace("-", " "), str(item.get("name") or "").lower())
        about = _plain([item.get("about"), item.get("behaviour"), item.get("look")]) or name
        asset = game.models.get(role) or {}
        out.append((role, name, about, str(asset.get("x-kind") or ""), str(asset.get("x-animal") or "").lower()))
    for role, asset in game.models.items():       # passers-by, animals and cars nobody wrote down
        if asset.get("x-use") == "life" and role not in seen:
            out.append((role, f"{role.replace('-', ' ')} | ", "", str(asset.get("x-kind") or ""),
                        str(asset.get("x-animal") or "").lower()))
    return out


def _cast(choice: _Choice) -> tuple[list[str], list[str]]:
    """The sounds of everybody; returns who walks like people, and who of them can be hurt."""
    game = choice.game
    walkers, fighters = [], []
    for role, name, about, kind, animal in _everybody(game):
        known = kind in ("vehicle", "character")
        if re.search(_NO_ACTOR, name) and kind != "character" or not known and re.search(_THINGS, name):
            continue
        if re.search(r"\b(dead|corpses?|bod(?:y|ies)|remains)\b", name) and re.search(r"\b(lies|lying)\b", about):
            continue
        if re.search(r"\b(skiers?|snow ?boarders?)\b", name):
            choice.add("ski", "engine", role)
            continue
        person = bool(re.search(_HUNTERS, name)) and not re.search(_GHOST_CREW, name)
        engine = words.first(words.ENGINES, name)       # "" = it has none, None = nobody knows
        if engine and kind in ("prop", "building", "nature"):
            engine = None                               # its model stands: a computer of a ship, a sign of a train
        ship = words.first(words.ENGINES, role.rpartition("-")[2])          # an alien cruiser is a cruiser, a tank zombie a zombie
        monster = None if person or ship or kind == "vehicle" else _monster(game, name, about, animal)
        if monster and monster[0] == "robot":
            armed = words.first(words.VEHICLE_SHOTS, " ".join(_own_weapons(about)))
            monster = (monster[0], armed or monster[1], *monster[2:])
        if not monster and (animal or kind != "vehicle" and not person and engine is None and _is_animal(name)):
            _animal(choice, role, name, animal, about)
        elif monster:
            choice.brought |= {RECIPES[sound].get("style", "") for sound in monster if sound in RECIPES}
            for sound, when in zip(monster[:4], ("call", "attack", "hurt", "death")):
                if sound and (game.fight or when == "call"):
                    choice.add(sound, when, role)
            if monster[4] == "ground":
                walkers.append(role)
            elif monster[4]:
                choice.add(monster[4], "step", role)
            if game.fight and monster[0] not in ("ghost", "robot"):
                fighters.append(role)
        elif re.search(r"\btorpedo(?:es)?\b(?! (?:boats?|ships?|tubes?|bombers?))", name):
            choice.lacks("submarine")
            choice.add("explosion", "death", role)
        elif re.search(r"\b(missiles?|rockets?)\b(?! (?:launchers?|vehicles?|trucks?|troops?|soldiers?|turrets?|ships?))", name) and kind != "character":
            choice.add("missile")
            choice.add("rocket-hit", "death", role)
            choice.lacks("missile-flight")
        elif kind == "vehicle" or (not known and not person and engine is not None):
            _vehicle(choice, role, name, about, engine)
        elif (re.search(_BEASTLY, about) or re.search(words.ZOMBIE_NAMES, name) and re.search(_ATTACKS, about)) and not person and not re.search(words.PEOPLE, f"{name} {_told(about)}"):
            choice.lacks(f'What kind of creature "{name.split(" | ")[-2].title()}" is, is not clear from its words; it stays silent.')
        elif kind == "character" or person or re.search(words.PEOPLE, name) or (kind != "prop" and words.first(words.WEAPONS, name)):
            walkers.append(role)
            _person(choice, role, name, about, fighters)
        else:
            choice.take(words.first(words.THINGS, name) or "", "engine", role)
            if re.search(_BLOWS_UP, about) and (game.fight or "scifi" in game.styles):
                choice.add("explosion", "death", role)
    return walkers, fighters


def _is_animal(name: str) -> bool:
    if re.search(words.PEOPLE, name.partition(" |")[0].rpartition(" ")[2]):
        return False                             # a cat woman is a woman, a chicken farmer a farmer
    return bool(words.first(words.ANIMALS, name) or re.search(words.OTHER_ANIMALS, name) or re.search(words.QUIET_ANIMALS, name))


def _animal(choice: _Choice, role: str, name: str, animal: str, about: str) -> None:
    row = words.first(words.ANIMALS, f"{animal} {name}" if animal else name)
    if row:
        choice.take(row if about else row.split("!")[0], "call", role)
    elif about and not re.search(words.QUIET_ANIMALS, f"{animal} {name}"):
        choice.lacks(f"No {animal or name.split(" | ")[-2]} was recorded; it stays silent.")
    if re.search(words.HOOFS, f"{animal} {name}"):
        choice.add("hoof", "step", role)
    if choice.game.fight:
        choice.add("body-hit", "hit", role)


def _vehicle(choice: _Choice, role: str, name: str, about: str, engine) -> None:
    game = choice.game
    if engine is None:                           # "a heavy truck with six wheels", but not "makes karts faster"
        engine = words.first(words.ENGINES, " ".join(re.findall(_SAID_TO_BE, about)))
    old = game.old or game.style == "fantasy"
    if engine == "!big-ship" and game.style != "scifi":
        engine = words.first(words.ENGINES, _told(about)) or engine           # "the player's ship": a fast wooden sloop
    if engine == "!big-ship":
        engine = "spaceship" if game.style == "scifi" else words.first(words.ENGINES, "sailing ship") if old else engine
    if engine == "boat-engine" and old:
        engine = "hull"
    if re.match(r"\W*(?:an? )?(?:old )?(?:wreck\w*|destroyed|burnt|broken|abandoned|parked)\b", about):
        engine = ""                              # "a parked jet" is scenery and no roar
    cart = re.search(r"\b(stage ?coach\w*|carriages?|(?<!golf )carts?|wagons?|chariots?)\b", name)
    rowed = re.search(r"\b(rafts?|canoes?|kayaks?|row(?:ing)? ?boats?|gondolas?|dingh(?:y|ies))\b", name)
    big_wood = cart or rowed or re.search(r"\b(sail\w*|galleons?|pirates?|sloops?|schooners?|long ?ships?|caravels?|wooden)\b", name) or (
        old and game.style != "scifi" and (engine or "").split(" ")[0] in ("sail", "hull"))
    if engine is None:
        choice.lacks(f'Which engine "{name.split(" | ")[-2].title()}" has is not clear from its words; it stays silent.')
    choice.take(engine or "", "engine", role)
    if not game.fight:
        if game.race and not big_wood:
            choice.add("bump", "hit", role)
        return
    if engine == "" and re.search(r"\b(wreck\w*|destroyed|ruined|burnt|broken|abandoned)\b", f"{name} {about}"):
        return
    shot = words.first(words.VEHICLE_SHOTS, name) or words.first(words.VEHICLE_SHOTS, " ".join(_own_weapons(about)))
    choice.take("old-cannon" if shot == "cannon" and big_wood else shot or "", "attack", role)
    small = re.search(r"\b(drones?|quadcopters?|uavs?)\b", name)
    if game.guns or "scifi" in game.styles:
        if not small:                            # nobody recorded a drone that is hit; it goes down with a blast
            choice.add("wood-break" if big_wood else "armour-hit", "hit", role)
        big = re.search(r"\b(ships?|galleons?|frigates?|tankers?|freighters?|submarines?|u-?boats?|battle ?ships?|destroyers?|cruisers?|trains?|mother ?ships?)\b", name)
        car = re.search(r"\b(cars?|jeeps?|trucks?|vans?|bus|buses|pick-?ups?|motor ?(?:bikes?|cycles?)|taxis?)\b", name)
        choice.add("wood-break" if cart or rowed else "grenade" if small else "explosion-big" if big else "explosion/car" if car else "explosion", "death", role)


def _person(choice: _Choice, role: str, name: str, about: str, fighters: list[str]) -> None:
    game = choice.game
    work = words.first(words.WORKERS, name)
    if game.fight:
        fighters.append(role)
        weapon, told = (words.first(words.WEAPONS, text) for text in (name, " ".join(_own_weapons(about))))
        if told and (not weapon or told == "!silenced" or re.search(words.PERHAPS, name)):
            weapon = told
        if not weapon and re.search(r"\b(player|hero\w*|main character|you|knight|adventurer|survivor)\b", f"{name} {about}"):
            weapon = words.first(words.WEAPONS, " ".join(_own_weapons(_plain(game.lines)))) or words.first(words.WEAPONS, game.kind)
        if weapon:
            if "magic" in weapon or "laser" in weapon:
                choice.brought.add(RECIPES[weapon]["style"])
            choice.take(weapon, "attack", role)
        elif work is None and re.search(r"\b(attacks?|fights?|shoots?)\b", about):
            choice.lacks(f'What "{name.split(" | ")[-2].title()}" fights with is not said, so the attack is silent.')
        if re.search(words.WOMEN_AND_CHILDREN, f"{name} {_told(about)}"):
            choice.lacks("pain")
        elif not game.is_("retro"):
            choice.add("hurt", "hurt", role)
            choice.add("death", "death", role)
    choice.take(work or "", "attack", role)


# ---------------------------------------------------------------------------
# Places
# ---------------------------------------------------------------------------

def _maps(game: _Game) -> list[tuple[str, str, str, str, str]]:
    """(slug, name, what is told of it, light and weather, what is over it) of every map; one without a name when
    there are none. Over it is "", "indoors" or "under water": what one hears is where the picture is."""
    import cast_world                            # it reads the maps for the host (DexMap.around)

    world = game.template.get("world") or {}
    maps = [(number, item) for number, item in enumerate(world.get("maps") or [], 1) if isinstance(item, dict) and item.get("name")]
    if not maps:
        text = _plain([world.get("setting"), (game.template.get("idea") or {}).get("pitch")])
        return [("", "", text, text, "")]
    try:
        over = cast_world.surrounds(game.template)
    except Exception:                            # noqa: BLE001 - an odd old template: all its maps are open
        over = {}
    # A map keeps the name the game asks for it by; what it is called in English is under "called".
    # One without a Latin letter is "map-2", in sound.rs as well.
    return [(_slug(item["name"]) or f"map-{number}", str(item.get("called") or item["name"]).lower(), _plain(item.get("about")),
             _plain([item.get("called") or item.get("name"), item.get("about"), item.get("weather"), item.get("light"), item.get("time")]),
             over.get(str(item["name"]), "")) for number, item in maps]


def _surroundings(game: _Game, name: str, about: str, weather: str, over: str = "", ground: str = "") -> str | None:
    """The bed of a map: by its name, by what is told of it, then by the setting. The pitch counts only for a
    map nobody describes: "keep the generator running" is no castle."""
    if over == "under water":
        return "underwater"
    setting = _plain((game.template.get("world") or {}).get("setting"))
    here = f"{name} . {about}"
    inside = over or re.search(words.INDOORS, name.rpartition(" ")[2]) or re.search(r"\b(indoors|inside)\b", about)
    in_space = game.space and not re.search(words.ON_A_PLANET, here)
    texts = [name, about, *([] if about and re.search(words.INDOORS, here) else [setting]), *([] if about else [game.kind])]
    for text in texts:
        row = next((row for row in words.PLACES if re.search(row[0], text)), None)
        if row:
            place = row[2] if row[2] and re.search(words.NIGHT, weather) else row[1]
            if place in words.OPEN_AIR:
                if in_space:
                    return "space"               # a crew deck is no field, a medical bay no beach
                if inside:
                    continue                     # behind walls one hears no wind and no waves
            if game.empty or re.search(words.EMPTY, here):
                empty = words.IN_EMPTY.get(place, place)
                place = f"{empty} !empty-road" if place == "motorway" else empty
            if game.west:
                place = words.IN_WEST.get(place, place)
            if "fantasy" in game.styles or game.old:
                place = words.IN_FANTASY.get(place, place)
            place = words.IN_WAR.get(place, place) if game.war else place
            if inside and place.partition(" ")[0] in words.OPEN_AIR:
                continue                         # an old market hall is no market place
            if ground == "snow" and place in words.SUMMER:
                return "wind-snow"               # no rooster, no blackbird and no cricket in the snow
            return place
    if in_space:
        return "space"
    return "ruins" if game.empty and re.search(words.INDOORS, here) else None      # a quiet cellar, for a dark house nobody lives in


def _ground(game: _Game, slug: str, name: str, about: str, over: str = "") -> str:
    """The step on the ground of this map: by the picture it has, else by its words."""
    named = [asset for asset in game.grounds if slug and slug in map(_slug, [asset.get("x-map"), *(asset.get("x-maps") or [])])]
    usual = [asset for asset in game.grounds if not asset.get("x-map") and not asset.get("x-maps")]
    for asset in named + usual:
        if asset["x-ground"] in words.GROUND_STEPS:
            return words.GROUND_STEPS[asset["x-ground"]]
    if game.sport and re.search(words.PLAYED_ON_GRASS, game.kind):
        return "grass"
    if over == "indoors":                        # "a crypt under the old forest" has no grass in it
        return next((ground for ground in (words.first(words.GROUND_WORDS, text) for text in (name, about))
                     if ground in ("metal", "wood", "water")), "hard")
    setting = _plain((game.template.get("world") or {}).get("setting"))
    if game.west and not re.search(r"\b(snow\w*|saloon|train|desert)\b", name):
        return "dirt"                            # no town of the Wild West had a street of stone
    return next(filter(None, (words.first(words.GROUND_WORDS, text) for text in (name, about, setting, game.kind))), "dirt")


def _places(choice: _Choice, walkers: list[str]) -> None:
    game, maps = choice.game, _maps(choice.game)
    for slug, name, about, weather, over in maps:
        place = slug if len(maps) > 1 else ""
        ground = _ground(game, slug, name, about, over)
        around = _surroundings(game, name, about, weather, over, ground)
        if around is None and name and "retro" not in game.styles:
            own = next((row["name"] for row in game.template["world"]["maps"] if isinstance(row, dict) and row.get("called") == name), name)
            choice.lacks(f'What one hears around "{own}" is not clear from its words; there is only silence.')
        for sound in (around or "").split():
            if sound[0] == "!":
                choice.lacks(sound[1:])
            elif "retro" not in game.styles:
                choice.add(sound, "ambience", place=place, own="ambience", sound="ambience")
        for role in walkers if over != "under water" else ():        # sound.rs plays no steps there either
            if "retro" in game.styles:
                choice.add("step", "step", role)
                continue
            choice.add(f"step-{ground}", "step", role, place)
            choice.add(f"run-{ground}", "step", role, place)
        if over:
            continue                             # neither rain nor wind under a roof and under water
        if re.search(r"\b(rain\w*|drizzl\w*|showers?|downpour|monsoon|storm\w*|thunder\w*)\b(?<!snowstorm)(?<!sandstorm)", weather):
            choice.add("rain", "weather")
        if re.search(r"\b(thunder\w*|lightning|tempest|storm(?:y|s)?)\b", weather):
            choice.add("thunder", "weather")
        if re.search(r"\b(blizzard\w*|snow ?storms?|sand ?storms?|dust ?storms?|howling)\b", weather):
            choice.add("wind-howl", "weather", own="wind")
            choice.lacks("storm-real")
        elif re.search(r"\b(wind\w*|gust\w*|breez\w*|gales?|drifting (?:sand|dust|leaves))\b", weather):
            choice.add("wind", "weather")


# ---------------------------------------------------------------------------
# Wishes, deeds and music
# ---------------------------------------------------------------------------

def _special(choice: _Choice, names: str, wish: str = "") -> bool:
    """A row whose answer depends on this game: "@cannon" is another one on a pirate ship."""
    game = choice.game
    if names == "@rotor":
        return next((choice.add(row["recipe"]) for row in choice.rows if row["recipe"] in ("helicopter", "propeller")), False) or choice.take("!drone-rotor", wish=wish)
    if names == "@cannon":
        return choice.add("old-cannon" if "fantasy" in game.styles or choice.has("old-cannon") else "cannon")
    if names == "@armour":
        return choice.add("shield" if "fantasy" in game.styles or not game.guns else "armour-hit")
    if names == "@axe":
        return choice.add("sword" if game.fight else "chop")
    said, taken = wish.lower(), lambda row: choice.take(row, wish=wish)                      # noqa: E731
    has = lambda pattern, text: bool(re.search(pattern, text))                               # noqa: E731
    if names == "@reload":                       # by the weapon that is named, else by every weapon the player carries
        if game.old and not game.west:
            return taken("!old-reload")
        found = [row for pattern, row in words.RELOADS if has(pattern, said)]
        found = found or [row for pattern, row in words.RELOADS if has(pattern, f"{game.carries} . {_plain(game.lines)}")]
        return any([taken(row) for row in found or ["cannon-reload" if choice.has("cannon") and not choice.has("rifle", "burst") else "reload"]])
    if names == "@siren":                        # the one siren is a police car in a street
        street = has(r"\b(police\w*|cops?|patrol cars?|car chase)\b", game.everything) and not (game.old or game.space or game.war)
        return choice.add("siren") if street and has(r"\b(police|sirens?)\b", said or "siren") else taken("!alarm")
    if names == "@horn":
        if has(r"\b(waves?|rounds?|boss)\b", said):
            return _special(choice, "@wave", wish)
        roads = game.race or has(r"\b(cars?|trucks?|bus|buses|taxis?|traffic|karts?|driv(?:e|es|ing|ers?)|vans?|jeeps?|lorr(?:y|ies)|tractors?)\b", game.everything)
        if game.old or game.space or not roads and wish or has(r"\b(ships?|boats?|fog|wars?|battle|hunt\w*|vikings?|trains?|orcs?|alp\w*|air)\b", said):
            return taken("!horn")
        return choice.add("horn/truck" if has(r"\b(trucks?|lorr(?:y|ies)|bus|buses|coach)\b", said) else "horn")
    if names == "@wave":                         # the horn is from film trailers: not among real weapons
        return False if not game.fight else taken("!wave-signal") if game.guns and not game.styles & {"fantasy", "scifi", "retro"} else choice.add("wave")
    if names == "@breath":
        return taken("breath" if game.heroine else "!breath-man")
    if names == "@body":
        return choice.add("blade-hit" if has(r"\b(swords?|axes?|kni(?:fe|ves)|blades?|spears?|arrows?|cutlass\w*|cut\w*|stab\w*)\b", said) else "body-hit")
    if names == "@hull":
        wooden = game.old or game.style == "fantasy" or has(r"\b(wood\w*|planks?|masts?)\b", said)
        return choice.add("wood-break" if wooden else "armour-hit" if game.guns else "bump")
    if names == "@creak":
        return choice.add("sail") if game.old or game.style == "fantasy" or choice.has("sail") else choice.add("metal-creak")
    if names == "@roar":
        return choice.add("giant-attack" if choice.has("giant-growl") else "dragon" if choice.has("dragon") else "roar")
    if names == "@boost":
        return choice.add("whoosh") if wish or game.race or "scifi" in game.styles else False
    if names == "@engine":
        named = (words.first(words.ENGINES, traits.heard(said)) or "").split(" ")[0]
        if any(row["recipe"] == named and "engine" in row["when"] for row in choice.rows):
            return choice.add(named)
        return choice.met("engine") or "drone-rotor" in choice.missing
    if names == "@steps":
        return _steps_wish(choice, traits.heard(said))
    if names == "@animals":
        if choice.wish and not any("call" in row["when"] and row["recipe"].partition("/")[0] not in _MONSTROUS for row in choice.rows):
            return False                          # the growl of a dragon is no glad animal of the camp
        return choice.met("call")
    return choice.take(names, wish=wish)


def _steps_wish(choice: _Choice, said: str) -> bool:
    """Steps that a wish names: on the ground it says, else on the ground of the maps; in a game where nobody walks they are there too."""
    if "retro" in choice.game.styles:
        return choice.met("step")
    if re.search(words.GIANTS, said):
        return choice.add("step-big")
    want = choice.want.made + choice.want.on + choice.want.around
    ground = next((words.STEP_OF[made] for made in want if made in words.STEP_OF), None) or words.first(words.GROUND_WORDS, said)
    if ground is None and choice.met("step"):
        return True
    ground = ground or words.first(words.GROUND_WORDS, choice.game.kind) or "hard"
    return choice.add(f"{'run' if re.search(words.RUNS, said) else 'step'}-{ground}")


def _animal_wish(text: str) -> str | None:
    """The row of an animal whose voice is wished; one that nobody recorded is a sentence. "Parrot squawk" is no parry."""
    text = re.sub(r"\bfl(?:y|ies)\b(?=\W*\S)", " ", text)               # "Missile fly sound" has no insect in it
    found = re.search(words.OTHER_ANIMALS, text) or re.search(words.QUIET_ANIMALS, text)
    known = words.first(words.ANIMALS, text)
    heard = re.search(rf"\b{words.ANIMAL_VOICE}\b", text) or not re.search(r"\w \w", text.strip())
    if not heard or not (known or found):
        return None
    return known or f"No {re.sub('s$', '', found[0])} was recorded; it stays silent."


def _by_words(choice: _Choice, wish: str) -> str | None:
    """The recipe whose own words hold every word of the wish that says something: before a game says that
    nothing was recorded, it looks. One word alone must be the name of the recipe."""
    asked = [word for word in re.findall(r"[a-z]+", wish.lower()) if word not in FILLER and word not in _SMALL_WORDS]
    forms = [{word, re.sub(r"(?:ing|ed|es|s)$", "", word), re.sub(r"(?:ing|ed)$", "e", word), re.sub(r"s$", "", word)} for word in asked]
    best, points = None, 0
    for name, recipe in RECIPES.items():
        role = set(re.split(r"[-/]", name))
        holds = role | set(re.findall(r"[a-z]+", recipe["words"].lower()))
        if not asked or recipe["kind"] in ("menu", "music") or choice.fit(name) != name or not all(form & holds for form in forms):
            continue
        found = sum(1 + bool(form & role) for form in forms)
        if (len(asked) > 1 or forms[0] & role) and found > points:
            best, points = name, found
    return best


def _row_in(part: str) -> str | None:
    """The row of one sound. Its own words count, and what it is done with ("goes on with a click"); a place alone makes no sound: birds in
    the woods break no wood, a fly at the window no glass. Words that belong together may reach into the place: "boots on gravel"."""
    own, *more = re.split(traits.PLACE, part, maxsplit=1)
    row = words.first(words.WISHES, own)
    if not more:
        return row
    reaches = [names for pattern, names in words.WISHES if (found := re.search(pattern, part)) and found.start() < len(own.rstrip())]
    if row:                                      # "sword on shield": the same sound, said more exactly
        return next((names for names in reaches if set(row.split()) < set(names.split())), row)
    done_with = " ".join(traits.thing(piece) for piece in re.split(r"\bwith\b", part)[1:])
    return words.first(words.WISHES, done_with) or next(iter(reaches), None)


def _rows_in(text: str) -> list[tuple[str, str]]:
    """(the part of a wish, the row of its sound) for everything a wish names. A part that names nothing alone may leave out its thing: in
    "a wooden plank creaking and breaking" the plank breaks."""
    parts, out = _parts(text), []
    for part in parts:
        row = _row_in(part)
        if not row and part is not parts[0] and re.sub(words.SAYS_NOTHING, " ", traits.thing(part)).strip(" ,.;:'\"-"):
            row = _row_in(f"{traits.thing(parts[0])} {part.strip()}")
        if row:
            out.append((part, row))
    return out


def _part_of(text: str, row: str) -> str:
    """The part of a wish this row was found by: in "rocks that break, a lock that clicks open" no lock is made of stone."""
    said = traits.heard(text)
    return next((part for part, found in _rows_in(text) if found == row), next((part for part in re.split(_AND, said) if _row_in(part) == row), said))


def _parts(text: str) -> list[str]:
    """The sounds of one wish, each with its own words; what a row of TOGETHER has read is not read twice."""
    said = traits.heard(text)
    whole = next((found for found in (re.search(pattern, said) for pattern, _ in words.TOGETHER) if found), None)
    return re.split(_AND, f"{said[:whole.start()]} , {said[whole.end():]}" if whole else said)


def _wish_row(text: str) -> tuple[str | None, bool]:
    """(the row of a wish, whether it is the sound itself that was found). "Static burst on drone death": what stands before "on" is
    the sound, the rest says when. A wish that names no sound ("a little signal when a door opens") gets that of its moment, and one
    whose own word nobody knows gets it too, but that is no answer to it. Of several sounds the first one named is the main one."""
    said = traits.heard(text)
    row = words.first(words.TOGETHER, said)
    if row:
        return row, True
    head, *tail = re.split(_HEAD, said, maxsplit=1)
    row, animal = next((row for _, row in _rows_in(text)), None), _animal_wish(head)
    if animal and not (row and set(re.sub("[!?]", "", row).split()) & _OF_ANIMALS):
        row = animal
    elif animal and row in ("growl", "roar") and animal[0] == "!":
        row = f"{row} {animal}"                  # a made-up beast growls, and no wolf was recorded
    row = row or words.first(words.ANIMALS, head) or words.first(words.WISHES, head)
    if row:
        return row, True
    return words.first(words.WISHES, " ".join([*tail, traits.moment(text)])), not re.sub(words.SAYS_NOTHING, " ", head).strip(" ,.;:'\"-")


def _wishes(choice: _Choice, asked: list[str]) -> None:
    """What the template asks for in its list of sounds. `asked`: the same lines as somebody wrote them, in any language."""
    for wish, line in zip(asked, (choice.game.template.get("sound") or {}).get("effects") or []):
        choice.wish, choice.asked, text = str(wish), str(line), str(line).lower()
        row, _ = _wish_row(text)
        if row and row.endswith("."):
            choice.lacks(row, choice.wish)
            continue
        choice.want = traits.wanted(_part_of(text, row) if row else text)
        done = bool(row) and _special(choice, row, choice.asked)
        for part, other in _rows_in(text):                            # "sword clash and shield block"
            if other != row:
                choice.want = traits.wanted(part)
                done |= _special(choice, other, choice.asked)
        if not done:
            choice.want = traits.wanted(text)
            found = _by_words(choice, re.split(_HEAD, traits.unlabelled(text), maxsplit=1)[0])
            done = bool(found) and choice.add(found)
        if not done:
            choice.lacks("nothing", choice.wish)
    choice.wish, choice.asked, choice.want = "", "", traits.Wanted()


def _events(choice: _Choice, fighters: list[str]) -> None:
    """What the host plays by itself when something bursts, breaks or is picked up."""
    game = choice.game
    if game.fight:
        for role in fighters:
            choice.add("blade-hit" if choice.has("sword") and not game.guns else "body-hit", "hit", role)
            choice.add("body-fall", "fall", role)
    if game.war and not game.old:
        choice.add("battle-far")
    if game.guns or re.search(r"\b(explo(?:sions?|sives?|d\w*)|bombs?|grenades?|dynamite)\b", game.everything):
        for name in ("explosion", "explosion-big", "debris", "collapse"):
            choice.add(name)
        if game.guns and choice.has("armour-hit"):
            choice.add("ricochet")
    elif game.fight:
        for name in ("wood-break", "stone-hit"):
            choice.add(name)


def _deeds(choice: _Choice) -> None:
    game = choice.game
    for line in game.lines:
        text = _plain(line)
        for pattern, names in words.DEEDS:
            if not re.search(pattern, text):
                continue
            fitting = " ".join(name for name in names.split() if game.is_(words.ONLY_IN.get(name, "")) or name not in words.ONLY_IN)
            if fitting:
                _special(choice, fitting)
    choice.add("pickup")
    if not game.war and not game.space:          # "the shuttle leaves the station" is neither a ship on water nor a bush
        if re.search(r"\b(water|rivers?|lakes?|sea|ocean|ponds?|beach\w*|swim\w*|boats?|ships?|island)\b", game.everything):
            choice.add("splash")
        if re.search(r"\b(forests?|trees?|gardens?|farms?|jungle|bush(?:es)?|(?:dry|fallen|autumn|green|the) leaves(?! (?:the|a|an|for|with)\b))\b",
                     game.everything):
            choice.add("leaves")
    if "fantasy" in game.styles:
        choice.add("whoosh")


def _music(choice: _Choice) -> None:
    """One piece while playing and one for the menu, or none: wrong music is worse than no music."""
    game = choice.game
    wish = str((game.template.get("sound") or {}).get("music") or "")
    if re.match(r"\W*(?:none|no|without)\b(?! \w+ music)", wish, re.I):
        return None                              # "None, only the battle": that is what the owner wants
    if "retro" in game.styles:
        choice.add("music-level1/retro", own="music-play")
        choice.add("music-level2/retro", own="music-menu")
        return
    if game.war:
        return choice.lacks("music-war", wish)
    texts = [(_plain(wish), words.MUSIC[:-1]), (game.kind, words.MUSIC[:-1]), (_plain(wish), words.MUSIC[-1:])]
    row = next((row for text, rows in texts for row in rows if re.search(row[0], text)), None)
    if row is None or row[1].startswith("!"):
        return choice.lacks(row[1][1:] if row else "music-none", wish)
    play, menu = row[1:]
    if play == "music-battle" and not game.fight:
        play, menu = "music-calm", "music-dream"
    if choice.add(play, own="music-play"):
        choice.add(menu, own="music-menu")
    else:
        choice.lacks("music-none", wish)
    if game.fight and "fantasy" in game.styles and play != "music-battle":
        choice.add("music-battle", own="music-fight")


# ---------------------------------------------------------------------------
# The answers
# ---------------------------------------------------------------------------

def _choose(template: dict, assets: Iterable[dict]) -> _Choice:
    # What was written in German is read in English, whoever asks: planner, coder, report or import.
    choice = _Choice(_Game(cast_languages.in_english(template or {}), list(assets)))
    asked = [str(line) for line in ((template or {}).get("sound") or {}).get("effects") or []]
    for name in MENUS:
        choice.add(name)
    walkers, fighters = _cast(choice)
    _music(choice)
    _places(choice, walkers)
    _wishes(choice, asked)
    _events(choice, fighters)
    _deeds(choice)
    for name in table_game.sounds(template or {}):          # the finished table plays them by itself
        choice.add(name)
    return choice


def _names(rows: list[dict]) -> list[str]:
    """The name of each row in the game: the role, and "burst-heavy" for the second kind of burst."""
    own = [row["more"].get("own") or row["recipe"].partition("/")[0] for row in rows]
    first: dict[str, int] = {}
    for index, name in enumerate(own):           # the plain recipe has the plain name, else the first one
        if name not in first or rows[index]["recipe"] == name:
            first[name] = index
    out = []
    for index, (name, row) in enumerate(zip(own, rows)):
        if first[name] != index:
            role, _, letter = row["recipe"].partition("/")
            name = f"{name}-{role if name == 'ambience' else letter or ' '.join(row['when']) or role}"
        out.append(_slug(name))
    several = sum(name.startswith("ambience") for name in out) > 1
    return [f"ambience-{_slug(row['recipe'])}" if several and name == "ambience" else name for name, row in zip(out, rows)]


def _also(recipe: dict, row: dict) -> str:
    """The words a game may use for it: all words of a name it asks for must be among them."""
    found = [recipe["words"], row["recipe"].replace("/", " "), *row["map"]]
    found += [_DEED_WORDS.get(when, "") for when in row["when"]]
    found += [_SHOT_WORDS] if recipe["class"] in _SHOTS else []
    return " ".join(sorted(set(re.findall(r"[a-z0-9]+", " ".join(found).lower()))))


def entries(name: str, own: str, engine: str = "bevy", *, when: Iterable[str] = (), who: Iterable[str] = (),
            maps: Iterable[str] = (), sound: str = "", also: str = "", level: float = 1.0, wishes: Iterable[str] = ()) -> list[dict]:
    """One recipe as blueprint entries, one for each of its takes."""
    recipe = RECIPES[name]
    out = []
    for take in range(min(len(recipe["takes"]), MOST_TAKES)):
        layer = recipe["takes"][take]["layers"][0]
        full = f"{own}-{take + 1}" if len(recipe["takes"]) > 1 else own
        out.append({
            "id": f"AST-sound-{full}", "name": words.title(name), "type": "audio", "source": "dex",
            "dex": {"pack_id": data.ALLOWED[layer["file"]].path, "member_path": layer["member"]}, "licence_id": LICENCE_ID,
            "engine_import": {
                "scale": 1, "units": "m", "forward": "+z", "up": "+y", "pivot": "base", "collision": "none",
                "lods": 0, "materials": 0, "texture_max": 0, "compression": "vorbis",
                "import_preset": f"{_slug(engine) or 'engine'}-default"},
            "status": "selected", "placeholder": False, "milestone_id": "M-01",
            "x-role": full, "x-recipe": name, "x-take": take, "x-sound": sound or recipe["kind"], "x-when": " ".join(when),
            "x-who": " ".join(who), "x-map": " ".join(maps), "x-also": also, "x-level": level, "x-pack": layer["file"],
            **({"x-wish": list(wishes)} if wishes else {}),
        })
    return out


def sounds_for(template: dict, engine: str, *, assets: Iterable[dict] = ()) -> list[dict]:
    """Every sound of this game as blueprint entries. `assets` are the models already chosen."""
    if _slug(engine) not in ("bevy", ""):
        return []        # the other importers would copy the raw recordings, hundreds of megabytes
    choice = _choose(template, assets)
    rows, out = choice.rows, []
    for name, row in zip(_names(rows), rows):
        out += entries(row["recipe"], name, engine, when=[when for when in row["when"] if when != "ambience"], who=row["who"],
                       maps=[] if row["everywhere"] else row["map"], sound=row["more"].get("sound", ""),
                       also=_also(RECIPES[row["recipe"]], row), level=row["level"],
                       wishes=[wish for wish, recipes in choice.answers.items() if row["recipe"] in recipes])
    return out


def styles_of(template: dict) -> set[str]:
    """Which kinds of designed sounds this game may use: fantasy, scifi, sport, retro."""
    return _Game(cast_languages.in_english(template or {}), ()).styles


# Words that say nothing about what is heard. sound.rs has the same list and the same rule.
FILLER = frozenset("sound sounds effect ui hud the and of my own enemy enemies friendly player rival big small huge large heavy light loud quiet soft "
                   "fast slow near far distant close short long left right new old main first second".split())


def find(sounds: Iterable[dict], name: str) -> str | None:
    """The sound a game means by this name, or None. Every word that says something must fit: a
    "tank-shot" is the cannon, but a "missile-lock" is not the launch of a missile."""
    known: dict[str, tuple[set[str], set[str]]] = {}
    for sound in sounds:
        also, who = str(sound.get("x-also") or ""), str(sound.get("x-who") or "")
        known.setdefault(re.sub(r"-\d+$", "", str(sound.get("x-role"))), (set(also.split()), set(re.split(r"[ -]", who))))
    wanted = re.sub(r"-\d+$", "", _slug(name))
    if wanted in known:
        return wanted
    asked = [word for word in wanted.split("-") if word]
    telling = [word for word in asked if word not in FILLER and not word.isdigit()]
    best, points = None, 0
    for own, (also, who) in known.items():
        parts = set(own.split("-"))
        # Who makes it may be in the name too, but "tank" alone says nothing.
        if any(word in parts | also for word in telling) and all(word in parts | also | who for word in telling):
            found = sum(2 * (word in parts) + (word in also) for word in asked)
            if found > points:
                best, points = own, found
    return best


def by_itself(name: str, when: str = "", who: str = "") -> str:
    """When the host plays this sound without a word from the game: "attack of enemy-tank"; "" = never."""
    if when:
        roles = who.split()
        some = ", ".join(roles[:3]) + (" and others" if len(roles) > 3 else "")
        return ", ".join(when.split()) + (f" of {some}" if some else "")
    return "on its map" if name.startswith("ambience") else words.BY_ITSELF.get(name, "")


def about(asset: dict) -> str:
    """What a sound of a game is for, in a list for whoever plans or writes it: the wish of the plan it answers, else what it is."""
    wishes = asset.get("x-wish") or ()
    said = "; ".join(wish if len(wish) <= 70 else wish[:68].rsplit(" ", 1)[0] + " ..." for wish in list(wishes)[:2]) or str(asset.get("name") or "")
    once = traits.once(str(asset.get("x-recipe") or ""), wishes[0] if len(wishes) == 1 else "")
    return f"{said} ({once})" if once else said


def wished(template: dict, assets: Iterable[dict] = ()) -> dict[str, str]:
    """The wishes of the template that have a sound the game has to ask for: wish -> its name."""
    choice = _choose(template, assets)
    names = {row["recipe"]: name for row, name in zip(choice.rows, _names(choice.rows))
             if not by_itself(name, " ".join(row["when"]))}
    return {wish: names[recipes[0]] for wish, recipes in choice.answers.items() if recipes[0] in names}


def _differs(wish: str, recipe: str) -> str:
    """What is not as this wish wants it, in plain words; "" when nothing is. The wish is in English here."""
    text, own = wish.lower(), traits.TABLE.get(recipe)
    if recipe.endswith("/retro"):
        return ""
    row, sound_itself = _wish_row(text)
    if row and not sound_itself:
        return "nobody recorded what it asks for, and this is the sound of what happens there"
    said = traits.heard(text)
    for part, found in [(said, words.first(words.TOGETHER, said) or ""), *((part, _row_in(part) or "") for part in re.split(_AND, said))]:
        # the part that speaks of this sound
        if any(name == recipe or own and name in traits.TABLE and traits.TABLE[name].groups & own.groups for name in found.split()):
            stands = next((GAPS[name[1:]] for name in found.split() if name[0] == "~"), "")
            return traits.differs(recipe, traits.wanted(part)) or stands[:1].lower() + stands[1:].rstrip(".")
    return traits.differs(recipe, traits.wanted(said))


def _own_words(template: dict) -> dict[str, str]:
    """Each wish for a sound as somebody wrote it -> the same in English."""
    lines = [((text or {}).get("sound") or {}).get("effects") or [] for text in (template, cast_languages.in_english(template or {}))]
    return {str(wish): str(read) for wish, read in zip(*lines)}


def trace(template: dict, assets: Iterable[dict] = ()) -> list[dict]:
    """Every wish for a sound, from the plan to the recording and to the moment it plays: the one judgment on it that everybody uses.

        wish     as it stands in the plan; "read" is the same in English
        sounds   what the game has for it, the most important one first: {"name", "recipe", "made_of", "differs", "when", "level"};
                 "differs" says what is not as asked ("it is metal, not wood"), "when" at which moments the host plays it by itself
        better   what DEX would take today and this game does not have, in the same words; {} when there is nothing better
        gap      why there is none, when nobody recorded it
    """
    assets = list(assets)
    choice, english = _choose(template, assets), _own_words(template)
    today = {row["recipe"]: name for row, name in zip(choice.rows, _names(choice.rows))}
    have: dict[str, dict] = {}
    for asset in assets:
        if asset.get("type") == "audio" and isinstance(asset.get("x-recipe"), str):
            have.setdefault(re.sub(r"-\d+$", "", str(asset.get("x-role"))), asset)
    has = {str(asset["x-recipe"]): name for name, asset in reversed(have.items())}

    def told(wish: str, name: str, recipe: str) -> dict:
        asset = have.get(name) or {}
        when = by_itself(name, str(asset.get("x-when") or ""), str(asset.get("x-who") or ""))
        return {"name": name, "recipe": recipe, "made_of": str((RECIPES.get(recipe) or {}).get("source") or ""), "differs": _differs(english[wish], recipe),
                "when": when, "level": traits.level(recipe, english[wish])}

    out = []
    for wish in english:
        answers = choice.answers.get(wish) or []
        mine = [told(wish, name, str(asset["x-recipe"])) for name, asset in have.items() if wish in (asset.get("x-wish") or ())]
        mine.sort(key=lambda sound: answers.index(sound["recipe"]) if sound["recipe"] in answers else 99)
        # A game from before the wishes were written to its sounds: what it would be given today, as far as it has it.
        mine = mine or [told(wish, has[recipe], recipe) for recipe in answers if recipe in has]
        if not mine and answers and answers[0] in traits.TABLE:               # the click of metal it plays for the wooden one
            mine = [told(wish, name, recipe) for recipe, name in has.items()
                    if recipe in traits.TABLE and traits.TABLE[recipe].groups & traits.TABLE[answers[0]].groups][:1]
        first = next((recipe for recipe in answers if recipe not in {sound["recipe"] for sound in mine}), None)
        better = first is not None and (not mine or mine[0]["differs"] and not _differs(english[wish], first))
        gap = next((GAPS.get(name, name) if name != "nothing" else "nothing on the shelf was recorded for this"
                    for name, wishes in choice.missing.items() if wish in wishes), "")
        out.append({"wish": wish, "read": english[wish], "sounds": mine, "better": told(wish, today.get(first, _slug(first)), first) if better else {}, "gap": gap})
    return out


def gaps(template: dict, assets: Iterable[dict] = ()) -> list[str]:
    """What this game needs or asks for and nobody recorded, one plain sentence each. It stays silent."""
    out = []
    for gap, wishes in _choose(template, assets).missing.items():
        asked = ", ".join(f'"{wish}"' for wish in wishes)
        if gap == "nothing":
            out += [f'"{wish}": nothing on the shelf was recorded for this; it stays silent.' for wish in wishes]
        else:
            out.append(GAPS.get(gap, gap) + (f" The template asks for {asked}." if asked else ""))
    return out


def nearly(template: dict, assets: Iterable[dict] = ()) -> list[str]:
    """What plays and is not quite what the plan asks for, one plain sentence each: no recording fits better."""
    return [f'"{row["wish"]}": the nearest recording is "{sound["name"]}" ({sound["made_of"]}); {sound["differs"]}.'
            for row in trace(template, assets) for sound in (row["sounds"] or [row["better"]] if row["better"] else row["sounds"])[:1] if sound["differs"]]


def unanswered(template: dict, assets: Iterable[dict] = ()) -> set[str]:
    """The wishes of the template that no recording answers, in its own words."""
    choice = _choose(template, assets)
    return {wish for wishes in choice.missing.values() for wish in wishes} - set(choice.answers)


def recordings(asset: dict) -> list[tuple[str, str]]:
    """(pack, file in it) of everything one sound of a game is made from."""
    recipe = RECIPES.get(str(asset.get("x-recipe") or "")) if not isinstance(asset.get("x-recipe"), dict) else asset["x-recipe"]
    if not recipe:
        return [(str(asset.get("x-pack") or ""), str((asset.get("dex") or {}).get("member_path") or ""))]
    layers = recipe["takes"][int(asset.get("x-take") or 0) % len(recipe["takes"])]["layers"]
    return [(layer["file"], layer["member"]) for layer in layers]


def credits(assets: Iterable[dict]) -> str:
    """Who made the sounds and by which licence they are in the game. A sound has several recordings."""
    used: dict[str, dict[str, None]] = {}
    for asset in assets:
        for pack, member in recordings(asset):
            if pack in data.ALLOWED:
                used.setdefault(pack, {})[f"  {asset.get('x-role')}: {member}"] = None
    lines = ["Sounds and music in this game. They were cut, layered and levelled for it.", ""]
    for key in sorted(used):
        pack = data.ALLOWED[key]
        lines += [f"{pack.title}, by {pack.by}", f"Licence: {pack.licence}", *used[key], ""]
    return "\n".join(lines)
