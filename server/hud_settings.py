"""What the page of settings has to know about a game before there is one (bevy_templates/hud_settings.rs.tmpl).

The host makes that page itself and carries out every line of it. Two lines depend on the game: how fast the view turns is only
there when the mouse turns it, and blood only when the owner wanted blood. hud.json says so under "settings".
"""

from __future__ import annotations

import re
from pathlib import Path

# "Mouse", "Move mouse", "Hold right mouse and drag": not a plain click, which turns nothing.
_MOVES = re.compile(r"\bmouse\b(?! (?:button|click|wheel))|\bmaus\b|\btrackball\b", re.I)
_CLICKS = re.compile(r"\bclick|\bwheel\b|\bbutton\b|\btap\b|^\s*(?:left|right|middle)(?: mouse)?\s*$|^\s*(?:linke|rechte) maus\w*\s*$", re.I)
_DRAGS = re.compile(r"\bdrag|\bhold|\bmove\b|zieh|halte", re.I)
_LOOKS = re.compile(r"\blook(?:ing)?\b(?! (?:up|at|for|into)\b)|\blook around|\bfree look|\b(?:turn|rotat\w*|orbit|swing|steer|spin)\b.*\b(?:view|camera|head|yourself|around|you)\b|"
                    r"\b(?:view|camera)\b.*\b(?:turn|rotat\w*|orbit)|\bumsehen|\bumschauen|\bblick|\b(?:kamera|sicht)\b.*\bdreh", re.I)
_AIMS = re.compile(r"\baim|\bsteer|\bturn|\bziel|\blenk", re.I)
_OWN_EYES = re.compile(r"(?:\b|_)(?:first|third)[-_ ]person\b|\bfps\b|\bover[- ]the[- ]shoulder\b|\bcockpit\b|\bthrough (?:your|the) (?:own )?eyes\b|\bego-?perspektive\b|\bschulterblick\b", re.I)
_FROM_ABOVE = re.compile(r"\btop[- ]?down\b|\bisometric\b|\bfrom above\b|\bbird'?s[- ]eye\b|\bside(?:[- ]?(?:view|scroll\w*|on)| scrolling)\b|\bfixed (?:camera|view)\b|\bvon oben\b", re.I)

_BLOOD = re.compile(r"\b(?:blood(?:y|ied|shed|stains?|baths?)?|gor[ey]|splatter|blut(?:ig\w*|spritzer|spuren)?)\b"
                    r"(?!\s*[- ]\s*(?:moon|types?|banks?|pressure|line|oath|red|orange|magic|mage|sample|test|donor|vessel|mond|probe|druck))", re.I)
_NOT_SO = re.compile(r"\b(?:no|not|never|without|zero|free of|less|kein\w*|ohne|nie|nicht)\b[^.;:!?]{0,40}$", re.I)
_SAID_NO = re.compile(r"^\s*(?:is |are |ist )?(?:[:?=-]\s*)?(?:none|no\b|not\b|off\b|never|nothing|kein\w*|nein|aus\b|-?free|less\b|frei)", re.I)


def view_turns(camera: str, controls: list[tuple[str, str]]) -> bool:
    """Does the mouse turn the view? Then a player wants to set how fast, and whether up is up. A map that is pushed along with the
    mouse, or a gun on a car seen from above, is no such view."""
    own_eyes = bool(_OWN_EYES.search(camera)) and not _FROM_ABOVE.search(camera.replace("_", " "))
    mouse = [does for press, does in controls if _MOVES.search(press) and (not _CLICKS.search(press) or _DRAGS.search(press))]
    if any(_LOOKS.search(does) for does in mouse):
        return True
    return own_eyes and (any(_AIMS.search(does) for does in mouse) or not controls)


def wants_blood(text: str) -> bool:
    """Has the owner asked for blood? "No blood", "bloodless" and "a blood moon" are no such wish."""
    return any(not _NOT_SO.search(text[max(0, hit.start() - 60):hit.start()]) and not _SAID_NO.match(text[hit.end():hit.end() + 24])
               for hit in _BLOOD.finditer(text))


def speaks_of_blood(text: str) -> bool:
    return bool(_BLOOD.search(text))


def clean(said: object) -> dict | None:
    """The word about it in a hud.json, whatever stands there; None for a file from before the host made this page."""
    return {name: said.get(name) is True for name in ("view", "blood")} if isinstance(said, dict) else None


def lines(root: str | Path) -> set[str]:
    """The names of the lines this host draws and carries out itself on that page, with those it takes over from a game; empty when
    the host of the game is older."""
    try:
        text = (Path(root) / "src" / "hud_settings.rs").read_text(encoding="utf-8")
    except OSError:
        return set()
    text = re.split(r"#\[cfg\(test\)\]\s*mod ", text)[0]
    own = set(re.findall(r'^\s+(?:slider|switch)\("(\w+)"', text, re.M))
    same = re.search(r"const SAME: [^=]+= &\[(.*?)\n\];", text, re.S)
    others = {name for row in re.findall(r"&\[([^\]]*)\]", same[1]) for name in re.findall(r'"(\w+)"', row)} if same else set()
    return own | others
