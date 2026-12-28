"""The short page: what somebody reads in about a minute before they say "Yes, build it".

The full template has thousands of words, because the AIs that build the game read it. Nobody else does, and a yes to
something unread is worth nothing. So the page opens with this: the idea, what one does, how the whole game ends, how long
it takes and what is saved, what is different from what they asked for, what is missing by name, and the few decisions of
DEX that change the game most. Every part of the full template stands under it as one closed line and opens to all of it.

Everything here is made from fields that are there. No AI, no files, no state. Whole sentences only: a long field gives
its first one, never half of one. The words of the page are counted, and what finds no room is named and one click away.
"""

from __future__ import annotations

import functools
import hashlib
import re
from typing import Any, Iterable

import game_kinds
import game_saves
import game_template
import standards
import stock_check
import table_game
from short_answers import yes_or_no

WORDS = 300             # the whole page as it opens, headings and closed lines too: about a minute
FIXED = 35              # of them: the sentence on top, the headings and the switch, which the page itself writes
MOST_STEPS, FEWEST_STEPS = 6, 3
MOST_DECIDED = 3
FOR_STEPS = 64          # words the steps may take before the others had their turn
FOR_GOAL = 54           # words for how one battle and the whole war are won
LONG = 18               # words; a longer sentence may end at its colon
LONGEST = 48            # words; a single sentence that goes on for longer is cut at a comma, or it fills the page alone
LONGEST_DECISION = 26   # words; a longer one is read in its part, not here
MISSING_HERE = (stock_check.MODELS, stock_check.SOUNDS)

# ---------------------------------------------------------------------------
# Whole sentences
# ---------------------------------------------------------------------------

_END = re.compile(r"[.!?]+[\"'\u201c\u201d\u00bb)]*(?=\s+[\"'\u201e\u201c\u00ab(]?[A-Z\u00c0-\u00dd0-9]|\s*$)")
_NO_END = re.compile(r"(?:\b(?:e\.g|i\.e|etc|approx|vs|mr|mrs|ms|dr|st|no|nr|ca|bzw|evtl|ggf|usw|z\. ?b|d\. ?h|u\. ?a)|\b[A-Za-z]|\b(?:im|am|der|die|das|dem|den|zum|zur|ab) \d{1,2})\.$", re.I)


def count(text: str) -> int:
    return len(str(text or "").split())


def sentences(text: str) -> list[str]:
    """The sentences of a text. "z. B.", "approx." and "im 3. Kapitel" do not end one."""
    text, out, start = " ".join(str(text or "").split()), [], 0
    for found in _END.finditer(text):
        if found.end() < len(text) and found[0] == "." and _NO_END.search(text[start:found.end()]):
            continue
        out.append(text[start:found.end()].strip())
        start = found.end()
    if text[start:].strip():
        out.append(text[start:].strip())
    return out


def first(text: str, *, colon: bool = True) -> str:
    """The first whole sentence. One that goes on for long behind a colon ends there: "Click a piece: all squares ..."."""
    line = (sentences(text) or [""])[0]
    before, dots, _after = line.partition(": ")
    if colon and dots and count(line) > LONG and count(before) >= 3:
        line = before
    return _ended(line)


def _ended(line: str) -> str:
    return line if not line or line.endswith((".", "!", "?", ":", '"', "\u201c", "\u201d", "\u2026")) else line + "."


def _bounded(line: str) -> str:
    """Somebody may write one sentence without an end: then it stops at the last comma that fits."""
    if count(line) <= LONGEST:
        return line
    words = " ".join(line.split()[:LONGEST])
    return (words[:words.rfind(",")] if words.rfind(",") > len(words) / 2 else words).rstrip(" ,;:") + " \u2026"


def _all_of(text: str) -> list[str]:
    return [_ended(line) for line in sentences(text)]


# ---------------------------------------------------------------------------
# What DEX decided alone and how much it changes the game
# ---------------------------------------------------------------------------

# How much a question is about the game as a whole. English and German, because the AI writes in the language of the talk.
_MATTERS = tuple((points, re.compile(words, re.I)) for points, words in (
    (6, r"\bhow long (?:is|it|does|will)\b|\blasts?\b|\bwie lange?\b|\bdauert\b"),
    (6, r"\b(?:can you lose|lose|lost|caught|fall|dies?|goes wrong|run out|verlier\w*|verloren|erwischt|f\u00e4llst|stirb\w*|schiefgeht)\b"),
    (5, r"\b(?:strong|strength|hard(?:er)?|difficult\w*|schwer\w*|stark|st\u00e4rken?)\b"),
    (4, r"\b(?:different ways|go on for ever|after the \w+|verschieden\w* enden)\b"),
    (4, r"\b(?:play(?:ing)? against|who plays|gegen wen|wer spielt)\b"),
    (4, r"\b(?:how big|how many|which (?:\w+ )?(?:places|lands|maps|cards|poker|animals)|welche orte|wie viele|wie gro\u00df)\b"),
    (4, r"\b(?:see the (?:game|battle)|do you see yourself|von wo)\b"),
    (3, r"\b(?:money|chips|coins|geld|clock|time limit)\b"),
    (-3, r"\b(?:at every|at each|every (?:strength|time)|bei jede[rmn]?)\b"),
    (2, r"\b(?:what happens|what does it cost|was passiert|was kostet|can you)\b"),
    (-9, r"\b(?:is there a goal|when have you won|main task|save|saved|remember\w*|merkt|speicher\w*|gibt es ein ziel)\b"),     # the page says that anyway
    (-9, r"\b(?:called|working name|the name|hei\u00dft|music|musik|hear|h\u00f6rst|sound|trailer|colou?rs?|farben?|look(?:s)? like|look (?:cozy|good)|does the \w+ look|aussieht|sieht|aussehen|made with|bevy|gebaut|"
         r"realistic|style)\b"),
))


def _weight(row: dict) -> float:
    asked, whole = row["question"], f"{row['question']} {row['answer']}"
    return sum(points for points, words in _MATTERS if words.search(asked)) + sum(points / 3 for points, words in _MATTERS if points > 0 and words.search(row["answer"])) - count(whole) / 5


_THAT_IS_IT = re.compile(r"^\W*(?:no|nope|nothing|nein|nichts)\b.{0,12}\b(?:that'?s|it'?s|das ist|passt|is|so)\b.{0,30}$", re.I)


def agreed(messages: Iterable[dict]) -> str:
    """What DEX told them right before a yes or a "Nothing, that's my game": these decisions are theirs too by now."""
    out, before = [], ""
    for message in messages:
        text = str(message.get("text") or "")
        if message.get("role") == "assistant":
            before += f" {text} {message.get('ask') or ''}" if message.get("topic") != "stage" else ""
        else:
            if yes_or_no(text) or _THAT_IS_IT.match(text.replace("\u2019", "'")):
                out.append(before)
            before = ""
    return " ".join(out)


def _words(text: str) -> set[str]:
    return set(game_template.key_words(text)) | set(re.findall(r"\d[\d.,]*\d|\d", str(text)))


def _covers(words: set[str], line: str, share: float) -> bool:
    """Whether that much of a line is said already."""
    mine = _words(line)
    return bool(mine) and len(mine & words) / len(mine) >= share


def _topic(row: dict) -> int:
    """Losing, how strong, how big ...: three decisions about losing tell less than one about each."""
    return next((index for index, (points, words) in enumerate(_MATTERS) if points > 2 and words.search(row["question"])), -1)


def decided(template: dict, smaller: list[dict], messages: Iterable[dict], shown: str) -> list[dict]:
    """The decisions DEX made alone, what changes the game most first. ``shown`` is what the page says already."""
    told = {row["asked"].lower() for row in smaller}
    theirs, page = _words(agreed(messages)), {word[:4] for word in _words(shown)}
    rows = [row for row in _own_decisions(template) if row["question"].lower() not in told
            and count(f"{row['question']} {row['answer']}") <= LONGEST_DECISION and not _covers(page, " ".join({word[:4] for word in _words(row["answer"])}), 0.75) and not _covers(theirs, row["answer"], 0.75)]
    out: list[dict] = []
    for least in (1, -4):                   # whoever decided forty things alone shows at least one of them
        for row in sorted(rows, key=_weight, reverse=True):
            if _weight(row) > least and _topic(row) not in [_topic(other) for other in out if _topic(other) >= 0] and not any(
                    _covers(_words(" ".join(said(other))), row["answer"], 0.5) or _covers(_words(" ".join(said(row))), other["answer"], 0.5) for other in out):
                out.append(row)
        if out:
            break
    return out


def _own_decisions(template: dict) -> list[dict]:
    return [row for row in template["choices"]["items"] if row["by"] != "you" and row["question"] not in MISSING_HERE]


def said(row: dict) -> tuple[str, str]:
    """A decision as (its question, the answer as a sentence). "When you fall: when you fall, you ..." says it once."""
    question, answer = row["question"].strip().rstrip(" .:"), row["answer"].strip()
    return "" if answer.lower().startswith(question.lower()) else question, answer if answer.endswith((".", "!", "?")) else answer + "."


# ---------------------------------------------------------------------------
# One line for each part of the full template
# ---------------------------------------------------------------------------

_COUNTS = {"world": "maps", "cast": "items", "features": "items", "sound": "effects", "trailer": "moments", "limits": "items", "choices": "items"}


def few(key: str, template: dict) -> str:
    """How many things wait behind a closed line, where that tells something."""
    return str(len(template[key][_COUNTS[key]]) or "") if key in _COUNTS else ""


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------

def _beginnings(text: str) -> set[str]:
    """Words without their endings: "springt" and "Springen" are one."""
    return {word[:5] for word in _words(text)}


_THE = re.compile(r"\b(?:the|that|this|these|der|die|das|den|dem|diese\w*)\s+(?:\w+\s+)?(\w{4,})", re.I)


# "Fight through the wolves side by side, dodge their nets when you fly, and stay ...": the first of several things to do.
# Not "Use your chips to buy slot machines, blackjack ...", and not "... and look, where the food is".
_ONE_THING = re.compile(r"^(?!(?:when|if|at|in|on|after|before|while|as|with)\b)((?:[^\s,:;.]+ ){5,}[^\s,:;.]+), (?!(?:and|or|but|so|then|before|after|until|where|who|whom|which|that|because|when|while|if|as|how|what|with|one|the|an?|your|their)\b)"
                        r"(?:[^\s,]+ ){3,}[^\s,]+(?:,| and\b)", re.I)
_AGAIN = re.compile(r"^(?:repeat|and so on|wiederhol\w*|und so weiter)\b", re.I)


def _versions(step: str) -> list[str]:
    """A step in short, as its first sentence and whole."""
    lines = _all_of(step)
    begins = _ONE_THING.match(lines[0]) if lines else None
    out = list(dict.fromkeys(_bounded(line) for line in (first(step), begins and begins[1] + ".", lines[0], " ".join(lines[:2]), " ".join(lines)) if line)) if lines else []
    return [line for line in out if count(line) > 4] or out         # "Talk to the person." tells nobody anything


@functools.lru_cache(maxsize=256)
def _pick_steps(steps: tuple[str, ...], room: int, cares: tuple[tuple[str, float], ...], known: str) -> tuple[str, ...]:
    """As many steps as fit, in their order: those with what the person spoke of and what the game is about. One often speaks
    of the one before, so they rather stand side by side, and "the lit square" needs the sentence that lit it."""
    bits = {word: 1 << index for index, (word, _worth) in enumerate(cares)}
    worth = [value for _word, value in cares]
    parts = [_versions(step) for step in steps]
    begins = [[_beginnings(line) for line in lines] for lines in parts]
    has = [[sum(bits.get(word, 0) for word in words) for words in rows] for rows in begins]
    spoken = [_beginnings(step) for step in steps]
    speaks_of = [[{word[:5].lower() for word in _THE.findall(line)} & set().union(*spoken[:at]) - _beginnings(known) for line in lines] for at, lines in enumerate(parts)]
    # "Talk to the person." and "Repeat until ..." tell little, and a step that ends at its colon stops before its point.
    minus = [[0.6 * max(0, 7 - count(line)) * (len(lines) > 1) + (0 if _all_of(steps[at])[0].startswith(line.rstrip(".") + (".", "")[line[-1:] != "."]) else 1) + 5 * bool(_AGAIN.match(line)) for line in lines] for at, lines in enumerate(parts)]
    best: list[Any] = [None, None]          # the best that fits, the shortest of all

    def go(at: int, chosen: tuple[tuple[int, int], ...], words: int, seen: int, there: frozenset[str], value: float) -> None:
        if at == len(steps):
            if len(chosen) < min(FEWEST_STEPS, len(steps)):
                return
            total = value + sum(worth[index] for index in range(len(worth)) if seen >> index & 1) - words / 50
            if words <= room and (best[0] is None or total > best[0][0]):
                best[0] = (total, chosen)
            if best[1] is None or words < best[1][0]:
                best[1] = (words, chosen)
            return
        go(at + 1, chosen, words, seen, there, value)
        for version, line in enumerate(parts[at]):
            more = words + count(line)
            if more > room and version:
                break
            lost = len(speaks_of[at][version] - there)
            go(at + 1, (*chosen, (at, version)), more, seen | has[at][version], there | begins[at][version],
               value + 2 + (0.8 if not at else 0) + (0.5 if chosen and chosen[-1][0] == at - 1 else 0) - 1.5 * lost - minus[at][version])

    go(0, (), 0, 0, frozenset(), 0.0)
    return tuple(parts[at][version] for at, version in (best[0] or best[1] or (0, ()))[1])


def _cares(t: dict, messages: list[dict]) -> tuple[tuple[str, float], ...]:
    """What the game is about, word by word: what they said themselves counts most, then the idea and how it is won."""
    out: dict[str, float] = {}
    for text, value in ((t["idea"]["pitch"], 0.5), (t["idea"]["one_line"], 0.6), (t["play"]["win"], 1.0), (" ".join(_goal(t)[1]), 0.6), (" ".join(_theirs(messages)), 1.4)):
        out.update(dict.fromkeys(sorted(_beginnings(text)), value))
    return tuple(out.items())


def _theirs(messages: Iterable[dict]) -> list[str]:
    return [str(message.get("text") or "").replace("\u2019", "'") for message in messages if message.get("role") == "user" and not message.get("topic")]


# "The war is won when all three battles are won": the sentence that ends the whole game and not one round of it.
_ALL_WON = re.compile(r"\b(?:war is won|(?:whole )?game (?:ends|is (?:won|over|yours))|(?:whole )?round ends|wins? the (?:game|war)|spiel (?:ist |hast du )?(?:damit )?(?:geschafft|gewonnen|zu ende|endet)|"
                      r"(?:hat|haben|gewinnst|gewinnt) (?:du )?das (?:ganze )?spiel)\b", re.I)
_NEEDS = re.compile(r"\b(?:needs?|costs?|takes|braucht|kostet|kosten|dauert)\b", re.I)
_GOES_BACK = re.compile(r"^(?:then|that|this|it|he|she|they|dann|danach|damit|das|er|sie|wer (?:ihn|sie|es))\b", re.I)


def _goal(t: dict) -> tuple[str, list[str]]:
    """How the whole game ends: (what stands before it, the sentences)."""
    have = t.get("kind") or {}
    if have.get("ending") and not game_kinds.loses(t):      # a story: the picture it closes with, and not that there is one ending
        return "How it ends", [_bounded(line) for line in _all_of(have["ending"])[-1:]]
    lines = _all_of(t["play"]["win"])
    if not lines:
        return ("How it ends", [_bounded(line) for line in _all_of(have["ending"])[-1:]]) if have.get("ending") else ("", [])
    out, end = lines[:1], next((index for index, line in enumerate(lines) if index and _ALL_WON.search(line)), 0)
    if end and not _ALL_WON.search(lines[0]):
        last = lines[max(1, end - 1):end + 1] if _GOES_BACK.search(lines[end]) else lines[end:end + 1]
        out = [*out, *last] if count(" ".join([*out, *last])) <= FOR_GOAL else last if count(" ".join(last)) <= FOR_GOAL else out
    elif len(lines) > 1 and _NEEDS.search(lines[1]) and count(" ".join(lines[:2])) <= FOR_GOAL * 2 / 3:
        out = lines[:2]
    return "The goal", [_bounded(line) for line in out]


_NUMBERS = {word: number for number, words in enumerate(("four vier", "five fünf", "six sechs", "seven sieben", "eight acht", "nine neun", "ten zehn", "eleven elf", "twelve zwölf"), 4) for word in words.split()}
_TIME = re.compile(rf"\b(\d+|{'|'.join(_NUMBERS)}|fifteen|twenty|thirty|zwanzig|half an|eine halbe|an|one|eine)[ -](?:(minute|minuten|minutes)|hours?|stunden?)\b", re.I)
_OF_THE_GAME = re.compile(r"\b(?:whole|in all|altogether|story|game|round|battle|match|season|day|night|sun|insgesamt|ganze\w*|spiel|geschichte|runde|schlacht|sonne|nacht|tag|jahreszeit)\b", re.I)
_HOW_LONG = re.compile(r"\bhow long (?:is|does|will) (?:it|the|a|one)\b|\bhow long it\b|\bhow does one (?:round|game|day)\b|\bwie lange? (?:dauert|ist|geht)\b|\bwann spielt\b|\bwhen is (?:a|the) \w+ (?:lost|over|won)\b|\bwann ist (?:eine?|das|die|der) \w+ (?:gewonnen|verloren|vorbei|zu ende)\b", re.I)
_SAVES = re.compile(r"\b(?:no|kein\w*) (?:\w+ )?(?:sav(?:e|es|ing)|speicher\w*)\b", re.I)
_NO_CLOCK = re.compile(r"^(?:no clock|no time limit|keine uhr|kein zeitlimit)\b", re.I)


def _takes_time(text: str) -> bool:
    """Whether a text says how long the game goes, and not that a sheep is hungry every three minutes."""
    return any(not found[2] or int(_NUMBERS.get(found[1].lower(), found[1] if found[1].isdigit() else 15)) > 3 for found in _TIME.finditer(text)) and bool(_OF_THE_GAME.search(text))


def _good_to_know(t: dict, goal: str) -> list[str]:
    """How long it takes and what is saved: nobody asks for it, and everybody wants to have known it."""
    out, limits = [], t["limits"]["items"]
    long = [line for text in (t["play"]["win"], t["play"]["lose"], (t.get("kind") or {}).get("ending") or "") for line in _all_of(text) if _takes_time(line)]
    long += [" ".join(part for part in (f"{row['question'].strip().rstrip('?.: ')}{'?' if '?' in row['question'] else ':'}", _ended(row["answer"].strip()))) for row in t["choices"]["items"]
             if _HOW_LONG.search(row["question"]) and _takes_time(f"{row['question']} {row['answer']}")]
    long += [line for text in limits if _NO_CLOCK.search(text) for line in _all_of(text)[:1]]
    if long and not _takes_time(goal):
        out.append(min(long[:3], key=count))
    saves = next(((text, found) for text in limits if (found := _SAVES.search(text))), None)
    if itself := t["play"]["loop"] and game_saves.line(t):       # a limit from before says something else, and it is over
        out.append(itself)
    elif saves:
        text = re.split(r"[.,:;](?:\s|$)", saves[0][saves[1].start():])[0]        # what is remembered instead stands in its part
        out.append(_ended(text[:1].upper() + text[1:]))
    elif t["play"]["loop"] and table_game.builds(t):
        out.append(table_game.GOES_ON)
    elif t["play"]["loop"]:                 # nobody spoke of it, and it is the same for every game in rounds
        out.append(standards.wish("save_game")["now"])
    return [_bounded(line) for line in out]


# What is not there at all matters more than what only looks a little simpler, and with whom one plays matters always.
_NOT_THERE = re.compile(r"\b(?:instead|without|no|not|nobody|never|cannot|can't|none|only|alone|later|after this|flat|play money|kein\w*|ohne|statt|nicht|nie|niemand|nur|allein|sp\u00e4ter|flach)\b", re.I)
_ONLY_LOOKS = re.compile(r"\b(?:simpler|shapes?|looks? (?:real\w*|like|a little)|plainer|nearest model|einfacher\w*|geformt|echt|\u00e4hnlichste)\b", re.I)
_WITH_WHOM = re.compile(r"\b(?:brother|sister|friends?|kids?|children|dad|mum|mom|father|mother|wife|husband|family|people|players|together|bruder|schwester|freunde?\w*|kinder\w*|papa|mama|vater|mutter|frau|mann|familie|leute\w*|zusammen)\b", re.I)
_MUST = re.compile(r"\b(?:must|has to|have to|had to|needs to|really|lame|muss|m\u00fcssen|unbedingt|witz)\b|\bwhy (?:can'?t|no|not)\b|\bwarum (?:kein|nicht|geht)", re.I)
_ASKS = re.compile(r"\b(?:should|soll\w*)\b|\?|\bcan (?:i|we|they|my)\b|\bkann (?:ich|man|mein\w*)\b", re.I)
# DEX found these itself, mostly beside a line of theirs
_NOT_THEIR_WORDS = frozenset([*(wish.asked for wish in standards.WISHES), *(kind["row"]["asked"] for kind in game_kinds.kinds() if kind.get("row"))])
_NEAREST = re.compile(r"^It is played by the nearest model I have\b")
# DEX said this until the casino had room for all of them, and older talks still hold it.
_SAID_BEFORE = {"One hall with two or three games, for play money only.": "One hall with a few games in it, for play money only."}


def _insists(asked: str, theirs: list[str]) -> float:
    """How much they want it: "it must jump, that is the point" weighs more than a word in passing."""
    words = _beginnings(asked)
    most = [text for text in theirs if words and len(words & _beginnings(text)) >= len(words) / 2]
    about = [line for text in theirs for line in re.split(r"[.!?]\s", text) if words and len(words & _beginnings(line)) >= len(words) / 3]
    return 3 * any(map(_MUST.search, about)) + any(map(_ASKS.search, most)) + (len(most) > 1)


def _differences(t: dict, smaller: Iterable[dict], messages: Iterable[dict] = (), before: Iterable[str] | None = None) -> list[dict]:
    """What got smaller, the most important first and nothing twice. What is new since they read it stands on top."""
    theirs, out = _theirs(messages), []
    bodies = " ".join(f"{item['name']} {item['look']}" for item in t["cast"]["items"] if not stock_check.unseen(item))
    for row in smaller:
        now = _SAID_BEFORE.get(row["now"], row["now"])
        if row["asked"] in MISSING_HERE or _NEAREST.search(now) and not _words(row["asked"]) & _words(bodies):      # nobody needs a model of somebody who is never seen
            continue
        row = {"asked": row["asked"][:1].upper() + row["asked"][1:], "now": _bounded(first(now, colon=False)), "whole": now}
        again = any(_covers(_beginnings(f"{other['asked']} {other['now']}"), " ".join(_beginnings(row["asked"])), 0.6) for other in out)
        row["weight"] = 2 * bool(_NOT_THERE.search(row["whole"])) - 2 * bool(_ONLY_LOOKS.search(f"{row['asked']} {row['now']}")) + 4 * bool(_WITH_WHOM.search(row["asked"])) \
            + _insists(row["asked"], theirs) - 3 * (again or row["asked"] in _NOT_THEIR_WORDS) - count(row["now"]) / 40 + 20 * (before is not None and _is_new(row, before))
        out.append(row)
    return sorted(out, key=lambda row: -row["weight"])


def _is_new(row: dict, before: Iterable[str]) -> bool:
    return _mark(f"{row['asked']} {row['whole']}") not in before


def _name(asked: str) -> str:
    """A wish in a few words, for the line that says what else is in it."""
    before, dots, after = asked.partition(": ")
    if dots and count(after) < 7:           # "Look like these pictures: five different places"
        return after[:1].upper() + after[1:]
    words = re.split(r"(?<=\w)[,;:(.]", asked)[0].split()
    if len(words) > 6 and (short := next((words[:at] for at in range(3, 7) if words[at].lower() in ("who", "that", "where", "which", "when", "wo", "wenn")), None)):
        return " ".join(short)
    return " ".join(words) if len(words) < 8 else " ".join(words[:5]) + " \u2026"


def _missing(t: dict, smaller: Iterable[dict], stock: dict | None) -> list[dict]:
    """The models and sounds that nobody has here, by name: the heart of the game may be among them."""
    told = [{"asked": row["asked"], "now": row["now"], "few": stock_check.named(row["now"])} for row in smaller if row["asked"] in MISSING_HERE]
    if stock:
        found = [{**all_of_them, "few": stock_check.named(some["now"])} for all_of_them, some in zip(stock_check.rows(t, stock, most=99), stock_check.rows(t, stock))]
        told = found + [row for row in told if row["asked"] == stock_check.SOUNDS and not stock["silent"]]      # the sounds changed and are being looked for
    return [{"asked": row["asked"], "now": row["now"], "what": what, "title": (f"No {'recording' if what == 'sounds' else 'model'} for {row['few']}." if row["few"] else row["now"])}
            for row in told for what in ("sounds" if row["asked"] == stock_check.SOUNDS else "models",)]


def make(template: dict, *, sections: list[dict], smaller: list[dict] = (), messages: Iterable[dict] = (), pictures: int = 0,
         name: str = "", before: dict[str, list[str]] | None = None, stock: dict | None = None) -> dict:
    """The short page of a game. ``sections`` as the page shows them, ``smaller`` what the person was told is different,
    ``pictures`` how many pictures it can show; without one the look is a line of colours. ``before``: what they saw last, see
    ``seen``. ``stock``: what stock_check found, when it is about this very game."""
    t, messages, saw = game_template.filled(template), list(messages), (before or {}).get("short")
    parts = {section["key"]: few(section["key"], t) for section in sections}
    idea = [_bounded(line) for line in (first(t["idea"]["one_line"], colon=False), *sentences(t["idea"]["pitch"])[:3]) if line]
    (label, ends), rows, missing = _goal(t), _differences(t, smaller, messages, saw), _missing(t, smaller, stock)
    goal = " ".join(ends)
    good = _good_to_know(t, goal)
    cares, steps = _cares(t, messages), tuple(step for step in t["play"]["loop"][:MOST_STEPS] if step.strip())
    known = " ".join([*idea[:1], goal])
    colours = [] if pictures else [colour for colour in t["look"]["palette"] if count(colour["name"]) <= 3][:4] or t["look"]["palette"][:3]
    look = first(t["look"]["style"]) if not pictures and not colours else ""
    choices = decided(t, list(smaller), messages, " ".join([*idea[:1], *(first(step) for step in steps), goal, *good, *(f"{row['asked']} {row['now']}" for row in rows)]))

    room = WORDS - FIXED - count(name or t["idea"]["name"]) - sum(count(f"{section['title']} {parts[section['key']]}") for section in sections)
    room -= count(" ".join([*idea[:1], *good])) + (3 if good else 0) + count(f"{label} {goal}") + sum(count(colour["name"]) for colour in colours) + count(look) + sum(count(row["title"]) for row in missing)

    def row_price(row: dict) -> int:
        return count(f"{row['asked']} {row['now']}")

    def choice_price(row: dict) -> int:
        return count(" ".join(said(row))) + 1

    def folded() -> int:
        return sum(count(_name(row["asked"])) for row in rows if row not in whole) + (3 if len(whole) < len(rows) else 0)

    def used() -> int:
        return sum(map(count, some)) + sum(map(row_price, whole)) + folded() + sum(map(choice_price, picked)) + (3 if choices else 0)

    whole: list[dict] = [row for index, row in enumerate(rows[:2]) if row_price(row) <= LONGEST + 12 and (not index or row["weight"] >= 2)]
    some: tuple[str, ...] = ()
    picked: list[dict] = []
    least = min(map(choice_price, choices[:2]), default=0)      # one decision has its place, whatever the steps would like
    some = _pick_steps(steps, min(FOR_STEPS, room - used() - least), cares, known)
    for kind, price, chosen, most in ((choices[:2], choice_price, picked, 1), (rows, row_price, whole, len(rows)), (choices, choice_price, picked, MOST_DECIDED)):
        for row in kind:                    # whole rows while there is room; one that is too long makes way for a shorter one behind it
            if row not in chosen and len(chosen) < most:
                chosen.append(row)
                if used() > room:
                    chosen.remove(row)
    some = _pick_steps(steps, sum(map(count, some)) + max(0, room - used()), cares, known)
    for line in idea[1:]:
        if count(line) <= room - used() and not _covers(_words(" ".join([idea[0], *some, goal])), line, 0.6):
            idea = [idea[0], line]
            break
    else:
        idea = idea[:1]
    shown = [row for row in rows if row in whole]
    for row in shown:                       # what is left of the minute goes to second sentences
        if row["whole"] != row["now"] and count(row["whole"]) <= LONGEST and count(row["whole"]) - count(row["now"]) <= room - used():
            row["now"] = _ended(row["whole"])
    also, taken = [row for row in rows if row not in whole], [row for row in choices if row in picked]
    out = {
        "idea": idea, "steps": list(some), "goal": {"label": label, "text": goal} if goal else None, "good": good, "colours": colours, "look": look,
        "smaller": [{"asked": row["asked"], "now": row["now"]} for row in shown], "also": [{"asked": row["asked"], "now": row["whole"]} for row in also], "names": [_name(row["asked"]) for row in also],
        "missing": missing,
        "decided": [{**dict(zip(("question", "answer"), said(row))), "about": row["question"].strip().rstrip(" .:")} for row in taken],
        "left": max(0, len(_own_decisions(t)) - len(taken)) if any(section["key"] == "choices" for section in sections) else 0,
        "parts": parts,
    }
    if saw is not None:
        fresh = {key: [index for index, line in enumerate(texts) if _news(line, saw)] for key, texts in {"idea": idea, "steps": some, "goal": ends, "good": good}.items()}
        out["new"] = {**fresh, "smaller": [index for index, row in enumerate(shown) if _is_new(row, saw)], "also": [index for index, row in enumerate(also) if _is_new(row, saw)],
                      "missing": [index for index, row in enumerate(missing) if _mark(row["now"]) not in saw], "decided": [index for index, row in enumerate(taken) if _mark(" ".join(said(row))) not in saw]}
    return out


# ---------------------------------------------------------------------------
# What is new since they read it last
# ---------------------------------------------------------------------------

def _mark(line: Any) -> str:
    text = re.sub(r"^\s*\d{1,2}\.\s+|(?<=, part )\d+|(?<=, step )\d+", "", str(line))       # a step that only moved is no new one
    return hashlib.sha1(" ".join(text.split()).lower().encode("utf-8")).hexdigest()[:10]


def _news(line: str, saw: Iterable[str]) -> bool:
    """Whether a text of the page has a sentence that was not there. Where it was cut does not matter."""
    return any(_mark(text) not in saw for text in _all_of(line))


def seen(template: dict, sections: list[dict], smaller: list[dict] = (), stock: dict | None = None) -> dict[str, list[str]]:
    """The template as somebody has it in front of them, small enough to keep: part -> its lines, and "short" what may stand on the short page."""
    t = game_template.filled(template)
    goal = " ".join(_goal(t)[1])
    texts = [t["idea"]["one_line"], t["idea"]["pitch"], *t["play"]["loop"], *(line for step in t["play"]["loop"] for line in _versions(step)), t["play"]["win"], t["play"]["lose"], (t.get("kind") or {}).get("ending") or "", goal,
             *_good_to_know(t, ""), *_good_to_know(t, goal)]
    short = [*(_bounded(line) for text in texts for line in _all_of(text)), *(line for text in texts for line in _all_of(text)), *(f"{row['asked']} {row['whole']}" for row in _differences(t, smaller)),
             *(row["now"] for row in _missing(t, smaller, stock)), *(" ".join(said(row)) for row in t["choices"]["items"])]
    return {**{section["key"]: [_mark(line) for line in section["lines"]] for section in sections}, "short": list(dict.fromkeys(map(_mark, short)))}


def changed(sections: list[dict], before: dict[str, list[str]] | None) -> dict[str, list[int]]:
    """Which parts are different from what they saw: part -> its new lines. A part that only lost lines has no new ones."""
    out = {}
    for section in sections if before else ():
        old, now = before.get(section["key"], []), [_mark(line) for line in section["lines"]]
        if sorted(old) != sorted(now):
            out[section["key"]] = [index for index, mark in enumerate(now) if mark not in old]
    return out
