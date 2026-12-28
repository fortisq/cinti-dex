"""The screen of games that are no walk through a world: a board, cards, a casino, a story, a town one builds.

``hud_plan`` plans every screen; these are its tables for the kinds that used to get the screen of an adventure.
Nobody walks there and nobody gets hurt, so there is no health, no bag, no small map and no sight: only whose turn
it is, what one has, and how far one is. Which kind a game is says ``standards.kind_of``. Only words, no code.
"""

from __future__ import annotations

import re

# What such a game cannot do without, written like the lines of a template (see hud_plan._NEEDS).
NEEDS: dict[str, tuple[tuple[bool, str, str], ...]] = {
    "board": ((True, "", "Top center: message"), (False, "", "Top left: moves"), (False, r"clock|time limit|minutes", "Top right: time"),
              (False, r"points|score", "Top right: score")),
    "cards": ((True, "", "Top center: message"), (False, r"points|score|tricks?", "Top right: score"), (False, r"deck|draw(?:s|ing)?|pile", "Bottom left: cards in the deck"),
              (False, r"chips|stakes?|bets?", "Top left: chips")),
    "casino": ((True, "", "Top left: chips"), (True, "", "Bottom left: your bet"), (True, "", "Top center: message")),
    "story": ((True, "", "Top left: goal"), (False, r"chapters?", "Top right: chapter")),
    "builder": ((True, r"gold|coins?|money|cash|credits|buy\w*|sell\w*|costs?|prices?", "Top left: money"), (True, "", "Bottom center: build menu"),
                (False, r"people|villagers|population|visitors|guests|inhabitants|citizens", "Top left: population"),
                (False, r"wood|stone|ore|food|materials?|resources?", "Top left: resources"), (False, "", "Top right: goal"),
                (False, r"days?|months?|years?|seasons?", "Top right: day")),
}

# What the message at the top says in the picture: (words, tone, icons to try).
NEWS = {
    "board": ("Your turn", "good", ("hourglass", "person")), "cards": ("Your turn", "good", ("hourglass", "person")),
    "casino": ("Place your bet", "good", ("coin", "money")),
}
# How much of it the picture shows, for words that are no number of hud_plan.
SAMPLES = {"chips": "1 000", "bet": "50", "your bet": "50", "chapter": "2 / 5", "cards in the deck": "31", "cards in deck": "31", "cards left": "31", "captured pieces": "3",
           "stake": "50", "pot": "150", "tricks": "4", "rounds won": "2 / 3", "rounds": "2 / 3", "round": "2 / 3"}
ICONS = {"chips": "coin", "bet": "hand", "your bet": "hand", "stake": "hand", "pot": "coin", "chapter": "book", "rounds won": "trophy", "rounds": "star", "round": "star"}


def at_a_table(wants: list[dict], kind: str) -> list[dict]:
    """The lines of a template read for a table: whose turn it is is the message at the top, and a round is no wave of enemies."""
    if kind not in NEWS:
        return wants
    return [{"kind": "message", "place": want["place"], "words": "", "inside": "", "value": "", "line": want["line"]} if want["kind"] != "open" and "made" not in want and re.search(r"\b(?:whose|your) (?:turn|move)\b", want["words"], re.I)
            else {**want, "value": "", "exact": True} if want["value"] == "waves" else want for want in wants]

# The page at the end of a game.
WON = {"board": "You won", "cards": "You won", "casino": "Well played", "story": "The end", "builder": "Well done"}
LOST = {"board": "Lost this time", "cards": "Lost this time", "casino": "Out of chips", "story": "Try again", "builder": "Not this time"}
STATS = {
    "board": (("moves", "Moves", "34", "arrow"), ("time", "Time", "12:40", "clock")),
    "cards": (("rounds", "Rounds won", "3 / 5", "trophy"), ("time", "Time", "08:20", "clock")),
    "casino": (("chips", "Chips", "1 450", "coin"), ("rounds", "Rounds", "18", "star")),
    "story": (("chapters", "Chapters", "5 / 5", "book"), ("time", "Time", "24:10", "clock")),
    "builder": (("days", "Days", "28", "calendar"), ("people", "People", "240", "people")),
}
# A won game of chess is not "Table is yours": the line under the title stays empty.
NO_LINE = frozenset({"board", "cards", "casino", "story", "builder"})
WON_ICON = {"story": "book", "casino": "coin", "builder": "home"}
LOST_ICON = {"board": "flag", "cards": "flag", "casino": "coin", "story": "book", "builder": "clock"}
# One goes on with these, one does not start them over from the pause page.
GOES_ON = ("story", "builder")
PLACES_ARE = {"board": "Boards", "cards": "Tables", "casino": "Tables", "story": "Places"}
CHOOSE = {"board": "Choose a board", "cards": "Choose a table", "casino": "Choose a table", "story": "Choose a place", "builder": "Choose a place"}

# For the designer, the writer of the code and the judge (see hud_rules.KINDS).
RULES = {
    "board": "Board game: the board is everything and stays free. Whose turn it is stands at the top in the middle, in two words. Moves and time are small and quiet. "
             "What was captured lies beside the board in the world, not on a plate. No health, no map, no bag, no sight.",
    "cards": "Card game: the table and the cards are everything; the player's own cards lie at the bottom of the view, large enough to read. Whose turn it is stands at the top in "
             "the middle, points in one corner. No health, no map, no bag, no sight.",
    "casino": "Casino: what one has and what one has staked are always in sight, in one corner each. What one won is said once, short and friendly. The table stays free. No health, "
              "no map, no sight.",
    "story": "Story: as little as possible, because one looks and reads. One quiet line with what comes next, the chapter small in a corner. What somebody says stands at the bottom "
             "and goes away. No health, no bag, no map, no sight, nothing that hurries.",
    "builder": "Building and managing: money and people in one short row at the top left, what one can build with its price in one row at the bottom, the goal in the other corner. "
               "What a building needs is shown when it is chosen. No health, no sight.",
}
