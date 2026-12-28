"""A test player without an AI that wants to win: whole rounds, every map, every action.

It plays through the test door of a game (GET /state, POST /act) and knows no names of any game. What it
does comes from the words of the actions, from the objective the game reports, and from what it learns
while playing: which action brings the goal closer, which one costs health, which one makes new actions
possible. It ends with facts, not opinions: rounds won and lost, what the template promised and was
really seen (round_proof.py), units that got stuck, pictures, a census of every map.

Nothing is said about an action before the game has handled it: a game that counts them (`GET /handled`, bridge.rs) is
asked, also while it is paused or slow. A button without effect is pressed twice more, noted once, and left alone. Every
page of the menus is opened by its button, photographed and left again, and after a pause the round has to go on.

`GET /maps`, `start_map:<name>`, `GET /census` and `picture:<name>` are used when a game has them;
without them it reaches later maps by winning, like a person.
"""

from __future__ import annotations

import re
import time
import urllib.error
from pathlib import Path
from typing import Any, Callable, Iterable

import census as counting
import hud_guard
import left_open
import live_test
import live_windows
import play_pictures
import quiet_play
import quiet_proof
import round_proof
import table_hands
import winning
from round_facts import (ENDED, FAR, FOE, FOE_ARMS, HEALTH, OWN, SUPPLY, THREAT, Log, asked_for, change_words, drawn_page, flat, holds,
                         is_clock, is_page, map_of, moment, nameless, names_page, number, page_of, place_key, points, progress, reason_of, said, some,
                         standing, stem, stems, told, words)

MOST_SECONDS = 720          # a whole test of a new game
ROUND_MOST = 300.0          # nobody wants to play one map longer than this to see an end
ROUND_LEAST = 30.0          # a round that has less time than this proves nothing
TICK = 0.5
ORDER_EVERY = 7.0           # orders to troops are repeated: some have died, some have arrived
TRIP_SECONDS = 20.0         # somebody who walks somewhere is left alone until he is there
STUCK_SECONDS = 8.0         # somebody with a goal who does not come closer for so long is stuck
AIM_SECONDS = 30.0          # one who is to attack somebody stops where his weapon reaches, as long as somebody is being shot at
BORED_SECONDS = 25.0        # no progress for so long: try something else
HOPELESS_SECONDS = 110.0    # no progress at all for so long: the round is given up
FROZEN_SECONDS = 25.0       # no fact but the clock changes, although the player acts
MENU_SECONDS = 40.0
TRIES = 5
CONTROL_SECONDS = 16.0      # trying the real keys and clicks
TOUR_SECONDS = 24.0         # pause and menus at the end
HANDLED_SECONDS = 4.0       # a game that takes longer to handle an action is loading; nothing is said about that action then
EFFECT_SECONDS = 1.4        # so long after an action, what changes may be its work
PRESSES = 3                 # a button without effect is pressed twice more, and then left alone
PRESS_SECONDS = 1.2         # a page that opens slowly gets that long
GOES_ON_SECONDS = 2.0       # after a pause the clock of the round must run again
PAUSE_AGAIN = 15.0          # it stood still already: the pause is tried at another moment
LOSE_SECONDS = 60.0         # kept for a round in which the player wants to lose
HELPED_SECONDS = 45.0       # and so long he tries alone what the game can show him
NO_WAY_SECONDS = 8.0        # so long the game may think about its next right move (winning.py)
SAME_AGAIN = 12             # as often may the board stand the same, and for so long: a card needs a moment to fly
SAME_SECONDS = 25.0
_COUNTS = some("moves steps turns presses undo")        # they grow also when nothing comes of a move
PICTURE_SECONDS = 4.0       # a busy computer needs a while to write one
ASK_SECONDS = 0.6               # and for a picture of the play only until the game has heard of it
SILENT_SECONDS = 20.0       # a game that does not answer for so long hangs; while it loads it has READY_SECONDS
SLOW_ANSWERS = 8            # so many answers of the game at least before anybody says that it stands still

# What the words of an action say about it.
FIGHT = some("attack fight fire shoot strike hit destroy kill assault raid charge slash punch blast bombard engage")
PUSH = some("capture take secure conquer collect pick grab gather deliver carry interact use open build place plant "
            "harvest craft solve answer approach advance push rescue reach finish enter climb jump")
GO = some("send order move go walk run drive fly steer accelerate forward sail swim ride follow")
DEFEND = some("flare jam dodge evade block shield cover hide retreat flee escape parry decoy countermeasure away duck")
FLEE = some("away retreat flee escape dodge evade cover hide")
HEAL = some("heal repair rearm medkit bandage potion supply refuel reload medic drink eat cure recharge resupply")
GROW = some("reinforcement backup recruit train hire spawn summon upgrade buy research")
WIDE = some("all every each nearest closest everyone everything")
TROOPS = some("unit tank squad troop army soldier infantry selected worker villager fleet group platoon cavalry archer "
              "minion everyone robot vehicle")
COMMAND = some("send attack order move advance charge march push capture take stop defend guard follow patrol drive "
               "retreat assign command gather mine regroup assault raid queue hold")
_REST = some("stop hold wait idle halt nothing stay watch rest")
_SETUP = some("settings option loadout volume credits help variant difficulty toggle language customize save load")
_ROUND_WORDS = some("map level battlefield battle mission round stage track world chapter day match race")
ASKED = {"hud:ask_stay": "back", "hud:ask_go": "begin"}      # the safe answer, and the one that means it
# The ending of the whole game (ending.rs) is tried by ending_test.py. Whoever comes to it here goes through it.
THE_ENDING, THE_END_ON = "hud:the_ending", "hud:the_end_on"
_LOCKED = re.compile(r"\bis locked\b|^locked|\(locked\)|does not start|not available|\bnot yet\b|unavailable", re.I)
_AGAIN = re.compile(r"play (this|it|the) .*again|another round|new round|start over|begin again", re.I)
_LEAVE = re.compile(r"\bleave (this|the) (\w+ )?(map|level|battle(field)?|mission|round|stage|track|race|match|game)\b|"
                    r"\b(main|start|title|pause) menu\b|\b(map|level) select\b|\bgive up\b", re.I)
_CLOSE = re.compile(r"\b(desktop|close the (game|window|program)|end the program|quit the game)\b", re.I)
_BUSY = re.compile(r"attack|fight|fir(e|ing)|shoot|hold|wait|repair|reload|aim|engag|station|guard|dead|idle", re.I)
# "Waiting" is an order too, and nobody who waits is on his way. "Hold the north hill" sends him there first.
_STAYS = re.compile(r"((wait|hold|defend|guard|stay|stand|rest)(s|ing)?|idle|halt(ed)?|stop(ped)?|parked|none|nothing|nowhere|return fire)"
                    r"( (here|still|by|down|in place|ground|fire|for .*|(the |this |your |its )?(position|ground|post|line)))?", re.I)


# Those who stand at their post on purpose, and those who hunt the player.
_POSTED = some("guard sentry patrol watchman police cop civilian")


# What stands on the button that leads back, or on with the game, when its name says it in no word known here.
_BACKWARD = re.compile(r"\b(back|close|return|zur(ü|ue)ck|schlie(ß|ss)en|retour|fermer|volver|atr[aá]s|cerrar|indietro|chiudi|voltar|terug|"
                       r"tillbaka|tilbage|wr[oó][cć]|назад|закрыть)\b|戻る|閉じる|返回|关闭", re.I)
_ONWARD = re.compile(r"\b(resume|continue|weiter\w*|fortsetzen|reprendre|continuer|continuar|reanudar|riprendi|continua|retomar|verder|"
                     r"forts[aä]tt\w*|wzn[oó]w|продолжить)\b|再開|続ける|继续", re.I)
_MOVES = some("position place speed velocity heading")
# These go on while everything is paused, and prove nothing about the round.
_REAL_TIME = some("uptime fps timestamp frame")


def _opens(act: "Act") -> bool:
    """A button that only opens another page: "open_map_select", "Choose map"."""
    return bool(act.mine & some("open show view")) and act.kind not in ("back", "quit", "locked", "resume", "pause")


def _in_a_menu(act: "Act") -> str:
    """What this is for on a page of the menus, also when the game goes on calling itself "Playing" there."""
    return kind_of(act.name, act.about, False)


def _bare(act: "Act") -> str:
    return act.name.removeprefix("hud:")


def _pause_key_of(rows: Any) -> dict | None:
    """The line of the template that names the key for the pause. An owner seldom calls it that: "Stops the game and opens
    the menu". A key that only leaves the game is not pressed."""
    rows = [row for row in rows if isinstance(row, dict) and round_proof.keys_in(str(row.get("press") or ""))] if isinstance(rows, list) else []
    does = [stems(str(row.get("does") or "")) for row in rows]
    said_so = [row for row, words_of in zip(rows, does) if words_of & some("pause")]
    by_escape = [row for row, words_of in zip(rows, does) if round_proof.keys_in(str(row["press"]))[0].lower() in ("esc", "escape")
                 and (words_of & some("menu break stop halt") or not words_of & some("quit exit leave")
                                                        and not words_of >= some("close game"))]
    return next(iter(said_so + by_escape), None)


def _screen_first(acts: Iterable["Act"]) -> list["Act"]:
    """The button on the screen is what a player presses; the name the game has for the same comes second."""
    return sorted(acts, key=lambda act: not act.name.startswith("hud:"))


class Stopped(Exception):
    """The test is over: the owner pressed stop, or the game is gone."""


def _metres(one: Any, other: Any) -> float | None:
    if not (isinstance(one, tuple) and isinstance(other, tuple) and len(one) == len(other)
            and all(map(number, one + other))):
        return None
    return sum((a - b) ** 2 for a, b in zip(one, other)) ** 0.5


def _spaced(name: str, about: str) -> str:
    return f"{name.replace('_', ' ')}. {about}"


def kind_of(name: str, about: str, playing: bool) -> str:
    """What an action is for: do, select, rest, begin, next, again, leave, pause, resume, back, setup, map,
    locked or quit (which would close the program)."""
    mine, text = stems(name), _spaced(name, about)
    if name.startswith("start_map:"):
        return "map"
    if name in ASKED:           # DEX asks before a round is lost (flow.rs)
        return ASKED[name]
    if mine & some("resume unpause"):
        return "resume"
    if mine & some("pause"):
        if playing or not mine - some("pause game menu the toggle open show") and "to" not in words(name):
            return "pause"
        mine -= some("pause")       # "pause_settings" is a button of the pause, and opens the settings
    if _LOCKED.search(about):
        return "locked"
    if mine & some("quit exit") and (len(mine) == 1 or _CLOSE.search(text)):
        return "quit"
    if not playing and set(words(name)) & {"back", "close", "cancel"} and not mine & some("menu title lobby"):
        return "back"       # "settings_back" and "map_select_back" lead out of the page they name
    if mine & some("restart retry again replay reset rematch") or _AGAIN.search(about):
        return "again"
    if (mine & some("next") and stems(text) & _ROUND_WORDS and (not playing or mine & _ROUND_WORDS)) \
            or (not playing and mine & some("continue")):
        return "next"
    if mine & some("menu lobby title quit surrender") or _LEAVE.search(text) or (
            mine & some("leave abandon") and (len(mine) == 1 or mine & (_ROUND_WORDS | some("game")))):
        return "leave"
    if mine & _SETUP and (not playing or not mine & some("load")):
        return "setup"
    if not playing:
        if mine & some("back cancel close return"):
            return "back"
        return "begin" if mine & some("start begin play new launch deploy go enter ready fight choose select") else "do"
    if mine & some("start begin") and stems(text) & _ROUND_WORDS:
        return "again"
    if {"select", "choose", "deselect"} & set(words(name)):  # not "send_selected_to..."
        return "select"
    return "rest" if mine & _REST else "do"


def offers_of(state: Any) -> dict[str, str]:
    """All a player can do now: the listed actions, and further names the game says it understands."""
    found = live_test.legal_actions(state)
    for key, value in (state.items() if isinstance(state, dict) else ()):
        if isinstance(value, list) and re.search(r"possible|(more|other|further)_actions", str(key)):
            for name in value:
                if isinstance(name, str) and re.fullmatch(r"[a-z][a-z0-9_:]{1,60}", name):
                    found.setdefault(name, name.replace("_", " "))
    return found


class Door:
    """The test door of the running game. Everything beyond /state and /act may be missing."""

    def __init__(self, bridge: str) -> None:
        self.url = bridge.rstrip("/")
        self.number: int | None = None      # of the last action, when the game counts them

    def state(self) -> dict | None:
        return self._get("/state")

    def act(self, name: str) -> bool:
        self.number = None
        try:
            reply = live_test._bridge_post(self.url + "/act", {"action": name})
        except (urllib.error.URLError, OSError, ValueError):
            return False
        reply = reply if isinstance(reply, dict) else {}
        self.number = reply["number"] if number(reply.get("number")) else None
        return reply.get("ok", True) is not False

    def handled(self) -> dict | None:
        """Up to which action the told state shows what came of it, and which ones the game has not taken yet
        (bridge.rs). None when this game does not count."""
        found = self._get("/handled")
        return found if found and number(found.get("handled")) else None

    def maps(self) -> list[str]:
        """The maps this game can start by name; empty when it cannot."""
        found = self._get("/maps", want=(dict, list))
        if isinstance(found, dict):
            found = (found.get("maps") or found.get("names")) if found.get("can_start", True) else None
        names = [item.get("name") if isinstance(item, dict) else item for item in found] \
            if isinstance(found, list) else []
        return [str(name) for name in names if name]

    def sounds(self) -> dict | None:
        """How loud everything is that the game plays now; nobody has to listen to it (sound.rs)."""
        return self._get("/sounds")

    def census(self) -> dict | None:
        found = self._get("/census")
        return found if found and found.get("schema") else None

    def _get(self, path: str, want: Any = dict) -> Any:
        try:
            found = live_test._bridge_get(self.url + path)
        except (urllib.error.URLError, OSError, ValueError):
            return None
        return found if isinstance(found, want) else None


class Act:
    """One action of the game and what the player has learned about it."""

    LEARNED = ("uses", "looked", "last", "gap", "gain", "harm", "idle", "worked", "picked", "bored_until", "saved")

    def __init__(self, name: str, about: str) -> None:
        self.name, self.about = name, about
        self.mine = stems(name)
        self.words = self.mine | stems(about)
        self.kind = "do"
        self.uses = 0
        self.looked = 0         # uses after which somebody saw what came of them
        self.last = -99.0
        self.gap = 1.0          # shortest pause between two uses; grows while nothing comes of it
        self.gain = 0.0         # how far it brought the round
        self.harm = 0.0         # what it cost the own side
        self.idle = 0           # uses in a row that led to nothing
        self.worked = False     # it changed something at least once
        self.picked: int | None = None   # how many it selected
        self.bored_until = 0.0
        self.saved = 0          # uses while something dangerous was on its way
        self.defends = bool(self.mine & DEFEND)
        self.heals = bool(self.mine & HEAL)
        self.fights = bool(self.mine & FIGHT)
        # "to_the_barn", "walk to the barn": it takes a while, and another order would turn him round.
        self.travels = bool(re.match(r"to_", name) or (
            stems(name + " " + about.split(" ")[0]) & GO and re.search(r"\b(to|towards?|into)\b", _spaced(name, about))))
        order = stems(name + " " + re.split(r"[;:,.]", about)[0])
        self.commands = bool(self.words & TROOPS and order & COMMAND) and not self.heals

    def learn(self, gain: float, harm: float) -> None:
        self.gain += 0.5 * (gain - self.gain)
        self.harm += 0.5 * (harm - self.harm)
        if gain > 0.002:
            self.idle, self.gap = 0, max(0.5, self.gap * 0.6)
        else:
            self.idle += 1
            self.gap = min(8.0, self.gap * 1.5)


class Player:
    def __init__(self, door: Any, *, template: dict | None = None, seconds: float = MOST_SECONDS,
                 maps: list[str] | None = None, again: list[str] | None = None, actions: list[dict] | None = None,
                 cancel: Callable[[], bool] | None = None, alive: Callable[[], bool] | None = None,
                 picture: Callable[[str], str | None] | None = None, keys: Any = None,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> None:
        self.door, self.template, self.keys = door, template or {}, keys
        self.actions = actions if actions is not None else []
        self.cancel, self.alive, self.picture = cancel, alive, picture
        self.clock, self.sleep = clock, sleep
        self.began, self.seconds = clock(), float(seconds)
        self.only = list(maps or [])        # play these maps only
        self.again = list(again or [])      # give these the time for a whole round
        self.names: list[str] = []          # all maps of the game
        self.jump = False                   # maps can be started by name
        self.wanted: str | None = None
        self.log = Log()
        self.acts: dict[str, Act] = {}
        self.offered: dict[str, str] = {}
        self.offers: list[Act] = []
        self.state: dict = {}
        self.right_move, self.moved_at, self.stood = False, 0.0, {}
        self.words: dict[str, int] = {}         # everything DEX's own screen has shown while playing, hud_guard says what of it makes no sense
        self.moment: str | None = None
        self.rounds: list[dict] = []
        self.census: dict[str, dict] = {}
        self.pictures: list[dict] = []
        self.snaps = play_pictures.Snaps(picture)      # of the play itself; nobody waits for them
        self.controls: list[dict] = []
        self.control_tries = 0
        self.menus: list[dict] = []         # the pause and every page: what opened it, its picture, the way back
        self.dead: dict[tuple, dict] = {}   # (page, button): pressed again and again, and nothing came of it
        self.offers_seen: list[tuple[float, frozenset]] = []    # when something else could be pressed
        self.visited: set[str] = set()      # the doors to pages that were pressed to look at the page
        self.doors: set[str] = set()        # those that opened one while playing
        self.behind: str | None = None      # a page of the menu or the pause is open: that one lies behind it
        self.taught: dict = {}              # the first steps of a new player that the host saw done (first_steps.rs)
        self.things: list[int] = []         # how much stood in the world when the same round began, again and again
        self.ended: str | None = None
        self.silent_since: float | None = None
        self.loading = True                 # until the first answer, and while a map is being started
        self.answer = 0.0                   # how long the game takes to answer
        self.handling = 0.0                 # how long it takes to handle an action, mostly
        self.lively = counting.lively(self.template)    # a battle or a race: there something always goes on
        self.sort = counting.sort_of_game(self.template)
        self.toured_at = 0.0                # since when the round of the tour runs
        self.pause_at = 0.0                 # not before this moment is the pause tried: the round stood still just then
        self.pending: list[tuple[Act, float, float, float, dict]] = []
        self.wish: frozenset[str] = frozenset()
        self.asked: dict[str, int] = {}     # "Collect five apples" -> {"apple": 5}
        self._new_round(0.0)
        self.quiet = quiet_play.Quiet(self) if quiet_play.is_quiet(self.template) else None    # a game of turns, days or chapters

    def _new_round(self, now: float) -> None:
        self.round_at = now
        self.first: dict[str, float] = {}       # the largest value of every number in this round
        self.stand: dict[str, float | None] = {}
        self.stuck: dict[str, dict] = {}
        self.closest: dict[str, tuple[float, float, Any, Any]] = {}
        self.course: str | None = None          # the order the troops are following
        self.course_until = 0.0
        self.has_orders: bool | None = None     # this game is played by giving orders to troops
        self.next_order, self.next_other = now + 0.5, now + 1.5
        self.last_pick = self.last_try = -99.0
        self.quiet_until = 0.0
        self.trip: tuple[float, str] | None = None      # since when the player goes where
        self.best, self.better_at = -1.0, now
        self.own_before, self.own_at = 1.0, now
        self._note_all()
        for act in self.acts.values():
            act.idle, act.bored_until = 0, 0.0

    # -- looking and acting ---------------------------------------------------------
    def now(self) -> float:
        return self.clock() - self.began

    def left(self) -> float:
        return self.seconds - self.now()

    def look(self) -> bool:
        """Read the game once. False when it did not answer this time."""
        if self.cancel and self.cancel():
            self.ended = "cancelled"
            raise Stopped
        asked = self.now()
        state = self.door.state()
        now = self.now()
        if state is not None:
            self.answer = max(now - asked, 0.8 * self.answer)
        if state is None:
            if self.alive and not self.alive():
                self.ended = "the game closed by itself"
                raise Stopped
            self.silent_since = now if self.silent_since is None else self.silent_since
            if now - self.silent_since > (live_test.READY_SECONDS if self.loading else SILENT_SECONDS):
                self.ended = "the game stopped answering"
                raise Stopped
            return False
        self.silent_since = None
        self.take(self._through_the_ending(state))
        return True

    def _through_the_ending(self, state: dict) -> dict:
        """The way to the main menu leads through it, the first time everything is won. What comes behind it."""
        for _ in range(8):
            if state.get("phase") != "ending" or THE_END_ON not in offers_of(state):
                break
            self.door.act(THE_END_ON)
            self.sleep(0.6)
            state = self.door.state() or state
        return state

    def take(self, state: dict) -> None:
        """Note what this state says."""
        state = table_hands.sees(self, state)
        self.state, before = state, self.moment
        for text in hud_guard.on_screen(state):
            if len(self.words) < 400:
                self.words.setdefault(text, len(self.words))
        taught = state.get("first_steps")
        if isinstance(taught, dict) and taught.get("of"):
            self.taught = {"of": taught["of"], "done": [str(name) for name in taught.get("done") or []], "shown": self.taught.get("shown") or bool(taught.get("shown"))}
        self.log.see(self.now(), flat(state))
        offers = {name: about for name, about in offers_of(state).items() if name != THE_ENDING}
        self.right_move = offers.pop(winning.RIGHT_MOVE, None) is not None      # no player has it: it comes when he could not win
        self.moment = moment(state)
        playing = self.moment == "play"
        if self.moment is None and drawn_page(state) not in (None, "play") and before in ("play", "menu", "pause"):
            self.moment = before    # a page over the menu or the game it was opened from
            playing = before == "play"
        if self.moment is None and self.behind:
            self.moment = self.behind
        if self.moment is None:
            # The game does not say it: it is being played as long as there is something to do in it.
            # Beside a button that begins it, "open_help" is a page of the menu and nothing to do.
            kinds = {kind_of(name, about, False) for name, about in offers.items()}
            pages = {name for name in offers if "open" in words(name.removeprefix("hud:"))[:1]} if "begin" in kinds else set()
            playing = any(kind_of(name, about, False) == "do" for name, about in offers.items() if name not in pages) or not kinds
            self.moment = "play" if playing else "over" if kinds & {"again", "next"} else "menu"
        if not self.offers_seen or self.offers_seen[-1][1] != frozenset(offers):
            self.offers_seen = [*self.offers_seen[-40:], (self.now(), frozenset(offers))]
        self.offers = []
        for name, about in offers.items():
            bare = about == name.replace("_", " ")   # offered without a description this time
            act = self.acts.get(name)
            if act is None or (about != act.about and not bare):
                fresh = Act(name, about)
                for field in Act.LEARNED if act else ():
                    setattr(fresh, field, getattr(act, field))
                act = self.acts[name] = fresh
                self.offered[name] = about
            act.kind = kind_of(name, act.about, playing)
            self.offers.append(act)
        self._learn(self.now())

    def _learn(self, now: float) -> None:
        """Compare the round with how it stood when an action was done."""
        for item in list(self.pending):
            act, at, stood, own, entry = item
            if now - at >= EFFECT_SECONDS + entry.get("waited", 0.0) and "changed" not in entry:
                self._note_effect(act, at, now, entry)
            if now - at >= (6.0 if act.commands else EFFECT_SECONDS + entry.get("waited", 0.0)):
                self.pending.remove(item)
                act.learn(points(self.stand) - stood, own - (self.stand.get("own") or 0.0))

    def _note_all(self) -> None:
        """Nobody waits for the rest of these. What was not looked at any more is not called "nothing"."""
        for act, at, _stood, _own, entry in self.pending:
            if "changed" not in entry and self.log.at > at + entry.get("waited", 0.0):
                self._note_effect(act, at, self.log.at, entry)
        self.pending.clear()

    def _caused(self, act: Act, at: float, now: float) -> dict[str, tuple[Any, Any]]:
        """What the game did after this action and before the next one. What came later is the work of the next one, or its
        effect is told under the name of the action before; only a thing that this action names and no later one does
        (the tanks that were sent, while the scan is already running) is still its own. The open page and the pause never
        are: the last press before they changed did that."""
        later = [other for other in self.log.acts if at < other["at"] <= now and other["entry"].get("applied") is not False]
        if not later:
            return self.log.caused(at, now)
        own = self.log.caused(at, later[0]["at"])
        theirs = frozenset().union(*(stems(other["name"]) | stems(other["about"]) for other in later))
        for key, pair in self.log.caused(at, now).items():
            if key not in own and not is_page(key) and stems(key) & (act.words - theirs):
                own[key] = pair
        return own

    def _was_moving(self, act: Act, at: float, now: float) -> bool:
        """A drone that flies to the plaza and is sent on to the mill flies before and after it: its place tells nothing."""
        return bool(act.travels or act.commands) and any(
            stems(key.rpartition("/")[2]) & (FAR | _MOVES) or key.rpartition("/")[2] in ("x", "y", "z")
            for key in self.log.busy(at - 2.0, at) & self.log.busy(at, now))

    def _new_buttons(self, act: Act, at: float, now: float) -> tuple[str, str] | None:
        """Nothing of what could be pressed before can be pressed now: another page is open, also when the game tells no name of it."""
        until = min([other["at"] for other in self.log.acts if at < other["at"] <= now], default=now)
        before = [names for when, names in self.offers_seen if when <= at][-1:]
        after = [names for when, names in self.offers_seen if at < when <= until][-1:]
        if not before or not after or act.name not in before[0] or not after[0] or before[0] & after[0]:
            return None
        return tuple(", ".join(sorted(map(said, (name.removeprefix("hud:") for name in names)))[:3]) for names in (before[0], after[0]))

    def _note_effect(self, act: Act, at: float, now: float, entry: dict) -> None:
        caused, played = self._caused(act, at, now), table_hands.played(self, act.name, at, now)
        if played and not caused:
            act.looked, act.worked = act.looked + 1, True
            entry.update(changed=["the move was played"], own={}, sure=True)
            return
        if not caused and left_open.open_at(self, at):
            entry["changed"] = None     # under a book that the tester had opened nothing can happen, and that says nothing about this action
            return
        buttons = None if caused else self._new_buttons(act, at, now)
        if buttons:
            act.looked, act.worked = act.looked + 1, True
            entry.update(changed=[change_words("the buttons", *buttons)], own={}, sure=True)
            return
        if not caused and (entry.get("late") or self._was_moving(act, at, now)):
            entry["changed"] = None     # nobody could see whether it does something, and that is no proof that it does nothing
            return
        act.looked += 1
        related = sorted(caused, key=lambda key: (not stems(key) & act.words, key.count("/"), len(key)))
        # What is loaded again after its wait, or has grown ripe, is so by itself.
        others = [key for key in related if not (caused[key][1] is True and (
            stems(key.rpartition("/")[2]) & some("ripe grown mature") or stems(key.rpartition("/")[2]) - act.words & some("ready loaded available")))]
        fitting = [key for key in others if stems(key) & act.words]
        entry["changed"] = list(dict.fromkeys(change_words(key, *caused[key]) for key in (fitting or others or related)))[:5 if fitting else 3]
        entry["own"] = {key: caused[key] for key in related[:40]}
        entry["sure"] = bool(fitting) or played or any(map(is_page, caused))      # otherwise it may have happened by itself
        act.worked = act.worked or bool(caused)
        if act.kind == "select":
            act.picked = self.selected() or act.picked

    def do(self, act: Act | str) -> bool:
        now, applied = self.now(), self.door.act(act if isinstance(act, str) else act.name)
        self._note(act, now, applied)
        if applied:
            self._until_handled(self.log.acts[-1]["entry"])
            self.snaps.at_once(self)
        return applied

    def _until_handled(self, entry: dict) -> None:
        """Look again only when the game has really handled the last action. It counts pictures and not seconds, so this
        works while it is paused and while it is slow. A game that does not count is looked at a moment later, as ever."""
        mine, at = getattr(self.door, "number", None), self.now()
        while mine is not None and self.now() - at < HANDLED_SECONDS:
            told_so = self.door.handled()
            if told_so and told_so["handled"] >= mine:
                if entry["choice"] not in (told_so.get("left") or ()):
                    break
                if self.now() - at > 1.0:
                    entry["taken"] = False      # the code of the game leaves it lying there
                    break
            self.sleep(0.05)
        else:
            if mine is not None:
                entry["late"] = True
        if mine is not None:
            entry["waited"] = round(self.now() - at, 2)
            self.handling += 0.2 * (entry["waited"] - self.handling)
            self.look()

    def press(self, act: Act, done: Callable[[], bool], *, switch: bool = False, times: int = PRESSES) -> bool:
        """Press a button of a menu until it has done what it is for: when nothing comes of it, twice more and never again
        on this page. With `switch` it is also enough that it changes something where it is."""
        page, sure, other = self._page(), True, 0
        for _ in range(times):
            at = self.now()
            if not self.do(act):
                return False
            entry = self.log.acts[-1]["entry"]
            while not done():
                if self.now() - at >= PRESS_SECONDS + entry.get("waited", 0.0):
                    break
                self.wait(0.2)
            else:
                return True
            caused = self.log.caused(at, self.now()) if switch else {}
            if any(stems(key) & act.words or is_page(key) for key in caused):
                return False
            other += bool(caused)       # clouds move by themselves: only what changes every time is its work
            sure = sure and not entry.get("late")
            if all(one.name != act.name for one in self.offers):
                return False            # it is not there any more, so it has done something
        if times == PRESSES and other < times and not left_open.close(self):
            self.dead[(page, act.name)] = {"press": act.name, "page": page[0], "times": times, "sure": sure}
        return False

    def _page(self) -> tuple[str | None, frozenset]:
        """Which page of the menus is open: its name, and what tells it from every other, which are the buttons on it when
        the game says nothing."""
        name = page_of(self.state)
        return name, frozenset((key, value) for key, value in self.log.now.items() if is_page(key) and not number(value)) \
            if name else frozenset(act.name for act in self.offers)

    def _at(self, page: tuple[str | None, frozenset]) -> bool:
        """Is this page still open? A screen that DEX draws says it itself, whatever else goes on in the game."""
        if drawn_page(self.state) is None:
            return self._page() == page
        return {pair for pair in self._page()[1] if names_page(pair[0])} == {pair for pair in page[1] if names_page(pair[0])}

    def _note_dead(self, page: tuple, act: Act, use: str) -> None:
        """A button that did nothing, once for every page. ``use``: it should "open" a page, lead "back" or "resume"."""
        found = self.dead.get((page, act.name))
        if found and not any(row["what"] == "button" and (row["press"], row["page"]) == (act.name, page[0]) for row in self.menus):
            self.menus.append({"what": "button", "press": act.name, "page": page[0], "works": False, "sure": found["sure"], "for": use})

    def overhear(self, state: Any, name: str | None = None) -> None:
        """Somebody else plays (Jev); what is seen counts all the same."""
        if isinstance(state, dict) and not name:
            self.take(state)
        elif name:
            mine, self.actions = self.actions, []   # Jev keeps his own list
            self._note(self.acts.get(name, name), self.now(), True)
            self.actions = mine
        if self.quiet and not name:
            self.quiet.watch_rounds()

    def _note(self, act: Act | str, now: float, applied: bool) -> None:
        name = act if isinstance(act, str) else act.name
        entry = {"at": round(now, 2), "choice": name, "applied": applied}
        if self.rounds and self.rounds[-1].get("open"):
            entry["map"], entry["round"] = self.rounds[-1]["map"], len(self.rounds)
        self.actions.append(entry)
        self.log.acts.append({"at": now, "name": name, "about": self.offered.get(name, name),
                              "round": entry.get("round"), "entry": entry})
        if isinstance(act, Act):
            act.uses += 1
            act.saved += bool(self.threats() - some("danger"))
            if act.travels and not act.commands:
                self.trip = (now, name)
            act.last = now
            self.pending.append((act, now, points(self.stand), self.stand.get("own") or 0.0, entry))
        if self.quiet and self.quiet.record is not None and applied:
            self.quiet.pressed(name)

    def wait(self, seconds: float) -> None:
        """Let the game run and keep looking."""
        end = self.now() + seconds
        while self.now() < end - 0.01:
            self.sleep(min(TICK, max(0.05, end - self.now())))
            self.look()

    def shoot(self, where: str, what: str, page: str | None = None) -> str | None:
        """A picture of this moment, one of each kind for every map, and one of every page of the menus."""
        known = next((item["path"] for item in self.pictures if item["map"] == where and (
            item.get("page") == page if page else item["moment"] == what)), None)
        if not self.picture or known:
            return known
        try:
            path = self.picture(f"{where}-{what}")
        except Exception:  # noqa: BLE001 - a missing picture never ends a test
            path = None
        if path:
            self.pictures.append({"map": where, "moment": what, "path": str(path), "at": round(self.now(), 1),
                                  **({"page": page} if page else {})})
        return str(path) if path else None

    # -- judging the moment -----------------------------------------------------------
    def objective(self) -> str:
        """What the game tells the player to do. The next step says more than the goal of the whole round."""
        texts = {str(key): value for key, value in self.state.items() if isinstance(value, str)}
        step = [value for key, value in texts.items() if stems(key) & some("step instruction hint")]
        taught = self.state.get("first_steps")          # what the host shows a new player (first_steps.rs)
        if isinstance(taught, dict) and taught.get("shown") and not taught.get("praise"):
            step.append(str(taught.get("text") or ""))
        return " ".join(step or [value for key, value in texts.items()
                                 if stems(key) & some("objective goal task quest aim")])

    def _under_way(self, now: float) -> bool:
        """The player walks to a place and is not there yet."""
        if not self.trip or now - self.trip[0] > TRIP_SECONDS:
            return False
        return now - self.trip[0] < 1.5 or any(
            isinstance(self.log.now.get(key), tuple) and key.count("/") <= key.startswith("player/")
            and not stems(key) & (FOE | FOE_ARMS) for key in self.log.busy(now - 1.3, now))

    def selected(self) -> int | None:
        """How many units are selected, when the game says it."""
        chosen = stem("selected")
        found = [value for key, value in self.log.now.items() if number(value)
                 and "/" not in key.replace("/count", "") and chosen in stems(key.replace("/count", ""))]
        if found:
            return int(max(found))
        flags = [value for key, value in self.log.now.items() if key.endswith("/selected") and isinstance(value, bool)]
        return sum(flags) if flags else None

    def threats(self) -> frozenset[str]:
        """The words of the dangers that are there now, such as "missil" while one is on its way."""
        found: frozenset[str] = frozenset()
        for key, value in self.log.now.items():
            if "firing" in words(key):
                continue    # that is somebody at work
            named = stems(key)
            if named & THREAT and not named & (FAR | some("percent left ready score")) \
                    and (value is True or (number(value) and value > 0)):
                found |= named & THREAT
            elif value is True and named & some("range") and named & (FOE_ARMS | FOE):
                found |= some("danger")
        return found

    def short_of(self, wanted: frozenset[str], under: float) -> bool:
        """Has anybody on the own side less health (or ammunition) than this part of the most it had?"""
        for key, value in self.log.now.items():
            leaf = stems(key.rsplit("/", 1)[-1])
            if number(value) and holds(key, wanted) and not stems(key) & (FOE | FOE_ARMS) \
                    and not leaf & some("full max total"):
                top = max(self.first.get(key) or 0, value)
                if top > 0 and value / top < under:
                    return True
        return False

    def value_of(self, act: Act, style: str) -> float:
        """How promising an action is: its words, the words of the objective, and what it did so far."""
        value = 0.5
        if act.mine & (FIGHT | PUSH):
            value += 1.5
        elif act.mine & GO:
            value += 1.0
        if act.words & GROW:
            value += 1.5
        if act.mine & WIDE:
            value += 0.5
        shared = act.words & self.wish
        if shared:
            common = [sum(word in other.words for other in self.acts.values()) for word in shared]
            value += min(3.0, sum(1.0 if count <= 3 else 0.5 if count <= 6 else 0.2 for count in common))
        value += max(-1.0, min(0.7 if act.commands else 2.0, act.gain * 20))
        harms = [other.harm for other in self.acts.values() if other.uses]
        value -= max(0.0, min(2.0, (act.harm - (sum(harms) / len(harms) if harms else 0.0)) * 10))
        if act.commands:
            value += 0.0 if act.uses else 0.5
        else:
            value += min(-0.5 * act.idle, 0.0) if act.uses and act.idle < 5 else -2.5 if act.uses else 2.5
        if act.kind == "rest":
            value -= 2.0
        if self.now() < act.bored_until:
            value -= 4.0
        beaten = self.stand.get("foe")
        if beaten is None or beaten < 0.99:
            if style == "fight" and act.fights and not act.mine & FOE_ARMS:
                value += 3.0
            if act.commands and act.mine & some("one split spread"):
                value -= 1.5    # troops stay together while somebody can attack them
        if act.words & FOE_ARMS and beaten is not None and beaten < 0.8:
            value -= 2.0        # guns and traps come last
        return value

    # -- one decision -------------------------------------------------------------------
    def choose(self, style: str) -> Act | None:
        if self.quiet:
            return self.quiet.choose()
        now = self.now()
        doable = [act for act in self.offers if act.kind in ("do", "select", "rest")]
        ready = [act for act in doable if now - act.last >= act.gap]
        if style == "lose":
            return self._choose_to_lose(ready, now)
        threat = self.threats()
        # Among many troops somebody is always being hit; that is no reason to duck.
        hurt = not self.has_orders and self.stand.get("own") is not None \
            and self.own_before - self.stand["own"] > 0.02
        if threat or hurt:
            helps = [act for act in ready if now - act.last >= 2 and act.kind == "do" and not act.commands
                     and (act.words & threat and not act.fights or act.mine & (DEFEND if threat != some("danger")
                                                                              else FLEE))]
            if helps:
                return max(helps, key=lambda act: (len(act.words & threat), not act.uses, -act.last))
        if now < self.quiet_until:
            return None
        if self.short_of(HEALTH, 0.7) or self.short_of(SUPPLY, 0.35):
            helps = [act for act in ready if act.heals and now - act.last >= 4]
            if helps:
                return max(helps, key=lambda act: (bool(act.words & some("damaged weakest hurt wounded")), act.gain))
        orders = [act for act in doable if act.commands and act.kind == "do"]
        picks = [act for act in doable if act.kind == "select"]
        if now >= self.next_order and (orders or (picks and self.has_orders is not False)):
            pick = self._pick(picks, bool(orders), now)
            if pick:
                self.last_pick = now
                return pick
            if orders:
                self.has_orders = True
                return self._order(orders, style, now)
            self.has_orders = bool(self.has_orders)
        others = [act for act in ready if act.kind == "do" and not act.commands
                  and not (act.uses and (act.heals or act.defends))]
        if self.has_orders:
            # The troops do the work; everything else is tried, and then done now and then beside it.
            others = [act for act in others if now - act.last >= (
                4.0 if act.words & GROW else 12.0 if act.uses < 2 else 45.0)]
            if now < self.next_other or not others:
                return None
            best = max(others, key=lambda act: self.value_of(act, style))
            if self.value_of(best, style) < 1.2:
                return None
            self.next_other = now + 3.0
            if not best.uses and best.mine & GO:
                self.next_order = max(self.next_order, now + 6.0)  # do the troops go on by themselves?
            return best
        others = others or [act for act in ready if act.kind != "select" or not act.uses]
        if self._under_way(now):
            others = [act for act in others if act.fights]
        if not others:
            return None
        came, to = self.trip or (0.0, "")

        def here(act: Act) -> float:
            """Somebody who has arrived first does what can be done there, then goes somewhere else."""
            return self.value_of(act, style) + (
                0.0 if not to else (-2.0 if act.name == to else 0.0) if act.travels else 2.0 if act.last < came else 0.0)

        return max(others, key=here)

    def _pick(self, picks: list[Act], has_orders: bool, now: float) -> Act | None:
        """Select as many as possible before an order, but never fewer than now."""

        known = max((act.picked or 0 for act in self.acts.values() if act.kind == "select"), default=0)

        def expected(act: Act) -> float:
            if act.picked is not None:
                return act.picked
            many = 1 if act.mine & some("next single one") else 100 if act.words & WIDE else 10
            many = 1 if known > 1 else many     # one that works is there already
            return many + (5 if act.mine & some("unit army everyone everything troop group") else 0)

        if not picks:
            return None
        best, count = max(picks, key=lambda act: (expected(act), act.picked or 0)), self.selected()
        if now - best.last < 1.5:
            return None
        if count == 0 or not has_orders:
            return best
        if expected(best) < max(expected(act) for act in self.acts.values() if act.kind == "select"):
            return None   # the best one is not offered because everybody is selected already
        late = now - self.last_pick > 3 * ORDER_EVERY
        return best if late or (count is not None and (best.picked is None or count < best.picked)) else None

    def _order(self, orders: list[Act], style: str, now: float) -> Act:
        """The troops keep to one order for a while. Now and then an order is tried that was never used."""
        self.next_order = now + ORDER_EVERY
        untried = [act for act in orders if not act.uses]
        safe = (self.stand.get("goal") or 0.0) > 0.5 or any(item["result"] == "won" for item in self.rounds)
        if untried and self.course and safe and now - self.last_try > 35 and self.better_at > now - 15:
            self.last_try = now
            return max(untried, key=lambda act: self.value_of(act, style))
        kept = next((act for act in orders if act.name == self.course), None)
        best = max(orders, key=lambda act: self.value_of(act, style))
        if kept is None or now < kept.bored_until or (
                now >= self.course_until and self.value_of(best, style) > self.value_of(kept, style) + 0.5):
            kept = best
            self.course, self.course_until = kept.name, now + 4 * ORDER_EVERY
        return kept

    def _choose_to_lose(self, ready: list[Act], now: float) -> Act | None:
        """First everything that was never tried, then whatever puts the own side in danger."""
        if self.threats() - some("danger"):     # does what should help really help?
            helps = [act for act in ready if act.defends and act.saved < 2]
            if helps:
                return min(helps, key=lambda act: act.saved)
        if now < self.next_other:
            return None
        self.next_other = now + 1.8
        untried = [act for act in ready if not act.uses]
        if untried and now - self.round_at < 45:
            return max(untried, key=lambda act: (act.kind == "select", not act.fights, act.name))
        risky = [act for act in ready if act.kind == "do" and not act.commands and not act.defends and not act.heals
                 and not act.mine & (FIGHT | GROW) and now - act.last >= 4
                 and (act.harm > 0.01 or act.words & (FOE | FOE_ARMS))]
        return max(risky, key=lambda act: (bool(act.words & (FOE | FOE_ARMS)), act.harm)) if risky else None

    # -- one round ------------------------------------------------------------------------
    def round(self, limit: float, style: str) -> dict:
        """Play from the start of a round to its end."""
        self._new_round(self.now())
        limit = min(limit, max(5.0, self.left()))
        name = self._map_now() or self.wanted or "the game"
        self.wish = stems(self.objective()) or stems(f"{self._goal_of(name)} {self._play('win')}")
        self.asked = asked_for(" ".join(str(value) for key, value in self.state.items() if isinstance(value, str)
                                        and stems(str(key)) & some("objective goal task quest")) or self._goal_of(name))
        record = {"map": name, "result": "time", "seconds": 0, "progress": None, "style": style, "open": True,
                  "from": round(self.now(), 1), "moments": {}, "shows": self._shows()}
        self.rounds.append(record)
        self.log.rounds.append(record)
        if self.quiet:
            self.quiet.begin(record)
        try:
            self._until_the_end(record, limit, style)
        finally:
            now = self.now()
            if self.quiet:
                self.quiet.finish(record)
            del record["open"]
            if self.right_move:
                record["shows_way"] = True
            record.update(to=round(now, 1), seconds=round(now - self.round_at),
                          progress=1.0 if record["result"] == "won" else progress(self.stand),
                          reason=reason_of(self.state) if record["result"] == "lost" else "",
                          stuck=[{**item, "seconds": round(item["seconds"])} for item in self.stuck.values()])
        self._count(name)
        if record["result"] != "time":
            self.wait(1.2)
            for _ in range(12):             # a moment runs before the page of the result comes (moment.rs)
                if self.state.get("phase") != "moment":
                    break
                self.wait(0.5)
            self.shoot(name, record["result"])
        return record

    def _until_the_end(self, record: dict, limit: float, style: str) -> None:
        name, over_since, menu_since, census_at = record["map"], None, None, self.now() + 20
        quiet_before, touched = any(item.get("quiet") for item in self.rounds), False
        self.stood = {}
        while True:
            self.look()
            now = self.now()
            since = now - self.round_at
            for key, value in self.log.now.items():
                if number(value) and value > self.first.get(key, 0.0):
                    self.first[key] = float(value)
            if self.moment in ENDED:
                over_since = over_since or now
                if self.moment != "over":
                    record["result"] = self.moment
                    return
                if now - over_since > 2:   # the game does not say who won, and nobody here may guess it
                    self.stand = standing(self.log.now, self.first, self.wish, self.asked)
                    record["result"] = "lost" if self.stand.get("own") == 0 else "over"
                    return
            elif self.moment == "pause":
                if not self._go_on():
                    record["note"], record["paused"] = "the game stayed paused, whatever was pressed", True
                    return
            elif self.moment == "menu":
                menu_since = menu_since or now
                if now - menu_since > 3:
                    record["note"] = "the round was left"
                    return
            else:
                over_since = menu_since = None
                self.wish = stems(self.objective()) or self.wish
                self.stand = standing(self.log.now, self.first, self.wish, self.asked)
                if self.state.get("solvable") is False and not touched:     # it says so before anybody has touched it; it may still be looking
                    if since > 3:
                        record["unsolvable"], record["note"] = True, "the game itself says that there is no way to win this one"
                        return
                    self.sleep(TICK)
                    continue
                touched = True
                if style == winning.SHOWN:
                    if note := self._by_its_own_moves(record, since, limit):
                        record["note"] = note
                        return
                    continue
                self._watch_stuck(now, name)
                self._good_moments(record, since)
                self.snaps.look(self, record, since)
                if points(self.stand) > self.best + 0.008:
                    self.best, self.better_at = points(self.stand), now
                if now - self.own_at > 4:
                    self.own_before, self.own_at = self.stand.get("own") or 0.0, now
                if style == "lose" and since > 2 and not self._pause_row():
                    self._try_pause()
                    if self._pause_row().get("goes_on") is False:
                        record["note"], record["paused"] = "after the pause the round did not go on", True
                        return
                note = self._no_use(record, now, since, limit, style)
                if note:
                    record["note"] = note
                    return
                untried = bool(self.keys and self._play("controls")) and (
                    self.control_tries == 0 or (self.control_tries == 1 and len(self.rounds) == 2 and not self.quiet))
                if self.quiet and (act := self.quiet.strength_first()):
                    self.do(act)
                    self.sleep(TICK)
                    continue
                if untried and "start" in record["moments"] and not self.threats():     # first a picture of how it begins
                    self._try_controls()
                    self.next_order = self.now()
                    continue
                if now > census_at:
                    census_at = now + 45
                    self._count(name)
                if self.quiet and self.quiet.try_a_key(now):
                    continue
                act = self.choose(style) if not untried or since > 12 else None
                if act and self._is_new_page(act) and not self.threats():
                    self._visit(act, self._page())
                elif act and act.name in self.doors:
                    page = self._page()     # it may open slowly, and that is not the work of the next action
                    self.press(act, lambda: not self._at(page), times=1)
                elif act:
                    self.do(act)
                    if act.commands and act.uses > 1 and since > 8 and not quiet_before:
                        # Hands off for a moment: what do the troops do by themselves?
                        quiet_before = record["quiet"] = True
                        self.quiet_until = now + 6
            if self.moment != "play" and since >= limit:
                record["note"] = self._time_is_up(record, limit, style)
                return
            self.sleep(max(0.1, TICK - (self.now() - now)))

    @staticmethod
    def _time_is_up(record: dict, limit: float, style: str) -> str:
        """A round that got less than its full time says nothing against the game: the test was over, not the round."""
        if limit < ROUND_MOST and style != "lose":
            record["cut"] = True
            return "the time of the test was up before anybody had won or lost"
        return "nobody had won or lost by then"

    def _no_use(self, record: dict, now: float, since: float, limit: float, style: str) -> str | None:
        """Why this round is not worth going on with, or None. Leaves an order that leads nowhere, too."""
        still, quiet = now - self.log.frozen_since, self._played(self.better_at, now)
        enough = max(FROZEN_SECONDS, SLOW_ANSWERS * self.answer)
        if still > enough and since > enough and not left_open.close(self):
            # Somebody who thinks for half a minute, hides or solves a riddle is not broken. Only a clock that has
            # stopped proves it, or a battle in which nothing happens whatever the player does.
            tried = sum(act["at"] > now - still and act["entry"].get("applied") is not False for act in self.log.acts)
            stopped = self.log.clock_stands(enough) and self.sort not in ("board", "story")
            if stopped or self.lively and tried >= 3:
                record["frozen"] = round(still)
                record["clock_stood"] = stopped
            if "frozen" in record or still > max(HOPELESS_SECONDS, enough):
                return f"nothing in the game changed any more for {round(still)} seconds"
        if self.quiet:
            return self.quiet.no_use(record, now, since, limit)
        if since >= limit:
            return self._time_is_up(record, limit, style)
        if quiet > (HELPED_SECONDS if self.right_move else HOPELESS_SECONDS) and style != "lose" and any(
                self.stand.get(part) is not None for part in ("goal", "foe", "near")):
            record["stopped"] = round(quiet)
            return f"nothing brought the goal closer for {round(quiet)} seconds"
        if quiet > BORED_SECONDS and self.course and now >= self.course_until - 2 * ORDER_EVERY:
            self.acts[self.course].bored_until = now + 60
            self.next_order = min(self.next_order, now)
            self.course_until = 0.0
            self.course = None
        return None

    def _count(self, name: str) -> None:
        found = self.door.census()
        if found:
            self.census[name] = found

    def _good_moments(self, record: dict, since: float) -> None:
        """Pictures of the start, the first fight, the goal coming closer; the times serve the camera later."""
        foe, goal = self.stand.get("foe") or 0.0, self.stand.get("goal") or 0.0
        for what, here in (("start", since > 3), ("fight", foe > 0.04), ("goal", goal > 0.15), ("late", foe + goal > 1)):
            if here and what not in record["moments"]:
                record["moments"][what] = round(since, 1)
                self.shoot(record["map"], what)

    def _watch_stuck(self, now: float, name: str) -> None:
        """Somebody who has a goal and does not come closer. The state tells how far it still is."""
        beside: dict[str, dict[str, Any]] = {}
        if left_open.open_now(self):
            self.closest.clear()        # nobody walks on under a page that stops the game
            return
        for key, value in self.log.now.items():
            head, _, leaf = key.rpartition("/")
            if head:
                beside.setdefault(head, {})[leaf] = value
        for head, facts in beside.items():
            if nameless(f"{head}/x") or stems(head) & (FOE | FOE_ARMS | _POSTED) or any(
                    isinstance(facts.get(side), str) and stems(facts[side]) & FOE for side in ("side", "team", "faction", "owner")):
                continue    # who stands guard or hunts the player is where he should be
            leaf = next((leaf for leaf, value in facts.items() if number(value) and stems(leaf) & FAR
                         and stems(leaf) & some("goal target destination order waypoint")), None)
            if leaf is None:
                self.closest.pop(head, None)
                continue
            value = facts[leaf]
            goal = next((facts[other] for other in ("goal", "target", "destination", "order", "going_to")
                         if facts.get(other)), "")
            busy = any((item is True and stems(other) & (FIGHT | some("reload hold")))
                       or (isinstance(item, str) and other in ("state", "doing", "status", "does") and _BUSY.search(item))
                       for other, item in facts.items()) or bool(isinstance(goal, str) and _STAYS.fullmatch(goal.strip()))
            here = facts.get("position") if isinstance(facts.get("position"), tuple) else tuple(
                facts[axis] for axis in ("x", "y", "z") if number(facts.get(axis))) or None
            best, since, last_goal, place = self.closest.get(head, (1e9, now, goal, here))
            moved = _metres(here, place)
            if goal != last_goal and moved is not None and moved < 1 and value >= 4 and not busy:
                self.closest[head] = (value, since, goal, place)    # sent elsewhere, and still on the same spot
            elif goal != last_goal or value < best - 1.0 or value < 4 or busy or (moved or 0) > 4:
                self.closest[head] = (value, now, goal, here)       # the way to a bridge may lead away from the goal
                continue
            who, waited = head.rsplit("/", 1)[-1], self._played(since, now)
            patience = AIM_SECONDS if isinstance(goal, str) and stems(goal.partition(" ")[0]) & FIGHT and self._shots_fall(who, now) \
                else STUCK_SECONDS
            if waited >= patience and waited > self.stuck.get(who, {"seconds": 0})["seconds"]:
                self.stuck[who] = {"who": who, "seconds": waited, "to": told(goal) if goal else "its goal",
                                   "still": round(value), "map": name, "at": round(now - self.round_at),
                                   "mine": bool(self.has_orders or stems(head) & OWN)}

    def _played(self, since: float, now: float) -> float:
        """The seconds of the game in this time. On a busy computer it runs slower than the clock on the wall, and a tank that has
        stood for ten seconds there has had three for its way. Without such a clock, or while it stands, the wall counts."""
        ran = [self.log.now[key] - old for key, (times, _at) in self.log.clocks.items()
               if times >= 3 and stems(key) & some("second time elapsed") and not stems(key) & some("day minute hour")
               and number(self.log.now.get(key)) and number(old := self.log.value(key, since))]
        most = max(ran, default=0.0)
        return min(now - since, float(most)) if most > 0.1 * (now - since) else now - since

    def _shots_fall(self, who: str, now: float) -> bool:
        """Has this one used ammunition, or has anybody of the other side been hit or beaten just now?"""
        for key in self.log.busy(now - STUCK_SECONDS, now):
            old, new = self.log.value(key, now - STUCK_SECONDS), self.log.now.get(key)
            if number(old) and (new is None or number(new) and new < old) and not stems(key.rpartition("/")[2]) & FAR and (
                    who in key.split("/") and stems(key) & SUPPLY or stems(key) & (FOE | FOE_ARMS)):
                return True
        return False

    # -- keys and mouse, as a person has them ----------------------------------------------
    def _try_controls(self, only: dict | None = None, seconds: float = CONTROL_SECONDS) -> None:
        """Press the real keys of the template once and see whether something happens. Takes a few seconds. ``only``: this one line of them."""
        self.control_tries += 1
        self.wait(1.0)
        restless = self.log.busy(self.now() - 1.0, self.now())   # these change without any key
        rows = self._play("controls")
        for row in rows if isinstance(rows, list) and not self.controls else []:
            press, does = (str(row.get("press") or ""), str(row.get("does") or "")) if isinstance(row, dict) else ("", "")
            self.controls.append({"press": press, "does": does, "worked": None, "by": "It was not tried."})
        done = table_hands.tries(self, only)      # at a table a hand has to know where to click, and what comes first
        begun = self.now()
        # Keys first: finding something to click on takes longer.
        for found in sorted(self.controls, key=lambda row: bool(re.search("click|drag", row["press"], re.I))):
            press, does = found["press"], found["does"]
            names = round_proof.keys_in(press)[:6]
            end = begun + (2.5 if any(name == "drag" or name.endswith("click") for name in names) else 1) * seconds
            if only is not None and found is not only or self.quiet and only is None and re.search("click|drag", press, re.I):
                continue        # at a table there is nothing to click on before the first card lies there
            if found["worked"] or any(found is row for row in done) or self.now() > end or not names or stems(does) & some("pause menu quit exit"):
                continue
            each = re.split(r",| and ", does.split(":")[-1])     # "1-4": "abilities: scan, flare, jam, boost"
            each = each if len(each) == len(names) > 1 else [does] * len(names)
            seen = [(name, self._try_key(name, part, len(names), end, restless)) for name, part in zip(names, each)]
            found["worked"] = True if all(effect for _, effect in seen) else None
            found["by"] = "; ".join(f"{name}: {effect or 'no change was seen'}" for name, effect in seen)
            if self.quiet:
                left_open.close(self)       # the key for the rules has opened them

    def _try_key(self, name: str, does: str, beside: int, end: float, restless: set[str]) -> str | None:
        """Press one key, or click here and there; what it changed, in words."""
        clicks = name.endswith("click")
        if name == "right click":   # it is given to somebody who is selected
            picks = [act for act in self.offers if act.kind == "select"]
            pick = self._pick(picks, False, self.now()) if picks else None
            if pick and not self.selected():
                self.do(pick)
                self.wait(1.0)
        if not clicks and name != "drag" and stems(does) & round_proof.MOVES:
            return self._key_that_moves(name, does, end)
        start, chosen = self.now(), self._chosen()
        offered = {act.name for act in self.offers}
        aimed = bool(re.search(r"\b(cursor|pointer|crosshair|mouse|aim\w*|under)\b", does, re.I))
        middle = tuple(side // 2 for side in self.keys.size()) if aimed or name == "drag" else (0, 0)
        looks = name == "drag" and bool(stems(does) & round_proof.VIEW)
        for spot in (self.quiet.spots() if self.quiet and self.quiet.looks_for else self._spots()) if clicks else ("left", "right", "middle") if name == "drag" else [None]:
            if clicks:
                self.keys.click(*spot, right=name.startswith("right"))
            elif name == "drag":
                self.keys.drag(*middle, middle[0] + 220, middle[1] + 60, spot)
            else:   # keys that move something are held for a moment
                if aimed:
                    self.keys.point(*middle)
                self.keys.press(name, 0.6 if beside > 1 and not name.isdigit() else 0.12)
            # A slow game tells its state late, so it gets a second; the next click may come sooner, because everything in
            # between counts: what the first one did, the next may already have undone.
            until = self.now() + (0.25 if clicks else 1.0)
            while True:
                self.sleep(0.25 if clicks else 0.2)
                self.look()
                caused = {key: pair for key, pair in self.log.flickers(start, self.now(), gone=bool(self.quiet)).items() if key not in restless
                          and round_proof.is_work_of(key, *pair, does, chosen) and (not looks or round_proof.moves_view(key))}
                if caused:
                    key = min(caused, key=len)
                    return change_words(key, *caused[key])
                if self.quiet and (did := self.quiet.key_did(does, offered, start, restless)):
                    return did
                if self.now() >= until - 0.01:
                    break
            if self.now() > end or self.now() - start > CONTROL_SECONDS:
                break
        return None

    def _chosen(self) -> set[str] | None:
        """The names of those who are selected, when the game tells it."""
        chosen, found = stem("selected"), None
        for key, value in self.log.now.items():
            if chosen not in stems(key):
                continue
            if key.endswith("/selected") and isinstance(value, bool):
                found = (found or set()) | ({key.split("/")[-2]} if value else set())
            elif "/" not in key.replace("/count", "") and (isinstance(value, tuple) or value == 0):
                found = (found or set()) | (set(value) if isinstance(value, tuple) else set())
        return found

    def _key_that_moves(self, name: str, does: str, end: float) -> str | None:
        """Pressed twice, it moves the player's own thing twice, which stood still before. Somebody else who happens
        to walk past proves nothing."""
        moved: dict[str, tuple[Any, Any]] | None = None
        for _ in range(2):
            for turn in range(10):      # it may still be gliding from the key before
                if turn == 5:           # or fly by itself to where an action has sent it: whoever steers takes over
                    self.keys.press(name, 0.2)
                at = self.now()
                self.sleep(0.35)
                self.look()
                restless = {key for key in self.log.busy(at, self.now()) if round_proof.moves_own(key, does)}
                if not restless:
                    break
            start = self.now()
            self.keys.press(name, 0.5)
            self.sleep(0.3)
            self.look()
            now = {key: pair for key, pair in self.log.flickers(start, self.now()).items()
                   if key not in restless and round_proof.moves_own(key, does)}
            moved = now if moved is None else {key: pair for key, pair in moved.items() if key in now}
            if not moved or self.now() > end + 4:
                return None
        key = min(moved, key=len)
        return change_words(key, *moved[key])

    def _spots(self) -> list[tuple[int, int]]:
        """Points of the picture to click on, from the middle outwards: the own people are mostly there."""
        wide, high = self.keys.size()
        step = high * 0.075
        grid = [(wide / 2 + step * x, high / 2 + step * y) for x in range(-9, 10) for y in range(-5, 6)]
        grid.sort(key=lambda at: (at[0] - wide / 2) ** 2 + (at[1] - high / 2) ** 2)
        return [(int(x), int(y)) for x, y in grid if 0 < x < wide]

    # -- getting from round to round ----------------------------------------------------------
    def _play(self, part: str) -> Any:
        play = self.template.get("play")
        return (play.get(part) if isinstance(play, dict) else None) or ""

    def _maps_told(self) -> list[dict]:
        world = self.template.get("world")
        maps = world.get("maps") if isinstance(world, dict) else None
        return [item for item in maps if isinstance(item, dict) and item.get("name")] if isinstance(maps, list) else []

    def _goal_of(self, name: str) -> str:
        return next((str(item.get("objective") or "") for item in self._maps_told()
                     if place_key(item["name"]) == place_key(name)), "")

    def _map_now(self) -> str | None:
        """The map that is being played, by the name it has in the list. A state that only says "level 2" names no map
        of the list; then it is the one that was asked for."""
        here = map_of(self.state)
        if here is None or not self.jump or not self.wanted or place_key(here) in {place_key(name) for name in self.names}:
            return here
        return self.wanted

    def _shows(self) -> dict:
        """What tells one map from another: the name in the state, the task, and who and what is where."""
        names, places = set(), {}
        for key, value in self.log.now.items():
            parts = key.split("/")
            if len(parts) > 1 and re.search(r"[^\W\d_]", parts[1]) and parts[1] != "count":
                names.add("/".join(parts[:2]))
            if isinstance(value, tuple) and all(map(number, value)):
                places[key] = value
        return {"map": map_of(self.state), "task": self.objective()[:200], "names": sorted(names)[:60],
                "places": dict(sorted(places.items())[:40])}

    def map_names(self) -> list[str]:
        """The maps of the game: from the game itself, else from the template."""
        promised = [str(item["name"]) for item in self._maps_told()]
        found = self.door.maps()
        self.jump = bool(found)
        for key, value in self.state.items() if not found else ():
            if not stems(str(key)) <= some("map level battlefield mission track all"):
                continue
            if isinstance(value, dict) and len(value) > 1 and all(isinstance(item, dict) for item in value.values()):
                found = [str(name) for name in value]
            elif isinstance(value, list) and value and all(isinstance(item, dict) and item.get("name") for item in value):
                found = [str(item["name"]) for item in value]
        # The state sorts by the alphabet; the template has the order in which they are played.
        order = {place_key(name): place for place, name in enumerate(promised)}
        return sorted(found, key=lambda name: order.get(place_key(name), 99)) if found else promised

    def _shut(self, name: str) -> bool:
        """The game itself says that this map cannot be played yet."""
        for key, value in self.state.items():
            if not stems(str(key)) <= some("map level battlefield mission track all"):
                continue
            told_of = value.items() if isinstance(value, dict) else [
                (item.get("name"), item) for item in value if isinstance(item, dict)] if isinstance(value, list) else ()
            for other, item in told_of:
                if place_key(other) != place_key(name):
                    continue
                for word, fact in item.items() if isinstance(item, dict) else [("state", item)]:
                    if isinstance(fact, str) and re.fullmatch(r"\W*(locked|closed|not yet)\W*", fact, re.I) or (
                            fact is True and stems(str(word)) == some("locked")) or (
                            fact is False and stems(str(word)) & some("open unlocked available")):
                        return True
        return False

    def enter(self, want: str | None, *, again: bool = False, fine: Iterable[str] = ()) -> bool:
        """From wherever the game is into a running round, of the map `want` when it can be chosen, or one of `fine`."""
        self.loading = True     # a big map may take longer to load than a running game to answer
        try:
            return self._enter(want, again, fine)
        finally:
            self.loading = False

    def _enter(self, want: str | None, again: bool, fine: Iterable[str]) -> bool:
        welcome = {place_key(name) for name in fine}
        known = {place_key(name) for name in self.names}
        self.wanted = want
        deadline = self.now() + min(MENU_SECONDS, max(5.0, self.left()))
        used: dict[str, int] = {}
        acted = False
        for _ in range(2 if want and self.jump else 0):
            if not self.do(f"start_map:{want}"):
                break
            self.wait(2.0)
            here = map_of(self.state)
            if self.moment == "play" and (here is None or place_key(here) == place_key(want) or place_key(here) not in known):
                return True
        before = self.rounds[-1]["map"] if self.rounds else None
        while self.now() < deadline:
            if not self.look():
                self.sleep(TICK)
                continue
            here = map_of(self.state)
            # Some games call a map in the state otherwise than in their list.
            right = want is None or here is None or place_key(here) == place_key(want) or place_key(here) in welcome \
                or (acted and here != before and place_key(here) not in known)
            if self.moment == "play" and right and (acted or not again):
                return True
            choice = max(self.offers, key=lambda act: self._way_in(act, want, right, again, used), default=None)
            if choice is None or self._way_in(choice, want, right, again, used) < -8:
                self.sleep(TICK)
                continue
            used[choice.name] = used.get(choice.name, 0) + 1
            acted = acted or choice.kind in ("again", "begin", "next", "do")
            self.do(choice)
            self.wait(1.2)
        return False

    def _way_in(self, act: Act, want: str | None, right: bool, again: bool, used: dict[str, int]) -> float:
        """How well an action of a menu leads into the wanted round."""
        value = {"next": 6.0, "begin": 4.0, "resume": 3.0, "again": 2.0, "do": 1.0, "back": 0.5, "leave": 0.3,
                 "select": 0.2, "setup": -2.0, "pause": -3.0}.get(act.kind, -9.0)
        if want and place_key(want) <= act.words and act.kind in ("begin", "next", "do"):
            value += 10.0
        if act.kind == "again" and right:
            value += 9.0
        if act.kind == "next" and (again or (want and right)):
            value -= 8.0
        if self.moment == "play" and act.kind in ("do", "select", "rest") or (self._page(), act.name) in self.dead:
            value -= 9.0
        return value - 4.0 * used.get(act.name, 0)

    def get_ready(self) -> bool:
        """Wait until the game has loaded. Before that it does not say where it stands, and that looks like the middle of a round."""
        while True:
            try:
                if self.look() and self.state.get("ready") is not False:
                    break
            except Stopped:
                if self.ended != "the game stopped answering":
                    raise
            if self.ended or self.now() > live_test.READY_SECONDS:
                self.ended = "the game never got ready"
                return False
            self.sleep(TICK)
        self.loading = False
        self.began, self.log = self.clock(), Log()   # loading does not count
        return True

    def play(self) -> None:
        """The whole test, from the first menu to the last map."""
        if not self.get_ready():
            return
        self.wait(1.0)
        if self.moment != "play":
            self.shoot("menu", "menu", self._page()[0])
        self.names = self.map_names()
        names = sorted((name for name in self.names if not self.only or name in self.only),
                       key=lambda name: name not in self.again if self.jump else False)
        if self.jump and names:
            self._play_each(names)
        else:
            self._play_through(names)
        played = [item for item in self.rounds if not item.get("failed")]
        # Lost each time at the same moment: only a round in which nobody fights back tells whether playing makes any difference.
        if not self.quiet and any(item["progress"] is not None for item in played) and (self._losing_unseen() or self.lively and winning.always_alike(played)) \
                and self.left() > ROUND_LEAST + self._tour_time():
            if self.enter(played[0]["map"] if self.jump else None, again=True):
                self.round(min(120.0, self.left() - self._tour_time()), "lose")
        if self.left() > 5:
            self._tour()
        self._again_and_again()

    def _again_and_again(self) -> None:
        """The same round five times in a row. The host counts what stands in the world when one begins (flow.rs): what a round
        leaves behind lies there in all that follow, and the game becomes slower and slower."""
        name = next(iter(self.names), None) if self.jump and number(self.state.get("round_things")) else None
        for _ in range(5 if name else 0):
            if self.left() < 3 or not self.do(f"start_map:{name}"):
                return
            self.wait(1.5)
            if self.moment != "play" or not number(self.state.get("round_things")):
                return
            self.things.append(int(self.state["round_things"]))

    def _play_each(self, names: list[str]) -> None:
        """Every map can be started directly: each one once, then again what was not won."""
        tries, won = dict.fromkeys(names, 0), set()
        while self._time_for_more() or (0 in tries.values() and self.left() > 15):
            rest = [name for name in names if name not in won and tries[name] < 3]
            if not rest and self.quiet and self.quiet.next_one():
                continue            # the next puzzle, the next chapter: rather that than the same one again
            rest = rest or [name for name in names if self.quiet and tries[name] < 4]
            if not rest:
                return
            name = min(rest, key=lambda item: tries[item])
            same = sum(tries[item] == tries[name] for item in rest)
            tries[name] += 1
            if not self.enter(name, again=True):
                tries[name] = 9
                self._no_round(name, "this map did not start")
                continue
            limit = self._spare() / same * (1.3 if same > 1 else 1.0)
            if name in self.again and tries[name] == 1:     # every other map still gets a look
                limit = self._spare() - ROUND_LEAST * sum(not count for count in tries.values())
            record = self.round(min(MOST_SECONDS if self.quiet else ROUND_MOST, max(ROUND_LEAST, limit)), self._style(tries[name]))
            if record["result"] == "won":
                won.add(name)
            elif (record["progress"] is None and not self.quiet or self._no_end_twice(record["map"])) and not self._can_be_shown():
                tries[name] = 9     # no goal, or no end: another round shows nothing new

    def _play_through(self, names: list[str]) -> None:
        """Like a person: win a map to reach the next one."""
        want, tries, again, fine = (names[0] if names and self.only else None), 0, False, []
        while self._time_for_more():
            if not self.enter(want, again=again, fine=fine):
                if not (want and self._shut(want)):     # a locked map is not a broken one
                    self._no_round(want or "the game", "no round began")
                return
            record = self.round(min(MOST_SECONDS if self.quiet else ROUND_MOST, max(self._spare(), min(ROUND_LEAST, self.left() - 2))),
                                self._style(tries + 1))
            won = {place_key(item["map"]) for item in self.rounds if item["result"] == "won"}
            rest = [name for name in names if place_key(name) not in won]
            if record["result"] == "won":
                while not rest and self.quiet and self.quiet.next_one():
                    pass                # the next puzzle, the next chapter
                if not rest and not (not names and any(act.kind == "next" for act in self.offers)):
                    if self.quiet and sum(not item.get("failed") for item in self.rounds) < 4:
                        want, tries, again, fine = None, 0, True, []        # the same once more, played differently
                        continue
                    return
                # Winning opens one of them, and not always the first of the list.
                want = next((name for name in rest if not self._shut(name)), rest[0] if rest else None)
                tries, again = 0, False
                fine = [] if self.only else rest
                if len(names) < 2 and rest:
                    return      # one map, and the game has another name for it
                continue
            if record["result"] == "over" and any(act.kind == "next" for act in self.offers):
                want, tries, again, fine = None, 0, False, rest     # the game goes on, whoever has won
                continue
            tries += 1
            if tries >= TRIES or (record["progress"] is None and not self.quiet or self._no_end_twice(record["map"])) and not self._can_be_shown() \
                    or self._spare() < 2 * ROUND_LEAST:
                return
            want, again, fine = (record["map"] if record["map"] in names else want), True, []

    def _losing_unseen(self) -> bool:
        """Nobody has lost yet, or not in the way the template says."""
        return not any(item["result"] == "lost" for item in self.rounds) or any(
            row["result"] == "not seen" and round_proof.about_losing(row["check"])
            for row in round_proof.prove(self.template, self).values())

    def _spare(self) -> float:
        """The time that is left for rounds to be won."""
        kept = LOSE_SECONDS if not self.quiet and self.seconds > 4 * LOSE_SECONDS and self._losing_unseen() else 0.0
        return self.left() - self._tour_time() - kept

    def _tour_time(self) -> float:
        """A slow game needs longer for the same pages."""
        return TOUR_SECONDS * min(2.0, 1.0 + self.handling)

    def _time_for_more(self) -> bool:
        return self._spare() > (quiet_play.SECOND_LEAST if self.quiet else ROUND_LEAST) if self.rounds else self.left() > 5

    def _no_end_twice(self, name: str) -> bool:
        """Two rounds without an end, or without anybody saying who has won: a third one shows nothing new."""
        return sum(item["map"] == name and item["result"] in ("time", "over") for item in self.rounds) >= 2

    def _no_round(self, name: str, note: str) -> None:
        self.rounds.append({"map": name, "result": "time", "seconds": 0, "progress": None, "moments": {}, "stuck": [],
                            "reason": "", "note": note, "failed": True, "style": "goal"})

    def _style(self, number_of_try: int) -> str:
        """What won before is done again; what did not win is not. Where the game knows a way itself, that is the second try."""
        if self._can_be_shown():
            return winning.SHOWN
        won = [item["style"] for item in self.rounds if item["result"] == "won"]
        if won and number_of_try == 1:
            return won[-1]
        return ("goal", "fight")[sum(item["result"] != "won" for item in self.rounds) % 2]

    def _can_be_shown(self) -> bool:
        """The player could not win, and the game offers the moves that do."""
        here = self._map_now() or self.wanted or "the game"
        mine = [item for item in self.rounds if item["map"] == here]
        return self.right_move and bool(mine) and not any(item.get("helped") or item["result"] == "won" for item in mine)

    def _by_its_own_moves(self, record: dict, since: float, limit: float) -> str | None:
        """One right move of the game itself. Why the round is over without a win, or None."""
        record["helped"] = True
        if since >= limit:
            return self._time_is_up(record, limit, record["style"])
        stands = tuple(sorted((key, str(value)) for key, value in self.log.now.items() if not is_clock(key) and not stems(key) & _COUNTS))
        times, first = self.stood.get(stands, (0, since))
        self.stood[stands] = times + 1, first
        if self.right_move and times >= SAME_AGAIN and since - first > SAME_SECONDS:
            return "its right moves led again and again to the same place"
        if self.right_move:
            self.door.act(winning.RIGHT_MOVE)
            self.moved_at = self.now()
        elif self.now() - max(self.moved_at, self.round_at) > NO_WAY_SECONDS:
            return "the game offered no right move any more"
        self.wait(0.3)
        return None

    def _pause_row(self) -> dict:
        return next((row for row in self.menus if row["what"] == "pause"), {})

    def _escape(self) -> None:
        self.keys.press("escape", 0.12)
        self.wait(0.8)

    def _try_the_rest(self, out: Callable[[], bool], label: re.Pattern) -> str | None:
        """Nobody may say that no button leads out before each was pressed: "zurueck" and "ok" are names too."""
        rest = [act for act in self.offers if _in_a_menu(act) == "do" and "=" not in act.name and not _opens(act)]
        for act in sorted(rest, key=lambda act: not label.search(act.about)):
            if (self._page(), act.name) not in self.dead and self.press(act, out, times=1):
                return act.name
        return None

    def _go_on(self) -> str | None:
        """Out of the pause, by every way there is. The one that led out of it; one that does nothing is noted once."""
        page = self._page()

        def out() -> bool:
            return self.moment != "pause" and not self._at(page)
        onward = [act for act in self.offers if act.kind == "resume" or act.mine & some("continue") or
                  act.kind == "do" and "=" not in act.name and _ONWARD.search(act.about)] \
            or [act for act in self.offers if act.kind == "next"]          # between two deals of cards: who got the points, and "Next round"
        for act in _screen_first(onward or [act for act in self.offers if act.kind == "back"]):
            if (page, act.name) not in self.dead and self.press(act, out):
                return act.name
            self._note_dead(page, act, "resume")
        if self.keys:       # nobody knows whether this game listens to it, so it is no proof against it
            self._escape()
            if out():
                return "Escape"
        return self._try_the_rest(out, _ONWARD)

    def _open_pause(self, key_first: bool = False) -> str | None:
        """Open the pause by its action, or by the key that the template names for it. What has opened it."""
        name = page_of(self.state)

        def there() -> bool:
            return self.moment == "pause" or self.moment not in ENDED and page_of(self.state) != name
        if self.moment != "play":
            return None
        act = next((act for act in self.offers if act.kind == "pause"), None)
        rows = self._play("controls") if self.keys else []
        wanted = _pause_key_of(rows)
        if wanted and (key_first or not act):
            key = round_proof.keys_in(str(wanted["press"]))[0]
            self.keys.press(key, 0.12)
            self.wait(0.8)
            came = f"it opened {self._page()[0] or 'the pause'}" if there() else "no change was seen"
            for row in self.controls:
                if row["press"] == str(wanted["press"]) and row["worked"] is None:
                    row.update(worked=there() or None, by=f"{key}: {came}")
            if there():
                return key
        return act.name if act and (self._page(), act.name) not in self.dead and self.press(act, there) else None

    def _try_pause(self) -> None:
        """Does everything really stand still, and does the round go on afterwards? Only a round that is seen running right before can show it."""
        if self.moment != "play" or self._pause_row() or self.now() < self.pause_at:
            return
        clocks = left_open.running(self)
        if self.moment != "play":
            self.pause_at = self.now()      # the round came to its end just now: the next one shows it
            return
        by_playing = bool(self.quiet) and not clocks
        if by_playing and self.quiet.goes_on(12.0)[0] is None or clocks is None and not by_playing:
            self.pause_at = self.now() + PAUSE_AGAIN        # it stands already, for whatever reason: not a word about the pause
            return
        self._pause_once(clocks or set(), by_playing)
        first = self._pause_row()
        if self.quiet and first.get("goes_on") and self.moment == "play":       # some stand still only after the second one
            self._pause_once(clocks or set(), by_playing)
            second = self.menus.pop() if self.menus[-1] is not first else {}
            if second.get("goes_on") is False:
                first.update(goes_on=False, back_by=second.get("back_by"), by=f"the first time it went on, and the second time {second['by']}")

    def _pause_once(self, clocks: set[str], by_playing: bool) -> None:
        """Pause, look, go on, look again. ``by_playing``: no clock of this game runs by itself, so only a move shows whether the round goes on."""
        if self.moment != "play":
            return
        name = page_of(self.state)
        offered = next((act.name for act in self.offers if act.kind == "pause"), None)
        by = self._open_pause()
        if not by and (not offered or self.moment in ENDED):
            return      # nobody knows whether this game listens to that key
        row = {"what": "pause", "works": False, "opened_by": by or offered, "deep": round(self.now() - max(self.round_at, self.toured_at))}
        if self.quiet and self.quiet.parts and self.quiet.at >= max(self.round_at, self.toured_at) - 1:
            row["deals"] = len(self.quiet.parts)
        self.menus.append(row)
        if not by:
            return
        at, page = self.now(), self._page()
        self.wait(1.5)
        # A card that was still in the air comes to rest first; only what goes on after that moves in the pause.
        moved = [key for key in self.log.busy(at + 0.6, self.now()) if not stems(key) & _REAL_TIME]
        row.update(works=self._at(page) and not moved, page=page[0] or "pause", **({"moved": sorted(map(said, moved))[:3]} if moved else {}))
        row["picture"] = self.shoot("menu", row["page"], row["page"])
        if not self._at(page):
            return
        row["back_by"] = self._go_on()
        if not row["back_by"]:
            row.update(goes_on=False, by="it stayed paused")
            return
        if self.moment not in ("play", *ENDED) or self.moment == "play" and name and page_of(self.state) != name:
            row.update(goes_on=False, by=f"it led to {self._page()[0] or 'a menu'}")
            return
        at = self.now()
        if by_playing:
            changed, pressed = self.quiet.goes_on()
            if changed:
                row.update(goes_on=True, by=changed)
            elif pressed >= quiet_play.TWICE and not left_open.close(self):
                row.update(goes_on=False, by=f"for {round(self.now() - at)} seconds nothing that was pressed changed anything; right before the pause it did")
            return
        for _ in range(2):
            self.wait(GOES_ON_SECONDS)
            # A note that vanishes, or a clock that ran on during the pause, does not show that the round goes on.
            busy = {key for key in self.log.busy(at, self.now()) if not is_page(key) and not stems(key) & _REAL_TIME
                    and (is_clock(key) or not isinstance(self.log.now.get(key), (str, type(None))))}
            if busy:
                ran = min(busy, key=lambda key: (key not in self.log.clocks, not is_clock(key), len(key)))
                row.update(goes_on=True, by=change_words(ran, self.log.value(ran, at), self.log.now.get(ran)))
                return
            if not clocks or self.moment in ENDED:
                return      # a riddle without a clock: nobody can tell
        if left_open.close(self):
            return          # something of the tester's lay over it
        clock = min(clocks, key=len)
        row.update(goes_on=False, by=f"nothing moved any more, and {said(clock)} stood at {told(self.log.now.get(clock))}; it had been running right before")

    def _tour_enters(self, name: str | None) -> bool:
        """A round only for the tour; nobody plays it to its end."""
        begun = self.enter(name, again=True)
        self.toured_at = self.now()
        if self.quiet:
            self.quiet.begin(None)
        return begun

    def _tour(self) -> None:
        """Pause, menus and settings: what nobody uses while trying to win."""
        end = self.now() + self.left() - 1.0        # nothing comes after it, and it stops when every page was seen
        if self.moment != "play" and not self._pause_row() and self.left() > TOUR_SECONDS / 2 and any(
                act.kind == "pause" for act in self.acts.values()):
            self._tour_enters(None)         # every round is over, and only in a round it shows whether it goes on after a pause
        self._try_pause()
        while self.now() < end and self.moment == "play":       # a market, a bag, a calendar
            door = next((act for act in self.offers if self._is_new_page(act)), None)
            if door is None or not self._visit(door, self._page()):
                break
        if self.pause_at and not self._pause_row() and self.moment in ("play", *ENDED) and self.now() < end - 8.0:
            self.pause_at = 0.0             # it stood still before: a round that has just begun runs
            if self._tour_enters(None if not self.jump else next(iter(self.names), None)):
                self._try_pause()
        if self.moment == "play" and self.now() < end:
            self._open_pause(key_first=True)     # the action was tried already
        if self.moment == "pause":
            self._pages(end)
        if self.moment in ("play", "pause", *ENDED):    # to the main menu, where the other pages are
            here = self._page()
            for act in [act for act in self.offers if act.kind == "leave" and not _opens(act)]:
                if self.now() < end and (here, act.name) not in self.dead and self.press(act, lambda: self._page() != here):
                    self._mean_it(act)
                    break
        if self.moment not in ("play", *ENDED):
            self._pages(end)

    def _mean_it(self, act: Act) -> None:
        """DEX may ask before a round is lost: the question is photographed and answered."""
        go = next((offer for offer in self.offers if ASKED.get(offer.name) == "begin"), None)
        if go is None:
            return
        page = self._page()
        row = {"what": "page", "page": page[0] or "question", "opened_by": act.name, "from": None, "works": True}
        self.menus.append(row)
        self.visited |= {_bare(offer) for offer in self.offers}
        row["picture"] = self.shoot("menu", row["page"], row["page"])
        if self.press(go, lambda: not self._at(page)):
            row.update(back_by=go.name, back_to=self._page()[0])
        else:
            self._note_dead(page, go, "open")

    def _is_new_page(self, act: Act) -> bool:
        """While playing: something that opens a page of its own, which nobody has looked at. Only a game that says which page
        is open can show it; "open_gate" is no page."""
        return bool(self.moment == "play" and _opens(act) and page_of(self.state) and _bare(act) not in self.visited)

    def _pages(self, end: float) -> None:
        """Every page of this menu: opened once by its button, photographed, and left again by its own way back."""
        home = self._page()
        if home[0] or self.moment != "pause":       # that of the pause was taken when it opened
            self.shoot("menu", home[0] or "menu", home[0])
        while self.now() < end:
            doors = [act for act in self.offers if _bare(act) not in self.visited and "=" not in act.name
                     and (_opens(act) or _in_a_menu(act) in ("setup", "do"))]
            if not doors or not self._visit(min(doors, key=lambda act: not _opens(act)), home):
                return      # nobody finds his way from here, and the other pages stay unseen

    def _visit(self, door: Act, home: tuple) -> bool:
        """Open this page, photograph it, choose something on it and leave it. False when that did not lead back to `home`."""
        self.visited.add(_bare(door))
        behind, opened = self.moment, None
        playing = behind == "play"
        for act in _screen_first(act for act in self.offers if _bare(act) == _bare(door)):
            if self.press(act, lambda: not self._at(home), switch=True, times=1 if playing else PRESSES):
                opened = act.name
                break
            if (home, act.name) not in self.dead:
                break       # it changed something on this page
            self._note_dead(home, act, "open")
        if not opened:
            return self._at(home)
        if self.moment in ENDED or not playing and self._round_began():
            return False    # that is no page
        page = self._page()
        self.behind = None if playing else behind
        self.doors |= {opened} if playing else set()
        row = {"what": "page", "page": page[0] or " ".join(words(_bare(door))).removeprefix("open "), "opened_by": opened, "from": home[0], "works": True}
        self.menus.append(row)
        row["picture"] = self.shoot("menu", row["page"], row["page"])
        self._one_option(row)
        found = self._back(row, page, playing)
        self.behind = None
        self.look()
        return found and self._at(home)

    def _round_began(self) -> bool:
        """After a button of the menu: does a round run now, or is it a page whose game never says that it is none?"""
        return self.moment == "play" and drawn_page(self.state) in (None, "play") and (
            moment(self.state) == "play" or not any(_in_a_menu(act) == "back" for act in self.offers))

    def _one_option(self, row: dict) -> None:
        """Something that can be chosen on this page. Whether it changes anything stands in the row."""
        if self._one_setting(row):
            return
        kinds = {act.name: _in_a_menu(act) for act in self.offers}
        options = [act for act in self.offers if kinds[act.name] in ("setup", "do", "begin", "select") and not _opens(act)
                   and act.name.startswith("hud:") and "=" in act.name] or [
            act for act in self.offers if kinds[act.name] in ("setup", "select") and not _opens(act)] or [
            act for act in self.offers if kinds[act.name] == "do" and act.name.startswith("hud:") and not _opens(act)
            and not _BACKWARD.search(act.about)]     # a switch, or something to buy
        if not options or self.moment == "play" and page_of(self.state) in (None, "play"):
            return
        at, page = self.now(), self._page()
        self.do(options[-1])
        self.wait(0.4)
        caused = self.log.caused(at, self.now())
        changes = [change_words(key, *pair) for key, pair in caused.items()][:3]
        if not self._at(page):
            changes = changes or [f"it led to {self._page()[0]}"]
        if changes or "=" in options[-1].name:  # a slider needs a value, and not every game tells how its switches are set
            row.update(option=options[-1].name, option_changes=changes)
        # The rest of the test is played as it was set before: nobody can read a language he has just tried.
        old = {str(before).lower() for before, _new in caused.values()}
        same = [act for act in options[:-1] if act.name.partition("=")[2].lower() in old
                and act.name.partition("=")[0] == options[-1].name.partition("=")[0]] or (
            options[-1:] if old & {"on", "off", "true", "false"} else [])     # a switch
        if same and self._at(page):
            self.do(same[0])

    def _one_setting(self, row: dict) -> bool:
        """The page of settings that the host makes (settings.rs) says what each line stands at. So one line in each of its groups is
        changed, read again, and put back: to leaf through the groups changes nothing, and that is no fault of the page."""
        def stands(line: Act) -> Any:
            told = self.state.get("settings")
            return told.get(_bare(line)) if isinstance(told, dict) and _bare(line) != "full_screen" else None      # that one is for people

        def change(line: Act, to: Any) -> None:
            self.do(line.name if isinstance(to, bool) else f"{line.name}={to}")
            self.wait(0.4)
        groups = [act.name for act in self.offers if act.name.startswith("hud:settings_groups=")]
        tried, changes, deaf = [], [], []
        for group in groups or [""]:
            if group and len(groups) > 1:
                self.do(group)
                self.wait(0.3)
            line = next((act for act in self.offers if isinstance(stands(act), (int, float)) and act.name not in tried), None)
            if line is None:
                continue
            tried.append(line.name)
            before = stands(line)
            change(line, not before if isinstance(before, bool) else 0.3 if before > 0.5 else 0.7)
            after = stands(line)
            if after == before:
                deaf.append(line.name)
                continue
            changes.append(change_words(f"settings/{_bare(line)}", before, after))
            change(line, before)
        if not tried:
            return False
        row.update(option=tried[0], option_changes=changes, **({"deaf": deaf} if deaf else {}))
        return True

    def _back(self, row: dict, page: tuple, playing: bool) -> bool:
        """The page is left by its own way back; a page nobody can leave is a fault, and everything on it is tried first."""
        def out() -> bool:
            return not self._at(page)
        kinds = {act.name: _in_a_menu(act) for act in self.offers}
        ways = [act for act in self.offers if kinds[act.name] == "back"] or [
            act for act in self.offers if kinds[act.name] == "do" and "=" not in act.name and _BACKWARD.search(act.about)] or [
            act for act in self.offers if kinds[act.name] in (("resume",) if playing else ("leave", "resume"))]
        for act in _screen_first(ways):
            if self.press(act, out):
                row.update(back_by=act.name, back_to=self._page()[0])
                return True
            self._note_dead(page, act, "back")
        if self.keys:
            self._escape()
        by = "Escape" if self.keys and out() else self._try_the_rest(out, _BACKWARD)
        row.update(back_by=by, **({"back_to": self._page()[0]} if by else {}))
        return bool(by)

    # -- the result -----------------------------------------------------------------------------
    def result(self) -> dict:
        self._note_all()
        used = {act.name: act for act in self.acts.values() if act.uses}
        counts: dict[str, int] = {}
        for item in self.log.acts:
            counts[item["name"]] = counts.get(item["name"], 0) + 1
        played = {item["map"] for item in self.rounds if not item.get("failed")}
        done = {place_key(name) for name in played}
        found = {
            "rounds": [{key: value for key, value in item.items() if key not in ("open", "quiet")}
                       for item in self.rounds],
            "proof": round_proof.prove(self.template, self),
            "census": self.census, "pictures": self.snaps.chosen(self.pictures, self.log),
            "controls": self.controls, "menus": self.menus, "dead": list(self.dead.values()),
            "maps": {"all": self.names, "played": sorted(played), "by_name": self.jump,
                     "not_played": [name for name in self.names if place_key(name) not in done
                                    and (not self.only or name in self.only)] if len(self.names) > 1 else []},
            "things": self.things, "calls": len(self.log.acts), "choices": counts, "offered": dict(list(self.offered.items())[:80]),
            "no_effect": sorted(name for name, act in used.items() if act.looked >= 2 and not act.worked
                                and act.kind in ("do", "select", "rest")),
            "never_tried": sorted(name for name in self.offered if name not in counts),
            "final": live_test._compact_state(self.state, 3000) if self.state else None,
            "empty": live_test._empty_places(self.state), "words": list(self.words),
            "has_levels": number(self.state.get("level_number")),      # the host keeps them (levels.rs); level_test.py tries them
            "has_an_end": isinstance(self.state.get("ending"), dict),  # and shows how a round and the whole game end (ending_test.py)
            "saves_itself": isinstance(self.state.get("saves"), dict),  # and a long game is closed and opened again (save_test.py)
            "first_steps": self.taught,
            "screen_told": isinstance(self.state.get("hud"), dict) and isinstance(self.state["hud"].get("empty"), list),
        }
        if self.ended:
            found["ended"] = self.ended
        if self.quiet and (item := quiet_proof.no_end(self)):
            found["no_end"] = item
        found["faults"] = [*faults(found, self.template), *play_pictures.faults(self.snaps.gone)]
        found["story"] = [*([self.snaps.unseen] if self.snaps.unseen else []), *story(found, self.log)]
        return found


# ---------------------------------------------------------------------------
# What the playing proves to be wrong, and what happened, in words
# ---------------------------------------------------------------------------

def faults(found: dict, template: dict | None = None) -> list[dict]:
    """[{"what","fix","bad","craft","kind","map"}], for the repair. What was not tested is not claimed.

    ``kind`` is the same for the same fault on another map or in a later test, whatever the words say.
    """
    out: list[dict] = []

    def add(kind: str, where: str, what: str, fix: str, bad: int) -> None:
        out.append({"what": what, "fix": fix, "bad": bad, "craft": "movement" if kind == "stuck" else "play",
                    "kind": kind, "map": where})

    play = (template or {}).get("play")
    play = play if isinstance(play, dict) else {}
    endless = bool(play) and not play.get("win")      # nobody promised that it can be won
    # What is wrong in a battle is right in chess, on a journey or in a town that grows: there nothing of it is claimed.
    lively, short = counting.lively(template), counting.short_rounds(template)
    tried = [item for item in found["rounds"] if item.get("style") != "lose" and not item.get("failed")]
    # Only what was really pressed and really handled by the game: a press that got lost says nothing against it.
    menus = [row for row in found.get("menus") or [] if isinstance(row, dict)]
    lost = {row.get("press"): row.get("sure") for row in found.get("dead") or []}
    for row in menus:
        if row["what"] == "pause" and row.get("goes_on") is False and all(lost.values()):
            add("pause", "", "After a pause the game does not go on.", f"The tester paused with \"{row['opened_by']}\" and pressed "
                f"\"{row.get('back_by') or 'every button that should lead back'}\" to continue; the game had handled it, and then {row['by']}. "
                "Continuing must close the menu, end the pause and let the clock of the same round run on.", 3)
            out[-1].update({key: row[key] for key in ("deep", "deals") if row.get(key)})
        if row["what"] == "page" and row.get("back_by", "") is None and all(lost.values()):
            add("no way back", "", f"From the page \"{row['page']}\" of the menus no button leads back.", f"The tester opened it with "
                f"\"{row['opened_by']}\" and found no way out of it. Give it a button that leads to \"{row.get('from') or 'the menu before'}\".", 2)
    opened = {str(row.get("opened_by")).removeprefix("hud:") for row in menus if row["what"] == "page"}
    dead = [row for row in menus if row["what"] == "button" and row.get("sure") and row.get("page")
            and (row.get("for") in ("back", "resume")
                 or row["press"].removeprefix("hud:") not in opened and set(words(row["press"])) & {"open", "show", "view"})]
    if dead:
        names = list(dict.fromkeys(" ".join(words(row["press"].removeprefix("hud:"))).removeprefix("open ") for row in dead))
        add("dead button", "", f"In the menus this does nothing when you press it: {', '.join(names[:5])}.", "The game had handled each press, "
            "three times in a row, and the same page stayed open: " + ", ".join(f"\"{row['press']}\" on \"{row['page']}\"" for row in dead[:5])
            + ". Let each button do what it says, and report the name of the open page in the state.", 2)
    deaf = [name.removeprefix("hud:") for row in menus for name in row.get("deaf") or []]
    if deaf:
        add("dead setting", "", f"In the settings this changes nothing: {', '.join(' '.join(words(name)) for name in deaf[:4])}.",
            "The tester moved it, and the page still said what it had said before. Nothing in the game may write to the lines of that page.", 2)
    things = found.get("things") or []
    rises = [new - old for old, new in zip(things, things[1:])]
    # Every round is thrown anew and may have a tree more or less; only what grows by about the same each time was left behind.
    if len(rises) >= 3 and min(rises) > 0 and max(rises) <= 2 * min(rises):
        add("leftovers", "", "Something of every round stays behind, and the game becomes slower the longer one plays.", "The same map was begun "
            f"{len(things)} times in a row, and each time more stood in the world: {', '.join(map(str, things))} things. Spawn everything of a "
            "round in the system given to play_rounds, with a component of the game's own on it, and nothing in Startup that a round adds to.", 2)
    if found.get("ended") == "the game stopped answering":
        add("freeze", "", "The game freezes while you play.", "The running game did not answer the tester for "
            f"{SILENT_SECONDS:.0f} seconds although the program was still there. Look for a loop that never ends. "
            f"The last actions were: {', '.join(list(found['choices'])[-6:])}.", 3)
        whole = [item for item in found["rounds"] if not item.get("failed")]
        out[-1].update(deep=whole[-1]["seconds"] if whole else 0, **({"later": True} if len(whole) > 1 else {}))
    if found.get("ended") == "the game never got ready":
        add("not ready", "", f"The test player waited {live_test.READY_SECONDS:.0f} seconds and could not start to play.",
            "The running game gave the tester no state in that time, or it kept saying \"ready\": false. Report the state "
            "from the first frame on, set ready to true as soon as everything is loaded, and load less at the start.", 3)
    for item in found["rounds"]:
        if item.get("failed") and not any(one.get("hung") for one in found["rounds"]):      # behind a game that hangs nothing can begin
            add("no start", item["map"],
                f"{'The map ' + item['map'] if item['map'] != 'the game' else 'The game'} does not start.",
                f"The tester could not get into a round ({item['note']}). Offer an action that starts it, and make "
                "sure that a round really begins.", 3)
    for name in dict.fromkeys(item["map"] for item in found["rounds"]):
        stuck = [one for item in found["rounds"] if item["map"] == name for one in item.get("stuck") or [] if one.get("mine")]
        if stuck:
            one = max(stuck, key=lambda each: each["seconds"])
            add("stuck", name, f"On {name}, some of your units stop on the way and never arrive.",
                f"{one['who']} had the goal {one['to']}, {one['still']} m away, and came no closer for {one['seconds']} "
                f"seconds; it happened to {len({each['who'] for each in stuck})} units on {name}. When a unit has not "
                "come 1 m closer for 3 seconds, let it plan its way again around whatever stands there, and let parked "
                "units of the own side make room.", 2)
            out[-1]["deep"] = min(each.get("at") or 0 for each in stuck)
    for name in dict.fromkeys(item["map"] for item in tried):
        here = [item for item in tried if item["map"] == name]
        whole = [item for item in here if item["result"] != "time" or item.get("note") and not item.get("cut")]
        longest = max(whole or here, key=lambda item: item["seconds"])
        got = round(100 * max(item["progress"] or 0 for item in here))
        # A clock that ran and stands is proof enough in a round as well in which he only wanted to lose.
        all_here = [item for item in found["rounds"] if item["map"] == name and not item.get("failed")]
        frozen = next((item for item in here if item.get("frozen")), None) or next((item for item in all_here if item.get("frozen") and item.get("clock_stood")), None)
        if frozen:
            add("stands still", name, f"On {name}, the game stands still after a while.", f"After {frozen['seconds']} seconds nothing in the "
                f"state had changed for {frozen['frozen']} seconds although actions were used" + (f": {frozen['hung']}" if frozen.get("hung") else "")
                + ". A round must go on until somebody has won or lost.", 3)
            out[-1]["deep"] = max(0, frozen["seconds"] - frozen["frozen"])
            if any(not item.get("frozen") for item in all_here[:all_here.index(frozen)]):
                out[-1]["later"] = True         # the first round ran: a fresh start of half a minute does not show it (prove_again.py)
        elif whole and not any(item["result"] in ENDED for item in here) and not endless and lively \
                and (longest.get("stopped") or 0) >= 90:
            who = {one["who"] for item in here for one in item.get("stuck") or [] if one.get("mine")}
            add("endless", name, f"The test player could not finish a round on {name}: for {_about(longest['stopped'])} nothing "
                "moved forward.", f"A player who follows the objective got to {got} percent of the goal; then nothing brought it "
                f"closer for {longest['stopped']} seconds"
                + (f", and {len(who)} of the player's units got stuck on their way" if who else "")
                + ". It is not proven that a round never ends. Find out why the last part of the goal cannot be reached: "
                "units that do not arrive, opponents nobody can get at, something that is counted wrongly. The state must say "
                "when a round is won or lost.", 2)
        elif whole and not any(item["result"] in ENDED for item in here) and not endless and short and not quiet_play.is_quiet(template) \
                and longest["seconds"] >= 0.9 * ROUND_MOST:
            add("endless", name, f"After {_about(longest['seconds'])} a round on {name} was still not over.", f"The template promises "
                f"short rounds. A player who follows the objective had {got} percent of the goal after {longest['seconds']} "
                "seconds. Let the goal be reached faster.", 2)
        elif len(here) >= 3 and all(item["result"] in ("lost", "time") for item in here) and not endless and lively:
            add("too hard", name, f"{name} is very hard to win.", f"The test player tried {len(here)} times and never won; its best try "
                f"reached {got} percent of the goal. Make it easier: fewer or weaker opponents at the start, or more "
                "help for the player.", 1)
        quick = [item for item in here if item["result"] == "won" and item["seconds"] < 20 and not item.get("helped")]
        if quick and lively:
            add("too quick", name, f"{name} is already won after {quick[0]['seconds']} seconds.", "The round is over before it has begun. "
                "Judge winning only after everything is in place, and let the goal take 2 to 5 minutes.", 2)
    out += [*quiet_play.without_end(found), *quiet_play.too_long(found, template)]
    for one in winning.faults(found, bool(play.get("win")), lively):
        # The same map may stand there as one that never ends: the proof says it better than the guess.
        out = [item for item in out if not (item["kind"] in ("endless", "too hard") and item["map"] == one["map"])]
        out.append({**one, "craft": "play", "kind": "cannot win"})
    wins: dict[str, int] = {}
    for item in tried:
        if item["result"] == "won" and not item.get("helped"):
            wins.setdefault(item["map"], item["seconds"])
    order = [name for name in found["maps"]["all"] if name in wins]
    if lively and len(order) > 1 and len(order) == len(found["maps"]["all"]) \
            and wins[order[-1]] < 0.8 * min(wins[name] for name in order[:-1]):
        add("order of maps", "", f"The last map, {order[-1]}, is the easiest one.", "Won in " + ", ".join(
            f"{wins[name]} s ({name})" for name in order) + ". Each map should be harder than the one before.", 1)
    careless = [item["seconds"] for item in found["rounds"]
                if item.get("style") == "lose" and item["result"] == "time" and item.get("note")]
    if lively and play.get("lose") and careless and max(careless) >= 90 and not any(item["result"] == "lost" for item in found["rounds"]):
        add("cannot lose", "", "It is hardly possible to lose.", "A player who sought danger and did not fight back was still alive after "
            f"{max(careless)} seconds. Opponents must attack by themselves.", 1)
    return out


def _about(seconds: float) -> str:
    """110 -> "almost two minutes"."""
    names = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
    whole = max(1, min(10, -(-int(seconds) // 60)))
    exact = seconds >= whole * 60 - 5
    return ("" if exact else "almost " if seconds >= whole * 60 - 20 else "about " if whole == 1 else "more than ") + (
        "a minute" if whole == 1 or whole == 2 and not exact and seconds < 100 else
        f"{names[whole - 1] if exact or seconds >= whole * 60 - 20 else names[whole - 2]} minutes")


_ENDINGS = {"won": "won", "lost": "lost", "draw": "a draw", "over": "over, but the game does not say who has won",
            "time": "no end"}


def story(found: dict, log: Log, limit: int = 40) -> list[str]:
    """What happened, for somebody who was not there: a few lines instead of hundreds of actions."""
    out = []
    for place, item in enumerate(found["rounds"], 1):
        done = f", {round(100 * item['progress'])} percent of the goal" if item.get("progress") is not None else ""
        why = "; ".join(str(part) for part in (item.get("reason"), item.get("note")) if part)
        out.append(f"Round {place} on {item['map']}{' (trying to lose)' if item.get('style') == 'lose' else ''}: "
                   f"{_ENDINGS.get(item['result'], 'no end')} after {item['seconds']} s{done}"
                   + (f" ({why})" if why else ""))
        out += quiet_play.lines(item)
        out += [f"  {one['who']} got stuck for {one['seconds']} s on the way to {one['to']}"
                for one in (item.get("stuck") or [])[:2]]
    if found["maps"]["not_played"]:
        out.append("Never reached: " + ", ".join(found["maps"]["not_played"]))
    first: dict[str, dict] = {}
    for act in log.acts:
        entry = act["entry"]
        if entry.get("changed") and (act["name"] not in first
                                     or entry.get("sure") and not first[act["name"]]["entry"].get("sure")):
            first[act["name"]] = act
    for name, act in first.items():
        out.append(f"{act['at']:.0f}s {name} -> {'; '.join(act['entry']['changed'][:3])}"
                   + ("" if act["entry"].get("sure") else " (perhaps by itself)"))
    return out[:limit]


# ---------------------------------------------------------------------------
# Pictures, and the way in from live_test
# ---------------------------------------------------------------------------

class Camera:
    """Pictures of the running game: the game takes them itself, or its window is photographed."""

    def __init__(self, door: Any, folder: Path, hwnd: int | None = None) -> None:
        self.door, self.folder, self.hwnd = door, folder, hwnd
        self.game_can = False       # it has done it once
        self.failed = 0
        self.number = 0

    @property
    def by_itself(self) -> bool:
        """The game takes the next one, and not the window: then it shows what the player sees."""
        return self.game_can or self.failed < 2

    def __call__(self, label: str) -> str | None:
        path = self._new(label)
        name = path.stem
        if (self.game_can or self.failed < 2) and self.door.act(f"picture:{name}"):
            end = time.monotonic() + PICTURE_SECONDS
            while time.monotonic() < end:
                time.sleep(0.1)
                if path.is_file() and path.stat().st_size > 2000 and whole_picture(path):
                    self.game_can = True
                    return str(path)
            self.failed += 1
        if self.hwnd and live_windows.capture_window_png(self.hwnd, path) and not empty_picture(path):
            return str(path)
        path.unlink(missing_ok=True)
        return None

    def ask(self, label: str) -> str | None:
        """The same without waiting for it: the game writes the file a moment later, or never."""
        path = self._new(label)
        if self.game_can or self.failed < 2:
            if not self.door.act(f"picture:{path.stem}"):
                return None
            # Whatever is pressed next must not be on it already: in a slow game both would come with the same picture.
            mine, end = getattr(self.door, "number", None), time.monotonic() + ASK_SECONDS
            while mine is not None and time.monotonic() < end and ((self.door.handled() or {}).get("handled") or 0) < mine:
                time.sleep(0.02)
            return str(path)
        return str(path) if self.hwnd and live_windows.capture_window_png(self.hwnd, path) else None

    def _new(self, label: str) -> Path:
        """A new file each time: names of maps may be long, alike or written in other letters."""
        name = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:50].strip("-") or "picture"
        path = None
        while path is None or path.exists():
            self.number += 1
            path = self.folder / f"{name}-{self.number:02d}.png"
        self.folder.mkdir(parents=True, exist_ok=True)
        return path


def whole_picture(path: Path) -> bool:
    try:
        from PIL import Image
        with Image.open(path) as picture:
            picture.load()
        return True
    except (OSError, ValueError, SyntaxError):
        return False    # still being written


def empty_picture(path: Path) -> bool:
    """Some windows give one white sheet with a frame around it."""
    try:
        from PIL import Image
        with Image.open(path) as picture:
            small = picture.convert("L").resize((64, 36))
    except (OSError, ValueError):
        return True
    return max(small.histogram()) > 0.85 * 64 * 36


class Keys:
    """Real keys and clicks, sent to the window of the game alone: they need no focus and disturb nobody."""

    def __init__(self, hwnd: int) -> None:
        self.hwnd = hwnd

    def press(self, name: str, hold: float) -> None:
        live_windows.post_key(self.hwnd, name, hold)

    def click(self, x: int, y: int, right: bool = False) -> None:
        live_windows.post_click(self.hwnd, x, y, right=right)

    def point(self, x: int, y: int) -> None:
        live_windows.post_move(self.hwnd, x, y)

    def drag(self, x: int, y: int, to_x: int, to_y: int, button: str) -> None:
        live_windows.post_drag(self.hwnd, (x, y), (to_x, to_y), button=button)

    def wheel(self, x: int, y: int, notches: int) -> None:
        live_windows.post_wheel(self.hwnd, x, y, notches)

    def together(self, names: list[str], hold: float) -> None:
        live_windows.post_keys_together(self.hwnd, names, hold)

    def size(self) -> tuple[int, int]:
        return live_windows.client_size(self.hwnd)


def test(bridge: str, seconds: float, actions: list[dict], *, template: dict | None = None, maps: list[str] | None = None,
         jev_seconds: int = 0, instructions: str | None = None, cancel: Callable[[], bool] | None = None,
         alive: Callable[[], bool] | None = None, hwnd: int | None = None, folder: Path | None = None,
         goals: list[str] | None = None, again: list[str] | None = None) -> dict:
    """Play rounds, then let Jev try ``goals`` and what is still unproven. The parts of a live-test record come back.

    On the maps in ``again`` something was wrong that only a whole round shows: they come first and get the time for one.

    `bridge` in the answer has what the simple player always reported (calls, choices, offered, no_effect,
    never_tried, final, empty), so a reader of old records understands it.
    """
    door = Door(bridge)
    player = Player(door, template=template, seconds=seconds - jev_seconds, maps=maps, again=again, actions=actions, cancel=cancel,
                    alive=alive, keys=Keys(hwnd) if hwnd else None,
                    picture=Camera(door, folder, hwnd) if folder else None)
    try:
        player.play()
    except Stopped:
        pass
    found, spent = player.result(), None
    unseen = [*(goals or []), *(f"{item['check']}" for item in found["proof"].values()
                                if item["result"] == "not seen" and not item.get("needs"))]
    if jev_seconds >= 5 and unseen and not player.ended:
        try:
            player.enter(None, again=player.moment != "play")
            offset, extra = player.now(), []
            spent = live_test._run_jev(bridge, jev_seconds, extra, goals=unseen, instructions=instructions,
                                       cancel=cancel, alive=alive, watch=player.overhear, **({"second": quiet_play.Second(player)} if player.quiet else {}))
            for item in extra:
                item["at"] = round(item["at"] + offset, 2)
            actions += extra
            player.ended = spent.get("ended")
        except Stopped:
            pass
        if player.quiet:
            player.quiet.second_is_done()
        found = player.result()
    for item in actions:
        item.pop("own", None)
        item.pop("sure", None)
        if "choice" in item:
            item.setdefault("changed", None)    # nobody looked, which is not the same as "nothing"
    old = {key: found.pop(key) for key in ("calls", "choices", "offered", "no_effect", "never_tried", "final", "empty")}
    return {**found, "jev": spent, "bridge": {**old, **({"ended": found["ended"]} if found.get("ended") else {})}}
