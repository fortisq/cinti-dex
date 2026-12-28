"""The way through the running game to what a part has made: the test player goes there and takes pictures (part_picture.py)."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Iterable

import jev
import live_test
import live_windows
import part_picture
import round_player
from round_facts import drawn_page, flat, page_of, stems

SECONDS = 32.0              # for the way there and the pictures
READY_SECONDS = 60.0
AFTER = (0.7, 1.6, 2.2)     # looks after an action: a card flies, a house falls
_ORDINARY = stems("the a an and or of to in on at with your you it its is are can player game new part first all more some now then after every each show shows see "
                  "begin start open close page round play turn make next still only one two three")
_ANY_PAGE = stems("menu menus page pages screen screens list window view overview")       # "the menu with the rules" is about rules
_PAUSE = stems("pause paused break")


class Reached(Exception):
    """The picture is taken; the rest of the round is of no interest."""


class Guide(round_player.Player):
    """The test player on his way to one thing. He plays as ever until he can do it."""

    def __init__(self, door: Any, want: dict, **more: Any) -> None:
        super().__init__(door, **more)
        self.want, self.shots, self.did = want, [], []          # shots: {"path", "score", "did", "at"}
        self.sought = stems(want.get("text") or " ".join(want["names"])) - _ORDINARY
        self.title = stems(" ".join(want["names"])) - _ORDINARY
        self.about = self.title - _ANY_PAGE or stems(" ".join(want["names"])) - _ANY_PAGE       # what makes this page this page
        self.before: frozenset | None = None
        self.looking = False

    # -- what fits ----------------------------------------------------------------
    @property
    def enough(self) -> float:
        return 0.5 if self.want["kind"] == "action" else 0.2

    def fit(self, act: Any) -> float:
        """How well an action the game offers fits what is wanted: 1 = these are its very words."""
        if self.want["kind"] == "action":
            left = [stems(name) for name in self.want["names"] if name not in self.did]
            mine = act.mine or act.words
            return max((len(name & act.words) / len(name | (mine - _ORDINARY)) if name else 0.0 for name in left[:1]), default=0.0)
        if act.name.startswith("hud:"):         # "Back", "Settings": the way through the pages shows nothing of a part
            return 0.0
        # A word that half of the actions have ("card") says nothing. One of the title of the part counts, any other is only better than nothing.
        shared = {word: 1.0 / max(1, sum(word in other.words for other in self.offers)) for word in self.sought & (act.mine or act.words)}
        known = sum(shared[word] for word in shared.keys() & self.title)
        return 0.5 + known / 2 if known else min(0.45, 0.45 * sum(shared.values()))

    def choose(self, style: str) -> Any:
        if self.want["kind"] in ("action", "words"):
            fresh = [act for act in self.offers if act.kind in ("do", "select", "setup") and act.uses < 1 and self.fit(act) >= self.enough]
            if fresh:
                return max(fresh, key=self.fit)
        return super().choose(style)

    def do(self, act: Any) -> bool:
        fits = 0.0 if isinstance(act, str) or self.looking or self.want["kind"] not in ("action", "words") else self.fit(act)
        applied = super().do(act)
        if applied and fits >= self.enough:
            self._look_at_it(act, fits)
        return applied

    def _look_at_it(self, act: Any, fits: float) -> None:
        entry = self.log.acts[-1]["entry"]
        if entry.get("taken") is False:
            return
        self.looking, before = True, len(self.shots)
        was = self.log.acts[-1]["at"]
        try:
            for seconds in AFTER:
                self.wait(seconds)
                self.photograph(fits, act)
        finally:
            self.looking = False
        if not self.log.caused(was, self.now()):        # nothing came of it, so the picture shows nothing of it
            for shot in self.shots[before:]:
                shot.update(score=0.1, did="")
            return
        if len(self.shots) > before + 1:        # the joker lies open between two places: too early shows nothing yet, too late nothing any more
            self.shots[before + 1]["score"] += 0.02
        if self.want["kind"] == "action":
            self.did.append(self.want["names"][len(self.did)])
            if len(self.did) == len(self.want["names"]):
                raise Reached

    def take(self, state: dict) -> None:
        super().take(state)
        if self.want["kind"] == "page" and self.rounds and not self.looking and self._is_it(page_of(state)):
            self.looking = True                             # the page after a round comes by itself
            try:
                self._show_it()
            finally:
                self.looking = False
            raise Reached
        if self.want["kind"] == "state" and self.moment and not self.looking:
            facts = frozenset().union(*(stems(f"{key} {value}") for key, value in flat(state).items() if value not in (False, None, 0, "")), frozenset())
            new, self.before = facts - (self.before if self.before is not None else facts), facts
            if self.sought and len(self.sought & facts) >= 0.6 * len(self.sought) and self.sought & new:
                self.looking = True
                try:
                    self.photograph(1.0 if self.sought <= facts else 0.6, None)
                finally:
                    self.looking = False
                raise Reached

    def photograph(self, score: float, act: Any = None) -> None:
        path = self.picture("part") if self.picture else None
        if path:
            page = self.want["kind"] == "page" or drawn_page(self.state) not in (None, "play")
            self.shots.append({"path": str(path), "score": score, "did": act.about if act else "", "after": act.about if act else "", "at": self.now(),
                               "page": page, "own": bool(getattr(self.picture, "by_itself", False))})

    # -- the way there --------------------------------------------------------------
    def go(self) -> None:
        kind = self.want["kind"]
        self.names, self.jump = self.door.maps(), bool(self.door.maps())
        self.loading = False
        self.look()
        if kind == "page" and self._to_the_page():
            return
        if not self.enter(self._map(), fine=self.names):
            self.photograph(0.2)
            return
        if kind == "page" and (self._to_the_page() or self.about & _PAUSE and self._to_the_pause()):
            return
        self.wait(2.0)
        self.photograph(1.0 if kind == "map" else 0.2)
        if kind == "map":
            self.wait(1.5)
            self.photograph(1.0)
            return
        while self.left() > 3 and self.moment == "play":
            self.round(self.left() - 1, "win")
            self.photograph(0.3)                        # how a round ended is more than how it began
            if self.moment != "play" and not self.enter(self._map(), again=True, fine=self.names):
                return

    def _map(self) -> str | None:
        return self.want["names"][0] if self.want["kind"] == "map" else None

    def _is_it(self, *names: Any) -> bool:
        """Is this page the wanted one? One word that every menu has ("menu") says nothing, and most of what makes it this page must be there."""
        there = stems(" ".join(str(name or "").replace("_", " ").replace("hud:", " ") for name in names))
        return bool(self.about) and len(self.about & there) >= 0.6 * len(self.about)

    def _to_the_page(self) -> bool:
        """The page is opened by its button, wherever that is now."""
        if self._is_it(page_of(self.state)):
            return self._show_it()
        doors = [act for act in self.offers if act.kind not in ("back", "quit", "locked") and self._is_it(act.name, act.about)]
        for door in sorted(doors, key=lambda act: (-len(self.about & act.mine), not act.name.startswith("hud:")))[:2]:
            page, open_ = self._page(), self._said_open()
            if self.press(door, lambda: not self._at(page) or bool(self._said_open() - open_), times=1):
                return self._show_it()
        return False

    def _said_open(self) -> set[str]:
        """A page the game draws by itself has no name of a page; the game only says "rules_open": true. Behind a menu of DEX nobody sees it: seen in the
        finished card game, where the button in the start menu opened the rules and the picture showed the start menu."""
        if drawn_page(self.state) not in (None, "play"):
            return set()
        return {key for key, value in flat(self.state).items() if value is True and self._is_it(key)}

    def _to_the_pause(self) -> bool:
        return bool(self._open_pause()) and self._show_it()

    def _show_it(self) -> bool:
        """A page needs a moment to come up; one that is still black is looked at again."""
        for _ in range(4):
            self.wait(1.2)
            before = len(self.shots)
            self.photograph(1.0)
            if len(self.shots) > before and not part_picture.blank(Path(self.shots[-1]["path"])):
                return True
        return bool(self.shots)


def take(exe: Path, engine: str, want: dict, folder: Path, *, template: dict | None = None, cancel: Callable[[], bool] | None = None,
         unlike: Iterable[Path] = (), seconds: float = SECONDS) -> dict | None:
    """Start the packed game, go there, take the best picture. ``unlike``: pictures the owner has seen already. "blank" in the answer:
    after an action nothing but one colour was to be seen (part_picture.went_blank)."""
    port = live_test.free_port()
    bridge = f"http://127.0.0.1:{port}"
    env = {**jev.child_env(), "DEX_WINDOW": "window", "DEX_BRIDGE_PORT": str(port), "DEX_PICTURE_DIR": str(Path(folder).resolve())}
    Path(folder).mkdir(parents=True, exist_ok=True)
    game, hwnd = live_test._launch(Path(exe), engine, env), None
    try:
        window = live_windows.wait_for_window(game.pid, timeout=READY_SECONDS)
        hwnd = window[0] if window else None

        def alive() -> bool:
            return game.poll() is None
        if not live_test._wait_until_ready(bridge, READY_SECONDS, cancel=cancel, alive=alive):
            return None
        door = round_player.Door(bridge)
        guide = Guide(door, want, template=template, seconds=seconds, cancel=cancel, alive=alive, picture=round_player.Camera(door, Path(folder), hwnd))
        try:
            guide.go()
        except (Reached, round_player.Stopped):
            pass
        found = part_picture.best(guide.shots, want, unlike, sure=guide.want["kind"] in ("map", "page") or len(guide.did) == len(want["names"]))
        gone = part_picture.went_blank(guide.shots)
        if not found and gone and not gone.get("moment"):          # the only thing there is to see: nothing. The owner gets to know that, and not a picture of the start.
            found = {"path": gone["path"], "reached": True, "says": "This is how the game looks now."}
        return {**found, "blank": gone, "census": door.census()} if found else None        # what the game itself counted on the way there
    finally:
        _close(game, hwnd)


def _close(game: subprocess.Popen, hwnd: int | None) -> None:
    """As a player closes it; one that does not listen is ended."""
    end, asked = time.monotonic() + 8, 0.0
    while game.poll() is None and time.monotonic() < end:
        if hwnd is not None and time.monotonic() - asked > 2:       # a game that asks before a round is lost closes at the second time
            live_windows.post_close(hwnd)
            asked = time.monotonic()
        if hwnd is None:
            break
        time.sleep(0.25)
    if game.poll() is None:
        game.terminate()
        try:
            game.wait(timeout=8)
        except subprocess.TimeoutExpired:
            game.kill()
