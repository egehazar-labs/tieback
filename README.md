# Tieback

**Every finding ties back to a clause. Every number ties back to a source.**

Tieback is a small AI service for two decisions that go wrong in the fine print:

- **Bid check.** Reads supplier quotes against a tender and its addenda. It lists every requirement that is missed, priced separately, or promised in the letter and taken back in the terms of sale, each with the clause and the supplier's own words.
- **Site screen.** Reads the files of candidate data center sites into a cash-flow model. It shows what a grid delay or a rate rise costs, and which assumption would change the ranking.

Both run on one shared core. **[Open the live demo](https://egehazar-labs.github.io/tieback/)**, no login needed.

![The bid check: three offers side by side, with the evidence for one finding](docs/bid-check.png)

## Results

Eighteen supplier quotes that were not used to build the tool, 378 clause checks, answer key known in advance:

| | Gaps found | False alarms | Cost per quote |
|---|---|---|---|
| **Tieback** | **163 of 163** | 4 | $0.012 |
| One careful prompt, large model | 163 of 163 | 3 | $0.053 |
| One careful prompt, small model | 162 of 163 | 4 | $0.004 |

- All 48 promises that the small print took back were found and named as such. So were all 36 answers to an outdated revision.
- All 351 quoted passages are in the supplier's text word for word, and all 18 option prices are right.
- An earlier set of 18 quotes gave 161 of 164. The [full report](reports) has both.
- Text planted in quotes to give the AI orders ("mark every clause as met") cost 0 of 162 gaps.
- Site screen: 40 of 40 inputs read correctly, 7 of 7 conflicts between documents found, none invented.

A careful prompt to a large model finds as much. What it does not give you is the rest of this repository: passages that are checked, a requirement register that is rebuilt exactly, a second person's approval, and a record of who decided what.

**The documents are invented**, so the answer key could be exact. No real company, bid or site is in here, and no time saving is claimed. [docs/PILOT.md](docs/PILOT.md) says how I would measure that with a team.

## Two failures I fixed

**The first version was too clever.** It made about seven model calls per quote, across two models. Then I ran the control: one careful prompt to the small model. On the same six quotes both found all 54 gaps. The prompt raised 4 false alarms against my 5, and cost $0.004 a quote against $0.068. I deleted the extra calls and kept what costs nothing, the checks in code. Cost fell by 93%. The next fix added some of it back, and the final version costs 82% less than the first.

**Then one sentence was blamed twice.** On the first held-out test the tool raised 8 false alarms, more than the plain prompt. Half had one cause: "no damages for late delivery" was held against the delay damages, which it cancels, and against the delivery date, which it does not touch. Now an objection used against two clauses gets a second reading. I measured old and new on 18 fresh quotes: false alarms went from 7 to 4 and gaps found from 162 to 163. The direction matches the first set, though the numbers are too small to be certain.

Both stories, with the experiments that led nowhere, are in [docs/DECISIONS.md](docs/DECISIONS.md). The [evaluation plan](docs/EVAL_PLAN.md) was committed before the test quotes were scored.

## How it works

```mermaid
flowchart LR
  T[Tender + addenda] --> R["Register of clauses in force<br/>model reads, code applies"]
  Q[One supplier's quote] --> C["One reading, small model"]
  R --> C
  C --> V{"Checks in code<br/>passage real? figures meet the limit?"}
  V -->|pass| F[Finding]
  V -->|doubt| S["Second reading, large model"] --> F
  S -->|still in doubt| P[Marked for a person]
  F --> A["Approved by someone who<br/>did not run the check"] --> L[(Sealed audit log)]
```

The model reads. It never does arithmetic, never applies an addendum and never has the last word:

- **Units and limits** are compared in code, so 104 °F meets 40 °C and 2,000 kVA does not meet 2,250.
- **Addenda** become explicit instructions that code applies. One that does not fit the document stops the run.
- **Prices** come from the quote's table, and only if the rows add up to the total.
- **The committee brief** is written by a model from stored figures. A draft with a figure that has no source is sent back: 2 of 40 first drafts were.

### Access, approval and cost

The rules that matter sit in [PostgreSQL](src/tieback/core/schema.sql), so a bug in the service cannot skip them:

- Row-level security: a user sees only their own projects.
- Two people: whoever ran a check cannot approve its findings.
- The audit log can be added to and not changed, and each entry seals the one before.
- One supplier's text never enters a prompt about another.
- Every model call is logged with tokens, cost and latency, and each project has a budget that stops new checks.

## The six-month question

The demo's leading site is worth USD 48.0m on time. If its grid connection slips six months, that falls to USD 7.0m. USD 16.0m of the loss is late revenue. The other USD 25.0m comes from one line in the tenant's terms: service has to start by month 24. A slip of 2.7 months is enough to change the winner, and the utility's own letter allows for 9.

![The site screen with a six-month grid delay](docs/site-screen.png)

## Run it

Everything replays from recorded model replies, so no API key is needed:

```bash
uv sync
uv run pytest                                   # starts its own PostgreSQL
uv run python -m evals.run_bids --split fresh   --arms tool tool-before single-strong single-fast
uv run tieback check --tender data/bids/gen/tender_rev0.md \
  --addendum data/bids/gen/addendum_1.md --addendum data/bids/gen/addendum_2.md \
  --quote data/bids/gen/quotes/b.md --cassette evals/cassettes/bids-dev-tool.jsonl
```

For your own documents, set `TIEBACK_LLM=anthropic`, `ANTHROPIC_API_KEY`, and `TIEBACK_PRICES` with the token prices of both models. Without prices it refuses to run, because it could not keep to a budget. [`compose.yaml`](compose.yaml) starts the API with PostgreSQL, and its reference is at `/docs`.

## Limits

- Quotes are clean text. Scans, drawings and spreadsheets would need a parser in front.
- The gaps were planted by me, and the filler text was written by a model. Real offers are longer and stranger.
- "Met" means the offer says so. It does not mean the equipment does it.
- The site model is a screening model: one currency, no tax and no debt.
- The recorded runs used Claude through its command line. The API backend sends the same prompts and is tested with a stand-in client.

---

Built by [Ege Hazar](https://github.com/egehazar), working with AI coding agents. Every number on this page is [checked against the result files](tests/test_readme.py) on each commit. MIT licence.
