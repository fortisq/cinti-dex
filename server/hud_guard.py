"""Every word on the screen of a game has to mean something to a player.

``nonsense`` says what is wrong with one name on the screen: a piece of a sentence, a connecting word at its end, a number of seconds,
"example", a word that is cut, or only words for how a thing is drawn ("One short line"). It is asked for a plan, for what an AI has
designed, for a screen before it goes into a game, and for what a running game shows (``seen``). It knows the wishes of the owner and
the samples of the screen, so it needs no AI and no list of good words.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, Iterable

import hud_wishes

# No name begins or ends with these, whatever stands between: "Above person still", "For 2 seconds", "Mit der Restzeit", "Wenn er".
_JOINS = set("""and or with that which who whom whose when while if because until than as at by from for into onto of the a an is are was were be been being has have had does do did will would can could should
may might must it its they them their he she him his her you we us i there then so but nor each every those these this
und oder mit dass der die das den dem des ein eine einen einem einer eines wenn während weil bis als wie wer was wo ob ist sind war wird werden hat haben kann können soll muss er sie es wir ihr ihn ihm sich
dich dir du mich mir ich bei beim im am zum zur vom für auf aus nach vor über unter neben zwischen durch gegen ohne um sobald jede jeder jedes jedem jeden""".split())
_BEGINS_WELL = {"this", "diese", "dieser", "dieses", "the", "a", "an", "der", "die", "das", "you", "his", "her", "du", "ihr", "every", "each", "ein", "eine", "i", "we", "it", "for", "at", "by", "vor", "nach", "auf", "im", "am", "is", "are", "can", "will", "do", "bis",
                 "has", "was", "ist", "um", "über", "unter"}       # "The Quiet Village", "Der Koch", "At sea": looked at more closely below
_ENDS_WELL = {"you", "it", "him", "her", "them", "us", "me", "do", "be", "dich", "dir", "mich", "sich", "ihn", "ihr", "can", "must", "aus", "auf", "um", "vor", "nach", "this", "there", "by", "sind"}     # "Follows you", "Licht aus"
_INSIDE = re.compile(r"\b(?:that|which|whose|because|where|dass|weil|während|sobald|wenn)\b", re.I)
_ENDS_BADLY = {"above", "below", "beside", "near", "behind", "between", "über", "neben", "unter"}
_ALONE = {"you", "du", "i", "we", "it", "us", "me", "do", "ich", "wir", "can"}
# "Word Yours", "Hint Space", "Name Dad": what kind of thing it is, and then the thing. "D for joker": a key and half of what it does.
_KIND_FIRST = re.compile(r"^(?:(?i:word|words|name|hint|text|sign|label|wort|hinweis|zeichen) [A-ZÄÖÜ]|[A-Z] (?:for|to|and|für|zum|und) )")
_PLURAL = re.compile(r"\b(?:yous|thes|ands|withs|thats|whos|whens|whiles|ifs)\b", re.I)
_SECONDS = re.compile(rf"\b(?:\d+|two|three|four|five|ten|zwei|drei|vier|fünf|zehn) (?:seconds?|secs?|sekunden?)\b", re.I)
_SAMPLE = re.compile(r"\b(?:example|for instance|beispiel|placeholder|lorem|sample text|short line|kurze zeile|your text|untitled)\b", re.I)
_SHORT = {"ammo", "info", "max", "min", "temp", "min.", "max.", "exp", "gun", "win", "car", "bag"}
# Words of a page may be whole sentences; there only what never belongs on a screen is looked for.
_PAGES = re.compile(r"^(?:example|beispiel)\b|\b(?:lorem|placeholder|sample text|one short line|eine kurze zeile|your text here|untitled)\b", re.I)


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)?", str(text))


def _cut(words: list[str], wishes: str) -> str:
    """The whole word, when the last one is only the front of it: "Tanks rem" out of "Tanks remaining"."""
    last = words[-1].lower()
    if len(words) < 2 or len(last) < 3 or last in _SHORT or re.search(rf"\b{re.escape(last)}(?:s|es|n|en|e|er)?\b", wishes, re.I):
        return ""
    before = r"[\W_]+".join(map(re.escape, words[:-1]))
    found = re.search(rf"\b{before}[\W_]+({re.escape(last)}[^\W\d_]{{2,}})\b", wishes, re.I)
    return found[1] if found else ""


SIDES = {"left", "right", "front", "back", "links", "rechts", "vorn", "vorne", "hinten"}
_ASKS = {"what", "which", "whose", "how", "was", "welche", "welcher", "welches", "wessen", "wie", "wieviel"}
# The name of a number or a bar says what it is. A place in the world is a mark over it, and a moment is no name either.
_DRAWN = "it says how something is drawn, not what it is"
_WHERE = re.compile(r"^(?:above|below|beside|next to|after|before|during|while|when|at|on|in|over|under|über|unter|neben|nach|vor|beim|bei|am|im|auf|in)\b(?! (?:hand|stock|total|all|time)\b)", re.I)


def nonsense(text: str, wishes: str = "", *, of_a_value: bool = False) -> str:
    """What is wrong with this name for something on the screen, "" when it can stand there. ``wishes``: what the owner wrote.
    ``of_a_value``: it is the name of a number, a bar or a slot."""
    said = " ".join(str(text or "").split())
    words = _words(said)
    if not words:
        return ""
    low = [word.lower() for word in words]
    if len(low) == 1 and low[0] in SIDES:
        return "" if not of_a_value else "it says where, not what it is"
    if of_a_value and (low[0] in _ASKS or low == ["times"]):
        return "it is a piece of a question and not what the thing is"
    if _SAMPLE.search(said):
        return "it is a text of the example"
    if _SECONDS.search(said):
        return "it says how long something stands there, not what it is"
    if all(word in hud_wishes.SHAPES or word in _JOINS or word.isdigit() for word in low) and not (len(low) == 1 and (low[0] in _ALONE or low[0].isdigit())) \
            and not re.fullmatch(r"[\d\s./:x+%-]+", said):
        return _DRAWN if any(word in hud_wishes.SHAPES for word in low) else "it is a piece of a sentence"
    if _PLURAL.search(said) or _KIND_FIRST.match(said):
        return "it is a piece of a sentence"
    if len(low) == 1:
        return "it is a piece of a sentence" if low[0] in _JOINS | _ENDS_BADLY and low[0] not in _ALONE else ""
    if low[0] in _JOINS and (low[0] not in _BEGINS_WELL or low[1] in _JOINS and low[1] not in _ENDS_WELL and low[0] not in ("you", "i", "we", "it", "du")):
        return f'it begins in the middle of a sentence, with "{words[0]}"'
    if low[-1] in _JOINS and low[-1] not in _ENDS_WELL or low[-1] in _ENDS_BADLY:
        return f'it stops in the middle of a sentence, after "{words[-1]}"'
    if of_a_value and _WHERE.match(said):
        return "it says where or when, not what it is"
    if low[0] in ("der", "die", "das", "ein", "eine") and not any(word[:1].isupper() for word in words[1:]):
        return "it is a piece of a sentence"          # "Die verschwinden", "Das leuchtet"
    if _INSIDE.search(said):
        return "it is a piece of a sentence"
    if whole := _cut(words, wishes):
        return f'the word "{whole}" is cut'
    if wishes and _torn(low, wishes):
        return "it is a piece of the owner's sentence with words left out"
    return ""


_PREPOSITIONS = set("above over on at in under below beside behind around between near to über unter auf neben hinter vor an bei".split())
_NOTHING = (_JOINS | {"your", "my", "our", "dein", "deine", "deinen", "deiner", "mein", "meine"}) - {"who", "that", "which", "when", "while", "wenn", "während"}


def _torn(low: list[str], wishes: str) -> bool:
    """ "Above person still" out of "Above a person who still needs your help", "Above a closed" out of "Above a closed game": the words of
    a wish in their order, with a small word among them, but not those that make sense of them. "In hand" out of "in your hand" is whole."""
    if not set(low) & (_PREPOSITIONS | _JOINS):
        return False
    if re.search(r"[\W_]+".join(rf"\b{re.escape(word)}\b" for word in low) + r"(?=\s*(?:[^\w\s]|$))", wishes, re.I):
        return False                 # it stands there just so, up to a comma or a full stop
    for found in re.finditer(r"(?:[\W_]+((?:[^\W_]+[\W_]+){0,2}?))".join(rf"\b{re.escape(word)}\b" for word in low), wishes, re.I):
        left_out = [word.lower() for gap in found.groups() for word in _words(gap or "")]
        after = re.match(r" ([^\W\d_]+)", wishes[found.end():])
        if any(word not in _NOTHING for word in left_out) or low[0] in _PREPOSITIONS and after and after[1].lower() not in _JOINS | _PREPOSITIONS:
            return True
    return False


def _wishes(template: dict | None) -> str:
    screen = (template or {}).get("screen") or {}
    return " . ".join(str(line) for key in ("hud", "menus") for line in screen.get(key) or [])


def names(spec: dict) -> Iterable[tuple[dict, str, str]]:
    """(entry, field, words) for every name that the game shows while it is played, whatever its code sends."""
    for widget in spec.get("play") or []:
        beside = [str(item.get("name") or "").strip().lower() for item in widget.get("items") or [] if isinstance(item, dict)]
        two_sides = len(SIDES & set(beside)) > 1             # two cannons called "Left" and "Right": the row and the sign say the rest
        for entry in [widget, *(widget.get("items") or [])]:
            if isinstance(entry, dict):
                for field in ("title", "name", "note"):
                    if isinstance(entry.get(field), str) and entry[field].strip() and not (two_sides and entry is not widget and entry[field].strip().lower() in SIDES):
                        yield {**entry, "of_a_value": widget.get("type") in ("counters", "vital", "abilities")}, field, entry[field]


def _shown(spec: dict) -> Iterable[tuple[str, str]]:
    """(id, words) of the example values: they stand in the picture the owner sees, and not in the game."""
    for widget in spec.get("play") or []:
        for entry in [widget, *(widget.get("items") or [])]:
            sample = entry.get("sample") if isinstance(entry, dict) else None
            for text in _texts(sample if widget.get("type") != "minimap" else None):
                yield str(entry.get("id") or ""), text


def _texts(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for key, part in value.items():
            if key in ("text", "note", "name", "title", "state", "clock", "who") and isinstance(part, (str, int, float)) and not isinstance(part, bool):
                yield str(part)
            else:
                yield from _texts(part)
    elif isinstance(value, list):
        for part in value:
            if isinstance(part, list) and len(part) == 2 and isinstance(part[1], str) and isinstance(part[0], str):
                yield part[1]               # a key and what it does
            else:
                yield from _texts(part)


# The rules and what happened so far are the owner's whole sentences: "They say one short line" is no line of an example there.
_TELLS = re.compile(r"(?:rules|how_to_play|story)(?:_[2-9])?")


def look(spec: dict, template: dict | None = None) -> list[dict]:
    """Every word of this screen that must not be shown to a player: [{"id", "field", "text", "why", "where"}], [] for a good one."""
    out, wishes = [], _wishes(template)
    for entry, field, text in names(spec):
        if why := nonsense(text, wishes, of_a_value=entry["of_a_value"]):
            out.append({"id": str(entry.get("id") or ""), "field": field, "text": text, "why": why, "where": "play"})
    spoken = {str(widget.get("id")) for widget in spec.get("play") or [] if widget.get("type") in ("message", "dialog", "log", "prompt")}
    for name, text in _shown(spec):
        # What somebody says or what happens is a sentence, and may begin and end with any word.
        if why := (is_example(text) and "it is a text of the example") if name in spoken else nonsense(text, wishes) if len(_words(text)) > 1 else "":
            out.append({"id": name, "field": "sample", "text": text, "why": why, "where": "play"})
    for mark in spec.get("marks") or []:
        text = str(mark.get("name") or "")
        if why := nonsense(text, wishes) or ("it is only a number" if re.fullmatch(r"\d[\d.,]*", text) else ""):
            out.append({"id": text, "field": "mark", "text": text, "why": why, "where": "play"})
    for name, screen in (spec.get("screens") or {}).items():
        for entry in [screen, *(screen.get("items") or [])] if isinstance(screen, dict) else ():
            for field in ("title", "text", "line", "name"):
                text = entry.get(field)
                # What one can buy and what a result counts have names like a number on the screen; buttons and lines are the owner's sentences.
                thing = field == "title" and entry.get("type") == "card" and entry.get("price") or field == "text" and entry.get("type") == "stat"
                if isinstance(text, str) and thing and not _PAGES.search(text) and (why := nonsense(text, wishes)) and why != _DRAWN:       # "One number" is a bet at roulette
                    out.append({"id": str(entry.get("id") or name), "field": field, "text": text, "why": why, "where": str(name)})
                if isinstance(text, str) and _PAGES.search(text) and not (_TELLS.fullmatch(str(name)) and len(_words(text)) > 6):
                    out.append({"id": str(entry.get("id") or name), "field": field, "text": text, "why": "it is a text of the example", "where": str(name)})
    return out


def is_example(text: str) -> bool:
    """ "Example E", "One short line": a text about the text."""
    return bool(_PAGES.search(" ".join(str(text or "").split())))


def on_screen(state: Any) -> list[str]:
    """The words on the screen of a running game that DEX draws, from what it reports (GET /state), while it is played."""
    hud = state.get("hud") if isinstance(state, dict) else None
    if not isinstance(hud, dict) or hud.get("screen") != "play" or not isinstance(hud.get("shows"), dict):
        return []
    return [str(text) for texts in hud["shows"].values() if isinstance(texts, list) for text in texts if isinstance(text, str) and text.strip()]


_SENT = re.compile(r"""\.\s*(?:(?P<call>text|note|title)\(\s*&?"(?P<id>[^"\n]{1,60})"\s*,\s*&?|(?:say|say_as)\(\s*&?|(?P<row>name|state)\(\s*&?)"(?P<said>[^"\n]{1,120})"\s*[,)]"""
                   r"""|\bRow::new\(\s*&?"(?P<new>[^"\n]{1,120})"\s*\)""")


def examples_sent(spec: dict, code: dict[str, str]) -> list[str]:
    """The texts in the code of a game that are only the example of the screen: "1 250" for the coins, written out and not counted, or
    "Example E". A sentence that is true ("Your turn") may stand in the code as it does in the example."""
    samples: dict[str, set[str]] = {}
    for name, text in _shown(spec):
        if re.search(r"\d", text):
            samples.setdefault(name, set()).add(text)
    spoken = set().union(*(samples.get(widget.get("id"), set()) for widget in spec.get("play") or [] if widget.get("type") in ("message", "log")), set())
    out = []
    for name, text in code.items():
        for found in _SENT.finditer(text) if name.endswith(".rs") else ():
            said = found["said"] or found["new"] or ""
            if is_example(said) or found["call"] and said in samples.get(found["id"], ()) or not (found["call"] or found["row"] or found["new"]) and said in spoken:
                out.append(said)
    return list(dict.fromkeys(out))


def tidy(spec: dict, template: dict | None = None, filled: Iterable[str] = ()) -> tuple[dict, list[str]]:
    """The same screen without such words, and which they were. A thing keeps its sign and its value; one that has nothing but the
    bad name to say what it is goes, for a plate that nobody understands is worse than none. ``filled``: ids that the code of a game
    fills already. What it says there is true and stays, as a line of text without a name."""
    bad = look(spec, template)
    if not bad:
        return spec, []
    out, gone, filled = deepcopy(spec), [row["text"] for row in bad], set(filled)
    wrong = {(row["id"], row["field"]) for row in bad if row["where"] == "play"}
    kept = []
    for widget in out.get("play") or []:
        rows = []
        for entry in widget.get("items") or []:
            name = str(entry.get("id") or "")
            if (name, "sample") in wrong and widget["type"] == "counters" and name not in filled:
                continue
            had = [field for field in ("title", "name", "note") if (name, field) in wrong]
            for field in had:
                entry.pop(field)
            if had and widget["type"] == "counters" and name in filled:
                rows.append({**entry, "wide": True})
                continue
            if had and widget["type"] in ("counters", "abilities") and not entry.get("icon") or had and not entry.get("name") and not entry.get("title") \
                    and widget["type"] == "vital":
                continue
            rows.append(entry)
        had_items = bool(widget.get("items"))
        if "items" in widget:
            widget["items"] = rows
        if widget["type"] in ("counters", "abilities") and had_items and not rows:
            continue
        name = str(widget.get("id") or "")
        for field in ("title", "name", "note"):
            if (name, field) in wrong:
                widget.pop(field)
        if widget["type"] == "vital" and (name, "title") in wrong and not widget.get("icon"):
            continue
        if (name, "sample") in wrong:
            widget["sample"] = _without(widget.get("sample"), {row["text"] for row in bad if row["id"] == name and row["field"] == "sample"})
        kept.append(widget)
    out["play"] = kept
    out["marks"] = [{key: value for key, value in mark.items() if key != "name" or ("mark", value) not in {(row["field"], row["text"]) for row in bad}}
                    for mark in out.get("marks") or []]
    for row in bad:
        screen = (out.get("screens") or {}).get(row["where"])
        if isinstance(screen, dict) and screen.get("items") and row["id"] not in filled:        # a card or a number that nobody understands goes as a whole
            screen["items"] = [entry for entry in screen["items"] if not (str(entry.get("id")) == row["id"] and entry.get("type") in ("card", "stat"))]
        for entry in [screen, *(screen.get("items") or [])] if isinstance(screen, dict) else ():
            if entry.get(row["field"]) == row["text"]:
                entry.pop(row["field"])
    return out, list(dict.fromkeys(gone))


def _without(value: Any, texts: set[str]) -> Any:
    if isinstance(value, dict):
        return {key: _without(part, texts) for key, part in value.items() if not (isinstance(part, str) and part in texts)}
    if isinstance(value, list):
        return [row for part in value if (row := _without(part, texts)) not in ({}, None) and not (isinstance(part, list) and len(part) == 2 and part[1] in texts)]
    return value
