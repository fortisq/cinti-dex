"""What a short answer means: "you decide the rest", "build it", "yes, like you said", "nein danke".

A button says exactly what it means, people do not. Read too widely, "gather wood for a ship, build it and sail away"
ends the talk in the first minute; read too narrowly, "ja, das hatten wir doch schon" gets the same question again. So a
sentence is taken apart into its parts, and every part has to be about the talk and not about the game. ``talk_gate``
and ``studio_chat`` use it; nothing here knows a chat or a template.
"""

from __future__ import annotations

import re
from typing import Iterable, Iterator

# ---------------------------------------------------------------------------
# Who leaves the rest to us
# ---------------------------------------------------------------------------

_BEFORE = (r"(?:(?:ok(?:ay)?|yes|yeah|yep|sure|fine|good|great|perfect|cool|alright|all right|well|so|then|please|now|just|simply|go|go ahead|go on|go and|let'?s|"
           r"thanks?|thank you|no idea|idk|i don'?t (?:know|care|mind)|hm+|you can|you may|dex|i think|i guess|"
           r"ja|gut|dann|bitte|einfach|mach|los|na|super|keine ahnung|weiß nicht|egal|mir egal) +)*")
_AFTER = r"(?: +(?:please|thanks?|thank you|now|then|already|for me|yourself|dex|it'?s fine|bitte|jetzt|danke|doch|mal|einfach|selbst))*"
# These say it wherever they stand: "the dragon is red, you decide the rest".
_ALL = (r"(?:you|u) (?:can |could |should |may )?(?:just )?(?:decide|choose|pick) (?:on )?(?:the rest|everything(?: else)?|it all|all(?: of it)?|the others)",
        r"decide (?:the rest|everything(?: else)?|it all|for me)", r"(?:you )?do (?:all )?the rest", r"(?:i )?leave (?:the rest|everything|it all) (?:up )?to you",
        r"the rest is (?:up to you|yours|your (?:choice|call|decision))", r"build (?:the|my) game", r"start building(?: it)?",
        r"(?:no more|enough|stop the|stop with the) questions?", r"stop asking(?: questions)?",
        r"(?:du )?entscheide(?:st)? (?:du )?(?:den (?:ganzen )?rest|alles(?: andere)?|selbst)", r"(?:den (?:ganzen )?rest|alles(?: andere)?) (?:entscheidest|machst|bestimmst|suchst) du(?: aus)?",
        r"(?:den rest |alles andere |alles )überlass(?:e)? ich dir", r"(?:ich )?überlass(?:e)? (?:ich )?dir (?:den rest|alles(?: andere)?)", r"der rest ist (?:dir überlassen|deine sache)",
        r"mach (?:du )?den rest", r"baue? das spiel", r"keine (?:weiteren )?fragen mehr", r"fang an zu bauen")
# These can also be told about somebody in the game, so everything before them has to be about the talk.
_ALL_ALONE = (r"build (?:it|this|that)", r"whatever you (?:think|want|like|say|prefer)(?: is (?:best|good|right|cool))?", r"baue? (?:es|das)", r"wie du (?:willst|meinst|denkst)")
_IT_ALONE = (r"(?:you|u) (?:can |could |should |may )?(?:just )?(?:decide|choose|pick)", r"(?:it'?s |that'?s )?up to you", r"(?:it'?s |that'?s )?your (?:choice|call|decision)", r"surprise me",
             r"(?:make|do) it", r"that'?s (?:it|all|enough|everything)(?: for now| from me)?", r"i'?m (?:done|finished|happy(?: with (?:it|that))?)", r"i trust you", r"i leave it to you",
             r"(?:show|see|let me see) (?:me )?(?:the|my) (?:template|game)", r"entscheide du", r"du entscheidest", r"überrasch(?:e)? mich", r"das (?:ist|war) alles", r"(?:ich )?überlass(?:e)? (?:ich )?(?:es )?dir",
             r"tu décides", r"décide pour moi", r"tú decides", r"decide tú", r"decidi tu", r"реши сам", r"сам реши")
# A part of an answer that is about the talk: "I think that's enough, go and build it".
_OF_THE_TALK = (r"(?:i think |i guess |i'?d say |well |yes |ok |no )?(?:that|it|this|everything|all of (?:it|that))(?:'?s| is| are| sounds?| looks?)(?: all)? (?:really |very |so )?(?:enough|good|great|perfect|fine|right|nice|cool|awesome|all|it|everything|done|ready)",
                r"(?:it |that |this )?(?:sounds?|looks?) (?:really |very |so )?(?:good|great|perfect|fine|right|nice|cool|awesome)(?: to me)?", r"i (?:really )?(?:like|love) (?:it|this|that|everything|all of it)",
                r"(?:there'?s |i have |i'?ve got )?nothing (?:else|more)(?: from me| to add)?", r"i(?:'?m| am) (?:done|ready|happy|finished)", r"i can'?t wait", r"no(?:pe)?", r"dankeschön",
                r"(?:das|es) (?:ist |klingt |sieht )?(?:reicht|passt|gut|super|toll|perfekt|genug)(?: aus| so)?", r"(?:das |es )?(?:reicht|passt)(?: so| mir)?", r"(?:das |es )?gefällt mir", r"mehr fällt mir nicht ein",
                r"sonst nichts")


def _any(cores: Iterable[str]) -> re.Pattern:
    return re.compile(f"{_BEFORE}(?:{'|'.join(cores)}){_AFTER}", re.I)


_SENTENCES = re.compile(r"[.;!?\n]+")
_PARTS = re.compile(r"[,:()\u2013\u2014]|\s-\s|\b(and|but|und|aber|then|dann)\b", re.I)
_FILLER = re.compile(rf"{_BEFORE}(?:ok(?:ay)?|yes|yeah|yep|sure|fine|good|great|perfect|cool|alright|all right|well|so|then|please|now|go|go ahead|thanks?|thank you|no idea|idk|"
                     r"i don'?t (?:know|care|mind)|hm+|dex|ja|gut|bitte|los|super|danke|keine ahnung|weiß nicht|egal|mir egal)", re.I)
_TALK = _any(_OF_THE_TALK)
_LONGEST = 80            # letters; nobody hands over in a longer breath, and long junk costs no time


def _sentences(text: str) -> Iterator[list[tuple[str, str]]]:
    """Every sentence as its parts, each with the word that joined it to the one before: [("", "make it"), ("but", "scary")]."""
    for sentence in _SENTENCES.split(str(text or "").replace("\u2019", "'")):
        parts, joint, at = [], "", 0
        for match in _PARTS.finditer(sentence):
            parts.append((joint, sentence[at:match.start()]))
            joint, at = (match[1] or "").lower(), match.end()
        parts.append((joint, sentence[at:]))
        parts = [(joint, " ".join(part.split())) for joint, part in parts]
        if parts := [(joint, part) for joint, part in parts if part]:
            yield parts


class Says:
    """Reads like a pattern: ``search`` for "somewhere in what they wrote", ``fullmatch`` for "and nothing else"."""

    def __init__(self, always: Iterable[str], alone: Iterable[str], *, may_go_on: bool):
        self._always, self._alone, self._may_go_on = _any(always), _any(alone), may_go_on

    def _is(self, pattern: re.Pattern, part: str) -> bool:
        return len(part) <= _LONGEST and bool(pattern.fullmatch(part))

    def _about_the_talk(self, part: str) -> bool:
        return any(self._is(pattern, part) for pattern in (_FILLER, _TALK, self._always, self._alone))

    def search(self, text: str) -> str | None:
        for parts in _sentences(text):
            for index, (_joint, part) in enumerate(parts):
                if self._is(self._always, part):
                    return part
                if not self._about_the_talk(part):
                    break
                # "Build it and sail away" goes on with the game; "build it, but with a dragon" adds a wish to an order.
                after = parts[index + 1:]
                if self._is(self._alone, part) and (self._may_go_on or not after or after[0][0] in ("but", "aber") or self._about_the_talk(after[0][1])):
                    return part
            for _joint, part in parts:          # after a wish only what cannot be about the game counts
                if self._is(self._always, part):
                    return part
        return None

    def fullmatch(self, text: str) -> str | None:
        found = self.search(text)
        return found if found and all(self._about_the_talk(part) for parts in _sentences(text) for _joint, part in parts) else None


LEAVES_ALL = Says(_ALL, _ALL_ALONE, may_go_on=False)                # said like this, the talk ends
LEAVES_IT = Says(_ALL, (*_ALL_ALONE, *_IT_ALONE), may_go_on=True)   # and this allows the AI to end it


# ---------------------------------------------------------------------------
# Yes and no
# ---------------------------------------------------------------------------

_YES_FIRST = frozenset("yes yeah yep yup yea ya sure ok okay k fine good great right alright perfect agreed exactly absolutely definitely course ja jo jep jap klar gern gerne passt genau stimmt einverstanden "
                       "natürlich logisch oui sí si claro vale certo sim да конечно хорошо".split())
_NO_FIRST = frozenset("no nope nah nein ne nö non não нет".split())
# With these a yes stays a yes. Every other word may carry a wish, and then the AI has to hear it.
_WITH_YES = _YES_FIRST | frozenset(
    "all go ahead do it that this please thanks thank you like as i we said say told already had have just so then of let us lets do's way works for me is are sounds sound idea with that's it's thats its i'm im happy "
    "exactly why course on one more time again and "
    "mach machen macht machs bitte danke das es so hatten hatte haben hab habe wir doch schon gesagt ich sagte wie du sagst gesagt meinst willst vorgeschlagen dann ist gut in ordnung okay weiter einfach mal "
    "nochmal noch hört klingt sich an prima super toll mir recht und alles bereits eben machen wir's machen's voilà bien faire bueno perfecto".split())
_WITH_NO = _NO_FIRST | frozenset("thanks thank you please not really that it i don't dont do want like danke bitte lieber nicht das will ich möchte gar mag merci gracias grazie".split())
_FIXED = re.compile(r"\b(?:why not|no problem|not a problem|kein problem|warum nicht|of course|d'accord|va bene|in ordnung|all right|go for it)\b", re.I)
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")


def yes_or_no(text: str) -> bool | None:
    """Yes, no, or None when there is more in it than that."""
    text = str(text or "").strip().replace("\u2019", "'").lower()
    if len(text) > 120 or "?" in text and not re.search(r"\bwhy not\b|\bwarum nicht\b", text):
        return None
    words = _WORD.findall(_FIXED.sub("sure", text))
    if not words or re.search(r"\d", text):
        return None
    if words[0] in ("do", "go", "mach", "sounds", "that's", "that", "das") and set(words) <= _WITH_YES:
        # "Do that", "sounds good", "das passt"; but "that" alone says nothing.
        return True if len(words) > 1 and (words[0] in ("do", "go", "mach") or set(words) & _YES_FIRST) else None
    if words[0] in _YES_FIRST and set(words) <= _WITH_YES:
        return True
    if words[0] in _NO_FIRST and set(words) <= _WITH_NO or " ".join(words) in ("not really", "lieber nicht", "please not", "bitte nicht", "please don't"):
        return False
    return None
