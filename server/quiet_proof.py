"""What the end of a round proves in a game of turns, days or chapters (quiet_play.py).

"After each round exactly one player gets one mark" can be counted once two deals were played to their end, and "the game ends as
soon as somebody has three marks" once a whole game was. The rules here look at the ends of the rounds and of the deals, days or
chapters inside them, and only at those that were really played. They say "yes" with the numbers that show it, or nothing at all:
then the check goes on to round_proof.py like in any other game.

``case`` is round_proof.Case. A rule answers ("yes", the words) or None.
"""

from __future__ import annotations

import re
from typing import Any, Iterator

import build_agents
import quiet_play
from round_facts import ENDED, NUMBERS, change_words, is_clock, number, said, some, stem, stems, told, words

_PARTS = r"(?:round|deal|hand|day|chapter|match|night|week|turn|trick|game|level)"
_COUNT = r"(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)"
_EACH = re.compile(rf"\b(?:after|at the end of|in|for|with) (?:each|every) {_PARTS}\b", re.I)
_GETS = re.compile(rf"\b(?:gets?|earns?|receives?|gains?|loses?|pays?|wins?)(?: exactly| only)? {_COUNT} ((?:\w+ )?\w+)", re.I)
_STOPS = re.compile(rf"\b(?:the |a |whole )*({_PARTS}) (?:stops|ends|is over|is finished)\b(?: at once)? (?:as soon as|when|once|if) (.+)", re.I)
_NAMES = re.compile(r"\b(names|shows|says|tells|announces|displays|reads)\b", re.I)
_CHOSEN = re.compile(r"\b(?:can|may) (?:be )?(?:chosen?|choose|picked|pick|set|selected?)\b|\byou (?:choose|pick|select)\b", re.I)
_NONE = some("without none nobody empty zero") | {"no", "not", "never", "out", "without", "none"}
_SMALL = some("exactly only one two three player somebody someone anybody has have had is left after before each every that and nobody no")
_FILL = some("sometimes several over round your you on right left they them this these it its does do did is are be will can too also but or while when")
_FORMS = [frozenset(map(stem, line.split())) for line in ("take takes took taken", "draw draws drew drawn", "give gives gave given", "win wins won", "lose loses lost",
          "choose chooses chose chosen", "throw throws threw thrown", "hide hides hid hidden", "lay lays laid", "break breaks broke broken", "steal steals stole stolen",
          "pay pays paid", "buy buys bought", "sell sells sold", "find finds found", "grow grows grew grown", "swap swaps swapped", "leave leaves left")]
_LEFT = some("left remaining deck draw pile price cost")
NEAR = 1.7                  # what belongs to the end of a deal comes this close to it


def _forms(word: str) -> frozenset[str]:
    """"draw" and "drawn" are one word."""
    return next((forms for forms in _FORMS if word in forms), frozenset({word}) if word else frozenset())


def _value(text: str) -> int:
    return int(text) if text.isdigit() else 1 if text.lower() in ("a", "an") else NUMBERS[text.lower()]


def _total(value: Any) -> float | None:
    if isinstance(value, tuple):
        found = [float(one) for one in value if re.fullmatch(r"-?\d+(\.\d+)?", str(one))]
        return sum(found) if found and len(found) == len(value) else None
    return float(value) if number(value) else None


def _most(value: Any) -> float | None:
    if isinstance(value, tuple):
        found = [float(one) for one in value if re.fullmatch(r"-?\d+(\.\d+)?", str(one))]
        return max(found) if found and len(found) == len(value) else None
    return float(value) if number(value) else None


def _ends(case: Any, kind: str = "") -> Iterator[tuple[float, float, dict]]:
    """(when it began, when it was over, the part) of every deal, day or chapter that was played to its end. "until" in the part: as long
    may be looked at what came of it, before a new game puts everything back."""
    for item in case.player.rounds:
        begun, parts = item.get("from", 0.0), item.get("parts") or []
        for number_of, part in enumerate(parts, 1):
            at = item.get("from", 0.0) + part["at"]
            if not kind or stem(kind) in (stem(part["what"]), "round", "deal", "hand"):
                over = item["result"] in ENDED and at > item.get("to", 1e9) - quiet_play.SAID_AFTER
                until = item["to"] + 0.4 if over else item.get("from", 0.0) + part.get("until", part["at"] + quiet_play.SAID_AFTER)
                if number_of < len(parts):      # a mark may land late, when the next cards are dealt already
                    until = max(until, item.get("from", 0.0) + parts[number_of]["at"] - NEAR - 0.2)
                yield begun, at, {**part, "until": until}
            begun = at


def _naming(case: Any, thing: frozenset[str]) -> list[str]:
    """The facts whose own name has one of these words, the plainest first."""
    found = [key for key in case.log.series if not is_clock(key) and key.count("/") < 2 and stems(key.replace("/count", "")) & thing]
    each = {key for key in found if any(isinstance(value, tuple) and len(value) > 1 for _at, value in case.log.series[key])}     # one number for every player
    return sorted(found, key=lambda key: (key not in each, len(stems(key) - thing), len(key)))


def each_part_counts(case: Any) -> tuple[str, str] | None:
    """"After each round exactly one player gets one mark": the sum of all marks rises by one, every time."""
    gets = _GETS.search(case.text)
    if not gets or not _EACH.search(case.text):
        return None
    many, thing = _value(gets[1]), stems(gets[2]) - _SMALL
    ends = list(_ends(case))
    for key in _naming(case, thing) if len(ends) >= 2 else ():
        steps = []
        for _begun, at, part in ends:
            before, after = (_total(case.log.value(key, when)) for when in (at - NEAR, part["until"]))
            steps.append(None if before is None or after is None else after - before)
        if steps.count(None) <= len(steps) // 3 and len([step for step in steps if step is not None]) >= 2 and all(step in (None, many, -many) for step in steps):
            return "yes", f"{len(ends)} were played to the end, and each time {said(key)} changed by {many} in all, at last to {told(case.log.value(key, ends[-1][2]["until"]))}."
    return None


def ends_with_a_number(case: Any) -> tuple[str, str] | None:
    """"The game ends as soon as somebody has three marks, and a new game starts with no marks"."""
    stops = _STOPS.search(case.text)
    if not stops:
        return None
    first, _comma, rest = stops[2].partition(",")
    wants = re.search(rf"\b{_COUNT} (\w+)", first, re.I)
    if not wants or wants[1].lower() in ("a", "an"):
        return None
    many, thing = _value(wants[1]), stems(wants[2]) - _SMALL
    ended = [item for item in case.player.rounds if item["result"] in ENDED]
    for key in _naming(case, thing) if ended and thing else ():
        for item in ended:
            line = case.log.between(key, item["from"], item["to"] + 0.5)
            tops = [(at, _most(value)) for at, value in line if _most(value) is not None]
            if not tops or tops[-1][1] != many or any(top >= many for _at, top in tops[:-1]) or tops[-1][0] < item["to"] - 8:
                continue
            words_of = f"The game was over with {said(key)} at {told(line[-1][1])}, and never before had anybody {many}."
            if re.search(r"\b(new|next) (game|match|round)\b.*\b(no|zero|0|without)\b", rest, re.I):
                fresh = next((value for at, value in case.log.between(key, item["to"], 1e9) if _most(value) == 0), None)
                if fresh is None:
                    return None
                words_of += f" In the next game it stood at {told(fresh)}."
            return "yes", words_of
    return None


def stops_when(case: Any) -> tuple[str, str] | None:
    """"The round stops as soon as a player has no red card left, and nobody draws after that"."""
    stops = _STOPS.search(case.text)
    ends = list(_ends(case, stops[1])) if stops else []
    if len(ends) < 2:
        return None
    first, _comma, rest = stops[2].partition(",")
    thing, none = stems(first) - _SMALL, bool({"no", "nobody", "none", "without"} & set(words(first)))
    if not thing:
        return None
    for key in case.log.series:
        named = set(words(key))
        if not thing <= stems(key) or is_clock(key) or none != bool(named & _NONE):
            continue
        seen = []
        for begun, at, _part in ends:
            line = [(when, value) for when, value in case.log.between(key, begun + NEAR, at + NEAR) if value not in (None, False, "", 0)]
            seen.append(line[0] if line and abs(line[0][0] - at) <= NEAR and case.log.value(key, at - NEAR - 0.1) in (None, False, "", 0) else None)
        if sum(one is not None for one in seen) < max(2, 0.7 * len(seen)):
            continue
        quiet = _nothing_after(case, rest, ends)
        if quiet is None:
            return None
        return "yes", f"At the end of {len(ends)} {ends[0][2]['what']}s: {said(key)} was {', '.join(told(one[1]) for one in seen[-3:] if one)} at that moment.{quiet}"
    return None


def _nothing_after(case: Any, rest: str, ends: list) -> str | None:
    """"and nobody draws after that": nothing of that kind was counted before the next one began. None: it was."""
    does = re.search(r"\bnobody (\w+)", rest, re.I)
    if not does:
        return "" if not rest.strip() else None
    word, looked = _forms(stem(does[1])), False
    for key, line in case.log.series.items():
        if not word & stems(key) or not any(number(value) for _at, value in line):
            continue
        looked = True
        for _begun, at, _part in ends:
            for when, value in case.log.between(key, at + 0.6, at + 4.0):
                old = case.log.value(key, when - 1e-6)
                if number(value) and number(old) and value > old:
                    return None
    return f" Nobody {does[1]} after that." if looked else None


def says_who(case: Any) -> tuple[str, str] | None:
    """"The table names the cardgame of this round": the name stood on the screen, and it is the one the game itself has."""
    if not _NAMES.search(case.text) or not re.search(rf"\b{_PARTS}\b", case.text, re.I):
        return None
    things = case.things
    for _begun, _at, part in _ends(case):
        key, _colon, who = (part.get("who") or "").partition(": ")
        if not who or not stems(key) & things:
            continue
        shown = next((text for text in case.player.words if stems(text) & things & stems(key) and set(words(who)) <= set(words(text))), None)
        if shown:
            return "yes", f"When {part['what']} {part['n']} was over the screen said \"{shown[:80]}\", and the game knew the same ({key}: {who})."
    return None


def chosen_before(case: Any) -> tuple[str, str] | None:
    """"The strength can be chosen before a game": it was chosen, and the fact of that name changed."""
    if not _CHOSEN.search(case.text):
        return None
    for act in case.log.acts:
        known = case.player.acts.get(act["name"])
        if known is None or known.kind != "select" and not quiet_play.strength_of(known):
            continue
        for key in case.log.series:
            old, new = case.log.value(key, act["at"]), case.log.value(key, act["at"] + 2.0)
            if old != new and new is not None and stems(key) & case.things and key.count("/") < 2 and case.log.between(key, act["at"], act["at"] + 2.0):
                return "yes", f"After \"{act['name']}\", {change_words(key, old, new)}."
    return None


def sometimes(case: Any) -> tuple[str, str] | None:
    """"Sometimes the computer takes the pushed card and sometimes it does not", "sometimes bad and sometimes harmless": both were counted, and
    by a fact of just that. That a card was pushed at all says nothing about whether somebody took it."""
    parts = re.split(r"\bsometimes\b", case.text, flags=re.I)
    if len(parts) != 3:
        return None
    one, other = ([stem(word) for word in words(part) if stem(word) not in _SMALL | _FILL] for part in parts[1:])
    if not one:
        return None
    does, against = _forms(one[0]), _forms(other[0] if other and other[0] not in _NONE else "")    # none: "and sometimes does not"
    about = case.words - _SMALL - _FILL - does - against
    counts: dict[bool, tuple[str, float]] = {}
    for key, line in case.log.series.items():
        named, values = stems(key), {value for _at, value in line if value is not None}
        if is_clock(key) or not named & about and len(about) > 0:
            continue
        if named & (does | against) and {True, False} <= values and all(isinstance(value, bool) for value in values):
            return "yes", f"Both were seen: {said(key)} was yes and no."
        texts = [value for value in values if isinstance(value, str)]
        first = next((text for text in texts if does & stems(text) and not set(words(text)) & _NONE), None)
        second = next((text for text in texts if (against & stems(text) if against else does & stems(text) and set(words(text)) & _NONE)), None)
        if first and second:
            return "yes", f"Both were seen: {said(key)} was \"{first[:60]}\" and \"{second[:60]}\"."
        top = max((value for value in values if number(value)), default=0)
        if top >= 1 and named & (does | against):
            counts.setdefault(bool(against & named) if against else bool(set(words(key)) & _NONE), (key, top))
    if len(counts) == 2:
        return "yes", f"Both were counted: {said(counts[False][0])} {told(counts[False][1])}, {said(counts[True][0])} {told(counts[True][1])}."
    return None


# ---------------------------------------------------------------------------
# An end that is promised and never comes
# ---------------------------------------------------------------------------

_SOME = rf"\b{_COUNT} (?:(?:red|black|white|bad|good|full|whole|own|lost|won|more) )?(\w+)"
_WHOLE_GAME = (
    re.compile(r"\b(?:game|match|evening)\b (?:stops|ends|is over|is finished|is won|is lost)\b[^.;]*?\b(?:as soon as|when|once|if|after|with) (?P<at>[^.;]+)", re.I),
    re.compile(r"\b(?:whoever|first (?:to|who|with)|the (?:one|player|side) (?:who|with|that))\b(?P<at>[^.;]*)\b(?:wins?|loses?|won|lost)\b(?! (?:the |this |that )?(?:round|deal|hand|trick|day|set))", re.I),
    re.compile(rf"(?P<at>\b{_COUNT} \w+)\b[^.;]{{0,40}}\bthen (?:the |it |this )?(?:\w+ )?(?:is )?(?:over|won|lost|ends|finished)\b", re.I))
AFTER_IT = 45.0             # so long it goes on after the number was reached, and up to twice the number


def ends_promised(texts: list[str]) -> list[tuple[int, frozenset[str], str]]:
    """(how many, of what, the sentence) for every end of the whole game that hangs on a number: "whoever has three marks first loses"."""
    out = []
    for sentence in (part.strip() for text in texts for part in re.split(r"(?<=[.;!?])\s+", text)):
        for form in _WHOLE_GAME:
            found = form.search(sentence)
            wants = re.search(_SOME, found["at"], re.I) if found else None
            if wants and wants[1].lower() not in ("a", "an", "one", "1") and not re.search(r"\b(left|only|fewer|less|minutes?|seconds?|hours?)\b", found["at"], re.I):
                thing = stems(wants[2]) - _SMALL
                if thing:
                    out.append((_value(wants[1]), thing, sentence))
                    break
    return out


def no_end(player: Any) -> dict | None:
    """The plan says that three marks end the game, and somebody had seven and it went on: {"map", "seconds", "says", "shows"}. Only a number that
    did nothing but grow, that is twice as high as the end, and long after it was reached. A long game alone is no proof."""
    template = player.template or {}
    play, idea = (template.get(part) if isinstance(template.get(part), dict) else {} for part in ("play", "idea"))
    texts = [*(str(play.get(key) or "") for key in ("win", "lose")), *(item["check"] for item in build_agents.checks(template, limit=60)), str(idea.get("one_line") or "")]
    for many, thing, sentence in ends_promised(texts) if getattr(player, "quiet", None) else ():
        for item in player.rounds:
            if item.get("failed") or item["result"] in ENDED:
                continue
            begun, over = item.get("from", 0.0), item.get("to", 1e9)
            for key in player.log.series:
                if is_clock(key) or key.count("/") > 1 or not thing <= stems(key.replace("/count", "")) or stems(key) & _LEFT:
                    continue
                line = [(at, _most(value)) for at, value in player.log.between(key, begun - 1.0, over)]
                values = [value for _at, value in line if value is not None]
                if len(values) < 3 or values != sorted(values) or values[0] >= many or values[-1] < max(2 * many, many + 2):
                    continue
                since = next(at for at, value in line if value is not None and value >= many)
                if over - since >= AFTER_IT:
                    return {"map": item.get("map") or "", "seconds": round(over - since), "says": sentence, "shows": f"{said(key)} stood at {told(values[-1])}"}
    return None


RULES = (each_part_counts, ends_with_a_number, stops_when, says_who, chosen_before, sometimes)


def rules(player: Any) -> tuple:
    """None of them for a battle, a race or a jump game."""
    return RULES if getattr(player, "quiet", None) else ()
