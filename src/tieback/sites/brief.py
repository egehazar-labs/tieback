"""Writes a one-page brief from stored figures, and refuses to release one with a figure it cannot trace."""

from __future__ import annotations

import json
from dataclasses import dataclass

from tieback.core.evidence import untied_numbers
from tieback.core.llm import FAST, LLM
from tieback.core.units import stated_numbers

SYSTEM = "You write short briefs for an investment committee. Plain words, no hype, decisions first."
SCHEMA = {
    "type": "object",
    "properties": {"brief_markdown": {"type": "string"}},
    "required": ["brief_markdown"],
}
PROMPT = """Write a one-page brief (150 to 220 words of markdown) for the investment committee from the figures below.

Use these headings: Decision, What would change it, Risks to close, Next steps.
Next steps are actions with an owner role and no invented dates.

<figures>
{figures}
</figures>"""
RETRY = """

Your last draft contained figures that are not in the list: {loose}. Every figure in the brief must appear in the list as it stands. Do not calculate differences, percentages or totals yourself."""


@dataclass(frozen=True)
class Brief:
    text: str
    released: bool
    first_draft_untied: list[float]
    drafts: int


def _leaves(node) -> list[float]:
    if isinstance(node, bool) or node is None:
        return []
    if isinstance(node, int | float):
        return [float(node)]
    if isinstance(node, str):
        return stated_numbers(node)
    values = node.values() if isinstance(node, dict) else node
    return [n for v in values for n in _leaves(v)]


def write_brief(llm: LLM, figures: dict, *, model: str = FAST, tries: int = 3) -> Brief:
    allowed = _leaves(figures)
    base = PROMPT.format(figures=json.dumps(figures, indent=1, ensure_ascii=False))
    prompt, first, text = base, None, ""
    for n in range(1, tries + 1):
        text = llm.complete(tag="brief", model=model, system=SYSTEM, user=prompt, schema=SCHEMA)[
            "brief_markdown"
        ]
        loose = untied_numbers(text, allowed)
        first = loose if first is None else first
        if not loose:
            return Brief(text, True, first, n)
        prompt = base + RETRY.format(loose=", ".join(f"{x:g}" for x in loose))
    return Brief(text, False, first or [], tries)
