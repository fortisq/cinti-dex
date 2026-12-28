"""What a line of the cast asks for: how old, man or woman, which hair and clothes, what shape, and who of several.

"cheerful boy with short brown hair and a green jumper" becomes Person(age="child", woman=False, hair="brown",
marks={"short"}, wears=(("jumper", "green"),)). `cast_seen` says the same about the people on the shelf, and
`cast_who` compares the two. `each_of` cuts a line that names several ("Rosa is ..., Finn is ...") into one line each.
Only words are read here: no database, no files.
"""

from __future__ import annotations

import re
from typing import Iterable, NamedTuple

from cast_words import phrase


class Person(NamedTuple):
    age: str = ""                               # child, young, grown, old; "" = nobody says
    woman: bool | None = None
    hair: str = ""                              # brown, black, blonde, red, grey, white, bald, or another colour
    marks: frozenset = frozenset()              # beard, moustache, glasses, bun, braid, ponytail, long, short, curly
    head: str = ""                              # what is worn on it: straw hat, cap, helmet, crown, hood ...
    wears: tuple = ()                           # ((garment, colour), ...), the most important first
    calling: tuple = ()                         # civilian, farmer, medic ... as the first word of a noun of the finder
    time: str = ""                              # modern, 1940s, medieval, western ...


AGES = ("child", "young", "grown", "old")

_COLOURS = {
    "red": "red crimson scarlet maroon burgundy", "orange": "orange amber", "yellow": "yellow golden gold mustard",
    "green": "green olive emerald khaki", "blue": "blue navy azure turquoise teal denim", "purple": "purple violet lilac",
    "pink": "pink rose", "brown": "brown tan beige chestnut sandy camel", "black": "black dark", "white": "white cream ivory pale",
    "grey": "grey gray silver"}
COLOUR = {word: colour for colour, words in _COLOURS.items() for word in words.split()}
_ANY_COLOUR = "|".join(sorted(COLOUR, key=len, reverse=True))
_HAIR = {**{word: colour for colour, words in {
    "brown": "brown brunette chestnut auburn", "black": "black dark", "blonde": "blonde blond golden fair yellow", "red": "red ginger copper orange",
    "grey": "grey gray silver", "white": "white"}.items() for word in words.split()},
    "pink": "pink", "blue": "blue", "green": "green", "purple": "purple"}
_ANY_HAIR = "|".join(sorted(_HAIR, key=len, reverse=True))

# Garments that are nearly the same count as each other: the first word is the name of the family.
_FAMILIES = """
jumper: jumper, sweater, pullover, sweatshirt, hoodie, knitwear, turtleneck
cardigan: cardigan
shirt: shirt, t-shirt, tshirt, tee, blouse, polo, top, tank top, tunic
jacket: jacket, coat, blazer, parka, raincoat, overcoat, anorak, trench coat, windbreaker
vest: waistcoat, vest, gilet, bodywarmer
suit: suit, tuxedo, business suit, dinner jacket
dress: dress, gown, evening dress, frock
robe: robe, habit, cassock, long robe, kimono, toga
bathrobe: bathrobe, dressing gown, pyjamas, pajamas, nightgown
uniform: uniform, fatigues, scrubs, medic clothes, medical clothes
armour: armour, armor, chainmail, chain mail, plate mail
overalls: overalls, dungarees, coveralls, boiler suit, work clothes, workwear
apron: apron
trousers: trousers, pants, jeans, slacks, breeches, chinos, leggings
skirt: skirt, kilt
shorts: shorts, swim shorts, swimsuit, bikini
cloak: cloak, cape, poncho, shawl
scarf: scarf, neckerchief, bandana
tie: tie, bow tie, bowtie
boots: boots, shoes, trainers, sneakers, slippers
clothes: clothes, clothing, everyday clothes, casual clothes, outfit
"""
GARMENT = {name.strip(): line.split(":")[0].strip() for line in _FAMILIES.strip().splitlines() for name in line.split(":")[1].split(",")}
_GARMENTS = re.compile(r"\b(" + "|".join(sorted((re.escape(name) + ("(?:es|s)?" if not name.endswith("s") or name.endswith("ss") else "") for name in GARMENT),
                                                key=len, reverse=True)) + r")\b", re.I)
_LIKE = {frozenset(pair.split()): how for how, pairs in {
    0.8: ("jumper cardigan", "jacket cardigan", "robe dress", "suit jacket", "cloak robe"),
    0.6: ("jumper shirt", "vest cardigan", "jacket jumper", "robe bathrobe", "suit uniform", "vest jacket", "dress skirt", "overalls uniform", "jacket cloak"),
    0.35: ("shirt vest", "cardigan shirt", "jacket shirt", "suit vest", "trousers shorts", "overalls trousers", "suit shirt", "apron overalls", "robe cloak", "armour uniform"),
}.items() for pair in pairs}
UPPER = ("jumper", "cardigan", "shirt", "jacket", "vest", "suit", "dress", "robe", "bathrobe", "uniform", "overalls", "cloak")
LOWER = ("trousers", "skirt", "shorts")
PAINTED = {*UPPER, *LOWER, "apron", "clothes"}       # what cast_dye can give another colour

_HEAD = re.compile(r"\b((?:(?:straw|sun|top|cowboy|flat|baseball|woolly|wool|knit(?:ted)?|hard|round|chef'?s?|cook'?s?|police|peaked|winter|bell|jester|pointed|wizard'?s?|bobble|fur|bowler|"
                   r"party|pirate|sailor'?s?|construction|safety|steel|horned|feathered|black|brown|white|red|green|blue|yellow|grey|dark|golden|gold|simple|big|small|large|soft) )*"
                   r"(?:hats?|caps?|beanies?|helmets?|crowns?|tiaras?|hoods?|berets?|turbans?|headscar(?:f|ves)|veils?|bonnets?|hoodie up))\b", re.I)
_MARKS = {
    "beard": r"(?<!no )(?<!without a )(?:beard(?:ed)?|stubble)", "moustache": r"m(?:o)?ustache", "glasses": r"(?:glasses|spectacles|goggles)", "bun": r"(?:hair )?(?:in a |knot|)\bbun",
    "braid": r"(?:braid(?:s|ed)?|plaits?|pigtails?)", "ponytail": r"ponytail", "curly": r"(?:curly|curls|afro)", "long": r"long (?:\w+ ){0,2}hair", "short": r"short (?:\w+ ){0,2}hair",
    "eyepatch": r"eye ?-?patch", "wrinkles": r"wrinkle[sd]?", "mask": r"(?:face ?mask|masked)", "fat": r"(?:fat|chubby|stout|plump|round-bellied|heavy-set|overweight)", "strong": r"(?:muscular|muscled|burly|brawny)"}
_MARK = {name: re.compile(rf"\b{pattern}\b", re.I) for name, pattern in _MARKS.items()}

_CHILD = re.compile(r"\b(?:boys?|girls?|child(?:ren)?|kids?|toddlers?|school ?(?:boys?|girls?|child(?:ren)?|kids?)|bab(?:y|ies)|pupils?|son|daughter)\b", re.I)
_GROWN_ANYWAY = re.compile(r"\b(?:cow|flower|delivery|paper|play|bell|stable|cabin|dancing|working|call|show) ?(?:boys?|girls?)\b|\bboy ?friend|\bgirl ?friend|\b(?:kid|baby) (?:brother|sister)\b", re.I)
_OLD_WORD = r"(?:old(?:er)?|elderly|aged|ageing|aging|ancient|retired|senior|grey-haired|gray-haired|white-haired)"
_PERSON = (r"(?:m[ae]n|wom[ae]n|lad(?:y|ies)|gentlem[ae]n|person|people|persons|couple|guy|fellow|chap|male|female|adults?|neighbou?rs?|farmers?|wizards?|witch(?:es)?|kings?|queens?|priests?|monks?|"
           r"nuns?|sailors?|fisherm[ae]n|soldiers?|knights?|merchants?|traders?|villagers?|owners?|cooks?|chefs?|bakers?|doctors?|teachers?|professors?|sages?|masters?|hermits?|"
           r"captains?|guards?|keepers?|barkeepers?|innkeepers?|smiths?|blacksmiths?|butlers?|carpenters?|gardeners?|miners?|hunters?|shepherds?|bishops?|scholars?|beggars?|pirates?|"
           r"sheriffs?|detectives?|scientists?|inventors?|mechanics?|driver|widow(?:er)?|friend|mentor|chief|elders?|boss)")
_OLD = re.compile(rf"\b{_OLD_WORD}(?:,? (?!and\b|with\b|in\b|wood|clothes|coat)[\w-]+){{0,2}} {_PERSON}\b|\b(?:grand(?:mother|father|ma|pa|parents?)|grann(?:y|ies)|oldster|pensioners?|elders?|crone|old age)\b", re.I)
_YOUNG = re.compile(rf"\b(?:young(?:er)?|youthful|teenaged?|adolescent)(?:,? (?!and\b|with\b|in\b)[\w-]+){{0,2}} {_PERSON}\b|\b(?:teenagers?|youths?|(?:in (?:his|her|their) )?twenties)\b", re.I)
_YEARS = re.compile(r"\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen)[- ]years?[- ]old\b|\baged? (\d{1,2})\b", re.I)
_NUMBER = {word: number for number, word in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen".split())}

_WOMAN = re.compile(r"\b(?:wom[ae]n|lad(?:y|ies)|girls?|females?|mothers?|mum|mom|grandmothers?|grandma|grann(?:y|ies)|aunts?|sisters?|daughters?|wife|widow|queens?|princess(?:es)?|nuns?|witch(?:es)?|"
                    r"waitress(?:es)?|barmaids?|heroine|huntress|duchess|countess|priestess|policewom[ae]n|businesswom[ae]n|cowgirls?|mermaids?|hostess|maids?|actress|goddess|schoolgirls?|brides?|bridesmaids?|mrs|ms|miss|madam|she|her|herself)\b", re.I)
_MAN = re.compile(r"\b(?:m[ae]n|gentlem[ae]n|boys?|males?|fathers?|dad|grandfathers?|grandpa|uncles?|brothers?|sons?|husband|widower|kings?|princes?|monks?|cowboys?|policem[ae]n|businessm[ae]n|"
                  r"schoolboys?|duke|baron|count|guy|lad|butler|waiters?|bridegrooms?|groom|mr|mister|sir|he|his|him|himself)\b", re.I)
_BOTH = re.compile(r"\b(?:m[ae]n (?:and|or) wom[ae]n|wom[ae]n (?:and|or) m[ae]n|male (?:and|or) female|boys? (?:and|or) girls?|(?:mr|mister) and mrs)\b", re.I)


def _first(text: str) -> str:
    return re.split(r"[.;!?]", text, maxsplit=1)[0]


def _tidy(text: object) -> str:
    return re.sub(r"\s+", " ", str(text or "").replace("’", "'")).strip()


def _sex(*texts: str) -> bool | None:
    for text in texts:
        if _BOTH.search(text):
            return None
        found = bool(_WOMAN.search(text)), bool(_MAN.search(re.sub(r"\b(?:king|prince|man|men|boy)'?s? (?:size|made)\b", "", text)))
        if found[0] != found[1]:
            return found[0]
        if all(found):                              # "Mara's younger brother": the last word of the first clause is who it is
            both = [(match.end(), woman) for pattern, woman in ((_WOMAN, True), (_MAN, False)) for match in pattern.finditer(re.split(r"[,.;]", text)[0])]
            if both and len({woman for _, woman in both}) == 1:
                return both[0][1]
    return None


def _age(*texts: str) -> str:
    for text in texts:
        years = _YEARS.search(text)
        if years:
            number = years[1] or years[2]
            number = int(number) if number.isdigit() else _NUMBER.get(number.lower(), 30)
            return "child" if number < 14 else "young" if number < 30 else "grown" if number < 60 else "old"
        plain = _GROWN_ANYWAY.sub(" ", text)
        places = [(match.start(), age) for pattern, age in ((_CHILD, "child"), (_OLD, "old"), (_YOUNG, "young")) if (match := pattern.search(plain))]
        if places:
            return min(places)[1]
    return ""


def _hair(text: str) -> str:
    if re.search(r"\b(?:bald|hairless|shaven head|no hair)\b", text, re.I):
        return "bald"
    for pattern in (rf"\b({_ANY_HAIR})(?:[ -](?!and\b|with\b|in\b|or\b|jumper|shirt|dress)[\w-]+){{0,2}}[ -](?:hair(?:ed)?|braids?|plaits?|curls|bun|ponytail|pigtails?|locks)\b",
                    rf"\bhair (?:is |that is )?(?:\w+ )?({_ANY_HAIR})\b", rf"\b({_ANY_HAIR})[ -](?:\w+ )?(?:beard|moustache)\b"):
        found = re.search(pattern, text, re.I)
        if found:
            return _HAIR[found[1].lower()]
    if re.search(r"\b(?:blondes?|redhead|brunette)\b", text, re.I):
        return {"b": "blonde", "r": "red"}.get(re.search(r"\b(?:blonde|redhead|brunette)", text, re.I)[0][0].lower(), "brown") if not re.search("brunette", text, re.I) else "brown"
    return ""


def colours_in(text: str) -> list[str]:
    return [COLOUR[word.lower()] for word in re.findall(rf"\b(?:{_ANY_COLOUR})\b", text, re.I)]


def _wears(text: str) -> tuple:
    """Every garment with the colour that stands right before it."""
    out, last = [], 0
    for match in _GARMENTS.finditer(text):
        name = match[1].lower()
        name = name if name in GARMENT else re.sub(r"(?<=ss)es$|s$", "", name)
        before = re.split(r"[,.;]|\b(?:and|with|in|on|under|over|or|a|an|the)\b", text[last:match.start()])[-1]
        words = [word for word in re.findall(r"[\w-]+", before.lower())]
        colours = [word for word in words if word in COLOUR]
        strong = [word for word in colours if word not in ("dark", "pale")] or colours         # "dark red" is red
        # "black and gold patterned jacket" is a black one; of two colours the first one is the main one.
        both = re.search(rf"\b({_ANY_COLOUR}) and (?:[\w-]+ )?(?:{_ANY_COLOUR})\b[^,.;]*$", text[last:match.start()], re.I)
        out.append((GARMENT.get(name, name), COLOUR[both[1].lower()] if both else COLOUR[strong[-1]] if strong else "", " ".join([*words, name])))
        last = match.end()
    told = {}
    for family, colour, words in out:
        if family not in told or colour and not told[family]:
            told[family] = colour
    plain = [(family, colour) for family, colour in told.items() if family != "clothes" or len(told) == 1]
    return tuple(plain[:6])


# What everybody expects them to wear, when nobody says it.
_IMPLIED = (("brides?", (("dress", "white"),)), ("bridegrooms?|groom", (("suit", "black"),)), ("doctors?|physician", (("jacket", "white"),)))


def person(item: dict, *, calling: str = "") -> Person:
    """How somebody of the cast shall look, as far as the words say."""
    name, role = _tidy(item.get("name")), _tidy(item.get("role")).replace("-", " ")
    look, about = _tidy(item.get("look")), _tidy(item.get("about"))
    looks = re.split(r"\b(?:holding|carrying|next to|beside (?:a|an|the|her|him)|behind (?:a|an|the)|together with|standing (?:behind|in front|at|beside|on))\b", look)[0]
    looks = re.sub(r"\b(?:without|no) (?:an? )?[\w-]+", " ", looks)
    head = _HEAD.search(looks)
    marks = frozenset(mark for mark, pattern in _MARK.items() if pattern.search(looks))
    woman = _sex(looks, f"{name}. {role}", _first(about), about)
    wears = _wears(looks) or next((clothes for words, clothes in _IMPLIED if re.search(rf"\b(?:{words})\b", f"{name} {role} {looks}", re.I)), ())
    if woman is None and {"skirt", "dress"} & {family for family, _ in wears} and not {"suit", "trousers"} & {family for family, _ in wears} and not re.search(r"\bkilt|\bboth\b|\bpeople\b", looks, re.I):
        woman = True                                         # a teacher with a brown skirt
    return Person(
        # What the words about somebody say counts only for who it is, not for whom else they speak of.
        age=_age(looks, f"{name}. {role}", _first(about)) or ("old" if re.search(r"\bold(?:er)?\b", f"{name} {role}", re.I) else "young" if re.search(r"\byoung(?:er)?\b", f"{name} {role}", re.I) else ""),
        woman=False if woman is None and {"beard", "moustache"} & marks else woman,          # an old sailor with a white beard
        hair=_hair(looks), marks=marks,
        head=re.sub(r"s$", "", head[1].lower()) if head else "",
        wears=wears, calling=(calling,) if calling else ())


_SAME = re.compile(r"\b(?:the|exactly the) (?:very )?same\b[^.;]{0,90}?\bas (?:your|the|our|his|her|my|their)?\s*([a-z][\w-]*(?: [a-z][\w-]*){0,2})", re.I)


def same_as(item: dict, items: Iterable[dict]) -> str:
    """The role somebody or something shall look just like: "the same tank as your helper tanks" -> "tank"; "" when it says no such thing."""
    said = _SAME.search(str(item.get("look") or ""))
    if not said:
        return ""
    wanted = set(phrase(said[1]).split())
    best = ("", 0)
    for other in items:
        if other is item or str(other.get("role")) == str(item.get("role")):
            continue
        name = set(phrase(f"{other.get('name') or ''} {str(other.get('role') or '').replace('-', ' ')}").split())
        about = set(phrase(str(other.get("about") or "").split(".")[0]).split())
        points = (2 * len(wanted & name) + len(wanted & about)) if wanted & name else 0
        best = (str(other.get("role") or ""), points) if points > best[1] else best
    return best[0]


_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8, "ten": 10}
_TALL = re.compile(rf"\b(\d+(?:[.,]\d+)?|{'|'.join(_NUMBERS)})[ -]?(metres?|meters?|m|centimetres?|centimeters?|cm)[ -](tall|high|wide|across|long)\b", re.I)


def measure(*texts: str) -> tuple[float, str]:
    """What the words say about its size, in metres: "four metres tall" -> (4.0, "tall"), "25 centimetres wide" -> (0.25, "wide")."""
    found = next((hit for text in texts if (hit := _TALL.search(text))), None)
    if not found:
        return 0.0, ""
    number = _NUMBERS.get(found[1].lower()) or float(found[1].replace(",", "."))
    return number * (0.01 if found[2].lower().startswith("c") else 1.0), "tall" if found[3].lower() in ("tall", "high") else "wide"


def measured_at(text: str) -> int:
    """Where in the text that size stands."""
    found = _TALL.search(text)
    return found.start() if found else 0


def alike(one: str, other: str) -> float:
    """1 for the same kind of garment, less for one that is worn in its place."""
    return 1.0 if one == other else _LIKE.get(frozenset((one, other)), 0.0)


# ---------------------------------------------------------------------------
# Several in one line
# ---------------------------------------------------------------------------

_JOIN = re.compile(r"\s*(?:,|;|\band\b|&|\+|\bund\b)\s*")
_ARTICLE = re.compile(r"^(?:an?|one|the|two|three|four|some|several)\s+", re.I)
_STOPS = re.compile(r",? (?:each|all|both|every one) (?:with|in|of|wear)\b.*$|,? (?:half|partly) covered\b.*$", re.I)


def names_in(name: str) -> list[str]:
    """The people a name lists: "Rosa, Finn and Mara"; [] for one name."""
    parts = [part.strip() for part in _JOIN.split(name) if part.strip()]
    return parts if len(parts) > 1 and all(re.fullmatch(r"[A-ZÄÖÜ][\w'-]+(?: [A-ZÄÖÜ][\w'-]+)?", part) for part in parts) else []


def _of_name(name: str, text: str, others: Iterable[str]) -> str:
    """The sentences of a text that speak of this one."""
    others = [other for other in others if other != name]
    out = []
    for sentence in re.split(r"(?<=[.;!?])\s+", text):
        if re.search(rf"\b{re.escape(name)}\b", sentence):
            if any(re.search(rf"\b{re.escape(other)}\b", sentence) for other in others):
                # "Rosa the baker, Finn the carpenter and Mara the flower grower"
                found = re.search(rf"\b{re.escape(name)}\b[^,.;]*?(?=,|\band\b|[.;]|$)", sentence)
                sentence = found[0].strip() if found else ""
            out.append(re.sub(rf"^{re.escape(name)}\s*(?:,|:|is|are|wears|has)?\s*", "", sentence).strip(" .;"))
    return ". ".join(part for part in out if part)


_WHO = re.compile(rf"^(?:an?|one|the)\s+(?:[\w-]+\s+){{0,3}}?(?:{_PERSON}|\w+(?:m[ae]n|wom[ae]n)|medic|nurse|boy|girl|child)\b", re.I)


_PLENTY = re.compile(r"(?:[\w-]+ )*(?:adults|children|people|men|women|guests|persons|kids|boys|girls|\w+s)$", re.I)
_BESIDE = re.compile(r"^(?:beside|next to|with|behind|around) (?:her|him|it|them),? (?:(?:[\w-]+ ){0,2}(?:figures?|shapes?) of )?", re.I)


def looks_in(look: str) -> list[str]:
    """The looks a list of people names: "a man in a grey suit, a woman in a green dress"; [] when it is one."""
    parts = [part.strip(" .") for part in re.split(r"[,;:]\s*(?:and\s+)?|\s+and\s+(?=(?:an?|one) )", _tidy(look)) if part.strip(" .")]
    out: list[str] = []
    for part in parts:
        part = _BESIDE.sub("", part)
        if _WHO.match(part) or not out and not _PLENTY.match(part) and _WHO.match(f"a {part}"):
            out.append(part)
        elif out:
            out[-1] += f", {part}"
    return out if len(out) > 1 else []


def things_in(look: str) -> list[str]:
    """The parts of a list of things: "Red apples, brown mushrooms, clay pots"; the finder says which of them are things."""
    text = _STOPS.sub("", _first(_tidy(look)))
    parts = [_ARTICLE.sub("", part.strip()) for part in _JOIN.split(text)]
    parts = [re.sub(r"\s+(?:with|that|which|who|in|on|of (?:the|a))\b.*$", "", part) if not re.search(r"\bas an?\b", part) else part for part in parts]
    return [part for part in parts if part]


def each_of(item: dict) -> list[dict]:
    """The people one line of the cast lists, each as a line of its own; [] when it speaks of one, or of a kind."""
    name, look, about = _tidy(item.get("name")), _tidy(item.get("look")), _tidy(item.get("about"))
    names = names_in(name)
    if names:
        rows = [{**item, "name": who, "look": _of_name(who, look, names), "about": _of_name(who, about, names), "count": 1} for who in names]
        return rows if sum(bool(row["look"] or row["about"]) for row in rows) == len(rows) else []
    looks = looks_in(look)
    if looks and (not isinstance(item.get("count"), int) or item["count"] >= len(looks)):
        # "a policeman" out of "The figures of light": he is a policeman, whatever the line is called.
        return [{**item, "x-called": name, "name": _ARTICLE.sub("", re.split(r"\s+(?:in|with|who|wearing)\b|,", each)[0]), "look": each, "about": "", "count": 1} for each in looks]
    return []


# ---------------------------------------------------------------------------
# Things
# ---------------------------------------------------------------------------

_SHAPES = (("half-round", r"half[- ]?(?:round|circle|circular|moon)|semi-?circular|kidney"), ("oval", r"oval|elliptic(?:al)?"), ("round", r"round|circular|circle"),
           ("square", r"square"), ("long", r"long|rectangular|oblong"))
_ROUND_SOMETHING = re.compile(r"\bround (?:number|wooden wheel|wheel|shield|hat|table of)\b|\bsquare (?:metres?|meters?)\b|\blong (?:time|ago|way|gun|barrel|legs?|ears?|arms?)\b|\b(?:all|a) round\b", re.I)
SHAPED = {"table", "rug", "carpet", "bench", "shield", "sign", "mirror", "clock", "window", "pool", "tent", "tower", "pillow", "tray", "bed", "stone table", "coffee table"}


def shape(name: str, look: str, about: str = "") -> str:
    """The shape a thing is asked for in: "round wooden kitchen table"."""
    for text in (name, re.split(r"[,.;]|\bwith\b", look)[0], re.split(r"[,.;]|\bwith\b", about)[0]):
        text = _ROUND_SOMETHING.sub(" ", text)
        for shape_name, pattern in _SHAPES:
            if re.search(rf"\b(?:{pattern})\b", text, re.I):
                return shape_name
    return ""
