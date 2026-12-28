"""Hair, faces and hats for the people of the shelf who come without them.

Most of the newer packs sell a person bald and the hair as a piece of its own, and the children of the Kids Pack
have not even a face. Such a piece stands with its origin where the bone of the head is, as a helmet does, so
`character_gear` hangs it there. Which piece somebody gets follows what the game says of his hair: its colour, long,
short or in a bun, for a man or a woman. A hat the words speak of is put on the same way, also one of another pack.
What the pieces look like is written in `cast_seen.json`.
"""

from __future__ import annotations

import re
import zlib
from functools import lru_cache
from typing import NamedTuple

import cast_picture
import cast_seen
from cast_files import open_pack, pack_name, read_facts

_PIECE = re.compile(r"^s[mk]_(?:cha?r_|item_)?(?:attach(?:ment)?_)?.*hair|^chr_hair", re.I)
_NOT_HAIR = re.compile(r"facial|beard|must?ache|sideburn|brow|crosshair|chair|prop|brush|dryer|mini_|hairpin|wax|goblin|dwarf|demon|blobber|brute|slobber|wretch|zombie|clown|showgirl|"
                       r"hat_|_hat|helmet|hathair|net_|bandana|bone|tengu|witch|_vr_", re.I)
# The children of the Kids Pack have an empty head: eyes, brows and a mouth are sold beside them. Robots, goblins and the like bring their own.
_EMPTY_HEAD = re.compile(r"sk_chr_kid_(?!alien|android|cardboard|demon|ghost|goblin|mummy|pig|robot|skeleton|troll|werewolf|zombie)", re.I)
_MOUTHS = (("sad cry crying angry grumpy cross sulky stern strict evil mean", "Frown_01"), ("scared frightened afraid surprised shocked anxious", "Suprised_01"))
WORN = ("hair", "face", "eyes", "brows", "hat")          # what the import hangs on the bone of the head
NEAR = {"brown": ("black", "red", "blonde"), "black": ("brown",), "blonde": ("brown", "white"), "red": ("brown",), "grey": ("white",), "white": ("grey",)}
_LONG = {"long", "bun", "braid", "ponytail", "pigtails"}


class Piece(NamedTuple):
    pack_id: str
    stem: str
    hair: str                            # its colour
    marks: frozenset[str]                # long, short, bun, curly ...
    woman: bool | None                   # whom it suits, None = everybody

    @property
    def member(self) -> str:
        return _member(self.pack_id, self.stem)

    @property
    def texture(self) -> str:
        facts = read_facts(self.pack_id, self.member) if self.member else None
        return str(facts.texture or "") if facts else ""


def _stem(member: str) -> str:
    return member.rsplit("/", 1)[-1].rsplit(".", 1)[0]


@lru_cache(maxsize=4096)
def _member(pack_id: str, stem: str) -> str:
    pack = open_pack(pack_id)
    return next((member for member in sorted(pack.members if pack else ()) if member.lower().endswith(f"/{stem.lower()}.fbx")), "")


@lru_cache(maxsize=64)
def members(pack_id: str) -> tuple[str, ...]:
    """The hair pieces of a pack, one file for each."""
    pack = open_pack(pack_id)
    found = {}
    for member in pack.members if pack else ():
        stem = _stem(member)
        if member.lower().endswith(".fbx") and _PIECE.search(stem) and not _NOT_HAIR.search(stem):
            found.setdefault(re.sub(r"^s[mk]_", "", stem.lower()), member)
    return tuple(found[stem] for stem in sorted(found))


def read(line: str) -> tuple[bool | None, str, frozenset[str]] | None:
    """"woman | brown | long, bun" -> (True, "brown", {"long", "bun"})."""
    parts = [part.strip().lower() for part in line.split("|")]
    if len(parts) != 3:
        return None
    return {"woman": True, "man": False}.get(parts[0]), parts[1], frozenset(word.strip() for word in parts[2].split(",") if word.strip() not in ("", "-"))


def pieces(pack_id: str) -> tuple[Piece, ...]:
    return _pieces(pack_id, id(cast_seen.sheet()))


@lru_cache(maxsize=64)
def _pieces(pack_id: str, _sheet: int) -> tuple[Piece, ...]:
    """The hair of a pack somebody has looked at. The pack itself is opened only for the one that is chosen."""
    before = cast_seen.key(pack_name(pack_id), "")
    rows = ((name[len(before):], read(str(line))) for name, line in (cast_seen.sheet().get("hair") or {}).items() if name.startswith(before))
    return tuple(Piece(pack_id, stem, seen[1], seen[2], seen[0]) for stem, seen in rows if seen)


def needs(seen) -> bool:
    """Is this somebody without hair who had better have some? Not under a hat, a hood or a mask, and no creature."""
    return seen is not None and seen.hair in ("bald", "") and not seen.head and "mask" not in seen.marks and not {"creature", "part"} & set(seen.calling)


def _suits(piece: Piece, wish, woman: bool | None) -> float:
    points = 1.0 if piece.woman is None or woman is None or piece.woman == woman else 0.0
    if wish.hair and wish.hair != "bald":
        points += 2.0 if piece.hair == wish.hair else 0.7 if piece.hair in NEAR.get(wish.hair, ()) else 0.0
    else:                                            # nobody said a colour: one that people have
        points += 0.8 if piece.hair in ("brown", "black", "blonde", "red") else 0.0
    asked = wish.marks & {"long", "short", "curly", "bun", "braid", "ponytail", "pigtails", "mohawk"}
    points += 2.2 * len(asked & piece.marks)      # more than the colour, which can be painted
    if "short" in asked and piece.marks & _LONG or "long" in asked and "short" in piece.marks:
        points -= 1.0
    if not asked and woman is False and piece.marks & _LONG:
        points -= 0.6
    return points - (0.8 if piece.marks & {"mohawk", "afro", "odd"} - asked else 0.0)


@lru_cache(maxsize=4096)
def choose(pack_id: str, wish, woman: bool | None, name: str) -> Piece | None:
    """The hair for somebody. The same name gets the same hair in every build, his neighbour another one."""
    rows = [(round(_suits(piece, wish, woman), 2), piece) for piece in pieces(pack_id)]
    if not rows:
        return None
    most = max(points for points, _ in rows)
    best = [piece for points, piece in rows if points >= most - 0.05]
    return best[zlib.crc32(name.encode()) % len(best)]


def mouth(words) -> str:
    """How somebody looks who is told of like this: he smiles, if nobody says something else."""
    return next((name for says, name in _MOUTHS if set(says.split()) & set(words)), "Smile_01")


@lru_cache(maxsize=64)
def _face(pack_id: str, woman: bool | None, mouth: str) -> dict:
    pack, out = open_pack(pack_id), {}
    for part, stem in (("face", "SM_Chr_Kid_Face_01"), ("eyes", f"SK_Chr_Eyes_{'Female' if woman else 'Male'}_01"), ("brows", "SK_Chr_Eyebrows_01")) if pack else ():
        own = _member(pack_id, stem)
        facts = read_facts(pack_id, own) if own else None
        texture = facts and facts.texture
        if part == "face":
            texture = next((each for each in sorted(pack.members) if each.endswith(f"_Facial_Expression_{mouth}.png")), "")
        # Eyes and brows stand where they are in the whole body, not at the bone of the head.
        made = cast_picture.mesh(pack_id, own) if texture and part != "face" else None
        if facts and texture and (part == "face" or made is not None and len(made.head) == 3):
            out[part] = {"pack_id": pack_id, "member_path": own, "texture": texture, **({"from": [round(float(value), 4) for value in made.head]} if made else {})}
    return out


def face(pack_id: str, member: str, woman: bool | None = None, words=()) -> dict:
    """Eyes, brows and mouth of a child of the Kids Pack; nothing for everybody whose head has them."""
    return dict(_face(pack_id, woman, mouth(words))) if _EMPTY_HEAD.match(_stem(member)) else {}


def wig(pack_id: str, seen, wish, name: str) -> Piece | None:
    """The hair somebody gets who comes without; None when he has some, wears a hat or shall be bald."""
    if not needs(seen) or wish is not None and wish.hair == "bald":
        return None
    wish = wish or seen._replace(hair="")
    if not wish.hair and seen.age == "old":          # nobody said it, but the old have grey hair
        wish = wish._replace(hair="grey")
    return choose(pack_id, wish, seen.woman, name)


# Hats people name in another way than the sheet does.
_SAME_HAT = (("straw hat", r"straw|sun ?hat"), ("beanie", r"beanie|(?:wool(?:len|ly)?|knit(?:ted)?|winter|bobble) (?:hat|cap)"), ("flat cap", r"flat ?cap|peaked cap"),
             ("cowboy hat", r"cowboy|stetson|western hat"), ("chef hat", r"chef|cook"), ("top hat", r"top ?hat"), ("hard hat", r"hard ?hat|(?:construction|safety) helmet"),
             ("fedora", r"fedora|bowler|trilby|round hat|felt hat"), ("captain hat", r"captain|sailor"), ("police cap", r"police"), ("party hat", r"party"),
             ("witch hat", r"witch|wizard|pointed"), ("pirate hat", r"pirate|tricorn"), ("fur hat", r"fur (?:hat|cap)|ushanka"), ("turban", r"turban"), ("beret", r"beret"), ("cap", r"\bcaps?\b"), ("fedora", r"\bhats?$"))
_STICKS_OUT = {"bun", "afro", "mohawk", "odd", "ponytail", "pigtails"}


def hat_kind(text: str) -> str:
    """"small woolly hat" -> "beanie"; "" for a helmet or a crown, which nobody puts on by himself."""
    return next((kind for kind, pattern in _SAME_HAT if re.search(pattern, text, re.I)), "")


def hat(wanted: str, seen, pack_id: str, where) -> tuple[dict, str] | None:
    """(the entry, "straw hat") for somebody bareheaded who is asked for with one. `where`: the files of a pack."""
    kind = hat_kind(wanted) if wanted and not seen.head and not seen.marks & _STICKS_OUT else ""
    if not kind:
        return None
    colour = next((word for word in wanted.lower().split() if word in NEAR or word in ("red", "green", "blue", "yellow")), "")
    rows = []
    for name, line in (cast_seen.sheet().get("hats") or {}).items():
        made, _, paint = (part.strip() for part in str(line).partition("|"))
        pack, _, stem = name.partition("|")
        if made == kind:
            small = (pack == "Kids Pack") != (seen.age == "child")                 # made for the head of a child
            rows.append((pack == pack_name(pack_id), bool(colour) and paint == colour, small, name, pack, stem))
    for *_, pack, stem in sorted(rows, key=lambda row: (not row[1], not row[0], row[2], row[3])):
        for archive in where(pack):
            member = _member(archive, stem)
            facts = read_facts(archive, member) if member else None
            if facts and facts.texture:
                return {"pack_id": archive, "member_path": member, "texture": facts.texture}, kind
    return None


def wearing(seen, piece: Piece | None):
    """How he looks with it."""
    return seen._replace(hair=piece.hair, marks=seen.marks | piece.marks) if piece else seen


def greyed(seen, piece: Piece | None) -> str:
    """The colour an old one's hair gets when his pack has none in grey."""
    return "grey" if piece and seen.age == "old" and piece.hair not in ("grey", "white") else ""


def entry(pack_id: str, member: str, piece: Piece | None, dye: str = "", woman: bool | None = None, words=()) -> dict:
    """What the entry of the model says of it, "x-wears": {"hair": {file, picture, "dye"}, "face": {...}}."""
    out = {}
    if piece and piece.texture:
        out["hair"] = {"pack_id": pack_id, "member_path": piece.member, "texture": piece.texture, **({"dye": dye} if dye else {})}
    return {**out, **face(pack_id, member, woman, words)}


def measures(pack_id: str, member: str) -> dict | None:
    """Its own size, for the normaliser: a fringe of ten centimetres is not a mistake in the file."""
    facts = read_facts(pack_id, member)
    return {"longest": round(max(facts.size), 4), **({"static_mesh": True} if facts.bones else {})} if facts and max(facts.size) > 0 else None
