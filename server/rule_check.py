"""What a game proves about itself without a picture, in every test of a build: its own tests (game_tests) and, at a table from the
shelf, a thousand quick rounds with its rules (table_proof). autobuild asks once for each version and gets back faults like any other.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterable

import game_tests
import table_proof

KEYS = ("own_tests", "proof")       # what of it is kept with the review of a version


def look(adapter: Any, folder: Path, code: dict[str, str], *, template: dict, state: dict, before: dict, tried: Iterable[str] = (),
         hopeless: list[str] | None = None, exe: str | Path | None = None, port: Callable[[], int] = lambda: 0, stop: Callable[[], bool] = lambda: False,
         log: Callable[[str], None] = lambda _line: None) -> dict:
    """{"own_tests", "proof", "faults", "measured"} for this version. ``before``: the review of the version before, or {"own_tests": ...} of the game as it was.
    ``state``: kept over all rounds of a build; the record of it reads the numbers there. An adapter without these two (another engine) says nothing."""
    out: dict[str, Any] = {"faults": [], "measured": []}
    if hasattr(adapter, "own_tests") and not game_tests.env_off():
        result, found = game_tests.look(adapter, folder, code, state=state, before=before.get("own_tests"), tried=tried, hopeless=hopeless, stop=stop)
        out["own_tests"] = result
        out["faults"] += found
        out["measured"] += [game_tests.WHERE] if result["ran"] else []
        log(f"the game's own tests: {state['rounds'][-1]}")
    if hasattr(adapter, "table_proof") and exe and Path(exe).is_file() and table_proof.takes_it(folder, code) and not stop():
        proof = adapter.table_proof(Path(exe), port(), stop=stop, luck=table_proof.only_luck(code))
        out["proof"] = proof
        out["faults"] += table_proof.faults(proof, template)
        out["measured"] += [table_proof.WHERE] if proof["ran"] else []
        state["proofs"] = [*(state.get("proofs") or []), table_proof.record(proof)][-12:]
        log(f"quick rounds with its rules: {state['proofs'][-1]}")
    return out


def keep(review: dict, proven: dict, before: dict) -> None:
    """Writes it into the review of this version. When nobody could look this time, what the version before had stays known, without counting as proof."""
    for key in KEYS:
        if key in proven:
            review[key] = proven[key]
        elif before.get(key):
            review[key] = {**before[key], "ran": False, "why": "nobody could look at this version"}


def works(state: dict | None, review: dict, template: dict) -> list[str]:
    """What the owner hears of it: at most two plain sentences among what works."""
    return [line for line in (table_proof.works(review.get("proof"), template), game_tests.at_the_end(state, review.get("own_tests"))) if line]
