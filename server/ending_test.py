"""How it ends, tried in the running game: a round is lost, a round is won, the last level is won, and the ending of the whole game is gone through.

The test player plays rounds and may never lose one or reach the last level. So this check says the four words that only the door for testers
takes (bevy_templates/flow.rs.tmpl): "lose_now", "win_now", "last_now" (everything but the last level is done, and that one begins) and
"end_now" (the whole game is through, for one without levels that says so itself). What comes after them is nothing else than what a player
sees: the moment, the page of the result with its marked button, the ending with its sentences, the names and the thanks, and the title.
Everything is photographed. The game keeps its things in a folder of its own here.

Where one may play on after the win, the ending leads back to the page of the result, and its button "Keep playing" into the round.

``through(walk, ..)`` gives {"comes", "lost", "won", "best" (the results the game notes), "moments", "parts", "left", "stopped", "steps", "pictures"}; ``faults`` says what of it is
wrong, for the repair; ``seen`` whether the ending was reached.
"""

from __future__ import annotations

from typing import Any

LOSE, WIN, LAST, END = "lose_now", "win_now", "last_now", "end_now"
_AGAIN = ("try_again", "again", "retry", "play_again", "restart")
_ON = ("play_on", "keep_playing")
PARTS = ("words", "names", "thanks")
_CALLED = {"words": "the ending: what became of everyone", "names": "the ending: the names", "thanks": "the ending: thank you for playing"}


def _plays_on(state: dict) -> bool:
    return state.get("phase") == "won" and any(f"hud:{name}" in (state.get("actions") or {}) for name in _ON)


def _part(state: Any) -> str:
    told = state.get("ending") if isinstance(state, dict) else None
    return str(told.get("part") or "") if isinstance(told, dict) else ""


class _Way:
    def __init__(self, walk: Any) -> None:
        self.walk = walk
        self.found: dict[str, Any] = {"comes": "", "lost": None, "won": None, "best": [], "moments": [], "parts": [], "left": None, "stopped": ""}

    def ended(self, word: str, phase: str) -> dict | None:
        """Says how the round ends, sees the moment if this game has one, and the page of the result."""
        state = self.walk.end(word, "moment", phase)
        if state is not None and state.get("phase") == "moment":
            self.found["moments"].append(phase)
            self.walk.photo(f"moment_{phase}", f"the moment after a round was {phase}")
        state = self.walk.until(lambda state: state.get("phase") == phase)
        if state is not None:
            self.walk.photo(f"result_{phase}", f"the page after a round was {phase}")
            self.found["best"] += [str(row.get("what") or "") for row in state.get("records") or [] if isinstance(row, dict)]
        self.walk.steps.append(f"{word}: the page of the result {'came' if state else 'did not come'}")
        return state

    def again(self, state: dict) -> bool:
        """The button that begins the same round once more."""
        if not any(self.walk.press(state, name) for name in _AGAIN):
            return False
        return self.playing() is not None

    def playing(self) -> dict | None:
        return self.walk.inside()

    def ending(self, state: dict) -> None:
        """Through the ending, part after part, and out of it: to the title, or to where one may play on."""
        if not self.walk.press(state, "the_ending"):
            self.found["stopped"] = "no ending"
            return
        for _ in range(len(PARTS)):
            now = self.walk.until(lambda state: state.get("phase") == "ending" and _part(state) and _part(state) not in self.found["parts"], 6.0)
            if now is None:
                break
            part = _part(now)
            self.found["parts"].append(part)
            self.walk.sleep(3.0 if part == "words" else 1.5)          # it begins in the dark, and the names come from below
            self.walk.photo(f"ending_{part}", _CALLED.get(part, part))
            now = self.walk.until(lambda _: True, 2.0) or {}
            if _part(now) == part and not self.walk.press(now, "the_end_on"):
                break
        there = self.walk.until(lambda state: state.get("phase") == "title" or _plays_on(state), 8.0)
        self.found["left"] = there is not None
        if "thanks" not in self.found["parts"] or there is None:
            self.found["stopped"] = "ending stays"
        self.walk.steps.append(f"the ending showed {', '.join(self.found['parts']) or 'nothing'}{'' if there else ' and did not lead to the title'}")
        if there and _plays_on(there):
            on = any(self.walk.press(there, name) for name in _ON) and self.playing() is not None
            self.walk.steps.append(f"\"Keep playing\" {'led' if on else 'did not lead'} back into the round")
            self.found["stopped"] = self.found["stopped"] or ("" if on else "no playing on")


def through(walk: Any, levels: int, *, can_lose: bool = True) -> dict:
    """``walk``: level_test.Walk, on the title. {} when this game is from before that and does not tell of its end."""
    way = _Way(walk)
    found = way.found
    state = walk.until(lambda state: state.get("phase") == "title", 2.0) or {}
    told = state.get("ending")
    if not isinstance(told, dict) or not told.get("there"):
        return {}
    found["comes"] = str(told.get("comes") or "")

    def go() -> str:
        if not walk.begin() or way.playing() is None:
            return "no start"
        if can_lose:
            lost = way.ended(LOSE, "lost")
            found["lost"] = lost is not None
            if lost is None:
                return "not lost"
            if not way.again(lost):
                return "no way back"
        won = way.ended(WIN, "won")
        found["won"] = won is not None
        if won is None:
            return "not won"
        if found["comes"] not in ("won", "said"):
            return ""
        if levels > 1 or found["comes"] == "said":
            if not (levels > 1 and walk.press(won, "next") and way.playing() or way.again(won)):
                return "no way on"
            if levels > 1:
                walk.door.act(LAST)
                if (last := walk.inside(lambda state: state.get("level_number") == levels)) is None:
                    return "no last level"
                walk.sleep(0.6)
                if walk.shows(last):                    # the last level is the one nobody gets to
                    won = walk.by_right_moves(str(last.get("level") or ""))
                    found["shown"] = walk.shown
            won = (won if levels > 1 and found.get("shown") and won and won.get("level_number") == levels else None) or walk.end(WIN if levels > 1 else END, "won")
            if won is None:
                return "not won"
            walk.photo("result_last", "the page after the last level" if levels > 1 else "the page after the last round")
        way.ending(won)
        return found["stopped"]

    found["stopped"] = go()
    if found["stopped"] and walk.too_busy(found["stopped"]):
        found.update(stopped="", **{key: None for key in ("lost", "won", "left") if found[key] is False})
    return {**found, "steps": walk.steps, "pictures": walk.pictures}


def seen(found: dict | None) -> bool | None:
    """Whether the ending was gone through to its thanks; None when nobody has tried it or the game has none."""
    if not found or found.get("comes") not in ("won", "said"):
        return None
    if "thanks" in (found.get("parts") or []) and found.get("left"):
        return True
    return False if found.get("stopped") in ("no ending", "ending stays") else None


def faults(found: dict | None) -> list[dict]:
    said = {
        "not lost": ("Losing does not bring the page that says so.", "The round was ended with flow.lost, and the page of the result did not come. "
                     "Nothing in the game may open or close pages in that moment."),
        "no way back": ("After a loss no button leads back into the round.", "The page of a loss needs its button \"Try again\", and new_round must build the round "
                        "from nothing. Nothing in the game may lock that button."),
        "not won": ("Winning does not bring the page that says so.", "The round was ended with flow.won, and the page of the result did not come. "
                    "Nothing in the game may open or close pages in that moment."),
        "no last level": ("The last level does not begin.", "The tester asked for the last level, and no round with it began. new_round must build every level that "
                          "`flow.level()` says."),
        "no ending": ("After the last level the ending does not come.", "DEX puts its button on the page of the result when everything is won. Nothing in the game "
                      "may take the page \"the_end\" or the button \"the_ending\" away."),
        "ending stays": ("The ending does not lead back to the title.", "DEX shows the ending on the page \"the_end\" and turns it by itself. Nothing in the game may "
                         "open or close pages, or begin a round, while flow.playing() is false."),
        "no playing on": ("After the win \"Keep playing\" does not lead back into the round.", "DEX lets the round go on as it stands. Nothing in the game may open or close "
                          "pages, or begin a round, after flow.won."),
    }.get((found or {}).get("stopped") or "")
    return [{"what": said[0], "fix": said[1], "bad": 2, "craft": "play", "kind": "the end", "map": ""}] if said else []
