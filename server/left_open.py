"""What the test player itself has opened and not shut again: a book, a bag, a map, a talk, a shop. And a door, a gate, a drawer, a valve.

An open book may stop the whole table, and that is right. So before anybody says "it stands still", "nothing moved" or
"after the pause it does not go on", two things are looked at here: does something lie over the game that the tester opened, and does
the clock of the round really move at this moment? What lies over it is closed the way it was opened. What stood already, for
whatever reason, proves nothing about the pause.

What is open does not always lie over the game (``over_it``). An open door is the way on: the game runs, and there is something new to do.
Nobody shuts it again before he has gone through it (``offers_more``).

Nothing here knows a game by name. ``player`` is round_player.Player.
"""

from __future__ import annotations

from typing import Any

from round_facts import OF_THE_HOST, drawn_page, is_clock, is_page, number, page_of, some, stem, stems, words

OPENS = frozenset(map(stem, "open show read look view enter visit talk check inspect toggle".split()))
SHUTS = frozenset(map(stem, "close shut leave end stop hide exit finish cancel put".split()))
_THINGS = some("rule book bag map talk shop store market menu page help calendar journal diary letter note chest inventory list log "
               "dialog dialogue conversation chat window panel tutorial guide recipe crafting trade merchant")
_AROUND = some("game round match level battle mission race program desktop turn day hand deal the page")
_LEAF, _LEAFING = some("page tab scroll"), some("next previous back forward turn show more over other")     # "next page", "back": that only turns the pages
REAL_TIME = some("uptime fps timestamp frame")      # these go on while everything is paused, and prove nothing about the round
SEEN_RUNNING = 3.0      # a clock of whole seconds has to be seen moving within this time
SHUTTING = 0.8


def verb(name: str) -> str:
    return next(iter(words(name.removeprefix("hud:"))), "")


def thing_of(name: str) -> frozenset[str]:
    """What is opened or shut: "close the rules" -> {"rul"}."""
    return stems(" ".join(words(name.removeprefix("hud:"))[1:]))


def belong(opener: str, closer: str) -> bool:
    """"open the rules" and "close the rules", "talk to the smith" and "end the talk"."""
    return opens(opener) and bool((thing_of(opener) | {stem(verb(opener))}) & thing_of(closer))


def opens(name: str) -> bool:
    return stem(verb(name)) in OPENS


def shuts(name: str) -> bool:
    """"close the rules", "leave the shop", "end the talk"; not "end the turn" and not "leave the game"."""
    if stem(verb(name)) not in SHUTS:
        return False
    thing = thing_of(name)
    return stem(verb(name)) in (stem("close"), stem("shut")) and not thing & (_AROUND - some("page")) or bool(thing & _THINGS) and not thing & (_AROUND - some("page"))


def _last(player: Any, name: str) -> float:
    return max((act["at"] for act in reversed(player.log.acts) if act["name"] == name), default=-1.0)


def _opened(player: Any) -> tuple[str, float, frozenset] | None:
    """What the tester has left open now: what closes it, since when it is open, and what could be done before that. None: nothing."""
    if player.moment != "play":
        return None
    offers = {act.name: act for act in player.offers}
    before = next((names for at, names in reversed(player.offers_seen) if at <= player.round_at + 1.0), frozenset())
    for name in offers:
        if not shuts(name):
            continue
        partner = {act["name"] for act in player.log.acts if belong(act["name"], name)}
        used = max((_last(player, other) for other in partner), default=-1.0)
        if used > _last(player, name) and used >= player.round_at:
            return name, used, _offered_at(player, used)
        # Opened by a key: the way out was not there before, and what opens it is gone.
        openers = [other for other in player.acts if belong(other, name)]
        if openers and name not in before and not any(other in offers for other in openers):
            since, was = next(((at, was) for (_, was), (at, names) in reversed(list(zip(player.offers_seen, player.offers_seen[1:])))
                               if name in names and name not in was), (player.round_at, before))
            return name, since, was
    if drawn_page(player.state) not in (None, "play") and page_of(player.state) not in (None, "play"):
        name = next((act.name for act in player.offers if verb(act.name) in ("close", "back", "cancel") or stems(act.name) & some("back close")
                     and act.name.startswith("hud:")), None)
        since = max((at for at, _value in player.log.series.get("hud/screen") or ()), default=player.round_at)
        return (name, since, _offered_at(player, since)) if name else None
    return None


def _offered_at(player: Any, at: float) -> frozenset:
    return next((names for when, names in reversed(player.offers_seen) if when <= at), frozenset())


def way_back(player: Any) -> str | None:
    """What closes something that the tester has left open now, or None when nothing of his is open."""
    found = _opened(player)
    return found and found[0]


def offers_more(player: Any) -> set[str]:
    """What can be done now only because the tester has opened something: go through the door, take the key out of the drawer, buy bread.
    To turn the pages of a book is none of it."""
    found = _opened(player)
    if not found:
        return set()
    return {act.name for act in player.offers if act.name not in found[2] and act.kind in ("do", "select", "next", "rest") and not shuts(act.name)
            and "=" not in act.name and not _leafs(stems(act.name.removeprefix("hud:")))}


def _leafs(named: frozenset[str]) -> bool:
    return bool(named & _LEAF) or named <= _LEAFING


def is_page_like(name: str) -> bool:
    """A book, a bag, a talk, a shop: by its name it lies over the game while it is open. A door, a gate and a valve do not."""
    return bool((thing_of(name) | {stem(verb(name))}) & _THINGS)


def over_it(player: Any) -> str | None:
    """What closes the page that lies over the game now, opened by the tester. None: nothing is open, or it is a door, and the game goes on.
    What stops the clock lies over it, whatever its name is."""
    found = _opened(player)
    if not found:
        return None
    name, since, _before = found
    if drawn_page(player.state) not in (None, "play") or is_page_like(name) and (player.quiet or not _ever(player)):
        return name
    return name if _stood(player, since, player.now()) else None


def _stood(player: Any, since: float, until: float) -> bool:
    """Did the clock of the game stand from then on? One that was seen for too short a time says nothing, and neither does a game without one."""
    return _ever(player) and until - since >= SHUTTING + SEEN_RUNNING and not _clocks(player, since + SHUTTING, until)


def open_now(player: Any) -> bool:
    return over_it(player) is not None


def open_at(player: Any, at: float) -> bool:
    """Did a page lie over the game that the tester had opened, when he did the action at this time?"""
    offered = _offered_at(player, at)
    acts = [act for act in player.log.acts if act["at"] < at]
    for name in offered:
        if shuts(name):
            used = max((act["at"] for act in acts if belong(act["name"], name)), default=-1.0)
            if used > max((act["at"] for act in acts if act["name"] == name), default=-1.0):
                return is_page_like(name) and bool(player.quiet or not _ever(player)) or _stood(player, used, at)
    return False


def close(player: Any, whatever: bool = False) -> bool:
    """Close whatever of the tester's lies over the game, the way it was opened. True when something was closed. Until then the game may have
    stood still because of him, so nothing of that time counts against it. ``whatever``: also a door, when nothing else explains that it stands."""
    done = False
    for _ in range(3):
        name = way_back(player) if whatever else over_it(player)
        if name is None:
            break
        player.do(player.acts.get(name, name))
        player.wait(SHUTTING)
        done = True
    if done:
        player.log.excuse(player.now())
    return done


def _clocks(player: Any, at: float, end: float) -> set[str]:
    """The clocks of the round that moved in that time. What moved less than three times so far is no clock yet."""
    return {key for key in player.log.now if is_clock(key) and "cooldown" not in words(key) and not stems(key) & REAL_TIME
            and len(player.log.series.get(key) or ()) > 3 and player.log.between(key, at, end)}


def _ever(player: Any) -> bool:
    """Has any clock of this game run at all?"""
    return any(is_clock(key) and "cooldown" not in words(key) and not stems(key) & REAL_TIME and len(line) > 3 and number(line[-1][1])
               for key, line in player.log.series.items())


def running(player: Any) -> set[str] | None:
    """The clocks that are seen moving at this very moment, with everything of the tester's closed. An empty set: this game has no clock,
    or its clock rests while the rest goes on. None: the game stands still already, so this is no moment to try the pause."""
    for turn in range(2):
        close(player)
        if player.moment != "play":
            return None
        at = player.now()
        while player.now() - at < SEEN_RUNNING:
            player.wait(0.5)
            if player.moment != "play":
                return None
            if found := _clocks(player, at, player.now()):
                return found
        if any(not is_page(key) and not is_clock(key) and key.split("/")[0] not in OF_THE_HOST for key in player.log.busy(at, player.now())):
            return set()        # it goes on, only no clock tells it
        if not _ever(player):
            if not turn and player.now() - player.round_at < 2.5 * SEEN_RUNNING:
                continue        # the round has only just begun, and a clock has to be seen for a while to be known as one
            return set()        # a riddle without a clock: nobody can tell
        if turn or not close(player, whatever=True):
            return None
    return None
