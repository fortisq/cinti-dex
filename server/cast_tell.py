"""What the owner hears about the models: only what they would notice, in their words, never the name of a file.

"I have no boy with a green jumper; Pip is a boy with a blue one." Another haircut or another chair
is not worth a sentence; a wrong age, another calling, a square table for a round one are.
"""

from __future__ import annotations

import re
from typing import Iterable

import cast_wish
import cast_who

MOST = 3                      # sentences; whoever reads ten of them reads none
_YOU = re.compile(r"^(?:you|du|player|the player|yourself|hero|the hero)$", re.I)
_YOU_THE = re.compile(r"^(?:you|du),? (?:the|an?|der|die|das|ein|eine) (.+)", re.I)
_MANY = re.compile(r"(?<![s'])s$|\b(?:people|men|women|children|crowd)$", re.I)
_PLURAL = {"trousers", "boots", "shorts", "overalls", "clothes"}


def name(item: dict) -> str:
    """How it stands inside a sentence: "you", "your tank", "the old owner", "Pip"."""
    text = re.sub(r"\s+", " ", str(item.get("name") or item.get("role") or "")).strip()
    if _YOU.match(text) or _YOU_THE.match(text):
        return "you"
    return text[:1].lower() + text[1:] if re.match(r"(?:your|the|my|our|an?)\b", text, re.I) or _is_many(item, text) else text


def _is_many(item: dict, text: str) -> bool:
    count = item.get("count") if isinstance(item.get("count"), int) else 0
    return bool(_MANY.search(text)) and (count != 1)


def _with(article: str, word: str) -> str:
    return f"{'an' if word[:1].lower() in 'aeiou' else 'a'} {word}" if article else word


def _garment(colour: str, family: str, one: bool = False) -> str:
    if one:
        return f"{colour} ones" if family in _PLURAL else f"a {colour} one"
    return f"{colour} {family}" if family in _PLURAL else _with("a", f"{colour} {family}")


def _called(item: dict, asset: dict, wish: cast_wish.Person) -> str:
    """Whom they asked for, in their own word: "old postman", never "courier"."""
    said, asked = str(asset.get("x-said") or ""), str(asset.get("x-asked") or "")
    if said and asked not in cast_who.EVERYBODY and not re.search(r"\b(?:man|woman|boy|girl)\b", said):
        age = wish.age if wish.age in ("old", "young") and wish.age not in said else ""
        return f"{age} {said}".strip()
    return cast_who.called(wish, asked).split(" ", 1)[1]


def _in_clothes(seen: str) -> str:
    """ "in grey armour", out of "a young knight with blonde hair, grey armour and blue scarf"; "in other clothes" when nobody knows them."""
    parts = re.split(r", | and ", seen.partition(" with ")[2])
    garment = next((part for part in parts if part and not part.endswith("hair") and cast_wish._wears(part)), "")
    if not garment:
        return "in other clothes"
    plain = garment.split()[-1] in _PLURAL | {"armour", "trousers"}
    return f"in {garment}" if plain else f"in {_with('a', garment)}"


def _person(item: dict, asset: dict) -> str:
    """The sentence about one person, "" when nobody would notice anything."""
    differs = [str(each) for each in asset.get("x-differs") or []]
    if not differs:
        return ""
    wish = cast_wish.person(item, calling=str(asset.get("x-asked") or ""))
    who = _called(item, asset, wish)
    got = str(asset.get("x-seen") or "").split(" with ")[0] or "somebody else"
    paint = next((each.split(":") for each in differs if each.startswith("colour:")), None)
    if {"age", "sex", "calling"} & set(differs):
        if "age" in differs and wish.age == "child":
            got = f"{got} made small"
        elif not {"age", "sex"} & set(differs) and wish.woman is not None:      # the right person in the clothes of another calling
            got = f"{cast_who.called(wish)} {_in_clothes(str(asset.get('x-seen') or ''))}"
        return _sentence(item, who, got)
    if paint:
        _, family, asked, real = paint
        have = "hair" if family == "hair" else family
        asked_for = f"{who} with {asked} hair" if have == "hair" else f"{who} with {_garment(asked, have)}"
        return _sentence(item, asked_for, f"{got} with {real} hair" if have == "hair" else f"{got} with {_garment(real, have, True)}")
    return ""


def _sentence(item: dict, asked: str, got: str) -> str:
    called = name(item)
    if called == "you":
        return f"I have no {asked}; you are {got}."
    if _is_many(item, str(item.get("name") or "")):
        return f"I have no {asked}; for {called} I took {got}."
    return f"I have no {asked}; {called} is {got}."


def _thing(item: dict, asset: dict) -> str:
    asked, instead = str(asset.get("x-said") or asset.get("x-asked") or ""), str(asset.get("x-instead") or "")
    if not asked:
        return ""
    # "I have no brown goat; Bessie is a white one."
    if found := next((str(each).split(":") for each in asset.get("x-differs") or [] if str(each).startswith(("colour:coat:", "colour:thing:"))), None):
        return _sentence(item, f"{found[2]} {asked}", _with("a", f"{found[3]} one"))
    sails = re.search(r"\b(black|red|blue|green|purple|yellow|dark) sails?\b", str(item.get("look") or ""), re.I) if str(asset.get("x-asked")) in ("ship", "longship") else None
    if sails and not asset.get("x-dye"):             # all the sailing ships of the shelf have light ones
        return _sentence(item, f"{asked} with {sails[1].lower()} sails", "one with cream sails")
    if asset.get("x-shape"):                         # "round:square"
        wanted, real = str(asset["x-shape"]).split(":")
        return _sentence(item, f"{wanted} {asked}", _with("a", f"{real} one"))
    return _sentence(item, asked, _with("a", instead)) if instead and instead != asked else ""


def sentences(cast: Iterable[dict], assets: Iterable[dict], *, most: int = MOST) -> list[str]:
    """One sentence for everybody and everything people would miss, the people first."""
    items = {str(item.get("role") or ""): item for item in cast}
    people, things = [], []
    for asset in assets:
        if asset.get("type") != "model" or asset.get("x-use"):
            continue
        role, first = str(asset.get("x-role") or ""), str(asset.get("x-looks-of") or "")
        line = asset.get("x-line") or {}
        item = items.get(role) or (items.get(first) if line else None)
        if not item:
            continue
        if line:                                     # "Rosa, the baker" out of "Rosa, Finn and Mara"
            called = str(line.get("called") or line.get("name") or "")
            item = {**item, **line, "name": item.get("name") if called == item.get("name") else called, "count": 1 if called != item.get("name") else item.get("count")}
        text = _person(item, asset) if asset.get("x-kind") == "character" and not asset.get("x-animal") else _thing(item, asset)
        if text:
            (people if asset.get("x-kind") == "character" else things).append(text)
    return list(dict.fromkeys([*people, *things]))[:most]
