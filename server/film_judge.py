"""Cinti DEX - DEX looks at its films before anybody else does.

First what can be measured in the pictures themselves (``measured``, ``faults``): is it much darker than the game, black, empty, does
it stand still, is nobody of the game to be seen, does it show where the built world ends? By that a second flight is taken at once.
Then one look by an AI that sees, at a sheet of the fly-through and one of the trailer (``messages``, ``read``): does this show the
game from its best side, and what should be different? After one more try with that advice it says which of the two is better
(``better_messages``, ``read_better``). Nothing here knows a game: everything is compared with how the game itself looks when it is played.
"""

from __future__ import annotations

import re
from pathlib import Path
from statistics import median
from typing import Any, Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import build_agents as agents
import film_people
import film_scenes

PICTURES = 9                    # of every film are looked at
COLUMNS, WIDE, HIGH = 3, 340, 191
BLACK, DARK_CELL = 0.035, 0.12  # brightness of a piece of the picture
BLANK = 0.93                    # when so much of a picture is without any detail it shows a wall, a roof or the bare sky
LETTERS = {"flythrough": "F", "trailer": "T"}


def measured(take: Path | str, many: int = PICTURES) -> dict[str, float]:
    """How a filmed piece looks, whoever is in it. The picture is cut into 32 times 18 cells; the numbers are parts of them."""
    pictures = sorted(Path(take).glob("frame-*.png"))
    rows, before, moved = [], None, []
    for number in range(min(many, len(pictures))):
        with Image.open(pictures[int((number + 0.5) * len(pictures) / min(many, len(pictures)))]) as picture:
            grey = np.asarray(picture.convert("L").resize((320, 180), Image.Resampling.BOX), np.float32) / 255
        cells = grey.reshape(18, 10, 32, 10).swapaxes(1, 2).reshape(18 * 32, 100)
        mean, rough = cells.mean(1), cells.std(1)
        rows.append((float(grey.mean()), float((mean < BLACK).mean()), float((mean < DARK_CELL).mean()), float((rough < 0.02).mean())))
        moved += [] if before is None else [float(np.abs(grey - before).mean())]
        before = grey
    if not rows:
        return {}
    light, black, dark, plain = (sum(part) / len(rows) for part in zip(*rows))
    return {"light": round(light, 4), "black": round(black, 3), "dark": round(dark, 3), "plain": round(plain, 3),
            "blank": round(sum(row[3] >= BLANK for row in rows) / len(rows), 3), "moves": round(max(moved, default=1.0), 5)}


def usual(rows: Iterable[dict]) -> dict[str, float]:
    """How the game itself looks: the middle of what was measured in its own scenes."""
    rows = [row for row in rows if row]
    return {key: median(row[key] for row in rows) for key in rows[0]} if rows else {}


def seen(looks: Iterable[dict]) -> float:
    """In how much of the time somebody or something of the game is large enough to be seen."""
    sizes = [max((film_scenes._number(row[2]) for row in (look.get("seen") or {}).values() if len(row) > 2), default=0.0) for look in looks]
    return sum(size >= film_scenes.SMALL for size in sizes) / len(sizes) if sizes else 1.0


def faults(flight: dict, own: dict, near: float = 1.0, own_near: float = 1.0, views: Iterable[dict] = (), own_bare: float = 0.0,
           own_folk: int = 0) -> list[str]:
    """What is wrong with a flight, in words, as far as it can be measured. ``own``: how the game looks when it is played. ``near`` and
    ``own_near``: ``seen`` of both. ``views``: what film.json says about the places a near flight was filmed from, and
    ``own_folk``: how many people the game's own picture showed as it began."""
    if not flight:
        return []
    wrong, views = [], list(views)
    always = bool(views) and all(view.get("folk") for view in views)       # somebody of the game is in every piece of it
    if own:
        if flight["light"] < 0.55 * own["light"] and flight["dark"] > own["dark"] + 0.2:
            wrong.append("it is much darker than the game itself")
        # Where the game itself is mostly black, space or a table at night, what is left of its light counts: the ship is not there.
        if flight["black"] > own["black"] + 0.25 or not always and 1 - flight["black"] < 0.4 * (1 - own["black"]):
            wrong.append("much of the picture is black")
        if flight["plain"] > max(0.75, own["plain"] + 0.25):
            wrong.append("most of the picture is empty")
        elif flight.get("blank", 0) > own.get("blank", 0) + 0.2:
            wrong.append("for a while nothing at all is to be seen")
        if flight["moves"] < 0.0015 and own["moves"] > 0.003:
            wrong.append("nothing moves in it")
    elif flight["black"] > 0.6:
        wrong.append("much of the picture is black")
    if near < 0.34 and own_near > 0.67:
        wrong.append("nobody and nothing of the game is near enough to be seen")
    if own_folk and any("folk" in view for view in views) and not any(view.get("folk") for view in views):
        wrong.append("the people of the game are not in it")
    bare = [film_scenes._number(view.get("bare")) for view in views]
    if bare and sum(bare) / len(bare) > own_bare + 0.25:
        wrong.append("it shows where the built world ends")
    return wrong


def named(text: Any, roles: Iterable[str]) -> list[str]:
    """Those of the things of the game that this text names, in its order: what the plan says the flight goes past."""
    words = re.findall(r"[^\W\d_]+", str(text or "").lower())
    places = {}
    for role in roles:
        parts = [part for part in re.findall(r"[^\W\d_]+", role.lower()) if len(part) > 2]
        spots = [next((number for number, word in enumerate(words) if word.rstrip("s") == part.rstrip("s")), None) for part in parts]
        if parts and None not in spots:
            places[role] = max(spots)
    return sorted(places, key=lambda role: (places[role], role))[:8]


# -- the look of an AI ----------------------------------------------------------


def sheet(pictures: list[Path], out: Path, letter: str) -> Path:
    """The pictures of one film in their order, each with its name: F1, F2, ..."""
    rows = -(-len(pictures) // COLUMNS)
    whole = Image.new("RGB", (COLUMNS * WIDE, rows * (HIGH + 22)), (18, 18, 18))
    pen, font = ImageDraw.Draw(whole), ImageFont.load_default(18)
    for number, path in enumerate(pictures):
        x, y = number % COLUMNS * WIDE, number // COLUMNS * (HIGH + 22)
        pen.text((x + 6, y), f"{letter}{number + 1}", fill=(255, 220, 90), font=font)
        with Image.open(path) as picture:
            whole.paste(picture.convert("RGB").resize((WIDE - 4, HIGH), Image.Resampling.LANCZOS), (x, y + 22))
    whole.save(out, quality=88)
    return out


_WHEN = f"""\
"good" is false only when a stranger would think that the game is empty or broken, or would not understand what it is:
- the place is filmed from outside or from so far away that hardly anything of it is to be seen;
- most of the picture is empty ground, bare sky or black, while the game itself has more to show;
- the end or the back of the built world is to be seen, or the camera is inside of something;
- nobody and nothing of what THE PLAN names is to be seen;
- hardly anything is different from the first picture to the last;
{film_people.WRONG}
No reasons: a small fault of a model that is no person and no animal, {film_people.NO_REASON}, a dark mood that belongs to this game, a picture that is blurred or darkened behind words, a \
picture that is black for a moment between two scenes, the name of the game at the end."""

LOOK = f"""\
You look at the films of a new game before its owner sees them. They were filmed in the real game. Every sheet shows pictures of one \
film in their order: F1, F2, ... are the fly-through, a quiet view of the world without words; T1, T2, ... are the trailer.

For each film: does it show this game from its best side?
{_WHEN}

YOUR REPLY
Exactly one JSON object and nothing around it, with only the films you were shown:
{{"flythrough": {{"good": true, "wrong": "", "bad": [], "show": [], "people": []}}, "trailer": {{"good": true, "wrong": "", "bad": [], "people": []}}}}
- "wrong": one short sentence, only when it is not good.
- "bad": the numbers of the pictures that should not be in the film. [2, 3] means F2 and F3.
- "show": what the next flight should go to instead: up to 5 names, copied from WHO AND WHAT IS THERE, the best first.
{film_people.REPLY}"""

BETTER = f"""\
You looked at the films of a new game before its owner sees them, and you were not content. They were made once more. Every sheet \
shows pictures of one film in their order, and its title says which version it is: A is the first one, B is the new one. F1, F2, ... \
are the fly-through, T1, T2, ... are the trailer.

For each film: which version shows this game better, and is that one good?
{_WHEN}

YOUR REPLY
Exactly one JSON object and nothing around it, with only the films you were shown:
{{"flythrough": {{"better": "B", "good": true, "wrong": "", "people": []}}, "trailer": {{"better": "A", "good": true, "wrong": "", "people": []}}}}
- "wrong": one short sentence, only when the better one is not good either.
{film_people.REPLY.replace(', and the picture belongs into "bad" too', '')} Only of the better version."""


def _plan(template: dict, there: Iterable[str]) -> str:
    idea, trailer = (template.get(key) if isinstance(template.get(key), dict) else {} for key in ("idea", "trailer"))
    look = template.get("look") if isinstance(template.get("look"), dict) else {}
    return "\n\n".join(line for line in (
        f"THE PLAN\n{idea.get('name')}: {idea.get('one_line')}\n{str(idea.get('pitch') or '')[:900]}",
        f"HOW IT SHOULD LOOK\n{str(look.get('style') or '')[:300]} {str(look.get('mood') or '')[:200]}".rstrip(),
        f"THE WISH FOR THE FLY-THROUGH\n{str(trailer['flythrough'])[:900]}" if trailer.get("flythrough") else "",
        "WHO AND WHAT IS THERE\n" + (", ".join(list(there)[:60]) or "nobody knows")) if line)


def _asked(system: str, text: str, sheets: list[tuple[str, dict]]) -> list[dict]:
    content: list[dict] = [{"type": "text", "text": text}]
    for title, picture in sheets:
        content += [{"type": "text", "text": title}, picture]
    return [{"role": "system", "content": system}, {"role": "user", "content": content}]


def messages(template: dict, there: Iterable[str], sheets: list[tuple[str, dict]]) -> list[dict]:
    return _asked(LOOK, _plan(template, there) + "\n\nLook at the sheets and answer with the one JSON object.", sheets)


def better_messages(template: dict, there: Iterable[str], sheets: list[tuple[str, dict]]) -> list[dict]:
    return _asked(BETTER, _plan(template, there) + "\n\nCompare the versions and answer with the one JSON object.", sheets)


def _films(text: str, shown: Iterable[str]) -> dict[str, dict]:
    value = agents.json_object(text)
    out = {name: value[name] for name in shown if isinstance(value.get(name), dict) and isinstance(value[name].get("good"), bool)}
    if set(out) != set(shown):
        raise ValueError('every film that was shown needs "good": true or false')
    return out


def read(text: str, shown: dict[str, int], there: Iterable[str]) -> dict[str, dict]:
    """{"flythrough": {"good", "wrong", "bad": [0, 3], "show": [role]}, ...}. ``shown``: how many pictures of every film were sent."""
    known, out = {role.lower(): role for role in there}, {}
    # "bad" and "people" count the pictures from 1, as they stand on the sheet.
    for name, item in _films(text, shown).items():
        numbers = [int(found[0]) - 1 for one in item.get("bad") or [] if (found := re.search(r"\d+", str(one)))] \
            if isinstance(item.get("bad"), list) else []
        show = [known[str(one).lower()] for one in item.get("show") or [] if str(one).lower() in known] if isinstance(item.get("show"), list) else []
        out[name] = film_people.merged({"good": item["good"], "wrong": str(item.get("wrong") or "")[:300],
                                        "bad": sorted({number for number in numbers if 0 <= number < shown[name]}), "show": show[:5]},
                                       film_people.read(item.get("people"), shown[name]))
    return out


def read_better(text: str, shown: Iterable[str]) -> dict[str, dict]:
    return {name: film_people.merged({"second": str(item.get("better") or "").strip().upper() == "B", "good": item["good"], "wrong": str(item.get("wrong") or "")[:300]},
                                     film_people.read(item.get("people"), PICTURES))
            for name, item in _films(text, list(shown)).items()}
