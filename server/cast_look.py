"""Look at a model once, when its name does not say what it is, and remember it for every later game.

"Table_03" may be round, a workbench or broken. A build puts the things it is about to take, and the next best of
each, on one sheet of small pictures (`cast_picture`, no graphics card) and asks the AI that sees pictures a single
time. The answer goes into `cast_seen`; the finder reads it from then on, so no game pays for the same look again.
The people of all packs were looked at the same way, that sheet comes with DEX: `python cast_look.py` lists whom
nobody has looked at yet, after a new pack has been added.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, NamedTuple

import cast_finder
import cast_hair
import cast_picture
import cast_seen
from cast_files import open_pack, pack_name

MOST = 24                     # pictures on the one sheet of a build
OF_EACH = 3                   # the one that was chosen and the next best


class Row(NamedTuple):
    key: str                             # "Office Pack|SM_Prop_Table_Round_01"
    pack_id: str
    member: str
    asked: str = ""                      # "table": what it is about to play


def _stem(member: str) -> str:
    return member.rsplit("/", 1)[-1].rsplit(".", 1)[0]


def _row(pack_id: str, member: str, asked: str) -> Row | None:
    pack = open_pack(pack_id) if pack_id and not Path(pack_id).is_absolute() else None
    if pack is None or member not in pack.members:
        return None
    return Row(cast_seen.key(pack_name(pack_id), _stem(member)), pack_id, member, asked)


def unknown(template: dict, assets: Iterable[dict]) -> list[Row]:
    """The things of the cast nobody has looked at, each with its next best; nothing for people and animals."""
    import cast_languages

    chosen = [asset for asset in assets if asset.get("type") == "model" and asset.get("x-asked") and not asset.get("x-use") and not asset.get("x-ready")
              and not asset.get("x-animal") and asset.get("x-kind") in ("prop", "building", "vehicle", "nature")]
    known = cast_seen.sheet()["things"]
    rows, more = [], []
    for asset in chosen:
        dex = asset.get("dex") or {}
        row = _row(str(dex.get("pack_id") or ""), str(dex.get("member_path") or ""), str(asset["x-asked"]))
        if row and row.key not in known:
            rows.append(row)
    if not rows:
        return []
    english = cast_languages.in_english(template)
    lines, _ = cast_finder._in_lines(cast_finder.cast_of(english))
    asked = {str(asset["x-role"]): str(asset["x-asked"]) for asset in chosen}
    new = {row.asked for row in rows}
    for role, found in cast_finder.find([item for item in lines if asked.get(cast_finder._role(item)) in new], setting=cast_finder.setting_of(english), limit=OF_EACH).items():
        more += [_row(each["pack_id"], each["member_path"], asked[role]) for each in found if not each.get("animal")]
    return list({row.key: row for row in [*rows, *(row for row in more if row and row.key not in known)]}.values())[:MOST]


def draw(rows: list[Row], path: Path) -> Path:
    cells = [(f"{number}  {row.asked}?", cast_picture.of(row.pack_id, row.member, size=(160, 150), turn=28, tip=24)) for number, row in enumerate(rows, 1)]
    path.parent.mkdir(parents=True, exist_ok=True)
    cast_picture.sheet(cells, columns=6, size=(160, 150)).save(path)
    return path


ASK_THINGS = """\
Each numbered picture shows one 3D model for a video game, seen from the front and a little from above. Say what it is. \
Answer with one line for each number and nothing else:
number | what it is in at most nine words, with its shape, material and colours | yes or no: would a player who is \
promised the thing asked below the picture say that this is one
Example: 3 | round dark wooden side table with one leg | yes
A part, a broken piece, a toy or something that only shares the name is "no"."""

ASK_PEOPLE = """\
Each numbered picture shows one character of a game library. Describe what you see, not what you guess from the style. \
Answer with one line for each number and nothing else, eight parts with | between them:
number | age | sex | hair colour | marks | on the head | clothes | who | time
age: child, young, grown or old (old only with grey hair, wrinkles or a stoop; young is about 16 to 25)
sex: man or woman (boys are man, girls are woman)
hair colour: brown, black, blonde, red, grey, white, another colour, bald, or - when nothing is seen of it
marks, any of: beard, moustache, glasses, bun, braid, ponytail, curly, long, short, mask, fat, strong; or -
on the head: straw hat, cowboy hat, cap, beanie, helmet, crown, hood ...; or -
clothes: the two to four largest pieces with their colour, upper body first, with ; between them, in plain words such as \
jumper, cardigan, shirt, jacket, vest, suit, dress, robe, uniform, armour, overalls, apron, trousers, skirt, shorts, \
cloak, tie, swimsuit
who, one to three of: {who}; costume for somebody dressed up as a monster, an animal or a fairy tale; creature for \
whoever is no human being, part for a loose piece such as a wing
time: modern, 1940s, western, medieval, viking, ancient, egyptian, pirate, samurai or future
Example: 4 | old | woman | grey | bun, glasses | - | purple cardigan; brown skirt | civilian | modern"""

WHO = ("civilian, kid, businessman, farmer, worker, mechanic, police officer, guard, soldier, special forces, medic, doctor, nurse, scientist, cook, waitress, bartender, dealer, "
       "merchant, athlete, musician, gangster, hunter, pilot, spy, firefighter, prisoner, patient, king, queen, knight, warrior, archer, wizard, priest, peasant, viking, samurai, "
       "ninja, pirate, cowboy, blacksmith, dancer, diver, racer, clown")


def messages(rows: list[Row], pictures: list[dict], *, people: bool = False, first: int = 1) -> list[dict]:
    text = ASK_PEOPLE.format(who=WHO) if people else ASK_THINGS
    return [{"role": "system", "content": "You look at pictures and describe them exactly, in short lines."},
            {"role": "user", "content": [{"type": "text", "text": f"{text}\n\nThe numbers go from {first} to {first + len(rows) - 1}."}, *pictures]}]


def parse(text: str, rows: list[Row], *, people: bool = False, first: int = 1) -> dict[str, object]:
    """{key: what goes on the sheet}, the pictures numbered from ``first``. Raises ValueError when fewer than half of the lines can be read."""
    out: dict[str, object] = {}
    for line in text.splitlines():
        parts = [part.strip() for part in line.strip().strip("`*").split("|")]
        number = int(parts[0].rstrip(".")) - first if parts[0].rstrip(".").isdigit() else -1
        if not 0 <= number < len(rows):
            continue
        row = rows[number]
        if people and len(parts) == 9:
            line = " | ".join(part.lower() for part in parts[1:])
            if cast_seen.read_person(line):
                out[row.key] = line
        elif not people and len(parts) == 3 and parts[1]:
            right = re.match(r"\W*yes\b", parts[2], re.I)
            out[row.key] = {"is": parts[1][:90].lower(), "yes" if right else "no": [row.asked]}
    if len(out) < len(rows) / 2:
        raise ValueError(f"only {len(out)} of {len(rows)} pictures were described")
    return out


def learn(found: dict[str, object], *, people: bool = False) -> None:
    """Keep it; what was known about a thing before stays."""
    if not people:
        old = cast_seen.sheet()["things"]
        found = {key: {**(old.get(key) or {}), **row, **{answer: sorted({*((old.get(key) or {}).get(answer) or []), *(row.get(answer) or [])})
                                                        for answer in ("yes", "no") if answer in row or answer in (old.get(key) or {})}} for key, row in found.items()}
    cast_seen.learn("people" if people else "things", found)


def strangers() -> list[Row]:
    """People on the shelf nobody has looked at, after a new pack."""
    catalogue = cast_finder._catalogue()
    known = cast_seen.sheet()["people"]
    found = {}
    for pack in sorted(catalogue._archives):
        catalogue.named(pack, "")
        for models in catalogue._words[pack].values():
            for model in models:
                if model.kind == "character" and cast_seen.key(model.pack, model.stem) not in known:
                    found[model.pack, model.stem] = Row(cast_seen.key(model.pack, model.stem), model.pack_id, model.member)
    return [found[key] for key in sorted(found)]


def strange_hair() -> list[str]:
    """Hair that is sold beside somebody and that nobody has looked at."""
    known = cast_seen.sheet()["hair"]
    names = {cast_seen.key(pack, _stem(member)) for pack, archives in cast_finder._catalogue()._archives.items() for archive in archives for member in cast_hair.members(archive)}
    return sorted(names - set(known))


if __name__ == "__main__":
    rows, hair = strangers(), strange_hair()
    print(f"{len(rows)} people nobody has looked at" + "".join(f"\n  {row.key}" for row in rows[:200]))
    print(f"{len(hair)} pieces of hair nobody has looked at" + "".join(f"\n  {name}" for name in hair[:200]))
