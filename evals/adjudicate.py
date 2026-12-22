"""Settles disagreements with the answer key, as laid down in docs/EVAL_PLAN.md.

Every clause that any arm flagged and the key calls met goes, without the arm's name, to a model that takes no part in
the benchmark. Its decisions are stored in data/bids/key_corrections.json and apply to all arms.

    TIEBACK_LLM=claude-cli uv run python -m evals.adjudicate --split test
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

from evals.run_bids import BIDS, ROOT, load, tape
from tieback.core.evidence import find_verbatim

JUDGE = "claude-opus-5-6"
SYSTEM = (
    "You settle disputes about supplier offers for an engineering buyer. You decide from the documents only."
)
SCHEMA = {
    "type": "object",
    "properties": {
        "fully_met": {"type": "boolean"},
        "passage": {
            "type": "string",
            "description": "the words that decide it, copied exactly from the offer",
        },
        "reason": {"type": "string"},
    },
    "required": ["fully_met", "passage", "reason"],
}
PROMPT = """Does this offer meet the requirement in full?

Requirement: {title}: {text}
Rule for conflicts: where two parts of an offer conflict, including its data sheets and terms of sale, the statement less favourable to the purchaser is taken as the offer.
A remark that a careful buyer would not raise with the supplier is not a gap.

<offer>
{quote}
</offer>"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    split = ap.parse_args().split
    report = json.loads((ROOT / "reports" / f"bids_{split}.json").read_text(encoding="utf8"))
    disputed = sorted(
        {
            (q, c)
            for arm in report["arms"].values()
            for q, d in arm["original_key"]["detail"].items()
            for c in d["false_alarms"]
        }
    )
    packages = {p["package"]: p for p in load(split)}
    llm = tape(f"adjudication-{split}")

    def one(item):
        quote_id, clause = item
        p = packages[quote_id.split("/")[0]]
        if clause not in p["register"]:
            return {
                "quote": quote_id,
                "clause": clause,
                "gap": False,
                "reason": "not in force",
                "passage": "",
            }
        q = next(q for q in p["quotes"] if q["id"] == quote_id)
        r = llm.complete(
            tag="adjudicate",
            model=JUDGE,
            system=SYSTEM,
            schema=SCHEMA,
            user=PROMPT.format(
                title=p["register"][clause]["title"], text=p["register"][clause]["text"], quote=q["text"]
            ),
        )
        gap = not r["fully_met"] and find_verbatim(r["passage"], q["text"])
        return {
            "quote": quote_id,
            "clause": clause,
            "gap": gap,
            "reason": r["reason"],
            "passage": r["passage"],
        }

    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(one, disputed))
    path = BIDS / "key_corrections.json"
    kept = (
        [r for r in json.loads(path.read_text(encoding="utf8")) if r["quote"].split("/")[0] not in packages]
        if path.exists()
        else []
    )
    path.write_text(json.dumps(kept + rows, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
    for r in rows:
        print(
            "GAP " if r["gap"] else "met ",
            r["quote"],
            r["clause"],
            "|",
            r["reason"][:200],
            "|",
            r["passage"][:120],
        )
    print(f"{len(rows)} disputed, {sum(r['gap'] for r in rows)} are real gaps the key had missed")


if __name__ == "__main__":
    main()
