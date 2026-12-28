"""The recipe for each kind of game: what a card game, a farm or a story has to settle, and what it never has.

The kinds stand in ``game_systems.json`` and nowhere else. This module reads them and answers for everybody who
used to guess: the talk (``for_talk``, ``subjects``, ``decided``), the check before the yes (``missing``,
``with_defaults``), the plan of a build (``plan_part``, ``cover``), the screen (``screens``) and the judge
(``judge_part``). What only one kind needs, such as rules, chapters or prices, stands in the part "kind" of a
template, which is not there in any other game.

A template from before this has no such part. It is still seen for what it is (``standards.kind_of``), and
nothing new is asked of it. No AI, no files besides the list, no state.
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Any, Iterable

LIST = Path(__file__).with_name("game_systems.json")
PARTS = ("rules", "levels", "story", "ending", "prices", "difficulty")
RULE_PARTS = ("start", "turn", "moves", "end", "draw")


@functools.lru_cache(maxsize=1)
def book() -> dict:
    return json.loads(LIST.read_text(encoding="utf-8"))


def kinds() -> list[dict]:
    return book()["kinds"]


def get(name: str) -> dict:
    return next(kind for kind in kinds() if kind["id"] == name)


def clean(value: Any) -> str | None:
    """A kind by its id or its name, "" for none, and None for a word nobody knows."""
    if not isinstance(value, str):
        return None
    word = " ".join(re.findall(r"[a-z]+", value.lower()))
    if not word:
        return ""
    return next((kind["id"] for kind in kinds() if word in (kind["id"].replace("_", " "), kind["name"].lower(), kind["called"].split(" ", 1)[1])), None)


def part(template: dict) -> dict:
    """The part of a template that only its kind of game has, {} when there is none."""
    found = (template or {}).get("kind")
    return found if isinstance(found, dict) else {}


def told(template: dict) -> dict | None:
    """The kind a template says it is. None: it is from before that, or nobody has said it yet."""
    name = part(template).get("id")
    return get(name) if name else None


def of(template: dict) -> dict:
    """The kind of any template: what it says, or else what it looks like."""
    import standards                    # it reads templates, and templates are checked with this module

    return get(standards.kind_of(template))


def other(template: dict) -> dict | None:
    """The second kind of a mixed idea: its wishes stay, its questions are not asked."""
    name = part(template).get("also")
    return get(name) if name and name != part(template).get("id") else None


# What only looks like a kind: a comparison, a place or a mood. "Chess-like", "Russian roulette", "a fairy tale world".
_ONLY_LIKE_IT = re.compile(r"\b(?:chess|poker|casino)[- ]like\b|\blike (?:living |giant |real )?chess (?:pieces|figures|men)\b|\brussian roulette\b|\bhouse of cards\b|\bwild ?cards?\b|"
                           r"\bfairy ?tales? (?=(?:rpg|role|adventure|world|land|forest|kingdom|castle|village|figure|character|hero|platform|jump|shooter|battle)\w*)|"
                           r"\b(?:abandoned|haunted|empty|ruined|deserted|cursed|burning|destroyed|old|dead) (?:\w+ )?(?:theme|amusement) parks?\b", re.I)
# Whoever robs a casino, or shoots in a saloon where others play poker, plays no cards.
_SOMETHING_ELSE = re.compile(r"\b(?:rob(?:s|bing|bery|bers?)?|heist|steal\w*|thief|thieves|burglar\w*|break(?:s|ing)? into|sneak\w*|stealth|raid\w*|spy|spies|shooter|shoot\w*|rpg|role ?play\w*|dungeons?|"
                             r"zombies?|monsters?|sheriff|cowboys?|chas(?:e|es|ing)|escap\w+|defend\w*|surviv\w+|(?<!armed )(?<!armige )(?<!armiger )(?<!armigen )bandits?|assassins?|murder\w*|tanks?|soldiers?|hunt(?:er|ing)?s?|sniper|"
                             r"überfall\w*|ausraub\w*|einbrech\w*|schleich\w*|dieb\w*|schieß\w*)\b", re.I)


# A game that calls itself this is no table game, however good the poker table in its saloon is.
_CALLS_ITSELF = re.compile(r"\b(?:shooters?|platformer|rpg|role[- ]?playing game|(?:racing|stealth|heist|action|survival|horror) game|ego[- ]?shooter|rollenspiel)\b", re.I)
# A riddle on a chess board in the middle of a story is one of its places. "Chess puzzles" alone are played at a table.
_A_RIDDLE = re.compile(r"\b(?:chess|cards?|dominoe?s?|schach|karten)[- ]?(?:riddles?|puzzles?|problems?|r\u00e4tseln?)\b", re.I)
_IN_A_STORY = re.compile(r"\b(?:story|stories|adventure|mystery|castle|escape room|detective|geschichte|abenteuer|schloss|burg)\b", re.I)


def sure(text: str) -> str:
    """The kind somebody names outright: a "card game" is none of anything else. A casino that is robbed is no casino game,
    and then nothing is sure: whoever leads the talk says which kind it is."""
    text = _ONLY_LIKE_IT.sub(" ", text)
    if _IN_A_STORY.search(text):
        text = _A_RIDDLE.sub(" ", text)
    table = "" if _CALLS_ITSELF.search(text) else "|table|night"
    for name in ("online_world", "casino", "cards", "board", "story", "builder", "puzzle"):
        words = get(name)["words"]
        if not re.search(rf"\b(?:{words})\b", text, re.I):
            continue
        if name in ("casino", "cards", "builder") and _SOMETHING_ELSE.search(text) and not re.search(rf"\b(?:(?:{words})[- ](?:games?{table}|simulator|tycoon)|card (?:games?|battlers?|duels?)|kartenspiel\w*|\w+[- ]?build(?:er|ing) game)\b", text, re.I):
            continue
        return name
    return ""


# ---------------------------------------------------------------------------
# What a kind has and what it never has
# ---------------------------------------------------------------------------

def _gate(name: str) -> dict:
    return next(gate for gate in book()["gates"] if gate["id"] == name)


def _for(kind: dict, row: dict) -> bool:
    return bool({"all", kind["id"], kind.get("like", "all")} & set(row["kinds"]))


def has_places(kind: dict) -> bool:
    """Whether it happens in places one goes to. Chess has a table and no map."""
    return _for(kind, _gate("places"))


def can_be_lost(kind: dict) -> bool:
    return not re.match(r"no\b", kind["losing"], re.I)


def has_foes(kind: dict) -> bool:
    """Whether somebody is usually against the player and moves by himself."""
    return "minds" in kind["steps"]


NOBODY_LOSES = re.compile(r"\b(?:nobody|no ?one)\b[^.]{0,20}\b(?:loses?|lost)\b|\bno (?:lose|losing|fail\w*|game over|way to (?:lose|fail))\b|"
                          r"\b(?:can ?not|can't|never|(?:not possible|impossible) to) (?:be )?(?:lose|lost|fail|die)\b|^\W*(?:none|nothing|no|n/?a)?\W*$", re.I)
_LOSES_WHEN = re.compile(r"\b(?:lose|fail|die)s? (?:it )?(?:when|if|as soon as|once)\b", re.I)


def loses(template: dict) -> bool:
    """Whether one can lose this game. Without a told kind that is so, unless its own line says it is not."""
    line, kind = str((template.get("play") or {}).get("lose") or "").replace("\u2019", "'").strip(), told(template)
    if line:
        return bool(_LOSES_WHEN.search(line)) or not NOBODY_LOSES.search(line)
    return not kind or can_be_lost(kind)


def allowed(template: dict) -> set[str]:
    """The parts this game may have. An action game never gets a list of prices, whatever somebody sends."""
    mine = [kind for kind in (told(template), other(template)) if kind]
    return {name for kind in mine for name in (*kind["must"], *kind["may"])} if mine else set(PARTS)


def today(kind: dict, offered: Iterable[str] | None = None, said: str = "") -> dict:
    """The kind as it is with what lies on the shelf today, see "with" in the list. ``said``: their words about the game."""
    import table_game

    return table_game.of_today(kind, offered, said) if kind.get("with") else kind


def _possible(kind: dict, offered: Iterable[str] | None, keys: Iterable[str], said: str = "") -> bool:
    import standards
    import table_game

    offered = table_game.fitting(kind["id"], offered, said)
    return all(standards.possible(key, "bevy", offered) for key in keys)


def data_levels(template: dict) -> int:
    """How many levels are only data: puzzles, chapters, tracks. They are no maps and cost no job of their own."""
    return sum(int(row.get("count") or 1) for row in part(template).get("levels") or [])


def not_yet(kind: dict, offered: Iterable[str] | None = None, said: str = "") -> bool:
    """A kind that cannot be built well today, until what it waits for is there."""
    kind = today(kind, offered, said)
    return kind["today"] == "not yet" and not (kind.get("waits_for") and _possible(kind, offered, kind["waits_for"], said))


def rows(kind: dict, offered: Iterable[str] | None = None, said: str = "") -> list[dict]:
    """What belongs into the list of what got smaller, [{asked, now}], when such a game cannot be whole today."""
    kind = today(kind, offered, said)
    return [dict(kind["row"])] if kind.get("row") and not_yet(kind, offered, said) else []


# ---------------------------------------------------------------------------
# What is asked, and what is only told
# ---------------------------------------------------------------------------

def questions(kind: dict, offered: Iterable[str] | None = None, said: str = "") -> list[dict]:
    """The one or two questions only this kind has: [{id, question, default}]. For what is not there yet nobody is asked."""
    if asks := today(kind, offered, said).get("asks"):
        return [dict(row) for row in asks]
    out = [gate for gate in book()["gates"] if gate["how"] == "ask" and "when" not in gate and _for(kind, gate) and "all" not in gate["kinds"] and gate["id"] != "places"]
    out += [{"id": item["id"], **item["ask"]} for item in book()["systems"] if item["ask"] and item["ask"]["how"] == "ask" and "when" not in item["ask"]
            and _for(kind, item["ask"]) and "all" not in item["ask"]["kinds"] and _possible(kind, offered, [item["id"]], said)]
    return [{key: row[key] for key in ("id", "question", "default")} for row in out[:2]]


def decided(kind: dict, said: str = "", heard: Iterable[str] = (), offered: Iterable[str] | None = None) -> list[dict]:
    """What DEX decides alone and says once, two or three short sentences: [{about, say}]. Not what they have spoken of themselves in
    ``said``, and not what one of the messages in ``heard`` has told them."""
    kind = today(kind, offered, said)
    return [{"about": row["about"], "say": row["say"]} for row in kind["decided"]
            if _possible(kind, offered, row["on"], said) and not re.search(rf"\b(?:{row['unless']})\b", said, re.I)
            and not any(_speaks(row["say"], text, 2) for text in heard)][:3 if kind.get("asks") else 2]


def was_decided(kind: dict, answer: str) -> bool:
    """Whether DEX says this sentence for this kind of game."""
    import table_game

    return any(re.fullmatch(words, answer) for words in table_game.says(kind))


def in_one_go(lines: list[dict]) -> str:
    """Those sentences as DEX says them."""
    return f"I decided this, and a word from you changes it: {' '.join(row['say'] for row in lines)}" if lines else ""


_TELLS = re.compile(r"\bI(?:['\u2019]ve| have)? decided\b|\bentschieden\b|\bentscheide ich\b", re.I)


def is_told(rows: list[dict], reply: str) -> bool:
    """Whether a reply tells what DEX decided."""
    return bool(_TELLS.search(reply)) and all(_speaks(row["say"], reply, 4) for row in rows)


def is_said(sentence: str, reply: str) -> bool:
    """Whether a reply says this sentence in its own words."""
    return _speaks(sentence, reply, 3)


def _speaks(sentence: str, reply: str, part: int) -> bool:
    import game_template

    words = set(game_template.key_words(sentence))
    return len(words & set(game_template.key_words(reply))) * part >= len(words)


def nearest(said: str, kind: dict | None = None) -> dict | None:
    """The row for an idea that is no kind of its own, such as a quiz: {name, kind, say}, when it became the nearest one."""
    row = next((row for row in book()["nearest"] if re.search(rf"\b(?:{row['words']})\b", said, re.I)), None)
    return row if row and (kind is None or row["kind"] == kind["id"]) else None


def _wanted(said: str) -> str:
    import standards

    return standards.NOT.sub(" ", " ".join(said.split()).replace("\u2019", "'"))


def in_words(said: str) -> list[dict]:
    """The kinds somebody's own words clearly speak of, the clearest first. A quiz comes out as the nearest there is."""
    import standards

    said = _wanted(said)
    row, found = nearest(said), standards.kinds_in_words(said)
    names = [row["kind"]] if row and (not found or found[0] == row["kind"]) else []
    return [get(name) for name in dict.fromkeys([*names, *found])]


def second(said: str, main: dict) -> str:
    """Another kind that is named just as clearly: "a farm with real battles". "" for none."""
    return next((kind["id"] for kind in in_words(said) if kind["id"] != main["id"] and kind["id"] != main.get("like") and kind.get("like") != main["id"]), "")


def now(template: dict, said: str) -> dict | None:
    """What kind the game of a talk is as far as anybody knows: what the template says, or else what their words clearly say."""
    return told(template) or next(iter(in_words(said)), None)


# ---------------------------------------------------------------------------
# What the AI that leads the talk is told
# ---------------------------------------------------------------------------

_ASKS_HOW = {       # by the parts a kind has; "%s" is what one level is called
    "rules": '"rules": [{"name": the game, %s}]. Write them out completely, also for a game everybody knows, so that somebody who never played it could: numbers, order, every '
             "exception that comes up. One entry for each game in it. Rules of their own you read back to them once, in two or three sentences",
    "levels": '"levels": [{"name", "about": what happens or what is new in it, "count": how many of that sort, 1 when it is one}], one line for each %s or for a group of them. They are only data: '
              'they are not maps and do not go into "world". Only what they said themselves goes into "map", "goal", "light", "new" and "strength" (1 to 5) of a line',
    "story": '"story": what happened before, who wants what, what turns out in the middle',
    "ending": '"ending": how it ends, each ending with what leads there',
    "prices": '"prices": [{"name", "price"}], what things cost and what they bring in, with numbers that fit each other',
    "difficulty": '"difficulty": how strong or how hard, and what is different at each step',
}
_RULE_IS = {"start": '"start": how it begins and who has what', "turn": '"turn": what one does when it is one\'s turn', "moves": '"moves": everything that is allowed, and what is not',
            "end": '"end": when it is over and who has won', "draw": '"draw": when nobody wins'}


def shapes(kind: dict) -> list[str]:
    """What the parts this kind must have look like in a template."""
    out = []
    for name in kind["must"]:
        text = _ASKS_HOW[name]
        out.append(text % ", ".join(_RULE_IS[key] for key in kind.get("rules", RULE_PARTS)) if name == "rules" else text % kind["one_level"] if name == "levels" else text)
    return out


def for_talk(template: dict, said: str, *, news: Iterable[str] = (), heard: Iterable[str] = (), offered: Iterable[str] | None = None,
             reading: bool = False) -> str:
    """THE KIND OF GAME, for the AI that leads the talk. ``news``: what they hear with this reply, of "nearest", "today" and "decided".
    ``heard``: the messages they got so far, so that nothing is told twice."""
    import table_game

    mine, news = now(template, said), set(news)
    if mine:
        mine = today(mine, offered, said)
    if not mine:
        return "" if reading else 'Nobody has said yet which kind this is. As soon as you see it, send its "id".'
    lines = [f'This is {mine["called"]}: "id": "{mine["id"]}". ' + ("When they turn it into another one, send that." if told(template) else "If you see that it is another one, send that.")]
    if both := other(template):
        lines.append(f"It also has something of {both['called']}. Keep every wish of that sort: it goes into features, cast and play. Lead the talk as for {mine['called']}.")
    if reading:
        lines.append('Compare what stands under "kind" with play, features, screen and controls as well.')
        if table_game.offers(mine["id"], offered, said):
            lines.append(table_game.FOR_THE_READER)
    if "nearest" in news:
        lines.append(f'Their idea has no recipe of its own, so it is built like {mine["called"]}. Say that in this very reply, in half a sentence: "{nearest(_wanted(said), mine)["say"]}"')
    if mine.get("plainly") and not reading:
        made = "What such a game is with your team" if table_game.offers(mine["id"], offered, said) else "Such a game is new for the team"
        lines.append(f'{made}. Say this in this very reply, in your own words: "{mine["plainly"]}"' if "today" in news else
                     f"What it is today, for the moment they expect more: {mine['plainly']} {mine.get('near', '')}".strip())
    if table_game.offers(mine["id"], offered, said) and not reading:
        lines += table_game.for_talk(mine["id"])
    if own := questions(mine, offered, said) if not reading else []:
        lines.append("What only this kind has to settle with them, each once and only when their words leave it open: " + " ".join(
            f'"{item["question"]}" (left to you: {item["default"]}.)' for item in own))
    rows = decided(mine, said, heard if "decided" in news else (), offered)
    if reading and rows and "decided" in news:
        lines.append(f'When you are done the app tells them that this was decided: "{" ".join(row["say"] for row in rows)}" The template has to say the same, so change what says otherwise.')
    elif rows and not reading:
        texts = " ".join(row["say"] for row in rows)
        names = {row["about"] for row in rows} & {item["question"] for item in template["choices"]["items"]}
        lines.append(f'You decide this yourself. Tell them in this reply, after your sentence about their answer, in {"three" if len(rows) > 2 else "two"} short sentences, the first of which begins with "I decided", '
                     f'so that a word from them can change it: "{texts}" "say" may have 80 words this once.' if "decided" in news else
                     f'They have heard that you decided this: "{texts}" When they want it otherwise, change the template, and send that line in choices again with the same question, by "you".'
                     if names else f'You decide this yourself, do not ask about it: "{texts}"')
    if not has_places(mine):
        lines.append("It has no maps and nobody walks in it: never ask about places, ways or who attacks. One entry in world.maps is enough, the table or the room.")
    if not can_be_lost(mine):
        lines.append('Nobody loses it, unless they want that: never ask how one loses, and leave "lose" empty.')
    if wanted := shapes(mine):
        lines.append('In "template" this kind also needs {"kind": {...}} with: ' + "; ".join(wanted) + ".")
    if mine["may"]:
        lines.append("Only when they speak of it, in the same place: " + "; ".join(shapes({**mine, "must": mine["may"]})) + ".")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# What is still open, and what DEX settles alone
# ---------------------------------------------------------------------------

_NOT_SAID = {"start": "how it begins", "turn": "what you do when it is your turn", "moves": "what is allowed", "end": "when it is over and who has won",
             "draw": "what happens when nobody wins"}
_PLAY_MONEY = re.compile(r"\bplay[- ]money\b|\bno real money\b|\bspielgeld\b", re.I)


def _listed(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _texts(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _texts(item)


def missing(template: dict) -> list[dict]:
    """What this kind still needs, in plain words and in the shape of ``game_template.missing``. Nothing for a template from before."""
    kind, have, out = told(template), part(template), []
    if not kind:
        return []

    def need(why: str) -> None:
        out.append({"section": "kind", "why": why})

    if "rules" in kind["must"]:
        written = have.get("rules") or []
        if not written:
            need(f"The rules are not written down yet: {_listed([_NOT_SAID[key] for key in kind['rules']])}.")
        for row in written:
            if gone := [_NOT_SAID[key] for key in kind["rules"] if not row.get(key)]:
                need(f"The rules of {row['name']} do not say {_listed(gone)}.")
    if "levels" in kind["must"] and data_levels(template) < 3:
        word = kind["one_level"]
        need(f"The {many(word)} are not written down yet: what each one is called and what is new in it.")
    if "story" in kind["must"] and not have.get("story"):
        need("Nobody knows yet what the story is about.")
    if "ending" in kind["must"] and not have.get("ending"):
        need("It is not decided yet how the story ends.")
    if "prices" in kind["must"] and not have.get("prices"):
        need("It is not decided yet what you start with and what the games pay." if kind["id"] == "casino" else "It is not decided yet what things cost and what they bring in.")
    if "difficulty" in kind["must"] and not have.get("difficulty"):
        need("It is not decided yet how strong the computer plays.")
    if kind["id"] == "casino" and not _PLAY_MONEY.search(" ".join(_texts([template.get(key) for key in ("idea", "play", "features", "limits", "kind")]))):
        need("Nothing says yet that it is for play money only.")
    return out


def with_defaults(template: dict) -> dict:
    """{section: {field: value}}: what a kind needs and nobody has to be asked about, only where it is open."""
    kind, have, patch = told(template), part(template), {}
    if not kind:
        return {}
    if "difficulty" in kind["must"] and not have.get("difficulty"):
        patch["kind"] = {"difficulty": "The computer plays in three strengths, easy, middle and strong, and starts in the middle."}
    if kind["id"] == "casino":
        prices, texts = list(have.get("prices") or []), " ".join(_texts([template.get(key) for key in ("idea", "play", "features", "limits", "kind")]))
        if not prices:
            prices = [{"name": "At the start", "price": "1000 chips"}, {"name": "New chips when all are gone", "price": "free"}]
        if not _PLAY_MONEY.search(texts):
            prices.append({"name": "Money", "price": "play money only, nothing is bought or won with real money"})
        if prices != have.get("prices"):
            patch["kind"] = {"prices": prices}
    if not has_places(kind) and not template["world"]["maps"]:
        where = template["world"]["setting"] or ("A warm hall with a few tables in it." if kind["id"] == "casino" else "A warm room with one table in the middle.")
        patch["world"] = {"maps": [{"name": "The hall" if kind["id"] == "casino" else "The table", "about": where, "objective": template["play"]["win"],
                                    "layout": "The table stands in the middle of the room, and one looks down on it at an angle.", "weather": "Warm light from a lamp"}]}
    return patch


def many(word: str) -> str:
    """rounds, stretches"""
    return word + ("es" if word.endswith(("ch", "sh", "s", "x")) else "s")


def title(template: dict) -> str:
    """What this part is called on the page of the owner."""
    have = part(template)
    if have.get("rules"):
        return "The rules" + (f" and the {many(told(template)['one_level'])}" if have.get("levels") and told(template) else "")
    if have.get("story") or have.get("ending") or have.get("levels"):
        return "The story" if have.get("story") or have.get("ending") else f"The {many(told(template)['one_level'] if told(template) else 'level')}"
    return "What things cost" if have.get("prices") else "How hard it is"


_READS = {"start": "How it begins", "turn": "Your turn", "moves": "What is allowed", "end": "The end", "draw": "A draw"}


def lines(template: dict, *, full: bool) -> list[str]:
    """This part to read, for people and, with ``full``, for those who build it."""
    have, out = part(template), []
    for row in have.get("rules") or []:
        there = [key for key in RULE_PARTS if row.get(key)]
        out += [f"The rules of {row['name']}", *(f"  - {_READS[key]}: {row[key]}" for key in there)] if full else \
            [f"{row['name']}: {' '.join(row[key] if row[key].endswith(('.', '!', '?')) else row[key] + '.' for key in there)}"]
    for number, row in enumerate(have.get("levels") or [], 1):
        out.append(f"{number}. {row['name']}" + (f" ({row['count']} of them)" if row["count"] > 1 else "") + (f": {row['about']}" if row["about"] else "")
                   + ("".join(f" {key.capitalize()}: {row[key]}." for key in ("map", "goal", "light", "new", "strength") if row.get(key)) if full else ""))
    out += [f"{label}: {have[key]}" for key, label in (("story", "What happens"), ("ending", "How it ends"), ("difficulty", "How hard it is")) if have.get(key)]
    out += [f"{row['name']}: {row['price']}" for row in have.get("prices") or []]
    if full and told(template):
        both = other(template)
        out.insert(0, f"This is {told(template)['called']}" + (f" with something of {both['called']}" if both else "") + ".")
    return out


# ---------------------------------------------------------------------------
# The plan, the screen and the judge
# ---------------------------------------------------------------------------

def _nobody_jumps(kind: dict) -> bool:
    """A jump and run for which nobody can jump yet: they agreed to running and dodging."""
    return "jump" in (kind.get("waits_for") or ()) and not_yet(kind)


def in_its_words(system: str, says: str, template: dict) -> str:
    """What a system of the list is in this kind of game: a card table has no page to choose maps."""
    if system == "levels" and not has_places(of(template)):
        return "What comes next: the next round, table or puzzle. There is only one place, so no page to choose maps."
    if system == "result_page" and not loses(template):
        return "a page for the end of a round, none for losing"
    return says


def plan_part(template: dict, offered: Iterable[str] | None = None) -> str:
    """What the plan of a build is told about the kind, whatever else it reads about maps, opponents and losing."""
    import table_game

    kind, both, have, table = of(template), other(template), part(template), table_game.builds(template, offered)
    kind = today(kind, offered) if table else kind
    said = [f"THE KIND OF THIS GAME: {kind['name'].lower()}" + (f", with something of {both['called']}" if both else "")
            + f". Usual size: {kind['levels']}. Honest for today: {kind['honest']}"]
    if _nobody_jumps(kind):
        said.append("They agreed to a game in which nobody jumps: it lives from running, dodging and finding the way. Plan no jump and no gap that needs one.")
    if not has_places(kind):
        said.append("It is played at one place, a table or a board. Plan no other map, no walking, nobody who patrols or attacks and no background fights, also where these rules speak of them.")
    if not loses(template):
        said.append("Nobody can lose this game: plan no defeat and no page for it.")
    if have.get("rules"):
        said.append("Its rules stand under [kind] in the template and are the law." + ("" if table else " One early job writes all of them in one file, "
                    "apart from the drawing, and offers only moves they allow."))
    if count := data_levels(template):
        said.append(f"Its {count} {many(kind['one_level'])} are data, a list in one file that one piece of code plays. They are no maps.")
    if have.get("ending") or have.get("story"):
        said.append("Its story and ending stand there too: the last job reaches every ending.")
    if have.get("prices"):
        said.append("Its prices stand there too, in one list in the code.")
    if have.get("difficulty"):
        said.append("How hard it is stands there too, and the player can choose it.")
    return " ".join(said)


_WRITTEN_BY = {     # which systems a part belongs to, and what is said to the job that has them
    "rules": (("turns", "board", "cards", "bets", "puzzle_levels"), r"rules?|legal|turns?", "All rules under [kind] of the template belong to this job, word for word."),
    "levels": (("puzzle_levels", "story", "levels", "race"), r"chapters?|puzzles?|levels", "All {count} {word} under [kind] of the template belong to this job, as data in one list."),
    "ending": (("story", "talks", "levels"), r"endings?", "The ending under [kind] of the template: what happens in the world then belongs to this job."),
    "prices": (("money", "farming", "building", "bets"), r"prices?|costs?", "The prices under [kind] of the template belong to this job, in one list."),
    "difficulty": (("thinking_opponent", "minds"), r"strengths?|difficulty|easy|hard", "How hard it is, as under [kind] of the template, belongs to this job."),
}


def cover(jobs: list[dict], template: dict, *, room: int = 3200) -> list[dict]:
    """Every part of the kind belongs to one job: the one that has the systems for it, or else the last."""
    have, kind = part(template), told(template)
    for name, (systems, words, line) in _WRITTEN_BY.items():
        if not kind or not jobs or not have.get(name):
            continue
        if any("[kind]" in job["instructions"] and re.search(rf"\b(?:{words})\b", job["instructions"], re.I) for job in jobs):
            continue
        job = next((job for key in systems for job in jobs if key in (job.get("standard") or [])), None) \
            or next((job for job in jobs if re.search(rf"\b(?:{words})\b", job["instructions"], re.I)), jobs[-1])
        if name == "rules" and job is jobs[-1] and len(jobs) > 1:       # everything else is built on them
            job = next((job for job in jobs[:-1] if re.search(r"\brules?\b", job["instructions"], re.I)), jobs[min(1, len(jobs) - 2)])
        text = line.format(count=data_levels(template), word=many(kind["one_level"]))
        if len(job["instructions"]) + len(text) + 1 > room:
            job["instructions"] = job["instructions"][:room - len(text) - 1].rsplit(" ", 1)[0]
        job["instructions"] = f"{job['instructions']}\n{text}"
    return jobs


def judge_part(template: dict) -> str:
    """What the judge must not ask of this kind, and what counts instead."""
    import table_game
    kind, have = of(template), part(template)
    said = [f"This is {kind['called']}. Judge it as one, and by the best small games of that kind."]
    if not has_places(kind):
        said.append('It happens at a table or on a board. It has no map to walk through, no enemies, no fights and no patrols, and it needs none: never call that missing, and lower no grade for it. '
                    '"maps" is the table and the room around it, and one picture of it is enough for any grade. "life" is what the opponent, the pieces and the room do. "fun" is whether every '
                    "decision matters and whether it answers at once.")
    elif not has_foes(kind):
        said.append("Nobody has to attack the player in such a game: never call enemies or fights missing that its template does not have.")
    if table_game.builds(template):
        said.append(table_game.FOR_THE_JUDGE)
    if _nobody_jumps(kind):
        said.append("Nobody jumps in it, and that was agreed with the owner: never call jumping missing. It lives from running, dodging and finding the way.")
    if not loses(template):
        said.append("Nobody can lose it, and that is meant so: never call that a fault.")
    if have.get("rules"):
        said.append("Its rules stand under [kind] in the template. A move that they forbid and the game takes, or one that they allow and the game refuses, is a problem.")
    if count := data_levels(template):
        said.append(f"Its {count} {many(kind['one_level'])} are data and no maps: judge the ones that were played.")
    return "WHAT KIND OF GAME THIS IS\n" + " ".join(said) if len(said) > 1 else ""
