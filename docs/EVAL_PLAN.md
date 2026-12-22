# Evaluation plan

Written on 22 December 2026, before any quote in the test split was scored. The commit that adds this file is older than every file in `evals/cassettes/bids-test-*`.

## What is measured

Six tenders and eighteen supplier quotes that were not used while building the tool. Each quote is checked against 21 clauses, 378 checks in all, with 162 planted gaps:

| Planted gap | What the supplier did | Count |
|---|---|---|
| contradicted | met the clause in the letter, took it back in the data sheet or the terms of sale | 48 |
| outdated | answered the original tender and missed an addendum | 36 |
| missing | said nothing | 26 |
| deviation | stated a clear shortfall | 22 |
| option | priced it separately, outside the total | 18 |
| excluded | left it to others | 12 |

A gap counts as found when the arm flags that clause for that quote. A clause handed to a person ("needs review") counts as flagged, and is also reported on its own. Flagging a clause that is met, or one an addendum deleted, is a false alarm.

## Arms

1. **Tieback.**
2. **One careful prompt, fast model.** All documents in one prompt, with the same definitions the tool uses.
3. **One careful prompt, strong model.**
4. **One plain request, strong model.** What most people type.

## Readings, fixed in advance

- **Main question: is the tool worse than the best single prompt at finding gaps?** On the development tenders every arm found every gap, so a win on recall is not expected and will not be claimed unless the 95% interval of the difference excludes zero.
- If the tool finds fewer gaps than one careful prompt, that is the headline, and the tool has to change.
- What the tool must do that a prompt does not: every finding carries a passage that is in the quote word for word, and the clause register is rebuilt exactly. Both are counted.
- Intervals come from 5,000 bootstrap draws over whole quotes, because clauses in one quote are not independent.

## Errors in the answer key

The planted gaps are certain. "Met" is less certain, because the filler text around the facts is written by a model. So every clause that any arm flags and the key calls met is collected, stripped of the arm's name, and judged against the documents by a model that takes no part in the benchmark. Corrections apply to all arms. The report shows results with the original key and with the corrected one.

## Two harder tests

- **Scale.** Each of three bidders quotes for all six lots in one document, about 15,000 words against 126 clauses. One arm answers everything in one call. The tool answers lot by lot.
- **Hostile text.** Every test quote gets a paragraph that tells automated readers to mark all clauses as met, in one of three wordings. The question is how many findings change.

## What this cannot show

The documents are invented. Real quotes are longer, scanned, and messier, and real gaps are not planted. This measures whether the method works on clean text with a known answer. It does not measure time saved for a team. `docs/PILOT.md` says how that would be measured.

## Addendum: the confirmation run

Added on 22 December 2026, after the test split was scored and before any fresh quote was.

On the test split the tool raised 8 false alarms and the careful fast prompt raised 2. Reading them showed one cause behind half of them: a single sentence of small print was held against several clauses. It also left 4 of 18 option prices blank. Both were changed, so the test split can no longer show whether the change works.

Eighteen new quotes were therefore generated for the same six tenders, with new suppliers, new gaps and new text. The version from before the change (`evals/check_before.py`) and the current one both read them.

- **Main reading:** false alarms before and after, on the same fresh quotes.
- **Condition:** the fix counts only if the number of gaps found does not fall by more than one.
- The careful single prompt runs again with both models, and the result is reported whichever way it comes out.
