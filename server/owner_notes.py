"""What the owner hears while DEX builds: what became of his wish, and what is new about his game.

Two kinds of sentences used to bury that. "I couldn't put this on the screen" about a line that the code of the game showed very well
in the end, and notes that no wish was about (which models, whose flags, what to clear up before selling), again with every change.
Here the first is kept for what he will really not see, and a note is said once for each game and again when something about it is
new. The report holds all of it, always.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Callable, Iterable

import flags
import game_credits
import hud_plan

_SELL = "Before you sell this game"


# -- what the screen leaves to the code ---------------------------------------------------

def _stems(text: str) -> set[str]:
    return {word.rstrip("s")[:6] for word in hud_plan.telling(text)}


def the_job_for(jobs: list[dict], wish: str) -> dict:
    """The part of a change that a wish for the screen belongs to: the one that speaks of the same things, and nobody else does."""
    wanted = _stems(wish)
    whole = [_stems(f"{job['title']} {job['plain']} {job['instructions']}") & wanted for job in jobs]
    heads = [_stems(f"{job['title']} {job['plain']}") & wanted for job in jobs]

    def fits(number: int) -> float:
        return sum((4 if word in heads[number] else 1) / sum(word in other for other in whole) for word in whole[number])
    return jobs[max(range(len(jobs)), key=lambda number: (fits(number), number))]       # the later one, when nothing speaks for either


def into_the_job(jobs: list[dict], wish: str, code: Iterable[str], *, made: bool = True) -> str:
    """What only the code of the game can do for the screen is part of a job, or nobody would do it. Returned is the title of that job.
    ``made``: something new was drawn for it. Without that the coder works with what is on the screen, and is not told of a new place."""
    rows = [f"- {str(row).rstrip('. ')}." for row in code]
    if not rows or not jobs:
        return ""
    job = the_job_for(jobs, wish)
    place = "Its place is made. What is left is yours:" if made else "Nothing new was drawn for it. Do this with what is on the screen already:"
    job["instructions"] = f"ON THE SCREEN, a part of this job: {wish.rstrip('. ')[:400]}. {place}\n" + "\n".join(rows) + "\n\n" + job["instructions"]
    return job["title"]


def for_the_judge(work: dict | None) -> str:
    """The owner hears nothing of what was left to the code, so whoever tests the change has to know of it."""
    if not work or not work.get("rows"):
        return ""
    return (f"\n\nASKED FOR ON THE SCREEN WITH THIS CHANGE: {work['wish'].rstrip('. ')[:400]}. The code of the game has to do this for it:\n"
            + "\n".join(f"- {str(row)[:240]}" for row in work["rows"][:12])
            + "\nWhen the pictures or the facts show that one of these does not happen, that is a problem, bad 2, by_change true. When nothing shows it "
              "either way, name it in \"not_checked\" in one plain sentence.")


def still_due(was: dict) -> list[dict]:
    """The short messages of an earlier change that no code said when it ended. Those of a part that was left out are gone with it."""
    made = {job.get("title") for job in was.get("jobs") or [] if job.get("state") == "done"}
    return [{"text": row["text"], "job": ""} for row in was.get("lines_due") or [] if not row["job"] or row["job"] in made]


def silent(lines: list[str]) -> dict:
    """The fault of a short message that was made for the screen and that no code ever says."""
    several = len(lines) > 1
    return {"what": f"{'These short messages never come' if several else 'This short message never comes'}: {'; '.join(line.rstrip('. ') for line in lines[:3])}.",
            "fix": "No code says it. When it happens, once: " + "; ".join(f'hud.say_as({json.dumps(line, ensure_ascii=False)}, "warn")' for line in lines)
                   + " with mut hud: ResMut<Hud>. It goes away by itself after 4 seconds.",
            "bad": 2, "by": [["screen"]], "kind": "a message nobody says", "ids": [f"message: {line[:40]}" for line in lines]}


def not_seen(items: list[dict], opening: str) -> str:
    """What was repaired, and nobody could look at it again: the worst of it, and how many there are. A big one is never called done."""
    worst, many = max(items, key=lambda item: item["bad"]), len({item["what"] for item in items})
    if worst["bad"] == 3 and opening == "The change is in.":
        opening = "I made the change, but I can't say whether it works."
    return (f"{opening} I repaired {'something' if many == 1 else f'{many} things'} after the first test, and nobody could see whether "
            f"{'it is' if many == 1 else 'they are'} right now{': ' if many == 1 else '. The biggest one: '}{worst['what']}")


def missing(parts: str, *, now: bool = False) -> str:
    """ "One thing is missing on the screen: a film in the corner." """
    several = "; " in parts
    return f"{'Some things' if several else 'One thing'} {'will be' if now else 'are' if several else 'is'} missing on the screen: {parts.rstrip('. ')}."


def tried(times: int, unsure: bool, called: Callable[[int], str]) -> str:
    """Behind a problem on the card: what was done about it, and whether anybody has seen that it helped."""
    if not unsure:
        return f" (I tried {called(times)}.)" if times > 1 else ""
    if not times:
        return " (Nobody could check this again.)"
    return f" ({f'I tried {called(times)}' if times > 1 else 'I worked on this'}, and the test could not show whether it is fixed.)"


def older(many: int) -> str:
    """What was wrong before the change, and where he reads which it is."""
    if many == 1:
        return " One older problem is still there; it is listed below. Press Try to fix it and I'll work on it."
    return " Some older problems are still there; they are listed below. Press Try to fix it and I'll work on them."


# -- said once ----------------------------------------------------------------------------

def of_before(was: dict, messages: Iterable[dict]) -> dict:
    """What the owner of this game has heard already. For a game from before this memory, its last build and its talk say it."""
    if isinstance(was.get("notes"), dict):
        return deepcopy(was["notes"])
    said = _said(messages)
    game = was.get("in_game") or []
    return {"models": _models(game), "missing": list(was.get("missing_models") or []), "other_look": list(was.get("other_look") or []),
            **({"flags": _flags(game)} if any("made-up signs" in text for text in said) else {})}


def _said(messages: Iterable[dict]) -> list[str]:
    return [str(item.get("text") or "") for item in messages or [] if isinstance(item, dict) and item.get("role") == "assistant"]


def _models(assets: Iterable[dict]) -> dict[str, list[str]]:
    """{role: the models that play it}, those of several people of one kind together."""
    out: dict[str, list[str]] = {}
    for asset in assets or []:
        if asset.get("type") != "model":
            continue
        dex, role = asset.get("dex") or {}, str(asset.get("x-looks-of") or asset.get("x-role") or "")
        out.setdefault(role, []).append(f"{dex.get('pack_id') or ''}/{dex.get('member_path') or asset.get('id') or ''}")
    return {role: sorted(set(names)) for role, names in out.items()}


def _flags(assets: Iterable[dict]) -> list[str]:
    return sorted({name for asset in assets or [] if asset.get("type") == "model" and flags.flag_of(asset) for name in _models([asset])[
        str(asset.get("x-looks-of") or asset.get("x-role") or "")]})


def new_cast(notes: dict, cast: Iterable[dict], assets: Iterable[dict]) -> list[dict]:
    """Those of the cast that somebody else plays than last time, or for the first time. From now on they are known."""
    known, now = notes.get("models") or {}, _models(assets)
    notes["models"] = now
    roles = [(item, str(item.get("role") or "")) for item in cast]
    return [item for item, role in roles if not known or set(now.get(role) or []) - set(known.get(role) or [])]


def new_names(notes: dict, topic: str, names: Iterable[str]) -> list[str]:
    """Those of these names that he has not heard on this topic."""
    known, names = notes.get(topic) or [], list(names)
    notes[topic] = names                # what is all right again and then missing once more is news
    return [name for name in names if name not in known]


def once(notes: dict, topic: str, holds: bool) -> bool:
    """Is it so for the first time? What ends and begins again is told again."""
    first = holds and not notes.get(topic)
    notes[topic] = holds
    return first


def new_flags(notes: dict, assets: Iterable[dict]) -> bool:
    """Is there a flag in the game that he has not been told about?"""
    known, now = notes.get("flags"), _flags(assets)
    notes["flags"] = now
    return known is None or bool(set(now) - set(known))


def to_check(notes: dict, asks: dict[str, list[str]], messages: Iterable[dict]) -> str:
    """The sentence about what to clear up before selling, as far as he has not heard it: another piece, or another reason."""
    heard = {tuple(pair) for pair in notes.get("selling") or []}
    talk = [text for text in _said(messages) if _SELL in text]
    new = {why: rows for why, things in asks.items()
           if (rows := [thing for thing in things if (why, thing) not in heard and not any(why in text and thing in text for text in talk)])}
    notes["selling"] = [[why, thing] for why, things in asks.items() for thing in things]
    return game_credits.sentence(new)
