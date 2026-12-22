"""Reads the total price from a quote's price table. Plain code: a price is never a model's opinion."""

from __future__ import annotations

import re

_MONEY = re.compile(
    r"(?:EUR|€)\s*(\d{1,3}(?:,\d{3})+(?:\.\d{2})?)|(\d{1,3}(?:,\d{3})+(?:\.\d{2})?)\s*(?:EUR|€)?"
)


def amounts_in(line: str) -> list[float]:
    return [float((a or b).replace(",", "")) for a, b in _MONEY.findall(line)]


def total_price(quote: str) -> float | None:
    """The total row of the price table, accepted only when the rows above it add up to it."""
    rows = [(line, amounts_in(line)) for line in quote.splitlines() if line.lstrip().startswith("|")]
    for i, (line, amounts) in enumerate(rows):
        if len(amounts) == 1 and re.search(r"\btotal\b", line, re.I):
            items = []
            for _, above in reversed(rows[:i]):
                if len(above) != 1:
                    break
                items.append(above[0])
            if items and abs(sum(items) - amounts[0]) < 1:
                return amounts[0]
    return None
