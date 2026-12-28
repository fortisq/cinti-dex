"""How the test player plays a game of turns, days or chapters: a card game, a board, dice, a puzzle, a story, a farm.

A battle punishes whoever waits. A quiet game does not: there a tester can open and shut the book of rules a hundred times
and be busy all the while. So here every press is judged by what it changed:

- what moves the game on (cards, turns, marks, money, days, chapters, places, counters towards the end) is done most
- what only opens and shuts, looks at something or pauses is tried twice and then left alone. Its name says so at first, and what it does has
  the last word: a door behind which it goes on, a visit that counts, a valve are moves like all the others
- a game that offers to play a turn or the whole round by itself for the test may do it, and the tester keeps his hands off
  until nothing changes any more. How fast the game runs stays as it is, and "win_now" is no round that was played
- while the others have their turn he waits

One round of such a game may have many rounds inside it (three marks and it is over, every deal is one). Those are its
"parts", and what the game says at the end of each stands in the record. Battles, races and jump games never come here.
"""

from __future__ import annotations

import math
import re
from collections import Counter, deque
from typing import Any

import census as counting
import game_kinds
import left_open
from round_facts import (ENDED, OF_THE_HOST, _ME, _NOISE, _WINNERS, change_words, is_clock, is_page, map_of, number, place_key, progress, reason_of, said, some, standing, stem, stems,
                         told, words)

KINDS = frozenset({"board", "cards", "casino", "puzzle", "story", "farm", "builder"})
TWICE = 2                   # so often something is tried that did not move the game on
CALM = 1.0                  # nothing has moved for so long: now a press can be seen for what it does
QUICK = 0.35                # and in a game in which nobody else has a turn
NOTHING_YET = 2.6           # a card needs a moment to fly: only then a press has done nothing
BUSY = 12.0                 # in a game that never rests somebody has to press at some time all the same
PATIENCE = 8.0              # hands off until nothing has changed for so long
OTHERS = 14.0               # so long the others may think
EXPLORE = 0.4               # of the first round is for trying everything once; then the game may play by itself
WAYS_MOST = 120             # so many different presses at most count as learning
GIVE_UP = 60.0              # nothing moves on any more, whatever is pressed
SHOWN_AFTER = 45.0          # where the game knows its next right move, he does not look that long for it alone
ALONE = 0.4                 # and so much of the time for a round he may spend on learning it by heart before that
COMES_LATER = 3.0           # "serve a guest" does nothing before the first guest has come: what has only just come up gets a second try so much later
JUST_UP = 8.0
WAITED_FOR = 45.0           # nobody who has always moved within seconds thinks for so long
RAN_ALL_THE_TIME = 0.7      # a clock that ran for so much of the round before does not only count while something moves
GOES_ON_WITHIN = 20.0       # after a pause what he presses has to change something within this time
DUE_AFTER = 8               # so many moves later what did nothing gets another try, and then twice as many later each time
UNDER_MOST = 8              # so many presses on a page that he has opened himself, then he shuts it
PART_LEAST = 3.0            # two ends of a part within this time are one and the same
SAID_AT_LAST = 15.0         # as long may it take until the game has turned the cards over and given the mark
SAID_AFTER = 2.5            # what a game says at the end of a part comes within this time
SECOND_LEAST = 45.0         # a second round is worth beginning with this time left
LONG_EVENING = 600.0        # from here on the owner is asked whether a game is too long: the test itself has only a few minutes
BY_HAND = 40.0              # so long the tester plays with his own hands in each further deal
PATIENT = 8                 # after so many moves of his own a key that fits to nothing the game offers is tried as well
KEYS_MOST = 45.0            # for keys and clicks that only do something at a certain moment, all together
LEVELS_MOST = 12            # so many puzzles or chapters after the first one
KEY_SECONDS = 4.0           # for one key; a click looks for its place two and a half times as long

_NO_WORK = some("pause menu quit exit leave")      # the tour through the pages tries these keys
_TURN = some("turn step stage chapter day night deal hand trick wave month year week season scene act move lap round")
_PART = ("deal", "hand", "day", "chapter", "match", "night", "week", "season", "scene", "trick", "stage", "round", "set", "leg", "level")
_PART_STEMS = {stem(word): word for word in _PART}
_FINISHED = some("over finished done played ended complete completed")
_SAYS = some("winner loser win lose won lost mark score point last result total")
_GOODS = some("coin money gold score cash earned basket harvested crop fruit ripe friend trust fame reputation known found clue letter happy people houses")
_COUNTS = some("moves steps turns presses undo clicks tries")
_SPEED = some("speed fast faster slow slower quick quicker timescale tempo hurry")
_NEVER = frozenset({"win_now", "lose_now", "last_now", "end_now", "next_right_move"})
_LOOKS = some("open show read view look watch inspect examine peek zoom check close shut hide toggle pause unpause escape esc stroke pet wave "
              "greet listen admire help rules")
_STRENGTH = some("easy hard harder strong weak middle medium normal difficult difficulty beginner expert strength master novice gentle leicht mittel schwer")
_SWITCHES = some("open close shut")
_SETTING = some("choose set select pick play against start begin new difficulty strength level game mode opponent others computer player to at with on for as be how make it "
                "leicht mittel schwer stark schwach spiel gegner") | {"the", "a", "an", "of", "in", "this", "your", "my", "very", "more"}
_BY_ITSELF = re.compile(
    r"\b(play|finish|complete|end|run)s? (\w+ )?(the |my |your |this |a )?(whole|entire|full|rest of (the|my|this)|all( of)? (the|my)) (\w+ )?"
    r"(turns?|rounds?|games?|match|deal|hand|day|chapter|level|puzzle|evening)\b|"
    r"\bplay\w*\b.{0,30}\b(to (its|the|an) end|until (the|it|somebody|there)|by itself|on its own|for (me|you))\b|\bauto[- _]?(play|pilot|matic|run)\w*|"
    r"\bplays? (it|itself|on) (alone|by itself|automatically)\b|\blet (the )?(game|computer) play\b|"
    r"\bspiel\w*\b.{0,30}\b(bis zum ende|von selbst|allein|ganze\w*)\b", re.I)
_REACH = (some("game match everything campaign"), some("round deal hand day chapter level puzzle stage"), some("turn move trick"))
_HANDS_OFF = some("itself auto autoplay automatic automatically autopilot")
_BESIDE = frozenset({"neighbour", "neighbor", "opponent", "player", "partner", "side"})
_OFF = frozenset({"", "no", "off", "none", "false", "nobody", "manual"})
_ALWAYS = frozenset({"the", "of", "in", "this", "your", "my"})


def is_quiet(template: Any) -> bool:
    """Is this a game to be played this way? What nobody knows is played as ever."""
    if not template or counting.lively(template):
        return False
    sort, kind = counting.sort_of_game(template), str(game_kinds.part(template).get("id") or "")
    if sort in ("race", "side"):
        return False
    if kind:
        return kind in KINDS
    idea = template["idea"] if isinstance(template.get("idea"), dict) else {}
    return sort in ("board", "story", "builder") and not counting._FIGHT.search(f"{idea.get('name')} {idea.get('one_line')} {idea.get('pitch')}")


def by_itself(name: str, about: str) -> int:
    """0: no. Else how far the game plays then without the tester: 1 a turn, 2 a round, 3 the whole game."""
    text = f"{name.removeprefix('hud:').replace('_', ' ')}. {about}"
    if name in _NEVER or stems(name) & _SPEED or not _BY_ITSELF.search(text):
        return 0
    named = stems(name)
    return next((3 - place for place, group in enumerate(_REACH) if named & group), next((3 - place for place, group in enumerate(_REACH) if stems(about) & group), 1))


def only_looks(name: str) -> bool:
    """It opens, shuts, looks at something or pauses, as far as its name tells."""
    named = words(name.removeprefix("hud:"))
    return bool(named) and (stem(named[0]) in _LOOKS or stem(named[-1]) in some("escape esc pause") or left_open.shuts(name))


def _does(row: dict) -> frozenset[str]:
    """The first word of what a key does: "Draws the card under the mouse"."""
    return stems(" ".join(words(row["does"])[:1]))


def strength_of(act: Any) -> bool:
    """"choose easy", "strong opponents": nothing else is in the name than how hard it is. "Take the easy way through the valley" and "draw the
    middle card" are moves."""
    named = {word for word in words(act.name.removeprefix("hud:")) if not word.isdigit()}
    return act.kind in ("select", "do", "setup") and bool(act.mine & _STRENGTH) and not left_open.opens(act.name) \
        and all(word in _SETTING or stem(word) in _STRENGTH | _SETTING for word in named)


def is_switch(name: str) -> bool:
    """A door, a gate, a valve, a drawer: open and shut are two ways it can stand, and no page lies over the game."""
    verb = left_open.verb(name)
    return stem(verb) in _SWITCHES and bool(left_open.thing_of(name)) and not left_open.is_page_like(name)


def _counted(key: str) -> bool:
    """A fact that can tell that the game goes on: no clock, no page, no place where somebody stands."""
    parts = key.split("/")
    return parts[0] not in OF_THE_HOST and parts[0] != "hud" and not is_clock(key) and not is_page(key) and not stems(parts[-1] if parts[-1] != "count" else key) & _NOISE


def log_excused(player: Any) -> float:
    """Until then it stood still because of the tester himself."""
    return player.log.excused


class Deed:
    """One action, and what came of it so far."""

    def __init__(self) -> None:
        self.tries = 0
        self.moved = 0      # how often the game went on by it
        self.strong = 0     # and how often by a turn, a day or a number that had never been so high
        self.always: set[str] | None = None     # the facts that went on every single time
        self.goals: Counter[str] = Counter()    # which facts it moved on that the goal speaks of
        self.dry = False    # the last time nothing came of it
        self.since = 0      # how many moves had gone on when it was tried last
        self.leads = 0      # what it opened was used, and that moved the game on
        self.last = -99.0

    def told(self) -> str:
        return "it moved the game on" + (f" {self.moved} of {self.tries} times" if self.tries > 1 else "") if self.moved else "the game did not go on by it"


class Quiet:
    def __init__(self, player: Any) -> None:
        self.p = player
        self.deeds: dict[str, Deed] = {}
        self.rises: Counter[str] = Counter()        # how often each fact went on that the goal speaks of
        self.presses = self.went = 0                # all of them, and those that moved the game on
        self.led: dict[tuple, Any] = {}             # (how it stood, action) -> how it stood then
        self.recent: deque[str] = deque(maxlen=6)
        self.pressed_at: deque[float] = deque(maxlen=24)
        self.answers: deque[float] = deque(maxlen=12)       # so long after a press the game showed what it did
        self.record: dict | None = None
        self.key_tries: dict[str, int] = {}
        self.key_seconds, self.next_key, self.looks_for = 0.0, 0.0, ""
        self.went_on = 0                    # so many times to the next puzzle, by the button after a win
        self.brought: dict[str, str] = {}   # what can be done only since something was opened, and what opened it
        self.verbs: set[str] = set()        # what the moves of the game do, by their first words: "draw", "push", "offer"
        self.begin(None)

    # -- a round begins and ends ------------------------------------------------------
    def begin(self, record: dict | None) -> None:
        now = self.p.now()
        self.record, self.at, self.seen_to = record, now, now
        self.known: dict[str, set] = {key: {value} for key, value in self.p.log.now.items()}
        self.high = {key: value for key, value in self.p.log.now.items() if number(value)}
        self.low = dict(self.high)
        self.events: list[tuple[float, str, bool]] = []     # (when, which fact, is it a strong one)
        self.moved_at = self.changed_at = self.learnt_at = now      # the game went on; something changed at all; a press showed something new
        self.turns = self.my_moves = self.helped = 0
        self.forgot = False
        self.parts: list[dict] = []
        self.part_at, self.ending = now, None
        self.off: dict | None = None        # the game plays by itself: since when, by which action
        self.open_deed: dict | None = None  # pressed, and nobody has seen yet what came of it
        self.set_strength = False
        self.next_check = now + WAITED_FOR
        self.under: tuple[str, int] = ("", 0)       # the page he has opened, and how often he has pressed something on it
        self.next_look, self.mains = now, 0
        self.nothing_since: float | None = None
        self.new_part, self.tried_in_part = 0, 0
        level = self.p.state.get("level") if record is not None else None
        if isinstance(level, str) and level and place_key(level) != place_key(str(record.get("map"))):
            record["level"] = level         # one map of the plan, and several puzzles or chapters on it

    def finish(self, record: dict) -> None:
        """What was really played stands in the record, also when nobody came to the end of it."""
        now = self.p.now()
        self.see(now)
        if self.ending:
            self._part_ends(now, True)
        record["turns"] = self.turns or self.my_moves
        if not self.turns:
            record["counted"] = "moves"     # this game does not say its turns: these are the presses that moved it on
        if self.parts:
            record["parts"] = self.parts
        if self.helped:
            record["by_itself"] = self.helped
        if record["result"] in ENDED:
            who = next((told(self.p.state[key]) for key in _WINNERS if isinstance(self.p.state.get(key), str) and self.p.state[key]), None)
            record["winner"] = who or ("the player" if record["result"] == "won" else "nobody" if record["result"] == "draw" else
                                       "not the player" if record["result"] == "lost" else "the game does not say")
        else:
            record["why"] = record.get("why") or self.why(now)
            record["far"] = self.far()
        self.record = None

    def why(self, now: float) -> str:
        """Why there was no end: "long", "lost way" or "hung"."""
        if self.hangs(now):
            return "hung"
        return "long" if now - max(self.moved_at, self.learnt_at) < 30 or self.off else "lost way"

    def hangs(self, now: float) -> str | None:
        """The game itself does not go on, whatever anybody presses, and that is no riddle: it is the turn of somebody who never moves although he
        always did before, or its clock ran all the time and stands. What is wrong, or None. A tester who does not know what to do proves nothing."""
        log, still = self.p.log, now - max(self.moved_at, self.changed_at, log_excused(self.p), self.at)
        if self.p.moment != "play" or self.off or still < WAITED_FOR or left_open.way_back(self.p):
            return None
        who = self._whose()
        if who and not any(act.kind in ("do", "select", "next") and not self.looks(act.name) for act in self.p.offers):
            waits = self._waits(who[0])
            if len(waits) >= 2 and still >= max(WAITED_FOR, 4.0 * max(waits)):
                return f"it was the turn of {who[1]} for {round(still)} seconds, nothing could be done meanwhile, and nothing changed; before that such a turn took {max(1, round(max(waits)))} seconds at most"
        tried = [deed for deed in self.deeds.values() if deed.last > now - still and deed.moved >= 2 and deed.dry]
        ran = log.clock_ran(self.at, now - still)
        if ran and ran >= RAN_ALL_THE_TIME and log.clock_stands(still - 3.0) and sum(act["at"] > now - still for act in log.acts) >= TWICE and tried:
            return f"its clock had run all the time and stood for {round(still)} seconds, and what had moved the game on before did nothing any more"
        return None

    def _whose(self) -> tuple[str, str] | None:
        """(the fact, the name) when the game says that somebody else has his turn."""
        for key, value in self.p.state.items():
            if isinstance(value, str) and value and stem("turn") in stems(str(key)) and len(value) < 40 and not set(words(value)) & _ME:
                if any(isinstance(old, str) and set(words(old)) & _ME for old in self.known.get(str(key), ())):
                    return str(key), value
        return None

    def _waits(self, key: str) -> list[float]:
        """How long the others took for their turns in this round, one after the other."""
        out, since = [], None
        for at, value in self.p.log.between(key, self.at, self.p.now()):
            if isinstance(value, str) and set(words(value)) & _ME:
                out += [at - since] if since is not None else []
                since = None
            elif since is None:
                since = at
        return out

    def far(self) -> str:
        """How far it came, in the words of the game: "2 deals finished; your marks 1 of 3"."""
        out = []
        for kind in dict.fromkeys(part["what"] for part in self.parts):
            many = sum(part["what"] == kind for part in self.parts)
            out.append(f"{many} {kind}{'s' if many > 1 else ''} finished")
        shows = [str(value)[:80] for key, value in self.p.state.items() if isinstance(value, str) and value and stems(str(key)) & some("progress")]
        stand = self.p.stand.get("goal")
        out += shows[:2] or ([f"{round(100 * stand)} percent of the goal"] if stand is not None else [])
        return "; ".join(out)

    # -- what happens -------------------------------------------------------------------
    def see(self, now: float) -> None:
        """Everything that has changed since the last time, and whether the game went on by it."""
        log = self.p.log
        for key, line in log.series.items():
            if line[-1][0] <= self.seen_to or not _counted(key):
                continue
            fresh = [(at, value) for at, value in log.between(key, self.seen_to, now)]
            # Somebody who walks or a plant that grows changes all the time; that is no step of the game.
            glides = self._glides(key, now)
            for at, value in fresh:
                old = log.value(key, at - 1e-6)
                if value is None or key not in self.known:      # came up just now: a new fact is news when it says something
                    new = value not in (None, False, 0, "", ())
                    self.known.setdefault(key, set())
                else:
                    new = value not in self.known[key]
                turn = bool(stems(key.rpartition("/")[2]) & _TURN) and key.count("/") < 2 and value is not None and old is not None
                if number(value):
                    news = value > self.high.get(key, value - 1) or value < self.low.get(key, value + 1)
                    self.high[key], self.low[key] = max(self.high.get(key, value), value), min(self.low.get(key, value), value)
                    new = new and news
                self.known[key].add(value)
                if old != value and not glides:
                    self.changed_at = max(self.changed_at, at)      # also back to what it was before: every lamp is out again
                if turn and old != value:
                    self._turn(key, old, value, at)
                if not glides and (new or turn):
                    strong = turn or number(value) or isinstance(value, tuple) and all(re.fullmatch(r"-?[\d.]+", str(one)) for one in value)
                    self.events.append((at, key, strong))
                    self.moved_at = max(self.moved_at, at)
        self.seen_to = now
        self.events = self.events[-400:]
        if self.ending and now - self.ending["at"] > SAID_AFTER and (not self.ending["flag"] or now - self.ending["at"] > SAID_AT_LAST or not log.now.get(self.ending["flag"])
                                                                     or self.p.moment != "play" or any(act.kind == "next" for act in self.p.offers)):
            self._part_ends(now)

    def _turn(self, key: str, old: Any, value: Any, at: float) -> None:
        leaf = stems(key.rpartition("/")[2])
        if stem("turn") in leaf and not leaf & _FINISHED and (isinstance(value, str) or number(value) and number(old) and value > old):
            self.turns += 1
        word = next((_PART_STEMS[one] for one in _PART_STEMS if one in leaf), None)
        if word is None or leaf & some("left remaining until this in"):
            return
        over = leaf & _FINISHED
        # "deal_over" says it best, then "days_finished", and "day" alone says that the one before is over.
        tells = 3 if over and value is True else 2 if over and number(value) and number(old) and value > old else \
            1 if not over and number(value) and number(old) and value > old and len(leaf - some("number current count no")) == 1 else 0
        best = max((self._tells(other, word) for other in self.p.log.now), default=0)
        if tells and tells >= best:
            self._part_ends(at, True) if self.ending and at - self.ending["at"] >= PART_LEAST else None
            if not self.ending and at - self.part_at >= PART_LEAST:
                self.ending = {"what": word, "at": at, "flag": key if tells == 3 else ""}

    def _tells(self, key: str, word: str) -> int:
        """How well this fact could say that such a part is over."""
        leaf, value = stems(key.rpartition("/")[2]), self.p.log.now.get(key)
        if key.split("/")[0] in OF_THE_HOST or stem(word) not in leaf or leaf & some("left remaining until this in"):
            return 0
        return 3 if leaf & (_FINISHED - some("played")) and isinstance(value, bool) else 0

    def _part_ends(self, now: float, at_once: bool = False) -> None:
        """A deal, a day, a chapter is over. What the game says of it is looked up a moment later."""
        end, self.ending = self.ending, None
        log, at = self.p.log, end["at"]
        # A flag stands while the cards are turned over and the mark is given; a counter that rose is the next deal already.
        until = min(now, at + (SAID_AT_LAST if end["flag"] else SAID_AFTER))
        found = []
        moved = log.busy(at - 1.6, until)
        for key in log.now:
            named = stems(key)
            if not _counted(key) or key.count("/") > 2 or key not in moved and not (stem("last") in named and named & _SAYS):
                continue
            old, new = log.value(key, at - 1.6), log.value(key, until)
            # Who lost the last deal is said again when it is the same one: then nothing changes, and it is news all the same.
            if new in (None, "", False) or old == new and not isinstance(new, str) or named & _FINISHED and isinstance(new, bool):
                continue
            who = isinstance(new, str) and bool(named & some("winner loser last won lost result")) and len(new) < 40
            if who or named & _SAYS or stem(end["what"]) in named and isinstance(new, str) and len(new) < 40:
                found.append((not who, stem(end["what"]) not in named, not named & _SAYS, len(key), key, old, new))
        found.sort(key=lambda item: item[:5])
        part = {"what": end["what"], "n": sum(one["what"] == end["what"] for one in self.parts) + 1, "at": round(at - self.at, 1),
                "until": round(until - self.at, 1), "seconds": round(at - self.part_at), "says": [change_words(key, old, new) if old != new else f"{said(key)}: {told(new)}" for *_rest, key, old, new in found[:4]]}
        if found and not found[0][0]:
            part["who"] = f"{said(found[0][-3])}: {told(found[0][-1])}"
        part["says"] = part["says"] or self._came_of_it(self.part_at, until)
        self.parts.append(part)
        self.part_at = at

    def _came_of_it(self, begun: float, over: float) -> list[str]:
        """A day has no winner. What it brought: coins, a harvest, a friend."""
        log = self.p.log
        pairs = [(key, log.value(key, begun), log.value(key, over)) for key in log.now if _counted(key) and key.count("/") < 2 and stems(key) & _GOODS]
        changed = [(key, old, new) for key, old, new in pairs if number(old) and number(new) and old != new]
        return [change_words(*one) for one in sorted(changed, key=lambda one: (not stems(one[0]) & some("coin money gold score"), len(one[0])))[:3]]

    # -- one decision -------------------------------------------------------------------
    def deed(self, name: str) -> Deed:
        return self.deeds.setdefault(name, Deed())

    def _glides(self, key: str, now: float) -> bool:
        """It changes all the time by itself. What changes once with every quick press of the tester does not."""
        changes = len(self.p.log.between(key, now - 5.0, now))
        return changes >= 5 and changes > 1 + 1.5 * sum(at > now - 6.0 for at in self.pressed_at)

    def situation(self) -> tuple:
        """How it stands, without clocks, places and counted presses: a puzzle that is back at its start stands as it stood then."""
        log, now = self.p.log, self.p.now()
        facts = tuple(sorted((key, str(value)) for key, value in log.now.items() if _counted(key) and not (stems(key) & _COUNTS and number(value))
                             and not self._glides(key, now)))
        return facts, frozenset(act.name for act in self.p.offers), map_of(self.p.state)        # what is right in the first puzzle is wrong in the second

    def pressed(self, name: str) -> None:
        """Somebody presses this now. What came of it is seen later."""
        self._settle(self.p.now(), True)
        if self.ending:
            self._part_ends(self.p.now(), True)
        now = self.p.now()
        deed = self.deed(name)
        deed.tries += 1
        deed.last, deed.since = now, self.went
        self.recent.append(name)
        self.pressed_at.append(now)
        self.open_deed = {"name": name, "at": now, "stood": self.situation()}
        reach = by_itself(name, self.p.offered.get(name, ""))
        self.set_strength = self.set_strength or self.sets_strength(name)       # once in a round is enough: to choose it again moves nothing on
        if reach:
            self.helped += 1
            self.off = {"name": name, "at": now, "offered": frozenset(act.name for act in self.p.offers)}
        elif not self.looks(name):
            self.off, self.mains = None, self.mains + 1

    def looks(self, name: str) -> bool:
        """It only opens, shuts or looks: by its name, until he has seen that the game goes on by it."""
        if not only_looks(name) or is_switch(name):
            return False
        deed = self.deed(name)
        return not (deed.tries >= TWICE and deed.always) and not (deed.leads and 3 * deed.leads >= deed.tries)

    def sets_strength(self, name: str) -> bool:
        """One of several ways how hard it can be. A single one of that name is a move like any other."""
        act = self.p.acts.get(name)
        return act is not None and strength_of(act) and sum(map(strength_of, self.p.acts.values())) > 1

    def _settle(self, now: float, at_once: bool = False) -> bool:
        """Has the last press shown what it does? True when there is nothing left to wait for."""
        deed = self.open_deed
        if deed is None:
            return True
        self.see(now)
        mine = [event for event in self.events if event[0] > deed["at"]]
        calm = now - max(self.moved_at, self.changed_at) >= self._calm()
        if not at_once and not ((mine or self.changed_at > deed["at"] and not self.others_turn(now)) and calm or now - deed["at"] >= (BUSY if mine else 0.8 if left_open.open_now(self.p) else self._nothing_yet())):
            return False
        name = deed["name"]
        done, strong = self.deed(name), any(event[2] for event in mine)
        rose = {event[1] for event in mine if event[2]}
        done.always = rose if done.always is None else done.always & rose
        looks = only_looks(name)
        self.presses += 1
        done.dry = not mine
        if strong or mine and not looks:
            done.moved += 1
            self.went += 1
            done.strong += strong
            goals = {key for key in rose if stems(key) & self.p.wish}
            done.goals.update(goals)
            self.rises.update(goals)
            self.my_moves += not self.looks(name)
            if name in self.brought:
                self.deed(self.brought.pop(name)).leads += 1
        then = self.situation()
        if left_open.opens(name):
            self.brought.update({other: name for other in then[1] - deed["stood"][1] if other != name and not left_open.shuts(other)})
        if (deed["stood"], deed["name"]) not in self.led and len(self.led) < WAYS_MOST and any(then == stood or then == led for (stood, _name), led in self.led.items()):
            self.learnt_at = now        # a game that comes back to what it was can be learnt by heart: a lock, a row of switches
        self.led[(deed["stood"], deed["name"])] = then
        if mine or self.changed_at > deed["at"]:
            self.answers.append((mine[0][0] if mine else self.changed_at) - deed["at"])
        self.open_deed = None
        return True

    def _nothing_yet(self) -> float:
        """So long he waits before he says that a press did nothing. A game that has always answered at once is not waited for that long."""
        return NOTHING_YET if len(self.answers) < 5 or self._calm() == CALM else min(NOTHING_YET, 0.5 + 2.0 * max(self.answers))

    def _calm(self) -> float:
        return CALM if any(isinstance(value, str) and stem("turn") in stems(key) for key, value in self.p.state.items()) else QUICK

    def my_turn(self) -> bool | None:
        """None: this game does not say whose turn it is."""
        said_so = [set(words(value)) for key, value in self.p.state.items() if isinstance(value, str) and stem("turn") in stems(str(key)) and len(value) < 40]
        return any(named & _ME for named in said_so) if said_so else None

    def others_turn(self, now: float) -> bool:
        """The game says that somebody else has his turn, and it goes on. Where it offers the next deal, nobody has one."""
        if any(act.kind == "next" for act in self.p.offers):
            return False
        for key, value in self.p.state.items():
            if isinstance(value, str) and stem("turn") in stems(str(key)) and len(value) < 40 and now - self.moved_at < OTHERS:
                mine = {old for old in self.known.get(key, ()) if isinstance(old, str) and set(words(old)) & _ME}
                if mine and value not in mine:
                    return True
        return False

    def plays_by_itself(self, now: float) -> bool:
        """Hands off as long as the game does what the tester let it do."""
        if not self.off:
            return False
        since, rests = self.off["at"], now - max(self.moved_at, self.off["at"])
        says = [str(value).strip().lower() in _OFF for key, value in self.p.state.items()
                if isinstance(value, (str, bool)) and stems(str(key)) & _HANDS_OFF and not is_clock(str(key))]
        goes_on = [act.name for act in self.p.offers if act.kind == "next" and act.name not in self.off["offered"]]
        if self.p.moment != "play" or now - since > 2.0 and (goes_on and rests >= 1.5 or says and all(says) and rests >= 1.0) or rests >= PATIENCE * (3 if says and not all(says) else 1):
            self.off = None
            self._settle(now, True)
            return False
        return True

    def left_alone(self, name: str) -> bool:
        deed = self.deed(name)
        return deed.tries >= TWICE and not (deed.strong or deed.leads if only_looks(name) else deed.moved)

    def worth_a_try(self, name: str, here: tuple | None = None) -> bool:
        """What did nothing twice may do something when it stands otherwise: "draw the pushed card" needs a pushed card, and the switch that put
        all the lamps out may be the right one now that two of them are lit."""
        return not self.left_alone(name) or self.deed(name).tries < 6 * TWICE and (here or self.situation(), name) not in self.led

    def _never(self, act: Any) -> bool:
        return act.name in _NEVER or bool(act.mine & _SPEED) or act.name.startswith(("picture:", "start_map:")) or left_open.shuts(act.name) and not is_switch(act.name)

    def _over(self) -> tuple[Any, set[str]]:
        """What closes the page that he has opened over the game, and what is worth doing on it before. (None, nothing): no page lies there."""
        way = left_open.over_it(self.p)
        close = next((act for act in self.p.offers if act.name == way), None) if way else None
        if close is None:
            return None, set()
        pages = self.under[1] if self.under[0] == way else 0
        here = self.situation()
        more = {name for name in left_open.offers_more(self.p) if pages < UNDER_MOST and self.worth_a_try(name, here) and not self._never(self.p.acts[name])
                and not (only_looks(name) and self.deed(name).tries >= TWICE)}
        return close, more
    def choose(self) -> Any:
        """The next press, or None: now he only looks."""
        p, now = self.p, self.p.now()
        self.see(now)
        if self.plays_by_itself(now) or not self._settle(now):
            return None
        close, on_it = self._over()     # the book, the bag, the map, the talk
        if close and not on_it:
            return close
        if p._under_way(now) or self.others_turn(now) or now - self.moved_at < self._calm() and now - max([self.at, *(deed.last for deed in self.deeds.values())]) < BUSY:
            return None
        doable = [act for act in p.offers if act.kind in ("do", "select", "rest", "next") and not self._never(act)]
        if close:
            self.under = close.name, 1 + (self.under[1] if self.under[0] == close.name else 0)
            return max((act for act in doable if act.name in on_it), key=self._worth, default=close)
        self.under = "", 0
        strengths = [act for act in doable if self.sets_strength(act.name)]
        if act := self.strength_first():
            return act
        doable = [act for act in doable if act not in strengths]
        reach = {act.name: by_itself(act.name, act.about) for act in doable}
        itself = [act for act in doable if reach[act.name] and not self.left_alone(act.name)]
        single = [act for act in doable if not reach[act.name]]
        looks = [act for act in single if self.looks(act.name) and not self.left_alone(act.name) and self.deed(act.name).tries < TWICE]
        if looks and now >= self.next_look and self.mains >= 3:
            self.next_look, self.mains = now + 10.0, 0
            return min(looks, key=lambda act: self.deed(act.name).tries)
        moves = [act for act in single if not self.looks(act.name)]
        waits = [act for act in moves if self._too_soon(self.deed(act.name), now, self._up_since(act.name))]
        if waits and now - self.deed(waits[0].name).last >= COMES_LATER:
            return waits[0]
        fresh = [act for act in moves if not self.deed(act.name).tries and not (waits and left_open.shuts(act.name))]
        if len(self.parts) != self.new_part:
            self.new_part, self.tried_in_part = len(self.parts), 0
        first = sum(not item.get("failed") for item in p.rounds) < 2 and not self.parts and now - self.at < EXPLORE * max(60.0, p.left())
        if fresh and (first or self.tried_in_part < TWICE or not itself or all(act.kind == "next" for act in fresh)):
            self.tried_in_part += 1
            return max(fresh, key=self._worth)
        if waits:
            return None
        if due := [act for act in moves if self._due(self.deed(act.name)) and self.left_alone(act.name)]:
            return min(due, key=lambda act: self.deed(act.name).tries)
        goes_on = [act for act in moves if act.kind == "next" and not self.left_alone(act.name)]
        if goes_on and now - self.moved_at < CALM + 1.0 and (row := self._key_now()) and _does(row) & {stem(words(act.name)[0]) for act in goes_on}:
            return None                 # the key that "deals the cards" is tried first
        by_hand = bool(itself) and self._by_hand(now)
        if by_hand and now < self.next_key + CALM:
            return None
        if itself and not goes_on and not by_hand:
            return max(itself, key=lambda act: reach[act.name])
        return self._best(goes_on or moves) or (min(looks, key=lambda act: self.deed(act.name).tries) if looks else self._last_resort(strengths) or self._again(now))

    def _last_resort(self, strengths: list) -> Any:
        """Nothing else is left: what sounds like a setting may be the way on, and what leaves a talk that began by itself as well."""
        here = self.situation()
        left = [act for act in [*strengths, *(act for act in self.p.offers if left_open.shuts(act.name) and act.kind in ("do", "next", "select"))]
                if (here, act.name) not in self.led and self.deed(act.name).tries < 6 * TWICE]
        return min(left, key=lambda act: self.deed(act.name).tries, default=None)

    @staticmethod
    def _too_soon(deed: Deed, now: float, up: float) -> bool:
        """It came up only a moment ago and did nothing: the guest has to come in first."""
        return deed.dry and (deed.tries == 1 or bool(deed.goals)) and now - up < JUST_UP and deed.last >= up and deed.last - up < COMES_LATER

    def _due(self, deed: Deed) -> bool:
        """"Walk home" did nothing with an empty basket. Some loaves later it may."""
        return TWICE <= deed.tries < 6 * TWICE and self.went - deed.since >= DUE_AFTER * 2 ** (deed.tries - TWICE)

    def _up_since(self, name: str) -> float:
        """Since when it can be done, in this round."""
        since = self.p.now()
        for at, names in reversed(self.p.offers_seen):
            if name not in names:
                return since
            since = at
        return -99.0

    def strength_first(self) -> Any:
        """How hard it is can often only be chosen before the first card lies there: that comes before everything else."""
        offered = [] if self.set_strength else [act for act in self.p.offers if self.sets_strength(act.name) and not self._never(act)]
        self.set_strength = self.set_strength or bool(offered)
        return self._strength(offered) if offered else None

    def _strength(self, offered: list) -> Any:
        """Every round is played at another one."""
        before = [item.get("strength") for item in self.p.rounds if item.get("strength")]
        order = [offered[0], offered[-1], *offered[1:-1]]
        act = next((act for act in order if act.name not in before), order[0])
        if self.record is not None:
            self.record["strength"] = act.name
        return act

    def _best(self, moves: list) -> Any:
        here = self.situation()
        useful = [act for act in moves if not self.left_alone(act.name)]
        open_here = [act for act in useful if (here, act.name) not in self.led] or [act for act in moves if self.left_alone(act.name) and self.worth_a_try(act.name, here)]
        if open_here:
            return max(open_here, key=self._worth)
        step = self._towards(here, {act.name: act for act in moves})
        if step is not None:
            return step
        # Where the turns go round, the board may say nothing else than whose turn it is.
        changing = [act for act in useful if self.led.get((here, act.name)) != here or self.my_turn() is not None and not self.deed(act.name).dry]
        if not changing and self.led and not self.forgot:       # what he knew by heart is of no use any more: this one is another puzzle
            self.forgot = True
            self.led.clear()
            for deed in self.deeds.values():
                deed.tries = deed.tries if deed.moved else min(deed.tries, TWICE)
            return self._best(moves)
        return max(changing, key=self._worth) if changing else None

    def _towards(self, here: tuple, moves: dict) -> Any:
        """Everything was tried as it stands here. The first press on the shortest known way to where something was not."""
        ways: dict[tuple, list] = {}
        for (stood, name), then in self.led.items():
            ways.setdefault(stood, []).append((name, then))
        seen, line = {here}, deque([(here, None)])
        while line:
            stood, first = line.popleft()
            for name, then in ways.get(stood, ()):
                if then in seen or first is None and name not in moves:
                    continue
                start = first or name
                tried = {other for other, _then in ways.get(then, ())}
                if any(other not in tried and not self.looks(other) and (not self.left_alone(other) or self.deed(other).tries < 6 * TWICE) and kind_is_move(self.p, other)
                       for other in then[1]):
                    return moves.get(start)
                seen.add(then)
                line.append((then, start))
        return None

    def _again(self, now: float) -> Any:
        """Nothing is left that moves the game on. A new round is better than nothing at all."""
        self.nothing_since = self.nothing_since or now
        again = [act for act in self.p.offers if act.kind == "again" and not self.left_alone(act.name)]
        return again[0] if again and now - max(self.nothing_since, self.moved_at) > 10 and not any(
            act.name.startswith("hud:") for act in again[:1]) else None

    def _worth(self, act: Any) -> float:
        deed = self.deed(act.name)
        value = 3.0 * deed.moved / deed.tries + deed.strong / deed.tries if deed.tries else 4.2
        value += min(1.5, 0.5 * len(act.words & self.p.wish)) + min(1.0, act.gain * 10) + self._rare(deed)
        value += 2.0 if act.kind == "next" else -2.0 if act.kind == "rest" else 0.0
        if is_switch(act.name):         # whoever has opened a door goes through it before he shuts it again
            value -= 2.0 if left_open.shuts(act.name) else 0.5
        return value - 0.6 * self.recent.count(act.name)

    def _rare(self, deed: Deed) -> float:
        """The goal speaks of coins and of days. Days go by at every press, and coins came only once: what brings the coins is worth more."""
        lifts = [deed.goals[key] / deed.tries * self.presses / self.rises[key] for key in deed.goals]
        return min(3.0, math.log2(1.0 + max(lifts))) if lifts else 0.0

    def _keys_left(self) -> list[dict]:
        """The keys and clicks that nobody has seen working yet and that are worth another try."""
        p = self.p
        return [row for row in p.controls if not row["worked"] and self.key_tries.get(row["press"], 0) < 2 and not stems(row["does"]) & _NO_WORK] if p.keys and p.control_tries and self.key_seconds <= KEYS_MOST \
            and p.left() >= 60 else []

    def _key_now(self) -> dict | None:
        """The key whose work the game offers at this moment: "draws the card under the mouse" when a card can be drawn. One whose word the game
        never offers gets its try later all the same: the names may say it in other words."""
        there = {stem(named[0]) for act in self.p.offers if not self._never(act) and not self.looks(act.name) and (named := words(act.name.removeprefix("hud:")))}
        self.verbs |= there
        fits = [row for row in self._keys_left() if _does(row) & there or self.my_moves >= PATIENT and not _does(row) & self.verbs]
        return min(fits, key=lambda row: (not _does(row) & there, self.key_tries.get(row["press"], 0)), default=None)

    def key_did(self, does: str, offered: set[str], start: float, restless: set[str]) -> str | None:
        """In his own calm turn nobody else does anything. When "offer my cards" was there before the key that "offers your row", and is not there any
        more after it, and the turn or the step went on with it, then the key did it, whatever words the game has for that."""
        p, verb = self.p, stems(" ".join(words(does)[:1]))
        if not self.looks_for or not any(verb & {stem(named[0])} for name in offered - {act.name for act in p.offers} if (named := words(name))):
            return None
        changed = {key: pair for key, pair in p.log.flickers(start, p.now(), gone=True).items() if key not in restless and _counted(key)}
        key = min(changed, key=lambda one: (not stems(one) & _TURN, len(one)), default=None)
        return change_words(key, *changed[key]) if key else None

    def _by_hand(self, now: float) -> bool:
        """The first deal, day or chapter the game may play by itself. In the next ones the tester keeps his own hands on it for some turns, as long as
        there is a key left that nobody has seen working."""
        if not self.parts or self.my_turn() is False or now - self.part_at > BY_HAND:
            return False
        return any(_does(row) & self.verbs for row in self._keys_left()) or self._key_now() is not None

    def try_a_key(self, now: float) -> bool:
        """The real keys and clicks that did nothing before the first card lay there, one of them each time the tester has his turn."""
        p = self.p
        if self.off or not self._keys_left():
            return False
        mine = self.my_turn()
        if any(act.kind == "next" for act in p.offers):
            mine = True         # the deal is over and nobody has a turn: whoever likes deals the next one
        if mine is False or mine is None and self.my_moves < 1 or now < self.next_key or now - self.moved_at < CALM or self.others_turn(now) \
                or left_open.open_now(p) or p._under_way(now) or not self._settle(now):
            return False
        row = self._key_now()
        if row is None:
            return False
        self.key_tries[row["press"]] = self.key_tries.get(row["press"], 0) + 1
        self.looks_for = row["does"]
        p._try_controls(row, KEY_SECONDS)
        self.looks_for = ""
        self.key_seconds += p.now() - now
        self.next_key = p.now() + 2.0
        self.see(p.now())
        return True

    def spots(self) -> list[tuple[int, int]]:
        """Where a click may do what is promised, in a wide net over the whole picture: the own cards lie below, those of the neighbour at his side."""
        wide, high = self.p.keys.size()
        named = set(words(self.looks_for))
        x = 0.8 if "right" in named and named & _BESIDE else 0.2 if "left" in named and named & _BESIDE else 0.5
        y = 0.8 if x == 0.5 and named & {"own", "your", "hand"} else 0.45
        net = [((column + 0.5) / 14, (row + 0.5) / 9) for column in range(14) for row in range(9)]
        net.sort(key=lambda at: ((at[0] - x) * 1.2) ** 2 + (at[1] - y) ** 2)
        return [(int(one * wide), int(other * high)) for one, other in net]

    def next_one(self) -> bool:
        """Every map of the list is won, and the page after the win leads on to another puzzle or chapter: a person presses that."""
        p = self.p
        on = next((act for act in p.offers if act.kind == "next"), None)
        if not p.rounds or p.rounds[-1]["result"] != "won" or p.moment not in ENDED or on is None or self.went_on >= LEVELS_MOST or not p._time_for_more():
            return False
        self.went_on += 1
        page = p._page()
        if not p.press(on, lambda: p._page() != page):
            return False
        p.wanted = None                 # it is not the map that was asked for before
        if not p.enter(None):
            return False
        p.round(max(SECOND_LEAST, p._spare()), "goal")
        return True

    def goes_on(self, seconds: float = GOES_ON_WITHIN) -> tuple[str | None, int]:
        """He plays on until something in the game changes by it: (what, how often he pressed). Without a clock that runs by itself this is the only
        way to see that a round goes on after a pause. Where all that time nothing can be pressed at all, and nobody else has his turn, that counts
        like pressing in vain."""
        p = self.p
        if self.at < p.round_at:
            self.begin(None)
        p.look()
        begun, pressed, could = p.now(), 0, False
        self.see(begun)
        while p.now() - begun < seconds and p.moment == "play":
            if self.changed_at > begun + 0.05:
                key = next((key for key in p.log.busy(begun, p.now()) if _counted(key)), None)
                if key:
                    return change_words(key, p.log.value(key, begun), p.log.now.get(key)), pressed
            could = could or bool(self._whose()) or any(act.kind in ("do", "select", "next", "rest") and not self._never(act) for act in p.offers)
            act = self.choose()
            if act:
                p.do(act)
                pressed += not self.looks(act.name)
            p.sleep(0.5)
            p.look()
            self.see(p.now())
        return ("the round came to its end", pressed) if p.moment in ENDED else (None, pressed if could else TWICE)

    # -- the second player plays on ------------------------------------------------------
    def watch_rounds(self) -> None:
        """A round that Jev plays to its end counts like any other. Called with every state that he sees."""
        p, now = self.p, self.p.now()
        if self.record is None and p.moment == "play":
            record = {"map": p._map_now() or p.wanted or "the game", "result": "time", "seconds": 0, "progress": None, "style": "jev", "from": round(now, 1), "moments": {}, "stuck": [], "reason": ""}
            p._new_round(now)
            p.rounds.append(record)
            p.log.rounds.append(record)
            self.begin(record)
        elif self.record is not None and p.moment in ENDED:
            self._second_ends(p.moment)
        elif self.record is not None and p.moment == "play":
            self.see(now)
            self._settle(now)
            p.stand = standing(p.log.now, p.first, p.wish, p.asked)

    def _second_ends(self, result: str) -> None:
        p, now, record = self.p, self.p.now(), self.record
        record.update(result=result, to=round(now, 1), seconds=round(now - self.at), progress=1.0 if result == "won" else progress(p.stand),
                      reason=reason_of(p.state) if result == "lost" else "")
        if result == "time":
            record.update(cut=True, note="the time of the test was up before anybody had won or lost")
        self.finish(record)

    def second_is_done(self) -> None:
        if self.record is not None:
            self._second_ends("time")
            if self.p.rounds[-1]["seconds"] < 10:
                self.p.rounds.pop()         # he had only just begun it

    # -- when it is over ----------------------------------------------------------------
    def no_use(self, record: dict, now: float, since: float, limit: float) -> str | None:
        """Why this round is not worth going on with, or None. A quiet round that still goes on is never cut short for being slow."""
        self.see(now)
        if since >= limit:
            record["why"] = self.why(now)
            note = self.p._time_is_up(record, limit, "goal")
            if record["why"] != "long":
                return note
            record["cut"] = True        # it was still going on, however long that was: nobody has seen that it does not end
            return "the time of the test was up before anybody had won or lost"
        # Where the game can show the way, there has to be time left to see whether that way leads to the end. What he has learnt he still knows after it.
        learnt = self.learnt_at if not self.p.right_move or since < ALONE * limit else 0.0
        rests = now - max(self.moved_at, learnt, self.at, self.p.log.excused)
        if now >= self.next_check:
            self.next_check = now + 5.0
            if hung := self.hangs(now):
                record.update(why="hung", hung=hung, frozen=round(now - max(self.moved_at, self.changed_at)))
                return f"the game did not go on: {hung}"
        if self.off or self.p._under_way(now):
            return None
        if rests > (SHOWN_AFTER if self.p.right_move else GIVE_UP):
            if any(self.p.stand.get(part) is not None for part in ("goal", "foe", "near")):
                record["stopped"] = round(rests)
            record["why"] = self.why(now)
            return f"for {round(rests)} seconds nothing that was pressed moved the game on"
        return None


def kind_is_move(player: Any, name: str) -> bool:
    act = player.acts.get(name)
    return act is None or act.kind in ("do", "select", "rest", "next")


# ---------------------------------------------------------------------------
# What was played, in words
# ---------------------------------------------------------------------------

def lines(item: dict, limit: int = 9) -> list[str]:
    """One round of the record for the examiner: the rounds inside it, who had it, how many turns, or why it has no end."""
    out = []
    if item.get("level"):
        out.append(f"  this was \"{item['level']}\"")
    if item.get("strength"):
        out.append(f"  it was played with \"{item['strength']}\"")
    parts = item.get("parts") or []
    for part in parts[:limit]:
        out.append(f"  {part['what']} {part['n']} was over after {part['seconds']} s" + (f": {'; '.join(part['says'][:3])}" if part.get("says") else ""))
    if len(parts) > limit:
        out.append(f"  and {len(parts) - limit} more of them")
    if item.get("turns"):
        helped = f", {item['by_itself']} times the game played by itself for the tester" if item.get("by_itself") else ""
        out.append(f"  {item['turns']} presses moved the game on{helped}" if item.get("counted") == "moves" else f"  {item['turns']} turns were played{helped}")
    if item.get("winner"):
        out.append(f"  who won: {item['winner']}")
    if item.get("why"):
        out.append("  no end: " + {"long": "it was still going on when the time of the test was up", "lost way": "the tester did not know how to go on, nothing he pressed moved the game any more",
                                   "hung": "the game itself stood still, its clock too"}.get(item["why"], item["why"]) + (f". So far: {item['far']}" if item.get("far") else ""))
    return out


_OWNER = {          # English, German; first when nothing came to an end, then when some deals, days or chapters did
    "long": (("No round came to its end in the test: after {minutes} it was still going on.", "Keine Runde ist im Test zu Ende gegangen: nach {minutes} lief sie noch."),
             ("The test saw {far} to the end, but not the end of a whole game: after {minutes} it was still going on.",
              "Der Test hat {far} zu Ende gespielt, aber kein ganzes Spiel: nach {minutes} lief es noch.")),
    "lost way": (("No round came to its end in the test: my test player did not find out how to go on.", "Keine Runde ist im Test zu Ende gegangen: mein Testspieler wusste nicht, wie es weitergeht."),
                 ("The test saw {far} to the end, and then my test player did not find out how to go on.",
                  "Der Test hat {far} zu Ende gespielt, und dann wusste mein Testspieler nicht, wie es weitergeht.")),
    "hung": (("No round came to its end in the test: after {minutes} the game stood still.", "Keine Runde ist im Test zu Ende gegangen: nach {minutes} blieb das Spiel stehen."),
             ("The test saw {far} to the end, and after {minutes} the game stood still.", "Der Test hat {far} zu Ende gespielt, und nach {minutes} blieb das Spiel stehen.")),
}
_SHORTER = (" If that is too long for one evening, tell me and I make it shorter.", " Wenn dir das zu lang ist, sag es mir, dann mache ich es kürzer.")


def _minutes(seconds: float, german: bool) -> str:
    if seconds < 90:
        return f"{round(seconds)} {'Sekunden' if german else 'seconds'}"
    whole = round(seconds / 60)
    return f"{whole} {'Minuten' if german else 'minutes'}"


def owner_line(record: dict | None, template: Any, german: bool = False) -> str:
    """One sentence for the owner when no round of a quiet game came to its end. "" when one did, or when nobody can tell."""
    rounds = [item for item in (record or {}).get("rounds") or [] if isinstance(item, dict) and not item.get("failed")]
    if not is_quiet(template) or not rounds or any(item.get("result") in ENDED for item in rounds) or (record or {}).get("no_end"):
        return ""
    item = max(rounds, key=lambda one: one.get("seconds") or 0)
    if item.get("why") not in _OWNER:
        return ""
    parts, far = item.get("parts") or [], ""
    if parts:
        name, many = _PART_NAME.get(parts[-1]["what"], (parts[-1]["what"], parts[-1]["what"] + "s", parts[-1]["what"], parts[-1]["what"])), len(parts)
        count = {1: ("one", "eine" if name[2][-1:] == "e" or name[2] in ("Nacht", "Partie") else "ein" if name[2] in ("Kapitel", "Level") else "einen")}.get(many, (str(many), str(many)))[german]
        far = f"{count} {name[(2 if german else 0) + (many > 1)]}"
    said = _OWNER[item["why"]][bool(parts)][german].format(minutes=_minutes(item.get("seconds") or 0, german), far=far)
    return said + (_SHORTER[german] if item["why"] == "long" and (item.get("seconds") or 0) >= LONG_EVENING else "")


_PART_NAME = {      # one, several, eins, mehrere: a deal is a round for whoever plays
    "deal": ("round", "rounds", "Runde", "Runden"), "hand": ("round", "rounds", "Runde", "Runden"), "day": ("day", "days", "Tag", "Tage"),
    "chapter": ("chapter", "chapters", "Kapitel", "Kapitel"), "match": ("match", "matches", "Partie", "Partien"), "night": ("night", "nights", "Nacht", "Nächte"),
    "week": ("week", "weeks", "Woche", "Wochen"), "season": ("season", "seasons", "Jahreszeit", "Jahreszeiten"), "scene": ("scene", "scenes", "Szene", "Szenen"),
    "trick": ("trick", "tricks", "Stich", "Stiche"), "stage": ("stage", "stages", "Abschnitt", "Abschnitte"), "round": ("round", "rounds", "Runde", "Runden"),
    "set": ("set", "sets", "Satz", "Sätze"), "leg": ("round", "rounds", "Runde", "Runden"), "level": ("level", "levels", "Level", "Level")}

_LENGTH = re.compile(r"\b(?:a|each|one|every|the whole|whole)? ?(?:round|game|match|evening|day|chapter|level)s?\b[^.]{0,40}?\b(\d+|two|three|four|five|six|eight|ten|twelve|fifteen|twenty|thirty)"
                     r"(?: (?:to|or|-) (\d+|two|three|four|five|six|eight|ten|twelve|fifteen|twenty|thirty))? minutes\b", re.I)


def planned_seconds(template: Any) -> float | None:
    """How long one round shall take when the plan says it: the upper end of "five to ten minutes"."""
    from round_facts import NUMBERS
    try:
        import table_proof          # the finished table knows its own plan
        found = table_proof.minutes(template)
        if isinstance(found, (int, float)) and found > 0:
            return 60.0 * found
    except (ImportError, AttributeError, KeyError, TypeError, ValueError):
        pass
    parts = [template.get(part) for part in ("idea", "play")] if isinstance(template, dict) else []
    texts = [str(value) for part in parts if isinstance(part, dict) for value in part.values() if isinstance(value, (str, list))]
    match = _LENGTH.search(" ".join(texts))
    if not match:
        return None
    last = match[2] or match[1]
    return 60.0 * (int(last) if last.isdigit() else NUMBERS.get(last.lower(), 0)) or None


def without_end(found: dict) -> list[dict]:
    """The plan names the number that ends the game, it was passed long ago, and the game went on (quiet_proof.no_end)."""
    item = found.get("no_end")
    if not item:
        return []
    return [{"what": "The game does not end when it should, it just goes on.", "fix": f"The plan says: \"{item['says']}\" In the test {item['shows']}, and {item['seconds']} seconds "
             "after the end should have come it was still going on. Look at the place where this number is raised: does anything ask there whether it is enough, and does it call flow.won "
             "or flow.lost?", "bad": 2, "craft": "play", "kind": "endless", "map": item["map"]}]


def too_long(found: dict, template: Any) -> list[dict]:
    """A round that takes twice as long as the plan says. Without a word of the plan it is a matter of taste, and the owner hears of it."""
    plan = planned_seconds(template)
    if not plan or not is_quiet(template) or found.get("no_end"):
        return []
    slow = [item for item in found.get("rounds") or [] if not item.get("failed") and not item.get("helped") and (item.get("seconds") or 0) > 2 * plan
            and (item.get("result") in ENDED or item.get("why") == "long")]
    if not slow:
        return []
    item = max(slow, key=lambda one: one["seconds"])
    ended = item.get("result") in ENDED
    return [{"what": f"A round takes much longer than planned: {_minutes(item['seconds'], False)}{'' if ended else ' and more'} instead of {_minutes(plan, False)}.",
             "fix": f"The test player {'played it to its end' if ended else 'was still playing'} after {item['seconds']} seconds; the plan says {round(plan)} seconds. Let fewer rounds decide it, "
                    "or let the others think and move faster.", "bad": 2, "craft": "play", "kind": "too long", "map": item.get("map") or ""}]


# ---------------------------------------------------------------------------
# The second player (jev.py)
# ---------------------------------------------------------------------------

SECOND_RULES = ("This is a quiet game of turns, not a fight. Progress is a card played, a turn, a mark, money, a day, a chapter, a new place. Opening and shutting something, "
                "looking at something or pausing is no progress. Under \"what_your_actions_did\" stands what each action has done so far: repeat what moved the game on, and try what "
                "stands under \"never_tried\". Bring the round to its end, and then begin the next one. When the game can play a turn or a round by itself, let it, and watch.")


class Second:
    """What Jev is told in a quiet game, and what is taken off his list. He costs money, so nobody asks him while the game plays by itself."""

    RULES = SECOND_RULES

    def __init__(self, player: Any) -> None:
        self.quiet: Quiet = player.quiet

    def rests(self) -> bool:
        """Nothing to decide now: the game plays by itself, or the others have their turn."""
        quiet, now = self.quiet, self.quiet.p.now()
        quiet.see(now)
        return quiet.p.moment == "play" and (quiet.plays_by_itself(now) or quiet.others_turn(now))

    def choices(self, offered: dict[str, str]) -> dict[str, str]:
        quiet = self.quiet
        close, on_it = quiet._over()
        if close and close.name in offered:
            return {name: about for name, about in offered.items() if name in on_it or name == close.name}
        here = quiet.situation()
        kept = {name: about for name, about in offered.items() if name not in _NEVER and not stems(name) & _SPEED
                and not (quiet.looks(name) and quiet.deed(name).tries >= TWICE) and quiet.worth_a_try(name, here)
                and not (quiet.set_strength and quiet.sets_strength(name))}
        return kept or offered

    def told(self, question: dict, offered: dict[str, str]) -> dict:
        deeds = self.quiet.deeds
        did = {name: deeds[name].told() for name in offered if name in deeds and deeds[name].tries}
        return {**question, "what_your_actions_did": did, "no_progress": sorted(name for name in deeds if self.quiet.looks(name))[:12],
                "never_tried": [name for name in offered if name not in deeds and not self.quiet.looks(name)][:20]}
