"""Find real catalogue models for the people, machines and places in a game template.

The game template names what is in the game ("tank", "enemy soldier", "command post").
This module turns that list into models DEX really has: it searches the archive member
index in dex.db, prefers one art family (the Synty POLYGON source packs), keeps to the
theme of the game (a modern war never gets a medieval soldier) and returns blueprint
asset entries with a role, a true height, the right colour texture and animation clips.

    find(items)            -> candidates per role, best first (animals come from cast_animals)
    pick(items)            -> one model per role, one matching set, no repeats
    scenery(setting)       -> buildings, cover, trees and props for the world
    to_asset(...)          -> one blueprint assets.selected entry
    assets_for(template)   -> every entry the engine importer needs; places, horizon and
                              background life are chosen in cast_world
    missing(template, ...) -> plain sentences about what DEX has no model of

Finding only reads the database. Picking also opens the chosen packs (read-only) to
check that a model is really there, what texture it uses, how big it is and whether it
has a skeleton the animation clips fit on. Nothing here writes or spends anything.
"""

from __future__ import annotations

import logging
import re
import threading
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Iterable, NamedTuple

import cast_animals as animals
import cast_colour
import cast_data as data
import cast_dye
import cast_flat
import cast_hair
import cast_hands
import cast_languages
import cast_people
import cast_places as places
import cast_seen
import cast_shape
import cast_who
import cast_wish
import config
import database
import flags
import table_game
import template_life
from cast_files import (Facts, can_move, open_pack, pack_name, read_facts, real_height, real_size,
                        same_shape, there)
from cast_words import names as _names, phrase as _phrase, phrases as _phrases
from cast_words import singular as _singular, words as _words

_log = logging.getLogger("dex.cast_finder")

FAMILY = "Synty/POLYGON - "
FAMILY_END = "Synty/POLYGON -!"           # first text after every "Synty/POLYGON - ..."
LICENCE_ID = "LIC-dex"
KINDS = ("character", "vehicle", "building", "prop", "nature")

# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------


class Noun(NamedTuple):
    kind: str
    says: tuple[str, ...]                 # phrases with a space at both ends
    finds: tuple[tuple[str, ...], ...]    # word groups in file names, best first
    stand_ins: int                        # how many of the last groups are only stand-ins


def _load_nouns() -> list[Noun]:
    nouns = []
    for line in data.NOUN_TABLE.strip().splitlines():
        kind, rest = line.split(":", 1)
        says, finds = rest.split("|")
        real, _, stand_ins = finds.partition(";")
        real, stand_ins = _names(real), _names(stand_ins)
        nouns.append(Noun(kind.strip(), _phrases(says),
                          tuple(tuple(_words(group)) for group in real + stand_ins),
                          len(stand_ins)))
    return nouns


NOUNS = _load_nouns()
_PARTS = {_singular(word) for word in data.PART_WORDS}
_NEUTRAL = {_singular(word) for word in data.NEUTRAL_WORDS}
_OTHER = {_singular(word) for word in data.OTHER_WORDS}
_THEME_SAYS = {name: _phrases(theme.says) for name, theme in data.THEMES.items()}
_TELLING_SAYS = {name: _phrases(", ".join(says)) for name, says in data.TELLING.items()}
# Too vague to decide on alone: "sniper squad" is a sniper, "tank unit" a tank.
_WEAK = {f" {word} " for word in ("unit", "squad", "gun", "private", "hero", "boss", "captain",
                                 "leader", "hostile", "raider", "box", "fire", "creature",
                                 "monster", "beast", "commander", "driver")}
_PEOPLE = {" captain ", " leader ", " commander ", " driver "}
# What someone is matters more than what they do: an alien hunter is an alien.
_BEINGS = _phrases("zombie, alien, skeleton, goblin, orc, robot, android, demon, ghost, elf, dwarf, "
                   "werewolf, golem, troll")
# Words a place description uses without meaning an object.
_NOT_SCENERY = {f" {word} " for word in (
    "base", "camp", "cover", "fire", "sign", "box", "supply", "key", "gun", "gold", "shield",
    "home", "keep", "store", "money", "rifle", "sword", "bin", "terminal", "wood", "column",
    "forest", "main base", "building", "main", "stone", "market", "plant", "bed", "table", "ice", "chair",
    "bath", "crop", "plow", "server", "stand", "tower", "hill", "mountain", "wreck", "radio", "mine",
    "communication", "flag", "banner", "trash", "bin", "skyscraper", "volcano", "oak", "lift", "bomber", "rook", "walkway",
    "apple", "sausage", "hot dog", "cheese", "bread", "loaf", "pizza", "cake", "pie", "honey", "honeycomb", "scarf", "bandage", "helmet", "blanket", "mug", "cup",
    "bell", "poster", "letter", "envelope", "planet", "gas giant", "bag", "backpack", "bishop", "big fire", "great fire", "fireplace", "hearth", "maple", "birch", "beech", "linden", "transmitter", "elevator")}
# Said about something that lives; then only a model that can move will do.
_ALIVE = re.compile(r" (creature|animal|beast|predator|pet|bite|crawl|growl|roar|hiss|graze|prey|venom|venomous|fang|claw|"
                    r"swim|breathe|slither|lay egg) ")


class Want(NamedTuple):
    """What one line of the template asks for, in file name words."""
    kind: str | None
    groups: tuple[tuple[str, ...], ...]
    stand_ins: int
    words: frozenset[str]        # words of the name and role
    detail: frozenset[str]       # words of the description and look
    telling: frozenset[str]
    colour: str | None
    enemy: bool
    thing: str = ""              # the plain name of the thing: "rock" for a boulder
    own: int = 0                 # so many of the first groups are only the template's own words, not of the table
    big: bool = False            # it is asked for as something big ...
    small: float = 0.0           # ... or as something small, see cast_people.asked_small
    paint: tuple[str, ...] = ()  # the colours it is asked for, see cast_colour
    woman: bool | None = None    # whether the text says so; None = it does not tell
    who: cast_wish.Person | None = None      # a person: how old, which hair, which clothes, see cast_who
    shape: str = ""              # a thing that is asked for as round, square, oval or long
    said: str = ""               # the owner's own word for it: "postman" for a courier, "baker" for a cook


# Private Miller grinds no corn.
_SURNAME = re.compile(r"^ (private|corporal|sergeant|lieutenant|captain|major|colonel|general|commander|officer|agent|detective|inspector|doctor|dr|mr|mrs|miss) "
                      r"(?:miller|smith|baker|cook|carpenter|mason|tailor|weaver|potter|fisher|gardener|hunter|shepherd|butcher|archer|king|knight|bishop|reed|rock|stone|wood) $")


def _find_noun(text: str, *, first: bool = False) -> tuple[Noun | None, bool]:
    """The thing a phrase is about, and whether that is certain.

    In a name the last noun is the thing ("tank commander", "supply truck"); in a
    sentence the first one is ("a soldier who guards the bridge").
    """
    text = _SURNAME.sub(r" \1 ", text)
    best = None
    for noun in NOUNS:
        for says in noun.says:
            at = text.rfind(says) if not first else text.find(says)
            if at < 0:
                continue
            sure = says not in _WEAK
            place = -at if first else at + len(says)
            key = (sure, noun.kind == "character" and says in _BEINGS, place, len(says))
            if best is None or key > best[0]:
                best = (key, noun, sure)
    if best and not first and best[1].kind != "character":
        # A tank commander is a person, not a tank.
        person = next((noun for noun in NOUNS if noun.kind == "character"
                       and any(says in _PEOPLE and text.endswith(says) for says in noun.says)), None)
        if person:
            return person, True
    return (best[1], best[2]) if best else (None, False)


# "A battery for your torch" is no torch.
# "A steel box as tall as a man" is no man.
_ABOUT_OTHERS = re.compile(r"(?<=\w) (?:for|with|from|near|beside|behind|against|under|to|that|which|as \w+ as|(?:the )?size of|bigger than|taller than|smaller than|larger than) ")
_WHAT_IT_DOES = re.compile(r"\w+s (?:(?:up|down|out|on|off) )?(?:the|a|an|your|you|his|her|all)\b", re.I)     # "Fills up the torch"


def _finer(noun: Noun, text: str) -> Noun | None:
    """The more exact word a description has for the same thing: a "getaway car" that is "a sports car"."""
    found = [(text.find(says), other) for other in NOUNS if other.kind == noun.kind and other is not noun
             for says in other.says if says in text and any(says.endswith(plain) for plain in noun.says)]
    return min(found, key=lambda pair: pair[0])[1] if found else None


def _woman(*texts: str) -> bool | None:
    """Whether the first text that tells is about a woman or a man."""
    for text in texts:
        found = [any(f" {word} " in text for word in words) for words in (data.WOMAN_WORDS, data.MAN_WORDS)]
        if found[0] != found[1]:
            return found[0]
    return None


# "The shop at the gate" is a shop.
_WHERE = re.compile(r" (?:at|by|near|beside|behind|under|on|in front of|next to|opposite) (?:the|a|an|your|my) ")
# "A board of light and dark wood" is no tree.
_OF_WHAT = re.compile(r" (?:made )?(?:of|from|out of) (?:\w+ ){0,4}?(?:wood|stone|metal|iron|steel|glass|gold|cloth|paper|straw|wool|snow|ice|clay|leather)(?= )")
_HEAD_ENDS = re.compile(r"[,;.:(]|\b(?:with|in|on|at|who|that|which|for|from|of|and|as|while|next to|behind|before|beside|near|under|above|over|inside|outside|between|by|to|standing|lying|sitting|carrying|holding|wearing)\b", re.I)


def _head(look: str) -> Noun | None:
    """What a look calls it: the last word before more is said about it. "Small fast blue fighter ship" is a ship, "teacher with a brown skirt" a teacher."""
    plain = _phrase(_HEAD_ENDS.split(look)[0])
    noun, sure = _find_noun(plain)
    return noun if noun and sure and any(plain.endswith(says) for says in noun.says) else None


def _meant(name: str, look: str, about: str, head: str) -> Noun | None:
    """A word that is something else here, see cast_data.MEANS: the board with eight by eight squares."""
    for word, beside, thing in data.MEANS:
        if re.search(rf" (?:{word}) $", name) and re.search(rf" (?:{beside}) ", head if thing == "market stall" else f"{look}{about}"):
            return next(noun for noun in NOUNS if f" {thing} " in noun.says)
    return None


def _look_decides(item: dict, noun: Noun | None) -> Noun | None:
    """What the look says it is, when the name says something quite different: twenty "Fighters" that are small ships, and "Misty Woods", a teacher."""
    look = str(item.get("look") or "")
    head = _head(look)
    if head is None or noun is None or head is noun:
        return None
    if noun.kind == "character" and head.kind in ("vehicle", "building", "prop") and noun.says[0].strip() not in cast_who.NOT_PEOPLE:
        said = _HEAD_ENDS.split(look)[0]
        return None if cast_wish._sex(said) is not None or cast_wish._age(said) or cast_people.in_name(said) else head
    if noun.kind in ("nature", "prop", "building") and head.kind == "character" and re.fullmatch(r"(?!The |An? |Your |My |Old |Der |Die |Das |Dein)[A-Z][a-z'-]+ [A-Z][a-z'-]+", str(item.get("name") or "").strip()):
        return head
    return None


def _want(item: dict) -> Want:
    name, role = _phrase(item.get("name") or ""), _phrase(item.get("role") or "")
    about, look = _phrase(item.get("about") or ""), _OF_WHAT.sub("", _phrase(item.get("look") or ""))
    if (first := _WHERE.split(name)[0] + " ") != name + " " and _find_noun(first)[0]:
        name = first
    if " wreck " in f"{name}{role}" and _SHIPS.search(about):
        name = " shipwreck "             # "Wreck: what is left of an old galleon" is none of a car
    noun = None
    said = "" if _WHAT_IT_DOES.match(str(item.get("about") or "").strip()) else _ABOUT_OTHERS.split(about)[0] + " "
    for text, first in ((name, False), (role, False), (said, True),
                        (_ABOUT_OTHERS.split(look)[0] + " ", True)):
        found, sure = _find_noun(text, first=first)
        if found and sure:
            noun = found
            break
    if noun and noun.says == _PASSER_BY.says and _MONSTER.search(role):
        noun = _find_noun(role)[0]       # "The Hollow Man" in the part of the monster is no man
    plain = _phrase(re.split(r"[:;]", str(item.get("look") or ""))[0]) if _colours_each(item) else look      # "five old cars: a blue one, a black sports car"
    noun = noun and (_finer(noun, plain) or _finer(noun, f" {' '.join(about.split()[:8])} ") or noun)
    named, _ = _find_noun(name)
    if other := _meant(name, look, about, _phrase(_HEAD_ENDS.split(str(item.get("look") or ""))[0])) or _look_decides(item, noun or named):
        noun = other
        named = named if named and other.kind == named.kind else other
    # "The final boss" says nothing about a dragon; in a name "boss" is all there is.
    noun = noun or named or _find_noun(role)[0]
    if noun and noun.says[0].strip() in _VAGUE and not named_by(noun, about):
        # "Frost stone: a big glowing blue crystal" is what its description calls it.
        noun = next((found for found, sure in [_find_noun(said, first=True)] if found and sure and found.kind != "character"), noun)
    if (noun is None or noun.kind in ("prop", "building", "nature") and not other) and cast_people.is_somebody(item, thing=noun is not None):
        # The undertaker is no coffin: somebody, and if nobody knows who, a passer-by.
        found = next((found for text in (role, said, look) for found, _ in [_find_noun(text, first=text is not role)]
                      if found and found.kind == "character"), None)
        noun = found or _PASSER_BY
    if noun and noun.kind == "character" and noun.says[0].strip() in cast_who.EVERYBODY and not named:
        # "Viktor", a neighbour who looks like "a policeman in uniform": the look says who it is.
        plain = _ABOUT_OTHERS.split(look)[0] + " "
        found, sure = _find_noun(plain, first=True)
        noun = found if found and sure and found.kind == "character" else noun
    groups: list[tuple[str, ...]] = []
    if named is None:
        # A word the table does not know ("medusa", "harpoon") may still be a file name.
        own = [word for word in name.split() if not word.isdigit()] or role.split()
        if len(own) > 1:
            groups.append(tuple(own[-2:]))
        groups += [(word,) for word in own[-1:]]
    own_groups = len(groups)
    if noun:
        groups += [group for group in noun.finds if group not in groups]
    both = f"{name}{about}{look}"
    telling = set()
    for word, says in _TELLING_SAYS.items():
        if word == "quadcopter":
            hit = any(phrase in both for phrase in says)
        else:
            # Only when it is said about the thing itself: "small dark drone", not
            # "a tank with a small red light".
            things = "|".join(phrase.strip() for phrase in noun.says) if noun else r"\w+"
            hit = any(phrase in name or phrase in both
                      and re.search(rf"{phrase}(\w+ ){{0,3}}({things}) ", both)
                      for phrase in says)
        if hit:
            telling.add(word)
    enemy = bool(data.ENEMY.search(f"{role}{name}"))
    thing = noun.says[0].strip() if noun else ""
    who = cast_wish.person(item, calling=thing) if noun and noun.kind == "character" and thing not in cast_who.NOT_PEOPLE else None
    alive = "character" if _ALIVE.search(_phrase(f"{about} {item.get('behaviour') or ''}")) else None
    return Want(kind=noun.kind if noun else alive, groups=tuple(groups),
                stand_ins=noun.stand_ins if noun else 0,
                words=frozenset(name.split() + role.split()),
                detail=frozenset(_MADE_OF.get(word, word) for word in about.split() + look.split()),
                telling=frozenset(telling),
                colour=_colour(look) or _colour(name) or _colour(about), enemy=enemy,
                thing=thing, woman=_woman(f"{name}{role}", look, about), own=own_groups, who=who,
                shape=cast_wish.shape(str(item.get("name") or ""), str(item.get("look") or ""), str(item.get("about") or "")) if thing in cast_wish.SHAPED else "",
                big=cast_people.asked_big(name, about) and not (noun and noun.says[0].strip() in _POCKET), small=cast_people.asked_small(name, about, look),
                said=next((max((says for says in noun.says if says in text), key=len).strip() for text in (name, role, look, about) if any(says in text for says in noun.says)), "") if noun else "",
                paint=() if who else tuple(_colours_each(item)[:1]) or cast_colour.asked(item) or (_WOOD if thing in _LOW and {"wooden", "wood", "oak"} & set(look.split()) else ()))


_SHIPS = re.compile(r" (?:ship|boat|galleon|vessel|freighter|steamer|sea|sank|sunken|sunk) ")
# "A big old key" still fits into a pocket.
_POCKET = {"key", "coin", "cup", "book", "phone", "candle", "flower", "bottle", "food", "medkit", "battery"}
# Words for a material more than for a thing.
_VAGUE = {"rock"}
_MONSTER = re.compile(r" (?:monster|beast|creature|demon|ghost|zombie) ")
# Somebody of whom only the name is known.
_PASSER_BY = next(noun._replace(stand_ins=len(noun.finds)) for noun in NOUNS if " civilian " in noun.says)


def named_by(noun: Noun, text: str) -> bool:
    """Whether a text calls the thing by one of the words of this noun."""
    return any(says in text for says in noun.says)


_MADE_OF = {"wooden": "wood", "metallic": "metal", "stony": "stone", "rocky": "rock"}     # as file names say it


def _colour(text: str) -> str | None:
    """The first colour a description names ("matt grey", "sand-brown with a red mark")."""
    found = [(text.find(f" {word} "), colour) for colour, words in data.COLOUR_WORDS.items()
             for word in words if f" {word} " in text]
    return min(found)[1] if found else None


def _looks_like(look: str) -> animals.Named | None:
    """The animal somebody is described as: "Long thin dark green fish with teeth", but not "a man with a fish"."""
    first = " ".join(_words(look)[:7])
    found = animals.in_text(first)
    before = first.partition(found[0].word)[0] if found else ""
    return found[0] if found and not re.search(r"\b(?:with|like|and|on|in|of|for|as)\b", before) and not _find_noun(f" {before} ")[0] else None


_ANTLERS = re.compile(r"\bantlers?\b|\bgeweih\b|\bstag\b", re.I)


def animal_of(item: dict) -> animals.Named | None:
    """The animal a line of the template is about; its `animal` is None when DEX has no living one."""
    said = _animal_of(item)
    if said and said.animal and animals.name(said.animal) == "deer" and _ANTLERS.search(f"{item.get('look') or ''} {item.get('about') or ''} {item.get('english') or ''}"):
        return animals.Named(said.word, animals.BY_NAME["stag"])         # a deer with big antlers is no doe
    return said


def _animal_of(item: dict) -> animals.Named | None:
    name, role = str(item.get("name") or ""), str(item.get("role") or "")
    about = f"{item.get('about') or ''} {item.get('look') or ''}"
    said = animals.in_name(name)
    if said and item.get("x-called"):                        # one of a list: "bears, foxes, rabbits and other animals"
        return said
    if said:
        others = [_find_noun(_phrase(role))] if not animals.in_name(role) else []
        if set(said.word.split()) & animals.NICKNAMES:       # "Tiger": the enemy's heavy tank
            words = " ".join(_words(about)[:8])
            others.append(_find_noun(f" {words} ", first=True) if not animals.in_text(words) else (None, False))
        return None if set(said.word.split()) & animals.NICKNAMES and any(
            noun and sure and noun.kind in ("vehicle", "character") for noun, sure in others) else said
    noun = _find_noun(_phrase(name))[0]
    if noun:
        # "Spotted hunter", who looks like "a broad brown fish": the hunter of the reef is a fish.
        return _looks_like(str(item.get("look") or "")) if noun.kind == "character" else None
    said = animals.in_name(role)
    if said or _find_noun(_phrase(role))[0]:
        return said
    # "Shadow", "A loyal wolf that follows you".
    first = " ".join(_words(about)[:6])
    found = animals.in_text(first)
    if found and re.search(r"\b(?:poster|picture|painting|photo|statue|sign|drawing|toy|mask|costume|flag|book|bild|plakat|foto|schild|statue|maske)\b", first.partition(found[0].word)[0]):
        return None                                  # a poster with a cat on it is no cat
    return found[0] if found and animals.in_name(first.partition(found[0].word)[0] + found[0].word) else None


_FUR = {"bears", "foxes", "rabbits", "deer", "dogs", "horses", "cattle", "goats", "boars", "pigs"}
_LIGHT_FUR = re.compile(r"\b(?:(?:light|lighter|pale|paler|bright|brighter) (?:\w+ )?(?:fur|coat)|light gr[ae]y)\b", re.I)


def _coat(item: dict) -> tuple[str, ...]:
    """The colours of an animal, and what else tells one look of it from another: "a dark cat", "a dog with floppy ears"."""
    look = _phrase(f"{item.get('look') or ''} {item.get('english') or ''}")
    paint = cast_colour.asked(item)
    if re.search(r" light (?!gr[ae]y|brown)", look) and " dark " in look:               # a light one for the one side, a dark one for the other
        return "light", "dark"
    if set(paint) <= {"grey"} and _LIGHT_FUR.search(look):                # "like you, but with clearly lighter fur"
        return ("white",)
    return (*paint, *(("black",) if not paint and " dark " in look else ()), *(("floppy",) if " floppy " in look or " lop " in look else ()))


def _animal_candidates(animal: animals.Animal, paint: tuple[str, ...] = ()) -> list[dict]:
    """One candidate per look of this animal; none when its pack is not on the drive. `paint`: "white
    sheep" are white, when there is a look that says so."""
    source = animals.SOURCES[animal.source]
    if Path(config.USB_ROOT).exists() and not there(source.pack, source.member):
        return []
    name = animals.name(animal)
    snow = paint[:1] == ("white",) and animal.source in _FUR and not any("white" in animals.coat(body) for body in animal.bodies)      # a white wolf: the grey one, painted
    wing = ((cast_dye.THING, paint[0]),) if paint and source.flap and len(animal.bodies) == 1 and source.texture else ()        # an orange butterfly: the blue one, painted
    wing = cast_dye.can(source.pack, source.member, source.texture, wing)
    return [{
        "name": name.capitalize() + (f" {look + 1}" if look else ""), "pack_id": source.pack, "member_path": source.member,
        "pack_name": Path(source.pack).parent.name if source.pack.startswith("Synty/") else "Quaternius",
        "kind": "character", "score": round(1.5 - 0.1 * look, 3), "thumb_url": None, "animal": name, "look": look,
        **({"white": True} if snow else {}), **({"dye": wing} if wing else {}),
    } for look in ([next((look for look, body in enumerate(animal.bodies) if "black" not in animals.coat(body)), 0)] if snow else animals.looks_in(animal, paint))]


# ---------------------------------------------------------------------------
# Catalogue: the whole models in the POLYGON source packs, read one pack at a time
# ---------------------------------------------------------------------------


class Model(NamedTuple):
    pack_id: str
    member: str
    pack: str
    stem: str
    kind: str
    words: frozenset[str]
    number: int
    rank: int                    # 0 is the best file of several with the same name


_PREFIX = re.compile(
    r"(?:(SK|SM|S|PF)_)?(Chr|Char|Characters?|Zombie|Veh|Bld|Buildings?|Env|Tree|Rock|Plant|"
    r"Terrain|Swamp|Props?|Item|Wep|Tool|Generic|Gen|Mech|Ship)_(?=.)", re.IGNORECASE)
_KIND_OF = {
    "chr": "character", "char": "character", "character": "character", "characters": "character",
    "zombie": "character", "veh": "vehicle", "mech": "vehicle", "ship": "vehicle",
    "bld": "building", "building": "building", "buildings": "building", "env": "nature",
    "tree": "nature", "rock": "nature", "plant": "nature", "terrain": "nature", "swamp": "nature",
}
# These tags are part of the name: SM_Tree_Pine_01, SK_Zombie_Biker_01.
_NAMING_TAGS = {"tree", "rock", "plant", "zombie", "mech", "ship"}


_SCIFI = re.compile(r"sci_?fi", re.IGNORECASE)      # a crate from the future in a pack of meadows


def _parse_model(pack_id: str, member: str) -> Model | None:
    pack = pack_name(pack_id)
    path, _, base = member.rpartition("/")
    stem = base.rsplit(".", 1)[0]
    key = f"{pack}|{stem}"
    prefix = _PREFIX.match(stem)
    if (prefix is None or key in data.SKIP_MODELS or key in flags.NEVER or "collision" in path.lower()
            or data.SKIP_STEM.search(stem) or (_SCIFI.search(stem) and not pack.startswith(("Sci-Fi", "Mech")))):
        return None
    rig, tag, rest = (prefix.group(1) or "").upper(), prefix.group(2).lower(), stem[prefix.end():]
    kind = _KIND_OF.get(tag, "prop")
    tokens = _words(rest if tag not in _NAMING_TAGS else f"{tag}_{rest}")
    words = frozenset(word for word in tokens if not word.isdigit())
    words |= frozenset(data.MODEL_NOTES.get(key, "").split())
    if not words:
        return None
    if kind == "character":
        # SM_Chr_ files have no skeleton; the Unreal copies have fewer finger bones.
        rank = 2 if rig == "SM" else 1 if "unreal" in path.lower() else 0
    else:
        rank = 1 if rig == "SK" else 0
    numbers = [int(word) for word in tokens if word.isdigit()]
    return Model(pack_id, member, pack, stem, kind, words, numbers[-1] if numbers else 1, rank)


class Catalogue:
    def __init__(self, conn=None):
        self._conn = conn
        self._words: dict[str, dict[str, list[Model]]] = {}
        self._people: tuple | None = None
        self._archives: dict[str, list[str]] = {}
        for (archive,) in self._rows(
                "SELECT DISTINCT archive_rel FROM archive_members WHERE archive_rel >= ? "
                "AND archive_rel < ? AND archive_kind = 'zip'", (FAMILY, FAMILY_END)):
            pack, name = pack_name(archive), archive.rsplit("/", 1)[-1]
            # The engine project zips repeat the same models in other formats.
            if "source" in name.lower() and pack not in data.SKIP_PACKS:
                self._archives.setdefault(pack, []).append(archive)
        self._single = [model for model in _SINGLE if self._rows(
            "SELECT 1 FROM archive_members WHERE archive_rel = ? AND member_name = ?", (model.pack_id, model.member))]

    def _rows(self, sql: str, values: tuple) -> list[tuple]:
        conn = self._conn or database.get_conn()
        try:
            return [tuple(row) for row in conn.execute(sql, values)]
        finally:
            if conn is not self._conn:
                conn.close()

    def named(self, pack: str, word: str) -> list[Model]:
        """The models of one pack with this word in their file name."""
        if pack not in self._words:
            by_word: dict[str, list[Model]] = {}
            for model in _distinct(
                    (archive, member) for archive in self._archives.get(pack, ())
                    for (member,) in self._rows(
                        "SELECT member_name FROM archive_members WHERE archive_rel = ? "
                        "AND member_ext = '.fbx' ORDER BY member_name", (archive,))):
                for each in model.words:
                    by_word.setdefault(each, []).append(model)
            self._words[pack] = by_word
        return self._words[pack].get(word, [])

    def people(self) -> list[tuple[Model, cast_wish.Person]]:
        """Everybody of whom somebody has seen how they look, see cast_seen."""
        sheet = cast_seen.sheet()
        if self._people is None or self._people[0] is not sheet:
            known: dict[str, set[str]] = {}
            for name in sheet["people"]:
                pack, _, stem = name.partition("|")
                known.setdefault(pack, set()).add(stem)
            models = [model for pack, stems in known.items() for model in _distinct(
                (archive, member) for archive in self._archives.get(pack, ())
                for (member,) in self._rows("SELECT member_name FROM archive_members WHERE archive_rel = ? AND member_ext = '.fbx'", (archive,))
                if member.rsplit("/", 1)[-1].rsplit(".", 1)[0] in stems)]
            self._people = (sheet, [(model, seen) for model in models if model.kind == "character" and (seen := cast_seen.person(model.pack, model.stem))])
        return self._people[1]

    def anywhere(self, words: Iterable[str]) -> list[Model]:
        """The models of all packs with one of these words in their file name."""
        words = list(words)
        found = {(model.pack_id, model.member): model for pack in self._archives for word in words
                 for model in self.named(pack, word)}
        return list(found.values()) + [model for model in self._single if model.words.intersection(words)]


def _distinct(files: Iterable[tuple[str, str]]) -> list[Model]:
    """Parsed models; of several files of the same thing only the best one."""
    best: dict[tuple, Model] = {}
    for archive, member in files:
        model = _parse_model(archive, member)
        if model is not None:
            key = (model.pack, model.kind, model.words, model.number)
            if key not in best or model.rank < best[key].rank:
                best[key] = model
    return list(best.values())


# The few models worth having out of a pack that is no part of the family.
_SINGLE = [Model(pack, member, pack_name(pack), member.rsplit("/", 1)[-1].rsplit(".", 1)[0], "prop", frozenset(_words(says)), 1, 0)
           for (pack, member), (says, _) in data.SINGLE_MODELS.items()]
_shared: tuple[tuple, Catalogue] | None = None
_shared_lock = threading.Lock()


def _catalogue(conn=None) -> Catalogue:
    """The catalogue; without a connection it is kept until the member index is rebuilt."""
    global _shared
    if conn is not None:
        return Catalogue(conn)
    opened = database.get_conn()
    try:
        newest = opened.execute("SELECT MAX(id) FROM archive_members").fetchone()[0]
    finally:
        opened.close()
    key = (str(database.DB_PATH), newest)
    with _shared_lock:
        if _shared is None or _shared[0] != key:
            _shared = (key, Catalogue())
        return _shared[1]


# ---------------------------------------------------------------------------
# Theme and pack choice
# ---------------------------------------------------------------------------


class Choice(NamedTuple):
    themes: tuple[str, ...]          # best first, may be empty
    era: str | None
    weights: dict[str, float]        # pack -> how well it suits the game, best first


def _pack_eras() -> dict[str, set[str]]:
    eras: dict[str, set[str]] = {}
    for theme in data.THEMES.values():
        for pack in _names(theme.packs):
            eras.setdefault(pack, set()).add(theme.era)
    return eras


_ERAS = _pack_eras()
_WEAK_PAST, _MODERN_SIGNS = set(_phrases(data.WEAK_PAST)), _phrases(data.MODERN_SIGNS)
_COMPANY = {name: (_phrases(says), _names(packs)) for name, (says, packs) in data.COMPANY.items()}


def _company(text: str) -> dict[str, float]:
    """The packs whose people and furniture live like those of the game: a family kitchen, a casino, a road."""
    told = {name: sum(says in text for says in phrases) for name, (phrases, _) in _COMPANY.items()}
    most, out = max(told.values()), {}
    for name, count in told.items():
        for index, pack in enumerate(_COMPANY[name][1]) if count else ():
            out[pack] = max(out.get(pack, 0.0), count / most * (1.0 - 0.08 * index))
    return out


def _choose_packs(setting: str, items: Iterable[dict] = ()) -> Choice:
    text = _phrase(" . ".join([setting, *(
        str(item.get(key) or "") for item in items for key in ("name", "role", "about", "look"))]))
    hits = {name: sum(1 for says in phrases if says in text)
            for name, phrases in _THEME_SAYS.items()}
    signs = any(says in text for says in _MODERN_SIGNS)
    if signs:                # a village with a policeman is none of the Middle Ages
        hits = {name: 0 if data.THEMES[name].era == "past" and _WEAK_PAST.issuperset(says for says in _THEME_SAYS[name] if says in text) else count
                for name, count in hits.items()}
    top = max(hits.values(), default=0)
    company = _company(text)
    if not top:
        return Choice((), "modern" if signs or company else None, dict(sorted(company.items(), key=lambda kv: -kv[1])))
    # With as many words for one as for the other, the word that comes again and again decides.
    often = {name: sum(text.count(says) for says in _THEME_SAYS[name]) for name in hits}
    order = sorted((name for name in data.THEMES if hits[name]), key=lambda name: (-hits[name], -often[name]))
    era = data.THEMES[order[0]].era
    if era == "any":        # "a forest": let another theme, if there is one, set the time
        era = next((data.THEMES[name].era for name in order if data.THEMES[name].era != "any"), "any")
    chosen = [name for name in order
              if hits[name] >= top * 0.5 and data.THEMES[name].era in (era, "any")][:3]
    weights: dict[str, float] = {}
    for name in chosen:
        for index, pack in enumerate(_names(data.THEMES[name].packs)):
            value = hits[name] / top * max(1.0 - 0.06 * index, 0.45)
            weights[pack] = max(weights.get(pack, 0.0), value)
    if era == "any" and signs:
        era = "modern"
    if era in ("modern", "childhood"):
        for pack, value in company.items():
            weights[pack] = max(weights.get(pack, 0.0), 0.7 * value)
    return Choice(tuple(chosen), era, dict(sorted(weights.items(), key=lambda kv: -kv[1])))


def _fits(choice: Choice, pack: str, *, grim: bool = False, timeless: bool = False) -> bool:
    """Whether a pack outside the theme may help out: only one of the same time (a crystal is
    `timeless`), and unless `grim` none of a broken world in a friendly one."""
    eras = _ERAS.get(pack, set())
    if pack in places.GRIM_PACKS and not grim and not places.GRIM_THEMES.intersection(choice.themes):
        return False
    return pack not in choice.weights and (
        timeless or choice.era in (None, "any") or choice.era in eras or "any" in eras)


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------


def _matched(model: Model, want: Want) -> tuple[int, tuple[str, ...]] | None:
    """The first word group of the wish that is in the model's name."""
    return next(((index, group) for index, group in enumerate(want.groups) if model.words.issuperset(group)), None)


def _stands_in(model: Model, want: Want) -> bool:
    """Whether it only plays the part, because nobody has the real thing."""
    matched = _matched(model, want)
    return matched is not None and matched[0] >= len(want.groups) - want.stand_ins


_CARDS_WITH_A_NAME = {"joker", "jack", "queen", "king"}


def _score(model: Model, want: Want, weight: float, family: str | None) -> float | None:
    if want.kind and model.kind not in data.KIND_ALSO[want.kind]:
        return None
    if not want.kind and model.kind == "character" and not want.detail & {"hair", "beard", "clothes", "jacket", "shirt", "trousers", "dress", "coat", "uniform"} and cast_seen.person(model.pack, model.stem):
        return None                      # nobody knows what it is, but it is nobody: Princess Bell is no bell
    matched = _matched(model, want)
    if matched is None:
        return None
    index, group = matched
    if want.kind == "vehicle" and model.kind != "vehicle" and data.STRICT_WORDS.intersection(group):
        return None
    score = max(1.0 - 0.05 * index, 0.8)
    if index >= len(want.groups) - want.stand_ins:
        score -= 0.45
    extra = model.words.difference(group)
    if data.ONLY_ALONE.issuperset(group) and any(not word.isdigit() for word in extra - _NEUTRAL - data.BROKEN_WORDS):
        return None
    if model.kind == "character" and data.MONSTER_WORDS.intersection(extra).difference(want.words, want.detail):
        return None                      # who asks for a knight gets no undead one, who asks for a guest no child
    if index < want.own and {word for word in extra if not word.isdigit()}.difference(
            want.words, want.detail, _NEUTRAL, data.WHOLE_WORDS):
        return None                      # a word nobody taught DEX: a "tree shard" is not the shard of the story
    if want.kind in (None, "character") and _LIFELESS.intersection(extra).difference(want.words):
        return None                      # a cow skull is no cow
    broken_wanted = "destroyed" in want.telling or data.BROKEN_WORDS.intersection(want.groups[0])
    unwanted = _PARTS if broken_wanted else _PARTS | data.BROKEN_WORDS
    if unwanted.intersection(extra).difference(want.words, want.telling):
        return None                      # a door, a wheel or a wreck is not the thing itself
    score += 0.12 * len(want.words.intersection(group))
    detail = 0.0
    another = bool(_OTHER.intersection(extra).difference(want.telling, want.words))
    for word in extra:
        if word in _CARDS_WITH_A_NAME and word not in want.words:
            score -= 0.4                        # a red card is not the joker, though its story tells of him
        elif word in want.telling:
            score += 0.0 if another else 0.4        # a large palm is no better a big tree
        elif word in want.words:
            score += 0.12
        elif word in _OTHER:
            score -= 0.4
        elif word in want.detail:
            detail += 0.06
        elif word in data.WHOLE_WORDS:
            score += 0.1
        elif word in _SIDE_WORDS[want.enemy]:
            score += 0.04
        elif word not in _NEUTRAL:
            score -= 0.08
    score += min(detail, 0.18)
    made_of = data.MADE_OF.intersection(want.detail)
    if want.kind in ("prop", "building") and made_of and data.MADE_OF.intersection(extra).difference(made_of):
        score -= 0.35
    if want.woman is not None and want.kind == "character":
        sides = [bool(model.words & words) for words in (data.WOMAN_WORDS, data.MAN_WORDS)]
        score += 0.25 * (sides[not want.woman] - sides[want.woman])
    if score < 0.35:
        return None
    if index >= len(want.groups) - want.stand_ins:
        score -= 0.35                    # the real thing first, even out of a pack that fits less well
    if want.kind == model.kind:
        score += 0.1
    return score + 0.5 * weight + (0.3 if model.pack == family else 0.0) - 0.05 * model.rank


_LIFELESS = {_singular(word) for word in animals.LIFELESS}
_SIZES = {_phrase(thing).strip(): size for thing, size in places.SIZES.items()}
_TIMELESS, _IN_LENGTHS, _FOR_THE_TABLE = ({_phrase(thing).strip() for thing in things}
                                          for things in (places.TIMELESS, places.IN_LENGTHS, places.FOR_THE_TABLE))
# Look-alikes that suit a side of the fight: _SIDE_WORDS[enemy].
_SIDE_WORDS = {True: {"russian", "insurgent", "german", "raider"}, False: {"usa", "american"}}


@lru_cache(maxsize=20_000)
def _alike(want: Want, model: Model, seen: cast_wish.Person) -> cast_who.Match:
    matched = _matched(model, want)
    named = 0.0 if matched is None or matched[0] < want.own else 0.5 if matched[0] >= len(want.groups) - want.stand_ins else 1.0 - 0.02 * (matched[0] - want.own)
    return cast_who.score(want.who, _with_hair(model, seen, want)[0], calling=named)


_HOT_PLACES = {"modern war", "world war", "desert"}


def _people(catalogue: Catalogue, want: Want, choice: Choice, family: str | None) -> list[tuple[float, Model]]:
    """Everybody on the shelf who could be this person, the most alike first: by how they look, not by what their file is called."""
    dressed = cast_who.times(choice.themes, choice.era)
    out, late = [], []
    for model, seen in catalogue.people():
        other = dressed.get(seen.time or "modern")
        if other is None or data.MONSTER_WORDS.difference(cast_who.CHILD_WORDS).intersection(model.words).difference(want.words, want.detail):
            continue
        match = _alike(want, model, seen)
        if match.calling and match.score > 0.35:
            torn = model.pack in places.GRIM_PACKS and not places.GRIM_THEMES.intersection(choice.themes)
            torn = torn or model.pack == "Military Pack" and "civilian" in model.words and not _HOT_PLACES.intersection(choice.themes)      # they wear what people wear in a desert
            just = match.calling > 0.95 and want.who.calling and want.who.calling[0] not in cast_who.EVERYBODY
            late.append(0.0 if not just else other if other else -1.0)
            out.append((match.score - other - (0.35 if torn else 0.0) + 0.2 * choice.weights.get(model.pack, 0.0) + (0.12 if model.pack == family else 0.0)
                        + (0.08 if want.enemy and _SIDE_WORDS[True] & model.words or not want.enemy and _SIDE_WORDS[False] & model.words else 0.0), model))
    if -1.0 not in late:                     # a real nurse of 1945 before somebody of today who is none
        out = [(score + 0.7 * more, model) for (score, model), more in zip(out, late)]
    return sorted(out, key=lambda pair: (-round(pair[0], 3), pair[1].number, len(pair[1].stem), pair[1].member))


def _rank(catalogue: Catalogue, want: Want, choice: Choice, family: str | None = None, *,
          grim: bool = True, outside: bool = False) -> list[tuple[float, Model]]:
    """Every model that could be this, best first. `grim`: a ranger in a torn coat is better than none;
    `outside`: do not look in the packs of the theme, they had nothing good."""
    if want.who:
        found = _people(catalogue, want, choice, family) or _named(catalogue, want, choice, family, grim, outside)
        # A teacher in a skirt: rather a woman who is no teacher than a man who is one.
        if want.who.woman is None or any(_is_her(model) == want.who.woman for _, model in found[:MOST_TRIED]):
            return found or _passers_by(catalogue, want, choice, family)
        return _passers_by(catalogue, want, choice, family) or found
    return _named(catalogue, want, choice, family, grim, outside)


def _passers_by(catalogue: Catalogue, want: Want, choice: Choice, family: str | None) -> list[tuple[float, Model]]:
    """Somebody of the right age and sex, when nobody has the calling; the owner is told, see cast_who.differs."""
    who = want.who._replace(calling=("civilian",))
    return [(score - 0.3, model) for score, model in _people(catalogue, want._replace(who=who, groups=(), own=0, stand_ins=0), choice, family)]


def _named(catalogue: Catalogue, want: Want, choice: Choice, family: str | None, grim: bool, outside: bool) -> list[tuple[float, Model]]:
    """What is called so in the files."""
    words = {group[0] for group in want.groups}
    if not words:
        return []

    def looked(model: Model) -> float | None:
        """What somebody saw who looked at it: None for what only shares the name."""
        row = cast_seen.thing(model.pack, model.stem) or {}
        return None if want.thing in (row.get("no") or ()) else min(0.06 * len(want.detail.intersection(_words(str(row["is"])))), _SEEN) if row.get("is") else 0.0

    def ordered(models: Iterable[tuple[Model, float]]) -> list[tuple[float, Model]]:
        found = {(model.pack_id, model.member): (score + more, model) for model, weight in models
                 if (score := _score(model, want, weight, family)) is not None and (more := looked(model)) is not None}
        if want.who:                     # nobody of the right time: then still an old man for an old man, whoever his file is named after
            found = {key: (match.score + 0.5 * score, model) for key, (score, model) in found.items()
                     if (seen := cast_seen.person(model.pack, model.stem)) and (match := _alike(want, model, seen)).score > 0.2} or found
        return sorted(found.values(), key=lambda pair: (
            -round(pair[0], 3), pair[1].number, len(pair[1].stem), pair[1].member))

    if want.thing in _FOR_THE_TABLE:
        # A deck of cards is the same one in a tavern and on a spaceship.
        choice, family = Choice((), None, {pack: 1.0 for pack in places.TABLE_PACKS}), None
    # Only when no pack of the theme has it do other packs of the same time get a turn.
    inside = ordered((model, weight) for pack, weight in choice.weights.items() if not outside
                     for word in words for model in catalogue.named(pack, word))
    if inside and not all(_stands_in(model, want) for _, model in inside) and not want.shape:
        return inside
    for also in (False, True) if (grim or want.thing in places.LENT) and not inside else (False,):
        found = ordered((model, 0.2 if model.pack in _ERAS else 0.1) for model in catalogue.anywhere(words)
                        if _fits(choice, model.pack, grim=also, timeless=want.thing in _TIMELESS))
        if inside and want.shape:        # a round table of another pack, when the own ones have only square ones: _best measures them
            return sorted([*inside, *(pair for pair in found if not _stands_in(pair[1], want))], key=lambda pair: -round(pair[0], 3))
        if inside:                       # the real thing of another pack before a stand-in of the own ones
            return [(score + _REAL, model) for score, model in found if not _stands_in(model, want)] + inside
        if found:
            return found
    return inside


def _family(ranked: Iterable[list[tuple[float, Model]]]) -> str | None:
    """The pack that covers the cast best; the rest of the set is matched to it."""
    totals: Counter = Counter()
    for found in ranked:
        best: dict[str, float] = {}
        for score, model in found:
            best.setdefault(model.pack, score)
        totals.update(best)
    return max(totals, key=lambda pack: (totals[pack], pack)) if totals else None


def _rank_all(items: list[dict], setting: str, conn) -> tuple[dict[str, Want], dict[str, list]]:
    """Wants and ranked models per role, with the whole cast leaning towards one pack."""
    catalogue = _catalogue(conn)
    choice = _choose_packs(setting, items)
    wants = {_role(item): _want(item) for item in items if animal_of(item) is None}
    family = _family(_rank(catalogue, want, choice) for want in wants.values())
    return wants, {role: _rank(catalogue, want, choice, family) for role, want in wants.items()}


def _role(item: dict) -> str:
    """The item's role as the importers accept it: no underscore, that marks a clip."""
    text = str(item.get("role") or item.get("name") or "thing").lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "thing"


def _friendly(stem: str) -> str:
    text = re.sub(r"^(SK|SM|AI|S|PF)_", "", stem)
    text = re.sub(r"^(Chr|Char|Character|Veh|Bld|Env|Props?|Item|Wep|Generic|Gen)_", "", text)
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return re.sub(r"_0*(\d+)", r" \1", text).replace("_", " ").strip()


def _candidate(score: float, model: Model, want: Want) -> dict:
    # A drone can be stored as a prop; what matters is what it is in the game.
    # A fence stored as "Env" does not grow in the woods.
    kind = "vehicle" if want.kind == "vehicle" else "prop" if (want.kind, model.kind) == ("prop", "nature") else model.kind
    lay = cast_flat.way(want.thing)
    return {
        **({"lay": lay} if lay else {}),
        # The house that its file calls "Quarry" is a house to everybody who reads its name.
        "name": _friendly(data.SHOWN_AS.get(f"{model.pack}|{model.stem}", model.stem)),
        "pack_id": model.pack_id,
        "member_path": model.member,
        "pack_name": model.pack.replace(" - ", " ") if (model.pack_id, model.member) in data.SINGLE_MODELS else f"POLYGON {model.pack}",
        "kind": kind,
        "score": round(score, 3),
        # DEX has no picture per model; the browser can draw one from the file itself.
        "thumb_url": None,
    }


# ---------------------------------------------------------------------------
# Finding and picking
# ---------------------------------------------------------------------------


def find(items: list[dict], *, setting: str = "", limit: int = 6, conn=None) -> dict[str, list[dict]]:
    """Up to `limit` models per role, best first. Reads the database only."""
    wants, ranked = _rank_all(items, setting, conn)
    found = {role: [_candidate(score, model, wants[role]) for score, model in models[:limit]]
             for role, models in ranked.items()}
    return {role: _animal_candidates(said.animal)[:limit] if (said := animal_of(item)) and said.animal else found.get(role, [])
            for item in items for role in [_role(item)]}


class Used:
    """The models a game already has: never the same file again, nor the same shape under another name."""

    def __init__(self, candidates: Iterable[dict | None] = ()):
        self.files: set[tuple] = set()
        self.makes: set[tuple] = set()
        self.shapes: list[Facts] = []
        for each in candidates:
            if each:
                self.add(each["pack_id"], each["member_path"], each.get("look") if each.get("animal") else None)

    def add(self, pack_id: str, member: str, look: int | None = None) -> None:
        self.files.add((pack_id, member, look))
        if look is None and (model := _parse_model(pack_id, member)):
            self.makes.add(_make(model))
        facts = read_facts(pack_id, member) if look is None else None
        if facts:
            self.shapes.append(facts)

    def has(self, pack_id: str, member: str, look: int | None = None) -> bool:
        return (pack_id, member, look) in self.files

    def looks_like(self, facts: Facts) -> bool:
        return any(same_shape(facts, other) for other in self.shapes)


def _make(model: Model) -> tuple:
    """The same for a barrier of three metres and one of five."""
    return model.pack, model.words - places.LENGTH_WORDS


_WOOD = ("brown", "orange")                   # what a wooden table is painted in
_LOW = {"table": (0.55, 1.4), "coffee table": (0.25, 1.0), "stone table": (0.5, 1.6), "chair": (0.7, 1.7), "bench": (0.35, 1.6)}
_WIDE = re.compile(r"plane|jet|copter|drone|ship|mech|glider|anti air|artillery")     # wings, rotors, sails


def _right_size(model: Model, want: Want, facts: Facts, *, loose: bool = False) -> bool:
    """A pebble is not a rock to hide behind, and a lamp without its pole no street light."""
    least, most, *height = _SIZES.get(want.thing, (0.0, 1000.0))
    size = real_size(model.pack_id, model.kind, facts)
    if loose:                                 # the second time round: somewhat too big, or stored sideways
        least, most, height = 0.7 * least, 1.6 * most, [0.8 * value for value in height]
    if want.thing in _LOW and not _LOW[want.thing][0] <= size[2] <= _LOW[want.thing][1]:
        return False                          # a table with its parasol up stands in no kitchen, and none for toddlers
    if want.kind == "vehicle" and not loose and size[0] > 1.25 * size[1] and not _WIDE.search(want.thing):
        return False                          # stored sideways: it would drive like a crab
    if want.big and want.kind != "character" and want.thing not in places.GROW and max(size) < cast_people.BIG_THING:
        return False
    if want.small and max(size) < least:      # a toy car is a small car, but a small cottage is no turret
        least, height = (0.0, []) if want.small == 1.0 else (0.6 * least, [0.85 * value for value in height])
    return least <= max(size) <= most and size[2] >= (height or [0.0])[0]


_REAL = 0.9                    # so much the real thing out of another pack is worth against a stand-in of the own ones
_BODYWORK = 0.1                # so much of a car, a ship or a plane in a colour, and people call it by that colour
_PAINT = 0.45                  # so much a model gains when it has the colour that was asked for
_SHAPE = 0.7                   # ... and the shape: a round table is round first and wooden second
_SEEN = 0.24                   # ... and what it is made of, once somebody has looked at it, see cast_look
_UNDYED = 0.2                 # so much somebody loses whose clothes cannot get the colour that was asked for
MOST_TRIED = 60                # files opened to find one that is right


def _best(ranked: list[tuple[float, Model]], used: Used, want: Want, *, whole: bool = False,
          strict: bool = True, least: float = 0.0) -> tuple[float, Model] | None:
    """The best unused model whose file is really there and looks right on its own.

    `whole` also refuses models that need more than one texture; `strict` those that are a
    used one under another name; `least` is the score it must have. A strange size never passes:
    a balcony is no castle, and a wrong model is worse than none.
    """
    best = None
    for score, model in ranked[:MOST_TRIED]:
        if used.has(model.pack_id, model.member):
            continue
        if (best and score + (_PAINT if want.paint else 0.0) + (_SHAPE if want.shape else 0.0) <= best[0]) or score < least:
            break
        if strict and want.thing in _IN_LENGTHS and _make(model) in used.makes:
            continue
        if open_pack(model.pack_id) is not None:       # with the packs offline, trust the index
            facts = read_facts(model.pack_id, model.member)
            if facts is None or (whole and not facts.clean) or (
                    strict and used.looks_like(facts)) or not _right_size(model, want, facts, loose=not strict):
                continue
            score -= 0.0 if facts.clean else 0.1 if _by_name(model, want) else 0.35      # a blackjack table with two pictures is one, a poker table is none
            if model.kind == "character" and not can_move(facts) and model.stem not in data.ON_WHEELS:
                score -= 0.4
            if want.who:
                wishes = _dye(model, want)
                done = _dyed(model, facts.texture, wishes, _with_hair(model, cast_seen.person(model.pack, model.stem), want)[1]) if wishes else ()
                score -= _UNDYED * (len(wishes) - sum(1.0 if what == "hair" else cast_dye.plain(model.pack_id, model.member, facts.texture, what) for what, _ in done))
            if want.shape:
                score += _SHAPE * cast_shape.fits(want.shape, cast_shape.of(model.pack_id, model.member))
            if want.paint and facts.texture:
                score += _PAINT * min(cast_colour.best(model.pack_id, model.member, facts.texture, want.paint)[0] / 0.5, 1.0)
        if best is None or score > best[0]:
            best = (score, model)
    return best


def _by_name(model: Model, want: Want) -> bool:
    """Whether its file is called just what the game calls it, in more than one word."""
    said = want.groups[0] if want.groups else ()
    return len(said) > 1 and want.words.issuperset(said) and model.words.issuperset(said)


def _dye(model: Model, want: Want) -> tuple:
    """What of this person's clothes and hair has to be painted over to be as asked: (("jumper", "green"),)."""
    seen = cast_seen.person(model.pack, model.stem) if want.who else None
    return cast_who.score(want.who, _with_hair(model, seen, want)[0]).dye if seen else ()


def _with_hair(model: Model, seen: cast_wish.Person, want: Want) -> tuple[cast_wish.Person, cast_hair.Piece | None]:
    """How somebody looks who is sold bald, with the hair he gets from his pack, and that hair."""
    piece = cast_hair.wig(model.pack_id, seen, want.who, f"{' '.join(sorted(want.words))} {model.stem}")
    return cast_hair.wearing(seen, piece), piece


def _dyed(model: Model, texture: str | None, wishes: tuple, piece: cast_hair.Piece | None) -> tuple:
    """Which of these wishes can be painted; the hair of a piece is painted on the piece."""
    own = tuple(wish for wish in wishes if not (piece and wish[0] == "hair"))
    done = cast_dye.can(model.pack_id, model.member, texture, own) if own else ()
    return (*done, *(wish for wish in wishes if wish not in own and cast_dye.can(piece.pack_id, piece.member, piece.texture, (wish,))))


# Whoever is only this may look like anybody.
_ANYBODY = re.compile(r" (?:guest|customer|friend|family|stranger|student|neighbou?r|client|companion|visitor|tenant|partner|player|hero|heroine|"
                      r"man|woman|mother|father|sister|brother|wife|husband|son|daughter|aunt|uncle|grand\w+|passenger|volunteer) ")


def _chosen(score: float, model: Model, want: Want, name: str = "") -> dict:
    """The candidate for one of the cast, in the colour that was asked for, with what is not as asked."""
    out = _candidate(score, model, want)
    notes = []
    out["asked"] = want.thing
    out |= {"said": want.said} if want.said and want.said != want.thing else {}
    facts = read_facts(model.pack_id, model.member)
    looked = None if want.who else cast_seen.thing(model.pack, model.stem)
    out |= {"seen": str(looked["is"])} if looked and looked.get("is") else {}
    if want.shape and (found := cast_shape.of(model.pack_id, model.member)) and not cast_shape.fits(want.shape, found):
        out["shape"] = f"{want.shape}:{found}"
        notes.append(f"DEX has no {want.shape} {want.thing} for this game; a {found} one stands in for it.")
    seen = cast_seen.person(model.pack, model.stem) if want.who else None
    if seen:
        matched = _matched(model, want)
        seen, piece = _with_hair(model, seen, want)
        match = cast_who.score(want.who, seen, calling=0.8 if matched and want.own <= matched[0] < len(want.groups) - want.stand_ins else 0.0)
        done = _dyed(model, facts.texture, match.dye, piece) if facts and match.dye else ()
        if not want.who.hair and (grey := cast_hair.greyed(seen, piece)):
            done, seen = (*done, ("hair", grey)), seen._replace(hair=grey)
        out["dye"] = tuple(wish for wish in done if not (piece and wish[0] == "hair"))
        out["wears"] = cast_hair.entry(model.pack_id, model.member, piece, next((colour for what, colour in done if piece and what == "hair"), ""), seen.woman, want.words | want.detail)
        warm = want.who.head in ("hat", "hats", "cap", "caps") and {"winter", "snow", "wool", "woolly"} & want.detail
        hat = cast_hair.hat("winter hat" if warm else want.who.head, seen, model.pack_id, lambda pack: _catalogue()._archives.get(pack, ()))
        if hat:
            out["wears"], seen = {**out["wears"], "hat": hat[0]}, seen._replace(head=hat[1])
        painted = next((colour for what, colour in done if what == "hair"), seen.hair)
        out["differs"] = cast_who.differs(want.who, seen._replace(hair=painted), match)
        worn = {**dict(seen.wears), "hair": seen.hair}
        lost = [f"colour:{what}:{colour}:{worn[what]}" for what, colour in match.dye if (what, colour) not in done and worn.get(what)]
        notes += [f"{out['name']} wears {part[3]} for {part[2]}: {part[1]}." for part in (each.split(":") for each in lost)]
        if want.who.age == "child" and seen.age != "child":
            out["height"] = cast_who.CHILD_HEIGHT
        if out["differs"]:
            notes.append(f"DEX has no {cast_who.called(want.who, want.thing).split(' ', 1)[1]} for this game; {cast_who.called(seen, next(iter(seen.calling), ''))} stands in for it.")
        out["differs"] += lost[:1]
        out["seen"] = cast_who.told(seen, done)
    elif _stands_in(model, want) and not _ANYBODY.search(_phrase(name)):
        thing = want.thing if want.thing and want.words.issuperset(want.thing.split()) else name or want.thing
        notes.append(f"DEX has no {thing} for this game; {out['name']} stands in for it.")
        out["instead"] = " ".join(_matched(model, want)[1])
    if model.kind == "character" and facts and not can_move(facts) and model.stem not in data.ON_WHEELS:
        notes.append(f"{out['name']} has no movements that fit; it can only stand and slide.")
    if (model.pack_id, model.member) in data.SINGLE_MODELS:
        out["height"] = data.SINGLE_MODELS[model.pack_id, model.member][1]
    if want.big and want.thing in places.GROW and facts and real_height(model.pack_id, model.kind, facts) < places.GROW[want.thing]:
        out["height"] = places.GROW[want.thing]          # "a big crystal"
    if want.thing in data.AT_MOST and facts and real_height(model.pack_id, model.kind, facts) > data.AT_MOST[want.thing]:
        out["height"] = data.AT_MOST[want.thing]
    if want.thing == "planet" and (own := next((member for member in open_pack(model.pack_id).members if member.endswith(cast_dye.PLANET)), None) if open_pack(model.pack_id) else None):
        out["texture"], out["dye"] = own, ((cast_dye.THING, want.paint[0] if want.paint else tuple(cast_dye.PLANETS)[(model.number - 1) % 6]),)
    elif want.paint and facts and facts.texture and model.kind != "character" and pack_name(model.pack_id) not in data.FINISHES:
        fit, texture = cast_colour.best(model.pack_id, model.member, facts.texture, want.paint)
        found = cast_colour.shares(model.pack_id, model.member, texture)
        if texture != facts.texture:
            out["texture"] = texture
        # Of a card the most of it counts: with a white front and a red back it is no red card.
        other = found and (max(found, key=found.get) if out.get("lay") else cast_colour.main(found)) not in want.paint
        if want.kind == "vehicle" and fit >= _BODYWORK or want.thing == "bell":      # and of a small bell only its posts would turn golden
            other = False                       # a red car is mostly windows, tyres and shade
        what = cast_dye.FLOWER if want.kind == "nature" and "flower" in model.stem.lower() else cast_dye.THING
        if other and (fit < cast_colour.ENOUGH or want.paint[0] not in ("white", "grey", "black", "brown")) and (done := cast_dye.can(model.pack_id, model.member, texture, ((what, want.paint[0]),))):
            out["dye"] = done
        elif other and fit < cast_colour.ENOUGH:
            pale = found.get("white", 0.0) + found.get("grey", 0.0) > 0.45
            if want.kind == "vehicle":           # what they drive all the time in another colour, that they want to read
                out["differs"] = [f"colour:thing:{want.paint[0]}:{cast_colour.main(found)}"]
            notes.append(f"{out['name']} is {cast_colour.main(found)}, not {' or '.join(want.paint)}; "
                         + ("DexTint can colour it." if pale else "no colour of it comes closer, and DexTint only darkens."))
    if notes:
        out["note"] = " ".join(notes)
    return out


def pick(items: list[dict], *, setting: str = "", conn=None,
         chosen: dict[str, dict] | None = None) -> dict[str, dict | None]:
    """One model per role from one matching set; None when nothing suitable exists.

    `chosen` are the roles that have a model already; nobody else gets that one.
    """
    wants, ranked = _rank_all(items, setting, conn)
    picked: dict[str, dict | None] = dict.fromkeys(_role(item) for item in items)
    picked |= chosen or {}
    used = Used(picked.values())
    for item in items:
        if picked[_role(item)]:
            continue
        said = animal_of(item)
        looks = _animal_candidates(said.animal, _coat(item)) if said and said.animal else []
        # The swarm of a butterfly that one plays oneself: better the same butterfly again than nobody at all.
        look = looks[0] if looks and looks[0].get("white") else next(
            (each for each in looks if not used.has(each["pack_id"], each["member_path"], each["look"])), next(iter(looks), None))
        if look:
            if said.word in animals.ONLY_LIKE:           # there is no badger: a raccoon plays him, and that is said
                look |= {"asked": said.word, "instead": animals.ONLY_LIKE[said.word]}
            elif other := _other_coat(item, said, look, _coat(item)):
                look |= {"asked": said.word, "differs": [f"colour:coat:{other[0]}:{other[1]}"], "note": f"DEX has no {other[0]} {said.word}; a {other[1]} one stands there."}
            used.add(look["pack_id"], look["member_path"], look["look"])
            picked[_role(item)] = look
    # The player's own side chooses first; the enemy gets the next best look-alike, or the same
    # machine again when there is only one: a rival needs a kart, and the game colours it.
    by_role = {_role(item): item for item in items}
    for role in sorted((role for role in ranked if not picked[role]), key=lambda role: wants[role].enemy):
        # Better the same body in other colours than nobody at all.
        twin = cast_wish.same_as(by_role[role], items)
        if picked.get(twin):                         # "the same tank as your helper tanks"
            picked[role] = dict(picked[twin])
            continue
        best = _best(ranked[role], used, wants[role]) or _best(ranked[role], used, wants[role], strict=False)
        again = None if best or wants[role].kind not in ("vehicle", "character") else _best(ranked[role], Used(), wants[role])
        if best or again:
            best = best or again
            used.add(best[1].pack_id, best[1].member)
            picked[role] = _chosen(*best, wants[role], cast_languages.title(by_role[role]))
            if again:                            # the same kart twice, but not in the same colours
                facts = read_facts(best[1].pack_id, best[1].member)
                other = cast_colour.other_pictures(best[1].pack_id, facts.texture) if facts and facts.texture else []
                if other and not picked[role].get("texture"):
                    picked[role]["texture"] = other[0]
    return picked


def _other_coat(item: dict, said: animals.Named, look: dict, paint: tuple[str, ...]) -> tuple[str, str] | None:
    """("brown", "white") when a brown goat was asked for and only a white one is there; None when it fits or nobody knows its colour."""
    has = [colour for colour in ("white", "black", "brown", "grey", "red") if colour in animals.coat(said.animal.bodies[look["look"]])]
    asked = re.findall(r"\b(?:white|black|brown|gr[ae]y|red)\b", re.split(r"\bwith\b|[,.;]", str(item.get("english") or item.get("look") or ""))[0].lower()) if paint else []
    return (asked[0], has[0]) if asked and has and not look.get("white") and not look.get("dye") and not set(asked) & {*has, "gray"} else None


# A line about several different things: "The traces of Mara", "Goods to trade". Else "crate, chimney, lamp" describes one place.
_MIXED = re.compile(r"\b(?:things|goods|items|pieces|traces|foods?|loot|treats|snacks|keepsakes|objects|collectibles|ingredients|toys|presents|gifts|fruits?|vegetables?|wares|"
                    r"supplies|trinkets|souvenirs|finds|treasures|dishes|leftovers|belongings|meals?|groceries|harvest|crops)\b", re.I)
MOST_IN_A_LINE = 6


def each_of(item: dict) -> list[dict]:
    """A line of the cast that names several, as one line each: "Rosa is ..., Finn is ...", "a bear, a fox and a rabbit",
    "apples, mushrooms, clay pots"; [] when it is about one, or about many of one kind."""
    if _is_candidate(item.get("asset")) or cast_people.unseen(item):
        return []
    rows = cast_wish.each_of(item)
    if rows:                                         # "Rosa", who is "the baker": the calling belongs to the name
        for row in rows:
            calling = re.match(r"the ((?:[a-z-]+ ){0,2}[a-z-]+)$", str(row.get("about") or "").strip(". "), re.I)
            if row.get("x-called"):                  # "a policeman, an older woman": he has no name of his own
                continue
            row["x-called"] = row["name"]
            row["name"] = f"{row['name']}, the {calling[1]}" if calling else row["name"]
        return rows[:MOST_IN_A_LINE]
    look, about = str(item.get("look") or ""), str(item.get("about") or "")
    parts = cast_wish.things_in(look)
    if len(parts) < 2 and _listed(cast_wish.things_in(about)):       # an older talk: "table crate" | "apple, sausage, cheese, bread, pizza slice"
        parts, about = cast_wish.things_in(about), ""
    named = f"{item.get('name') or ''} {item.get('role') or ''}".replace("-", " ")
    beasts = [part for part in parts if (said := animals.in_name(part)) and said.animal]
    if len(beasts) > 1 and animals.in_name(str(item.get("name") or "")) is None and (len(beasts) >= len(parts) - 1 or parts[:len(beasts)] == beasts):
        after = look[look.lower().rfind(beasts[-1].lower()) + len(beasts[-1]):] if beasts[-1].lower() in look.lower() else ""
        return [{**item, "name": part, "look": f"{part}{after}", "about": "", "x-called": part} for part in beasts[:MOST_IN_A_LINE]]
    own, sure = _find_noun(_phrase(item.get("name") or ""))
    found = _things(parts)
    if len(found) < 2 or len(found) < 0.6 * len(parts):
        return []
    same = own is not None and sure and own.kind == "vehicle" and all(noun.kind == own.kind for _, noun in found)       # "sports cars, family cars and a small van"
    if not same and not (_MIXED.search(named) or _MIXED.search(about.split(".")[0])) or own is not None and sure and not same and own.kind != "nature":
        return []
    once = {}
    for part, noun in found:
        once.setdefault(noun.says[0] if not same else part, part)
    return [{**item, "name": part, "look": part, "about": "", "role": item.get("role"), "x-called": part, "x-for": about} for part in list(once.values())[:MOST_IN_A_LINE]] if len(once) > 1 else []


def _things(parts: list[str]) -> list[tuple[str, Noun]]:
    """Which of these are things DEX knows. "Small box" ends in one, though "Box" alone may be anybody."""
    return [(part, noun) for part in parts for noun, certain in [_find_noun(_phrase(part))]
            if noun and noun.kind != "character" and (certain or any(_phrase(part).endswith(says) for says in noun.says))]


def _listed(parts: list[str]) -> bool:
    return len(parts) > 2 and len(_things(parts)) >= 0.8 * len(parts)


def _in_lines(items: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """The cast with a line for everybody, and which of those belong to whose role: {"neighbour-2": "neighbour"}."""
    roles, out, belongs = {_role(item) for item in items}, [], {}
    for item in items:
        if cast_people.unseen(item) and not _is_candidate(item.get("asset")):
            continue                                 # "Not seen as a person": there is nobody to look for
        role, rows = _role(item), each_of(item)
        for number, row in enumerate(rows or [item]):
            name = role
            if number:
                count = number + 1
                while (name := f"{role}-{count}") in roles:
                    count += 1
                roles.add(name)
                belongs[name] = role
            out.append({**row, "role": name, "x-line": {key: str(row.get(key) or "") for key in ("name", "about", "look")} | {"called": str(row.get("x-called") or "")}} if rows else item)
    return out, belongs


def _how_many_looks(item: dict, want: Want | None) -> int:
    """In how many looks somebody or something of the cast shall come."""
    text = _phrase(f"{item.get('name') or ''} {item.get('about') or ''}")
    count = item.get("count") if isinstance(item.get("count"), int) else 0
    if item.get("x-line"):
        return 1                                             # each of them is described by itself
    # Older templates know nothing of reactions, so their cast lacks some of these.
    whole = {key: str(item.get(key) or "") for key in ("role", "name", "about", "behaviour", "notices")}
    if want and want.paint and count <= 1 and want.kind != "character" and not _MANY.search(text):
        return 1                                             # "the blue crystal" is this one
    if _ONE_OF_A_KIND.search(text) or _ALONE.search(_phrase(str(item.get("look") or ""))) or template_life.kind_of({**whole, "role": _role(item)}) == "you":
        return 1
    many = count > 2 or bool(_MANY.search(text)) or bool(want) and want.kind == "character" and _is_many(str(item.get("name") or ""))
    if want and want.kind == "character" and count == 1 and not _is_many(str(item.get("name") or "")):
        return 1                                             # one person has one face, wherever he is put down
    if want and want.kind == "vehicle" and (colours := _colours_each(item)):
        return min(count, len(colours), places.CROWD_LOOKS + 1)            # five rivals in five colours
    if want and want.kind == "character" and count <= 1 and _NAME.fullmatch(str(item.get("name") or "").strip()) and _find_noun(_phrase(item["name"]))[0] is None \
            and not _ANYBODY.search(_phrase(item["name"])):
        return 1                                             # Emil, the neighbour, is one man
    if want and want.kind != "character" and count <= 1 and not many and any(_THE_ONE.match(str(item.get(key) or "")) for key in ("title", "name")):
        return 1                                             # "The warm hut" is one hut, however many houses there are
    if want is None:                                         # an animal: a second colour for a herd
        return places.HERD_LOOKS if many else 1
    if want.kind == "character":
        return places.CROWD_LOOKS if want.thing in places.CROWD else places.HERD_LOOKS if many else 1
    return _LOOKS.get(want.thing, 1)


_IN_COLOURS = re.compile(r" (?:different|other|own|two|three|four|five|six|many|all|its|their) (?:bright )?(?:colour|color) ")
_SEVERAL = re.compile(r"(?:(?<![s'u])s|people|men|women|children|folk|crowd|group|crew|gang|team|army|squad|family|couple|pair|twins)$", re.I)


def _is_many(name: str) -> bool:
    """Whether a name is that of several: "The neighbours", "Your crew"; not "Marcus" and not "The boss"."""
    last = re.findall(r"[\w'-]+", name)[-1:]
    if not last or not _SEVERAL.search(last[0]):
        return False
    noun = _find_noun(_phrase(last[0]))[0]
    return bool(noun) and noun.kind == "character" or not last[0].endswith("s") or bool(re.match(r"(?:the|your|our|my|die|deine|alle)\b", name.strip(), re.I) and last[0][:1].islower())


def _colours_each(item: dict) -> list[str]:
    """The colours of several that shall not look alike: "in different colours: a blue one, a yellow one"; [] when they are not told apart."""
    look = str(item.get("look") or "")
    colours = list(dict.fromkeys(cast_wish.colours_in(look)))
    return colours if (item.get("count") or 0) > 1 and len(colours) > 1 and _IN_COLOURS.search(_phrase(look)) else []


_NAME = re.compile(r"[A-Z][a-z'-]+(?: [A-Z][a-z'-]+)?")
_THE_ONE = re.compile(r"(?:the|my|your|der|das|(?-i:Die (?:[a-zäöüß]+e )+|[A-Z][a-zäöüß]+(?:'s|(?<!s)s) )|(?:mein|dein|ihr|sein)e? ) ?(?!.*(?:(?<!hau)s|forest|wood|village|town|city|street|crowd|grass|scenery|trees|wald|dorf|stadt|straße|wiese|bäume)\W*$)", re.I)
_ONE_OF_A_KIND = re.compile(r" (landmark|only one|the last|unique) ")
_ALONE = re.compile(r" (?:standing|stands|all) alone ")
_MANY = re.compile(r" (herd|flock|pack|group|crowd|swarm|horde|squad|several|many|people|three|four|five|six|seven|eight|nine|ten|dozen) ")


def more_looks(items: list[dict], picked: dict[str, dict | None], *, setting: str = "", conn=None) -> list[dict]:
    """Further looks of what the cast has in numbers: "house-2" with "looks_of" "house".

    The host shows them in turn when the game asks for "house", so a village of the
    template's own houses is not one house ten times.
    """
    catalogue, choice = _catalogue(conn), _choose_packs(setting, items)
    used = Used(picked.values())
    roles = set(picked)
    queue = []
    for index, item in enumerate(items):
        role = _role(item)
        first = picked.get(role)
        if not first or item.get("asset"):
            continue
        want = None if first.get("animal") else _want(item)
        queue += [(look, index, role, item, want) for look in range(1, _how_many_looks(item, want))]
    out: list[dict] = []
    done: set[str] = set()
    ranked: dict[str, list] = {}
    for look, _, role, item, want in sorted(queue, key=lambda each: each[:2]):
        first = picked[role]
        if len(out) >= places.MOST_CAST_LOOKS or role in done:
            continue
        if want is None:
            found = next((each for each in _animal_candidates(animals.BY_NAME[first["animal"]], _coat(item))
                          if not used.has(each["pack_id"], each["member_path"], each["look"])), None)
        else:
            person = want.kind == "character"
            if colours := _colours_each(item) if want.kind == "vehicle" else []:
                want = want._replace(paint=(colours[look % len(colours)],))
            if role not in ranked:
                ranked[role] = _rank(catalogue, want, choice, pack_name(first["pack_id"]), grim=False)
            others = [pair for pair in ranked[role] if not colours or not _OTHER.intersection(pair[1].words).difference(want.words, want.detail)]     # no ambulance among the rivals
            if person and want.woman is None:                # a man and a woman in turn
                last = next((each for each in reversed(out) if each["looks_of"] == role), first)
                wanted = not _is_woman(last)
                others = [pair for pair in others if _is_her(pair[1]) == wanted] or others
            best = _best(others, used, want, whole=not person, least=min(first["score"], others[0][0] if others else 0.0) - (0.9 if colours else 0.45))
            if best and person and open_pack(best[1].pack_id) and not can_move(read_facts(best[1].pack_id, best[1].member)):
                best = None
            if best is None and colours:                     # the same car again, in the next colour
                best = _best(others, Used(), want)
            found = _chosen(*best, want) if best else None
            if found and want.paint and "not " in found.pop("note", "") and not colours:
                found = None                     # one blue crystal and two red ones are not "the blue crystals"
        if not found:
            done.add(role)
            continue
        used.add(found["pack_id"], found["member_path"], found.get("look") if found.get("animal") else None)
        number = look + 1
        while f"{role}-{number}" in roles:
            number += 1
        roles.add(f"{role}-{number}")
        out.append({**found, "role": f"{role}-{number}", "looks_of": role})
    return out


def _is_woman(candidate: dict) -> bool:
    model = _parse_model(candidate["pack_id"], candidate["member_path"])
    return bool(model and _is_her(model))


def _is_her(model: Model) -> bool:
    seen = cast_seen.person(model.pack, model.stem)
    return seen.woman if seen and seen.woman is not None else bool(model.words & data.WOMAN_WORDS)


def _wishes(setting: str, choice: Choice) -> list[str]:
    """What the world needs: things the setting mentions, then what the theme always has."""
    text = _phrase(setting)
    said = []
    for noun in NOUNS:
        if noun.kind in ("building", "prop", "nature"):
            places = [text.find(says) for says in noun.says
                      if says in text and says not in _NOT_SCENERY]
            if places:
                said.append((min(places), noun.says[0].strip()))
    themes = [_names(data.THEMES[name].scenery) for name in choice.themes] or [
        _names(data.THEMES["wilderness"].scenery)]
    climate = next((tree for words, tree in _CLIMATES if any(word in text for word in words)), None)
    wishes = [*themes[0][:2], *(word for _, word in sorted(said)[:4]), *themes[0][2:],
              *(wish for theme in themes[1:] for wish in theme)]
    return list(dict.fromkeys(climate if climate and wish in ("tree", "pine tree") else wish
                              for wish in wishes))


_CLIMATES = (
    ((" snow ", " snowy ", " cold ", " winter ", " arctic ", " alpine ", " frozen "), "pine tree"),
    ((" desert ", " tropical ", " jungle ", " beach ", " island ", " oasis "), "palm tree"),
)


_LOOKS = {_singular(word): number for number, names in places.LOOKS.items() for word in _names(names)}
_SAME_ROLE = {"pine-tree": "tree", "palm-tree": "tree"}
_LOOK_STEP = 3.5          # a second look comes after three or four other things


class Shelf:
    """Chooses things for one game: different things first, then other looks of what stands in numbers."""

    def __init__(self, setting: str, items: list[dict], used: Iterable[dict | None], conn=None):
        self.catalogue = _catalogue(conn)
        self.choice = _choose_packs(setting, items)
        self.family = next(iter(self.choice.weights), None)
        self.used = used if isinstance(used, Used) else Used(used)
        self.roles = {_role(item) for item in items}
        self.things: set[str] = set()            # "log" is there: another wish for a log brings nothing new

    def one(self, wish: str, *, best_score: float | None = None, whole: bool = True,
            woman: bool | None = None) -> tuple[float, Model, Want] | None:
        want = _want({"name": wish})
        want = want if woman is None else want._replace(woman=woman, who=want.who and want.who._replace(woman=woman))
        for outside in (False, True):        # the palms of the jungle pack need three pictures, a pirate palm one
            found = _best(_rank(self.catalogue, want, self.choice, self.family, grim=False, outside=outside), self.used,
                          want, whole=whole, least=0.0 if best_score is None else best_score - (1.0 if outside else 0.4))
            if found:
                return (*found, want)
        return None

    def take(self, wishes: Iterable[str], count: int, *, shared_role: bool = True) -> list[dict]:
        """Up to `count` candidates for these wishes, each with its "role" and, for a further look, "looks_of"."""
        queue = sorted((index + _LOOK_STEP * look, index, look, wish) for index, wish in enumerate(dict.fromkeys(wishes))
                       for look in range(_LOOKS.get(wish, 1)))
        first: dict[str, tuple[str, float]] = {}
        out: list[dict] = []
        for _, _, look, wish in queue:
            if len(out) >= count:
                break
            role = _role({"role": wish})
            role = _SAME_ROLE.get(role, role) if shared_role else role
            thing = _want({"name": wish}).thing or wish
            if (look == 0 and (role in self.roles or thing in self.things)) or (look and wish not in first):
                continue
            found = self.one(wish, best_score=first[wish][1] if look else None)
            if found is None:
                continue
            score, model, want = found
            self.used.add(model.pack_id, model.member)
            candidate = _candidate(score, model, want)
            if look == 0:
                first[wish] = (role, score)
                self.things.add(thing)
            else:
                candidate["looks_of"] = role
                number = 2
                while f"{role}-{number}" in self.roles:
                    number += 1
                role = f"{role}-{number}"
            self.roles.add(role)
            out.append({**candidate, "role": role})
        return out


def scenery(setting: str, *, count: int = 10, items: Iterable[dict] = (),
            used: Iterable[dict] = (), conn=None) -> list[dict]:
    """Buildings, cover, trees and props that fit the setting, each with a "role".

    `items` (the cast) helps to recognise the theme; `used` are candidates that are
    already in the game and must not come back. What stands there in numbers comes in
    several looks: "tree-2" with "looks_of" "tree".
    """
    shelf = Shelf(setting, list(items), used, conn)
    return shelf.take(_wishes(setting, shelf.choice), count)


# ---------------------------------------------------------------------------
# Blueprint asset entries
# ---------------------------------------------------------------------------

def _texture_of(candidate: dict, colour: str | None) -> str | None:
    """The model's texture, in the wanted colour when the pack has it."""
    pack_id = candidate["pack_id"]
    if candidate.get("animal") in animals.BY_NAME:
        if animals.BY_NAME[candidate["animal"]].white:
            return None                  # it gets a picture of its own, see animal_models
        return animals.texture(animals.BY_NAME[candidate["animal"]], int(candidate.get("look") or 0))
    if candidate.get("texture"):
        return candidate["texture"]
    pack, facts = open_pack(pack_id), read_facts(pack_id, candidate["member_path"])
    if pack is None or facts is None:
        return None
    name = pack_name(pack_id)
    other = data.FINISHES.get(name, {}).get(facts.texture, {}).get(colour or "")
    return other if other in pack.members else facts.texture


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _entry(asset_id: str, name: str, kind: str, pack_id: str, member: str, engine: str) -> dict:
    return {
        "id": asset_id, "name": name, "type": kind, "source": "dex",
        "dex": {"pack_id": pack_id, "member_path": member},
        "licence_id": LICENCE_ID,
        "engine_import": {
            "scale": 1, "units": "m", "forward": "+z", "up": "+y", "pivot": "base",
            "collision": "none", "lods": 0, "materials": 1, "texture_max": 2048,
            "compression": "none", "import_preset": f"{_slug(engine) or 'engine'}-default"},
        "status": "selected", "placeholder": False, "milestone_id": "M-01",
    }


def _texture_asset(pack_id: str, member: str, engine: str, role: str = "atlas") -> dict:
    stem = member.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    pack = pack_name(pack_id)
    return {**_entry(f"AST-{role}-{_slug(pack)}-{_slug(stem)}", f"{pack} colours", "texture",
                     pack_id, member, engine), "x-role": role}


def to_asset(candidate: dict, role: str, engine: str, *, height: float | None = None,
             animated: bool | None = None, colour: str | None = None) -> dict:
    """The blueprint entry of one model.

    x-role      the role it plays in the game
    x-kind      character, vehicle, building, prop or nature
    x-height    real height in metres
    x-size      the size the words give, which its height follows: ["tall", 4.0], ["wide", 0.25] or ["most", 0.35], see cast_flat
    x-long      a flat thing: how long its longest side is; x-lay "flat" or "upright" when it has to be turned
    x-animated  true for a character the animation clips fit on
    x-atlas     id of the texture entry it is painted with (see assets_for)
    x-looks-of  the role this is another look of
    x-dye       what of its clothes and hair is painted over, [["jumper", "green"]], in a copy of the picture "x-dye-from"
    x-wears     hair and face that are sold beside somebody, hung on by the import, see cast_hair
    x-seen      how somebody looks, in a few words; x-differs what of the wish he is not: "age", "sex", "calling",
                "colour:jumper:green:blue"; x-asked, x-instead, x-shape the same for things, see cast_tell
    x-line      one of several that one line of the cast names: {"name", "about", "look", "called"}
    x-animal    an animal: no human skeleton, `animal_models` makes the model from x-body and x-clips

    `colour` (green, sand, grey, black) repaints models that come in several colours.
    """
    pack_id, member = candidate["pack_id"], candidate["member_path"]
    kind = candidate.get("kind") if candidate.get("kind") in KINDS else "prop"
    facts = read_facts(pack_id, member)
    animal = animals.BY_NAME.get(candidate.get("animal") or "")
    if animal:
        kind, height, animated = "character", height or animal.height, True
    if animated is None:
        animated = kind == "character" and bool(facts and can_move(facts))
    role = _role({"role": role})
    entry = {
        **_entry(f"AST-{role}", candidate.get("name") or role, "model", pack_id, member, engine),
        "x-role": role, "x-kind": kind,
        "x-height": round(float(height), 2) if height else real_height(pack_id, kind, facts),
        "x-animated": bool(animated),
    }
    if facts and kind in ("prop", "building", "nature") and not height and not candidate.get("height"):
        entry |= cast_flat.entry(real_size(pack_id, kind, facts), str(candidate.get("lay") or ""))
    texture = _texture_of(candidate, colour)
    if texture:
        entry["x-atlas"] = _texture_asset(pack_id, texture, engine)["id"]
        if candidate.get("dye"):
            entry |= {"x-dye": [list(each) for each in candidate["dye"]], "x-dye-from": texture}
    if kind == "character" and not animal:
        wears = candidate.get("wears")
        if wears is None and (seen := cast_seen.person(pack_name(pack_id), member.rsplit("/", 1)[-1].rsplit(".", 1)[0])):
            piece = cast_hair.wig(pack_id, seen, None, role)          # somebody of the background
            wears = cast_hair.entry(pack_id, member, piece, cast_hair.greyed(seen, piece), seen.woman)
        entry |= {"x-wears": wears} if wears else {}
    if candidate.get("looks_of"):
        entry["x-looks-of"] = candidate["looks_of"]
    if animal:
        source = animals.SOURCES[animal.source]
        look = min(int(candidate.get("look") or 0), len(animal.bodies) - 1)
        entry |= {"x-animal": candidate["animal"], "x-moves": animal.moves, "x-body": animals.body_parts(animal, look),
                  "x-clips": source.clips}
        if source.turn is not None:
            entry["x-turn"] = source.turn
        if source.flap:
            entry["x-flap"] = source.flap
        if animal.white or candidate.get("white"):
            entry["x-white"] = animals.texture(animal, look)
    return entry


def _clips(model: dict, number: int, engine: str) -> list[dict]:
    """Idle, walk and run for one character.

    The clip's own name says which it is. The id must not contain the role: a "grunt"
    would read as a run clip.
    """
    words = set(_words(model["dex"]["member_path"].rsplit("/", 1)[-1]))
    rig = "female" if words & {"female", "girl", "woman", "queen", "princess"} else "male"
    return [{**_entry(f"AST-clip-{number:02d}-{action}", f"{action.capitalize()} movement",
                      "animation", pack_id, member, engine), "x-role": f"{model['x-role']}_{action}"}
            for action, (pack_id, member) in data.CLIPS[rig].items()
            if (pack := open_pack(pack_id)) is None or member in pack.members]


def _ground_name(text: str, choice: Choice) -> str:
    """What the ground of the whole game is: what the setting names first, else what suits the theme."""
    text = _phrase(text)
    usual = data.THEMES[choice.themes[0]].ground if choice.themes else "grass"
    said = [(text.find(f" {word} "), name) for name, (words, _, _) in data.GROUNDS.items()
            for word in words.split() if f" {word} " in text]
    name = min(said)[1] if said else usual
    return usual if name == "grass" and usual == "dry grass" else name


def setting_of(template: dict, *, maps: bool = True) -> str:
    """What the template says about its world; `maps` = ask its maps when that is too little."""
    world, idea = template.get("world") or {}, template.get("idea") or {}
    text = ". ".join(str(text) for text in (
        world.get("setting"), idea.get("pitch"), idea.get("genre"), idea.get("one_line")) if text)
    said = _phrase(text)
    if maps and max(sum(says in said for says in phrases) for phrases in _THEME_SAYS.values()) < 2:
        # Too little to tell the kind of world: the maps know more ("The Old Hospital").
        text = ". ".join([text, *(f"{row.get('name') or ''}. {row.get('about') or ''}" for row in world.get("maps") or []
                                  if isinstance(row, dict))])
    return text


def cast_of(template: dict) -> list[dict]:
    return [item for item in (template.get("cast") or {}).get("items") or [] if item]


def assets_for(template: dict, engine: str, *, count: int | None = None, conn=None) -> list[dict]:
    """Every asset the importer needs for this template: models, textures, clips and sounds.

    A model already chosen in the template (cast item "asset") is kept; the rest of the cast
    is picked. Around it comes the world: scenery (`count` pieces, or as many as a game of
    this size needs), things, ground and horizon of every map, and background life. The
    first texture is the one most models use; the last one is the main ground.
    """
    import cast_world        # it builds on this module

    template = cast_languages.in_english(template)
    brought = table_game.brings(template)        # the finished table has its own board, pieces and cards
    items, belongs = _in_lines([item for item in cast_of(template) if _is_candidate(item.get("asset")) or not brought(item)])
    setting = setting_of(template)
    chosen = {_role(item): item["asset"] for item in items if _is_candidate(item.get("asset"))}
    picked = pick(items, setting=setting, conn=conn, chosen=chosen)
    looks = more_looks(items, picked, setting=setting, conn=conn)
    world = cast_world.around(template, [*picked.values(), *looks], engine, count=count, conn=conn)
    lines = {_role(item): item["x-line"] for item in items if item.get("x-line")}

    wants = {_role(item): _want(item) for item in items}
    cast = [({**candidate, "role": role, **({"line": lines[role]} if role in lines else {}), **({"looks_of": belongs[role]} if role in belongs else {})}, wants[role].colour or ("sand" if wants[role].enemy else "green"))
            for role, candidate in picked.items() if candidate]
    catalogue, choice = _catalogue(conn), _choose_packs(setting, items)
    by_role = {_role(item): item for item in items}
    for candidate, _ in cast:                    # the knight gets his sword into the hand
        held = cast_hands.for_role(by_role[candidate["role"]], candidate, list(choice.weights), catalogue, choice.era)
        candidate |= {"holds": held} if held else {}
        said = by_role[candidate["role"]]
        lay = cast_flat.way(wants[candidate["role"]].thing, f"{said.get('look') or ''}. {said.get('about') or ''}")
        candidate |= {"lay": lay} if lay else {}
    cast += [(each, wants[each["looks_of"]].colour or ("sand" if wants[each["looks_of"]].enemy else "green")) for each in looks]
    models, textures, clips, movers = [], {}, [], 0
    for candidate, colour in cast + [(each, None) for each in world.things]:
        model = {**to_asset(candidate, candidate["role"], engine, colour=colour, height=candidate.get("height")),
                 **candidate.get("more", {}), **({"x-note": candidate["note"]} if candidate.get("note") else {}),
                 **({"x-holds": candidate["holds"]} if candidate.get("holds") else {}),
                 **({"x-line": candidate["line"]} if candidate.get("line") else {}),
                 **{f"x-{key}": candidate[key] for key in ("seen", "differs", "asked", "said", "instead", "shape") if candidate.get(key)}}
        rule = cast_flat.wished(by_role[candidate["role"]]) if candidate["role"] in by_role else None
        facts = read_facts(candidate["pack_id"], candidate["member_path"]) if rule else None
        if rule and facts and max(facts.size):
            size, now = facts.size, model["x-height"]
            model |= {"x-size": list(rule), "x-height": round(max(cast_flat.high(rule, size, now), 0.01), 2)}
            if model.get("x-long"):
                model["x-long"] = round(rule[1] if rule[0] != "most" else min(model["x-long"], rule[1]), 3)
        models.append(model)
        texture = _texture_of(candidate, colour)
        if texture:
            entry = _texture_asset(candidate["pack_id"], texture, engine)
            textures.setdefault(entry["id"], entry)
        if model["x-animated"] and not model.get("x-animal"):
            movers += 1
            clips += _clips(model, movers, engine)
    uses = Counter(model.get("x-atlas") for model in models)
    painted = sorted(textures.values(), key=lambda entry: -uses[entry["id"]])
    assets = models + painted + world.grounds + clips
    if engine == "bevy":                         # finished models of the look they chose; only its importer knows them
        import cast_real                         # it builds on this module

        assets = cast_real.dress(template, assets, choice.themes)
    cast_colour.keep()
    return assets + _sounds(template, engine, assets)


def _sounds(template: dict, engine: str, assets: list[dict]) -> list[dict]:
    """The sounds that go with these models. A game without them still works."""
    try:
        import sound_finder
        return sound_finder.sounds_for(template, engine, assets=assets)
    except Exception:                                            # noqa: BLE001 - said in the log, never in the way
        _log.exception("no sounds for this game")
        return []


# What becomes of something without a model: when others were found, and when there is none at all.
NEAREST = "The nearest model of the list plays it at another size or colour, or the game does without it"
SHAPES = "No model at all was found, so shapes that wear a picture stand for it"


def missing(template: dict, assets: Iterable[dict]) -> list[dict]:
    """What of the template has no model, or not the one it asks for, each with a plain sentence.

    {"role", "name", "why"}; with "got" (the name of the model) when something stands in for it, and
    with an empty role for background life DEX does not own.
    """
    template = cast_languages.in_english(template)
    models = {str(asset.get("x-role")): asset for asset in assets if asset.get("type") == "model"}
    listed = any(asset.get("x-use") not in ("life", "backdrop") for asset in models.values())
    instead = NEAREST if listed else SHAPES
    out, brought = [], table_game.brings(template)
    for item in cast_of(template):
        role, name = _role(item), cast_languages.title(item)
        if role not in models and cast_people.unseen(item) or brought(item):
            continue                                 # nobody is seen there, so nobody is missing; and the finished table brings its own cards
        if role in models:
            if models[role].get("x-note"):
                out.append({"role": role, "name": name, "got": models[role].get("name"), "why": models[role]["x-note"]})
            continue
        said = animal_of(item)
        why = (f"DEX owns no living {said.word} that moves." if said else f"DEX found no model that fits {name}.")
        out.append({"role": role, "name": name, "why": f"{why} {instead} until you choose another model."})
    known = {row["name"].lower() for row in out}
    for line in (template.get("world") or {}).get("life") or []:
        for said in animals.in_text(str(line)):
            if said.animal is None and said.word not in known:
                known.add(said.word)
                out.append({"role": "", "name": said.word,
                            "why": f"DEX owns no living {said.word} that moves: the background is without it, nothing else plays it."})
            elif said.animal and animals.name(said.animal) in places.SMALL_FLYERS and said.word not in known:
                known.add(said.word)
                out.append({"role": "", "name": said.word,
                            "why": f"Nothing in the background flutters by itself: a {said.word} is there only where the game code lets one fly."})
    return out


def lacks(template: dict, assets: Iterable[dict]) -> list[str]:
    """`missing` as lines for whoever plans and writes the game."""
    return [f"{row['role'] or 'background'}: {row['why'].replace(' until you choose another model', '')}" for row in missing(template, assets)]


def _is_candidate(value: object) -> bool:
    return isinstance(value, dict) and bool(value.get("pack_id") and value.get("member_path"))
