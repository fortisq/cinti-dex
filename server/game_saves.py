"""Long games save themselves (bevy_templates/long.rs.tmpl): a farm, a journey, a story is there again tomorrow as it was left.

A game hands it over with one more word: `play_rounds(app, new_round).saves(1)`, and `Reflect` beside every `Component` and
`Resource` of its own. The host then packs all of them by itself, so nobody can forget the plants and keep the money. What this
file looks for is the little that can still go wrong, before the game is compiled: a type that does not say `Reflect`, something
that counts and lies outside the world, and a long game that never says the word at all.

Games in rounds (a battle, a race, a card table) have no long state, and nobody speaks of it there. Which kinds have one stands in
the entry "save_game" of game_systems.json. Whether everything really comes back is seen in the running game (save_test.py).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import game_kinds
import host_flow
from coder_failures import strip_code

_CALLS = re.compile(r"\.\s*saves\s*\(\s*\d")
_FORGETS = re.compile(r"\.\s*forgets\s*::\s*<\s*(?:\w+\s*::\s*)*(\w+)")
_TYPE = re.compile(r"(?P<above>(?:#\s*\[[^\]]*\]\s*)+)(?:pub(?:\s*\([^)]*\))?\s+)?(?P<sort>struct|enum)\s+(?P<name>\w+)")
_DERIVE = re.compile(r"\bderive\s*\(([^)]*)\)")
# "not kept" beside it: the coder has thought of it.
_IGNORES = re.compile(r"#\s*\[\s*reflect\s*\([^)\]]*\bignore\b[^\]]*\](?![^\n]*not kept)\s*(?:pub(?:\s*\([^)]*\))?\s+)?(\w+)(?![^\n]*not kept)")
# What a value may become in the next version without a word: one number another one, one list another one.
_ALIKE = (r"[iu](?:8|16|32|64|128|size)|f32|f64", r"String|&(?: ?'\w+ )?str|char", r"bool", r"(?:\w+::)*(?:Vec|VecDeque|HashSet|BTreeSet)<.*|\[.*", r"(?:\w+::)*(?:HashMap|BTreeMap)<.*")
_RENAMED = re.compile(r"\.\s*renamed\s*\(\s*\"([^\"]+)\"\s*,\s*\"([^\"]*)\"")
_FORM = re.compile(r"\.\s*saves\s*\(\s*(\d+)")
GIVEN = "face/saved.json"               # what a player's saved games of the version before are made of
_OUTSIDE = re.compile(r"\bstatic\s+(?:mut\s+)?(\w+)\s*:\s*[^=;]*\b(?:Mutex|RwLock|Atomic\w+|OnceLock|OnceCell|LazyLock|LazyCell)\b|\bthread_local\s*!")
_STATES = re.compile(r"\binit_state\s*::\s*<\s*(?:\w+\s*::\s*)*(\w+)|\binsert_state\s*\(")
# "A trap costs one life" is another game than "you have one life".
_ONE_LIFE = re.compile(r"\b(?:only|just|have|has|got|with|is|a) (?:a )?(?:one|single) life\b(?! (?:less|more|left|per|each|at a time))|\bone life only\b|\bperma-?death\b"
                       r"|\bnur ein(?:em)? (?:einzig\w+ )?leben\b|\bein(?:em)? einzig\w+ leben\b", re.I)


def kinds() -> frozenset[str]:
    """The kinds of games with one long state."""
    return frozenset(next(item for item in game_kinds.book()["systems"] if item["id"] == "save_game")["kinds"])


def long(kind: str) -> bool:
    """Whether a game of this kind (its id) goes on for hours in one state."""
    known = next((item for item in game_kinds.kinds() if item["id"] == kind), None)
    return bool(known) and bool({known["id"], known.get("like")} & kinds())


def has_state(template: dict | None) -> bool:
    """The same for a game. A template from before the kinds says nothing, and then nobody promises it."""
    kind = game_kinds.told(template or {})
    return bool(kind) and long(kind["id"])


def one_life(template: dict | None) -> bool:
    """They wanted a game in which losing is losing."""
    template = template or {}
    play, choices = template.get("play") or {}, (template.get("choices") or {}).get("items") or []
    lines = [str(play.get("lose") or ""), *(str(line) for line in play.get("loop") or []), *(f"{row.get('question')} {row.get('answer')}" for row in choices if isinstance(row, dict))]
    return has_state(template) and any(_ONE_LIFE.search(line) for line in lines)


def line(template: dict | None) -> str:
    """The one sentence about it for the person, "" for a game in rounds. Only DEX's own host can do it."""
    if not has_state(template) or ((template or {}).get("tech") or {}).get("engine") not in (None, "", "bevy"):
        return ""
    return "It saves by itself, but there is only one life: who loses it begins anew." if one_life(template) else "It saves by itself, and Continue is the first button."


def there(root: str | Path) -> bool:
    """The host of this game can do it; one from before cannot."""
    return (Path(root) / "src" / "long.rs").is_file()


def wanted(root: str | Path, spec: dict | None) -> bool:
    """DEX keeps the state of this game: its title goes on somewhere no list of levels knows, and its host can do it."""
    return bool(spec) and there(root) and host_flow.keeps_its_own(spec)


def _plain(code: dict[str, str]) -> dict[str, str]:
    return {name: strip_code("bevy", text) for name, text in code.items() if name.endswith(".rs")}


def said(code: dict[str, str]) -> bool:
    """The game has handed its state over."""
    return any(_CALLS.search(text) for text in _plain(code).values())


def _derived(found: re.Match) -> set[str]:
    """All that is derived, in however many lines it stands."""
    return {word for line in _DERIVE.findall(found["above"]) for word in re.findall(r"\w+", line)}


def _parts(text: str, at: int) -> list[str]:
    """What stands in the brackets that open next, cut at its own commas."""
    begin = next((place for place in range(at, len(text)) if text[place] in "{(;"), len(text))
    if text[begin:begin + 1] != "{":
        return []
    deep, last, out = 0, begin + 1, []
    for place in range(begin, len(text)):
        sign = text[place]
        deep += (sign in "{([<") - (sign in "})]" or sign == ">" and text[place - 1] not in "-=")
        if sign == "," and deep == 1 or deep == 0:
            out.append(text[last:place])
            last = place + 1
        if deep == 0:
            break
    return [part for part in out if part.strip()]


def shape(code: dict[str, str]) -> dict[str, dict]:
    """What the saved game of this code is made of: {"Farm": {"top": True, "sort": "struct", "parts": {"beds": "Vec<Bed>"}}}. "top": it stands there under its name."""
    out = {}
    for text in _plain(code).values():
        for found in _TYPE.finditer(text):
            derived = _derived(found)
            if "Reflect" not in derived:
                continue
            parts = {}
            for part in _parts(text, found.end()):
                part = re.sub(r"#\s*\[[^\]]*\]", "", part)
                if named := re.match(r"\s*(?:pub(?:\s*\([^)]*\))?\s+)?(\w+)\s*(?::\s*(.*))?", part, re.S):
                    parts[named[1]] = " ".join((named[2] or "").split())
            out[found["name"]] = {"top": bool(derived & {"Component", "Resource"}), "sort": found["sort"], "parts": parts}
    return out


def _way(types: dict[str, dict], name: str) -> str:
    """Where a type is found from the outside: "Farm.beds" for a Bed in the beds of the Farm."""
    ways, seen = [(top, top) for top, row in types.items() if row["top"]], set()
    while ways:
        here, way = ways.pop(0)
        if here == name:
            return way
        if here not in seen:
            seen.add(here)
            ways += [(inner, f"{way}.{part}") for part, kind in types[here]["parts"].items() for inner in re.findall(r"\w+", kind) if inner in types]
    return name


def _form(code: dict[str, str]) -> int:
    return max((int(form) for text in _plain(code).values() for form in _FORM.findall(text)), default=0)


def _alike(before: str, today: str) -> bool:
    """False only when both are plain and one cannot be read as the other: a number that has become a text."""
    sorts = [next((number for number, sort in enumerate(_ALIKE) if re.fullmatch(sort, kind)), None) for kind in (before, today)]
    return None in sorts or sorts[0] == sorts[1]


def give_out(root: str | Path, code: dict[str, str] | None = None) -> None:
    """This version goes to players: from now on there may be saved games of it."""
    root = Path(root)
    if code is None:
        code = {path.relative_to(root).as_posix(): path.read_text(encoding="utf-8", errors="replace") for path in [root / "src/game.rs", *(root / "src/game").rglob("*.rs")] if path.is_file()}
    if said(code):
        (root / GIVEN).parent.mkdir(parents=True, exist_ok=True)
        told = sorted({before for text in code.values() for before, _now in _RENAMED.findall(text)})
        (root / GIVEN).write_text(json.dumps({"form": _form(code), "types": shape(code), "told": told}, indent=1) + "\n", encoding="utf-8")


def _other_names(root: str | Path | None, code: dict[str, str]) -> list[str]:
    """What the saved games of the version before have in them, and this one does not know by that name."""
    try:
        given = json.loads((Path(root or "") / GIVEN).read_text(encoding="utf-8")) if root else {}
    except (OSError, ValueError):
        given = {}
    plain, form = _plain(code), _form(code)
    if not given.get("types") or form > given["form"] and any(re.search(r"\.\s*translate\s*\(", text) for text in plain.values()):
        return []
    told = {before: now for text in code.values() for before, now in _RENAMED.findall(text)}
    lets_go = {name for text in plain.values() for name in _FORGETS.findall(text)}
    before, today = given["types"], shape(code)
    names, values, others = [name for name in given.get("told") or [] if name not in told], [], []
    for name, row in before.items():
        new = today.get(told.get(name) or name)
        if name in lets_go or told.get(name) == "":
            continue
        if new is None:                          # a type inside another one has no name in there
            names += [name] if row["top"] else []
            continue
        for part, kind in row["parts"].items():
            if part in new["parts"]:
                if not _alike(kind, new["parts"][part]):
                    others.append(f"{_way(before, name)}.{part} ({kind}, now {new['parts'][part]})")
                continue
            if row["sort"] == "enum":
                values.append(f"{name}::{part}")
            elif not any(key.rpartition(".")[2] == part for key in told):
                names.append(f"{_way(before, name)}.{part}")
    where, out = next((path for path, text in plain.items() if _CALLS.search(text)), "src/game.rs"), []
    if names:
        first = names[0]
        out.append(f"{where}: players have saved games of the version before, and in them stands {', '.join(names[:8])}, which this one does not know. They would lose it. Behind "
                   f"`.saves({form})` say of each what became of it: `.renamed(\"{first}\", \"its new name\")`, or `.renamed(\"{first}\", \"\")` when it was taken out on purpose.")
    if others:
        out.append(f"{where}: in saved games of the version before {', '.join(others[:8])} is something else than in this one, and players would lose it. Leave it as it was, or say "
                   f"`.saves({given['form'] + 1})` and make the new value out of the old one: `.translate(|state, _form| {{ let old = state[\"resources\"][\"Farm\"][\"day\"].take(); .. true }})`.")
    if values:
        out.append(f"{where}: in saved games of the version before may stand {', '.join(values[:8])}, which this one does not know. Say `.saves({given['form'] + 1})` and put today's "
                   "value in its place: `.translate(|state, _form| { state[\"resources\"][\"Farm\"][\"crop\"] = \"Wheat\".into(); true })`.")
    return out


def problems(code: dict[str, str], root: str | Path | None = None) -> list[str]:
    """What would be missing in a saved game, one sentence for the coder for each file, before anything is compiled. ``root``: the Bevy folder,
    where stands what the version before kept."""
    files = _plain(code)
    if not any(_CALLS.search(text) for text in files.values()):
        return []
    lets_go = {name for text in files.values() for name in _FORGETS.findall(text)}
    out = []
    for path, text in files.items():
        dumb = [found["name"] for found in _TYPE.finditer(text) if _derived(found) & {"Component", "Resource"} and "Reflect" not in _derived(found) and found["name"] not in lets_go]
        if dumb:
            out.append(f"{path}: {', '.join(dumb)} would be missing in the saved game. Add `Reflect` to {'its' if len(dumb) == 1 else 'their'} derive, "
                       "and to every type of yours inside; instead of a reference into a table keep the row itself, its number or an enum.")
        if fields := _IGNORES.findall(code[path]):
            out.append(f"{path}: {', '.join(fields)} would be missing in the saved game, because `reflect(ignore)` leaves it out. Give its type `Reflect`, or keep a number or an enum "
                       "instead; if it is worked out again every time, write `// not kept` beside it.")
        if found := _OUTSIDE.search(text):
            out.append(f"{path}: what lies in {'`static ' + found[1] + '`' if found[1] else 'thread_local!'} is not saved with the game. Keep it in a resource.")
        if found := _STATES.search(text):
            out.append(f"{path}: the state {found[1] or 'of the engine'} is not saved with the game. Keep it in a resource.")
    return out + _other_names(root, code)


def brief(spec: dict) -> list[str]:
    """The one line about it in the brief of the pages."""
    if not host_flow.keeps_its_own(spec):
        return []
    return ['- one long state: `play_rounds(..).saves(1)`, `Reflect` on every Component and Resource; flow.saved_at("Day 5") names it']


# Only the coder of a long game reads this (coder_prompts.rules).
FOR_THE_CODER = """
A long game saves itself, and Continue brings all of it back: `play_rounds(app, new_round).saves(1);`. `new_round` always builds the first
day; DEX then puts everything as it was, with what was built, moved, painted or cut down since. Write no saving:
- `Reflect` in the derive of each of them and of every type inside: `#[derive(Component, Reflect)] struct Bed { crop: Crop, by: Option<Entity> }`.
  No reference into a table (`&'static Kind`): the row itself (`kind: Kind`), an enum or a number; no `reflect(ignore)`.
- Nothing that counts in a `Local`, a `static` or a closure. Time is counted in a field with `delta_secs()`.
- What a package puts on a thing is not saved (`Mover`, an observer): a system gives it to each of yours that has none.
- Another name for a type or field later: `.saves(1).renamed("Farm.bag", "Farm.purse")`, `""` when it is taken out.
- `flow.saved_at("Day 5")` each morning stands under Continue; `""`: nothing is left to go on with. Who loses goes
  back a while; `.saves(1).one_life()`: it is the end.
"""
# What a game that keeps everything need not hear of.
NOT_FOR_IT = """Memory: `remember("coins", 12)` and `recall("coins")`, an `Option<Value>`, outlive the program. Recall in `new_round`:
it can be erased.
"""


def faults(root: str | Path, spec: dict | None, code: dict[str, str]) -> list[dict[str, Any]]:
    """What the code of a long game does not say yet, as a problem for the repair (hud_step.faults)."""
    if not wanted(root, spec) or not code or said(code) or not host_flow.guides(root, code):
        return []
    return [{"what": "This game goes on for hours, and after closing it everything is gone.",
             "fix": "DEX saves it by itself as soon as the game says so: `play_rounds(app, new_round).saves(1)`, and `Reflect` in the derive of every Component "
                    "and Resource of the game and of the types inside them. Then no code for saving or loading is needed; `flow.saved_at(\"Day 5\")` says what stands under Continue.",
             "bad": 3, "by": [["screen"]], "kind": "the saved game", "ids": ["continue"]}]
