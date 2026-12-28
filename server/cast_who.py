"""Who of the shelf is most like the person a game asks for, and what is still different.

The order of what may be wrong is the order in which people notice it: a man for a boy is never right, a woman
for a man neither; then the calling (a policeman is known by his uniform); then old or grown; then clothes and
hair, whose colours `cast_dye` can change. `score` says how good somebody is, `differs` what is left to tell.
"""

from __future__ import annotations

from typing import Iterable, NamedTuple

import cast_wish
from cast_wish import Person

# Nouns of the finder that are no people: they are found by the names of their files, as before.
NOT_PEOPLE = {"zombie", "goblin", "orc", "skeleton", "medusa", "demon", "golem", "ghost", "robot", "service robot", "alien", "mermaid", "werewolf"}
# These wear what everybody wears; whoever looks like it may play them.
EVERYBODY = {"civilian", "townsperson", "spectator", "kid", ""}
CHILD_WORDS = {"kid", "baby"}            # in a file name; the sheet says who is a child
CHILD_HEIGHT = 1.3                       # metres, for a grown one who has to play a child
# What the sheet calls them -> what else they pass for.
_ALSO = {
    "businessman": {"civilian", "townsperson", "spectator", "teacher", "dealer", "doctor"}, "teacher": {"civilian", "businessman", "doctor"}, "athlete": {"civilian", "spectator"},
    "farmer": {"civilian", "townsperson"}, "worker": {"engineer", "carpenter"}, "engineer": {"worker", "carpenter"}, "mechanic": {"engineer"}, "carpenter": {"engineer"},
    "kid": {"civilian", "townsperson", "spectator"}, "merchant": {"civilian", "townsperson"}, "nurse": {"medic", "doctor"}, "doctor": {"medic", "scientist"}, "medic": {"nurse", "doctor"},
    "scientist": {"doctor"}, "waitress": {"dealer", "bartender"}, "bartender": {"waitress", "dealer", "merchant"}, "dealer": {"bartender", "waitress"},
    "warrior": {"soldier"}, "civilian": {"townsperson", "spectator"}, "townsperson": {"civilian", "spectator"}, "soldier": {"special forces"}, "special forces": {"soldier"},
    "guard": {"police officer"}, "gangster": {"civilian"}, "hunter": {"civilian"}, "park ranger": {"hunter", "civilian"}, "musician": {"civilian"}, "clown": set(),
}
# Kinds of time that go together: how much worse than the right one. What is not named is never mixed in.
_TIMES = {
    "modern": {"modern": 0.0, "1940s": 0.3},
    "1940s": {"1940s": 0.0, "modern": 0.35},
    "medieval": {"medieval": 0.0, "viking": 0.35},
    "viking": {"viking": 0.0, "medieval": 0.3},
    "samurai": {"samurai": 0.0},
    "pirate": {"pirate": 0.0, "medieval": 0.4, "western": 0.6},
    "western": {"western": 0.0, "1940s": 0.6},
    "egyptian": {"egyptian": 0.0, "ancient": 0.3},
    "ancient": {"ancient": 0.0, "egyptian": 0.4},
    "future": {"future": 0.0, "modern": 0.45},
}
_OF_THEME = {"world war": "1940s", "viking": "viking", "samurai": "samurai", "pirate": "pirate", "western": "western", "egypt": "egyptian", "ancient": "ancient",
             "space": "future", "cyberpunk": "future", "mech": "future", "fantasy": "medieval", "dungeon": "medieval", "dark fantasy": "medieval"}


def times(themes: Iterable[str], era: str | None) -> dict[str, float]:
    """The times people may be dressed in for this game: {"modern": 0.0, "1940s": 0.3}."""
    named = [_OF_THEME[theme] for theme in themes if theme in _OF_THEME]
    if named and era in ("past", "future") or named[:1] == ["1940s"]:
        return _TIMES[named[0]]
    return _TIMES["medieval" if era == "past" else "future" if era == "future" else "modern"]


class Match(NamedTuple):
    score: float
    calling: float               # 1 = just this one, 0.5 = stands in, 0 = somebody else
    dye: tuple = ()              # ((what, colour), ...) that has to be painted over


def _calling(wanted: tuple, seen: Person) -> float:
    if not wanted or wanted[0] in EVERYBODY:
        thing = wanted[0] if wanted else "civilian"
        if thing in seen.calling or not seen.calling:
            return 1.0
        return 0.9 if any(each in EVERYBODY or EVERYBODY & _ALSO.get(each, set()) for each in seen.calling) else 0.0
    if wanted[0] in seen.calling:
        return 1.0
    return 0.7 if any(wanted[0] in _ALSO.get(each, ()) for each in seen.calling) else 0.0


def _age(wanted: str, seen: str, grey: bool, turns: bool = False) -> float:
    if (wanted == "child") != (seen == "child"):
        return -2.0                              # nobody takes a man for a boy
    if not wanted:
        return {"old": -0.05 if grey else -0.3}.get(seen, 0.0)
    if wanted == seen or not seen:
        return 0.15
    pair = {wanted, seen}
    if wanted == "old" and turns and pair == {"old", "grown"}:
        return -0.2                              # with grey hair he passes for old
    return -0.05 if pair == {"young", "grown"} else -0.55 if pair == {"old", "grown"} else -0.9


_HATS = ("straw hat", "cowboy hat", "top hat", "helmet", "crown", "tiara", "hood", "cap", "beanie", "beret", "turban", "headscarf", "veil", "hat")


def _hat(name: str) -> str:
    return next((hat for hat in _HATS if name.endswith(hat)), name)


def _head(wanted: str, seen: str) -> float:
    if not wanted:
        return -0.12 if _hat(seen) in ("helmet", "crown", "hood", "veil", "turban") else -0.05 if seen else 0.0
    if not seen:
        return -0.12
    one, other = _hat(wanted), _hat(seen)
    return 0.25 if one == other else 0.12 if one.endswith("hat") and other.endswith(("hat", "cap")) or {one, other} == {"cap", "beanie"} else -0.08


def _garments(wanted: tuple, seen: tuple) -> tuple[float, list]:
    """(how well the clothes fit, what has to be painted over): only the first three garments count."""
    total, dye = 0.0, []
    for place, (family, colour) in enumerate(wanted[:3]):
        weight = (1.0, 0.7, 0.5)[place]
        if family == "clothes":
            colours = {each for _, each in seen}
            total += 0.12 * weight if colour and colour in colours else 0.0
            continue
        best = max(seen, key=lambda each: (cast_wish.alike(family, each[0]), each[1] == colour), default=None)
        like = cast_wish.alike(family, best[0]) if best else 0.0
        if not like:
            total -= 0.12 * weight
            continue
        total += 0.3 * weight * like
        if colour and best[1] != colour and best[0] in cast_wish.PAINTED:
            dye.append((best[0], colour))
        elif colour:
            total += 0.14 * weight * like
    return total, dye


_NAMED = 0.15                # so much it is worth that his own file is called a dealer: whoever drew him meant one


def score(wish: Person, seen: Person, *, calling: float | None = None) -> Match:
    """How well somebody of the shelf fits the wish; about 1 for the right one, below 0.35 for a wrong one.

    ``calling``: how well his file name fits, when that says more than the sheet."""
    right = max(_calling(wish.calling, seen), calling or 0.0)
    total = 0.35 + 0.65 * right + (_NAMED if (calling or 0.0) > 0.95 else 0.0)
    if wish.age == "old" and not wish.hair and seen.age == "grown" and seen.hair not in ("", "bald", "grey", "white"):
        wish = wish._replace(hair="grey")
    total += _age(wish.age, seen.age, wish.hair in ("grey", "white") or seen.hair in ("grey", "white") and wish.age == "old", right > 0.95 and bool(wish.calling) and wish.calling[0] not in EVERYBODY and seen.hair not in ("", "bald") and wish.hair in ("grey", "white"))
    if wish.woman is not None and seen.woman is not None and wish.woman != seen.woman:
        total -= 1.2
    dye = []
    if wish.hair:
        if seen.hair == wish.hair or {seen.hair, wish.hair} == {"grey", "white"} or {seen.hair, wish.hair} == {"brown", "black"}:
            total += 0.14 if seen.hair == wish.hair else 0.09
        elif seen.hair and seen.hair != "bald" and wish.hair != "bald":
            dye.append(("hair", wish.hair))
        else:
            total -= 0.2
    if seen.hair == "bald" and wish.hair != "bald" and not seen.head:      # and no hair of his pack would help
        total -= 0.12 if seen.woman is False and seen.age != "child" else 0.4
    for mark, worth in (("beard", 0.2), ("moustache", 0.12), ("bun", 0.14), ("braid", 0.12), ("ponytail", 0.1), ("glasses", 0.12), ("long", 0.06), ("short", 0.06),
                        ("curly", 0.06), ("fat", 0.16), ("eyepatch", 0.14), ("strong", 0.08), ("mask", 0.1)):
        if mark in wish.marks:
            total += worth if mark in seen.marks or mark in seen.head else -0.5 * worth
        elif mark in seen.marks:
            total -= {"beard": 0.05, "moustache": 0.03, "glasses": 0.06, "mask": 0.25, "fat": 0.05}.get(mark, 0.0)
    total += _head(wish.head, seen.head)
    wanted = wish.wears
    if wish.woman is None and {"dress", "suit"} <= {family for family, _ in wanted}:       # "guests in evening dresses and suits": she the one, he the other
        wanted = tuple(each for each in wanted if each[0] != ("suit" if seen.woman else "dress"))
    clothes, more = _garments(wanted, seen.wears)
    # A policeman without his uniform is none, but who asks for "work clothes" gets whoever works.
    if any(family == "overalls" and not colour for family, colour in wish.wears) and {"worker", "engineer", "mechanic", "farmer", "carpenter"} & set(seen.calling):
        clothes = max(clothes, 0.25)
    if any(family == "uniform" for family, _ in wish.wears) and right >= 0.7 and wish.calling and wish.calling[0] not in EVERYBODY:
        clothes = max(clothes, 0.25)
    return Match(total + clothes, right, tuple(dye + more))


# ---------------------------------------------------------------------------
# What to say
# ---------------------------------------------------------------------------

_NOUN = {("child", False): "boy", ("child", True): "girl", ("child", None): "child", ("old", False): "old man", ("old", True): "old woman", ("old", None): "old person",
         ("young", False): "young man", ("young", True): "young woman", ("young", None): "young person"}


_HER = {"businessman": "businesswoman", "king": "queen", "waiter": "waitress", "police officer": "policewoman", "spy": "spy"}
_HIS = {"waitress": "waiter", "queen": "king", "nurse": "nurse", "police officer": "policeman"}


def called(who: Person, calling: str = "") -> str:
    """"a boy", "an old woman", "a young farmer"."""
    calling = (_HER if who.woman else _HIS if who.woman is False else {}).get(calling, calling)
    if calling and calling not in EVERYBODY:
        word = f"{who.age} {calling}" if who.age in ("old", "young") else calling
    else:
        word = _NOUN.get((who.age if who.age in ("child", "old", "young") else "", who.woman), "woman" if who.woman else "man" if who.woman is False else "person")
    return f"{'an' if word[0] in 'aeiou' else 'a'} {word}"


def differs(wish: Person, seen: Person, match: Match) -> list[str]:
    """What people would notice at once, in the order they notice it: "age", "sex", "calling"."""
    out = []
    grey = wish.age == "old" and seen.age != "child" and seen.hair in ("grey", "white")       # with grey hair he passes for old
    if wish.age and seen.age and wish.age != seen.age and {wish.age, seen.age} != {"young", "grown"} and not grey:
        out.append("age")
    if wish.woman is not None and seen.woman is not None and wish.woman != seen.woman:
        out.append("sex")
    if wish.calling and wish.calling[0] not in EVERYBODY and match.calling < 0.7:
        out.append("calling")
    return out


def told(seen: Person, dyed: Iterable = ()) -> str:
    """What one will see, in a few words: "a boy with brown hair, green jumper and blue jeans"."""
    paint = dict(dyed)
    clothes = [f"{paint.get(family) or colour} {family}".strip() for family, colour in seen.wears[:2]]
    hair = paint.get("hair") or seen.hair
    more = [f"{hair} hair" if hair and hair != "bald" else "no hair" if hair == "bald" else "", *(mark for mark in ("beard", "moustache", "glasses", "bun", "braid") if mark in seen.marks),
            seen.head, *clothes]
    more = [part for part in more if part]
    who = called(seen, next((each for each in seen.calling if each not in EVERYBODY), ""))
    return who + (f" with {', '.join(more[:-1])} and {more[-1]}" if len(more) > 1 else f" with {more[0]}" if more else "")
