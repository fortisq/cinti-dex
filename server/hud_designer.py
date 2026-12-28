"""Designs the screen of a game: plan, improve, measure, look, correct.

- `plan(template)`: a complete hud.json without any AI (see hud_plan).
- `check(spec, layouts)`: what is wrong with it, measured in the drawn pictures.
- `design(template, ask, ...)`: an AI improves the plan, the result is drawn and
  measured, an AI that sees pictures looks at it, and what it finds is corrected.
  Whatever fails on the way, the last good version stays.
- `code_brief(spec)`: what the code writer has to send, id by id.

Words for people ("report") are plain; ids and numbers stay in the documents.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable, Iterable

import game_template
import host_flow
import hud_answers
import hud_guard
import hud_info
import hud_plan
import hud_rules
import hud_settings
import table_game
from hud_plan import plan

__all__ = ["plan", "check", "design", "code_brief", "in_words", "simple_wish", "for_provider"]

WIDGETS = ("vital", "objectives", "minimap", "unit", "abilities", "counters", "hotbar", "reticle", "boss", "message", "prompt", "log", "dialog")
ITEMS = ("button", "card", "choice", "slots", "toggle", "slider", "stat", "text")
TONES = tuple(hud_plan.COLOURS)
# Over the middle of the picture only these; they are not there, or almost not there, most of the time.
_MAY_BE_IN_THE_MIDDLE = {"reticle", "message", "prompt", "mark", "dialog"}
# These come and go: they do not count as covering the picture.
_COME_AND_GO = {"message", "prompt", "dialog", "boss", "controls"}
_SCREENS_TO_DRAW = ("main_menu", "map_select", "loadout", "upgrades", "shop", "inventory", "pause", "victory", "settings")

Ask = Callable[[list[dict], int], str]
Look = Callable[[list[dict]], str]


# ---------------------------------------------------------------------------
# Measuring
# ---------------------------------------------------------------------------

def _all_ids(spec: dict) -> list[str]:
    ids = []
    for widget in spec.get("play") or []:
        ids.append(str(widget.get("id") or ""))
        ids += [str(item.get("id") or "") for item in widget.get("items") or [] if isinstance(item, dict)]
    for screen in (spec.get("screens") or {}).values():
        ids += [str(item.get("id") or "") for item in screen.get("items") or []]
    return ids


def _icons_in(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for key, inner in value.items():
            if key in ("icon", "price_icon") and isinstance(inner, str) and inner:
                yield inner
            elif key == "icons" and isinstance(inner, list):
                yield from (row[2] if isinstance(row, list) and len(row) > 2 else row for row in inner if isinstance(row, (str, list)))
            else:
                yield from _icons_in(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _icons_in(inner)


def _overlap(one: list[float], other: list[float]) -> float:
    wide = min(one[0] + one[2], other[0] + other[2]) - max(one[0], other[0])
    high = min(one[1] + one[3], other[1] + other[3]) - max(one[1], other[1])
    return wide * high if wide > 0 and high > 0 else 0.0


def _covered(rects: list[list[float]]) -> float:
    """The area under several rectangles, counted once where they overlap."""
    edges = sorted({x for r in rects for x in (r[0], r[0] + r[2])})
    total = 0.0
    for left, right in zip(edges, edges[1:]):
        spans = sorted((r[1], r[1] + r[3]) for r in rects if r[0] <= left and r[0] + r[2] >= right)
        reach = float("-inf")
        for top, bottom in spans:
            total += (right - left) * max(0.0, bottom - max(top, reach))
            reach = max(reach, bottom)
    return total


_KEYS = re.compile(r"\b(?:WASD|left click|right click|mouse wheel|arrow keys)\b", re.I)


def check(spec: dict, layouts: dict | list[dict], template: dict | None = None) -> list[dict]:
    """Everything wrong with a HUD, worst first.

    layouts: one layout.json or several (other window sizes, other screens).
    template: with it every line the owner wrote under "What you see on screen" and "Menus" is looked for in the HUD.
    A problem is {"id", "kind", "bad": 1..3, "what", "sizes": [...], "screen"}; 3 = must not be shipped,
    2 = should be corrected, 1 = could be better. `what` can be shown to an AI and to people.
    """
    layouts = [layouts] if isinstance(layouts, dict) else list(layouts or [])
    found: dict[tuple, dict] = {}

    word_for_word = " . ".join(str(line) for line in ((template or {}).get("screen") or {}).get("hud") or []).lower()

    def add(name: str, sort: str, bad: int, what: str, size: str = "", screen: str = "play") -> None:
        if sort.startswith("long: ") and sort[6:].lower() in word_for_word:       # a sentence that the owner wants just so
            return
        row = found.setdefault((screen, name, sort), {"id": name, "kind": sort, "bad": bad, "what": what, "sizes": [], "screen": screen})
        if size and size not in row["sizes"]:
            row["sizes"].append(size)

    play = spec.get("play") or []
    ids = _all_ids(spec)
    for name in dict.fromkeys(name for name in ids if ids.count(name) > 1):
        add(name, "same id", 3, f'The name "{name}" is used {ids.count(name)} times; every id must be there once.')
    if any(not name for name in ids):
        add("", "no id", 3, "Something on the screen has no id, so the game cannot fill it.")
    if (many := len(hud_plan.always_there(play))) > hud_rules.MOST_WIDGETS:
        add("", "too many", 2, f"There are {many} things on the screen; at most {hud_rules.MOST_WIDGETS} can be taken in.")
    rows: dict[tuple, str] = {}
    for widget in play:                         # the same signs under each other. At two places they belong to two sides: the pieces of chess
        signs = (str(widget.get("anchor")), *(str(item.get("icon") or "") for item in widget.get("items") or []))
        if widget.get("type") == "counters" and not widget.get("hidden") and len(set(signs)) > 3 and all(signs):
            if signs in rows:
                add(str(widget.get("id")), "twice", 2, f'"{widget.get("id")}" shows the same signs as "{rows[signs]}" at the same place: one of the two is enough.')
            rows.setdefault(signs, str(widget.get("id")))
    for widget in play:
        name, sort = str(widget.get("id")), widget.get("type")
        if sort not in WIDGETS:
            add(name, "unknown type", 3, f'"{sort}" is no kind of widget.')
        if sort in ("counters", "abilities"):
            for item in widget.get("items") or []:
                shown = item.get("sample") if isinstance(item.get("sample"), dict) else {}
                speaks = sort == "counters" and re.search(r"[^\W\d_]{3}", str(shown.get("text") or ""))       # "Your turn" needs no name
                if not item.get("icon") and not item.get("name") and not speaks or sort == "counters" and not (shown.get("text") or shown.get("pips_max")):
                    add(str(item.get("id")), "empty", 2, f'"{item.get("id")}" needs a sign or a name' + (', and a number in its sample.' if sort == "counters" else "."))
        if sort == "reticle":
            continue                        # the host always draws it in the middle
        if widget.get("anchor") not in hud_plan.ANCHORS:
            add(name, "no place", 3, f'"{widget.get("anchor")}" is no place on the screen.')
        elif widget["anchor"] == "center" and sort not in _MAY_BE_IN_THE_MIDDLE:
            add(name, "in the middle", 3, f"{_name(widget)} stands in the middle of the picture, where the game happens.")
    for item in ((spec.get("screens") or {}).get("main_menu") or {}).get("items") or []:
        if item.get("type") in ("choice", "card", "slots"):         # hud_menu.rs lays such a page out over the whole picture
            add(str(item.get("id")), "over the title", 2, f'"{item.get("id")}" in the start menu covers the title picture of the game. It belongs on a page of its own with a back '
                "button, and the start menu gets a button whose id is the name of that page.", screen="main_menu")
    for row in hud_guard.look(spec, template):
        add(row["id"], f"no sense: {row['text']}", 2, f'"{row["text"]}" means nothing to a player: {row["why"]}. Say in one to three words what the thing IS, or give it '
            "no name when its sign says it.", screen=row["where"])
    look_up = hud_plan._art_icon()
    if look_up is not None:
        for icon in dict.fromkeys(_icons_in({k: spec.get(k) for k in ("play", "marks", "screens")})):
            try:
                known = look_up(str(spec.get("theme") or ""), icon)
            except Exception:
                break
            if not known:
                add(icon, "no picture", 2, f'There is no picture for "{icon}" in the art.')

    for row in hud_plan.not_shown(template, spec) if template else ():
        missing = f' (missing: {row["what"]})' if row["what"].lower() not in ("", row["line"].lower()) else ""
        # What nobody could place for certain is told, and is no reason to squeeze it in.
        add(f"line: {row['line']}", "not shown", 2 if row.get("sure", True) else 1, f'The owner\'s line "{row["line"]}" is not on the screen{missing}.' if row["where"] == "screen"
            else f'The page for the owner\'s line "{row["line"]}" does not show: {row["what"]}.' if row.get("page") else f'There is no menu for the owner\'s line "{row["line"]}".')

    for layout in layouts:
        _check_layout(spec, layout, add)
    return sorted(found.values(), key=lambda p: (-p["bad"], p["screen"] != "play", p["kind"], p["id"]))


def _name(widget: dict) -> str:
    """How a widget is called in a sentence."""
    said = {"vital": "bar", "objectives": "goal", "minimap": "map", "unit": "selected unit", "abilities": "row of slots", "counters": "row of numbers",
            "hotbar": "row of things", "reticle": "sight", "boss": "boss bar", "controls": "key hint", "hints": "key hint", "slots": "bag",
            "mark": "name in the world"}
    kind = said.get(str(widget.get("type")), str(widget.get("type")))
    return f'The {kind} "{widget.get("id")}"'


def _check_layout(spec: dict, layout: dict, add: Callable) -> None:
    wide, high = (float(v) for v in layout["size"])
    size = f"{round(wide)}x{round(high)}"
    screen = str(layout.get("screen") or "play")
    playing = screen in ("play", "controls")
    scale = float(layout.get("scale") or min(wide / 1920, high / 1080))
    widgets = [w for w in layout.get("widgets") or [] if w.get("rect") and w["rect"][2] > 0 and w["rect"][3] > 0]
    slack = max(1.0, 1.5 * scale)

    # Drawn with the longest names that will come (hud_plan.longest): only whether they have room is asked, not how they read.
    longest = bool(layout.get("longest"))

    def say(name: str, sort: str, bad: int, what: str) -> None:
        if longest and not sort.startswith(("cut: ", "off the screen", "on top of ", "words on words")):
            return
        add(name, sort, bad, what + (" This happens with the longest names of the game, which come later." if longest else ""), size, screen)

    for widget in widgets:
        x, y, w, h = widget["rect"]
        out = max(-x, -y, x + w - wide, y + h - high)
        if out > slack and not (widget["type"] == "screen" and w >= wide - slack):
            say(str(widget["id"]), "off the screen", 3, f"{_name(widget)} sticks out of the picture by {out:.0f} pixels.")

    # A thing inside another (a slot in its row, a button on its menu) lies on it on purpose.
    solid = [w for w in widgets if w["type"] not in ("reticle", "screen") and not w.get("parent")]
    inner = [w for w in widgets if w.get("parent")]
    for group in ([solid] if playing else [solid + inner]):
        for number, one in enumerate(group):
            for other in group[number + 1:]:
                if one["type"] == other["type"] == "mark" or "mark" in (one["type"], other["type"]) and {one["type"], other["type"]} & {"message", "prompt"}:
                    continue
                if other.get("parent") == one["id"] or one.get("parent") == other["id"]:
                    continue
                if screen == "controls" and "controls" in (one["type"], other["type"]):
                    continue                # the open list of keys lies in front of everything for a moment
                if _overlap(one["rect"], other["rect"]) > (3 * scale) ** 2:
                    say(str(one["id"]), f"on top of {other['id']}", 3, f"{_name(one)} and {_name(other)[0].lower() + _name(other)[1:]} lie on top of each other.")
    for parent in dict.fromkeys(w["parent"] for w in inner) if playing else ():
        family = [w for w in inner if w["parent"] == parent]
        for number, one in enumerate(family):
            for other in family[number + 1:]:
                if _overlap(one["rect"], other["rect"]) > (3 * scale) ** 2:
                    say(str(one["id"]), f"on top of {other['id']}", 2, f'"{one["id"]}" and "{other["id"]}" lie on top of each other.')

    if screen == "play":
        plates = [w for w in solid if w["type"] not in _COME_AND_GO | {"mark"} and (w.get("plate") or w["type"] in ("abilities", "hotbar"))]
        drawn = [rect for rect in layout.get("plates") or [] if any(_overlap(rect, w["rect"]) for w in plates)]
        part = _covered(drawn or [w["rect"] for w in plates]) / (wide * high)
        if part > hud_rules.MOST_COVER + .001 and plates:
            largest = max(plates, key=lambda w: w["rect"][2] * w["rect"][3])
            say("", "too much covered", 2, f"The plates cover {part:.1%} of the picture; {hud_rules.MOST_COVER:.0%} is the most. "
                                           f'The largest is "{largest["id"]}".')
        edge = (1 - hud_rules.QUIET_MIDDLE) / 2
        middle = [wide * edge, high * edge, wide * hud_rules.QUIET_MIDDLE, high * hud_rules.QUIET_MIDDLE]
        for widget in solid:
            if widget["type"] in _MAY_BE_IN_THE_MIDDLE:
                continue
            x, y, w, h = widget["rect"]
            deep = min(min(x + w, middle[0] + middle[2]) - max(x, middle[0]), min(y + h, middle[1] + middle[3]) - max(y, middle[1]))
            if deep > .015 * high:
                say(str(widget["id"]), "in the middle", 2, f"{_name(widget)} reaches {deep:.0f} pixels into the middle of the picture, which belongs to the game.")

    kinds = {str(w["id"]): w["type"] for w in widgets}
    texts = [t for t in layout.get("texts") or [] if str(t.get("full") or t.get("text") or "").strip()]
    lines: dict[str, int] = {}
    for text in texts:
        owner, said = str(text.get("widget") or ""), str(text.get("full") or text.get("text"))
        sort = kinds.get(owner, "")
        if text.get("cut"):
            say(owner, f"cut: {said}", 2, f'"{said}" does not fit and is cut to "{text.get("text")}".')
        px = float(text.get("px") or 0) / scale
        if px and px < hud_rules.SMALLEST_TEXT - .6:
            say(owner, "small letters", 2, f'"{said}" is written with {px:.0f} pixels (at 1080p); {hud_rules.SMALLEST_TEXT} is the least.')
        elif px and px * scale < hud_rules.CLEAR_PIXELS:
            say(owner, "unreadable letters", 2, f'"{said}" is only {px * scale:.0f} pixels high in a window of this size; under {hud_rules.CLEAR_PIXELS} nobody can read it.')
        colour, behind = text.get("color"), text.get("behind")
        if colour and behind:
            solid_part = float(text.get("behind_opacity") if text.get("behind_opacity") is not None else 1)
            value = hud_plan.contrast(colour, hud_plan.blend(behind, hud_plan.WORLD, solid_part))
            if value < hud_rules.LEAST_CONTRAST - .05:
                say(owner, f"pale: {said}", 2, f'"{said}" is hard to read: contrast {value:.1f}, at least {hud_rules.LEAST_CONTRAST} is needed.')
        elif colour and hud_plan.brightness(colour) < .30:
            say(owner, f"pale: {said}", 2, f'"{said}" stands on the world without a plate and is too dark to be read there.')
        if playing and screen == "play" and sort not in ("log", "dialog", "prompt", "controls"):
            lines[owner] = lines.get(owner, 0) + len(said.split())
            if len(said.split()) > hud_rules.MOST_WORDS:
                say(owner, f"long: {said}", 2, f'"{said}" has {len(said.split())} words; {hud_rules.MOST_WORDS} in a line are the most.')
            if _KEYS.search(said):
                say(owner, "keys", 2, f'"{said}" explains keys on the screen; they belong behind the small H plate.')
    for owner, words in lines.items():
        if words > 22:
            say(owner, "text wall", 2, f'"{owner}" holds {words} words. Say it with icons, bars and numbers.')
    for number, one in enumerate(texts):
        for other in texts[number + 1:]:
            if one.get("rect") and other.get("rect") and one.get("widget") == other.get("widget") \
                    and _overlap(one["rect"], other["rect"]) > (4 * scale) ** 2 and _over(one["rect"], other["rect"]):
                say(str(one.get("widget")), f"words on words: {one['text']}", 3, f'"{one["text"]}" and "{other["text"]}" are written over each other.')
    if letters := "".join(dict.fromkeys(str(layout.get("missing_letters") or ""))):
        say("", "missing letters", 2, f'The font of this look has no {" ".join(letters[:12])}: such letters are not drawn. Write it without them or take another look.')
    for icon in layout.get("missing_icons") or []:
        name = icon if isinstance(icon, str) else str((icon or {}).get("icon"))
        say(name, "no picture", 2, f'There is no picture for "{name}" in the art.')


def _over(one: list, other: list) -> bool:
    """Two lines close under each other touch with the empty edge of their boxes, and no letter covers another."""
    deep = min(one[1] + one[3], other[1] + other[3]) - max(one[1], other[1])
    return deep > .25 * min(one[3], other[3])


def _score(problems: list[dict]) -> int:
    return sum({3: 100, 2: 10, 1: 1}[p["bad"]] for p in problems)


# ---------------------------------------------------------------------------
# Changing a HUD without breaking it
# ---------------------------------------------------------------------------
# A change is {"set": {id: {fields}}, "remove": [ids], "add": [widgets], "order": [ids], "colors": {}, "controls": [], "marks": [],
#              "screens": {name: {fields}}}. Everything is optional; "set" reaches widgets, their slots and numbers, and menu items.

_WIDGET_KEYS = {"id", "type", "anchor", "title", "icon", "tone", "width", "size", "hidden", "sample", "note", "low", "items", "shape", "slots",
                "style", "phases", "lines", "round", "turn", "up", "row", "column", "pip_icon"}


def _sound(value: Any, depth: int = 0) -> Any:
    """The same value as it can be written into hud.json: no endless numbers, no broken letters, one line per text. None: nothing is left of it."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return value if value == value and abs(value) < 1e12 else None
    if isinstance(value, str):
        return " ".join("".join(c if c.isprintable() else " " for c in value.encode("utf-8", "ignore").decode("utf-8")).split())[:400]
    if depth > 12:
        return None
    if isinstance(value, dict):
        return {str(_sound(str(key))): part for key, inner in value.items() if (part := _sound(inner, depth + 1)) is not None or inner is None}
    if isinstance(value, (list, tuple)):
        return [part for inner in value if (part := _sound(inner, depth + 1)) is not None or inner is None]
    return None


_WORDS = ("title", "name", "text", "note", "line", "icon", "tone", "state", "who", "price", "price_icon", "key", "style", "shape", "pip_icon", "text_icon", "layout", "under")
_NUMBERS = ("left", "total", "pips", "pips_max", "count", "selected", "columns", "low")


def _rows_of(value: Any, called: str, most: int = 40, holes: bool = False) -> list:
    """A list of things in its written form: "Wide" becomes {"name": "Wide"}; what is no thing is left out."""
    rows = []
    for row in value if isinstance(value, list) else []:
        if isinstance(row, (str, int, float)) and not isinstance(row, bool) and str(row).strip():
            row = {called: str(row)}
        if isinstance(row, dict) and row:
            rows.append(_shaped(row))
        elif holes and (row is None or row == {}):
            rows.append(None)
    return rows[:most]


def _shaped(row: dict) -> dict:
    """The words of a thing are words and its numbers are numbers."""
    out = dict(row)
    chosen = out.pop("selected") if out.get("type") == "card" and isinstance(out.get("selected"), bool) else None     # of a card: yes or no
    for key in _WORDS:
        if key in out and not isinstance(out[key], str):
            if isinstance(out[key], (int, float)) and not isinstance(out[key], bool):
                out[key] = str(out[key])
            else:
                out.pop(key)
    for key in _NUMBERS:
        if key in out and (isinstance(out[key], bool) or not isinstance(out[key], (int, float))):
            out.pop(key)
    for key in ("pips", "pips_max", "count", "selected", "columns"):
        if key in out:
            out[key] = max(0, min(9999, int(out[key])))
    return {**out, "selected": True} if chosen else out


def _sample(sort: str, value: Any) -> dict:
    """The sample values of a widget, a slot or a number, as HUD_API.md writes them."""
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        value = {"state": value} if sort == "slot" else {"value": value} if sort in ("vital", "boss") and not isinstance(value, str) else {"text": str(value)}
    out = _shaped(value) if isinstance(value, dict) else {}
    if "value" in out and (isinstance(out["value"], bool) or not isinstance(out["value"], (int, float))):
        out.pop("value")
    for key, called, most, holes in (("rows", "name", 12, False), ("lines", "text", 14, False), ("items", "icon", 60, True)):
        if key in out:
            out[key] = _rows_of(out[key], called, most, holes)
    for row in out.get("rows", ()):
        if "value" in row and (isinstance(row["value"], bool) or not isinstance(row["value"], (int, float))):
            row.pop("value")
    for key in ("orders", "answers"):
        if key in out:
            out[key] = [str(text) for text in out[key] if isinstance(text, (str, int, float)) and str(text).strip()][:6] if isinstance(out[key], list) else []
    for key in ("roads", "blocks", "rings", "dots", "icons", "land", "water"):      # rows of places on a map: x, y and what belongs to them
        if key in out:
            out[key] = [row for row in (out[key] if isinstance(out[key], list) else []) if isinstance(row, list) and len(row) > 2
                        and all(isinstance(part, (int, float) if place < 2 else (int, float, str)) for place, part in enumerate(row))]
    if sort == "prompt" and "keys" in out:               # the keys that work at this moment: [["H", "One more card"], ...]
        out["keys"] = [[str(part).strip() for part in row] for row in (out["keys"] if isinstance(out["keys"], list) else [])
                       if isinstance(row, list) and len(row) == 2 and all(isinstance(part, (str, int)) and str(part).strip() for part in row)][:5]
        out = {key: value for key, value in out.items() if key != "keys" or value}
    if sort == "slot" and out.get("state") not in ("ready", "active", "waiting", "locked"):
        out["state"] = "ready"
    return out


# "F Board the merchant", "Press E to open": what a key does here is no message.
_KEY_FIRST = re.compile(r"^(?:[Pp]ress |[Hh]old |[Pp]ush )?[\[(]?([A-Z]|Space|Enter|Tab|Shift|Ctrl|LMB|RMB)[\])]?(?::| -| to|\s)\s*([A-Za-z]\w+.*)$")


def _prompt_of(widget: dict) -> dict:
    """A message that only says what a key does becomes a prompt, which has a plate for the key."""
    lines = widget["sample"].get("lines") or []
    found = _KEY_FIRST.match(lines[0].get("text", "")) if len(lines) == 1 else None
    if not found or found[1] in ("A", "I") and not re.match(r"press|hold|push|[\[(]", lines[0]["text"], re.I):
        return widget
    return {"id": widget["id"], "type": "prompt", "anchor": "bottom", "sample": {"key": found[1], "text": hud_plan.sentence(found[2])}}


def _writable(spec: dict) -> dict:
    """The spec, if it can be written into hud.json as it is; else an error."""
    json.dumps(spec, ensure_ascii=False, allow_nan=False).encode("utf-8")
    return spec


def _merge(old: Any, new: Any) -> Any:
    if isinstance(old, dict) and isinstance(new, dict):
        out = dict(old)
        for key, value in new.items():
            if value is None:
                out.pop(key, None)
            else:
                out[key] = _merge(old.get(key), value) if key == "sample" else value
        return out
    return new


def _find(spec: dict, name: str) -> dict | None:
    for widget in spec["play"]:
        if widget.get("id") == name:
            return widget
        for item in widget.get("items") or []:
            if isinstance(item, dict) and item.get("id") == name:
                return item
    for screen in spec["screens"].values():
        for item in screen.get("items") or []:
            if item.get("id") == name:
                return item
    return None


def _with_old(rows: Any, old: Any) -> Any:
    """A new list of things in which one that was there keeps what is not said about it: {"id": "money"} alone means "leave it"."""
    if not isinstance(rows, list) or not isinstance(old, list):
        return rows
    known = {row["id"]: row for row in old if isinstance(row, dict) and row.get("id")}
    return [_merge(known[row["id"]], row) if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"] in known else row for row in rows]


def _apply(spec: dict, change: dict) -> dict:
    """The spec with the change in it, cleaned. The given spec stays as it is."""
    out = deepcopy(spec)
    for name, fields in (change.get("set") or {}).items() if isinstance(change.get("set"), dict) else ():
        target = _find(out, str(name))
        if target is None and name in out["screens"]:
            target = out["screens"][name]
        if target is not None and isinstance(fields, dict):
            fields = {**fields, "items": _with_old(fields["items"], target.get("items"))} if "items" in fields else fields
            merged = _merge(target, {k: v for k, v in fields.items() if k not in ("id", "type")})
            target.clear()
            target.update(merged)
    gone = {str(name) for name in change.get("remove") or [] if isinstance(name, str)}
    if gone:
        out["play"] = [w for w in out["play"] if w["id"] not in gone]
        for widget in out["play"]:
            if widget.get("items"):
                widget["items"] = [item for item in widget["items"] if item.get("id") not in gone]
        out["play"] = [w for w in out["play"] if w["type"] not in ("abilities", "counters") or w.get("items")]
        for screen in out["screens"].values():
            screen["items"] = [item for item in screen.get("items") or [] if item.get("id") not in gone or item.get("primary")]
        for name in gone & set(out["screens"]) - {"main_menu", "pause"}:
            out["screens"].pop(name)
    for widget in change.get("add") or [] if isinstance(change.get("add"), list) else ():
        if isinstance(widget, dict) and widget.get("type") in WIDGETS and widget.get("id") and _find(out, str(widget["id"])) is None:
            out["play"].append(widget)
    look = hud_plan._looks().get(str(change.get("theme") or ""))
    if look and look["id"] != out["theme"]:
        out["theme"], out["colors"] = look["id"], dict(look["colors"])
    order = [str(name) for name in change.get("order") or [] if isinstance(name, str)]
    if order:
        out["play"].sort(key=lambda w: order.index(w["id"]) if w["id"] in order else len(order))
    if isinstance(change.get("colors"), dict):
        out["colors"].update({name: value.lower() for name, value in change["colors"].items()
                              if name in TONES and re.fullmatch(r"#[0-9a-fA-F]{6}", str(value))})
    if isinstance(change.get("controls"), list):
        out["controls"] = change["controls"]
    if isinstance(change.get("marks"), list):
        out["marks"] = change["marks"]
    if isinstance(change.get("short"), dict):
        out["short"] = {**(out.get("short") or {}), **change["short"]}
    for name, fields in (change.get("screens") or {}).items() if isinstance(change.get("screens"), dict) else ():
        if isinstance(fields, dict) and (isinstance(fields.get("items", []), list) or str(name) not in hud_info.all_of(spec)):
            old = out["screens"].get(str(name), {"items": []})
            out["screens"][str(name)] = {**old, **fields, **({"items": _with_old(fields["items"], old.get("items"))} if "items" in fields else {})}
    return hud_info.keep_doors(hud_info.from_ai(clean(out, before=spec), change.get("info")), spec, gone)


def _levels_stay(old: list[dict], new: list[dict]) -> list[dict]:
    """The cards of the levels as they were, with the title and the line somebody wrote for them, and the new buttons."""
    wrote = {item.get("id"): item for item in new if item["type"] == "card"}
    cards = [deepcopy(item) | {key: str(value) for key, value in (wrote.get(item["id"]) or {}).items() if key in ("title", "line", "icon") and value}
             for item in old if item.get("type") == "card"]
    return cards + ([item for item in new if item["type"] != "card"] or [deepcopy(item) for item in old if item.get("type") != "card"])


def clean(spec: dict, before: dict | None = None, most: int = hud_rules.MOST_WIDGETS + 2) -> dict:
    """A spec that the host can draw, whatever an AI wrote into it. What cannot be used is taken from `before` or left out."""
    old = before if isinstance(before, dict) else {}
    spec = _sound(spec) if isinstance(spec, dict) else {}
    for key, kind in (("colors", dict), ("icons", list), ("play", list), ("marks", list), ("controls", list), ("screens", dict)):
        if not isinstance(spec.get(key), kind):
            spec[key] = deepcopy(old.get(key)) if isinstance(old.get(key), kind) else kind()
    for key in ("kind", "theme"):
        if not isinstance(spec.get(key), str):
            spec.pop(key, None)
    out: dict[str, Any] = {"schema": hud_plan.SCHEMA}
    out["kind"], out["theme"] = old.get("kind") or spec.get("kind") or "", spec.get("theme") or old.get("theme") or ""
    colours = {**hud_plan.COLOURS, **{k: v for k, v in (spec.get("colors") or {}).items()
                                     if k in TONES and re.fullmatch(r"#[0-9a-fA-F]{6}", str(v))}}
    for name in ("text", "muted", "accent", "good", "warn", "bad"):
        colours[name] = hud_plan.readable(colours[name], colours["panel"])
    out["colors"] = colours
    out["icons"] = [str(name) for name in spec.get("icons") or [] if isinstance(name, str)][:32]
    taken: set[str] = set()

    def new_id(value: Any, fallback: str) -> str:
        name = str(value or "").strip()
        name = name if re.fullmatch(r"[a-z][a-z0-9_]{0,39}", name) else hud_plan.slug(name or fallback)
        base, number = name, 2
        while name in taken:
            name, number = f"{base}_{number}", number + 1
        taken.add(name)
        return name

    def tone(row: dict) -> None:
        if "tone" in row and not (row["tone"] in TONES or re.fullmatch(r"#[0-9a-fA-F]{6}", str(row["tone"]))):
            row.pop("tone")
        for inner in row.values():
            for part in inner if isinstance(inner, list) else [inner]:
                if isinstance(part, dict):
                    tone(part)

    play = []
    for widget in hud_answers.one_place(spec.get("play") or []):       # one list of messages, one of keys, one talk: a second place would show the same again
        if not isinstance(widget, dict) or widget.get("type") not in WIDGETS:
            continue
        widget = _shaped({key: value for key, value in deepcopy(widget).items() if key in _WIDGET_KEYS and value is not None})
        widget["id"] = new_id(widget.get("id"), widget["type"])
        if widget["type"] == "reticle":
            widget["anchor"] = "center"
        elif widget.get("anchor") not in hud_plan.ANCHORS or widget["anchor"] == "center" and widget["type"] not in _MAY_BE_IN_THE_MIDDLE:
            widget["anchor"] = "top"
        for key, low, high in (("width", 120, 960), ("size", 140, 320), ("slots", 1, 12), ("lines", 1, 6)):
            if key in widget:
                try:
                    widget[key] = int(max(low, min(high, float(widget[key]))))
                except (TypeError, ValueError):
                    widget.pop(key)
        if isinstance(widget.get("sample"), (int, float)) and widget["type"] in ("vital", "boss"):
            widget["sample"] = {"value": widget["sample"]}
        if not isinstance(widget.get("sample", {}), dict):
            widget.pop("sample")
            if was := next((w for w in old.get("play") or [] if w.get("id") == widget["id"] and isinstance(w.get("sample"), dict)), None):
                widget["sample"] = deepcopy(was["sample"])
        if "big" in widget:
            widget.pop("big")
        if "items" in widget:
            widget["items"] = _rows_of(widget["items"], "name", 8)
            for row in widget["items"]:
                row["id"] = new_id(row.get("id"), row.get("name") or row.get("title") or "item")
                if "sample" in row:
                    row["sample"] = _sample({"abilities": "slot", "counters": "number"}.get(widget["type"], "vital"), row["sample"])
        if widget["type"] in ("abilities", "counters") and not widget.get("items"):
            continue
        if "sample" in widget:
            widget["sample"] = _sample(widget["type"], widget["sample"])
        if widget["type"] == "message" and widget.get("sample"):
            widget = _prompt_of(widget)
        tone(widget)
        play.append(widget)
    there = [widget["id"] for widget in hud_plan.always_there(play)][:most]
    out["play"] = [widget for widget in play if widget["id"] in there or widget not in hud_plan.always_there([widget])][:most + 6]
    out["marks"] = []
    for mark in spec["marks"]:
        at = mark.get("at") if isinstance(mark, dict) else None
        if isinstance(at, list) and len(at) == 2 and all(isinstance(part, (int, float)) and not isinstance(part, bool) for part in at):
            mark = {**_shaped(mark), "at": [max(0.0, min(1.0, float(part))) for part in at]}
            tone(mark)
            out["marks"].append(mark)
    out["marks"] = out["marks"][:4]
    # What stands in for a long name where it has no room.
    said = {**(old.get("short") if isinstance(old.get("short"), dict) else {}), **(spec.get("short") if isinstance(spec.get("short"), dict) else {})}
    said = {str(name): few for name, few in said.items() if isinstance(few, str) and 0 < len(few) < len(str(name)) <= 60}
    if said:
        out["short"] = dict(list(said.items())[-40:])
    out["controls"] = []
    for row in spec["controls"]:
        row = [row.get("key") or row.get("press"), row.get("what") or row.get("does")] if isinstance(row, dict) else row
        if isinstance(row, list) and len(row) == 2 and all(isinstance(part, (str, int)) and str(part).strip() for part in row):
            out["controls"].append([str(row[0])[:18], str(row[1])[:40]])
    out["controls"] = out["controls"][:14] or deepcopy(old.get("controls") or [])
    screens = {}
    kept = {name: screen for name, screen in (old["screens"] if isinstance(old.get("screens"), dict) else {}).items() if name in ("main_menu", "pause")}   # these do not vanish by accident
    for name, screen in {**kept, **(spec.get("screens") or {})}.items():
        if not isinstance(screen, dict):
            continue
        screen = _shaped(screen)
        given = screen.get("items") if isinstance(screen.get("items"), list) else []
        items = [_shaped(item) for item in deepcopy(given) if isinstance(item, dict) and item.get("type") in ITEMS]
        was = (old.get("screens") or {}).get(name) or {}
        if was.get("layout") == hud_plan.LEVELS:       # the levels are the plan's: a design may call them otherwise, never lose one
            screen["layout"], items = hud_plan.LEVELS, _levels_stay(was.get("items") or [], items)
        if not any(item["type"] in ("button", "card") for item in items):
            items = deepcopy((old.get("screens") or {}).get(name, {}).get("items") or []) or items
        for item in items:
            # Pictures of maps are not shown to an AI, so they come back as a word: the old one stays.
            for key in ("map", "sample"):
                if key in item and not isinstance(item[key], dict):
                    was = next((row for row in (old.get("screens") or {}).get(name, {}).get("items") or [] if row.get("id") == item.get("id")), {})
                    item.pop(key)
                    if isinstance(was.get(key), dict):
                        item[key] = deepcopy(was[key])
            if item.get("id") == "continue" and "under" not in item:       # by it the brief knows that this game has something to go on with
                item.update({"under": row["under"] for row in ((old.get("screens") or {}).get(name) or {}).get("items") or []
                             if isinstance(row, dict) and row.get("id") == "continue" and "under" in row})
            item["id"] = new_id(item.get("id"), item.get("text") or item.get("title") or f"{name}_item")
            if "options" in item:
                item["options"] = [row for row in _rows_of(item["options"], "name", 12) if row.get("name")]
            if "sample" in item:
                item["sample"] = _sample("bag", item["sample"])
            if isinstance(item.get("value"), (dict, list)):
                item.pop("value")
            tone(item)
        firsts = [item for item in items if item.get("primary")]
        for item in firsts[1:]:
            item.pop("primary")
        screens[hud_plan.slug(name)] = {**{k: v for k, v in screen.items() if k in ("title", "line", "layout", "tone", "icon", "shows", "see_through")},
                                         "items": items[:16 if screen.get("layout") == hud_plan.LEVELS else 14]}
        if "shows" in screen:
            screens[hud_plan.slug(name)]["shows"] = [str(row) for row in screen["shows"] if isinstance(row, str)][:4] if isinstance(screen["shows"], list) else []
    out["screens"] = screens
    # What the host must know for its page of settings, and the language it speaks: no design changes either.
    if (told := hud_settings.clean(old.get("settings")) or hud_settings.clean(spec.get("settings"))) is not None:
        out["settings"] = told
    if language := old.get("language") or spec.get("language"):
        out["language"] = str(language)[:12]
    told = {**(old.get("placed") if isinstance(old.get("placed"), dict) else {}), **(spec.get("placed") if isinstance(spec.get("placed"), dict) else {})}
    told = {line: names for line, ids in told.items() if isinstance(ids, list) and (names := hud_answers.still(ids, line, out))}
    if told:                                 # which line of the owner is answered by what
        out["placed"] = told
    return out


# ---------------------------------------------------------------------------
# A wish without an AI: "make the map smaller and put it bottom left"
# ---------------------------------------------------------------------------

_WISH_NAMES = (
    ("minimap", r"mini-? ?map|maps?|radar"), ("objectives", r"goals?|objectives?|missions?|quests?|tasks?"), ("vital", r"health|life|bars?|drone|energy"),
    ("abilities", r"abilit\w+|skills?|spells?|gadgets?|towers?|slots?"), ("unit", r"selected|selection|units?|portrait"),
    ("hotbar", r"tools?|inventory|bag|items?|hot-?bar"), ("counters", r"numbers?|money|gold|coins?|score|ammo|time|wave|lives|speed|supplies"),
    ("reticle", r"cross-?hair|reticle|sight"), ("message", r"messages?|warnings?"), ("boss", r"boss"), ("log", r"log|chat"),
)


# "to the right", "the money left": places as people say them in a wish. In the lines of the template these words mean other things.
_TO_PLACE = re.compile(r"\b(?:to|into|towards?|onto)\s+(?:the\s+)?(?:very\s+)?(left|right|top|bottom)\b(?:\s+(?:side|edge|corner))?"
                       r"|(?<!are )(?<!is )(?<!have )(?<!has )(?<!'ve )(?<!still )(?<!time )\b(left|right|top|bottom)\s*[!?]*\s*$", re.I)      # not "how many are left"
_IT = re.compile(r"\b(?:it|that|this|them|they|these|those)\b", re.I)
_WISH_VERBS = {"make", "put", "move", "set", "place", "bring", "take", "give", "please", "thanks", "smaller", "larger", "bigger", "small", "large", "big", "little",
               "bit", "tiny", "less", "compact", "corner", "side", "edge", "top", "bottom", "left", "right", "middle", "center", "centre", "remove", "without", "away",
               "delete", "hide", "drop", "add", "like", "more", "way", "slightly", "again", "instead", "up", "down", "of", "now", "thing"}
_WIDE = {"vital", "objectives", "unit", "boss", "log", "dialog"}         # only these have a width that can be chosen


def _wished(spec: dict, text: str) -> tuple[dict | None, dict | None]:
    """The widget, and the one number or slot in it, that these words mean."""
    def says(*names: Any) -> bool:
        return any(re.search(rf"\b{re.escape(name)}\b", text, re.I) for name in (str(n or "").replace("_", " ").strip() for n in names) if len(name) > 2)
    for widget in spec["play"]:                                    # its own name first
        for item in widget.get("items") or []:
            if says(item["id"], item.get("name"), item.get("title"), item["id"].rstrip("s") if item["id"].endswith("s") else None):
                return widget, item
        if says(widget["id"], widget.get("title"), (widget.get("sample") or {}).get("title")):
            return widget, None
    value = hud_plan._value_in(text, hud_plan._NUMBERS)            # "coins" for the number called money
    for widget in spec["play"]:
        for item in widget.get("items") or [] if widget["type"] == "counters" and value else ():
            if item["id"] == value or re.search(rf"\b(?:{hud_plan._NUMBERS[value][0]})\b", f"{item.get('name')} {item.get('icon')}", re.I):
                return widget, item
    sort = next((name for name, words in _WISH_NAMES if re.search(rf"\b(?:{words})\b", text, re.I)), "")
    if sort == "counters" and value and value != "speed" and not re.search(r"\bnumbers?\b", text, re.I):
        return None, None                                          # "ammo" where no ammo is shown is not the money
    found = next((w for w in spec["play"] if w["type"] == sort), None)
    if found is None:                                              # "the tank thing": a word out of its title
        words = [word for word in hud_plan.telling(text) if word not in _WISH_VERBS and len(word) > 3]
        found = next((w for w in spec["play"] for word in words
                      if re.search(rf"\b{re.escape(word.rstrip('s'))}", f"{w.get('title')} {(w.get('sample') or {}).get('title')}", re.I)), None)
    return found, None


_ASKS = re.compile(r"\b(?:see|show|display|where(?: is|'s| are)|have|need|add|only|just)\b", re.I)
_AWAY = re.compile(r"\b(?:remove|without|no|away|delete|hide|drop|don'?t (?:need|want|show))\b", re.I)
_CANNOT = re.compile(r"\b(?:can'?t|cannot|can not|couldn'?t|hard|difficult|not|never)\b", re.I)
_OTHERWISE = re.compile(r"\b(?:as an?|round|circle|square|colou?r\w*|other|different\w*|instead|transparent|font|look\w*|style)\b", re.I)
_ASKED = re.compile(r"^.*?\b(?:see|show|add|display|give me|want|need|with|have|only|just|where(?: is|'s| are)?)\b(?:\s+(?:me|to (?:see|have|know)))?", re.I)


def _asked(part: str) -> str:
    """ "I want to see my ammo" -> "my ammo"."""
    return " ".join(_ASKED.sub(" ", part, count=1).split())


def _already(part: str, widget: dict) -> str:
    """ '"ammo" is on the screen already, at the bottom right.' """
    words = re.sub(r"[?!.]|\b(?:please|like in \w+)\b", " ", _asked(part), flags=re.I)
    for mine, yours in ((r"\bmy\b", "your"), (r"\b(?:I|me)\b", "you"), (r"\bam\b", "are")):
        words = re.sub(mine, yours, words)
    where = "in the middle" if widget["anchor"] == "center" else f"at the {widget['anchor'].replace('-', ' ')}"
    return f'"{" ".join(words.split())}" is on the screen already, {where}.'


def _answer_to(spec: dict, part: str, template: dict) -> tuple[dict | None, dict | None]:
    """The thing on the screen that already shows what was asked for in the owner's own words."""
    asked = _asked(part)
    if _CANNOT.search(part) or _OTHERWISE.search(part) or not [want for want in hud_plan._read_line(asked) if want["kind"] in ("bar", "number", "reticle", "minimap", "abilities", "hotbar", "unit")]:
        return None, None
    line = {**template, "screen": {**template["screen"], "hud": [asked], "menus": []}}
    found: list[tuple[dict, dict | None]] = []
    for widget in spec["play"]:
        if not hud_plan.not_shown(line, {"theme": spec["theme"], "play": [widget]}):
            items = [item for item in widget.get("items") or [] if widget["type"] == "counters"
                     and not hud_plan.not_shown(line, {"theme": spec["theme"], "play": [{**widget, "items": [item]}]})]
            found.append((widget, items[0] if len(items) == 1 else None))
    return min(found, key=lambda pair: pair[1] is None, default=(None, None))      # a number of its own says it best


# How large something should be, or how large they find it now.
_SMALL, _BIG = r"small|tiny|narrow|little", r"big|large|huge|wide|giant|enormous"
# "A little faster", "a tiny bit darker": how much, not how large. But "a little map" is a small one.
_A_BIT = re.compile(rf"\ba (?:little|tiny|small|wee) bit\b|\ba little(?= (?:{_SMALL}|{_BIG}|more|less|too|to|up|down|left|right|(?!(?:number|counter|timer|meter"
                    r"|marker|letter|banner|corner|border|pointer|power|player|soldier|tower|order|helicopter)\b)\w+er)\b|\s*$)")
_NOT = re.compile(r"\b(?:not|never|nothing|why|how come|never ?mind|(?:do|does|did|is|are|was|were|can|could|should|would|wo|ca|has|have)n'?t|there(?:'s| is| are) no"
                  r"|no (?:bigger|larger|smaller))\b", re.I)
# "The warning goes away after four seconds", "hide the map while I aim": it comes back, so nobody takes it off the screen.
_FOR_A_WHILE = re.compile(r"\b(?:away|hide|remove|drop|no|without)\b[^,.;]*\b(?:after|when(?:ever)?|while|until|as (?:soon|long) as(?! possible| you can)|by itself)\b", re.I)
_TAKE_AWAY = re.compile(r"\b(?:remove|away|delete|get rid of|without)\b", re.I)
_NO_WISH = {"please", "thanks", "thank", "you", "also", "hi", "hello", "no", "yes", "ok", "okay", "well", "hey", "sorry", "hmm"}
_REASON = re.compile(r"^(?:because|since|so that|so i|so you|otherwise|(?:i|you|we) (?:can'?t|cannot|can not|can|could)(?: hardly| barely)?\b(?! have))", re.I)


def _size_of(part: str) -> int | None:
    """1 = it should be larger, -1 = smaller, 0 = nothing about the size, None = words alone do not say what they want.
    "The map is too small" is a complaint: it asks for a larger one."""
    said = _A_BIT.sub("a bit", part.lower())
    said = re.sub(rf"\b(?:the|my|that|this|your|our) (?:{_SMALL}|{_BIG})(?= \w)", "the", said)      # "the small map": which one, not how large
    if found := re.search(rf"(?:\bnot|n't)\b.*?\b(?:({_BIG})|({_SMALL})) enough\b", said):
        return 1 if found[1] else -1
    if found := re.search(rf"(?:\bnot|n't|\bless)\b(?:[\w ]*?\b(?:so|too|that))?\s+(?:({_BIG})|({_SMALL}))\b", said):
        return None if re.search(r"\b(?:is|are)(?:n't)?\b", said) else -1 if found[1] else 1
    want = 1 if re.search(r"\b(?:bigger|larger|wider|double|twice)\b", said) else -1 if re.search(r"\b(?:smaller|tinier|narrower|half)\b", said) else 0
    if want:
        return None if _NOT.search(said) else want
    found = re.search(rf"\b(?:({_BIG})|({_SMALL}))\b", said)
    if not found:
        return -1 if re.search(r"\bless (?:space|room)\b|\bcompact\b", said) else 0
    if _NOT.search(said):
        return None
    before, now = said[:found.start()], 1 if found[1] else -1
    if re.search(r"\b(?:make|have|want|like|give|need|please|should|must|could|a|an)\b(?!.*\b(?:is|are|looks?|seems?|feels?|too)\b)", before) \
            and not re.search(r"\ba (?:little |tiny )?bit\s*$|\btoo\s*$", before):
        return now                          # "a small map", "it should be very big"
    if re.search(r"(?:\b(?:too|so|very|really|quite|rather|pretty|a (?:little |tiny )?bit|a little|is|are|looks?|seems?|feels?)|'s|'re)\s*$", before):
        return -now
    return now


def _called_here(widget: dict, item: dict | None, part: str) -> str:
    """What a thing is called in the answer: the person's own word for it, else its title."""
    if item:
        own = str(item.get("name") or item.get("title") or item["id"].replace("_", " ")).lower()
        value = hud_plan._value_in(part, hud_plan._NUMBERS)
        if value and value == item["id"] and (said := re.search(rf"\b(?:{hud_plan._NUMBERS[value][0]})\b", part, re.I)):
            return said[0].lower()
        return own
    sort = widget["type"]
    if sort == "vital" and widget.get("title"):
        title = str(widget["title"]).lower()
        return title if re.search(r"\bbar$", title) else f"{title} bar"
    if sort == "counters":
        names = [str(row.get("name") or row["id"].replace("_", " ")).lower() for row in widget.get("items") or []]
        return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names) or "numbers"
    if sort == "minimap" and re.search(r"\bradar\b", part, re.I):
        return "radar"
    return _name(widget).split(' "')[0][4:]


def _covers(new: dict, old: dict) -> bool:
    """Does what a later wish touched make up for everything an earlier one did? {(id, "size" | "place" | "there"): value}"""
    return bool(old) and all(key in new or (key[0], "there") in new for key in old)


def _read_wish(spec: dict, wish: str, template: dict | None = None) -> tuple[dict, list[str], list[str]]:
    """What can be done with a wish by reading its words only: (spec, what was done, the parts nobody could do that way).
    What was done is measured in the result, never only claimed. Of two lines that want the opposite the later one counts."""
    now, done, left = spec, [], []
    for line in that_count(spec, wish, template):
        now, did, could_not, _what = _read_line(now, line, template)
        done, left = done + did, left + could_not
    return now, list(dict.fromkeys(done)), left


def that_count(spec: dict, wish: str, template: dict | None = None) -> list[str]:
    """The lines of a wish without those that a later one takes back."""
    lines = [line for line in wish.split("\n") if line.strip()]
    while len(lines) > 1:
        now, touched = spec, []
        for line in lines:
            now, _did, _could_not, what = _read_line(now, line, template)
            touched.append(what)
        old = next((number for number, what in enumerate(touched) if any(_covers(later, what) for later in touched[number + 1:])), None)
        if old is None:
            break
        lines.pop(old)
    return lines


def touches(spec: dict, wish: str, template: dict | None = None) -> dict:
    """What a wish is about, as far as its words say: {(id, "size" | "place" | "there"): value}."""
    out: dict = {}
    for line in wish.split("\n"):
        out.update(_read_line(spec, line, template)[3] if line.strip() else {})
    return out


def _read_line(spec: dict, wish: str, template: dict | None) -> tuple[dict, list[str], list[str], dict]:
    """One line of `_read_wish`, and what it touched. A sentence that wants two opposite things is not understood at all."""
    whole_line, wish = " ".join(wish.split()), wish.replace("\u2019", "'")
    now, done, left = spec, [], []
    touched: dict[tuple[str, str], Any] = {}
    last: tuple[str, str] | None = None

    def touch(name: str, aspect: str, value: Any) -> bool:
        """False when this very sentence has asked for the opposite already."""
        return touched.setdefault((name, aspect), value) == value and (aspect == "there" or touched.get((name, "there")) is not False)

    whole = [wish] if template and _ASKS.search(wish) and _answer_to(spec, wish, template)[0] and not re.search(r"[.;,!\n]\s*\w", wish) else []
    for part in whole or re.split(r"[.;,!?\n]|\band\b|\bthen\b|\bbut\b", wish):
        said = " ".join(part.split())
        if not [word for word in re.findall(r"[a-z]+", said.lower()) if word not in _NO_WISH]:
            continue
        if done and _REASON.search(said):
            continue                       # "..., I can't see anything": why they want it
        if last and re.match(r"not\b", said, re.I):       # "on the left, not on the right"
            wrong, _rest = hud_plan._where(said)
            stands = (_find(now, last[0]) or {}).get("anchor", "")
            if wrong and wrong in (stands, *stands.split("-")):
                return spec, [], [whole_line], {}
            continue
        size = _size_of(part)
        part = re.sub(r"\b(?:instead of|rather than|not)\s+(?:on|at|in|to|the)\b.*$", " ", part, flags=re.I) if size is not None and re.search(
            r"\w+ \w+.*\b(?:instead of|rather than|not)\b", part, re.I) and not re.match(r"[^,]*\b(?:should|must|do|does|is|are) not\b", part, re.I) else part
        part = re.sub(r"\bfrom (?:the )?(?:\w+[ -])?(?:left|right|top|bottom|middle|cent(?:er|re))(?: \w+)?(?= (?:in)?to\b)", " ", part, flags=re.I)
        away = bool(_AWAY.search(part)) and not (size and not _TAKE_AWAY.search(part))
        if away and _FOR_A_WHILE.search(part):
            left.append(said)
            continue
        place, rest = hud_plan._where(part)
        if not place and (to := _TO_PLACE.search(part)):
            place, rest = (to[1] or to[2]).lower(), part[:to.start()] + " " + part[to.end():]
        unclear = size is None or bool(_NOT.search(part)) and not size and (not away or bool(place))
        if unclear and not (template and _ASKS.search(part) and _CANNOT.search(part) is None):
            left.append(said)
            continue
        widget, item = _wished(now, rest)
        if widget is None and template and (place or _ASKS.search(part)) and not away:
            widget, item = _answer_to(now, rest, template)
            if widget is not None and (not place or place == widget["anchor"]) and not size:
                done.append(_already(rest, widget))
                continue
        nothing_named = not [word for word in hud_plan.telling(rest) if word not in _WISH_VERBS]
        if widget is None and last and (_IT.search(part) or nothing_named):
            widget = _find(now, last[0])
            item = _find(now, last[1]) if last[1] else None
        if widget is None:
            made = _added(now, part, place, template)
            if made:
                new = set(_all_ids(made[0])) - set(_all_ids(now))
                now, sentence = made
                done.append(sentence)
                for name in new:
                    touch(name, "there", True)
            else:
                left.append(said)
            continue
        last = (widget["id"], item["id"] if item else "")
        called, thing = _called_here(widget, None, part), _called_here(widget, item, part)
        change: dict[str, Any] = {}
        claims: list[str] = []
        if away and not place:
            gone = item["id"] if item else widget["id"]
            after = _apply(now, {"remove": [gone]})
            if gone in _all_ids(after):
                left.append(said)
                continue
            if not touch(gone, "there", False) or any(name == gone and aspect != "there" for name, aspect in touched):
                return spec, [], [whole_line], {}
            now, last = after, None
            done.append(f"Took away the {thing}.")
            continue
        fields: dict[str, Any] = {}
        if place and place != "center":
            # "To the left" says nothing about the height: what stands at the top stays at the top.
            half = "top" if widget["anchor"].startswith("top") else "bottom"
            goal = f"{half}-{place}" if place in ("left", "right") else place
            if not touch(widget["id"], "place", goal):
                return spec, [], [whole_line], {}
            if goal != widget["anchor"]:
                fields["anchor"] = goal
                claims.append(f"Moved the {called} to the {goal.replace('-', ' ')}.")
        about = item["id"] if item else widget["id"]
        can_grow = widget["type"] == "counters" or not item and (widget["type"] == "minimap" or widget["type"] in _WIDE)
        if size and can_grow:
            before = touched.get((about, "size"))
            if not touch(about, "size", size):
                return spec, [], [whole_line], {}
            if before == size and not fields:
                continue                   # "bigger, it is too small": the same wish twice
            size = 0 if before == size else size
        if size and widget["type"] == "counters":
            rows = [item] if item else widget["items"]
            for row in rows:
                if bool(row.get("big")) != (size > 0):
                    change.setdefault("set", {})[row["id"]] = {"big": True if size > 0 else None}
            if change:
                claims.append(f"Made the {thing} {'smaller' if size < 0 else 'larger'}.")
        elif size and can_grow:
            key = "size" if widget["type"] == "minimap" else "width"
            fields[key] = int((widget.get(key) or (216 if key == "size" else hud_plan.box(widget)[0])) * (.78 if size < 0 else 1.25))
            claims.append(f"Made the {called} {'smaller' if size < 0 else 'larger'}.")
        elif size:
            left.append(said)
        if fields:
            change.setdefault("set", {})[widget["id"]] = fields
        after = _apply(now, change) if change else now
        same = json.dumps(after["play"], sort_keys=True) == json.dumps(now["play"], sort_keys=True)
        if claims and not same:
            now = after
            done += claims
        elif said not in left:
            there = template and not size and (place or _ASKS.search(part)) and _answer_to(now, rest, template)[0]
            if there and (not place or place == there["anchor"]):
                done.append(_already(rest, there))
            else:
                left.append(said)
    return now, done, left, touched


def _added(spec: dict, part: str, place: str, template: dict | None) -> tuple[dict, str] | None:
    """ "I want to see my ammo": a number that this HUD does not have yet."""
    if template is None or not re.search(r"\b(?:see|show|add|display|want|need|give me|with|only|just)\b", part, re.I) or _CANNOT.search(part) or _AWAY.search(part):
        return None
    want = next((w for w in hud_plan._read_line(_asked(part)) if w["kind"] == "number" and w["value"]), None)
    if want is None or len(spec["play"]) > hud_rules.MOST_WIDGETS:
        return None
    game = hud_plan._Game(template, spec["theme"])
    ids = hud_plan._Ids()
    ids.taken |= set(_all_ids(spec))
    if want["value"] == "clock" and game.kind not in ("farm", "survival", "adventure", "rpg"):
        want = {**want, "value": "time"}                    # there a clock says how long the round takes, not how late it is
    made = hud_plan._figure(game, want, ids)
    place = {"left": "top-left", "right": "top-right", "center": "top"}.get(place, place)
    row = next((w for w in spec["play"] if w["type"] == "counters" and (not place or w["anchor"] == place) and len(w["items"]) < 4), None)
    if row is not None:
        change = {"set": {row["id"]: {"items": [*row["items"], made]}}}
        place = row["anchor"]
    else:
        stands = {w["anchor"] for w in spec["play"]}
        place = place or next((corner for corner in ("bottom-right", "top-right", "top-left", "top", "bottom-left") if corner not in stands), "top-right")
        change = {"add": [{"id": ids.new("numbers", f"numbers_{place}"), "type": "counters", "anchor": place, "items": [made]}]}
    after = _apply(spec, change)
    if made["id"] not in _all_ids(after):
        return None
    return after, f"Added {str(made.get('name') or want['words']).lower().strip()} at the {place.replace('-', ' ')}."


def simple_wish(spec: dict, wish: str, template: dict | None = None) -> tuple[dict, list[str]]:
    """What can be done with a wish by reading its words only: move, larger, smaller, away, one number more. (spec, what was done)"""
    after, done, _left = _read_wish(spec, wish, template)
    return (after, done) if done else (spec, [])


# ---------------------------------------------------------------------------
# Words for the AI
# ---------------------------------------------------------------------------

_FORMAT = """HOW A HUD IS WRITTEN (sizes in pixels of a 1920 x 1080 screen; the host draws it with the art of the theme)
anchor: top-left, top, top-right, bottom-left, bottom, bottom-right; widgets with one anchor stack, the first stands at the edge.
tone: panel line text muted accent good warn bad. icon: a plain word from the list below.
"row": true puts a widget beside the one before it instead of under it.
vital: title, icon, tone, note, width (384), low, sample {"value":0.82,"text":"82","pips":1,"pips_max":2,"note":"Backup drones"}
  bars of the same subject (armour, mana, strength, hunger) are thin bars inside it: items [{"id","title","icon","tone","sample":{"value":0.6}}], at most 3
objectives: title, width (388), sample {"clock":"04:12","rows":[{"icon","name","state","tone","value"}]}
minimap: size (216), sample (leave it as it is; it shows land and water, rooms or streets, whatever the game has)
  forward in the view of the player is up, the host turns it; "up":"north" keeps north up (strategy with a camera that turns freely)
unit: width (560), sample {"title","icon","value","text":"24 / 90","text_icon":"ammo","note","orders":["Attack","Hold the plaza"]}
abilities: items [{"id","icon","key","name","sample":{"state":"ready|active|waiting|locked","left":9,"total":14}}], shape hex round square
  (left and total are seconds, for active and waiting; key: 1, Q, Space, LMB, RMB, Wheel: a mouse is drawn for the last three)
counters: items [{"id","icon","name","big","sample":{"text":"24 / 90","tone":"text"}}], "column": true for one under the other
  (what stands after " / " is written small; "big": true only for the one number the game is about: ammo, speed; no name where the icon says it;
  up to six of a thing are pictures: sample {"pips":2,"pips_max":5} shows two of five stars, hearts or keys;
  a line of text that changes ("Your turn. Swap a card or pass", the name of the season) is one item alone with "wide": true and no name)
hotbar: slots, sample {"items":[{"icon","count","name"}],"selected":0}   reticle: style cross dot circle   boss: title, hidden, sample
message: lines, sample {"lines":[{"text","tone","icon"}]}: the ONE place for everything that just happened (never what a key does); each line
  goes away by itself after 4 seconds. A short report over the radio ("Can't get there") is such a line, no dialog   log: lines, sample
dialog: what somebody SAYS, with the name above it, bottom: hidden, sample {"who":"Anna","text":"Follow me"}. One for everybody who speaks
prompt: sample {"key":"F","text":"Board the ship"}: what one key does here and now, only while something is in reach;
  all keys that work at this moment, one or two words each: sample {"keys":[["H","One more card"],["S","Stay"]]}
"hidden": true for what is not there most of the time (a boss bar, a warning): it is left out of the picture you are shown
A menu: {"title","line","layout":"left|center|result","tone","icon","shows":["<id of a number>"],"items":[button card choice slots toggle slider stat text]}
  left: the main menu. center: a plate in the middle. result: the end of a round, a band with a sign (icon), the title and the stats large.
  button: text, icon, primary (one a menu, only for what most players want now), back (Esc does it; never primary)
  card: title, line, icon, tone, locked, selected, price, price_icon, map (leave it as it is). choice: text, icon, options [{"name","line","icon"}], value
  slots (a bag): columns 10, slots 40, sample {"items":[{"icon","count","name","line"}],"selected":0}. stat: text, value, icon.
  Every option and card says in its line what is different about it, in this game's words.
Names that come later may be longer than the samples: leave them room. "short" beside "play" says what stands there when a name has none:
{"Northern Control Tower":"North Tower"}. Words on a second line or a little smaller are the host's work."""

_CHANGE = """Answer with ONE JSON object and nothing else:
{"change": {"set": {"<id>": {only the fields that change}}, "remove": ["<id>"], "add": [whole widgets], "order": ["<id>", ...],
            "theme": "<id of another look>", "colors": {}, "controls": [["key","what"]], "marks": [], "short": {}, "screens": {"<name>": {fields; "items" replaces all of them}}},
 "why": ["one short plain sentence per change, for the owner of the game"]}
"set" also reaches a slot, a number or a menu item by its id. Never rename an id. Leave out what stays: a field you do not name is kept,
also inside "sample". To take one away write null: {"goal": {"sample": {"clock": null}}}. In "why" say only what your change really does.
The colours belong to the look and its art: change them only when the owner asks for it or something cannot be read."""


def _spec_text(spec: dict, about: str = "") -> str:
    """``about``: what somebody wants. The sentences of the rules are only shown to who has something to do with them."""
    slim = {key: spec[key] for key in ("kind", "theme", "colors", "controls", "language") if key in spec}
    slim["play"] = [{**w, "sample": "(drawn from the map of the game)"} if w["type"] == "minimap" else w for w in spec["play"]]
    slim["marks"] = spec.get("marks") or []
    if spec.get("short"):
        slim["short"] = spec["short"]
    slim["screens"] = {name: {**screen, "items": [{**item, "map": "(drawn from the map of the game)"} if "map" in item else item for item in screen["items"]]}
                       for name, screen in spec["screens"].items()} | ({} if hud_info.speaks_of(about) else hud_info.slim(spec))
    return json.dumps(slim, ensure_ascii=False, separators=(",", ":"))


def _icon_list(spec: dict) -> str:
    try:
        import hud_art
        names = list(hud_art.icon_names(spec["theme"]))
    except Exception:
        names = []
    return ", ".join(dict.fromkeys([*_icons_in(spec), *names[:260]]))


def _look_list(spec: dict) -> str:
    looks = hud_plan._looks().values()
    return "\n".join(f"{look['id']}: {look['name']}, {look['about']}" for look in looks if look.get("available", True)) or spec["theme"]


def _for_ai(problems: list[dict]) -> list[dict]:
    """Without what no design can change: the key hint is drawn by the host. An AI that hears of it repaints the whole look."""
    return [p for p in problems if p["id"] not in ("controls", "hints")]


def _problem_text(problems: list[dict]) -> str:
    problems = _for_ai(problems)
    rows = [f"- {p['what']}" + (f" (at {', '.join(p['sizes'])})" if p["sizes"] else "") + (f" [menu {p['screen']}]" if p["screen"] != "play" else "")
            for p in problems[:14]]
    return "\n".join(rows) or "- nothing"


def _improve_messages(template: dict, spec: dict, problems: list[dict], wish: str, started: bool, notes: Iterable[str] = (), tested: str = "") -> list[dict]:
    task = ("The owner of the game wants something changed. Do exactly that and only what follows from it."
            if wish else "Improve this first plan until it could be the HUD of a game people pay for. Keep what is already right.")
    system = "\n\n".join([
        "You design the screen of a computer game. You never draw; you fill in a HUD that an engine draws with finished art.",
        hud_rules.rules("designer", spec["kind"]), _FORMAT, "ICONS THAT EXIST\n" + _icon_list(spec),
        f"LOOKS THAT EXIST (now: {spec['theme']}; another one only when this one is wrong for the game)\n{_look_list(spec)}", _CHANGE])
    ask = [f"THE GAME\n{game_template.brief(template, limit=5000)}",
           f"THE HUD {'NOW' if started else 'PLAN'}\n{_spec_text(spec, wish + tested)}", "MEASURED PROBLEMS\n" + _problem_text(problems) + _notes(notes)]
    several = [line for line in wish.split("\n") if line.strip()]
    if spec.get("language") == "de":
        ask.append("THIS GAME SPEAKS GERMAN: every name, title and example on the screen is German. Ids stay English.")
    if tested:                              # a round of repairs: hud_mend.py says what the test has seen and how to answer
        return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join([*ask, tested])}]
    if at_the_table := table_game.for_designer(spec, template):
        ask.append(at_the_table)
    if not wish and (pages := hud_info.task(spec, template)):
        ask.append(pages)
    if not wish and (waiting := hud_plan.open_wishes(template, spec)):
        ask.append("WISHES OF THE OWNER THAT ARE NOT PLACED YET, because nobody could be sure what kind of thing they are\n" + "\n".join(f"{number}. {row}" for number, row in enumerate(waiting[:14], 1))
                   + "\nDecide for each what it IS: a line of text that changes, a number, a bar, a slot, places for things, the keys that work now, a short message, a list. "
                     "What is there only at one table, in one place or at one moment gets \"hidden\": true and its own id. What stands over somebody or beside a thing in the "
                     "world is no widget: the game does it, leave it out. Never use a piece of these sentences as a name. " + hud_answers.ask_where(waiting))
    if wish:
        numbered = "\n".join(f"{number}. {line}" for number, line in enumerate(several, 1)) if len(several) > 1 else wish
        ask.append(f"WHAT THE OWNER WANTS, in their own words\n{numbered[:6000]}")
        if len(several) > 1:
            ask.append('These are ' + str(len(several)) + ' wishes. Do every one of them, and beside "change" say for each number what became of it: '
                       '"wishes": {"1": "done", "2": "cannot"}. "done" only when your change really does it.')
        ask.append('What of this a HUD in this format cannot do (a film in a corner, a widget that does not exist, a shape the art does not have) you do not '
                   'replace by something else: leave it out and add "cannot": ["one short plain sentence for each: what they will not see, and why"] beside "change".')
        ask.append('When something comes and goes, how long it stays, what a number counts and what a button does is the work of the game\'s code and never a '
                   '"cannot". Make its place, and only when the code must do more than fill that place, add "code": ["<id of its place>: one short sentence to the programmer"]. Without a place on the screen a line under "code" does nothing.')
        ask.append('The owner reads "why" and "cannot" and knows nothing about how a screen is made: "why" has one short sentence for each wish, what they see now, '
                   'and no other changes; neither has words like widget, format, HUD or panel.')
    ask.append(task + " Places the owner named in the template stay unless the owner says otherwise. Check every word: is it this game's own word, "
                      "is it needed, is it at most four words long? Check every icon: does it show what it stands for? Answer now.")
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(ask)}]


def _notes(notes: Iterable[str]) -> str:
    """What DEX had to take off the last answer: whoever wrote it hears why, and can do it another way."""
    return "".join(f"\n- {row}" for row in notes)


def _look_messages(spec: dict, picture: str, problems: list[dict], wish: str, menu: str = "", said: Iterable[str] = (), notes: Iterable[str] = (),
                   waiting: Iterable[str] = (), tested: str = "") -> list[dict]:
    system = "\n\n".join([
        "You are the art director of a game studio. You see a picture of the game's screen, drawn by the engine with sample values.",
        hud_rules.rules("reviewer", spec["kind"]), _FORMAT, "ICONS THAT EXIST\n" + _icon_list(spec),
        _CHANGE.replace('{"change"', '{"good": true or false, "seen": ["what is wrong in the picture, worst first, at most five"],\n "change"'),
        'If the picture is good, answer {"good": true, "seen": [], "change": {}, "why": []}. Do not change things only to change something, '
        "and do not ask for anything the format above cannot say."])
    text = (f"The first picture is the screen while playing at 1920 x 1080{', the second is a menu' if menu else ''}. The world behind it is only a "
            f"stand-in and may be from another game: judge the screen, not the world.\n\nTHE HUD\n{_spec_text(spec)}\n\n"
            f"MEASURED PROBLEMS\n{_problem_text(problems)}{_notes(notes)}"
            + (("\n\nWISHES OF THE OWNER THAT ARE NOT ON THE SCREEN YET: place them now\n" + "\n".join(f"{number}. {row}" for number, row in enumerate(rows, 1))
                + "\n" + hud_answers.ask_where(rows)) if (rows := list(waiting)[:14]) else "")
            + ("\n\nWHAT THE DESIGNER SAYS WAS CHANGED: find each of it in the picture\n" + "\n".join(f"- {row}" for row in said) if said else "")
            + ("" if not wish else f"\n\nTHE DESIGNER HAD THIS TASK. Look whether nothing of the faults is left, put right what was measured, and change nothing else. When "
               f"something has to change, your answer has \"faults\" too, for the screen as it is then.\n{tested}" if tested else
               f"\n\nTHE OWNER HAD ASKED FOR THIS, so check that it is so\n{wish[:800]}"))
    content: list[dict] = [{"type": "text", "text": text}, {"type": "picture", "path": picture}]
    if menu:
        content.append({"type": "picture", "path": menu})
    return [{"role": "system", "content": system}, {"role": "user", "content": content}]


def for_provider(messages: list[dict], provider: str) -> list[dict]:
    """The messages of `look` with their pictures in the shape this provider wants (providers.image_part)."""
    import providers
    out = []
    for message in messages:
        content = message.get("content")
        if isinstance(content, list):
            content = [providers.image_part(provider, block["path"]) if block.get("type") == "picture" else block for block in content]
        out.append({**message, "content": content})
    return out


def _json(text: str) -> dict:
    """The one JSON object in an answer, even with words or a code fence around it."""
    text = str(text or "")
    start = text.find("{")
    while start >= 0:
        try:
            value, end = json.JSONDecoder().raw_decode(text[start:])
        except ValueError:
            start = text.find("{", start + 1)
            continue
        if isinstance(value, dict):
            # {"change": ..., "why": [...]}, "cannot": [...]}: closed one bracket too early, and the rest counts too.
            while more := re.match(r'\s*,\s*(?="\w+"\s*:)', text[start + end:]):
                start += end + more.end()
                try:
                    rest, end = json.JSONDecoder().raw_decode("{" + text[start:])
                except ValueError:
                    break
                value, end = {**rest, **value}, end - 1
            return value
        start = text.find("{", start + 1)
    raise ValueError("the answer holds no JSON object")


def _missed(answer: dict, wishes: list[str]) -> list[str]:
    """Of several wishes those that the answer neither did nor said no to. Left out is not done."""
    if len(wishes) < 2:
        return []
    if marks := _marks(answer, wishes):
        known = ("done", "cannot", "true", *(["code"] if _sentences(answer.get("code")) or _sentences(answer.get("cannot")) else []))
        return [wish for wish in wishes if marks.get(wish) not in known]        # "code" without a line for the programmer is nobody's work
    said = _sentences(answer.get("why")) + _sentences(answer.get("cannot")) + _sentences(answer.get("code"))
    if len(said) >= len(wishes):
        return []
    words = {word.rstrip("s")[:6] for word in hud_plan.telling(" ".join(said))}
    return [wish for wish in wishes if not words & {word.rstrip("s")[:6] for word in hud_plan.telling(wish) if word not in _WISH_VERBS}]


def _marks(answer: dict, wishes: list[str]) -> dict[str, str]:
    """{wish: "done", "cannot" or "code"}, as far as the AI says it for each number."""
    told = answer.get("wishes") or _change_of(answer).get("wishes")
    return {wish: str(told.get(str(number))).lower() for number, wish in enumerate(wishes, 1)} if isinstance(told, dict) else {}


def _change_of(answer: dict) -> dict:
    change = answer.get("change")
    if isinstance(change, dict):
        return {**({"info": answer["info"]} if "info" in answer else {}), **change}
    return {key: answer[key] for key in ("set", "remove", "add", "order", "colors", "controls", "marks", "short", "screens", "info") if key in answer}


# ---------------------------------------------------------------------------
# Plan, improve, draw, measure, look, correct
# ---------------------------------------------------------------------------

def _install(spec: dict, folder: Path) -> None:
    """The art of the look into the folder that the renderer reads."""
    import hud_art
    hud_art.install(spec["theme"], spec, folder)


class _Drawer:
    """Draws a spec at every size that counts."""

    def __init__(self, render: Callable | None, folder: Path, backdrop: str | None):
        self.render, self.folder, self.backdrop, self.count = render, folder, backdrop, 0
        self.trouble = ""

    def draw(self, spec: dict, words: dict | None = None) -> dict:
        """{"layouts": [...], "picture": path or None, "menu": path or None}. ``words``: the same screen with the longest names that will come."""
        self.count += 1
        guess = {"layouts": [_estimate(spec, size) for size in hud_rules.SIZES], "picture": None, "menu": None, "drawn": self.render is None}
        if self.render is None:
            return guess
        here = self.folder / f"hud-{self.count}"
        here.mkdir(parents=True, exist_ok=True)
        try:
            _install(spec, here / "assets")
        except Exception as exc:
            self.trouble = _plain(exc)
        menus = [name for name in _SCREENS_TO_DRAW if name in spec["screens"]]
        jobs = [{"screen": "play", "size": size} for size in hud_rules.SIZES] + [{"screen": "controls", "size": hud_rules.SIZES[1]}]
        jobs += [{"screen": name, "size": size} for name in menus for size in hud_rules.SIZES[:2]]
        jobs += [{"screen": "play", "size": size, "words": words} for size in hud_rules.SIZES[:2]] if words else []
        for job in jobs:
            job["backdrop"] = self.backdrop
            if tuple(job["size"]) == (1920, 1080) and job["screen"] in ("play", *menus[:1]):
                job["png"] = str(here / f"{job['screen']}.png")
        try:
            done = self._render(spec, here, jobs)
        except Exception as exc:                # a picture that fails is no reason to lose the design
            self.trouble = _plain(exc)
            return guess
        for job, row in zip(jobs, done):
            if job.get("words"):
                row["layout"]["longest"] = True
        pictures = {job["screen"]: str(row["png"]) for job, row in zip(jobs, done) if job.get("png") and row.get("png")}
        return {"layouts": [row["layout"] for row in done], "picture": pictures.get("play"), "menu": pictures.get(menus[0]) if menus else None, "drawn": True}

    def _render(self, spec: dict, here: Path, jobs: list[dict]) -> list[dict]:
        # hud_preview draws many pictures with one start of the engine; any other `render` gets them one by one.
        many = getattr(sys.modules.get(getattr(self.render, "__module__", "")), "render_many", None)
        if many is not None:
            # What is hidden most of the time (a boss bar) is not in the picture that is looked at, but it has to fit when it comes.
            for job in jobs:
                job["everything"] = not job.get("png")
            whole = {"screen": "play", "size": (1920, 1080), "backdrop": self.backdrop, "everything": True}
            return many(spec, here / "assets", [*jobs, whole])
        return [self.render(job.get("words") or spec, here / "assets", here / f"{'words-' if job.get('words') else ''}{job['screen']}-{job['size'][0]}x{job['size'][1]}.png", screen=job["screen"],
                            backdrop=job["backdrop"], size=job["size"]) for job in jobs]


def _estimate(spec: dict, size: tuple[int, int]) -> dict:
    """A layout without a picture: places and words, but nothing about how they look."""
    scale = min(size[0] / 1920, size[1] / 1080)
    return {"schema": "dex-hud-layout/1", "size": list(size), "scale": scale, "screen": "play", "widgets": (stands := hud_plan.places(spec, size)),
            "plates": [w["rect"] for w in stands if w["plate"]] + [
                [w["rect"][0] + w["rect"][2] * (n + .5) / len(row["items"]) - 44 * scale, w["rect"][1], 88 * scale, 100 * scale]
                for w in stands for row in spec["play"] if row["id"] == w["id"] and w["type"] == "abilities" for n in range(len(row["items"]))],
            "texts": [{"widget": widget["id"], "text": text, "full": text} for widget in spec["play"] for text in _texts_of(widget)],
            "icons": [], "missing_icons": []}


def _texts_of(widget: dict) -> list[str]:
    sample = widget.get("sample") or {}
    rows = [*(sample.get("rows") or []), *(sample.get("lines") or []), *(widget.get("items") or [])]
    said = [widget.get("title"), sample.get("title"), sample.get("text"), sample.get("note") or widget.get("note"), *(sample.get("orders") or [])]
    said += [row.get(key) for row in rows if isinstance(row, dict) for key in ("name", "title", "state", "text")]
    return [str(text) for text in said if isinstance(text, (str, int, float)) and str(text).strip()]


def _sizes(spec: dict) -> dict[tuple[str, str], float]:
    usual = {"minimap": ("size", 216), "unit": ("width", hud_plan.UNIT), "vital": ("width", hud_plan.VITAL)}
    out = {}
    for widget in spec["play"]:
        for key in ("size", "width"):
            most = widget.get(key) or (usual[widget["type"]][1] if usual.get(widget["type"], ("", 0))[0] == key else 0)
            if most:
                out[widget["id"], key] = most
    return out


def _smaller(before: dict, after: dict) -> set[str]:
    """The things of the play screen that are smaller in `after`."""
    now = _sizes(after)
    return {key[0] for key, size in _sizes(before).items() if key in now and now[key] < size}


def _called(spec: dict, names: set[str]) -> str:
    """"the map and the bar "Drone"": for a sentence that people read."""
    kinds = {"vital": "bar", "objectives": "goal", "minimap": "map", "unit": "selected unit"}
    rows = [f'the {kinds.get(w["type"], "part")}' + (f' "{w["title"]}"' if w.get("title") and w["type"] == "vital" else "") for w in spec["play"] if w["id"] in names]
    return " and ".join([", ".join(rows[:-1]), rows[-1]] if len(rows) > 1 else rows)


def _repair(spec: dict, problems: list[dict], asked: frozenset | set = frozenset()) -> dict | None:
    """What a ruler can put right without an AI: words that are cut, plates that cover too much or reach into the middle.
    What somebody `asked` to be larger stays as large: the others make room."""
    change: dict[str, dict] = {}
    widgets = {w["id"]: w for w in spec["play"]}
    for problem in problems:
        widget = widgets.get(problem["id"])
        if problem["screen"] not in ("play", "controls") or problem["bad"] < 2:
            continue
        if problem["kind"].startswith("cut: ") and widget and widget["type"] in ("vital", "objectives", "unit", "log"):
            change[widget["id"]] = {"width": min(640, (widget.get("width") or hud_plan.box(widget)[0]) + 44)}
        elif problem["kind"] == "in the middle" and widget and widget["type"] == "minimap" and (widget.get("size") or 216) > 160 \
                and widget["id"] not in asked:
            change[widget["id"]] = {"size": (widget.get("size") or 216) - 24}
        elif problem["kind"] == "too much covered":
            for sort, key, usual, least, step in (("unit", "width", hud_plan.UNIT, 480, 40), ("minimap", "size", 216, 160, 16),
                                                  ("vital", "width", hud_plan.VITAL, 340, 24)):
                large = next((w for w in spec["play"] if w["type"] == sort and (w.get(key) or usual) - step >= least
                              and w["id"] not in change and w["id"] not in asked), None)
                if large:
                    change[large["id"]] = {key: (large.get(key) or usual) - step}
    return _apply(spec, {"set": change}) if change else None


def _with_maps(spec: dict, template: dict) -> dict:
    """An AI never sees a map, so one that it adds gets the ground of this game here."""
    empty = [w for w in spec["play"] if w["type"] == "minimap" and not (w.get("sample") or {})]
    if empty:
        game = hud_plan._Game(template, spec["theme"])
        spec = deepcopy(spec)
        for widget in spec["play"]:
            if widget["type"] == "minimap" and not widget.get("sample"):
                widget["sample"] = hud_plan._map_sample(game, hud_plan.goals(game)[1])
    return spec


def _plain(exc: Exception) -> str:
    if isinstance(exc, (TypeError, KeyError, AttributeError, IndexError)):
        return "it was written in a form that I cannot read"
    return " ".join(str(exc).split())[:200] or type(exc).__name__


def _sentences(value: Any) -> list[str]:
    rows = value if isinstance(value, list) else [value] if isinstance(value, str) else []
    return [" ".join(str(row).split())[:200] for row in rows if isinstance(row, str) and row.strip()][:24]


def design(template: dict, ask: Ask | None, *, wish: str = "", render: Callable | None = None, look: Look | None = None, rounds: int = 2,
           start: dict | None = None, work_dir: str | Path | None = None, backdrop: str | None = None, keep: Iterable[str] = (),
           ready: tuple[dict, list[str], list[str]] | None = None, tested: str = "", guard: Callable[[dict, dict], dict] | None = None,
           filled: Iterable[str] = ()) -> dict:
    """{"spec", "picture", "report"}: the best HUD that could be made for this template.

    ask(messages, max_tokens) -> text; look(messages) -> text. In the messages for `look` a picture is a block
    {"type": "picture", "path": ...}; `for_provider` turns it into what a provider wants. render = hud_preview.render.
    start = the hud.json there already is (for a wish later on); without it the plan is made from the template.
    keep = the ids that were made larger by an earlier wish: they do not shrink again when something has to make room.
    ready = (spec, what was done, what is open) when the words of the wish were read already; else that happens here.
    tested = the wish is what a test of the finished game found (hud_mend.py), told and answered in the words of this text. Then a first
    answer that is a little out of order is not lost: the second call puts it right, and only the end has to be in order.
    guard(change, spec) -> change: what may not be done to this screen is taken out before it is done.
    filled = the ids that the code of the game fills already: a senseless name goes, but never the thing itself.
    report = {"by": "plan" | "ai", "rounds", "calls", "done": [plain sentences], "problems": [what is still wrong], "trouble": [...],
              "pictures": {"play", "menu"}}; after a wish also "cannot": [what of it no HUD can do, in the words of the AI],
              "code": [what of it the code of the game has to do, for the programmer and never for the owner],
              "marks": {wish: what the AI says became of it},
              "missed": [of several wishes those the AI left out], "away": the AI was asked and did not answer, "answers": those that were taken.
    Nothing here raises because of an AI or a picture: the last good version is returned.
    """
    folder = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="dex-hud-"))
    drawer = _Drawer(render, folder, str(backdrop) if backdrop else None)
    base = clean(start, before=start) if isinstance(start, dict) and start else plan(template)
    lines_of = None if wish or start else template      # a later wish of the owner counts more than the lines of the template
    report: dict[str, Any] = {"by": "plan", "rounds": 0, "calls": 0, "done": [], "problems": [], "trouble": [], "away": False, "missed": [], "answers": []}
    guarded, bearable = guard or (lambda change, _spec: change), 99 if tested else 20

    asked_larger: set[str] = set(keep)

    def judge(spec: dict, before: dict | None = None) -> dict:
        """Drawn and measured; what a ruler can put right is put right. `before` = the version this one was made from."""
        rows: list[dict] = []
        spec = _writable(_with_maps(spec, template))
        spec, senseless = hud_guard.tidy(hud_answers.machines(spec, template), template, filled)       # a design is not refused for a word: the word goes, and its writer hears of it
        spec = _writable(clean(spec, before=before or spec)) if senseless else spec
        grown = _smaller(spec, before) if before else set()
        if wish:
            asked_larger.update(grown)
        wanted, words_need_it = spec, set()        # what became wider for its words does not shrink again: the others make room
        while spec is not None and len(rows) < 4:
            shown = drawer.draw(spec, hud_plan.longest(spec, template))
            problems = check(spec, shown["layouts"], lines_of)
            rows.append({"spec": spec, "problems": problems, "score": _score(problems), **shown})
            words_need_it |= {p["id"] for p in problems if p["screen"] == "play" and p["kind"].startswith("cut: ")}
            spec = _repair(spec, problems, asked_larger | words_need_it)
        kept = min(rows, key=lambda row: (not row["drawn"], row["score"]))
        less = _smaller(wanted, kept["spec"])
        kept["made_room"] = [f"{_called(wanted, less & grown).capitalize()} could not become as large as planned: too much of the picture would be covered."] \
            if less & grown else [f"To make room, {_called(wanted, less)} became a little smaller."] if less and wish else []
        kept["notes"] = [f'"{text}" was taken off the screen, it means nothing to a player: say in one to three words what the thing IS.' for text in senseless[:6]]
        return kept

    def answered(answer: dict, change: dict, old: dict) -> dict:
        """What an AI answered, drawn and measured: which wishes it says are placed, and what of it could not stay."""
        held: list[dict] = []
        if lines_of:                         # a design may do everything but forget a wish
            change, held = hud_answers.keeping(change, lambda part: {row["what"] for row in hud_plan.not_shown(template, _apply(old["spec"], part))})
        spec = table_game.settled(_apply(old["spec"], change), template, whole=not wish)
        if look_up := hud_plan._art_icon():
            spec = hud_answers.told_apart(spec, old["spec"], lambda icon: look_up(spec["theme"], icon))
        if lines_of and (told := hud_answers.placed(answer, hud_plan.open_wishes(template, old["spec"])[:14], spec)):
            spec = {**spec, "placed": {**(spec.get("placed") or {}), **told}}
        new = judge(spec, old["spec"])
        gone = held + hud_answers.lost(change, new["spec"])
        new["notes"] = [f'"{row["id"]}" was not taken: {row["why"]}.' for row in gone] + new["notes"]
        new["said"] = hud_answers.true_words(_sentences(answer.get("why")), gone)
        return new

    def undrawn(new: dict, old: dict) -> bool:
        """A version nobody could draw is only guessed to be good: it never takes the place of one that was drawn."""
        return old["drawn"] and not new["drawn"]

    def _worth(new: dict, old: dict) -> int:
        """What the new version may cost in order: a screen with one more wish of the owner on it is worth a small fault, four at the most."""
        if wish or not lines_of:
            return 0
        return max(0, min(4, len(hud_plan.open_wishes(template, old["spec"])) - len(hud_plan.open_wishes(template, new["spec"])))) * 10

    first = best = judge(base)
    open_wishes: list[str] = []
    if wish:
        # Done by reading the words, so the wish is not lost when no AI answers.
        read, done, open_wishes = ready or _read_wish(base, wish, template)
        simple = judge(read, base) if done else None
        if simple and (simple["score"] > first["score"] + 20 or undrawn(simple, first)):
            open_wishes = [" ".join(wish.split())[:200]]
        elif simple:
            best, report["done"] = simple, done + simple["made_room"]
    asked = False
    if ask is not None:
        try:
            report.update(calls=report["calls"] + 1, away=True)
            text = ask(_improve_messages(template, base, first["problems"], wish, bool(start), tested=tested), 9000)
            report["away"] = False
            answer = _json(text)
            if wish:
                report["cannot"], work = hud_answers.loss_or_work(_sentences(answer.get("cannot") or _change_of(answer).get("cannot")))
                report["code"] = list(dict.fromkeys([*_sentences(answer.get("code") or _change_of(answer).get("code")), *work]))
                several = [line for line in wish.split("\n") if line.strip()]
                report["missed"], report["marks"] = _missed(answer, several), _marks(answer, several)
            new = answered(answer, guarded(_change_of(answer), base), {**first, "spec": base}) if _change_of(answer) or not wish else first
            # A wish may cost a little order; a design without a wish may not become worse.
            if undrawn(new, first):
                report["trouble"].append("The AI's first change could not be drawn and was not taken.")
            elif new["score"] <= first["score"] + (bearable if wish else _worth(new, first)) and (not wish or new is not first and new["spec"] != (base if tested else first["spec"])):
                best, asked, open_wishes = new, True, []
                report["answers"].append(answer)
                report["by"], report["done"] = "ai", new["said"] + new["made_room"]
            elif new is first:
                report["trouble"].append("The AI changed nothing.")
            else:
                report["trouble"].append("The AI's first change made it worse and was not taken.")
        except Exception as exc:
            report["trouble"].append(f"The AI's first answer could not be used: {_plain(exc)}")
    for number in range(max(0, rounds)):
        measured = [p for p in _for_ai(best["problems"]) if p["bad"] > 1]
        try:
            if look is not None and best["picture"]:
                report["calls"] += 1
                waiting = hud_plan.open_wishes(template, best["spec"]) if lines_of else []
                answer = _json(look(_look_messages(best["spec"], best["picture"], best["problems"], wish, best["menu"] or "", report["done"], best["notes"], waiting, tested=tested)))
                if answer.get("good") is True and not measured and not best["notes"]:
                    if told := hud_answers.placed(answer, waiting[:14], best["spec"]):
                        best["spec"]["placed"] = {**(best["spec"].get("placed") or {}), **told}
                    report["rounds"] = number + 1
                    break
            elif ask is not None and asked and (measured or best["notes"]):
                report["calls"] += 1
                answer = _json(ask(_improve_messages(template, best["spec"], measured, wish, True, best["notes"], tested=tested), 6000))
            else:
                break
            report["rounds"] = number + 1
            change = _change_of(answer)
            if not change:
                break
            new = answered(answer, guarded(change, best["spec"]), best)
        except Exception as exc:
            report["trouble"].append(f"The AI could not check it again: {_plain(exc)}")
            break
        if undrawn(new, best):
            report["trouble"].append("A correction could not be drawn and was not taken.")
            break
        if new["score"] > best["score"] + _worth(new, best):
            report["trouble"].append("A correction made it worse and was not taken.")
            break
        best, report["by"] = new, "ai"
        report["answers"].append(answer)
        report["done"] += new["said"] + new["made_room"]
    if tested and best["score"] > first["score"] + 20:
        report["trouble"].append("After two answers the screen was still out of order, so nothing was taken: " + "; ".join(p["what"] for p in best["problems"][:4]))
        best = first
        report.update(by="plan", done=[], answers=[])
    report["trouble"] += best["notes"]        # what still means nothing after all rounds is never shown
    if drawer.trouble:
        report["trouble"].append(f"A picture could not be drawn: {drawer.trouble}")
    report["trouble"] += [f'I could not do this without the AI: "{part}"' for part in open_wishes]
    report["trouble"] += [f'This line of yours is not on the screen yet: "{row["line"]}"' if row["where"] == "screen" else
                          f'This is not on its page yet: {row["what"]}' if row.get("page") else f'I could not make a menu out of this line of yours: "{row["line"]}"'
                          for row in (hud_plan.not_shown(lines_of, best["spec"]) if lines_of else ()) if row.get("sure", True)]
    report["problems"] = best["problems"]
    report["done"] = list(dict.fromkeys(report["done"]))
    report["pictures"] = {"play": best["picture"], "menu": best["menu"]}
    return {"spec": best["spec"], "picture": best["picture"], "report": report}


# ---------------------------------------------------------------------------
# For people and for the code writer
# ---------------------------------------------------------------------------

_PLACE_WORDS = {"top-left": "Top left", "top": "Top middle", "top-right": "Top right", "left": "Left", "center": "Middle", "right": "Right",
                "bottom-left": "Bottom left", "bottom": "Bottom middle", "bottom-right": "Bottom right"}


def in_words(spec: dict) -> list[str]:
    """The HUD as short lines for people, like the ones in the template: "Top left: Drone bar, backup drones"."""
    spec, out = clean(spec, before=spec, most=40), []
    for widget in spec["play"]:
        sort, sample = widget["type"], widget.get("sample") or {}
        names = ["one line of text" if item.get("wide") else str(item.get("name") or item["id"].replace("_", " ").capitalize()) for item in widget.get("items") or []]
        text = {
            "vital": f"{widget.get('title') or 'Health'} bar" + "".join(f", {str(item.get('title') or item['id']).lower()}" for item in widget.get("items") or [])
                     + (f", {str(sample['note']).lower()}" if sample.get("note") else ""),
            "objectives": "your goal and how far you are", "minimap": "a small map",
            "unit": "the selected unit, how it is and what it does", "abilities": ", ".join(names), "counters": ", ".join(names),
            "hotbar": "what you carry", "reticle": "the sight", "boss": "the strength of a boss, only while there is one",
            "message": "short warnings, only when something happens", "log": "the last messages", "dialog": "talks",
            "prompt": "the keys that work right now" if sample.get("keys") else "what a key does here",
        }[sort]
        out.append(f"{_PLACE_WORDS.get(widget['anchor'], 'Top')}: {text}")
    return out


def code_brief(spec: dict, by_dex: Iterable[str] = (), guided: tuple[set[str], set[str]] | None = None) -> str:
    """What the code writer has to send, id by id, with the calls of crate::hud (HUD_API.md). ``by_dex``: what the host does itself.
    ``guided``: the host turns the pages too, and these are the buttons and the pages it looks after (host_flow.done)."""
    spec = clean(spec, before=spec, most=40)      # hud.json may have been written by hand
    lines = [hud_rules.FOR_CODE, "",
             "use crate::hud::{Hud, HudClick, HudMap, Mark, Ring, Row, Item};   // in every file that needs them; Hud is a resource: ResMut<Hud>",
             "Numbers may be f32, f64 or whole numbers, words &str or String or anything that prints.",
             "", "EVERY FRAME WHILE PLAYING (these ids exist, no others)"]
    slow: list[str] = []
    struck = next((widget["id"] for widget in spec["play"] if widget["type"] == "vital"), "")
    for widget in spec["play"]:
        name, sort, sample = widget["id"], widget["type"], widget.get("sample") or {}
        place = _PLACE_WORDS.get(widget["anchor"], "").lower()
        if sort == "vital":
            lines.append(f'- {name} ({widget.get("title") or name}, {place}): hud.value("{name}", part);  // 0.0 to 1.0')
            if sample.get("text"):
                lines.append(f'    hud.text("{name}", ...);  // the number beside it, like "{sample["text"]}"')
            if sample.get("pips_max"):
                lines.append(f'    hud.pips("{name}", have, of);  // {sample.get("note") or widget.get("note") or "spare ones"}')
            elif sample.get("note"):
                lines.append(f'    hud.note("{name}", ...);  // like "{sample["note"]}"')
            for item in widget.get("items") or []:
                lines.append(f'- {item["id"]} (a thin bar in the same plate): hud.value("{item["id"]}", part);  // {item.get("title") or item["id"]}, 0.0 to 1.0')
        elif sort == "objectives":
            row = next(iter(sample.get("rows") or []), {"name": "Goal"})
            chain = "".join(f'.{key}("{row[key]}")' for key in ("icon", "tone", "state") if row.get(key)) + (f'.value({row["value"]})' if "value" in row else "")
            lines.append(f'- {name} ({place}): hud.title("{name}", "{widget.get("title") or "Goal"}");')
            lines.append(f'    hud.rows("{name}", vec![Row::new("{row.get("name")}"){chain}, ...]);')
            states = list(dict.fromkeys(str(r["state"]) for r in sample.get("rows") or [] if r.get("state")))
            lines.append(f"    // one row per goal of now, at most {hud_rules.MOST_ROWS}"
                         + (f'; states are one word, like {", ".join(states)}' if states else "") + '; done: icon "check", tone "good"')
            if sample.get("clock"):
                lines.append(f'    hud.clock("{name}", seconds);  // only while time matters')
        elif sort == "minimap":
            lines.append(f"- {name} (map, {place}): build it new every frame from the real positions")
            lines.append("    let mut map = HudMap::new(Vec2::new(min_x, min_z), Vec2::new(max_x, max_z));")
            if sample.get("sea"):
                lines.append("    map.sea(); map.land(position, metres_from_its_middle_to_the_shore);   // every island, once each")
            else:
                lines.append("    map.water(from, to, metres_wide);   // where a river, a lake or ice is; the same place twice is round")
            lines.append('    map.road(from, to, metres_wide); map.block(corner, corner); map.ring(position, metres, "warn"); map.dot(position, "bad");')
            lines.append(f'    map.me(own_figure, heading); hud.map("{name}", map);  // own side "good"; enemies "bad", only those the player knows of')
            lines.append("    // every position is a Vec3 of the world, heading a Vec3 that points forward" + ("; north stays up" if widget.get("up") == "north" else ""))
        elif sort == "unit":
            lines.append(f'- {name} (selected unit, {place}): hud.show("{name}", something_is_selected);')
            lines.append(f'    hud.title("{name}", "{sample.get("title", "")}"); hud.icon("{name}", "{sample.get("icon", "")}"); hud.value("{name}", health_part);')
            orders = ", ".join(json.dumps(str(order), ensure_ascii=False) for order in sample.get("orders") or ["Move"])
            lines.append(f'    hud.note("{name}", "{sample.get("note", "")}"); hud.orders("{name}", &[{orders}]);  // what it does now, then next; &[] for none')
            if sample.get("text"):
                lines.append(f'    hud.text("{name}", ...);  // {sample.get("text_icon") or "what it carries"}, like "{sample["text"]}"')
        elif sort == "abilities":
            lines.append(f"- slots, {place}: for each one of hud.ready(id), hud.active(id), hud.waiting(id, seconds_left, seconds_total), hud.locked(id)")
            lines.append("    hud.active_for(id, seconds_left, seconds_total) instead of hud.active(id) while it works for a while: the slot counts down")
            for item in widget["items"]:
                lines.append(f'    "{item["id"]}" = {item.get("name") or item["id"]}' + (f', key {item["key"]}' if item.get("key") else ""))
            lines.append('    hud.text(id, "2") writes on a slot how many are left or what it costs; hud.locked(id) when none is left')
            if spec["kind"] == "tower_defence":
                lines.append("    the number in a name is the price: keep hud.json and your numbers the same; hud.locked(id) while there is too little money")
            lines.append("    a click on a slot arrives as HudClick with this id and must do the same as its key")
        elif sort == "counters":
            for item in widget["items"]:
                values = item.get("sample") or {}
                if item.get("wide"):
                    lines.append(f'- {item["id"]} (a line of text, {place}): hud.text("{item["id"]}", ...);  // what is true now, in a few words')
                    continue
                lines.append(f'- {item["id"]} ({item.get("name") or item["id"]}, {place}): ' + (
                    f'hud.pips("{item["id"]}", have, of);  // like {values["pips"]} of {values["pips_max"]}, drawn as pictures' if values.get("pips_max") and "pips" in values
                    else f'hud.text("{item["id"]}", ...);  // like "{values.get("text", "12")}"'))
        elif sort == "hotbar":
            first = next((item for item in sample.get("items") or [] if item), {})
            icon, called = first.get("icon", "bag"), first.get("name") or hud_plan.sentence(str(first.get("icon", "bag")))
            lines.append(f'- {name} ({widget.get("slots") or 8} slots, {place}): hud.items("{name}", vec![Item::new("{icon}").name("{called}").count(3), Item::empty()]);')
            lines.append(f'    hud.select("{name}", slot_from_0);  // a click arrives as HudClick {{ id: "{name}", value: "2" }}')
        elif sort == "reticle":
            lines.append(f'- {name} (sight): hud.tone("{name}", "bad") while an enemy is under it, else "text"; hud.hit("{name}") when a shot lands')
        elif sort == "boss":
            lines.append(f'- {name}: hud.show("{name}", boss_is_fighting); hud.title("{name}", "{widget.get("title") or "Boss"}"); hud.value("{name}", part);')
        elif sort == "message":
            said = next(iter(sample.get("lines") or []), {"text": "Look here", "tone": "warn"})
            slow.append(f'- once, when it happens: hud.say_as("{said.get("text")}", "{said.get("tone") or "warn"}");')
        elif sort == "log":
            slow.append(f'- hud.log("{name}", who, short_text);')
        elif sort == "dialog":
            slow.append(f'- hud.dialog("{name}", who, text, &["Yes", "No"]); &[] when there is nothing to answer; the answer arrives as '
                        f'HudClick {{ id: "{name}", value: "Yes" }}; then hud.end_dialog("{name}")')
        elif sort == "prompt" and sample.get("keys"):
            rows = ", ".join(f'("{key}", "{text}")' for key, text in sample["keys"][:2])
            slow.append(f"- hud.keys(&[{rows}]): every frame, only the keys that work at this moment")
        elif sort == "prompt":
            slow.append(f'- hud.prompt("{sample.get("key") or "E"}", "{sample.get("text") or "Open"}"): every frame while it can be done')
    slow += [f'- hud.hit("{struck}"), once when it is hit: its bar flashes'] if struck else []
    lines += ["", "WHEN IT HAPPENS", *slow,
              '- something about the whole picture, every frame while it lasts: hud.cover("dark", 0.9, "Signal lost"); a flash after a hit: '
              'hud.cover("bad", strength, "") with a strength that falls to 0. Never a Node or a sheet of your own',
              '- hud.say("..."): a few words about something big that just happened.'
              + ("" if any(line.startswith(("- hud.keys(", "- hud.prompt(")) for line in slow) else ' hud.prompt("E", "Open the door"): every frame while a thing is in reach.')]
    marks = [mark for mark in spec.get("marks") or [] if mark.get("name")]
    if marks:
        mark = marks[0]
        lines.append(f'- names over places, every frame: hud.mark("{hud_plan.slug(mark["name"])}", Mark::new(position + Vec3::Y * 6.0).name("{mark["name"]}")'
                     f'.icon("{mark.get("icon", "flag")}").tone("{mark.get("tone", "accent")}").note(format!("{{metres:.0}} m")));'
                     "  .important(): the goal of now; out of sight it waits at the edge, with .inside_only() it does not")
    ring = 'hud.ring(entity, Ring::new(its_feet, metres).tone("good"))' if any(w["type"] == "unit" for w in spec["play"]) else \
        'hud.ring("goal", Ring::new(position, metres).tone("accent"))'
    lines.append(f"- rings on the ground, every frame: {ring}; .part(0.6) is progress, .dashed() a reach")
    if not any(widget["type"] == "minimap" for widget in spec["play"]):         # with a map the place of map.me is known
        lines.append("- hud.figure(position, metres): where the player's own figure is, so that no name covers it")
    lines.append('- once: hud.short("Old Control Tower", "Tower") for a name without room')
    lines.append('- small bars over hurt units, every frame: hud.unit_bar(entity, position, part, "good"), enemies "bad"; none over unhurt ones')
    icons = list(dict.fromkeys([*_icons_in(spec["play"]), *_icons_in(spec.get("marks") or []), *(spec.get("icons") or [])]))
    lines += ["", "ICONS THIS GAME HAS (others are not drawn): " + ", ".join(icons),
              "", *(host_flow.brief(spec, guided) if guided else ["MENUS: hud.screen(name) opens, hud.close() closes, hud.open() -> Option<&str> says which one is open. A click only arrives as",
              'HudClick { id, value }; your code does what it says. value is a String: the option, "on" or "off", "0.65", or empty; '
              "click.number() is an f32, click.is_on() a bool.",
              "While hud.open().is_some() the game stands still, your own keys do nothing and a click is no order: only the buttons count."])]
    known = set() if guided else hud_info.ids(spec) | set(hud_info.all_of(spec))
    for name, screen in spec["screens"].items():
        items, notes = [], []
        if name in known:
            continue
        for item in screen["items"]:
            if item["id"] in known or guided and (item["id"] in guided[0] or item["id"] in by_dex or item["type"] in ("text", "stat")):
                continue
            said = item.get("text") or item.get("title") or ""
            if item["type"] == "choice":
                said += f": {' / '.join(o if isinstance(o, str) else str(o.get('name')) for o in item.get('options') or [])}"
            items.append(f'{item["id"]} ({item["type"]}{", " + said if said else ""})')
            if item["type"] == "slots":
                thing = next((row for row in (item.get("sample") or {}).get("items") or [] if row), {"icon": "bag", "name": "Bag"})
                notes.append(f'  {item["id"]}: hud.items("{item["id"]}", vec![Item::new("{thing.get("icon")}").name("{thing.get("name")}")'
                             f'.line("one short sentence what it is good for").count(2), ...]) whenever the bag changes; a click has the number of the slot as value')
            if item.get("price") and not any("is the price" in note for note in notes):
                notes.append(f'  a card with a price: hud.text("{item["id"]}", "{item["price"]}") is the price; a click buys it; '
                             f'hud.lock("{item["id"]}", true) while there is too little money')
        lines += [f'- "{name}": ' + "; ".join(items), *notes] if items or not guided else []
    end = '"victory"' + (' or "defeat"' if "defeat" in spec["screens"] else "")
    lines += _says_what_is_so(spec, {"full_screen", *by_dex}, guided[0] if guided else set())
    last = next((item["id"] for item in (spec["screens"].get("victory") or {}).get("items") or [] if item["id"].startswith("next_")), "")
    places = [item.get("title") for item in (spec["screens"].get("map_select") or {}).get("items") or [] if item["type"] == "card" and item.get("title")]
    won = (spec["screens"].get("victory") or {}).get("line") or ""
    taken = f'"{places[-1]} is yours"' if places and won.endswith("is yours") else "what was won"
    lines += [f'- the round is over, once or every frame: flow.won({taken}){end.count("defeat") * ", flow.lost(why it was lost)"}: a few words for the result'] if guided else [
        '- at the start: hud.screen("main_menu") unless DexFilm.filming',
        '- Esc: if keys.just_pressed(KeyCode::Escape) && hud.open().is_none() { hud.screen("pause"); }   that is all: a menu with a back button',
        "  closes by Esc by itself, and a key that a menu or a talk has used (Esc, Enter, arrows, WASD, Space, 1-6) is not pressed for your code",
        "- compare hud.open() at once and do not keep it: it borrows hud. hud.talking() is true while a talk waits for an answer",
        f'- a round is over: first the truth of THIS round, hud.note("victory", {taken}){end.count("defeat") * ', hud.note("defeat", why it was lost)'}, '
        f'hud.text(stat_id, ...) for every number{f', hud.lock("{last}", true) when nothing comes next' if last else ""}; then hud.screen({end})',
        "- hud.say(..) is not seen while a menu is open",
        f"- open_<name> and pause_<name> open the screen <name>{f' ({hud_info.by_hand(spec)}: all written)' if known else ''}; back closes it or opens the one before"]
    lines += [
        "- if !hud.over_ui() { clicks in the world }: a click on a plate is no order. It stays true until the button is up again",
        "- send only near names and small bars: 24 and 80 are drawn",
        '- the list of keys is there already (H opens it); write no list of keys yourself. A new key may be told once, in a short hud.say when it is needed. A key of your game that is not on it: hud.key("Tab", "Next drone") at the start']
    return "\n".join(lines)


def _says_what_is_so(spec: dict, by_dex: set[str], marked: set[str] = frozenset()) -> list[str]:
    """How a menu shows what is open, chosen and set: without these calls it shows the example for ever."""
    lines = []
    for name, screen in spec["screens"].items():
        cards = [item for item in screen["items"] if item["type"] == "card" and not item.get("price")]
        if not cards or lines:
            continue
        shut = next((card["id"] for card in cards if card.get("locked")), "")
        if cards[0]["id"] in marked:            # levels.rs knows which are open, flow.rs starts the chosen one
            continue
        go = next((item["id"] for item in screen["items"] if item["type"] == "button" and item.get("primary")), "")
        lines += [f'- cards of "{name}": a click only chooses one{f", {go} starts it" if go else ""}. Every frame while it is open, for every card: '
                  f'hud.choose("{cards[0]["id"]}", "on"), "off" for the others'
                  + (f'; hud.lock("{shut}", closed) with true or false, they do not open by themselves' if shut else "") +
                  f'; hud.note("{(shut or cards[0]["id"])}", ...) when its small line "{next(card.get("line") or "" for card in cards if card["id"] == (shut or cards[0]["id"]))}" '
                  "is no longer true"]
    rows = [(item, value) for screen in spec["screens"].values() for item in screen["items"] if item["id"] not in by_dex
            and (value := {"slider": "0.70", "toggle": "on"}.get(item["type"]) or (_first_option(item) if item["type"] == "choice" else ""))]
    if rows:
        shown = list({item["type"]: f'hud.choose("{item["id"]}", "{value}")' for item, value in reversed(rows)}.values())
        lines.append("- sliders, switches and choices show what your code says, at the start and whenever it changes: " + ", ".join(reversed(shown))
                     + ". hud.chosen(id) -> String reads it")
    return lines


def _first_option(item: dict) -> str:
    first = next(iter(item.get("options") or []), "")
    return str(first.get("name") if isinstance(first, dict) else first)
