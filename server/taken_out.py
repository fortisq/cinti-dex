"""What was taken out is gone: does the template still speak of something that DEX said is not in it?

A talk takes things out again: "three people instead of five, and without the hidden things". The list "Not in this
version" and the list of differences say so, and still an old neighbour can stand in the cast. The person reads the
short page, says yes, and gets a game with somebody in it who should not be there. So before the yes this compares

* what is out: the lines of "Not in this version", "without ..." in the list of differences, and "Emil is gone now"
  in DEX's last answers,
* with what is there: cast, features and places.

An answer about the game sounds much the same: "When Pip is out, you and Nell play on". And a line often forbids only one
way to use something: "No horses to ride" keeps the horses that graze. So one sentence never takes anything out. ``find``
lists what does not fit, ``hints`` says it to the AI, which knows what was meant, and what is left after that becomes a
question. Only what two of these places call out without any "if", and what no part of the game needs, does
``put_right`` take out by itself, and the talk says so. A number is never changed here, only named to the AI: "45 coins
instead of 30" is the price of one thing and not of all. Whom the person wants to keep stays. Nothing here reads or
writes a file.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any, Callable, Iterable

import game_template
import standards

LAST_ANSWERS = 4                # how far back "Emil is gone" counts, in answers of DEX
_NUMBER = {word: number for number, words in enumerate((
    ("one", "a single", "ein", "eine", "einen", "einem", "einer"), ("two", "zwei"), ("three", "drei"), ("four", "vier"), ("five", "fünf"), ("six", "sechs"), ("seven", "sieben"),
    ("eight", "acht"), ("nine", "neun"), ("ten", "zehn"), ("eleven", "elf"), ("twelve", "zwölf")), 1) for word in words}
_N = r"\d{1,2}|" + "|".join(sorted(_NUMBER, key=len, reverse=True))
_INSTEAD = (re.compile(rf"\b(?P<now>{_N}) (?P<what>[^\W\d]+)(?: [^\W\d]+)? (?:instead of|and not|statt|anstatt|und nicht) (?P<was>{_N})\b", re.I),
            re.compile(rf"\b(?P<now>{_N}) (?:instead of|statt|anstatt) (?P<was>{_N}) (?P<what>[^\W\d]+)", re.I))
# "20 coins" is what one thing costs, and every other thing may cost the same.
_MEASURES = re.compile(r"(?:coin|chip|point|minute|second|hour|day|met(?:er|re)|step|percent|dollar|euro|cent|time|münze|punkt|sekunde|stunde|tag|schritt|prozent|mal)(?:e?s|e?n)?", re.I)
# "It ends without a fight", but not "a day without wolves" or "the horse stands without the rider": there it only describes something.
_WITHOUT = re.compile(r"(?:^|[,;:(]\s*|\b(?:and|but|und|aber)\s+)(?:without|ohne)\b ([^.;:!?]+)", re.I)
# "Benches: Not in this version." The thing itself stands in what they asked for.
_ALL_OUT = re.compile(r"(?:it|they)? ?(?:comes?|is|are)? ?(?:after this first chapter|not in this version(?: yet)?|did not find a place in this version)\s*(?:\.|$)", re.I)
# "No fox in this version" is no fox at all.
_FOR_NOW = re.compile(r"\b(?:yet|for now|so far|here|noch|vorerst|(?:in|for) (?:this|the first) (?:first )?(?:version|chapter|game)|in (?:dieser|der) (?:ersten )?version|in (?:diesem|dem) (?:ersten )?(?:kapitel|spiel))\b", re.I)
# Behind these words stands whose something is: "no best friend of Mara's". It is still what it is.
_WHOSE = re.compile(r"\b(?:of|von|vom)\b", re.I)
# Behind these stands where, for what or which one: "no horses to ride", "no wolves in the village", "no animals that die".
_WHERE = re.compile(r"\b(?:on|from|to|in|into|inside|for|with|at|by|between|under|behind|against|away|as|that|which|who|whom|when|while|during|after|before|"
                    r"auf|aus|zu|zum|zur|im|für|mit|am|an|bei|zwischen|unter|hinter|gegen|als|während|nach|vor|(?<=, )(?:der|die|das|den|dem))\b", re.I)
_LITTLE = frozenset("yet now all both noch jetzt mehr alle beide der die das den dem des ein eine einen einem einer her his their my your sein ihr mein dein".split())
_PLAYER = re.compile(r"^(?:you|your|du|dein\w*)\b", re.I)

# How DEX says in the talk that somebody is out. What hangs on an "if", what only could be, and a question say nothing.
_CLAUSE = re.compile(r"(?<=[.!?;:])\s+|,? \b(?:but|because|while|whereas|aber|weil|sondern|während)\b |, (?:so|also|damit)\b (?!(?:is|are|ist|sind)\b)", re.I)
_IF = re.compile(r"\b(?:if|when|whenever|once|until|unless|as soon as|as long as|before|after|wenn|falls|sobald|solange|bis|bevor|nachdem|sooft|jedes ?mal)\b", re.I)
_MAYBE = re.compile(r"\b(?:can|could|would|may|might|should|shall|must|want|wants|like|kann|könnte|würde|soll|sollte|möchte|darf|will(?= \w+ (?:raus|heraus)))\b|\b(?:i|we)'d\b", re.I)
_NOT = re.compile(r"\b(?:not|never|nicht|nie|kein\w*)\b|n't\b", re.I)
_BY_NOW = r"(?:now|also|already|both|all|just|therefore|therefor|jetzt|nun|auch|schon|beide|alle|ganz|damit|also)"
_PLAN = r"(?:game|story|version|plan|template|cast|list|trailer|chapter|spiel|geschichte|plan|liste|besetzung|kapitel|village|town|world|city|dorf|stadt|welt)"
_FROM_IT = rf"(?:(?:out )?of|from|in|aus|im|in) (?:it|the|this|your|our|der|dem|diesem|dieser|deinem|deiner)?(?: (?:first|ersten))? ?{_PLAN}\b"
# Behind it the sentence is over, or goes on with something else: "out", but not "out of breath" or "out with it".
_OVER = rf"(?=\s*(?:[.,;:!)]|$)|\s+(?:{_FROM_IT}|{_BY_NOW}\b|and\b|so\b|und\b|again\b|completely\b|entirely\b|too\b|as well\b|for now\b|this time\b|wieder\b))"
_I = rf"\b(?:i|we)(?:'ve| have|'ll| will)?(?: {_BY_NOW})* "
_WE_DID = (                         # {{who}} stands in the group; DEX itself took them out
    re.compile(rf"{_I}(?:took|taken|take|left|leave) (?P<who>[^.!?]{{1,90}}?) out\b{_OVER}", re.I), re.compile(rf"{_I}(?:took|taken|take|left|leave) out (?P<starts>[^.!?]{{1,90}})", re.I),
    re.compile(rf"{_I}(?:removed?|deleted?|dropped|drop|cut) (?P<starts>[^.!?]{{1,90}})", re.I),
    re.compile(rf"\bich (?:habe|hab) (?P<who>[^.!?]{{1,90}}?) (?:(?:ganz|wieder|jetzt) )*(?:raus|heraus)?(?:genommen|geworfen|gestrichen|entfernt|gelöscht)\b{_OVER}", re.I),
    re.compile(rf"\bich (?:nehme|lasse|streiche|werfe) (?P<who>[^.!?]{{1,90}}?) (?:(?:ganz|wieder|jetzt) )*(?:raus|heraus|weg)\b{_OVER}", re.I))
_THEY_ARE = (                       # and here right before the match
    re.compile(rf"(?: (?:has|have|is|are|was|were)|'s|'ve)(?: been)?(?: {_BY_NOW})*(?: been)? (?:taken out|removed|deleted)\b{_OVER}", re.I),
    re.compile(rf"(?: (?:is|are|has|have)|'s) (?:{_BY_NOW} )*(?:gone|out)(?: {_BY_NOW})* {_FROM_IT}", re.I),
    re.compile(rf"(?: (?:is|are|has|have)|'s) (?:now (?:{_BY_NOW} )*(?:gone|out)|(?:{_BY_NOW} )*(?:gone|out) now)\b{_OVER}", re.I),
    re.compile(rf"(?: (?:is|are)|'s) (?:no longer|not) (?:in it|{_FROM_IT}|part of it)(?: any ?more)?", re.I), re.compile(rf" (?:isn't|aren't) (?:in it|{_FROM_IT}|part of it)(?: any ?more)?", re.I),
    re.compile(r" (?:no longer (?:appears?|exists?)|(?:does not|doesn't|do not|don't) (?:appear|exist) any ?more)\b", re.I),
    re.compile(rf" habe? ich (?:{_BY_NOW} )*(?:raus|heraus)?(?:genommen|geworfen|gestrichen|entfernt|gelöscht)\b{_OVER}", re.I),
    re.compile(rf" (?:ist|sind) (?:(?:jetzt|nun|ganz) )+(?:raus|heraus|weg|draußen|gestrichen|nicht mehr da)\b{_OVER}", re.I),
    re.compile(rf" (?:ist|sind) (?:{_BY_NOW} )*(?:{_FROM_IT} (?:raus|heraus|weg|gestrichen|verschwunden)|nicht mehr (?:dabei|drin|{_FROM_IT}))", re.I),
    re.compile(r" (?:gibt es (?:jetzt |nun )?nicht mehr|komm(?:t|en) (?:jetzt |nun )?nicht mehr vor|fäll(?:t|en) (?:jetzt |nun )?weg|fallen (?:jetzt |nun )?weg)\b", re.I))
_NO_MORE = (re.compile(rf"\bthere(?:'s| is| are) no (?P<who>[^.!?,]{{1,40}}?) any ?more\b", re.I), re.compile(rf"(?:^|[,;:]\s*)no more (?P<who>[^.!?,]{{1,40}}?){_OVER}", re.I),
            re.compile(rf"\b(?:jetzt|nun|damit) (?:ist|sind) (?P<who>[^.!?,]{{1,60}}?) (?:ganz )?(?:raus|heraus|weg|draußen)\b{_OVER}", re.I))
# "Emil is out": it can be so, and it can be a sentence of the story. It counts only beside a line that leaves him out.
_IS_GONE = re.compile(rf"(?: (?:is|are|has|have|ist|sind)|'s)(?: {_BY_NOW})* (?:gone|out|weg|raus|draußen|gestrichen)\b{_OVER}", re.I)
_AND_SO = re.compile(r"\b(?:and|und) (?:so (?:is|are)|ebenso|genauso|auch) (.+)", re.I)
_HE = re.compile(r"(?:^|\b(?:and|so|then|now|also|und|dann|jetzt)\s+|[,:]\s*)(?:he|she|it|they|er|sie|es)$|^(?:him|her|them|ihn|sie|es)$", re.I)
_BEGINS = re.compile(r"(?:^|[,;:]|\b(?:and|so|then|now|also|yes|right|done|sure|good|und|dann|jetzt|gut|ja|stimmt|richtig|erledigt))\s*$", re.I)     # what may stand before the name

# Where the game itself stands. Somebody who does something here is needed, and nobody takes him out without asking.
_HEART = re.compile(r"^(?:idea|play\.(?:loop|win|lose)|world\.maps\.objective|features)\b")
_READ = ("idea", "play", "world", "cast", "features", "screen", "sound", "trailer", "kind")
_NO_TEXT = frozenset("name role id press asset count must hex by".split())


def _bare(text: str) -> str:
    """"The traces of Mara" and "traces of Mara" are the same."""
    return re.sub(r"^(?:the|a|an|your|der|die|das|dein\w*) ", "", text.strip(), flags=re.I)


def _words(text: str) -> list[str]:
    return [word for word in game_template.key_words(text) if word not in _LITTLE]


def _number(text: str) -> int:
    return int(text) if text.isdigit() else _NUMBER.get(text.lower(), 0)


def _things(text: str) -> list[dict]:
    """What a text such as "no neighbour and no best friend of Mara's yet" names: [{words, head, only}]. ``head`` says what it
    is, and ``only`` holds the words behind "to", "in" or "who": then not the thing is out, but one use of it. None: all of it."""
    out = []
    for part in re.split(r"(?i),(?! (?:der|die|das|den|dem) )|\bor\b|\band\b|\boder\b|\bund\b|\bno\b|\bnor\b|\bkein\w*\b|\bwithout\b|\bohne\b", _FOR_NOW.sub(" ", text)):
        use = _WHERE.search(part)
        head = _words(_WHOSE.split(part[:use.start()] if use else part, maxsplit=1)[0])
        if head and not re.search(r"\b(?:other|another|second|real|true|new|more|andere\w*|zweite\w*|echte\w*|neue\w*|mehr)\b", part, re.I):
            out.append({"words": _words(part), "head": head, "only": _words(part[use.start():]) if use else None})
    return out


def out_of_it(template: dict, smaller: Iterable[dict]) -> list[dict]:
    """Every thing the two lists call out: [{words, head, only, line, where}]."""
    rows = []
    for line, words in game_template.left_out(template):
        # left_out knows what a "no" excludes; the line itself says which of the words is the thing.
        rows += [{**thing, "line": line, "where": "limits"} for thing in _things(re.split(r"[.;:!?](?=\s|$)", line)[0]) if set(thing["head"]) <= set(words)]
        rows += [{**thing, "line": line, "where": "limits"} for sentence in re.split(r"(?<=[.;!?])\s+", line)[1:] for thing in _things(sentence)
                 if game_template.says_no(sentence) and set(thing["head"]) <= set(words)]
    for row in smaller:
        line = f"{row['asked']}: {row['now']}"
        for match in _WITHOUT.finditer(row["now"]):
            rows += [{**thing, "line": line, "where": "smaller"} for thing in _things(match[1])]
        if _ALL_OUT.match(row["now"]):
            rows += [{**thing, "line": line, "where": "smaller"} for thing in _things(row["asked"])]
    return rows


def _what_it_is(item: dict) -> list[set[str]]:
    """How somebody of the cast is described: the name, the role, and how the text about them begins."""
    about = re.split(r"[.:;!?](?=\s|$)|\b(?:without|no|not|ohne|kein\w*|nicht)\b", str(item.get("about") or ""), maxsplit=1, flags=re.I)[0]
    begins = _WHOSE.split(_WHERE.split(re.split(r",", about, maxsplit=1)[0], maxsplit=1)[0], maxsplit=1)[0]
    return [set(_words(_bare(item.get("name") or ""))), set(_words(str(item.get("role") or "").replace("-", " "))), set(_words(begins)), set(_words(about))]


def _is_it(thing: dict, item: dict) -> bool:
    """Whether an excluded thing is this one of the cast, and not only something with a word in common."""
    head, words, (name, role, begins, about) = set(thing["head"]), set(thing["words"]), _what_it_is(item)
    # "No horses to ride" is about a horse one can ride. "No hidden things of Mara's away from the path" is about these six, away from the path.
    if thing["only"] is not None and not (thing["only"] and set(thing["only"]) <= about):
        return False
    if name == head or role == head or len(head) > 1 and (head <= role | begins or head <= name):
        return True
    shared = words & about
    return thing["head"][-1] in begins and len(shared) >= 3 and len(shared) * 4 >= len(words) * 3


def only_a_use(template: dict, line: str, name: str) -> bool:
    """Whether a line of "Not in this version" forbids only one way to use somebody of the cast: "No police cars that chase you"."""
    item = next((item for item in template["cast"]["items"] if item["name"] == name), None)
    about = [thing for thing in out_of_it(template, []) if thing["line"] == line and set(thing["head"]) & set(_words(name))]
    return bool(item and about) and all(thing["only"] is not None and not _is_it(thing, item) for thing in about)


def names_in(text: str, names: Iterable[str]) -> list[str]:
    return [name for name in names if re.search(rf"\b{re.escape(_bare(name))}\b", text, re.I)]


def lately(messages: Iterable[dict]) -> list[tuple[str, str]]:
    """(who, text) of the end of the talk: DEX's last answers and what the person wrote between them."""
    rows, answers = [], 0
    for message in reversed(list(messages)):
        if message.get("topic") or not message.get("text"):
            continue                        # the app's own words and lists: they are read where they come from
        rows.append((message["role"], message["text"]))
        answers += message["role"] == "assistant"
        if answers == LAST_ANSWERS:
            break
    return rows[::-1]


def spoken(names: Iterable[str], talk: Iterable[tuple[str, str]]) -> tuple[list[str], list[str], list[str]]:
    """(whom DEX says it took out, whom it only calls "gone" or "out", whom somebody spoke of as there). The last word counts."""
    names = list(names)
    sure: list[str] = []
    maybe: list[str] = []
    there: list[str] = []
    unwanted: list[str] = []                # "take Emil out", and then a bare "Emil's gone" is no sentence of the story
    for who, answer in talk:
        answer = answer.replace("\u2019", "'")
        if who != "assistant":              # "put Emil back", but not "I do not want Emil"
            unwanted = _unwanted(answer, names)
            back = [name for name in names_in(answer, names) if name not in unwanted]
            sure, maybe, there = [name for name in sure if name not in back], [name for name in maybe if name not in back], [*there, *back]
            continue
        out, perhaps = _called_out(answer, names)
        out, perhaps = [*out, *(name for name in perhaps if name in unwanted)], [name for name in perhaps if name not in unwanted]
        named = [name for name in names_in(answer, names) if name not in out and name not in perhaps]
        sure, maybe = [name for name in sure if name not in named] + out, [name for name in maybe if name not in named and name not in out] + perhaps
        there = [name for name in there if name not in out and name not in perhaps] + named
    return list(dict.fromkeys(sure)), list(dict.fromkeys(name for name in maybe if name not in sure)), list(dict.fromkeys(there))


def _called_out(answer: str, names: list[str]) -> tuple[list[str], list[str]]:
    """The same for one answer of DEX: (surely, perhaps)."""
    sure, maybe, before = [], [], ""        # ``before``: whom a "he" speaks of
    for sentence in re.split(r"(?<=[.!?])\s+", answer):
        told = not sentence.endswith("?") and not _IF.search(sentence)
        for clause in _CLAUSE.split(sentence):
            if told and not _MAYBE.search(clause):
                out, perhaps = _out_in(clause, before, names)
                sure, maybe = sure + out, maybe + perhaps
            before = clause
    return sure, maybe


def _out_in(clause: str, before: str, names: list[str]) -> tuple[list[str], list[str]]:
    def subject(found: re.Match) -> list[str]:
        """Whom the words right before "is gone" name. "Helena thinks Emil is gone" says nothing about Emil."""
        text = clause[:found.start()]
        who, rest = _list_at_the_end(text, names)
        if who:
            return who if _BEGINS.search(rest) else []
        return _only(names_in(before, names)) if _HE.search(text.strip()) else []

    def goes_on(found: re.Match) -> list[str]:
        also = _AND_SO.search(clause, found.end())
        return names_in(also[1], names) if also else []

    if not _NOT.search(clause):
        for pattern in _WE_DID:
            if found := pattern.search(clause):
                parts = found.groupdict()
                text = re.sub(rf"^(?:{_BY_NOW}|poor|old) ", "", (parts.get("who") or parts.get("starts")).strip(), flags=re.I)
                if _HE.search(text):
                    return _only(names_in(before, names)), []
                who, rest = _list_at_the_start(text, names)
                # "I removed Ida from the village", but not "I removed the key that Emil carries".
                fits = not rest.strip() if "who" in parts else not re.match(r"\s*\w", rest) or re.match(rf"\s+(?:{_FROM_IT}|{_BY_NOW}\b|and\b|so\b|und\b)", rest, re.I)
                if fits and (_proper(who[0]) if who and "gestrichen" in found[0].lower() else who):       # "Ich habe das Haus gestrichen": it is blue now
                    return [*who, *goes_on(found)], []
                return [], who if fits else []
    for pattern in (*_THEY_ARE, *_NO_MORE):
        if found := pattern.search(clause):
            if "who" in pattern.groupindex:
                who, rest = _list_at_the_start(found["who"].strip(), names)
                who = [] if rest.strip() else who
            else:
                who = subject(found)
            return [*who, *goes_on(found)] if who else [], []
    if found := _IS_GONE.search(clause):
        who = subject(found)
        return [], [*who, *goes_on(found)] if who else []
    return [], []


def _places(text: str, names: list[str]) -> list[tuple[int, int, str]]:
    return sorted((match.start(), match.end(), name) for name in names for match in re.finditer(rf"\b(?:(?:the|a|an|der|die|das|den|dem) )?{re.escape(_bare(name))}\b", text, re.I))


def _list_at_the_end(text: str, names: list[str]) -> tuple[list[str], str]:
    """(the names a text ends with, what stands before them): "Emil and Ida" of "yes, Emil and Ida"."""
    text = re.sub(r"[\s,]+$", "", text)
    out, end = [], len(text)
    for start, stop, name in reversed(_places(text, names)):
        if stop > end or text[stop:end] and not re.fullmatch(r"\s*(?:,|and\b|und\b|, and\b)\s*", text[stop:end]):
            break
        out.append(name)
        end = start
    return out[::-1], text[:end]


def _list_at_the_start(text: str, names: list[str]) -> tuple[list[str], str]:
    """(the names a text begins with, what stands behind them)."""
    out, begin = [], 0
    for start, stop, name in _places(text, names):
        if start < begin or text[begin:start] and not (out and re.fullmatch(r"\s*(?:,|and\b|und\b|, and\b)\s*", text[begin:start])):
            break
        out.append(name)
        begin = stop
    return out, text[begin:]


def _only(names: list[str]) -> list[str]:
    return names if len(names) == 1 else []


_WANTS_OUT = re.compile(r"\b(?:out|away|gone|remove|delete|drop|kill|weg|raus|streich\w*|entfern\w*|lösch\w*)\b", re.I)


def _unwanted(text: str, names: Iterable[str]) -> list[str]:
    """Whom somebody wants out: "take Emil out", "I do not want Emil", but not "no, put Emil back"."""
    names, text = names_in(text, names), text.replace("\u2019", "'")
    left = names_in(standards.NOT.sub(" ", text), names)
    return names if _WANTS_OUT.search(text) else [name for name in names if name not in left]


def still_kept(kept: Iterable[str], gone: Iterable[str], text: str) -> list[str]:
    """Whom they want in the game after they wrote ``text``: "take Emil out" lets him go, "put Emil back" keeps him from now on."""
    kept, gone = list(kept), list(gone)
    unwanted = _unwanted(text, [*kept, *gone])
    return list(dict.fromkeys(name for name in [*kept, *names_in(text, gone)] if name not in unwanted))


# ---------------------------------------------------------------------------
# The sentences of the template
# ---------------------------------------------------------------------------

def _texts(part: Any, path: str = "") -> Iterable[tuple[str, str]]:
    """(where, text) of every sentence people and AIs read."""
    if isinstance(part, dict):
        for key, value in part.items():
            if key not in _NO_TEXT:
                yield from _texts(value, f"{path}.{key}" if path else key)
    elif isinstance(part, list):
        for value in part:
            yield from _texts(value, path)
    elif isinstance(part, str) and part:
        yield path, part


def _change(part: Any, change: Callable[[str, str], str], path: str = "") -> Any:
    """The same part with every text changed; a line of a list that ends up empty goes."""
    if isinstance(part, dict):
        return {key: value if key in _NO_TEXT else _change(value, change, f"{path}.{key}" if path else key) for key, value in part.items()}
    if isinstance(part, list):
        lines = [_change(value, change, path) for value in part]
        return [line for line, old in zip(lines, part) if line != "" or old == ""]
    return change(path, part) if isinstance(part, str) and part else part


def _read(t: dict) -> dict:
    return {key: t[key] for key in _READ if t.get(key)}


def _in_a_row(names: list[str]) -> re.Pattern:
    one = "(?:" + "|".join(sorted((re.escape(name) for name in names), key=len, reverse=True)) + ")"
    return re.compile(rf"\b{one}(?:, {one})*,? (?:and|or|und|oder) {one}\b|\b{one}(?:, {one})+\b")


def _without_name(text: str, name: str, all_names: list[str]) -> str:
    """"Helena, Emil and Jonas" without Emil. A sentence that is about him stays: ``put_right`` decides about that."""
    def fewer(match: re.Match) -> str:
        there = re.split(r", (?:and |or |und |oder )?| (?:and|or|und|oder) ", match[0])
        left = [one for one in there if one != name]
        word = next(iter(re.findall(r"\b(?:and|or|und|oder)\b", match[0])), "and")
        return match[0] if not left or len(left) == len(there) else left[0] if len(left) == 1 else f"{', '.join(left[:-1])} {word} {left[-1]}"

    return _in_a_row(all_names).sub(fewer, text) if len(all_names) > 1 else text


def _sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ\"])", text)


# ---------------------------------------------------------------------------
# What does not fit
# ---------------------------------------------------------------------------

def _needed(t: dict, name: str, names: list[str], *, feature: bool = False) -> bool:
    """Whether the game itself speaks of it, in more than a list of names."""
    said = re.compile(rf"\b{re.escape(_bare(name))}\b", re.I)
    for path, text in _texts(_read(t)):
        if _HEART.match(path) and not (feature and path.startswith("features")) and said.search(_without_name(text, name, names)):
            return True
    return False


def find(template: dict, smaller: Iterable[dict] = (), talk: Iterable[tuple[str, str]] = (), kept: Iterable[str] = ()) -> list[dict]:
    """What is still there although it is out: [{part, name, line, where, plain}], ``line`` being the words that call it out.

    ``talk`` is the end of the talk, see ``lately``, and ``kept`` whom the person wants in the game: nobody asks about them
    again. ``plain`` is only what two places call out, what the game does not need and nobody spoke of just now.
    """
    t, smaller, talk, kept = game_template.apply_patch(template, {}), list(smaller), list(talk), set(kept)
    out, things, names = [], out_of_it(t, smaller), [item["name"] for item in t["cast"]["items"]]
    just_now = set(_words(standards.NOT.sub(" ", next((text for who, text in reversed(talk) if who != "assistant"), "").replace("\u2019", "'"))))
    parts = (("cast", t["cast"]["items"]), ("features", t["features"]["items"]), ("world", t["world"]["maps"]))
    for part, items in parts:
        sure, maybe, there = spoken([item["name"] for item in items], talk)
        for item in items:
            name = item["name"]
            if name in kept or part == "cast" and (_PLAYER.match(name) or re.search(r"\b(?:player|hero)\b", str(item.get("role") or "").replace("-", " ")) or _PLAYER.match(str(item.get("about") or ""))):
                continue                    # nobody takes out whom one plays
            calls = [thing for thing in things if (_is_it(thing, item) if part == "cast" else thing["only"] is None and set(thing["head"]) == set(_words(_bare(name))))]
            # "No hidden things of Mara's away from the path" is this one, so "without the hidden things" speaks of it too.
            heads = [set(call["head"]) for call in calls]
            calls += [thing for thing in things if thing not in calls and thing["only"] is None and set(thing["head"]) in heads]
            if name in sure or name in maybe and calls:
                calls.append({"where": "answers", "line": next(text for who, text in reversed(talk) if who == "assistant" and names_in(text, [name])), "head": []})
            if not calls:
                continue
            back = any(call["head"] and set(call["head"]) <= just_now for call in calls)
            plain = len({call["where"] for call in calls}) > 1 and name not in there and (name in sure or not back) and not _needed(t, name, names, feature=part == "features")
            out.append({"part": part, "name": name, "line": calls[0]["line"], "where": calls[0]["where"], "plain": plain})
    return out


def _numbers(t: dict, smaller: Iterable[dict]) -> list[dict]:
    """"Three people instead of five" in the two lists: [{now, was, what}]. What one thing costs or how long it takes is no such number."""
    rows = {}
    for text in [*t["limits"]["items"], *(row["now"] for row in smaller)]:
        for pattern in _INSTEAD:
            for match in pattern.finditer(text):
                now, was, what = _number(match["now"]), _number(match["was"]), match["what"].lower()
                if now and was and now != was and len(what) > 2 and not _MEASURES.fullmatch(what):
                    rows[what] = {"now": now, "was": was, "what": what}
    return list(rows.values())


def _old_number(row: dict) -> re.Pattern:
    """"five people", and "all five" when no other thing follows: "all five wait", but not "all five bushes"."""
    was = "|".join([str(row["was"]), *(word for word, value in _NUMBER.items() if value == row["was"])])
    noun = re.escape(row["what"].rstrip("s"))
    more = rf"|(?<=\ball )(?:{was})\b(?!\s+(?:[^\W\d]+\s+)?[^\W\d]+s\b)|(?<=\balle )(?:{was})\b(?=\s+[a-zäöü])" if row["was"] > 2 else ""
    return re.compile(rf"\b(?:{was})\b(?=\s{noun}\w{{0,2}}\b){more}", re.I)


_LATER = re.compile(r"\b(?:later|waits?|next version|not in|left out|später|wartet|nächste\w* Version|nicht dabei)\b", re.I)


def _where_else(t: dict, name: str, part: str) -> str:
    return ", ".join(dict.fromkeys(path for path, text in _texts(_read(t)) if names_in(text, [name]) and not path.startswith(part)))


def hints(template: dict, smaller: Iterable[dict] = (), talk: Iterable[tuple[str, str]] = (), kept: Iterable[str] = (), agreed: Iterable[str] = ()) -> list[str]:
    """What does not fit, one sentence each, for the AI that reads the template a last time. ``agreed``: whom the person let go."""
    t, smaller, talk, kept = game_template.apply_patch(template, {}), list(smaller), list(talk), list(kept)
    out, words = [], {"cast": "the cast", "features": "the features", "world": "the maps"}
    for row in find(t, smaller, talk, kept):
        also = _where_else(t, row["name"], row["part"])
        out.append(f'"{row["name"]}" is still in {words[row["part"]]}, but this sounds as if it is out: "{row["line"][:300]}" If it is out, take it out with "remove": true' +
                   (f", also out of {also}" if also else "") + '. If it is in, leave it, and send the line in "limits" or "smaller" right that says something else.')
    there = {item["name"] for section, key in _PARTS.values() for item in t[section][key]}
    for name in dict.fromkeys([*agreed, *spoken(_old_names(t), talk)[0]]):
        if name not in there and name not in kept and (places := _where_else(t, name, "-")):
            out.append(f'"{name}" is out of the game, but these still name it: {places}. Write them new without it.')
    for name in kept:
        if name in there and any(row["name"] == name for row in find(t, smaller)):
            out.append(f'The person wants to keep "{name}". Send the line in "limits" or "smaller" right that says it is out.')
    for number in _numbers(t, smaller):
        old = _old_number(number)
        lines = [text for path, text in _texts(_read(t)) if old.search(text) and not any(pattern.search(text) for pattern in _INSTEAD)]
        if number["now"] == 1 and number["was"] == 2:
            noun = re.escape(number["what"].rstrip("s"))
            lines += [text for _path, text in _texts(_read(t)) if re.search(rf"\b(?:both|second|other|beide|zweite\w*|andere\w*) {noun}", text, re.I)]
        out += [f'It is {number["now"]} {number["what"]} now and no longer {number["was"]}. Does this still fit, or does it speak of something else? "{line[:300]}"' for line in dict.fromkeys(lines)]
    return out[:12]


def _old_names(t: dict) -> list[str]:
    """Names in the texts of people who are not in the cast any more: "Emil" in the trailer."""
    there = " ".join(item["name"] for item in t["cast"]["items"])
    texts = " ".join(text for _path, text in _texts(_read(t)))
    found = set(re.findall(r"(?<=[a-zäöüß,] )[A-ZÄÖÜ][a-zäöüß]{2,}\b", texts))
    return sorted(name for name in found if name not in there and not re.search(rf"\b{name.lower()}\b", texts))


# ---------------------------------------------------------------------------
# Putting it right
# ---------------------------------------------------------------------------

_PARTS = {"cast": ("cast", "items"), "features": ("features", "items"), "world": ("world", "maps")}


def put_right(template: dict, smaller: Iterable[dict] = (), talk: Iterable[tuple[str, str]] = (), kept: Iterable[str] = ()) -> tuple[dict, list[str]]:
    """Take the plain cases out: (the template, the names that went). Nothing goes that would leave a hole."""
    t, went = game_template.apply_patch(template, {}), []
    for row in find(t, smaller, talk, kept):
        if row["plain"] and _holes(less := without(t, [row["name"]])) <= _holes(t):
            t, went = less, [*went, row["name"]]
    return t, went


def without(template: dict, gone: Iterable[str]) -> dict:
    """The template without these: their own entries, their place in every list of names, and what is said about a real name.
    A step of the game that needs them stays as it is: only the AI can write that anew."""
    t = game_template.apply_patch(template, {})
    names = [item["name"] for item in t["cast"]["items"]]
    for name in (name for name in gone if any(item["name"] == name for section, key in _PARTS.values() for item in t[section][key])):
        less = copy.deepcopy(t)
        for section, key in _PARTS.values():
            less[section][key] = [item for item in less[section][key] if item["name"] != name]
        less = {**less, **_change(_read(less), lambda path, text: _forget(text, name, names, path))}      # noqa: B023 - used at once
        less["choices"] = {"items": [{**item, "answer": item["answer"] if item["by"] == "you" or _LATER.search(item["question"]) else _without_name(item["answer"], name, names)}
                                     for item in less["choices"]["items"]
                                     if item["by"] == "you" or _LATER.search(item["question"]) or not _proper(name) or not names_in(item["question"], [name])]}
        t = game_template.apply_patch(t, {key: value for key, value in less.items() if value != t.get(key) and key not in ("schema", "updated_at")})
    return t


def said_about(template: dict, names: Iterable[str]) -> list[str]:
    """Everything the template says about these, to be put back when the person wants them after all."""
    t, names = game_template.apply_patch(template, {}), list(names)
    items = [f"{part}: {json.dumps({key: value for key, value in item.items() if value}, ensure_ascii=False)}" for part, (section, key) in _PARTS.items() for item in t[section][key] if item["name"] in names]
    return [*items, *(f"{path}: {text}" for path, text in _texts(_read(t)) if names_in(text, names) and not path.startswith("cast"))][:20]


def _proper(name: str) -> bool:
    """Emil and Ida, but not "Supply truck": only a sentence with a real name in it is surely about them."""
    return bool(re.fullmatch(r"[A-ZÄÖÜ][^\W\d_]{2,}", name))


def _forget(text: str, name: str, names: list[str], path: str) -> str:
    """A text without somebody who is gone. A line of the screen or the trailer about them goes, elsewhere only the sentence."""
    text = _without_name(text, name, names)
    if not names_in(text, [name]) or _HEART.match(path):
        return text
    if re.match(r"trailer\.moments|screen\.|sound\.effects|play\.beats|world\.life", path):
        return "" if _proper(name) or not path.startswith("play") else text
    if not _proper(name):
        return text
    left = [sentence for sentence in _sentences(text) if not names_in(sentence, [name])]
    return " ".join(left) if left else text


def _holes(t: dict) -> int:
    return len(game_template.missing(t, None, pictures_wanted=False))
