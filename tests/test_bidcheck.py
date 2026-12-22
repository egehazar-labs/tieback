import json

from evals.run_bids import load
from tieback.bidcheck.check import check_quote
from tieback.bidcheck.price import total_price
from tieback.core.documents import Clause

RATING = Clause(
    "4.1",
    "Prime rating",
    "Each set shall have a prime rating of at least 2,250 kVA.",
    "Addendum 1",
    [("Rev 0", "At least 2,000 kVA.")],
)
WARRANTY = Clause("7.3", "Warranty", "The warranty period shall be at least 24 months.")
QUOTE = "The sets deliver 2,000 kVA prime power. Our offer complies with your specification. The warranty is 24 months."


class Scripted:
    """Stands in for a model. Each reply is a list of answers; prompts are kept for inspection."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, *, tag, model, system, user, schema):
        self.prompts.append((tag, user))
        return {"answers": self.replies.pop(0)}


def answer(clause, verdict, passage="", **more):
    return {"clause": clause, "verdict": verdict, "passage": passage, "reason": "", **more}


def test_a_figure_that_falls_short_cannot_pass_as_met():
    llm = Scripted(
        [answer("4.1", "met", "The sets deliver 2,000 kVA prime power.")],
        [answer("4.1", "shortfall", "The sets deliver 2,000 kVA prime power.")],
    )
    [f] = check_quote(llm, [RATING], QUOTE)
    assert f.verdict == "shortfall" and f.second_reading and f.outdated
    assert "does not satisfy" in llm.prompts[1][1]


def test_an_invented_passage_ends_with_a_person():
    llm = Scripted(
        [answer("7.3", "met", "Warranty of 36 months.")], [answer("7.3", "met", "Warranty of 36 months.")]
    )
    [f] = check_quote(llm, [WARRANTY], QUOTE)
    assert f.verdict == "needs_review" and f.is_gap


def test_a_blanket_statement_is_sent_back():
    llm = Scripted(
        [answer("7.3", "met", "Our offer complies with your specification.")],
        [answer("7.3", "met", "The warranty is 24 months.")],
    )
    [f] = check_quote(llm, [WARRANTY], QUOTE)
    assert f.verdict == "met" and f.second_reading


def test_a_skipped_clause_is_never_reported_as_met():
    [f] = check_quote(Scripted([], []), [WARRANTY], QUOTE)
    assert f.verdict == "needs_review"


def test_a_clean_answer_costs_one_call():
    llm = Scripted(
        [
            answer("4.1 Prime rating", "shortfall", "The sets deliver 2,000 kVA prime power."),
            answer("7.3", "met", "The warranty is 24 months."),
        ]
    )
    findings = check_quote(llm, [RATING, WARRANTY], QUOTE)
    assert [f.verdict for f in findings] == ["shortfall", "met"] and len(llm.prompts) == 1


def test_every_total_price_is_read_and_adds_up():
    for package in load("dev") + load("test"):
        for quote in package["quotes"]:
            assert total_price(quote["text"]) == quote["total_price"], quote["id"]


def test_a_total_that_does_not_add_up_is_refused():
    assert (
        total_price("| Item | Price |\n|---|---|\n| Goods | EUR 1,000,000 |\n| Total | EUR 1,200,000 |")
        is None
    )


def test_answer_key_matches_the_documents():
    for package in load("dev") + load("test"):
        for quote in package["quotes"]:
            assert set(quote["clauses"]) == set(package["register"])
            assert sum(c["gap"] for c in quote["clauses"].values()) >= 5
        assert json.dumps(package["register"])
