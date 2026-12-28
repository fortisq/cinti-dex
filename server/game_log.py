"""What a game wrote down about itself (journal.rs), for the AI that has to repair it.

    folder(place)       the environment that lets a tested game keep its log there: without it a test writes none
    matters(place)      the lines that matter: which game on which card, mistakes and warnings, the last lines before the end
    bad_end(place)      True when the game had no end of its own: it fell over, or somebody had to stop it

Nothing private stands in a log; the game itself leaves out names and folders.
"""

from __future__ import annotations

import re
from pathlib import Path

FILE = "log.txt"
THE_END, STANDS = "THE END", "The picture stands still"      # as journal.rs says them
CARD = "because the graphics card or its driver gave up"
MISTAKES = 8            # the last ones of them that differ
LAST = 6                # lines before the end
LONGEST = 260


def folder(place: str | Path) -> dict[str, str]:
    return {"DEX_LOG_DIR": str(place)}


def _lines(place: str | Path) -> list[str]:
    try:
        text = (Path(place) / FILE).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [line.strip() for line in text.splitlines() if line.strip()]


def bad_end(place: str | Path) -> bool:
    lines = _lines(place)
    return bool(lines) and THE_END not in lines[-1]


def stood_still(place: str | Path) -> int:
    """How often no new picture came for a while."""
    return sum(STANDS in line for line in _lines(place))


def matters(place: str | Path, most: int = 1800) -> str:
    """"" without a log. The last lines are never left out: they say what happened just before."""
    lines = _lines(place)
    if not lines:
        return ""
    head = [number for number, line in enumerate(lines[:12]) if re.search(r"started \d{4}-|Graphics card: ", line)]
    wrong: dict[str, int] = {}
    for number, line in enumerate(lines):
        if re.search(r" s\s+(MISTAKE|WARNING) |" + re.escape(STANDS), line):
            wrong[re.sub(r"\d+", "", line)] = number
    last = set(range(max(0, len(lines) - LAST), len(lines)))
    chosen = sorted({*head, *sorted(wrong.values())[-MISTAKES:]} - last)
    rows = [lines[number][:LONGEST] for number in chosen] + [lines[number][:LONGEST] for number in sorted(last)]
    while len("\n".join(rows)) > most and len(rows) > LAST:
        rows.pop(min(1, len(rows) - LAST - 1))
    return "\n".join(rows)[-most:]
