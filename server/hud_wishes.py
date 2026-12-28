"""What an owner wants to see on the screen, read out of whole sentences, English or German, without any AI.

``hud_plan`` reads short lines ("Health bottom left, ammo bottom right") word by word. A talk writes sentences: "Top middle: one
short line that says whose turn it is and what you can do now". Read word by word that became a number called "One short line".
Here every wish is first asked WHAT KIND of thing it is: a line of text, a number, a bar, a ring that fills, places for carried
things, the keys that work now, a short message, a sign in the world, an arrow at the edge, a list, a map, or something the host
shows by itself. Only what is certain becomes a part of the screen. Everything else is handed on as an open wish (kind "open"),
for the AI that designs the screen, and never gets a name that is a piece of a sentence.
"""

from __future__ import annotations

import re

import first_steps
import hud_german

COUNT = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
         "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "zwölf": 12}
_N = rf"(?:\d{{1,2}}|{'|'.join(COUNT)})"
_DE_WORDS = set("und oder der die das den dem des ein eine einen einem einer dein deine deinen deinem mein meine mit für über unter neben links rechts oben unten mitte "
                "wenn wie viele viel nur beim zum zur im am bis jede jeder jedes auf wer von noch ist sind".split())
_EN_WORDS = set("the a an of and or your my with for over under beside left right top bottom middle when how many much only at to in until each every on who is are that you it".split())

# What stands before a thing and is no part of its name.
_BEFORE = (r"(?:(?:the|a|an|your|my|our|their|its|his|her|only|just|also|small|little|thin|tiny|large|big|bright|soft|golden|current|own|second|first|"
           r"number of|amount of|"
           r"der|die|das|den|dem|des|ein|eine|einen|einem|einer|dein|deine|deinen|deinem|deiner|mein|meine|meinen|nur|auch|"
           r"klein\w*|kurz\w*|dünn\w*|groß\w*|hell\w*|golden\w*|aktuell\w*|eigen\w*|anzahl der|zahl der)\s+)*")
# Here a name is over: what follows only says more about the thing.
_AFTER = re.compile(r"\s*(?:[,;:(„“\"]|\b(?:that|which|who|whose|where|when|while|until|as|in|on|at|with|for|from|of|to|by|beside|below|above|under|right now|now|allowed|"
                    r"you|we|they|it|is|are|has|have|so far|left|remaining|out|and|or|"
                    r"der|die|das|den|dem|im|in|am|an|auf|mit|für|von|vom|zu|zum|zur|bei|beim|unter|über|neben|wenn|während|bis|wie|wer|was|und|oder|du|ist|sind|hat|noch|übrig)\b).*$", re.I | re.S)

# Which value of hud_plan a German word means.
GERMAN = (
    ("health", r"gesundheit|lebens(?:balken|energie|punkte|anzeige)"), ("shield", r"schild|rüstung|panzerung"), ("mana", r"mana|magie|zauberkraft"),
    ("stamina", r"ausdauer|kraft|puste"), ("hunger", r"hunger"), ("thirst", r"durst"), ("warmth", r"wärme|temperatur"), ("air", r"luft|sauerstoff|atem"),
    ("fuel", r"sprit|benzin|treibstoff"), ("light", r"batterie|taschenlampe"), ("noise", r"lärm|lautstärke"), ("boost", r"turbo|nitro"),
    ("experience", r"erfahrung(?:spunkte)?"), ("progress", r"fortschritt"),
    ("ammo", r"munition|kugeln|schüsse|patronen"), ("money", r"geld|münzen|gold|taler"), ("place", r"platz|rang|platzierung"), ("waves", r"wellen?"),
    ("score", r"punkte|punktestand|punktzahl"), ("lives", r"leben|versuche"), ("moves", r"züge"), ("level", r"level|stufe"), ("day", r"tag"),
    ("clock", r"uhrzeit"), ("night", r"nacht|nächte"), ("time", r"(?:rest)?zeit|stoppuhr|countdown"), ("height", r"höhe|tiefe"), ("speed", r"geschwindigkeit|tempo"),
    ("stars", r"sterne"), ("keys", r"schlüssel"), ("wind", r"wind"), ("compass", r"kompass"),
)
_GERMAN_BARS = frozenset(name for name, _words in GERMAN[:14])
# German nouns and the word the art has a picture for.
PICTURES = {
    "pfote": "paw", "messer": "knife", "apfel": "apple", "mond": "moon", "sonne": "sun", "herz": "heart", "stern": "star", "fisch": "fish", "münze": "coin", "chip": "coin",
    "schlüssel": "key", "ausrufezeichen": "exclamation", "fragezeichen": "question", "sprechblase": "speech", "krone": "crown", "schwert": "sword", "blume": "flower",
    "ei": "egg", "milch": "milk", "hund": "dog", "katze": "cat", "haus": "home", "lampe": "lamp", "taschenlampe": "flashlight", "pfeil": "arrow", "flagge": "flag",
    "fahne": "flag", "wolke": "cloud", "kaninchen": "rabbit", "hase": "rabbit", "uhr": "clock", "buch": "book", "bombe": "bomb", "brot": "bread", "vorrat": "food",
    "beute": "bag", "essen": "food", "kopf": "person", "karte": "card", "feuer": "fire", "wasser": "water", "holz": "wood", "stein": "stone",
    "laterne": "lantern", "halsband": "necklace", "glöckchen": "bell", "glocke": "bell", "äpfel": "apple", "vogel": "bird", "möwe": "bird", "kanone": "cannon", "truhe": "chest",
    "glow": "star", "bubble": "speech", "price": "coin", "chips": "coin", "bet": "hand", "einsatz": "hand", "flitzen": "dash", "rennen": "run", "springen": "jump",
}
# Words that say how a thing is drawn or where, not what it is: alone they are no name (hud_guard asks for the same).
SHAPES = set("""line lines bar bars ring rings circle circles sign signs picture pictures image icon icons dot dots button buttons box boxes plate row corner edge middle
centre center hint hints word words name names text texts label number numbers small short thin large big bright soft red green blue grey gray golden gold-coloured lit each every all those these them
this that it thing things one two three four five six seven eight nine ten example list lists note notes marks mark screen side
zeile linie balken leiste kreis kreise zeichen bild bilder punkt knopf knöpfe feld felder reihe ecke rand mitte hinweis hinweise wort name namen text beispiel klein kleine kleines kurz kurze
jeder jede jedes alle dies diese top bottom left right oben unten links rechts""".split())

_OF = r"(?:of|out of|/|von|aus)"
_EXAMPLE = re.compile(rf"[\"„“”'(]?\b(\d[\d.,]*) ?{_OF} ?(\d[\d.,]*)\b", re.I)
_SECONDS = re.compile(r"\bfor (?:about )?(?:\d+|a few|two|three|four|five) seconds?\b|\b(?:\d+|zwei|drei|vier|fünf|einige) sekunden (?:lang|sichtbar)\b|\bfür (?:\d+|\w+) sekunden\b", re.I)
_NEWS = re.compile(r"\b(?:short |brief |kurze )?(?:messages?|warnings?|alerts?|announcements?|meldung(?:en)?|warnung(?:en)?|nachricht(?:en)?)\b", re.I)
_FILLS = re.compile(r"\b(?:ring|circle|sign|symbol|kreis|ring|\w*zeichen|\w*symbol)\b", re.I)
_READY = re.compile(r"\bfills?\b|\bready\b|\buntil you can\b|\bfüllt\b|\bleuchtet\b|\bbereit\b|\bwieder\b", re.I)
_HOST = re.compile(r"\b(?:buttons?|knopf|knöpfe)\b", re.I)
_HOST_PAGES = re.compile(r"\b(?:menu|pause|rules|settings|options|help|menü|regeln|einstellungen|hilfe|pausenmenü)\b", re.I)
# What somebody says: "what Karl and the animals say", "Admiral Vega when she talks".
_SPEECH = re.compile(r"\b(?:what|was) (?:[^:;.]{2,60}? )?(?:says?|sagen|sagt|reden|redet|spricht|sprechen)\b|\b(?:when|while|wenn|solange) (?:she|he|they|somebody|someone|sie|er|jemand|[A-ZÄÖÜ]\w+) "
                     r"(?:talks?|speaks?|says something|spricht|sprechen|redet|etwas sagt)\b|\bsubtitles?\b|\buntertitel\b", re.I)
_TO_DO = re.compile(r"\bwas (?:gerade|jetzt|als nächstes)? ?(?:zu tun ist|du tun (?:sollst|musst))|\b(?:sentence|line|words?)\b.*\bwhat (?:to do|you (?:have to|must|should) do|comes next)\b", re.I)
_KEY_APPEARS = re.compile(r"\b(?:appears?|erscheint|steht|shows?|pops up)\b (?:(?:a|an|ein|the|das|small|kleines?|tiny) )*(?-i:[A-Z])(?:,| (?:when|if|wenn|sobald))", re.I)
_ENEMY_BAR = re.compile(r"\b((?:rival|enemy|other) (?:captain|ship|leader|king|queen|general|boss)|(?:the )?boss|gegner|endgegner|anführer)\b", re.I)
_STUFF = set("ore gas gold wood stone food iron crystal crystals oil metal scrap energy coal clay wheat fuel silver copper steel "
             "erz holz stein stahl eisen kohle öl energie nahrung kristalle silber kupfer lehm weizen".split())
_TROOPS = r"(?:ships?|units?|troops?|squads?|tanks?|soldiers?|fighters?|schiffe?|einheit(?:en)?|truppen?|panzer|soldaten)"
_MORE_OF_IT = re.compile(r"(?:one (?:goes|turns|fades|is|lights|disappears|vanishes|of them|for (?:each|every))|(?:a|each|every|the) (?:line|row|entry) (?:gets|is|turns|goes)|(?:eine?r?|jede) (?:zeile )?(?:geht|erlischt|verschwindet|für jede))\b", re.I)
_KEYS_NOW = re.compile(r"\bkeys? (?:that|which|you)\b.*\b(?:now|moment|need|works?|use)\b|\b(?:right|matching|fitting) key\b|\bhint [\"“„][^\"”“]+: |"
                       r"\bthe key and what (?:happens|it does)\b|\btasten?,? (?:die|mit)\b.*\b(?:jetzt|gerade|gelten|passen\w*|brauchst)\b|\bpassende\w* taste\b", re.I)
_KEY = r"(?:[A-Z]|[0-9]|Space|Enter|Tab|Shift|Ctrl|Esc|Leertaste)"
_SAYS_KEY = (re.compile(rf"[\"“„]({_KEY}): ([^\"”“]+)[\"”“]"), re.compile(rf"(?:for example|such as|like|zum Beispiel|z\. ?B\.),? \"?({_KEY}) (?:to|for|zum|für) ([^,.;\"]+)"),
             re.compile(rf"\bpress ({_KEY}) (?:to|for) ([^,.;]+)", re.I))
_WORLD_HEAD = re.compile(r"^\s*(?:above|over|on (?:each|every)|at (?:each|every)|on the (?:board|battlefield|ground|field|table|road|track|street)|in the world|"
                         r"über|auf (?:dem|der) (?:brett|spielfeld|boden|feld|tisch|straße|strecke)|an jede\w*|auf jede\w*|in der (?:spiel)?welt)\b", re.I)
_WORLD_THING = re.compile(r"\bon the ground\b|\bauf dem boden\b|\babove (?:the|a|an|each|every|your)\b(?! it\b)", re.I)
_SIGN = re.compile(r"\b(?:signs?|notes?|lamps?|marks?|labels?|glow|the word|schild|schilder|zettel|lampe|zeichen)\b", re.I)
_EDGE = re.compile(r"\bedges? of the (?:screen|picture)\b|\bscreen edge\b|\bbildrand\b|\brand des bild(?:es|schirms)\b", re.I)
_POINTS = re.compile(r"\barrows?\b|\bpoints?\b|\bdirection\b|\bsigns?\b|\bpfeile?\b|\bzeigt\b|\brichtung\b", re.I)
_MOUSE = re.compile(r"^\s*(?:at|around|beside) the (?:mouse|cursor|pointer)\b|^\s*(?:an|bei|um) der maus\b|\bmauszeiger\b", re.I)
_CONDITION = re.compile(r"\b(?:only|while|when|during|as long as|nur|beim?|während|wenn|solange)\b", re.I)
# In German "der" also says more about what stood before ("ein Mond, der zur Sonne wandert"): only with a noun after it something new begins.
_NEW_THING = (rf"(?:(?:the|a|an|your|my|one|{'|'.join(list(COUNT)[1:11])}|how|which|whose|what|only|wie|wer)\b|"
              rf"(?:der|die|das|ein|eine|einen|dein|deine|deinen|{'|'.join(list(COUNT)[11:])}) (?-i:(?:[a-zäöüß]+(?:e|en|er|es) )?[A-ZÄÖÜ]))")
_TURN = re.compile(r"\b(?:whose|your) (?:turn|move)\b|\bwer (?:gerade )?(?:dran|am zug|an der reihe)\b", re.I)
_LISTED_AFTER = re.compile(r"^(?:with (?:the )?(?:numbers?|keys?) \d ?(?:to|-|–) ?\d ?)?(?:for |für |: ?|, ?)?", re.I)
_KEYS_TO = re.compile(r",? (?:with|on|mit|auf) (?:the |den )?(?:keys?|numbers?|tasten|zahlen) (\d) ?(?:to|-|–|bis) ?(\d)\b", re.I)
_DONE_TO = r"(?:saved|lost|brought (?:back|home)|found|collected|delivered|finished|rescued|built|won|sold|caught|gerettet|gefunden|gesammelt|verloren)"
_COUNTED = {"bet", "stake", "pot", "chips", "price", "total", "tickets", "tricks", "einsatz", "topf", "stiche", "vorrat", "beute", "preis"}


def number(text: str) -> int:
    return int(text) if text.isdigit() else COUNT.get(text.lower(), 0)


def is_german(text: str) -> bool:
    """Whether this line is written in German: by the small words, or because it is one German value alone."""
    words = re.findall(r"[a-zäöüß]+", str(text).lower())
    ours, theirs = sum(word in _DE_WORDS for word in words), sum(word in _EN_WORDS for word in words)
    alone = " ".join(words)
    return ours > theirs or not ours + theirs and bool(words) and bool(value_of(alone, True)) and not value_of(alone, False)


def value_of(phrase: str, german: bool) -> str:
    """The value of hud_plan that a name means, by its last word: "wing strength" is a strength, "strength of the wind" is not asked here."""
    if german:
        return next((name for name, words in GERMAN if re.search(rf"(?:^|\s)(?:{words})$", phrase.strip(), re.I)), "")
    import hud_plan
    found = [(match.end() - match.start(), -order, name) for order, (name, row) in enumerate([*hud_plan._BARS.items(), *hud_plan._NUMBERS.items()])
             if (match := re.search(rf"\b(?:{row[0]})$", phrase.strip(), re.I))]
    return max(found)[2] if found else ""


def name_of(text: str, german: bool = False) -> str:
    """What the owner calls it, "" when it takes more than a plain name to say it: "the highest bet allowed right now" -> "Highest bet"."""
    text = re.sub(rf"^\s*{_BEFORE}", "", str(text).strip(), flags=re.I)
    if german:             # a noun, and whose it is: "Vorrat deines Bruders"
        found = re.match(r"([A-ZÄÖÜ][\wäöüß-]+(?: (?:des|der|deines|deiner) [A-ZÄÖÜ][\wäöüß-]+)?)", text)
        name = found[1] if found else ""
        return name if 0 < len(name) <= 24 and name.split()[0].lower() not in SHAPES else ""
    name = re.sub(r"[.!?]+$", "", _AFTER.sub("", text)).strip()
    words = name.split()
    if not 0 < len(words) < 4 or not all(re.fullmatch(r"[A-Za-z][A-Za-z'-]*", word) for word in words) or len(name) > 24 \
            or set(name.lower().split()) <= SHAPES or words[-1].lower() in SHAPES:
        return ""
    return name[:1].upper() + name[1:]


def _want(kind: str, place: str, words: str, **more) -> dict:
    return {"kind": kind, "place": place, "value": "", "words": words.strip(" .,"), "inside": "", **more}


def _nouns(text: str) -> list[str]:
    """Words to look a picture up by, the first that says something first; German ones as the art calls them."""
    out = []
    for word in re.findall(r"[A-Za-zÄÖÜäöüß]+", text):
        low = word.lower()
        if low in _DE_WORDS or low in _EN_WORDS or low in SHAPES:
            continue
        turned = PICTURES.get(low) or PICTURES.get(re.sub(r"(?:es|en|er|e|n|s)$", "", low)) or PICTURES.get(low[:-1]) \
            or next((picture for noun, picture in PICTURES.items() if len(noun) > 4 and low.startswith(noun) or len(noun) > 3 and word[:1].isupper() and low.startswith(noun)), "")
        if turned:
            out.append(turned)
        elif len(low) > 2:
            out.append(low)
    return list(dict.fromkeys(out))


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ\"„“])|;\s+", text) if part.strip()]


def _pieces(text: str) -> list[str]:
    """The separate things of one sentence: "your coins, and below them your place in the ranking" -> two."""
    text = re.sub(r"\([^)A-Z0-9][^)]*\)", " ", text)
    text = re.sub(r",? with (?=(?:the|your) [^,.]{3,40}? (?:beside|below|under|above|next to) (?:it|them)\b)", " \n ", text, flags=re.I)
    text = re.sub(r"(?:,\s*(?:and |und )?|\s(?:and|und) )(?:directly |direkt )?(?:(?:below|under|beneath|beside|next to|above) (?:it|them|that|this)|darunter|daneben|darüber)\b"
                  r"(?: (?:is|are|stands?|steht|stehen))?,?\s*(?=\w)", " \n ", text, flags=re.I)
    out = []
    for part in text.split("\n"):
        # A new thing begins with an article, "your", a number or a question word, or is of the same make as the one before ("people lost out of three").
        rows = re.split(rf"\s*,\s+(?:and\s+|und\s+|or\s+|oder\s+)?(?={_NEW_THING})|\s+(?:and|und)\s+(?={_NEW_THING})|,\s+(?=(?:with|mit) {_N} [a-zäöü])|,\s+(?:and\s+)?(?=[a-z]+s? {_DONE_TO}\b|people\b)",
                        part.strip(" ,.\n"), flags=re.I)
        for row in (row.strip(" ,.") for row in rows if row and re.search(r"\w{2}", row)):
            before = out[-1] if out else ""
            if before and (re.match(r"which (?!(?:one )?of\b)", row, re.I) or re.match(r"(?:how|which|whose|what|wie|wer)\b", row, re.I) and re.search(
                    r"\b(?:says?|shows?|tells?|with|each|sagt|zeigt|mit|jede\w*)\b", before, re.I) or re.fullmatch(r"(?:the|der|die|das|den) \w+", row, re.I)
                    and re.search(r"\b(?:for|between|für|zwischen) ", before, re.I)
                    or _MORE_OF_IT.match(row) or re.search(r"\b(?:map|karte|radar)\b", before, re.I) and re.search(r"\b(?:red|blue|green|yellow|white|rot|blau|grün|gelb|weiß|dots?|punkte)$", row, re.I)):
                out[-1] = f"{before}, {row}"          # it says more about the thing before it
            else:
                out.append(row)
    return out


def read(line: str) -> list[dict] | None:
    """What a sentence asks for, or None when it is a short line that hud_plan reads by itself."""
    text = " ".join(str(line).split())
    text = hud_german.turned(text) if is_german(text) else text
    if first_steps.asks_for_them(text) or re.search(r"\b(?:hints?|hinweise?|steps?|tips?|tipps?)\b.{0,40}\b(?:new players?|neuen? spieler|first steps?|ersten schritte?)\b", text, re.I):
        also = re.search(r"[,;.] (?:and|und) (.+)$", text)          # what the same line says beside them is still open
        return [] if first_steps.asks_for_them(text) or not also else [{**_want("open", "", also[1]), "line": line}]      # the host shows the first steps
    german = is_german(text)
    colon = re.match(r"([^:\"„“]{3,110}?):\s+(\S.*)$", text)
    head, rest = (colon[1], colon[2]) if colon else ("", text)
    of_the_world = bool(_WORLD_HEAD.search(head) or _EDGE.search(head) or _MOUSE.search(head))
    told = bool(colon) and bool(_SPEECH.search(rest) or _KEYS_NOW.search(rest) or _SECONDS.search(head) or re.search(r"\bfor example\b|^[\"“][^\"”]+[\"”]\.?$", rest)
                               or _NEWS.search(rest) and re.search(r"[\"“„]", rest))
    if not german and not of_the_world and not told and not (colon and re.search(rf"\b(?:the|a|an|your|my|you|{'|'.join(COUNT)})\b", rest, re.I)) and not (
            not colon and len(text.split()) > 13 and re.search(r"\b(?:that|which) \w+", text)):
        return None
    import hud_plan
    place, left = hud_plan._where(head) if colon else hud_plan._where(text)
    rest = rest if colon else left
    if place in ("left", "right"):
        place = "top-left" if place == "left" else "top-right"
    only = bool(_CONDITION.search(head)) and not _SECONDS.search(head)

    def done(wants: list[dict]) -> list[dict]:
        return [{**want, "line": line, **({"only": True} if only else {})} for want in wants]
    if not colon and _KEY_APPEARS.search(text) or colon and not place and (_KEYS_NOW.search(rest) or any(pattern.search(rest) for pattern in _SAYS_KEY)):
        return done([_want("prompt", "bottom", rest, keys=[(found[1], _capital(found[2])) for pattern in _SAYS_KEY for found in pattern.finditer(rest)][:2])])
    if not colon and _EDGE.search(text) and _POINTS.search(text):
        at = next((part for part in re.split(r",\s+(?:und |and )?", text) if _POINTS.search(part) and not _EDGE.search(part)), text)
        return done([_want("marks", "", text, edge=True, icons=_nouns(at))])
    if _SPEECH.search(rest):
        return [{**_want("dialog", "bottom", rest), "line": line}]
    if colon and place and (_TO_DO.search(rest) or _TO_DO.search(text)):
        said = re.search(r"(?:zum Beispiel|z\. ?B\.|for example|like)[:,]? [\"„“]?([^\"”“]{4,60}?)[\"”“]?[.!]?$", rest, re.I)
        return done([_want("number", place, rest, made={"id": "goal", "wide": True, "icons": ["quest", "flag"], "text": said[1]})] if said and len(said[1].split()) < 8 else [_want("open", place, rest)])
    if _EDGE.search(head):
        return done([_want("marks", "", rest, edge=True, icons=_nouns(re.split(r"\b(?:that|when|if|wenn|zeigt|for)\b", rest)[0]))] if _POINTS.search(rest) else [_want("open", "", rest)])
    if _MOUSE.search(head):
        return done([_want("reticle", "center", rest)])
    if _WORLD_HEAD.search(head) or colon and not place and _SIGN.search(re.split(r"\b(?:that|which|when|for|with)\b", rest)[0]) and re.match(r"\s*(?:in|at|im|am)\b", head, re.I):
        return done([_want("marks", "", text, edge=False, icons=_nouns(_sentences(rest)[0]))])
    if colon and not place:
        return done([_want("open", "", rest)])       # "At poker: ...": what belongs to one game or moment, and nobody said where
    first = _sentences(rest)[0]
    if re.fullmatch(r"[\"“„][^\"”“:]+[\"”“]\.?", first) or _SECONDS.search(f"{head} {first}") and not re.search(r"\bfills?\b|\bfüllt\b|\b(?:ring|bar|kreis|balken)\b", first, re.I) or _NEWS.search(first) and not _FILLS.search(first):
        return done(_message(place, head, first, german))
    out = _in_a_row(place, first, german)
    if out is None:
        # A later sentence only says more about the first, unless it puts something new beside it: "Direkt darunter der Vorrat deines Bruders".
        more = [part for part in _sentences(rest)[1:] if re.match(r"(?:directly |direkt )?(?:below|under|beside|next to|darunter|daneben) ?(?:it|them|that)?\b", part, re.I)]
        out = []
        for part in [first, *more]:
            out += [want for piece in _pieces(part) for want in _one(place, piece, german)]
    told = [found for found in _EXAMPLE.findall(rest)]       # "zum Beispiel 4 von 12 und 3 von 12" belongs to both
    counts = [want for want in out if (want.get("made") or {}).get("name") and "text" in want["made"]]
    if len(counts) == len(told) > 1:
        for want, (have, most) in zip(counts, told):
            want["made"]["text"] = f"{have} / {most}"
    if not head and not place:
        out = [want for want in out if want["kind"] != "open"] or out[:1]
    if only and (foe := _ENEMY_BAR.search(rest)):          # there only in the last fight, and it is his: that is the bar of a boss
        out = [{**_want("boss", place or "top", want["words"]), "title": _capital(foe[1])} if want["kind"] == "bar" else want for want in out]
    return done(out)


def _message(place: str, head: str, text: str, german: bool) -> list[dict]:
    """Something that stands there for a moment. What a person says is a talk."""
    if re.search(r"\blines? of (?:a|the|each) \w+|\bwhat (?:a|the) \w+ says\b|\b(?:satz|worte) (?:einer|der|des) \w+", text, re.I) and re.search(r"\bnames?n?\b|\bsays\b", text, re.I):
        return [_want("dialog", "bottom", text)]
    out = [_want("message", place or "top", f"{head}: {text}" if head else text, say=_said(f"{head} {text}", german))]
    for pattern in _SAYS_KEY:
        if found := pattern.search(text):
            return out + [_want("prompt", "bottom", found[0], keys=[(found[1], _capital(found[2]))])]
    return out


def _said(text: str, german: bool) -> str:
    """The words of the example, out of the wish itself; "" when they would be a piece of a sentence. "{who}" is somebody of this game."""
    if (found := re.search(r"[\"“„]([^\"”“:]{3,48})[\"”“]", text)) and 1 < len(found[1].split()) < 7:
        return _capital(found[1])
    if found := re.search(r"(?:^|\s)(?:\d, ?){2,9}([A-Za-z]\w*!?)\s*$", text.strip(" .")):       # "3, 2, 1, Go!"
        return found[1]
    if found := re.search(r"\bwho is the ([A-Z]\w+)", text):
        return f"{{who}} is the {found[1]}"
    if found := re.search(r"\bwer (?:der|die|das) ([A-ZÄÖÜ]\w+) ist", text):
        return f"{{who}} ist {found[1]}"
    if found := re.search(r"\b(\w+) (?:you )?won or lost\b|\b(\w+) (?:du )?gewonnen oder verloren\b", text, re.I):
        thing = next((word for word in (found[1], found[2]) if word and word.lower() not in _EN_WORDS | _DE_WORDS), "")
        thing = thing or next((word for word in re.findall(r"\b(?:chips|coins|points|punkte|münzen)\b", text, re.I)), "points")
        return f"40 {thing} gewonnen" if german else f"You won 40 {thing.lower()}"
    if re.search(r"\bnames? of the (?:chapter|level|place|town|map)\b|\bname des (?:kapitels|levels|orts|ortes)\b", text, re.I):
        return "{place}"
    if found := re.search(r"\b(?:when|as soon as) (?:a |an |the |your )?(\w+(?: \w+)?) (?:is|are) ((?:under|in|at|on) \w+|\w+(?:ed|ing|en|ost))\b", text, re.I):
        return _capital(f"{found[1]} {found[2]}")
    if _TURN.search(text):
        return "Your turn"
    return ""


def _capital(text: str) -> str:
    text = text.strip(" .\"“”„")
    text = re.sub(r"^(?:the|der|die|das|den) ", "", text)
    return text[:1].upper() + text[1:]


def _things(text: str) -> list[str]:
    """ "hoe, seeds, watering can and animal feed" -> four names, [] when one of them is no plain name."""
    rows = [re.sub(r"^(?:the|a|an|der|die|das)\s+", "", part.strip(" .\"“”„"), flags=re.I) for part in re.split(r"\s*,\s*(?:and\s+|und\s+)?|\s+(?:and|und|&)\s+", text.strip(" .")) if part.strip(" .")]
    return rows if len(rows) > 1 and all(1 <= len(row.split()) <= 3 and not set(row.lower().split()) & (_EN_WORDS | _DE_WORDS) for row in rows) else []


def _in_a_row(place: str, text: str, german: bool) -> list[dict] | None:
    """Several things of one kind that stand in one row, told in one sentence; None when it is something else."""
    keyed = re.findall(rf"([^,()]+?) \(({_KEY})\)", text)
    if keyed:                                        # "smoke (Q) and the called plane (E), each with a ring that fills up"
        slots = [{"name": name_of(re.sub(r"^.*\b(?:and|und)\s+", "", words), german), "key": key} for words, key in keyed]
        return [_want("abilities", place, text, slots=[slot for slot in slots if slot["name"]])] if any(slot["name"] for slot in slots) else [_want("open", place, text)]
    inside = re.search(rf"\(((?:{_KEY}):? [^,()]+(?:, {_KEY}:? [^,()]+)+)\)", text)
    if inside:                                       # "the two orders of the chosen ships (Q all fire, E repair)"
        rows = [re.match(rf"({_KEY}):? (.+)", part.strip()) for part in inside[1].split(",")]
        return [_want("abilities", place, text, slots=[{"name": _capital(row[2]), "key": row[1]} for row in rows if row])]
    sides = re.match(rf"\s*(?:two|2|zwei) (\w+?) ?(?:signs?|rings?|circles?|icons?|zeichen|ringe|kreise)\b.*\b(?:each|every|both|jede\w*|beide\w*) (?:side|seite)", text, re.I)
    if sides:
        names = ("Links", "Rechts") if german else ("Left", "Right")
        return [_want("abilities", place, text, slots=[{"name": name, "key": "", "icons": _nouns(sides[1])} for name in names])]
    taken = re.search(r"\b(?:figures?|pieces|figuren|steine)\b.*\b(?:taken|captured|lost|geschlagen\w*|verloren\w*)\b", text, re.I)
    if taken:
        yours = re.search(r"\bfrom you\b|\byou (?:have )?lost\b|\b(?:computer|other|gegner)\b", text, re.I)
        return [_want("hotbar", place, text, count=6, things=[], id="taken_from_you" if yours else "taken_by_you", people=True)]
    found = re.search(r"\b(?:things?|items|finds?|dinge|sachen|gegenstände)\b[^:]*(?:pictures?|icons?|bilder\w*|zeichen)?: (.+)$", text, re.I)
    if found and (listed := _things(found[1])):
        return [_want("hotbar", place, text, count=len(listed), things=listed, found=True)]
    keys = _KEYS_TO.search(text)
    many = re.match(rf"\s*{_BEFORE}({_N}) ((?:[a-zäöüß]+ )??[a-zäöüßA-ZÄÖÜ]+s?)\b(.*)$", text, re.I)
    if many and 2 <= number(many[1]) <= 6:
        listed = _things(_LISTED_AFTER.sub("", (_KEYS_TO.sub("", many[3]) if keys else many[3]).strip(), count=1))
        if len(listed) == number(many[1]):
            if place == "center":
                return [_want("open", place, text)]  # a choice in the middle of the picture is a page, no plate
            return [_want("abilities", place, text, slots=[{"name": _capital(name), "key": str(number_ + int(keys[1])) if keys else ""} for number_, name in enumerate(listed)], choice=True)]
    if keys and (listed := _things(text[:keys.start()])) and len(listed) == int(keys[2]) - int(keys[1]) + 1:
        return [_want("hotbar", place, text, count=len(listed), things=listed, chosen=True)]
    carried = r"\b(?:carry|carries|carrying|hold|aboard|on board|trägst|tragen|getragene?\w*|dabei hast|an bord)\b"
    if re.search(carried, text, re.I):
        slots = re.search(rf"\b({_N}) (?:places|slots|spaces|plätze|fächer|felder)\b", text, re.I)
        if slots:
            more = [want for piece in _pieces(text)[1:] for want in _one(place, piece, german) if want["kind"] != "open"]        # "with the ship's speed beside them"
            return [_want("hotbar", place, _pieces(text)[0], count=number(slots[1]), things=[]), *more]
        if re.match(rf"\s*{_BEFORE}(?:picture|image|sign|bild) (?:of|von) (?:the|what|dem|der)\b", text, re.I):
            return [_want("hotbar", place, text, count=1, things=[])]
        if re.match(r"\s*(?:what|everything|all) (?:you|he|she|i) \w+|\s*was (?:du|er|sie|ich)\b", text, re.I):
            listed = _things(re.split(r"\b(?:for|für)\b", text, maxsplit=1)[-1]) if re.search(r"\b(?:for|für)\b", text) else []
            return [_want("hotbar", place, text, count=len(listed) or 6, things=listed)]
    return None


def _one(place: str, text: str, german: bool) -> list[dict]:
    """The kind of one thing, or the wish handed on as it is."""
    text = re.sub(r"^\s*(?:directly |direkt )?(?:(?:below|under|beside|next to) (?:it|them|that)|darunter|daneben)\b,?\s*(?:(?:is|are|stands?|steht|stehen)\b)?\s*", "", text, flags=re.I)
    low, still = text.lower(), [_want("open", place, text)]
    if _HOST.search(text) and _HOST_PAGES.search(text) or re.fullmatch(r"(?:rules|menu|pause|regeln|menü)(?: (?:and|und) \w+)?", low):
        return []
    stuff = [part.lower() for part in _things(text) or [re.sub(rf"^{_BEFORE}", "", text, flags=re.I)]]
    if all(part in _STUFF for part in stuff):        # "ore, gas"
        return [_want("number", place, part, made={"id": part, "name": _capital(part), "icons": [part], "text": ("340", "120", "85", "60")[at % 4]}) for at, part in enumerate(stuff)]
    if re.match(rf"\s*(?:the |your |die |deine )?(?:chosen|selected|gewählten?|ausgewählten?) {_TROOPS}\b", text, re.I):
        return [_want("unit", place, text)]
    if found := re.match(r"\s*(.+?) (?:with|mit) (?:the |den )?(?:seconds|time|sekunden) (?:until|till|bis) (?:it|they|he|she|es|sie|er)\b", text, re.I):
        if deed := name_of(found[1], german):        # "the captain's order with the seconds until it can be used again"
            return [_want("abilities", place, text, slots=[{"name": deed, "key": ""}])]
    if found := re.match(r"\s*(?:a|an|the|your|eine?) (\w+) (?:that|which) (?:is|turns|goes|gets) (?:grey|gray|dark|lit|bright|red|green)\b", text, re.I):
        return [_want("abilities", place, text, slots=[{"name": "", "id": found[1], "key": "", "icons": _nouns(found[1]), "state": "ready"}])]
    if _WORLD_THING.search(text):
        return [_want("marks", "", text, edge=False, icons=[])]
    if re.match(rf"{_BEFORE}(?:arrow|pfeil)\b", text, re.I):
        return [_want("marks", "", text, edge=True, icons=["arrow"])]
    if _KEYS_NOW.search(text):
        keys = [(found[1], _capital(found[2])) for pattern in _SAYS_KEY for found in pattern.finditer(text)]
        return [_want("prompt", place, text, keys=keys)]
    if _TURN.search(text):
        return [_want("number", place, text, made={"id": "turn", "wide": True, "text": "Your turn"})]
    if not re.search(r"\bthat (?:gets|grows|shrinks)\b", low) and (line := _line(place, text, german)) is not None:
        return line
    if found := re.search(rf"\blist of (?:the |your )?(?:last|latest) (?:({_N}) )?(\w+)|\b(?:liste der|die) letzten (?:({_N}) )?(\w+)", text, re.I):
        return [_want("log", place, text, lines=max(2, min(6, number(found[1] or found[3] or "4"))))]
    if re.search(r"\blist\b.*\b(?:today|to do|tick(?:ed)?|jobs?|tasks?|quests?|errands?|done)\b|\bliste\b.*\b(?:heute|aufgaben|haken|abgehakt|erledigt)\b", low):
        return [_want("objectives", place, text)]
    if re.search(r"\b(?:list|table|total|liste|tabelle)\b", low):
        return still
    if (sun := re.search(r"\b(sun|moon|sonne|mond)\b", low)) and re.search(r"\b(?:moves?|wanders?|travels?|wandert|zieht|läuft)\b", low):
        words = ("Restzeit" if "restzeit" in low else "Zeit") if german else ("Day" if re.search(r"\bday\b", low) else "Time")
        return [_want("bar", place, text, made={"id": "daytime", "title": words, "icons": [PICTURES.get(sun[1], sun[1])], "part": .4})]
    if re.search(r"\b(?:rest)?zeit\b", low) if german else re.search(r"\btime (?:that is |you have )?(?:left|remaining)\b|\bremaining time\b|\bseconds (?:you have )?left\b", low):
        return [_want("number", place, "Restzeit" if german else "time left", value="time")]
    if _FILLS.search(re.split(r"\b(?:that|which|with|der|das|die|mit)\b", low)[0] or low) and _READY.search(low):
        return _ring(place, text, german)
    if re.search(r"\b(?:open|next|current|offene\w*|nächste\w*|aktuelle\w*) (?:quests?|goals?|jobs?|tasks?|missions?|orders?|aufträge?|auftrag|aufgaben?|ziele?)\b"
                 r"|\b(?:job|quest|mission|task) you are on\b|\bdein(?:e|en)? (?:auftrag|aufgabe|ziel)\b|\b(?:marked|captured) (?:spots|places|points|zones)\b", low):
        return [_want("objectives", place, text)] + ([_want("marks", "", text, edge=True, icons=["target"])] if re.search(r"\barrow\b|\bpfeil\b", low) else [])
    if re.match(rf"{_BEFORE}(?:round |mini ?-?)?(?:map|radar|karte|minikarte)\b", low):
        return [_want("minimap", place, text)]
    if re.match(rf"{_BEFORE}(?:bag|backpack|inventory|tasche|rucksack|beutel)\b", low):
        return [_want("hotbar", place, text, count=6, things=[])]
    if (pips := _pips(place, text, german)) is not None:
        return pips
    if (bar := _bar(place, text, german)) is not None:
        return bar
    return _number(place, text, german) or still


def _line(place: str, text: str, german: bool) -> list[dict] | None:
    """Words that change, without a name beside them: the name of the season, the word You, what the dog is doing."""
    literal = re.search(r"\bthe (?:name|word|words) [\"“]?([A-Z][\w']+(?: [A-Z]\w+)?)[\"”]?(?=[\s,.]|$)|\bd(?:er|as) (?:name|wort) [\"„“]?([A-ZÄÖÜ][\wäöüß]+)[\"“”]?", text)
    if literal:
        word = literal[1] or literal[2]
        colour = re.search(r"\b(?:in|auf) (red|green|gold|yellow|rot|grün|gelb)\b", text, re.I)
        tone = {"tone": {"red": "bad", "rot": "bad", "green": "good", "grün": "good"}.get(colour[1].lower(), "accent")} if colour else {}
        now_and_then = {"only": True} if re.search(r"\b(?:when|if|while|wenn|solange)\b", text, re.I) else {}
        return [_want("number", place, text, made={"id": word, "wide": True, "text": word, **tone}, **now_and_then)]
    if re.search(r"\bname of the season\b|\bname der jahreszeit\b", text, re.I) or re.fullmatch(r"\s*(?:the |die )?(?:season|jahreszeit)[\s.]*", text, re.I):
        return [_want("number", place, text, made={"id": "season", "wide": True, "text": "Frühling" if german else "Spring"})]
    if re.search(r"\bname of the (?:chapter|level|place|town|map)\b|\bname des (?:kapitels|levels|orts|ortes)\b", text, re.I):
        return [_want("number", place, text, made={"id": "place_name", "wide": True, "text": "{place}"})]
    whether = re.search(r"\b(?:picture|sign|icon) of (?:your|the|a) (\w+) (?:that|which) shows whether (?:it|he|she|they) (\w+ (?:you|the \w+|home|away)|\w+)\b", text, re.I)
    if whether:
        return [_want("number", place, text, made={"id": whether[1], "wide": True, "text": _capital(whether[2]), "icons": [whether[1].lower()]})]
    if re.match(rf"\s*{_BEFORE}(?:line|words?|names?|texts?|zeile|name|wort|satz)\b", text, re.I):
        return [_want("open", place, text)]          # what it says nobody can know from the words alone
    return None


def _ring(place: str, text: str, german: bool) -> list[dict]:
    """A sign that shows when something can be used again. Its name is the deed; the key comes from the keys of the game."""
    deed = ""
    if german:
        found = re.search(r"\b(?:wieder|erneut) ([a-zäöüß]{4,}) (?:kannst|kann|darfst|können)\b", text)
        deed = _capital(found[1]) if found else ""
    elif found := re.search(r"\b(?:until|when) (?:you|he|she|it) can (\w{3,})(?: again)?\b", text, re.I):
        deed = _capital(found[1])
    elif found := re.search(r"\b(?:sign|ring|circle|symbol) (?:for|of) (.+)", text, re.I):
        deed = name_of(found[1])
    if deed:
        drawn = re.search(r"\b(\w{3,}?)(?:zeichen|symbol)\b", text) if german else None              # "ein kleines Pfotenzeichen"
        return [_want("abilities", place, text, slots=[{"name": deed, "key": "", **({"icons": _nouns(drawn[1])} if drawn else {})}])]
    icons = _nouns(re.split(r"\b(?:until|bis)\b", text)[-1])
    return [_want("abilities", place, text, slots=[{"name": "", "id": "ring", "key": "", "icons": icons}])]


def in_parts(line: str) -> tuple[int, str] | None:
    """ "the strength of your ship as 10 small planks" -> (10, "planks"): a bar that counts in pieces."""
    found = re.search(rf"\b(?:as|als|in) ({_N}) (?:(?:small|little|big|round|red|golden|kleine\w*|große\w*|rote\w*|goldene\w*) )*([A-Za-zÄÖÜäöüß]{{4,}})\b(?! of\b)", line, re.I)
    return (number(found[1]), found[2]) if found and 2 <= number(found[1]) <= 20 and not re.match(r"(?:second|minute|metre|meter|sekunde|minute|percent|prozent|place|line|zeile)", found[2], re.I) else None


def _pips(place: str, text: str, german: bool) -> list[dict] | None:
    """Up to six small pictures of which some are lit: three paws, three lights for wins in a row."""
    found = re.match(rf"\s*(?:with |mit )?{_BEFORE}({_N}) ({_BEFORE})([A-Za-zÄÖÜäöüß]+)\b(.*)$", text, re.I)
    if not found or not 2 <= number(found[1]) <= 6 or not re.search(r"\b(?:light|turn|lit|show|for|fills?|disappear|vanish|each|für|füllt|verschwindet|jede|leuchte)", found[4] + " " + found[2], re.I) \
            and not (german and not found[4].strip(" .")):
        return None
    means = re.search(r"\b(?:that|which) (?:show|say|tell) (?:your |the |how many )?([\w ]+?)(?= at\b| in this\b| of this\b|[,.]|$)|\b(?:for|für) (?:your |the |die |deine )?(\w+)(?=[,.]|$)", found[4], re.I)
    name = _capital((means[1] or means[2]).strip()) if means else ""
    icons = [icon for icon in _nouns(found[3]) if icon not in ("light", "lights", "sign", "signs", "dot", "dots")]
    if not name and not icons or name and len(name.split()) > 4:
        return [_want("open", place, text)]
    return [_want("number", place, text, made={"id": name or found[3], "name": name, "noun": _capital(found[3]), "icons": icons, "pips": number(found[1])})]


def _bar(place: str, text: str, german: bool) -> list[dict] | None:
    low = text.lower()
    if not re.search(r"\b(?:bar|meter|gauge|balken|leiste|anzeige)\b|\bline that (?:gets|grows|shrinks|becomes)\b|\blinie, die\b", low):
        return None
    if doing := re.match(r"\s*what (?:the |your |my )?\w+ (?:is|are) (\w+ing)\b", text, re.I):        # "what the station is building now, with a bar"
        return [_want("bar", place, doing[1], made={"id": doing[1], "title": _capital(doing[1]), "icons": ["hammer", "factory"], "part": .7})]
    if re.search(r"\bhow much (?:\w+ ){1,3}can (?:still )?(?:take|hold|stand)\b", low):
        whose = re.search(r"\bhow much (?:your |the |my )?(\w+) can\b", low)
        return [_want("bar", place, f"{whose[1]} health" if whose else "health", value="health")]
    if many := re.match(r"\s*(?:your |the |my )?(?:number of |amount of )(\w+)\b", text, re.I):         # "your number of chips in large, with a thin bar below it"
        return [_want("bar", place, many[1], made={"id": many[1], "title": _capital(many[1]), "icons": _nouns(many[1]), "text": "{amount}", "part": .3})]
    phrase = name_of(re.sub(r"\b(?:as|with) an? (?:\w+ )?(?:bar|meter|gauge)\b.*", "", text), german)
    if not phrase and (found := re.search(r"\b(?:as|when|while) your ([\w ]+?) (?:goes|gets|sinks|falls|runs|drops|shrinks)\b|\bfor (?:your |the )?([\w ]+)$|\bof (?:your |the )([\w ]+)$", text, re.I)):
        phrase = name_of(found[1] or found[2] or found[3])
    if not phrase and (found := re.search(r"\bbar that fills (?:up )?(?:as|while|when) you (\w+)\b", low)):
        return [_want("bar", place, text, made={"id": found[1], "title": _capital(found[1]), "icons": [found[1]], "part": .5})]
    plain = re.sub(r"\s*\b(?:bar|meter|gauge|balken|leiste|anzeige)$", "", phrase, flags=re.I)
    if not plain or re.match(r"(?:bar|meter|gauge|line)\b", plain, re.I):
        return [_want("open", place, text)]
    value = value_of(plain, german)
    return [_want("bar", place, plain, value=value, title=_capital(plain))]


def _number(place: str, text: str, german: bool) -> list[dict]:
    """A number, only with a reason to believe that it is one."""
    import hud_kinds
    if text.lower().strip() in hud_kinds.SAMPLES:
        return [_want("number", place, text, made={"id": text, "name": _capital(text), "icons": [hud_kinds.ICONS.get(text.lower().strip(), ""), *_nouns(text)], "text": "{amount}"})]
    if (part := re.search(rf"\bhow many of (?:the |your )?({_N}) (\w+)\b", text, re.I)) and 2 <= number(part[1]) <= 6:       # "how many of the five suns are yours"
        return [_want("number", place, part[2], made={"id": part[2], "name": _capital(part[2]), "icons": _nouns(part[2]), "noun": _capital(part[2]), "pips": number(part[1])})]
    if again := re.search(r"\bhow (?:many times|often) (?:you|he|she|i) can (?:still )?([\w ]+?)(?=\s*[(,.]|$)|\bwie oft du (?:noch )?(?:(?:einen?|die|das|den) )?([\w ]+?) (?:kannst|darfst)\b", text, re.I):
        deed = _capital(re.sub(r"^(take|call|bring) (?:a|an|the|one|your) \w+ back$", r"\1 back", (again[1] or again[2]).strip(), flags=re.I))
        most = re.search(rf"\b({_N}) {_OF} ({_N})\b", text, re.I)
        if len(deed.split()) < 5 and len(deed) < 25:
            return [_want("number", place, deed, made={"id": deed, "name": deed, "icons": ["restart"] if re.search(r"back|zurück", deed) else _nouns(deed),
                                                      "text": f"{number(most[1])} / {number(most[2])}" if most else "3"})]
    if re.match(r"\s*(?:the )?time (?:of|for) (?:this|the) (?:lap|round)\b|\s*(?:die )?rundenzeit\b", text, re.I):
        return [_want("number", place, "lap time", made={"id": "lap_time", "name": "Diese Runde" if german else "This lap", "icons": ["clock"], "text": "0:41.8"})]
    if best := re.match(r"\s*(?:the |your |my |deine? |die )?((?:best|fastest|beste|schnellste) (?:lap|time|round|runde|zeit|rundenzeit))\b", text, re.I):
        return [_want("number", place, best[1], made={"id": "best_lap" if re.search("lap|runde", best[1], re.I) else "best_time", "name": _capital(best[1]), "icons": ["trophy"], "text": "0:39.5"})]
    which = re.search(rf"\bwhich (?:one )?of (?:the |your )?({_N}) (\w+?)s? (?:you are|it is|is)\b", text, re.I)
    if which:
        most = number(which[1])
        return [_want("number", place, which[2], made={"id": which[2], "name": _capital(which[2]), "text": f"{max(1, most * 2 // 5)} / {most}"})]
    example, out_of = _EXAMPLE.search(text), re.search(rf"\bout of (?:the )?({_N})\b", text, re.I)
    asked = re.match(r"\s*(?:how (?:many|much)|wie viele?) (.+)", text, re.I)
    counted = re.match(rf"\s*((?:\w+ )?\w+s? {_DONE_TO})\b", text, re.I)
    phrase = _capital(re.sub(rf"^{_BEFORE}", "", counted[1], flags=re.I)) if counted and not german and not re.match(r"\s*(?:the|your|a)\b", text, re.I) else name_of(asked[1] if asked else text, german)
    if asked and re.search(r"\b(?:left|remain\w*)\b", asked[1], re.I) and phrase and len(phrase.split()) < 3:
        phrase += " left"
    if not phrase:
        return []
    value = value_of(phrase, german)
    sample = f"{example[1]} / {example[2]}" if example else f"{max(1, number(out_of[1]) * 2 // 5)} / {number(out_of[1])}" if out_of else ""
    last = phrase.lower().split()[-1]
    icons = _nouns(re.sub(r".*\b(?:mit|with) (?:einem |einer |a |an )?", "", text)) if re.search(r"\b(?:mit|with) (?:einem|einer|a|an)\b", text) else []
    if value and not sample:
        return [_want("bar" if value in _bars() else "number", place, phrase, value=value, title=phrase)]
    if sample or asked or counted or last in _COUNTED or re.search(r"\bnumber of\b|\b(?:an)?zahl\b|\byou have left\b|\bdu noch hast\b", text, re.I):
        return [_want("number", place, phrase, made={"id": phrase, "name": phrase, "icons": [*icons, *_nouns(phrase)], "text": sample or "{amount}"})]
    return []


def _bars() -> set[str]:
    import hud_plan
    return set(hud_plan._BARS)


# ---------------------------------------------------------------------------
# From a wish to a part of hud.json. ``game`` is hud_plan._Game: its names, its keys and the pictures there are.
# ---------------------------------------------------------------------------

def _amount(name: str) -> str:
    import hud_kinds
    if name.lower().startswith(("highest", "best", "höchst")):
        return "500"
    return hud_kinds.SAMPLES.get(name.lower()) or next((text for word, text in hud_kinds.SAMPLES.items() if name.lower().endswith(f" {word}")), "12")


def _filled(text: str, game) -> str:
    """The words of an example with the names of this game in them."""
    place = next((row["name"] for row in game.maps if row.get("name")), "") or game.t["idea"]["name"]
    who = next((one["name"] for one in game.cast if one is not game.you), "") or (game.you or {"name": "Mia"})["name"]
    return text.replace("{place}", _short(place)).replace("{who}", _short(who).split()[0])


def _short(text: str) -> str:
    return " ".join(str(text).split()[:4])[:28].strip()


def figure(made: dict, game, ids) -> dict:
    """A number, a row of small pictures or a line of text that changes."""
    icon = game.known(*made.get("icons") or [])
    item = {"id": ids.new(made["id"]), **({"name": made["name"]} if made.get("name") else {}), **({"icon": icon} if icon else {})}
    if most := made.get("pips"):
        # Pictures nobody knows need the word for them: three stars alone would not say that they are cook's hats.
        return {**item, **({"name": item.get("name") or made["noun"]} if not icon else {}), "icon": icon or game.icon("star"), "sample": {"pips": max(1, most - 1), "pips_max": most, "tone": "accent"}}
    text = _filled(made["text"], game).replace("{amount}", _amount(made.get("name") or ""))
    return {**item, **({"wide": True} if made.get("wide") else {}), "sample": {"text": text, "tone": made.get("tone", "text")}}


def bar(made: dict, game, ids) -> dict:
    icon = game.known(*made.get("icons") or [])
    text = (made.get("text") or "").replace("{amount}", _amount(made["title"]))
    return {"id": ids.new(made["id"]), "title": made["title"], **({"icon": icon} if icon else {}), "tone": "accent",
            "sample": {"value": made.get("part", .7), **({"text": text} if text else {})}}


def _key_for(deed: str, game) -> str:
    """The key that does it: "Flitzen" -> what stands beside "flitzen" in the list of keys."""
    import hud_plan
    german = is_german(" ".join(does for _press, does in game.controls))
    stems = {re.sub(r"e?n$", "", word.lower())[:max(4, len(word) - 2)] if german else word.lower()[:max(4, len(word) - 2)] for word in deed.split() if len(word) > 3}
    for press, does in game.controls:
        words = [word.lower() for word in re.findall(r"[A-Za-zÄÖÜäöüß]+", does)]
        if stems and all(any(word.startswith(stem) for word in words) for stem in stems):
            keys = hud_plan._keys_of(press) or hud_plan._mouse(press)
            return keys[0] if len(keys) == 1 or keys and not press[:1].isdigit() else ""
    return ""


def slots(want: dict, game) -> list[dict]:
    """The slots a sentence names, each with its sign and its key."""
    import hud_plan
    out, choice = [], want.get("choice")
    shut = choice and re.search(r"\block|\bschloss|\bgesperrt", want.get("line") or "", re.I)
    for number_, slot in enumerate(want["slots"]):
        name = slot["name"]
        icon = game.known(*(slot.get("icons") or []), *_nouns(name), *hud_plan._icon_words(name)) if not name.isdigit() else ""
        key = slot.get("key") or (_key_for(name, game) if name and not choice else "")
        state = {"state": "locked" if shut and number_ == len(want["slots"]) - 1 else "ready" if number_ else "active"} if choice else \
            {"state": "waiting", "left": 3, "total": 8} if (number_ % 2 or not name) and "state" not in slot else {"state": "ready"}
        if not name and not icon:
            icon = game.icon("hourglass", "clock", "star")
        out.append({"id": hud_plan.slug(name or slot.get("id") or "slot"), **({"icon": icon} if icon else {}), **({"name": name} if name else {}),
                    **({"key": key} if key else {}), "sample": state})
    seen: set[str] = set()
    for slot in out:
        if slot.get("key") in seen:
            slot.pop("key")
        seen.add(slot.get("key", ""))
    return out


def places(want: dict, game) -> tuple[int, dict, list[str]]:
    """The places for things a player carries: how many there are is what the owner said."""
    import hud_plan
    most, things = max(1, min(10, want["count"])), want.get("things") or []
    if things:
        have = [{"icon": game.known(*_nouns(name), *hud_plan._icon_words(name)) or game.icon("bag", "crate"), "count": 0 if want.get("chosen") or want.get("found") else 3 + number_ * 2,
                 "name": _capital(name)} for number_, name in enumerate(things)]
    else:
        about = [(icon, count) for pattern, icon, count in hud_plan._ITEMS if game.says(pattern) and icon not in hud_plan._TOOLS and game.known(icon)]
        own = [icon for icon in (game.known(word) for word in _nouns(want["words"]) if word not in ("places", "place", "slots", "plätze", "felder")) if icon]
        found = [icon for one in game.cast if one.get("count", 1) > 1 and (icon := game.known(one["role"], *hud_plan._icon_words(one["name"])))] if want.get("people") else []      # the figures of this board
        found = found[:6] if len(found) > 1 else own if own and re.search(r"\b(?:aboard|on board|an bord)\b", want["words"], re.I) else []
        found = list(dict.fromkeys(found or [*(icon for icon, _count in about), *own])) or [game.icon("person" if want.get("people") else "bag", "crate")]
        have = [{"icon": icon, "count": 0} for icon in (found if want.get("people") else found * most)[:max(1, most - 1)]]
    return most, {"items": have, "selected": 0}, []


def taken(want: dict, game, ids, place: str) -> dict | None:
    """The figures that are off the board, counted by their names, when their pictures would not tell them apart: a hare, a fox and a bear have one
    paw between them. None: every figure has a picture of its own."""
    import hud_plan
    figures = sorted((one for one in game.cast if one.get("count", 1) > 1 and not re.search(r"\b(?:queens?|kings?|dame|könig\w*)\b", one["name"], re.I)), key=lambda one: -one["count"])[:4]
    look_up = hud_plan._art_icon()
    drawn = [look_up(game.theme, icon) if look_up and icon else None for icon in (game.known(one["role"], *hud_plan._icon_words(one["name"])) for one in figures)]
    if len(figures) < 2 or len(set(drawn)) == len(figures) and None not in drawn:
        return None
    out = {"id": ids.new(want["id"]), "type": "counters", "anchor": place, "items": []}
    for one in figures:
        name = _capital(re.sub(r"^(?:the|your|die|der|das|deine?) ", "", one["name"], flags=re.I))[:16]
        out["items"].append({"id": ids.new(f"{want['id']}_{name.lower()}"), "name": name, "sample": {"text": str(min(3, one["count"] // 4)), "tone": "text"}})
    return out


def news(want: dict, game) -> dict | None:
    """The line of the example for a short message, when the wish itself says what it is about."""
    text = _filled(want.get("say") or "", game)
    if not text:
        return None
    danger = re.search(r"\b(?:warn\w*|danger|attack|wrong|gefahr|achtung|falsch\w*)\b", f"{want['words']} {text}", re.I)
    return {"text": text, "tone": "warn" if danger else "good" if re.search(r"\bwon\b|\bgewonnen\b", text) else "text",
            **({"icon": game.icon("warning")} if danger else {})}


_USED = re.compile(r"\b(?:use|open|talk|take|pick up|help|enter|interact|speak|grab|benutz\w*|öffn\w*|red\w*|sprech\w*|nehm\w*|helf\w*|aufheb\w*)\b", re.I)


_GOES = re.compile(r"\b(?:walks?|moves?|runs?|jumps?|flies|fly|menu|pauses?|breaks?|rules|look|turn|camera|geh\w*|lauf\w*|spring\w*|pause|menü|regeln)\b", re.I)


def errands(want: dict, game, ids, place: str) -> dict | None:
    """ "Up to three open quests, each with what is wanted and how much of it you have": a list of things to bring, and not the goal of the game."""
    import hud_plan
    said = re.search(r"\b(?:open|up to \w+|three|two|current) (?:open )?(quests|errands|tasks|jobs|missions|requests)\b", want["words"], re.I) \
        or re.search(r"\b(?:offenen?|bis zu \w+|drei|zwei) (?:offenen? )?(Aufgaben|Aufträge|Quests|Bitten)\b", want["words"])
    things = [(icon, count) for pattern, icon, count in hud_plan._ITEMS if icon not in hud_plan._TOOLS | {"soup", "seeds", "key", "letter"} and game.says(pattern) and game.known(icon)]
    if not said or len(things) < 2:
        return None
    rows = [{"icon": icon, "name": hud_plan.sentence(icon.replace("_", " ")), "state": f"{have} / {need}", "tone": "good" if have == need else "accent", "value": round(have / need, 2)}
            for (icon, _count), (have, need) in zip(things, ((2, 5), (1, 3), (4, 4)))]
    return {"id": ids.new("goal"), "type": "objectives", "anchor": place, "title": hud_plan.sentence(said[1]), "width": 340, "sample": {"rows": rows}}


def _deed(does: str) -> str:
    """ "Takes another card in blackjack" -> "Take another card": what one can do now is said to the player."""
    import hud_plan
    if is_german(does) and (verb := re.match(r"(?:[A-ZÄÖÜ]\w+ )?(\w{3,}?e?)t\b", does)):        # "Benutzt das, was vor Emil ist" -> "Benutzen"
        root = verb[1].lower()
        return _capital({"nimm": "nehmen", "sprich": "sprechen", "hilf": "helfen", "gib": "geben", "wirf": "werfen", "trägt": "tragen"}.get(root) or root.rstrip("e") + "en")
    text = hud_plan.sentence(hud_plan.short(does, 3))
    found = re.match(r"([A-Z][a-z]+?)(?:(?<=ch|sh|ss)es|(?<![su])s)\b(.*)$", text)
    return found[1] + found[2] if found and not is_german(does) and not re.match(r"\w+s (?:is|are)\b", does) else text


def keys_now(want: dict, place: str, game, ids, out: list[dict]) -> None:
    """The keys that work at this moment: one widget for all of them, wherever the owner named it first."""
    import hud_plan
    keys = [(key, text) for key, text in want["keys"]]
    if not keys:
        keys = [(found[0], _deed(does)) for press, does in game.controls
                if (found := hud_plan._keys_of(press)) and len(found) == 1 and _USED.search(" ".join(does.split()[:4]))][:2]
    if not keys:                                 # else the first keys that do something of their own
        keys = [(found[0], _deed(does)) for press, does in game.controls
                if (found := hud_plan._keys_of(press)) and len(found) == 1 and not _GOES.search(" ".join(does.split()[:3]))][:2]
    keys = [(hud_plan._key(key) or key, _short(text)) for key, text in keys]
    old = next((widget for widget in out if widget["type"] == "prompt"), None)
    if old is not None:
        have = old["sample"]["keys"]
        have += [list(row) for row in keys if row[0] not in [key for key, _text in have]][:4 - len(have)]
    elif keys:
        out.append({"id": ids.new("keys_now", "keys_that_work"), "type": "prompt", "anchor": place, "sample": {"keys": [list(row) for row in keys]}})


def talk(game, ids, words: str = "") -> dict:
    """What a person says, with the name above it: there only while somebody speaks."""
    who = next((one["name"] for one in game.cast if re.search(rf"\b{re.escape(one['name'])}\b", words)), "")
    return {"id": ids.new("talk"), "type": "dialog", "anchor": "bottom", "hidden": True, "sample": {"who": _short(who) or _filled("{who}", game)}}


def last_ones(want: dict, game, ids, place: str) -> dict:
    """ "A list of the last six moves": the names of this game's own figures stand in the example."""
    german = is_german(want.get("line") or "")
    names = [_capital(re.sub(r"(?<=[a-z]{3})s$", "", _short(re.sub(r"^(?:the|der|die|das) ", "", one["name"], flags=re.I))) if not german else _short(one["name"]))
             for one in game.cast if one is not game.you][:2] or ["Queen" if not german else "Dame"]
    rows = [{"text": f"{name} {'zieht' if german else 'moved'}", "tone": "text" if at % 2 else "muted"} for at, name in enumerate(names * 2)]
    return {"id": ids.new("last_moves" if re.search(r"\bmoves?\b|zug|züge", want["words"], re.I) else "log"), "type": "log", "anchor": place, "lines": want["lines"],
            "sample": {"lines": rows[:want["lines"]]}}


# Pictures that say something over a head or at the edge; any other word of the wish is only a word.
_SIGNS = {"exclamation", "question", "speech", "heart", "flower", "bowl", "cloud", "flag", "lamp", "rabbit", "knife", "arrow", "star", "coin", "lock", "skull", "crown",
          "fire", "target", "key", "note", "letter", "food", "paw", "dog", "cat", "moon", "sun", "warning", "check", "hand", "bed", "book", "gift", "music"}


def signs(wants: list[dict], game) -> list[dict]:
    """The signs over people and things and the arrows at the edge, as they look: a picture and never a name."""
    out, spots = [], {True: [(.985, .42), (.015, .55)], False: [(.60, .40), (.36, .36), (.70, .55)]}
    for want in wants:
        icon = next((icon for word in want.get("icons") or [] if word in _SIGNS and (icon := game.known(word))), "") if "edge" in want else ""
        if icon and spots[want["edge"]] and icon not in [mark["icon"] for mark in out]:
            out.append({"at": list(spots[want["edge"]].pop(0)), "icon": icon, "tone": "warn" if want["edge"] else "accent"})
    return out
