"""What makes a game screen easy to read: one short text for everybody who touches it.

The designer plans by it, the code writer follows it and the reviewer judges by it.
The numbers are constants, so the text and the measuring in hud_designer.check()
cannot say different things. Text size, contrast and "never colour alone" are from
DEX's own guide game-ui-ux (it quotes the Xbox Accessibility Guidelines 101 and 102).
"""

from __future__ import annotations

import hud_kinds

MOST_WIDGETS = 7
MOST_COVER = 0.15          # of the picture, all plates together
QUIET_MIDDLE = 0.5         # the middle half in each direction stays free
CLEAR_PIXELS = 9             # real pixels: under this height no letter can be read, whatever the window
SMALLEST_TEXT = 18         # design pixels at 1920 x 1080
LEAST_CONTRAST = 4.5
MOST_WORDS = 4             # in one line of a widget
MOST_ROWS = 4              # goals shown at once
SIZES = ((1280, 720), (1920, 1080), (2560, 1080))

RULES = f"""RULES FOR THE SCREEN OF A GAME

The world is the star. The screen only answers questions the player has right now.
1. At a glance. While playing, a player looks at the edge for a third of a second. Every widget answers one question in
   that time: Am I fine? What must I do? Where? What can I use now? What cannot answer such a question is left out.
2. Three levels. Loud: what kills you or wins the game now. Normal: your own state and the goal. Quiet: everything else, in
   the muted colour. Only one thing is the biggest on the screen, the one the player checks most often.
3. Icon, bar, number, in this order, before words. A bar for "how much is left", a number for "how many", an icon for "of
   what". No sentences: at most {MOST_WORDS} words a line. Never write what the picture already shows.
4. Groups. Things that are used together stand together: health with armour, money with the shop, abilities in one row.
   One corner, one subject. At most {MOST_WIDGETS} widgets in all.
5. Places people know. Own state in a corner, goal at the top, map in a corner or at the top, what you use at the bottom,
   within reach of the eye. A place that the game's owner has asked for always wins.
6. The middle belongs to the game: nothing but a sight, a short message and names of things in the world. All plates
   together cover at most {MOST_COVER:.0%} of the picture.
7. Quiet when nothing happens. Hide what does not apply: no plate for "nothing selected", no boss bar without a boss, no
   warning without a danger. Something that has not changed does not move, blink or glow.
8. Loud only for danger. Red means danger or enemy, orange means look here, green means yours or done, the accent colour
   means you. Colour never stands alone: there is always an icon, a word or a shape too. Health pulses only when it is low.
9. Every action answers. A slot shows ready, in use, waiting with seconds, or locked. A hit, a loss and a finished goal are
   seen at once, once, and then it is quiet again.
10. Readable everywhere. Text at least {SMALLEST_TEXT} pixels at 1080p, contrast at least {LEAST_CONTRAST}:1, nothing cut off,
    nothing on top of something else, in a small window and on a very wide screen.
11. The keys are not on the screen. They wait behind the small H plate; only the key of a slot or of a thing in reach is shown.
12. Say it like a person: "Backup drones", "Hold the bridge". No code names, no coordinates, no empty words like "Status".
13. Menus. One loud button: what most players want now. "Back" and "Quit" are quiet. One or two words a button, at most six
    buttons. A choice says what is different about it. A shop shows what one has. The end of a round shows one feeling, two or
    three numbers and the way on."""

# How the best known games of a kind arrange their screen, for the designer.
KINDS = {
    "rts": "Strategy: map and selected units are the tools of the player. Goal and supplies at the top, selection at the "
           "bottom in the middle, orders or abilities bottom right. Nothing selected, nothing shown.",
    "tower_defence": "Tower defence: lives, money and wave are one short row at the top; the towers to build, with their price, "
                     "are one row at the bottom. The road stays free.",
    "shooter": "Shooter: eyes stay on the sight. Health bottom left, ammunition bottom right, goal small "
               "at the top. The score or the enemies left only when the goal is about them.",
    "horror": "Horror: as little as possible, because a bare screen is frightening. What runs out (light, breath) small in a corner, "
              "a goal, a prompt at things in reach. No map unless the story gives one.",
    "stealth": "Stealth: how loud or how visible you are is the most important thing on the screen, near the bottom middle. Goal and "
               "gadgets small in the corners.",
    "racing": "Racing: speed bottom right, alone. Place and lap top left, time at the top, the track bottom left. "
              "The road ahead stays free.",
    "puzzle": "Puzzle: the board is everything. Moves or time, goal and score in one calm row at the top; helpers at the bottom.",
    "farm": "Farm and cosy games: day, clock and money in one corner, the tools in one row at the bottom, strength small. Friendly, "
            "never urgent.",
    "rpg": "Role play: health, magic and strength in one plate in one corner (red, blue, green, as everybody knows them), the quest on "
           "the other side, spells or things in one row at the bottom. A wide bar only while a boss lives.",
    "survival": "Survival: health first, then hunger, thirst or warmth as thin bars with icons in the same group; what you carry in "
                "one row at the bottom; day and time in a corner.",
    "platformer": "Platformer: lives and collected things small at the top. The level is the interface.",
    "flight": "Flight: speed, height and hull near the lower corners, target and goal at the top, a sight in the middle.",
    "adventure": "Adventure: goal and what you carry; everything else appears when it is needed.",
    **hud_kinds.RULES,
}

FOR_CODE = """THE SCREEN IS NOT YOURS TO DRAW
DEX draws the whole screen from assets/hud/hud.json with the game's own art. Your code only tells it values.
- Never spawn Node, Text, ImageNode, Button or any other UI node, never load a font, never place anything on the screen.
- Say the truth every frame with the ids of hud.json; equal values cost nothing. Do not invent ids or icons.
- Texts you send are short: at most 4 words, no sentences, no coordinates, no code names.
- Show a widget only while it says something: hide the selected unit when nothing is selected, the boss bar without a boss.
- Loud is for danger: tone "bad" only for danger or enemies, "warn" for look here, "good" for yours or done.
- hud.say() is for things that just happened and matter: a place lost, a wave coming. Not for every shot, never every frame.
- Send places as they are in the world: DEX turns the map, keeps names (hud.mark) apart and makes long words fit.
- Rings on the ground are hud.ring(), never gizmos or a torus: they look like an editor. Smoke and light stay yours."""

FOR_REVIEW = """JUDGE THE SCREEN LIKE A PLAYER WHO SEES IT FOR THE FIRST TIME
Look one second, then say what you know: Am I fine? What must I do? Where? What can I use? Whatever you had to search or
read is a problem. Then look for: two things on top of each other, cut words, plates that hide the action, texts too small or
pale against the world, more than one thing shouting, words where an icon would do, empty or meaningless numbers, an icon that
shows something else than its name says, uneven distances between plates. When you are told what was changed, look for each of these
changes in the picture: what cannot be seen there was not done, and you say so."""


def rules(reader: str = "designer", kind: str = "") -> str:
    """The rules for "designer", "coder" or "reviewer"; with a kind of game also how that kind is usually arranged."""
    extra = {"coder": FOR_CODE, "reviewer": FOR_REVIEW}.get(reader, "")
    return "\n\n".join(part for part in (RULES, KINDS.get(kind, ""), extra) if part)
