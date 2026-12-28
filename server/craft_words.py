"""The names and sentences of the crafts (build_agents.SUBJECTS), as they fit the kind of the game.

A card game has no shots. "Shots, hits and weather look too simple" stood in the report of a quiet evening at the kitchen table, and the
one who judged and the one who wrote had the same words before them. Here is the one small table for that: per kind of game what is
said otherwise, in English and in German. What is not in it is said as before, and a battle reads every word as before.

    kind(template)                  which column: "cards", "farm", ... or "" for the words of SUBJECTS
    subject(key, base, template)    one craft with its own title, short, weak, build and anchors
    german(line)                    a sentence of this table or of SUBJECTS in German; any other line stays as it is
"""

from __future__ import annotations

import re
from typing import Any

import game_kinds

# craft -> kind -> what is said otherwise. "table" stands for cards, board and casino together; the nearest one counts.
_TABLE = ("cards", "board", "casino")
_OTHERWISE: dict[str, dict[str, dict]] = {
    "look": {
        "table": {"weak": "The table and the room still look plain."},
        "puzzle": {"weak": "The puzzle and what is around it still look plain."}},
    "variety": {
        "table": {"weak": "The room looks the same everywhere, and nothing in it is worth a look.",
                  3: "What lies on the table can be told apart at a glance, and what stands around it differs in kind, turn or size."}},
    "life": {
        "table": {"short": "life at the table", "weak": "Those at the table hardly react to what happens.",
                  "build": "everybody at the table looks at the cards or pieces, thinks, reacts to luck and bad luck and moves while he waits; "
                           "something in the room lives that is not part of the game",
                  1: "Nobody and nothing moves unless the player does something.",
                  2: "The others only move in their own turn. They sit like posts while they wait, nobody notices luck or bad luck, and nothing else stirs.",
                  3: "Everybody looks at the game, thinks and reacts; whoever waits still moves; at least two things move that have nothing to do with the game.",
                  4: "The room lives without you: light, weather, an animal or people have something to do, and faces tell how the game stands."},
        "farm": {"weak": "Animals and people have too little to do of their own.",
                 "build": "animals and people have something to do of their own, plants move in the wind, the day and the weather change the place",
                 3: "Animals eat, rest and come running; people work and greet; at least two things move that have nothing to do with your work."},
        "story": {"weak": "The place and its people hardly react to you.",
                  "build": "people have something to do of their own, notice you and remember; light, weather and small things move",
                  3: "People do something of their own, notice you and answer to what you did; at least two things move that have nothing to do with you."},
        "puzzle": {"weak": "What is around the puzzle does not live yet.",
                   "build": "something around the puzzle moves by itself, and the place answers when a step is right",
                   3: "The place answers to every step, and at least two things in it move by themselves without getting in the way."},
        "race": {"weak": "The road and its edge feel empty.",
                 3: "The other drivers fight for their place and make mistakes; people and animals stand at the road and look; at least two things move that have nothing to do with the race."}},
    "movement": {
        "table": {"weak": "Cards, pieces and people do not move naturally yet.",
                  "build": "cards and pieces lift, glide and land softly, hands reach what they take, nobody jumps from one pose to the next",
                  2: "Things move, but in a straight line at one speed, through each other or through the table; people jump from one pose to the next.",
                  3: "Everything lifts, glides in an arc and lands softly where it belongs; people sit upright, turn their heads and reach what they take.",
                  4: "You feel the weight of a card or a piece, and the way somebody moves tells how he feels."}},
    "effects": {
        "table": {"weak": "Dealing, drawing and winning a round look too simple.",
                  "build": "a card or a piece that moves throws a shadow and lands with a little weight, a small moment of light for a good move and for the "
                           "end of a round, and nothing that hides the table",
                  1: "A move, a win and a loss show nothing, or a coloured ball or line.",
                  2: "There are effects, but made of plain shapes, or the same one for a small thing and a great one; or they hide the table.",
                  3: "Every move shows where it goes and that it has arrived; a good move, a win and a loss each have a small moment of their own that fades away.",
                  4: "The light of the room answers to what happens, and the end of a round is a moment you want to see again."},
        "cards": {"weak": "Cards that are dealt, drawn or turned over look too simple."},
        "casino": {"weak": "A throw, a win and a loss look too simple."},
        "board": {"weak": "A move and the end of a round look too simple."},
        "puzzle": {"weak": "A right step and a solved puzzle look too simple.",
                   "build": "every step shows what it changed, a right one glows for a moment, and a solved puzzle has a moment of its own",
                   1: "A step, right or wrong, shows nothing.",
                   2: "There are effects, but made of plain shapes, or the same one for a step and for the solution.",
                   3: "Every step shows what it has changed; a right one and the solution each have a moment of their own that fades away.",
                   4: "The whole place answers to the solution, and you want to see it again."},
        "story": {"weak": "Light, weather and the great moments look too simple.",
                  "build": "light and weather that fit the moment, and one picture for every turn of the story that stays in mind",
                  1: "Nothing but the words tells that something has happened.",
                  2: "There are effects, but made of plain shapes, or the same one for every moment.",
                  3: "Light, weather and small things fit what happens, and every turn of the story has its own picture.",
                  4: "You feel a great moment before you have read a word of it."},
        "farm": {"weak": "Watering, growing and harvesting look too simple.",
                 "build": "water darkens the earth, plants grow in steps you can see, a harvest throws leaves, rain wets",
                 1: "Sowing, watering and harvesting show nothing.",
                 2: "There are effects, but made of plain shapes, or the same one for every kind of work.",
                 3: "Water darkens the earth, plants grow in steps you can see, a harvest throws a few leaves, and weather looks like weather.",
                 4: "Morning, rain and harvest each have a light and a mood of their own."},
        "builder": {"weak": "Building, growing and weather look too simple.",
                    "build": "dust and a scaffold where something is built, smoke and lights where somebody lives, weather that wets",
                    1: "A new building is simply there from one moment to the next.",
                    2: "There are effects, but made of plain shapes, or the same one for everything that is built.",
                    3: "Building throws dust, a finished house shows that somebody lives in it, and weather looks like weather.",
                    4: "Day, night and weather change the whole place, and you see from far away how it is doing."},
        "race": {"weak": "Speed, dust, sparks and weather look too simple.",
                 "build": "dust, spray and sparks where wheels make them, more of it the faster it goes, marks on the road that stay",
                 1: "Speed, a crash and a skid show nothing, or a coloured ball or line.",
                 3: "Dust, spray, sparks and skid marks come from the wheels that make them and fit the speed; weather looks like weather.",
                 4: "They light up what is around them and hang in the air behind you, and you feel the speed before you read it."},
        "platform": {"weak": "Jumps, landings and hits look too simple.",
                     3: "Every jump, landing and hit has a small puff, flash or splash that fits its size and fades away."}},
    "sound": {
        "table": {"build": "use every sound you were given: cards, coins, dice or pieces, the people, the room itself, music, menus, winning and losing",
                  2: "A few sounds, or one and the same for every move; no music or nothing to hear of the room; silent for ten seconds and longer.",
                  3: "Cards, coins, dice or pieces, the people, menus, winning and losing each have their own sound; the room can always be heard; there is music."}},
    "maps": {
        "table": {"short": "the room", "title": "The room", "weak": "The room you play in needs more to it.",
                  "build": "every promised room or table with its own look, light and things to look at, and the game always the best thing in the picture",
                  1: "An empty room with a table in it, or a promised table cannot be started.",
                  2: "The rooms share one look, or walls and floor are bare; or nobody has seen more than the first one.",
                  3: "Every promised room starts, has its own light and things, and there is something to look at wherever you turn your eyes.",
                  4: "You would like to sit there, and every room tells who lives or plays in it.",
                  5: "You would play there again just because of the room."},
        "puzzle": {"short": "the levels", "title": "Levels", "weak": "The levels need more to them.",
                   "build": "every promised level with an idea of its own, harder step by step, and none that cannot be solved",
                   2: "The levels share one idea and one layout; or nobody has seen more than the first one.",
                   3: "Every promised level starts, can be solved and has an idea of its own, and they grow harder step by step.",
                   4: "Every level teaches something the next one plays with."},
        "farm": {"title": "The place", "short": "the place", "weak": "Your place needs more to it.",
                 "build": "fields, stable, house, water and paths where one expects them, short ways, something to find at the edge",
                 3: "Fields, animals, house and water each have their place, the ways are short, and there is something new to unlock or to find."},
        "story": {"title": "The places", "short": "the places", "weak": "The places of the story need more to them.",
                  "build": "every place of the story with its own look, clear ways and small things that tell what happened there",
                  3: "Every promised place can be reached, has its own look and clear ways, and small things in it tell something.",
                  4: "You look into every corner, because every corner tells something."},
        "builder": {"title": "The land", "short": "the land", "weak": "The land you build on needs more to it.",
                    "build": "land with water, hills, woods and room to build, so that it matters where something stands",
                    3: "It matters where something stands: water, hills, woods and ways differ, and there is room to grow."},
        "race": {"title": "Tracks", "short": "the tracks", "weak": "The tracks need more to them.",
                 "build": "every promised track with its own bends, heights and sights, a clear line, no long straight through nothing",
                 3: "Every promised track starts, has its own bends, heights and sights, and you always see where it goes on.",
                 4: "Every track has a place where you win or lose the race, and short cuts worth finding."}},
    "fun": {
        "table": {"build": "an answer at once, a risk and a choice in every turn, the others play differently each time, a round that stays open to the end",
                  3: "The game answers at once, there is a risk and a choice in every turn, the others play differently each time, and you can win and lose."},
        "farm": {"build": "an answer at once, a choice about time or money every day, something new every few days",
                 3: "The game answers at once, every day asks for a choice about time or money, and there is always a next thing to work for."},
        "builder": {"build": "an answer at once, a choice about room or money all the time, something new to build every few minutes",
                    3: "The game answers at once, room and money ask for a choice, a bad plan shows, and there is always a next thing to work for."},
        "story": {"build": "an answer at once, choices that change what comes, something to find out in every scene",
                  3: "The game answers at once, what you choose or find changes what comes, and you want to know how it goes on."},
        "puzzle": {"build": "an answer at once, every step can be taken back, a new thought in every level",
                   3: "The game answers at once, you see why a step was wrong, every level needs a new thought, and the solution feels clever."}},
}

# Every sentence and name that the owner can read, in German.
_GERMAN = {
    # as they are in SUBJECTS
    "The world still looks plain.": "Die Welt sieht noch schlicht aus.", "The same things stand around again and again.": "Es stehen immer wieder dieselben Dinge herum.",
    "The world feels empty and does not react to you.": "Die Welt wirkt leer und reagiert nicht auf dich.", "Things do not move naturally yet.": "Die Bewegungen wirken noch nicht natürlich.",
    "Shots, hits and weather look too simple.": "Schüsse, Treffer und Wetter sehen noch zu einfach aus.", "The sound of the game is still thin.": "Es ist noch wenig zu hören.",
    "The text and signs on the screen look unfinished.": "Texte und Zeichen auf dem Bildschirm wirken noch unfertig.", "The places you play in need more to them.": "Die Orte, an denen du spielst, brauchen noch mehr.",
    "The first minute does not show you well enough what to do.": "Die erste Minute zeigt noch nicht gut genug, was zu tun ist.",
    "What you do over and over is not much fun yet.": "Was du immer wieder tust, macht noch nicht genug Spaß.",
    "how the world looks": "das Aussehen der Welt", "variety": "die Abwechslung", "life around you": "das Leben um dich herum", "how things move": "die Bewegungen", "effects": "die Effekte",
    "the sound": "der Klang", "the screen": "der Bildschirm", "the maps": "die Orte", "the first minute": "die erste Minute", "the main thing you do": "das, was du am meisten tust",
    # as they are said here
    "The table and the room still look plain.": "Der Tisch und der Raum sehen noch schlicht aus.", "The puzzle and what is around it still look plain.": "Das Rätsel und alles darum herum sehen noch schlicht aus.",
    "The room looks the same everywhere, and nothing in it is worth a look.": "Der Raum sieht überall gleich aus, und nichts darin lädt zum Hinsehen ein.",
    "life at the table": "das Leben am Tisch", "Those at the table hardly react to what happens.": "Die anderen am Tisch reagieren kaum auf das, was passiert.",
    "Animals and people have too little to do of their own.": "Tiere und Menschen haben zu wenig Eigenes zu tun.", "The place and its people hardly react to you.": "Der Ort und seine Leute reagieren kaum auf dich.",
    "What is around the puzzle does not live yet.": "Um das Rätsel herum lebt noch nichts.", "The road and its edge feel empty.": "Die Strecke und ihr Rand wirken leer.",
    "Cards, pieces and people do not move naturally yet.": "Karten, Figuren und Menschen bewegen sich noch nicht natürlich.",
    "Dealing, drawing and winning a round look too simple.": "Austeilen, Ziehen und eine gewonnene Runde sehen noch zu einfach aus.",
    "Cards that are dealt, drawn or turned over look too simple.": "Karten, die ausgeteilt, gezogen oder aufgedeckt werden, sehen noch zu einfach aus.",
    "A throw, a win and a loss look too simple.": "Ein Wurf, ein Gewinn und ein Verlust sehen noch zu einfach aus.", "A move and the end of a round look too simple.": "Ein Zug und das Ende einer Runde sehen noch zu einfach aus.",
    "A right step and a solved puzzle look too simple.": "Ein richtiger Schritt und ein gelöstes Rätsel sehen noch zu einfach aus.",
    "Light, weather and the great moments look too simple.": "Licht, Wetter und die großen Momente sehen noch zu einfach aus.",
    "Watering, growing and harvesting look too simple.": "Gießen, Wachsen und Ernten sehen noch zu einfach aus.", "Building, growing and weather look too simple.": "Bauen, Wachsen und Wetter sehen noch zu einfach aus.",
    "Speed, dust, sparks and weather look too simple.": "Tempo, Staub, Funken und Wetter sehen noch zu einfach aus.", "Jumps, landings and hits look too simple.": "Sprünge, Landungen und Treffer sehen noch zu einfach aus.",
    "the room": "der Raum", "The room you play in needs more to it.": "Der Raum, in dem du spielst, braucht noch mehr.", "the levels": "die Level", "The levels need more to them.": "Die Level brauchen noch mehr.",
    "the place": "der Ort", "Your place needs more to it.": "Dein Ort braucht noch mehr.", "the places": "die Orte", "The places of the story need more to them.": "Die Orte der Geschichte brauchen noch mehr.",
    "the land": "das Land", "The land you build on needs more to it.": "Das Land, auf dem du baust, braucht noch mehr.", "the tracks": "die Strecken", "The tracks need more to them.": "Die Strecken brauchen noch mehr.",
}
_ALSO = "Also still weak: "


def kind(template: Any) -> str:
    """The kind the plan names, else the sort the game looks like. "" for a battle and whatever nobody knows."""
    if not isinstance(template, dict) or not template:
        return ""
    name = str(game_kinds.part(template).get("id") or "")
    if not name:
        import census         # it reads build_agents, and build_agents reads this
        name = census.sort_of_game(template)
    return {"side": "platform"}.get(name, name)


def subject(key: str, base: dict, template: Any) -> dict:
    """One craft of SUBJECTS (``base``) in the words of this game."""
    name, own = kind(template), _OTHERWISE.get(key) or {}
    said = {**(own.get("table") or {} if name in _TABLE else {}), **(own.get(name) or {})}
    if not said:
        return base
    return {**base, **{word: text for word, text in said.items() if isinstance(word, str)},
            "anchors": {**base["anchors"], **{grade: text for grade, text in said.items() if isinstance(grade, int)}}}


def subjects(bases: dict[str, dict], template: Any) -> dict[str, dict]:
    return {key: subject(key, base, template) for key, base in bases.items()}


def german(line: str) -> str:
    """What the owner reads, in German. A line that nobody has translated stays as it is."""
    if line.startswith(_ALSO):
        return "Auch noch schwach: " + ", ".join(_GERMAN.get(name, name) for name in line[len(_ALSO):].rstrip(".").split(", ")) + "."
    return _GERMAN.get(line, line)


def every_sentence() -> set[str]:
    """All that the owner can read of this table, for the test that everything has its German."""
    return {text for kinds in _OTHERWISE.values() for said in kinds.values() for word, text in said.items() if word in ("weak", "short")}


def fits(text: str, template: Any) -> bool:
    """Whether a sentence speaks of nothing that this kind of game does not have: shots at a card table."""
    return kind(template) in ("", "battle", "strategy", "survival", "roleplay", "online_world", "world", "platform") or not re.search(
        r"\b(shots?|shoot\w*|explosions?|soldiers?|units?|recoil|muzzle|tanks?|vehicles?)\b", text, re.I)
