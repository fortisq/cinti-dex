"""What makes a game feel alive, for templates in which nobody wrote it down.

The game template asks for it: how everybody in the cast reacts, who lives in the
background, light and weather of each map, how a round rises and falls, and the
first steps of a new player. The AI that leads the talk fills this in (`thin`
tells it what is still open); for older templates and for whatever stays open
`fill` writes a sensible plain version from what the template already says. Only
the build reads those stand-ins, so nobody is asked and nothing the owner decided
is changed. No AI, no files, no state.
"""

from __future__ import annotations

import re
from copy import deepcopy

REACTIONS = ("calm", "notices", "does", "gives_up")
FEWEST_BEATS, FEWEST_STEPS, FEWEST_LIFE = 4, 3, 3

_FIGHT = re.compile(
    r"\b(enem(?:y|ies)|attack\w*|shoot\w*|shots?|fight\w*|kill\w*|guns?|weapons?|battle\w*|wars?|monsters?|zombies?|"
    r"swords?|soldiers?|combat|bandits?|raiders?|destroy\w*)\b", re.I)
_AGAINST = re.compile(
    r"\b(enem(?:y|ies)|hostile|opponents?|monsters?|zombies?|bandits?|raiders?|pirates?|boss|villain|thie(?:f|ves)|hunts? you|"
    r"attacks? (?:you|the player)|against you)\b", re.I)
_ARMED = re.compile(
    r"\b(tank|gun|turret|launcher|fighter|bomber|artillery|attacks?|shoots?|fires?|explodes?|"
    r"missiles?|bombs?|rams?)\b", re.I)
_YOU = re.compile(r"\b(that is you|this is you|that'?s you|the player'?s? (?:character|own|driver)|"
                  r"(?:player|person|child|kid)s? (?:plays?|steers?|controls?|is) (?:this|the|him|her|it))\b"
                  r"|(?:^|[.;:] )you (?:are|play|steer)\b|^(?:the )?(?:player|hero|you)\b", re.I)
_ALIVE = re.compile(
    r"\b(he|she|who|people|person|man|woman|men|women|boy|girl|child|children|walks?|runs?|talks?|sleeps?|follows?|hunts?|chases?|"
    r"attacks?|fights?|flees?|greets?|waves?|patrols?|guards?|shoots?|wanders?|roams?|trots?|hides?|works?|sells|buys|speaks?|"
    r"somebody|someone|crew|team|driver|soldiers?|villagers?|enem(?:y|ies)|creature|monster|ghost|spirit|robot|it looks for)\b", re.I)
_NEVER_MOVES = re.compile(r"\b(does not move|never moves|cannot move|stands still|stays where it is)\b", re.I)
_THINGS = frozenset(
    "house building post bunker base wall gate door crate chest box barrel flag zone tree bridge shop barn station statue "
    "treasure coin gem key portal camp castle village tent table lamp lantern sign road fence field crop plant flower rock "
    "relic altar exit ring checkpoint market mine factory office school church hut cabin tower nest egg item pickup supply "
    "fire campfire stove machine generator locker radio battery bed place lever switch button note book trap torch missile rocket arrow".split())
_MACHINES = frozenset(
    "tank truck car drone robot helicopter plane jet ship boat submarine turret gun launcher train tractor vehicle bus van "
    "motorcycle bike forklift ifv apc aa sam technical carrier artillery spaceship fighter bomber mech cart wagon kart racer".split())
_PEOPLE = frozenset(
    "seller merchant trader shopkeeper king queen prince princess boss knight wizard witch guard soldier infantry squad trooper "
    "sniper nurse doctor farmer driver neighbour neighbor villager child boy girl man woman zombie skeleton pirate thief".split())
_ANIMALS = frozenset(
    "cow bull sheep lamb goat pig horse pony donkey dog puppy cat kitten chicken hen rooster duck goose bird pigeon crow "
    "seagull eagle owl deer elk stag rabbit hare fox wolf bear lion tiger boar rat mouse frog fish shark whale dolphin turtle "
    "snake lizard spider bee butterfly camel elephant giraffe zebra monkey penguin seal raptor dinosaur rex triceratops herd "
    "animal creature beast".split())

# (calm, notices, does, gives up). No distances here: where the template has numbers, those count.
_WAYS = {
    ("person", "against"): (
        "Walks a short round near its place, stops, looks around, talks to the one next to it",
        "Somebody from the other side in view, a bang nearby, a friend who is hit",
        "Needs half a second, warns its friends nearby, then takes cover or moves in and attacks",
        "Badly hurt or as the last one left it runs from the danger; without health it falls"),
    ("person", "fight"): (
        "Stands easy near the others and looks around, never in step with them",
        "An opponent in range, a bang nearby, a friend who is hit",
        "Ducks for a moment, then answers by itself and goes on with what it was told to do",
        "Badly hurt it falls back to the others; without health it falls"),
    ("person", "peace"): (
        "Goes about its work, stops to talk, looks around",
        "The player close by, or a loud noise",
        "Turns to the player and greets; at a loud noise it ducks and looks where it came from",
        "Walks away from danger and comes back when it is quiet"),
    ("machine", "against"): (
        "Goes its round slowly and stops now and then",
        "An opponent in range, a hit, a call for help from its own side",
        "Turns towards it, needs a moment to aim, then attacks and keeps its distance",
        "Badly damaged it smokes and pulls back; destroyed it stays as a wreck"),
    ("machine", "fight"): (
        "Waits where it was sent, ready to go",
        "An opponent in range, or a hit while it waits",
        "Answers by itself and then goes on with its order",
        "Smokes when it is badly damaged; destroyed it stays as a wreck"),
    ("machine", "peace"): (
        "Stands or goes its usual way",
        "Something in its way, or somebody who comes close",
        "Slows down, goes round it or waits until the way is free",
        "Stops when it is damaged or has arrived"),
    ("animal", "against"): (
        "Roams its ground, rests, sniffs the air",
        "Somebody who comes near, or a noise",
        "Stares for a moment, then circles and attacks; others of its kind nearby join in",
        "Loses interest when the other one gets away; badly hurt it flees"),
    ("animal", "peace"): (
        "Eats, lies down, walks a few steps, never in step with the others",
        "Somebody running close by, or anything loud",
        "Lifts its head, then runs off together with the others",
        "Calms down after a while and comes back"),
}
_WAYS["animal", "fight"] = _WAYS["animal", "peace"]

# What lives in the background, by the words of the setting; the first line that fits counts.
_LIFE = (
    (r"\b(space ?ships?|space station|orbit|planet|alien|moon base|starship|sci-?fi)\b", (
        "Small service robots roll along their way and stop when somebody blocks it",
        "Far away a ship crosses the sky from time to time",
        "Steam and lights come and go; robots turn away from loud things")),
    (r"\b(dungeon|crypt|catacomb|caves?|cavern|haunted|horror)\b", (
        "Rats run along the walls and vanish when somebody comes close",
        "Bats fly up when something is loud",
        "Dust and drops fall from the ceiling; torches flicker")),
    (r"\b(war|warfare|battlefield|military|army|soldiers?|ruined|bombed)\b", (
        "Birds fly up from the roofs whenever something explodes",
        "Two or three people hurry between the houses and run from gunfire",
        "A dog crosses the street, stops, looks, and hides when it gets loud")),
    (r"\b(farm\w*|barn|ranch|meadow|harvest|village green)\b", (
        "Chickens and other animals walk about, eat, and run apart when somebody runs through them",
        "Birds sit on the fences and fly up when something is loud",
        "A neighbour walks along the lane, stops and waves")),
    (r"\b(knights?|castle|kingdom|fantasy|wizard|magic|medieval|tavern|elves|dragons?)\b", (
        "Villagers walk between the houses, stop and talk, and run from a fight",
        "Hens and a dog are on the paths and get out of the way",
        "Birds circle over the towers and fly up when something is loud")),
    (r"\b(snow\w*|ice|frozen|arctic|winter|glacier)\b", (
        "A few animals cross the snow, stop, listen and run from loud things",
        "Birds circle high up in the pale sky",
        "Now and then snow slides off a branch or a roof")),
    (r"\b(desert|dunes?|canyon|oasis|western|savannah?)\b", (
        "Birds of prey circle high up over the sand",
        "Small animals run from stone to stone and hide when something comes close",
        "A traveller passes far away; dust blows across the ground")),
    (r"\b(harbou?r|port|sea|ocean|beach|island|coast|pirates?|underwater|river)\b", (
        "Gulls sit on posts and boats and fly up when something is loud",
        "One or two people walk along the water, stop and look out",
        "Small boats rock; in the distance one passes by")),
    (r"\b(city|town|streets?|downtown|traffic|race ?track|racing|shops?)\b", (
        "People walk along the houses, stop, talk and step aside for the player",
        "Pigeons eat on the ground and fly up when somebody runs or something is loud",
        "Now and then a car passes on a side street")),
    (r"\b(forest|woods?|jungle|mountains?|wild|nature|valley|swamp|camp)\b", (
        "Deer or other shy animals eat between the trees and run from loud things",
        "Birds fly up when somebody comes close",
        "Leaves and small insects drift through the light")),
)
_ANY_LIFE = (
    "A few passers-by or animals that belong here walk, stop, look around and go on",
    "They run from anything loud and come back when it is quiet",
    "Small things move by themselves: birds, leaves, dust in the light")

_WEATHER = (
    (r"\b(snow\w*|ice|icy|frozen|arctic|winter|glacier)\b", "Pale winter sun, light snow, thin fog"),
    (r"\b(desert|dunes?|sand|canyon)\b", "Hard bright sun, dust in the wind"),
    (r"\b(swamp|marsh|jungle|bog)\b", "Damp green light, fog close to the ground"),
    (r"\b(harbou?r|port|sea|ocean|coast|docks?)\b", "Grey clouds over the water, wind, light rain"),
    (r"\b(night|midnight|moonlit)\b", "Clear night, cold moonlight, thin fog"),
    (r"\b(forest|woods?|treeline|orchard)\b", "Low sun between the trees, leaves in the wind"),
)

_FIGHT_BEATS = (
    "Quiet start: the player looks around and gets ready, nobody attacks yet",
    "First contact: one small group, easy to beat",
    "Surprise: something comes from a side nobody expected, a different one each round",
    "Breather: a short calm moment to repair, pick up or look around",
    "Peak: the most against the player at once")
_PEACE_BEATS = (
    "Quiet start: one easy thing to do, close by",
    "First success: it works, and the place shows it",
    "Surprise: weather, a visitor or something that goes wrong changes the plan, a different one each round",
    "Busiest moment: several things want the player at once")
_NO_LESSON = re.compile(r"\b(pause|menu|quit|settings|restart|again|save|load|zoom|closer|full screen|mute)\b", re.I)


def _words(text: str) -> set[str]:
    found = set()
    for word in re.findall(r"[a-z]+", text.lower()):
        found.update((word, word[:-1] if word.endswith("s") else word))
    return found


def _all_text(template: dict, *sections: str) -> str:
    def walk(value) -> str:
        if isinstance(value, dict):
            return " ".join(walk(item) for item in value.values())
        if isinstance(value, list):
            return " ".join(map(walk, value))
        return value if isinstance(value, str) else ""
    return " ".join(walk(template.get(section)) for section in sections)


def is_fight(template: dict) -> bool:
    """Is anybody against the player in this game?"""
    return len(set(map(str.lower, _FIGHT.findall(_all_text(template, "idea", "play", "cast", "features"))))) >= 2


def kind_of(item: dict) -> str:
    """"you", "person", "machine", "animal", or "" for a thing that never acts by itself."""
    name = f"{item['role'].replace('-', ' ')} {item['name']}"
    if _YOU.search(item["about"]) or _YOU.search(item["role"]) or _YOU.search(item["name"]):
        return "you"
    if _NEVER_MOVES.search(item["behaviour"]):
        return ""
    last, words = _words(item["role"].rsplit("-", 1)[-1]), _words(name)
    for kind, known in (("person", _PEOPLE), ("machine", _MACHINES), ("animal", _ANIMALS), ("", _THINGS)):
        if last & known:
            return kind
    for kind, known in (("animal", _ANIMALS), ("machine", _MACHINES), ("", _THINGS)):
        if words & known:
            return kind
    return "person" if item["notices"] or _ALIVE.search(f"{name} {item['about']} {item['behaviour']}") else ""


def _way(item: dict, fight: bool) -> tuple[str, ...]:
    kind = kind_of(item)
    if kind in ("", "you"):
        return ("",) * 4
    against = _AGAINST.search(f"{item['role'].replace('-', ' ')} {item['name']} {item['about'].partition('.')[0]}")
    if kind == "machine" and not _ARMED.search(f"{item['role']} {item['name']} {item['behaviour']}"):
        against = fight = False
    return _WAYS[kind, "against" if against else "fight" if fight else "peace"]


def reacting(template: dict) -> list[dict]:
    """Everybody in the cast who says what makes them react and what they do then."""
    return [item for item in template["cast"]["items"] if item["notices"] and item["does"]]


def fill(template: dict) -> dict:
    """A copy of a complete template in which nothing about reactions, life, weather, beats and first steps is empty."""
    out = deepcopy(template)
    import table_game

    table = table_game.builds(out)              # nobody takes cover at a table
    play, world, fight = out["play"], out["world"], is_fight(out) and not table
    for item in out["cast"]["items"]:
        if kind_of(item) != "you":
            for key, text in zip(REACTIONS, table_game.MANNERS if table and kind_of(item) == "person" else _way(item, fight)):
                item[key] = item[key] or text
    place = _all_text(out, "idea", "world")
    if not world["life"] and (world["setting"] or world["maps"]):
        world["life"] = list(next((lines for pattern, lines in _LIFE if re.search(pattern, place, re.I)), _ANY_LIFE))
    for item in world["maps"]:
        text = f"{item['name']} {item['about']}"
        item["weather"] = item["weather"] or next(
            (line for pattern, line in _WEATHER if re.search(pattern, text, re.I)), out["look"]["light"][:200])
    if not play["beats"] and play["loop"]:
        play["beats"] = [*(_FIGHT_BEATS if fight else _PEACE_BEATS),
                         f"Finish: {play['win'] or play['loop'][-1]}"[:240]]
    if not play["first_steps"]:
        lessons = [item for item in play["controls"] if item["does"] and not _NO_LESSON.search(item["does"])]
        play["first_steps"] = [{"do": item["does"], "press": item["press"], "done": "The player has done it once"}
                               for item in lessons[:4]]
    return out


def thin(template: dict) -> list[dict]:
    """What the AI that leads the talk should still add by itself, in the shape of `game_template.missing`.

    Only for parts that already have something in them, and never a reason to wait: `fill` closes what stays open.
    """
    out: list[dict] = []
    play, world = template["play"], template["world"]
    if play["loop"]:
        if len(play["beats"]) < FEWEST_BEATS:
            out.append({"section": "play", "why": "beats: how one round rises and falls, 4 to 6 lines."})
        if len(play["first_steps"]) < FEWEST_STEPS:
            out.append({"section": "play", "why": "first_steps: what a new player does in the first minute, 3 to 5 steps."})
    if world["maps"]:
        if len(world["life"]) < FEWEST_LIFE:
            out.append({"section": "world", "why": "life: who and what lives in the background, 3 to 5 lines."})
        bare = [item["name"] for item in world["maps"] if not item["weather"]]
        if bare:
            out.append({"section": "world", "why": f"weather: light and weather of {', '.join(bare)}."})
    silent = [item["name"] for item in template["cast"]["items"]
              if kind_of(item) not in ("", "you") and not (item["notices"] and item["does"])]
    if silent:
        out.append({"section": "cast", "why": "calm, notices, does, gives_up of " + ", ".join(silent[:8]) + "."})
    return out
