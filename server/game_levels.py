"""The levels of a game, in their order: what each one is called, where it is, what is new in it and how strong the other side is.

A level is more than a map: a goal, a time of day, something new. Several can happen on one map, and a puzzle has thirty
of them on one board. The template names them ([kind] levels); a template without them has as many levels as it has maps,
and a game with one place and nothing to go through has none. The thirty quests of a farm are no levels either: they lie in one
long year, side by side, and the year goes on when one is done. A large world has its lands, and its quests lie in them.

Everything that asks which levels there are asks here: the file the game reads them from (src/places.rs, bevy_world.py),
the drawn page (hud_plan.py), the brief of the coder (host_flow.py) and the test (round_player.py). In the game the host
keeps which ones are open and what was reached in them (bevy_templates/levels.rs.tmpl).
"""

from __future__ import annotations

import re

import cast_languages
import game_kinds

MOST = 300                    # the page rolls; more than that is a mistake
STRENGTHS = 5
_ANY = r"(?:levels?|maps?|puzzles?|tracks?|battles?|missions?|chapters?|places?)"
_JEDE = r"(?:level|karten?|rätsel|strecken?|schlachten?|missionen?|kapitel|orte?|stufen?)"
_ALL_OPEN = re.compile(
    rf"\b(?:all|every|each)\b(?: \w+){{0,3}} (?:open|unlocked|free|available) (?:at|from) (?:the )?(?:start|beginning|first)\b"
    rf"|\b{_ANY} in any order\b|\bany {_ANY} (?:at any time|from the start)\b|\bnothing (?:has to be|is|needs to be) unlocked\b|\bno unlock\w*"
    rf"|\b(?:alle|jede[rs]?) (?:\w+ )?{_JEDE}\b[^.]{{0,24}} (?:von anfang an|von beginn an|sofort|gleich|am anfang) (?:\w+ )?(?:offen|frei|freigeschaltet|spielbar|wählbar)\b"
    rf"|\b{_JEDE}\b[^.]{{0,24}} in (?:beliebiger|jeder|freier) reihenfolge\b|\bnichts (?:muss|ist) (?:erst )?freigeschaltet\b", re.I)
_OPENS = re.compile(r"\bunlock\w*|\bopens? the next|\bnext (?:map|level|one)\b|\bconquer\w*|\bfreischalt\w*|\bfreigeschaltet\b|\b(?:öffnet|öffnen)\b[^.]{0,20}\bnächste\w*|"
                    r"\b(?:nächste[ns]?|nächstes) (?:level|karte|rätsel|strecke|schlacht|kapitel)\b", re.I)
# In these kinds one map comes after the other. In the others, a world with three places, one goes where one likes.
_IN_ORDER = frozenset({"battle", "strategy", "platform", "race", "puzzle", "story", "builder"})
# In these the rows of the template are quests and seasons of one long state, which DEX keeps (game_saves.py).
_ONE_LONG_STATE = frozenset({"farm", "online_world"})
# Nobody is against the player there: how strong the other side is stands nowhere unless somebody said it.
_NOBODY_AGAINST = frozenset({"story"})
# What one does with a level before the next one opens; the words stand in words.rs.
_DOES = {"puzzle": "solve", "story": "finish", "roleplay": "finish", "platform": "finish", "builder": "finish", "online_world": "finish", "farm": "finish"}


def _same(name: object) -> str:
    return re.sub(r"[\W_]+", " ", str(name or "").lower()).strip()


def _maps(template: dict) -> list[dict]:
    return [row if isinstance(row, dict) else {"name": str(row)} for row in (template.get("world") or {}).get("maps") or [] if row]


def _strength(value: object, number: int, count: int, grows: bool = True) -> int:
    """1 to 5. Where nobody said it, the other side gets stronger from level to level; 0 where there is none."""
    said = re.search(r"\d+", str(value or ""))
    return max(1, min(STRENGTHS, int(said[0]))) if said else 1 + round((STRENGTHS - 1) * number / max(1, count - 1)) if grows else 0


def of(template: dict | None) -> list[dict]:
    """[{"name", "about", "map", "goal", "light", "new", "strength"}] in their order; [] when there is nothing to go through."""
    template = template or {}
    maps, rows, grows = _maps(template), [], game_kinds.of(template)["id"] not in _NOBODY_AGAINST
    if one_long_state(template) and game_kinds.of(template)["id"] == "farm":
        return []
    for row in () if one_long_state(template) else game_kinds.part(template).get("levels") or []:
        count = max(1, int(row.get("count") or 1))
        for number in range(1, count + 1):
            # What is new is new once: in the first of ten like it.
            rows.append({"name": f"{row['name']} {number}" if count > 1 else row["name"], "about": row.get("about") or "", "map": row.get("map") or "",
                         "goal": row.get("goal") or "", "light": row.get("light") or "", "new": (row.get("new") or "") if number == 1 else "",
                         "strength": row.get("strength") or ""})
    if len(rows) < 2:
        rows = [{"name": row.get("name") or f"Map {number}", "about": _short(row.get("about") or row.get("objective")), "map": row.get("name") or "",
                 "goal": _short(row.get("objective")), "light": "", "new": "", "strength": ""} for number, row in enumerate(maps, 1)]
    if len(rows) < 2:
        return []
    rows, names = rows[:MOST], [str(row.get("name") or "") for row in maps]
    taken: set[str] = set()
    for number, row in enumerate(rows):
        # What is kept about a level is kept under its name, so no two are called the same.
        name, again = str(row["name"]).strip() or f"Level {number + 1}", 2
        while _same(row["name"] if again == 2 and name == row["name"] else name) in taken:
            name, again = f"{row['name']} ({again})", again + 1
        taken.add(_same(name))
        said = next((own for own in names if _same(own) == _same(row["map"])), "") if row["map"] else ""
        # Nobody said where: the first ones happen on the first map, the last ones on the last.
        row.update(name=name, map=said or (names[number * len(names) // len(rows)] if names else ""), strength=_strength(row["strength"], number, len(rows), grows))
    return rows


def one_long_state(template: dict | None) -> bool:
    """A farm or a large world, as the template says itself: whatever it lists there happens in one round that goes on for days."""
    kind = game_kinds.told(template or {})
    return bool(kind) and kind["id"] in _ONE_LONG_STATE


def keeps_a_state(template: dict | None) -> bool:
    """Coins, goods and friends go along from place to place, so "Continue" needs more than the number of a level: DEX saves the whole of it."""
    import game_saves                    # it reads the pages, and the pages read the levels

    return game_saves.has_state(template)


def named(template: dict | None) -> bool:
    """Whether the template names its levels itself: thirty puzzles, six nights. Else its maps are its levels."""
    rows = [] if one_long_state(template) else game_kinds.part(template or {}).get("levels") or []
    return sum(max(1, int(row.get("count") or 1)) for row in rows) > 1


def _short(text: object) -> str:
    """The first sentence: a card and a line under a title have no room for more."""
    return re.split(r"(?<=[.!?])\s", str(text or "").strip(), maxsplit=1)[0].rstrip(".")


def _said(template: dict) -> str:
    play, limits = template.get("play") or {}, (template.get("limits") or {}).get("items") or []
    chosen = [str(row.get("answer") or "") for row in (template.get("choices") or {}).get("items") or [] if isinstance(row, dict)]
    menus = (template.get("screen") or {}).get("menus") or []
    rows = [row.get("about") or "" for row in game_kinds.part(template).get("levels") or []]
    return "\n".join(map(str, [*(play.get("loop") or []), play.get("win") or "", *menus, *limits, *chosen, *rows]))


def free(template: dict | None) -> bool:
    """Whether all of them are open from the start. Usually only the first one is, and winning it opens the next."""
    template = template or {}
    said = _said(template)
    if _ALL_OPEN.search(said):
        return True
    if _OPENS.search(said) or named(template):
        return False
    # An older template that says nothing about it lets one choose, as it always did.
    return not game_kinds.told(template) or game_kinds.told(template)["id"] not in _IN_ORDER


def does(template: dict | None) -> str:
    """"win", "solve" or "finish": what one does with a level of this game."""
    return _DOES.get(game_kinds.of(template or {})["id"], "win")


def closed_line(template: dict | None, name: str) -> str:
    """What stands on a closed card, in the words the host has too."""
    return f"{does(template).capitalize()} {name} first"


def on_several_places(levels: list[dict]) -> bool:
    return len({row["map"] for row in levels}) > 1


def light_of(template: dict | None) -> list[str]:
    """The light of every level in English, as the sky reads it."""
    template = template or {}
    rows = of(template)
    if not any(row["light"] for row in rows):
        return [""] * len(rows)
    asked = {**template, "world": {**(template.get("world") or {}), "maps": [{"name": row["name"], "weather": row["light"]} for row in rows]}}
    read = (cast_languages.in_english(asked).get("world") or {}).get("maps") or []
    return [str(row.get("weather") or "") for row in read]
