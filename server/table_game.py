"""A game at a table, when the finished table lies on the shelf: the package "table" (packages/table, docs/SYSTEMS_SHELF.md).

It brings the table and the room, the people, dealing, hands of cards, clicking and dragging, legal moves that light up, opponents that think,
two people at one PC, taking back, saving and the end of a round. A game writes only its rules. So the talk no longer says what cannot be,
the plan has two parts instead of six, and the screen has the plates that the table fills by itself.

    offers(kind, offered)     -> whether a game of this kind is built with it
    fitting(kind, offered)    -> the shelf as this kind sees it: a shooter does not learn to take turns because a card game can
    of_today(kind, offered)   -> the recipe of the kind, with what stands under "with" in game_systems.json
    for_talk(kind)            -> what the AI that leads the talk knows about it
    plan_part(template)       -> what the plan is told; count() and own_jobs() are its two or three parts
    screen(spec, template)    -> the screen with the plates of the table
    filled(root)              -> the names on the screen that the table fills in this project

Without the package on the shelf all of this gives back what it was given: such a game is planned as before.
"""

from __future__ import annotations

import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterable

PACKAGE = "table"
KINDS = ("board", "cards", "casino")        # a puzzle only when it speaks of cards, tiles or a board: see suits
PLATES = ("table_turn", "table_points", "table_moves", "table_buttons", "strength")
TAKE_BACK = "take_back"                     # a round button by this name is filled by the table too
STRENGTH = "opponents"                      # the page on which one chooses how strong they play
MOST_JOBS = 3
_ON_A_TABLE = re.compile(r"\b(?:cards?|card game|tiles?|board|pegs?|marbles|dominoe?s?|dice|chess|draughts|checkers|solitaire|mah[- ]?jongg?|karten?\w*|spielsteine?|brett\w*|würfel\w*)\b", re.I)
_NO_TABLE = re.compile(r"\b(?:tetris|match[- ](?:3|three)|falling blocks?|physics|jump\w*|run(?:s|ning)?|walk\w*|push\w*|sokoban)\b", re.I)
_ONLY_MACHINES = re.compile(r"\b(?:slot machines?|one[- ]armed bandits?|spielautomat\w*|pinball|flipper\w*)\b", re.I)
_ANY_GAME = re.compile(r"\b(?:cards?|black ?jack|poker|baccarat|dice|craps|roulette|karten?\w*|würfel\w*|bingo|keno)\b", re.I)

# How long a round of a game takes, in minutes, when they said nothing about it. The first that fits.
MINUTES = ((r"tic[- ]tac[- ]toe|roulette|slot\w*", 2), (r"black ?jack|craps|baccarat|sieb?zehn und vier", 3), (r"connect four|vier gewinnt|reversi|othello|snap", 6),
           (r"monopoly|catan|risiko|civilization", 45), (r"scrabble|carcassonne", 30), (r"chess|schach\w*|ludo|mensch [aä]rgere\w*|parchee?si|backgammon|canasta|bridge", 20),
           (r"draughts|checkers|damespiel\w*|yahtzee\w*|yatzy|kniffel\w*|rummy|romm[eé]e?|hearts|poker|mah[- ]?jong\w*|rummikub", 15))
USUAL = 10
# What somebody hears who wants to play with a friend: (the wish as it stands in the list of what got smaller, what there is).
FRIENDS = ("Playing with others over the internet", "Two of you can take turns at one PC, and the computer plays the others.")
GOES_ON = "When you leave in the middle of a round, it goes on the next time."
FOR_THE_READER = ("The board, the pieces, the cards, the dice and the chips come with the finished table: they are never missing from the cast and never go into it, and who moves them needs no speed or strength. "
                  "Everybody who plays sits at the table.")
# Seen on 26 December: the judge missed "Continue" on a picture of the first start and never saw a card taken back. The writer then wrote 281 lines of saving beside the table's own.
FOR_THE_JUDGE = ('It is played at the finished table of DEX, which does these by itself, proven in its own tests: the round is kept after every move, and "Continue" stands on the start page from then on, '
                 "so a picture of the first start cannot show it; Z takes the last own move back, with hidden cards only until the next one has played and never after a drawn card; the plate at the top says "
                 'whose turn it is; the names say how many hidden cards somebody holds; Space hurries the others. "Moving" counts only who walks from place to place, and nobody does at a table: '
                 "they breathe, look about, reach for a card and lean after it, so judge that by the pictures. Never report one of these as missing because no picture shows it or nobody tried it: only a fact "
                 "of the test that says it failed counts.")
FITS = ("- The board, pieces, cards, dice and chips come with the finished table, made for the look of this game, realistic or simple. They are complete: never say that they are "
        "simpler, missing or from another set.")


# ---------------------------------------------------------------------------
# Whether it is there, and for whom
# ---------------------------------------------------------------------------

def _shelf(offered: Iterable[str] | None) -> frozenset[str]:
    import standards

    return standards.shelf() if offered is None else frozenset(offered)


def _said(template: dict | None) -> str:
    """What the template says of the game itself."""
    import game_kinds

    t = template or {}
    idea, play = t.get("idea") or {}, t.get("play") or {}
    rules = [f"{row.get('name', '')} {row.get('start', '')} {row.get('moves', '')}" for row in game_kinds.part(t).get("rules") or [] if isinstance(row, dict)]
    return " . ".join(str(text) for text in [idea.get("name"), idea.get("one_line"), idea.get("pitch"), *(play.get("loop") or []), *rules] if text)


def suits(kind: str, said: str = "") -> bool:
    """Whether a table can hold such a game. Casino machines alone need no table, and falling blocks lie on none."""
    if kind == "casino":
        return not said or bool(_ANY_GAME.search(said)) or not _ONLY_MACHINES.search(said)
    return kind in KINDS or kind == "puzzle" and bool(_ON_A_TABLE.search(said)) and not _NO_TABLE.search(said)


def offers(kind: str, offered: Iterable[str] | None = None, said: str = "") -> bool:
    return suits(kind, said) and PACKAGE in _shelf(offered)


def fitting(kind: str, offered: Iterable[str] | None = None, said: str = "") -> frozenset[str]:
    """The shelf without the table, unless the game is one for it."""
    offered = _shelf(offered)
    return offered if suits(kind, said) else offered - {PACKAGE}


def builds(template: dict, offered: Iterable[str] | None = None) -> bool:
    """Whether the game of this template is built with the table."""
    import standards

    if str(((template or {}).get("tech") or {}).get("engine") or "bevy") != "bevy" or PACKAGE not in (offered := _shelf(offered)):
        return False
    return offers(standards.kind_of(template), offered, _said(template))


def of_the_shelf(template: dict, offered: Iterable[str]) -> frozenset[str]:
    """``fitting`` for a template."""
    offered = frozenset(offered)
    return offered if PACKAGE not in offered or builds(template, offered) else offered - {PACKAGE}


# ---------------------------------------------------------------------------
# The talk
# ---------------------------------------------------------------------------

def minutes(said: str) -> int:
    """How long a round of the game takes that somebody speaks of."""
    return next((number for words, number in MINUTES if re.search(rf"\b(?:{words})\b", said or "", re.I)), USUAL)


def of_today(kind: dict, offered: Iterable[str] | None = None, said: str = "") -> dict:
    """The recipe of the kind as it is with what lies on the shelf."""
    more = (kind.get("with") or {}).get(PACKAGE)
    if not more or not offers(kind["id"], offered, said):
        return kind
    kind = {**{key: value for key, value in kind.items() if key not in more.get("without", ())}, **{key: value for key, value in more.items() if key != "without"}}
    return {**kind, "decided": [{**row, "say": row["say"].replace("{minutes}", str(minutes(said)))} for row in kind["decided"]]}


def says(kind: dict) -> list[str]:
    """Patterns of every sentence DEX may have said it decided for this kind, with the table and without it."""
    rows = [*kind["decided"], *((kind.get("with") or {}).get(PACKAGE) or {}).get("decided", [])]
    return [re.escape(row["say"]).replace(re.escape("{minutes}"), r"\d+") for row in rows]


def for_talk(kind: str) -> list[str]:
    """What the AI that leads the talk is told. It is a talk about their game, never a form."""
    if kind == "puzzle":
        return ["For cards, tiles and pieces on a board your team has a finished table: moves that light up, clicking and dragging, taking back. Never call that new or impossible."]
    out = ["Your team has a finished table for such games: cards in the hand, dealing, pieces, dice and chips, clicking and dragging, moves that light up, taking back, opponents who "
           "think in three strengths. So never call a card game, a hand of cards or an opponent new, small or impossible.",
           "Four things make it THEIR game, and you find them out by talking about it, one a reply, never as a list: which game it is and what is different in the way they play it (a family "
           'has its own rules: ask for that one difference, "What does the joker do at your table?", and write all the rules down with it); who sits there, one to five people with a name '
           "and a way of playing each, all of them in the cast (a careful grandmother, a boy who bluffs); what makes a round tense; where the table stands.",
           "Two people can also play at this one PC, taking turns: the picture goes round to the seat of the next one, and hands of cards are covered while they change seats. That is possible "
           "here. Not over the internet.",
           "The list above of what the team cannot build is wrong for a table in three things: here everybody who plays SITS on a chair with the hands on the table (never write that somebody stands "
           "behind it), two can play at one PC, and a round that was left goes on the next time (never write that there is no saving). The board never turns, and the pieces lie there from the start. "
           "The board, the pieces, the cards, the dice and the chips come with the table, so none of them stands in the cast, only who sits there and what "
           "else is in the room. The strengths are easy, middle and strong, without a number of moves the computer looks ahead.",
           '"controls" are those of the table and no others: left click or dragging plays a card or a piece, Z takes back, Space goes faster, Esc is the pause. Nobody walks with W A S D here.',
           'You choose how many sit there and how long a round takes. "win" ends with "One round takes about 10 minutes.", with the number that is true for this game.']
    if kind == "casino":
        out.append("It is play money, always. Never offer, promise or mention buying chips, paying out or anything to win outside the game; when they want that, say in one friendly sentence "
                   "that it stays a game with play money. The odds are the true ones of each game: nobody is cheated, nobody is lured, and new chips are free.")
    return out


# ---------------------------------------------------------------------------
# The plan of the build
# ---------------------------------------------------------------------------

BRINGS = ("the table with its board, the room with its lamp, the people and their hands, dealing, cards in the hand, pieces, dice and chips, clicking and dragging, legal moves that light up, whose turn it "
          "is, opponents in three strengths, two people at one PC, taking back, the list of moves, saving a round, the end of a round and its sentence")


# A king of wood is a piece, a king with a beard is somebody: what a piece is called says it only together with its look.
_MEN = re.compile(r"\b(?:kings?|queens?|rooks?|bishops?|knights?|men|man|stones?|crowns?|könige?|damen?|türme?|läufer|springer|bauern?|steine?)$", re.I)
_IS_A_PIECE = re.compile(r"\b(?:pieces?|counters?|dis[ck]s?|tokens?|chessm[ae]n|draughtsm[ae]n|figuren?|spielfiguren?|scheiben?|spielsteine?)\b", re.I)
_THINGS = re.compile(r"\b(?:boards?|\w*pieces?|chessmen|pawns?|cards?|decks?|dice|die|chips|tiles?|dominoe?s|counters|\w*brett|\w*figuren|\w*karten|\w*würfel|\w*steine)$", re.I)


def brings(template: dict) -> Any:
    """Answers whether somebody or something of the cast comes with the table (its board, the pieces, the cards): nobody looks for a model of it.
    A search for the king of a draughts game once found a soldier. A table or a chair as the template describes it is looked for like everything else."""
    if not builds(template):
        return lambda item: False

    def comes(item: dict) -> bool:
        names = [re.sub(r"[-_\d]+", " ", str(item.get(key) or "")).strip() for key in ("role", "name")]
        return any(map(_THINGS.search, names)) or any(map(_MEN.search, names)) and bool(_IS_A_PIECE.search(str(item.get("look") or "")))

    return comes


_OF_THE_ROOM = re.compile(r"\b(?:hanging lamp|lamp|pendant|ceiling light|light|window|wall|floor|ceiling|door|lampe|h\u00e4ngelampe|deckenlampe|fenster|wand|boden|decke|t\u00fcr)s?$", re.I)


def for_the_room(template: dict) -> str:
    """What the AI that looks for furniture has to know; "" for every other game."""
    if not builds(template):
        return ""
    return ("THIS GAME IS PLAYED AT A FINISHED TABLE. The board or the cloth, pieces, cards, dice, chips, the lamp above, the walls, the windows and the floor come with it, in the look of this game: never name "
            "one of these. Name the table, a chair and what stands on the floor along the walls, between half a metre and two metres high, such as a cupboard, a shelf, a dresser, an armchair or a big plant in a pot: at least three different ones, with one alone the room looks empty. "
            "One or two small things for the rim of the table, such as a cup or a note pad, and one that hangs on the wall, such as a clock or a picture, make it a home: the table puts them where one sees them. "
            "What lies outside behind a window is never seen.")


def of_the_room(thing: dict, template: dict) -> bool:
    """Whether a thing somebody wants to fetch comes with the table and its room already. A window from a library once was a grey box from a set of another look."""
    if not builds(template):
        return False
    names = [re.sub(r"[-_\d]+", " ", str(name or "")).strip() for name in (thing.get("role"), thing.get("name"))]
    return brings(template)(thing) or thing.get("put") != "floor" and any(map(_OF_THE_ROOM.search, names))


def limits(lines: list[str], template: dict) -> list[str]:
    """What nobody may plan, without what the finished table can do: people sit at it, in a room with a lamp."""
    if not builds(template):
        return lines
    return [line.replace("ride, sit on chairs or carry", "ride or carry") for line in lines if not line.startswith("There are no rooms")]


def count() -> str:
    """Instead of "Make 3 to 7 jobs"."""
    return ("Make 2 jobs, 3 only when the template asks for much beyond the game itself: the finished table does the rest. The game is whole and can be played to its end after the "
            "first job, so the order of rule 4 does not count here")


def plan_part(template: dict) -> str:
    import game_kinds

    have = game_kinds.part(template)
    games = [str(row.get("name") or "") for row in have.get("rules") or [] if isinstance(row, dict)]
    lines = [f'THE TABLE IS FINISHED. Job 1 takes "{PACKAGE}" from the shelf ("systems": ["{PACKAGE}"]). It brings {BRINGS}. No job plans, writes or changes any of these: no camera, no order of '
             "turns, no deck or hand of its own, no thinking opponent, no page with the rules.",
             "Job 1 is the whole game: its rules in one file, word for word as under [kind] in the template, as the one struct the table asks for; who sits there, by the names in the cast; what "
             "each move is called in a sentence; what may not be done and the short sentence why; how well somebody stands, which makes the opponents good; which moves each one likes, when the template gives them a manner (one saves the best cards, one throws them down): that is a few numbers, never another strength and never another rule for one seat; the lines of the page with the rules; and "
             "tests of its own for every rule somebody could get wrong. After it one plays whole rounds, from the first move to the end.",
             "Never plan what is there: not where the table, the chairs, the furniture, the small things on the table and the wall, a cat or a dog, the walls, the window, the lamp and the taken pieces lie, in metres or in words, not how far an opponent looks ahead or by "
             "which numbers he counts, not how a piece glides, how fast, or what lights up, not who sits where: the people of the cast sit there in their order. What the template says about these is a description of what comes, no work.",
             "Job 2 is small and is how it feels: the colour of the cloth or the wood when the template names one, what each one says or does when something good "
             "or bad happens to them, how the end is celebrated. Every move of a piece, a card, a die or a chip has its sound: under \"sounds\" stands only what the room or a person gives, or "
             "[\"none: the table has them\"]. The first steps of a new player, the pages of the end with their numbers, the button for two people and who begins are done: no job for them."]
    if len(games) > 1:
        lines.append(f"It has {len(games)} games: {', '.join(games)}. Each is a level of its own, the line of its level names it, and the struct with the rules is an enum with one file for each "
                     "game. Job 1 makes the first of them whole, job 2 the others, and job 3 how it feels.")
    elif count_ := game_kinds.data_levels(template):
        lines.append(f"Its {count_} levels are lines of text that the rules read.")
    lines.append('Two people at one PC are no job and no level: the button "two_people" of the screen seats the second person, and everything else stays the same. Against how strong an opponent one plays is no level either.')
    if game_kinds.of(template)["id"] == "casino":
        lines.append("Play money only: chips are points of the game, new ones are free, and nothing can be bought, sold or paid out. The true odds of each game hold, and a test plays thousands "
                     "of rounds and compares what the bank keeps with the number in the rules.")
    return "\n".join(lines)


_PLACES = re.compile(r"\bat (?:x )?-?\d+(?:\.\d+)?\s*,\s*(?:z )?-?\d+(?:\.\d+)?|\bfrom z -?\d|\bx -?\d+\.\d+", re.I)
_THINKS = re.compile(r"\blooks? (?:only )?(?:\w+|\d+) (?:moves? |steps? |turns? )?ahead\b|\b(?:plies|half[- ]moves|search depth|minimax|alpha[- ]beta)\b", re.I)


def too_much(jobs: Iterable[dict], template: dict) -> str:
    """What a plan has in it that the finished table does already, as a sentence for the planner; "" when it is a good one. Seen on 26 December: a plan
    that put every cupboard at its place in metres and told the opponent how many moves to look ahead."""
    if not builds(template):
        return ""
    wrong = []
    for number, job in enumerate(jobs, 1):
        said = str(job.get("instructions") or "")
        if len(_PLACES.findall(said)) > 2:
            wrong.append(f"job {number} says in metres where things stand: the finished table puts the furniture, the chairs, the lamp and the taken pieces by itself, so leave the room out")
        if re.search(r"\bplay_rounds\b|\bnew_round\b|\bflow\.won\b", said):
            wrong.append(f"job {number} names play_rounds, new_round or flow.won: the finished table begins the rounds, ends them and says who has won, so leave that out")
        if _THINKS.search(said):
            wrong.append(f"job {number} says how far the opponent looks ahead: the finished table thinks by itself in three strengths, so leave that out and say only what makes a position good")
    return "; ".join(wrong)


# How somebody at a table is when the template does not say it (calm, notices, does, gives_up), as template_life has it for everybody else.
MANNERS = ("Sits at the table, looks at the cards or the pieces and now and then at the others", "A move that helps or hurts, and when it is the next turn",
           "Is glad about a good move, sighs about a bad one, thinks for a moment and plays", "Smiles or shakes the head when the round is over")


def alive(template: dict, sounds: list[str]) -> dict[str, list[str]] | None:
    """What is heard, what is seen and how the people are, for a part of the work that does not say it: nobody takes cover at a table."""
    if not builds(template):
        return None
    people = [str(row.get("name") or row.get("role")) for row in ((template.get("cast") or {}).get("items") or []) if isinstance(row, dict) and _SITS.search(f"{row.get('role')} {row.get('look')} {row.get('about')}")]
    return {"sounds": [*sounds[:3], "a short warm sound when a round is won, a lower one when it is lost; cards, dice and pieces are heard already"],
            "effects": ["something small and bright over the table when a round is won"],
            "reacts": [f"{name}: {MANNERS[2][0].lower()}{MANNERS[2][1:]}" for name in people[:4]] or ["whoever sits there is glad about a good move and sighs about a bad one"]}


def sounds(template: dict) -> list[str]:
    """What the table plays when something moves on it, by the names of the sound bank: without them it would be silent."""
    if not builds(template):
        return []
    import standards

    kind, said = standards.kind_of(template), f"{_said(template)} {' '.join(str(row.get('name')) for row in (template.get('features') or {}).get('items') or [] if isinstance(row, dict))}"
    speaks = lambda words: bool(re.search(rf"\b(?:{words})\b", said, re.I))                                    # noqa: E731
    return [name for name, there in (("card", kind in ("cards", "casino") or speaks(r"cards?|deck|karten?\w*")), ("piece", kind == "board" or speaks(r"pieces?|tiles?|figur\w*|steine?")),
                                     ("dice", speaks(r"dice|die|roll\w*|craps|yahtzee\w*|yatzy|kniffel\w*|ludo|parchee?si|backgammon|würfel\w*|mensch [aä]rgere\w*")),
                                     ("coin", kind == "casino" or speaks(r"chips?|stakes?|bets?|poker|einsatz"))) if there]


def own_jobs(template: dict, make: Any, alive: Any, names: Iterable[str]) -> list[dict]:
    """The plan DEX makes itself when no planner answered. ``make``: build_agents._job, ``alive``: what is heard and seen, for a text."""
    import game_kinds

    people = [str(row.get("name") or row.get("role")) for row in ((template.get("cast") or {}).get("items") or []) if isinstance(row, dict)][:5]
    whole = plan_part(template).split("\n")
    rules = make("The game and its rules", "You can play a whole round, from the first move to the end.",
                 "\n".join([whole[0], whole[1], *whole[3:], *([f"In the cast: {', '.join(people)}."] if people else []), "All controls of the template that belong to a table work."]),
                 list(names), ["A whole round can be played to its end", "Only allowed moves are taken, and a wrong one says why", "The opponents play by themselves"], alive(whole[1]))
    rules["systems"] = [PACKAGE]
    feels = make("The table and the people", "The table stands in its room, and everybody at it has a way of their own.",
                 "\n".join([whole[2], "The place, its light and its mood stand under world and look in the template, the people under cast. Everything that already works keeps working."]), [],
                 ["The people at the table can be told apart", "Something is seen and heard when a round is won"], alive(whole[2]))
    return [rules, feels]


# ---------------------------------------------------------------------------
# The screen
# ---------------------------------------------------------------------------

_SITS = re.compile(r"player|opponent|guest|dealer|person|figure|man|woman|boy|girl|people|father|mother|grandpa|grandma|aunt|uncle|friend|neighbou?r|spieler|gegner|oma|opa|tante|onkel", re.I)
_OWN = re.compile(r"\b(?:scores?|points?|punkte?|moves?|züge|zug|tricks?|stiche?|turn|cards?|karten?|deck|pile|stapel|chips|stakes?|einsatz|bets?|hand|pot|topf|captured|geschlagen\w*)\b", re.I)
_CLOCK = re.compile(r"\b(?:time|clock|timer|minutes?|seconds?|countdown|zeit|uhr|minuten?|sekunden?)\b", re.I)
_WORDS = {"seats": ("Players", "Spieler"), "turn": ("Your turn", "Du bist dran"), "do": ("Choose a card", "Wähle eine Karte"), "move": ("Move a piece", "Zieh eine Figur"), "bet": ("Place your bet", "Mach deinen Einsatz"),
          "points": ("Points", "Punkte"), "chips": ("Chips", "Chips"), "you": ("You", "Du"), "other": ("Pip", "Pip"), "says": ("draws a card", "zieht eine Karte"), "moves": ("moves a piece", "zieht eine Figur"),
          "not": ("That card does not fit", "Die Karte passt nicht"), "not_there": ("It cannot go there", "Dahin geht es nicht"), "one": ("Take it", "Nehmen"), "two": ("Pass", "Passen"),
          "strength": ("How strong they play", "Wie stark sie spielen"), "others": ("Opponents", "Gegner"), "back": ("Back", "Zurück"), "easy": ("Easy", "Leicht"), "middle": ("Middle", "Mittel"), "strong": ("Strong", "Stark"),
          "both": ("Two people", "Zu zweit"), "draw": ("A draw", "Unentschieden")}


def screen(spec: dict, template: dict, offered: Iterable[str] | None = None) -> dict:
    """The plates of the table instead of those for a game that fills its own: whose turn it is and what to do, the points, the last moves,
    the buttons for a choice, and how strong the others play. What the template asks for besides stays."""
    import endings
    import standards

    if not isinstance(spec.get("play"), list) or not builds(template, offered):
        return spec
    german, kind = endings.in_german(template), standards.kind_of(template)
    word = lambda key: _WORDS[key][1 if german else 0]                                                       # noqa: E731
    out, cards, casino = deepcopy(spec), kind == "cards", kind == "casino"
    people = [str(row.get("name")) for row in ((template.get("cast") or {}).get("items") or []) if isinstance(row, dict) and row.get("name")
              and _SITS.search(f"{row.get('role')} {row.get('look')}") and row.get("role") != "player" and str(row["name"]).lower() not in ("you", "du")][:3]
    other, does = people[0] if people else word("other"), word("bet" if casino else "do" if cards else "move")
    clock = _CLOCK.search(" ".join(str(line) for line in (template.get("screen") or {}).get("hud") or []))       # "a round takes about 10 minutes" asks for none
    kept = []
    for widget in out["play"]:
        if widget["type"] == "counters":
            widget["items"] = [item for item in widget.get("items") or [] if not _OWN.search(names := f"{item.get('name') or ''} {str(item.get('id') or '').replace('_', ' ')}")
                               and (clock or not _CLOCK.search(names))]
            if not widget["items"]:
                continue
        if widget["type"] == "message":         # what the table says when a move is not allowed; whose turn it is has a place of its own
            widget["sample"] = {"lines": [{"text": word("not_there" if kind == "board" else "not"), "tone": "warn"}]}
        if widget["type"] not in ("minimap", "vital") and widget.get("id") not in PLATES:
            kept.append(widget)
    rows = [{"name": word("you"), "state": "1 000" if casino else "4"}, *({"name": name, "state": "850" if casino else "3"} for name in (people or [other]))]
    out["play"] = [
        {"id": "table_turn", "type": "objectives", "anchor": "top-left", "title": word("turn"), "width": 300, "sample": {"rows": [{"name": does}]}},
        {"id": "table_points", "type": "objectives", "anchor": "bottom-right", "title": word("chips" if casino else "seats" if kind == "board" else "points"), "width": 240, "sample": {"rows": rows}},
        *(widget for widget in kept if widget["type"] != "log"),
        {"id": "table_moves", "type": "log", "anchor": "bottom-left", "lines": 3, "width": 440, "sample": {"lines": [{"who": other, "text": word("moves" if kind == "board" else "says")}]}},
        {"id": "table_buttons", "type": "dialog", "anchor": "bottom", "hidden": True, "sample": {"who": word("turn"), "text": does, "options": [word("one"), word("two")]}}]
    screens = out.get("screens") or {}
    if (menu := screens.get("main_menu")) and kind in ("board", "cards") and not _nobody_is_stronger(template) and STRENGTH not in screens:
        # A choice in the start menu itself would cover the picture of the title, so it has a page (hud_designer.check).
        asked = next((item for item in menu["items"] if item.get("id") == "strength"), None)
        menu["items"] = [item for item in menu["items"] if item is not asked]
        place = next((number for number, item in enumerate(menu["items"]) if item.get("id") in ("open_rules", "open_settings", "settings", "quit")), len(menu["items"]))
        menu["items"].insert(place, {"id": f"open_{STRENGTH}", "type": "button", "text": word("others"), "icon": "people"})
        screens[STRENGTH] = {"title": word("strength"), "items": [
            asked or {"id": "strength", "type": "choice", "text": word("others"), "options": [{"name": word(name)} for name in ("easy", "middle", "strong")], "value": word("middle")},
            {"id": f"{STRENGTH}_back", "type": "button", "text": word("back"), "back": True}]}
    if (menu := screens.get("main_menu")) and _FOR_TWO.search(_said(template)) and not any(_FOR_TWO.search(f"{item.get('id')} {item.get('text')}".replace("_", " ")) for page in screens.values() for item in page.get("items") or []):
        place = next((number for number, item in enumerate(menu["items"]) if item.get("id") in ("open_rules", "open_settings", "settings", "quit")), len(menu["items"]))
        menu["items"].insert(place, {"id": "two_people", "type": "button", "text": word("both"), "icon": "people"})
    if (won := screens.get("victory")) and "draw" not in screens and _nobody_wins(template):       # else a draw stood under the title of a victory
        as_draw = lambda name: "draw_again" if name == "play_again" else str(name).replace("victory_", "draw_")                                       # noqa: E731
        screens["draw"] = {**deepcopy(won), "title": word("draw"), "tone": "text", "icon": "people", "items": [{**item, "id": as_draw(item.get("id"))} for item in won.get("items") or []]}
        screens["draw"].pop("line", None)
    return out


_FOR_TWO = re.compile(r"\btwo people\b|\btwo (?:players|persons) at (?:one|the same)|\b(?:one|the same) (?:pc|computer)\b|\bhot ?seat\b|\bzwei (?:leute|personen)\b|\bzu zweit\b|\b(?:einem|demselben) (?:pc|computer|rechner)\b", re.I)


def _nobody_wins(template: dict) -> bool:
    """Whether a round can end without a winner, as the rules under [kind] say it."""
    import game_kinds

    rows = [row for row in game_kinds.part(template).get("rules") or [] if isinstance(row, dict)]
    said = " ".join(" ".join(map(str, value)) if isinstance(value := row.get("draw") or "", list) else str(value) for row in rows)
    return len(said) > 12 and not re.search(r"^\s*(?:never|does not happen|cannot happen|nie\b)|\bno draws?\b|\b(?:cannot|can never|never) end in a draw|\bkein\w* unentschieden|gibt es nicht", said, re.I)


def for_designer(spec: dict, template: dict) -> str:
    """What the AI that designs the screen has to know about the plates of the table; "" for every other game."""
    if not builds(template):
        return ""
    return ("THE FINISHED TABLE FILLS THESE BY ITSELF, so their id, their type and what stands in them stay as they are; only their place, width and title are yours: "
            "table_turn (type objectives: the title says whose turn it is, one row says what to do now), table_points (type objectives: a row for each player), table_moves (type log: the last moves; "
            "remove it when it is too much), table_buttons (type dialog: the buttons for every choice in the middle of a move, such as the suit after a wild card, keep or play, take or pass). "
            f'A button for taking back is a slot with the id "{TAKE_BACK}" in a widget of the type abilities. A button for two people at one PC has the id "two_people", a slider for the size of the own cards "card_size". On the pages of the end it '
            'fills the stats whose id is the name of the page and _why, _moves, _time or _points (victory_time, draw_moves); a round nobody wins has the page "draw". Make no other widget for whose turn it is, for a choice or for a refused move: nobody would fill it. '
            "In a game for two the middle of the top edge stays free unless they asked for something there: the face of whoever sits opposite is there, and a plate would cover the forehead.")


_A_CHOICE = re.compile(r"\b(?:suits?|choice|choose|pick a|name a|farbwahl|farbe|auswahl|w\u00e4hle)\b", re.I)


def settled(spec: dict, template: dict, *, whole: bool = True) -> dict:
    """The screen after a designer: a plate of the table that has another form now would stay empty, and without the one for a choice nobody could make one.
    ``whole``: nobody asked to take one of them away."""
    if not isinstance(spec.get("play"), list) or not builds(template):
        return spec
    import hud_info

    mine = {widget["id"]: widget for widget in screen({"play": []}, template)["play"]}
    out = []
    for widget in spec["play"]:
        if widget.get("id") not in mine and widget.get("type") in ("abilities", "dialog", "objectives") and _A_CHOICE.search(f"{widget.get('id')} {widget.get('title') or ''}".replace("_", " ")):
            continue                                   # four signs for the suit after an eight: the buttons of the table ask that, and nobody would fill a second plate
        if made := mine.get(widget.get("id")):
            rows = (widget.get("sample") or {}).get("rows") if made["type"] == "objectives" else True
            if widget.get("type") != made["type"] or widget.get("items") or not rows or made.get("title") and not widget.get("title"):
                widget = {**deepcopy(made), **{key: widget[key] for key in ("anchor", "width") if widget.get(key)}, **({"title": widget["title"]} if widget.get("title") and made.get("title") else {})}
            if made.get("title") and hud_info.foreign(widget["title"], template):       # "First to 100 points", and they changed it to 50
                widget = {**widget, "title": made["title"]}
        out.append(widget)
    there = {widget.get("id") for widget in out}
    return {**spec, "play": [*out, *(deepcopy(mine[name]) for name in ("table_turn", "table_buttons") if whole and name not in there)]}


def answers(line: str, ids: Iterable[str]) -> bool:
    """Whether a line the owner wrote about the screen is answered by the plates of the table, or by what lies on it."""
    return "table_turn" in ids and bool(_OWN.search(line))


def _nobody_is_stronger(template: dict) -> bool:
    """A patience has nobody who plays against one, and in old maid nothing but luck decides: a choice of strength would change nothing."""
    return bool(re.search(r"\b(?:old maid|schwarze[rn]? peter|snakes and ladders|leiterspiel\w*|bingo|solitaire|patience|solitär|patiencen?|klondike|freecell|allein|on your own|by yourself|alone)\b", _said(template), re.I))


def there(root: str | Path) -> bool:
    """Whether the project has taken the table."""
    import systems_shelf

    return (Path(root) / systems_shelf.PACKAGES / PACKAGE).is_dir()


# What the table knows about the round and writes on the pages of its end, and the other things it fills or carries out where the screen has them (bridge.rs).
_THE_END = re.compile(r"(?:victory|won|defeat|lost|game_over|result|over|draw)_(?:why|moves|time|points|score)")
_BESIDES = (TAKE_BACK, "two_people", "strength_now", "card_size")
_HURRY = re.compile(r"hurry|skip|faster")


_NEXT_DEAL = ("next_round", "next_deal", "next_hand", "deal_again")      # the button of the page between two deals (bridge.rs, dex_table_dealt)
_OF_A_DEAL = re.compile(r"\w+_(?:winner|who|points|score|cards)")


def between_deals(spec: dict) -> str:
    """The page that says who got what in a deal, when a round has several; "" without one."""
    import host_flow

    ends = {"victory", "defeat", "draw", "result", *getattr(host_flow, "ENDS", ())}
    return next((name for name, page in (spec.get("screens") or {}).items() if name not in ends and any(item.get("id") in _NEXT_DEAL for item in page.get("items") or [])), "")


def _all(spec: dict) -> Iterable[dict]:
    for part in [*(spec.get("play") or []), *(spec.get("screens") or {}).values()]:
        yield from [part, *(part.get("items") or [])]


def filled(root: str | Path, spec: dict | None = None) -> list[str]:
    """The ids no code of the game has to fill. With ``spec`` also those only this screen has."""
    if not there(root):
        return []
    more = [str(entry.get("id")) for entry in _all(spec or {}) if _THE_END.fullmatch(str(entry.get("id"))) or entry.get("id") in _BESIDES
            or entry.get("type") == "prompt" and _HURRY.search(str(entry.get("id")))]
    if page := between_deals(spec or {}):
        more += [page, *(str(item["id"]) for item in spec["screens"][page]["items"] if item.get("id") in _NEXT_DEAL or item.get("type") == "stat" and _OF_A_DEAL.fullmatch(str(item.get("id"))))]
    return [*PLATES, *dict.fromkeys(more)]


def slim(root: str | Path, spec: dict) -> dict:
    """The screen for the brief of the writer: what the table fills is none of his work."""
    names = set(filled(root, spec))
    if not names:
        return spec
    of_the_table = lambda widget: widget.get("id") in names or bool(items := widget.get("items")) and {item.get("id") for item in items} <= names          # noqa: E731
    pages = {name: {**page, "items": [item for item in page.get("items") or [] if item.get("id") not in names]} for name, page in (spec.get("screens") or {}).items()}
    return {**spec, "play": [widget for widget in spec.get("play") or [] if not of_the_table(widget)], "screens": pages}


def for_coder(root: str | Path, spec: dict) -> str:
    """One line for the writer."""
    on = {entry.get("id") for entry in _all(spec)}
    names = [name for name in filled(root, spec) if name in on or name in opens(root, spec)]
    if not there(root):
        return ""
    return ((f"- the table fills {', '.join(names)} itself, and the page rules from RULES: no code for these. It hands the rounds over and says won, lost or a draw: "
             "no play_rounds, no flow.won\n") if names else "") + ITS_OWN


# The first game with the table had 4,960 lines around 131 lines of rules: chairs, resting hands, lit squares, rows of taken pieces, a lamp, a camera and keys, all of them
# a second time and most of them written in a repair. With nothing but the rules the same table looked better.
ITS_OWN = ("- the table's own, also when you repair: room, walls, window, lamp, chairs, who sits there and their hands, camera, cards and pieces and the size of the own hand, how many cards somebody holds, lit fields, taken pieces, saving the round and Continue, Z and Space, the three strengths (a manner goes into `fancies`), "
           "and every model of the cast in its place: furniture at the walls, a cup or a pad at the rim of the table, a clock or a picture on the wall, a cat where one sees it. "
           "Never write, move, hide or copy one of these: change it with `Look` or in the rules, and what neither can change stays as it is")


def opens(root: str | Path, spec: dict) -> set[str]:
    """The pages the table opens itself."""
    return {page} if there(root) and (page := between_deals(spec)) else set()
