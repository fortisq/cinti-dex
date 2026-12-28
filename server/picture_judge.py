"""DEX looks at the picture of a part before the owner does: is something plainly broken on it?

"This is how the game looks now" once stood under two people who lay bent flat over their table. The picture showed it, and nobody had
looked. So one short question goes with the small picture to an AI that sees (``messages``, ``read``), and what the bones of the figures
say comes with it from the running game itself (bodies.py), which needs no eyes. What is found is said to the owner together with the
picture, goes back to the same part once when there is a try left, and stands on the list of the test at the end. Nobody could look:
nothing is claimed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import bodies
import build_agents as agents
import play_pictures

SIDE = 768                      # large enough to see that somebody lies on a table, and a fifth of a whole question about a test
KINDS = {"body": "life", "place": "look", "hole": "look", "blank": "look", "blocked": "camera"}

LOOK = """\
You look at one picture out of a computer game that is being built, before its owner gets it. Is something on it plainly broken? \
Plainly broken is only what everybody sees at once as a fault of the program:
- "body": a person or an animal is bent, folded or stretched as no body can be, lies over or in a table, kneels or lies where it should \
stand, hangs in the air, is sunk into the ground, or stands inside of a thing;
- "place": a thing floats, lies in another one, stands on its head or is much too large or small;
- "hole": a hole in the ground or in a wall, the end of the built world, a figure or thing without its surface;
- "blank": a large black, white or one-coloured area where something should be;
- "blocked": something huge right in front of the camera hides what the picture is about.
No faults: a plain or unfinished look, few things in it, a dark mood, blur, a menu that lies over the game, words, taste, somebody who \
sits, ducks, sleeps, lies wounded or dead, swims, or bends down to pick up, dig or repair something. When you are not sure, it is no fault.

Exactly one JSON object and nothing around it:
{"broken": false, "kind": "", "what": "", "where": ""}
- "what": one sentence of at most 20 words for the owner, as a player would say it: "The guard at the gate hangs in the air." Somebody whose name you \
do not know for sure is called what he looks like. Only when it is broken.
- "where": for the developer: what exactly is to be seen, and at which place of the picture."""


def small(source: Path, target: Path) -> Path:
    from PIL import Image
    with Image.open(source) as picture:
        out = picture.convert("RGB")
    out.thumbnail((SIDE, SIDE))
    target.parent.mkdir(parents=True, exist_ok=True)
    out.save(target, quality=85)
    return target


def messages(game: str, part: str, caption: str, picture: dict, open_: list[str] | tuple = ()) -> list[dict]:
    """``open_``: what the game counted and nobody can call a fault without having seen it, such as somebody high in the air."""
    text = f"THE GAME\n{game}\n\nTHE PART THAT WAS JUST WRITTEN\n{part}\n\nWHAT THE OWNER WOULD READ UNDER THE PICTURE\n{caption}"
    if open_:
        text += "\n\nWHAT THE GAME COUNTED, PERHAPS MEANT TO BE SO (broken only when this game cannot mean it)\n" + "\n".join(open_)
    return [{"role": "system", "content": LOOK}, {"role": "user", "content": [{"type": "text", "text": text}, picture]}]


def read(text: str) -> dict:
    """{} when nothing is broken, else {"kind", "what", "where"}. ValueError when it is no answer."""
    value = agents.json_object(text)
    if value.get("broken") not in (True, False):
        raise ValueError('"broken" has to be true or false')
    what = agents.plain(agents._text(value.get("what"), 200), "", 160)
    if not value["broken"] or not what:
        return {}
    kind = str(value.get("kind") or "")
    return {"kind": kind if kind in KINDS else "place", "what": what, "where": agents._text(value.get("where"), 400)}


def counted(census: Any) -> dict:
    """The same from the bones, for which nobody has to look: what the host counted while it went there, every kind of it by itself."""
    rows = bodies.faults(census)
    return {"kind": "body", "what": " ".join(row["what"] for row in rows[:2]), "where": "\n".join(row["fix"] for row in rows[:4]), "rows": rows,
            "map": str(census.get("map") or "")} if rows else {}


def doubts(census: Any, went: dict | None = None) -> list[str]:
    out = [f"- {bodies.short(row)} But {row['doubt']}." for row in bodies.doubts(census)[:3]]
    if went and went.get("moment"):     # this picture was taken after it, so it does not show it
        out.append(f"- Right after \"{went['after']}\" the whole picture was {went['colour']} for a second or two. But it may be a change of place or of the day.")
    return out


def blank(went: dict | None) -> dict:
    """The same when the game showed nothing but one colour after it was played (part_picture.went_blank): nobody needs eyes for that."""
    if not went or went.get("moment"):
        return {}
    after = f" after \"{went['after']}\"" if went.get("after") else ""
    return {"kind": "blank", "what": f"The whole picture turns into one colour{after}, and nothing of the game is to be seen.", "blank": True,
            "where": f"{went['blank']} of the {went['of']} pictures the running game took of itself{after} were one colour ({went['colour']}). "
                     + play_pictures.WHY_BLANK}


def faults(found: dict, part: str) -> list[dict]:
    """As entries of the list that the test at the end has to answer, under the names by which that test knows them."""
    if found.get("rows"):
        return [{"what": row["what"], "fix": f"Counted for the picture after the part \"{part}\": {row['fix']}", "bad": 2, "craft": "life",
                 "kind": row["kind"], "ids": row["ids"], "by": ["counting", found["map"]], "map": found["map"]} for row in found["rows"]]
    return [{"what": found["what"], "fix": f"Seen on the picture after the part \"{part}\": {found['where'] or found['what']}", "bad": 2,
             "craft": KINDS[found["kind"]], "kind": f"seen after {part}"[:80]}]


def order(found: dict, part: str) -> str:
    """For the one who has just written this part, and has a try left."""
    return (f"The part \"{part}\" is written and stays as it is, but one thing on it is plainly broken: {found['what']}\n{found['where']}\n\n"
            "Repair only this. Change as little as you can, take nothing away and add nothing else.")
