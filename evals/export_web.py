"""Writes web/data.json from the recorded runs, so the demo shows what the tool really returned.

uv run python -m evals.export_web
"""

from __future__ import annotations

import json
from dataclasses import asdict

from evals.run_bids import ROOT, load, tape
from evals.run_sites import documents
from tieback.bidcheck.check import check_quote
from tieback.bidcheck.price import total_price
from tieback.bidcheck.register import build_register
from tieback.core.documents import in_force
from tieback.sites.extract import extract_site, to_site


def tenders() -> list[dict]:
    out = []
    for split in ("fresh", "dev"):
        llm = tape(f"bids-{split}-tool")
        for p in load(split):
            register = [
                c for c in in_force(build_register(llm, p["tender"], p["addenda"])) if c.number[0] in "457"
            ]
            bids = []
            for q in p["quotes"]:
                findings = check_quote(llm, register, q["text"])
                bids.append(
                    {
                        "supplier": q["supplier"],
                        "price": total_price(q["text"]),
                        "text": q["text"],
                        "findings": {
                            f.clause: {
                                k: v
                                for k, v in {
                                    "verdict": f.verdict,
                                    "passage": f.passage,
                                    "against": f.against,
                                    "reason": f.reason,
                                    "outdated": f.outdated,
                                    "option": f.option_price,
                                }.items()
                                if v
                            }
                            for f in findings
                        },
                    }
                )
            out.append(
                {
                    "id": p["package"],
                    "name": p["name"],
                    "project": p["project"],
                    "split": split,
                    "clauses": [
                        {
                            "no": c.number,
                            "title": c.title,
                            "text": c.text,
                            "source": c.source,
                            "history": c.history,
                        }
                        for c in register
                    ],
                    "bids": bids,
                }
            )
    first = ["trf2", "ups2", "chl2"]
    return sorted(out, key=lambda t: first.index(t["id"]) if t["id"] in first else len(first))


def sites() -> dict:
    llm = tape("sites")
    key = json.loads((ROOT / "data" / "sites" / "key.json").read_text(encoding="utf8"))["sites"]
    report = json.loads((ROOT / "reports" / "sites.json").read_text(encoding="utf8"))
    rows = []
    for folder, truth in key.items():
        inputs = extract_site(llm, documents(folder))
        rows.append(
            {
                "model": asdict(to_site(truth["name"], inputs)),
                "inputs": {
                    f: {
                        k: v
                        for k, v in asdict(i).items()
                        if k not in ("field", "checked") and v not in (None, "")
                    }
                    for f, i in inputs.items()
                },
            }
        )
    return {"sites": rows, "case": report["case"], "brief": report["brief"]}


def main() -> None:
    bids = json.loads((ROOT / "reports" / "bids_fresh.json").read_text(encoding="utf8"))
    tool = bids["arms"]["tool"]
    results = {
        "quotes": bids["quotes"],
        "clauses": bids["clauses"],
        "gaps": bids["gaps"],
        "caught": tool["caught"],
        "false_alarms": tool["false_alarms"],
        "cost_per_quote_usd": tool["cost_per_quote_usd"],
        "seconds": round(tool["latency_ms_p50"] / 1000),
    }
    data = {"results": results, "tenders": tenders(), **sites()}
    path = ROOT / "web" / "data.json"
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf8")
    print(f"{path} {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
