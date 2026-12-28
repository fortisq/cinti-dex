"""A fault of the sounds of a finished game, put right where it can be: in the choice of the recordings first, and in the code only when
something has to play at another moment.

    mend(project, template, assets, faults, plays, away)  the sounds with another recording, and for each fault what is left for the code
    faults(template, assets)                        what DEX has for a wish today and this game does not have
    kept(old, new, named)                           a game that has code keeps the sounds its code asks for
    speaks_of(text, ways)                           the wishes a sentence is about
    not_so(what, rows)                              "never played" of a sound that was counted

What a wish has in the game and what is wrong with it is said by sound_finder.trace and by nobody else. What the owner has chosen by
ear (sound-choice.json) is never exchanged.
"""

from __future__ import annotations

import re
from typing import Callable, Iterable

import sound_audition
import sound_finder
import sound_traits as traits
import sound_words

_NEVER = re.compile(r"\b(?:never|not|no|nothing|without|missing|silent|silence)\b|n['\u2019]t\b", re.I)
_HEARD = re.compile(r"\b(?:sounds?|play(?:s|ed)?|hear[ds]?|audible|silent|silence|noise)\b", re.I)
# Around these words a sentence only says that a sound is not heard. Every other word that is not in the wish says more: who, when, how often.
_FLAT = frozenset("a an the is are was were be been am do does did can could not never no nothing nobody none without missing silent silence sound sounds noise noises play "
                  "plays played playing hear hears heard audible there here at all ever any it its this that these those in of for and to one you game when while as "
                  "if completely totally still".split())
_CHANGED = ("x-when", "x-who", "x-map", "x-maps", "x-also", "x-wish")      # who makes a sound and where: that follows the plan


def _name(asset: dict) -> str:
    return re.sub(r"-\d+$", "", str(asset.get("x-role") or ""))


def _is_ours(asset: dict) -> bool:
    return asset.get("type") == "audio" and isinstance(asset.get("x-recipe"), str)


def _words(text: str) -> set[str]:
    said = re.sub(sound_words.SAYS_NOTHING, " ", str(text).lower())
    return {re.sub(r"(?:ing|ed|es|s)$", "", word) for word in re.findall(r"[^\W\d_]{3,}", said)}


def _read(way: dict) -> list[str]:
    """A wish as it can be spoken of: "Zweimal Klopfen auf Holz (two knocks on wood)" in German, by what stands in brackets, and in English."""
    wish = str(way["wish"])
    return list(dict.fromkeys(filter(None, (re.sub(r"\s*\([^()]*\)", "", wish).strip(), *re.findall(r"\(([^()]*)\)", wish), str(way.get("read") or "")))))


def speaks_of(text: str, ways: Iterable[dict]) -> list[dict]:
    """The wishes this sentence is about: by the name of their sound, in quotation marks, or by most words of what is heard and when."""
    ways, said = list(ways), _words(text)
    named = set(re.findall(r'"([a-z][a-z0-9-]*)"', str(text)))
    found = [way for way in ways if str(way["wish"]).lower().rstrip(".") in str(text).lower()] \
        or [way for way in ways if named & {sound["name"] for sound in way["sounds"]}]
    if found:
        return found

    def close(wish: str) -> float:
        wanted, when = _words(traits.heard(wish)), _words(traits.moment(wish))
        sound = len(wanted & said) / len(wanted) if wanted else 0
        return sound if not when or not sound else 0.6 * sound + 0.4 * len(when & said) / len(when)
    scores = [max(map(close, _read(way)), default=0) for way in ways]
    best = max(scores, default=0)
    return [way for way, score in zip(ways, scores) if score == best] if best >= 0.55 else []


def faults(template: dict, assets: Iterable[dict]) -> list[dict]:
    """A small fault for every wish that has a better recording today: for a game made before DEX knew better. A new game has none."""
    out, assets = [], list(assets)
    for way in sound_finder.trace(template, assets) if any(map(_is_ours, assets)) else ():
        new, old = way["better"], (way["sounds"] or [None])[0]
        if new:
            out.append({"craft": "sound", "bad": 1, "wish": way["wish"],
                        "what": (f'What you hear for "{way["wish"]}" is not right: {old["differs"]}.' if old else
                                 f'You hear nothing for "{way["wish"]}", and there is a sound for it now.'),
                        "fix": f'Take the recording "{new["name"]}" for it.'})
    return out


def _alone(name: str, wish: str, assets: list[dict]) -> bool:
    """This sound is there for this one wish: the host does not play it and no other wish has it."""
    mine = [asset for asset in assets if _is_ours(asset) and _name(asset) == name]
    return bool(mine) and not any(asset.get("x-when") for asset in mine) and name not in sound_words.BY_ITSELF \
        and {each for asset in mine for each in asset.get("x-wish") or ()} == {wish}


def _entries(way: dict, sound: dict, own: str, assets: list[dict]) -> list[dict]:
    engine = next((str(asset["engine_import"]["import_preset"]).removesuffix("-default") for asset in assets
                   if _is_ours(asset) and (asset.get("engine_import") or {}).get("import_preset")), "bevy")
    return sound_finder.entries(sound["recipe"], own, engine, level=sound["level"], wishes=[way["wish"]])


def _once(sounds: Iterable[dict]) -> str:
    """The code of a knock often counts by itself: with a sound that holds both of them one would hear four."""
    said = [f'"{sound["name"]}": {once}.' for sound in sounds if (once := traits.once(sound["recipe"]))]
    return " " + " ".join(said) if said else ""


def _by_other_words(item: dict, template: dict, assets: list[dict]) -> dict | None:
    """Whoever found the fault says in his own words what one should hear: that is one more wish to look for."""
    said = re.sub(r'"[^"]*"', " ", str(item.get("fix") or ""))
    for sentence in re.split(r"(?<=[.!?])\s+", said):
        wish = " ".join(sentence.split())
        if not re.search(r"\b(?:sounds?|play|recording|hear)\b", wish, re.I):
            continue
        wish = re.sub(r"^.*?\b(?:play|add|use|take|like|be|find)\b\s*", "", wish, count=1, flags=re.I).strip(" .")
        found = sound_finder.trace({**template, "sound": {**(template.get("sound") or {}), "effects": [wish]}}, assets) if wish else []
        if found and (found[0]["sounds"] or found[0]["better"]):
            return found[0]
    return None


def mend(project, template: dict, assets: list[dict], faults: list[dict], plays: Callable[[str, str], bool],
         away: Callable[[list[dict]], str] = lambda _assets: "") -> dict:
    """{"changed", "assets", "done": numbers that need no code, "code": {number: the job for the code}, "words", "away": {number: why it has
    to stay as it is}}; the faults count from 1.

    ``plays(wish, name)`` says whether something in this game plays the sound for that wish. The same name with another recording needs
    no code. A sound under a new name does: whoever writes it is told the name and the moment. ``away(assets)`` says why these cannot be
    made now ("the drive is not there"); then the game keeps the sound it has, with its file and its credits."""
    by_ear, ways, assets = sound_audition.chosen(project), sound_finder.trace(template, assets), list(assets)
    done, code, words, settled, waits = [], {}, [], {}, {}

    def put_right(way: dict) -> str | None:
        """What the code has to do for this wish; "" nothing any more; None: here is nothing to put right."""
        wish, new, old = way["wish"], way["better"], (way["sounds"] or [None])[0]
        why = away(_entries(way, new, new["name"], assets)) if new else ""
        if why:
            waits[wish] = f'there is a better recording for "{wish}", {new["made_of"]}, and it cannot be fetched now ({why}); ' + (
                "the old one stays" if old else "the game stays without it")
            new = None
        if new and old and _alone(old["name"], wish, assets) and old["name"] not in by_ear:
            at = next(number for number, asset in enumerate(assets) if _is_ours(asset) and _name(asset) == old["name"])
            assets[:] = [asset for asset in assets[:at]] + _entries(way, new, old["name"], assets) \
                + [asset for asset in assets[at:] if not (_is_ours(asset) and _name(asset) == old["name"])]
            words.append(f'"{old["name"]}" is another recording now, {new["made_of"]}, for "{wish}"')
            return "" if plays(wish, old["name"]) else f'Play "{old["name"]}" at this moment: {wish}. Nothing plays it yet.' + _once([new])
        if new:
            if not any(_is_ours(asset) and _name(asset) == new["name"] for asset in assets):
                assets.extend(_entries(way, new, new["name"], assets))
                words.append(f'"{new["name"]}" came into the game, {new["made_of"]}, for "{wish}"')
            return f'There is a new sound "{new["name"]}" for this moment: {wish}. Play it there' + (
                f', and no longer "{old["name"]}", which stays for everything else.' if old else ", and no other sound in its place.") + _once([new])
        never = [sound["name"] for sound in way["sounds"] if not plays(wish, sound["name"])]
        if never:
            return "Play " + " and ".join(f'"{name}"' for name in never) + f" at this moment: {wish}. The sound is in the game, and nothing plays it there." + _once(
                [sound for sound in way["sounds"] if sound["name"] in never])
        return None

    still: dict[int, str] = {}
    for number, item in enumerate(faults, 1):
        text = f"{item.get('what') or ''} {item.get('fix') or ''}"
        about = [way for way in ways if way["wish"] == item.get("wish")] or speaks_of(text, ways)
        if not any(way["sounds"] or way["better"] for way in about):
            other = _by_other_words(item, template, assets)
            about = [{**other, "wish": about[0]["wish"] if len(about) == 1 else other["wish"]}] if other else []
        jobs = []
        for way in about:
            if way["wish"] not in settled:
                settled[way["wish"]] = put_right(way)
            jobs.append(settled[way["wish"]])
        left = [job for job in jobs if job]
        if left:
            code[number] = " ".join(left)
        elif late := [waits[way["wish"]] for way in about if way["wish"] in waits]:
            still[number] = "; ".join(late)
        elif jobs and all(job == "" for job in jobs):
            done.append(number)
    return {"changed": bool(words), "assets": assets, "done": done, "code": code, "words": "; ".join(words), "away": still}


def kept(old: Iterable[dict], new: Iterable[dict], named: Callable[[str], bool]) -> list[dict]:
    """The sounds of a game whose code is written: what it had stays the same recording, as loud as before, and what its code asks for by
    name does not vanish because DEX chooses differently today. Another recording comes when the plan says something else now ("three
    knocks"), or when the game changes its kind (beeps for an 8-bit look)."""
    new, had, now = list(new), {}, {}
    for assets, names in ((old, had), (new, now)):
        for asset in assets:
            if _is_ours(asset):
                names.setdefault(_name(asset), []).append(asset)

    def style(asset: dict) -> str:
        return (sound_finder.RECIPES.get(asset["x-recipe"]) or {}).get("style", "")

    def wishes(assets: list[dict]) -> set[str]:
        return {wish for asset in assets for wish in asset.get("x-wish") or ()}
    out, done = [], set()
    for asset in new:
        name = _name(asset)
        before = had.get(name) if _is_ours(asset) else None
        if not before or before[0]["x-recipe"] not in sound_finder.RECIPES or style(before[0]) != style(asset) \
                or wishes(before) and wishes(now[name]) - wishes(before):
            out.append(asset)
        elif name not in done:
            done.add(name)
            first = now[name][0]
            out += [{**{key: value for key, value in one.items() if key not in _CHANGED},
                     **{key: first[key] for key in _CHANGED if key in first}} for one in before]
    return out + [asset for name, before in had.items() if name not in now and named(name) for asset in before]


def _all_words(text: str) -> set[str]:
    return {re.sub(r"(?<=\w{3})(?:ing|ed|es|s)$", "", word) for word in re.findall(r"\w+", str(text).lower())}


def not_so(what: str, heard: Iterable[dict]) -> bool:
    """A sentence says that a sound is never played, and the count says it was. ``heard``: rows of the list of promises.

    A count only knows how often a name was played. So the claim must be flat: "the knocks are never heard", in no other words than the
    wish has. "Not when I lose", "only for Nell", "not at the third mark" may be true all the same. And the recording must be there for
    this wish alone: a card that is dealt says nothing about a card that is turned over."""
    if not (_NEVER.search(what) and _HEARD.search(what)):
        return False
    rows = [{"wish": row["promised"], "sounds": [{"name": name} for name in re.findall(r'the recording "([^"]+)"', str(row.get("by") or ""))], "row": row}
            for row in heard if row.get("kind") == "sound"]
    about = speaks_of(what, rows)
    if not about or not all(way["row"].get("seen") is True and not re.search(r"\bnever\b", str(way["row"].get("half") or "")) for way in about):
        return False
    if _all_words(re.sub(r"n['\u2019]t\b", " not", what)) - {re.sub(r"(?<=\w{3})(?:ing|ed|es|s)$", "", word) for word in _FLAT} - _all_words(" ".join(way["wish"] for way in about)):
        return False
    names, others = ({sound["name"] for way in rows if (way in about) is mine for sound in way["sounds"]} for mine in (True, False))
    return bool(names) and not names & (others | set(sound_words.BY_ITSELF))
