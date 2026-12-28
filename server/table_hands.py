"""The hands of the test player at a table.

A game at a table is played with the mouse on small things: a click in the middle of the window picks up nothing, and Z does nothing before the
first move. So the package "table" says where a hand would have to click (`hands` in the state: `reach`, from 0 to 1 of the picture), and this
file does with the real mouse and the real keys what a person does: picks up and puts down, drags, takes back, hurries the others.

    sees(player, state)       notes `hands` and takes it out of the state: it is no fact of the game
    played(player, name, ..)  whether an action of the tester was a move that the table has played
    tries(player) -> [row]    fills the rows of player.controls that are for the table (`only`: this one); [] for every other game
"""
from __future__ import annotations

import re
from typing import Any

import round_proof

SECONDS = 36.0          # for all four together, waiting for the others included
_BACK = re.compile(r"\b(?:tak\w* back|undo\w*|undone|zurück\w*|rückgängig)\b", re.I)
_HURRY = re.compile(r"\b(?:fast\w*|quick\w*|hurr\w*|skip\w*|speed\w*|schnell\w*|überspring\w*|beeil\w*)\b", re.I)


def sees(player: Any, state: dict) -> dict:
    hands = state.get("hands")
    if not isinstance(hands, dict) or not isinstance(hands.get("reach"), list):
        player.hands = None
        return state
    player.hands = hands                # `moves` and `busy` stand in it too: a game may count its moves in its own way under the same name
    seen = player.__dict__.setdefault("table_moves", [])
    now = (hands.get("moves") or 0, bool(hands["reach"]) and not hands.get("busy"))
    if not seen or seen[-1][1:] != now:
        seen.append((player.now(), *now))
    return {key: value for key, value in state.items() if key != "hands"}


_MOVE = re.compile(r"move_\d+|good_move|hud:table_buttons=.+")


def played(player: Any, name: str, at: float, until: float) -> bool:
    """Did the table play a move by the action `name` of this moment? While it is a person's turn nobody else can move, so the first move after
    it was his. Without this "Keep card" and "Hearts" counted as "perhaps by itself", and the judge called them dead."""
    if not _MOVE.fullmatch(name):
        return False
    seen = getattr(player, "table_moves", ())
    before = next((row for row in reversed(seen) if row[0] <= at), None)
    return bool(before and before[2]) and any(at < when <= until and moves > before[1] for when, moves, _mine in seen)


class _Hands:
    def __init__(self, player: Any) -> None:
        self.player, self.end = player, player.now() + SECONDS

    def now(self) -> dict:
        self.player.look()
        return self.player.hands or {}

    def until(self, wanted, seconds: float) -> dict | None:
        end = min(self.end, self.player.now() + seconds)
        while True:
            hands = self.now()
            if hands and wanted(hands):
                return hands
            if self.player.now() >= end:
                return None
            self.player.sleep(0.15)

    def spot(self, at: list) -> tuple[int, int]:
        wide, high = self.player.keys.size()
        return int(at[0] * wide), int(at[1] * high)

    def turn(self, seconds: float = 9.0) -> dict | None:
        """It is the turn of whoever sits at this PC, and something can be picked up."""
        return self.until(lambda hands: hands["reach"] and not hands["busy"] and not hands.get("picked"), seconds)

    def click(self) -> str | None:
        """Pick up, and put down: one click after the other, until a move is played."""
        if not (hands := self.turn()):
            return None
        before, picked = hands["moves"], False
        for _ in range(4):
            if not hands or not hands["reach"]:
                break
            held = hands.get("picked") or 0
            self.player.keys.click(*self.spot(hands["reach"][0]))
            hands = self.until(lambda now: now["moves"] > before or (now.get("picked") or 0) > held, 1.5)
            if hands and hands["moves"] > before:
                return "it picked something up and laid it down, and the move was played" if picked else "it played a move"
            picked = picked or bool(hands)
        return "it picked something up" if picked else None

    def drag(self) -> str | None:
        """From a thing to where it may go: that is looked up with a click, and the thing goes back before the drag."""
        if not (hands := self.turn()):
            return None
        before, start = hands["moves"], hands["reach"][0]
        self.player.keys.click(*self.spot(start))
        hands = self.until(lambda now: now["moves"] > before or (now.get("picked") or 0) > 0 and now["reach"], 1.5)
        if not hands:
            return None
        if hands["moves"] > before:      # one click plays it here: then it is dragged into the middle of the table
            if not (hands := self.turn()):
                return None
            before, start, there = hands["moves"], hands["reach"][0], [0.5, 0.5]
        else:
            there = next((spot for spot in hands["reach"] if abs(spot[0] - start[0]) + abs(spot[1] - start[1]) > 0.02), None)
            self.player.keys.click(*self.spot(start))
            self.until(lambda now: not now.get("picked"), 1.0)
        if not there:
            return None
        self.player.keys.drag(*self.spot(start), *self.spot(there), "left")
        return "it carried something there, and the move was played" if self.until(lambda now: now["moves"] > before, 1.5) else None

    def back(self, key: str) -> str | None:
        """With hidden cards only the own last move, and only until the next one has played: so it is made here."""
        for _ in range(4):
            if self.until(lambda hands: hands.get("can_take_back") and not hands["busy"], 4.0):
                break
            if not self.click():
                return None
        else:
            return None
        before = (self.player.hands or {}).get("took_back") or 0
        self.player.keys.press(key, 0.12)
        return "the last move was taken back" if self.until(lambda hands: (hands.get("took_back") or 0) > before, 1.5) else None

    def hurry(self, key: str) -> str | None:
        """Right after an own move, while something moves or somebody thinks."""
        if not (hands := self.turn()):
            return None
        before, moves = hands.get("hurried") or 0, hands["moves"]
        for _ in range(4):
            self.player.keys.click(*self.spot(hands["reach"][0]))
            hands = self.until(lambda now: now["moves"] > moves or now["reach"], 1.0)
            if not hands or hands["moves"] > moves:
                break
        self.player.keys.press(key, 0.12)
        return "the others were quicker" if self.until(lambda now: (now.get("hurried") or 0) > before, 1.5) else None


def tries(player: Any, only: dict | None = None) -> list[dict]:
    if not getattr(player, "hands", None):
        return []
    hands, ways = _Hands(player), []
    for row in player.controls if only is None else [only]:
        names, does = round_proof.keys_in(row["press"]), row["does"]
        if "drag" in names:
            ways.append((1, row, hands.drag))
        elif any(name.endswith("click") for name in names):
            ways.append((0, row, hands.click))
        elif names and _BACK.search(does):
            ways.append((2, row, lambda name=names[0]: hands.back(name)))
        elif names and _HURRY.search(does):
            ways.append((3, row, lambda name=names[0]: hands.hurry(name)))
    for _, row, way in sorted(ways, key=lambda one: one[0]):
        if row["worked"] or player.now() > hands.end:
            continue
        done = way()
        row["worked"], row["by"] = True if done else None, f"{row['press']}: {done or 'no change was seen'}"
    return [row for _, row, _ in ways]
