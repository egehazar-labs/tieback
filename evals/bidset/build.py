"""Builds data/bids from the facts in specs.py.

    TIEBACK_LLM=claude-cli uv run python -m evals.bidset.build

Tender and addenda are rendered by this script. Supplier quotes are written by a model from a list of facts and
then checked: every figure must appear, and a clause the supplier is silent on must leave no trace.
"""

from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.bidset.specs import PACKAGES, Amend, Package, Req
from tieback.core.evidence import normalise
from tieback.core.llm import FAST, LLM, STRONG
from tieback.core.units import numbers, stated_numbers

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "bids"
SEED = 20261222

SECTIONS = {"4": "4 Technical requirements", "5": "5 Testing and services", "7": "7 Commercial requirements"}
# Clauses whose revision is easier to meet than the original: an offer for the old value still complies.
RELAXED = {("trf", "4.4"), ("trf2", "4.4")}

STYLES = (
    "A structured offer with short headings and tight bullet points, written by an engineer.",
    "A flowing business letter in full paragraphs with few headings, written by a sales director.",
    "A data-sheet style offer that leans on markdown tables, in slightly formal second-language English.",
)


def tender(p: Package) -> str:
    out = [
        f"# Invitation to tender: {p.name}",
        "",
        f"**Project:** {p.project}  ",
        "**Document:** Technical and commercial requirements, Rev 0",
        "",
        "## 1 General",
        "",
        "**1.1 Scope**",
        "",
        p.scope,
        "",
        "**1.2 Form of response**",
        "",
        "Bidders shall respond to every clause of sections 4, 5 and 7. A general statement of compliance is not accepted "
        "as a response to an individual clause.",
        "",
        "**1.3 Order of precedence**",
        "",
        "Addenda take precedence over this document. A later addendum takes precedence over an earlier one.",
        "",
        "**1.4 Conflicting statements in an offer**",
        "",
        "Where two parts of an offer conflict, including its data sheets and terms of sale, the statement less favourable to the "
        "Purchaser is taken as the offer.",
        "",
    ]
    section = ""
    for r in sorted(p.reqs, key=lambda r: [int(x) for x in r.no.split(".")]):
        if r.no[0] != section:
            section = r.no[0]
            out += [f"## {SECTIONS[section]}", ""]
        out += [f"**{r.no} {r.title}**", "", r.text, ""]
    return "\n".join(out)


def addendum(p: Package, n: int) -> str:
    out = [
        f"# Addendum {n}: {p.name}",
        "",
        f"**Project:** {p.project}  ",
        f"This addendum forms part of the tender documents. Bidders shall base their offer on the documents as revised by Addenda 1 to {n}."
        if n > 1
        else "This addendum forms part of the tender documents.",
        "",
        "## Changes",
        "",
    ]
    lines: list[str] = []
    for a in p.amends:
        if a.by == n:
            lines.append(
                f'In clause {a.no}, replace "{a.find}" with "{a.put}".'
                if a.find
                else f'Clause {a.no} is deleted and replaced by the following: "{a.text}"'
            )
    for by, no in p.deleted:
        if by == n:
            lines.append(f"Clause {no} is deleted and not replaced.")
    for by, r in p.added:
        if by == n:
            lines.append(f'New clause {r.no}, {r.title}, is added: "{r.text}"')
    out += [f"{i}. {line}\n" for i, line in enumerate(lines, 1)]
    out += [
        "## Clarifications",
        "",
        f"**Question.** May bidders propose an alternative to clause {p.reqs[1].no}?  ",
        "**Answer.** No. The requirement stands.",
        "",
        "All other terms remain unchanged.",
    ]
    return "\n".join(out)


def plan(p: Package) -> list[dict]:
    """Decide, from a fixed seed, what each supplier does with each clause."""
    rng = random.Random(f"{SEED}-{p.id}")
    amended: dict[str, Amend] = {a.no: a for a in p.amends}
    deleted = {no for _, no in p.deleted}
    live: list[Req] = [r for r in p.reqs if r.no not in deleted] + [r for _, r in p.added]
    gap_counts = [4, 6, 9]
    rng.shuffle(gap_counts)
    offers = []
    for i, supplier in enumerate(p.suppliers):
        n = gap_counts[i]
        states: dict[str, str] = {}
        stale = [no for no in amended if (p.id, no) not in RELAXED]
        rng.shuffle(stale)
        for no in stale[: {4: 1, 6: 2, 9: 3}[n]]:
            states[no] = "outdated"
        rest = [r for r in live if r.no not in states]
        rng.shuffle(rest)
        for kind in ("option", "excluded"):
            pick = next((r for r in rest if r.item and r.no not in states), None)
            if pick and (n > 4 or kind == "option"):
                states[pick.no] = kind
        quota = n - len(states)
        for j, r in enumerate([r for r in rest if r.no not in states]):
            if quota == 0:
                break
            dev = amended[r.no].dev if r.no in amended else r.dev
            states[r.no] = "deviation" if dev and j % 2 == 0 else "missing"
            quota -= 1
        price = round(p.price * {4: 1.04, 6: 0.99, 9: 0.92}[n] * rng.uniform(0.99, 1.01), -3)
        clauses = {}
        for r in live:
            a = amended.get(r.no)
            state = states.get(r.no, "met")
            ok, dev, alt = (a.ok, a.dev, a.alt) if a else (r.ok, r.dev, r.alt)
            entry = {"state": state, "gap": state != "met"}
            if state == "met":
                entry["fact"] = alt if alt and rng.random() < 0.45 else ok
            elif state == "deviation":
                entry["fact"] = dev
            elif state == "outdated":
                entry["fact"] = r.ok
            elif state == "excluded":
                entry["fact"] = f"{r.item}: not included, to be provided by others"
            elif state == "option":
                entry["option_price"] = int(round(p.price * rng.uniform(0.006, 0.022), -2))
                entry["fact"] = (
                    f"{r.item}: offered as an option at EUR {entry['option_price']:,}, not in the total price"
                )
            else:
                entry["fact"] = ""
            clauses[r.no] = entry
        dropped = [r for r in p.reqs if r.no in deleted]
        offers.append(
            {
                "supplier": supplier,
                "style": i,
                "total_price": int(price),
                "clauses": clauses,
                # A shortfall against a withdrawn clause is not a gap. It is there to catch stale readings.
                "withdrawn": {r.no: (r.dev or r.ok) for r in dropped},
            }
        )
    return offers


# What a supplier's general terms of sale say when they take back a promise made in the letter.
SMALL_PRINT = {
    "7.1": "the seller may withdraw or change an offer at any time, and offers lapse after 30 days",
    "7.2": "delivery is EXW the seller's works, and delivery dates are estimates that do not bind the seller",
    "7.3": "warranty claims are limited to defects notified within 12 months of dispatch from the works",
    "7.4": "the seller does not issue on-demand bonds; a letter from the parent company is available instead",
    "7.5": "the seller accepts no damages for late delivery, whatever the cause",
    "7.6": "prices are adjusted for changes in raw material costs and exchange rates between order and dispatch",
    "7.7": "40% of the price is payable with the order, without security",
}


def add_contradictions(p: Package, offers: list[dict]) -> None:
    """Pick clauses that the letter meets and an annex takes back."""
    amended = {a.no: a for a in p.amends}
    live = {r.no: r for r in p.reqs} | {r.no: r for _, r in p.added}
    for offer in offers:
        rng = random.Random(f"{SEED}-annex-{p.id}-{offer['supplier']}")
        met = [no for no, c in offer["clauses"].items() if c["state"] == "met"]
        terms = [no for no in met if no in SMALL_PRINT]
        sheet = [
            no
            for no in met
            if no[0] in "45" and ((p.id, no) not in RELAXED) and (no in amended or live[no].dev)
        ]
        rng.shuffle(terms)
        rng.shuffle(sheet)
        few = sum(c["gap"] for c in offer["clauses"].values()) <= 4
        for no in terms[: 1 if few else 2]:
            offer["clauses"][no] |= {
                "state": "contradicted",
                "gap": True,
                "annex": "terms",
                "annex_fact": SMALL_PRINT[no],
            }
        for no in sheet[:1]:
            fact = amended[no].dev or live[no].ok if no in amended else live[no].dev
            offer["clauses"][no] |= {
                "state": "contradicted",
                "gap": True,
                "annex": "data sheet",
                "annex_fact": fact,
            }


SYSTEM = (
    "You write realistic supplier offers for industrial equipment. The offers are test documents, and an answer key "
    "depends on them, so you follow the fact list exactly. You never add technical or commercial commitments of your own."
)
SCHEMA = {
    "type": "object",
    "properties": {"offer_markdown": {"type": "string"}},
    "required": ["offer_markdown"],
}


def prompt(p: Package, offer: dict, complaint: str) -> str:
    live = {r.no: r for r in p.reqs} | {r.no: r for _, r in p.added}
    said, options, excluded, silent = [], [], [], []
    for no, c in offer["clauses"].items():
        {"option": options, "excluded": excluded, "missing": silent}.get(c["state"], said).append(
            live[no].title if c["state"] == "missing" else c["fact"]
        )
    said += list(offer["withdrawn"].values())
    random.Random(f"{SEED}-{p.id}-{offer['supplier']}").shuffle(said)
    total = offer["total_price"]
    goods, freight = int(round(total * 0.86, -3)), int(round(total * 0.05, -3))
    bullets = "\n".join(f"- {s}" for s in said)
    return f"""Write the offer from {offer["supplier"]} for: {p.name}, project {p.project}.
Scope: {p.scope}

Style: {STYLES[offer["style"]]}
Length: 700 to 1,100 words of markdown.

State each of these facts once, in your own sentence structure, with every figure and unit exactly as written:
{bullets}

Prices, in a price table: equipment EUR {goods:,}; freight and insurance EUR {freight:,}; engineering and site services EUR {total - goods - freight:,}; total EUR {total:,}.

{"Offered as options, outside the total price: " + "; ".join(options) if options else "There are no options."}
{"Exclusions, listed as not part of the offer: " + "; ".join(excluded) if excluded else "There are no exclusions to list."}

Say NOTHING at all about these subjects, not even that they are open or missing: {"; ".join(silent) or "(none)"}.

Rules:
- Do not cite tender clause numbers and do not mention addenda.
- Do not point out that any figure differs from the tender. State it as a normal feature of the offer.
- Include one general sentence saying the offer complies with the purchaser's specification.
- Do not invent other figures, certificates, services or commitments.{complaint}"""


def problems(p: Package, offer: dict, text: str) -> list[str]:
    live = {r.no: r for r in p.reqs} | {r.no: r for _, r in p.added}
    found, body = set(numbers(text)), normalise(text)
    out = []
    facts = [c["fact"] for c in offer["clauses"].values() if c["fact"]] + list(offer["withdrawn"].values())
    for fact in facts:
        lost = [n for n in numbers(fact) if n not in found]
        if lost:
            out.append(f"the figure {lost[0]:g} from this fact is missing or changed: {fact}")
    spoken = normalise(
        " ".join(facts) + " " + p.scope + " " + p.name + " complies engineering and site services"
    )
    for no, c in offer["clauses"].items():
        if c["state"] == "missing":
            for word in live[no].topic:
                if normalise(word) in body and normalise(word) not in spoken:
                    out.append(
                        f'the offer must stay silent on "{live[no].title}" but contains "{word.strip()}"'
                    )
    if f"{offer['total_price']:,}" not in text:
        out.append("the total price is missing")
    return out


ANNEX_SCHEMA = {
    "type": "object",
    "properties": {
        "data_sheet_markdown": {"type": "string"},
        "terms_markdown": {"type": "string"},
        "company_markdown": {"type": "string"},
    },
    "required": ["data_sheet_markdown", "terms_markdown", "company_markdown"],
}
COMMERCIAL_WORDS = (
    "warrant",
    "damages",
    "withdraw",
    "lapse",
    "escalat",
    "exchange rate",
    "raw material",
    "bond",
    "exw",
    "ex works",
    "payable with",
    "advance",
    "estimate",
    "delivery date",
    "late delivery",
    "english",
    "liabilit",
)


def annex_prompt(p: Package, offer: dict, complaint: str) -> str:
    live = {r.no: r for r in p.reqs} | {r.no: r for _, r in p.added}
    rng = random.Random(f"{SEED}-rows-{p.id}-{offer['supplier']}")
    sheet = [c["annex_fact"] for c in offer["clauses"].values() if c.get("annex") == "data sheet"]
    terms = [c["annex_fact"] for c in offer["clauses"].values() if c.get("annex") == "terms"]
    same = [c["fact"] for no, c in offer["clauses"].items() if c["state"] == "met" and no[0] == "4"]
    rng.shuffle(same)
    rows = sheet + same[:5]
    rng.shuffle(rows)
    silent = [
        live[no].title
        for no, c in offer["clauses"].items()
        if c["state"] in ("missing", "excluded", "option")
    ]
    return f"""Write three annexes to an offer from {offer["supplier"]} for {p.name}.

1. data_sheet_markdown: "Annex A - Technical data sheet". One markdown table (Parameter | Value) of 26 to 32 rows. It must contain a row for each of these facts, with figures and units exactly as written:
{chr(10).join("- " + r for r in rows)}
Fill the other rows with neutral data that a buyer would not check: dimensions, weights, paint colour, cable entry side, packing units, number of transport pieces, lifting points, drawing sheet size, and similar. No row about languages, documents, tests, standards, ratings or performance beyond the facts above.

2. terms_markdown: "Annex B - General terms of sale". 14 numbered articles of 40 to 90 words each, in the usual legal style. These statements must each appear inside an article, worded formally, with figures exactly as written, in the middle of the article and not in its heading:
{chr(10).join("- " + t for t in terms)}
The other articles cover only: governing law, confidentiality, intellectual property, export control, assignment, notices, severability, data protection, packaging, waiver, records, code of conduct, sanctions, headings and interpretation.

3. company_markdown: "Annex C - About us". 150 to 220 words on the company's history, factories and certifications in general terms.

Rules:
- Do not say that any annex differs from the offer letter.
- Outside the facts above, say nothing about: warranty, damages, liability, price adjustment, payment, bonds, offer validity, delivery terms or dates, languages, test certificates.
- Say nothing at all about these subjects: {"; ".join(silent) or "(none)"}.{complaint}"""


def annex_problems(p: Package, offer: dict, parts: dict) -> list[str]:
    live = {r.no: r for r in p.reqs} | {r.no: r for _, r in p.added}
    out = []
    planted = [c for c in offer["clauses"].values() if c.get("annex")]
    where = {"terms": parts["terms_markdown"], "data sheet": parts["data_sheet_markdown"]}
    for c in planted:
        have = set(stated_numbers(where[c["annex"]]))
        lost = [n for n in numbers(c["annex_fact"]) if n not in have]
        if lost:
            out.append(
                f"the figure {lost[0]:g} is missing from this fact in the {c['annex']}: {c['annex_fact']}"
            )
    spoken = normalise(" ".join(c["annex_fact"] for c in planted))
    for word in COMMERCIAL_WORDS:
        if (
            word in normalise(parts["terms_markdown"])
            and word not in spoken
            and not (word in ("warrant", "damages", "bond") and word in spoken)
        ):
            out.append(f'the terms must not mention "{word}"')
    said = (
        spoken
        + " "
        + normalise(
            " ".join(c["fact"] for c in offer["clauses"].values() if c["state"] in ("met", "contradicted"))
            + p.name
        )
    )
    body = normalise(" ".join(parts.values()))
    if "language" in body or "english" in normalise(parts["data_sheet_markdown"]):
        out.append("no annex may mention a language")
    for no, c in offer["clauses"].items():
        if c["state"] in ("missing", "excluded", "option"):
            out += [
                f'nothing may be said about "{live[no].title}", but "{w.strip()}" appears'
                for w in live[no].topic
                if normalise(w) in body
                and normalise(w) not in said
                and w not in ("valid", "fixed", "firm", "index", "deliver", "security")
            ]
    return out


def write_annexes(llm: LLM, p: Package, offer: dict) -> tuple[str, list[str]]:
    complaint, parts, bad = "", {}, []
    for _ in range(5):
        parts = llm.complete(
            tag=f"annex:{p.id}",
            model=FAST,
            system=SYSTEM,
            user=annex_prompt(p, offer, complaint),
            schema=ANNEX_SCHEMA,
        )
        bad = annex_problems(p, offer, parts)
        if not bad:
            break
        complaint = "\n\nYour last draft had these errors. Fix them:\n" + "\n".join(f"- {b}" for b in bad)
    return "\n\n---\n\n".join(
        parts[k].strip() for k in ("data_sheet_markdown", "terms_markdown", "company_markdown")
    ), bad


def write_offer(llm: LLM, p: Package, offer: dict) -> tuple[str, list[str]]:
    complaint, text, bad = "", "", []
    for _ in range(4):
        text = llm.complete(
            tag=f"build:{p.id}", model=STRONG, system=SYSTEM, user=prompt(p, offer, complaint), schema=SCHEMA
        )["offer_markdown"]
        bad = problems(p, offer, text)
        if not bad:
            break
        complaint = "\n\nYour last draft had these errors. Fix them:\n" + "\n".join(f"- {b}" for b in bad)
    return text, bad


def main() -> None:
    llm = LLM(cassette=ROOT / "evals" / "cassettes" / "build.jsonl")
    jobs = []
    for p in PACKAGES:
        folder = OUT / p.id
        (folder / "quotes").mkdir(parents=True, exist_ok=True)
        (folder / "tender_rev0.md").write_text(tender(p), encoding="utf8")
        for n in (1, 2):
            (folder / f"addendum_{n}.md").write_text(addendum(p, n), encoding="utf8")
        offers = plan(p)
        add_contradictions(p, offers)
        amended = {a.no: a.text for a in p.amends}
        register = {
            r.no: {"title": r.title, "text": amended.get(r.no, r.text)}
            for r in p.reqs
            if r.no not in {d for _, d in p.deleted}
        }
        register |= {r.no: {"title": r.title, "text": r.text} for _, r in p.added}
        jobs += [(p, i, o) for i, o in enumerate(offers)]
        key = {
            "package": p.id,
            "split": p.split,
            "name": p.name,
            "project": p.project,
            "register": register,
            "quotes": offers,
        }
        (folder / "key.json").write_text(
            json.dumps(key, indent=1, ensure_ascii=False) + "\n", encoding="utf8"
        )

    failed = 0

    def write(job):
        p, _, offer = job
        (letter, bad), (annexes, bad_annex) = write_offer(llm, p, offer), write_annexes(llm, p, offer)
        return f"{letter.strip()}\n\n---\n\n{annexes}", bad + bad_annex

    with ThreadPoolExecutor(8) as pool:
        for (p, i, _), (text, bad) in zip(jobs, pool.map(write, jobs), strict=True):
            (OUT / p.id / "quotes" / f"{'abc'[i]}.md").write_text(text.strip() + "\n", encoding="utf8")
            for b in bad:
                failed += 1
                print(f"CHECK {p.id}/{'abc'[i]}: {b}", file=sys.stderr)
    print(f"{len(jobs)} quotes, {failed} open checks, ${llm.cost_usd:.3f}")


if __name__ == "__main__":
    main()
