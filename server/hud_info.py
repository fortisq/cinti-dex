"""Pages of information: the rules, how to play, the story so far. A real page of the screen file with a way back, in every game.

A card game once had a button "Rules" that only its code answered, and the code painted the rules over the picture, where a menu hides
them: the button did nothing anybody could see. So no code writes such text any more. The designer's step makes the pages out of the template,
which knows the rules best, as pages of hud.json that DEX opens, turns and closes by the names of their buttons (flow.rs.tmpl, host_flow.py).

    add(spec, template)              -> the screen with its pages of information, reachable from the start page and from the pause
    put(spec, name, sheets)          -> one of them written anew, for the designer AI ("info" in its answer) or for a finished game
    mend(spec, faults, template)     -> (spec, {number of a fault: what is left for the code}), for hud_mend
    wish(spec, words, template)      -> (spec, a plain sentence) or None, for "I want to read the rules in the pause"
    for_coder(spec)                  -> what the brief of the writer has to say about them: one line

A page is a list of sheets, a sheet at most LINES short sentences. The first sheet has the name of the page, the others are called
"rules_2", "rules_3"; the button "open_rules_2" turns to the next one, and Back turns back.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Any, Iterable

import endings
import game_kinds
import hud_pages

RULES, HOW, STORY = "rules", "how_to_play", "story"
_SIGN = {RULES: "book", HOW: "info", STORY: "scroll"}
NAMES = (RULES, HOW, STORY)
LINES, LETTERS, SHEETS = 5, 150, 8          # sentences on a sheet, letters of a sentence, sheets of a page
ROOM = 520                                  # letters on a sheet
NOW = "story_now"                           # the one line that the code of a game with a story may write anew
_TABLE = ("board", "cards", "casino", "puzzle")
_TITLE = {RULES: ("Rules", "Regeln"), HOW: ("How to play", "So geht es"), STORY: ("The story so far", "Was bisher geschah")}
_PART = {"aim": ("The aim", "Das Ziel"), "start": ("How it begins", "So beginnt es"), "turn": ("Your turn", "Wenn du dran bist"),
         "moves": ("What is allowed", "Was erlaubt ist"), "end": ("How it ends", "So endet es"), "draw": ("A draw", "Unentschieden")}
_TURN, _BACK = ("Next page", "Nächste Seite"), ("Back", "Zurück")
_BEGINS = ("Your story begins here.", "Hier beginnt deine Geschichte.")
# What a button is called that means one of these pages. "Controls" is none: the list of the keys is a page of DEX.
MEANS = {RULES: re.compile(r"(?:(?:the |die |our |game )?(?:game |house |spiel)?(?:rules?|regeln)(?: of (?:the )?\w+)?|(?:read|show|see|look up) the rules|regelwerk|spielanleitung)", re.I),
         HOW: re.compile(r"(?:how (?:to play|it works|the game works)|(?:so geht(?:'?s| es| das spiel)?|wie (?:man )?spiel(?:t man|t|e ich)|anleitung|instructions?|tutorial|guide))", re.I),
         STORY: re.compile(r"(?:(?:the |die |our )?(?:story|geschichte|tale)(?: so far| bisher)?|was bisher geschah|(?:the )?story until now)", re.I)}
_ANY = re.compile(r"\b(?:rules|(?:spiel)?regeln|how to play|instructions|anleitung|story so far|was bisher geschah|the story|geschichte)\b", re.I)
_A_PLACE = re.compile(r"\b(?:pages?|seiten?|menus?|menüs?|buttons?|knopf|knöpfe|screens?|pause\w*|title|start ?(?:page|screen|seite)|read|lesen|nachlesen|look (?:it |them )?up|show|zeig\w*)\b", re.I)
_CHANGES_THEM = re.compile(r"\b(?:change|make|add|new|other|different|änder\w*|neue\w*|andere\w*|mach\w*) (?:a |the |one |more |die |eine |some )*(?:rules?|regeln?)\b", re.I)


def _word(row: tuple[str, str], german: bool) -> str:
    return row[1] if german else row[0]


# ---------------------------------------------------------------------------
# The text, out of the template
# ---------------------------------------------------------------------------

def _sentences(text: Any) -> list[str]:
    """Short sentences, each one whole. A long one is parted where a new thought begins, and what is cut off in the template ("...") is left out."""
    out, text = [], re.sub(r"\s+[—–-]\s+|—", ", ", " ".join(str(text or "").split()))
    for one in re.split(r"(?<=[.!?])\s+(?=[\"“„(]?[A-ZÄÖÜ0-9])", text):
        one = one.strip()
        if not one or one.endswith(("...", "…")):
            continue
        while len(one) > LETTERS:
            cuts = [found for found in re.finditer(r"(?:; |, (?=(?:and|but|or|so|then|und|aber|oder|dann)\b)|(?<=[a-zäöüß0-9]), (?=(?:which|who|because|when|until|weil|wenn|bis)\b))", one) if 40 <= found.start() <= LETTERS]
            if not cuts:
                break
            at = cuts[-1]
            rest = one[at.end():].strip()
            out.append(one[:at.start()].rstrip(" ,;") + ".")
            one = rest[:1].upper() + rest[1:]
        out.append(one if one.endswith((".", "!", "?", ":")) else one + ".")
    return out


def _sheets(title: str, lines: list[str], most: int) -> list[dict]:
    """[{"title", "lines"}]: so many sentences a sheet as can be read at a glance."""
    out: list[list[str]] = []
    for line in lines:
        if not out or len(out[-1]) >= LINES or sum(map(len, out[-1])) + len(line) > ROOM:
            out.append([])
        out[-1].append(line)
    if len(out) > 1 and len(out[-1]) == 1 and len(out[-2]) > 2:          # one line alone on the last sheet looks forgotten
        out[-1].insert(0, out[-2].pop())
    return [{"title": title, "lines": rows} for rows in out[:most]]


def _aim(play: dict) -> list[str]:
    return list(dict.fromkeys([*_sentences(play.get("win"))[:3], *_sentences(play.get("lose"))[:2]]))


def _rules(template: dict, german: bool) -> list[list[dict]]:
    """The sheets of each part of the rules, the short version first."""
    play = template.get("play") if isinstance(template.get("play"), dict) else {}
    told = [row for row in game_kinds.part(template).get("rules") or [] if isinstance(row, dict)]
    short = _aim(play)[:LINES] or [line if line.endswith((".", "!", "?")) else line + "." for line in hud_pages.rules(template)]
    out = [_sheets(_word(_TITLE[RULES], german), short, 1)] if short else []
    for row in told[:3]:
        for key in game_kinds.RULE_PARTS:
            name, lines = _word(_PART[key], german), _sentences(row.get(key))
            last = out[-1][-1]["lines"] if out else []
            if lines and key == "draw" and out and len(last) + len(lines) <= LINES and sum(map(len, [*last, *lines])) <= ROOM:
                last += lines
            elif lines:
                out.append(_sheets(f"{row['name']}: {name}" if len(told) > 1 and row.get("name") else name, lines, SHEETS))
    return out if told else [*out, _steps(play, german)]


def _that_fit(parts: list[list[dict]]) -> list[dict]:
    """At most SHEETS of them. Of the longest part the last sheet goes first, and every part keeps its beginning."""
    parts = [list(rows) for rows in parts if rows]
    while sum(map(len, parts)) > SHEETS and max(map(len, parts)) > 1:
        max(reversed(parts), key=len).pop()
    return [row for rows in parts for row in rows][:SHEETS]


def _steps(play: dict, german: bool) -> list[dict]:
    return _sheets(_word(_TITLE[HOW], german), [line for step in play.get("loop") or [] for line in _sentences(step)[:2]], 2)


def _how(template: dict, german: bool) -> list[dict]:
    play = template.get("play") if isinstance(template.get("play"), dict) else {}
    aim, steps = _aim(play), _steps(play, german)
    if not steps or len(steps[0]["lines"]) < 2:
        return []                            # one line about it stands on the start page already
    return [*(_sheets(_word(_PART["aim"], german), aim, 1) if aim else []), *steps]


def _story(template: dict, german: bool) -> list[dict]:
    """Only how it begins: what comes later is not told before it happens. The last line is the game's own, "story so far"."""
    told = game_kinds.part(template)
    if not told.get("story"):
        return []
    begin = _sentences(told["story"])[:3] if len(_sentences(told["story"])) > 5 else _sentences(told["story"])[:1]
    return [{"title": _word(_TITLE[STORY], german), "lines": [*begin, _word(_BEGINS, german)]}] if begin else []


def left_out(template: dict) -> list[str]:
    """The sentences of the rules that found no room: the designer AI hears them, so that nothing that decides something is lost."""
    parts = _rules(template, endings.in_german(template))
    kept = {id(row) for row in _that_fit(parts)}
    return [line for rows in parts for row in rows if id(row) not in kept for line in row["lines"]]


def sheets(template: dict) -> dict[str, list[dict]]:
    """{"rules" or "how_to_play": [{"title", "lines"}], "story": ...}: what this game has to tell, out of its template. {} for one that says nothing yet."""
    german, kind = endings.in_german(template), game_kinds.part(template)
    table = bool(kind.get("rules")) or kind.get("id") in _TABLE
    told = {RULES if table else HOW: _that_fit(_rules(template, german)) if table else _how(template, german), STORY: _story(template, german)}
    return {name: rows for name, rows in told.items() if rows}


# ---------------------------------------------------------------------------
# The pages
# ---------------------------------------------------------------------------

def pages_of(spec: dict, name: str) -> list[str]:
    """ "rules", "rules_2", ... as they stand in this file."""
    return [page for page in spec.get("screens") or {} if page == name or re.fullmatch(rf"{name}_[2-9]", page)]


def all_of(spec: dict) -> list[str]:
    return [page for name in NAMES for page in pages_of(spec, name)]


def put(spec: dict, name: str, told: Iterable[dict]) -> dict:
    """The page with these sheets, in place of the old ones. The ids are always the same, so nothing of the game has to know about it."""
    german, rows = spec.get("language") == "de", [row for row in told if row.get("lines")][:SHEETS]
    if name not in NAMES or not rows:
        return spec
    screens = {}
    for page, screen in spec["screens"].items():
        if page == name or page not in pages_of(spec, name):
            screens[page] = screen
        if page == name:
            screens.update(_written(name, rows, german))
    if name not in spec["screens"]:
        made, before = _written(name, rows, german), next((page for page in ("credits", "settings", "pause") if page in screens), None)
        screens = {key: value for page, screen in screens.items() for key, value in ([*made.items(), (page, screen)] if page == before else [(page, screen)])}
        screens = screens if before else {**screens, **made}
    return {**spec, "screens": screens}


def _written(name: str, rows: list[dict], german: bool) -> dict[str, dict]:
    out = {}
    for number, row in enumerate(rows, 1):
        page, last = name if number == 1 else f"{name}_{number}", number == len(rows)
        lines = [" ".join(str(line).split()) for line in row["lines"] if str(line).strip()][:LINES + 1]
        # rule_1, rule_2 ...: a game at the table of the shelf writes its own short rules there.
        ids = [f"rule_{n}" if page == RULES else f"{page}_line_{n}" for n in range(1, len(lines) + 1)]
        if name == STORY and last:
            ids[-1] = NOW
        items = [{"id": key, "type": "text", "text": line} for key, line in zip(ids, lines)]
        if not last:
            items.append({"id": f"open_{name}_{number + 1}", "type": "button", "text": _word(_TURN, german), "icon": "arrow", "primary": True})
        items.append({"id": f"{page}_back", "type": "button", "text": _word(_BACK, german), "back": True})
        out[page] = {"title": " ".join(str(row.get("title") or _word(_TITLE[name], german)).split())[:48], "layout": "center", "items": items}
    return out


def _door(spec: dict, menu: str, name: str) -> dict:
    """The page ``menu`` with a button that leads there: one that means it already gets the name by which DEX opens it, else there is a new one."""
    screen = spec["screens"].get(menu)
    if not screen:
        return spec
    items, german = list(screen.get("items") or []), spec.get("language") == "de"
    if any(item.get("type") == "button" and (item.get("id") == name or str(item.get("id")).endswith(f"_{name}")) for item in items):
        return spec
    taken = {item.get("id") for page in spec["screens"].values() for item in page.get("items") or []} | {widget.get("id") for widget in spec.get("play") or []}
    called = next((key for key in ((f"open_{name}", f"menu_{name}") if menu == "main_menu" else (f"{menu}_{name}", f"open_{name}")) if key not in taken), None)
    if called is None:
        return spec
    mine = next((item for item in items if item.get("type") == "button" and not item.get("back") and not item.get("primary")
                 and MEANS[name].fullmatch(" ".join(str(item.get("text") or "").split()).strip(" .!"))), None)
    if mine is not None:
        items = [{**item, "id": called} if item is mine else item for item in items]
    else:
        ends = [number for number, item in enumerate(items) if re.search(r"(?:^|_)(?:settings|quit|exit|controls|keys|main_menu|to_menu)$", str(item.get("id") or ""))]
        # Beside buttons with a sign one without looks forgotten.
        sign = {"icon": _SIGN[name]} if any(item.get("type") == "button" and item.get("icon") for item in items) else {}
        items.insert(ends[0] if ends else len(items), {"id": called, "type": "button", "text": _word(_TITLE[name], german), **sign})
    return {**spec, "screens": {**spec["screens"], menu: {**screen, "items": items}}}


def add(spec: dict, template: dict, only: Iterable[str] | None = None, *, anew: bool = False) -> dict:
    """The screen with its pages of information and the way to them. What is there and written by somebody stays, unless it shall be ``anew``."""
    out = spec
    for name, told in sheets(template).items():
        if only is not None and name not in only:
            continue
        there = pages_of(out, name)
        if not there or anew or name == RULES and len(there) == 1 and len(told) > 1 and _only_the_short_ones(out):
            out = put(out, name, told)
        for menu in ("main_menu", "pause"):
            out = _door(out, menu, name)
    return out


def keep_doors(spec: dict, before: dict, gone: Iterable[str] = ()) -> dict:
    """A menu that somebody wrote anew without the button to one of these pages gets it back, unless he took it away by its name."""
    for name in NAMES:
        for menu in ("main_menu", "pause"):
            was = [str(item.get("id")) for item in (before["screens"].get(menu) or {}).get("items") or [] if str(item.get("id")).endswith(f"_{name}")]
            if was and pages_of(spec, name) and not set(was) & set(gone):
                spec = _door(spec, menu, name)
    return spec


_COUNTED = {"ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
            "zehn": 10, "elf": 11, "zwölf": 12, "fünfzehn": 15, "zwanzig": 20, "dreißig": 30, "vierzig": 40, "fünfzig": 50, "hundert": 100}


def foreign(text: Any, template: dict) -> set[int]:
    """The numbers from ten on in this text that the template does not know: then the text is from an older template."""
    def numbers(words: str) -> set[int]:
        return {int(found) for found in re.findall(r"(?<![\w.,#])\d{2,4}(?![\w])", words)} | {_COUNTED[found] for found in re.findall(r"[a-zäöüß]+", words.lower()) if found in _COUNTED}
    return numbers(json.dumps(text, ensure_ascii=False)) - numbers(json.dumps(template, ensure_ascii=False)) if template else set()


def follow(spec: dict, before: dict, now: dict, template: dict | None = None) -> dict:
    """``before`` and ``now`` are the plans of the old and the new template. When the rules changed in the talk, the pages come from the new ones as a whole: sentence
    by sentence a game to 50 points went on saying "the first with 100 points" on the next sheet, because an AI had written that one shorter."""
    said = lambda one, name: [item.get("text") for page in pages_of(one, name) for item in one["screens"][page].get("items") or [] if item.get("type") == "text"]     # noqa: E731
    for name in (RULES, HOW):
        if pages_of(spec, name) and pages_of(now, name) and (said(before, name) != said(now, name) or template and foreign(said(spec, name), template) - foreign(said(now, name), template)):
            told = [{"title": now["screens"][page].get("title"), "lines": [item["text"] for item in now["screens"][page]["items"] if item.get("type") == "text"]} for page in pages_of(now, name)]
            spec = put(spec, name, told)
    return spec


def _only_the_short_ones(spec: dict) -> bool:
    """The page with the rules as the plan makes it of the owner's own line: nobody has written it yet."""
    return all(item.get("type") == "button" or re.fullmatch(r"rule_\d", str(item.get("id"))) for item in spec["screens"][RULES].get("items") or [])


# ---------------------------------------------------------------------------
# The designer AI, a finished game, and the writer of the code
# ---------------------------------------------------------------------------

TASK = """THE PAGES THAT TELL HOW IT IS PLAYED are made already, out of the plan: {pages}. Read them as somebody who has never played this game. Where they are \
long, say something twice or leave out what one must know, write them anew: beside "screens" give "info": {{"{first}": [{{"title": "...", "lines": ["...", "..."]}}, ...]}}. \
A sheet has at most {lines} short sentences of at most {letters} letters, a page at most {sheets} sheets, the first one says it all in short. Never invent a rule, never \
leave one out that decides something. DEX makes the pages, the buttons and the way back.
{text}"""


def task(spec: dict, template: dict) -> str:
    """What the designer AI is told about these pages when it goes over the first plan; "" when there is nothing to make better."""
    long = [name for name in (RULES, HOW) if len(pages_of(spec, name)) > 2]
    if not long:
        return ""
    text = "\n".join(f"{page}: {spec['screens'][page].get('title')}: " + " / ".join(str(item.get("text")) for item in spec["screens"][page]["items"] if item["type"] == "text")
                     for name in long for page in pages_of(spec, name))
    if pages_of(spec, RULES) and (more := left_out(template)):
        text += "\nNo room was left for this: " + " / ".join(more)
    return TASK.format(pages=", ".join(long), first=long[0], lines=LINES, letters=LETTERS, sheets=SHEETS - 1, text=text[:6000])


def from_ai(spec: dict, info: Any) -> dict:
    """What the designer AI wrote for them, as far as it keeps to the measure. A page gets no thinner than half of what it said before."""
    for name, told in info.items() if isinstance(info, dict) else ():
        if name not in NAMES or not pages_of(spec, name) or not isinstance(told, list):
            continue
        rows = [{"title": str(row.get("title") or ""), "lines": [str(line) for line in row.get("lines") or [] if isinstance(line, str) and line.strip()]} for row in told
                if isinstance(row, dict) and isinstance(row.get("lines"), list)]
        lines = [line for row in rows for line in row["lines"]]
        old = [item["text"] for page in pages_of(spec, name) for item in spec["screens"][page]["items"] if item["type"] == "text"]
        if not lines or len(rows) > SHEETS or any(len(row["lines"]) > LINES + 1 for row in rows) or any(len(line) > 2 * LETTERS for line in lines) \
                or len(" ".join(lines)) < 0.35 * len(" ".join(old)) or re.search(r"\b(?:hud|json|id|widget|DEX)\b", " ".join(lines)):
            continue
        if name == STORY:
            rows[-1]["lines"] = [*rows[-1]["lines"], _word(_BEGINS, spec.get("language") == "de")]
        spec = put(spec, name, rows)
    return spec


def slim(spec: dict) -> dict[str, dict]:
    """The pages for an AI that designs something else: their names and titles, for their sentences are none of its business and long."""
    return {page: {"title": spec["screens"][page].get("title"), "items": "(sentences that tell the player how it goes, and the way back; leave this page as it is)"} for page in all_of(spec)}


def speaks_of(text: str) -> bool:
    return bool(_ANY.search(str(text or "")))


def _means(fault: dict) -> list[str]:
    """Which page this fault misses: by the button the test pressed in vain, else by its words."""
    button = " ".join(str(fault.get("button") or "").split()).strip(" .!")
    if button:
        return [name for name in NAMES if MEANS[name].fullmatch(button)]
    said = str(fault.get("what") or "")
    if not re.search(r"\b(?:button|menu|page|knopf|seite)\b", said, re.I) or not re.search(
            r"\b(?:nothing|no |not |never|cannot|can't|without|missing|empty|over (?:the|its) (?:own )?(?:picture|game|table|world)|on top of|hidden|behind)\b|n't\b", said, re.I):
        return []
    return [name for name, words in ((RULES, r"\brules\b|\bregeln\b"), (HOW, r"\bhow to play\b|\binstructions\b|\banleitung\b"), (STORY, r"\bstory so far\b|\bwas bisher geschah\b")) if re.search(words, said, re.I)]


def ids(spec: dict) -> set[str]:
    """What stands on these pages and leads to them: DEX looks after all of it, and no code hears of it."""
    pages = all_of(spec)
    there = {str(item.get("id")) for page in pages for item in spec["screens"][page].get("items") or []}
    return there | {str(item.get("id")) for menu in ("main_menu", "pause") for item in (spec["screens"].get(menu) or {}).get("items") or []
                    if any(str(item.get("id")).endswith(f"_{page}") for page in pages)}


def told(before: dict, now: dict) -> list[str]:
    """What the owner hears of pages that are new."""
    new = [name for name in NAMES if pages_of(now, name) and not pages_of(before, name)]
    return [f"\"{_TITLE[name][0]}\" is a page of its own now. You open it from the start page and from the pause." for name in new]


def mend(spec: dict, faults: list[dict], template: dict, code: dict[str, str] | None = None) -> tuple[dict, dict[int, str]]:
    """A finished game whose button "Rules" shows nothing gets the page. {number of the fault: what the ``code`` still has to do, "" for nothing}; the
    numbers begin with 1."""
    out, done, has, text = spec, {}, sheets(template), "\n".join(part for name, part in (code or {}).items() if name.endswith(".rs"))
    for number, fault in enumerate(faults, 1):
        for name in _means(fault):
            here = name if name in has else next((other for other in (RULES, HOW) if name in (RULES, HOW) and other in has), None)
            if here is None:
                continue
            old = {item.get("id") for screen in out["screens"].values() for item in screen.get("items") or []}
            new = add(_renamed(out, name, here), template, [here])
            if new == out:
                continue
            gone = sorted(str(key) for key in old - {item.get("id") for screen in new["screens"].values() for item in screen.get("items") or []})
            out, gone = new, [key for key in gone if f'"{key}"' in text]
            done[number] = "" if not gone and not _ANY.search(text) else (f'DEX has the page "{here}" now, with its text, its button and its way back. Take out of the code whatever wrote that text over the picture'
                            + (f' and what answered to {", ".join(gone[:4])}' if gone else "") + f'; a key that opened it calls hud.screen("{here}").')
    return out, done


def _renamed(spec: dict, name: str, here: str) -> dict:
    """The button that means "how to play" leads to the rules, when those are what this game has."""
    if name == here:
        return spec
    out = deepcopy(spec)
    for menu in ("main_menu", "pause"):
        for item in (out["screens"].get(menu) or {}).get("items") or []:
            if item.get("type") == "button" and MEANS[name].fullmatch(str(item.get("text") or "").strip()):
                item["id"] = f"{'open' if menu == 'main_menu' else menu}_{here}"
    return out


def wish(spec: dict, words: str, template: dict) -> tuple[dict, str] | None:
    """ "I want to read the rules in the pause": the page and its buttons, and what the owner reads. None when that is not what he says, or when it is there."""
    if not speaks_of(words) or not _A_PLACE.search(words) or _CHANGES_THEM.search(words) or len(words) > 240:
        return None
    said = [name for name in sheets(template) if re.search({RULES: r"\b(?:rules|(?:spiel)?regeln|how to play|instructions|anleitung)\b", HOW: r"\b(?:how to play|rules|regeln|instructions|anleitung)\b",
                                                STORY: r"\bstory\b|\bgeschichte\b|\bwas bisher geschah\b"}[name], words, re.I)]
    new = add(spec, template, said) if said else spec
    if new == spec:
        return None
    return new, next(iter(told(spec, new)), f"\"{_TITLE[said[0]][0]}\" opens from the start page and from the pause now.")


def by_hand(spec: dict) -> str:
    """The same for a game that turns its pages itself, as short as can be: "how_to_play, _2, _3", instead of every sentence and every button."""
    return ", ".join(re.sub(rf"^(?:{'|'.join(NAMES)})(?=_\d)", "", page) for page in all_of(spec))


def for_coder(spec: dict) -> str:
    """One line for the writer: these pages are none of his work."""
    there = [name for name in NAMES if pages_of(spec, name)]
    if not there:
        return ""
    own = f'; as the story goes on, hud.text("{NOW}", "what has happened, in one sentence")' if any(
        item.get("id") == NOW for page in pages_of(spec, STORY) for item in spec["screens"][page]["items"]) else ""
    return f"- DEX has the pages {', '.join(there)} with their text: never write such text over the picture{own}"
