"""Audits the facts before any document is scored: does each "compliant" phrase really satisfy its clause, and does
each "shortfall" phrase really miss it? The auditor is a model that takes no part in the benchmark.

    TIEBACK_LLM=claude-cli uv run python -m evals.bidset.audit_key
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.bidset.specs import PACKAGES
from tieback.core.llm import LLM

AUDITOR = "claude-opus-5-6"
SCHEMA = {
    "type": "object",
    "properties": {
        "wrong": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "why": {"type": "string"}},
                "required": ["id", "why"],
            },
        }
    },
    "required": ["wrong"],
}


def main() -> None:
    llm = LLM(cassette=Path(__file__).resolve().parents[1] / "cassettes" / "audit.jsonl")

    def one(p):
        amended = {a.no: a for a in p.amends}
        lines = []
        for r in list(p.reqs) + [r for _, r in p.added]:
            versions = [("rev0", r.text, r.ok, r.dev, r.alt)]
            if r.no in amended:
                a = amended[r.no]
                versions.append(("revised", a.text, a.ok, a.dev, a.alt))
                if (p.id, r.no) != ("trf", "4.4"):
                    versions.append(("stale", a.text, "", r.ok, ""))
            for v, text, ok, dev, alt in versions:
                for claim, fact in (("satisfies", ok), ("satisfies", alt), ("falls short", dev)):
                    if fact:
                        lines.append(f"{r.no}/{v}/{claim}: CLAUSE: {text} || OFFER: {fact}")
        user = (
            "Each line has a tender clause, a supplier's phrase and a claim about it (satisfies or falls short). "
            "List only the lines where a careful buyer would dispute the claim, including phrases that leave part of the clause "
            "unanswered while claiming to satisfy it. Use the text before the first colon as the id.\n\n"
            + "\n".join(lines)
        )
        return p.id, llm.complete(
            tag="audit",
            model=AUDITOR,
            system="You audit answer keys for procurement tests. Be strict and brief.",
            user=user,
            schema=SCHEMA,
        )["wrong"]

    with ThreadPoolExecutor(4) as pool:
        for pid, wrong in pool.map(one, PACKAGES):
            for w in wrong:
                print(pid, w["id"], "|", w["why"])
    print(f"${llm.cost_usd:.3f}")


if __name__ == "__main__":
    main()
