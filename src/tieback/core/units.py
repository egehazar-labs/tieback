"""Quantities with units, so a comparison is arithmetic and never a model's opinion."""

from __future__ import annotations

import re
from dataclasses import dataclass

# unit -> (dimension, factor to the base unit, offset)
_UNITS: dict[str, tuple[str, float, float]] = {}


def _add(dimension: str, factor: float, *names: str, offset: float = 0.0) -> None:
    for name in names:
        _UNITS[name.lower()] = (dimension, factor, offset)


_add("apparent_power", 1, "kva")
_add("apparent_power", 1000, "mva")
_add("power", 1, "kw", "kwr")
_add("power", 1000, "mw")
_add("voltage", 1, "v")
_add("voltage", 1000, "kv")
_add("current", 1, "a")
_add("current", 1000, "ka")
_add("temperature", 1, "°c", "c", "degc", "deg c")
_add("temperature", 5 / 9, "°f", "f", "degf", "deg f", offset=-32 * 5 / 9)
_add("length", 1, "m", "metre", "metres", "meter", "meters")
_add("length", 0.001, "mm")
_add("length", 1000, "km")
_add("length", 0.3048, "ft")
_add("time", 1, "day", "days", "calendar days")
_add("time", 7, "week", "weeks")
_add("time", 30.4375, "month", "months")
_add("time", 365.25, "year", "years")
_add("duration", 1, "s", "sec", "second", "seconds")
_add("duration", 60, "min", "minute", "minutes")
_add("duration", 3600, "h", "hour", "hours")
_add("duration", 0.001, "ms", "millisecond", "milliseconds")
_add("ratio", 1, "%", "percent", "per cent")
_add("sound", 1, "db(a)", "dba", "db")
_add("volume", 1, "l", "litre", "litres", "liter", "liters")
_add("volume", 1000, "m3", "m³")
_add("pressure", 1, "bar")
_add("pressure", 0.01, "kpa")
_add("count", 1, "", "off", "sets", "set", "persons", "people", "engineers", "operators", "attendees")


@dataclass(frozen=True)
class Quantity:
    value: float
    unit: str

    @property
    def dimension(self) -> str | None:
        entry = _UNITS.get(self.unit.strip().lower())
        return entry[0] if entry else None

    def base(self) -> float:
        _, factor, offset = _UNITS[self.unit.strip().lower()]
        return self.value * factor + offset


def compare(offered: Quantity, comparator: str, required: Quantity) -> bool | None:
    """True or False when the comparison is decidable, None when it is not."""
    if offered.dimension is None or offered.dimension != required.dimension:
        return None
    a, b = offered.base(), required.base()
    # Rounded conversions (104 °F for 40 °C, 6 months for 26 weeks) should not read as gaps.
    slack = max(abs(b) * 0.004, 1e-9)
    match comparator:
        case ">=":
            return a >= b - slack
        case "<=":
            return a <= b + slack
        case "=":
            return abs(a - b) <= slack
    return None


_NUMBER = re.compile(r"(?<![\w.])[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])[-+]?\d+(?:\.\d+)?")


_WORDS = {
    w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())
} | {"both": 2, "single": 1}
_NUMBER_WORD = re.compile(rf"\b({'|'.join(_WORDS)})\b", re.I)


def numbers(text: str) -> list[float]:
    """Every number written in digits, with thousands separators removed."""
    return [float(m.group().replace(",", "")) for m in _NUMBER.finditer(text)]


def stated_numbers(text: str) -> list[float]:
    """Numbers in digits and in words, for texts that write "two years"."""
    return numbers(text) + [float(_WORDS[m.group().lower()]) for m in _NUMBER_WORD.finditer(text)]


_UNIT_NAMES = "|".join(sorted((re.escape(u) for u in _UNITS if u), key=len, reverse=True))
_AMOUNT = rf"([-+]?\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|[-+]?\d+(?:\.\d+)?)\s*({_UNIT_NAMES})(?![A-Za-z²³/])"
_QUANTITY = re.compile(rf"(?<![\w.,]){_AMOUNT}", re.I)
_LIMIT = re.compile(rf"\b(at least|not exceed|not above|within|below)\s+(?:EUR\s*)?{_AMOUNT}", re.I)
_SENSE = {"at least": ">=", "not exceed": "<=", "not above": "<=", "within": "<=", "below": "<="}


def quantities(text: str) -> list[Quantity]:
    """Every figure written with a known unit."""
    return [Quantity(float(m.group(1).replace(",", "")), m.group(2)) for m in _QUANTITY.finditer(text)]


def limits_in(text: str) -> list[tuple[str, Quantity]]:
    """Limits a clause states in plain words, such as "at least 2,250 kVA" or "shall not exceed 70 dB(A)"."""
    return [
        (_SENSE[m.group(1).lower()], Quantity(float(m.group(2).replace(",", "")), m.group(3)))
        for m in _LIMIT.finditer(text)
    ]
