"""What the models on the shelf really look like: looked at once, kept for every later game.

A file name such as "Father_02" says nothing of a beard, "Old_Male_01" nothing of a red jacket. The sheet
`cast_seen.json` that comes with DEX says it for all people of the packs and for the hair that is sold beside them (`cast_hair`); what is looked at later
(`cast_look`) goes into a file beside the database, so no game pays for the same look twice.

One line for a person, eight parts: "old | woman | grey | bun, glasses | - | purple cardigan; brown skirt | civilian | modern".
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from functools import lru_cache
from pathlib import Path

import cast_wish
import database
from cast_wish import Person

_log = logging.getLogger("dex.cast_seen")
SHIPPED = Path(__file__).with_name("cast_seen.json")
_lock = threading.Lock()
PARTS = ("people", "hair", "hats", "things", "shapes")
_CLEAN = {"-", "", "none", "nothing", "no", "?", "unknown"}


def learned_path() -> Path:
    """Where this DEX keeps what it looked at itself."""
    return Path(database.DB_PATH).with_name("cast_seen.json")


def _read(path: Path) -> dict:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        return {part: {str(name): row for name, row in (found.get(part) or {}).items()} for part in PARTS}
    except (OSError, ValueError, AttributeError):
        return {part: {} for part in PARTS}


@lru_cache(maxsize=4)
def _sheet(shipped: str, _stamp: tuple, learned: str, _changed: tuple) -> dict:
    both = [_read(Path(shipped)), _read(Path(learned))]
    return {part: {**both[0][part], **both[1][part]} for part in PARTS}


def _stamp(path: Path) -> tuple[int, int]:
    """When it was written and how long it is: two writes in one moment have the same time."""
    try:
        return path.stat().st_mtime_ns, path.stat().st_size
    except OSError:
        return 0, 0


_last: list = [0.0, None, ""]


def sheet() -> dict:
    """All that is known. The files are asked at most once a second whether they changed: a search reads this ten thousand times."""
    learned, now = str(learned_path()), time.monotonic()
    if _last[1] is None or now - _last[0] > 1.0 or _last[2] != learned:
        _last[:] = [now, _sheet(str(SHIPPED), _stamp(SHIPPED), learned, _stamp(Path(learned))), learned]
    return _last[1]


def key(pack: str, stem: str) -> str:
    return f"{pack}|{stem}"


def _several(text: str) -> list[str]:
    return [part.strip() for part in text.replace(";", ",").split(",") if part.strip().lower() not in _CLEAN]


@lru_cache(maxsize=4096)
def read_person(line: str) -> Person | None:
    parts = [part.strip() for part in line.split("|")]
    if len(parts) != 8:
        return None
    age, sex, hair, marks, head, wears, calling, time = parts
    return Person(age=age if age in cast_wish.AGES else "", woman={"woman": True, "man": False}.get(sex), hair="" if hair in _CLEAN else hair,
                  marks=frozenset(_several(marks)), head="" if head in _CLEAN else head,
                  wears=tuple((family, colour) for piece in _several(wears) for family, colour in [_garment(piece)]),
                  calling=tuple(_several(calling)), time="" if time in _CLEAN else time)


def _garment(piece: str) -> tuple[str, str]:
    """"dark green jumper" -> ("jumper", "green")."""
    found = cast_wish._wears(piece)
    return found[0] if found else (piece.split()[-1], next(iter(cast_wish.colours_in(piece)), ""))


def person(pack: str, stem: str) -> Person | None:
    """How somebody of the shelf looks; None when nobody has looked yet."""
    line = sheet()["people"].get(key(pack, stem))
    return read_person(line) if isinstance(line, str) else None


def thing(pack: str, stem: str) -> dict | None:
    """What a thing of the shelf is: {"is": "round wooden table", "yes": ["table"], "no": ["desk"]}; None when nobody has looked yet."""
    row = sheet()["things"].get(key(pack, stem))
    return row if isinstance(row, dict) else {"is": row} if isinstance(row, str) else None


def learn(part: str, rows: dict[str, object]) -> None:
    """Keep what was seen, for every later game. A shelf that cannot be written costs a second look, nothing else."""
    if not rows:
        return
    path = learned_path()
    with _lock:
        known = _read(path)
        known[part].update(rows)
        try:
            fresh = path.with_name(f"{path.name}.{os.getpid()}.new")
            fresh.write_text(json.dumps(known, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
            os.replace(fresh, path)
            _last[1] = None
        except OSError:
            _log.warning("what was seen could not be kept", exc_info=True)
