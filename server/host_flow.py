"""What the host of a game does with its pages by itself (bevy_templates/flow.rs.tmpl).

A game hands its way over with `play_rounds(app, new_round)`. From then on the host carries out start, pause, resume, restart,
settings, back, next, main menu and quit, asks before a round is lost, and opens the pages of the result. So nobody writes that
again, and no check demands it of the game code. The table of the buttons stands in the host file; it is read from there.

A game that was made before this, or that turns its pages itself, is told and checked as before.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

import hud_settings

_CALLS = re.compile(r"\bplay_rounds\s*\(")
_TURNS_ITSELF = re.compile(r"\btakeover\s*=\s*true\b")
_ENDS_WHEN = re.compile(r'\bENDING: DexEnding = .*?\bcomes: "(\w+)", several: (true|false)', re.S)


def _host(root: str | Path) -> str:
    """flow.rs of this game without its tests; "" when its host is older."""
    try:
        text = (Path(root) / "src" / "flow.rs").read_text(encoding="utf-8")
    except OSError:
        return ""
    return re.split(r"#\[cfg\(test\)\]\s*mod ", text)[0]


def guides(root: str | Path, code: dict[str, str]) -> bool:
    """The host turns the pages of this game, or will as soon as the first line of it is written."""
    if not _host(root):
        return False
    text = "\n".join(part for name, part in code.items() if name.endswith(".rs"))
    return bool(_CALLS.search(text)) or not _TURNS_ITSELF.search(text)


class Pages:
    """The pages of one hud.json as the host sees them."""

    def __init__(self, root: str | Path, spec: dict) -> None:
        host, self.spec = _host(root), spec
        self.deeds = re.findall(r'\("([a-z_*]+)", Deed::(\w+)\)', host)
        self.ends = {name for row in re.findall(r"const (?:WON|LOST|OVER): [^=]+= \[([^\]]*)\]", host) for name in re.findall(r'"(\w+)"', row)}
        named = re.search(r"const PLACES: [^=]+= &\[([^\]]*)\]", host)
        self.places = set(re.findall(r'"(\w+)"', named[1])) if named else set()
        self.maps = {name.lower() for name in _maps(root)}
        self.settings = hud_settings.lines(root)

    def items(self, page: str, sort: str) -> list[dict]:
        return [item for item in self.spec["screens"][page].get("items") or [] if item.get("id") and item.get("type") == sort]

    def deed(self, page: str, item: dict) -> str:
        """What the host does with this button: "Start", "Again", "Open settings", ...; "" when only the game knows it."""
        found = self._deed(page, item)
        return "" if found in ("Save", "Before") and not keeps_its_own(self.spec) else found       # a game in rounds has no state to save

    def _deed(self, page: str, item: dict) -> str:
        name, others = item["id"], [other for other in self.spec["screens"] if other not in ("main_menu", "pause", page) and other not in self.ends]
        if name in ("quit", "exit", "quit_game", "exit_game", "quit_to_desktop"):
            return "Quit"
        for known, deed in self.deeds:
            if known == name:
                return deed
        leads = [other for other in others if name == other or name.endswith(f"_{other}")]
        if leads:
            return f"Open {max(leads, key=len)}"
        cards = any(not card.get("price") for card in self.items(page, "card"))
        for known, deed in self.deeds:
            if "*" in known and len(name) >= len(known) and re.fullmatch(known.replace("*", ".+"), name) and (deed != "Chosen" or cards):
                return deed
        return "Back" if item.get("back") else ""

    def page_of_places(self) -> str:
        """The page whose cards say where the next round is, "" without one: the host marks the chosen one."""
        found = []
        for page in self.spec["screens"]:
            cards = [card for card in self.items(page, "card")]
            maps = any(str(card.get("title")).lower() in self.maps for card in cards)
            named = any(not card.get("price") for card in cards) and any(part.rstrip("s") in self.places for part in page.split("_"))
            if (maps or named) and any(self.deed(page, button) in ("Start", "Chosen") for button in self.items(page, "button")):
                found.append((maps, page))
        return max(found, default=(False, ""))[1]

    def done(self) -> tuple[set[str], set[str]]:
        """(the buttons and cards no game code has to carry out, the pages no game code has to open)"""
        ids, pages = set(), {"main_menu", "pause", "controls"} | self.ends
        if self.settings:                       # the host makes the page of settings, and from there one gets to the credits
            pages |= {"settings", "credits"}
            ids |= {item["id"] for sort in ("slider", "toggle") for item in self.items("settings", sort) if item["id"] in self.settings} \
                if "settings" in self.spec["screens"] else set()
        for page in self.spec["screens"]:
            for button in self.items(page, "button"):
                deed = self.deed(page, button)
                ids |= {button["id"]} if deed else set()
                pages |= {deed.removeprefix("Open ")} if deed.startswith("Open ") else set()
        places = self.page_of_places()
        ids |= {card["id"] for card in self.items(places, "card")} if places else set()
        return ids, pages & set(self.spec["screens"])


def _maps(root: str | Path) -> list[str]:
    """The names of the maps the host knows (places.rs)."""
    try:
        text = (Path(root) / "src" / "places.rs").read_text(encoding="utf-8")
    except OSError:
        return []
    maps = re.search(r"\bMAPS: [^=]+= &\[(.*?)\n\];", text, re.S)
    return re.findall(r'\bname: "((?:[^"\\]|\\.)*)"', maps[1]) if maps else []


def keeps_its_own(spec: dict) -> bool:
    """A game that goes on for days in one long state (game_saves.py). From level to level the host goes on by itself."""
    screens = spec.get("screens") or {}
    button = next((item for item in (screens.get("main_menu") or {}).get("items") or [] if item.get("id") == "continue"), {})
    levels = [card.get("title") for screen in screens.values() if screen.get("layout") == "levels" for card in screen.get("items") or [] if card.get("type") == "card"]
    if levels:                       # with its lands on a page a large world keeps more than their number: "Day 5" is none of them
        return bool(button.get("under")) and button["under"] not in levels
    # Without "under" the plan knows nothing this game could go on with. Screens from before said it with another icon.
    return "under" in button or button.get("icon") == "save"


def ending(root: str | Path) -> str:
    """The one line of the brief about the end of the whole game, "" when the host knows all of it: with levels, or in a game that goes on for ever."""
    try:
        found = _ENDS_WHEN.search((Path(root) / "src" / "places.rs").read_text(encoding="utf-8"))
    except OSError:
        found = None
    if found and found[1] == "said":
        return '- the whole game is through, not one round of it: flow.the_end("what became of everyone") instead of flow.won, and DEX shows the ending'
    if found and found[1] == "won" and found[2] == "true":
        return "- there are several endings: flow.won(..) of the last round says in one sentence which one it is; the ending begins with it"
    return ""


def ends_unsaid(root: str | Path, code: dict[str, str]) -> bool:
    """Only the game knows when the whole of it is through, and it never says so: nobody would see the ending."""
    text = "\n".join(re.sub(r"//[^\n]*", "", part) for name, part in code.items() if name.endswith(".rs"))
    return "flow.the_end" in ending(root) and not re.search(r"\.the_end\s*\(", text)


def done(root: str | Path, spec: dict, code: dict[str, str]) -> tuple[set[str], set[str]]:
    """The buttons and the pages the host looks after in this game; nothing when the game turns its pages itself."""
    if not guides(root, code):
        return set(), set()
    import table_game

    ids, pages = Pages(root, spec).done()
    return ids, pages | table_game.opens(root, spec)       # the page between two deals comes from the finished table


def brief(spec: dict, taken: tuple[Iterable[str], Iterable[str]]) -> list[str]:
    """The part of the brief about the pages, for a game whose pages the host turns: the calls, and what is left to do."""
    import game_saves                    # it reads the pages with this module

    ids, pages = map(set, taken)
    end = next((name for name in ("victory", "result", "defeat") if name in spec["screens"]), "")
    levels = any(screen.get("layout") == "levels" for screen in spec["screens"].values())
    lines = [f"PAGES: DEX turns them and carries out their buttons{', the page of the levels too' if levels else ''}.",
             "A click on anything else arrives as HudClick { id, value }; your code does what it says. value is a String: the option, "
             '"on" or "off", "0.65", or empty; click.number() is an f32, click.is_on() a bool.',
             "- a page of your own: hud.screen(name) opens it, hud.close() closes it; its back button works by itself"]
    if (spec.get("settings") or {}).get("view") is True:
        lines.append("- the mouse turns the view: DEX catches and hides the pointer in play. Read AccumulatedMouseMotion, not where the pointer is")
    left = {name: [item for item in screen.get("items") or [] if item.get("id") and item["type"] != "text" and item["id"] not in ids]
            for name, screen in spec["screens"].items()}
    numbers = [item["id"] for items in left.values() for item in items if item["type"] == "stat"]
    if numbers:
        lines.append(f'- numbers on pages, before {f"{end} opens" if end else "they open"}: hud.text("{numbers[0]}", ...)' +
                     (f'; so too {", ".join(numbers[1:])}' if len(numbers) > 1 else ""))
    lines += game_saves.brief(spec)
    never = [name for name in spec["screens"] if name not in pages]
    if never:
        lines.append(f"- nothing opens these yet, your code does at the right moment: {', '.join(never)}")
    return lines
