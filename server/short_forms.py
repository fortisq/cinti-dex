"""One thing, two names: what a program writes short ("aa") and a person writes out ("anti-air"), and the other way round.

A trailer was refused "Blow up the enemy anti-air" over a scene in which the game itself said "enemy aa is destroyed". Only whole
words count: "aa" is found in `enemy_aa` and never inside another word. A short form that means two things in games ("sub", "mp",
"civ") is not in the table.
"""

from __future__ import annotations

import re
from functools import lru_cache

import round_facts as rf

# The first of a row stands for all of them. Where people have a word of their own for the thing, that is it.
_ROWS = (
    ("anti-air", "aa", "aaa gun", "antiair", "anti aircraft", "antiaircraft", "air defence", "air defense", "flak", "sam site", "sam launcher", "sam battery"),
    ("carrier", "apc", "armoured personnel carrier", "armored personnel carrier", "personnel carrier", "troop carrier"),
    ("infantry fighting vehicle", "ifv"),
    ("tank", "mbt", "main battle tank", "battle tank"),
    ("drone", "uav", "unmanned aerial vehicle", "quadcopter"),
    ("helicopter", "heli", "helo", "chopper"),
    ("people", "npc", "non player character", "person"),
    ("headquarters", "hq", "headquarter", "head quarters"),
    ("machine gun", "mg", "hmg", "lmg"),
    ("artillery", "arty"),
    ("robot", "bot"),
    ("vehicle", "veh"),
    ("health", "hp", "hit points"),
    ("mana", "mana points"),
    ("ammo", "ammunition"),
    ("experience", "xp", "exp", "experience points"),
    ("damage", "dmg"),
    ("attack", "atk"),
    ("level", "lvl"),
    ("points", "pts"),
    ("ufo", "flying saucer"),
    ("goalkeeper", "goalie"),
)
# What is one thing although it has two words is one word while it is compared.
_ONE = {first: re.sub(r"\W", "", first) for first, *_ in _ROWS if first in ("anti-air", "infantry fighting vehicle")}
_READ = {rf.stem(word): first for first, word in _ONE.items()}


def _pattern(form: str) -> str:
    return r" ".join(re.findall(r"\w+", form)) + r"(?:e?s)?"


_FORMS = {" ".join(re.findall(r"\w+", form)): _ONE.get(row[0], " ".join(re.findall(r"\w+", row[0]))) for row in _ROWS for form in row}
_FIND = re.compile(r"\b(?:" + "|".join(sorted(map(_pattern, _FORMS), key=len, reverse=True)) + r")\b")


def _instead(found: re.Match) -> str:
    said = found[0]
    return next(_FORMS[form] for form in (said, said[:-1], said[:-2]) if form in _FORMS)


@lru_cache(maxsize=8192)
def same(text: str) -> str:
    """The words of a text, a key or a name in small letters, every short form and every long one as the one word for the thing."""
    plain = re.sub(r"(?<![^\W_])([A-Z]{2,5})s(?![^\W_])", r"\1", str(text))        # "APCs", "NPCs"
    return _FIND.sub(_instead, " ".join(rf.words(plain)))


@lru_cache(maxsize=8192)
def stems(text: str) -> frozenset[str]:
    """As round_facts.stems, but "aa" and "anti-air" give the same."""
    return rf.stems(same(text))


def readable(stem: str) -> str:
    return _READ.get(stem, stem)
