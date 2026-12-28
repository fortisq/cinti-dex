"""What the owner wants ON a page, read out of his line about it: "Garage: engine and tyres with price and three steps, your money".

``hud_plan`` knows which pages there are. Here is what stands on them: the things that can be bought, the buttons he names, and which of
the pieces of his line are nowhere on the page (``missing``), so that a garage that sells no tyres is not called done.
Only short lists are read. A long sentence says how something works, and nobody can tell by words alone whether a page does it.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

import hud_wishes

_BUTTONS = re.compile(r"^(?:and |und )?(?:with |mit )?(?:the |den |die )?(?:buttons?|knöpfen?)\b:?\s*", re.I)
_PRICES = re.compile(r"\b(?:prices?|costs?|preis(?:en?)?|kosten|kostet)\b", re.I)
_TO_BUY = re.compile(r"^(?:(?:each|all|and|both|jede\w*|alle) )?(?:with|mit)\b|^(?:your|the|dein\w*|das) (?:money|coins?|gold|chips|geld)$", re.I)
_CHOICE = re.compile(r"\b(?:choose|pick|select|wähle\w*) (?:how |wie |which |the |your )?([^()]{3,60}?) \(([^()]+)\)|\b(?:strength|stärke|difficulty)\b([^()]{0,40})\(([^()]+)\)", re.I)
# The same thing in the words of the owner and in those of a page.
_SAME = (("again", "restart", "retry", "nochmal", "neu"), ("course", "track", "strecke", "map"), ("money", "coin", "gold", "credit", "geld", "chip", "cash"), ("won", "win", "victory", "sieg", "winner", "gewonnen"),
         ("lost", "lose", "defeat", "verloren"), ("quit", "exit", "leave", "beenden"), ("go", "continue", "resume", "weiter"), ("lap", "runde"), ("tyre", "tire", "wheel", "reifen"),
         ("name", "names"), ("picture", "image"), ("easy", "beginner"), ("computer", "strength", "strong", "difficulty", "gegner"))
# What a page says by its title or in a sentence, or how something works: no thing that could be missing.
_NO_THING = re.compile(r"\b(?:when|if|that|which|who|whether|wenn|dass|weil|wer|nobody|always|reason|sentence|ending|ende|enden|grund|steht dort)\b|^(?:ist|hat|is|has) |^you or \w+$", re.I)
_NO_WORD = set("""the a an of and or your my its their each with for from in on at to that which who whom how many much so far one two three four five six page screen menu button buttons
short sentence says line name game picture pictures small needed need took takes used you it is are was were be been have has had can still already below under above there here
der die das den dem des ein eine einen einem und oder mit für von zu zum zur im am auf dein deine deinen deinem wie viele wer was ist sind hat noch mal seite bild knopf knöpfe
same both beide beiden dort steht stehen kurz kurzer satz schon dazu darunter first then also both all every after before when while not only sign""".split())


def pieces(tail: str) -> list[str]:
    """ "engine and tyres with price and three steps, your money" -> the short things of a list; [] for sentences."""
    first = re.split(r"(?<=[a-zäöüß)])\.\s+(?=[A-ZÄÖÜ])", " ".join(str(tail or "").split()))[0].strip(" .")
    rows = [_BUTTONS.sub("", row).strip(" .\"“”„'") for row in re.split(r"\s*[,;]\s*(?:and\s+|und\s+|or\s+|oder\s+)?|\s+(?:and|und)\s+(?=(?:the |den |die |dazu )?(?:buttons?|knöpfen?)\b)", first)]
    return [row for row in rows if row]


def buttons(rows: list[str]) -> list[str]:
    """ "the name of the game, your ship, and the buttons Play, Settings and Quit": what the buttons are begins with that word."""
    begin = next((number for number, row in enumerate(rows) if _BUTTONS.match(row)), None)
    return rows if begin is None else [_BUTTONS.sub("", rows[begin]), *rows[begin + 1:]]


def goods(tail: str) -> list[str]:
    """The things a page sells, when the line says that they have prices: "seeds, animal feed, a new hammer, with prices"."""
    if not _PRICES.search(tail):
        return []
    out = []
    for row in pieces(tail):
        if _TO_BUY.search(row):
            continue
        name = re.split(r"\b(?:with|each|for|mit|je|für)\b", row, maxsplit=1, flags=re.I)[0]
        for part in re.split(r"\s+(?:and|und|&)\s+", name):
            part = re.sub(r"^\s*(?:a|an|the|your|ein\w*|der|die|das|dein\w*)\s+", "", part.strip(), flags=re.I)
            if part and len(part.split()) <= 3 and re.fullmatch(r"[^\W\d_][\w' -]*", part) and not _PRICES.search(part):
                out.append(part[:1].upper() + part[1:])
    return list(dict.fromkeys(out))[:6] if len(out) > 1 else []


def steps(tail: str) -> int:
    """ "with price and three steps" -> 3."""
    found = re.search(rf"\b({hud_wishes._N}) (?:steps?|levels?|stages?|stufen)\b", tail, re.I)
    return hud_wishes.number(found[1]) if found else 0


def choice(tail: str) -> tuple[str, list[str]] | None:
    """ "choose how strong the computer is (easy, normal, hard)" -> ("Computer", ["Easy", "Normal", "Hard"])."""
    found = _CHOICE.search(tail)
    if not found:
        return None
    options = [part.strip()[:1].upper() + part.strip()[1:] for part in re.split(r"\s*,\s*(?:or |oder |and |und )?|\s+(?:or|oder)\s+", found[2] or found[4]) if part.strip()]
    if not 2 <= len(options) <= 4 or any(len(part.split()) > 2 for part in options):
        return None
    about = found[1] or found[3] or ""
    noun = re.search(r"\b(computer|enem(?:y|ies)|opponents?|rivals?|others|gegner|bot)\b", about, re.I)
    return (noun[1].capitalize() if noun else "Stärke" if hud_wishes.is_german(tail) else "Strength"), options


def rules(template: dict) -> list[str]:
    """The rules of a game in the owner's own short sentences: how one wins, how one loses, what one does. [] when he wrote none that fits a line."""
    play = template.get("play") or {}
    told = [str(play.get("win") or ""), *(str(row) for row in play.get("loop") or []), str(play.get("lose") or "")]
    rows = [part.strip() for text in told for part in re.split(r"(?<=[.!?])\s+", " ".join(text.split())) if part.strip()]
    rows = [row.rstrip(".") for row in rows if 3 <= len(row.split()) and len(row) <= 64]
    return list(dict.fromkeys(rows))[:6] if len(rows) > 1 else []


_WITH = re.compile(r"\b(?:each |all |je )?(?:with|mit) (?:a |an |the )?(?:prices?|preis\w*|pictures?|bild\w*)\b.*$", re.I)


def _stem(word: str) -> str:
    return word[:max(4, len(word) - 2)] if len(word) > 4 else word.rstrip("s") if len(word) > 3 else word


def _said(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for key, part in value.items():
            if key in ("title", "text", "line", "name", "value", "note", "id", "icon", "price", "goal") and isinstance(part, (str, int, float)):
                yield str(part).replace("_", " ")
            elif isinstance(part, (dict, list)):
                yield from _said(part)
    elif isinstance(value, list):
        for part in value:
            yield from [part.replace("_", " ")] if isinstance(part, str) else _said(part)


def missing(tail: str, screens: list[dict], everywhere: list[dict], host_does) -> list[str]:
    """The pieces of a line about a page that are nowhere on it, in the owner's words. ``everywhere``: all pages, for what is a button to
    another page. ``host_does``: hud_plan.the_host_does."""
    there = {word for screen in screens for text in _said(screen) for word in re.findall(r"[^\W\d_]+", text.lower())}
    names = {word for screen in everywhere for word in re.findall(r"[^\W\d_]+", f"{screen.get('title') or ''}".lower())}
    has_price = any(item.get("price") for screen in screens for item in screen.get("items") or [])
    cards = sum(item.get("type") == "card" for screen in screens for item in screen.get("items") or [])
    out = []
    for piece in pieces(tail):
        plain = re.sub(r"^(?:each|all|every|jede\w*|alle) (?:of them )?(?:with|mit) (?:(?:its|their|your|a|the|ihre\w*|dein\w*) )?", "", re.sub(r"\([^)]*\)", " ", piece).strip(), flags=re.I)
        plain = _WITH.sub(" ", plain).strip()
        if len(plain.split()) > 6 or host_does(plain) or _NO_THING.search(plain):
            continue
        for part in re.split(r"\s+(?:and|und)\s+(?!\w+ (?:is|are|ist|sind)\b)", plain):
            words = [word for word in re.findall(r"[^\W\d_]+", part.lower()) if word not in _NO_WORD and len(word) > 2]
            if not words or host_does(part.strip()) or all(_PRICES.fullmatch(word) for word in words):
                continue
            hits = [word for word in words if any(other.startswith(_stem(word)) for other in there | names)
                    or any(word.rstrip("s") in row and any(other.rstrip("s") in row for other in there) for row in _SAME)]
            if "best" in words and "best" not in there:           # "your best time": a time alone is another number
                hits = []
            count = re.search(rf"\b({hud_wishes._N}) (?:\w+ )?\w+s?\b", part, re.I)
            if 2 * len(hits) < len(words) and not (count and 1 < hud_wishes.number(count[1]) <= cards):         # "the three battlefields": three cards
                out.append(" ".join(part.split()))
        if _PRICES.search(piece) and not has_price:
            out.append("prices")
    return list(dict.fromkeys(out))
