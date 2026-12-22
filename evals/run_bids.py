"""Scores the bid check and three single-prompt baselines against the answer key.

uv run python -m evals.run_bids --split test          # replays the recorded calls, no key needed
TIEBACK_LLM=claude-cli uv run python -m evals.run_bids --split dev
"""

from __future__ import annotations

import argparse
import json
import random
import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.check_before import check_quote as check_before
from tieback.bidcheck.baseline import chat, single
from tieback.bidcheck.check import check_quote
from tieback.bidcheck.register import build_register
from tieback.core.documents import in_force
from tieback.core.evidence import find_verbatim
from tieback.core.llm import FAST, LLM, STRONG

ROOT = Path(__file__).resolve().parents[1]
BIDS = ROOT / "data" / "bids"
ARMS = {
    "tool": "Tieback",
    "tool-before": "Tieback before the fix",
    "single-strong": f"One careful prompt, {STRONG}",
    "single-fast": f"One careful prompt, {FAST}",
    "chat-strong": f"One plain request, {STRONG}",
}


def load(split: str) -> list[dict]:
    out = []
    for folder in sorted(p for p in BIDS.iterdir() if p.is_dir()):
        key = json.loads((folder / "key.json").read_text(encoding="utf8"))
        if key["split"] != split:
            continue
        key["tender"] = (folder / "tender_rev0.md").read_text(encoding="utf8")
        key["addenda"] = [(folder / f"addendum_{n}.md").read_text(encoding="utf8") for n in (1, 2)]
        for letter, q in zip("abc", key["quotes"], strict=True):
            q["id"], q["text"] = (
                f"{key['package']}/{letter}",
                (folder / "quotes" / f"{letter}.md").read_text(encoding="utf8"),
            )
        out.append(key)
    return out


def corrections() -> dict[str, set[str]]:
    """Clauses the key called met and the adjudicator found to be real gaps. See evals/adjudicate.py."""
    path, out = BIDS / "key_corrections.json", {}
    for row in json.loads(path.read_text(encoding="utf8")) if path.exists() else []:
        if row["gap"]:
            out.setdefault(row["quote"], set()).add(row["clause"])
    return out


def tape(name: str) -> LLM:
    return LLM(cassette=ROOT / "evals" / "cassettes" / f"{name}.jsonl")


def by_number(rows: dict[str, dict]) -> dict[str, dict]:
    """Baselines often write "4.1 Prime rating (Addendum 1)". Read the clause number and give full credit."""
    out: dict[str, dict] = {}
    for label, row in rows.items():
        m = re.search(r"\d+\.\d+", label)
        out[m.group() if m else label] = row
    return out


def run_arm(arm: str, packages: list[dict], split: str, fixes: dict[str, set[str]]) -> dict:
    llm = tape(f"bids-{split}-{arm}")
    registers, register_errors = {}, []
    if arm.startswith("tool"):
        for p in packages:
            clauses = in_force(build_register(llm, p["tender"], p["addenda"]))
            registers[p["package"]] = [c for c in clauses if c.number[0] in "457"]
            got = {c.number: c.text for c in registers[p["package"]]}
            want = {n: r["text"] for n, r in p["register"].items()}
            register_errors += [
                f"{p['package']} {n}" for n in got.keys() | want.keys() if got.get(n) != want.get(n)
            ]

    def one(job):
        p, q = job
        if arm.startswith("tool"):
            found = (check_quote if arm == "tool" else check_before)(llm, registers[p["package"]], q["text"])
            rows = {
                f.clause: {
                    "verdict": f.verdict,
                    "passage": f.passage,
                    "outdated": f.outdated,
                    "against": f.against,
                    "option_price": f.option_price,
                    "second": f.second_reading,
                    "reason": f.reason,
                }
                for f in found
            }
        elif arm.startswith("single"):
            rows = by_number(
                single(llm, STRONG if arm.endswith("strong") else FAST, p["tender"], p["addenda"], q["text"])
            )
        else:
            rows = by_number(chat(llm, STRONG, p["tender"], p["addenda"], q["text"]))
        return q["id"], rows

    jobs = [(p, q) for p in packages for q in p["quotes"]]
    with ThreadPoolExecutor(6) as pool:
        answers = dict(pool.map(one, jobs))

    quotes = {}
    for _, q in jobs:
        rows = answers[q["id"]]
        gaps = {n for n, c in q["clauses"].items() if c["gap"]} | fixes.get(q["id"], set())
        flagged = {n for n, r in rows.items() if r["verdict"] != "met" and n[:1] in ("4", "5", "7")}
        cited = [r for r in rows.values() if r.get("passage")]
        quotes[q["id"]] = {
            "gaps": len(gaps),
            "caught": len(gaps & flagged),
            "false": len(flagged - gaps),
            "clauses": len(q["clauses"]),
            "missed": sorted(gaps - flagged),
            "false_alarms": sorted(flagged - gaps),
            "review": sorted(n for n, r in rows.items() if r["verdict"] == "needs_review"),
            "passages": len(cited),
            "passages_verbatim": sum(find_verbatim(r["passage"], q["text"]) for r in cited),
            "by_state": {
                s: [
                    sum(1 for n in gaps & flagged if q["clauses"][n]["state"] == s),
                    sum(1 for n in gaps if q["clauses"][n]["state"] == s),
                ]
                for s in ("contradicted", "outdated", "deviation", "missing", "excluded", "option")
            },
        }
        if arm.startswith("tool"):
            opts = [n for n, c in q["clauses"].items() if c["state"] == "option"]
            old = [n for n, c in q["clauses"].items() if c["state"] == "outdated"]
            small = [n for n, c in q["clauses"].items() if c["state"] == "contradicted"]
            quotes[q["id"]] |= {
                "small_print_named": [sum(rows[n]["verdict"] == "contradicted" for n in small), len(small)],
                "options_priced": [
                    sum(rows[n]["option_price"] == q["clauses"][n]["option_price"] for n in opts),
                    len(opts),
                ],
                "outdated_named": [sum(rows[n]["outdated"] for n in old), len(old)],
                "second_readings": sum(r["second"] for r in rows.values()),
            }
    calls = llm.calls
    return {
        "arm": arm,
        "label": ARMS[arm],
        "quotes": quotes,
        "register_errors": register_errors,
        "cost_usd": round(sum(c.cost_usd for c in calls), 4),
        "calls": len(calls),
        "latency_ms_p50": int(statistics.median(c.latency_ms for c in calls)),
        "latency_ms_max": max(c.latency_ms for c in calls),
        "rows": {k: v for k, v in answers.items()},
    }


def rates(rows: list[dict]) -> tuple[float, float, float]:
    caught, gaps, false = (sum(r[k] for r in rows) for k in ("caught", "gaps", "false"))
    recall, precision = caught / gaps, caught / max(caught + false, 1)
    return recall, precision, 2 * precision * recall / max(precision + recall, 1e-9)


def intervals(arm: dict, other: dict | None = None, draws: int = 5000) -> dict:
    """95% bootstrap intervals, resampling whole quotes because clauses in one quote are not independent."""
    rng, ids = random.Random(7), sorted(arm["quotes"])
    out = {"recall": [], "precision": [], "f1": []}
    for _ in range(draws):
        pick = rng.choices(ids, k=len(ids))
        mine = rates([arm["quotes"][i] for i in pick])
        theirs = rates([other["quotes"][i] for i in pick]) if other else (0, 0, 0)
        for name, a, b in zip(out, mine, theirs, strict=True):
            out[name].append(a - b)
    return {k: [round(sorted(v)[int(draws * q)], 4) for q in (0.025, 0.975)] for k, v in out.items()}


def summarise(split: str, arms: list[str], fixes: dict[str, set[str]]) -> dict:
    packages = load(split)
    with ThreadPoolExecutor(len(arms)) as pool:
        results = dict(zip(arms, pool.map(lambda a: run_arm(a, packages, split, fixes), arms), strict=True))
    n_quotes = len(next(iter(results.values()))["quotes"])
    report = {
        "split": split,
        "quotes": n_quotes,
        "clauses": sum(len(q["clauses"]) for p in packages for q in p["quotes"]),
        "gaps": sum(r["gaps"] for r in next(iter(results.values()))["quotes"].values()),
        "arms": {},
    }
    for a, r in results.items():
        rows = list(r["quotes"].values())
        recall, precision, f1 = rates(rows)
        report["arms"][a] = {
            "label": r["label"],
            "recall": round(recall, 4),
            "precision": round(precision, 4),
            "f1": round(f1, 4),
            "ci": intervals(r),
            "caught": sum(x["caught"] for x in rows),
            "missed": sum(x["gaps"] - x["caught"] for x in rows),
            "false_alarms": sum(x["false"] for x in rows),
            "needs_review": sum(len(x["review"]) for x in rows),
            "perfect_quotes": sum(not x["missed"] and not x["false_alarms"] for x in rows),
            "passages_verbatim": [
                sum(x["passages_verbatim"] for x in rows),
                sum(x["passages"] for x in rows),
            ],
            "by_state": {
                s: [sum(x["by_state"][s][i] for x in rows) for i in (0, 1)] for s in rows[0]["by_state"]
            },
            "cost_per_quote_usd": round(r["cost_usd"] / n_quotes, 4),
            "calls": r["calls"],
            "latency_ms_p50": r["latency_ms_p50"],
            "register_errors": r["register_errors"],
            "detail": {
                k: {m: v[m] for m in ("missed", "false_alarms", "review")} for k, v in r["quotes"].items()
            },
        }
        if a.startswith("tool"):
            for k in ("options_priced", "outdated_named", "small_print_named"):
                report["arms"][a][k] = [sum(x[k][i] for x in rows) for i in (0, 1)]
            report["arms"][a]["second_readings"] = sum(x["second_readings"] for x in rows)
    if "tool" in results:
        report["tool_minus"] = {a: intervals(results["tool"], results[a]) for a in arms if a != "tool"}
    (ROOT / "reports" / f"bids_{split}_rows.json").write_text(
        json.dumps({a: r["rows"] for a, r in results.items()}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf8",
    )
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test", "fresh"], default="dev")
    ap.add_argument("--arms", nargs="*", default=list(ARMS))
    args = ap.parse_args()
    fixes = corrections()
    r = summarise(args.split, args.arms, fixes)
    original = summarise(args.split, args.arms, {}) if fixes else r
    r["planted_gaps"] = original["gaps"]
    for a, x in r["arms"].items():
        o = original["arms"][a]
        x["original_key"] = {
            k: o[k]
            for k in ("recall", "precision", "f1", "ci", "missed", "false_alarms", "perfect_quotes", "detail")
        }
    r["tool_minus_original_key"] = original.get("tool_minus")
    (ROOT / "reports" / f"bids_{args.split}.json").write_text(json.dumps(r, indent=1) + "\n", encoding="utf8")
    print(
        f"{r['split']}: {r['quotes']} quotes, {r['clauses']} clause checks, {r['planted_gaps']} planted gaps, {r['gaps']} after adjudication"
    )
    for a, x in r["arms"].items():
        o = x["original_key"]
        print(
            f"{a:14} recall {x['recall']:.3f} (planted only {o['recall']:.3f})  precision {x['precision']:.3f} ({o['precision']:.3f})  missed {x['missed']} ({o['missed']})  "
            f"false {x['false_alarms']} ({o['false_alarms']})  review {x['needs_review']}  perfect {x['perfect_quotes']}/{r['quotes']}  ${x['cost_per_quote_usd']:.4f}/quote  "
            f"{x['latency_ms_p50']} ms  verbatim {x['passages_verbatim']}"
        )
        for q, d in x["detail"].items():
            if any(d.values()):
                print("   ", q, {k: v for k, v in d.items() if v})
        if x["register_errors"]:
            print("    register:", x["register_errors"])
    if "tool" in r["arms"]:
        t = r["arms"]["tool"]
        print(
            "tool:",
            {
                k: t[k]
                for k in (
                    "options_priced",
                    "outdated_named",
                    "small_print_named",
                    "second_readings",
                    "by_state",
                )
            },
        )


if __name__ == "__main__":
    main()
