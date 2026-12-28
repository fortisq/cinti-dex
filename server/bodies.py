"""What the host saw of the bodies in a game: who is bent, stands in a table, sinks, floats, glides or stands like a doll.

The host knows every bone (bevy_templates/bodies.rs.tmpl) and counts while DEX tests: only what is wrong and lasted, or came again
and again. Who sits, ducks, digs, swims or falls dead is right to be low and is never in the list. Whoever is in the air or in the
ground and may be meant to be there (he swims, climbs, flies, the game lifts him up) is no fault but a doubt: the AI that sees the
picture hears of it and decides. Here the counted facts become plain words: for the owner, for the one who repairs, and for the AI
that judges the pictures. A figure nobody looked at is not said to stand well.
"""

from __future__ import annotations

import re
from typing import Any

# seconds in one go from which it is a fault and no accident of a moment
LONG = {"bent": 2.0, "inside": 3.0, "sunk": 3.0, "floats": 3.0, "no seat": 3.0, "stiff arms": 3.0, "head turned": 2.0, "glides": 3.0}
OFTEN, IN_ALL = 3, 3.0      # shorter ones count when they came so often and took so many times that in all
DOUBTS = {"through the head"}       # never a fault by counting alone: a snowball may hit, a hat may sit there
_ACT = {"Work": "works", "Talk": "talks", "Look": "looks round", "Wave": "waves", "Cheer": "cheers", "Eat": "eats", "Dig": "works at the ground",
        "Duck": "ducks", "Sit": "sits"}
_WHERE = {"head": "head", "chest": "upper body", "whole": "whole body"}
# Whoever is called like this is not blamed for having no ground under his feet, or water up to his neck.
_ALOFT = re.compile(r"(?<![a-z])(?:fly|flies|flying|flier|flyer|hover|jet ?pack|swim|div(?:e|ers?|es|ing)(?![a-z])|snorkel|climb|ladder|rope|trapeze|acrobat|trampolin|ghost|spirit"
                    r"|phantom|angels?(?![a-z])|fairy|fairies|genie|witch|levitat|float|astronaut|cosmonaut|spacewalk|space ?m[ae]n|parachut|paraglid|glider|balloon|mermaid|drown"
                    r"|(?:birds?|hens?|chickens?|roosters?|owls?|crows?|ravens?|pigeons?|doves?|ducks?|goose|geese|gulls?|parrots?|bats?|butterfl(?:y|ies)|bees?|dragons?)(?![a-z])"
                    r"|superhero|zero gravity|weightless|under ?water)", re.I)
_LOW = re.compile(r"(?<![a-z])(?:zombie|undead|grave|buried|burrow|moles?(?![a-z])|quicksand|swamp|trench|manhole|wad(?:e|es|ing)(?![a-z])|bath)", re.I)


def _dicts(value: Any) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _number(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def seen(census: Any) -> dict:
    """The part of a census about bodies, {} when this game does not count them."""
    found = census.get("bodies") if isinstance(census, dict) else None
    return found if isinstance(found, dict) else {}


def named(census: Any, template: Any) -> Any:
    """The same census, in which everybody of the cast is called by his name: the owner knows Nell and no "neighbour-right". Whoever
    flies or swims by the words of the plan is marked as perhaps meant to be up there."""
    template = template if isinstance(template, dict) else {}
    cast = template.get("cast")
    items = {str(item.get("role")): item for item in _dicts(cast.get("items") if isinstance(cast, dict) else None) if item.get("role")}
    found = seen(census)
    if not items or not _dicts(found.get("wrong")):
        return census
    player = _of_the_player(template)

    def row(old: dict) -> dict:
        item = items.get(str(old.get("role"))) or {}
        name = str(item.get("name") or "").strip()
        about = " ".join(str(item.get(key) or "") for key in ("name", "about", "behaviour", "look", "english"))
        if re.search(r"player|hero", str(old.get("role") or ""), re.I):
            about += " " + player
        plan = {} if old.get("maybe") or not _may(str(old.get("what")), about) else {"maybe": "the plan of the game speaks of it"}
        return {**old, **({"called": name} if name else {}), **plan}
    return {**census, "bodies": {**found, "wrong": [row(old) for old in _dicts(found["wrong"])]}}


def _of_the_player(template: dict) -> str:
    """What the player himself can do, in the words of the plan."""
    idea, play = (template.get(key) if isinstance(template.get(key), dict) else {} for key in ("idea", "play"))
    controls = [str(item.get("does") or "") for item in _dicts(play.get("controls"))]
    return " ".join([str(idea.get("one_line") or ""), *controls, *(str(item) for item in play.get("loop") or [] if isinstance(item, str))])


def _may(what: str, words: str) -> bool:
    return bool(what in ("floats", "sunk") and _ALOFT.search(words) or what == "sunk" and _LOW.search(words))


def _doubt(row: dict, census: Any) -> str:
    """Why this may be meant, "" when nothing speaks for it."""
    what = str(row.get("what"))
    if what in DOUBTS:
        return "it may belong there"
    if row.get("maybe"):
        return str(row["maybe"])
    if what in ("floats", "sunk"):
        if isinstance(census, dict) and census.get("around") == "under water":
            return "this map lies under water"
        if _may(what, " ".join(str(row.get(key) or "") for key in ("role", "who", "called")).replace("-", " ").replace("_", " ")):
            return "its name says so"
    return ""


def both(long: Any, short: Any) -> dict:
    """What was seen of the bodies in two rounds on the same map: nothing that one of them saw is lost."""
    long, short = (value if isinstance(value, dict) else {} for value in (long, short))
    if not long or not short:
        return long or short
    rows: dict[tuple, dict] = {}
    for row in [*_dicts(long.get("wrong")), *_dicts(short.get("wrong"))]:
        key = tuple(str(row.get(name) or "") for name in ("what", "role", "who", "act", "thing"))
        known = rows.get(key)
        if known is None:
            rows[key] = row
            continue
        best = dict(max(known, row, key=lambda one: _number(one.get("seconds"))))
        best.update({name: round(_number(known.get(name)) + _number(row.get(name)), 1) for name in ("all", "goes")})
        if not (known.get("maybe") and row.get("maybe")):
            best.pop("maybe", None)
        rows[key] = best
    aside = {why: max(_number((one.get("aside") or {}).get(why)) for one in (long, short))
             for why in {**(long.get("aside") or {}), **(short.get("aside") or {})}}
    return {**long, "watched": max(_number(long.get("watched")), _number(short.get("watched"))),
            "seconds": max(_number(long.get("seconds")), _number(short.get("seconds"))), "wrong": list(rows.values()), "aside": aside}


def _thing(row: dict) -> str:
    name = str(row.get("thing") or "something")
    if name.startswith(("the ", "something")):
        return name
    plain = str(row.get("thing_role") or name).replace("-", " ").replace("_", " ").strip().lower()
    return f"the {plain.rstrip(' 0123456789') or name.lower()}"


def _again(row: dict) -> bool:
    """Never long in one go, but it comes back again and again. Whoever jumps does that, and is right."""
    what = str(row.get("what"))
    return what != "floats" and _number(row.get("goes")) >= OFTEN and _number(row.get("all")) >= IN_ALL * LONG.get(what, 99.0)


def _lasting(census: Any) -> list[dict]:
    """The rows that last or come again and again, one for each kind, act, movement and thing, with everybody it happened to."""
    out: dict[tuple, dict] = {}
    for row in _dicts(seen(census).get("wrong")):
        what = str(row.get("what") or "")
        if what not in DOUBTS and (what not in LONG or _number(row.get("seconds")) < LONG[what] and not _again(row)):
            continue
        row = {**row, "doubt": _doubt(row, census)}
        key = (what, row["doubt"], row.get("act"), row.get("movement"), row.get("thing_role") or row.get("thing"), row.get("part"))
        one = out.setdefault(key, {**row, "names": [], "roles": []})
        if (name := _name(row)) not in one["names"]:
            one["names"].append(name)
            one["roles"].append(str(row.get("role") or row.get("who")))
        if _number(row.get("seconds")) > _number(one.get("seconds")):
            out[key] = {**row, "names": one["names"], "roles": one["roles"]}
    return sorted(out.values(), key=lambda row: -max(_number(row.get("seconds")), _number(row.get("all")) if _again(row) else 0.0))


def wrong(census: Any) -> list[dict]:
    """What is a fault by counting alone: {..., "names": [...]}."""
    return [row for row in _lasting(census) if not row["doubt"]]


def doubts(census: Any) -> list[dict]:
    """What was counted and may be meant. Whoever sees the picture has to say it."""
    rows = _lasting(census)
    inside = {role for row in rows if row["what"] == "inside" and not row["doubt"] for role in row["roles"]}       # that says it already
    return [row for row in rows if row["doubt"] and not (row["what"] in DOUBTS and inside >= set(row["roles"]))]


def _name(row: dict) -> str:
    """Its name in the plan of the game, else its role, which says more than the name of a model."""
    return str(row.get("called") or row.get("role") or row.get("who") or "somebody").replace("_", "-")


def _who(row: dict) -> str:
    names = row.get("names") or [_name(row)]
    shown = names[:3]
    more = f" and {len(names) - 3} more" if len(names) > 3 else ""
    return (", ".join(shown[:-1]) + " and " + shown[-1] if len(shown) > 1 and not more else ", ".join(shown) + more)


def short(row: dict) -> str:
    """One line for the owner."""
    who, many = _who(row), len(row.get("names") or []) > 1
    thing, while_ = _thing(row), " while working" if row.get("act") == "Work" else ""
    again = " again and again" if _again(row) and _number(row.get("seconds")) < LONG.get(str(row["what"]), 0) else ""
    return {
        "bent": f"{who} {'are' if many else 'is'} bent far down{again}{while_} instead of standing upright.",
        "inside": f"{who}: the {_WHERE.get(str(row.get('part')), 'body')} is inside {thing}{again}.",
        "sunk": f"{who} {'stand' if many else 'stands'} {_number(row.get('metres')):.1f} m deep in {thing}.",
        "floats": f"{who} {'float' if many else 'floats'} {_number(row.get('metres')):.1f} m above {thing}.",
        "no seat": f"{who} {'sit' if many else 'sits'} on nothing.",
        "stiff arms": f"{who} {'stand' if many else 'stands'} there like a doll with both arms stretched out{again}.",
        "head turned": f"The head of {who} is turned back to front{again}.",
        "glides": f"{who} {'glide' if many else 'glides'} over the ground without moving the legs.",
        "through the head": f"{thing[:1].upper()}{thing[1:]} goes through the head of {who}.",
    }[str(row["what"])]


def exact(row: dict) -> str:
    """The counted fact: who, what, how long, during which movement, by which act of the game."""
    act = str(row.get("act") or "")
    does = f"DexAct::{act} (it {_ACT.get(act, 'does that')})" if act else "no DexAct"
    what = {
        "bent": f"head at {_number(row.get('head')) * 100:.0f} % of its standing height",
        "inside": f"{_WHERE.get(str(row.get('part')), 'body')} inside {row.get('thing')}",
        "sunk": f"feet {_number(row.get('metres')):.2f} m below the top of {row.get('thing')}",
        "floats": f"feet {_number(row.get('metres')):.2f} m above {row.get('thing')}",
        "no seat": f"hips {_number(row.get('metres')):.2f} m above whatever is below them",
        "stiff arms": "both arms straight out to the sides",
        "head turned": f"head turned {_number(row.get('degrees')):.0f} degrees away from the chest",
        "glides": f"moves with {_number(row.get('speed')):.1f} m a second and its legs stand still",
        "through the head": f"{row.get('thing')} through its head",
    }[str(row["what"])]
    roles = row.get("roles") or []
    model = ", ".join(roles[:4]) if len(roles) > 1 else f"{row.get('role')}, {row.get('who')}" if row.get("called") else row.get("who")
    often = f" ({_number(row['goes']):.0f} times)" if _number(row.get("goes")) > 1 else ""
    go = "with short breaks" if _number(row.get("all")) < _number(row.get("seconds")) - 1 else "in one go"
    lasted = f"for {_number(row.get('seconds')):.0f} s {go}, {_number(row.get('all')):.0f} s in all{often}"
    if row["what"] in DOUBTS and _number(row.get("seconds")) < 1:
        lasted = f"for a moment, {_number(row.get('goes')):.0f} times"
    return (f"{_who(row)} ({model}): {what} {lasted}, "
            f"movement \"{row.get('movement') or '?'}\", {does}, at x, z = {', '.join(f'{_number(value):.1f}' for value in (row.get('at') or [])[:2])}, from second {_number(row.get('clock')):.0f} of the map")


_MEANT = " If it is meant to be there because it flies, climbs or swims, leave its height alone and insert crate::bodies::DexAloft on it."
_FIX = {
    "bent": "Take an act that stands: Work is hands at the height of a table with the body upright, Talk and Look stand too; Dig, Duck, Sit and Down are "
            "the low ones. Remove the act when it is over. Neither tip the whole figure over nor bend its bones to show that it works.",
    "inside": "Put the figure further from it, by the real width and length of model(role), or turn it. Whoever stands at a table has his middle about "
              "0.3 m from its edge.",
    "sunk": "Set translation.y to the height of what it stands on; the feet of a model are at its own zero." + _MEANT,
    "floats": "Set translation.y to the height of what it stands on; the feet of a model are at its own zero." + _MEANT,
    "no seat": "DexAct::Sit needs a seat right below the hips, about 0.45 m high for a grown-up and a quarter of the body for anybody else. The hips come "
               "down a little behind the place of the figure, so put it at the front edge of the seat. Without a chair let it stand.",
    "stiff arms": "No movement reaches this figure, or the game turns its arms. Leave its bones to the host and say what it does with DexAct.",
    "head turned": "The game turns the bone of the head too far. Turn it by 70 degrees at most, away from where the movement has it in this very picture.",
    "glides": "The host moves the legs of whoever moves by his own Transform. Here something above it moves, and the model only hangs on it: put the model on "
              "the very entity that you move.",
}


def fix(what: str) -> str:
    return _FIX.get(what, "")


def kind(what: str) -> str:
    """By this a later test knows the fault again. Somebody bent and somebody sunk are two faults."""
    return f"body: {what}"


def faults(census: Any, where: str = "") -> list[dict]:
    """One fault for every kind of wrong body, each with everybody it happened to: {"kind", "what", "fix", "ids"}, the longest first."""
    out: dict[str, list[dict]] = {}
    for row in wrong(census):
        out.setdefault(str(row["what"]), []).append(row)
    return [{"kind": kind(what), "what": _told(rows, where), "ids": sorted({role for row in rows for role in row["roles"]}),
             "fix": f"{_FIX[what]} Counted by the host from the bones: {'; '.join(exact(row) for row in rows[:4])}."} for what, rows in out.items()]


def _told(rows: list[dict], where: str) -> str:
    """The owner's line about one kind. Whoever has the same thing stands in one sentence, and nobody is left out by it."""
    alike: dict[tuple, dict] = {}
    for row in rows:
        key = (row.get("act") == "Work", row.get("part"), _thing(row)) if row["what"] in ("inside", "bent") else (_thing(row),)
        one = alike.setdefault(key, {**row, "names": []})
        one["names"] = [*one["names"], *(name for name in row["names"] if name not in one["names"])]
    lines = [short(row) for row in alike.values()][:2]
    return " ".join([f"{lines[0][:-1]}{where}." if where else lines[0], *lines[1:]])


def text(census: Any) -> str:
    """For the AI that judges: what was counted, also when nothing is wrong, and what was not."""
    found = seen(census)
    aside = {str(why): _number(many) for why, many in (found.get("aside") or {}).items()} if isinstance(found.get("aside"), dict) else {}
    if not found or not _number(found.get("watched")) and not aside:
        return ""
    rows, open_ = wrong(census), doubts(census)
    out = f"Bodies: {_number(found.get('watched')):.0f} people and animals, watched for up to {_number(found.get('seconds')):.0f} s"
    out += ". WRONG: " + "; ".join(exact(row) for row in rows[:6]) if rows else (
        ": by their bones none of them was bent, inside of a thing, in the ground or in the air, stiff or gliding for more than a moment"
        if _number(found.get("watched")) else "")
    if open_:
        out += ". PERHAPS MEANT, the pictures have to say it: " + "; ".join(f"{exact(row)} ({row['doubt']})" for row in open_[:4])
    if aside:
        out += ". NOT JUDGED: " + ", ".join(f"{why}: {many:.0f}" for why, many in aside.items())
    return out + ". Hands, faces and what is over quickly nobody counted: what you see on a picture counts more than this"
