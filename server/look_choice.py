"""The one choice of looks: realistic, low poly, or a realistic sky, water and light with simpler models.

The person picks it early in the talk with one tap. From then on it decides which models, grounds,
skies and effects the build takes and how the concept pictures are drawn, so that one game never
mixes two looks by accident. In the template it is `look.detail`; empty means low poly, as every
game was before there was a choice.
"""

from __future__ import annotations

import re

QUESTION = "How should your game look?"
CHOICE = "How should the game look?"        # the line in the template's choices
LOOKS = ("realistic", "mixed", "low_poly")
ANSWERS = {"realistic": "Realistic, like a big film",
           "mixed": "Realistic sky, water and light, simpler models",
           "low_poly": "Low poly: clean, simple shapes"}
# At a table there is no sky and no water, and nobody plays cards in a film.
AT_A_TABLE = {"mixed": "Warm, real light and simple figures", "low_poly": ANSWERS["low_poly"]}
TABLE_QUESTION = "How should the table and everything on it look?"
# In the template that people read.
WORDS = {"realistic": "realistic", "mixed": "realistic sky, water and light with simpler models", "low_poly": "low poly, clean and simple"}
_PICTURE = {
    "realistic": "realistic 3D game screenshot, true-to-life materials and proportions, natural cinematic light",
    "mixed": "stylised 3D game screenshot, simplified clean models with painted surfaces under a realistic sky, realistic water, "
             "natural cinematic light",
    "low_poly": "stylised 3D game screenshot, clean detailed low-poly models, rich lighting"}
_LIBRARY = "Modern and past wars, cities, fantasy, science fiction, farms, nature, vehicles, characters"
_MODELS = {
    "realistic": "They chose a realistic look. The models then come from a smaller library of realistic ones: @STOCK@. Use "
                 "these wherever they suit the game. They never change what the game is about: knights stay knights, chess keeps its king and its "
                 "towers, and nobody becomes a soldier because soldiers are there. What is not among them comes from the simpler library, which has "
                 'nearly everything: say that once, in half a sentence, and put it in "smaller". Realistic means a good modern game, not a '
                 "photo; say so only when they expect a film. Use Bevy.",
    "mixed": "They chose a mix: sky, water, ground, light, smoke and fire are realistic, while people, vehicles and buildings are "
             "ready-made models in a clean, slightly simplified style: " + _LIBRARY[0].lower() + _LIBRARY[1:] + ". Do not promise "
             "lifelike faces or models. Use Bevy.",
    "low_poly": "The models are in a clean, slightly simplified style: " + _LIBRARY[0].lower() + _LIBRARY[1:] + ". They can look "
                "rich with good light, smoke, weather and detail, but not like photos or a film."}

_NOT = r"(?:\bnot?|\bnothing|\bnever|\w+n['’]t|\b(?:dont|isnt|doesnt|cant|wont)|\bwithout|\bless|\binstead of|\brather than)[^\w,.;!?]+(?:\w+[^\w,.;!?]+){0,4}?"
_SIMPLE = r"low[\s-]?poly(?:gon)?|cartoon(?:y|ish)?|blocky|minecraft|\bsimpler? (?:models|shapes)\b"
_MIDDLE = r"mid[\s-]?poly(?:gon)?|sea of thieves"
# Realistic water or light says nothing about the models: on its own it is no look, with simple models it is the mix.
_WORLD = r"sky|skies|water|weather|light(?:ing)?|sea|ocean|waves|clouds|smoke|fire"
_PART = rf"\b(?:realistic(?:[ -]looking)? +(?:{_WORLD})|real +(?:sky|skies|water|light(?:ing)?))\b"
# The same for what the game does. After a comma or a full stop something new begins: "Make it realistic. Water everywhere."
_DOES = r"physics|behaviou?rs?|ballistics|flight|handling|driving|steering|damage"
_REAL = (r"photo[\s-]?real(?:istic|ism)?|life[\s-]?like|high[\s-]?fidelity|high[\s-]?res(?:olution)?|\bhd\b|triple[\s-]?a\b|\baaa\b"
         r"|like (?:a |the )?(?:real |big )?(?:film|movie)|\breal(?:istic(?:ally)?|ism)\b(?!(?:[ -]looking)? +(?:(?:\w+ +)?(?:" + _DOES + r")\b"
         r"|ai\b|sounds?|economy|rules|numbers|(?:" + _WORLD + r")\b))")
_TURNED = re.compile(rf"\b({_WORLD}|{_DOES}|sounds?)(?: (?:should|must|that|which|to|is|are|be|looks?|feels?|really|very))+ realistic\b")
# The first answer of the question, in the languages people write in.
_FILM = re.compile(r"r[ée]alis|film|pel[ií]cula|\bcin[ée]|kino|реалис|фильм|кино", re.I)


def heard(text: str) -> str:
    """The look somebody asks for in their own words, or "" when they do not speak of it or it is not clear."""
    text = _TURNED.sub(r"realistic \1", str(text or "").lower())      # "the water should look realistic"
    without = re.sub(_NOT + f"(?:{_SIMPLE}|{_MIDDLE}|{_REAL}|{_PART})", " ", text)
    simple, middle, real, part = (bool(re.search(words, without)) for words in (_SIMPLE, _MIDDLE, _REAL, _PART))
    if middle or simple and (real or part):
        return "mixed"
    return "realistic" if real else "low_poly" if simple else ""


def offered(stock: dict[str, str]) -> list[str]:
    """The looks one can choose. Without realistic models on this PC there is nothing to ask."""
    return list(LOOKS) if stock else []


def asks(stock: dict[str, str], *, table: bool = False) -> tuple[str, dict[str, str]]:
    """The question and its ready answers, {look: text}. ``table``: a game with a table and no map."""
    return (TABLE_QUESTION, dict(AT_A_TABLE)) if table else (QUESTION, {look: ANSWERS[look] for look in offered(stock)})


def picked(text: str, asked: dict | None) -> str:
    """What an answer to the question means. ``asked``: {"options": as shown, "looks": the same order}."""
    options = [option.strip().lower() for option in (asked or {}).get("options") or []]
    said = str(text or "").strip().lower()
    if said in options:
        return asked["looks"][options.index(said)]
    return heard(text)


def about_look(options: list[str]) -> bool:
    """Whether these ready answers are the looks in the words of the AI, in the order it was told: realistic comes first."""
    return bool(options and _FILM.search(options[0]))


def for_question(looks: list[str], *, pictures: bool = False, table: bool = False) -> str:
    """What the AI is told for the reply in which the look is asked. ``pictures``: they brought some of their own."""
    question, answers = (TABLE_QUESTION, AT_A_TABLE) if table else (QUESTION, ANSWERS)
    looks = [look for look in looks if look in answers]
    options = "; ".join(f'"{answers[look]}"' for look in looks)
    return (f'Your question with this reply is how the game should look: "ask" has the text "{question}" and exactly these ready '
            f"answers in this order: {options}. When they write in another language, translate them. Do not speak of the look in "
            '"say", send no pictures yet, and do not decide the look yourself.'
            + (f' Only when you can see their own pictures and these clearly show one of {"the three" if len(looks) == 3 else "these"}, do not ask it: send that one as '
               f'"detail" in "look" ({", ".join(looks)}) and ask your own question.' if pictures else ""))


def for_director(look: str, stock: dict[str, str], asked: dict | None = None) -> str:
    """The look they chose, what the library has for it, and how pictures of it are drawn.

    ``asked``: None while the app still asks for the look; after that the question as in `picked`, whose answer only the AI
    could understand, or {} when it never came to that question.
    """
    honest = ""
    if not offered(stock) and look != "mixed":      # what is not there counts more than what was chosen
        look, honest = "low_poly", (' If they want it realistic, tell them honestly, once, in half a sentence, that this version has the '
                                    'simplified style, and list it in "smaller".')
    if not look:
        so_far = "Not settled. The app asks for it, so ask only when FOR THIS REPLY says so. When they leave it to you, choose what suits the game"
        if asked is not None:
            shown = ", ".join(f'"{option}" ({name})' for option, name in zip(asked.get("options") or [], asked.get("looks") or []))
            so_far = ("Not settled. " + (f"They were asked for the look, with these answers in this order: {shown}. " if shown else "")
                      + "Do not ask for it. Take what they said about it, or, when they said nothing about the look, choose what suits the game")
        return (f'{so_far} and send it as "detail" in "look": {", ".join(LOOKS)}. Style of every picture prompt: '
                + ", ".join(f'for {name} "{style}"' for name, style in _PICTURE.items()) + ".")
    text = _MODELS[look].replace("@STOCK@", "; ".join(f"{kind}: {what}" for kind, what in stock.items()) or "a few people, trees and places") + honest
    return "\n".join(part for part in (text, f'Style of every picture prompt: "{_PICTURE[look]}".') if part)
