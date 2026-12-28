"""Fetches the models a place of the plan names and the game does not have: the stove, the kettle, the mugs, the round table.

The finder chooses the cast and puts around it what usually stands in such a place. What the words of a place name one by one it cannot
read. So an AI reads them once, before the first line of code, and names what is missing; DEX looks for it on the shelf with the search
that chose the first models, shows the best of each on one sheet of small pictures (`cast_look`, no graphics card), and brings in what was
picked. All things of one place are picked together, so that they fit each other. A repair goes the same way: the tester says what is
missing or wrong, and the round fetches it before anybody writes code (autobuild._fetch_for).

    ask(template, assets)               messages: what is missing, and what has no business there
    ask_repair(template, assets, faults)          the same for what a tester has seen
    parse(text, template, assets)       {"things", "drop", "check", "sizes"}
    search(wishes, template, assets)    the best few models for each thing, by the names of a library
    look(found, ...) / judge(text, ...) one sheet of pictures and the answer to it; what was seen is kept for every later game
    settle(...)                         the book: what comes in, what goes, and what the shelf really lacks
    apply(assets, book)                 the choice of the finder with the book of this game; the same again in every later build

A thing keeps its role when a better model takes it over, so the code that names it goes on working. What the shelf lacks goes these ways:
another model that does the same job, a combination of models, and last a shape in code, which the owner is told.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Iterable

import cast_finder
import cast_flat
import cast_languages
import cast_look
import cast_picture
import cast_seen
import cast_wish
import table_game
from cast_files import pack_name, read_facts, real_size
from cast_words import words as _words

MOST = 14                     # things one place check brings into a game
MOST_IN_A_REPAIR = 8
OF_EACH = 4                   # models of each on the sheet
MOST_PICTURES = 48
AT_HOME = 0.25                # so much more a model is worth whose colours the game has already: no new picture on the graphics card
PUT = ("floor", "on", "wall", "ceiling", "flat")
STANDS = {"upside down": "over", "on its back": "back", "on its face": "face", "on its left side": "on-left", "on its right side": "on-right"}
NO_THING = ("life", "backdrop")
_OR = " or "

_SYSTEM = "You furnish the places of a video game with ready-made 3D models from a large library. Answer with one JSON object and nothing else."

_THING = """\
{"role": short name in English for the code, small letters and hyphens, "name": what a player calls it, "look": its shape, material and \
colours as the plan has them (what only one of several has, such as one red mug among white ones, belongs in "where"), "names": 2 to 5 names under which a model library files such a thing, one or two plain English words each, the \
exact one first ("clock", not "wall clock with a red hand"), "serves": up to 3 names of other things that could stand there instead, \
"parts": only for something that is put together from other things, their names, "place": the name of the place, "where": where the plan has \
it, at most 12 words, "put": "floor", "on" (on a table or a shelf), "wall", "ceiling" (hangs from above) or "flat" (lies there, like a rug), \
"wide": metres, "tall": metres, "count": how many stand there, "instead_of": the role of a chosen model whose part it takes over, or ""}"""

_RULES = """\
- Two things that stand together are two entries: a shelf with plates is a shelf and a plate.
- Never {never}floors, walls, roofs, roads, water, weather, light, smoke, writing or anything on the screen.
- A lamp that hangs is another thing than a lamp that stands; a chosen model that is of the wrong sort is replaced with "instead_of"."""

_FIRST = """\
TASK: Compare the words of every place with the models that are chosen. Name each thing that the plan puts there, that a player would look \
for, and that no chosen model is, the most important first, at most {most}. Nothing that the plan does not name.
{rules}
Also name in "drop" the chosen models that have no business in any of these places, such as a field plant in a kitchen. Never one of the cast.
Answer: {{"things": [{thing}, ...], "drop": [roles]}}"""

_REPAIR = """\
WHAT A TESTER SAW IN THE GAME:
{faults}

TASK: Say which models put this right, at most {most}. Nothing else is changed.
{rules}
- Something that is missing is a new entry. Something that is the wrong thing or looks wrong is a new entry with "instead_of": its role stays, \
the model is another one.
- Somebody of the cast who is the wrong one (a man for a boy, other hair, other clothes) is an entry with his role in "instead_of" and in "look" his \
age, hair and clothes with their colours. A smaller size makes no boy of a man. Nobody new.
- Name in "check" the roles that he says stand upside down, lie, float, are inside something else or have a strange size. DEX looks at the model \
itself and sees whether the model is wrong or the place the code gave it.
- Give in "sizes" how high one of "check" must be, in metres, only when he complains of its size and the height above cannot be right.
- Every entry says in "fault" the number of what it puts right.
Answer: {{"things": [{thing}, ...], "check": [roles], "sizes": {{role: metres}}}}"""


# ---------------------------------------------------------------------------
# What is asked
# ---------------------------------------------------------------------------

def _text(value: object, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def places(template: dict, limit: int = 7000) -> str:
    """The words of the plan about its places, as they were agreed on."""
    world = template.get("world") if isinstance(template.get("world"), dict) else {}
    lines = [f"The world: {_text(world.get('setting'), 700)}"] if world.get("setting") else []
    maps = [row for row in world.get("maps") or [] if isinstance(row, dict) and row.get("name")]
    each = max(500, (limit - 1200) // max(1, len(maps)))
    for row in maps:
        said = " ".join(str(row[key]) for key in ("about", "layout", "light") if row.get(key))
        lines.append(f"THE PLACE \"{row['name']}\": {_text(said, each)}")
    life = [_text(line, 160) for line in world.get("life") or [] if line]
    return "\n".join([*lines, *(["Around it: " + "; ".join(life)] if life else [])])


def _cast(template: dict) -> str:
    rows = [item for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict)]
    return "\n".join(f"- {item.get('role') or item.get('name')}: {item.get('name')}. {_text(item.get('look') or item.get('about'), 170)}" for item in rows[:40])


def _models(assets: Iterable[dict]) -> list[dict]:
    """What the coder can set down by its role: no life, no horizon, no second look."""
    return [asset for asset in assets or [] if asset.get("type") == "model" and asset.get("x-role") and asset.get("x-use") not in NO_THING and not asset.get("x-looks-of")]


def _chosen(assets: Iterable[dict], template: dict) -> str:
    cast = {cast_finder._role(item) for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict)}
    lines = []
    for asset in _models(assets):
        size = f"{asset['x-long']} m long, flat" if asset.get("x-long") and float(asset.get("x-height") or 0) <= 0.05 else f"{asset.get('x-height')} m high"
        lines.append(f"- {asset['x-role']}: {asset.get('x-seen') or asset.get('name')}, {size}" + (", one of the cast" if asset["x-role"] in cast else ""))
    return "\n".join(lines) or "- none"


def _plan(template: dict, assets: Iterable[dict]) -> str:
    idea = template.get("idea") if isinstance(template.get("idea"), dict) else {}
    return "\n\n".join(filter(None, [
        f"THE GAME: {_text(idea.get('one_line') or idea.get('pitch'), 400)}", places(template), "THE CAST:\n" + _cast(template),
        "THE MODELS THAT ARE CHOSEN (role: what it is, size):\n" + _chosen(assets, template), table_game.for_the_room(template)]))


_NEW = re.compile(r"\b(?:add|put|place|set up|bring|give|another|more|new|missing|instead|replace|swap|exchange|different|looks? (?:wrong|like|strange)|upside down|floats?|"
                  r"floating|too (?:big|large|small)|wrong|dazu|noch ein\w*|statt|anstatt|ersetz\w*|tausch\w*|fehl\w*|stell\w*|h\u00e4ng\w*|falsch\w*|kopf|gr\u00f6\u00dfer|kleiner)\b", re.I)


def names_things(change: str) -> bool:
    """Whether an owner's change is about a thing that stands in the game: "put a stove at the wall", not "make the tanks faster"."""
    english = cast_languages.in_english({"cast": {"items": [{"role": "x", "name": change[:300]}]}})["cast"]["items"][0]
    return bool(_NEW.search(change)) and not re.search(r"\b(?:sounds?|music|musik|ton|kl[a\u00e4]ng\w*)\b", change, re.I) and any(cast_finder._find_noun(f" {word} ")[0] for text in (change, str(english.get("name") or "")) for word in _words(text))


_IS_NOT_THERE = re.compile(r"\b(?:there (?:is|are) (?:no|not (?:a|an|any))|ha(?:s|ve) no|without (?:a|an|any)|is missing|are missing)\b", re.I)
_IS_ANOTHER = re.compile(r"\b(?:instead of|(?:is|are) not (?:round|square|a|an|the)|only (?:a |just )?(?:plain |black )?shapes?|upside down|floats?|floating|lies on (?:its|his|her)"
                         r"|does not look like|(?:is|are|looks? like) (?:a|an) [\w ]*(?:man|woman|boy|girl|child))\b", re.I)
_NO_THING = re.compile(r"\b(?:sounds?|music|clicks?|noises?|keys?|buttons?|menus?|pages?|numbers?|bars?|words?|names?|signs?|lines?|goals?|ways?|ends?|reasons?|time|effects?|shadows?|lights?|enem(?:y|ies)"
                       r"|fights?|differences?|choices?|warnings?|colou?rs?|details?|tension|sense|rounds?|scores?|points?)\b", re.I)


def is_about(what: str, template: dict) -> bool:
    """Whether the sentence of a tester complains of a thing or a person that is missing or is the wrong one. For the tests from before he said
    himself where a fault is repaired: "there is no stove with a kettle", "Pip is a bearded grown man"."""
    gone, other = _IS_NOT_THERE.search(what), _IS_ANOTHER.search(what)
    if not (gone or other) or _NO_THING.search(re.split(r"[.:,;]", what)[0]):              # "There is no wooden click when ..." is about a sound
        return False
    who = {str(item.get("name") or "").strip().lower() for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict)} - {""}
    return bool(gone) or any(re.search(rf"\b{re.escape(name)}\b", what, re.I) for name in who) or any(cast_finder._find_noun(f" {word} ")[0] for word in _words(what))


def ask(template: dict, assets: Iterable[dict]) -> list[dict]:
    return [{"role": "system", "content": _SYSTEM},
            {"role": "user", "content": _plan(template, assets) + "\n\n" + _FIRST.format(most=MOST, rules=_RULES.format(never="people, animals, "), thing=_THING)}]


def ask_repair(template: dict, assets: Iterable[dict], faults: list[dict]) -> list[dict]:
    seen = "\n".join(f"{number}. {_text(item.get('what'), 300)} HIS ADVICE: {_text(item.get('fix'), 600)}" for number, item in enumerate(faults, 1))
    return [{"role": "system", "content": _SYSTEM},
            {"role": "user", "content": _plan(template, assets) + "\n\n" + _REPAIR.format(faults=seen, most=MOST_IN_A_REPAIR, rules=_RULES.format(never=""), thing=_THING)}]


def plan_of(template: dict) -> str:
    """The same as long as nobody changes the words of the places and of the cast: then the same book holds."""
    return hashlib.sha256((places(template, 40000) + _cast(template)).encode()).hexdigest()[:16]


def _number(value: object, most: float) -> float:
    try:
        number = float(str(value).replace(",", ".").split()[0])
    except (ValueError, IndexError):
        return 0.0
    return number if 0 < number <= most else 0.0


def _names(value: object, most: int) -> list[str]:
    found = [" ".join(_words(str(name))) for name in value if name and str(name).strip()] if isinstance(value, list) else []
    return [name for name in dict.fromkeys(found) if name and len(name.split()) <= 3][:most]


def parse(text: str, template: dict, assets: Iterable[dict], *, most: int = MOST, faults: int = 0) -> dict:
    """What an answer wants, read with care: a wish without a name, for somebody of the cast or for a role that is not there does nothing."""
    start, end = text.find("{"), text.rfind("}")
    data = json.loads(text[start:end + 1]) if 0 <= start < end else None
    if not isinstance(data, dict) or not isinstance(data.get("things"), list):
        raise ValueError("no list of things in the answer")
    there = {str(asset["x-role"]): asset for asset in _models(assets)}
    cast = {cast_finder._role(item) for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict)}
    taken = {str(asset.get("x-role")) for asset in assets if asset.get("type") == "model"}
    maps = {str(row.get("name")).lower(): str(row["name"]) for row in (template.get("world") or {}).get("maps") or [] if isinstance(row, dict) and row.get("name")}
    things = []
    for item in data["things"]:
        if not isinstance(item, dict):
            continue
        names = _names(item.get("names"), 5) or _names([item.get("name")], 1)
        old = str(item.get("instead_of") or "")
        old = old if old in there else ""
        role = old or cast_finder._role({"role": item.get("role") or (names or [""])[0]})
        if not names or not old and role in cast:
            continue
        number, plain = 1, role
        while not old and role in taken:
            number += 1
            role = f"{plain}-{number}"
        taken.add(role)
        put = str(item.get("put") or "").strip().lower()
        if table_game.of_the_room({"role": plain, "name": item.get("name") or names[0], "put": put}, template):
            continue
        things.append({
            "role": role, "name": _text(item.get("name") or names[0], 60), "look": _text(item.get("look"), 200), "names": names,
            "serves": _names(item.get("serves"), 3), "parts": _names(item.get("parts"), 3), "where": _text(item.get("where"), 100).rstrip("."),
            "place": maps.get(str(item.get("place") or "").lower(), ""), "put": put if put in PUT else "floor", "wide": _number(item.get("wide"), 200),
            "tall": _number(item.get("tall"), 100), "count": int(_number(item.get("count"), 500)) or 1, "old": old,
            **({"fault": number} if faults and (number := int(_number(item.get("fault"), faults))) else {})})
    drop = [str(role) for role in data.get("drop") or [] if str(role) in there and str(role) not in cast] if isinstance(data.get("drop"), list) else []
    check = [str(role) for role in data.get("check") or [] if str(role) in there] if isinstance(data.get("check"), list) else []
    sizes = {str(role): size for role, value in data["sizes"].items() if str(role) in check and (size := _number(value, 60))} if isinstance(data.get("sizes"), dict) else {}
    return {"things": things[:most], "drop": drop[:len(there) // 2], "check": check[:6], "sizes": sizes}


# ---------------------------------------------------------------------------
# What the shelf has
# ---------------------------------------------------------------------------

def _want(thing: dict, names: list[str]) -> cast_finder.Want:
    """What the finder looks for: the names a library would use, the exact one first."""
    want = cast_finder._want({"name": names[0]})                      # "wall clock with hands" in the look makes no wall of a clock
    said = cast_finder._want({"name": names[0], "look": thing.get("look") or ""})
    groups = tuple(dict.fromkeys([*(tuple(name.split()) for name in names[:1]), *(want.groups if want.thing in names else ()), *(tuple(name.split()) for name in names)]))
    kind = want.kind if want.thing and want.kind != "character" else None
    return want._replace(groups=groups, kind=kind, stand_ins=0, own=0, thing=want.thing or names[0], enemy=False, who=None, big=False, small=0.0,
                         detail=said.detail, colour=said.colour, paint=said.paint, shape=cast_wish.shape(thing["name"], thing.get("look") or "", "") if want.thing in cast_wish.SHAPED else "")


def _packs(assets: Iterable[dict]) -> set[str]:
    return {pack_name(str((asset.get("dex") or {}).get("pack_id") or "")) for asset in assets if asset.get("type") == "model" and not asset.get("x-ready")}


def _some(thing: dict, want: cast_finder.Want, ranked: list, used: cast_finder.Used, at_home: set[str], count: int) -> list[dict]:
    """The best few that are really there. Of one name, and of "Plate 1, Plate 2, Plate 3", two are enough as long as there is something else:
    a sheet with several sorts of things is worth more."""
    ranked = sorted(((score + AT_HOME * (model.pack in at_home), model) for score, model in ranked if model.kind != "character"), key=lambda pair: -pair[0])
    mine, out, had = cast_finder.Used(), [], Counter()
    mine.files, mine.shapes = set(used.files), list(used.shapes)

    def sorts(model: cast_finder.Model) -> tuple:
        return cast_finder._matched(model, want)[0], (model.pack, re.sub(r"[_\d]+$", "", model.stem))

    for most in (2, count):
        for whole in (True, False):
            left = [pair for pair in ranked if all(had[sort] < most for sort in sorts(pair[1]))]
            while len(out) < count and (best := cast_finder._best(left, mine, want._replace(thing=""), whole=whole)):      # the plan says the size
                mine.add(best[1].pack_id, best[1].member)
                facts = read_facts(best[1].pack_id, best[1].member)
                if facts and not 0.2 <= _size(thing, real_size(best[1].pack_id, best[1].kind, facts)) <= 5.0:
                    continue                                                                # a toy, or a sign as large as a house
                had.update(sorts(best[1]))
                left = [pair for pair in left if all(had[sort] < most for sort in sorts(pair[1]))]
                out.append(cast_finder._chosen(*best, want, ""))
    return out


def _remembered(thing: dict, want: cast_finder.Want, catalogue: cast_finder.Catalogue, choice: cast_finder.Choice, used: cast_finder.Used) -> list[dict]:
    """What somebody saw to be just this in an earlier game, whatever its file is called: the armchair whose file says couch."""
    out = []
    for key, row in cast_seen.sheet()["things"].items():
        pack, _, stem = key.partition("|")
        if not isinstance(row, dict) or thing["names"][0] not in (row.get("yes") or ()) or not (pack in choice.weights or cast_finder._fits(choice, pack)):
            continue
        for model in {model.member: model for word in _words(stem) for model in catalogue.named(pack, word) if model.stem == stem}.values():
            facts = None if used.has(model.pack_id, model.member) else read_facts(model.pack_id, model.member)
            if facts and 0.2 <= _size(thing, real_size(model.pack_id, model.kind, facts)) <= 5.0:
                out.append((choice.weights.get(pack, 0.1), model))
    return [cast_finder._chosen(score, model, want, "") for score, model in sorted(out, key=lambda pair: (-pair[0], pair[1].member))[:2]]


def _somebody(thing: dict, item: dict, setting: str, assets: list[dict], conn) -> list[dict]:
    """Another one for a person or an animal of the cast: the choice of the finder again, with what is known of the packs by now. [] when it
    would be the same one."""
    look = thing.get("look") or str(item.get("look") or "")          # who he is now, read from the plan and from what the tester says
    others = {str(asset["x-role"]): {"pack_id": asset["dex"]["pack_id"], "member_path": asset["dex"]["member_path"]} for asset in _models(assets)
              if asset.get("dex") and asset["x-role"] != thing["old"]}
    one = cast_finder.pick([{**item, "look": look}], setting=setting, conn=conn, chosen=others).get(cast_finder._role(item))
    now = next((asset for asset in _models(assets) if asset["x-role"] == thing["old"]), {})
    same = one and (one["pack_id"], one["member_path"]) == ((now.get("dex") or {}).get("pack_id"), (now.get("dex") or {}).get("member_path"))
    return [{**one, "by": "yes", "person": True}] if one and not (same and [list(each) for each in one.get("dye") or ()] == (now.get("x-dye") or [])) else []


def search(wishes: dict, template: dict, assets: list[dict], *, conn=None) -> dict[str, list[dict]]:
    """{role: the best models for it}, the first is the best by its name. A realistic game takes a finished model where there is one, and else
    the simple one: better than a shape, and the owner hears of it."""
    template = cast_languages.in_english(template)
    ready = _finished(template, assets, wishes["things"])
    items = [item for item in cast_finder.cast_of(template) if isinstance(item, dict)]
    catalogue, choice = cast_finder._catalogue(conn), cast_finder._choose_packs(cast_finder.setting_of(template), items)
    at_home = _packs(assets)
    replaced = {thing["old"] for thing in wishes["things"] if thing["old"]}
    used = cast_finder.Used({"pack_id": asset["dex"]["pack_id"], "member_path": asset["dex"]["member_path"]} for asset in _models(assets)
                            if asset.get("dex") and (asset["x-role"] in replaced or not asset.get("x-animal")))
    out, cast = {}, {cast_finder._role(item): item for item in items}
    alive = {str(asset["x-role"]) for asset in _models(assets) if asset.get("x-kind") == "character"}
    for thing in wishes["things"]:
        if thing["old"] in cast and thing["old"] in alive:
            out[thing["role"]] = _somebody(thing, cast[thing["old"]], cast_finder.setting_of(template), assets, conn)
            continue
        found = [ready[thing["role"]]] if thing["role"] in ready else []
        for names, how in ((thing["names"], "yes"), (thing["serves"], "near")) if not found else ():
            if names and len(found) < (OF_EACH if how == "yes" else 2):
                want = _want(thing, names)
                ranked = [pair for outside in (False, True) for pair in cast_finder._rank(catalogue, want, choice, None, outside=outside)]
                found += [{**each, "by": how, "asked": thing["names"][0]} for each in _some(thing, want, ranked, used, at_home, OF_EACH - len(found))]
        if not ready.get(thing["role"]):
            had, want = {_key(each) for each in found}, _want(thing, thing["names"])
            found += [{**each, "by": "yes", "asked": thing["names"][0]} for each in _remembered(thing, want, catalogue, choice, used) if _key(each) not in had]
        out[thing["role"]] = found
    return out


def _finished(template: dict, assets: list[dict], things: list[dict]) -> dict[str, dict]:
    """What there is among the finished models, for a game that wears that look."""
    import cast_real

    if (template.get("look") or {}).get("detail") != "realistic" or not any(asset.get("x-ready") for asset in assets):
        return {}
    look_for = cast_real.fetcher(template, assets)
    found = {thing["role"]: next(look_for(thing["names"], thing["place"]), None) for thing in things}
    return {role: {"row": row, "by": "yes"} for role, row in found.items() if row}


# ---------------------------------------------------------------------------
# One look at them
# ---------------------------------------------------------------------------

_LOOK = """\
Each numbered picture shows one 3D model for a video game, seen from the front and a little from above. Above it stands the number and what it \
is meant to be. They are for one game and should fit each other: {place}
Answer with one line for each number and nothing else:
number | what it is in at most nine words, with its shape, material and colours | yes, near or no | how it stands
yes: a player who is promised this thing would say that this is one. near: another thing that can do its job there. no: a part, a broken \
piece, a toy, or something that only shares the name.
how it stands: right, upside down, on its back, on its face, on its left side or on its right side. A flat thing such as a rug may lie.
Example: 3 | round dark wooden side table with one leg | yes | right
Then one last line with the numbers to take, one for each thing, those that suit the words of the plan and each other best:
best: 3, 7, 12"""


def rows(found: dict[str, list[dict]], wishes: dict, assets: Iterable[dict], first: Iterable[cast_look.Row] = ()) -> list[cast_look.Row]:
    """Whom nobody has looked at yet, for the things nobody has seen a right one for, and the models a tester found standing wrongly. ``first``: who has to be
    looked at anyway (cast_look.unknown); one sheet is enough for all."""
    known, fresh, out = cast_seen.sheet()["things"], {}, []
    for thing in wishes["things"]:
        some = [each for each in found.get(thing["role"]) or [] if "row" not in each and not each.get("person")]
        if not any(thing["names"][0] in ((known.get(_key(each)) or {}).get("yes") or ()) and not _hangs_low(thing, each) for each in some):       # else one is known already
            out += [cast_look._row(each["pack_id"], each["member_path"], thing["names"][0]) for each in some]
    for asset in _models(assets):
        if asset["x-role"] in wishes["check"] and not asset.get("x-ready") and not asset.get("x-animal"):
            out.append(cast_look._row(asset["dex"]["pack_id"], asset["dex"]["member_path"], str(asset.get("x-asked") or re.sub(r"[-\d]+", " ", asset["x-role"]).strip())))
    for row in [*first, *(row for row in out if row and not _known(known.get(row.key), row.asked))]:
        had = fresh.get(row.key)                        # one stall for "market stall" and "small stall": one picture, and the answer is about both
        fresh[row.key] = row if not had or row.asked in had.asked.split(_OR) else had._replace(asked=had.asked + _OR + row.asked)
    return list(fresh.values())[:MOST_PICTURES]


def _known(row: object, asked: str) -> bool:
    return isinstance(row, dict) and bool(row.get("stands")) and asked in {*(row.get("yes") or ()), *(row.get("no") or ()), *(row.get("near") or ())}


def look(rows: list[cast_look.Row], template: dict, picture: dict) -> list[dict]:
    text = _LOOK.format(place=_text(places(template, 1500), 1200))
    return [{"role": "system", "content": "You look at pictures and describe them exactly, in short lines."},
            {"role": "user", "content": [{"type": "text", "text": text}, picture]}]


def judge(text: str, rows: list[cast_look.Row]) -> dict:
    """{"seen": {key: what goes on the sheet}, "best": the keys that suit each other}. Raises ValueError when half of it cannot be read."""
    seen, best = {}, []
    for line in text.splitlines():
        line = line.strip().strip("`*")
        if line.lower().startswith("best"):
            best = [rows[int(number) - 1].key for number in re.findall(r"\d+", line) if 0 < int(number) <= len(rows)]
            continue
        parts = [part.strip() for part in line.split("|")]
        number = int(parts[0].rstrip(".")) - 1 if parts[0].rstrip(".").isdigit() else -1
        if len(parts) < 3 or not parts[1] or not 0 <= number < len(rows):
            continue
        answer = next((word for word in ("yes", "near") if re.match(rf"\W*{word}\b", parts[2], re.I)), "no")
        stands = next((short for words, short in STANDS.items() if len(parts) > 3 and words in parts[3].lower()), "right")
        seen[rows[number].key] = {"is": parts[1][:90].lower(), answer: rows[number].asked.split(_OR), "stands": stands}
    if len(seen) < len(rows) / 2:
        raise ValueError(f"only {len(seen)} of {len(rows)} pictures were described")
    return {"seen": seen, "best": best}


def learn(seen: dict[str, dict]) -> None:
    """Kept beside the database: no later game pays for the same look."""
    known = cast_seen.sheet()["things"]
    cast_look.learn({key: {**row, "near": sorted({*(known.get(key) or {}).get("near", ()), *row["near"]})} if row.get("near") and isinstance(known.get(key), dict) else row
                     for key, row in seen.items()})


# ---------------------------------------------------------------------------
# What comes of it
# ---------------------------------------------------------------------------

def _key(candidate: dict) -> str:
    return cast_seen.key(pack_name(candidate["pack_id"]), cast_look._stem(candidate["member_path"]))


def _pick(thing: dict, some: list[dict], best: Iterable[str]) -> dict | None:
    """The one that was picked for it; else the first that is one; else one that does its job. Nobody looked: the first by its very name."""
    known, asked, best = cast_seen.sheet()["things"], thing["names"][0], set(best)
    some, said = sorted(some, key=lambda each: _hangs_low(thing, each)), {}
    best -= {_key(each) for each in some if "row" not in each and _hangs_low(thing, each)}
    for each in some:
        if "row" in each or each.get("person"):            # the finished models say what they are, and the people were looked at long ago
            return each
        row = known.get(_key(each))
        row = row if isinstance(row, dict) else {}
        said[_key(each)] = "no" if asked in (row.get("no") or ()) else "yes" if asked in (row.get("yes") or ()) else "near" if asked in (row.get("near") or ()) else ""
    for answer, picked in (("yes", True), ("yes", False), ("near", True), ("", False), ("near", False)):
        found = next((each for each in some if said[_key(each)] == answer and (not picked or _key(each) in best) and (answer or each["by"] == "yes")), None)
        if found:
            return {**found, "by": answer or found["by"]}
    return None


def _size(thing: dict, size: tuple[float, float, float]) -> float:
    """What the model is multiplied with. The size of the artist is right as long as one side of it fits the words: a stove is 0.9 m wide
    and may well be 2.7 m high with its pipe."""
    ratios = [asked / has for asked, has in ((thing["wide"], max(size[0], size[1])), (thing["tall"], size[2])) if asked and has > 0.005]
    if not ratios or any(0.7 <= ratio <= 1.45 for ratio in ratios):
        return 1.0
    return min(ratios, key=lambda ratio: max(ratio, 1 / ratio))


def _hangs_low(thing: dict, candidate: dict) -> bool:
    """A chandelier on a long chain, where the plan has a lamp above a table: it would hang in the faces of those who sit there."""
    facts = read_facts(candidate["pack_id"], candidate["member_path"]) if thing["put"] == "ceiling" and thing["tall"] and "row" not in candidate else None
    if not facts:
        return False
    size = real_size(candidate["pack_id"], candidate.get("kind") or "prop", facts)
    return size[2] * _size(thing, size) > 1.8 * thing["tall"]


def _stood_up(asset: dict, stands: str, facts) -> dict:
    """A model that lies in its file is as high as it was long or wide, once it stands."""
    size = facts.size if facts and all(facts.size) else None
    side = {"back": 1, "face": 1, "on-left": 0, "on-right": 0}.get(stands)
    high = {"x-height": round(float(asset["x-height"]) * size[side] / size[2], 2)} if size and side is not None else {}
    return {"x-lay": stands, **high}


def _entries(thing: dict, candidate: dict, engine: str, number: int, other: bool = False) -> list[dict]:
    """The model with everything its role has to say, and the picture it is painted with. ``other``: a simple model in a realistic game."""
    said = {"x-fetched": True, "x-called": thing["name"], "x-asked": thing["names"][0], "x-put": thing["put"], **({"x-where": thing["where"]} if thing["where"] else {}),
            **({"x-count": thing["count"]} if thing["count"] > 1 else {}), **({"x-place": thing["place"]} if thing["place"] else {})}
    if "row" in candidate:
        import cast_real

        return [{**cast_real.entry(candidate["row"], thing["role"]), **said}]
    if candidate.get("person"):
        model = {**cast_finder.to_asset(candidate, thing["role"], engine, height=candidate.get("height")), "x-fetched": True, "x-called": thing["name"],
                 **{f"x-{key}": candidate[key] for key in ("note", "seen", "differs", "asked", "instead") if candidate.get(key)}}
        texture = cast_finder._texture_of(candidate, None)
        return [model, *([cast_finder._texture_asset(candidate["pack_id"], texture, engine)] if texture else []),
                *(cast_finder._clips(model, 80 + number, engine) if model["x-animated"] and not model.get("x-animal") else [])]
    seen = cast_seen.thing(*_key(candidate).split("|", 1)) or {}
    lay = "" if thing["put"] not in ("flat", "wall") else "flat" if thing["put"] == "flat" else "upright"
    model = cast_finder.to_asset({**candidate, "lay": lay}, thing["role"], engine, height=candidate.get("height"))
    facts = read_facts(candidate["pack_id"], candidate["member_path"])
    if facts and not candidate.get("height"):
        factor = _size(thing, real_size(candidate["pack_id"], model["x-kind"], facts))
        if factor != 1.0:
            model["x-height"] = round(max(model["x-height"] * factor, 0.01), 2)
            if model.get("x-long"):
                model["x-long"] = round(model["x-long"] * factor, 3)
    if seen.get("stands") in STANDS.values() and not model.get("x-lay"):
        model |= _stood_up(model, seen["stands"], facts)
    if seen.get("is"):
        painted = [str(colour) for what, colour in model.get("x-dye") or () if what == "thing"]
        model["x-seen"] = seen["is"] + (f", painted {painted[0]} all over for this game" if painted else "")
    mesh = cast_picture.mesh(candidate["pack_id"], candidate["member_path"]) if thing["put"] == "floor" and not model.get("x-lay") else None
    if mesh is not None and (rests := cast_picture.rests(mesh)) < 0.93:
        model["x-rests"] = rests                    # a part of its height, so it stays right in every size
    if candidate.get("note"):
        model["x-note"] = candidate["note"]
    if other:
        model["x-other-look"] = True
    out = [{**model, **said}]
    texture = cast_finder._texture_of(candidate, None)
    if texture:
        out.append(cast_finder._texture_asset(candidate["pack_id"], texture, engine))
    if model["x-animated"]:
        out += cast_finder._clips(model, 80 + number, engine)
    return out


def settle(wishes: dict, found: dict[str, list[dict]], best: Iterable[str], template: dict, assets: list[dict], engine: str, *, conn=None) -> dict:
    """The book of this game: {"add": entries, "drop": roles, "things": what became of each wish, "fix": {role: {"x-height", "x-lay"}}}.

    "as" of a thing: "found", "near" (another thing does its job), "parts" (put together from other models) or "shape" (the shelf has nothing).
    """
    book = {"add": [], "drop": list(wishes["drop"]), "things": [], "fix": {}}
    taken = {str(asset.get("x-role")) for asset in assets if asset.get("type") == "model"} | {thing["role"] for thing in wishes["things"]}
    other = (template.get("look") or {}).get("detail") == "realistic" and any(asset.get("x-ready") for asset in assets)
    for number, thing in enumerate(wishes["things"]):
        chosen = _pick(thing, found.get(thing["role"]) or [], best)
        made = _entries(thing, chosen, engine, number, other) if chosen else []
        row = {**thing, "as": {"yes": "found", "near": "near"}.get(chosen["by"], "found") if chosen else "shape", "got": made[0].get("x-seen") or made[0]["name"] if made else "", "with": [],
               **({"who": True} if chosen and chosen.get("person") else {})}
        for part in [] if made or len(thing["parts"]) < 2 else thing["parts"]:            # a signpost: a post and a board
            role, count = cast_finder._role({"role": part}), 1
            while role in taken:
                count += 1
                role = f"{cast_finder._role({'role': part})}-{count}"
            one = {**thing, "role": role, "name": part, "names": [part], "serves": [], "parts": [], "wide": 0.0, "tall": 0.0, "old": ""}
            some = [each for each in search({"things": [one]}, template, assets, conn=conn)[role] if "row" in each or part not in ((cast_seen.sheet()["things"].get(_key(each)) or {}).get("no") or ())]
            if some:
                taken.add(role)
                made += _entries(one, some[0], engine, number, other)
                row["with"].append(role)
        if row["with"]:
            row["as"] = "parts" if len(row["with"]) == len(thing["parts"]) else "shape"
            made = made if row["as"] == "parts" else []
        if row["as"] == "shape" and thing["old"]:
            row["as"] = "kept"                               # the model of before is better than a shape
        book["add"] += made
        book["things"].append(row)
    for asset in _models(assets):
        change = {}
        if asset["x-role"] in wishes["sizes"] and abs(wishes["sizes"][asset["x-role"]] / max(float(asset.get("x-height") or 0), 0.01) - 1) > 0.15 and not asset.get("x-long"):
            change["x-height"] = wishes["sizes"][asset["x-role"]]
        if asset["x-role"] in wishes["check"] and not asset.get("x-ready") and not asset.get("x-lay"):
            seen = cast_seen.thing(pack_name(asset["dex"]["pack_id"]), cast_look._stem(asset["dex"]["member_path"])) or {}
            facts = read_facts(asset["dex"]["pack_id"], asset["dex"]["member_path"])
            change = {**(_stood_up(asset, seen["stands"], facts) if seen.get("stands") in STANDS.values() else {}), **change}
        if change and asset["x-role"] not in {thing["old"] for thing in wishes["things"]}:
            book["fix"][asset["x-role"]] = change
    return book


def together(book: dict | None, more: dict) -> dict:
    """What an earlier round fetched, and what this one adds. A role that is fetched again is the new one."""
    old = book or {"add": [], "drop": [], "things": [], "fix": {}}
    fresh = {entry["x-role"] for entry in more["add"] if entry["type"] == "model"}
    roles = {thing["role"] for thing in more["things"] if thing["as"] != "kept"}
    return {**old, "add": [entry for entry in old["add"] if entry["type"] != "model" or entry["x-role"] not in fresh] + more["add"],
            "drop": [role for role in dict.fromkeys([*old["drop"], *more["drop"]]) if role not in fresh],
            "things": [thing for thing in old["things"] if thing["role"] not in roles] + more["things"],
            "fix": {**{role: change for role, change in old["fix"].items() if role not in fresh}, **more["fix"]}}


def without(book: dict, roles: Iterable[str]) -> dict:
    """What is left of it when these models could not be brought into the game."""
    lost = set(roles)
    things = [{**thing, "as": "kept" if thing["old"] else "shape"} if thing["role"] in lost or lost & set(thing["with"]) else thing for thing in book["things"]]
    return {**book, "things": things, "fix": {role: change for role, change in book["fix"].items() if role not in lost}} if lost else book


def others(found: dict[str, list[dict]], book: dict, lost: Iterable[str]) -> dict[str, list[dict]]:
    """What was found, without the models that turned out to be damaged: the next best one is as good a stove. Empty when there is none."""
    out, left = dict(found), False
    for entry in book["add"]:
        role = str(entry.get("x-role"))
        if entry.get("type") == "model" and role in set(lost) and role in out:
            was = (str((entry.get("dex") or {}).get("pack_id")), str((entry.get("dex") or {}).get("member_path")))
            out[role] = [each for each in out[role] if "row" not in each and (str(each.get("pack_id")), str(each.get("member_path"))) != was]
            left = left or bool(out[role])
    return out if left else {}


def apply(assets: list[dict], book: dict | None) -> list[dict]:
    """The choice of the finder with the book of this game. The same book gives the same game again, whatever is built later."""
    if not book:
        return assets
    fresh = {entry["x-role"]: entry for entry in book["add"] if entry["type"] == "model"}
    new, gone = set(fresh), {role for role in book["drop"] if role not in fresh}
    out, clips = [], {entry["x-role"].rsplit("_", 1)[0] for entry in book["add"] if entry["type"] == "animation"}
    for asset in assets:
        role, first = str(asset.get("x-role") or ""), str(asset.get("x-looks-of") or "")
        if asset.get("type") == "model" and not asset.get("x-use"):
            if role in gone or first in gone or first in new:            # another look of a thing that is another one now
                continue
            if role in fresh:                                              # the role stays, and with it whose part it plays
                kept = {key: asset[key] for key in ("x-map", "x-maps", "x-line") if key in asset}
                asset = {**kept, **fresh.pop(role)}
            elif role in book["fix"]:
                asset = {**asset, **book["fix"][role]}
        elif asset.get("type") == "animation" and role.rsplit("_", 1)[0] in gone | (new & clips):
            continue
        out.append(asset)
    known = {asset["id"] for asset in out}
    at = max((number + 1 for number, asset in enumerate(out) if asset.get("type") == "model"), default=0)
    out[at:at] = fresh.values()
    more = [entry for entry in book["add"] if entry["type"] != "model" and entry["id"] not in known]
    at = next((number for number, asset in enumerate(out) if asset.get("type") == "texture" and asset.get("x-role") == "ground"), len(out))
    out[at:at] = list({entry["id"]: entry for entry in more}.values())     # the ground stays the last picture
    used = {asset.get("x-atlas") for asset in out if asset.get("type") == "model"}
    return [asset for asset in out if asset.get("type") != "texture" or asset.get("x-role") != "atlas" or asset["id"] in used]


# ---------------------------------------------------------------------------
# What is said about it
# ---------------------------------------------------------------------------

def how(asset: dict) -> str:
    """For whoever writes the code: how the thing is put down, and where the plan has it. "" for a model nobody fetched."""
    put, high = asset.get("x-put"), float(asset.get("x-height") or 0)
    if not put:
        return ""
    words = {"on": "stands on something: y is the top of what it stands on", "flat": "lies flat, y is what it lies on",
             "wall": "hangs on a wall with its back to it, y is its lower edge",
             "ceiling": f"hangs: its foot is the lower end, so y is the height it hangs from less {high:g} m; never turn it over"}.get(str(put), "")
    if asset.get("x-rests") and high:
        words = f"what stands on it stands {asset['x-rests'] * high:.2f} m above its foot, its back is higher"
    where = " ".join(filter(None, [f"{asset['x-count']} of them" if asset.get("x-count") else "", str(asset.get("x-where") or "")]))
    return "; ".join(filter(None, [words, f"in the plan: {where}" if where else ""]))


def _facts(thing: dict, assets: dict[str, dict]) -> str:
    asset = assets.get(thing["role"]) or {}
    size = f"{asset['x-long']} m long" if asset.get("x-long") else f"{asset.get('x-height')} m high"
    told = "; ".join(filter(None, [f"{asset.get('x-seen') or asset.get('name')}, {size}", how(asset)]))
    return f'"{thing["role"]}" ({told})'


SHAPE = "DEX has no {name}. Only this one you may put together yourself, small and with a picture on it, never as a bare block"


def for_code(book: dict, assets: list[dict], checked: Iterable[str] = ()) -> str:
    """What a repair round has just brought in, for the coder."""
    models = {str(asset["x-role"]): asset for asset in _models(assets)}
    lines = []
    for thing in book["things"]:
        if thing["as"] in ("found", "near"):
            lines.append(f"- {'The model of' if thing['old'] else 'NEW:'} {_facts(thing, models)}" + (
                ". It is another model under the same name now: look at its size, how it is turned and what stands on or beside it." if thing["old"] else
                " is in the game now. Spawn it where the plan has it, and take out whatever your code built in its place."))
        elif thing["as"] == "parts":
            lines.append(f"- {thing['name']}: put it together from " + ", ".join(_facts({"role": role}, models) for role in thing["with"]) + ". These are in the game now.")
        elif thing["as"] == "shape":
            lines.append(f"- {SHAPE.format(name=thing['name'])}: {thing['look'] or thing['name']}.")
    lines += [f'- The model "{role}" was turned or made another size, it stands right on its foot now: take out what your code turned or scaled to make up for it.' for role in book["fix"]]
    lines += [f'- DEX looked at the model "{role}": the model itself is right and stands on its foot at y = 0. The place, the turn or the scale your code gives it is what is wrong.'
              for role in checked if role not in book["fix"] and role in models and role not in {thing["old"] for thing in book["things"]}]
    return "DEX HAS JUST BROUGHT THESE MODELS INTO THE GAME, they are in the list of models:\n" + "\n".join(lines) if lines else ""


def _listed(names: list[str]) -> str:
    return _and([name[:1].lower() + name[1:] if name[1:].islower() else name for name in names])


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def for_owner(book: dict) -> str:
    """A few plain sentences. A thing that only stands in for another is never called found."""
    people = list(dict.fromkeys(thing["name"] for thing in book["things"] if thing.get("who") and thing["as"] == "found"))
    names = {how_: list(dict.fromkeys(thing["name"] for thing in book["things"] if thing["as"] in kinds and not thing.get("who")))
             for how_, kinds in (("got", ("found", "parts")), ("near", ("near",)), ("shape", ("shape",)))}
    return " ".join(filter(None, [
        f"I also fetched {'this' if len(names['got']) == 1 else 'these'} for your game: {_listed(names['got'])}." if names["got"] else "",
        f"{_and(people)} {'has' if len(people) == 1 else 'have'} a new look, closer to what we agreed." if people else "",
        f"I have nothing that is quite right for this, so the nearest thing I have stands in: {_listed(names['near'])}." if names["near"] else "",
        f"There is no ready model of this, so it is made in a simple way: {_listed(names['shape'])}." if names["shape"] else ""]))


def lacks(book: dict | None) -> list[str]:
    """What the code may build itself, because the shelf really has nothing for it."""
    return [f"{SHAPE.format(name=thing['name'])}{': ' + thing['look'] if thing['look'] else ''}" + (f" ({thing['where']})." if thing["where"] else ".")
            for thing in (book or {}).get("things") or [] if thing["as"] == "shape"]


def did(book: dict) -> str:
    """For the notes of a repair: what was tried in the choice of the models."""
    said = [f"{thing['name']}: {thing['got'] or thing['as']}" for thing in book["things"]] + [f"{role}: {change}" for role, change in book["fix"].items()]
    return ("fetched " + "; ".join(said))[:280] if said else ""


def draw(rows: list[cast_look.Row], path: Path) -> Path:
    cells = [(f"{number}  {row.asked}?", cast_picture.of(row.pack_id, row.member, size=(170, 160), turn=28, tip=24)) for number, row in enumerate(rows, 1)]
    path.parent.mkdir(parents=True, exist_ok=True)
    cast_picture.sheet(cells, columns=7, size=(170, 160)).save(path)
    return path


def write_book(path: Path, book: dict | None) -> None:
    if book is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    fresh.write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf-8")
    fresh.replace(path)


def read_book(path: Path) -> dict | None:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        return found if isinstance(found, dict) and all(key in found for key in ("add", "drop", "things", "fix")) else None
    except (OSError, ValueError):
        return None

