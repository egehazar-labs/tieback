import pytest
from hypothesis import given
from hypothesis import strategies as st

from tieback.core.documents import Change, RevisionError, apply_changes, in_force, parse_clauses
from tieback.core.evidence import find_verbatim, is_specific, untied_numbers
from tieback.core.units import Quantity, compare, limits_in, quantities

TENDER = """# Tender

## 4 Technical

**4.1 Prime rating**

At least 2,000 kVA at 40 °C.

**4.2 Noise**

Not above 75 dB(A) at 7 m.
"""


@pytest.mark.parametrize(
    "offered, comparator, required, expected",
    [
        (Quantity(104, "°F"), ">=", Quantity(40, "°C"), True),
        (Quantity(2, "MVA"), ">=", Quantity(2000, "kVA"), True),
        (Quantity(168, "days"), "<=", Quantity(26, "weeks"), True),
        (Quantity(1850, "kVA"), ">=", Quantity(2000, "kVA"), False),
        (
            Quantity(2000, "kW"),
            ">=",
            Quantity(2000, "kVA"),
            None,
        ),  # real power and apparent power are not comparable
    ],
)
def test_units(offered, comparator, required, expected):
    assert compare(offered, comparator, required) is expected


@given(st.floats(1, 1e6), st.floats(1, 1e6))
def test_comparison_is_consistent_in_both_directions(a, b):
    x, y = Quantity(a, "kW"), Quantity(b, "kW")
    assert compare(x, ">=", y) or compare(x, "<=", y)


def test_limits_are_read_from_plain_wording():
    assert limits_in("shall have a rating of at least 2,250 kVA") == [(">=", Quantity(2250, "kVA"))]
    assert limits_in("shall not exceed 70 dB(A) at 7 m") == [("<=", Quantity(70, "dB(A)"))]
    assert quantities("630 mm² conductor") == []  # an area is not a length


def test_addenda_apply_in_order_and_keep_history():
    c = parse_clauses(TENDER)
    apply_changes(
        c,
        [
            Change("substitute", "4.1", find="2,000 kVA", put="2,250 kVA"),
            Change("add", "4.3", "Shall start in 15 s.", "Start"),
        ],
        "Addendum 1",
    )
    apply_changes(
        c, [Change("replace", "4.1", "At least 2,500 kVA at 45 °C."), Change("delete", "4.2")], "Addendum 2"
    )
    assert [x.number for x in in_force(c)] == ["4.1", "4.3"]
    assert c["4.1"].text == "At least 2,500 kVA at 45 °C."
    assert [source for source, _ in c["4.1"].history] == ["Rev 0", "Addendum 1"]


@pytest.mark.parametrize(
    "change",
    [
        Change("substitute", "4.1", find="1,000 kVA", put="2,250 kVA"),
        Change("delete", "9.9"),
        Change("add", "4.1", "Again."),
    ],
)
def test_an_instruction_that_does_not_fit_stops_the_run(change):
    with pytest.raises(RevisionError):
        apply_changes(parse_clauses(TENDER), [change], "Addendum 1")


def test_passages_must_be_in_the_source():
    source = "| Warranty | **24 months** from taking-over |"
    assert find_verbatim("24 months from taking-over", source)
    assert not find_verbatim("36 months from taking-over", source)


def test_a_blanket_statement_is_not_evidence():
    assert not is_specific(
        "Our offer complies with your specification in full.", "Warranty: at least 24 months from taking-over"
    )


def test_untied_numbers():
    figures = [48.0, 6.95, 299.2, 2028]
    assert untied_numbers("NPV of 48.0 falls to 7.0 on capex of 299, start in 2028", figures) == []
    assert untied_numbers("a fall of 85%", figures) == [85.0]
