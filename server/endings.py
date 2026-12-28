"""How a round and a whole game end: how long the moment lasts and what flies in it, who is glad, and what is said when the last level is done.

The host of the game shows it (bevy_templates/moment.rs.tmpl, ending.rs.tmpl, hud_moment.rs.tmpl, hud_ending.rs.tmpl). This file reads out of the
template what belongs to this game and nobody has to say again, for src/places.rs (bevy_world.py): the kind of game decides the length and the
sign, the template how it ends. When it says nothing, two or three plain sentences are made from the goal, the cast and the kind, without an AI.

``comes`` says when the ending comes by itself: "won" after the last level, or after the one round that is won in a game without levels; "said" when
only the game can know it (a whole evening of cards) and says ``flow.the_end("...")``; "never" in a game that goes on for ever.

``goes_on`` says whether one may play on after the win, in the same world: then the page of the result has a button for it (hud_plan.py).
"""

from __future__ import annotations

import re

import cast_languages
import cast_people
import game_kinds
import game_levels

MOST_LINES = 3
_LONGEST = 84                # one row on the screen
# Seconds from the last stroke to the page of the result: after a win, and after a loss.
_MOMENT = {"battle": (2.6, 1.6), "strategy": (2.6, 1.6), "roleplay": (2.6, 1.8), "survival": (2.4, 1.8), "platform": (2.0, 1.0), "race": (2.2, 1.2), "board": (2.2, 1.4),
           "cards": (1.2, 1.0), "casino": (1.2, 1.0), "puzzle": (1.9, 1.0), "story": (2.6, 1.6), "farm": (2.2, 1.2), "builder": (2.4, 1.4), "online_world": (2.6, 1.6)}
_SPARKS = frozenset({"battle", "strategy", "roleplay", "survival", "online_world"})
# In these one round is not the game, and in the first ones a game without levels is a place where one fights or drives again and again.
_AGAIN = frozenset({"battle", "strategy", "race"})
_ROUNDS = frozenset({"board", "cards", "puzzle"})
# Whoever sits there is a guest, and nobody has to be brought home.
_AT_A_TABLE = frozenset({"board", "cards", "casino", "puzzle"})
_GRAVE = re.compile(
    r"\b(?:horrors?|haunt\w*|ghosts?|nightmares?|dread|grief|griev\w*|mourn\w*|sad|sadness|tragic\w*|tragedy|melanchol\w*|funerals?|graves?|grave(?:yard)?|gloomy|bleak|grim|"
    r"creepy|spooky|terror|despair|plague|holocaust|genocide|grusel\w*|horror\w*|spuk\w*|geister\w*|alptr\w*|albtr\w*|traurig\w*|trauer\w*|tragisch\w*|tragödie|melanchol\w*|"
    r"beerdigung\w*|friedhof\w*|düster\w*|unheimlich\w*|verzweif\w*)\b", re.I)
_CHEERFUL = re.compile(r"\b(?:funny|cheerful|happy|colou?rful|cosy|cozy|comedy|silly|warm|bright|joyful|lustig\w*|fröhlich\w*|heiter\w*|bunt\w*|gemütlich\w*|komödie)\b", re.I)
_ENDLESS = re.compile(r"\b(?:no end|endless\w*|never ends?|(?:goes? on|plays?|continues?|runs?|lasts?) (?:\w+ )?for ?ever|no (?:goal|win(?:ning)?)|as long as (?:you|one) (?:like|want)s?|"
                      r"there is nothing to win|kein(?:en|e)? (?:ende|ziel)|endlos\w*|ohne ende|hört nie auf|(?:geht|läuft|dauert|spielt) (?:\w+ )?für immer|so ?lange (?:du|man) (?:magst|willst|will|mag))\b", re.I)
# "After a win you may play on for as long as you like": it is won all the same, and the round goes on where it stands.
_DOES = r"(?:play|farm|build|live|fish|sail|drive|fight|garden)"
_PLAYS_ON = re.compile(
    rf"\b{_DOES} on\b|\b(?:keep|keeps|keeping|continue|continues|go on|goes on|going on|carry on) (?:on )?(?:play|farm|build|liv|fish|sail|driv|fight|garden|go)ing\b|\bcontinue to {_DOES}\b|"
    r"\bweiter ?(?:spiel|bau|mach|leb|fahr|wirtschaft)\w*\b|\b(?:spiel|bau|leb|fahr|mach)\w* (?:\w+ ){0,5}weiter\b", re.I)

# -- sentences ------------------------------------------------------------------

_ALTERNATIVES = re.compile(r"\b(?:or|either|if|unless|otherwise|oder|entweder|falls|sonst)\b", re.I)
_SEVERAL = re.compile(rf"{_ALTERNATIVES.pattern}|\b(?:depending|depends|endings|(?:your|deine[rn]?) (?:choices?|decisions?|wahl|entscheidung\w*)|je nachdem|"
                      r"(?:if|when|wenn) (?:not|nicht)|(?:zwei|drei|vier|fünf|mehrere|verschiedene|beide|alle) enden)\b", re.I)
_ONE = re.compile(r"\b(?:one|a single|only|ein|eine[mns]?|einzige[ns]?) (?:[\w-]+,? ){0,2}(?:ending|end|ende|schluss)\b", re.I)
_ABOUT_THE_GAME = re.compile(r"\b(?:the player|players|the game|credits|screen|menu|level|cutscene|page|buttons?|ranking|spieler\w*|das spiel|abspann|bildschirm|menü|seite|knöpfe?|knopf|rangliste|"
                             r"high ?score|points|punkte)\b", re.I)
# Said about the ending, not in it.
_ABOUT_THE_ENDING = re.compile(r"\bendings?\b|\b(?:the|das) (?:end|ende|finale)\b|\b(?:it|es) (?:comes|begins|starts|is shown|beginnt|kommt)\b|^\W*(?:when|once|as soon as|until|wenn|sobald|bis)\b|\b(?:must|should|muss|soll)\b", re.I)
_LEANS_ON = re.compile(r"^\W*(?:that|this|those|these|it|they|he|she|then|there|both|das|dies\w*|es|er|sie|dann|dort|beide)\b", re.I)
_ONE_MAY = re.compile(r"\b(?:you|one|du|man) (?:can|may|could)\b|\b(?:kannst|darfst) du\b|\b(?:du|man) (?:kannst|kann|darfst|darf)\b", re.I)
_WHEN = re.compile(r"^(?:you win|the player wins|won|you have won|it is won|du gewinnst|du hast gewonnen|gewonnen ist)\b,? *(?:when|if|once|as soon as|wenn|sobald)\b *", re.I)
_VERB = re.compile(r"\b(?:is|are|has|have|ist|sind|hat|haben)\b", re.I)
_STILL_ASKS = re.compile(r"\b(?:when|if|once|until|unless|must|should|wenn|sobald|bis|muss|musst|soll|sollst)\b", re.I)
_AND_ON = re.compile(r",? *\b(?:and|but|und|aber) (?:you|one|du|man) (?:can|may|kannst|kann|darfst) .*$|,? *\b(?:and then|after that|danach)\b.*$", re.I)


def _sentences(text: object) -> list[str]:
    return [" ".join(part.split()) for part in re.split(r"(?<=[.!?])\s+|(?<=[.!?][\"”“»])\s+|\n+", str(text or "")) if part.strip()]


def _whole(sentence: str) -> str:
    sentence = sentence.strip(" ,;:-")
    return sentence[:1].upper() + sentence[1:] + ("" if sentence[-1:] in ".!?" else ".") if sentence else ""


def _rows(sentence: str) -> list[str]:
    """A long sentence stands in two rows, broken where one takes a breath; [] when it is too long for that."""
    sentence = _whole(sentence)
    if len(sentence) <= _LONGEST:
        return [sentence]
    places = [found.end() for found in re.finditer(r"[,;:]\s", sentence)] or [found.start() + 1 for found in re.finditer(r"\s(?:and|und|that|while|während)\s", sentence)]
    fits = [place for place in places if place - 1 <= _LONGEST and len(sentence) - place <= _LONGEST]
    middle = min(fits, key=lambda place: abs(place - len(sentence) / 2), default=0)
    return [sentence[:middle].rstrip(), sentence[middle:]] if middle else []


def _told(text: str) -> tuple[list[str], bool]:
    """What the template says about the end, as far as it can be read out to somebody who has just reached it; and whether there are several ends,
    of which only the game knows which one it was. When it tells a whole scene, the last picture of it counts."""
    ones = len(_ONE.findall(text))
    single = ones == 1 and not re.search(r"\bendings\b", text, re.I)
    if ones > 1 or not single and _SEVERAL.search(text):
        return [], True
    sentences = _sentences(text)
    good = [_rows(sentence) if not any(about.search(sentence) for about in (_ABOUT_THE_GAME, _ABOUT_THE_ENDING, _ALTERNATIVES))
            and not (_PLAYS_ON.search(sentence) and _ONE_MAY.search(sentence)) else [] for sentence in sentences]
    out: list[str] = []
    number = len(sentences) - 1
    while number >= 0:
        # "That butterfly was you" says nothing without the sentence before it.
        first = number - 1 if number and _LEANS_ON.search(sentences[number]) else number
        rows = [row for one in good[first:number + 1] for row in one]
        if all(good[first:number + 1]) and not _LEANS_ON.search(sentences[first]) and len(rows) + len(out) <= MOST_LINES:
            out, number = rows + out, first
        number -= 1
    return out, False


def goes_on(template: dict | None) -> bool:
    """Whether one may play on after the win, in the same round: they said so of the win, of the ending or of the page that comes then. With levels
    the next one comes instead."""
    template = template or {}
    if comes(template) == "never" or game_levels.of(template):
        return False
    closing = [line for line in (template.get("screen") or {}).get("menus") or []
               if re.match(r"\W*(?:\w+ ){0,2}(?:closing|winning|victory|win|won|end|result|last|final|after|wedding|schluss\w*|ende|sieg\w*|nach|ergebnis\w*)\b", str(line), re.I)]
    said = [(template.get("play") or {}).get("win"), game_kinds.part(template).get("ending"), *closing]
    return any(_PLAYS_ON.search(str(text)) for text in said if text)


def _without_playing_on(text: str) -> str:
    """The sentences and halves of sentences that say how it goes on after the win are no reason for a game without end."""
    halves = re.split(r"(?<=[.!?;,])\s+", text)
    return " ".join(half for half in halves if not _PLAYS_ON.search(half) or re.search(r"\bno(?:thing)?\b|\bnichts\b|\bkein\w*", half, re.I))


def _goal(win: str, german: bool) -> str:
    """"You win when the barn is full, and you can play on." -> "The barn is full." """
    rows = _sentences(win)
    if len(rows) != 1:
        return ""
    text = rows[0].rstrip(".! ")
    said = _WHEN.sub("", _AND_ON.sub("", text))
    turned = said != _AND_ON.sub("", text)
    if german and turned:
        return ""                       # "wenn die Scheune voll ist": the words stand in another order there
    if not _VERB.search(said) and not (turned and re.match(r"(?:the|all|every|your)\b", said, re.I)):
        return ""
    if _STILL_ASKS.search(said) or _SEVERAL.search(said) or _ABOUT_THE_GAME.search(said) or _ENDLESS.search(said) or len(said) > _LONGEST:
        return ""
    return _whole(said)


_MANY = {"puzzle": ("All {} puzzles are solved.", "Alle {} Rätsel sind gelöst."), "race": ("All {} races are driven.", "Alle {} Rennen sind gefahren."),
         "battle": ("All {} battles are won.", "Alle {} Schlachten sind gewonnen."), "strategy": ("All {} battles are won.", "Alle {} Schlachten sind gewonnen."),
         "story": ("All {} chapters are told.", "Alle {} Kapitel sind erzählt.")}
_ANY = ("All {} levels are behind you.", "Alle {} Level liegen hinter dir.")
_LAST = {
    "battle": ("The guns are silent, and it is quiet again.", "Die Waffen schweigen, und es ist wieder still."),
    "strategy": ("The land has time to breathe now.", "Das Land kann wieder aufatmen."),
    "roleplay": ("The road home is long, and nobody is in a hurry.", "Der Weg nach Hause ist lang, und niemand hat es eilig."),
    "survival": ("The morning comes, and you are still here.", "Der Morgen kommt, und du bist noch da."),
    "platform": ("There is nothing left to jump over, for today.", "Heute gibt es nichts mehr, worüber man springen könnte."),
    "race": ("The last lap is over, and the track is quiet.", "Die letzte Runde ist vorbei, und die Strecke ist still."),
    "board": ("The pieces go back into the box.", "Die Figuren kommen zurück in die Schachtel."),
    "cards": ("The cards go back into the box.", "Die Karten kommen zurück in die Schachtel."),
    "casino": ("The lights go out, and the table is empty.", "Die Lichter gehen aus, und der Tisch ist leer."),
    "puzzle": ("There is nothing left to solve here.", "Hier gibt es nichts mehr zu lösen."),
    "story": ("Here the story ends.", "Hier endet die Geschichte."),
    "farm": ("The fields rest until spring.", "Die Felder ruhen bis zum Frühling."),
    "builder": ("What you have built stays.", "Was du gebaut hast, bleibt."),
    "online_world": ("The world goes on, and you have a place in it.", "Die Welt dreht sich weiter, und du hast deinen Platz darin."),
}
_HOME = ("Home again: {}.", "Wieder zu Hause: {}.")
_THE = re.compile(r"^(?:the|a|an|your|der|die|das|ein|eine|dein|deine)\b", re.I)
_ONESELF = re.compile(r"^(?:you|your|yourself|the player|player|du|dein\w*|der spieler|spieler\w*)\b", re.I)


def _listed(names: list[str], german: bool) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {'und' if german else 'and'} {names[-1]}"


def _home(names: list[str], german: bool) -> str:
    """Nobody is forgotten: who has no room is one of the others."""
    form, others = _HOME[german], "die anderen" if german else "the others"
    rows = [names] + [[*names[:most], others] for most in range(len(names) - 1, 0, -1)] if names else []
    return next((line for line in (form.format(_listed(row, german)) for row in rows) if len(line) <= _LONGEST), "")


# -- who is there ----------------------------------------------------------------

_YOURS = re.compile(r"\b(?:you|your|yours|player'?s?|own|all(?:y|ies|ied)|friend\w*|comrades?|crew|squad|companions?|du|dein\w*|eigene\w*|verbündet\w*|freund\w*|kamerad\w*|gefährt\w*|mannschaft)\b", re.I)


def _people(template: dict, walks: set[str] | None) -> list[dict]:
    """Everybody of the cast who walks and is on the side of the player. ``walks``: the roles whose models walk, as the import knows them;
    without it only the words of the template say who is somebody."""
    items = [item for item in (template.get("cast") or {}).get("items") or [] if isinstance(item, dict) and item.get("role")]
    english = (cast_languages.in_english(template).get("cast") or {}).get("items") or []
    hunters, foes = set(cast_people.hunters(english)), game_kinds.has_foes(game_kinds.of(template))
    by_role = {str(item.get("role")): item for item in english if isinstance(item, dict)}
    out = []
    for item in items:
        role = str(item["role"])
        about = " ".join(str(by_role.get(role, item).get(key) or "") for key in ("role", "name", "about")).replace("-", " ")
        alive = cast_people.is_somebody(by_role.get(role, item)) if walks is None else role in walks
        if alive and role not in hunters and (not foes or _YOURS.search(about)):
            out.append(item)
    return out


# -- the whole ------------------------------------------------------------------

def _mood(template: dict) -> str:
    idea, look = template.get("idea") or {}, template.get("look") or {}
    said = [idea.get(key) for key in ("name", "one_line", "pitch", "mood")] + [look.get(key) for key in ("mood", "style")] + [game_kinds.part(template).get(key) for key in ("story", "ending")]
    return " ".join(str(text) for text in said if isinstance(text, str))


def in_german(template: dict) -> bool:
    idea, play = template.get("idea") or {}, template.get("play") or {}
    said = " ".join(str(text) for text in (idea.get("one_line"), idea.get("pitch"), play.get("win"), play.get("lose"), *(play.get("loop") or [])) if text)
    return cast_languages.language_of(said) == "de"


def endless(template: dict | None) -> bool:
    """A game nobody can win: it says so itself. One round after the other is something else."""
    template = template or {}
    win, told = str((template.get("play") or {}).get("win") or ""), str(game_kinds.part(template).get("ending") or "").strip()
    return bool(_ENDLESS.search(_without_playing_on(told)) or not told and _ENDLESS.search(_without_playing_on(win)))


def comes(template: dict | None) -> str:
    template = template or {}
    kind, part = game_kinds.of(template), game_kinds.part(template)
    win, told = str((template.get("play") or {}).get("win") or ""), str(part.get("ending") or "").strip()
    if endless(template):
        return "never"
    if game_levels.of(template):
        return "won"
    if kind["id"] in _ROUNDS:
        return "said" if told else "never"
    if told:
        return "won"
    # A plan from before, of which nobody knows the kind, promises nothing.
    known = bool(game_kinds.told(template))
    return "won" if known and ("ending" in kind["must"] or win.strip() and kind["id"] not in _AGAIN) else "never"


def _names(template: dict, people: list[dict]) -> list[str]:
    """Whoever has come home is somebody: "Martha", and where nobody fights the cow as well, but not "Infantry squad"."""
    english = {str(item.get("role")): item for item in (cast_languages.in_english(template).get("cast") or {}).get("items") or [] if isinstance(item, dict)}
    fights, rows = game_kinds.has_foes(game_kinds.of(template)), []
    if game_kinds.of(template)["id"] in _AT_A_TABLE:
        return []
    for item in people:
        name = " ".join(str(item.get("name") or item["role"]).split())
        if _ONESELF.search(name):
            continue
        if cast_people.is_somebody(english.get(str(item["role"]), item)) or not fights and not _THE.search(name):
            both = re.split(r",\s*|\s+(?:and|und)\s+", name)                 # "Rosa, Finn and Mara" are three
            rows += both if len(both) > 1 and all(part[:1].isupper() and not _THE.search(part) for part in both) else [name]
    return list(dict.fromkeys(rows))


def of(template: dict | None, walks: set[str] | None = None) -> dict:
    """{"sign": "confetti" | "sparks" | "quiet", "won": 2.6, "lost": 1.6, "friends": [roles], "comes": "won" | "said" | "never", "several": bool,
    "lines": [the sentences]}. ``walks``: see _people."""
    template = template or {}
    kind, german = game_kinds.of(template)["id"], in_german(template)
    won, lost = _MOMENT.get(kind, (2.2, 1.4))
    mood, people = _mood(template), _people(template, walks)
    grave = bool(_GRAVE.search(mood)) or kind == "story" and not _CHEERFUL.search(mood)
    when, (lines, several) = comes(template), _told(str(game_kinds.part(template).get("ending") or "").strip())
    if not lines and when != "never":
        levels, tongue = game_levels.of(template), 1 if german else 0
        count = _MANY.get(kind, _ANY)[tongue].format(len(levels)).replace("All 2 ", "Both ").replace("Alle 2 ", "Beide ") if levels else ""
        goal = "" if several else _goal(str((template.get("play") or {}).get("win") or ""), german)
        names = _names(template, people)
        home = _home(names, german) if not grave else ""
        closing = _LAST.get(kind, _LAST["builder"])[tongue]
        # The goal of one level is not that of the whole game: with levels their number says more.
        first = count or goal
        lines = [line for line in (first, home, closing) if line][:MOST_LINES]
    return {"sign": "quiet" if grave else "sparks" if kind in _SPARKS else "confetti", "won": won, "lost": lost,
            "friends": [str(item["role"]) for item in people], "comes": when, "several": several, "lines": lines if when != "never" else []}


def told_by_the_owner(template: dict | None) -> list[str]:
    """The sentences of the ending that are theirs, [] when all of them come from DEX."""
    return _told(str(game_kinds.part(template or {}).get("ending") or "").strip())[0] if comes(template) != "never" else []


def said_by_the_game(template: dict | None) -> bool:
    """Whether only the game itself knows when the whole of it is over."""
    return comes(template) == "said"
