"""The people on the build team: planner, reviewer and trailer writer.

``autobuild`` runs the build; this module holds what the AI helpers are told
and turns their replies into checked data. Every helper has a stand-in that
works from the template alone, so a build never stops because an AI did not
answer or answered nonsense. It also reads what an AI service says when it does
not answer. No state, no files, no network here.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

import bodies
import cast_fetch
import cast_lacks
import cast_people
import fault_places
import craft_words
import first_steps
import game_kinds
import game_template
import part_picture
import play_pictures
import shelf_use
import sound_finder
import sound_mend
import standards
import table_game
import template_life

MIN_JOBS, MAX_JOBS = 3, 7
MAX_CHANGE_JOBS = 3
# "Build the rest" when the template is not the one the game was made from: this, the names, perhaps the wish.
REST_ORDER = "Build the parts that are still missing, one job for each, under exactly these names: "
REST_WISH = ". They belong to this wish: "
MAX_JOB_TEXT = 3200     # leaves room for the context autobuild adds to a job
ALIVE = ("sounds", "effects", "reacts")     # what every job of the plan has to say about itself
MAX_HOLES = 2           # so many empty ones of them DEX fills in itself
MAX_PROBLEMS = 6
MAX_FIX_TEXT = 2400     # the screen of a big game names up to 2,373 letters of calls, and a cut call is no call
MAX_WORKS = 8


# ---------------------------------------------------------------------------
# Words the player may read
# ---------------------------------------------------------------------------

# An AI sometimes slips into workshop language. Single words are swapped, and
# a sentence that is really about code is replaced by a prepared one.
_SWAPS = {
    "blueprint": "plan", "revision": "version", "audit": "check", "gate": "entrance",
    "capability": "ability", "capabilities": "abilities", "module": "part", "gap": "opening",
    "playbook": "plan", "shelf": "rack", "adapter": "connector", "harness": "setup",
    "orchestrator": "AI", "envelope": "wrapper", "provider": "service", "route": "way",
    "token": "coin", "assembly": "building", "checkpoint": "save point",
    "deterministic": "fixed", "artifact": "object", "manifest": "list",
    "plan room": "planning", "hard cap": "limit", "soft cap": "limit",
    "paid jobs": "paid work", "smoke test": "quick check", "hud": "on-screen display",
    "rts": "strategy", "pathfind": "find their way", "pathfinds": "finds its way", "pathfinding": "finding the way",
    "pitch and yaw": "tilting and turning", "ambient occlusion": "soft shadows", "bloom effect": "glow",
    "wire up": "connect", "spawn point": "starting point", "spawn": "appear", "spawning": "appearing",
    "spawned": "appeared", "revetment": "wall",
}
_SWAP_RE = re.compile(
    r"\b(" + "|".join(sorted((re.escape(w) for w in _SWAPS), key=len, reverse=True)) + r")(s?)\b",
    re.I)
_CODE_RE = re.compile(
    r"::|=>|[{}<>`]|\b\w+_\w+\b|\b(?-i:[a-z]+[A-Z]|Dex[A-Z])\w*\b"
    r"|\b\w+\.(?:rs|gd|json|toml|exe|png|log)\b|\b[0-9a-f]{12,}\b"
    r"|\b(?:GDL|AUD|PLAN|RUN|CODE|REFS?|REL|MOD|AST|LIC|LVL|ART|BP|FEAT|BUILD)-[\w-]+"
    r"|\b(?:compil\w+|rust|gdscript|json|api|panick?\w*|unwrap|struct|enum|boolean|null"
    r"|traceback|exception|stack trace|function|variable|query|entity|entities"
    r"|exit code|http|sha)\b", re.I)


def plain(text: Any, fallback: str = "", limit: int = 240) -> str:
    """One line for a person who does not write code, or the fallback."""
    line = re.sub(r"\s+", " ", str(text or "")).strip().strip("-*• ").strip()
    if not line or _CODE_RE.search(line):
        return fallback

    def swap(match: re.Match) -> str:
        word = _SWAPS[match[1].lower()] + match[2]
        shouted = len(match[1]) > 1 and match[1].isupper() and match.start() > 0  # "the RTS part"
        return word[0].upper() + word[1:] if match[1][0].isupper() and not shouted else word

    line = _SWAP_RE.sub(swap, line)
    if len(line) > limit:
        line = line[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."
    return line


# ---------------------------------------------------------------------------
# Reading replies
# ---------------------------------------------------------------------------

def json_object(text: str) -> dict:
    """The one JSON object in a reply; ValueError says what is wrong with it."""
    raw = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.S | re.I)
    start = raw.find("{")
    if start < 0:
        raise ValueError("there is no JSON object in the reply")
    try:
        value, _end = json.JSONDecoder(strict=False).raw_decode(raw, start)
    except json.JSONDecodeError as exc:
        raise ValueError(f"the JSON is broken: {exc}") from None
    if not isinstance(value, dict):
        raise ValueError("the reply must be one JSON object")
    return value


def _text(value: Any, limit: int = 400) -> str:
    if not isinstance(value, (str, int, float)):
        return ""
    return re.sub(r"[ \t]+", " ", str(value)).strip()[:limit]


def _texts(value: Any, count: int, limit: int = 300) -> list[str]:
    if isinstance(value, str):
        value = [value]
    out = [_text(item, limit) for item in value] if isinstance(value, list) else []
    return [item for item in dict.fromkeys(out) if item][:count]


# ---------------------------------------------------------------------------
# Reading what a service says when it does not answer
# ---------------------------------------------------------------------------

# The words come from claude_cli._explain, providers.complete and coder._call, which
# pass on what the service itself wrote.
_PLAN_LIMIT = re.compile(
    r"\blimit\b.{0,80}\b(?:reached|hit|exceeded|resets?)\b|\b(?:reached|hit|exceeded)\b.{0,60}\blimit\b"
    r"|\bout of (?:extra )?usage\b", re.I | re.S)
_PLAN_SIGN_IN = re.compile(
    r"sign-in has expired|not signed in|auth login|/login\b|with an API account|is not installed|is not ready",
    re.I)
_REFUSED = re.compile(
    r"HTTP (?:401|402|403|404)\b|key is not configured|credit balance|insufficient (?:quota|credit|balance|funds)"
    r"|does not know the price|not approved", re.I)
_BAD_REPLY = re.compile(
    r"declined this request|HTTP (?:400|405|411|413|414|415|422)\b|whole token allowance", re.I)


def trouble(provider: str | None, text: str) -> str:
    """Why an AI did not answer, as far as it matters for what to do next.

    "limit"    the Claude plan is used up for now; it comes back by itself
    "sign_in"  the Claude program needs the user
    "refused"  the service does not want DEX's key, or has no credit left
    "reply"    the service is fine, this one request is the problem
    "busy"     anything else: the network, an overload; trying again helps
    """
    text = str(text or "")
    if provider == "claude-cli":
        if "sign-in has expired" in text[:200]:
            return "sign_in"
        if _PLAN_LIMIT.search(text):
            return "limit"
        if _PLAN_SIGN_IN.search(text):
            return "sign_in"
    elif _REFUSED.search(text):
        return "refused"
    return "reply" if _BAD_REPLY.search(text) else "busy"


_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def limit_ends(text: str, now: datetime) -> datetime | None:
    """When a plan can be used again, read from its own words; None when they name no time.

    Understands "resets 3pm", "resets at 3:30 PM (America/New_York)", "resets Dec 25, 5pm",
    "resets Mon 9am", "resets in 2h 15m", "resets 15:00", an ISO time and "...|1766440800".
    ``now`` is the time on this PC with its zone, which is also the zone the program uses.
    """
    stamp = re.search(r"\|\s*(\d{10})\b", text)
    if stamp:
        return datetime.fromtimestamp(int(stamp[1]), now.tzinfo)
    after = re.search(r"\b(?:resets?|try again|available again|back|until)\b(.{0,80})", text, re.I | re.S)
    if not after:
        return None
    rest = after[1]
    iso = re.search(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:?\d\d)?", rest)
    if iso:
        try:
            found = datetime.fromisoformat(iso[0].replace("Z", "+00:00"))
            return (found if found.tzinfo else found.replace(tzinfo=now.tzinfo)).astimezone(now.tzinfo)
        except ValueError:
            return None
    if re.match(r"\W*(?:again )?in\b", rest, re.I):
        parts = re.findall(r"(\d+)\s*(d|h|m)[a-z]*", rest, re.I)
        size = {"d": 1440, "h": 60, "m": 1}
        minutes = sum(int(count) * size[unit.lower()] for count, unit in parts)
        return now + timedelta(minutes=minutes) if minutes else None
    here = now.astimezone(timezone.utc) if re.search(r"\b(?:UTC|GMT)\b", rest) else now
    clock = re.search(r"\b(\d{1,2})(?::(\d\d))?\s*([ap])\.?m\b", rest, re.I) or re.search(
        r"\b(\d{1,2}):(\d\d)()\b", rest)
    hour, minute = (int(clock[1]), int(clock[2] or 0)) if clock else (0, 0)
    if clock and clock[3]:
        hour = hour % 12 + (12 if clock[3].lower() == "p" else 0) if 1 <= hour <= 12 else 24
    if hour > 23 or minute > 59:
        return None
    month = re.search(r"\b(" + "|".join(_MONTHS) + r")[a-z]*\.?\s+(\d{1,2})\b", rest, re.I)
    day = re.search(r"\b(" + "|".join(_DAYS) + r")[a-z]*\b", rest, re.I)
    found = here.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if month:
        try:
            found = found.replace(month=_MONTHS.index(month[1].lower()) + 1, day=int(month[2]))
            if found < here - timedelta(days=60):  # said in December about January
                found = found.replace(year=found.year + 1)
        except ValueError:
            return None
    elif day:
        ahead = (_DAYS.index(day[1].lower()) - here.weekday()) % 7
        found += timedelta(days=ahead or (7 if found <= here else 0))
    elif not clock:
        return None
    elif re.search(r"\btomorrow\b", rest, re.I):
        found += timedelta(days=1)
    elif found <= here - timedelta(hours=1):  # only a moment ago means: any moment now
        found += timedelta(days=1)
    return found.astimezone(now.tzinfo)


def clock_words(when: datetime, now: datetime) -> str:
    """"3 pm", "3:30 pm", "9 am tomorrow", "9 am on Thursday"."""
    words = f"{when.hour % 12 or 12}" + (f":{when.minute:02d}" if when.minute else "") + (
        " pm" if when.hour >= 12 else " am")
    days = (when.date() - now.date()).days
    if days <= 0:
        return words
    return words + (" tomorrow" if days == 1 else f" on {when:%A}" if days < 7 else f" on {when:%B} {when.day}")


# ---------------------------------------------------------------------------
# Reading the template
# ---------------------------------------------------------------------------

def _section(template: dict, key: str) -> dict:
    value = (template or {}).get(key)
    return value if isinstance(value, dict) else {}


def _items(template: dict, key: str) -> list[dict]:
    value = _section(template, key).get("items")
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def features(template: dict) -> list[dict]:
    """The features, the ones that must be there first."""
    found = [item for item in _items(template, "features") if item.get("name")]
    return sorted(found, key=lambda item: not item.get("must", True))


def checks(template: dict, *, limit: int = 24) -> list[dict]:
    """Everything a tester can tick off: {id, feature, check}, the last ones about who reacts to what."""
    out, found = [], features(template)
    for number, feature in enumerate(found, 1):
        for part, check in enumerate(_texts(feature.get("done_when"), 6), 1):
            out.append({"id": f"{number}.{part}", "feature": str(feature["name"]), "check": check})
    acting = [{"id": f"{number}.1", "feature": str(item.get("name")),
               "check": f"{_text(item['does'], 160)} (when: {_text(item['notices'], 120)})"}
              for number, item in enumerate((item for item in _items(template, "cast")
                                             if item.get("notices") and item.get("does")), len(found) + 1)][:4]
    return out[:limit] + acting


def goals(template: dict, change: str | None = None, *, limit: int = 12) -> list[str]:
    """What the automatic player tries, most telling things first."""
    out = []
    if change:
        out.append("See whether this change is in the game: " + _text(change, 250))
    steps = _section(template, "play").get("first_steps")
    steps = [_text(item.get("do"), 80) for item in steps or [] if isinstance(item, dict) and item.get("do")]
    if steps and not change:
        out.append("Do what the game shows a new player first: " + "; ".join(steps))
    out += _texts(_section(template, "play").get("loop"), 5)
    maps = _section(template, "world").get("maps")
    if isinstance(maps, list) and maps and isinstance(maps[0], dict) and maps[0].get("objective"):
        out.append("Win the first map: " + _text(maps[0]["objective"], 250))
    for feature in features(template):
        done = _texts(feature.get("done_when"), 1)
        if done:
            out.append(f"{feature['name']}: {done[0]}")
    return [item for item in dict.fromkeys(out) if item][:limit]


def model_lines(assets: list[dict]) -> list[str]:
    """The imported models as the planner sees them, one role per line; other looks of it are counted there."""
    models = [asset for asset in assets or [] if asset.get("type") == "model" and asset.get("x-role")
              and asset.get("x-use") not in ("life", "backdrop")]
    looks = [asset.get("x-looks-of") for asset in models]
    lines = {}
    for asset in models:
        role = str(asset["x-role"]).strip()
        if asset.get("x-looks-of") or role in lines:
            continue
        facts = []
        if asset.get("x-long") and float(asset.get("x-height") or 0) <= 0.05:
            facts.append(f"flat, {asset['x-long']} m long")
        elif asset.get("x-height"):
            facts.append(f"{asset['x-height']} m tall")
        if asset.get("x-animated"):
            facts.append("walks, runs and strikes by itself")
        if role in looks:
            facts.append(f"{1 + looks.count(role)} looks")
        if asset.get("x-map"):
            facts.append("for " + ", ".join(asset.get("x-maps") or [asset["x-map"]]))
        if asset.get("x-put"):
            facts.append(cast_fetch.how(asset))
        several = [each for each in models if each.get("x-looks-of") == role and each.get("x-line")]
        if several:                                  # "Rosa, Finn and Mara": each has a role of its own
            facts = [fact for fact in facts if not fact.endswith(" looks")]
            facts.append("; ".join(f"{each['x-role']} = {each['x-line'].get('called') or each['x-line'].get('name') or ''}" for each in [asset, *several] if each.get("x-line")))
        lines[role] = f"- {role}: {asset.get('x-seen') or asset.get('name') or role}" + (
            f" ({', '.join(filter(None, facts))})" if facts else "")
    return list(lines.values())


def life_line(assets: list[dict]) -> str:
    """Who walks about in the background of this game."""
    names = [str(asset.get("name") or asset.get("x-role")) for asset in assets or []
             if asset.get("type") == "model" and asset.get("x-use") == "life"]
    return ", ".join(dict.fromkeys(names))


def sound_lines(assets: list[dict]) -> list[str]:
    """The sounds of the game, one per line, versions of one sound together."""
    names: dict[str, dict] = {}
    for asset in assets or []:
        name = str(asset.get("x-role") or asset.get("name") or "").strip()
        if asset.get("type") in ("audio", "music", "sound") and name:
            names.setdefault(re.sub(r"-\d+$", "", name), asset)
    out = []
    for name, asset in names.items():
        when = sound_finder.by_itself(name, str(asset.get("x-when") or ""), str(asset.get("x-who") or ""))
        out.append(f"- {name}" + (f": {asset.get('name') if when else sound_finder.about(asset)}" if asset.get("x-recipe") else "")
                   + (f" (plays by itself: {when})" if when and asset.get("x-recipe") else " (plays by itself)" if when else ""))
    return out


def silent_lines(template: dict, assets: list[dict]) -> list[str]:
    """What this game asks for and nobody recorded: it stays silent, and everybody who builds must know."""
    if not sound_lines(assets):
        return []
    try:
        return [f"- {line}" for line in sound_finder.gaps(template, assets)]
    except Exception:                                            # noqa: BLE001 - a list, never in the way of a build
        return []


def missing_models(template: dict, assets: list[dict]) -> list[dict]:
    """Cast members no ready-made model was found for."""
    have = {str(asset.get("x-role") or "") for asset in assets or []
            if asset.get("type") == "model"}
    brought = table_game.brings(template)
    return [item for item in _items(template, "cast")
            if item.get("role") and item["role"] not in have and not cast_people.unseen(item) and not brought(item)]


# ---------------------------------------------------------------------------
# What makes the game good: the same words for the one who builds and the one who judges
# ---------------------------------------------------------------------------

# key -> title, what the owner reads when it is weak, what each grade looks like, one line for the builder
SUBJECTS: dict[str, dict] = {
    "look": {
        "short": "how the world looks", "title": "Look", "weak": "The world still looks plain.",
        "anchors": {
            1: "A test scene: one flat ground colour, plain shapes or bare models on it, the same light everywhere.",
            2: "Real models, but the ground is one colour or one repeated texture, everything is equally bright, there is "
               "nothing in the distance, or something looks broken: glowing blobs, solid white bars, see-through walls, "
               "palms in the snow.",
            3: "One clear mood. Light with a direction and shadows, at least two kinds of ground that blend, colours that "
               "belong together, and nothing broken in any picture.",
            4: "A picture for the shop page: the eye goes to the action at once, near, middle and far all have something in "
               "them, light and weather make the place.",
            5: "Next to a good finished game of this kind nobody could tell which one is ours."},
        "build": "light with a direction, blended grounds, something near, in the middle and far away, no glowing blobs, no "
                 "plain white shapes"},
    "variety": {
        "short": "variety", "title": "Variety", "weak": "The same things stand around again and again.",
        "anchors": {
            1: "One or two models make up the whole place, or it is laid out like a mirrored grid.",
            2: "The same house, tree or rock three or more times in one picture, same way round, same size; or every map "
               "uses the same things and only the colour changes.",
            3: "No single model is more than a quarter of what stands in a picture; neighbours differ in kind, turn or "
               "size; every map has at least three things the others do not have.",
            4: "You can tell every corner of a map from every other; each map has its own ground, buildings, plants, "
               "colours and weather.",
            5: "Every place tells what happened there, and no two are alike."},
        "build": "never the same model side by side, no mirrored rows, every map with its own things, ground and weather"},
    "life": {
        "short": "life around you", "title": "Life", "weak": "The world feels empty and does not react to you.",
        "anchors": {
            1: "Nothing moves unless the player orders it.",
            2: "Only the units move. They stand like posts without an order, nobody notices a shot beside him, and nothing "
               "else stirs: no smoke, no birds, no people, no wind.",
            3: "Opponents patrol, notice and react; soldiers look around while they wait; at least two things move that "
               "have nothing to do with the fight.",
            4: "The place lives without you: people and animals have something to do and flee from shots, traces stay on "
               "the ground, both sides carry on out of your sight.",
            5: "You stop just to watch."},
        "build": "opponents patrol, notice, react and give up; those who wait still move; birds, smoke, wind or people that "
                 "are not part of the fight"},
    "movement": {
        "short": "how things move", "title": "Movement", "weak": "Things do not move naturally yet.",
        "anchors": {
            1: "Things slide, jump from place to place or stand in the pose they were made in.",
            2: "They move, but feet slide over the ground, vehicles turn on the spot like a compass needle, units bump into "
               "each other, get stuck or stop for no reason.",
            3: "Steps fit the speed, vehicles speed up and brake, everybody finds a way around things and each other, and "
               "nobody is stuck for more than three seconds.",
            4: "You feel the weight: leaning into turns, recoil, stumbling, falling; the camera follows softly.",
            5: "Every movement tells who it is and how he is doing."},
        "build": "speed up and brake, steps that fit the speed, a way around things and each other, recoil, falls"},
    "effects": {
        "short": "effects", "title": "Effects", "weak": "Shots, hits and weather look too simple.",
        "anchors": {
            1: "Shots and hits show nothing, or a coloured ball or line.",
            2: "There are effects, but made of plain shapes: white balls for fire, flat rings, thick lines, rain like "
               "scratches; or the same one for small and large.",
            3: "Every shot, hit and explosion has a flash and smoke or dust that fits its size and fades away; weather "
               "looks like weather.",
            4: "They light up what is around them, throw pieces, leave marks on the ground, and the smoke drifts away.",
            5: "You want to do it again just to see it."},
        "build": "a flash, then smoke or dust that fades, a size that fits, marks that stay; no plain balls, bars or thick rings"},
    "sound": {
        "short": "the sound", "title": "Sound", "weak": "The sound of the game is still thin.",
        "anchors": {
            1: "The game is silent, or the main thing you do makes no sound.",
            2: "A few sounds, or one and the same for every shot; no music or nothing to hear of the place; silent for ten "
               "seconds and longer.",
            3: "The main actions, hits, steps or engines, menus, winning and losing each have their own sound; the place "
               "can always be heard; there is music.",
            4: "Frequent sounds come in several versions, far away is softer, and the music follows what happens.",
            5: "With closed eyes you would know what is going on."},
        "build": "use every sound you were given: main action, hits, engines or steps, the place itself, music, menus, "
                 "winning and losing"},
    "hud": {
        "short": "the screen", "title": "Screen and text", "weak": "The text and signs on the screen look unfinished.",
        "anchors": {
            1: "Text is cut off, lies on other text or cannot be read; or nothing says what to do.",
            2: "Dark boxes with lines of text in one plain font, or they cover more than a quarter of the picture, or the "
               "list of keys never goes away, or labels lie on top of units.",
            3: "Read at a glance: icons and bars instead of sentences, at most a fifth of the picture covered, nothing "
               "overlaps, the key help leaves by itself, one style everywhere.",
            4: "It belongs to this game: shapes, colours and icons from its world; it reacts when something happens; the "
               "menus look the same way.",
            5: "You never think about it, you just know."},
        "build": "icons and bars instead of sentences, at most a fifth of the picture, no text over units or other text, key "
                 "help that leaves by itself"},
    "maps": {
        "short": "the maps", "title": "Maps", "weak": "The places you play in need more to them.",
        "anchors": {
            1: "An empty field with things strewn on it, or a promised map cannot be started.",
            2: "The maps share one layout, or have wide empty stretches and no way that leads you; or nobody has seen "
               "more than the first one.",
            3: "Every promised map starts, has its own layout with clear ways, cover and a landmark at each goal, and no "
               "long walk through nothing.",
            4: "Several ways to each goal, high and low ground, places worth finding, and the edge is hidden by the land.",
            5: "You would play a map again just to try another way."},
        "build": "every promised map with its own layout, clear ways, cover, a landmark at each goal, no wide empty stretches"},
    "first_minute": {
        "short": "the first minute", "title": "First minute", "weak": "The first minute does not show you well enough what to do.",
        "anchors": {
            1: "You do not know who you are or what to press, or nothing happens.",
            2: "A long list of keys or a wall of text explains it; the goal is written down but not shown.",
            3: "Within ten seconds you know who you are and where to go; one key at a time, when you need it; the first "
               "success comes within a minute.",
            4: "It opens with a moment you want more of, and you learn by doing, without reading.",
            5: "Somebody who never plays games would manage and grin."},
        "build": "who you are and where to go within ten seconds, one key at a time, a first success within a minute"},
    "fun": {
        "short": "the main thing you do", "title": "The main thing you do", "weak": "What you do over and over is not much fun yet.",
        "anchors": {
            1: "It does nothing you would notice, or cannot be done.",
            2: "It works, but every time is the same: no risk, no choice, or you cannot see whether it worked.",
            3: "The game answers at once, there is a risk and a choice, opponents make you change your plan, and you can "
               "win and lose.",
            4: "It grows: new situations, narrow escapes, tricks to find; you want one more round.",
            5: "You forget the time."},
        "build": "an answer at once, a risk and a choice every time, opponents that make you change your plan, it gets harder"},
}

# What is left to do for the screen when DEX draws it (hud_step). Shapes and icons are no work of the coder then.
DRAWN_SCREEN = ("DEX draws it, so never draw or style it: the true value for every part of it while it says something, the rest hidden, "
                "nothing that is shown stays empty, short messages at the right moment, every button and menu does what it says")
# The list of all keys is there then (behind the H), so one key at a time can only be a short message.
DRAWN_FIRST_MINUTE = ("who you are and where to go within ten seconds, no list of keys but one new key at a time as a short message "
                      "(hud.say) when it is needed, a first success within a minute")
_DRAWN = {"hud": DRAWN_SCREEN, "first_minute": DRAWN_FIRST_MINUTE}


def builder_rubric(*, drawn: bool = False, template: dict | None = None) -> str:
    """By what the game will be judged, for whoever plans and writes it. ``drawn``: DEX draws the screen of this game. ``template``: in the
    words of this kind of game (craft_words.py)."""
    return ("HOW THE FINISHED GAME IS JUDGED\n"
            "A strict tester grades it from 1 to 5. Something that merely exists is a 2. Plain shapes, one repeated house, boxes of "
            "text or silence are a 1 or a 2. Build for a 4 from the start:\n"
            + "\n".join(f"- {item['title']}: {_DRAWN.get(key, item['build']) if drawn else item['build']}."
                        for key, item in craft_words.subjects(SUBJECTS, template).items()))


BUILDER_RUBRIC = builder_rubric()


# ---------------------------------------------------------------------------
# The planner
# ---------------------------------------------------------------------------

_HOST = {
    "bevy": """\
The game is written in Rust for the Bevy engine. A host program that is already finished opens the window, loads the \
models and puts any model listed under MODELS into the world by its role name, as many copies as the game code asks for; \
of a role with several looks it takes another one at each place. By itself the host also lets people and animals walk, \
run, look around and never stand in step, turns wheels, tracks and rotors, lights windows and lamps in the dark, and lets the \
land run out into hills and a backdrop. With one line of code each it gives: strike, wince, fall over, duck, talk, wave, work, cheer; an effect \
(explosion, fire, smoke, dust, sparks, muzzle, splash, magic, heal, pickup, leaves, debris, wood, snow, \
lightning, poison, holy, shadow) with light, sound, shake and mark on the ground; ground, sky and weather of a map; roads; people and animals in the \
background who run from loud things; dice that fall anew each round; a memory for best results and opened maps. \
Everything else is the coder's work: laying out the world, camera, controls, rules, computer players and how they react, \
what is on screen, menus. Only light, marks, rings and bars are made from the engine's own shapes, and walls that wear one of \
the pictures of stone, asphalt, dirt or snow. There are no other models or pictures. {sound}""",
    "godot": """\
The game is written in GDScript for the Godot engine. A host scene that is already finished builds a small world, loads \
the models and places a player, an enemy and some props. The game code is one script with a few helpers that the host \
starts once the world is ready. Everything else is the coder's work: controls, rules, camera, computer players, effects, \
what is on screen, menus. Only light, marks, rings, bars and text are made from the engine's own shapes. {sound}""",
}
_SOUND = "The game can play the ready-made sounds listed under SOUNDS each time something happens, and no others."
_SILENT = 'There are no sound files, so do not plan any sound: "sounds" is ["none: no sound files"].'

_TESTER = {
    "bevy": """\
8. The finished game is played by an automatic tester that cannot see or use a mouse. It reads a small list of facts \
about the game and picks from a list of named actions. So each job also says which facts it adds (for example: units \
left on each side, supplies, what is selected, the first step shown now, how many are calm, alert or running away, the name of the map, current objective and progress, and once a round has \
ended "result": "won", "lost" or "draw", always for the player, never only "finished") and which actions (for \
example: "send tanks to the crossroads"). An action is only a name, it never takes numbers or a target: "fly to the \
nearest gun", not "move(x, z)"; the game itself picks the sensible unit or place. An action does the whole thing a \
player would do with mouse and keys, by the same rules, and it must have an effect the facts show.""",
    "godot": """\
8. The game is started without a person at the keys to test it. It has to keep running and look right without any input.""",
}

ARCHITECT = """\
You are the lead developer of a small game studio. You turn a finished game template into the work plan. Then the coder, \
another AI, does your jobs one after the other. Nobody can ask you or the owner anything any more, so every decision \
that is still open is made by you, now, in the plan.

HOW THE CODER WORKS
{host}
For each job the coder sees the template, the reference pictures, the host program, all game code written so far, and \
your instructions for that one job. It does not see your other jobs. After each job the game is built, started and \
photographed. If it does not build or it crashes, the coder gets a few more tries, and then the whole job is thrown \
away. So a job that is too big is lost completely.

RULES FOR THE PLAN
1. {count}. Each job is one sitting: about 200 to 600 lines of new or changed code. Put the riskiest things early and \
the nice-to-have things last.
2. The first job already gives something to play: the first map laid out with the real models and its background life, \
the camera, the controls, the first thing the player does over and over, and the template's first steps that teach it, \
one at a time, each gone when it is done. Nothing more than that.
3. Every later job adds something the player will notice, builds on what is there, and leaves a game that runs.
4. The order after the first job: the main things the player does, then who is against them and how they react, then \
winning and losing with the on-screen display and the rise and fall of a round, then the other features, then menus and \
more maps.
5. Every feature in the template is covered by at least one job; copy its name letter by letter into "covers". Features \
marked as must come first.
6. Build only what the template says. Nothing from "Not in this version". When the template leaves a number open, pick \
one and write it down: metres, seconds, speeds, damage, health, prices, how many. One unit is one metre; use the \
template's own numbers where it has them. Say where things stand on the map in coordinates: x goes east, z goes south, \
the middle of the map is 0, 0. Place them in groups of different size round one landmark, with open ground between; no \
rows, no grid, nothing mirrored. Whoever starts a round gets one of at least three line-ups: other places, other \
opponents or tasks, another order. Write all three down.
7. Use only the role names listed under MODELS. A finished game has no plain boxes and balls in it: for something that has \
no model say which models of the list stand for it (another size, another colour, several together), or leave it out and give \
its task to something that is there. Only when the thing itself is a ball, a cube or a brick is it a shape, and it wears a \
picture or a pattern.
{tester}
9. "instructions" is written to the coder: 700 to 2800 characters, complete on its own, in short clear sentences or \
points. Say what to build, how it behaves, how it looks, what the player sees, and what must keep working. Do not write \
code and do not name files or functions of the engine. What is needed besides, for exactly this job, stands in three \
lists of 1 to 5 short lines, with names and numbers. A plan without them is sent back:
"sounds": "cannon: each time a tank fires", a name from SOUNDS and its moment; not those that play by themselves. What \
stands under NOT AS ASKED or NO SOUND FOR stays silent: plan no sound for it and no other sound in its place.
"effects": "explosion 5 m: where a tank is destroyed", an effect, its size and its moment.
"reacts": who notices what from how far, what they do after which moment, when they give up: "guards: a shot within 40 m; \
half a second later they duck and warn friends within 20 m, then attack; below 30 health they run to the gate". Take it \
from the cast in the template. Things react too: a gate that shakes, crops that bend, a shop that closes.
Only when a job really has none of one kind: ["none: why"].
{shelf}
10. "plain" is read by the owner, who is not technical, right after the job is done, under a picture of the game. One \
sentence of 6 to 16 words about what is in the game now, as you would tell a friend: "Tanks and soldiers go where you \
send them and shoot back." No technical word at all.
"show" says where that picture is taken, so that it shows what this job made: "map: Old Harbour", "page: rules", "action: deal the cards, \
then swap the joker" (test actions, by their names) or a state with one plain sentence on what is seen then: \
"state: the round is lost | The lamp goes out."
11. "done_when": 2 to 4 things somebody can see or do in the running game.

YOUR REPLY
Exactly one JSON object and nothing around it:
{{"jobs": [{{"title": "2 to 5 words", "plain": "...", "show": "...", "instructions": "...", "sounds": ["..."], "effects": ["..."], \
"reacts": ["..."], "systems": ["..."], "covers": ["feature name"], "done_when": ["..."]}}]}}"""

_SHELF = """\
"systems": the general systems this job needs, those another game could use too: finding ways round obstacles, squads \
and orders, places to capture, homing missiles, flying, waves of opponents, inventory, dialogue, quests. Look under \
SYSTEMS ON THE SHELF first: what is there is finished and tested, so plan with it and write its name: "way_finding". \
Only for what is not there: "place_capture: areas a side takes by standing in them", a new name of small letters and _ \
and what it does without a word about this game. It is written once and kept for the next games. What only this game \
needs is no system; [] is fine. When one from the shelf has to do more than it does, or does something wrong, say \
"Change kit_" and its name in the instructions."""

_COUNT_NEW = "Make 3 to 7 jobs: 3 or 4 for a small game, 6 or 7 when there are many features or maps"
_COUNT_CHANGE = """\
The game is finished and works. The owner wants one change, given under THE CHANGE. Make 1 job for it, or 2 or 3 if it \
is really big. Rules 2 and 4 do not apply. Touch only what the change needs and say what has to stay exactly as it is. \
"covers" may be empty"""


_SCREEN_IS_THERE = (
    ("what is on screen, menus.", "the true values for the screen that is ready, and what its buttons do."),
    ("the on-screen display,", "the values on the screen,"),
    ("then menus, more maps", "then what every button of the menus does, more maps"))


def architect_messages(*, engine: str, brief: str, assets: list[dict], template: dict,
                       change: str | None = None, done: list[str] = (),
                       code_size: list[str] = (), left_out: list[dict] = (), screen: str = "",
                       systems: list[str] = (), by_hand: str = "") -> list[dict]:
    sounds = sound_lines(assets)
    system = ARCHITECT.format(
        host=_HOST.get(engine, _HOST["bevy"]).format(sound=_SOUND if sounds else _SILENT),
        tester=_TESTER.get(engine, _TESTER["bevy"]),
        count=_COUNT_CHANGE if change else table_game.count() if engine == "bevy" and table_game.builds(template) else _COUNT_NEW, shelf=_SHELF)
    if screen:  # DEX draws it (hud_step)
        for theirs, ours in _SCREEN_IS_THERE:
            system = system.replace(theirs, ours)
    models = model_lines(assets)
    without = [f"- {item['role']}: {item.get('name') or item['role']}. "
               f"{_text(item.get('look'), 160)}" for item in missing_models(template, assets)]
    parts = ["THE GAME TEMPLATE\n" + brief,
             "MODELS\n" + ("\n".join(models) or "None. Only in this game, whatever rule 7 says, shapes stand for things: "
                           "several together for each, and they wear a picture (stone, asphalt, dirt or snow, in any colour) or glow.")]
    if life_line(assets):
        parts.append("BACKGROUND LIFE, all of it with one line of code\n" + life_line(assets))
    if sounds:
        parts.append("SOUNDS\n" + "\n".join(sounds))
    silent = silent_lines(template, assets) if engine != "bevy" else []
    if silent:
        parts.append("NO SOUND FOR (nobody recorded it; it stays silent)\n" + "\n".join(silent))
    if without:
        parts.append(f"NO MODEL FOUND FOR (say which {'models stand for these, see rule 7' if models else 'shapes make each of these'})\n"
                     + "\n".join(without))
    if engine == "bevy":
        import cast_finder

        nobody = tuple(f"{row['role']}: " for row in cast_finder.missing(template, assets) if row["role"] and "got" not in row)
        lacks = [line for line in cast_lacks.lines(template, assets) if not line.startswith(nobody)]    # those stand above
        if lacks:
            parts.append("NOT AS ASKED (plan with what is there; never let something with another meaning take its place)\n"
                         + "\n".join(f"- {line}" for line in lacks))
        parts.append("WHAT THE HOST CANNOT DO (plan nothing that needs it; when the template asks for it, plan the nearest thing "
                     "that works)\n" + "\n".join(f"- {line}" for line in table_game.limits(standards.limits(), template)))
    parts.append("FEATURE NAMES\n" + ("\n".join(
        f"- {item['name']}{' (must)' if item.get('must', True) else ''}"
        for item in features(template)) or "None."))
    parts.append("SYSTEMS ON THE SHELF\n" + ("\n".join(systems) or "None yet."))
    if not change:
        parts.append(standards.plan_part(template))
    if screen:
        parts.append(screen)
    if done:
        parts.append("ALREADY IN THE GAME\n" + "\n".join(f"- {line}" for line in done))
    if code_size:
        parts.append("GAME CODE SO FAR\n" + "\n".join(f"- {line}" for line in code_size))
    if by_hand:
        parts.append(by_hand)
    if left_out:
        parts.append("LEFT OUT EARLIER, still not in the game. Only when the change asks for one of "
                     "these, make a job for it and give it exactly this title:\n" + "\n".join(
                         f"- {job['title']}: {_text(job['instructions'], 700)}" for job in left_out))
    if change:
        parts.append("THE CHANGE\n" + change)
    else:
        parts.append(builder_rubric(drawn=bool(screen), template=template) + "\nPlan for all of these, not only for the features.")
    parts.append("Write the plan now, as the one JSON object.")
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n\n".join(parts)}]


def screen_wish(text: str) -> str:
    """What the plan for a change needs new on the screen, in its own words; "" for nothing."""
    try:
        return _text(json_object(text).get("screen"), 600)
    except ValueError:
        return ""


def screen_job(title: str, plain_line: str, instructions: str = "") -> dict:
    """The part of a change that DEX does in the file of the screen; with ``instructions`` the coder's part of it."""
    return _job(title, plain_line, instructions, [], [])


def _job(title: str, plain_line: str, instructions: str, covers: list[str],
         done_when: list[str], alive: dict[str, list[str]] | None = None) -> dict:
    title = plain(title, _card(plain(plain_line), 4, 40) or "The next part", 60)
    return {"title": title, "plain": plain(plain_line, f"{title} is in the game.", 200),
            "instructions": instructions[:MAX_JOB_TEXT], "covers": covers,
            **{key: list((alive or {}).get(key) or []) for key in ALIVE},
            "done_when": done_when, "state": "later"}


def _own_sounds(template: dict) -> list[str]:
    """The wishes of the template that have a real sound, each with its name."""
    try:
        return [f"{name}, where this fits: {wish}" for wish, name in list(sound_finder.wished(template).items())[:4]]
    except Exception:                                            # noqa: BLE001 - the plan works without them
        return []


def _own_alive(template: dict, text: str = "") -> dict[str, list[str]]:
    """Sounds, effects and reactions straight from the template, for a job that does not name its own.

    ``text`` is what the job is about: whoever is mentioned there comes first.
    """
    whole = game_template.filled(template)
    if at_the_table := table_game.alive(whole, _own_sounds(whole)):
        return at_the_table
    said = set(game_template.key_words(text))
    acting = sorted(template_life.reacting(whole), key=lambda item: not said & set(
        game_template.key_words(f"{item['name']} {item['role'].replace('-', ' ')}")))
    fight = template_life.is_fight(whole)
    return {
        "sounds": _own_sounds(whole)
                  or ["a sound for everything the player does, when there is one for it"],
        "effects": ["muzzle where somebody shoots, sparks or dust where it hits",
                    "explosion and smoke where something big is destroyed"] if fight else
                   ["pickup where something is collected or finished", "dust or leaves where something moves fast"],
        "reacts": [_text(f"{item['name']}: notices: {item['notices']}. {item['does']}. {item['gives_up']}", 260)
                   for item in acting[:3]] or ["the place itself: things the player touches move, open or make a sound"],
    }


def _systems(value: Any) -> list[str]:
    """["way_finding", "place_capture: areas a side takes"]: a name each, and what a new one does."""
    out = {}
    for line in _texts(value, 6, 240):
        name, _, what = line.partition(":")
        name = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_").removeprefix("kit_")
        if re.fullmatch(r"[a-z][a-z0-9_]{1,36}", name) and name != "none":
            out.setdefault(name, f"{name}: {what.strip()}" if what.strip() else name)
    return list(out.values())


def system_name(line: str) -> str:
    return line.partition(":")[0].strip()


def _alive(item: dict) -> dict[str, list[str]]:
    return {key: _texts(item.get(key), 5, 260) for key in ALIVE}


def parse_jobs(text: str, template: dict, *, change: str | None = None) -> list[dict]:
    """Check the plan. Raises ValueError with words the planner can act on."""
    answer = json_object(text)
    raw = answer.get("jobs")
    if not isinstance(raw, list) or not raw:
        raise ValueError('"jobs" is missing or empty')
    names = {str(item["name"]).strip().lower(): str(item["name"]) for item in features(template)}
    jobs = []
    for number, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise ValueError(f"job {number} is not an object")
        instructions = str(item.get("instructions") or "").strip()
        if len(instructions) < 80:
            raise ValueError(f'job {number}: "instructions" is empty or far too short')
        covers = [names[name.lower()] for name in _texts(item.get("covers"), 12)
                  if name.lower() in names]
        jobs.append(_job(_text(item.get("title"), 80) or f"Part {number}",
                         _text(item.get("plain"), 300), instructions, covers,
                         _texts(item.get("done_when"), 5), _alive(item)))
        jobs[-1]["systems"] = _systems(item.get("systems"))
        if choice := shelf_use.choice(item):
            jobs[-1]["choice"] = choice
        if part_picture.read(show := _text(item.get("show"), 260)):
            jobs[-1]["show"] = show
    if change:
        return jobs[:MAX_JOBS if change.startswith(REST_ORDER) else MAX_CHANGE_JOBS]
    if len(jobs) < 2:
        raise ValueError(f"the plan needs {MIN_JOBS} to {MAX_JOBS} jobs")
    if table_game.builds(template) and len(jobs) > table_game.MOST_JOBS + 1:
        raise ValueError(f"the finished table does most of this game, so the plan has 2 jobs, {table_game.MOST_JOBS} at most: the game with its rules, then how it feels")
    if again := table_game.too_much(jobs, template):
        raise ValueError(again)
    jobs = jobs[:MAX_JOBS]
    holes = [(number, key) for number, job in enumerate(jobs, 1) for key in ALIVE if not job[key]]
    if len(holes) > MAX_HOLES:
        raise ValueError("every job needs the lists \"sounds\", \"effects\" and \"reacts\" (rule 9), 1 to 5 short lines "
                         "each, or [\"none: why\"]. Empty or missing: "
                         + "; ".join(f"job {number} \"{key}\"" for number, key in holes[:12]))
    for number, key in holes:   # one slip is not worth another round
        jobs[number - 1][key] = _own_alive(template, jobs[number - 1]["instructions"])[key]
    covered = {name for job in jobs for name in job["covers"]}
    left = [item for item in features(template) if item["name"] not in covered]
    if any(item.get("must", True) for item in left):
        # The coder sees the template, so the names are enough to pick them up.
        lines = "\n".join(f"- {_feature_line(item)}" for item in left)
        if len(jobs) < MAX_JOBS:
            jobs.append(_job("What was still missing",
                             "The last promised things are in the game.",
                             "Add these features from the template, which no earlier job did:\n"
                             + lines, [item["name"] for item in left], [], _own_alive(template, lines)))
        else:
            last = jobs[-1]
            last["instructions"] = (last["instructions"][:MAX_JOB_TEXT - len(lines) - 40]
                                    + "\n\nAlso add from the template:\n" + lines)[:MAX_JOB_TEXT]
            last["covers"] += [item["name"] for item in left]
    return standards.cover(jobs, template, answer.get("standard"), room=MAX_JOB_TEXT)


def _feature_line(item: dict) -> str:
    done = "; ".join(_texts(item.get("done_when"), 6, 200))
    return f"{item['name']}: {_text(item.get('about'), 300)}" + (f" Done when: {done}." if done else "")


def _missing_parts(change: str, left_out: list[dict]) -> list[dict]:
    """One job for each part that a "build the rest" names, as it was planned the first time."""
    names = change[len(REST_ORDER):].split(REST_WISH)[0].rstrip(".").split("; ")
    known = {job["title"]: job for job in left_out}
    return [{**known[name], "state": "later", "problem": ""} if name in known else
            {**_job(name, "", f"Build this part of the game template, which is still missing in the game: {name}. "
                              "Everything that already works keeps working.", [], []), "title": name}
            for name in dict.fromkeys(names) if name][:MAX_JOBS]


def own_jobs(template: dict, *, change: str | None = None, left_out: list[dict] = (), taught: bool = False) -> list[dict]:
    """The plan DEX makes itself when no planner answered. ``taught``: DEX shows the first steps of a new player in this game."""
    if change and change.startswith(REST_ORDER):
        return _missing_parts(change, left_out)
    if change:
        return [_job("Your change", "Your change is in the game.",
                     "The owner of the finished game wants this change:\n" + change[:1800]
                     + "\n\nMake exactly this change. Everything else in the game keeps working "
                       "and keeps looking as it does now.", [], [_text(change, 200)])]
    if table_game.builds(template):
        return standards.cover(table_game.own_jobs(template, _job, lambda text: _own_alive(template, text), [str(item["name"]) for item in features(template)]), template, room=MAX_JOB_TEXT)
    play, world, screen = (_section(template, key) for key in ("play", "world", "screen"))
    maps = [item for item in world.get("maps") or [] if isinstance(item, dict)]
    first = maps[0] if maps else {}
    found = features(template)
    whole, own = game_template.filled(template), _own_alive(template)
    steps = "; ".join(f"{item['do']} ({item['press']})" for item in whole["play"]["first_steps"])
    walks, loses = game_kinds.has_places(game_kinds.of(whole)), game_kinds.loses(whole)
    jobs = [_job(
        *(("The world and the controls", "You can move around in the first map.") if walks else ("The table and the controls", "The table is there, and you can make a first move.")),
        f"Build the first playable version. Lay out the {'first map' if walks else 'table and the room around it'} with the models: "
        f"{_text(first.get('name'), 60)}. {_text(first.get('layout'), 700)}\n"
        f"Camera: {_text(play.get('camera'), 300)}\n"
        "All controls from the template react. The player can already do the first step of the "
        f"game: {_text((_texts(play.get('loop'), 1) or [''])[0], 200)}\n"
        + (f"Show a new player these first steps, one at a time, each gone when it is done: {steps}\n" if steps and not taught else "")
        + "Leave winning, losing and the other features for later jobs.",
        [], [f"The {'first map' if walks else 'table'} is on screen with its models", "The controls react"],
        {**own, "reacts": [f"background life: {line}" for line in whole["world"]["life"]] or own["reacts"]})]
    size = 1 if len(found) <= 3 else 2
    for start in range(0, len(found), size):
        batch = found[start:start + size]
        names = [str(item["name"]) for item in batch]
        jobs.append(_job(names[0], " and ".join(names) + (" are" if len(names) > 1 else " is")
                         + " in the game now.",
                         "Add these features from the template to the game:\n"
                         + "\n".join(f"- {_feature_line(item)}" for item in batch)
                         + "\nEverything that already works keeps working.",
                         names, _texts(batch[0].get("done_when"), 4),
                         _own_alive(template, " ".join(map(_feature_line, batch)))))
    jobs = jobs[:MAX_JOBS - 1]
    covered = {name for job in jobs for name in job["covers"]}
    rest = [item for item in found if item["name"] not in covered]
    beats = whole["play"]["beats"]
    finish = ["Finish the game so it can be won and lost." if loses else "Finish the game so it can be played to its end. Nobody can lose it.",
              "One round goes like this, with three different line-ups in turn: " + "; ".join(beats) if beats else "",
              f"Win: {_text(play.get('win'), 300)}", *([f"Lose: {_text(play.get('lose'), 300)}"] if loses else []),
              "On screen while playing: " + "; ".join(line for line in _texts(screen.get("hud"), 8, 160) if not (taught and first_steps.asks_for_them(line))),
              "Menus: " + "; ".join(_texts(screen.get("menus"), 6, 160))]
    if len(maps) > 1:
        finish.append("Add the other maps in a simple form: " + "; ".join(
            f"{_text(item.get('name'), 40)} ({_text(item.get('objective'), 160)})"
            for item in maps[1:4]))
    if rest:
        finish.append("Also: " + "; ".join(_feature_line(item) for item in rest))
    jobs.append(_job("Winning, losing and the screen" if loses else "The end and the screen",
                     f"You can {'win and lose' if loses else 'play it to its end'}, and the screen shows how you are doing.",
                     "\n".join(finish), [item["name"] for item in rest],
                     ["The game can be won", "The game can be lost"] if loses else ["The game can be played to its end"], own))
    return standards.cover(jobs, template, room=MAX_JOB_TEXT)


_ALIVE_LABELS = {"reacts": "Who reacts to what, and how", "effects": "Effects", "sounds": "Sounds"}


def _alive_parts(job: dict) -> list[str]:
    out = []
    for key, label in _ALIVE_LABELS.items():
        lines = [line for line in job.get(key) or [] if not re.match(r"none\b", line, re.I)]
        if lines:
            out.append(f"{label}:\n" + "\n".join(f"- {line}" for line in lines))
    return out


def job_text(job: dict, *, done: list[str] = (), lost: list[str] = (), change: str | None = None,
             limit: int = 4000, ready: Iterable[str] = (), file: str = "src/game/kit_{}.rs") -> str:
    """The full instructions for the coder: the job plus where the game stands.

    ``ready``: names of systems that are already in the project, from the shelf or from an earlier job."""
    parts = [f"JOB: {job['title']}", shelf_use.exchange_text(job), job["instructions"], *_alive_parts(job)]
    known, new = [], []
    for line in job.get("systems") or []:
        (known if system_name(line) in set(ready) else new).append(line)
    if known:
        parts.append("Use these finished systems, do not write them again: " + ", ".join(map(system_name, known)))
    if new:
        parts.append("New general systems, each in a kit_ file of its own that knows nothing about this game:\n" + "\n".join(
            f"- {file.format(system_name(line))}: {line.partition(':')[2].strip() or system_name(line).replace('_', ' ')}"
            for line in new))
    if job.get("done_when"):
        parts.append("Done when:\n" + "\n".join(f"- {item}" for item in job["done_when"]))
    if change:
        parts.append("The owner's own words for this change: " + _text(change, 500))
    if done:
        parts.append("Already in the game, keep it working: " + "; ".join(done))
    if lost:
        parts.append("Not in the game, an earlier try failed, so do not rely on it: "
                     + "; ".join(lost))
    return _fit(parts, limit)


def smaller_job_text(job: dict, problem: str, *, done: list[str] = (), limit: int = 4000, ready: Iterable[str] = ()) -> str:
    """The second chance: the heart of the job, written as simply as possible."""
    first = (job.get("done_when") or [job["plain"]])[0]
    parts = [f"JOB, SMALLER VERSION: {job['title']}",
             "This job was tried and did not work, so all of it was undone. Do a much smaller "
             "version now: only what is needed for this one thing: " + first,
             "Write little code, in the simplest way you know, copying the style of the code that "
             "already runs. Leave out everything that is not needed for it.",
             "Finished systems that are in the project, use them for it: " + ", ".join(known)
             if (known := [name for line in job.get("systems") or [] if (name := system_name(line)) in set(ready)]) else "",
             "What went wrong last time:\n" + str(problem or "")[:900],
             "The full job, only as background:\n" + job["instructions"][:1300]]
    if done:
        parts.append("Already in the game, keep it working: " + "; ".join(done))
    return _fit(parts, limit)


_MODELS_ONLY = ("Things and people are the ready-made models of the list. Take the one DEX has just brought in for this, else the one that comes "
                "nearest, and set it where it belongs. Never build one from simple shapes, except what DEX names as not on the shelf.")


def _repair_of(item: dict) -> str:
    """The advice, with what the next helper has to know: what was tried before, and that no shape stands in for a model."""
    return "\n   ".join(filter(None, [item["fix"], _MODELS_ONLY if fault_places.MODELS in (item.get("in") or ()) else "", item.get("tried")]))


def fix_text(problems: list[dict], events: list[str], *, limit: int = 4000, screen: str = "", models: str = "") -> str:
    """One coder job for the worst problems of a test. ``screen``: what DEX has just changed on the screen it draws (hud_mend.for_code);
    ``models``: what it has just fetched (cast_fetch.for_code)."""
    parts = ["JOB: Repair the game",
             "The game was just played and looked at. Repair these problems, the first one first. "
             "Do not add anything new, and keep everything that works."]
    heads = [f"{number}. SEEN: {item['what']}\n   REPAIR: " for number, item in enumerate(problems, 1)]
    parts += [text for text in (screen, models) if text]
    room = limit - sum(len(part) + 2 for part in parts + heads)
    parts += [head + fix for head, fix in zip(heads, _shares([_repair_of(item) for item in problems], room))]
    if events:
        parts.append("What the automatic player did and what changed:\n"
                     + "\n".join(events[-14:]))
    return _fit(parts, limit)


def polish_text(problems: list[dict], *, small: list[dict] = (), limit: int = 4000, screen: str = "", models: str = "") -> str:
    """One coder job for the weakest sides of a game that already works (see ``quality.weakest``).

    ``small``: problems nobody would repair for their own sake, done as well while there is room.
    """
    parts = ["JOB: Make the game better",
             "The game runs. A strict tester graded it and these are its weakest sides, the worst first. Lift every one "
             "of them so clearly that he sees or hears the difference at once. Nothing that works may get lost: every "
             "feature, control, map, text and test action stays. Use the models, sounds and effects that are there "
             "before you draw something yourself."]
    parts += [text for text in (screen, models) if text]
    room = max(300, (limit - 700 - len(screen) - len(models)) // max(1, len(problems)))
    parts += [f"{number}. {_fit([item['fix']], room)}" for number, item in enumerate(problems, 1)]
    if small:
        parts.append("If the above does not take care of it already, put these small things right as well:")
        for item in small:
            line = f"- {item['what']} {_fit([item['fix']], 420)}"
            if len(_fit([*parts, line], 10 ** 6)) > limit:
                break
            parts.append(line)
    return _fit(parts, limit)


def _shares(texts: list[str], room: int) -> list[str]:
    """Texts that share the room. What a short one leaves over goes to the long ones, so a list of calls arrives whole."""
    out, left = list(texts), room
    for place, number in enumerate(sorted(range(len(texts)), key=lambda number: len(texts[number]))):
        out[number] = _fit([texts[number]], max(700, left // (len(texts) - place)))
        left -= len(out[number])
    return out


def _fit(parts: list[str], limit: int) -> str:
    text = "\n\n".join(part for part in parts if part)
    return text if len(text) <= limit else text[:limit - 4].rstrip() + " ..."


# ---------------------------------------------------------------------------
# The reviewer
# ---------------------------------------------------------------------------

REVIEWER = """\
You are the head tester of a small game studio. An automatic player has just played the game. You look at the real \
screenshots and at the facts of that test, and you decide what works and what has to be repaired. Your "fix" goes to the \
developer, an AI, word for word. Your "works" and "what" are read by the owner of the game, who is not technical.

HOW YOU JUDGE
- Only by evidence. Something works when a screenshot shows it or the facts of the test prove it. Hoping is not evidence.
- The developer had to show every feature in the state of the game and in its list of actions. So a feature of the \
template that leaves no trace at all, no action, nothing in the state, nothing in the screenshots, is missing from the \
game. That is a problem of its own, bad 2, and the fix says what to build.
- A point of the checklist whose feature is there but which this test did not show goes in "not_checked". Do not turn it \
into a problem and do not call it working.
- Every problem names its "evidence": "picture 3", or the words of the facts that show it. "No picture shows it" is no \
evidence: a thing nobody looked at goes in "not_checked" in a few words, such as "the settings page". When something on a \
page does nothing, name that thing and not only the page.
- What the facts prove to work is not broken, whatever a picture seems to say. A page of the menus that was opened and left \
by its buttons opens. A round that went on after the pause goes on. A picture shows one single moment, and the words beside \
it say which page or moment that is, so do not take one page for another.
- How fast the game runs is counted, not seen. When the computer was busy with other programs the number says nothing \
against the game: "not_checked", never a problem.
- The facts say what each action changed. An action that was tried and never changed anything is a problem, unless it \
only makes sense in a situation that never came up. An action nobody tried says nothing.
- The automatic player gives its orders by their names, not with the mouse, and it plays badly. Losing, or not finishing \
the map, is no problem by itself.
- Look at every person and animal by itself: bent over, lying on a table, kneeling where he should stand, in the air, in the \
floor or in a thing is bad 2, however fine the rest is. The facts measured bodies on their bones.
- Look hard at the screenshots of the game: Is anything there at all? Can you tell what the player should look at? Do \
things float, sink into the ground, overlap, stand in a heap, face the wrong way? Are sizes right next to each other? Is \
text cut off, on top of other text, or too small to read? Is it too dark or washed out?
- The reference pictures show the look the owner asked for. Hold the game against them. Report as a problem only what \
code can change: the height and angle of the camera, light, colours, sizes, distances, how full the place looks, effects, \
text.
- "bad": 3 = nobody can play this: it does not start, closes by itself, the picture is black or empty, nothing reacts, or \
the main thing you do is impossible. 2 = something the template promises is missing or plainly broken, or important text \
cannot be read. 1 = it could look or feel better.
- At most 6 problems, the worst first. If something is fine, leave it alone. An empty list is a good answer when it is true.
- Sometimes you get a numbered list of the problems the version before had. The developer has just worked on some of them. \
Check every one. Its number goes in "fixed" only when this test shows that it is gone. If it is still there, report it \
again and put its number in "earlier", also when you would now find other words for it or a part of it: one thing never gets \
two entries. It is "still there" only when you see it in this test; when this test did not look at it, leave its number out \
of "fixed" and do not report it. Its number in "fixed" also when the facts prove that it was never broken. These do not count for the 6.
- Sometimes the owner has just asked for a small change. Then every problem gets "by_change": true when the change brought \
it, when the change is not done right, or when it is what the owner wanted to have repaired; and false when it has nothing \
to do with the change. A change nobody would notice, or that does something else than he asked for, is bad 2.

THE LEDGER
The ledger lists every promise of the template and what is known about it. "In the game" and "NOT in the game" were \
counted, so do not argue with them. Everything marked "open" is your job: look for it in the pictures. In "seen" you list \
the ones a picture answers: "yes" when it shows the thing, "partly" when a piece of it is missing, and "no" only for ids \
that begin with hud, because those always have to be on the screen while playing. "by" names the picture: "picture 3". \
Leave out every id that no picture answers. Never guess.

THE GRADES
After that you grade the game from 0 to 5 in ten subjects. You are strict. The owner wants a game people would pay for and \
does not need kindness. 0 means it is not there at all. Something that merely exists is a 2. A picture that looks like a test \
scene is a 1 for "look", whatever stands in it. Give a 3 only when every word of the 3 is true, and a 4 only when a \
picture or a counted fact proves it. When you hesitate between two grades, take the lower one.
{rubric}
- Each grade has "because": one sentence with what you saw in which picture, or which counted fact shows it. And "lift": \
the ONE change that would lift this grade most, written to the developer, concrete, with numbers.
- A grade under 3 also has "say": one short sentence for the owner, what he would notice in this very game: "Every street \
looks the same and nobody walks there." No numbers, no technical words.
- You cannot hear. Grade "sound" only from the counted sounds and the silent seconds. Without such a count leave it out.
- Leave out any subject this test says nothing about. No pictures but of menus: no "look", "variety", "effects" or "hud". A "maps" \
grade needs pictures of every map; one map alone is at most a 2.
- Sometimes you get the grades of the version before. Change one only when this test shows a difference.
- Sometimes you also get pictures of the version before and the subjects the developer has just worked on. Then "compared" \
says for each of these subjects what a player would say who sees both next to each other: "better", "same" or "worse". \
"better" only when it is seen at once. The grades stay as strict as ever, whatever you write there.

HOW YOU WRITE
- "works": 3 to 8 short sentences for the owner, about things in the game: "Your tanks drive to where you send them." \
Fewer if less is proven. "by" is the proof: "picture 3", or words copied from the facts. What happens in the play is proven \
only by a picture of the play or a counted fact, never by the start or a menu; without one it goes in "not_checked".
- "what": one short sentence for the owner, what is wrong as seen by a player: "The enemy soldiers do not shoot back." \
No technical words, nothing about tests, facts or lists.
- "about": the subject it belongs to, one of the ten names under THE GRADES.
- "fix": two to five sentences for the developer: what you saw or which fact shows it, what should happen instead, with \
numbers where they help, and the likely cause if you can tell.
- "where": where that is repaired, and the fix is written for that place. "models" when a thing or a person is missing or is \
the wrong one: those are ready-made models that a search finds, so name what to look for and never ask to build it out of \
simple shapes. "sounds" for what one hears: say which sound, at which moment, and what it should be ("a wooden click"). "screen" \
for what the file of the screen says, when there is one. Else "code".

YOUR REPLY
Exactly one JSON object and nothing around it:
{"works": [{"what": "...", "by": "picture 3"}], "problems": [{"what": "...", "fix": "...", "evidence": "picture 3", "bad": 1, "about": "look", "where": "code", "earlier": null, "by_change": null}], \
"not_checked": ["1.2"], "fixed": [1], "seen": [{"id": "hud.1", "seen": "yes", "by": "picture 2"}], "compared": {}, \
"grades": {"look": {"grade": 2, "because": "...", "lift": "...", "say": "..."}, "variety": {"grade": 1, "because": "...", \
"lift": "...", "say": "..."}}}"""


def _anchors(subjects: dict[str, dict]) -> str:
    return "\n".join(f'"{key}" ({item["title"]})\n' + "\n".join(f"  {grade}: {line}" for grade, line in item["anchors"].items())
                     for key, item in subjects.items())


REVIEWER = REVIEWER.replace("{rubric}", _anchors(SUBJECTS))


def reviewer_rules(template: dict | None) -> str:
    """REVIEWER with the grades in the words of this kind of game: nobody looks for shots at a card table."""
    return REVIEWER.replace(_anchors(SUBJECTS), _anchors(craft_words.subjects(SUBJECTS, template)))


def play_facts(record: dict | None, *, by: str) -> dict:
    """A live-test record boiled down to what a reviewer needs."""
    record = record or {}
    whole = isinstance(record.get("rounds"), list)   # rounds were played, whoever took the last part
    part = record.get("jev") if by == "jev" and not whole else record.get("bridge")
    part = part if isinstance(part, dict) else {}

    def number(value: Any) -> float:
        return float(value) if isinstance(value, (int, float)) and abs(value) < 1e9 else 0.0
    events, watched = [], 0
    actions = record.get("actions") if isinstance(record.get("actions"), list) else []
    for item in actions:
        if not isinstance(item, dict) or not item.get("choice"):
            continue
        watched += bool(item.get("watched"))
        changed = item.get("changed")
        effect = "; ".join(_texts(changed, 12)) if changed else (
            "nothing changed" if changed is not None else "")
        if not item.get("applied", True):
            effect = "the game did not accept it"
        what = "(only watched)" if item.get("watched") else item["choice"]
        events.append(f"{number(item.get('at')):.0f}s {what}"
                      + (f" -> {effect}" if effect else ""))
    states = [item for item in actions
              if isinstance(item, dict) and str(item.get("error") or "").startswith("state")]
    offered = {name: str(about) for name, about in part["offered"].items()} if isinstance(part.get("offered"), dict) else {}
    choices = part.get("choices") if isinstance(part.get("choices"), dict) else {}
    return {
        "by": by, "whole": bool(whole and record["rounds"]), "seconds": round(number(record.get("duration_seconds"))),
        "calls": max(0, int(number(part.get("calls"))) - watched), "offered": offered,
        "choices": {name: count for name, count in choices.items() if isinstance(count, int)},
        "no_effect": _texts(part.get("no_effect"), 200), "never_tried": _texts(part.get("never_tried"), 200),
        "final": part.get("final"), "empty": _texts(part.get("empty"), 40, 60),
        "events": _texts(record.get("story"), 45, 400) or events, "silent": len(states),
        "crashed": bool(record.get("closed_by_itself")), "printed": _text(record.get("printed"), 1500),
        "log": _text(record.get("log"), 1800),
        "controls": [item for item in record["controls"] if isinstance(item, dict)]
        if whole and isinstance(record.get("controls"), list) else [],
        "menus": [item for item in record["menus"] if isinstance(item, dict) and item.get("what")]
        if whole and isinstance(record.get("menus"), list) else [],
        "pressed": sorted(_pressed(record)), "filled": _filled(record), "effects": _effects(actions),
        "words": _texts(record.get("words"), 400, 120),
    }


def _effects(actions: list) -> dict[str, str]:
    """What became of every action, in words. "Nobody looked" and "nothing" are not the same, and neither is an effect."""
    seen: dict[str, list] = {}
    mine: set[str] = set()      # those of which one change at least was their own work
    for item in actions:
        if isinstance(item, dict) and item.get("choice") and "changed" in item and item.get("applied", True):
            seen.setdefault(str(item["choice"]), []).append(item["changed"])
            mine |= {str(item["choice"])} if item["changed"] and item.get("sure") is not False else set()
    return {name: "had an effect" if name in mine else "something changed at that moment, perhaps by itself" if any(rows) else "nobody could see what it did" if all(row is None for row in rows) else
            "nothing changed the one time somebody looked" if sum(row is not None for row in rows) == 1 else "NEVER changed anything"
            for name, rows in seen.items()}


def _pressed(record: dict) -> set[str]:
    """The buttons and pages of the screen that did something in this test."""
    acts = [item for item in record.get("actions") or [] if isinstance(item, dict) and item.get("applied", True) and item.get("changed")]
    names = {str(item.get("choice")) for item in acts}
    for row in record.get("menus") or []:
        if isinstance(row, dict) and row.get("what") == "page" and row.get("works"):
            names |= {str(row.get("opened_by")), str(row.get("back_by")), "hud:" + str(row.get("page")).replace(" ", "_")}
    return {name.removeprefix("hud:").split("=")[0] for name in names if name.startswith("hud:")}


def _filled(record: dict) -> bool:
    """Did the running game say itself which parts of its screen nobody fills? It can after a few seconds of a round."""
    seconds = [item.get("seconds") for item in record.get("rounds") or [] if isinstance(item, dict) and not item.get("failed")]
    return record.get("screen_told") is True and any(isinstance(item, (int, float)) and item >= 20 for item in seconds)


def _menu_line(row: dict, shown: list[str] | None = None) -> str:
    """What became of one page of the menus, one button on it, or the pause. ``shown`` says what the pictures show that the
    reviewer gets, when that is known: he takes ten at most, and there may be more pages."""
    page = _text(row.get("page"), 40)
    if row["what"] == "pause":
        if row.get("goes_on") is None and not row.get("works"):
            return f"pause with {row.get('opened_by')}: nothing was seen to stand still"
        moved = ", ".join(_texts(row.get("moved"), 3, 60))
        return (f"pause with {row.get('opened_by')}: " + ("everything stood still" if row.get("works") else
                                                         "something still moved" + (f" ({moved})" if moved else "")) + ". "
                + (f"Then {row.get('back_by')}: the same round WENT ON, seen by {_text(row.get('by'), 120)}. Continuing works" if row.get("goes_on") else
                   f"Then the round did NOT go on: {_text(row.get('by'), 120)}" if row.get("goes_on") is False else
                   (f"{row['back_by']} led out of it. " if row.get("back_by") else "") + "Whether the round goes on afterwards was not seen"))
    if row["what"] == "page":
        line = f"page \"{page}\": opened with {row.get('opened_by')} from \"{_text(row.get('from'), 40) or 'the menu before'}\", so it opens. " + (
            f"{row['back_by']} led back" + (f" to \"{_text(row.get('back_to'), 40)}\"" if row.get("back_to") else "") if row.get("back_by")
            else "No button leads back" if "back_by" in row else "Nobody tried to leave it")
        if row.get("option"):
            changed = _texts(row.get("option_changes"), 3, 120)
            line += f". {row['option']} on it: " + ("; ".join(changed) if changed else "nothing in the state changed")
        given = row.get("picture") and (shown is None or any(f'the page "{row.get("page")}"' in label for label in shown))
        return line + ("" if given else ". There is no picture of it, so nobody can say how it looks")
    use = {"back": ", which should lead back", "resume": ", which should go on with the game"}.get(str(row.get("for")), "")
    return f"button {row.get('press')} on \"{page or 'the menu'}\"{use}: pressed three times, and nothing came of it" + (
        "" if row.get("sure") else ", but the game was too slow to be sure")


def _counted(value: Any, most: int = 14) -> str:
    """{"ruined-house": 16} or [{"name", "count", "near"}] as "ruined-house 16x (9 near)"."""
    items = [{"name": name, "count": count} for name, count in value.items()] if isinstance(value, dict) else \
        [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []
    items = [item for item in items if isinstance(item.get("count"), (int, float)) and item["count"]]
    items.sort(key=lambda item: -item["count"])
    return ", ".join(f"{_text(item.get('name'), 40)} {item['count']:g}x"
                     + (f" ({item['near']} near)" if item.get("near") else "") for item in items[:most])


def _percent(value: Any) -> str:
    return f"{value * 100:.0f}%" if isinstance(value, (int, float)) else "?"


def _too_busy(census: dict) -> bool:
    """Other programs ran beside the game, and what it could do alone is not known."""
    from census import LIMITS
    busy = census.get("machine_busy")
    return isinstance(busy, (int, float)) and busy >= LIMITS["busy"][0]


def census_text(census: dict) -> str:
    """What was counted in the running game, in one paragraph. Leaves out what nobody counted."""
    def part(key: str) -> dict:
        return census[key] if isinstance(census.get(key), dict) else {}

    out = [f"{_text(census.get('map'), 60) or 'The map'}, {census.get('seconds', '?')} seconds"]
    if part("fps").get("mean") is not None:
        out.append(f"{part('fps')['mean']} pictures a second, at worst {part('fps').get('low', '?')}" + (
            f" (the computer was {_percent(census['machine_busy'])} busy, so other programs slowed it down and this says nothing about the game)"
            if _too_busy(census) else ""))
    if "models" in census:
        out.append("standing there: " + (_counted(census["models"]) or "nothing"))
    if census.get("models_in_game") == 0:
        out.append("no ready model was found for this game, so shapes with a picture on them stand for things")
    actors = part("actors")
    if actors:
        line = f"{actors.get('total', '?')} units and people, {_percent(actors.get('moving_share'))} of them moving"
        if actors.get("idle_still_share") is not None:
            line += f", {_percent(actors['idle_still_share'])} of the waiting ones stand like posts"
        if actors.get("reacted") is not None:
            line += f", {actors['reacted']} reacted to something"
        stuck = [item for item in actors.get("stuck") or [] if isinstance(item, dict)] \
            if isinstance(actors.get("stuck"), list) else []
        out.append(line + "".join(f", stuck: {_text(item.get('who'), 40)} for {item.get('seconds', '?')} s"
                                  for item in stuck[:4]))
    if said := bodies.text(census):
        out.append(said)
    if isinstance(census.get("bare"), (int, float)):
        out.append(f"{_percent(census['bare'])} of the ground is empty")
    if census.get("animals") is not None:
        out.append(f"animals: {census['animals']}")
    for key in ("effects", "sounds"):
        if key in census:
            out.append(f"{key}: " + (_counted(census[key]) or (
                "none at all" if key == "sounds" else "only what the game draws by itself, look at the pictures")))
    if census.get("silent_seconds") is not None:
        out.append(f"silent for {census['silent_seconds']} seconds")
    if part("hud"):
        out.append("on the screen: " + ", ".join(f"{_text(key, 20).replace('_', ' ')} {_text(value, 60)}"
                                                 for key, value in part("hud").items()
                                                 if isinstance(value, (int, float, str))))
        cut = _texts(part("hud").get("cut"), 5, 60)
        out += ["cut off: " + ", ".join(cut)] if cut else []
    return "; ".join(out) + "."


def _facts_text(facts: dict) -> str:
    lines = []
    if facts.get("starts") is False:
        lines.append("The game did not start.")
    if facts.get("crashed"):
        lines.append("The game closed by itself during the test.")
    if not facts.get("by"):
        lines.append("Nobody could play the game this time; judge by the screenshots only.")
    else:
        who = "An automatic player that goes for the goal, one round after the other," if facts.get("whole") else \
            "An AI player" if facts["by"] == "jev" else "A simple player that just tries things"
        lines.append(f"{who} played for {facts['seconds']} seconds and did {facts['calls']} actions.")
    if facts.get("offered"):
        lines.append("Actions the game offers, how often each was used, and whether it ever "
                     "changed anything:")
        for name, about in list(facts["offered"].items())[:40]:
            used = facts["choices"].get(name, 0)
            effect = ("never tried" if not used else (facts.get("effects") or {}).get(name) or (
                      "NEVER changed anything" if name in facts["no_effect"] else "had an effect"))
            lines.append(f"- {name} ({about[:120]}): {used}x, {effect}")
    elif facts.get("by"):
        lines.append("The game offered no actions of its own.")
    if facts.get("controls"):
        lines.append("The real keys and clicks, each tried once:")
        lines += [f"- {_text(item.get('press'), 40)}: {_text(item.get('by'), 160)}"
                  + (" (not a proof of anything: a click may have hit nothing)" if item.get("worked") is None else "")
                  for item in facts["controls"][:12]]
    if facts.get("menus"):
        lines.append("The menus and the pause. Every button was pressed by itself, and the player waited until the game had handled it:")
        lines += [f"- {_menu_line(item, facts.get('labels'))}." for item in facts["menus"][:14]]
    if facts.get("censuses"):
        lines.append("Counted in the running game, by the game itself:")
        lines += [f"- {census_text(item)}" for item in facts["censuses"][:6]]
    if facts.get("faults"):
        lines.append("What playing and counting showed to be wrong (it is on the repair list already, so leave it out of "
                     "\"problems\", and let it count in the grades):")
        lines += [f"- {item['what']}" for item in facts["faults"][:12]]
    if facts.get("hints"):
        lines.append("What the counts let us suspect. In some kinds of game it is just right, so nobody has put it on a list. "
                     "Report it only when it is wrong for this game and a picture shows it:")
        lines += [f"- {item['what']}" for item in facts["hints"][:6]]
    if facts.get("events"):
        lines.append("What happened, in order:")
        lines += facts["events"][:45]
    if facts.get("final"):
        lines.append("The state of the game at the end: "
                     + json.dumps(facts["final"], ensure_ascii=False, default=str)[:2500])
    return "\n".join(lines)


def reviewer_messages(*, brief: str, template: dict, facts: dict, shots: int, pictures: int,
                      lost: list[str] = (), change: str | None = None,
                      before: list[dict] = (), ledger: str = "", labels: list[str] = (),
                      grades: dict | None = None, earlier: list[str] = (), worked_on: list[str] = (),
                      screen: str = "", screen_shown: bool = False) -> list[dict]:
    """Text part only; autobuild adds the images in the order named here: of the game, of its approved screen, of the
    wished look, of the version before.

    ``before`` are the problems the last repair was meant to solve, ``ledger`` is
    ``quality.ledger_text``, ``labels`` say what each picture of the game shows and
    ``grades`` are those of the version before. ``earlier`` says what the very last pictures show,
    which are of the version before, and ``worked_on`` are the subjects to compare. ``screen`` is
    ``hud_step.for_reviewer``, ``screen_shown`` says that its picture is sent along.
    """
    listed = [f"{item['id']} {item['feature']}: {item['check']}" for item in checks(template)]
    parts = ["THE GAME TEMPLATE\n" + _for_reviewer(brief),
             "CHECKLIST\n" + ("\n".join(listed) or "Empty."),
             "FACTS OF THE TEST\n" + _facts_text({**facts, "labels": list(labels)} if labels else facts)]
    if screen:
        parts.append(screen)
    if ledger:
        parts.append("THE LEDGER\n" + ledger)
    if kind := game_kinds.judge_part(template):
        parts.append(kind)
    if grades:
        parts.append("GRADES OF THE VERSION BEFORE\n" + "\n".join(
            f"{key}: {item['grade']}, {_text(item.get('because'), 200)}" for key, item in grades.items()))
    if change:
        parts.append("THE OWNER JUST ASKED FOR THIS CHANGE, so look at it first\n" + change[:1500])
    if lost:
        parts.append("KNOWN TO BE MISSING (do not report these again)\n"
                     + "\n".join(f"- {line}" for line in lost))
    if before:
        parts.append("EARLIER PROBLEMS, of the version before\n" + "\n".join(
            f"{number}. {item['what']} {item['fix'][:400]}" for number, item in enumerate(before, 1)))
    shown = []
    if shots:
        shown.append(f"the first {shots} show the real game" + ("" if any(labels) else ", oldest first") if shots > 1
                     else "the first one shows the real game")
    if screen_shown:
        shown.append(f"picture {shots + 1} is the approved picture of the screen, not of the game")
    wished = shots + bool(screen_shown)
    if pictures:
        shown.append(f"pictures {wished + 1} to {wished + pictures} are reference pictures" if pictures > 1
                     else f"picture {wished + 1} is a reference picture")
    parts.append("PICTURES\n" + ("; ".join(shown) + "." if shown else
                                 "None this time. Judge by the facts only, and say nothing about looks.")
                 + "".join(f"\nPicture {number}: {label}" for number, label in enumerate(labels[:shots], 1) if label))
    if earlier and worked_on:
        parts.append("THE VERSION BEFORE, at the very end, only to compare with; never judge the new game by it"
                     + "".join(f"\nPicture {number}: {label or 'the version before'}"
                               for number, label in enumerate(earlier, wished + pictures + 1))
                     + "\nSay under \"compared\" whether these got better: " + ", ".join(worked_on) + ".")
    parts.append("Give your verdict now, as the one JSON object.")
    return [{"role": "system", "content": reviewer_rules(template)},
            {"role": "user", "content": "\n\n".join(parts)}]


def _for_reviewer(brief: str) -> str:
    """The whole template without the parts that say nothing about the game itself."""
    return re.sub(r"\n\[(?:tech|choices|trailer)\] .*?(?=\n\[\w+\] |\Z)", "", brief, flags=re.S)


def _hard_problems(facts: dict) -> list[dict]:
    """What the test proves without anybody's opinion."""
    found = []
    last = "\n".join(facts.get("events") or [])[-900:]
    if facts.get("starts") is False:
        found.append({"what": "The game does not start.", "bad": 3,
                      "fix": "The packaged game did not come up when it was started. Make sure "
                             "nothing at start-up can fail or wait forever."})
    if facts.get("blank"):
        found.append({"what": "You see nothing but an empty screen.", "bad": 3,
                      "fix": "The photo of the running game is one single colour. Make sure the "
                             "camera stands outside of everything, looks at the action and has "
                             "light, and that no full-screen panel covers the picture."})
    if facts.get("crashed"):
        found.append({"what": "The game closes by itself while you play.", "bad": 3,
                      "fix": "The program ended in the middle of the test. Look for anything that can "
                             "fail after some play time: a missing entity, an index past the end, "
                             "dividing by zero, two systems that need the same data. Handle the "
                             "missing case instead of stopping. The last actions were:\n" + last
                             + (f"\nThe game wrote at the end:\n{facts['printed']}" if facts.get("printed") else "")
                             + (f"\nIts log:\n{facts['log']}" if facts.get("log") else "")})
    elif facts.get("by") in ("jev", "rounds") and not facts.get("offered") and not any(
            isinstance(item, dict) and item.get("kind") == "not ready" for item in facts.get("faults") or []):
        final = facts.get("final")
        error = str(final.get("error") or "") if isinstance(final, dict) else ""
        found.append({"what": "The test player had nothing to do in the game.", "bad": 2,
                      "fix": "The game never listed any player actions for the tester. Fill "
                             "DexPlaytest every frame: a truthful state, and one named action for "
                             "each thing a player can do, and react to the names that arrive in "
                             "its inbox." + (f" The host reports: {error[:300]}" if error else "")})
    return found


def same(problem: dict) -> str:
    """By this a problem is known again in the next test. A counted one says it in other words each time."""
    return str(problem.get("kind") or problem["what"])


def parts(problem: dict) -> set[str]:
    """The single places of a fault that lists several (``ids``, for the parts of the screen). Else it is one thing.

    The fault is ``same`` as long as one of them is wrong. Whether all of it was there before, or was worked on, only
    its parts can say."""
    return {f"{same(problem)}: {name}" for name in problem.get("ids") or ()} or {same(problem)}


def _counted_problems(facts: dict) -> list[dict]:
    """The faults the counts prove, once each, for the repairs. Those of the screen that DEX draws are few, and no other
    fault pushes them out: nobody else would tell the coder which part of it stays empty."""
    found = {}
    for item in facts.get("faults") or []:
        if item.get("bad", 1) >= 2:
            what = plain(item.get("what"), "Something in the game does not work as it should.", 220)
            problem = {"what": what, "fix": _text(item.get("fix"), MAX_FIX_TEXT) or what, "bad": min(3, int(item["bad"]))}
            problem.update({key: item[key] for key in ("by", "kind", "ids", "no_code", "words", "cut", "button", "in", "later", "deep", "deals", "by_change") if item.get(key)})
            craft = {"play": "fun"}.get(str(item.get("craft")), str(item.get("craft")))
            problem.update({"craft": craft} if craft in SUBJECTS else {})
            found.setdefault(same(problem), problem)
    others = [item for item in found.values() if ["screen"] not in item.get("by", [])][:MAX_PROBLEMS]
    return [item for item in found.values() if ["screen"] in item.get("by", []) or item in others]


def parse_grades(value: Any) -> dict:
    """{"look": {"grade": 0 to 5, "because", "lift"}}, without what is not a grade."""
    out = {}
    for key, item in (value.items() if isinstance(value, dict) else ()):
        given = item.get("grade") if isinstance(item, dict) else item
        found = re.fullmatch(r"\s*([0-5])(?:\.\d+)?(?:\s*(?:/|of)\s*5)?\s*", str(given))
        if key in SUBJECTS and found and not isinstance(given, bool):
            item = item if isinstance(item, dict) else {}
            out[key] = {"grade": int(found[1]), "because": _text(item.get("because"), 400),
                        "lift": _text(item.get("lift"), 600)}
            say = plain(_text(item.get("say"), 300), "", 160)
            if say and not re.search(r"\d\s*(?:/|of)\s*5\b|\bgrades?\b", say):
                out[key]["say"] = say
    return out


def parse_compared(value: Any) -> dict:
    """{"look": "better" | "same" | "worse"} next to the version before."""
    return {key: str(said).strip().lower() for key, said in (value.items() if isinstance(value, dict) else ())
            if key in SUBJECTS and str(said).strip().lower() in ("better", "same", "worse")}


def _numbers(value: Any) -> set[int]:
    return {int(item) for item in (value if isinstance(value, list) else [value])
            if re.fullmatch(r"\d{1,3}", str(item).strip())}


_SHUT = re.compile(
    r"\b(not|never|cannot|fails? to|nothing)\b[^.]{0,30}\b(open|opens|opened|come up|comes up|appear|appears|show up|shows up|lead|leads|happens|"
    r"reached)\b|\bstill\b[^.]{0,50}\b(all you see|menu|same (page|screen|picture))\b|\b(stays?|remains?|stuck)\b[^.]{0,30}\bmenu\b|"
    r"\bdoes nothing\b|\binstead of (opening|showing)\b", re.I)
_STOPS = re.compile(
    r"\b(takes?|leads?|brings?|sends?|throws?|drops?|puts?|goes|jumps?|ends?)\b[^.]{0,30}\b(main|title|start) (menu|screen)\b|"
    r"\b(not|never|cannot)\b[^.]{0,30}\b(go on|resumed?|resumes|continued?|continues|come back|get back|return|work|works|unpause)\b|"
    r"\bnothing\b[^.]{0,20}\bhappens\b|\bdoes nothing\b|\b(stays?|still|remains?)\b[^.]{0,20}\b(paused|frozen|pause)\b", re.I)
_CONTINUE = re.compile(r"\b(resum\w*|unpaus\w*|after (a |the )?paus\w*|press\w* continue|paus\w*\b[^.]*\bcontinu\w*|continu\w*\b[^.]*\bpaus\w*)\b", re.I)
_SPEED = re.compile(r"\b(stutter\w*|laggy|pictures (a|per) second|frame ?rate|fps|game\b[^.]{0,20}\bruns? (too |very |so )?slow(ly)?)\b", re.I)
_LOOKED_AT = re.compile(r"\bpictures?\s+((?:\d+(?:\s*(?:,|and|&)\s*)?)+)", re.I)
_NO_PROOF = re.compile(r"\W*(none|null|nothing|n/?a|no evidence.*|(there is )?(no|not (one|a single)) picture.*|"
                       r"(it is |it's )?not (shown|visible|seen|to be seen)\b.*)?\W*", re.I | re.S)
# Words of a sentence about opening a page or going on after a pause. Any other word means that it speaks of something else:
# "After the pause the sound does not return" is no claim about the pause, and a record of the pause says nothing against it.
_ABOUT_MENUS = set(
    "a an the this that it its you your player i we one any all every everything only just still even again back away also but and or so then "
    "than instead of in into on onto at to from for with by after before when whenever while if as once until through out is are was were be "
    "been being do does did not never cannot no nothing fail fails can could will would has have had press click tap hit use choose chose select "
    "pick open opening close show see seen appear come up lead take taking bring send throw drop put go going jump end return returning get getting "
    "reach happen work respond react stay remain stuck resume resumed resuming continue continued continuing unpause unpausing pause pausing paused frozen using "
    "choosing pressing clicking hitting tapping selecting picking pressed clicked opened showing taken button entry link key menu main title start "
    "screen page window panel view home game round fight battle match play mission level same right directly simply ever there where what which "
    "anything else properly correctly".split())


def _plain_words(text: Any) -> set[str]:
    return {word if word in _ABOUT_MENUS else word.rstrip("s") for word in re.findall(r"[^\W\d_]+", str(text or "").lower())}


def _names_of(name: Any) -> set[str]:
    return _plain_words(str(name or "").removeprefix("hud:").replace("_", " ")) - {"open", "show", "view", "menu", "page", "screen", "the", "to", "a"}


def _on_the_button(name: Any, facts: dict) -> set[str]:
    """What stands on the button, in the language of the game: the reviewer has only seen that. Too short a word is no name."""
    label = re.search(r'"(.+)"', str((facts.get("offered") or {}).get(str(name)) or ""))
    found = _plain_words(label[1]) - _ABOUT_MENUS if label else set()
    return found if sum(map(len, found)) >= 5 else set()


def _says_only(what: str, found: re.Match, names: set[str]) -> bool:
    """The sentence up to its claim, and up to the name when that comes later, speaks of nothing else than this page or button."""
    begin = max(what.rfind(end, 0, found.start()) for end in ".!?") + 1
    rest = re.split(r"[.!?]", what[found.end():])[0]
    said = _plain_words(what[begin:found.end()])
    for word in re.finditer(r"[^\W\d_]+", rest):
        if names <= said:
            break
        said |= _plain_words(word[0])
    return not said - names - _ABOUT_MENUS


def _proves_nothing(evidence: Any, labels: Any) -> bool:
    """The reviewer names a picture that he never got, or says himself that there is none."""
    text = str(evidence or "")
    if _NO_PROOF.fullmatch(text) and not re.search(r"\d|\b(fact|facts|count|counted|counts|record|state|list)\b", text, re.I):
        return True
    numbers = [int(number) for found in _LOOKED_AT.finditer(text) for number in re.findall(r"\d+", found[1])]
    return bool(numbers) and isinstance(labels, list) and all(number > len(labels) for number in numbers)


def not_so(problem: dict, facts: dict) -> str | None:
    """Why a claim of the reviewer is not taken as it stands. "proven": the record shows the opposite. "nobody looked": no picture
    and no fact speaks of it. None: it stands. Only claims that this test can answer are judged here."""
    what = re.sub(r"n['\u2019]t\b", " not", str(problem.get("what") or "")).replace("can not", "cannot").replace("ca not", "cannot")
    if sound_mend.not_so(what, facts.get("heard") or ()):
        return "proven"         # "no click is played": it was counted, and the list of promises names the recording
    said = _plain_words(what)
    if "evidence" in problem and _proves_nothing(problem["evidence"], facts.get("labels")):     # an older or simpler AI leaves it out
        return "nobody looked"
    menus = facts.get("menus") or []
    buttons = [row for row in menus if row["what"] == "button"]
    stops = _STOPS.search(what)
    pause = next((row for row in menus if row["what"] == "pause"), {})
    onward = _on_the_button(pause.get("back_by"), facts)
    if stops and (menus or facts.get("whole")) and (_CONTINUE.search(what) or onward and onward <= said):
        if not _says_only(what, stops, onward) or any(row.get("for") == "resume" for row in buttons) or pause.get("goes_on") is False:
            return None
        if not pause.get("goes_on"):
            return "nobody looked"
        # That the key goes on with the game says nothing about the button.
        return None if pause.get("back_by") == "Escape" and re.search(r"\b(press\w*|click\w*|button|resume)\b", what, re.I) else "proven"
    shut = _SHUT.search(what)
    if shut and menus:
        def called(*names: Any) -> list[set[str]]:
            """The names by which the sentence calls this page or button."""
            known = [*(_names_of(name) for name in names), *(_on_the_button(name, facts) for name in names)]
            return [name for name in known if name and name <= said]
        if any(called(row.get("press")) for row in buttons):
            return None
        pages = [name for row in menus if row["what"] == "page" for name in called(row.get("page"), row.get("opened_by"))]
        left_by_key = [row for row in menus if row["what"] == "page" and row.get("back_by") in (None, "Escape")]
        if re.search(r"\bback\b", what, re.I) and any(called(row.get("page"), row.get("opened_by")) for row in left_by_key):
            return None     # it opens, and whether its button leads back is another question
        if pages:
            return "proven" if any(_says_only(what, shut, name) for name in pages) else None
        if any(called(name) for name in facts.get("offered") or {} if re.search(r"(^|_|:)(open|show|view)_", name)):
            return "nobody looked"
    counted = [item for item in facts.get("censuses") or [] if isinstance(item.get("fps"), dict) and item["fps"].get("mean") is not None]
    if _SPEED.search(what) and facts.get("by"):
        # One picture in twenty may be slow while the average is fine: that is a stutter, and the count says so by itself.
        from census import LIMITS
        smooth = [item["fps"]["mean"] >= 28 and (item["fps"].get("low") or 99) >= LIMITS["stutter"][0] for item in counted]
        busy = [_too_busy(item) for item in counted]
        if all(fine or full for fine, full in zip(smooth, busy)):
            return "proven" if counted and not any(busy) else "nobody looked"
    return None


def parse_review(text: str, facts: dict, before: list[dict] = ()) -> dict:
    """Check the verdict and add what the test itself proves.

    An earlier problem the reviewer says nothing about does not simply vanish: it
    stays in the list, marked "unsure". When the next test finds nothing of it either, it is no problem any more but something nobody could
    see: carried on for ever, a fault that never was one becomes an order in the end. What the record proves to work is no problem, whatever the reviewer says, and
    what nobody looked at goes to the things that were not checked: every false fault costs a whole repair.
    """
    value = json_object(text)
    if not isinstance(value.get("works"), list) and not isinstance(value.get("problems"), list):
        raise ValueError('"works" and "problems" are both missing')
    problems, known, seen, open_points = [], [], _numbers(value.get("fixed")), []
    never = {number for number, item in enumerate(before, 1) if not item.get("by") and not_so(item, facts) == "proven"}
    seen |= never
    counted_now = {same(item) for item in _counted_problems(facts)}
    raw = value.get("problems")
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        what, fix = _text(item.get("what"), 300), _text(item.get("fix"), 1200)
        if not (what or fix):
            continue
        try:
            bad = min(3, max(1, int(item.get("bad") or 1)))
        except (TypeError, ValueError, OverflowError):
            bad = 1
        problem = {"what": plain(what, "Something in the game does not work as it should.", 220),
                   "fix": fix or what, "bad": bad}
        earlier = [number for number in _numbers(item.get("earlier")) if 1 <= number <= len(before)]
        why = not_so({**problem, **({"evidence": item["evidence"]} if "evidence" in item else {})}, facts)
        if why:
            if why == "proven":
                seen.update(earlier)
            elif not earlier:   # an earlier one stays in the list as "unsure" by itself
                open_points.append(problem["what"])
            continue
        if earlier and earlier[0] in never:
            continue
        # What was counted, or met while playing, is only there again when it is counted or met again.
        if earlier and before[earlier[0] - 1].get("by") and before[earlier[0] - 1]["bad"] >= 2 \
                and same(before[earlier[0] - 1]) not in counted_now:
            continue
        if earlier:
            seen.update(earlier)   # one name for one problem
            problem.update({key: before[earlier[0] - 1][key] for key in ("what", "kind", "by", "craft", "ids", "no_code", "words", "cut")
                            if before[earlier[0] - 1].get(key)})
        if item.get("about") in list(SUBJECTS):
            problem.setdefault("craft", item["about"])
        if item.get("where") in fault_places.PLACES:
            problem["where"] = item["where"]
        if shown := re.findall(r"\bpictures? (\d{1,2})\b", str(item.get("evidence") or ""), re.I):
            problem["shown"] = [int(number) for number in shown[:2]]
        if item.get("by_change") in (True, False):
            problem["by_change"] = bool(item["by_change"])
        (known if earlier else problems).append(problem)
    hard = _hard_problems(facts)
    problems = known + problems[:MAX_PROBLEMS]
    if hard and hard[0]["bad"] == 3:
        problems = [item for item in problems if item["bad"] < 3 or "clos" not in item["what"].lower()]
    counted = _counted_problems(facts)
    named: dict[str, dict] = {}   # the worst first, and one thing only once
    for item in hard + counted + sorted(problems, key=lambda item: -item["bad"]):
        named.setdefault(same(item), item)
    problems = sorted(named.values(), key=lambda item: -item["bad"])
    waiting = unsure([item for number, item in enumerate(before, 1) if number not in seen], problems, facts.get("measured"))
    twice = {same(item) for item in before if item.get("unsure")}
    problems += [item for item in waiting if same(item) not in twice]
    open_points += [item["what"] for item in waiting if same(item) in twice]
    works, unproven = _praise(value.get("works"), facts)
    return {"works": works, "problems": problems,
            "not_checked": [*_texts(value.get("not_checked"), 24, 200), *unproven,
                            *(f"Nobody has looked at this closely enough to be sure: {what}" for what in open_points)], "by_ai": True,
            "seen": [item for item in value.get("seen") or [] if isinstance(item, dict)][:80]
            if isinstance(value.get("seen"), list) else [],
            "grades": {key: grade for key, grade in parse_grades(value.get("grades")).items()
                       if key not in ("look", "variety", "effects", "hud") or not _of_the_game(facts) or any(map(play_pictures.shows_game, _of_the_game(facts)))},
            "compared": parse_compared(value.get("compared"))}


def _of_the_game(facts: dict) -> list[str]:
    """The words beside the pictures of the game itself, without those of the wish and of the version before."""
    labels = list(facts.get("labels") or [])
    return labels[:facts.get("of_game", len(labels))]


def _praise(said: Any, facts: dict) -> tuple[list[str], list[str]]:
    """(what works, what was only praised). Praise needs a proof as much as a fault does."""
    labels = _of_the_game(facts)
    works, unproven, words_of_facts = [], [], _facts_text(facts) if labels else ""
    for item in (said if isinstance(said, list) else [said] if said else [])[:MAX_WORKS]:
        what, sure = play_pictures.proven(item, labels, words_of_facts) if labels else (item.get("what") if isinstance(item, dict) else item, True)
        line = plain(_text(what, 200), "", 200)
        if line:
            (works if sure else unproven).append(line)
    return works, unproven


def unsure(before: list[dict], problems: list[dict], measured: Any = ()) -> list[dict]:
    """Earlier serious problems nobody could judge again, without those that are listed anyway.

    What was counted or met while playing is gone when the same was ``measured`` again
    on the same maps and it did not come up.
    """
    listed, again = {same(item) for item in problems}, list(measured or ())
    return [{**item, "unsure": True} for item in before if item["bad"] >= 2 and same(item) not in listed
            and not (item.get("by") and all(place in again for place in item["by"]))]


def own_review(facts: dict) -> dict:
    """The verdict when no reviewer answered: only what the test proves."""
    works, problems, proven = [], [], _hard_problems(facts) + _counted_problems(facts)
    if facts.get("starts"):
        works.append("The game starts." if facts.get("blank") else
                     "The game starts and shows its world.")
    if facts.get("by") and facts.get("calls") and not facts.get("crashed"):
        works.append(f"It ran for {facts['seconds']} seconds of play without closing.")
    dead = [name for name in facts.get("no_effect") or []
            if facts["choices"].get(name, 0) >= 3 and "wait" not in name.lower()]
    for name in dead[:2]:
        about = str(facts["offered"].get(name) or name)
        problems.append({
            "what": plain(f"This did nothing when it was tried: {about}",
                          "Something a player can do had no effect.", 220), "bad": 2,
            "fix": f'The action "{name}" ({about}) was used {facts["choices"][name]} times and '
                   "nothing in the state of the game changed. Make it do what it says, or offer it "
                   "only when it can."})
    return {"works": works, "problems": proven + problems[:max(0, MAX_PROBLEMS - len(proven))], "not_checked": [], "by_ai": False}


def unchecked_lines(review: dict, template: dict) -> list[str]:
    """The reviewer's "1.2" references as sentences."""
    known = {item["id"]: item["check"] for item in checks(template)}
    out = []
    for item in review.get("not_checked") or []:
        found = re.match(r"\s*(\d+\.\d+)", item)
        line = known.get(found[1]) if found else plain(item)
        if line and line not in out:
            out.append(line)
    return out


# ---------------------------------------------------------------------------
# The trailer writer
# ---------------------------------------------------------------------------

TRAILER = """\
You write the words for a 30-second game trailer. The pictures are filmed in the real game; your words appear on their \
own between the shots, big, one card at a time, with nothing spoken.

RULES
- "hook": the first words. 2 to 6 words that make somebody stop scrolling. A threat, a question or a promise, not the name.
- "moments": 3 to 5 cards, in the order in which the tension grows. 2 to 6 words each. Each one is a thing you do or \
feel in this game, active and concrete: "Send in the tanks." Never "experience", "epic", "immersive", "unleash", "journey".
- "end_line": 2 to 7 words that stay in the head, shown under the name of the game. Do not repeat the name in it.
- Promise only what is under IN THE GAME. Nothing from BROKEN OR MISSING may be hinted at.
- The owner already chose words, under THE OWNER'S WISH. Keep them when they are good and short enough; shorten them \
when they are too long.
- Write in the language of the owner's wish. No emoji, no hashtags, no quotation marks, at most one exclamation mark in all.

YOUR REPLY
Exactly one JSON object and nothing around it:
{"hook": "...", "moments": ["...", "...", "..."], "end_line": "..."}"""


def trailer_messages(template: dict, works: list[str], problems: list[str]) -> list[dict]:
    idea, trailer = _section(template, "idea"), _section(template, "trailer")
    wish = {key: trailer.get(key) for key in ("hook", "moments", "end_line") if trailer.get(key)}
    parts = [f"THE GAME\n{idea.get('name')}: {idea.get('one_line')}\n{_text(idea.get('pitch'), 900)}",
             "THE OWNER'S WISH\n" + json.dumps(wish, ensure_ascii=False),
             "IN THE GAME\n" + ("\n".join(f"- {line}" for line in works) or "- its world"),
             "BROKEN OR MISSING\n" + ("\n".join(f"- {line}" for line in problems) or "- nothing known"),
             "Write the cards now, as the one JSON object."]
    return [{"role": "system", "content": TRAILER},
            {"role": "user", "content": "\n\n".join(parts)}]


def _card(value: Any, words: int = 8, limit: int = 60) -> str:
    """A line that fits on one card, cut at a natural stop where there is one."""
    line = _text(value, 400).strip("\"' ")
    if len(line.split()) > words or len(line) > limit:
        short = re.split(r"(?<=[.!?])\s|,\s|;\s|:\s|\s-\s", line)[0].strip()
        line = short if len(short.split()) >= 2 else line
        while len(line.split()) > words or len(line) > limit:
            line = line.rsplit(" ", 1)[0] if " " in line else line[:limit]
        line = re.sub(r"\s(?:a|an|the|and|or|of|to|in|on|with|over|at|for|from|by)$", "", line, flags=re.I)
    return line.rstrip(" ,;:")


def parse_trailer(text: str) -> dict:
    value = json_object(text)
    moments = [_card(item) for item in _texts(value.get("moments"), 5)]
    out = {"hook": _card(value.get("hook")), "moments": [item for item in moments if item],
           "end_line": _card(value.get("end_line"), 9, 70)}
    if not out["hook"] or not out["end_line"] or len(out["moments"]) < 2:
        raise ValueError('"hook", "end_line" and at least 3 "moments" are needed')
    return out


SCENE_TRAILER = """\
You write the words for a 30-second game trailer. The scenes are filmed already, in the real game. A scene list says what \
really happens in each. You choose which scenes get words, and you write words that say what is to be seen THERE. Whoever \
reads your words looks at that scene in the same moment: if the picture does not show it, the trailer lies.

RULES
- "hook": the first words, over the strongest scene. 2 to 6 words that make somebody stop scrolling. A threat, a question or \
a promise, in the tone of this game (a garden threatens nobody), not the name.
- "moments": 3 to 5, each with the number of its scene, on as many different maps as there are. Never two for one scene. \
"words": 2 to 6 words, a thing you do or feel in this game, active and concrete, something to look forward to: never that \
the player loses, dies or gives something away. "because": the line under "happens" or "in \
the picture" of that scene which shows it, copied word for word.
- Name nothing that is not in that scene's own list. A computer checks every pair and throws out what does not fit.
- "end_line": 2 to 7 words that stay in the head, shown under the name of the game. Do not repeat the name in it.
- "leave_out": the numbers of scenes that should not be shown at all, because the picture is ugly, empty or hard to \
understand. Only when you have seen the pictures. Usually none.
- Never "experience", "epic", "immersive", "unleash", "journey". Nothing from BROKEN OR MISSING may be hinted at.
- The owner already chose words, under THE OWNER'S WISH. Keep those that a scene really shows; forget the others.
- Write in the language of the owner's wish. No emoji, no hashtags, no quotation marks, at most one exclamation mark in all.

YOUR REPLY
Exactly one JSON object and nothing around it:
{"hook": "...", "moments": [{"scene": 1, "words": "...", "because": "..."}], "end_line": "...", "leave_out": []}"""


def scene_messages(template: dict, scenes: list[str], problems: list[str], pictures: dict | None = None) -> list[dict]:
    """``scenes``: film_scenes.line_for of each. ``pictures``: a sheet with three pictures of every scene, when the AI can see."""
    idea, trailer = _section(template, "idea"), _section(template, "trailer")
    wish = {key: trailer.get(key) for key in ("hook", "moments", "end_line") if trailer.get(key)}
    text = "\n\n".join([
        f"THE GAME\n{idea.get('name')}: {idea.get('one_line')}\n{_text(idea.get('pitch'), 900)}",
        "THE OWNER'S WISH\n" + json.dumps(wish, ensure_ascii=False),
        "THE SCENES\n" + "\n".join(scenes),
        *(["THE PICTURE shows three moments of every scene, with its number on the left."] if pictures else []),
        "BROKEN OR MISSING\n" + ("\n".join(f"- {line}" for line in problems) or "- nothing known"),
        "Choose the scenes and write the words now, as the one JSON object."])
    return [{"role": "system", "content": SCENE_TRAILER},
            {"role": "user", "content": [{"type": "text", "text": text}, pictures] if pictures else text}]


def parse_scene_trailer(text: str, count: int) -> dict:
    """{"hook", "end_line", "moments": [{"scene", "words", "because"}], "leave_out"}; the numbers of the scenes begin at 1."""
    value = json_object(text)
    moments: list[dict] = []
    for item in value.get("moments") if isinstance(value.get("moments"), list) else []:
        if not isinstance(item, dict) or not _card(item.get("words")):
            continue
        number = re.search(r"\d+", str(item.get("scene")))
        if number and 1 <= int(number[0]) <= count and all(int(number[0]) != one["scene"] for one in moments):
            moments.append({"scene": int(number[0]), "words": _card(item["words"]), "because": _text(item.get("because"), 300)})
    out = {"hook": _card(value.get("hook")), "end_line": _card(value.get("end_line"), 9, 70), "moments": moments[:5],
           "leave_out": [int(item) for item in value.get("leave_out") or [] if str(item).isdigit() and 1 <= int(item) <= count]
           if isinstance(value.get("leave_out"), list) else []}
    if not out["hook"] or not out["end_line"] or not moments:
        raise ValueError('"hook", "end_line" and "moments", each with "scene", "words" and "because", are needed')
    return out


def own_trailer(template: dict) -> dict:
    """The cards straight from the template."""
    idea, trailer = _section(template, "idea"), _section(template, "trailer")
    moments = [_card(item) for item in _texts(trailer.get("moments"), 5)]
    if len(moments) < 3:
        moments += [_card(item["name"]) for item in features(template)][:3 - len(moments)]
    return {"hook": _card(trailer.get("hook") or idea.get("one_line") or idea.get("name")),
            "moments": [item for item in dict.fromkeys(moments) if item],
            "end_line": _card(trailer.get("end_line") or idea.get("one_line") or "Play it now", 9, 70)}


def music_prompt(template: dict) -> str:
    look, sound = _section(template, "look"), _section(template, "sound")
    return (f"Instrumental music for a game trailer. {_text(sound.get('music'), 500)} "
            f"Mood: {_text(look.get('mood'), 200)} "
            "Starts quiet, builds up, ends with one strong final hit. No voices.").strip()
