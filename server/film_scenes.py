"""Cinti DEX - what was really filmed, and which words fit it.

While a game is filmed it writes down what happens (``story.json``, see witness.rs). This module reads that:

* ``choose``   - from a rehearsal without pictures: which seconds of a round are worth filming, and with which camera.
* ``scenes``   - what a finished take shows, as facts in plain words.
* ``fits``     - a check in code: may these words lie over this scene?
* ``own_words``- words without an AI: only what the scene shows.
* ``arrange``  - the order of a trailer: something strong first, then calm to strong, the biggest moment near the end.

It knows no game. A name is what the coder of the game calls a thing, and how much something counts follows from how
large it is and how seldom it happens in this game: in a garden the first ripe tomato is what a burning tank is in a war.
"""

from __future__ import annotations

import itertools
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

from PIL import Image, ImageDraw, ImageFont

import cast_languages
import film_people
import round_facts as rf
from short_forms import readable, same, stems as _stems

SCENE_SECONDS = 4.0             # one filmed scene; the trailer shows the best part of it
BEFORE = 1.7                    # so much of it lies before the moment it is about
STEP = 0.5                      # how closely a round is searched
APART = 1.0                     # seconds between two scenes of a round
LIES_SECONDS = 6.0              # so long somebody who fell is taken to lie there, also where the player did not look
LATEST_FLIGHT = 15              # seconds a flight waits at most for a better sight
ARRIVED_SECONDS = 1.0           # by then the camera of the game has left the place that was shown before
SMALL = 0.03                    # an event smaller than this part of the picture is not seen
CLEAR = 0.08                    # somebody larger than this is what the picture shows
DARK = 0.045                    # a picture darker than this shows nothing
PLAIN = 0.03                    # ... and one with less in it than this neither
GOES_OUT = 0.33                 # a frame with less than this part of the light the scene has otherwise: the picture is gone for a moment
HALF_A_PAGE = 0.34              # a scene that is behind an open page for so much of its time is shown without the panels
LEAST_CLEAR = 1.6               # seconds without such a frame that a scene needs
MOST_ALIKE = 3                  # scenes of one kind in a trailer
SHORT_MATCH = 8.0               # seconds; what falls back to its start more often is no match, but missiles in the air
ENDING_SECONDS = 5.2            # the view behind the title at the end
NIGHT = 0.075                   # a game darker than this nearly everywhere: its films show little, and the owner is told

_PLACES = rf.some("x y z focus metres meters distance position heading angle yaw pitch facing direction offset near nearest speed")
_CLOCKS = rf.some("seconds second sec ms minutes timer")
_COUNTED = rf.some("things entities objects particles sprites frames fps raw keys")     # what a program counts for itself, and no player sees
_SMALL_WORDS = rf.some(
    "own call take hold see stay go get let make turn set use send bring keep give find look come run move stand play "
    "start stop state name count active ready order part number next last first best new old big small day night time "
    "game world map level round one two three all every no yes on off up down out over back front side top end line "
    "you your they them it its we us our who what where when how why now here there again more less only just still "
    "view command lead direct guide lost lose left right total max min want need wait work live life watch eye way thing place other")
# What words claim, and what has to be there for it. A claim nobody films is a promise nobody keeps.
_CLAIMS = (
    ("a win", rf.some("win won victory victorious triumph champion beat beaten"), "won"),
    ("a blast or somebody falling", rf.some("destroy destroyed blow explode explosion blast smash wreck demolish kill killed burn "
                                            "burning crush crushed boom detonate fall fallen nuke raze"), "bang"),
    ("a fight", rf.some("fight fighting attack shoot shooting fire strike hit battle clash combat duel gun shot"), "fight"),
    ("something taken or reached", rf.some("capture captured conquer conquered secure secured claim seize seized liberate "
                                           "finish complete completed reach reached solve solved unlock deliver rescue save free"), "done"),
    ("a danger", rf.some("dodge evade escape flee chase chasing chased hunted danger threat"), "threat"),
    ("something gained", rf.some("collect gather harvest earn score reap mine catch grow plant build craft"), "gain"),
    ("other players", rf.some("online multiplayer coop pvp mmo"), "company"),      # no scene can show them
)
_CLAIMED = frozenset().union(*(words for _, words, _ in _CLAIMS))
_FIGHTS = frozenset().union(*(words for _, words, proof in _CLAIMS if proof == "fight"))
_TAKES = re.compile(r"\btak(?:e|es|ing) (?:the|their|every|all|back|it|them|this|that|your|over)\b|"
                    r"\bturn(?:s|ing)? (?:it|them|the \w+|every \w+) \w+", re.I)
# Things everybody can name. Who names one that this game does not have promises something that is not there.
_THINGS = frozenset().union(*(_stems(word) for word in cast_languages.english_words())) - rf.some(
    "well old big small dark wooden stone man men night evening steps field red blue green black white yellow brown music war race "
    "wind light fast king child driver space station police sport hay pine market stall day") - _SMALL_WORDS
# What a player does with the menus is no scene.
_ASIDE = rf.some("start menu pause resume continue select choose settings setting save load back quit exit restart wait skip open close "
                 "help screen language volume hud next")
_EYES = rf.some("view camera screen cockpit")
_AIR = rf.some("dust smoke snow rain leaves steam fog mist")     # effects that are in the air all the time and prove nothing
# Effects that are no blast however large they are, and what they prove instead.
_SOFT = {**dict.fromkeys(rf.some("splash poof blood sparks"), ""), **dict.fromkeys(rf.some("pickup heal"), "gain"), **dict.fromkeys(rf.some("muzzle"), "fight")}
_LOST = rf.some("lost dead destroyed")
_HELD = rf.some("owned held")
_BIG = 2.5                      # an event that weighs so much is worth a camera of its own


def _number(value: Any, other: float = 0.0) -> float:
    return float(value) if rf.number(value) else other


# -- what the game says about itself ------------------------------------------


def _facts(state: Any) -> dict[str, Any]:
    """The facts of a state that a person can see change: no clocks, no places, nothing that only has a number for a name."""
    out: dict[str, Any] = {}
    said: set[str] = set()
    for key, value in rf.flat(state).items():
        parts = key.split("/")
        leaf = _stems(parts[-1])
        if (any(part.isdigit() for part in parts) or rf.is_clock(key) or parts[0] in ("hud", "actions", "events")
                or leaf & (_PLACES | _CLOCKS) or leaf and leaf <= _COUNTED or isinstance(value, tuple)
                or isinstance(value, str) and len(value) > 40):
            continue
        name = rf.said(key)
        if name not in said:            # the same unit in two lists is told once
            said.add(name)
            out[key] = value
    return out


def _change(key: str, old: Any, new: Any) -> tuple[float, str]:
    """How much a change counts, and what it is a proof of."""
    if old == new or new is None or old is None and not isinstance(new, (bool, str)):
        return 0.0, ""
    leaf, every = _stems(key.rsplit("/", 1)[-1]), _stems(key)
    if isinstance(new, str) or isinstance(old, str):
        ended = _stems(str(new))
        return (3.0, "done") if ended & rf.DONE else (1.5, "")
    up = _number(new) > _number(old) if not isinstance(new, bool) else new
    if every & rf.THREAT and not every & rf.REST_OF:
        return (3.0, "threat") if up else (1.0, "")
    if leaf & rf.HEALTH:
        gone = 1 - max(0.0, _number(new)) / max(1e-6, _number(old))
        return (0.5, "") if up else (1.0 + 3.5 * gone, "bang" if _number(new) <= 0 else "fight")
    if leaf & _LOST and up:
        return 3.5, "fight"
    if leaf & (rf.DONE | _HELD) and up:
        return 4.0, "done"
    if leaf & rf.GAIN and up:
        return 3.5, "gain"
    if leaf & rf.some("percent progress share") and up:
        return 3.0, "done"
    if every & rf.REST_OF or every & rf.FOE:
        return (2.5 if every & rf.REST_OF else 1.5, "fight") if not up and every & rf.FOE else (1.0, "")
    if isinstance(new, bool):
        return (1.5 if new else 0.5), ""
    return (1.2, "more") if up else (1.0, "")         # wrecks grow in number too: nobody has gained them


def _magnitude(event: dict, seen: bool = False) -> float:
    """How much an effect or a deed counts by its size: a tank more than a rabbit, a blast more than a spark. ``seen``: or by
    how much of the picture it fills."""
    size = max(0.1, _number(event.get("size")))
    if event.get("what") in ("strikes", "is hit"):
        return 0.4
    if event.get("what") == "effect" and _stems(str(event.get("name"))) & _AIR:
        return 0.3
    spot = event.get("seen") if seen else None
    return min(9.0, max(size ** 1.5 / 2, 12 * min(0.5, _number(spot[2])) if isinstance(spot, (list, tuple)) and len(spot) == 3 else 0.0))


def _deed(action: Any) -> str:
    """What the player does, in words: "fly to plaza". Empty for the way through the menus."""
    name = str(action or "").replace(":", " ").replace("_", " ").replace("-", " ").strip().lower()
    return "" if not name or name.startswith("start map") or _stems(name) & _ASIDE else " ".join(re.findall(r"[^\W\d]+", name))[:60]


def _event_words(event: dict, names: dict) -> str:
    name = str(event.get("name") or "").replace("_", " ").replace("-", " ")
    if event.get("what") == "effect":
        return name
    what = str(event.get("what") or "")
    if what == "falls":
        what = {"character": "falls", "vehicle": "is destroyed"}.get(str(event.get("kind")), "breaks down")
    return f"{name} {what}"


def _board(look: dict) -> bool:
    """Do the panels lie over the middle of the picture?"""
    return sum(max(0.0, min(x1, 0.7) - max(x0, 0.3)) * max(0.0, min(y1, 0.7) - max(y0, 0.3))
               for x0, y0, x1, y1 in look.get("panels") or []) > 0.4 * 0.16


class Story:
    """One run of the game, as witness.rs wrote it down."""

    def __init__(self, doc: dict | None, run: "Story | None" = None) -> None:
        """``run``: the whole round when this is a piece of it. Only that knows what is rare."""
        doc = doc if isinstance(doc, dict) else {}
        self.looks = [look for look in doc.get("looks") or [] if isinstance(look, dict) and rf.number(look.get("at"))]
        self.events = [one for one in doc.get("events") or [] if isinstance(one, dict) and rf.number(one.get("at"))]
        self.actions = [one for one in doc.get("actions") or [] if isinstance(one, dict) and one.get("name")]
        self.light = [one for one in doc.get("light") or [] if isinstance(one, (list, tuple)) and len(one) == 3]
        self.names = doc.get("names") if isinstance(doc.get("names"), dict) else {}
        self.deep = any(look.get("deep") for look in self.looks)
        # A puzzle on a flat board, or one that is all panels: there is no land to fly over, and without its panels nothing is left.
        # A calendar that somebody left open for most of a round is a page all the same: the game was seen without it.
        self.flat = (bool(self.looks) and not any(look.get("seen") for look in self.looks)
                     and (not self.deep or sum(map(_board, self.looks)) * 2 > len(self.looks) and self._never_free()))
        self.log = rf.Log()
        self.moments: list[tuple[float, str]] = []
        self.map = ""
        for look in self.looks:
            state = look.get("state")
            if isinstance(state, dict):
                self.log.see(float(look["at"]), _facts(state))
                self.map = rf.map_of(state) or self.map
                now = rf.moment(state)
                if now and (not self.moments or self.moments[-1][1] != now):
                    self.moments.append((float(look["at"]), now))
        self.end = float(self.looks[-1]["at"]) if self.looks else 0.0
        self.cuts = self._jumps()
        self.jumps = sorted([*self.cuts, *self._starts_anew()])
        # How seldom something is: in how many of the pieces of four seconds of this run it happens.
        pieces = max(1, math.ceil(self.end / SCENE_SECONDS))
        self._often: Counter = Counter()
        for kind in {(self._kind(one), int(float(one["at"]) / SCENE_SECONDS)) for one in self.events}:
            self._often[kind[0]] += 1
        for key, line in self.log.series.items():
            for piece in {(rf.kind_of_fact(key), int(at / SCENE_SECONDS)) for at, _ in line[1:]}:
                self._often[piece[0]] += 1
        for deed in {(_deed(one["name"]), int(_number(one.get("at")) / SCENE_SECONDS)) for one in self.actions}:
            self._often[f"does {deed[0]}"] += 1
        self._pieces = pieces
        if run:
            self._often, self._pieces = run._often, run._pieces

    def _never_free(self) -> bool:
        """Is the middle of the picture never free of panels for as long as a piece of the trailer needs?"""
        since = None
        for look in self.looks:
            at = float(look["at"])
            since = None if _board(look) else at if since is None else since
            if since is not None and at - since >= LEAST_CLEAR:
                return False
        return True

    def _jumps(self) -> list[float]:
        """When the game's camera is suddenly somewhere else: a new round, a new level, a door. A scene must not go over it."""
        steps = [(float(after["at"]), math.dist(before["eye"], after["eye"])) for before, after in zip(self.looks, self.looks[1:])
                 if before.get("eye") and after.get("eye")]
        usual = sorted(far for _, far in steps)
        limit = max(3.0, 6 * usual[len(usual) * 9 // 10]) if usual else 0.0
        return [at for at, far in steps if far > limit]

    def _starts_anew(self) -> list[float]:
        """When two numbers that only rise fall back together to where they began: a new evening, a new match, the same table.
        Four beds that are harvested together are one thing, and no new beginning."""
        fallen: dict[float, set[str]] = {}
        for key, line in self.log.series.items():
            values = [value for _, value in line]
            if _stems(key) & rf.THREAT or not all(rf.number(value) and not isinstance(value, bool) for value in values):
                continue
            drops = [(at, new) for (_, old), (at, new) in zip(line, line[1:]) if new < old]
            times = [at for at, _ in drops]
            if drops and all(new == values[0] for _, new in drops) and all(b - a >= SHORT_MATCH for a, b in zip([0.0, *times], times)):
                for at in times:
                    fallen.setdefault(at, set()).add(key.split("/")[0] if key.count("/") > 1 else key)
        return [at for at, what in fallen.items() if len(what) >= 2]

    @staticmethod
    def _kind(event: dict) -> str:
        return f"{event.get('what')} {event.get('name')}"

    def worked(self, at: float) -> bool:
        """Did something come of what the player did at this second? Harvesting where nothing is ripe is no scene."""
        eyes = [look["eye"] for look in self.looks if look.get("eye") and at - 0.3 <= float(look["at"]) <= at + 1.5]
        return (any(self.rare(rf.kind_of_fact(key)) > 0.5 for key in self.log.busy(at, at + 1.2))
                or any(at <= float(one["at"]) <= at + 1.2 and _magnitude(one) >= 0.4 for one in self.events)
                or any(math.dist(eyes[0], eye) > 2 for eye in eyes))

    def page(self, start: float, seconds: float) -> float:
        """In how much of this time a page lies over the game (0 to 1): a shop, a calendar, the pause. In a game that is all panels it is 0."""
        looks = [] if self.flat else [look for look in self.looks if start <= float(look["at"]) <= start + seconds]
        return sum(map(_board, looks)) / max(1, len(looks))

    def still(self, start: float, seconds: float) -> bool:
        """Does the game's camera stay where it is?"""
        eyes = [look["eye"] for look in self.looks if look.get("eye") and start <= float(look["at"]) <= start + seconds]
        return all(math.dist(eyes[0], eye) < 1 for eye in eyes)

    def way(self, start: float, seconds: float, place: Iterable[float] | None = None, at: float = 0.0) -> dict | None:
        """Who is under way in this time, and where he goes: {"way": [[second, x, y, z], ...], "size": metres}. With ``place``: who
        is there at the second ``at``. None when nobody goes anywhere."""
        looks = [(float(look["at"]) - start, [row for row in look["crowd"] if len(row) > 5 and all(map(rf.number, row[:6]))])
                 for look in self.looks if look.get("crowd") and -0.3 <= float(look["at"]) - start <= seconds + 0.3]
        if len(looks) < 4:
            return None
        eye, best = next((look["eye"] for look in self.looks if look.get("eye") and float(look["at"]) >= start), (0.0, 0.0, 0.0)), None
        for row in looks[0][1]:
            there, track = row, []
            for second, crowd in looks:                 # the same body, a quarter of a second later
                there = min((one for one in crowd if one[3:6] == row[3:6]), key=lambda one: math.dist(one[:3], there[:3]), default=None)
                if there is None or track and math.dist(there[:3], track[-1][1]) > 8:
                    break
                track.append((second, there[:3]))
            else:
                gone, long = math.dist(track[0][1], track[-1][1]), 2 * max(row[3:6])
                if place is not None:
                    value = 3 - math.dist(min(track, key=lambda one: abs(one[0] + start - at))[1], tuple(place))
                else:                                   # the player's own is mostly before the camera, and a tank is more than a cat
                    value = min(gone, 10.0) * math.sqrt(long) / (1 + math.dist(row[:3], eye) / 30) if gone > 1.5 else 0.0
                if value > 0 and (best is None or value > best[0]):
                    best = value, track, row[4], long
        if not best:
            return None
        _, track, half, long = best
        smooth = []
        for number, (second, _) in enumerate(track):
            near = [point for _, point in track[max(0, number - 2):number + 3]]
            smooth.append([round(second, 2), *(round(sum(part) / len(near), 2) for part in zip(*near))])
        return {"way": [[second, x, y - half, z] for second, x, y, z in smooth], "size": long}

    def rare(self, kind: str) -> float:
        """1 for what happens once, 0.3 for what happens all the time."""
        often = min(self._pieces, self._often.get(kind, 0))
        return 0.3 + 0.7 * math.log((self._pieces + 1) / (often + 1)) / math.log(self._pieces + 1)

    def happenings(self, start: float, end: float, seen: bool = False) -> list[dict]:
        """What happens in this time, the strongest first. ``seen``: only what is large enough in the picture."""
        out: dict[str, dict] = {}
        for event in self.events:
            at = float(event["at"])
            if not start <= at <= end:
                continue
            spot = event.get("seen")
            if seen and not (isinstance(spot, (list, tuple)) and len(spot) == 3
                             and all(0.03 < _number(part) < 0.97 for part in spot[:2]) and _number(spot[2]) >= SMALL):
                continue
            words = _event_words(event, self.names)
            weight = _magnitude(event, True) * self.rare(self._kind(event))
            known = out.get(words)
            if known and at - known["last"] < 0.4 and event.get("what") == "falls":
                known["last"] = at                      # one volley: a heap of soldiers is one thing that happens
                known["count"] += 1
                continue
            if known:
                known["count"] += 1
                known["last"] = at
                known["weight"] += 0.3 * weight / known["count"]
                if weight > known["best"]:
                    known.update(best=weight, at=at, event=event)
                continue
            soft = [_SOFT[word] for word in _stems(words) & _SOFT.keys()] if event.get("what") == "effect" else []
            proof = "fight" if event.get("what") in ("strikes", "is hit") else soft[0] if soft else (
                "bang" if event.get("what") == "falls" or _magnitude(event, True) >= _BIG else "")
            out[words] = {"words": words, "weight": weight, "best": weight, "at": at, "last": at, "count": 1,
                          "event": event, "proof": proof, "state": False}
        for key in self.log.busy(start, end):
            changes = self.log.between(key, start, end)
            old, new = self.log.value(key, start), changes[-1][1]
            if old is None and self.log.series[key][0][0] > start:
                continue                                # a list was filled: nothing changed, it is only told now
            if old == new:                              # there and back again, as a missile that came and went
                new = max((value for _, value in changes if rf.number(value)), default=new)
            weight, proof = _change(key, old, new)
            weight *= self.rare(rf.kind_of_fact(key))
            if weight > 0.25:
                at = next((at for at, value in changes if value != old), changes[0][0])
                out[key] = {"words": rf.change_words(key, old, new), "weight": weight, "best": weight, "at": at,
                            "last": at, "count": 1, "event": None, "proof": proof, "state": True}
        for one in self.actions:
            at, deed = _number(one.get("at"), -1.0), _deed(one["name"])
            if deed and start <= at <= end:
                weight = 2.0 * self.rare(f"does {deed}") * (1.0 if self.worked(at) else 0.2)
                if weight <= out.get(f"the player: {deed}", {"weight": 0.0})["weight"]:
                    continue                            # somebody tries again and again: the time that it worked counts
                out[f"the player: {deed}"] = {"words": f"{deed} (the player)", "weight": weight, "best": 2.0,
                                              "at": at, "last": at, "count": 1, "event": None, "proof": "does", "state": True}
        for at, name in self.moments:
            if start <= at <= end and name in rf.ENDED:
                out["round"] = {"words": f"the round is {name}", "weight": 8.0 if name == "won" else 3.0, "best": 8.0, "at": at,
                                "last": at, "count": 1, "event": None, "proof": name, "state": True}
        return sorted(out.values(), key=lambda one: -one["weight"])

    def worth(self, start: float, end: float) -> tuple[float, list[dict]]:
        """How much a piece of the run is worth: the third thing at the same time adds little."""
        found = self.happenings(start, end)
        return sum(one["weight"] * 0.6 ** number for number, one in enumerate(found[:8])), found


# -- which rounds to play once more -------------------------------------------


def _items(record: dict, name: str) -> list[dict]:
    rows = record.get(name)
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def best_rounds(records: list[dict], maps: list[str]) -> list[dict]:
    """For every map the best round the test player ever played on it, else one round from the start of the game.

    ``records``: live-test.json files, the newest first. Each round is {"map", "seconds", "actions": [[second, action], ...]} with
    the seconds as they really were, because only then the same things happen again.
    """
    def value(item: dict) -> tuple:
        return (item.get("style") != "lose", item.get("result") == "won", _number(item.get("progress")) + _number(item.get("seconds")) / 600)

    found: dict[str, tuple[tuple, dict, dict, int]] = {}
    for record in records:
        for number, item in enumerate(_items(record, "rounds"), 1):
            name = str(item.get("map") or "") if maps else ""
            if item.get("failed") or name not in (maps or [""]) or not maps and number > 1:
                continue                                # without a way to start a map every film begins with the first round
            if not any(one.get("round") == number and one.get("choice") for one in _items(record, "actions")):
                continue
            if name not in found or value(item) > found[name][0]:
                found[name] = (value(item), record, item, number)
    out = []
    for name in maps or [""]:
        if name not in found:
            if name:                                    # nobody has played there, but it can still be seen
                out.append({"map": name, "seconds": 30.0, "actions": []})
            continue
        _, record, item, number = found[name]
        mine = [one for one in _items(record, "actions") if one.get("choice") and not one.get("watched")
                and one.get("applied", True) and not str(one["choice"]).startswith("start_map:")]
        if name:
            start = _number(item.get("from"), min(_number(one.get("at")) for one in mine if one.get("round") == number)
                            if any(one.get("round") == number for one in mine) else 0.0)
            mine = [one for one in mine if one.get("round") == number]
        else:                                           # with the way through the menus
            mine = [one for one in mine if one.get("round") in (None, number)]
            start = max(0.0, _number(mine[0].get("at")) - 1.0) if mine else 0.0
        actions = [[round(max(0.0, _number(one.get("at")) - start), 2), str(one["choice"])] for one in mine]
        out.append({"map": name, "seconds": max(20.0, _number(item.get("seconds"), 60.0), *(at + 6 for at, _ in actions[-1:])),
                    "actions": actions})
    return out


# -- one run, several scenes ---------------------------------------------------


def split(folder: Path, shots: list[dict], fps: float) -> list[Path]:
    """The folders of the scenes of a run (the game has put the pictures there), each with what was heard and what happened
    from its own second 0 on. ``shots``: from film.json, when each really began."""
    def load(name: str) -> dict:
        try:
            value = json.loads((folder / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    heard, story, census = load("sounds.json"), load("story.json"), load("census.json")
    takes, first = [], 0
    for number, shot in enumerate(shots, 1):
        count, start = int(shot["frames"]), float(shot["from"])
        take = folder / f"take-{number:02d}"
        if len(list(take.glob("frame-*.png"))) < count:
            break
        if heard:
            (take / "sounds.json").write_text(json.dumps(_heard_from(heard, start, count / fps)), encoding="utf-8")
        if story:
            (take / "story.json").write_text(json.dumps(_told_from(story, start, count / fps, first, count)), encoding="utf-8")
        film_people.note(take, census, start, count / fps)
        takes.append(take)
        first += count
    return takes


def cut_off(take: Path, seconds: float, fps: float) -> Path | None:
    """Takes everything after ``seconds`` out of a filmed scene and makes a scene of its own of it, beside the first one."""
    pictures, first = sorted(take.glob("frame-*.png")), round(seconds * fps)
    if len(pictures) <= first:
        return None
    rest = take.with_name(take.name + "-rest")
    rest.mkdir(parents=True, exist_ok=True)
    for number, picture in enumerate(pictures[first:], 1):
        picture.replace(rest / f"frame-{number:05d}.png")
    for name, piece in (("sounds.json", lambda log, start, many: _heard_from(log, start, many / fps)),
                        ("story.json", lambda log, start, many: _told_from(log, start, many / fps, round(start * fps), many))):
        try:
            log = json.loads((take / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for folder, start, many in ((rest, first / fps, len(pictures) - first), (take, 0.0, first)):
            (folder / name).write_text(json.dumps(piece(log, start, many)), encoding="utf-8")
    return rest


def _heard_from(log: dict, start: float, length: float) -> dict:
    """The list of the sounds as if the game had begun with this scene. What began before it still sounds."""
    sounds, loops = [], []
    for item in log.get("sounds") or []:
        at = float(item.get("at", 0.0)) - start
        if -12.0 <= at < length:
            moved = {**item, "at": round(at, 4)}
            if item.get("until") is not None:
                moved["until"] = round(float(item["until"]) - start, 4)
            if item.get("low"):
                moved["low"] = [[round(key[0] - start, 4), *key[1:]] for key in item["low"]]
            sounds.append(moved)
    for item in log.get("loops") or []:
        keys = [[round(key[0] - start, 4), *key[1:]] for key in item.get("keys") or [] if len(key) >= 4]
        within = [key for key in keys if key[0] < length]
        if within and (within[-1][0] >= 0 or within[-1][1] or within[-1][2]):
            if len(keys) > len(within):                 # it goes on afterwards
                within.append([length + 0.03, *keys[len(within)][1:]])
            loops.append({**item, "keys": within})
    return {**log, "seconds": round(length, 3), "sounds": sounds, "loops": loops}


def _told_from(story: dict, start: float, length: float, first: int, count: int) -> dict:
    looks, state = [], None
    for look in story.get("looks") or []:
        at = float(look.get("at", 0.0)) - start
        if at < -0.01:
            state = look.get("state") or state
        elif at <= length + 0.01:
            looks.append({**look, "at": round(at, 3)})
    if looks and state is not None:                     # what was true before the first picture
        looks[0] = {**looks[0], "state": looks[0].get("state") or state}
        looks.insert(0, {"at": -0.001, "state": state})

    def within(rows: list[dict] | None) -> list[dict]:
        return [{**row, "at": round(float(row["at"]) - start, 3)} for row in rows or []
                if -0.01 <= float(row.get("at", -1.0)) - start <= length]

    looks = [{key: value for key, value in look.items() if key not in ("crowd", "props")} for look in looks]
    return {**story, "looks": looks, "events": within(story.get("events")), "actions": within(story.get("actions")),
            "light": [[row[0] - first, *row[1:]] for row in story.get("light") or []
                      if first < row[0] <= first + count]}


# -- which seconds to film ----------------------------------------------------


def choose(story: Story, many: int, begin: float = 1.0, beside: Iterable[dict] = ()) -> list[dict]:
    """The best moments of a rehearsed round, in the order of their seconds.

    Each is {"from", "seconds", "view", "at", "size", "about"}: "near" a place where something large happens, "game" (the whole
    screen as the player has it) for what the panels tell, "clean" (the game's camera without its panels) for the rest.
    ``beside``: what is filmed too; no second is shown twice.
    """
    spots = []
    last = story.end - (SCENE_SECONDS - BEFORE) - 0.2
    for step in range(int(max(0.0, last - begin - BEFORE) / STEP) + 1):
        at = begin + BEFORE + step * STEP
        # What counts lies in the middle of the scene, not in its first or last frame.
        worth, found = story.worth(at - BEFORE + 0.7, at + SCENE_SECONDS - BEFORE - 0.9)
        if found:
            spots.append({"at": found[0]["at"], "worth": worth, "found": found})
        else:                                           # a calm game: whoever moves is worth more than an empty place
            look = min(story.looks, key=lambda one: abs(float(one["at"]) - at), default={})
            moving = sum(_number(row[1]) * _number(row[2]) for row in (look.get("seen") or {}).values())
            spots.append({"at": at, "worth": min(0.24, 0.05 + 0.1 * moving), "found": []})
    taken: list[dict] = []
    told: Counter = Counter()
    kinds: Counter = Counter()
    enough = max(2, round(many / 3))                    # of one kind: a war is more than its explosions

    def free(at: float) -> bool:
        start = at - BEFORE
        return start >= begin and at + SCENE_SECONDS - BEFORE <= story.end + 0.05 and all(
            abs(start - one["from"]) >= SCENE_SECONDS + APART for one in taken) and all(
            start + SCENE_SECONDS + APART <= one["from"] or start >= one["from"] + one["seconds"] + APART for one in beside) and not any(
            start - 0.3 < jump < start + SCENE_SECONDS + 0.3 for jump in story.jumps)

    # In a garden the largest thing that happens is small, and it deserves a camera of its own all the same.
    large = min(_BIG, 0.7 * max((_magnitude(one) for one in story.events), default=0.0))

    def take(spot: dict, view: str, goes: dict | None = None) -> None:
        top = None if goes else next((one for one in spot["found"] if one["event"] and view == "near"),
                                     spot["found"][0] if spot["found"] else None)
        event = (top or {}).get("event") or {}
        at = top["at"] if top and free(top["at"]) else spot["at"]
        for one in spot["found"][:3]:
            told[one["words"].split(":")[0]] += 1
        kinds[_kind_of(spot["found"])] += 1
        if view == "game" and story.deep and story.page(at - BEFORE, SCENE_SECONDS) > HALF_A_PAGE:
            view = "clean"                              # somebody left a page open: the game goes on behind it
        if view == "near" and event.get("what") in ("strikes", "is hit"):
            goes = story.way(at - BEFORE, SCENE_SECONDS, event["place"], float(event["at"]))
        taken.append({"from": round(at - BEFORE, 3), "seconds": SCENE_SECONDS, "view": view,
                      "at": list(event.get("place") or (goes["way"][0][1:] if goes else (0.0, 0.0, 0.0))),
                      "size": _number(event.get("size")), "about": top["words"] if top else "", **(goes or {})})

    def value(spot: dict, screen: bool) -> float:
        """The same thing for the third time is worth little; the whole screen is for what its panels tell."""
        found = [one for one in spot["found"] if one["state"] == screen] if screen else spot["found"]
        worth = sum(one["weight"] * 0.6 ** number * 0.45 ** told[one["words"].split(":")[0]]
                    for number, one in enumerate(found[:6])) or spot["worth"] * 0.1
        worth *= 1 - 0.8 * story.page(spot["at"] - BEFORE, SCENE_SECONDS) if screen or story.deep else 1.0
        return worth * (0.1 if found and kinds[_kind_of(spot["found"])] >= enough else 1.0)

    screens = max(1, many // 3)                         # so many scenes show the screen as the player has it
    while len(taken) < many:
        screen = len(taken) % 3 == 1 and sum(one["view"] == "game" for one in taken) < screens or many == 1
        options = [spot for spot in spots if free(spot["at"])]
        if not options:
            break
        best = max(options, key=lambda spot: value(spot, screen))
        if screen and taken and not any(one["state"] for one in best["found"]) and not story.flat:
            screen, best = False, max(options, key=lambda spot: value(spot, False))     # the panels have nothing new to tell
        big = next((one for one in best["found"] if one["event"] and one["best"] >= large * 0.5
                    and _magnitude(one["event"]) >= large), None)
        if not best["found"] and len(taken) > 3 and story.still(best["at"] - BEFORE, SCENE_SECONDS) and not story.way(
                best["at"] - BEFORE, SCENE_SECONDS):
            spots.remove(best)                          # nothing happens and nobody goes anywhere: the same picture again
        elif screen or story.flat:
            take(best, "game")
        elif big and story.deep:
            take(best, "near")
        elif best["found"] and best["found"][0]["state"] and best["found"][0]["proof"] and (
                2 * sum(one["view"] == "game" for one in taken) < many - 1):
            take(best, "game")
        elif story.deep and (goes := story.way(best["at"] - BEFORE, SCENE_SECONDS)):
            take(best, "near", goes)
        else:
            take(best, "clean" if len(taken) % 2 == 0 else "game")
    if taken and all(one["view"] != "game" for one in taken):
        taken[-1]["view"] = "game"
    return sorted(taken, key=lambda one: one["from"])


def _kind_of(found: list[dict]) -> str:
    """What a scene is about, so roughly that two of a kind look alike: every blast is one, whoever is hit by it."""
    if not found:
        return "calm"
    top = found[0]
    if top["proof"] in ("bang", "fight", "won", "lost"):
        return top["proof"]
    first = re.split(r":| x\d", top["words"])[0]
    return f'{top["proof"]} {first.split()[0] if top["proof"] == "does" else first}'


def ending(story: Story, shots: list[dict], begin: float = 1.0) -> dict | None:
    """A view for the title at the end: the game as its player sees it, calm and full, in seconds that no other shot shows."""
    best, last = None, story.end - ENDING_SECONDS - 0.1
    for step in range(int(max(0.0, last - begin) / STEP) + 1):
        start, end = begin + step * STEP, begin + step * STEP + ENDING_SECONDS
        if last < begin or any(start < one["from"] + one["seconds"] + APART and one["from"] < end + APART for one in shots) or any(
                start - 0.3 < jump < end + 0.3 for jump in story.jumps) or any(
                start - 1 < at < end + 1 and name in rf.ENDED for at, name in story.moments):
            continue
        looks = [look for look in story.looks if start <= float(look["at"]) <= end]
        there = sum(min(1.0, 2 * _number(row[2])) for look in looks for row in (look.get("seen") or {}).values()) / max(1, len(looks))
        boards = sum(map(_board, looks)) / max(1, len(looks))   # a menu that is open is no view of the game
        value = min(3.0, there) - 2 * boards - 0.05 * story.worth(start, end)[0]
        if best is None or value > best[0]:
            best = value, start
    return best and {"from": round(best[1], 3), "seconds": ENDING_SECONDS, "view": "game" if story.flat else "clean", "ending": True,
                     "at": [0.0, 0.0, 0.0], "size": 0.0, "about": ""}


def lively_from(story: Story, shot: dict) -> float | None:
    """For a game on a flat board, which has only one way to be seen: other seconds of the round for this shot, those in which most
    happens. None when the round has no others."""
    long, first = float(shot["seconds"]), float(shot["from"])
    starts = [start for step in range(int(max(0.0, story.end - long)) + 1)
              if abs((start := ARRIVED_SECONDS + step) - first) >= 0.5 * long and start + long <= story.end]
    return max(starts, key=lambda start: (round(story.worth(start, start + long)[0], 3), -start), default=None)


def calm_from(story: Story, settled: float, seconds: float) -> float:
    """The second at which the flight over the map begins: as soon as everybody stands in his place, or a little later when
    many fall at the start of the round and would lie there in a heap."""
    fallen = [float(event["at"]) for event in story.events if event["what"] == "falls" and event.get("kind") == "character"]
    lying = []
    for look in story.looks:
        at = float(look["at"])
        lying.append((at, max(sum(int(_number(one[3])) for one in (look.get("seen") or {}).values() if len(one) > 3),
                              sum(1 for fell in fallen if fell <= at < fell + LIES_SECONDS))))
    end = max((at for at, _ in lying), default=0.0)
    starts = [settled + step / 2 for step in range(2 * LATEST_FLIGHT + 1) if step == 0 or settled + step / 2 + seconds <= end]
    return min(starts, key=lambda start: max((many for at, many in lying if start <= at <= start + seconds), default=0)
               + 0.2 * (start - settled))


def eyes(story: Story, many: int = 12, at: float | None = None) -> list[list[float]]:
    """How the camera of the game looked at its world in this round, a few times: [x, y, z, ahead x, y, z, angle, metres]. By that
    the host knows a room from a battlefield, and which sides of a stage are made to be seen.

    In its first moments it still stands in the place that was shown before, or is on its way from there. ``at``: the second it is
    asked for, and the first look is the one of that second; when the camera jumped into another room or another level before or after
    that, this is no look at the place."""
    looks = [(float(look["at"]), [*look["eye"], *look["ahead"], *look["lens"]])
             for look in story.looks if look.get("eye") and look.get("ahead") and look.get("lens")]
    looks = [(when, row) for when, row in looks if len(row) == 8 and all(map(rf.number, row))]
    jumps = [] if at is None else story.cuts
    since, until = max((one for one in jumps if one <= at), default=0.0), min((one for one in jumps if one > at), default=math.inf)
    settled = [(when, row) for when, row in looks if when >= ARRIVED_SECONDS]
    looks = [one for one in settled if since <= one[0] < until] or settled or looks[-1:]
    rows = [row for when, row in looks if at is None or when >= at - 0.13] + [row for when, row in looks if at is not None and when < at - 0.13]
    fresh = [row for number, row in enumerate(rows) if not number or any(abs(a - b) > 0.05 for a, b in zip(row, rows[number - 1]))]
    return [fresh[number * (len(fresh) - 1) // max(1, many - 1)] for number in range(many)] if len(fresh) > many else fresh


def foreseen(story: Story, shots: list[dict]) -> list[dict]:
    """Every shot with who and what is moved where during it ("crowd"): its camera takes a way on which nobody will be in front of it.
    "looks": how the game itself looks at this place."""
    def there(shot: dict) -> list:
        looks = [(round(float(look["at"]) - shot["from"], 2), [*(look.get("crowd") or []), *(look.get("props") or [])])
                 for look in story.looks]
        return [[at, crowd] for at, crowd in looks if crowd and -0.3 <= at <= shot["seconds"] + 0.3]
    return [{**shot, "crowd": there(shot), "looks": eyes(story, at=shot["from"])}
            if shot["view"] in ("fly", "near") else shot for shot in shots]


# -- what a finished take shows -----------------------------------------------


def read(doc: dict | None, *, view: str, map_name: str = "", seconds: float = SCENE_SECONDS, run: Story | None = None) -> dict:
    """One filmed scene and everything it shows: {"facts": [{"words", "weight", "proof"}], "strength", "bang", "at", ...}.
    ``run``: the round it is a piece of."""
    story = Story(doc, run)
    looks = [look for look in story.looks if -0.3 <= float(look["at"]) <= seconds + 0.3]
    roles: dict[str, list[float]] = {}
    for look in looks:
        for role, row in (look.get("seen") or {}).items():
            if isinstance(row, (list, tuple)) and len(row) >= 3:
                known = roles.setdefault(role, [0, 0, 0.0])
                known[:] = [max(known[0], _number(row[0])), max(known[1], _number(row[1])), max(known[2], _number(row[2]))]
    light = [_number(one[1]) for one in story.light]
    detail = [_number(one[2]) for one in story.light]
    clear = {role: row for role, row in roles.items() if row[2] >= CLEAR}
    found = story.happenings(0.0, seconds, seen=True)
    # The camera of the player shows an empty bed after the harvest, with the panels or without them.
    gained = max((one["weight"] for one in found if one["proof"] in ("won", "done", "gain")
                  or one["proof"] == "more" and _stems(one["words"]) & rf.OWN), default=0.0) if view in ("game", "clean") else 0.0
    given = 0.0 if gained or view != "game" else max((one["weight"] for one in found if one["proof"] == "more" and _of_others(
        one["words"], run or story)), default=0.0)
    if view != "game":                                  # nobody sees a number change when the panels are not there ...
        shown = frozenset().union(*(_stems(role) for role in clear), *(
            _stems(one["words"]) for one in found if not one["state"]))
        found = [one for one in found if not one["state"] or one["proof"] in rf.ENDED
                 or view == "clean" and one["proof"] == "does" and story.worked(one["at"])
                 or _stems(one["words"].split(":")[0]) & shown - _SMALL_WORDS]    # ... but a tank that is one less
    facts = [{"words": one["words"] + (f" x{one['count']}" if one["count"] > 1 else ""), "weight": round(one["weight"], 2),
              "proof": one["proof"], "at": round(max(0.0, one["at"]), 2), "seen": not one["state"]} for one in found]
    strong = sum(one["weight"] * 0.6 ** number for number, one in enumerate(facts[:8]))
    bang = max((one for one in found if one["event"] and one["proof"] == "bang"), key=lambda one: one["best"], default=None)
    top = bang or (found[0] if found else None)
    mean, full = (sum(light) / len(light), sum(detail) / len(detail)) if light else (0.3, 0.2)
    middle = top["at"] if top else seconds * 0.4
    paged = [float(look["at"]) for look in looks if _board(look)] if view == "game" and not (run or story).flat else []
    clear_from, clear_to = _clear_part(story.light, seconds, middle, paged)
    page = bool(paged) and clear_to - clear_from < min(LEAST_CLEAR, seconds)
    if page:                                            # it is about the page: a market, a map, a choice
        clear_from, clear_to = _clear_part(story.light, seconds, middle)
    empty = clear_to - clear_from < min(LEAST_CLEAR, seconds)
    if empty:                                           # there is nothing better in it
        clear_from, clear_to = 0.0, seconds
    panels = next((look["panels"] for look in reversed(looks) if look.get("panels") and float(look["at"]) <= clear_to), []) if view == "game" else []
    lists = {role: f"{role.replace('-', ' ').replace('_', ' ')}{f' x{int(row[0])}' if row[0] > 1 else ''}"
                   f"{', moving' if row[1] else ''}" for role, row in
             sorted(clear.items(), key=lambda item: -item[1][2])}
    def inside(second: float) -> float:
        return round(min(max(0.0, second - clear_from), clear_to - clear_from), 2)
    return {
        "view": view, "map": map_name or story.map, "begin": clear_from, "seconds": round(clear_to - clear_from, 3), "facts": facts,
        "roles": list(lists.values())[:8], "strength": round(strong + sum(min(1.0, row[2]) for row in clear.values()) * 0.3, 2),
        "bang": round(bang["best"], 2) if bang else 0.0, "at": inside(top["at"] if top else seconds * 0.4),
        "kind": "fly" if view == "fly" else "page" if page else _kind_of(found), "focus": _focus(story, seconds, clear_from),
        "light": round(mean, 3), "detail": round(full, 3), "empty": empty, "panels": panels,
        "covered": round(sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in panels), 3),
        "names": sorted({*clear, *(str(one["event"].get("name")) for one in found if one["event"])}),
        # In the game's own language: what the game calls the things the player does here.
        "says": list(dict.fromkeys(str(one["says"]) for one in story.actions if one.get("says") and _deed(one["name"])
                                   and clear_from <= _number(one.get("at"), -1.0) <= clear_to and story.worked(_number(one["at"])))),
        "gained": round(gained, 2), "given": round(given, 2),
    }


def _of_others(words: str, story: Story) -> bool:
    """Is it the other side that has more now, of something the player counts too? The tricks of the fox, beside "my tricks"."""
    what = _stems(words.split(":")[0])
    return not what & rf.OWN and any(own & rf.OWN and (own - rf.OWN) & what for own in (_stems(rf.said(key)) for key in story.log.series))


def _clear_part(light: list, seconds: float, at: float, paged: Iterable[float] = ()) -> tuple[float, float]:
    """The longest piece of a scene in which no picture is nearly black or empty, not even for a moment, best around ``at``.
    ``paged``: seconds in which an open page lies over the game."""
    usual = sorted(_number(one[1]) for one in light)[len(light) // 2] if light else 0.0
    step = seconds / max(_number(one[0]) for one in light) if light else 0.03
    gone = [_number(one[0]) * step for one in light if _number(one[1]) < min(0.03, 0.7 * usual) or _number(one[2]) < min(0.02, 0.7 * PLAIN)
            or _number(one[1]) < min(0.12, GOES_OUT * usual)]
    gone = sorted([*gone, *(min(seconds, max(0.0, at + part)) for at in paged for part in (-0.2, 0.0, 0.2))])    # a look is taken every quarter of a second
    if not gone:
        return 0.0, seconds
    edges = [-0.1, *gone, seconds + 0.1 + step]
    pieces = [(max(0.0, one + 0.1), min(seconds, two - 0.1 - step)) for one, two in zip(edges, edges[1:]) if two - one > 0.3]
    return tuple(round(part, 3) for part in max(pieces, key=lambda one: (one[1] - one[0] >= LEAST_CLEAR and one[0] <= at <= one[1], one[1] - one[0]),
                                                default=(0.0, 0.0)))


def _focus(story: Story, seconds: float, begin: float) -> list[list[float]]:
    """Where the main thing is on the screen, and when: [from, to, left, top, right, bottom, how much it counts]."""
    out = []
    for event in story.events:
        spot, at = event.get("seen"), float(event["at"])
        if not isinstance(spot, (list, tuple)) or len(spot) != 3 or not all(map(rf.number, spot)) or spot[2] < SMALL or not 0 <= at <= seconds:
            continue
        half = min(0.4, max(0.04, spot[2] / 2))
        out.append((_magnitude(event, True), [at - 0.4, at + 1.6, spot[0] - half * 9 / 16, spot[1] - half, spot[0] + half * 9 / 16, spot[1] + half]))
    out = sorted(out, key=lambda one: -one[0])[:12]
    looks = [look for look in story.looks if look.get("boxes") and 0 <= float(look["at"]) <= seconds]
    for look in looks:
        for row in look["boxes"][:6]:
            if isinstance(row, (list, tuple)) and len(row) == 5 and all(map(rf.number, row)):
                out.append((2.0 if row[4] else 1.0, [float(look["at"]) - 0.125, float(look["at"]) + 0.125, *row[:4]]))
    return [[round(box[0] - begin, 2), round(box[1] - begin, 2), *(round(min(1.0, max(0.0, part)), 3) for part in box[2:]), round(weight, 2)]
            for weight, box in out if box[4] > 0 and box[5] > 0 and box[2] < 1 and box[3] < 1]


def good(scene: dict) -> bool:
    """Is there anything to see?"""
    return scene["light"] >= DARK and scene["detail"] >= PLAIN and scene["covered"] < 0.75 and not scene.get("empty")


def too_dark(scenes: Iterable[dict]) -> bool:
    """Is nearly the whole game almost black?"""
    light = sorted(scene["light"] for scene in scenes if scene["view"] != "fly")
    return bool(light) and light[len(light) * 3 // 4] < NIGHT


def own_names(stories: Iterable[Story], maps: Iterable[str] = ()) -> set[str]:
    """What the game itself has names for: its places, its things and what it counts."""
    texts: set[str] = set(maps)
    for story in stories:
        texts.update(story.names)
        texts.update(str(event.get("name") or "") for event in story.events)
        for key, line in story.log.series.items():
            texts.add(rf.said(key))
            texts.update(value for _, value in line[:40] if isinstance(value, str) and len(value.split()) <= 3)
    return texts


def known_names(stories: Iterable[Story], maps: Iterable[str] = ()) -> frozenset[str]:
    """Every word this game has a thing for. Who uses one of them speaks of that thing."""
    every = frozenset().union(_THINGS, *map(_stems, own_names(stories, maps)))
    return frozenset(word for word in every - _SMALL_WORDS if len(word) > 2 and not word.isdigit())


# -- words and scenes ---------------------------------------------------------


def _shown(scene: dict) -> frozenset[str]:
    return frozenset().union(*(_stems(text) for text in (
        *(fact["words"] for fact in scene["facts"]), *scene["roles"], *scene["names"], scene["map"], *(scene.get("tells") or ()),
        "fly flight" if scene.get("view") == "fly" else "")))            # "Fly over a ruined city" is what this view does


def _english(text: str) -> str:
    """The words of a line that are known, in English. It is too short to tell its language: the one that knows most of it."""
    best = max((cast_languages.translated(text, one) for one in cast_languages.LANGUAGES), key=lambda one: len(one.split()))
    return best if len(best.split()) * 4 >= len(text.split()) else ""


def fits(words: str, scene: dict, known: frozenset[str], because: str | None = None, english: bool = True) -> str:
    """"" when the scene shows what the words say, else why not, in plain words.

    ``because`` is the fact an AI gives as its proof: it has to stand in the list of the scene, and the words have to speak of
    something that is there. ``english``: words in other languages are read as far as the common ones are known.
    """
    shown, said = _shown(scene), _stems(words)
    if not said & (known | _CLAIMED):
        said = said | _stems(_english(words))
    named = said & known
    facts = [(_stems(fact["words"]), fact["proof"]) for fact in scene["facts"]]
    # A missile that flies through the picture is a danger, whatever the game counts.
    facts += [(_stems(role), "threat") for role in scene["roles"] if role.endswith(", moving") and _stems(role) & rf.THREAT]
    if because is not None:
        given = " ".join(re.findall(r"\w+", because.lower()))
        lines = [" ".join(re.findall(r"\w+", line.lower())) for line in (
            *(fact["words"] for fact in scene["facts"]), *scene["roles"], *([f"map {scene['map']}"] if scene["map"] else []))]
        if not given or not any(given in line or line in given for line in lines if line):
            return f'"{because}" is not in the list of this scene'
    # "Fight" is what somebody does, also where the game writes "Tank 3 fighting": it has to happen, not to stand there.
    named -= _FIGHTS - _stems(" ".join(scene["names"]).replace("-", " "))
    missing = sorted(named - shown)
    if missing:
        return f"the scene does not show: {', '.join(map(readable, missing))}"

    def proven(proof: str) -> bool:
        """It happens, and to the thing the words speak of when they name one: a soldier who falls is no burning tank."""
        also = {"fight": {"bang", "threat"}, "done": {"won"}, "gain": {"done"}}.get(proof, set()) | {proof}
        who = named - _stems(scene["map"]) if proof in ("fight", "threat") else named     # a fight for a place is at that place
        return any(one in also and (not who or stems & who or proof == "bang" and "explosion" in " ".join(stems))
                   or proof == "gain" and one == "more" and stems & who for stems, one in facts)

    things = {next(iter(stems)) for name in scene["names"] if len(stems := _stems(name.replace("-", " "))) == 1}
    if not re.search(r"\bhunted\b", words, re.I):
        things |= rf.some("hunted")                         # who hunts is in no danger: "Hunt down enemy tanks"
    claimed = [(what, proof) for what, claim, proof in _CLAIMS if said & claim - things]     # a "mine" may be a thing
    if _TAKES.search(words) and named:
        claimed.append(("something taken or reached", "done"))
    for what, proof in claimed:
        if not proven(proof):
            return f"the words speak of {what}, and nothing like it happens in the scene"
    if because is not None and english and not named and not claimed:
        return "the words speak of nothing that is to be seen in the scene"
    numbers = set(re.findall(r"\d+", words)) - set(re.findall(r"\d+", " ".join(
        [*(fact["words"] for fact in scene["facts"]), *scene["roles"], scene["map"]])))
    return f"the scene does not show the number {min(numbers)}" if numbers else ""


def _tie(words: str, scene: dict, known: frozenset[str]) -> int:
    """How many things of the scene the words name."""
    return len((_stems(words) | _stems(_english(words) if not words.isascii() else "")) & known & _shown(scene))


def refused(moments: list[dict], scenes: list[dict], known: frozenset[str], english: bool = True) -> list[str]:
    """What an AI wrote over a scene that does not show it, one line each: "scene 3 ("Win the war"): why"."""
    out = []
    for item in moments:
        why = fits(item["words"], scenes[item["scene"] - 1], known, item["because"], english)
        if why:
            out.append(f'scene {item["scene"]} ("{item["words"]}"): {why}')
    return out


def own_words(wishes: list[str], scenes: list[dict], known: frozenset[str], most: int = 4) -> dict[int, str]:
    """Words without an AI: the owner's own lines where a scene shows them, else the name of the map. {number of scene: words}"""
    out: dict[int, str] = {}
    # A German game says in German what the player does, and that is what the owner's words speak of.
    scenes = [{**scene, "tells": [*(scene.get("tells") or ()), *(scene.get("says") or ())]} for scene in scenes]
    known = known | (frozenset().union(*(_stems(text) for scene in scenes for text in scene["tells"])) - _SMALL_WORDS)
    for words in dict.fromkeys(filter(None, wishes)):
        # The owner wrote them before there was a game: every word that means something has to be shown.
        own, english = (_stems(text) - _SMALL_WORDS - _CLAIMED for text in (words, _english(words)))
        eyes = _stems(words) & _EYES                  # "drone view" is what the player sees, not a camera in the street
        options = [(number, _tie(words, scene, known)) for number, scene in enumerate(scenes)
                   if number not in out and (not eyes or scene["view"] in ("game", "clean")) and (own <= _shown(scene) or not words.isascii() and english and english <= _shown(scene))
                   and not fits(words, scene, known)]
        best = max(options, key=lambda one: (one[1], scenes[one[0]]["view"] != "fly", scenes[one[0]]["strength"]), default=(0, 0))
        if best[1] and len(out) < most:
            out[best[0]] = words
    maps = list(dict.fromkeys(scene["map"] for scene in scenes if scene["map"]))
    for name in maps if len(maps) > 1 else ():
        mine = [number for number, scene in enumerate(scenes) if scene["map"] == name]
        if len(out) < most and not any(number in out for number in mine):
            out[min(mine, key=lambda number: (scenes[number]["view"] != "fly", -scenes[number]["light"]))] = name
    return out


def line_for(number: int, scene: dict) -> str:
    """One scene as the planner reads it."""
    how = {"game": "the whole screen, with its panels", "near": "a camera close to it", "clean": "the game's camera, no panels",
           "fly": "a slow flight over the map"}[scene["view"]]
    happens = "; ".join(fact["words"] for fact in scene["facts"][:9]) or "nothing special"
    return (f"SCENE {number}{' | map ' + scene['map'] if scene['map'] else ''} | {how}\n  happens: {happens}\n"
            f"  in the picture: {'; '.join(scene['roles']) or 'the land'}")


def without(scenes: list[dict], numbers: list[int], kept: Iterable[int], least: int = 8) -> list[int]:
    """Which scenes (from 0) stay when somebody wants to leave out ``numbers``. ``kept`` have words. Every map is still seen in play,
    and a film of ``least`` scenes is left when there are so many."""
    stay, kept = list(range(len(scenes))), set(kept)

    def played(name: str) -> int:
        return sum(scenes[number]["map"] == name and scenes[number]["view"] != "fly" for number in stay)

    for number in dict.fromkeys(numbers):
        if (number in stay and number not in kept and len(stay) > least
                and (scenes[number]["view"] == "fly" or played(scenes[number]["map"]) > 1)):
            stay.remove(number)
    return stay


def together(scenes: list[dict], about: Iterable[str] = (), lost: Iterable[str] = ()) -> dict:
    """All scenes as one: what the first and the last words of a film may speak of.

    ``about``: the name of the game, its one line and the names of its things. They are true of the whole game, also when no
    scene happens to show them. ``lost``: what is missing or broken, and of that nothing is said."""
    gone = frozenset().union(*map(_stems, lost)) - _SMALL_WORDS
    whole = [word for text in about for word in dict.fromkeys(re.findall(r"\w+", f"{text or ''} {same(str(text or ''))}")) if not _stems(word) & gone]
    return {"facts": [fact for scene in scenes for fact in scene["facts"]], "roles": [role for scene in scenes for role in scene["roles"]],
            "names": [name for scene in scenes for name in scene["names"]], "map": " ".join(sorted({scene["map"] for scene in scenes})),
            "tells": [*(text for scene in scenes for text in scene.get("tells") or ()), *whole, *filter(None, map(_english, whole))]}


def strip(take: Path, out: Path, at: float, fps: float) -> Path | None:
    """Three small pictures of a scene side by side: for somebody who chooses with his eyes."""
    pictures = sorted(take.glob("frame-*.png"))
    if not pictures:
        return None
    whole = Image.new("RGB", (3 * 384, 216))
    for place, number in enumerate((0.15 * len(pictures), at * fps + 4, 0.85 * len(pictures))):
        with Image.open(pictures[min(len(pictures) - 1, max(0, int(number)))]) as picture:
            whole.paste(picture.convert("RGB").resize((384, 216), Image.Resampling.LANCZOS), (place * 384, 0))
    whole.save(out, quality=82)
    return out


def sheet(strips: list[Path | None], out: Path) -> Path:
    """All strips below each other, each with the number of its scene."""
    whole = Image.new("RGB", (3 * 384 + 90, 222 * len(strips)), (18, 18, 18))
    pen, font = ImageDraw.Draw(whole), ImageFont.load_default(64)
    for number, path in enumerate(strips, 1):
        pen.text((8, 222 * (number - 1) + 70), str(number), fill=(255, 220, 90), font=font)
        if path:
            with Image.open(path) as picture:
                whole.paste(picture, (90, 222 * (number - 1)))
    whole.save(out, quality=82)
    return out


# -- the order ----------------------------------------------------------------


def _alike(scene: dict) -> str:
    """Two scenes with the same answer show the same kind of thing. Where nothing happens the place is what is shown."""
    kind = "fly" if scene["view"] == "fly" else "bang" if scene["bang"] >= _BIG else scene.get("kind") or _kind_of(scene["facts"])
    return f'{kind} {scene["view"]} {scene["map"]}' if kind == "calm" else kind


def _most(scene: dict) -> int:
    """How often its kind is shown: a fight three times, a small thing twice, an open page once."""
    kind = _alike(scene)
    return 1 if kind == "page" else MOST_ALIKE if scene["view"] == "fly" or kind in ("bang", "fight") else MOST_ALIKE - 1


def arrange(scenes: list[dict], most: int = 10) -> list[dict]:
    """The scenes of the trailer in their order; each is used once, and at most three are of one kind.

    Something strong opens it. Then it is calm and becomes stronger, from map to map, and the biggest moment stands last.
    Scenes with words have a place before the others. When a game shows few different things there are fewer scenes.
    """
    left = [scene for scene in scenes if good(scene)] or list(scenes)
    if not left:
        return []
    if all(scene["view"] == "fly" for scene in left):   # a game in the dark is still seen in play, where it is brightest
        left += sorted((scene for scene in scenes if scene["view"] != "fly"), key=lambda scene: -scene["light"])[:most - 2]
    # Nobody shows off with a trick that the other side takes, unless there is hardly anything else. But how one plays has to be
    # seen: a scene with words stays, and where only such scenes show the screen of the player, the two of them that give least.
    mine, theirs = [scene for scene in left if not scene.get("given")], sorted((scene for scene in left if scene.get("given")), key=lambda scene: (
        not scene.get("words"), scene["given"]))
    if len(mine) >= 5:
        seen = any(scene["view"] == "game" for scene in mine)
        kept = [scene for number, scene in enumerate(theirs) if scene.get("words") or not seen and number < 2]
        left = [scene for scene in left if not scene.get("given") or any(scene is one for one in kept)]
    middle = sorted(scene["light"] for scene in left)[len(left) // 2]

    def power(scene: dict) -> float:
        dark = min(1.0, 0.35 + 0.65 * scene["light"] / max(0.01, min(0.25, middle)))
        return (scene["strength"] + scene["bang"]) * dark

    played = [scene for scene in left if scene["view"] != "fly"] or left
    # A garden has no blast: there the harvest, the seventh trick or the full basket is the biggest moment.
    last = max(played, key=lambda scene: (not scene.get("given"), max(scene["bang"], scene.get("gained", 0.0)) * min(1.0, scene["light"] / 0.12), power(scene)))
    rest = [scene for scene in left if scene is not last]
    openers = [scene for scene in rest if scene["view"] in ("near", "clean")] or [scene for scene in rest if scene["view"] != "fly"] or rest
    # The first words lie over the opening, so one that has none yet is better.
    first = max(openers, key=lambda scene: power(scene) * (1.0 if scene["map"] != last["map"] else 0.75)
                * (0.6 if scene.get("words") else 1.0) * (0.8 if _alike(scene) == _alike(last) else 1.0), default=None)
    if first and all(scene["bang"] < _BIG for scene in left):
        # A calm film tells how the day went: it does not open with full beds and sow them afterwards.
        first = min((scene for scene in openers if scene["map"] == first["map"] and power(scene) >= 0.5 * power(first)),
                    key=lambda scene: (scene.get("from", 0.0), -power(scene)))
    chosen = [scene for scene in (first, last) if scene]
    rest = [scene for scene in rest if scene is not first]

    def about(scene: dict) -> tuple:
        """The same thing again, even larger, is less than something else: the seventh tank that explodes is no news."""
        first = scene["facts"][0]["words"] if scene["facts"] and scene["view"] != "fly" else ""
        return scene["view"], re.split(r":| x\d", first)[0]

    def fresh(scene: dict) -> float:
        return power(scene) * 0.4 ** sum(about(one) == about(scene) for one in chosen)

    while len(chosen) < most:
        kinds = Counter(map(_alike, chosen))
        rest = [scene for scene in rest if kinds[_alike(scene)] < _most(scene)]
        if not rest:
            break
        maps = {scene["map"] for scene in rest} - {scene["map"] for scene in chosen if scene["view"] != "fly"}
        views = {scene["view"] for scene in rest} - {scene["view"] for scene in chosen}
        best = max(rest, key=lambda scene: (bool(scene.get("words")), scene["map"] in maps and scene["view"] != "fly",
                                            scene["view"] in views, fresh(scene)))
        chosen.append(best)
        rest.remove(best)
    # Calm to strong; where nothing bursts, as it was played: sown, watered, grown, and then the harvest.
    peaceful = all(scene["bang"] < _BIG for scene in chosen)
    body = sorted((scene for scene in chosen if scene is not first and scene is not last),
                  key=lambda scene: (not peaceful and scene["view"] != "fly", scene.get("from", 0.0) if peaceful else power(scene)))

    def alike(one: dict, two: dict) -> float:
        return ((one["map"] == two["map"]) + 0.9 * bool(one.get("words") and two.get("words"))
                + 1.1 * (one["view"] == two["view"]))

    # As it grows, but as seldom as possible twice the same place, the same view or words in a row.
    count, start = len(body), [first] if first else []
    row_of = [*body, last, *start]
    # Numbers on the screen that run backwards look like a fault, and so does a bed that is full before it is sown.
    later = [(one, two) for one, two in itertools.permutations(range(len(row_of)), 2)
             if row_of[one]["map"] == row_of[two]["map"] and row_of[one].get("from", 0.0) > row_of[two].get("from", 0.0)
             and (row_of[one]["view"] == row_of[two]["view"] == "game" or peaceful and row_of[one]["facts"] and row_of[two]["facts"])]
    apart = [[alike(one, two) for two in row_of] for one in row_of]

    def cost(order: tuple[int, ...]) -> float:
        row = (*([count + 1] if start else []), *order, count)
        return (sum(apart[one][two] for one, two in zip(row, row[1:]))
                + sum(2.4 if peaceful else 1.2 for one, two in later if row.index(one) < row.index(two))
                + sum((0.6 if body[number]["view"] == "fly" else 0.25) * abs(place - number)
                      for place, number in enumerate(order)))
    order = min(itertools.permutations(range(count)), key=cost)     # eight at most
    return [*start, *(body[number] for number in order), last]
