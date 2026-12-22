# Decisions

What was tried, what it showed, and what changed. Costs are list prices for the models used, `claude-haiku-5-5` (small) and `claude-sonnet-5-6` (large).

## 1. The first benchmark was too easy

The first quotes were letters of about two pages. Every arm found every gap, down to the smallest model with a plain request, so the benchmark could not tell anything apart. Real offers carry data sheets and general terms of sale, and those often take back what the letter promises. Each quote got both, with two or three planted reversals. The tender got the rule that usually settles such conflicts: the statement less favourable to the purchaser counts.

The models still found everything on the development set. That is a finding about the models, and it shaped the next decision.

## 2. Seven calls became one

The first design read the quote in batches of seven clauses, extracted figures, compared them in code, sent doubtful and silent clauses to the large model, and then searched the whole quote again for anything that contradicted each finding.

On the six development quotes:

| | Gaps found | False alarms | Cost per quote |
|---|---|---|---|
| First design, about seven calls, two models | 54 of 54 | 5 | $0.068 |
| One careful prompt, small model | 54 of 54 | 4 | $0.004 |
| One careful prompt, large model | 54 of 54 | 2 | $0.054 |

The extra calls bought nothing. They were deleted. What stayed is what a prompt cannot give: the register built by code, the check that every passage exists, the limits compared as quantities, and the hand-over to a person. The old results are in `docs/history`, and the old code is in the first commit.

The search for contradictions was also tried in the site screen. It found nothing that the first reading had missed, so it was removed there too.

## 3. One objection, one clause

On the first held-out test the tool found as much as the careful prompts but raised 8 false alarms. Reading them one by one showed that a single sentence of small print was often held against several clauses. "No damages for late delivery" does cancel the delay damages. It does not change the delivery date.

When the same passage is held against two clauses, both now go to a second reading with that question. The definition of a contradiction was also made narrower. In the same change, option prices are read from the quote when the model leaves them out: 4 of 18 had been blank.

The test set had shown the fault, so it could not show the cure. Eighteen new quotes were written for that. See the addendum in `EVAL_PLAN.md`.

| Fresh quotes | Gaps found | False alarms | Option prices | Cost per quote |
|---|---|---|---|---|
| Before | 162 of 163 | 7 | 16 of 18 | $0.005 |
| After | 163 of 163 | 4 | 18 of 18 | $0.012 |

The 95% interval for the gain in precision runs from -0.6 to +4.4 points, so it could still be chance. The extra cost is the second reading.

## 4. The answer key was wrong three times

Clauses that any arm flagged and the key called met were judged by a third model that saw neither the arm nor the key. It upheld three as real gaps. In two, the terms of sale made delivery dates non-binding, which leaves the delay damages empty. Results are reported with the corrected key, and the files keep both.

## 5. Splitting a large bid did not help

I expected one call to fail when a contractor bids for six lots in one document: about 14,000 words against 126 clauses. It did not. One call found 161 of 162 gaps with no false alarms. Going lot by lot found the same 161 and raised 13. The limit of 45 clauses per call is therefore cautious, and a pilot with real documents should test raising it.

## 6. The model reads, code decides

- A model turns an addendum into instructions, and code applies them. All registers came out exactly as intended.
- Compliance on a numeric limit is arithmetic on quantities with units. Tested on the 141 planted shortfalls, these checks alone would stop 54 from passing as met, and they object to none of the compliant phrases.
- A brief may only use figures that are stored. The check matches each number at the precision it is printed with.
