"""The first steps of a new player: three to five things out of the template, shown one at a time and gone when they are done.

The host of the game shows them (bevy_templates/first_steps.rs.tmpl, hud_steps.rs.tmpl), with the key drawn as a sign, and keeps
which ones are done. This file reads them out of the template for src/places.rs (bevy_world.py): the words, the keys, and who sees
that a step is done. What the host sees with its own eyes, keys that move, the mouse that looks around, a first stroke, a click on
a button of the screen, it counts itself. Everything else only the game knows, and says with one call: ``did("send")``.

``said_by_the_game`` tells the brief and the checks which calls those are; they read src/places.rs, as the game does.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import host_flow

# The owner asks for them on the screen, in a line of its own: "Top left: the next first step for a new player".
_ASKED = re.compile(r"\bfirst steps?\b|\b(?:for|to) (?:a |the |each |every )?new players?\b|\bersten? schritte?n?\b|\bfür (?:einen |jeden )?neuen? spieler\b", re.I)

MOST = 5
_LONGEST = 90                 # two lines on the plate



def asks_for_them(line: object) -> bool:
    """Whether this line about the screen only wants the first steps, which DEX shows. One that says something else after them stays."""
    found = _ASKED.search(str(line or ""))
    return bool(found) and not re.search(r"[,;.] (?:and|und) ", str(line)[found.end():])


# -- the keys --------------------------------------------------------------------

_CROSSES = ((r"\bw[\s,/+]*a[\s,/+]*s[\s,/+]*d\b", "WASD"), (r"\b(?:arrow(?: keys?)?|arrows|cursor keys|pfeil(?:e|tasten?)?)\b", "Arrows"))
_NAMED = {
    "space": "Space", "spacebar": "Space", "leertaste": "Space", "shift": "Shift", "umschalt": "Shift", "umschalttaste": "Shift", "enter": "Enter",
    "return": "Enter", "eingabetaste": "Enter", "ctrl": "Ctrl", "control": "Ctrl", "strg": "Ctrl", "alt": "Alt", "tab": "Tab", "tabulator": "Tab", "esc": "Esc",
    "escape": "Esc", "backspace": "Back", "delete": "Del", "del": "Del", "entf": "Del"}
_WHEEL = r"\b(?:wheel|scroll\w*|mausrad)\b"
_RIGHT = r"\bright[- ](?:mouse|click|button)|\brmb\b|\brechtsklick\w*|\brechte\w* maustaste"
_MIDDLE = r"\bmiddle[- ](?:mouse|click|button)|\bmmb\b|\bmittlere\w* maustaste"
_LEFT = r"\bclick\b|\bleft[- ](?:mouse|click|button)|\blmb\b|\blinksklick\w*|\blinke\w* maustaste|\bklick\w*|\bmouse button\b|\bmaustaste\b"
_MOUSE = r"\bmouse\b|\bmaus\b"
_DRAG = r"\bdrag\w*|\bzieh\w*|\bhold\b.*\bmove\b|\bmove\b.*\bhold\b"


def keys(press: str) -> list[str]:
    """The signs for one way to do it: "W A S D or arrow keys" -> ["WASD"], "Rechte Maustaste" -> ["Right"], "1 2 3 4" -> ["1", "-", "4"]."""
    way = re.split(r"\s+(?:or|oder)\s+|\s*;\s*", str(press or "").strip())[0]
    low = re.sub(r"\([^)]*\)", " ", way).lower()
    for pattern, sign in _CROSSES:
        if re.search(pattern, low):
            return [sign]
    drag = ["Drag"] if re.search(_DRAG, low) else []
    if re.search(_WHEEL, low):
        return ["Wheel"]
    for pattern, sign in ((_RIGHT, "Right"), (_MIDDLE, "Middle"), (_LEFT, "Left")):
        if re.search(pattern, low):
            return [*_plain_keys(re.sub(pattern, " ", low), held=True), sign, *drag]
    if re.search(_MOUSE, low):
        return ["Left", *drag] if drag else ["Mouse"]
    return _plain_keys(low)


def _plain_keys(low: str, held: bool = False) -> list[str]:
    found = []
    if ends := re.search(r"\b(\d)\s*(?:-|–|to|bis)\s*(\d)\b", low):
        return [ends[1], "-", ends[2]]
    for word in re.findall(r"[^\W_]+", low):
        sign = _NAMED.get(word) or (word.upper() if len(word) == 1 or re.fullmatch(r"f\d{1,2}", word) else "")
        if sign and sign not in found and not (held and len(word) == 1):       # "a click": no key is called A there
            found.append(sign)
    digits = [sign for sign in found if sign.isdigit()]
    if len(digits) > 2 and len(digits) == len(found) and [int(sign) for sign in digits] == list(range(int(digits[0]), int(digits[0]) + len(digits))):
        return [digits[0], "-", digits[-1]]
    if held or "+" in low:
        return [part for sign in found for part in (sign, "+")][:None if held else -1]
    return found[:4]


# -- who sees that it is done ------------------------------------------------------

_MOVES = re.compile(r"(?:walk|move|run|drive|fly|sail|swim|ride|steer|go|roam|stroll|glide|hover|sneak|crawl|climb|back|lauf|geh|fahr|flieg|beweg|steuer|"
                    r"schleich|schwimm|reit|spazier|streif|schweb|renn|rase|sprint)\w*", re.I)
_LOOKS = re.compile(r"(?:look|turn|rotate|pan|scroll|tilt|zoom|watch|umseh|umschau|schau|sieh|blick|dreh|schwenk)\w*", re.I)
_ZOOMS = re.compile(r"\b(?:zoom\w*|closer|further|nearer|näher|weiter weg|heran\w*)\b", re.I)
_STRIKES = re.compile(r"(?:shoot|fire|strike|swing|slash|punch|schieß|schiess|feuer|schlag|schwing|hau)\w*", re.I)
_PICKS = re.compile(r"(?:choose|select|pick|take|press|activate|switch|use|open|hide|cover|start|wähl|waehl|nimm|drück|drueck|öffne|oeffne|benutz|wechsel|starte)\w*", re.I)
_BY_KEY = re.compile(r"(?:jump|hop|duck|crouch|sprint|brake|honk|reload|press|spring|hüpf|huepf|duck|brems|hup|drück|drueck)\w*", re.I)
_OPENS = re.compile(r"(?:open|show|look up|öffne|oeffne|zeig)\b.*\b(?:map|bag|inventory|backpack|list|rules|menu|book|karte|tasche|rucksack|liste|regeln|menü)", re.I)
# Said about how, not about where to: "around", "in four directions", "from above".
_HARMLESS = re.compile(
    r"\b(?:around|about|up|down|forwards?|backwards?|once|twice|a (?:bit|little|short \w+)|in (?:all |any |every |four |both )?(?:directions?|circles?|the air)|"
    r"from (?:above|below|all sides|another side)|at the (?:board|table|map|world|game)|with (?:the|your) (?:keys|mouse)|umher|herum|um|hoch|runter|ein(?:mal| wenig| bisschen| paar|e runde)|"
    r"kurz\w*|in (?:alle|vier|beide) richtungen|von (?:oben|allen seiten|der anderen seite)|mit (?:der maus|den tasten))\b", re.I)
_SOMEWHERE = re.compile(
    r"\b(?:to|into|onto|towards?|at|over|across|through|past|behind|until|between|under|on|from|out|off|near|along|after|follow|against|in line|beside|"
    r"zu|zum|zur|nach|ins|in|an|ans|am|auf|aufs|über|ueber|durch|bis|hinter|neben|zwischen|unter|aus|vor|gegen|entlang|folg\w*)\b", re.I)
# A stroke into the air is one all the same. Whom it has to hit only the game sees.
_JUST_A_STROKE = re.compile(
    r"\b(?:a|an|one|your|the|first|test|warning|single|shots?|once|twice|ahead|gun|cannon|weapon|sword|axe|bow|fists?|rifle|at the (?:grass|ground|wall|sky|water|sand)|"
    r"in(?:to)? the (?:air|sky|grass|ground|water)|ein\w*|dein\w*|den|die|das|ab|mal|probe\w*|testsch\w*|schuss|schwert|bogen|gewehr|waffe|axt|"
    r"in(?:s| die| den) (?:gras|luft|himmel|wasser|sand|boden))\b", re.I)


def _slot(step: dict, spec: dict | None, *, by_name: bool) -> str:
    """The button on the play screen this step is about: the one with its key, or the one it names."""
    items = [item for widget in (spec or {}).get("play") or [] if widget.get("type") == "abilities" for item in widget.get("items") or [] if item.get("id")]
    if len(step["keys"]) == 1:
        for item in items:
            if str(item.get("key") or "").strip().lower() == step["keys"][0].lower():
                return item["id"]
    if by_name:
        said = f" {' '.join(re.findall(r'[^\W_]+', step['text'].lower()))} "
        for item in items:
            name = " ".join(re.findall(r"[^\W_]+", str(item.get("name") or "").lower()))
            if len(name) > 2 and f" {name} " in said:
                return item["id"]
    return ""


def _seen(step: dict, spec: dict | None) -> tuple[str, str]:
    """(who sees it: "move", "look", "zoom", "strike", "key", "button" or "game", the button it is about)"""
    text, signs = step["text"], step["keys"]
    rest = _HARMLESS.sub(" ", text)
    somewhere, first = bool(_SOMEWHERE.search(rest)), re.match(r"\W*(\w+)", text)
    verb = first[1] if first else ""
    travels = signs in (["WASD"], ["Arrows"]) or bool(signs) and all(sign in "WASDQE" and len(sign) == 1 for sign in signs)
    if (_MOVES.fullmatch(verb) or _LOOKS.fullmatch(verb)) and not somewhere:
        if signs == ["Wheel"]:
            return "zoom", ""
        if signs == ["Mouse"] or "Drag" in signs:
            return "look", ""
        if travels or signs == ["Space"]:
            return "move", ""
    if signs == ["Wheel"] and _ZOOMS.search(text):
        return "zoom", ""
    if _STRIKES.fullmatch(verb) and signs and not re.search(r"[^\W\d_]{3,}", _JUST_A_STROKE.sub(" ", _STRIKES.sub(" ", text))):
        return "strike", ""
    slot = _slot(step, spec, by_name=bool(_PICKS.fullmatch(verb)))
    if slot and not re.search(r"\b(?:to|onto|into|at|on|against|until|auf|zum|zur|gegen|bis)\b", rest, re.I):
        return "button", slot
    if signs and not {"Left", "Right", "Middle", "Mouse", "Wheel", "Drag"} & set(signs) and (_BY_KEY.fullmatch(verb) and not somewhere or _OPENS.match(text)
                                                                                           or verb.lower() in ("press", "drücke", "drück")):
        return "key", ""
    return "game", slot


# -- all of them -------------------------------------------------------------------

_SAYS_NOTHING = {"the", "a", "an", "your", "you", "now", "then", "first", "please", "it", "them", "of", "to", "and", "in", "on", "at", "with", "one", "dir", "dich", "den", "die", "das",
                 "dein", "deine", "deinen", "jetzt", "zuerst", "dann", "bitte", "ein", "eine", "einen", "zum", "zur", "im", "ins", "am", "auf", "aufs", "mit", "um"}


def _names(texts: list[str]) -> list[str]:
    """A short word for every step, the one it begins with: "send", and "send_truck" when there is a second one."""
    names: list[str] = []
    for number, text in enumerate(texts, 1):
        plain = text.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
        words = [word for word in re.findall(r"[a-z]+", plain) if word not in _SAYS_NOTHING and len(word) > 1] or [f"step_{number}"]
        name = words[0]
        for word in words[1:]:
            if name not in names:
                break
            name = f"{words[0]}_{word}"
        names.append(name if name not in names else f"{name}_{number}")
    return names


def of(template: dict | None, spec: dict | None = None) -> list[dict]:
    """[{"name", "text", "keys", "seen", "slot"}] in their order; [] when the template has none. ``spec``: the drawn screen (hud.json)."""
    rows = ((template or {}).get("play") or {}).get("first_steps") or []
    rows = [row for row in rows if isinstance(row, dict) and str(row.get("do") or "").strip()][:MOST]
    steps = [{"text": _short(row["do"]), "keys": keys(row.get("press"))} for row in rows]
    for step, name in zip(steps, _names([step["text"] for step in steps])):
        step["name"] = name
        step["seen"], step["slot"] = _seen(step, spec)
    return steps


# "Take back a move, only shown against the computer": when a line comes is said to the writer and not to the player.
_FOR_THE_WRITER = re.compile(r"\s*[,;:(\[]\s*(?:(?:it |this )?(?:is |only |are |wird |nur )*(?:shown|displayed|appears|(?:an)?gezeigt|erscheint)|only against|nur gegen)\b.*$", re.I)


def _short(text: object) -> str:
    text = " ".join(str(text).split()).rstrip(".")
    text = _FOR_THE_WRITER.sub("", text) or text
    if len(text) <= _LONGEST:
        return text
    return text[:_LONGEST].rsplit(" ", 1)[0].rstrip(" ,;:")


def screen(assets_root: Path) -> dict | None:
    """The drawn screen of a game that has one already."""
    try:
        spec = json.loads((Path(assets_root) / "hud" / "hud.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return spec if isinstance(spec, dict) else None


# -- what the game has to say --------------------------------------------------------

_ROW = re.compile(r'DexStep \{ name: ("(?:[^"\\]|\\.)*"), text: ("(?:[^"\\]|\\.)*"), keys: &\[[^\]]*\], seen: "(\w+)"')
_CALL = re.compile(r"\bdid\s*\(\s*([^)]*)\)")


def in_game(root: str | Path) -> list[dict]:
    """The steps of this game as src/places.rs has them: name, text, seen. [] when its host is older."""
    try:
        text = (Path(root) / "src" / "places.rs").read_text(encoding="utf-8")
    except OSError:
        return []
    return [{"name": json.loads(name), "text": json.loads(said), "seen": seen} for name, said, seen in _ROW.findall(text)]


def shown_by_dex(root: str | Path, code: dict[str, str]) -> bool:
    """The host shows the first steps of this game, or will as soon as the first line of it is written."""
    return bool(in_game(root)) and host_flow.guides(root, code)


def said_by_the_game(root: str | Path) -> list[dict]:
    import table_game

    if table_game.there(root):              # the table sees every move, says them itself
        return []
    return [step for step in in_game(root) if step["seen"] == "game"]


def brief(root: str | Path) -> list[str]:
    """The line of the brief: which calls the game owes the host. Nothing when the host sees all of them itself."""
    steps = said_by_the_game(root)
    if not steps:
        return []
    return ["- DEX shows the first steps; your code says, whenever they happen: " + "; ".join(f'did("{step["name"]}"): {step["text"]}' for step in steps)]


def unsaid(root: str | Path, code: dict[str, str]) -> list[dict]:
    """The steps nobody says: they would never go away."""
    text = "\n".join(re.sub(r"//[^\n]*", "", part) for name, part in code.items() if name.endswith(".rs"))
    calls = _CALL.findall(text)
    if any(not re.search(r'"', call) for call in calls):          # did(name): the names stand elsewhere
        return [step for step in said_by_the_game(root) if f'"{step["name"]}"' not in text]
    called = {name for call in calls for name in re.findall(r'"(\w+)"', call)}
    return [step for step in said_by_the_game(root) if step["name"] not in called]
