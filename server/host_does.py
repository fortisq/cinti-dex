"""What the host of a Bevy game does without a word in the code of the game: the keys it listens to, the pages it opens, the
sounds it plays and what it writes down (bevy_templates).

The checks read the code of a game to find out whether a promise was kept. Without this table they say "the game does not listen to
Esc" of a game whose host stops at Esc, and a round of repairs goes to a fault that is none. So everything that looks for
something in the code of a game asks here first. tests/test_host_does.py holds the table against the templates themselves: a key the
host listens to and that is missing here fails there, and so does a line here that the host no longer keeps.

When the host does it: "always"; "screen": in a game whose screen DEX draws (hud.json); "rounds": in a game that hands its rounds
over with play_rounds. An older game, or one that turns its pages itself, is judged by its own code as before.
"""

from __future__ import annotations

import re
from typing import Callable, Iterable

import sound_words

_PAUSE = r"\bpaus\w*|\bbreak\b|\bstops? the (?:game|time|clock)|\bh(?:ä|ae)lt\b.*\ban\b"
_MENU = r"\bmen(?:u|ü|ue)s?\b"
_BACK = r"\bback\b|\bclos\w+|\bleaves?\b|\bzur(?:ü|ue)ck|\bschlie(?:ß|ss)\w*"
_IN_MENUS = rf"{_MENU}|\bpages?\b|\bseiten?\b|\bbuttons?\b"

# (the key as quality.py calls it, when, what the list of the keys says of it then, the file of the host that listens)
KEYS = (
    ("Escape", "rounds", f"{_PAUSE}|{_MENU}|{_BACK}", "flow.rs"),
    ("Escape", "screen", _BACK, "hud_draw.rs"),
    ("P", "listed", _PAUSE, "flow.rs"),         # only when the list of the keys in hud.json says so too
    ("F11", "always", r"\bfull|\bwindow|\bvollbild|\bfenster", "main.rs"),
    ("H", "screen", r"\bkeys?\b|\bcontrols?\b|\bhelp\b|\btasten?\b|\bhilfe\b|\bsteuerung\b", "hud_draw.rs"),
    *((key, "screen", _IN_MENUS, "hud_draw.rs") for key in ("Enter", "Space", "Up", "Down", "Left", "Right", "W", "A", "S", "D",
                                                            "left mouse", "wheel")),
    *((str(key), "screen", r"\banswers?\b|\bantwort\w*|\bspeech\b|\bconversations?\b|\bgespr(?:ä|ae)ch\w*", "hud_draw.rs") for key in range(1, 7)),
)

# (what it is, when, the words of a promise about it, the file of the host, what stands there)
DEEDS = (
    ("pause", "rounds", r"\bpaus\w*|\bbreak menu\b", "flow.rs", r"fn pause_or_go_on\b"),
    ("the start screen", "rounds", r"\b(?:start|title) (?:screen|menu|page)\b|\bmain menu\b|\bstartbildschirm\b|\bhauptmen\w+", "flow.rs", r'"main_menu"'),
    ("going on where one was", "rounds", r"\bcontinue\b|\bresume\b|\bcarry on\b|\bweiterspielen\b", "carry_on.rs", r'CONTINUE: &str = "continue"'),
    ("the settings", "rounds", r"\bsettings?\b|\boptions\b|\bvolume\b|\blouder\b|\bquieter\b|\bbrightness\b|\beinstellung\w*|\blautst\w+", "settings.rs", r"\bfn \w+"),
    ("the list of the keys", "screen", r"\blist of (?:all |the )*(?:keys|controls)\b|\b(?:keys|controls) page\b|\btastenliste\b", "hud_draw.rs", r"\bcontrols: keys\.just_pressed"),
    ("full screen", "always", r"\bfull ?screen\b|\bvollbild\b", "main.rs", r"fn toggle_fullscreen\b"),
    ("the ending", "rounds", r"\bcredits\b|\bthank you for playing\b|\babspann\b", "ending.rs", r"\bcredits\b"),
    ("the levels", "levels", r"\bnext level\b|\bunlock\w*|\blevels? (?:opens?|page)\b|\bn(?:ä|ae)chste level\b|\bfreigeschalt\w+", "levels.rs", r"\bremember::remember\("),
)

# What sound_words.BY_ITSELF does not say, because a game may play it itself: (the sound, when, the words of a wish it is the answer
# to, the file of the host, what stands there)
SOUNDS = (
    ("win", "rounds", r"\bw[io]ns?\b|\bwinning\b|\bvictor\w+|\btriumph\w*", "moment.rs", r'=> "win"'),
    ("lose", "rounds", r"\blos(?:es?|t|ing)\b|\bdefeat\w*|\bgame over\b", "moment.rs", r'=> "lose"'),
)


class Host:
    """The host of one game: ``bare`` is the code of the game without its texts, ``spec`` its hud.json, None for a game without."""

    def __init__(self, bare: str, spec: dict | None, *, engine: str = "bevy") -> None:
        self.spec = spec if isinstance(spec, dict) else None
        self.there = engine == "bevy" and bool(bare.strip())
        self.rounds = self.there and bool(re.search(r"\bplay_rounds\s*\(", bare))
        screens = (self.spec or {}).get("screens")
        pages = [page for page in screens.values() if isinstance(page, dict)] if isinstance(screens, dict) else []
        self.levels = self.rounds and (any(page.get("layout") == "levels" for page in pages) or bool(re.search(r"\.levels\s*\(", bare)))

    def _now(self, when: str) -> bool:
        return self.there and {"always": True, "screen": self.spec is not None, "rounds": self.rounds, "levels": self.levels,
                               "listed": self.rounds and self._pauses_with_p()}[when]

    def _pauses_with_p(self) -> bool:
        rows = (self.spec or {}).get("controls")
        return any(isinstance(row, list) and len(row) > 1 and str(row[0]).strip().lower() == "p" and "paus" in str(row[1]).lower()
                   for row in (rows if isinstance(rows, list) else []))

    def hears(self, key: str, does: str) -> bool:
        """The host listens to this key and does what is promised for it. A key that shall do something else is the game's."""
        return any(known == key and self._now(when) and re.search(words, does, re.I) for known, when, words, _file in KEYS)

    def does(self, promise: str) -> str:
        """What of this promise the host does by itself, "" for nothing."""
        return next((name for name, when, words, _file, _sign in DEEDS if self._now(when) and re.search(words, promise, re.I)), "")

    def plays(self, wish: str, names: Iterable[str], code_names: Callable[[str], bool]) -> bool:
        """The host plays one of these sounds by itself, and it is what was wished for. ``code_names``: does the game name this effect?"""
        for name in names if self.there else ():
            moment = "on its map" if name.startswith("ambience") else sound_words.BY_ITSELF.get(name, "")
            effect = re.search(r'"(.+)"', moment)
            # The click of a wooden mark is another one than the click of every button.
            if moment and (code_names(effect[1]) if effect else re.search(r"\bbuttons?\b|\bmenus?\b", wish, re.I) if name == "click" else True):
                return True
        return any(known in names and self._now(when) and re.search(words, wish, re.I) for known, when, words, _file, _sign in SOUNDS)

    def keeps(self) -> bool:
        """It writes down which levels are open and the best result of each."""
        return self.levels
