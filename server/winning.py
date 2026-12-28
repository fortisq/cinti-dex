"""Can this game be won, and who has seen it? Four answers that are never mixed up:

- "played": the test player has won a round with the means of a player
- "shown": it could not, and then the round was won with the moves the game itself says are right (``RIGHT_MOVE``, a word only a tester sees)
- "pages": a round was ended as won by the test (win_now, level_test.py). The page after a win is there; nobody has won anything
- "": nobody has seen a win at all

And why nobody won. That a test player loses proves nothing against a game. So a fault is only what the game itself says or what no skill
could change: it says that there is no way to win, its own right moves do not lead there, everything is done and no win comes, or every round
of a battle is lost at the same moment without a step towards the goal, whether somebody fights or not. Everything else is open, and the
owner reads that nobody has won it yet (``open_words``). For a puzzle there is a way to find out, and ``wish`` asks the developer for it.
"""

from __future__ import annotations

from typing import Any, Iterable

RIGHT_MOVE = "next_right_move"      # an action of the game, for a tester alone: one step of a solution that the game works out itself
SHOWN = "shown"                     # the style of a round that is played with it
DONE = 0.99
NOTHING = 0.02                      # of the goal: no step towards it
ALIKE = 0.15                        # lost at the same moment: so much of the time they differ at most
PUZZLES = ("puzzle",)


LUCK = 8                            # so many games in a row are not lost by bad cards alone


def telling(here: Iterable[dict], quiet: bool) -> list[dict]:
    """The rounds that say something about whether a win can still be reached. One that the end of the test cut short says nothing. In a game of
    cards or dice (``quiet``) somebody has to lose, and that it was the tester says nothing either, unless he loses again and again."""
    tries = [item for item in here if item.get("style") != "lose" and not item.get("cut")]
    if quiet and sum(item.get("result") == "lost" for item in tries) < LUCK:
        tries = [item for item in tries if item.get("result") not in ("lost", "draw")]
    return tries


def _rounds(record: dict | None) -> list[dict]:
    found = (record or {}).get("rounds")
    return [item for item in found if isinstance(item, dict) and not item.get("failed")] if isinstance(found, list) else []


def how(record: dict | None, here: Iterable[dict] | None = None) -> str:
    """``here``: only these rounds, those of one map."""
    won = [item for item in (_rounds(record) if here is None else here) if item.get("result") == "won"]
    if won:
        return "played" if any(not item.get("helped") for item in won) else SHOWN
    levels = (record or {}).get("levels")
    levels = levels if isinstance(levels, dict) else {}
    ending = levels.get("ending")
    return "pages" if here is None and (levels.get("won") or isinstance(ending, dict) and ending.get("won")) else ""


BY = {"played": "the test player won it by playing", SHOWN: "the test player could not win it alone, and won with the moves the game says are right"}


ONLY_SHOWN = "it was won only with the moves the game itself makes for a tester; no key of a player was seen to do anything"


def open_words(record: dict | None, here: list[dict]) -> str:
    """Why nobody can say yet that it can be won. "" when a win was seen."""
    if how(record, here):
        return ""
    tries = [item for item in here if item.get("style") != "lose"]
    lost = sum(item.get("result") == "lost" for item in tries)
    best = max((item.get("progress") or 0 for item in tries), default=0)
    page = "; the page after a win was seen, because the test ended a round as won" if how(record) == "pages" else ""
    if not tries:
        return f"nobody has won it by playing yet{page}" if page else ""
    said = f"the test player lost {lost} time{'s' if lost != 1 else ''} and never won" if lost else "the test player did not get to the end"
    return said + (f", its best try got to {round(100 * best)} percent of the goal" if best > NOTHING else "") + page


def faults(record: dict | None, promised: bool, lively: bool) -> list[dict]:
    """What proves that a round cannot be won: {"map", "what", "fix", "bad"}, at most one for each map. ``promised``: the template says that
    this game can be won."""
    out = []
    rounds = _rounds(record)
    for name in dict.fromkeys(item.get("map") for item in rounds):
        here = [item for item in rounds if item.get("map") == name]
        if how(None, here) or not promised:
            continue
        tries = [item for item in here if item.get("style") != "lose"]
        said, shown = next((item for item in here if item.get("unsolvable")), None), next((item for item in here if item.get("helped")), None)
        done = next((item for item in tries if (item.get("progress") or 0) >= DONE and item.get("result") == "time" and (item.get("stopped") or item.get("helped") and not item.get("cut"))), None)
        if said:
            out.append({"map": name, "bad": 3, "what": f"{name} cannot be won.", "fix": "The game itself said so in its state (\"solvable\": false) when the round had "
                        "just begun. Build it so that there is a way: make the start by playing backwards from the solved end, or throw it anew until the search finds one."})
        elif shown and not shown.get("cut") and shown is not done:
            out.append({"map": name, "bad": 3, "what": f"{name} cannot be won, not even with the moves the game says are right.", "fix": f"The tester did nothing but \"{RIGHT_MOVE}\" "
                        f"for {shown.get('seconds')} seconds, and flow.won never came ({shown.get('note') or shown.get('result')}). Either the search in the game goes wrong, "
                        "or the rules never say that it is won."})
        elif done:
            out.append({"map": name, "bad": 3, "what": f"On {name} everything is done, and the game does not say that you have won.", "fix": "The state said that the goal was "
                        f"reached, and for {done.get('stopped') or done.get('seconds')} seconds nothing came. Pressed: every action there was. Should have come: flow.won. Look at the line that "
                        "asks whether it is won: does it wait for something that no longer comes?"})
        elif lively and _in_any_case(tries, [item for item in here if item.get("style") == "lose"]):
            seconds = sorted(item["seconds"] for item in tries if item.get("result") == "lost")
            out.append({"map": name, "bad": 2, "what": f"On {name} every round is lost after {seconds[len(seconds) // 2]} seconds, whatever you do.", "fix": f"The tester played "
                        f"{len(tries)} rounds in different ways and one in which it did not fight back. Not one of them came a step closer to the goal, and all were lost at the same "
                        "moment. So nothing the player does counts: do his shots hit, does the goal move, are there far too many opponents from the first second?"})
    return out


def never(record: dict | None, name: str) -> bool:
    """Proven that this map cannot be won as it is."""
    return any(item["bad"] >= 3 and (not name or item["map"] == name) for item in faults(record, True, False))


def always_alike(tries: list[dict]) -> bool:
    """Lost again and again, at the same moment, without a step towards the goal."""
    if len(tries) < 2 or any(item.get("result") != "lost" or item.get("progress") is None or item["progress"] > NOTHING for item in tries):
        return False
    times = [float(item.get("seconds") or 0) for item in tries]
    return max(times) - min(times) <= max(2.0, ALIKE * max(times))


def _in_any_case(tries: list[dict], careless: list[dict]) -> bool:
    """And just as late as somebody who does not even try."""
    idle = [item for item in careless if item.get("result") == "lost"]
    return len(tries) >= 2 and bool(idle) and always_alike([*tries, *({**item, "progress": 0.0} for item in idle)])


def wish(record: dict | None, kind: str) -> dict | None:
    """What the developer can add so that the next test knows whether a puzzle can be solved. Asked once, beside other work."""
    rounds = _rounds(record)
    if kind not in PUZZLES or not rounds or how(record) in ("played", SHOWN) or any(item.get("shows_way") or item.get("unsolvable") for item in rounds):
        return None
    return {"what": "Nobody has solved it in the test yet, so nobody knows whether every level can be solved.", "bad": 1, "craft": "fun", "kind": "never solved",
            "fix": f"Offer one more action in DexPlaytest, \"{RIGHT_MOVE}\": it makes one step of a solution that the game works out from how things stand (a search over its own "
                   "rules). Say \"solvable\": false in the state when there is none. No player sees either; DEX then solves every level it reaches."}
