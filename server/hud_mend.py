"""A round of repairs on the screen that DEX draws. What a test of the finished game found there ("One short line" beside a number, two
keys with the same words, a choice that is missing in a menu, words that are cut) is put right in hud.json, by the designer AI and the
ruler of hud_designer.py, before anybody writes code. The code then gets only what is left, with the ids that are new.

    mend(project_dir, chat_folder, template, faults, code, ask=, look=, pictures=, log=)
        {"changed": bool, "done": {number: True}, "code": {number: what the code still has to do}, "new": [ids], "gone": [ids],
         "said": [plain sentences for the owner], "words": what the file says differently now, "about": {number: the part of it for this fault}}

``faults`` are problems of a review, numbered from 1 in this order. A fault that is in neither "done" nor "code" could not be repaired
here. Nothing raises because of an AI: then the ruler has done what it can and the rest is the code's.

What an answer says of itself is compared with the file: only what really is different there counts as done and is told to the owner.
Three things an answer can never do: take away an id that the code uses or a button that the owner asked for, paint the whole screen in
another look, or make something smaller that no fault speaks of. A dead button that nobody asked for may go.
"""

from __future__ import annotations

import json
import re
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any, Callable, Iterable

import bevy_world
import fault_places
import hud_designer
import hud_info
import hud_plan
import hud_step
import round_proof

MOST_FAULTS = 8
MOST_CODE = 3200                # letters of code lines that the designer reads
MOST_PICTURES = 3
_HAS_WIDTH = ("vital", "objectives", "unit", "log")     # the ruler of hud_designer makes these wider

_TASK = """A TEST OF THE REAL GAME HAS FOUND THESE FAULTS{seen}
{faults}

WHAT LIVES WHERE
In this file: every name beside a number or a bar, the list of the keys ("controls"), every menu with its title, rows and choices, places, \
sizes, widths, and what is hidden. Not in this file: the value beside a name, the moment when something shows, what a button does, the world \
and everything in it. Those come from the code of the game.

WHAT THE CODE SENDS NOW
{code}

WHAT THE KEYS DO, from the plan of the game
{keys}

HOW TO REPAIR
- Do only what takes these faults away. The look, the colours, the places and every other word stay as they are.
- A name that tells a player nothing (a leftover like "Field 3") goes: "name": "" when the code sends whole words there, else one to three \
words that say what the thing is. The id stays, because the code fills it. "sample" is only the example for the picture: give a thing without a \
name the words the code really sends, at most four, as "sample": {{"text": "..."}}. No example is an order: never tell the developer to send it, \
but what the thing tells the player at every moment of the game ("whose turn it is and what he can do now").
- The list of the keys: at most 40 letters for each key, no two alike, and it says what happens to whom. A key that the game does not have goes.
- Nothing the code fills is taken away, even when the picture shows it with a senseless example. A button goes only when it is named above as \
one that may go: "remove": ["its id"], and the others keep their places.
- What no fault speaks of does not get smaller, narrower or hidden.
- A row or choice that a menu lacks: give the "items" of that menu again, the old ones as {{"id": "..."}}, with the new one at its place. The \
code hears of a new id from DEX.
- The start menu has buttons only. A choice (how strong the others are) stands on a page of its own with a back button, and the start menu gets a \
button whose id is the name of that page.
- A page of text that the game writes over its own picture belongs into a menu page of its own, with "text" rows and a back button. A button \
whose id is the name of a page opens that page by itself.
- Words that are cut: first give them room here (width, lines, a better place). Only when there is no room the code sends less; then say how \
many letters fit.

Answer with the one JSON object described above. Beside "change" and "why" say for every number what became of it:
"faults": {{"1": {{"screen": "done", "code": ""}}, "2": {{"screen": "no", "code": "Send ..."}}}}
"screen": "done" when your change does all that this file can do about it, "no" when nothing in this file helps. "code": one or two sentences to \
the developer, with the ids, what the code still has to do until nothing of the fault is left; "" when that is nothing.
"why": one short plain sentence for each fault you repaired, what the owner of the game sees now. He knows nothing about files, ids or code."""


def mend(project_dir: str | Path, chat_folder: str | Path, template: dict, faults: list[dict], code: dict[str, str], *, ask: Callable | None = None,
         look: Callable | None = None, pictures: Iterable[str | Path] = (), log: Callable[[str], None] = lambda _text: None) -> dict:
    out: dict[str, Any] = {"changed": False, "done": {}, "code": {}, "new": [], "gone": [], "said": [], "words": "", "about": {}}
    root = Path(project_dir) / "Bevy"
    old = hud_step.of_the_game(root)
    faults = list(faults)[:MOST_FAULTS]
    if old is None or not faults:
        return out
    with hud_step._one_round(project_dir), tempfile.TemporaryDirectory(prefix="dex-mend-", ignore_cleanup_errors=True) as folder:
        work = hud_step._Work(Path(folder), template, None, hud_step.can_draw(), log)
        begun = hud_designer.clean(old, before=old, most=40)
        paged, pages = hud_info.mend(begun, faults, template, code)       # a button "Rules" behind which nothing is: DEX makes the page
        spec, report, done = _by_ruler(work, paged, faults, code)
        done |= set(pages)
        left = [number for number in range(1, len(faults) + 1) if number not in done]
        if left and ask is not None:
            spec, report, done, out["code"], out["said"] = _by_ai(work, spec, faults, left, done, code, ask, look, list(pictures)[:MOST_PICTURES], root)
        out["code"].update({number: text for number, text in pages.items() if text})
        out["said"] = [*out["said"], *hud_info.told(begun, spec)] if pages else out["said"]
        out["done"] = {number: True for number in done if number in pages or not still_there(faults[number - 1], begun, spec)}
        if hud_step._seen(spec) == hud_step._seen(begun):
            return {**out, "done": {}, "said": []}
        out["said"] = _true_ones(out["said"], faults, set(out["done"]), _only_examples(spec))
        out["words"] = _difference(begun, spec)
        out["about"] = {number: _difference(begun, spec, item) or out["words"] for number, item in enumerate(faults, 1)}
        hud_step.install(root, spec)
        bevy_world.steps_anew(root, template)
        shown = (report.get("pictures") or {}).get("play")
        hud_step.put(chat_folder, template, spec, by="build", done=out["said"], taken=True, pictures={"play": shown} if shown else {})
    before, now = hud_designer._all_ids(old), hud_designer._all_ids(spec)
    by_dex = hud_info.ids(spec)
    out.update(changed=True, new=[name for name in dict.fromkeys(now) if name not in before and name not in by_dex],
               gone=[name for name in dict.fromkeys(before) if name not in now])
    log("screen repaired: " + json.dumps({key: out[key] for key in ("done", "code", "new", "gone", "words")}, ensure_ascii=False))
    return out


# -- without an AI ------------------------------------------------------------

def _by_ruler(work: hud_step._Work, spec: dict, faults: list[dict], code: dict[str, str]) -> tuple[dict, dict, set[int]]:
    """Words that are cut get more room as far as a ruler can give it, measured with the very words of the real game. That costs nothing."""
    where = {}                                  # number of the fault: {words that are cut: the thing they stand in}
    probe = deepcopy(spec)
    for number, item in enumerate(faults, 1):
        if item.get("kind") not in ("text", "fixed words") or not work.drawing:         # without a drawing nobody measures anything
            continue
        rooms = {str(row.get("text")): str(row.get("id") or "") for row in item.get("cut") or [] if isinstance(row, dict)}
        where[number] = {}
        for text in cut_words(item):
            names = [rooms[text]] if rooms.get(text) else ids_of(text, spec, code)
            widget = next((row for row in probe["play"] for name in names if name in (row["id"], *(one.get("id") for one in row.get("items") or []))), None)
            if widget and item["kind"] == "text" and widget["type"] in _HAS_WIDTH:
                _put(widget, names, text)
            where[number][text] = widget["id"] if widget and widget["type"] in _HAS_WIDTH else ""
    if not any(all(places.values()) for places in where.values() if places):
        return spec, {}, set()
    made = work.design(probe, "", None, None, 0)
    now, wider = {row["id"]: row for row in made["spec"]["play"]}, {}
    for row in probe["play"]:
        fields = {key: now[row["id"]][key] for key in ("width", "lines") if row["id"] in now and now[row["id"]].get(key) and now[row["id"]][key] != row.get(key)}
        if fields:
            wider[row["id"]] = fields
    still = [row["kind"].removeprefix("cut: ") for row in made["report"]["problems"] if row["kind"].startswith("cut: ")]
    fits = {number for number, places in where.items() if places and all(name in wider for name in places.values())
            and not any(_like(text, one) for text in places for one in still)}
    names = {name for number in fits for name in where[number].values()}
    if not fits:
        return spec, {}, set()
    return hud_designer._apply(spec, {"set": {name: wider[name] for name in names}}), made["report"], fits


def cut_words(fault: dict) -> list[str]:
    """The words that are cut: as counted, or as an older test wrote them into its advice."""
    said = [str(text) for text in fault.get("words") or []] or (re.findall(r'"([^"]{6,})"', str(fault.get("fix") or "")) if fault.get("kind") == "text" else [])
    return list(dict.fromkeys(said))[:8]


def _like(one: str, other: str) -> bool:
    one, other = (" ".join(str(text).lower().split()).rstrip(".") for text in (one, other))
    return one == other or min(len(one), len(other)) > 5 and (one.startswith(other) or other.startswith(one))


def _put(widget: dict, names: list[str], text: str) -> None:
    """The words of the real game in the place of the example."""
    sample = widget.setdefault("sample", {})
    entry = next((item for item in widget.get("items") or [] if item.get("id") in names), None)
    rows = sample.get("rows") or sample.get("lines")
    if entry is not None:
        entry["title"] = text
    elif rows and isinstance(rows[0], dict):
        rows[0]["name" if sample.get("rows") else "text"] = text
    elif widget["type"] == "unit":
        sample["note"] = text
    else:
        widget["title"] = text


# -- with one -----------------------------------------------------------------

def _by_ai(work: hud_step._Work, spec: dict, faults: list[dict], left: list[int], done: set[int], code: dict[str, str], ask: Callable, look: Callable | None,
           pictures: list, root: Path) -> tuple[dict, dict, set[int], dict[int, str], list[str]]:
    listed = [faults[number - 1] for number in left]
    wish = "\n".join(f"- {item['what']}" for item in listed)
    dead, wanted = dead_buttons(root, spec, listed, code, work.template)
    task = _TASK.format(seen=". The pictures show the real game while it was played" if pictures else "", faults="\n".join(
        f"{number}. {item['what']}\n   The tester's advice: {' '.join(str(item.get('fix') or '').split())[:1100]}" + (
            f"\n   The words that are cut: {json.dumps(cut_words(item), ensure_ascii=False)[:500]}" if cut_words(item) else "") + (
            f"\n   {item['tried']}" if item.get("tried") else "") for number, item in enumerate(listed, 1)),
        code="\n".join([*(f'{name}: a button that nothing in the game listens to, and the plan does not ask for it. It may go' for name in sorted(dead)),
                        *(f'{name}: a button that nothing in the game listens to yet, but the owner asked for it. It stays, and the code makes it work' for name in sorted(wanted)),
                        code_lines(spec, listed, code)]).strip() or "(nothing yet)", keys=_plan_of_keys(work.template) or "(the plan says nothing)")
    used, room = _used(spec, code) - dead, any(_ROOM.search(f"{item['what']} {item.get('fix') or ''}") or cut_words(item) for item in listed)
    fixed = None if room else set(hud_designer._all_ids(spec)) - _spoken_of(spec, listed)          # these do not get smaller

    def with_pictures(messages: list[dict], *more: Any) -> str:
        words = [{"type": "text", "text": messages[-1]["content"]}, *({"type": "picture", "path": str(path)} for path in pictures)]
        return ask([*messages[:-1], {**messages[-1], "content": words}] if pictures else messages, *more)
    try:
        made = _design(work, spec, wish, with_pictures, look, listed, task, lambda change, now: _kept(
            change, now, used, set(hud_designer._all_ids(now)) - set(hud_designer._all_ids(spec)), fixed or (), listed), used)
    except Exception as exc:  # noqa: BLE001 - the screen from before is there
        work.log(f"screen: the repair broke off: {type(exc).__name__}: {exc}")
        return spec, {}, done, {}, []
    report = made["report"]
    said: dict[str, Any] = {}
    for answer in report["answers"]:            # only what was taken, and the later word counts: it speaks of the screen as it is
        rows = answer.get("faults") or hud_designer._change_of(answer).get("faults")
        said.update(rows if isinstance(rows, dict) else {})
    taken, for_code = report["by"] == "ai", {}
    for place, number in enumerate(left, 1):
        row = said.get(str(place))
        row = row if isinstance(row, dict) else {"screen": str(row or "")}
        if taken and str(row.get("screen")).strip().lower() in ("done", "yes", "true"):
            done = done | {number}
        if text := " ".join(str(row.get("code") or "").split()):
            for_code[number] = text[:700]
    if not taken:                               # nothing of it is on the screen, so what the code should do for it hangs in the air
        return spec, {}, done, {}, []
    there = set(hud_designer._all_ids(made["spec"]))
    for place, number in enumerate(left, 1):    # the button is gone and no code ever knew it, whatever the second look makes of the empty place
        may_go, needed = dead_buttons(root, spec, [listed[place - 1]], code, work.template) if dead - there else (set(), set())
        if may_go and not needed and not may_go & there:
            done = done | {number}
            for_code.pop(number, None)
    told = [hud_designer._sentences(answer.get("why")) for answer in report["answers"]]
    return made["spec"], report, done, for_code, told[-1] if len(told) > 1 and len(told[-1]) >= len(told[0]) else report["done"]      # nothing twice


def _design(work: hud_step._Work, spec: dict, wish: str, ask: Callable, look: Callable | None, listed: list[dict], task: str,
            guard: Callable[[dict, dict], dict], filled: Iterable[str] = ()) -> dict:
    larger = hud_designer._smaller(spec, hud_step._plan(work.template))        # by an earlier wish: it does not shrink again when others need room
    work.count += 1
    made = hud_designer.design(work.template, ask, wish=wish, start=spec, look=look, rounds=1, keep=larger, tested=task, guard=guard,
                               ready=(spec, [], [item["what"] for item in listed]), render=hud_step.render if work.drawing else None,
                               work_dir=work.folder / str(work.count), filled=filled)
    report = made["report"]
    work.log(f"screen: repair of {len(listed)}, {report['by']}, {report['calls']} call(s), done {report['done']}, trouble {report['trouble']}, "
             f"still wrong {[row['what'] for row in report['problems']][:6]}")
    return made


def _used(spec: dict, code: dict[str, str]) -> set[str]:
    """The ids that the code fills or listens to, and the buttons and pages the host itself knows."""
    texts, _parts, patterns = hud_step._words_in(code)
    return {name for name in hud_designer._all_ids(spec) if name in texts or any(pattern.fullmatch(name) for pattern in patterns)} | {
        item["id"] for _page, item in hud_step._items(spec) if item["type"] == "button"}


def dead_buttons(root: Path, spec: dict, faults: list[dict], code: dict[str, str], template: dict) -> tuple[set[str], set[str]]:
    """The buttons these faults speak of that nothing listens to, neither a line of the game nor DEX itself: (those that may go, those that
    the owner asked for and that have to work instead)."""
    said = "\n".join(str(item["what"]) for item in faults)
    quotes, silent = set(fault_places.quoted(said)), set(hud_step.unnamed(root, spec, code))
    named, (pages, may_go, wanted) = hud_step._words_in(code)[0], (set(spec["screens"]), set(), set())
    asked = {(row["line"], row["what"]) for row in hud_plan.not_shown(template, spec)}
    for page, item in hud_step._items(spec):
        text = str(item.get("text") or "")
        if item["type"] != "button" or item["id"] not in silent or item["id"] in named or item.get("primary") or item.get("back") or item["id"] in pages or item["id"].removeprefix("open_") in pages:
            continue                        # the way on and the way back stay, and a button with the name of a page opens it by itself
        if not text or fault_places._plain(text) not in quotes and not re.search(rf"(?<!\w){re.escape(text)}(?!\w)", said):
            continue
        without = deepcopy(spec)
        without["screens"][page]["items"] = [row for row in without["screens"][page]["items"] if row.get("id") != item["id"]]
        (wanted if {(row["line"], row["what"]) for row in hud_plan.not_shown(template, without)} - asked else may_go).add(item["id"])
    return may_go, wanted


def _spoken_of(spec: dict, faults: list[dict]) -> set[str]:
    """The things of the play screen that these faults name, by their id or their words, each with the plate it stands in and all on it."""
    said, out = "\n".join(f"{item['what']} {item.get('fix') or ''}" for item in faults).lower(), set()
    for widget in spec["play"]:
        family = [widget, *(widget.get("items") or [])]
        words = {str(entry.get(key) or "").lower() for entry in family for key in ("id", "name", "title")} | {str(entry.get("id") or "").replace("_", " ") for entry in family}
        if any(word and re.search(rf"(?<!\w){re.escape(word)}(?!\w)", said) for word in words):
            out |= {entry["id"] for entry in family if entry.get("id")}
    return out


def _kept(change: dict, spec: dict, used: set[str], made: Iterable[str] = (), fixed: Iterable[str] = (), faults: Iterable[dict] = ()) -> dict:
    """The change without what a repair may not do: another look, an id less that the code uses, a key less that no fault speaks of, or
    something smaller that is none of its business (``fixed``). ``made``: what the answer before has just added; a list written anew does
    not lose it by mistake."""
    change = {key: value for key, value in deepcopy(change).items() if key not in ("theme", "colors", "marks")}
    needed = used | set(spec["screens"]) | {widget["id"] for widget in spec["play"] if used & {item.get("id") for item in widget.get("items") or []}}
    if isinstance(change.get("remove"), list):
        change["remove"] = [name for name in change["remove"] if name not in needed]
    moved = {str(name) for name in change.get("remove") or []} if isinstance(change.get("remove"), list) else set()
    for fields in [*_fields(change.get("set")), *_fields(change.get("screens")), *(change.get("add") if isinstance(change.get("add"), list) else [])]:
        rows = fields.get("items") if isinstance(fields, dict) else None
        moved |= {str(row.get("id")) for row in rows if isinstance(row, dict)} if isinstance(rows, list) else set()     # it stands somewhere else now
    for name, fields in (change.get("set") or {}).items() if isinstance(change.get("set"), dict) else ():
        old = next((entry for widget in spec["play"] for entry in [widget, *(widget.get("items") or [])] if entry.get("id") == name), {})
        for key in ("width", "size", "lines", "hidden") if isinstance(fields, dict) and name in set(fixed) else ():
            less = fields.get(key) is True and not old.get(key) if key == "hidden" else \
                isinstance(fields.get(key), (int, float)) and isinstance(old.get(key), (int, float)) and fields[key] < old[key]
            if less:
                fields.pop(key)
        was = next((widget.get("items") or [] for widget in spec["play"] if widget["id"] == name), [])
        if isinstance(fields, dict) and isinstance(fields.get("items"), list) and was:
            fields["items"] = _with_the_old(fields["items"], was, (used | set(made)) - moved)
    for name, fields in (change.get("screens") or {}).items() if isinstance(change.get("screens"), dict) else ():
        was = (spec["screens"].get(str(name)) or {}).get("items") or []
        if isinstance(fields, dict) and isinstance(fields.get("items"), list) and was:
            fields["items"] = _with_the_old(fields["items"], was, (used | set(made)) - moved)
    if isinstance(change.get("controls"), list):
        change["controls"] = _with_the_old_keys(change["controls"], spec.get("controls") or [], faults)
    return change


def _with_the_old_keys(rows: list, was: list, faults: Iterable[dict]) -> list:
    """The list of the keys written anew: a key that was only not said again is back at its place. One that a fault speaks of may go, and
    "A and D" may have become two rows."""
    said = " ".join(str(item.get("what") or "") for item in faults)
    keys, quotes = set(round_proof.keys_in(said, sentence=True)) | set(re.findall(r"\b[A-Z0-9]\b", said)), set(fault_places.quoted(said))
    out = [row for row in rows if isinstance(row, (list, tuple)) and row]
    there, covered = {str(row[0]).lower() for row in out}, {key for row in out for key in round_proof.keys_in(str(row[0]))}
    does = {str(row[1]).lower() for row in out if len(row) > 1}
    for place, row in enumerate(was):
        mine = set(round_proof.keys_in(str(row[0])))
        if str(row[0]).lower() in there or (mine <= covered if mine else str(row[-1]).lower() in does) or mine & keys or any(fault_places._plain(word) in quotes for word in row):
            continue
        before, above = {str(one[0]).lower() for one in was[:place]}, {key for one in was[:place] for key in round_proof.keys_in(str(one[0]))}
        at = max((number + 1 for number, one in enumerate(out) if str(one[0]).lower() in before or above & set(round_proof.keys_in(str(one[0])))), default=0)
        out.insert(at, list(row))
    return out


def _fields(part: Any) -> list:
    return list(part.values()) if isinstance(part, dict) else []


def _with_the_old(rows: list, was: list[dict], used: set[str]) -> list:
    """Written anew, and something that works was forgotten: it is back where it stood."""
    out, there = [row for row in rows if isinstance(row, dict)], {row.get("id") for row in rows if isinstance(row, dict)}
    for place, item in enumerate(was):
        if item.get("id") in there or item.get("id") not in used:
            continue
        before = {row.get("id") for row in was[:place]}
        at = max((number + 1 for number, row in enumerate(out) if row.get("id") in before), default=0)
        out.insert(at, deepcopy(item))
        there.add(item["id"])
    return out


# -- what it has to know --------------------------------------------------------

def ids_of(text: str, spec: dict, code: dict[str, str]) -> list[str]:
    """The ids that the code sends these words to."""
    known, out = set(hud_designer._all_ids(spec)), []
    for _name, line in _sends(text, code):
        out += [name for name in re.findall(r'"([a-z0-9_]+)"', line) if name in known]
    return list(dict.fromkeys(out))


def _sends(text: str, code: dict[str, str]) -> list[tuple[str, str]]:
    """(file, statement) for each place of the code that has a good piece of these words, and where a constant with them is used."""
    whole, found = " ".join(str(text).split()).lower(), []
    for name, source in code.items():
        if not name.endswith(".rs"):
            continue
        for match in hud_step._RUST_TEXT.finditer(source):
            said = match["raw"] if match["raw"] is not None else match["plain"]
            pieces = [" ".join(re.sub(r"\\n\\?|\\", " ", piece).split()).lower() for piece in re.split(r"\{[^{}]*\}", said or "")]
            if not any(len(piece) > 5 and (piece in whole or whole in piece) for piece in pieces):
                continue
            line = _statement(source, match.start(), match.end())
            found.append((name, line))
            called = re.match(r"\s*(?:pub(?:\([a-z]+\))? )?(?:const|static) (\w+)\s*:", line)
            for use in re.finditer(rf"\b{called[1]}\b", source) if called else ():
                if not match.start() - 200 < use.start() < match.end():
                    found.append((name, " ".join(source[source.rfind("\n", 0, max(0, use.start() - 200)) + 1:use.start() + 260].split())))
    return found


def _statement(source: str, start: int, end: int) -> str:
    first = max(source.rfind(mark, 0, start) for mark in (";", "{\n", "}\n", "=>")) + 1
    last = min((place for place in (source.find(mark, end) for mark in (";", "\n}")) if place >= 0), default=len(source))
    return " ".join(source[max(first, start - 200):min(last + 1, end + 200)].split())


def code_lines(spec: dict, faults: list[dict], code: dict[str, str]) -> str:
    """The lines of the game that fill what the faults speak of: the designer must know what comes from there."""
    said = " ".join(f"{item['what']} {item.get('fix') or ''}" for item in faults).lower()
    names = {entry["id"]: str(entry.get("name") or entry.get("title") or "") for widget in spec["play"] for entry in [widget, *(widget.get("items") or [])] if entry.get("id")}
    about = [name for name, label in names.items() if name in said or label and label.lower() in said] or list(names)
    lines = []
    for name in about:
        hits = [f"{file}: {' '.join(line.split())[:200]}" for file, source in code.items() if file.endswith(".rs")
                for line in source.split("\n") if f'"{name}"' in line and not line.strip().startswith("//")]
        lines.append(f"{name}: " + (" | ".join(hits[:3]) if hits else "no code names it"))
    for item in faults:
        for text in cut_words(item):
            lines += [f"the words that are cut, in {file}: {line[:420]}" for file, line in _sends(text, code)[:4]]
    return "\n".join(dict.fromkeys(lines))[:MOST_CODE]


def _plan_of_keys(template: dict) -> str:
    rows = (template.get("play") or {}).get("controls") or []
    return "\n".join(f"{row.get('press')}: {row.get('does') or ''}" for row in rows if isinstance(row, dict) and row.get("press"))[:1800]


_ROOM = re.compile(r"\b(?:cut|covers?|covered|covering|overlap\w*|on top of|too (?:small|large|big|wide|narrow|long|high|low|far|close)|tiny|huge|hides?|hidden|(?:un)?readable|read|legible|outside|edges?"
                   r"|off the|squeez\w*|place|position|corner|crowd\w*|in the way|onto|no room|smaller|larger|bigger|narrower|wider)\b", re.I)
_ABOUT_WORDS = re.compile(r"\b(?:says?|said|called|names?|named|words?|labels?|titles?|spell\w*|mean\w*|explain\w*|tells?|promis\w*|the same)\b", re.I)
_DEAD = re.compile(r"\bleads? nowhere\b|\bwithout anything behind\b|\bnothing behind\b", re.I)


def still_there(fault: dict, old: dict, new: dict) -> bool:
    """Whatever an AI says of its own work: is the thing that this fault speaks of still as it was in the file? What it is about decides:
    a wrong word has to be gone, something cut or in the way has to have another place or size, and what does nothing has to be gone, for
    no name brings it to life."""
    what, before, now = str(fault.get("what") or ""), fault_places.words_of(old), fault_places.words_of(new)
    quotes, room = set(fault_places.quoted(what)), bool(_ROOM.search(what)) and not fault_places._NO_SENSE.search(what)
    if fault_places._DOES_NOTHING.search(what) or _DEAD.search(what):
        entries = [entry for widget in old["play"] for entry in [widget, *(widget.get("items") or [])]] + [item for _page, item in hud_step._items(old)]
        ids = {entry["id"] for entry in entries if entry.get("id") and any(fault_places._plain(entry.get(key) or "") in quotes for key in ("name", "title", "text"))}
        keys = set(round_proof.keys_in(what, sentence=True))
        rows = [row for row in old.get("controls") or [] if keys & set(round_proof.keys_in(str(row[0])))]
        return not (ids or rows) or bool(ids & set(hud_designer._all_ids(new))) or any(row in (new.get("controls") or []) for row in rows)
    if fault_places._KEYS_PAGE.search(what) or quotes & (before["keys"] - before["menus"] - before["play"]):        # "Harvest" may well go on standing under its button
        return old.get("controls") == new.get("controls") and (not room or old["screens"] == new["screens"])
    if named := quotes & before["play"]:
        own = {widget["id"]: widget for widget in new["play"]}
        same = _places(old) == _places(new) and all(own.get(widget["id"]) == widget for widget in old["play"] if any(
            fault_places._plain(entry.get(key) or "") in named for entry in [widget, *(widget.get("items") or [])] for key in ("name", "title")))
        return same if room else bool(named & now["play"]) and (same or bool(fault_places._NO_SENSE.search(what) or _ABOUT_WORDS.search(what)))
    if quotes & before["menus"] or fault_places._MENU.search(what) and fault_places._LACKS.search(what):
        return old["screens"] == new["screens"]
    return room and _places(old) == _places(new) and old["screens"] == new["screens"] and old["play"] == new["play"]


def _places(spec: dict) -> dict[str, tuple]:
    return {widget["id"]: tuple(widget.get(key) for key in ("anchor", "width", "size", "lines", "hidden")) for widget in spec["play"]}


def _only_examples(spec: dict) -> set[str]:
    """Words that stand in the file only as an example for the picture. In the game the code says something else there."""
    found: dict[bool, set[str]] = {True: set(), False: set()}

    def walk(value: Any, example: bool) -> None:
        if isinstance(value, str):
            found[example].add(" ".join(value.lower().split()))
        for key, one in value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ():
            walk(one, example or key == "sample")
    walk(spec, False)
    return found[True] - found[False]


def _true_ones(sentences: list[str], faults: list[dict], done: set[int], examples: Iterable[str] = ()) -> list[str]:
    """What the designer tells the owner, without what the file does not bear out: a sentence belongs to the fault it shares its words with,
    and one that quotes an example of the picture ("the line now reads "Five cards"") says nothing about the game."""
    def words(text: Any) -> set[str]:
        return {word[:5] for word in re.findall(r"\w{4,}", str(text).lower())}
    out = []
    for line in sentences:
        if any(" ".join(quote.lower().split()) in examples for quote in re.findall(r'"([^"]{2,80})"', line)):
            continue
        shared = {number: len(words(line) & words(item["what"])) for number, item in enumerate(faults, 1)}
        most = max(shared.values(), default=0)
        if done and (not most or any(shared[number] == most for number in done)):
            out.append(line)
    return out


def _difference(old: dict, new: dict, fault: dict | None = None) -> str:
    """What the file says differently now, for the code and for the next try: short and with ids. ``fault``: only what concerns this one."""
    def flat(spec: dict) -> dict[str, dict]:
        rows = {entry["id"]: {key: entry.get(key) for key in ("name", "title", "note", "key", "anchor", "width", "size", "lines", "hidden", "icon", "text", "options")}
                for widget in spec["play"] for entry in [widget, *(widget.get("items") or [])] if entry.get("id")}
        rows.update({item["id"]: {key: item.get(key) for key in ("text", "title", "line", "options")} for _page, item in hud_step._items(spec)})
        return rows
    before, now, out = flat(old), flat(new), []
    pages = {item["id"]: page for spec in (old, new) for page, item in hud_step._items(spec)}
    for name in now:
        if name not in before:
            out.append((name, f"{name} is new"))
        elif changed := [key for key in now[name] if (now[name][key] or None) != (before[name].get(key) or None)]:
            out.append((name, f"{name}: " + ", ".join(f'{key} is now {json.dumps(now[name][key], ensure_ascii=False)[:80]}' if now[name][key] else f"no {key} any more" for key in changed)))
    out += [(name, f"{name} is gone") for name in before if name not in now]
    keys = [*(f"key {row[0]}: {row[1]}" for row in new.get("controls") or [] if row not in (old.get("controls") or [])),
            *(f"key {row[0]} is gone" for row in old.get("controls") or [] if row[0] not in [one[0] for one in new.get("controls") or []])]
    out += [("", line) for line in keys]
    out += [(name, f'page "{name}" is new') for name in new["screens"] if name not in old["screens"]]
    if fault is not None:
        what = str(fault.get("what") or "")
        mine = _spoken_of(old, [fault]) | _spoken_of(new, [fault])
        about_keys = bool(fault_places._KEYS_PAGE.search(what)) or not mine and bool(round_proof.keys_in(what, sentence=True))
        about_menus = bool(fault_places._MENU.search(what)) and not fault_places._KEYS_PAGE.search(what)
        out = [(name, line) for name, line in out if name in mine or about_keys and not name or about_menus and (name in pages or name in new["screens"])]
    return "; ".join(line for _name, line in out)[:900]


def left_for_code(faults: list[dict], made: dict) -> list[dict]:
    """What the code still has to do for these faults, as work for a repair: in the words of whoever changed the screen, or as the tester
    said it when the screen could do nothing. The first ones belong to the change. A fault that lives in the file alone is never among them."""
    out = [{**item, "at": fault_places.CODE, "fix": made["code"][number]} for number, item in enumerate(faults, 1) if made["code"].get(number)]
    for number, item in enumerate(faults, 1):
        if not made["code"].get(number) and not made["done"].get(number) and fault_places.CODE in fault_places.of(item) and (item.get("bad", 1) >= 2 or item.get("lift")):
            out.append({**item, "at": fault_places.CODE})
    return out


def for_code(root: str | Path, made: dict) -> str:
    """The part of the job of a repair that says what the screen has now and what the code has to do for it."""
    parts = [hud_step.new_things(root, made["new"])] if made.get("new") else []
    if made.get("gone"):
        parts.append("These ids are not on the screen any more, so take their lines out: " + ", ".join(made["gone"][:20]) + ".")
    if made.get("words") and not parts:
        parts.append("DEX has already changed the screen: " + made["words"][:500])
    return "\n\n".join(parts)
