"""The people and animals in the films: is somebody bent, sunk, cut off, in the air or gone from a picture that was to show him?

On 26 December a film was called good twice in which Nell bends below the table for two seconds, nobody is left in the picture, and she
and Pip lie on the table. Nobody had asked for it. Two things look now:

- the AI that looks at the films is asked for it by name (``WRONG``, ``REPLY``) and says which picture and what (``read``). Such a piece
  is taken out or filmed at another moment, like any other picture that should not be in the film (``merged``).
- the bones, where the host counts them in a film too (``counted``). They come from bodies.py, the counts of the play (branch play-seen).
  Without that file, or in a game whose host does not count bodies, there is nothing to read, and only the pictures speak.

What was seen goes to the list for the next repair, with the piece and the second of the film (``faults``): the film can leave a piece out,
the game still has it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

FILE = "people.json"        # beside the pictures of a filmed piece: what the bones said
LEAST_PIECES = 3            # a trailer of fewer pieces is none: then the broken one stays and is only told
NEAR = 1.5                  # the clock of the counts and that of the film differ by so much
FEW = 4                     # so many are told for one film

WRONG = """\
- a person or an animal in it is broken: bent far down or folded over although it should stand or sit upright, sunk into the ground, a \
table or a wall, without its head, arms or legs, hanging in the air, lying on something nobody lies on. Look at every person and animal in \
every picture: one picture like that is enough;
- a piece that was to show people or animals shows nobody, or only a piece of somebody at the edge, because they are bent out of the picture \
or the camera looks past them."""

NO_REASON = """\
somebody who sits, kneels, bends down to pick something up or to tie a shoe, ducks, digs, sleeps, swims, flies or has fallen because the game \
wants it, an animal that lies down, legs under water, anybody whom only the edge of the picture cuts off, and people who are only small \
because they are far away"""

# What can be wrong with somebody, in one word, and how it sounds when the word is missing. Anything else is no fault, whatever stands there.
FAULTS = {
    "bent": r"\b(bends?|bent|bending|folds?|folded|doubled over)\b",
    "sunk": r"\b(sinks?|sunk|sunken|deep in)\b|\b(inside( of)?|into|below|through|under) (the|a) (table|wall|floor|ground|counter|desk|earth|street)\b",
    "cut": r"\bheadless\b|\b(without|no|missing) (his |her |its |their |a |the )?(head|arms?|legs?|body|feet|hands?)\b",
    "air": r"\b(hangs?|hanging|floats?|floating|hovers?|hovering)\b|\bin the air\b",
    "lying": r"\blie?s?(ing)? (flat )?(on|across) (the|a|his|her) (table|counter|desk|bar|shelf|stove|roof|car|cards)\b|\blying (on|across) (the|a) (table|counter|desk|bar|shelf|stove|roof|car|cards)\b",
    "gone": r"\b(nobody|no one|gone|vanish\w*|disappear\w*|out of the picture|empty)\b",
}
_BY_THE_EDGE = re.compile(r"\b(cut|cropped)\b[^.]{0,20}\b(by|at) the ((edge|border|side) of the )?(picture|frame|image|screen|shot)\b", re.I)


def fault_of(what: str, word: str = "") -> str:
    """Which of the faults that is, "" when it is none. Whom the edge of the picture cuts off is whole: the camera stands badly, not he."""
    word = word.strip().lower()
    found = (word if word in FAULTS else "") if word else next((name for name, form in FAULTS.items() if re.search(form, what, re.I)), "")
    return "" if found in ("cut", "gone") and _BY_THE_EDGE.search(what) else found

REPLY = """\
- "people": every broken person or animal, and every piece from which they are gone: {"picture": 5, "fault": "bent", "what": "Nell bends down \
below the table"}. "fault" is one of bent, sunk, cut (a part of the body is missing), air, lying, gone; what is none of these does not belong here, and \
neither does anybody who is as he should be. One short plain sentence for each, with the name from THE PLAN when you know it. Such a film is not good, and the picture \
belongs into "bad" too."""


def read(value: Any, many: int) -> list[dict]:
    """[{"picture": from 0, "what": "Nell bends down below the table"}]; whatever else an AI puts there is left out, praise and harmless things too."""
    out: dict[int, dict] = {}
    for item in value if isinstance(value, list) else []:
        found = re.search(r"\d+", str(item.get("picture"))) if isinstance(item, dict) else None
        what = " ".join(str(item.get("what") or "").split())[:200] if found else ""
        fault = fault_of(what, str(item.get("fault") or "")) if what else ""
        if fault and 0 < int(found[0]) <= many:
            out.setdefault(int(found[0]) - 1, {"picture": int(found[0]) - 1, "what": what, "fault": fault})
    return [out[number] for number in sorted(out)]


def merged(film: dict, people: list[dict]) -> dict:
    """What was said about one film, with the people in it: their pictures are bad ones, and the film is not good. When the AI calls the film good
    all the same, it is made once more without them, and the list has it only as a small thing (``doubt``)."""
    if not people:
        return film
    if film.get("good"):
        people = [{**row, "doubt": True} for row in people]
    return {**film, "good": False, "wrong": film.get("wrong") or people[0]["what"], "bad": sorted({*(film.get("bad") or []), *(row["picture"] for row in people)}),
            "people": people}


# ---------------------------------------------------------------------------
# What the bones say
# ---------------------------------------------------------------------------

def counted(census: Any, start: float, seconds: float) -> list[str]:
    """Who was bent, sunk or in the air in this piece of a film, by the counts of the host: one plain sentence for each."""
    try:
        import bodies
    except ImportError:
        return []           # this DEX does not read bones yet
    out = []
    for row in bodies.wrong(census if isinstance(census, dict) else {}):
        since = float(row.get("clock") or 0.0)          # when it was at its worst; it lasted for some seconds around that
        if start - NEAR <= since <= start + seconds + NEAR:
            out.append(bodies.short(row))
    return out


def note(take: Path, census: Any, start: float, seconds: float) -> None:
    """Beside the pictures of a piece, for whoever makes a scene of it."""
    if found := counted(census, start, seconds):
        (take / FILE).write_text(json.dumps(found), encoding="utf-8")


def of(take: Path) -> list[str]:
    try:
        found = json.loads((Path(take) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [str(line) for line in found] if isinstance(found, list) else []


def without_broken(scenes: list[dict]) -> list[dict]:
    """The filmed pieces without those in which the bones are wrong, as long as enough are left for a trailer."""
    whole = [scene for scene in scenes if not scene.get("people")]
    return whole if sum(scene.get("view") != "fly" and not scene.get("ending") for scene in whole) >= LEAST_PIECES else scenes


# ---------------------------------------------------------------------------
# For the next repair
# ---------------------------------------------------------------------------

def _at(second: float) -> str:
    return f"{int(second) // 60}:{int(second) % 60:02d}"


def _piece(film: dict, number: int, scenes: Iterable[dict]) -> str:
    """Which piece of the play that picture shows, for whoever has to find it in the game."""
    sources = film.get("sources") or []
    scene = next((scene for scene in scenes if number < len(sources) and str(scene.get("clip")) == str(sources[number])), None)
    if scene is None:
        return ""
    place = f" on {scene['map']}" if scene.get("map") else ""
    return f" That piece was filmed{place} from second {float(scene.get('from') or 0):.0f} of the round on."


def _and(words: list[str]) -> str:
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def _fault(rows: list[dict]) -> dict:
    """One fault for the list, with every place where it was seen. ``rows``: {"line", "film", "at", "fix", "fault", "doubt", "map"}, the first one is told."""
    first, more = rows[0], {}
    for row in rows[1:]:
        if row["film"]:
            more.setdefault(row["film"], []).append(row["at"])
    line = first["line"].strip().rstrip(".")
    where = f"In the {first['film']}{', at ' + first['at'] if first['at'] else ''}: " if first["film"] else ""
    also = [f"in the {film}" + (f" at {_and(at)}" if (at := list(dict.fromkeys(filter(None, times)))) else "") for film, times in more.items()]
    return {"what": f"{where}{line[:1].upper()}{line[1:]}." + (f" The same was seen {_and(also)}." if also else ""),
            "bad": 1 if all(row.get("doubt") for row in rows) else 2, "kind": f"film people: {first['fault'] or re.sub(r'[^a-z]+', ' ', line.lower()).strip()[:60]}", "craft": "movement",
            "fix": " ".join(row["fix"] for row in rows) + " Everybody who is to be seen stands, sits or walks as he should at every moment, also when nobody "
                   "presses anything: with the feet on what he stands on, the body outside of tables and walls, upright unless the act asks for something low, "
                   "and in the picture when it is about him.", "by": [["the film", first.get("map") or ""]]}


def faults(said: dict[str, dict], films: dict[str, dict], scenes: list[dict]) -> list[dict]:
    """The broken people of both films as work for the next repair: who, in which film, at which second, and from which piece of the play. An AI says
    the same thing in other words each time, so somebody who is bent down is one fault, however often he was seen."""
    rows: dict[str, list[dict]] = {}
    for scene in scenes:
        for line in scene.get("people") or []:
            place = f" on {scene['map']}" if scene.get("map") else ""
            fix = f"Counted from the bones while the game was filmed, {_at(float(scene.get('from') or 0))} into the round{place}: {line.strip().rstrip('.')}."
            fault = fault_of(line)
            rows.setdefault(fault or line, []).append({"line": line, "film": "", "at": "", "fix": fix, "fault": fault, "map": str(scene.get("map") or "")})
    for name, item in said.items():
        film, title = films.get(name) or {}, "fly-through" if name == "flythrough" else "trailer"
        for row in (item.get("people") or [])[:FEW]:
            looked = film.get("looked") or []
            at = _at(looked[row["picture"]]) if row["picture"] < len(looked) else ""
            fault = row.get("fault") or fault_of(row["what"])
            rows.setdefault(fault or row["what"], []).append({
                "line": row["what"], "film": title, "at": at, "fault": fault, "doubt": row.get("doubt"),
                "fix": f"Seen in the {title}{' at ' + at if at else ''}: {row['what'].rstrip('.')}." + _piece(film, row["picture"], scenes)})
    return [_fault(each) for each in rows.values()]


def noted(problems: list[dict], new: list[dict]) -> list[dict]:
    """The list of the last test with them, each once: one that stood there from an earlier film goes."""
    return [*(item for item in problems if not str(item.get("kind") or "").startswith("film people")), *new]
