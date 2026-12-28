"""What a sound is made of, how big it is and how often it strikes: the words of a wish against the recordings.

A plan says "a wooden click when a mark is laid down". The nearest word is "click", and the click of the menus is a metal lever. So
every recording says here what it is made of, and sound_finder asks before it takes one:

    wanted("Two knocks on wood when ...")   what the words ask for: Wanted(made=("wood",), size="", strokes=2, where="")
    nearest("knock", want, fits)            the recording of the same kind that fits these words best: "knock/two"
    differs("click", want)                  what is still wrong with it, in plain words: "it is metal, not wood"; "" = it fits
    level("bell", want)                     0..1, how loud: a quiet wish of a recording that is not quiet by itself is played softer
    heard(wish)                             the part of a wish that is heard: "when a card is pushed" is not
    thing(part)                             the same without the place: "on a wooden table" says what coins lie on, not what they are

Only what somebody wrote down about a recording is said of it. One that is not in the table has nothing that could be wrong: an
engine, a wind and a voice are asked for by what they are, not by their material.
"""

from __future__ import annotations

import re
from typing import Callable, NamedTuple


class Traits(NamedTuple):
    groups: frozenset[str]      # sounds of one group are the same deed done to another thing
    made: frozenset[str]
    size: str                   # "small", "" or "heavy"
    strokes: int                # how often it is heard: 1, 2, 3; 0 = nobody counts that
    where: str


class Wanted(NamedTuple):
    made: tuple[str, ...] = ()
    size: str = ""
    strokes: int = 0
    where: str = ""
    on: tuple[str, ...] = ()        # what it is done to or done with: a knock on wood sounds like wood, a coin on wood does not
    around: tuple[str, ...] = ()    # every other thing of the place: only a step in the snow sounds like it


# recipe | what kind of deed | what it is made of | how big | strokes | where
_TABLE = """
click | click | metal | small | 1 |
click/fantasy | click | paper | small | 0 |
click/scifi | click | metal | small | 1 |
click-wood | click tap | wood | small | 1 |
click-metal | click | metal | small | 1 |
click-metal/two | click | metal | small | 2 |
click-metal/three | click | metal | small | 3 |
gears | gears | metal | small | 0 |
switch | switch | metal | small | 0 |
piece | piece | wood plastic | small | 1 |
tap-wood | tap | wood | small | 1 |
tap-metal | tap set | metal | small | 1 |
tap-glass | tap ring | glass | small | 1 |
tap-stone | tap set fallen | stone | small | 1 |
knock | knock | wood | | 1 |
knock/two | knock | wood | | 2 |
knock/three | knock | wood | | 3 |
knock-door | knock | wood | heavy | 1 |
knock-door/two | knock | wood | heavy | 2 |
knock-door/three | knock | wood | heavy | 3 |
pop | pop | | small | 1 |
bubble | bubble | water | small | 0 |
beep | beep | | small | 1 |
beep/two | beep | | small | 2 |
beep/three | beep | | small | 3 |
bell | ring | metal | small | 1 |
bell/two | ring | metal | small | 2 |
bell/three | ring | metal | small | 3 |
ding | ring | metal | small | 1 |
bell-deep | ring strike | metal | heavy | 1 |
bell-deep/two | ring strike | metal | heavy | 2 |
bell-deep/three | ring strike | metal | heavy | 3 |
clock-strike | ring strike | metal | heavy | 0 |
tone | tone | | small | 1 |
tone/two | tone | | small | 2 |
tone/three | tone | | small | 3 |
tone-low | tone | | heavy | 1 |
gong | gong | metal | heavy | 1 |
clang | bang set | metal | heavy | 1 |
thud | bang set | | | 1 |
drop-wood | bang | wood | | 1 |
stone-hit | bang broken fallen | stone | heavy | 1 |
bump | crash | metal | heavy | 0 |
wreck | crash | metal | heavy | 0 |
chips | chips rattle | plastic | small | 0 |
coin | coin | metal | small | 0 |
rattle-wood | rattle | wood | small | 0 |
chain | rattle | metal | | 0 |
dice | dice | | small | 0 |
whistle | whistle | | | 1 |
whistle/two | whistle | | | 2 |
whistle/three | whistle | | | 3 |
creak-wood | creak | wood | | 0 |
metal-creak | creak | metal | heavy | 0 |
slide-wood | slide | wood | small | 0 |
scrape | slide | metal | | 0 |
drag | slide | wood | heavy | 0 |
door | door | wood | | 0 |
door-metal | door shut | metal | heavy | 0 |
door-slide | slide-door | metal | heavy | 0 |
door-close | shut | wood | | 0 |
door-slam | slam | wood | heavy | 1 |
gate | door | metal | heavy | 0 |
lock | lock | metal | small | 0 |
chest | chest | wood metal | | 0 |
wood-break | broken | wood | heavy | 0 |
glass | broken | glass | | 0 |
bone-break | broken | bone | small | 0 |
debris | falling | stone metal | | 0 |
debris/old | falling | stone wood | | 0 |
collapse | falling | stone wood glass | heavy | 0 |
rumble | rumble | | heavy | 0 |
tree-fall | tree | wood leaves | heavy | 0 |
hammer | work | metal wood | heavy | 0 |
build | work | metal wood | heavy | 0 |
anvil | work | metal | heavy | 0 |
mine-stone | work | stone | heavy | 0 |
chop | chop | wood | heavy | 0 |
drill | drill | | heavy | 0 |
repair | repair | metal | | 0 |
repair/old | repair | metal wood | | 0 |
saw-metal | saw | metal | heavy | 0 |
stapler | stapler | metal | small | 0 |
tools | tools | metal | heavy | 0 |
shears | shears | metal | | 0 |
step-dirt | step | earth stone | | 0 |
step-gravel | step | stone | | 0 |
step-grass | step | leaves | | 0 |
step-snow | step | snow ice | | 0 |
step-sand | step | sand | | 0 |
step-hard | step | stone | | 0 |
step-wood | step | wood | | 0 |
step-metal | step | metal | | 0 |
step-water | step | water | | 0 |
run-dirt | run | earth stone | | 0 |
run-gravel | run | stone | | 0 |
run-grass | run | leaves | | 0 |
run-snow | run | snow ice | | 0 |
run-sand | run | sand | | 0 |
run-hard | run | stone | | 0 |
run-wood | run | wood | | 0 |
run-metal | run | metal | | 0 |
run-water | run | water | | 0 |
step-big | big-step | earth stone | heavy | 0 |
step-mech | big-step | metal | heavy | 0 |
hoof | hoof | | | 0 |
jump | jump | cloth | small | 0 |
land | land | cloth leather | | 0 |
cloth | cloth | cloth leather | small | 0 |
leather | cloth | leather metal | small | 0 |
armour-move | cloth | metal | | 0 |
cloth-rip | rip | cloth | small | 0 |
parachute | parachute | cloth | | 0 |
body-hit | flesh | | | 0 |
gore | flesh | | | 0 |
punch | punch | | | 0 |
body-fall | fall | | heavy | 0 |
blade-hit | cut | | | 0 |
harvest | harvest | leaves | | 0 |
leaves | leaves | leaves | small | 0 |
bottle | glassware | glass | small | 0 |
drink | glassware | glass water wood | small | 0 |
pots | pots | metal clay | | 0 |
book | paper | paper | small | 0 |
card | card | paper | small | 0 |
paper | crumple | paper | small | 0 |
box | box | paper | | 0 |
write | write | plastic | small | 0 |
pickup | pickup | leather cloth | small | 0 |
drop-weapon | drop-weapon | metal | heavy | 0 |
clock | clock | metal | small | 0 |
whoosh | swing | air | | 0 |
whoosh/plain | swing | air | | 0 |
swing | swing | air | | 0 |
splash | splash | water | | 0 |
swim | splash | water | small | 0 |
drip | drip | water | small | 1 | cave
drain | drain | water | | 0 |
steam | steam | water air | | 0 |
sword | sword | metal air | | 0 |
shield | shield | metal | heavy | 0 |
draw-sword | draw | metal | | 0 |
draw-knife | draw | metal | small | 0 |
bow | bow | | | 0 |
bow-draw | bow | wood | | 0 |
arrow-by | arrow | air | | 0 |
rope | rope | metal cloth | | 0 |
ball-bounce | ball | leather wood | | 0 |
ski | ski | snow | | 0 |
ski-pass | ski | snow | | 0 |
armour-hit | armour | metal | heavy | 0 |
armour-hit/heavy | armour | metal | heavy | 0 |
ricochet | ricochet | metal | small | 0 |
shell-casing | casing | metal | small | 0 |
shell-casing/cannon | casing | metal | heavy | 0 |
rain | rain | water leaves | | 0 |
rain-roof | rain | water metal | | 0 |
pistol | pistol | | | 0 |
pistol/indoors | pistol | | | 0 | indoors
burst | burst | | | 0 |
burst/hall | burst | | | 0 | indoors
battle-far | far | | | 0 | far
explosion-far | far | | heavy | 0 | far
artillery | far | | heavy | 0 | far
thunder | thunder | | heavy | 0 | far
"""


def _read() -> dict[str, Traits]:
    out = {}
    for line in _TABLE.strip().splitlines():
        name, groups, made, size, strokes, where = [part.strip() for part in (line + " ").split("|")]
        out[name] = Traits(frozenset(groups.split()), frozenset(made.split()), size, int(strokes), where)
    return out


TABLE = _read()

# The words of a wish. Only a word that says what a thing is made of, or a thing that is always made of it: a "supply crate" is no wooden parachute.
_MADE = (
    (r"wood(?:en)?|timber|oak|planks?|floor ?boards?", "wood"),
    (r"metal(?:lic)?|steel|iron|tin|brass|copper|bronze|screws?|nails?|pins?|needles?|keys?|coins?|valves?", "metal"), (r"glass|crystal|window ?panes?", "glass"),
    (r"(?:mill|grave|flag|cobble)?stones?|rocks?|marble|granite|pebbles?|concrete|bricks?|boulders?", "stone"), (r"paper|cardboard|parchment|cards?|pages?|books?|letters?", "paper"),
    (r"cloth|fabric|silk|velvet|cotton", "cloth"), (r"leather", "leather"), (r"plastic", "plastic"), (r"bones?", "bone"),
    (r"porcelain|china|ceramic|clay", "clay"), (r"snow", "snow"), (r"ice(?! cubes?)", "ice"), (r"sand", "sand"), (r"mud|earth|dirt|soil", "earth"),
    (r"leaves|grass|hay|straw", "leaves"), (r"water|puddles?", "water"),
)
_MADE_WORD = re.compile("|".join(rf"\b(?P<{name}>{pattern})\b" for pattern, name in _MADE))
_SMALL = r"\b(?:small|little|tiny|soft\w*|gentle|gently|light(?! ?(?:switch\w*|bulbs?|s\b))|lightly|quiet\w*|faint\w*|delicate|discreet)\b"
_HEAVY = r"\b(?:heavy|heavily|big|huge|loud\w*|deep|low|massive|hard|mighty|booming|enormous|thick)\b"
_QUIET = r"\b(?:soft\w*|gentle|gently|quiet\w*|faint\w*|discreet)\b"
_ADVERBS = r"\b(?:softly|gently|quietly|lightly|faintly|loudly|heavily)\b"
_FAR = r"\b(?:distant|far[ -]?away|far[ -]?off|from afar|in the distance|on the horizon|faraway)\b"
_WHERE = ((_FAR, "far"), (r"\b(?:caves?|caverns?|tunnels?)\b", "cave"),
          (r"\b(?:indoors?|inside|in (?:a|the) (?:\w+ )?(?:rooms?|halls?|house|corridors?|cellar|building)|corridors?|hallway)\b", "indoors"))
_COUNTED = (r"(?:knocks?|taps?|clicks?|bells?|rings?|beeps?|bleeps?|blips?|chimes?|hits?|thuds?|dings?|strokes?|strikes?|notes?|tones?|shots?|claps?|blasts?|"
            r"whistles?|pops?|bangs?|honks?|clinks?|cracks?|drips?|blows?|raps?|gongs?)")
_NUMBERS = ((r"two|double|a pair of|2", r"twice|two times", 2), (r"three|triple|3", r"thrice|three times", 3), (r"one|a single|single|1", r"once", 1),
            (r"four|4", r"four times", 4), (r"five|5", r"five times", 5), (r"six|6", r"six times", 6))
# Behind these words stands the moment, and not the sound: "a click once the lock is open", but "it rings once", "one after the other".
MOMENT = (r"\b(?:when(?:ever)?|while|as soon as|as(?! \w+ as\b)|after(?! (?:the other|each other|another)\b)|before|once(?! (?:more|on|at|in|and|or)\b)(?=\s+\w)|if|until|till|"
          r"each time|every time|during|sobald|w(?:ä|ae)hrend|nachdem|bevor|wenn|jedes ?mal)\b")
_MOMENT = re.compile(MOMENT)
# Behind these stands where it happens or what it is done with; "it goes on", "knocked over" have nothing behind them.
PLACE = (r"\b(?:onto|on|upon|into|in|inside|at|from|for|through|over|across|along|behind|beside|under(?:neath)?|beneath|below|above|near|next to|by|against|past|around|"
         r"between|outside|towards?|with)\b(?=\s+\w)")
_PLACE = re.compile(PLACE)
_TOUCHED = re.compile(r"\b(?:onto|on|upon|at|over|across|against|with)\b(?=\s+\w)")
# What a wish says it does NOT want: "rain, but no thunder", "a soft click, never a loud bang", "a bell instead of a horn".
_NOT = re.compile(r"\b(?:no|not(?! enough)|never|without|nor|neither|instead of|rather than)\b[^.,;:]*")
# These sound like what they are done to: a step on gravel, a knock on wood, a tap on the glass. A coin on wood is still a coin.
_WALKS, _STRUCK = frozenset("step run big-step hoof rain".split()), frozenset("knock tap bang set fallen work ball".split())
_SOUNDS = r"\b(?:sounds?|noises?|background|ambien\w+|atmosphere)\b"
_HEARD_AS = {"wood": "wood", "leaves": "leaves", "earth": "earth", "flesh": "flesh", "clay": "china"}
_TIMES, MOST_STROKES = {1: "once", 2: "twice", 3: "three times"}, 3


def unlabelled(wish: str) -> str:
    """What stands before a colon is a thing ("Chips: a short click"), a place where sounds are ("Kitchen sounds: a clock"), or only
    the moment ("The 500 chip opens: two bright tones"); then it is left out. What it says it does not want is left out too."""
    whole = str(wish).lower()
    text = _NOT.sub(" ", whole)
    text = text if re.search(r"[^\W\d_]{3}", text) else whole
    label, _, rest = text.partition(":")
    if not rest.strip():
        return text
    if len(label.split()) <= 2:
        return f"{label} {rest.strip()}"
    return f"{label}, {rest.strip()}" if re.search(_SOUNDS, label) else rest.strip()


def heard(wish: str) -> str:
    """"Two knocks on wood when somebody has one card left" -> "two knocks on wood": the rest is the moment. "A click when a piece is
    chosen, and a chime when it moves" is two sounds; "a bell when the door opens, and the light goes on" is one. A moment that stands
    first ends at its comma: "when the door opens, a bell"."""
    text, out, moment = unlabelled(wish), [], False
    for part in re.split(r"[,;](?: and| then| but)*\b|, ", text):
        said, *later = _MOMENT.split(part, maxsplit=1)
        if said.strip(" .:") and (not moment or later):
            out.append(said.strip(" .:"))
        moment = moment or bool(later and said.strip(" .:"))
    return ", ".join(out) or text


def moment(wish: str) -> str:
    """"Two knocks on wood when somebody has one card left" -> "somebody has one card left"; "" when the wish names no moment."""
    return next(iter(_MOMENT.split(unlabelled(wish), maxsplit=1)[1:]), "").strip(" ,.;:")


def thing(part: str) -> str:
    """"a key turning in a wooden door" -> "a key turning": what is heard, without where and without what it is done with."""
    return _PLACE.split(part, maxsplit=1)[0].strip(" ,.;:")


def wanted(text: str) -> Wanted:
    """What the words of a wish, or of a part of it, say about the sound itself."""
    text = heard(text)
    own = " , ".join(thing(part) for part in text.split(","))
    touched = " , ".join(thing(piece) for part in text.split(",") for piece in _TOUCHED.split(part)[1:]).replace("window", "glass ")
    made, on, around = (tuple(dict.fromkeys(found.lastgroup for found in _MADE_WORD.finditer(said))) for said in (own, touched, text))
    how = f"{own} , " + " , ".join(re.findall(_ADVERBS, text))        # "a small coin on a hard floor" is no heavy one
    size = "heavy" if re.search(_HEAVY, how) else "small" if re.search(_SMALL, how) else ""
    strokes = next((number for before, behind, number in _NUMBERS
                    if re.search(rf"\b(?:{before})\b(?:[ -][\w'-]+){{0,2}}[ -]{_COUNTED}\b", text) or re.search(rf"\b(?:{behind})\b", text)), 0)
    again = re.search(rf"\b({_COUNTED})\b((?:[ ,-]+(?:and )?\1\b)+)", text)                         # "knock, knock, knock"
    strokes = strokes or (1 + len(re.findall(rf"\b{again[1]}\b", again[2])) if again else 0)
    return Wanted(made, size, strokes, next((where for pattern, where in _WHERE if re.search(pattern, text)), ""),
                  tuple(name for name in on if name not in made), tuple(name for name in around if name not in made + on))


def _made(own: Traits, want: Wanted) -> tuple[str, ...]:
    """What this recording should be made of: the thing itself, for a knock what it is on as well, for a step whatever is there."""
    return want.made + want.on + want.around if own.groups & _WALKS else want.made + want.on if own.groups & _STRUCK else want.made


def _points(own: Traits, want: Wanted) -> float:
    points, asked = 0.0, _made(own, want) or (want.on if "click" in own.groups else ())
    if asked and own.made:                       # the first word counts a little more: "wooden thud on stone"
        points += next((4 - 0.3 * place for place, made in enumerate(asked) if made in own.made), -4)
    if want.strokes and own.strokes:             # no recording holds more than three: then a single one is played that often
        points += 3 if own.strokes == want.strokes else 0 if want.strokes > MOST_STROKES and own.strokes == 1 else -1
    if want.size:
        points += 0.6 if not own.size else 1 if own.size == want.size else -1
    if own.where:
        points += 2 if own.where == want.where else -0.6
    return points


def nearest(name: str, want: Wanted, fits: Callable[[str], bool] = lambda name: True) -> str:
    """The recording of the same kind of deed that fits the words best; the one that was named, when none fits better."""
    own = TABLE.get(name)
    if own is None or want == Wanted():
        return name
    best, points = name, _points(own, want) + 0.5
    for other, traits in TABLE.items():          # at the same points the own family: three knocks on a door stay on the door
        found = _points(traits, want) + 0.1 * (other.partition("/")[0] == name.partition("/")[0]) + 0.05 * len(traits.groups & own.groups)
        if other != name and traits.groups & own.groups and found > points and fits(other):
            best, points = other, found
    return best


# A click, a tap or a knock is over at once: this many seconds for each stroke are the most. "A small tap" was water that ran for six.
_SHORT, _MOST = frozenset("click tap knock pop beep piece".split()), 0.6


def longest(name: str) -> float:
    """How long this sound may be for its moment; 0 = nobody can say."""
    own = TABLE.get(name)
    return _MOST * own.strokes if own and own.strokes and own.groups & _SHORT else 0.0


def once(name: str, wish: str = "") -> str:
    """For whoever writes the code: a sound that holds two knocks is played once, or one hears four. Five knocks are in no recording."""
    own = TABLE.get(name)
    if own and own.strokes > 1:
        return f"all {own.strokes} strokes in one, play it once"
    often = wanted(wish).strokes if wish and own and own.strokes else 0
    return f"one stroke, play it {often} times, 0.3 seconds apart" if often > MOST_STROKES else ""


def _listed(words: list[str]) -> str:
    return " and ".join(_HEARD_AS.get(word, word) for word in words)


def differs(name: str, want: Wanted) -> str:
    """What is not as the words want it, in plain words; "" when nothing is, or when nobody can say."""
    own = TABLE.get(name)
    if own is None:
        return ""
    out, asked = [], _made(own, want)
    if asked and own.made and not own.made & set(asked):
        out.append(f"it is {_listed(sorted(own.made - {'air'})) or 'air'}, not {_listed(list(asked[:1]))}")
    if want.strokes and own.strokes and own.strokes != want.strokes and not (want.strokes > MOST_STROKES and own.strokes == 1):
        out.append(f"it sounds {_TIMES[own.strokes]}, not {_TIMES[want.strokes]}")
    if want.size == "heavy" and own.size == "small":
        out.append("it is a small sound, not a big one")
    if want.size == "small" and own.size == "heavy" and not want.where:
        out.append("it is a big sound, not a small one")
    return " and ".join(out)


def level(name: str, wish: str) -> float:
    """How loud, against the others: what is wished quiet or far away, and was recorded neither, is played softer."""
    own, text = TABLE.get(name), heard(wish)
    if re.search(_FAR, text) and not (own and own.where == "far"):
        return 0.45
    if re.search(_QUIET, text) and not (own and own.size == "small"):
        return 0.65
    return 1.0
