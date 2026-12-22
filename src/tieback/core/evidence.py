"""Checks that a claim rests on its source. Nothing in this file calls a model."""

from __future__ import annotations

import re
import unicodedata

from .units import numbers

_SPACES = re.compile(r"\s+")
_WORD = re.compile(r"[a-z][a-z\-]{3,}")
_STOP = frozenset(
    "shall must will with from that this these those their there each every other than less more least most "
    "have been being were which when where would should could into onto over under your our they them and "
    "the for not are all any per one two three supplier purchaser tender clause requirement requirements "
    "provide provided including included include offer offered comply complies compliance confirm confirmed "
    "accordance specification specified contract equipment documents general".split()
)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(str.maketrans({"–": "-", "—": "-", "‑": "-", "’": "'", "“": '"', "”": '"'}))
    text = re.sub(r"[*_`|#>]", " ", text)
    return _SPACES.sub(" ", text).strip().lower()


def find_verbatim(quote: str, source: str) -> bool:
    """Is the quoted passage really in the source? Whitespace and markdown are ignored, words are not."""
    needle = normalise(quote).strip(" .;:,\"'")
    if len(needle) < 8:
        return False
    return needle in normalise(source)


def key_terms(text: str) -> set[str]:
    return {w for w in _WORD.findall(normalise(text)) if w not in _STOP}


def is_specific(passage: str, requirement: str) -> bool:
    """A blanket "we comply with your specification" is not evidence for any one clause.

    The passage has to share a number or a subject word with the requirement it is offered for.
    """
    if key_terms(passage) & key_terms(requirement):
        return True
    return bool(set(numbers(passage)) & set(numbers(requirement)))


def untied_numbers(text: str, allowed: list[float], *, tolerance: float = 0.0051) -> list[float]:
    """Numbers in a draft that match no stored figure, at the precision the draft prints them.

    A brief is released only when this list is empty.
    """
    loose = []
    for match in re.finditer(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?", text):
        raw = match.group().replace(",", "").rstrip(".")
        value = float(raw)
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        half_step = 0.5 * 10**-decimals + 1e-9
        if not any(
            abs(abs(value) - abs(a)) <= max(half_step, abs(a) * tolerance if abs(a) >= 1000 else 0)
            for a in allowed
        ):
            loose.append(value)
    return loose
