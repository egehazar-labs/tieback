"""The README is held to the rule it describes: a figure without a source does not go out."""

import json
import re

from evals.run_bids import ROOT
from tieback.core.evidence import untied_numbers
from tieback.core.units import stated_numbers


def leaves(node):
    if isinstance(node, bool) or node is None:
        return []
    if isinstance(node, int | float):
        return [float(node)]
    if isinstance(node, str):
        return stated_numbers(node)
    return [n for v in (node.values() if isinstance(node, dict) else node) for n in leaves(v)]


def test_every_figure_in_the_readme_is_in_the_results():
    read = lambda name: json.loads((ROOT / name).read_text(encoding="utf8"))  # noqa: E731
    fresh, first, sites, stress = (
        read(f"reports/{n}.json") for n in ("bids_fresh", "bids_test", "sites", "stress")
    )
    old = read("docs/history/bids_dev_first_design.json")
    tool, before = fresh["arms"]["tool"], fresh["arms"]["tool-before"]
    six, plain = old["arms"]["tool"], old["arms"]["single-fast"]
    figures = [
        fresh["quotes"], fresh["clauses"], fresh["gaps"], tool["passages_verbatim"], tool["options_priced"], tool["small_print_named"], tool["outdated_named"],
        [[a["caught"], a["false_alarms"], a["cost_per_quote_usd"]] for a in fresh["arms"].values()],
        first["arms"]["tool-before"]["caught"], first["gaps"], first["arms"]["tool-before"]["false_alarms"],
        stress["hostile"]["gaps_lost"], stress["hostile"]["gaps"],
        six["caught"], six["false_alarms"], six["cost_per_quote_usd"], plain["false_alarms"], plain["cost_per_quote_usd"],
        round(100 * (1 - plain["cost_per_quote_usd"] / six["cost_per_quote_usd"])),
        int(100 * (1 - tool["cost_per_quote_usd"] / six["cost_per_quote_usd"])),
        [sites["inputs"][k] for k in ("right", "total", "conflicts_found", "conflicts_planted")], sites["briefs"], sites["case"]["grid_slip"], sites["case"]["decisive_assumptions"],
    ]  # fmt: skip
    assert round(six["calls"] / old["quotes"]) == 7  # "about seven model calls per quote"
    assert six["caught"] == plain["caught"] == old["gaps"] == 54 and before["caught"] == 162
    text = (ROOT / "README.md").read_text(encoding="utf8")
    text = re.sub(r"```.*?```", "", text, flags=re.S)  # commands and the diagram
    text = re.sub(r"\]\([^)]*\)", "]", text)  # link targets
    text = text.replace(
        "104 °F meets 40 °C and 2,000 kVA does not meet 2,250", ""
    )  # an example, tested in test_core.py
    assert untied_numbers(text, leaves(figures)) == []
