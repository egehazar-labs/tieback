"""Scores the site reader against its key, and counts briefs whose first draft had a figure with no source.

uv run python -m evals.run_sites
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

from tieback.core.llm import LLM
from tieback.sites.analysis import analyse
from tieback.sites.brief import write_brief
from tieback.sites.extract import FIELDS, extract_site, to_site
from tieback.sites.model import Market, shock

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "data" / "sites"


def documents(site: str) -> dict[str, str]:
    return {p.stem: p.read_text(encoding="utf8") for p in sorted((FOLDER / site).glob("*.md"))}


def main() -> None:
    llm = LLM(cassette=ROOT / "evals" / "cassettes" / "sites.jsonl")
    key = json.loads((FOLDER / "key.json").read_text(encoding="utf8"))["sites"]
    with ThreadPoolExecutor(5) as pool:
        read = dict(zip(key, pool.map(lambda s: extract_site(llm, documents(s)), key), strict=True))

    right, found, invented, wrong = 0, 0, 0, []
    planted = sum(f["worst"] is not None for s in key.values() for f in s["fields"].values())
    for s, truth in key.items():
        for f in FIELDS:
            got, want = read[s].get(f), truth["fields"][f]
            ok = got is not None and got.value == want["value"] and got.checked
            right += ok
            if want["worst"] is not None:
                found += got is not None and got.worst == want["worst"]
            elif got is not None and got.worst is not None:
                invented += 1
            if not ok or (got.worst != want["worst"]):
                wrong.append({"site": s, "field": f, "want": want, "got": asdict(got) if got else None})

    inputs = {key[s]["name"]: read[s] for s in key}
    sites = [to_site(n, i) for n, i in inputs.items()]
    market = Market()
    main_case = analyse(sites, inputs, market)

    cases = []
    for slip in (3, 6, 9, 12):
        for bp in (-100, 0, 100, 200, 300):
            for it_mw in (24, 48):
                scaled = [replace(s, it_mw=it_mw, grid_cost=s.grid_cost * it_mw / 24) for s in sites]
                cases.append(analyse(scaled, inputs, shock(market, bp), slip=slip, basis_points=150))
    with ThreadPoolExecutor(8) as pool:
        briefs = list(pool.map(lambda c: write_brief(llm, c), cases))
    brief = write_brief(llm, main_case)
    report = {
        "inputs": {
            "total": len(key) * len(FIELDS),
            "right": right,
            "conflicts_planted": planted,
            "conflicts_found": found,
            "conflicts_invented": invented,
            "errors": wrong,
        },
        "briefs": {
            "written": len(briefs),
            "first_draft_with_untied_figure": sum(bool(b.first_draft_untied) for b in briefs),
            "untied_figures_in_first_drafts": sum(len(b.first_draft_untied) for b in briefs),
            "released": sum(b.released for b in briefs),
            "blocked": sum(not b.released for b in briefs),
            "examples": [b.first_draft_untied for b in briefs if b.first_draft_untied][:8],
        },
        "cost_usd": round(llm.cost_usd, 4),
        "case": main_case,
        "brief": brief.text,
        "evidence": {n: {f: asdict(i) for f, i in fields.items()} for n, fields in inputs.items()},
    }
    (ROOT / "reports" / "sites.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf8"
    )
    print(
        json.dumps({k: report[k] for k in ("inputs", "briefs", "cost_usd")}, indent=1, ensure_ascii=False)[
            :5000
        ]
    )
    print(brief.released, brief.drafts, "\n", brief.text)


if __name__ == "__main__":
    main()
