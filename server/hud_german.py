"""German sentences about the screen, turned into the form the reader of wishes knows: "place: thing".

"Oben links steht in einem kurzen Satz, was gerade zu tun ist" has its verb in the second place and no colon. ``hud_wishes`` looks
for "Oben links: ...", so six such sentences of a story once gave an empty screen.
"""

from __future__ import annotations

import re

_PLACE = (r"(?:ganz )?(?:(?:oben|unten)(?:,? (?:links|rechts|mittig|in der mitte))?|(?:links|rechts)(?: (?:oben|unten))?|in der (?:oberen |unteren )?(?:bild(?:schirm)?)?mitte|"
          r"(?:am|an der) (?:oberen|unteren|linken|rechten) (?:bild(?:schirm)?rand|rand|seite|ecke)|in der (?:linken|rechten) (?:oberen|unteren) ecke|"
          r"in der (?:oberen|unteren) (?:linken|rechten) ecke)")
_VERB = (r"(?:steht|stehen|sieht (?:man|der spieler)|siehst du|sehe ich|sehen wir|zeigt|zeigen|ist|sind|läuft|laufen|gibt es|erscheint|erscheinen|liegt|liegen|kommt|"
         r"kommen|hängt|findet man|findest du|soll(?:en)?|wird|werden|möchte ich|will ich)")
_SENTENCE = re.compile(rf"^\s*({_PLACE})\s+{_VERB}\b\s*(?:(?:mir|uns|sich|immer|dann|dazu|noch|auch|man|ich)\s+)*,?\s*(.+)$", re.I | re.S)
_AFTER_VERB = re.compile(r"\s*,?\s*\b(?:stehen|zu sehen sein|angezeigt(?: werden)?|zu sehen|gezeigt(?: werden)?|sehen)\s*(?=[.!]?$)", re.I)


def turned(text: str) -> str:
    """ "Unten rechts sieht man die Äpfel." -> "Unten rechts: die Äpfel."; any other text stays as it is."""
    found = _SENTENCE.match(text)
    if not found or ":" in found[1]:
        return text
    return f"{found[1].strip(' ,')}: {_AFTER_VERB.sub('', found[2]).strip()}"
