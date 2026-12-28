"""A game at a table proves its own rules: the finished program plays hundreds of quick rounds without a window, and DEX reads what came out.

A card game once had rounds with no end after seven and a half minutes, and only a person who played it would have known. A game that
takes the package "table" from the shelf can say it in seconds: DEX_TABLE_PROOF=1000 game.exe writes one line `DEX_TABLE_PROOF {json}`
and ends (packages/table, proof.rs). A game without the package is not asked, and nothing is said about it.

    takes_it(folder, code)      -> whether this game plays at the table of the shelf
    run(exe, folder, port)      -> {"ran", "why", "report"}; the report is that of the program
    minutes(template)           -> how long a round should take, as the talk has settled it; 0 when nobody said
    faults(result, template)    -> what a player would curse, as work for the writer: no end, far too long, a strong opponent that is not stronger
"""

from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

import hud_wishes

WHERE = ["rules proof", ""]
ROUNDS, SECONDS = 1000, 240
FEW_ROUNDS, FEW_SECONDS = 40, 90        # once more, when so many did not come to an end in time
FAR_TOO_LONG = 4.0                      # times what the talk said
STRONGER = 0.55                         # below that the strong one wins no more often than the weak one
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_LINE = re.compile(r"^DEX_TABLE_PROOF (\{.*\})\s*$", re.M)
# Which of the program's own sentences belong to the three numbers DEX looks at itself.
_SAID = {"end": re.compile(r"\bno end\b", re.I), "long": re.compile(r"\bA round can take\b", re.I), "strength": re.compile(r"\bstrong opponent\b", re.I)}


def takes_it(folder: Path, code: dict[str, str]) -> bool:
    return (folder / "systems" / "table").is_dir() and any(re.search(r"\bplay_at_table\s*!", text) for text in code.values())


def only_luck(code: dict[str, str]) -> bool:
    """The writer says that nobody can play this game well: `duels: 0` in its test (USE.md)."""
    return any(re.search(r"\bduels\s*:\s*0\b", text) for text in code.values())


def _once(exe: Path, rounds: int, seconds: float, port: int, stop: Callable[[], bool]) -> tuple[int | None, str]:
    import jev

    env = jev.child_env({"DEX_TABLE_PROOF": str(rounds), "DEX_BRIDGE_PORT": str(port), "RUST_BACKTRACE": "0"})      # the port: no sound, no trace in what a player keeps
    log = exe.parent / "table-proof.log"
    with log.open("w", encoding="utf-8", errors="replace") as out:
        child = subprocess.Popen([str(exe)], cwd=str(exe.parent), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env, creationflags=_NO_WINDOW)
        until, code = time.monotonic() + seconds, None
        try:
            while code is None and time.monotonic() < until and not stop():
                try:
                    code = child.wait(timeout=0.25)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=30)
    said = log.read_text(encoding="utf-8", errors="replace")
    log.unlink(missing_ok=True)         # nothing of ours stays beside the program of a player
    return code, said


def read(said: str) -> dict | None:
    """The line of the program, None when there is none that can be read."""
    for line in reversed(_LINE.findall(said)):
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get("rounds"), int):
            return value
    return None


def run(exe: Path, port: int, *, stop: Callable[[], bool] = lambda: False, luck: bool = False) -> dict:
    """{"ran", "why", "report", "fell_over", "slow", "luck", "seconds"}. "ran" is False when nobody can say anything; that is no fault of the writer."""
    out: dict[str, Any] = {"ran": True, "why": "", "report": None, "fell_over": "", "slow": False, "luck": luck, "seconds": 0.0}
    began = time.monotonic()
    try:
        code, said = _once(exe, ROUNDS, SECONDS, port, stop)
        if code is None and not stop():
            code, said = _once(exe, FEW_ROUNDS, FEW_SECONDS, port, stop)
            out["slow"] = code is None
    except OSError as exc:
        return {**out, "ran": False, "why": f"the program could not be started: {exc}"}
    out["seconds"] = round(time.monotonic() - began, 1)
    out["report"] = read(said)
    if stop():
        return {**out, "ran": False, "why": "the build was stopped"}
    if out["report"] or out["slow"]:
        return out
    if fell := re.search(r"panicked at (.+?)(?=\nnote:|\Z)", said, re.S):
        return {**out, "fell_over": " ".join(fell[1].split())[:500]}
    return {**out, "ran": False, "why": f"the program ended with {code} and said nothing about its rules"}


# ---------------------------------------------------------------------------
# How long a round should take
# ---------------------------------------------------------------------------

_MORE = {"fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "sixty": 60, "ninety": 90, "fünfzehn": 15, "zwanzig": 20, "dreißig": 30, "vierzig": 40, "sechzig": 60, "neunzig": 90}
_NUMBER = r"(\d{1,3}|half an|an? quarter of an|einer? halben?|einer? viertel|" + "|".join(sorted([*hud_wishes.COUNT, *_MORE], key=len, reverse=True)) + r"|an?|eine[rn]?)"
_TAKES = re.compile(rf"\b{_NUMBER}(?:\s*(?:to|bis|-|\u2013|or|oder)\s*{_NUMBER})?[\s-]*(minutes?|min\b|minuten?|hours?|stunden?|viertelstunden?)", re.I)
_LENGTH = re.compile(r"\bhow long\b|\blength\b|\bwie lange?\b|\bdauer\w*\b", re.I)
_A_ROUND = re.compile(r"\b(?:rounds?|games?|whole|match(?:es)?|deals?|partie\w*|runden?|spiel\w*|ganze\w*|evenings?|abend\w*)\b", re.I)


def _worth(word: str | None) -> float:
    word = (word or "").lower().strip()
    if word.startswith("half") or "halbe" in word:
        return 0.5
    if "quarter" in word or "viertel" in word:
        return 0.25
    return 1.0 if word in ("a", "an") or word.startswith("eine") else float(_MORE.get(word) or hud_wishes.number(word))


def _minutes_in(text: str) -> float:
    found = _TAKES.search(text)
    if not found:
        return 0.0
    most = max(_worth(found[1]), _worth(found[2]) if found[2] else 0.0)
    unit = found[3].lower()
    return most * (15.0 if unit.startswith("viertelst") else 60.0 if unit.startswith(("hour", "stunde")) else 1.0)


def minutes(template: dict) -> float:
    """The longest that was meant for a whole round: from the decision about it and from what the template says on how one wins. A deal may be
    shorter than the game it belongs to, and nobody is blamed for the longer of the two."""
    out = [_minutes_in(str(item.get("answer") or "")) for item in (template.get("choices") or {}).get("items") or []
           if isinstance(item, dict) and _LENGTH.search(str(item.get("question") or ""))]
    play, idea = template.get("play") or {}, template.get("idea") or {}
    for text in (play.get("win"), *(play.get("beats") or []), idea.get("pitch"), idea.get("one_line")):
        out += [_minutes_in(line) for line in re.split(r"(?<=[.!?])\s+", str(text or "")) if _A_ROUND.search(line)]
    return max(out, default=0.0)


# ---------------------------------------------------------------------------
# What is wrong with the rules
# ---------------------------------------------------------------------------

def _whole(value: float) -> str:
    return str(max(1, round(value)))


def faults(result: dict | None, template: dict) -> list[dict]:
    """In the shape of every counted fault (build_agents._counted_problems)."""
    if not result or not result.get("ran"):
        return []
    report, out = result.get("report") or {}, []

    def add(kind: str, what: str, fix: str) -> None:
        out.append({"kind": f"rules: {kind}", "bad": 2, "by": [WHERE], "craft": "fun", "what": what, "fix": fix})

    if result.get("fell_over"):
        add("stop", "The rules of the game break down in the middle of a round.",
            f"DEX played quick rounds with the rules alone (DEX_TABLE_PROOF), and they stopped with an error: {result['fell_over']}. Repair `play`, `moves` or `gesture` for that case.")
        return out
    if result.get("slow"):
        add("end", "Quick rounds of the game never come to an end.",
            f"DEX played quick rounds with the rules alone (DEX_TABLE_PROOF), and {FEW_ROUNDS} of them were not over after {FEW_SECONDS} seconds. Either `moves`, `play` or `end` loops for ever, or it does "
            "far too much for one move. Work out once in `play` what `end` and `moves` need, and keep it.")
        return out
    sentences = [str(line) for line in report.get("faults") or []]
    own = {key: " ".join(line for line in sentences if said.search(line)) for key, said in _SAID.items()}
    rounds, endless = int(report.get("rounds") or 0), int(report.get("endless") or 0)
    if endless:
        add("end", f"{'Every' if endless >= rounds else endless} of {rounds} quick rounds never came to an end." if endless < rounds else "A round of this game never comes to an end.",
            own["end"] or "The rules need a limit in `end`: after so many moves whoever stands best has won.")
    elif dance := int(report.get("endless_duels") or 0):        # chance always falls over its own feet, somebody who thinks does not
        add("end", "Between good players a round of this game can go on for ever.",
            own["end"] or f"In {dance} quick rounds between players who think there was no end. Nothing makes them go on: give the rules a limit in `end`.")
    usual, meant = float((report.get("minutes") or [0])[0] or 0), minutes(template)
    if usual and meant and usual > FAR_TOO_LONG * meant and endless < rounds:
        add("long", f"A round takes about {_whole(usual)} minutes, and about {_whole(meant)} were meant.",
            f"In quick rounds with thinking players a round had {(report.get('moves') or [0, 0])[1]} moves, about {_whole(usual)} minutes at the table; the template says {_whole(meant)}. Shorten it by "
            f"the rules, not by the pace: fewer cards or pieces, a shorter way, fewer deals in a round, or an end after so many moves in which whoever stands best wins. Say the new rule in RULES. {own['long']}".strip())
    strong, about = report.get("strong_wins"), float(report.get("give_or_take") or 0)
    if isinstance(strong, (int, float)) and not result.get("luck") and strong + about < STRONGER:
        add("strength", "The strong opponent wins no more often than the weak one, so the choice of strength changes nothing.",
            f"In quick rounds the strong opponent did better in {round(100 * strong)} of 100, give or take {round(100 * about)}. {own['strength']} Write `worth` so that it says after every move how well a seat stands "
            "(what it has got rid of, what it holds, how far it is), and nothing about the move that was made: what somebody likes goes into `fancies`, and a strength of its own beside the table's goes out. `could_be` is for what a seat has noticed. When really nothing but luck decides, say so with `duels: 0` in the test and offer no strengths.")
    rest = [line for line in sentences if not any(said.search(line) for said in _SAID.values())]
    if rest:
        add("mistake", "The rules of the game have a mistake that a player would run into.", "DEX played quick rounds with the rules alone (DEX_TABLE_PROOF) and found this: " + " ".join(rest[:5]))
    return out


def works(result: dict | None, template: dict) -> str:
    """One line for the owner when the rules hold, "" when they do not or nobody knows."""
    if not result or not result.get("ran") or not result.get("report") or faults(result, template):
        return ""
    report = result["report"]
    strong = report.get("strong_wins")
    return (f"{report['rounds']:,} quick rounds were played with its rules, and each one came to an end, usually after about {_whole((report.get('minutes') or [1])[0])} minutes at the table"
            + (f"; the strong opponent does better than the weak one in {round(100 * strong)} of 100" if isinstance(strong, (int, float)) and not result.get("luck") else "") + ".")


def record(result: dict) -> dict:
    """The numbers for the record of the build."""
    report = result.get("report") or {}
    return {**{key: result.get(key) for key in ("ran", "why", "fell_over", "slow", "luck", "seconds")},
            **{key: report.get(key) for key in ("rounds", "endless", "endless_duels", "moves", "minutes", "wins", "draws", "strong_wins", "give_or_take", "faults")}}
