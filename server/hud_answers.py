"""What an AI wrote into a screen, put where the host has a place for it, and which wish of the owner it answers.

The host has ONE list of short messages and ONE of keys (hud.rs.tmpl): a second place would show the same again. But what somebody says
is no message, it is a talk with a name above it. An AI that wrote it as a second message used to lose it without a word.
Everything here works on plain hud.json data: no AI, no drawing.
"""

from __future__ import annotations

import re
from typing import Any, Callable

_TALKS = re.compile(r"(?:^|_|\b)(?:speech|speaks?|speaker|talks?|dialog(?:ue)?|says?|said|conversation|subtitles?|spricht|sprechen|sprache|gespraech|gespräch|sagt|sagen|rede|worte)(?:$|_|\b)", re.I)
# A radio carries both: a talk with somebody, and "Can't get there." that is gone after a moment. The second is a short message, no box to talk in.
_CARRIES = re.compile(r"(?:^|_|\b)(?:radio|voices?|comms?|funk|funkspruch|stimmen?)(?:$|_|\b)", re.I)
_SHORT_CALL = 60
_NAMED = re.compile(r"^([A-ZÄÖÜ][\w'’.-]*(?: [A-ZÄÖÜ][\w'’.-]*){0,2}): (\S.*)$")
_NO_NAME = {"warning", "note", "tip", "hint", "alert", "goal", "danger", "next", "new", "now", "press", "achtung", "warnung", "hinweis", "tipp", "ziel", "gefahr", "neu"}
_A_NAME = re.compile(r"[A-ZÄÖÜ][\w'’.-]+(?: [A-ZÄÖÜ][\w'’.-]+){0,2}")
WORLD = "world"
_IN_THE_WORLD = re.compile(r"\b(?:above|over|on the|in front of|near|beside|behind|around|edge|ground|world|vor|über|neben|hinter|auf dem|auf der|bildrand|rand|boden|welt)\b", re.I)


def _lines(widget: dict) -> list[dict]:
    sample = widget.get("sample")
    rows = sample.get("lines") if isinstance(sample, dict) else None
    return [row if isinstance(row, dict) else {"text": str(row)} for row in rows if isinstance(row, (dict, str))] if isinstance(rows, list) else []


def _talk(widget: dict) -> dict | None:
    """The same thing as a talk, when somebody says it: by its name, by "Fuchs: ..." or by a person's name on a line of its own."""
    rows = [str(row.get("text") or "") for row in _lines(widget)]
    named = _NAMED.match(rows[0]) if rows else None
    named = None if named and named[1].lower() in _NO_NAME else named
    heads = len(rows) > 1 and bool(_A_NAME.fullmatch(rows[0])) and str(_lines(widget)[0].get("icon") or "") in ("person", "speech", "crew", "crown", "soldier")
    called = f"{widget.get('id') or ''} {widget.get('title') or ''}"
    if not named and not heads and not _TALKS.search(called) and not (_CARRIES.search(called) and (len(rows) > 1 or len(" ".join(rows)) > _SHORT_CALL)):
        return None
    who, said = (named[1], [named[2], *rows[1:]]) if named else (rows[0], rows[1:]) if heads or len(rows) > 1 and _A_NAME.fullmatch(rows[0]) else ("", rows)
    return {"id": widget.get("id"), "type": "dialog", "anchor": "bottom", "hidden": True,
            "sample": {**({"who": who} if who else {}), **({"text": " ".join(text for text in said if text)} if any(said) else {})}}


def one_place(play: list) -> list:
    """One place for all messages, one for all keys, one for all talks. What somebody says becomes the talk; another message goes into the first."""
    out: list = []
    for widget in play:
        if not isinstance(widget, dict) or widget.get("type") not in ("message", "prompt", "dialog"):
            out.append(widget)
            continue
        if widget["type"] == "message" and (talk := _talk(widget)):
            widget = talk
        first = next((number for number, one in enumerate(out) if isinstance(one, dict) and one.get("type") == widget["type"]), None)
        if first is None:
            out.append(widget)
            continue
        there = out[first]
        if widget["type"] == "message" and (rows := _lines(widget)):       # "3, 2, 1, Go!" and "Wrong way": both stand in the one place, one after the other
            have = _lines(there)
            new = [row for row in rows if row.get("text") not in [old.get("text") for old in have]]
            out[first] = {**there, "sample": {**(there.get("sample") if isinstance(there.get("sample"), dict) else {}), "lines": [*have, *new][:3]}}
        elif widget["type"] == "prompt" and isinstance(widget.get("sample"), dict):
            keys = _keys(there) + [row for row in _keys(widget) if row[0] not in [key for key, _text in _keys(there)]]
            if len(keys) > 1:
                out[first] = {**there, "sample": {"keys": keys[:5]}}
    return out


def _keys(widget: dict) -> list[list[str]]:
    sample = widget.get("sample") if isinstance(widget.get("sample"), dict) else {}
    if isinstance(sample.get("keys"), list):
        return [[str(row[0]), str(row[1])] for row in sample["keys"] if isinstance(row, list) and len(row) == 2]
    return [[str(sample["key"]), str(sample["text"])]] if sample.get("key") and sample.get("text") else []


def lost(change: dict, spec: dict) -> list[dict]:
    """The things an AI wanted to add that are not there: [{"id", "why"}]. It is told, so that its list of what it did stays true."""
    there = {str(entry.get("id")) for widget in spec.get("play") or [] for entry in [widget, *(widget.get("items") or [])] if isinstance(entry, dict)}
    texts = {row.get("text") for widget in spec.get("play") or [] if widget.get("type") == "message" for row in _lines(widget)}
    keys = {row[0] for widget in spec.get("play") or [] if widget.get("type") == "prompt" for row in _keys(widget)}
    out = []
    for widget in change.get("add") or [] if isinstance(change.get("add"), list) else ():
        if not isinstance(widget, dict) or str(widget.get("id")) in there:
            continue
        rows = _lines(widget)
        if widget.get("type") == "message" and rows and all(row.get("text") in texts for row in rows) or widget.get("type") == "prompt" and {row[0] for row in _keys(widget)} & keys:
            continue                         # it stands in the one place for all of them
        why = {"message": "there is one place for all short messages; what somebody says is a dialog", "prompt": "there is one place for the keys: sample {\"keys\": [...]}",
               "dialog": "there is one place for talks"}.get(str(widget.get("type")), "nothing on it could be used")
        out.append({"id": str(widget.get("id")), "why": why})
    return out


def true_words(said: list[str], gone: list[dict]) -> list[str]:
    """The list of what was done without the sentences about things that are not there."""
    words = [{word for word in re.findall(r"[^\W\d_]{4,}", row["id"].lower())} - {"message", "place", "line", "text", "ship", "words"} for row in gone]
    return [text for text in said if not any(names and names <= set(re.findall(r"[^\W\d_]{4,}", text.lower())) for names in words)]


def ask_where(lines: list[str]) -> str:
    """How an AI says which thing on the screen answers which wish."""
    return ('Beside "change" say for every number above which ids answer it now: "placed": {"1": ["<id>", "<id>"], "2": "world"}. "world" is only for what stands over '
            "somebody or beside a thing in the world. Leave a number out when nothing answers it.") if lines else ""


def placed(answer: Any, lines: list[str], spec: dict) -> dict[str, list[str]]:
    """{the owner's line: the ids that answer it}, as the AI says and only as far as these ids are really there."""
    told = answer.get("placed") if isinstance(answer, dict) else None
    if not isinstance(told, dict):
        change = answer.get("change") if isinstance(answer, dict) else None
        told = change.get("placed") if isinstance(change, dict) else None
    out = {}
    for number, line in enumerate(lines, 1):
        names = told.get(str(number)) if isinstance(told, dict) else None
        names = [names] if isinstance(names, str) else names if isinstance(names, list) else []
        if names := still([str(name) for name in names], line, spec):
            out[line] = names
    return out


def keeping(change: dict, missing: Callable[[dict], set]) -> tuple[dict, list[dict]]:
    """The change of an AI without the pieces of it that take a wish of the owner off the screen: (change, [{"id", "why"}]). It may move, shorten
    and draw anew, but what the owner asked for is his. ``missing(change)``: the wishes that nothing answers after this change."""
    before, now = missing({}), missing(change)
    held: list[dict] = []
    for sort in ("remove", "set"):
        for name in [str(name) for name in change.get(sort) or []]:
            if not now - before:
                return change, held
            rest = [one for one in change[sort] if str(one) != name] if sort == "remove" else {key: row for key, row in change[sort].items() if str(key) != name}
            less = missing({**change, sort: rest})
            if saved := (now - before) - less:
                held.append({"id": name, "why": f'it stays as it was, the owner asked for it: "{sorted(saved)[0]}"'})
                change, now = {**change, sort: rest}, less
    return change, held


def told_apart(spec: dict, before: dict, picture: Callable[[str], Any]) -> dict:
    """Two numbers side by side with one and the same picture keep the names they had: a paw for the bears and a paw for the foxes says nothing."""
    had = {item.get("id"): item["name"] for widget in before.get("play") or [] for item in widget.get("items") or [] if item.get("name")}
    for widget in spec.get("play") or []:
        if widget.get("type") != "counters":
            continue
        drawn = [picture(str(item["icon"])) if item.get("icon") else None for item in widget.get("items") or []]
        for item, one in zip(widget.get("items") or [], drawn):
            if one and drawn.count(one) > 1 and not item.get("name") and item.get("id") in had:
                item["name"] = had[item["id"]]
    return spec


_FIGHTER = re.compile(r"(?:^|\b)fighters?$|^soldier$", re.I)
_FLIES = ((re.compile(r"\b(?:space ?ships?|star ?fighters?|(?:fighter|space|star|war|battle) ships?|ships?|raumschiffe?|raumjäger|sternenjäger)\b", re.I), "starship"),
          (re.compile(r"\b(?:planes?|aircraft|air ?planes?|jets?|biplanes?|flugzeuge?|jagdflugzeuge?|düsenjäger)\b", re.I), "jet"))


def machines(spec: dict, template: dict | None) -> dict:
    """A fighter is a man on the ground and a machine in the air: the owner's own words about its look say which."""
    signs = {}
    for item in ((template or {}).get("cast") or {}).get("items") or []:
        name = str(item.get("name") or "").lower()
        if re.search(r"\b(?:fighters?|jäger)\b", name):
            sign = next((sign for words, sign in _FLIES if words.search(f"{item.get('look') or ''} {name}")), "")
            if sign:
                signs[re.sub(r"s$", "", name)] = sign
    if not signs:
        return spec
    for entry in [entry for widget in [*(spec.get("play") or []), *(spec.get("screens") or {}).values()] if isinstance(widget, dict)
                  for one in [widget, *(widget.get("items") or [])] if isinstance(one, dict) for entry in (one, one.get("sample")) if isinstance(entry, dict)]:
        said = re.sub(r"s$", "", str(entry.get("title") or entry.get("name") or entry.get("text") or "").lower())
        if isinstance(entry.get("icon"), str) and _FIGHTER.search(entry["icon"]) and said in signs:
            entry["icon"] = signs[said]
    return spec


def still(names: list[str], line: str, spec: dict) -> list[str]:
    """Those of these ids that are on the screen or on a page."""
    there = {str(entry.get("id")) for widget in spec.get("play") or [] if isinstance(widget, dict) for entry in [widget, *(widget.get("items") or [])] if isinstance(entry, dict)}
    there |= {str(item.get("id")) for screen in (spec.get("screens") or {}).values() if isinstance(screen, dict) for item in screen.get("items") or [] if isinstance(item, dict)}
    return [name for name in names if name in there or name == WORLD and _IN_THE_WORLD.search(line)]


# -- what no screen can do, and what is only the work of the game's code ------------------

_GAME_DOES = re.compile(
    r"\b(?:the|your|this|their) (?:game|code|programmer)(?: itself| code)? (?:has to|have to|must|needs to|should|will|would|decides?|shows?|hides?|counts?|takes?|"
    r"does|sets?|chooses?|fills?|knows?|calls?|starts?|ends?|removes?|times?|keeps?)\b|\b(?:up to|work of|job of|done by|set by|made by|decided by|counted by|part of|belongs? (?:to|in)) "
    r"(?:the|your) (?:game|code|programmer)\b|\b(?:in|by|from) the (?:game'?s? )?(?:own )?code\b|\b(?:das spiel|der code)(?: selbst)? "
    r"(?:muss|soll|wird|zeigt|zählt|entscheidet|blendet|nimmt|macht|setzt|bestimmt)\b|\b(?:muss|soll|wird|zeigt|zählt|entscheidet|blendet|macht|setzt|bestimmt) "
    r"(?:das spiel|der code)\b|\b(?:im|vom) (?:spiel)?code\b", re.I)
_MOMENTS = (r"\b(?:seconds?|minutes?|when(?:ever)?|until|while|as soon as|once|how long|(?:go(?:es)?|takes?|taken?|put) (?:it |them |the \w+ )?away|disappears?|appears?|"
            r"come(?:s)? and go(?:es)?|fades?|counts?|counting|clicks?|clicked|press(?:es|ed)?|chang(?:es?|ing)|sekunden?|minuten?|wenn|sobald|solange|bis|wie lange|"
            r"verschwinde\w*|erschein\w*|zähl\w*|klick\w*|drück\w*|ändert)\b")
_MOMENT = re.compile(_MOMENTS, re.I)
# "How long it stays cannot be set here": a screen has no clock at all, so this is never the owner's loss. What is refused has to be the time itself:
# "the time cannot be set as a dial" and "a ring of 4 seconds cannot be drawn" are things he will not see.
_TIMES = (r"(?:(?:the|these|those|its|their|any|exact(?:ly)?|die|diese|der|genaue[nr]?|a|\d+|one|two|three|four|five|ten|zwei|drei|vier|fünf|zehn)\s+){0,3}"
          r"(?:seconds?|minutes?|time(?! of (?:day|night|year))|moment|timing|duration|sekunden?|minuten?|zeit|dauer|zeitpunkt)|how long|when (?=it|they|this|that|the |a )|wie lange|wann")
_SET = r"(?:set|decided?|chosen|choose|fix(?:ed)?|timed|controll?(?:ed)?|determined?|einstellen|eingestellt|festlegen|festgelegt|bestimm(?:en|t))"
_NO_CLOCK = re.compile(
    rf"(?:^|[,:(]\s*|\b(?:but|because|since|aber|weil|dass|that)\s+)(?:{_TIMES})(?:\s+(?:of|for|that|it|they|the|a|an|this|these|von|für|das|die|der|es|sie)\b[^.;,]{{0,50}}?)?"
    rf"\s+(?:(?:can(?:no|')t|can not)(?: be)? (?:\w+ly )?{_SET}|(?:is|are) not {_SET}|(?:kann|können|lässt|lassen)\b[^.;,]{{0,30}}\bnicht {_SET})"
    rf"|\b(?:can(?:no|')t|can not) (?:{_SET}) (?:exactly )?(?:{_TIMES})\b[^.;,]{{0,40}}"
    r"|\b(?:the )?(?:screen|display|picture|file) has no (?:clock|timer)\b"
    r"|\bnot (?:the )?(?:work|job|task|matter) (?:of|for) the (?:screen|display|picture|file)\b", re.I)
_IN_A_SHAPE = re.compile(r"\s*(?:as|like|with|in|als|wie|mit) (?!the game\b|this\b|here\b|the (?:file|screen|display)\b|it\b|das spiel\b|der code\b|diese[rmn]?\b)", re.I)
# "I cannot make the window appear only when a unit is selected, that is up to the game": what is refused is only the moment.
_NOT_THE_MOMENT = re.compile(r"\b(?:can(?:no|')t|can not) (?:(?:make|let|have)\b[^.;,]{0,40}?\b)?(?:appear|come|show up|go away|go|disappear|vanish|hide|stay|leave)(?: away)?(?: again)? "
                             r"(?:only |just |by itself |on its own |exactly )*(?:when|while|until|after|for|as soon as|by itself|on its own)\b", re.I)
_ITS_OWN_JOB = re.compile(r"\b(?:up to|work of|job of|decided by|set by|done by|part of) (?:the|your) (?:game|code)\b|\b(?:the|your) (?:game|code)(?: itself| code)? (?:has to|have to|must|needs to|decides?)\b"
                          r"|\b(?:das spiel|der code)(?: selbst)? (?:muss|entscheidet|bestimmt)\b|\b(?:muss|entscheidet|bestimmt) (?:das spiel|der code)\b", re.I)
# Any word that says no. What stands in "when units cannot get there" is the story of the game and refuses nothing.
_REFUSES = re.compile(r"\b(?:no|not|none|never|nothing|cannot|\w+n['’]t|without|missing|impossible|unable|instead|rather than|left out|too (?:big|small|many|much|long)|nicht|nichts|nie|kein\w*|ohne|"
                      r"fehl(?:t|en)|unmöglich|stattdessen|statt|anstatt)\b", re.I)
_OF_THE_STORY = re.compile(r"(?<=\w )(?:when(?:ever)?|if|until|as soon as|once|wenn|sobald|falls|bis)\s+(?:\w+\s+){1,4}?(?:can(?:no|')t|can not|(?:is|are|do|does|has|have)(?: not|n't)) (?!be |see |have )[^.;,]*"
                           r"|(?<=\w[ ,])\s?(?:wenn|sobald|falls|bis)\s+(?:\w+\s+){1,5}?(?:nicht|kein\w*)\s[^.;,]*", re.I)
_REALLY_NOT = re.compile(r"\b(?:game|code|spiel)(?: itself| engine| selbst)? (?:cannot|can'?t|can not|could not|couldn'?t|has no|have no|does not|doesn'?t|only|never|\w+ only|kann \w*\s?nicht|"
                         r"kann kein\w*|hat kein\w*|nur|\w+ nur)\b", re.I)
_OF_THE_LOOK = re.compile(r"\b(?:colou?rs?|fonts?|lettering|films?|videos?|movies?|clips?|photos?|pictures?|images?|shapes?|art|drawn|drawings?|textures?|3d|widgets?|round|"
                          r"farben?|schrift(?:art)?|bild(?:er)?|fotos?|formen?|gezeichnet)\b", re.I)


def _is_work(said: str) -> bool:
    """Is this no loss for the owner, but something that the code of the game does? What is refused decides, and not what the game shows for it:
    "the map cannot be turned, the game shows all of it while you play" is a map that does not turn. In doubt it is a loss, and the owner hears of it."""
    clock = _NO_CLOCK.search(said)
    if clock and _IN_A_SHAPE.match(said[clock.end():]):
        return False
    rest = f"{said[:clock.start()]} , {said[clock.end():]}" if clock else said
    if _REALLY_NOT.search(said) or _OF_THE_LOOK.search(rest):
        return False
    if not clock and _ITS_OWN_JOB.search(said):
        rest, clock = _NOT_THE_MOMENT.subn(" ", said)
    if _REFUSES.search(_OF_THE_STORY.sub(" ", rest)):
        return False
    if _ITS_OWN_JOB.search(said) and re.match(r"(?:that|this|it|das|dies|es) (?:is|ist)\b", said, re.I):      # the second half of "I cannot set that here; that is the work of the game"
        return True
    return bool(clock or _GAME_DOES.search(said) and _MOMENT.search(said))


def loss_or_work(cannot: list[str]) -> tuple[list[str], list[str]]:
    """(what the owner will really not see, what only the code of the game can do), out of what an AI says a screen cannot do.

    When a line comes and how long it stays is no loss: a screen has a place for it, and the game shows it and takes it away. A sentence
    that holds both is cut in two, so that the owner hears of the missing part alone."""
    loss, work = [], []
    for said in cannot:
        for part in filter(None, (one.strip() for one in re.split(r"(?<=[.!?])\s+|\s*;\s*", said))):
            halves = [one.strip() for one in re.split(r",\s+(?:and|but|und|aber)\s+", part)]
            if len({_is_work(one) for one in halves}) == 1 or min(len(one.split()) for one in halves) < 4:
                halves = [part]
            for one in halves:
                (work if _is_work(one) else loss).append(one)
    return list(dict.fromkeys(loss)), list(dict.fromkeys(work))


def new_lines(before: dict, after: dict) -> list[dict]:
    """The short messages that are new on a screen. They may stand in a place that was there before, and then no new id tells of them."""
    def rows(spec: dict) -> list[dict]:
        return [row for widget in spec.get("play") or [] if widget.get("type") == "message" for row in _lines(widget) if row.get("text")]
    had = {row["text"] for row in rows(before)}
    return [row for row in rows(after) if row["text"] not in had]


# A short message has its place on every screen, together with all the others, and one call shows it. A bar, a button or a sign has not.
_A_LINE = re.compile(r"\b(?:messages?|warnings?|alerts?|notices?|announcements?|reports?|radio|(?:short|little|one|a) (?:\w+ )?(?:lines?|texts?|sentences?)|meldung(?:en)?|nachricht(?:en)?|warnung(?:en)?|"
                     r"hinweise?|funkspr[uü]ch\w*|(?:kurze|eine) (?:\w+ )?zeile)\b", re.I)
_A_THING = re.compile(r"\b(?:bars?|meters?|dials?|gauges?|rings?|circles?|clocks?|timers?|icons?|signs?|symbols?|lights?|lamps?|arrows?|markers?|windows?|menus?|buttons?|lists?|pages?|panels?|counters?|numbers?|"
                      r"maps?|shops?|logs?|histor(?:y|ies)|graphs?|frames?|balken|anzeigen?|uhr(?:en)?|ring|kreis|zeichen|symbole?|lampen?|pfeile?|fenster|menüs?|knopf|knöpfe|listen?|zahl(?:en)?|karten?)\b", re.I)


def only_a_line(wish: str) -> bool:
    """Is this wish a short message that comes and goes, and nothing that needs a place of its own?"""
    return bool(_A_LINE.search(wish)) and not _A_THING.search(wish)
