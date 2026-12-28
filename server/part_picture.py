"""The picture the owner gets when a part of his game is written: what this part made, and not the first moment of the game once more.

The plan names in one line what to look at (build_agents, "show"), or DEX finds it in the words of the part:

    map: Old Harbour                        a page: rules
    action: swap the joker                  state: the round is lost

and, behind a "|", what is seen then. That sentence was written before the part was, so it is only said when the running game itself bears
it out (a state); under everything else stand the game's own words for what was done, or the name of the place. The packed game is started with its test door, the test player (round_player.py) goes there within
half a minute, takes some pictures on the way, and the best one comes back with words that are true for it.

    want = wanted(job, ...); part_guide.take(exe, engine, want, folder) -> {"path", "says", "reached"} or None: then the start has to do

Reading the plan and choosing the picture is here, the way through the running game in part_guide.py.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

KINDS = ("map", "page", "action", "state")
STAMP = 160                 # no wider than that is no picture of a game: its window was put away
BARE = 0.995                # so much of a picture in one and the same grey: not even a ball or a word is on it


def read(line: str) -> dict:
    """{"kind", "names": [...], "says"} of the line in the plan; {} when it says nothing."""
    found = re.match(rf"\s*({'|'.join(KINDS)})s?\s*[:=]\s*([^|]+?)\s*(?:\|\s*(.+?)\s*)?$", str(line or ""), re.I | re.S)
    if not found:
        return {}
    names = [name.strip(" .\"'") for name in re.split(r"\s*(?:;|,|\bthen\b)\s*", found[2])] if found[1].lower() == "action" else [found[2].strip(" .\"'")]
    return {"kind": found[1].lower(), "names": [name for name in names if name][:4], "says": " ".join((found[3] or "").split())}


def wanted(job: dict, maps: Iterable[str] = (), new_map: str | None = None) -> dict:
    """What to look at for this part: as the plan says it, else its new map, else what its own words speak of."""
    said = read(job.get("show") or "")
    if said and (said["kind"] != "map" or any(name.lower() == said["names"][0].lower() for name in maps)):
        return said
    if new_map:
        return {"kind": "map", "names": [new_map], "says": ""}
    text = " ".join(map(str, [job.get("title"), *(job.get("covers") or []), job.get("plain"), *(job.get("done_when") or [])]))
    return {"kind": "words", "names": [str(job.get("title") or "")], "says": "", "text": text}


def best(shots: list[dict], want: dict, unlike: Iterable[Path] = (), *, sure: bool = True) -> dict | None:
    """The picture that shows most of it: not empty, and not the same as one the owner has seen."""
    seen = [small for small in map(_small, unlike) if small]
    good = [(shot, small) for shot in shots if (small := _small(Path(shot["path"]))) and not _empty(small)]
    if not good:
        return None

    def new(small: list[int]) -> float:
        return min((sum(abs(one - other) for one, other in zip(small, old)) / len(small) for old in seen), default=255.0)
    shot, _picture = max(good, key=lambda pair: (new(pair[1]) >= 1.5, pair[0]["score"], pair[0]["at"]))
    reached = shot["score"] >= 0.5
    return {"path": shot["path"], "reached": reached, "says": words(shot, want, reached and sure)}


def went_blank(shots: list[dict]) -> dict | None:
    """The game was played and showed only one colour: {"blank", "of", "after", "colour"}. One such picture may be a fade or a page that is
    just coming up, so it is told as "moment"; two after the same action, or nothing else at all, is what a player would see."""
    pictures = [(shot, small) for shot in shots if shot.get("own") and not shot.get("page") and _wide(shot["path"]) > STAMP
                and (small := _small(Path(shot["path"])))]       # the window of the game was put away: that is one black dot
    groups: dict[str, list[tuple[dict, bool]]] = {}
    for shot, small in pictures:
        groups.setdefault(str(shot.get("after") or ""), []).append((shot, _empty(small)))
    others = [share(small) for _shot, small in pictures if not _empty(small)]
    if others and min(others) > 0.6:        # stars in the black, a ball on a plain table: this game always looks like that
        return None
    for after, found in sorted(groups.items(), key=lambda pair: -sum(empty for _shot, empty in pair[1])):
        many = [shot for shot, empty in found if empty]
        # When nothing else was ever to be seen, it may be a game in the dark with something small in it: then it has to be bare.
        if len(many) >= 2 and 2 * len(many) >= len(found) and (others or all(share(small) > BARE for _shot, small in pictures)):
            return {"blank": len(many), "of": len(found), "after": after, "colour": colour(Path(many[-1]["path"])), "path": many[-1]["path"]}
        if many and after and others:
            return {"blank": 1, "of": len(found), "after": after, "colour": colour(Path(many[0]["path"])), "path": many[0]["path"], "moment": True}
    return None


def words(shot: dict, want: dict, reached: bool) -> str:
    """What is seen on it. The sentence of the plan only when the game really was there."""
    if want["says"] and reached and want["kind"] == "state" and shot["score"] >= 1.0:
        return want["says"]
    if shot["score"] >= 0.5:
        if want["kind"] == "map":
            return f"This is {want['names'][0]}."
        if want["kind"] == "page":
            return f'This is the page "{want["names"][0]}".'
        if shot["did"] and len(shot["did"]) < 110:
            return f"For this picture I tried it out: {shot['did'].rstrip('.')}."
    return "This is how the game looks now."


def _small(path: Path) -> list[int] | None:
    try:
        from PIL import Image
        with Image.open(path) as picture:
            return list(picture.convert("L").resize((48, 27)).tobytes())
    except (OSError, ValueError):
        return None


def _wide(path: str) -> int:
    try:
        from PIL import Image
        with Image.open(path) as picture:
            return picture.width
    except (OSError, ValueError, SyntaxError):
        return 0


def blank(path: Path) -> bool:
    """A picture on which nothing is to be seen yet: a page that is still coming up out of the black."""
    small = _small(Path(path))
    return bool(small) and _empty(small)


def share(small: list[int]) -> float:
    """How much of a picture is one and the same grey."""
    return max(map(small.count, set(small))) / len(small)


def _empty(small: list[int]) -> bool:
    """One colour with hardly anything on it: some windows give a white sheet."""
    return share(small) > 0.85


def colour(path: Path) -> str:
    """The colour that fills most of a picture, in a word."""
    try:
        from PIL import Image
        with Image.open(path) as picture:
            tiny = picture.convert("RGB").resize((48, 27))
    except (OSError, ValueError, SyntaxError):
        return "one colour"
    _many, (red, green, blue) = max(tiny.getcolors(48 * 27))
    high, low = max(red, green, blue), min(red, green, blue)
    if high < 40:
        return "black"
    if high - low < 30:
        return "white" if low > 215 else "grey"
    if red == high:
        return ("dark " if high < 110 else "") + ("yellow" if green > 0.8 * red else "brown" if high < 190 and green > blue else "red")
    return ("dark " if high < 110 else "") + ("green" if green == high else "blue")
