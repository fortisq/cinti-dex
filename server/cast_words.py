"""Words as the cast finder compares them: lower case, singular, one spelling."""

from __future__ import annotations

import re

import cast_data as data


_ODD = {"children": "child", "men": "man", "wives": "wife", "knives": "knife", "lives": "life", "specimen": "specimen", "regimen": "regimen", "abdomen": "abdomen"}


def singular(word: str) -> str:
    if word in _ODD:
        return _ODD[word]
    if len(word) > 4 and word.endswith("men"):
        return word[:-3] + "man"                 # women, policemen, firemen
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("ves"):
        return word[:-3] + "f"
    if re.search(r"(x|ch|sh|ss)es$", word):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is", "as")):
        return word[:-1]
    return word


def words(text: str) -> list[str]:
    """Lower case singular words; CamelCase and digits are split."""
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text or ""))
    found = re.findall(r"[a-z]+|\d+", text.lower())
    return [singular(data.SPELLING.get(word, word)) for word in found]


def phrase(text: str) -> str:
    """The words with a space at both ends, so that " rat " is not found in "pirate"."""
    return f" {' '.join(words(text))} "


def phrases(text: str) -> tuple[str, ...]:
    return tuple(phrase(part) for part in text.split(",") if part.strip())


def names(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]
