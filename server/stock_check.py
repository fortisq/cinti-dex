"""The stock check: is there a model for everybody in the game, and a sound for what one should hear?

It asks the very finders the build asks (``cast_finder.assets_for``, with the sounds), so what the talk says and what
the build finds are the same. That takes half a minute of hard work, so it runs as a small program of its own beside
DEX, one at a time, with low priority, and it ends together with DEX. ``studio_chat`` says when to look and keeps the
answer in the chat; here is only what to look for, the looking, and what the answer means.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Iterable

import cast_people
import game_kinds
import game_template
import table_game
import template_life

_INSTEAD = "stands in for it"   # how the finders say that it is something else; any other note is about a colour or a movement
LONGEST = 240.0                 # seconds one search may take on a busy computer
_ONE_AT_A_TIME = threading.Lock()

MODELS, SOUNDS = "Some of the models", "Some of the sounds"     # their lines in the list of what got smaller
NOT_DONE = {"asked": MODELS, "now": "I am not done looking for all of them yet. Where I have none, the nearest one stands in, and I tell you which."}


def _world(t: dict) -> list:
    """Which kind of world the finders take it for. They read the idea of the game for that too, so "a heist" that becomes
    "a heist on the moon" is another question, and the same heist in nicer words is not."""
    import cast_finder
    import cast_languages

    english = cast_languages.in_english(t)
    choice = cast_finder._choose_packs(cast_finder.setting_of(english), cast_finder.cast_of(english))
    return [list(choice.themes), choice.era]


def _about(template: dict) -> dict:
    """The parts of a template that decide what is looked for."""
    t = game_template.apply_patch(template, {})
    return {"world": _world(t), "cast": [[item[key] for key in ("role", "name", "about", "look")] for item in t["cast"]["items"]], "setting": t["world"]["setting"],
            "maps": [[item["name"], item["about"]] for item in t["world"]["maps"]], "life": t["world"].get("life"), "style": t["look"]["style"],
            "detail": t["look"].get("detail"), "sound": t["sound"], "engine": t["tech"]["engine"] or "bevy"}


def _hash(about: dict) -> str:
    return hashlib.sha256(json.dumps(about, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def key(template: dict) -> str:
    """Another one as soon as who or what is in the game changes, or how it looks and sounds."""
    return _hash(_about(template))


def still_true(template: dict, result: dict | None) -> dict | None:
    """What of a result counts for this game: all of it, only the models when nothing but the sounds changed, or nothing."""
    if not result or result["key"] == key(template):
        return result
    return {**result, "silent": []} if result.get("models_key") == models_key(template) else None


def still_named(template: dict, result: dict | None) -> dict | None:
    """For the page somebody reads: also an older result, but only with whom and what the game still has by the same name."""
    if not result or still_true(template, result) is result:
        return result
    t, sounds = game_template.apply_patch(template, {}), set()
    for part in (t, _in_english(t)):
        sounds |= {part["sound"]["music"], *part["sound"]["effects"]}
    here = {(item["role"], item["name"]) for item in t["cast"]["items"]}
    return {**result, "missing": [row for row in result["missing"] if (row["role"], row["name"]) in here], "silent": [wish for wish in result["silent"] if wish in sounds]}


def _in_english(template: dict) -> dict:
    import cast_languages

    return cast_languages.in_english(template)


def models_key(template: dict) -> str:
    """The same without the sounds."""
    return _hash({name: value for name, value in _about(template).items() if name != "sound"})


def worth_a_look(template: dict) -> bool:
    """Somebody is in the game, and it is clear where it plays."""
    about = _about(template)
    return bool(about["cast"] and (about["setting"] or about["maps"]))


def look(template: dict, *, timeout: float = LONGEST) -> dict:
    """Search in a program of its own. Raises OSError, ValueError or subprocess.SubprocessError when that went wrong."""
    import claude_cli                       # it knows how to take a child along when DEX ends

    quiet = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    with _ONE_AT_A_TIME, subprocess.Popen([sys.executable, "-W", "ignore", str(Path(__file__).resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, env={**os.environ, "PYTHONUTF8": "1"}, creationflags=quiet) as process:
        try:
            claude_cli._tie(process)
            out, err = process.communicate(json.dumps(template).encode(), timeout=timeout)
        except BaseException:
            process.kill()
            raise
    if process.returncode:
        raise ValueError(f"the search ended with {process.returncode}: {err.decode('utf-8', 'replace').strip()[-300:]}")
    return json.loads(out.decode("utf-8").strip().splitlines()[-1])


def search(template: dict) -> dict:
    """{"key", "found": how many of the cast have their model, "missing": [{role, name, got}], "nearly": [right, but not all as
    asked], "simple": [names of those in a simpler look], "silent": [wishes]}"""
    import cast_finder
    import sound_finder

    engine = template["tech"]["engine"] or "bevy"
    assets = cast_finder.assets_for(template, engine)
    known = [row for row in cast_finder.missing(template, assets) if row["role"]]
    models = {str(asset.get("x-role")): asset for asset in assets if asset.get("type") == "model"}
    main = heart(template)

    def looks(row: dict) -> str:
        """Whom they get, in words: "a soldier with red hair, grey armour and blue scarf"; "" for things."""
        return str(models.get(row["role"], {}).get("x-seen") or "") if models.get(row["role"], {}).get("x-kind") == "character" else ""

    def dressed(row: dict) -> bool:
        """Whether only the clothes say another calling: age, sex and hair are as asked, so nothing of it has to leave the plan."""
        return bool(looks(row)) and "calling" in (differs := models[row["role"]].get("x-differs") or []) and not {"age", "sex"} & set(differs) and row["role"] not in main

    lost = [row for row in known if not row.get("got") or _INSTEAD in row["why"] and not dressed(row)]
    other = {asset.get("x-role") for asset in assets if asset.get("x-other-look")}
    cast = template["cast"]["items"]
    return {"key": key(template), "models_key": models_key(template), "found": len(cast) - len(lost),
            "missing": [{"role": row["role"], "name": row["name"], "got": looks(row).partition(" with ")[2] and looks(row) or re.sub(r"[\s_]*\d+$", "", row.get("got") or "").lower()} for row in lost],
            "nearly": [f"{row['name']}: " + (f"right but for the clothes, {looks(row)}" if dressed(row) else row["why"].partition(";")[0])[:160] for row in known if row not in lost], "simple": [item["name"] for item in cast if item["role"] in other], "silent": sorted(sound_finder.unanswered(template, assets))}


# ---------------------------------------------------------------------------
# What the answer means
# ---------------------------------------------------------------------------

def _listed(names: Iterable[str]) -> str:
    names = list(names)
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


_A_PLACE = re.compile(r"\b(?:rooms?|halls?|lobby|hotels?|streets?|towns?|city|villages?|forest|woods?|fields?|gardens?|kitchen|market|castle|zimmer|halle|straße|stadt|dorf|wald|küche|markt)$", re.I)


def heart(template: dict) -> list[str]:
    """The roles worth a question when they have no model: whom the person plays, or what the game is named after or about.
    At a table one plays nobody, and somebody who is never seen needs no model."""
    t = game_template.apply_patch(template, {})
    kind, items = game_kinds.told(t), t["cast"]["items"]
    you = [item for item in items if template_life.kind_of(item) == "you"]
    if you and not (kind and not game_kinds.has_places(kind)):
        return [] if cast_people.NO_BODY.search(f"{you[0]['look']}. {you[0]['about']}") else [you[0]["role"]]
    idea, places = set(game_template.key_words(f"{t['idea']['name']} {t['idea']['one_line']}")), {item["name"].lower() for item in t["world"]["maps"]}
    return [item["role"] for item in items if item not in you and idea & set(game_template.key_words(item["name"]))
            and item["name"].lower() not in places and not _A_PLACE.search(item["name"].strip()) and not cast_people.NO_BODY.search(item["look"])][:1]


def _lacks(template: dict, result: dict) -> list[dict]:
    """Those without a model that really need one: nobody misses a model of somebody who is never seen, or of a room."""
    t = game_template.apply_patch(template, {})
    without = {item["role"] for item in t["cast"]["items"] if unseen(item)}
    return [row for row in result["missing"] if row["role"] not in without]


def unseen(item: dict) -> bool:
    return bool(_A_PLACE.search(item["name"].strip()) or cast_people.unseen(item))


def heroes(template: dict, result: dict | None, told: Iterable[dict] = ()) -> list[dict]:
    """Those of the heart without a model of their own: [{role, name, got}]. ``told``: the list of what got smaller; whoever
    stands there with what one gets instead was agreed on before."""
    main, items = heart(template), {item["role"]: item for item in game_template.apply_patch(template, {})["cast"]["items"]}
    out = []
    for row in (result or {}).get("missing", []):
        if row["role"] in main and row["role"] in items:
            name = _called(items[row["role"]])
            words, near = (set(game_template.key_words(text)) for text in (name, row["got"]))
            if not any(words and words <= (there := set(game_template.key_words(f"{line['asked']} {line['now']}"))) and
                       (near & there or not near and re.search(r"\b(?:models?|nearest|instead|stands? in)\b", line["now"], re.I)) for line in told):
                out.append({**row, "name": name})
    return out


def _called(item: dict) -> str:
    """How a sentence speaks of it: your tank, the fox, "Petal", and for somebody who is only called "You" how they look."""
    name = item["name"].strip()
    if who := re.fullmatch(r"(?:you|du),? (?:the|an?|der|die|das|ein|eine) (.+)", name, re.I):       # "You, the farmer"
        return f"the {who[1]}"
    if re.fullmatch(r"(?:the |your )?(?:you|player|hero|heroine|main (?:character|figure)|yourself)", name, re.I):
        look = _short(item["look"]) if item["look"] else ""
        if set(re.findall(r"\w+", look.lower())) & {"not", "no", "never", "only", "just", "nothing", "seen", "shown"} or len(look) < 3:
            return "the one you play"
        return ("" if re.match(r"(?:an?|the|your)\b", look) or not look else "an " if look[:1] in "aeiou" else "a ") + (look or "the one you play")
    return name[:1].lower() + name[1:] if re.match(r"(?:your|the|an?)\b", name, re.I) else f'"{name}"'


def rows(template: dict, result: dict | None, *, most: int = 4) -> list[dict]:
    """What the person has to know before the yes, in two lines at most: {asked, now}. The heart gets its own question.
    ``most``: how many names stand in a line before it says "and 5 more"."""
    if not result:
        return []
    main, out = heart(template), []
    small = [row["name"] for row in _lacks(template, result) if row["role"] not in main]
    if small:
        out.append({"asked": MODELS, "now": f"There is none for {_few(small, most)}, so the nearest I have stands in, or the game does without."})
    if result["silent"]:
        music = game_template.apply_patch(template, {})["sound"]["music"]
        theirs = _in_their_words(template)
        names = _few([_THE_MUSIC if theirs.get(wish, wish) == music else theirs.get(wish) or _short(wish) for wish in result["silent"]], most)
        out.append({"asked": SOUNDS, "now": f"I have no recording yet for this: {names}. {'It stays' if len(result['silent']) == 1 else 'These stay'} silent, you hear the others."})
    return out


_THE_MUSIC = "the music as you described it"


def named(line: str) -> str:
    """Only the names out of a line that ``rows`` or an older DEX wrote."""
    found = re.match(r"There is none for (.+?), so the nearest\b|I have no recording(?: yet)? for (?:this: )?(.+?)(?:, so that stays silent|\. (?:It|These) stays?)\b", line)
    return (found[1] or found[2]) if found else ""


def _in_their_words(template: dict) -> dict[str, str]:
    """{a sound as the finder reads it, in English: the same as it stands in a template in another language}."""
    mine, read = template["sound"], _in_english(template)["sound"]
    out = {english: re.split(r"[,(]", own)[0].strip() for own, english in zip(mine["effects"], read["effects"]) if own != english}
    return {**out, **({read["music"]: mine["music"]} if read["music"] != mine["music"] else {})}


def _short(wish: str) -> str:
    """The sound itself out of a line such as "Fast beeping when a gun is locking on" or "Lost round: one soft low tone"."""
    label, colon, sound = wish.strip().partition(": ")
    # "Lost round: one soft low tone" names when one hears it; "One loud crack when he is near: wood in the village" names the sound.
    wish = sound if colon and len(sound.split()) > 1 and not re.search(r",|\b(?:when|while)\b", label) else label if colon else wish.strip()
    if (first := re.match(r"(?:when|while|as|if|after|before)\b[^,]*, (?=\w+ \w)", wish, re.I)):         # "While you hold your breath, a slow heartbeat"
        wish = wish[first.end():]
    head = re.split(r"[;:.(]|\b(?:when|while|that|which|as|until|after|before|if|where|and|or|of|for|with|from|made|faster|louder|behind|beside|near)\b", wish)[0]
    parts = [part for part in head.split(",") if part.strip()]          # "Heavy, dull wing beats", but only the start of "Rain, wind"
    # "Rain, wind" is rain; "Slow, heavy steps" are steps and not only slow.
    first = [word for word in parts[0].split() if word.lower() not in ("a", "an", "the", "one")] if parts else []      # "A short, warm piano ending"
    whole = parts and (len(first) > 1 or len(parts) > 1 and len(parts[1].split()) < 2)
    words = (parts[0] if whole else head if head.strip() else wish).split()
    while len(words) > 5 or len(words) > 1 and words[-1].lower().strip(",") in ("a", "an", "the", "in", "on", "at", "to", "by", "is", "are", "one", "soft", "very", "then"):
        words = words[:5] if len(words) > 5 else words[:-1]
    text = " ".join(words).strip(" ,") or label
    return text if len(text) > 1 and text[1:2].isupper() else text[:1].lower() + text[1:]


def _few(names: list[str], most: int = 4) -> str:
    names = sorted(dict.fromkeys(game_template._clip(re.sub(r"\s+", " ", name).strip(" ."), 50) for name in names), key=lambda name: name != _THE_MUSIC)
    return _listed(names if len(names) <= most else [*names[:most - 1], f"{len(names) - most + 1} more"])


def facts(template: dict, result: dict | None, *, looking: bool = False, talking: bool = True) -> str:
    """The same for the AI that leads the talk; without ``talking`` for the one that reads the template through."""
    if not result:
        return "DEX is looking right now for models and sounds for this cast. Promise nothing about them yet." if looking else ""
    main, missing = heart(template), _lacks(template, result)
    lines = [f"DEX looked for a model for everybody in the cast. {result['found']} of {result['found'] + len(missing)} have one that fits."]
    for row in missing:
        lines.append(f"- {row['name']} ({row['role']}): " + (f"no model of it; the nearest is \"{row['got']}\"" if row["got"] else "no model, and nothing near")
                     + (". THE HEART OF THE GAME" if row["role"] in main else ""))
    lines += [f"- {line}" for line in result.get("nearly", [])[:6]]
    if table_game.builds(template):
        lines.append(table_game.FITS)
    if result["simple"]:
        lines.append(f"- Only in a simpler look than the rest: {_few(result['simple'], 6)}")
    if result["silent"]:
        lines.append(f"- No recording for: {_few(result['silent'], 6)}")
        lines.append("Under [sound] put something in their place that every library has, such as wind, steps, rain, a bell, coins or a door, or leave them out."
                     if not talking else "Promise none of these, and put something common in their place.")
    lines.append("Hair can have any colour, and clothes most colours: DEX paints them. Never take these out of the plan.")
    if talking and (missing or result["silent"]):
        lines.append("Tell them what is missing, once and in plain words, with a proposal. Only what is marked as the heart of the game is worth your question: propose the "
                     "nearest, or somebody similar who is common. When they agree, send it in \"smaller\" with its name. Small things you decide yourself: take somebody "
                     "common who suits the game and say so in half a sentence. Never say \"model\", \"stock\" or a file name; say what they will see.")
    return "\n".join(lines)


def main() -> int:
    answer: Any = search(game_template.apply_patch(json.loads(sys.stdin.buffer.read().decode("utf-8")), {}))
    sys.stdout.write(json.dumps(answer, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
