"""Things without a height: cards, rugs, papers, signs that lie on the ground, posters on a wall.

They are measured by their longest side, never by how high they are, and they lie or hang as the game needs
them, however the artist left them in the file.
"""

from __future__ import annotations

import re

import cast_wish

STANDS = ("over", "back", "face", "on-left", "on-right")      # how a model lies in its file that has to be stood on its foot, see cast_fetch
FLAT = 0.03                   # thinner than this part of its longest side, a thing is flat
_LIES = {"playing card", "rug", "carpet", "doormat", "paper", "letter", "map", "newspaper", "photo", "puzzle piece", "tile", "manhole", "trapdoor", "pressure plate"}
_HANGS = {"poster", "painting", "picture", "mirror", "tapestry", "notice", "calendar"}
_LYING = re.compile(r"\b(?:lying|lies|laid|flat) (?:flat |down )?(?:on|in|across) (?:the |its |a )?(?:floor|ground|table|back|road|grass|deck)\b|\bon the (?:floor|ground)\b|\bliegt (?:auf|am)\b", re.I)
_HANGING = re.compile(r"\b(?:hang(?:s|ing)?|hung|pinned|nailed) (?:\w+ ){0,2}(?:on|to|from|at) (?:the |a )?(?:wall|door|board|post)\b|\bon the wall\b|\ban der wand\b", re.I)


def way(thing: str, text: str = "") -> str:
    """"flat" for what lies, "upright" for what hangs, "" when its file has it right."""
    if _HANGING.search(text):
        return "upright"
    if thing in _LIES or _LYING.search(text) and thing in ("sign", "banner", "flag", "poster", "picture", "painting", "book"):
        return "flat"
    return "upright" if thing in _HANGS else ""


def entry(size: tuple[float, ...], lay: str) -> dict:
    """What the entry of a flat thing says: how long it is, how it lies and how high that makes it. {} for everything else."""
    longest, thin = max(size, default=0.0), min(size, default=0.0)
    stands = longest > 0 and size[2] > FLAT * longest
    lay = lay if thin <= 0.2 * longest else ""       # a sign on a heavy foot is not turned
    if longest <= 0 or stands and not lay:
        return {}
    height = max(thin, 0.01) if lay != "upright" else size[2] if stands else size[1]
    return {"x-long": round(longest, 3), "x-height": round(height, 2), **({"x-lay": lay} if lay else {})}


_NOT_ITS_SIZE = re.compile(r"\b(?:jump|leap|fl(?:y|ies|oats?)|climb|walls?|fences?|throws?|reach|falls?|above|over|up to|distance|away|every|within)\w*\b[^.;,]{0,40}$", re.I)
GOODS = 0.35                  # metres: what one picks up, carries home or sells is no longer than this
GIANT = 2.6                   # metres: a giant of a man, when nobody says how tall
_LIKE = {"person": 1.8, "man": 1.8, "woman": 1.7, "human": 1.8, "adult": 1.8, "child": 1.2, "horse": 2.2, "cow": 1.55, "dog": 0.7, "cat": 0.35, "house": 7.0}
_AS_TALL = re.compile(rf"\b(?:tall|high|big|large) as (?:an? )?(?:real |grown |normal )?({'|'.join(_LIKE)})\b", re.I)
_GIANT = re.compile(r"\b(?:giant|gigantic|enormous) (?:\w+ ){0,2}?(?:m[ae]n|wom[ae]n|cook|chef|butcher|guard|warrior|knight|farmer|person)\b", re.I)
_BOX = re.compile(r"^(?:an? |the )?(?:\w+ )?(?:small|little|tiny) (?:\w+ )?(?:box|casket)\b", re.I)
_SMALL_SHIP = re.compile(r"(?:an? )?(?:small|little|tiny) (?=[\w ]*\b(?:wooden|pirate|sailing|galleon)\b)(?:\w+ ){0,3}(?:ship|galleon)\b", re.I)          # beside the big one of the enemy it has to look small
_BELL = re.compile(r"\b(?:small|little|tiny|hand) (?:\w+ )?bell\b", re.I)          # one for a table or a hand, not for a tower
_GOODS = re.compile(r"\b(?:collect|pick(?:ed)? up|gather|carry|sell|buy|trade|steal|eat)\w*\b", re.I)


# What may be longer than a street: the carrier of 300 metres.
_VAST = re.compile(r"\b(?:\w*ships?|carriers?|(?:space )?stations?|planets?|moons?|asteroids?|mountains?|volcano|skyscrapers?|towers?|islands?|\w*schiffe?|\w*berge?|\w*turm)\b", re.I)


def wished(item: dict) -> tuple[str, float] | None:
    """The size the words give: ("tall", 4.0) for "four metres tall", ("wide", 0.25), ("most", 0.35) for goods that are carried."""
    for text in (str(item.get("look") or ""), str(item.get("about") or "").split(".")[0]):
        metres, way_ = cast_wish.measure(text)
        if metres and 0.01 <= metres <= (1000 if _VAST.search(f"{item.get('name') or ''} . {text}") else 80) and not _NOT_ITS_SIZE.search(text[:cast_wish.measured_at(text)]):
            return way_, metres
    if like := _AS_TALL.search(f"{item.get('look') or ''} . {item.get('english') or ''}"):
        return "tall", _LIKE[like[1].lower()]
    if _GIANT.search(f"{item.get('name') or ''} . {item.get('look') or ''} . {item.get('english') or ''}"):
        return "tall", GIANT
    if _BOX.search(f"{item.get('name') or ''} . {item.get('look') or ''}"):
        return "most", GOODS
    if _SMALL_SHIP.match(str(item.get("look") or "").strip()):
        return "most", 16.0
    if _BELL.match(str(item.get("look") or "").strip()) or _BELL.search(str(item.get("name") or "")):
        return "most", 1.0
    return ("most", GOODS) if item.get("x-line") and _GOODS.search(str(item.get("x-for") or "")) else None


def high(rule: tuple[str, float], size: tuple[float, ...], now: float) -> float:
    """How high it has to be for that. `size`: across, deep, high as its file has it; `now`: how high it would be else."""
    what, metres = rule
    across = max(size[0], size[1], 1e-6)
    if what == "tall" or not size[2]:
        return metres if what == "tall" else now
    if what == "wide":
        return metres * size[2] / across
    return now * min(1.0, metres / max(now * across / size[2], now, 1e-6))


def measures(asset: dict) -> dict | None:
    """What the normaliser has to know about it; None for things with a height."""
    out = {}
    if asset.get("x-long"):
        out["longest"] = float(asset["x-long"])
    if asset.get("x-lay") in ("flat", "upright", *STANDS):
        out["lay"] = str(asset["x-lay"])
    return out or None
