"""Which promises of the template were really seen while the game was played.

Every check of the template ("Supply drops heal and rearm nearby units") is looked up in the log of the
test player. The answer is "yes" only with an event or a number that shows it, "no" only when it was
tried properly and turned out otherwise, and "not seen" for everything else. Checks that only eyes, ears
or a real mouse can settle say so in "needs", for the judge who has the pictures.
"""

from __future__ import annotations

import re
from typing import Any

import build_agents
import quiet_proof
from round_facts import (DONE, FAR, FOE, FOE_ARMS, HEALTH, NUMBERS, OWN, REST_OF, SUPPLY, THREAT, change_words, holds, is_clock,
                         kind_of_fact, number, said, some, stem, stems, told, words)

_NUM = r"(\d+|" + "|".join(NUMBERS) + r")"
_UNITS = some("metre m second sec minute percent direction time by km kilometre degree hour step")
_GENERIC = some("player game round map screen each every all new current thing way work able one two three four five "
                "from there here back it user nearby")
_LOOKS = some("look shown show visible see display marked terrain colour color animate hud bar icon portrait image distinct "
              "different snow rain dark bright picture effect smoke explosion")
_SOUNDS = some("sound music hear loud voice tone noise rumble radio")
MOVES = _MOVES = some("move fly walk drive run steer turn pan sail swim ride strafe accelerate")
# Words of a check that name no thing. Every other word must be found in the facts, or the check is not proven.
_PLAIN = some(
    "ability able activate again alive all alone always another any anywhere appear arrive ask automatically autonomously away back "
    "become before begin behind below beside better between big bigger both bring call can capture carry change choose clear click close "
    "closer collect come complete completely continue control correctly cost cover create cross cut damage damaged deal defeat "
    "defend deflect deliver destroy die dodge done down drive drop during earn easy elsewhere empty end engage enough enter entire "
    "escape every everywhere fall far fast faster few fewer fight fill final find finish fire fly follow force free friendly "
    "full fully further gain get give go great grow half hard harder have heal hide high higher hit hold hurt immediately "
    "incoming increase input instantly item itself join jump keep kill large last launch lead least leave left less let load "
    "long longer look lose low lower make many mark maximum more most move near nearby nearest need never new next normal "
    "normally off once only open order other out over own pass pathfind pay permanently persist pick place play press properly pull push "
    "put going doing being seeing quickly raise react ready rearm receive recharge recover reduce refill reload remain remove repair replace respawn respond return "
    "ride right rise run safely save second secure see selected send shoot short shot show side single sink slow slowly small smaller "
    "smoothly spawn spend start stay steal still stop strike strong stronger struck successfully sunk surrounding survive switch take target "
    "throw through together too touch track travel trigger turn twice under unlock until up use visible wait walk "
    "want watch weak weaker whole win without work worse wound wounded") | FOE | OWN | some("unit units troop troops")
_MEASURE = some("bar level number count percent percentage meter amount value counter total gauge points")
_TROOPS = some("unit tank squad troop army soldier infantry worker fleet group platoon cavalry archer robot vehicle")
_ORDERS = some("order send attack command")
_GOALS = some("goal target order destination state queue queued move moving speed position doing")
_FIGHTS = some("attack shoot fire hit strike destroy kill damage engage hurt punch slash")
_HEALS = some("heal repair cure restore mend")
_ARMS = some("rearm reload resupply refill refuel ammo")
_WARDS = some("deflect destroy dodge block stop shake avoid jam lose distract confuse")
_UP = some("raise increase gain earn fill grow add")
_DOWN = some("lower reduce drain decrease")


# -- the keys a sentence names --------------------------------------------------

_KEY_NAMES = {"space": "space", "spacebar": "space", "shift": "shift", "ctrl": "ctrl", "control": "ctrl", "esc": "escape",
              "escape": "escape", "tab": "tab", "enter": "enter", "return": "enter"}


def keys_in(text: str, *, sentence: bool = False) -> list[str]:
    """"WASD" -> W, A, S, D; "1-4" -> 1, 2, 3, 4; "Left click unit" -> left click. In a sentence a single letter
    only counts beside a word such as "press"."""
    found: list[str] = []
    if re.search(r"\bWASD\b", text, re.I):
        found += list("WASD")
    if re.search(r"\barrow( keys?|s)\b|^arrows?$", text, re.I):
        found += ["up", "down", "left", "right"]
    span = re.search(r"\b([1-9])\s*(?:-|–|to)\s*([1-9])\b", text)
    if span and (not sentence or re.search(r"\b(keys?|press)", text, re.I)):
        found += [str(digit) for digit in range(int(span[1]), int(span[2]) + 1)]
    if re.search(r"\bdrag(s|ging)?\b", text, re.I) and re.search(r"\bmouse\b|\bbutton\b|^\W*drag", text, re.I):
        found.append("drag")
    elif re.search(r"\bright[- ]?(click|mouse)", text, re.I):
        found.append("right click")
    elif re.search(r"\b(left[- ]?)?(click|left mouse)", text, re.I):
        found.append("left click")
    # "Space" is a key, "space" in a sentence is a place.
    for word in re.findall(r"\b[A-Z][a-z]+\b" if sentence else r"\b[A-Za-z]+\b", text):
        if word.lower() in _KEY_NAMES and (word != "Control" or not sentence):
            found.append(_KEY_NAMES[word.lower()])
    found += re.findall(r"\bF(?:1[0-2]|[1-9])\b", text)
    single = r"\b(?:[Pp]ress(?:es|ing)?|[Kk]ey|with|[Hh]old(?:ing)?)\s+([A-Z1-9])\b|\b([A-Z1-9]) key\b" if sentence \
        else r"(?<![A-Za-z0-9-])([A-Z1-9])(?![A-Za-z0-9-])()"
    found += [first or second for first, second in re.findall(single, text)]
    return list(dict.fromkeys(found))


_READY = some("ready active on used using charge charging loaded available running working falling enabled on_the_way")
_PICKS = some("select choose pick mark highlight")


def belongs(key: str, does: str) -> bool:
    """Is a fact that changed what this key of the player is for?"""
    wanted = stems(does)
    head, _, leaf = key.rpartition("/")
    # "Boat 1/health" is about health, "boats/count" about the boats, and "squads/Squad 3/count" about who is left of it.
    named = stems(key if leaf == "count" and "/" not in head else leaf)
    if stems(leaf) & _READY and not stems(leaf) & (FAR | HEALTH) and stems(head.rpartition("/")[2]) & (wanted - _GENERIC - _MOVES):
        return True     # "abilities/scan/ready": the thing itself stands before the slash
    if wanted & _ORDERS - some("attack"):
        return bool(named & _GOALS)
    if stems(key) & (FOE | FOE_ARMS) and not wanted & (_FIGHTS | FOE | FOE_ARMS):
        return False    # what an enemy does is not the work of this key
    if named & (HEALTH | SUPPLY) and not wanted & (HEALTH | SUPPLY | _FIGHTS | _HEALS | _ARMS):
        return False
    if named & (wanted - _GENERIC):
        return True
    return bool(wanted & _MOVES and named & some("position speed moving place x y z heading")
                or wanted & _ORDERS and named & _GOALS
                or wanted & _FIGHTS and named & (FOE | SUPPLY | some("shot firing health"))
                or wanted & some("jump climb") and named & some("ground air height y position"))


_WHERE = some("position speed moving place x y z heading angle height altitude rotation velocity lane row column")
_RIDDEN = some("character avatar car ship boat plane bike ball paddle snake camera drone cursor view selected")


def is_work_of(key: str, old: Any, new: Any, does: str, chosen: set[str] | None = None) -> bool:
    """`belongs`, and the way it changed is what this key does. In a battle numbers fall and units turn round by
    themselves: 8 of 8 soldiers, then 3, is no choice, and 1 metre less to the goal is no order. ``chosen`` are the names
    of those who are selected now, None when the game does not tell."""
    if not belongs(key, does):
        return False
    wanted, counted = stems(does), number(old) and number(new)
    if wanted & _PICKS and counted:
        return bool(stems(key) & _PICKS)
    if wanted & _ORDERS - some("attack") and "/" in key:
        if chosen is not None and key.split("/")[1] not in chosen:
            return False    # an order only reaches who is selected
        return not (counted and stems(key.rpartition("/")[2]) & FAR) or new > old + 1
    return True


def moves_own(key: str, does: str) -> bool:
    """Where the player's own thing is, for a key that moves it. Everybody else who walks by proves nothing."""
    named, aim = stems(key), stems(does) - _GENERIC - _MOVES - some("forward back backward left right up down")
    if named & (FOE | FOE_ARMS | THREAT) or not stems(key.rsplit("/", 1)[-1]) & (_WHERE | aim):
        return False
    return "/" not in key or bool(named & (OWN | aim)) or key.count("/") == 1 and bool(named & _RIDDEN)


VIEW = some("pan camera view look rotate orbit zoom tilt scroll yaw pitch focus")


def moves_view(key: str) -> bool:
    """Where the player looks, for a drag that turns or shifts the view: "camera/yaw", "drone/pan". One of many in a list
    walks by himself, and how far he is or what was lost says nothing about the view either."""
    leaf = stems(key.rpartition("/")[2])
    return key.count("/") < 2 and bool(leaf & (_WHERE | VIEW)) and not stems(key) & (FOE | FOE_ARMS | THREAT) and not leaf & FAR


# -- looking things up ----------------------------------------------------------

class Case:
    """One check of the template against everything the player has noted."""

    def __init__(self, check: str, player: Any) -> None:
        self.text, self.player, self.log = check, player, player.log
        self.words = stems(check)
        self.nouns = self.words - _GENERIC - {stem(word) for word in NUMBERS} - {
            word for word in self.words if word.isdigit()}

    @property
    def things(self) -> frozenset[str]:
        """What the check speaks of, without the words that name nothing."""
        return frozenset(word for word in self.nouns if word not in _PLAIN and word not in _MEASURE and word not in _UNITS)

    def unknown(self, *more: frozenset[str]) -> frozenset[str]:
        """The things of the check that no fact and no used action of the game has ever named."""
        known = getattr(self.player, "vocabulary", None)
        if known is None:
            known = set()
            for key in self.log.series:
                known |= stems(key)
            for act in self.player.acts.values():
                known |= act.mine if act.uses else frozenset()
            self.player.vocabulary = known
        return self.things - known - frozenset().union(*more)

    def clearly(self, act: Any, key: str, use_at: float, at: float, old: Any, new: Any) -> bool | None:
        """Did the action do it? What such facts do by themselves is looked up where the action was not used: only
        clearly more than that counts. None when there was no moment without the action to compare with."""
        after = at - use_at + 1.0
        windows = [(use["at"] - 0.05, use["at"] + after) for use in self.uses(act)]
        kind, usual, watched = kind_of_fact(key), 0.0, 0.0
        for other, line in self.log.series.items():
            if kind_of_fact(other) != kind:
                continue
            top = max((value for _, value in line if number(value)), default=None)
            for (since, was), (till, now) in zip(line, [*line[1:], (self.log.at, None)]):
                free = till - since - sum(max(0.0, min(till, end) - max(since, start)) for start, end in windows)
                if not number(was) or top is None or not new > old or was < top - 0.01:
                    watched += max(0.0, free)
                if till >= self.log.at or any(start <= till <= end for start, end in windows) or not any(
                        item.get("from", 0) + 0.6 < till <= item.get("to", 1e9) for item in self.player.rounds):
                    continue        # a new round puts everything back; that is nobody's work
                if number(old) and number(new) and number(was) and number(now):
                    usual = max(usual, (now - was) if new > old else (was - now))
                elif now == new:
                    usual = float("inf")
        if usual:
            return number(old) and number(new) and abs(new - old) > 1.5 * usual
        return True if watched >= 3 else None

    def says(self, pattern: str) -> bool:
        return bool(re.search(pattern, self.text, re.I))

    def seconds(self) -> float | None:
        found = re.search(_NUM + r"[ -](second|minute)", self.text, re.I)
        return _value(found[1]) * (60 if found[2].lower() == "minute" else 1) if found else None

    def lines(self, *wanted: frozenset[str], foe: bool | None = None):
        """The facts whose name has one of each group of words, with all their values."""
        for key, line in self.log.series.items():
            named = stems(key)
            if all(named & group for group in wanted) and (foe is None or bool(named & (FOE | FOE_ARMS)) == foe):
                yield key, line

    def rounds(self, result: str) -> list[tuple[int, dict]]:
        return [(place, item) for place, item in enumerate(self.player.rounds, 1) if item["result"] == result]

    def uses(self, act: Any) -> list[dict]:
        return [item for item in self.log.acts if item["name"] == act.name]


def _value(text: str) -> int:
    return int(text) if text.isdigit() else NUMBERS[text.lower()]


def _drops(line: list[tuple[float, Any]], start: float, end: float, least: float = 0.5) -> tuple[float, Any, Any] | None:
    """The first time a number fell between two moments."""
    for (_, old), (at, new) in zip(line, line[1:]):
        if start < at <= end and number(old) and number(new) and old - new > least:
            return at, old, new
    return None


def _rises(line: list[tuple[float, Any]], start: float, end: float, least: float = 0.5) -> tuple[float, Any, Any] | None:
    for (_, old), (at, new) in zip(line, line[1:]):
        if start < at <= end and number(old) and number(new) and new - old > least:
            return at, old, new
    return None


def _round_end(case: Case, at: float) -> float:
    return next((item.get("to", 1e9) for item in case.player.rounds if item.get("from", 0) <= at <= item.get("to", 1e9)),
                1e9)


# -- the rules; each gives (result, evidence) or None when it has nothing to say ----

def _keys(case: Case) -> tuple[str, str] | None:
    names = set(keys_in(case.text, sentence=True))
    if not names:
        return None
    for row in case.player.controls:
        if row["worked"] and names <= set(keys_in(row["press"])) and (stems(row["does"]) | stems(row["by"])) & case.nouns:
            return "yes", f"Pressed for real. {row['by']}"
    return "not seen", "Nobody saw the real key or click do this."


def _next_map(case: Case) -> tuple[str, str] | None:
    if not case.says(r"\b(win|won|winning|finish\w*|complet\w*|beat\w*|clear\w*|conquer\w*)\b.*\b(unlock|open|start|lead)"
                     r"|\bnext (map|level|mission).*(unlock|open)"):
        return None
    for _, item in case.rounds("won"):
        for key, line in case.lines(some("map level mission lock unlocked")):
            for (_, old), (at, new) in zip(line, line[1:]):
                if item["to"] - 3 <= at <= item["to"] + 6 and ("lock" in f"{old}{key}".lower() or key.endswith("/open")) and old != new \
                        and "/" in key and re.search(r"open|unlock|true|yes|available|none", str(new), re.I):
                    return "yes", f"When {item['map']} was won, {change_words(key, old, new)}."
        later = [other for other in case.player.rounds if other.get("from", 0) > item["to"] and other["map"] != item["map"]]
        if later and not case.player.jump:
            return "yes", f"After {item['map']} was won, {later[0]['map']} was started and played."
    return "not seen", "No map was won." if not case.rounds("won") else "Winning was seen, but not what it opened."


_ROUND = r"(?:round|game|match|mission|battle|level|map|run|race|it|everything)"
_ENDING = rf"\bgame over\b|\b{_ROUND} (?:is|ends?|is over|is lost|fails?)(?: over| lost| when| if|\b(?!.*\bwon\b))" \
          rf"|\bends? (?:the |this |your )?{_ROUND}\b|\b(loses?|lost|fails?|defeat(?:ed)?)\b"
_LOSING = rf"{_ENDING}|\b(dies?|death)\b"


def about_losing(check: str) -> bool:
    """Only somebody who loses on purpose will see this for sure."""
    return bool(re.search(_LOSING, check, re.I)) and not re.search(r"\bwin|\bwon\b", check, re.I)


def _lose(case: Case) -> tuple[str, str] | None:
    if not about_losing(case.text) or not case.says(_ENDING):
        return None
    subject = case.things - some("end game over lose loss fail remain die destroy destruction destroyed left run zero reach sunk")
    told_by = None
    for place, item in case.rounds("lost"):
        at_zero = {key: line for key, line in case.log.series.items() if (stems(key) & HEALTH or stems(key) & some("backup"))
                   and case.log.value(key, item["to"]) == 0 and any(at >= item["from"] and number(value) and value > 0
                                                                    for at, value in line)}
        about = stems(item.get("reason") or "") | {word for key in at_zero for word in stems(key)}
        told_by = f"Round {place} on {item['map']} was lost after {item['seconds']} s" + (
            f": {item['reason']}" if item.get("reason") else "")
        if subject <= about:
            zeros = [f"{said(key)} was 0" for key in at_zero if stems(key) & subject and "/" not in key][:2]
            return "yes", told_by + (f" ({', '.join(zeros)})" if zeros else "") + "."
    return "not seen", f"{told_by}, but not for this reason." if told_by else "No round was lost."


def _hold(case: Case) -> tuple[str, str] | None:
    """"Full control for thirty seconds secures the hotspot": how long did it really take?"""
    wanted = case.seconds()
    if wanted is None or not case.words & DONE or not case.says(r"\bfor\b|\bafter\b|hold"):
        return None
    for key, line in case.log.series.items():
        head, _, leaf = key.rpartition("/")
        for (_, old), (at, new) in zip(line, line[1:]):
            if not (new is True and stems(leaf) & DONE & case.words) or old is not False:
                continue
            counters = [(other, [value for when, value in case.log.series[other] if at - 4 <= when <= at + 1
                                 and number(value)]) for other in case.log.series
                        if other.rpartition("/")[0] == head and re.search(r"held|hold\w*_seconds$|holding", other)
                        and "left" not in other]
            took = max((max(values) for _, values in counters if values), default=None)
            if took is None:
                full = next((case.log.series[other] for other in case.log.series if other.rpartition("/")[0] == head
                             and stems(other.rpartition("/")[2]) & some("percent progress control")), None)
                since = next((when for when, value in reversed(full or []) if when < at and number(value)), None)
                took = at - since if since is not None else None
            if took is None:
                continue
            text = f"{said(head or key)}: {said(leaf)} after {took:.0f} s"
            return ("yes", text + ".") if abs(took - wanted) <= max(2.5, 0.15 * wanted) else (
                "no", text + f" instead of {wanted:.0f} s.")
    return "not seen", "It never got that far."


_WINS = tuple(re.compile(pattern, re.I) for pattern in (
    rf"(?P<how>.+?),? (?:then )?(?:wins|win|means victory|is a victory)(?: the| this| a)?(?: {_ROUND})?",
    rf"(?:you |the player )?(?:can )?wins?(?: the| this| a)?(?: {_ROUND})? (?:by|when|if|once|after|as soon as) (?P<how>.+)",
    rf"(?:the |a |this )?{_ROUND} is won (?:by|when|if|once|after|as soon as) (?P<how>.+)",
    rf"(?P<how>)(?:winning|a victory|victory) ends (?:the |this |a )?{_ROUND}"))


def _win(case: Case) -> tuple[str, str] | None:
    if not case.says(r"\b(wins?|winning|victory|won)\b"):
        return None
    won = case.rounds("won")
    if won:
        # Only "doing this wins": whatever else the sentence promises (stars, a screen, prices) a won round does not show.
        said_so = next((found for pattern in _WINS for found in [pattern.fullmatch(case.text.strip(" ."))] if found), None)
        if said_so is None or re.search(r"\b(win|won|winn|victor)", said_so["how"], re.I):
            return "not seen", "A round was won, but the numbers do not show what this says about it."
        place, item = won[0]
        moved = {word for key in case.log.busy(item["from"], item["to"] + 1.2) for word in stems(key)}
        lacking = case.things - moved
        if lacking:
            return "not seen", f"A round was won, but nothing in the numbers tells of {_named(case, lacking)}."
        facts = [f"{said(key)}: {told(max(got))}" for key, line in case.lines(case.nouns & DONE)
                 for got in [[value for at, value in line if item["from"] <= at <= item["to"] + 1.2 and number(value)]]
                 if got and "/" not in key][:2] if case.nouns & DONE else []
        return "yes", f"Round {place} on {item['map']} was won after {item['seconds']} s" + (
            f" ({', '.join(facts)})" if facts else "") + "."
    best = max((item["progress"] or 0 for item in case.player.rounds), default=0)
    return "not seen", f"No round was won; the best one got to {round(100 * best)} percent of the goal."


def _in_time(case: Case) -> tuple[str, str] | None:
    """"The drone can reach any hotspot in under thirty seconds"."""
    wanted = case.seconds()
    if wanted is None or not case.says(r"\b(reach|get to|cross|arrive|fly|travel|walk|drive|run)\w*\b.*"
                                       r"\b(under|within|less than|in|at most)\b"):
        return None
    trips: list[tuple[float, float, str]] = []
    far = 0.0
    for key, line in case.lines(FAR):
        place = stems(key.rsplit("/", 1)[-1]) if "/" in key else stems(key) - FAR
        if not place or stems(key) & THREAT or not (stems(key) & case.words):
            continue
        far = max([far, *(value for _, value in line if number(value))])
        for act in case.player.acts.values():
            if act.commands or not place <= act.words:
                continue
            for use in case.uses(act):
                start = case.log.value(key, use["at"])
                there = next((at for at, value in line if at > use["at"] and number(value) and value <= 5), None)
                # Only a trip that nothing came between tells how long it takes.
                if number(start) and start > 15 and there and not any(
                        use["at"] < other["at"] < there and stems(other["name"]) & _MOVES for other in case.log.acts):
                    trips.append((start, there - use["at"], said(key)))
    if not trips:
        return "not seen", "No such trip was made from start to end."
    longest = max(trips)
    speed = longest[0] / max(longest[1], 0.5)
    slowest = max(took for _, took, _ in trips)
    text = f"{longest[0]:.0f} m took {longest[1]:.0f} s"
    if slowest > wanted:
        return "no", text + f", and one way took {slowest:.0f} s."
    text += f"; at that speed the farthest place, {far:.0f} m away, takes {far / speed:.0f} s."
    return ("yes" if far / speed < wanted else "not seen"), text


def _number_of(case: Case) -> tuple[str, str] | None:
    """"Three to five hotspots marked on the map"."""
    for found in re.finditer(_NUM + r"(?:\s*(?:to|-|or)\s*" + _NUM + r")?\s+((?:\w+\s+){0,2}\w+)", case.text, re.I):
        low, high = _value(found[1]), _value(found[2] or found[1])
        nouns = [stem(word) for word in words(found[3])]
        if low < 2 or nouns[0] in _UNITS:
            continue
        for noun in nouns[:3]:
            seen = [_count_of(case, noun, item) for item in case.player.rounds] or [_count_of(case, noun, None)]
            seen = [one for one in seen if one[0] is not None]
            if not seen:
                continue
            count, names = next((one for one in seen if not low <= one[0] <= high), seen[0])
            text = f"There are {count} {found[3].split()[nouns.index(noun)]}" + (
                f": {', '.join(names[:6])}" if names else "")
            if low <= count <= high and case.words & _LOOKS:
                return "not seen", text + "; how it looks only a picture can show."
            return ("yes" if low <= count <= high else "no"), text + "."
    return None


def _count_of(case: Case, noun: str, during: dict | None) -> tuple[int | None, list[str]]:
    """How many there are in a round; the next map may have others."""
    start, end = (during["from"], during.get("to", 1e9)) if during else (-1.0, 1e9)
    groups: dict[str, set[str]] = {}
    for key in case.log.series:
        parts = key.split("/")
        if len(parts) > 1 and noun in stems(parts[0]) and parts[1] != "count" and not is_clock(parts[0]) \
                and case.log.value(key, min(start + 3, end)) is not None:
            groups.setdefault(parts[0], set()).add(parts[1])
    named = [names for names in groups.values() if all(re.match(r"[A-Z0-9]", name) for name in names)]
    if named:
        best = max(named, key=len)
        return len(best), sorted(best)
    for key, line in case.lines(frozenset({noun}), some("total count number max")):
        values = [value for at, value in line if at <= end and number(value) and value > 0]
        if values and "/" not in key.replace("/count", "") and stems(key) <= {noun} | some("total count number max"):
            return int(max(values)), []
    return None, []


def _comes_back(case: Case) -> tuple[str, str] | None:
    if not case.says(r"\btakes? over\b|\breplac|\brespawn|\bcomes? back\b|\brevive"):
        return None
    for key, line in case.lines(HEALTH, foe=False):
        if "/" in key and not stems(key) & case.nouns:
            continue
        gone = None
        for at, value in line:
            if number(value) and value <= 0:
                gone = at if gone is None else gone
            elif number(value) and gone is not None:
                same = any(item.get("from", 0) <= gone and at <= item.get("to", 1e9) + 0.6 for item in case.player.rounds)
                if same and at - gone < 40:
                    spare = next((change_words(other, case.log.value(other, gone - 1), case.log.value(other, at + 0.5))
                                  for other, _ in case.lines(some("backup spare life reserve"))
                                  if number(case.log.value(other, at)) and "/" not in other
                                  and case.log.value(other, gone - 1) != case.log.value(other, at + 0.5)), None)
                    return "yes", f"{said(key)} fell to 0 and was {told(value)} again {at - gone:.0f} s later" + (
                        f"; {spare}" if spare else "") + "."
                gone = None
    return "not seen", "It never came to that."


def _alone(case: Case) -> tuple[str, str] | None:
    """What troops do while nobody gives orders."""
    alone = case.says(r"without (any )?(further|more)|by (them|it)sel|on (their|its) own|autonom|automatic")
    beside = case.says(r"\bpersist|\bkeeps? (on|going|moving|working)|\bcontinue") or case.says(r"\bwhile\b")
    if not alone and not beside:
        return None
    acts = case.log.acts
    for place, item in enumerate(acts):
        act = case.player.acts.get(item["name"])
        if act is None or not act.commands or act.kind != "do":
            continue
        later = [other for other in acts[place + 1:place + 40]]
        orders = [other["at"] for other in later if getattr(case.player.acts.get(other["name"]), "commands", False)
                  or getattr(case.player.acts.get(other["name"]), "kind", "") in ("select", "rest", "again")]
        start, end = item["at"] + 1.5, min([*orders, item["at"] + 9])
        between = [other for other in later if other["at"] < end]
        if alone and between:
            end = between[0]["at"]
        if end - start < 3 or (beside and not alone and not between):
            continue
        came = _coming_closer(case, act, start, end)
        fought = next((change_words(key, old, new) for key, line in case.lines(FOE, foe=True)
                       if (stems(key) & (HEALTH | REST_OF | some("count")))
                       for _, old, new in [_drops(line, start, end) or (0, 0, 0)] if old), None)
        if came and (not case.words & _FIGHTS or fought):
            what = f" and {between[0]['name'].replace('_', ' ')} was done meanwhile" if between else ""
            return "yes", (f"After \"{item['name'].replace('_', ' ')}\" there was no further order for {end - item['at']:.0f} s"
                           f"{what}: {came}" + (f"; {fought}" if fought and case.words & _FIGHTS else "") + ".")
    return "not seen", "No quiet moment showed it."


def _named(case: Case, stemmed: Any) -> str:
    """The words of the check behind these stems, for a sentence."""
    return " and ".join(f'"{word}"' for word in dict.fromkeys(words(case.text)) if stem(word) in stemmed)


def _coming_closer(case: Case, act: Any, start: float, end: float) -> str | None:
    """Somebody the check speaks of went on by himself. That somebody else moved proves nothing about him."""
    who = case.things - _MOVES - _ORDERS - _FIGHTS - some("order command way step work player drone camera")

    def meant(key: str) -> bool:
        named = stems(key)
        if who:
            return who <= named
        return bool(named & _TROOPS or named & act.words) and not case.words & some("automatic weather")

    best = None
    for key, line in case.lines(FAR, some("goal target destination"), foe=False):
        if not meant(key):
            continue
        old, new = case.log.value(key, start), case.log.value(key, end)
        if number(old) and number(new) and old - new > 3 and (best is None or old - new > best[0]):
            best = (old - new, change_words(key, old, new))
    if best:
        return best[1]
    for key, line in case.lines(some("position"), foe=False):
        old, new = case.log.value(key, start), case.log.value(key, end)
        if not meant(key):
            continue
        if "/" in key and isinstance(old, tuple) and isinstance(new, tuple) and len(old) == len(new):
            way = sum((a - b) ** 2 for a, b in zip(old, new)) ** 0.5
            if way > 5:
                return f"{said(key.rpartition('/')[0])} moved {way:.0f} m"
    return None


def _ward_off(case: Case) -> tuple[str, str] | None:
    """"Flares and jam abilities deflect incoming fire"."""
    if not case.words & _WARDS or not case.words & (THREAT | some("missile fire shell bullet incoming")):
        return None
    helpers = [act for act in case.player.acts.values() if act.kind == "do" and not act.commands
               and act.mine and (act.mine <= case.words or (act.defends and act.mine & case.nouns))]
    if not helpers:
        return "not seen", "Nothing of the kind was used."
    seen, missing = [], []
    for act in helpers:
        proof = None
        for use in case.uses(act):
            for key, line in case.lines(THREAT, foe=False):
                before = case.log.value(key, use["at"])
                if stems(key) & FAR or not number(before) or before <= 0:
                    continue
                gone = next((at for at, value in line if use["at"] < at <= use["at"] + 4.5 and number(value)
                             and value < before), None)
                hurt = any(_drops(own, use["at"], gone or 0) for other, own in case.lines(HEALTH, foe=False)
                           if "/" not in other)
                if gone and not hurt:
                    proof = f"{act.name.replace('_', ' ')}: {change_words(key, before, case.log.value(key, gone))}"
        (seen if proof else missing).append(proof or act.name.replace("_", " "))
    if not missing:
        return "yes", "; ".join(seen) + "; nothing was hit."
    return "not seen", "; ".join(seen + [f"{name}: not used at the right moment" for name in missing]) + "."


def _mends(case: Case) -> tuple[str, str] | None:
    """"Supply drops heal and rearm nearby units"."""
    wanted = [(name, group) for name, verbs, group in (("health", _HEALS, HEALTH), ("ammunition", _ARMS, SUPPLY))
              if case.words & verbs]
    if not wanted:
        return None
    acts = [act for act in case.player.acts.values() if act.uses and len(act.mine & case.nouns) >= min(2, len(act.mine))]
    acts = acts or [act for act in case.player.acts.values() if act.uses and act.heals and act.words & case.nouns]
    if not acts:
        return "not seen", "Nothing of the kind was used."
    seen: dict[str, str] = {}
    for act in acts:
        for use in case.uses(act):
            for name, group in wanted:
                for key, line in case.lines(group, foe=False):
                    rise = _rises(line, use["at"], min(use["at"] + 45, _round_end(case, use["at"]))) \
                        if holds(key, group) and name not in seen and not stems(key) & some("full max") else None
                    # Somebody who also gets well by himself proves nothing about the drop.
                    if rise and case.clearly(act, key, use["at"], *rise):
                        seen[name] = f"{change_words(key, rise[1], rise[2])}, {rise[0] - use['at']:.0f} s after " \
                                     f"\"{act.name.replace('_', ' ')}\""
    if len(seen) == len(wanted):
        return "yes", "; ".join(seen.values()) + "."
    lacking = " and ".join(name for name, _ in wanted if name not in seen)
    return "not seen", "; ".join([*seen.values(), f"no {lacking} went up afterwards"]) + "."


_BARE = some("percent progress share fraction completion amount")
_BARS = some("control bar progress capture meter gauge")


def _goes(case: Case) -> tuple[str, str] | None:
    """"Friendly units in the zone raise the control bar"."""
    up, down = bool(case.words & _UP), bool(case.words & _DOWN)
    if up == down:
        return None
    # "Units in the zone | raise | control": what goes up stands behind the word, who does it before.
    told_words = words(case.text)
    place = next(index for index, word in enumerate(told_words) if stem(word) in _UP | _DOWN)
    who, what = (frozenset(map(stem, part)) & case.nouns for part in (told_words[:place], told_words[place + 1:]))
    best = None
    what_things, who_things = case.things & what, case.things & who
    for key, line in case.log.series.items():
        leaf = stems(key.rsplit("/", 1)[-1])
        # "Raise the control bar": the number itself is called "zones/Old Pier/percent".
        its_bar = bool(leaf and leaf <= _BARE and what & _BARS and stems(key.partition("/")[0]) & case.nouns)
        if is_clock(key) or not (leaf & what or its_bar) or not what_things <= stems(key) | (_BARS if its_bar else frozenset()):
            continue
        change = next((found for found in _all_changes(line, up) if _by_them(case, key, who_things, found)), None)
        if not change:
            continue
        head = key.rpartition("/")[0]
        beside = next((f" while {said(other)} was {told(case.log.value(other, change[0]))}" for other in case.log.series
                       if head and other != key and other.rpartition("/")[0] == head and other != head
                       and stems(other.rsplit("/", 1)[-1]) & who and number(case.log.value(other, change[0]))
                       and case.log.value(other, change[0]) > 0), "")
        values = [value for at, value in line if number(value)]
        text = f"{said(key)} went {'up' if up else 'down'} from {told(change[1])} to " \
               f"{told((max if up else min)(values))}{beside}"
        rank = (bool(beside), len(leaf & what), len(line))
        if best is None or rank > best[0]:
            best = (rank, text)
    if best:
        return "yes", best[1] + "."
    return None if case.words & _FIGHTS else ("not seen", "No number showed it.")


def _all_changes(line: list[tuple[float, Any]], up: bool) -> list[tuple[float, Any, Any]]:
    return [(at, old, new) for (_, old), (at, new) in zip(line, line[1:]) if number(old) and number(new)
            and (new - old if up else old - new) > 0.001][:60]


def _by_them(case: Case, key: str, who: frozenset[str], change: tuple[float, Any, Any]) -> bool:
    """Those the check names did it: they stand in the name of the number, are there at that moment, or it is an action
    that had just been used and without which the number does not move like that."""
    at, old, new = change
    lacking = who - stems(key)
    for other, line in case.log.series.items():
        if not lacking:
            return True
        if other == key or not stems(other) & lacking:
            continue
        value = case.log.value(other, at)
        if number(value) and value > 0 and other.rpartition("/")[0] == key.rpartition("/")[0] \
                or case.log.between(other, at - 8, at):
            lacking -= stems(other)
    for act in case.player.acts.values() if lacking else ():
        if act.mine & lacking:
            use = next((item for item in reversed(case.uses(act)) if at - 12 <= item["at"] < at), None)
            if use and case.clearly(act, key, use["at"], at, old, new):
                lacking -= act.words
    return not lacking


def _hits(case: Case) -> tuple[str, str] | None:
    """Somebody is hit: "Missiles track and can hit the drone", "Shooting an enemy lowers its health"."""
    if not case.words & _FIGHTS:
        return None
    for key, line in case.lines(THREAT & case.words) if THREAT & case.words else ():
        for at, value in line:
            if stems(key) & FAR or not number(value) or value <= 0:
                continue
            for other, own in case.lines(HEALTH, foe=False):
                fall = _drops(own, at, at + 20, 1) if stems(other) & (case.nouns - THREAT) else None
                if fall:
                    return "yes", f"{said(key)}: {told(value)}, then {change_words(other, fall[1], fall[2])}."
    if THREAT & case.words:
        return "not seen", "Nothing was hit while it was watched."
    told_words = words(case.text)
    place = next(index for index, word in enumerate(told_words) if stem(word) in _FIGHTS)
    before, after = (frozenset(map(stem, part)) for part in (told_words[:place], told_words[place + 1:]))
    if before & (FOE | FOE_ARMS) or "by" in told_words[place:] and after & (FOE | FOE_ARMS):
        # The enemy attacks: then somebody of the own side must have been hurt, and by those the check names.
        victims = after & case.things
        for key, line in case.lines(HEALTH, foe=False):
            fall = _drops(line, -1, 1e9, 1) if victims <= stems(key) and holds(key, HEALTH) else None
            if fall and not case.unknown():
                return "yes", f"{change_words(key, fall[1], fall[2])}."
        return "not seen", "Nobody saw such an attack."
    if not case.words & FOE and not any(act.fights and act.mine & case.words for act in case.player.acts.values()):
        return None
    for act in case.player.acts.values():
        if not act.fights:
            continue
        for use in case.uses(act):
            for key, line in case.lines(FOE, HEALTH | REST_OF | some("count")):
                fall = _drops(line, use["at"], use["at"] + 12)
                if fall and not (after & case.things) - stems(key) - act.words \
                        and case.clearly(act, key, use["at"], *fall) is not False:
                    return "yes", f"After \"{act.name.replace('_', ' ')}\", {change_words(key, fall[1], fall[2])}."
    return None


def _each_has(case: Case) -> tuple[str, str] | None:
    """"Each hotspot has a capture zone": the same names in both lists."""
    found = re.search(r"\b(?:each|every) (\w+) has (.+)", case.text, re.I)
    if not found or case.words & _LOOKS:
        return None
    owner, things = stem(found[1]), stems(found[2]) - _GENERIC
    lists: dict[str, set[str]] = {}
    for key in case.log.series:
        parts = key.split("/")
        if len(parts) > 1 and parts[1] != "count":
            lists.setdefault(parts[0], set()).add(parts[1])
    for name, members in lists.items():
        if owner not in stems(name) or len(members) < 2:
            continue
        for other, others in lists.items():
            if things & stems(other) and members <= others:
                return "yes", f"All {len(members)} have one: {', '.join(sorted(members)[:5])}."
    return None


def _done(case: Case) -> tuple[str, str] | None:
    """An action of the check, and what it changed. The changed fact itself must speak of the thing the check is about:
    "build a watchtower" is not proven by a guard who happens to walk."""
    if not case.nouns or case.words & (_LOOKS | _SOUNDS):
        return None
    useless = None
    things = case.things or case.nouns
    for act in case.player.acts.values():
        if not act.uses or not act.mine & case.nouns or act.kind not in ("do", "select", "rest", "pause", "again"):
            continue
        for use in case.uses(act):
            own = (use["entry"].get("own") or {}) if use["entry"].get("sure") else {}
            for key, (old, new) in own.items():
                shown = stems(key) | (stems(new) if isinstance(new, str) else frozenset())
                if not things & shown or things - shown - act.mine or act.kind == "do" and not case.clearly(
                        act, key, use["at"], use["at"] + 1.6, old, new):
                    continue
                return "yes", f"After \"{act.name.replace('_', ' ')}\", {change_words(key, old, new)}."
        if act.uses >= 3 and not act.worked and len(case.nouns & act.words) >= 0.6 * len(case.nouns):
            useless = "no", f"\"{act.name.replace('_', ' ')}\" was used {act.uses} times and changed nothing."
    return useless


_RULES = (_keys, _next_map, _comes_back, _lose, _hold, _in_time, _number_of, _win, _alone, _ward_off, _mends, _goes, _hits,
          _each_has, _done)
_WHOLE = (_comes_back, _alone, _ward_off, _mends, _goes, _hits, _done)    # a yes of these must cover every thing named


def prove(template: dict, player: Any) -> dict[str, dict]:
    """{"1.2": {"result": "yes" | "no" | "not seen", "by": "...", "check": "...", "needs": "picture", "tried": True}}."""
    out = {}
    for item in build_agents.checks(template or {}, limit=60):
        case, answer = Case(item["check"], player), None
        for rule in (*quiet_proof.rules(player), *_RULES):
            try:
                answer = rule(case)
            except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
                answer = "not seen", f"It could not be checked ({type(exc).__name__})."
            if answer:
                if answer[0] == "yes" and rule in _WHOLE and case.unknown():
                    answer = "not seen", f"Nothing in the numbers tells of {_named(case, case.unknown())}."
                break
        result, by = answer or ("not seen", "The numbers of the game do not tell.")
        row = {"result": result, "by": by[:300], "check": item["check"]}
        if result == "not seen":
            needs = "keys" if keys_in(item["check"], sentence=True) else "sound" if case.words & _SOUNDS else \
                "picture" if case.words & _LOOKS or not answer else None
            if needs:
                row["needs"] = needs
            if case.things and any(act.uses >= 2 and act.mine & case.things for act in player.acts.values()):
                row["tried"] = True     # it was used, and what is promised did not show
        out[item["id"]] = row
    return out
