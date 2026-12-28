"""What somebody of the cast carries in the right hand: the sword of the knight, the axe of the woodcutter.

Packs sell a fighter and his sword as two models. `for_role` finds the one the template speaks of,
or the one his calling has; the import hangs it into his hand (character_gear). Soldiers with
rifles are not its business, they get theirs from their own pack.
"""

from __future__ import annotations

import re

import character_gear
from cast_files import pack_name, read_facts

# what the template says -> words of a file name, best first
_THINGS = (
    ("cutlass sabre saber scimitar", "cutlass sabre scimitar sword"), ("katana", "katana sword"),
    ("sword blade longsword greatsword broadsword rapier", "sword straightsword"), ("dagger knife", "dagger knife"),
    ("pickaxe pick-axe", "pickaxe"), ("axe battleaxe hatchet", "axe"), ("warhammer hammer", "hammer"), ("mace flail", "mace"),
    ("spear lance trident pike halberd", "spear halberd"), ("staff", "staff"), ("wand", "wand"),
    ("club cudgel bat", "club bat"), ("pitchfork", "pitchfork"), ("shovel spade", "shovel spade"), ("scythe", "scythe"),
    ("torch", "torch"),
)
_CALLINGS = (
    ("samurai ninja ronin", "katana sword"), ("viking barbarian dwarf executioner woodcutter lumberjack", "axe"),
    ("knight paladin crusader swordsman warrior gladiator squire guard highwayman bandit skeleton orc", "sword straightsword"),
    ("pirate buccaneer", "cutlass sabre sword"), ("wizard sorcerer mage druid", "staff"), ("blacksmith smith", "hammer"),
)
_OLD = {"past"}
_NOT = re.compile(r"scabbard|sheath|rack|stand|holder|handle|broken|head|blade|hilt|pile|stack|toy|foam|attach|collision|preset|part|display|"
                  r"guard|wall|stone|static|grip|pommel|wheel|bundle|crate", re.I)
_BARE = re.compile(r"\b(unarmed|bare hands?|empty hands?|no weapons?|fists?|hands? free|bow|crossbow|archer|gun|pistol|revolver|musket|rifle)\b", re.I)
_LONGEST = 2.6


def _wanted(item: dict, era: str | None) -> list[str]:
    said = " ".join(str(item.get(key) or "") for key in ("name", "role", "about", "look", "behaviour", "does"))
    if _BARE.search(said):
        return []
    words = set(re.findall(r"[a-z-]+", said.lower()))
    words |= {word[:-1] for word in words if word.endswith("s")}
    for says, finds in _THINGS:
        if words.intersection(says.split()):
            return finds.split()
    calling = set(re.findall(r"[a-z]+", f"{item.get('name') or ''} {item.get('role') or ''} {str(item.get('about') or '')[:60]}".lower()))
    for says, finds in _CALLINGS if era in _OLD else ():
        if calling.intersection(says.split()):
            return finds.split()
    return []


def for_role(item: dict, candidate: dict, packs: list[str], catalogue, era: str | None) -> dict | None:
    """The model for the hand: {"pack_id", "member_path", "texture"}; None = the hand stays empty."""
    if candidate.get("kind") != "character" or candidate.get("animal"):
        return None
    if character_gear.is_armed(str(item.get("role") or ""), {"name": candidate.get("name"), "dex": candidate}):
        return None
    own = pack_name(candidate["pack_id"])
    for word in _wanted(item, era):
        for pack in dict.fromkeys([own, *packs]):
            for model in sorted(catalogue.named(pack, word), key=lambda each: (len(each.stem), each.stem)):
                if not re.match(rf"SM_(Wep|Tool|Prop|Item)_(\w+_)?{word}(_Large|_Straight)?_\d+$", model.stem, re.I) or _NOT.search(model.stem):
                    continue
                facts = read_facts(model.pack_id, model.member)
                if facts and facts.texture and 0.25 < max(facts.size) < _LONGEST:
                    return {"pack_id": model.pack_id, "member_path": model.member, "texture": facts.texture}
    return None
